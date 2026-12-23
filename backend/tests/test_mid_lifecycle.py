import json
import unittest
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi import HTTPException
from app.database import Base
from app.demo_data import load_demo_data
from app.mid_lifecycle import search_mids, lifecycle
from app.models import Receipt, Sample, ReceiptWorkflowLog


class MidLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine('sqlite://')
        Base.metadata.create_all(cls.engine)
        cls.db = sessionmaker(bind=cls.engine)()
        cls.anchor = datetime(2026, 12, 22)
        load_demo_data(cls.db, sample_count=25, anchor=cls.anchor)
        member = cls.db.query(Receipt).filter(Receipt.resample_sequence > 0).first()
        cls.mid = member.material_identity
        cls.original = cls.db.query(Receipt).filter_by(material_identity=cls.mid,resample_sequence=0).one()
        cls.member = member

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls.engine.dispose()

    def test_pending_stages_do_not_mix_samples_or_count_final_mark_as_approval(self):
        from types import SimpleNamespace
        from app.pending_jobs import recorded_stages
        events = [SimpleNamespace(stage=1, sample_id=None),
                  SimpleNamespace(stage=4, sample_id="other"),
                  SimpleNamespace(stage=3, sample_id="selected"),
                  SimpleNamespace(stage=10, sample_id="selected", changes_json='[{"field":"Final sample"}]')]
        self.assertEqual(recorded_stages(events, "selected"), [1, 3])

    def test_pending_jobs_reconcile_with_incomplete_grid(self):
        from app.pending_jobs import pending_jobs
        from app.worklist_report import PENDING
        from unittest.mock import patch
        with patch("app.pending_jobs.datetime") as clock:
            clock.utcnow.return_value = self.anchor + timedelta(days=1)
            jobs = pending_jobs(db=self.db)["jobs"]
            self.assertEqual(pending_jobs(store_ids="", db=self.db)["jobs"], [])
        incomplete = search_mids(self.anchor.date()-timedelta(days=730), self.anchor.date(),
                                 page=1, size=50, db=self.db, columns={"full_lifecycle": ["No"]})
        self.assertTrue(jobs)
        self.assertCountEqual([j["mid"] for j in jobs], [r["mid"] for r in incomplete["rows"]])
        for job in jobs:
            self.assertIn(job["action"], PENDING)

    def test_full_lifecycle_matches_sankey(self):
        from collections import defaultdict
        from app.models import Disposition
        from app.executive_dimensions import lifecycle_bucket, pass_result
        samples = defaultdict(list)
        for sample in self.db.query(Sample):
            samples[sample.receipt_id].append(sample)
        decisions = {d.receipt_id: d for d in self.db.query(Disposition).order_by(
            Disposition.decided_at, Disposition.id)}
        for value in ("Yes", "No"):
            rows = search_mids(self.anchor.date()-timedelta(days=365), self.anchor.date(),
                               page=1, size=50, db=self.db, columns={"full_lifecycle": [value]})["rows"]
            self.assertTrue(rows)
            for row in rows:
                chain = self.db.query(Receipt).filter_by(material_identity=row["mid"]).order_by(
                    Receipt.resample_sequence, Receipt.receipt_datetime, Receipt.id).all()
                complete = (lifecycle_bucket(chain, samples, decisions) != "no_initial" and
                            pass_result(chain, samples, decisions)[1] == "marked_final")
                self.assertEqual(row["full_lifecycle"], value)
                self.assertEqual(complete, value == "Yes")

    def test_grid_facets_ignore_own_filter_and_apply_before_paging(self):
        def search(**kwargs):
            return search_mids(self.anchor.date()-timedelta(days=365), self.anchor.date(),
                               page=1, size=1, db=self.db, **kwargs)
        row = search(columns={"mid": [self.mid]})["rows"][0]
        for key, value in {"status": row["latest_status"].replace("_", " "),
                           "date": row["receipt_date"], "sequences": str(row["sequences"]),
                           "supplier": row["supplier"]}.items():
            choices = search(columns={"mid": [self.mid], key: ["missing"]}, options_for=key)
            self.assertEqual(choices["values"], [value])
            self.assertEqual(search(columns={key: [value], "mid": self.mid})["rows"], [row])

    def test_search_original_date_returns_full_mid_and_filters_member(self):
        day = self.original.receipt_datetime.date()
        result = search_mids(day,day,search=self.mid,page=1,size=10,db=self.db)
        self.assertEqual([r['mid'] for r in result['rows']], [self.mid])
        self.assertGreater(result['rows'][0]['sequences'],1)
        filters = json.dumps([{'field':'receipt','operator':'equals','value':self.member.receipt_no}])
        found = search_mids(day,day,filters=filters,page=1,size=10,db=self.db)
        self.assertEqual([r['mid'] for r in found['rows']], [self.mid])
        self.assertEqual(search_mids(day,day,store_ids='',page=1,size=10,db=self.db)['rows'], [])

    def test_search_sample_and_pagination(self):
        sample = self.db.query(Sample).filter_by(receipt_id=self.member.id).first()
        if sample:
            filters = json.dumps([{'field':'sample','operator':'equals','value':sample.sample_no}])
            day = self.original.receipt_datetime.date()
            self.assertEqual(search_mids(day,day,filters=filters,page=1,size=10,db=self.db)['rows'][0]['mid'],self.mid)
        begin = self.anchor.date()-timedelta(days=365)
        a = search_mids(begin,self.anchor.date(),page=1,size=2,db=self.db)
        b = search_mids(begin,self.anchor.date(),page=2,size=2,db=self.db)
        self.assertTrue(a['has_next'])
        self.assertFalse({r['mid'] for r in a['rows']} & {r['mid'] for r in b['rows']})

    def test_full_history_real_time_and_recorded_stage_counts(self):
        result = lifecycle([self.mid],db=self.db)['mids'][0]
        self.assertEqual(result['mid'],self.mid)
        ids = [r.id for r in self.db.query(Receipt).filter_by(material_identity=self.mid)]
        expected = self.db.query(ReceiptWorkflowLog).filter(ReceiptWorkflowLog.receipt_id.in_(ids)).count()
        self.assertEqual(len(result['events']),expected)
        self.assertGreater(len(result['sequences']),1)
        self.assertTrue(all(e['changed_at'].endswith('+00:00') for e in result['events']))
        self.assertEqual([e['changed_at'] for e in result['events']],sorted(e['changed_at'] for e in result['events']))
        for e in result['events']:
            day=(datetime.fromisoformat(e['changed_at'])+timedelta(hours=5,minutes=30)).date().isoformat()
            self.assertEqual(day,e['day'])
        self.assertTrue(all(e['receipt_no'] and e['spec_version'] for e in result['events']))

    def test_selection_limit_and_bad_filters(self):
        for mids in ([], [self.mid]*2, ['a','b','c','d','e','f']):
            with self.assertRaises(HTTPException) as err:
                lifecycle(mids,db=self.db)
            self.assertEqual(err.exception.status_code,400)
        with self.assertRaises(HTTPException):
            lifecycle(['missing'],db=self.db)
        with self.assertRaises(HTTPException):
            search_mids(self.anchor.date(),self.anchor.date(),filters='[{"field":"bogus","operator":"contains","value":"x"}]',page=1,size=10,db=self.db)

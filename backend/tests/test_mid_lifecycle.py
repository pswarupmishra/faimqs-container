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

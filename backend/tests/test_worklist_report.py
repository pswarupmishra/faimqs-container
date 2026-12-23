import json
import unittest
from collections import defaultdict
from datetime import datetime, timedelta
from types import SimpleNamespace as NS
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.demo_data import load_demo_data
from app.daily_report import daily_report
from app.worklist_report import build_report, classify, receipt_snapshot, PENDING
from app.models import Receipt

T = datetime(2026, 12, 17, 4)
def receipt(rid='r', seq=0, status='DRAFT'):
    return NS(id=rid, resample_sequence=seq, inspection_status=status, receipt_datetime=T)
def sample(sid='s', status='CREATED', kind='INITIAL', final=False):
    return NS(id=sid, sample_status=status, sample_type=kind, is_final=final)
def event(stage, hour, sid=None, **fields):
    return NS(stage=stage, changed_at=T+timedelta(hours=hour), sample_id=sid,
              changes_json=json.dumps([{'field':k.replace('_',' '),'before':v[0],'after':v[1]} for k,v in fields.items()]))
def chain_events():
    return [
        event(1,0,Inspection_status=(None,'DRAFT')),
        event(2,1,Inspection_status=('DRAFT','PENDING_SAMPLING')),
        event(3,2,'s',Sample_type=(None,'INITIAL'),Inspection_status=('PENDING_SAMPLING','SAMPLING_IN_PROGRESS')),
        event(4,3,'s',Sample_status=('CREATED','COLLECTED')),
        event(5,4,'s',Sample_status=('COLLECTED','SENT_TO_LAB'),Inspection_status=('SAMPLING_IN_PROGRESS','SAMPLE_SENT_TO_LAB')),
        event(6,5,'s',Sample_status=('SENT_TO_LAB','RECEIVED_AT_LAB'),Inspection_status=('SAMPLE_SENT_TO_LAB','LAB_IN_PROGRESS')),
        event(7,6,'s',Sample_status=('RECEIVED_AT_LAB','TESTING')),
        event(8,7,'s',Mn=(None,'60')),
        event(9,8,'s',Sample_status=('TESTING','RESULTS_SUBMITTED'),Inspection_status=('LAB_IN_PROGRESS','RESULTS_AVAILABLE')),
        event(10,9,'s',Sample_status=('RESULTS_SUBMITTED','RESULTS_APPROVED'),Inspection_status=('RESULTS_AVAILABLE','UNDER_REVIEW')),
        event(11,10,Inspection_status=('UNDER_REVIEW','ACCEPTED')),
        event(10,11,'s',Final_sample=('False','True')),
    ]
class WorklistTests(unittest.TestCase):
    def test_historical_every_stage_and_final_flag_in_stage_10(self):
        r=receipt(status='ACCEPTED')
        sm=defaultdict(list,{'r':[sample(status='RESULTS_APPROVED',final=True)]})
        decisions={'r':NS(disposition='ACCEPTED')}
        logs=defaultdict(list,{'r':chain_events()})
        expected=['receipt_submission','sample_creation','sample_collection','send_to_lab','lab_receipt','testing','result_entry','result_submission','lab_approval','quality_disposition','final_marking','completed']
        for i,key in enumerate(expected):
            with self.subTest(key=key):
                actual,latest,since=receipt_snapshot([r],sm,decisions,logs,{'s'},T+timedelta(hours=i,minutes=1),False)
                self.assertEqual(actual,key)
                if key in PENDING:self.assertIsNotNone(since)
        # Actions at the exact cutoff belong to the next snapshot.
        self.assertEqual(receipt_snapshot([r],sm,decisions,logs,{'s'},T+timedelta(hours=4),False)[0],'send_to_lab')
        logs['r'].pop(4)
        self.assertEqual(receipt_snapshot([r],sm,decisions,logs,{'s'},T+timedelta(hours=5),False)[0],'unknown')

    def test_resampling_after_cutoff_and_live_partition(self):
        initial=receipt(status='ACCEPTED')
        # A new sequence is possible after decision, before final marking.
        later=receipt('r2',1,'DRAFT')
        sm=defaultdict(list,{'r':[sample(status='RESULTS_APPROVED')]})
        decisions={'r':NS(disposition='ACCEPTED')}
        logs=defaultdict(list,{'r':chain_events()[:-1],'r2':[event(1,23,Inspection_status=(None,'DRAFT'))]})
        self.assertEqual(receipt_snapshot([initial,later],sm,decisions,logs,{'s'},T+timedelta(hours=15),False)[0],'final_marking')
        key,last,_=receipt_snapshot([initial,later],sm,decisions,logs,{'s'},T+timedelta(hours=24),False)
        self.assertEqual((key,last.id),('receipt_submission','r2'))
        self.assertEqual(classify([initial,later],sm,decisions,{'s'})[0],'receipt_submission')
        later.inspection_status='ON_HOLD'
        self.assertEqual(classify([initial,later],sm,decisions,{'s'})[0],'on_hold')

    def test_parallel_samples_exclusive_earliest_pending_and_finalized(self):
        r=receipt(status='UNDER_REVIEW')
        sm=defaultdict(list,{'r':[sample('s1','RESULTS_APPROVED'),sample('s2','COLLECTED')]})
        self.assertEqual(classify([r],sm,{},set()),('send_to_lab','s2'))
        r.inspection_status='REJECTED'
        sm['r'][0].is_final=True
        self.assertEqual(classify([r],sm,{'r':NS(disposition='REJECTED')},set())[0],'completed')

    def test_live_demo_reconciles_daily_and_group_counts(self):
        engine=create_engine('sqlite://')
        Base.metadata.create_all(engine)
        with sessionmaker(bind=engine)() as db:
            load_demo_data(db,sample_count=36,anchor=datetime(2026,12,20))
            # Simulate a live report after all demo receipt times.
            now=datetime(2026,12,24,17)
            report=build_report(db,now.date(),None,None,None,now=now)
            totals=report['totals']
            self.assertGreater(totals['total'],0)
            self.assertEqual(totals['total'], totals['completed']+totals['pending']+totals['unknown'])
            self.assertEqual(totals['pending'],sum(totals[k] for k in PENDING))
            for row in report['rows']:
                self.assertEqual(row['counts']['total'],len(row['mids']))
                self.assertEqual(row['counts']['pending'],sum(row['counts'][k] for k in PENDING))
                self.assertEqual(row['counts']['total'],len(set(m['mid'] for m in row['mids'])))
            start=min(r['date'] for r in report['rows'])
            daily=daily_report(db=db,date_from=start,date_to=now.date())
            self.assertEqual(totals['total'],daily['totals']['total'])
            self.assertEqual(totals['completed'],daily['totals']['finalized'])
            self.assertEqual(totals['pending'],daily['totals']['lifecycle_pending'])
            historical=build_report(db,datetime(2026,12,20).date(),None,None,None,now=now)
            self.assertGreater(historical['totals']['unknown'],0)
            self.assertEqual(historical['totals']['total'],historical['totals']['unknown']+historical['totals']['pending']+historical['totals']['completed'])
            self.assertEqual(build_report(db,now.date(),None,None,'',now=now)['totals']['total'],0)
        engine.dispose()

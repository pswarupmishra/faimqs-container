import unittest
from datetime import datetime,timedelta
from types import SimpleNamespace as Row
from app.tat_report import summarize,metrics

class TatReportTests(unittest.TestCase):
    def setUp(self):
        self.t=datetime(2026,12,1)
        self.receipts=[];self.samples=[];self.decisions=[];self.logs=[]
    def receipt(self,id,identity,sequence,start,finish,status='ACCEPTED'):
        self.receipts.append(Row(id=id,material_identity=identity,resample_sequence=sequence,receipt_datetime=self.t+timedelta(hours=start),receipt_no=id,inspection_status=status,supplier_id='s',material_id='m',supplier_name='Supplier',material_name='Material'))
        self.samples.append(Row(id='sample-'+id,receipt_id=id,sample_status='RESULTS_APPROVED',sample_type='INITIAL' if sequence==0 else 'RETEST',is_final=True))
        if finish is not None:self.decisions.append(Row(id=id,receipt_id=id,disposition=status,decided_at=self.t+timedelta(hours=finish)))
    def report(self,**kw):return summarize(self.receipts,self.samples,self.decisions,self.logs,**kw)
    def test_resampling_counted_once_including_wait(self):
        self.receipt('a','chain',0,0,4);self.receipt('b','chain',1,6,10)
        report=self.report()
        self.assertEqual(report['summary']['count'],1)
        self.assertEqual(report['summary']['avg_hours'],10)
        self.assertEqual(report['with_resampling']['count'],1)
        self.assertEqual(report['activities'][-1]['avg_hours'],2)
    def test_unfinished_latest_excludes_completed_initial(self):
        self.receipt('a','chain',0,0,4);self.receipt('b','chain',1,6,None,'DRAFT')
        self.assertEqual(self.report()['summary']['count'],0)
    def test_unapproved_sample_and_hold_excluded(self):
        self.receipt('a','a',0,0,4);self.samples[0].sample_status='TESTING'
        self.receipt('b','b',0,0,5,'ON_HOLD')
        self.assertEqual(self.report()['summary']['count'],0)
    def test_missing_sequence_and_invalid_chronology_excluded(self):
        self.receipt('a','gap',1,0,4)
        self.receipt('b','reverse',0,0,4);self.receipt('c','reverse',1,3,6)
        self.assertEqual(self.report()['excluded'],{'Incomplete sampling chain':1,'Invalid resampling chronology':1})
    def test_filters_and_weighted_chain_average(self):
        self.receipt('a','one',0,0,4);self.receipt('b','two',0,0,6);self.receipt('c','two',1,7,10)
        self.assertEqual(self.report()['summary']['avg_hours'],7)
        self.assertEqual(self.report(resampling='without')['summary']['avg_hours'],4)
        self.assertEqual(self.report(resampling='with',group_by='material')['groups'][0]['name'],'Material')
        self.assertEqual(self.report(start=self.t+timedelta(days=1))['summary']['count'],0)
    def test_activity_matches_sample_and_missing_is_null(self):
        self.receipt('a','one',0,0,4)
        for id,sample,stage,hour in [('1',None,1,0),('2',None,2,1),('3','sample-a',3,2),('4','unrelated',4,3)]:
            self.logs.append(Row(id=id,receipt_id='a',sample_id=sample,stage=stage,changed_at=self.t+timedelta(hours=hour)))
        activities=self.report()['activities']
        self.assertEqual(activities[0]['avg_hours'],1)
        self.assertEqual(activities[1]['avg_hours'],1)
        self.assertIsNone(activities[2]['avg_hours'])
    def test_person_grouping_uses_latest_disposition_actor(self):
        self.receipt('a','chain',0,0,4);self.receipt('b','chain',1,6,10)
        for id,receipt,hour,username,name in [('old','a',4,'first','First Actor'),('last','b',10,'reviewer','Reviewer')]:
            self.logs.append(Row(id=id,receipt_id=receipt,sample_id=None,stage=11,changed_at=self.t+timedelta(hours=hour),username=username,display_name=name))
        report=self.report(group_by='person')
        self.assertEqual(report['groups'][0]['id'],'reviewer')
        self.assertEqual(report['groups'][0]['avg_hours'],10)
        self.assertEqual(report['chains'][0]['person'],'Reviewer')
        self.assertEqual(self.report(group_by='person',person='first')['summary']['count'],0)
    def test_person_without_original_audit_is_unattributed(self):
        self.receipt('a','chain',0,0,4)
        report=self.report(group_by='person',person='unattributed')
        self.assertEqual(report['groups'][0]['name'],'Unattributed')
        self.assertEqual(report['groups'][0]['count'],1)
    def test_percentiles(self):self.assertAlmostEqual(metrics([2,10])['p90_hours'],9.2)

    def test_location_scopes_original_and_retains_cross_location_resampling(self):
        self.receipt('a','one',0,0,4);self.receipt('b','one',1,6,10)
        self.receipt('c','two',0,0,20)
        for row,store in zip(self.receipts,['store-a','store-b','store-b']):row.store_id=store
        report=self.report(store_ids={'store-a'})
        self.assertEqual(report['summary']['count'],1)
        self.assertEqual(report['summary']['avg_hours'],10)
        self.assertEqual(report['with_resampling']['count'],1)
        self.assertEqual(report['chains'][0]['sample_count'],2)
        self.assertEqual(report['groups'][0]['count'],1)
        self.assertEqual(sum(day['count'] for day in report['trend']),1)
        self.assertEqual(report['activities'][-1]['avg_hours'],2)
        self.assertEqual(self.report(store_ids={'store-b'})['summary']['avg_hours'],20)

    def test_location_none_empty_unknown_and_multiple_selection(self):
        self.receipt('a','one',0,0,4);self.receipt('b','two',0,0,10)
        self.receipts[0].store_id='a';self.receipts[1].store_id='b'
        self.assertEqual(self.report(store_ids=None)['summary']['count'],2)
        self.assertEqual(self.report(store_ids=set())['summary']['count'],0)
        self.assertEqual(self.report(store_ids={'unknown'})['summary']['count'],0)
        self.assertEqual(self.report(store_ids={'a','b'})['summary']['count'],2)

    def test_location_excluded_counts_use_same_cohort(self):
        self.receipt('a','one',0,0,None,'DRAFT');self.receipt('b','two',0,0,None,'DRAFT')
        self.receipts[0].store_id='a';self.receipts[1].store_id='b'
        self.assertEqual(self.report(store_ids={'a'})['excluded'],{'Lifecycle not completed':1})
        self.assertEqual(self.report(store_ids=set())['excluded'],{})

    def test_sample_scope_keeps_full_chain_eligibility_and_end_to_end_duration(self):
        self.receipt('a','one',0,0,4);self.receipt('b','one',1,6,10)
        self.samples[0].is_final=False;self.samples[1].is_final=True
        for mode in ['latest','final']:
            report=self.report(sample_filter=mode)
            self.assertEqual(report['summary']['avg_hours'],10)
            self.assertEqual(report['chains'][0]['sample_count'],1)
        self.samples[0].sample_status='TESTING'
        self.assertEqual(self.report(sample_filter='latest')['summary']['count'],0)

    def test_final_sample_scope_excludes_unmarked_chains(self):
        self.receipt('a','one',0,0,4)
        self.samples[0].is_final=False
        self.assertEqual(self.report(sample_filter='final')['summary']['count'],0)
        self.assertEqual(self.report()['summary']['count'],0)
        self.assertEqual(self.report()['coverage'],dict(total=1,disposed=1,full_cycle=0))

    def test_coverage_before_chain_validation(self):
        self.receipt('a','one',0,0,4,'REJECTED')
        self.receipt('b','one',1,6,None,'DRAFT')
        self.receipt('c','two',0,0,4,'CONDITIONALLY_ACCEPTED')
        self.receipt('d','three',0,0,4,'ACCEPTED_WITH_DEVIATION')
        self.samples.append(Row(**{**vars(self.samples[-1]),'id':'extra','is_final':False}))
        self.assertEqual(self.report()['coverage'],dict(total=5,disposed=4,full_cycle=2))
        self.assertEqual(self.report(sample_filter='latest')['coverage'],dict(total=4,disposed=3,full_cycle=2))
        self.assertEqual(self.report(resampling='with')['summary']['count'],0)

    def test_newer_hold_supersedes_acceptance(self):
        self.receipt('a','one',0,0,4)
        self.decisions.append(Row(id='hold',receipt_id='a',disposition='ON_HOLD',decided_at=self.t+timedelta(hours=5)))
        self.assertEqual(self.report()['coverage'],dict(total=1,disposed=0,full_cycle=0))

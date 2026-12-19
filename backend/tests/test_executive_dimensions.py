import unittest
from datetime import timedelta
from types import SimpleNamespace as Row
from app.executive_dimensions import summarize_dimensions
from test_executive_resampling import START,END,receipt,decision

def sample(r,status='RESULTS_APPROVED',kind='INITIAL',final=False):
    return Row(receipt_id=r.id,sample_status=status,sample_type=kind,is_final=final)
def result(r,attribute,evaluation,status='APPROVED'):
    return Row(receipt_id=r.id,attribute_id=attribute,evaluation_status=evaluation,result_status=status)
class ExecutiveDimensionTests(unittest.TestCase):
    def test_latest_statuses_are_batch_counts_but_samples_and_results_are_workload(self):
        a=receipt('a',0,inspection_status='REJECTED',supplier_id='supplier',specification_id='v1',release_state='REJECTED')
        b=receipt('a',1,inspection_status='UNDER_REVIEW',supplier_id='supplier',specification_id='v2',release_state='BLOCKED')
        data=summarize_dimensions([a,b],[sample(a),sample(b,kind='RETEST',final=True)],[],[result(a,'si','FAIL'),result(b,'si','PASS'),result(b,'c','PASS','DRAFT')],START,END)['store']
        self.assertEqual(data['workflow'],{'UNDER_REVIEW':1});self.assertEqual(data['quality'],{})
        self.assertEqual(data['release'],{'BLOCKED':1});self.assertEqual(data['samples']['total'],2)
        self.assertEqual(data['samples']['type_RETEST'],1);self.assertEqual(data['samples']['final'],1)
        self.assertEqual(data['coverage'],dict(materials=1,suppliers=1,specifications=2,attributes=2))
        self.assertEqual(data['tests']['total'],3);self.assertEqual(data['tests']['pass_rate'],50)
        self.assertEqual(data['tests']['unapproved'],1)
    def test_tat_includes_full_chain_and_wait_but_excludes_unfinished_chain(self):
        a=receipt('a',0,inspection_status='REJECTED');b=receipt('a',1,inspection_status='ACCEPTED')
        da=decision(a,'REJECTED');db=decision(b,'ACCEPTED');db.decided_at=b.receipt_datetime+timedelta(hours=12)
        x=receipt('x',0,inspection_status='LAB_IN_PROGRESS')
        data=summarize_dimensions([a,b,x],[sample(a),sample(b,kind='RETEST'),sample(x,'TESTING')],[da,db],[],START,END)['store']
        self.assertEqual(data['tat']['count'],1);self.assertEqual(data['tat']['avg_hours'],36)
        self.assertEqual(data['tat']['p90_hours'],36)
    def test_no_data_denominator_is_null_and_locations_do_not_leak(self):
        a=receipt('a',0);b=receipt('b',0,store_id='other',material_id='other-material')
        data=summarize_dimensions([a,b],[],[],[],START,END)
        self.assertEqual(data['store']['coverage']['materials'],1)
        self.assertEqual(data['other']['coverage']['materials'],1)
        self.assertIsNone(data['store']['tests']['pass_rate']);self.assertIsNone(data['store']['tat']['avg_hours'])
    def test_invalid_movement_is_reported_and_excluded(self):
        a=receipt('a',0);b=receipt('a',1,store_id='other')
        data=summarize_dimensions([a,b],[],[],[],START,END)['store']
        self.assertEqual(data['location_mismatches'],1);self.assertEqual(data['workflow'],{})
    def test_original_date_controls_cohort_and_final_flag_does_not_mean_approval(self):
        old=receipt('old',0,receipt_datetime=START-timedelta(days=1))
        a=receipt('a',0)
        data=summarize_dimensions([old,a],[sample(old),sample(a,'TESTING',final=True)],[],[],START,END)['store']
        self.assertEqual(data['samples']['total'],1);self.assertEqual(data['samples']['final'],1)
        self.assertEqual(data['samples'].get('RESULTS_APPROVED',0),0);self.assertEqual(data['tat']['count'],0)

    def test_final_disposition_excludes_accepted_samples_without_explicit_flag(self):
        a=receipt('a',0,inspection_status='ACCEPTED');b=receipt('b',0,inspection_status='REJECTED')
        data=summarize_dimensions([a,b],[sample(a),sample(b,final=True)],[decision(a,'ACCEPTED'),decision(b,'REJECTED')],[],START,END)['store']['final_dispositions']
        self.assertEqual(data['flagged'],1);self.assertEqual(data['eligible'],1)
        self.assertEqual(data['counts']['REJECTED'],1);self.assertEqual(data['counts']['ACCEPTED'],0)
    def test_final_flag_is_not_a_disposition_and_unapproved_flags_are_excluded(self):
        a=receipt('a',0,inspection_status='UNDER_REVIEW');b=receipt('b',0,inspection_status='ACCEPTED')
        data=summarize_dimensions([a,b],[sample(a,final=True),sample(b,'TESTING',final=True)],[decision(b,'ACCEPTED')],[],START,END)['store']['final_dispositions']
        self.assertEqual(data['flagged'],2);self.assertEqual(data['eligible'],0);self.assertEqual(data['pending'],2)
    def test_final_chart_ignores_superseded_flag_and_counts_flagged_samples_only(self):
        a=receipt('a',0,inspection_status='REJECTED');b=receipt('a',1,inspection_status='ACCEPTED_WITH_DEVIATION')
        data=summarize_dimensions([a,b],[sample(a,final=True),sample(b,kind='RETEST',final=True),sample(b,kind='RETEST')],[decision(a,'REJECTED'),decision(b,'ACCEPTED_WITH_DEVIATION')],[],START,END)['store']['final_dispositions']
        self.assertEqual(data['flagged'],2);self.assertEqual(data['superseded'],1)
        self.assertEqual(data['eligible'],1);self.assertEqual(data['counts']['ACCEPTED_WITH_DEVIATION'],1)

    def test_final_disposition_does_not_compare_local_receipt_to_naive_utc_decision(self):
        a=receipt('a',0,inspection_status='ACCEPTED')
        d=decision(a,'ACCEPTED');d.decided_at=a.receipt_datetime-timedelta(hours=5,minutes=28)
        data=summarize_dimensions([a],[sample(a,final=True)],[d],[],START,END)['store']['final_dispositions']
        self.assertEqual(data['eligible'],1);self.assertEqual(data['counts']['ACCEPTED'],1)
        self.assertEqual(data['pending'],0)

    def test_pending_final_marking_requires_latest_approved_and_matching_disposition(self):
        initial=receipt('chain',0,inspection_status='REJECTED');latest=receipt('chain',1,inspection_status='ACCEPTED')
        unapproved=receipt('unapproved',0,inspection_status='ACCEPTED')
        undecided=receipt('undecided',0,inspection_status='UNDER_REVIEW')
        flagged=receipt('flagged',0,inspection_status='REJECTED')
        rows=[initial,latest,unapproved,undecided,flagged]
        samples=[sample(initial),sample(latest,kind='RETEST'),sample(unapproved,'TESTING'),sample(undecided),sample(flagged,final=True)]
        decisions=[decision(initial,'REJECTED'),decision(latest,'ACCEPTED'),decision(unapproved,'ACCEPTED'),decision(flagged,'REJECTED')]
        data=summarize_dimensions(rows,samples,decisions,[],START,END)['store']['final_dispositions']
        self.assertEqual(data['pending_marking'],1)
        self.assertEqual(data['eligible'],1)

    def test_lifecycle_waterfall_is_an_exhaustive_partition_of_mrs(self):
        a=receipt('final',0,inspection_status='ACCEPTED');b=receipt('ready',0,inspection_status='REJECTED')
        c=receipt('active',0,inspection_status='REJECTED');d=receipt('active',1,inspection_status='LAB_IN_PROGRESS')
        e=receipt('new',0,inspection_status='PENDING_SAMPLING')
        rows=[a,b,c,d,e]
        samples=[sample(a,final=True),sample(b),sample(c),sample(d,'TESTING',kind='RETEST')]
        decisions=[decision(a,'ACCEPTED'),decision(b,'REJECTED'),decision(c,'REJECTED')]
        data=summarize_dimensions(rows,samples,decisions,[],START,END)['store']['lifecycle']
        self.assertEqual(data,{'total':4,'no_initial':1,'finalized':1,'ready_to_mark':1,'incomplete':{'LAB_IN_PROGRESS':1}})
        self.assertEqual(data['total'],data['no_initial']+data['finalized']+data['ready_to_mark']+sum(data['incomplete'].values()))

    def test_latest_dispositions_exclude_prior_sequences_without_requiring_final_flag(self):
        a=receipt('a',0,inspection_status='REJECTED');b=receipt('a',1,inspection_status='ACCEPTED')
        x=receipt('x',0,inspection_status='UNDER_REVIEW')
        data=summarize_dimensions([a,b,x],[sample(a,final=True),sample(b,kind='RETEST'),sample(x,status='COLLECTED')],[decision(a,'REJECTED'),decision(b,'ACCEPTED')],[],START,END)['store']
        latest=data['latest_dispositions']
        self.assertEqual(latest['total'],2)
        self.assertEqual(latest['eligible'],1)
        self.assertEqual(latest['pending'],1)
        self.assertEqual(latest['counts']['ACCEPTED'],1)
        self.assertEqual(latest['counts']['REJECTED'],0)

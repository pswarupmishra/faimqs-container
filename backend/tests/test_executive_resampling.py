import unittest
from datetime import datetime,timedelta
from types import SimpleNamespace as Row
from app.executive_resampling import summarize_resampling

START=datetime(2026,12,1);END=datetime(2027,1,1)
def receipt(identity,sequence,**kw):
    data=dict(id=f'{identity}-{sequence}',material_identity=identity,resample_sequence=sequence,receipt_datetime=START+timedelta(days=sequence),plant_id='p',sms_id='sms',store_id='store',material_id='m',material_name='Ferro Silicon',inspection_status='DRAFT')
    return Row(**(data|kw))
def sample(r,status='RESULTS_APPROVED'):return Row(receipt_id=r.id,sample_status=status)
def decision(r,status):return Row(id=r.id,receipt_id=r.id,disposition=status,decided_at=r.receipt_datetime+timedelta(hours=3))
class ExecutiveResamplingTests(unittest.TestCase):
    def test_batch_denominators_repeat_cycles_outcomes_and_material_breakdown(self):
        a=receipt('a',0);b=[receipt('b',i) for i in range(2)];c=[receipt('c',i) for i in range(3)]
        b[-1].inspection_status='ACCEPTED_WITH_DEVIATION';c[-1].inspection_status='REJECTED'
        result=summarize_resampling([a,*b,*c],[sample(b[-1]),sample(c[-1])],[decision(b[-1],'ACCEPTED_WITH_DEVIATION'),decision(c[-1],'REJECTED')],START,END)['store']
        self.assertEqual(result['mr_count'],3);self.assertEqual(result['cohort_batches'],3);self.assertEqual(result['resampled_batches'],2)
        self.assertAlmostEqual(result['resampling_rate'],200/3)
        self.assertEqual(result['repeat_rate'],50);self.assertEqual(result['avg_cycles'],1.5);self.assertEqual(result['acceptance_rate'],50)
        self.assertEqual(result['outcomes'],dict(accepted=0,deviation=1,conditional=0,rejected=1,pending=0))
        self.assertEqual(result['materials'][0]['resampled_batches'],2)
    def test_latest_unfinished_resample_reopens_batch_and_excludes_outcome_denominator(self):
        chain=[receipt('a',i) for i in range(3)];chain[1].inspection_status='ACCEPTED'
        result=summarize_resampling(chain,[sample(chain[1])],[decision(chain[1],'ACCEPTED')],START,END)['store']
        self.assertEqual(result['outcomes']['pending'],1);self.assertIsNone(result['acceptance_rate'])
    def test_followup_after_period_is_included_but_initial_outside_period_is_not(self):
        a=receipt('a',0);b=receipt('a',1,receipt_datetime=END+timedelta(days=2))
        old=receipt('old',0,receipt_datetime=START-timedelta(days=1));old_followup=receipt('old',1)
        result=summarize_resampling([a,b,old,old_followup],[],[],START,END)['store']
        self.assertEqual(result['cohort_batches'],1);self.assertEqual(result['resampling_rate'],100)
    def test_missing_sequence_and_moved_location_are_excluded(self):
        rows=[receipt('a',0),receipt('a',2),receipt('b',0),receipt('b',1,store_id='other')]
        result=summarize_resampling(rows,[],[],START,END)['store']
        self.assertEqual(result['mr_count'],2);self.assertEqual(result['cohort_batches'],0);self.assertEqual(result['excluded_chains'],2);self.assertIsNone(result['resampling_rate'])
    def test_terminal_status_without_approved_sample_or_matching_decision_stays_pending(self):
        a=receipt('a',0);b=receipt('a',1,inspection_status='ACCEPTED')
        result=summarize_resampling([a,b],[sample(b,'TESTING')],[decision(b,'ACCEPTED')],START,END)['store']
        self.assertIsNone(result['acceptance_rate']);self.assertEqual(result['outcomes']['pending'],1)
    def test_no_resampling_has_zero_rate_but_no_repeat_or_acceptance_denominator(self):
        result=summarize_resampling([receipt('a',0)],[],[],START,END)['store']
        self.assertEqual(result['resampling_rate'],0);self.assertIsNone(result['repeat_rate']);self.assertIsNone(result['avg_cycles']);self.assertIsNone(result['acceptance_rate'])
    def test_location_isolation_and_missing_location(self):
        rows=[receipt('a',0),receipt('b',0,store_id='other'),receipt('b',1,store_id='other'),receipt('c',0,store_id=None)]
        result=summarize_resampling(rows,[],[],START,END)
        self.assertEqual(set(result),{'store','other'});self.assertEqual(result['store']['resampled_batches'],0);self.assertEqual(result['other']['resampled_batches'],1)

    def test_pending_sampling_uses_latest_sequence_once_and_matches_dashboard_statuses(self):
        rows=[receipt('a',0,inspection_status='PENDING_SAMPLING'),
              receipt('b',0,inspection_status='ACCEPTED'),receipt('b',1,inspection_status='SAMPLING_IN_PROGRESS'),
              receipt('c',0,inspection_status='PENDING_SAMPLING'),receipt('c',1,inspection_status='SAMPLE_SENT_TO_LAB'),
              receipt('d',0,inspection_status='DRAFT')]
        result=summarize_resampling(rows,[],[],START,END)['store']
        self.assertEqual(result['mr_count'],4)
        self.assertEqual(result['pending_sampling_count'],2)

    def test_initial_sampling_headlines_exclude_resamples_and_noninitial_samples(self):
        a=receipt('a',0,inspection_status='PENDING_SAMPLING')
        b=receipt('b',0,inspection_status='SAMPLING_IN_PROGRESS')
        c=receipt('c',0,inspection_status='ACCEPTED')
        followup=receipt('c',1,inspection_status='PENDING_SAMPLING')
        old=receipt('old',0,receipt_datetime=START-timedelta(days=1))
        other=receipt('other',0,store_id='other',inspection_status='PENDING_SAMPLING')
        samples=[Row(receipt_id=r.id,sample_type=t) for r,t in [(b,'INITIAL'),(c,'INITIAL'),(followup,'INITIAL'),(b,'CONFIRMATORY'),(old,'INITIAL'),(other,'INITIAL')]]
        result=summarize_resampling([a,b,c,followup,old,other],samples,[],START,END)
        self.assertEqual(result['store']['initial_samples_created'],2)
        self.assertEqual(result['store']['pending_initial_sampling_count'],2)
        self.assertEqual(result['other']['initial_samples_created'],1)
        self.assertEqual(result['other']['pending_initial_sampling_count'],1)

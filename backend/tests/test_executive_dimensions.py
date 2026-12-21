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
    def test_sample_approval_and_final_flag_partition_all_sequences(self):
        a, b = receipt('batch', 0), receipt('batch', 1)
        samples = [sample(a, final=True), sample(a, 'TESTING'),
                   sample(b, kind='RETEST'), sample(b, 'CREATED', kind='RETEST', final=True),
                   sample(b, 'TESTING', kind='RETEST')]
        counts = summarize_dimensions([a,b],samples,[],[],START,END)['store']['samples']
        keys = ['approved_final','approved_not_final','unapproved_final','unapproved_not_final']
        self.assertEqual([counts[k] for k in keys], [1,1,1,2])
        self.assertEqual(sum(counts[k] for k in keys), counts['total'])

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
        self.assertEqual(data['sample_mids']['total'],1)
        self.assertEqual(data['samples']['multi_pass'],2)

    def test_reconciliation_counts_each_mid_once_per_row(self):
        a=receipt('a',0); b=receipt('a',1); c=receipt('b',0); d=receipt('c',0)
        samples=[sample(a),sample(b,kind='RETEST'),sample(b,kind='RETEST'),
                 sample(b,'TESTING',kind='CONFIRMATORY'),sample(c,final=True)]
        data=summarize_dimensions([a,b,c,d],samples,[],[],START,END)['store']
        self.assertEqual(data['sample_mids'],dict(total=2,type_INITIAL=2,type_RETEST=1,
            type_CONFIRMATORY=1,additional=1,approved_final=1,approved_not_final=1,unapproved_not_final=1))
        self.assertEqual(data['samples']['multi_pass'],4)
        self.assertEqual(data['samples']['single_pass'],1)
        self.assertEqual(data['lifecycle']['no_initial'],1)
        keys=('no_initial','single_pass','multi_pass')
        self.assertEqual(sum(data['samples'].get(k,0) for k in keys),data['samples']['total'])
        self.assertEqual(sum(data['lifecycle'][k] for k in keys),data['lifecycle']['total'])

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
        self.assertEqual(data.pop('node_details'), {
            'no_initial': {'PENDING_SAMPLING': 1}, 'finalized': {'ACCEPTED': 1},
            'single_pass:WIP': {}, 'multi_pass:WIP': {'LAB_IN_PROGRESS': 1}})
        self.assertEqual(data.pop('pending_by_stage'),{'ready_to_mark':1})
        links=data.pop('marking_links')
        self.assertEqual(links['single_pass']['ACCEPTED']['marked_final'],1)
        self.assertEqual(links['single_pass']['REJECTED']['pending_final'],1)
        self.assertEqual(links['multi_pass']['WIP']['marking_wip'],1)
        outcomes=data.pop('pass_outcomes')
        self.assertEqual(outcomes['single_pass']['ACCEPTED'],1)
        self.assertEqual(outcomes['single_pass']['REJECTED'],1)
        self.assertEqual(outcomes['multi_pass']['WIP'],1)
        self.assertEqual(data,{'total':4,'single_pass':2,'multi_pass':1,'no_initial':1,'finalized':1,'ready_to_mark':1,'incomplete':{'LAB_IN_PROGRESS':1}})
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

    def test_pass_counts_require_a_sample_and_count_each_mid_once(self):
        first,repeat,third=[receipt('a',i) for i in range(3)]
        def counts(samples):
            return summarize_dimensions([first,repeat,third],samples,[],[],START,END)['store']['lifecycle']
        samples=[sample(first),sample(first)]
        self.assertEqual(counts(samples)['single_pass'],1)
        samples.extend([sample(repeat,kind='RETEST'),sample(third,kind='RETEST')])
        self.assertEqual(counts(samples)['multi_pass'],1)
        self.assertEqual(counts(samples)['single_pass'],0)

    def test_pass_uses_latest_sampled_decision_without_final_flag(self):
        for status in ('ACCEPTED','ACCEPTED_WITH_DEVIATION','CONDITIONALLY_ACCEPTED','REJECTED','ON_HOLD'):
            a=receipt('a',0,inspection_status='REJECTED')
            b=receipt('a',1,inspection_status=status)
            c=receipt('a',2,inspection_status='DRAFT')
            for decisions,expected in [([], 'WIP'), ([decision(b,status)], 'WIP' if status=='ON_HOLD' else status)]:
                data=summarize_dimensions([a,b,c],[sample(a),sample(b,kind='RETEST')],
                    [decision(a,'REJECTED'),*decisions],[],START,END)['store']['lifecycle']
                self.assertEqual(data['pass_outcomes']['multi_pass'][expected],1)

    def test_marking_follows_latest_sampled_sequence_only(self):
        a=receipt('x',0,inspection_status='ACCEPTED')
        b=receipt('x',1,inspection_status='REJECTED')
        for marked in (True,False):
            samples=[sample(a,final=True),sample(b,kind='RETEST',final=marked),sample(b,kind='RETEST')]
            life=summarize_dimensions([a,b],samples,[decision(b,'REJECTED')],[],START,END)['store']['lifecycle']
            link=life['marking_links']['multi_pass']['REJECTED']
            self.assertEqual(link['marked_final' if marked else 'pending_final'],1)
            self.assertEqual(sum(link.values()),1)

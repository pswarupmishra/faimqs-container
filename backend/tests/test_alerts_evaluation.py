import unittest
from datetime import datetime,timedelta
from types import SimpleNamespace
from app.alerts_evaluation import evaluate_series
from app.sqi.engine import RULES

class AlertsEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.config={'window_type':'LAST_SAMPLES','window_n':30,'sample_selection':'FIRST','minimum_samples':25}
        self.rules={k:{'enabled':True,'severity':v[1],'description':v[2]} for k,v in RULES.items()}
        self.rows=[SimpleNamespace(value=75+(-1 if i%2 else 1),date=datetime(2026,1,1)+timedelta(days=i),material_identity=str(i),receipt_no=f'R{i}',sample_no=f'S{i}') for i in range(31)]
        self.rows[-1].value=100
    def test_current_is_excluded_and_enabled_severity_is_used(self):
        self.rules['WE1']['severity']=1
        result=evaluate_series(self.rows,self.config,self.rules)
        self.assertEqual(30,result['baseline_n']);self.assertEqual(75,result['mean'])
        self.assertAlmostEqual(2/1.128,result['sigma'])
        self.assertEqual(1,next(v['severity'] for v in result['violations'] if v['rule']=='WE1'))
        self.assertEqual([100.0],next(v['values'] for v in result['violations'] if v['rule']=='WE1'))
        self.assertEqual(len(result['evidence']),15)
        self.assertEqual(result['evidence'][-1]['value'],100.0)
        self.assertAlmostEqual(result['evidence'][-1]['z'],(100-75)/result['sigma'])
        self.assertEqual(result['evidence'][-1]['receipt_no'],self.rows[-1].receipt_no)
    def test_disabled_rules_are_not_returned(self):
        self.rules['WE1']['enabled']=False
        result=evaluate_series(self.rows,self.config,self.rules)
        self.assertNotIn('WE1',[v['rule'] for v in result['violations']])
        self.assertIn('N1',[v['rule'] for v in result['violations']])
    def test_last_days_window_requires_sufficient_history(self):
        self.config.update(window_type='LAST_DAYS',window_n=10)
        result=evaluate_series(self.rows,self.config,self.rules)
        self.assertEqual(10,result['baseline_n']);self.assertEqual('INSUFFICIENT',result['status'])
        self.assertEqual([],result['violations'])
    def test_all_history_differs_from_last_samples(self):
        old=SimpleNamespace(**vars(self.rows[0]));old.value=50;old.date-=timedelta(days=1);old.material_identity='old'
        rows=[old]+self.rows
        self.assertEqual(75,evaluate_series(rows,self.config,self.rules)['mean'])
        self.config['window_type']='ALL'
        result=evaluate_series(rows,self.config,self.rules)
        self.assertEqual(31,result['baseline_n']);self.assertNotEqual(75,result['mean'])
    def test_dependent_samples_do_not_claim_stability(self):
        self.rows[0].material_identity=self.rows[1].material_identity
        self.assertEqual('DEPENDENT',evaluate_series(self.rows,self.config,self.rules)['status'])
    def test_constant_history_is_not_evaluated(self):
        for r in self.rows[:-1]:r.value=75
        result=evaluate_series(self.rows,self.config,self.rules)
        self.assertEqual('ZERO_VARIATION',result['status'])
        self.assertEqual([],result['violations'])

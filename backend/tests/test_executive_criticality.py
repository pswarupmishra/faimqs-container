import unittest
from unittest.mock import MagicMock,patch
from types import SimpleNamespace as Row
from datetime import datetime,timedelta
from app.alerts_evaluation import location_criticality

class ExecutiveCriticalityTests(unittest.TestCase):
    def test_location_period_distinct_materials_and_overlapping_severities(self):
        start=datetime(2026,12,1);end=datetime(2027,1,1)
        def receipt(i,loc,seq=0,when=start,identity=None):
            return Row(id=i,store_id=loc,plant_id='p',sms_id='s',material_identity=identity or i,resample_sequence=seq,receipt_datetime=when,material_id='m')
        rows=[receipt('a','one'),receipt('b','two'),receipt('old','one',when=start-timedelta(days=1)),receipt('retest','one',seq=1,identity='a')]
        checks=[{'location_id':loc,'material_id':'m','supplier_id':'supplier','attribute_code':'C','attribute_name':'Carbon','violations':[{'severity':s,'rule':str(s),'description':'Rule'} for s in severities]} for loc,severities in [('one',[3,2]),('one',[3]),('two',[1])]]
        db=MagicMock();db.query.return_value.all.side_effect=[rows,[Row(id='m',material_code='FA1',material_name='Ferro Silicon')],[Row(id='supplier',supplier_name='Supplier')]]
        with patch('app.alerts_evaluation.run_evaluation',return_value={'checks':checks,'generated_at':end,'baseline':{}}) as run:
            result=location_criticality(db,start,end)
        self.assertEqual(result['one']['critical'],1)
        self.assertEqual(result['one']['warning'],1)
        self.assertEqual(result['one']['affected'],1)
        self.assertEqual(result['two']['critical'],0)
        self.assertEqual(result['two']['watch'],1)
        args=run.call_args.kwargs
        self.assertEqual(args['cohort_receipt_ids'],{'a','b','retest'})
        self.assertEqual(args['location_scope']['old'],'one')
        self.assertFalse(args['include_history'])
        self.assertEqual(result['one']['classification'][0]['name'],'Ferro Silicon')
        self.assertEqual(result['one']['classification'][0]['severities'],[3,2])
        self.assertEqual(len(result['one']['classification'][0]['checks']),2)

    def test_shared_evaluator_keeps_prior_baseline_and_separates_locations(self):
        from app.alerts_evaluation import run_evaluation
        from app.sqi.engine import RULES
        now=datetime(2026,1,1)
        observations=[Row(receipt_id=i,supplier_id='s',material_id='m',attribute_id='a',date=now+timedelta(days=n)) for n,i in enumerate(['old-one','current-one','future-one','old-two','current-two'])]
        db=MagicMock()
        db.query.return_value.filter.return_value.all.return_value=[('s',)]
        db.query.return_value.all.return_value=[Row(id='a',attribute_code='C',attribute_name='Carbon')]
        rules=[{'id':k,'enabled':True,'severity':v[1],'description':v[2]} for k,v in RULES.items()]
        with patch('app.alerts.get_baseline',return_value={'sample_selection':'FIRST'}),patch('app.alerts.get_rules',return_value={'rules':rules}),patch('app.sqi.data.extract',return_value=observations),patch('app.alerts_evaluation.evaluate_series',return_value={'violations':[]}) as evaluate:
            result=run_evaluation(db,location_scope={'old-one':'one','current-one':'one','future-one':'one','old-two':'two','current-two':'two'},cohort_receipt_ids={'current-one','current-two'},include_history=False)
        self.assertEqual([[r.receipt_id for r in c.args[0]] for c in evaluate.call_args_list],[['old-one','current-one'],['old-two','current-two']])
        self.assertEqual({c['location_id'] for c in result['checks']},{'one','two'})

    def test_endpoint_versions_sparkline_evidence(self):
        from app.executive_resampling import criticality_report
        from datetime import date
        with patch('app.alerts_evaluation.location_criticality',return_value={}) as summary:
            result=criticality_report(date(2026,12,1),date(2026,12,19),MagicMock())
        self.assertEqual(result,{'evidence_version':1,'locations':{}})
        self.assertTrue(summary.called)

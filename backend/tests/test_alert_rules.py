import json
import unittest
from types import SimpleNamespace
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi import HTTPException
from app.database import Base
from app.alerts import AlertRule, RuleChanges, seed_rules, get_rules, save_rules

class AlertRulesTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine('sqlite:///:memory:')
        Base.metadata.create_all(self.engine)
        self.sessions=sessionmaker(bind=self.engine)
        self.db=self.sessions(); seed_rules(self.db)
        self.request=SimpleNamespace(state=SimpleNamespace(user=SimpleNamespace(username='tester',group=SimpleNamespace(page_permissions_json=json.dumps(['config'])))))
    def tearDown(self):
        self.db.close(); self.engine.dispose()
    def payload(self):
        return {'rules':[{'id':r['id'],'severity':r['severity'],'enabled':r['enabled']} for r in get_rules(self.db)['rules']]}
    def test_catalog_and_persistence_survive_reseed(self):
        self.assertEqual(12,len(get_rules(self.db)['rules']))
        data=self.payload();data['rules'][0].update(severity=1,enabled=False)
        save_rules(RuleChanges(**data),self.request,self.db)
        self.db.close();self.db=self.sessions();seed_rules(self.db)
        row=self.db.get(AlertRule,'WE1')
        self.assertEqual((1,False,'tester'),(row.severity,row.enabled,row.updated_by))
        self.assertEqual('One point beyond 3 sigma',row.description)
    def test_duplicate_rule_rejected_without_partial_write(self):
        data=self.payload();data['rules'][1]=data['rules'][0].copy()
        with self.assertRaises(HTTPException):save_rules(RuleChanges(**data),self.request,self.db)
        self.assertEqual(3,self.db.get(AlertRule,'WE1').severity)
    def test_save_requires_configuration_permission(self):
        self.request.state.user.group.page_permissions_json='["dashboard"]'
        with self.assertRaises(HTTPException) as error:save_rules(RuleChanges(**self.payload()),self.request,self.db)
        self.assertEqual(403,error.exception.status_code)

class AlertBaselineTests(AlertRulesTests):
    def test_shared_baseline_persistence_and_normalization(self):
        from app.alerts import BaselineInput, save_baseline, get_baseline
        save_baseline(BaselineInput(window_type='LAST_DAYS',window_n=90,sample_selection='FINAL',minimum_samples=25),self.request,self.db)
        self.db.close();self.db=self.sessions();seed_rules(self.db)
        config=get_baseline(self.db)
        self.assertEqual(('LAST_DAYS',90,'FINAL'),(config['window_type'],config['window_n'],config['sample_selection']))
        save_baseline(BaselineInput(window_type='ALL',window_n=30,sample_selection='FIRST'),self.request,self.db)
        self.assertIsNone(get_baseline(self.db)['window_n'])
    def test_window_validation(self):
        from pydantic import ValidationError
        from app.alerts import BaselineInput
        for payload in ({'window_type':'LAST_SAMPLES','window_n':20,'sample_selection':'FIRST'}, {'window_type':'LAST_DAYS','sample_selection':'LAST'}, {'window_type':'ALL','sample_selection':'UNKNOWN'}):
            with self.assertRaises(ValidationError):BaselineInput(**payload)
    def test_baseline_save_requires_permission(self):
        from app.alerts import BaselineInput,save_baseline
        self.request.state.user.group.page_permissions_json='["dashboard"]'
        with self.assertRaises(HTTPException):save_baseline(BaselineInput(window_type='ALL',sample_selection='FIRST'),self.request,self.db)

    def test_all_samples_policy_is_persisted(self):
        from app.alerts import BaselineInput,save_baseline,get_baseline
        save_baseline(BaselineInput(window_type='ALL',sample_selection='ALL'),self.request,self.db)
        self.db.close();self.db=self.sessions();seed_rules(self.db)
        self.assertEqual('ALL',get_baseline(self.db)['sample_selection'])

import copy,json,unittest
from types import SimpleNamespace
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from fastapi import HTTPException
from pydantic import ValidationError
from app.models import WorkflowDefinition,WorkflowDefinitionVersion
from app.workflow_configuration import defaults,seed_workflow,read_workflow,save_workflow,WorkflowInput

class WorkflowConfigurationTests(unittest.TestCase):
 def setUp(self):
  self.engine=create_engine('sqlite://');WorkflowDefinition.__table__.create(self.engine);WorkflowDefinitionVersion.__table__.create(self.engine)
  self.db=Session(self.engine);seed_workflow(self.db)
  self.request=SimpleNamespace(state=SimpleNamespace(user=SimpleNamespace(username='admin',group=SimpleNamespace(page_permissions_json='["config"]'))))
 def tearDown(self):self.db.close();self.engine.dispose()
 def test_existing_flow_seed_is_idempotent(self):
  seed_workflow(self.db);data=read_workflow(self.db)
  self.assertEqual(17,len(data['nodes']));self.assertEqual(18,len(data['edges']));self.assertTrue(data['resampling_enabled'])
  self.assertEqual(1,self.db.query(WorkflowDefinitionVersion).count())
 def test_saves_version_and_rejects_stale_overwrite(self):
  data=read_workflow(self.db);data['nodes'][0]['data']['label']='Register incoming lot';data['resampling_enabled']=False
  payload=WorkflowInput.model_validate(data)
  result=save_workflow(payload,self.request,self.db)
  self.assertEqual(2,result['version']);self.assertFalse(result['resampling_enabled']);self.assertEqual('admin',result['updated_by'])
  self.assertEqual('Receipt created',json.loads(self.db.query(WorkflowDefinitionVersion).filter_by(version=1).one().snapshot_json)['nodes'][0]['data']['label'])
  with self.assertRaises(HTTPException):save_workflow(payload,self.request,self.db)
 def test_rejects_bypassing_quality_approval(self):
  data=read_workflow(self.db);data['edges'][0]['target']='11'
  with self.assertRaises(ValidationError):WorkflowInput.model_validate(data)
 def test_configuration_permission_required(self):
  request=SimpleNamespace(state=SimpleNamespace(user=SimpleNamespace(group=SimpleNamespace(page_permissions_json='["receipts"]'))))
  with self.assertRaises(HTTPException):save_workflow(WorkflowInput.model_validate(read_workflow(self.db)),request,self.db)

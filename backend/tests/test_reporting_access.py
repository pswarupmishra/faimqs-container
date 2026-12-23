import json,unittest
from datetime import datetime,timedelta
from types import SimpleNamespace as Row
from unittest.mock import patch
from sqlalchemy import create_engine,event
from sqlalchemy.orm import sessionmaker
from fastapi import HTTPException
from app.database import Base
from app.models import AppUser,UserGroup,AuthSession,ReportingTicket,ReportingSession
from app.reporting.api import launch,redeem,validate,Token,digest,status,require_service

class ReportingAccessTests(unittest.TestCase):
 def setUp(self):
  self.engine=create_engine('sqlite://')
  @event.listens_for(self.engine,'connect')
  def fk(connection,_):connection.execute('PRAGMA foreign_keys=ON')
  for table in (UserGroup.__table__,AppUser.__table__,AuthSession.__table__,ReportingTicket.__table__,ReportingSession.__table__):table.create(self.engine)
  self.db=sessionmaker(bind=self.engine)();group=UserGroup(group_name='Authors',page_permissions_json='["report"]');self.db.add(group);self.db.flush()
  user=AppUser(is_master=True,username='author',display_name='Author',password_hash='test',group_id=group.id);self.db.add(user);self.db.flush();self.user=user
  self.auth=AuthSession(user_id=user.id,token_hash=digest('app-token'),expires_at=datetime.utcnow()+timedelta(hours=1));self.db.add(self.auth);self.db.commit()
  self.state=patch('app.reporting.provision.STATE',{'ready':True,'message':'ready','source_uri':'postgresql://reader:secret@host/db','fingerprint':'abc'});self.state.start()
 def tearDown(self):self.state.stop();self.db.close();self.engine.dispose()
 def open(self):return launch(Row(headers={'authorization':'Bearer app-token'}),self.db)['ticket']
 def test_handoff_is_single_use_and_reader_connection_is_internal_only(self):
  ticket=self.open();self.assertNotIn('source_uri',status())
  result=redeem(Token(token=ticket),self.db)
  self.assertEqual(result['username'],'author')
  self.assertEqual(validate(Token(token=result['session_token']),self.db)['id'],self.user.id)
  with self.assertRaises(HTTPException):redeem(Token(token=ticket),self.db)
 def test_location_restriction_revokes_global_access(self):
  result=redeem(Token(token=self.open()),self.db)
  self.user.is_master=False
  self.db.commit()
  with self.assertRaises(HTTPException):validate(Token(token=result['session_token']),self.db)
  with self.assertRaises(HTTPException):self.open()
 def test_expired_ticket_is_rejected(self):
  ticket=self.open();self.db.get(ReportingTicket,digest(ticket)).expires_at=datetime.utcnow()-timedelta(seconds=1);self.db.commit()
  with self.assertRaises(HTTPException):redeem(Token(token=ticket),self.db)
 def test_permission_removed_revokes_live_workbook(self):
  result=redeem(Token(token=self.open()),self.db)
  self.user.group.page_permissions_json='[]';self.db.commit()
  with self.assertRaises(HTTPException):validate(Token(token=result['session_token']),self.db)
 def test_logout_cascades_and_revokes_workbook(self):
  result=redeem(Token(token=self.open()),self.db)
  self.db.delete(self.auth);self.db.commit()
  self.assertEqual(self.db.query(ReportingSession).count(),0)
  with self.assertRaises(HTTPException):validate(Token(token=result['session_token']),self.db)
 def test_disabled_user_cannot_redeem(self):
  ticket=self.open();self.user.active=False;self.db.commit()
  with self.assertRaises(HTTPException):redeem(Token(token=ticket),self.db)
 def test_internal_endpoints_require_service_key(self):
  with patch('app.reporting.provision.enabled',return_value=True),patch('app.reporting.provision.service_key',return_value='server-secret'):
   with self.assertRaises(HTTPException):require_service(Row(headers={}))
   require_service(Row(headers={'x-faiqm-reporting-key':'server-secret'}))

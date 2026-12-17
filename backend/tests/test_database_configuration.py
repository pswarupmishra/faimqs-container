import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Row
from unittest.mock import patch,MagicMock
from fastapi import HTTPException
from app.database_settings import save_settings,read_settings,configured_url,public_url,pg_url
from app.database_configuration import Connection,candidate,check_connection,administrator,status

class DatabaseConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/'state/database.json'
        self.env=patch.dict(os.environ,{'FAIMQS_DATABASE_CONFIG_FILE':str(self.path),'DATABASE_URL':'postgresql://default:private@db:5432/faimqs'})
        self.env.start()
    def tearDown(self):self.env.stop();self.temp.cleanup()
    def external(self):return Connection(mode='external',host='pg.example.com',database='quality',username='app',password='p@ss:/?#')
    def test_default_and_external_restart_selection(self):
        self.assertEqual(configured_url().host,'db')
        save_settings(candidate(self.external()))
        url=configured_url()
        self.assertEqual(url.host,'pg.example.com')
        self.assertEqual(url.password,'p@ss:/?#')
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode),0o600)
        self.assertEqual(read_settings()['database'],'quality')
        save_settings({'mode':'managed'})
        self.assertEqual(configured_url().host,'db')
    def test_runtime_disallows_sqlite(self):
        with self.assertRaises(ValueError):pg_url('sqlite:///data.db')
    def test_saved_password_retained_only_for_same_target(self):
        save_settings(candidate(self.external()))
        payload=self.external();payload.password=None
        self.assertEqual(candidate(payload)['password'],'p@ss:/?#')
        payload.host='other.example.com'
        with self.assertRaises(HTTPException):candidate(payload)
    def test_public_status_never_returns_password(self):
        save_settings(candidate(self.external()))
        active=MagicMock(url=pg_url(os.environ['DATABASE_URL']))
        with patch('app.database_configuration.get_engine',return_value=active):result=status()
        self.assertTrue(result['restart_required'])
        self.assertNotIn('password',result['saved'])
        self.assertNotIn('private',json.dumps(result))
        self.assertNotIn('p@ss',json.dumps(result))
        self.assertEqual(public_url(configured_url())['database'],'quality')
    def test_requires_administrator(self):
        with self.assertRaises(HTTPException):administrator(Row(state=Row(user=Row(is_master=False,group=Row(group_name='Lab')))))
        user=Row(is_master=True,username='admin')
        self.assertIs(administrator(Row(state=Row(user=user))),user)
    def test_driver_error_is_sanitized(self):
        engine=MagicMock();engine.connect.side_effect=RuntimeError('password=p@ss:/?#')
        with patch('app.database_configuration.create_engine',return_value=engine):
            with self.assertRaises(HTTPException) as error:check_connection(candidate(self.external()))
        self.assertNotIn('p@ss',error.exception.detail)
        engine.dispose.assert_called_once()
    def test_no_query_or_url_in_host(self):
        payload=self.external();payload.host='postgresql://server:5432/db'
        with self.assertRaises(HTTPException):candidate(payload)

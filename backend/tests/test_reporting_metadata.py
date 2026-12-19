import unittest
from sqlalchemy.engine import URL,make_url
from app.reporting.metadata import provision_metadata
class Result:
    def __init__(self,value):self.value=value
    def first(self):return self.value
    def scalar(self):return self.value
class Connection:
    def __init__(self,flags=None,wrong_owner=False):
        from sqlalchemy.dialects.postgresql import dialect
        self.dialect=dialect();self.flags=flags;self.wrong_owner=wrong_owner;self.statements=[];self.role=None
    def execute(self,statement,params=None):
        query=str(statement);self.statements.append(query)
        if 'FROM pg_roles' in query:self.role=params['role'];return Result(self.flags)
        if 'pg_get_userbyid' in query:return Result('unrelated' if self.wrong_owner else self.role)
        return Result(None)
class ReportingMetadataTests(unittest.TestCase):
    def test_metadata_uses_same_database_and_restricted_schema(self):
        connection=Connection();url=URL.create('postgresql+psycopg',username='app',password='example',host='host',port=5432,database='selected')
        result=make_url(provision_metadata(connection,url,'metadata-only'))
        self.assertEqual(result.database,url.database);self.assertEqual(result.host,url.host)
        self.assertNotEqual(result.username,url.username)
        self.assertEqual(result.query['options'],'-c search_path=faiqm_superset -c statement_timeout=180000')
        statements='\n'.join(connection.statements)
        self.assertIn('NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS',statements)
        self.assertIn('REVOKE ALL ON SCHEMA faiqm_superset FROM PUBLIC',statements)
        self.assertNotIn('GRANT SELECT ON',statements)
    def test_privileged_role_and_unrelated_schema_owner_are_rejected(self):
        url=URL.create('postgresql+psycopg',database='selected')
        with self.assertRaises(RuntimeError):provision_metadata(Connection((True,False,False,False)),url,'example')
        with self.assertRaises(RuntimeError):provision_metadata(Connection(wrong_owner=True),url,'example')

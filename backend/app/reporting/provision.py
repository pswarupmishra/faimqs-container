"""Separate curated-data reader and schema-isolated metadata roles for Superset."""
import hashlib,json,os,secrets,tempfile
from pathlib import Path
from sqlalchemy import create_engine,text
from sqlalchemy.engine import make_url
from ..database import get_engine

STATE={'ready':False,'message':'Native Superset is not enabled in this runtime.'}

def enabled():return os.getenv('FAIMQS_REPORTING_ENABLED','0')=='1'
def private_path():return Path(os.getenv('FAIMQS_REPORTING_PRIVATE_FILE',str(Path(__file__).resolve().parents[2]/'.runtime/reporting-private.json')))
def shared_path():return Path(os.getenv('FAIMQS_REPORTING_SHARED_FILE',str(Path(__file__).resolve().parents[2]/'.runtime/reporting/shared.json')))

def write_file(path,data,shared=False):
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o750)
    gid=os.getenv('FAIMQS_REPORTING_GID')
    if shared and gid:os.chown(path.parent,-1,int(gid));os.chmod(path.parent,0o750)
    fd,temp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'w') as out:
            os.fchmod(out.fileno(),0o640 if shared and gid else 0o600)
            if shared and gid:os.fchown(out.fileno(),-1,int(gid))
            json.dump(data,out);out.flush();os.fsync(out.fileno())
        os.replace(temp,path)
    finally:
        if os.path.exists(temp):os.unlink(temp)

def secrets_state():
    path=private_path()
    if path.exists():
        data=json.loads(path.read_text())
        if 'metadata_password' not in data:
            data['metadata_password']=secrets.token_urlsafe(48);write_file(path,data)
        return data
    data={key:secrets.token_urlsafe(48) for key in ('reader_password','service_key','superset_secret','metadata_password')}
    write_file(path,data);return data

def provision():
    global STATE
    if not enabled():return
    keys=secrets_state()
    shared=json.loads(shared_path().read_text()) if shared_path().exists() else {}
    shared.update({'service_key':keys['service_key'],'superset_secret':keys['superset_secret']})
    engine=get_engine();url=engine.url
    if shared.get('metadata_uri'):
        metadata=make_url(shared['metadata_uri'])
        if (metadata.host,metadata.port,metadata.database)!=(url.host,url.port,url.database):shared.pop('metadata_uri')
    shared.pop('source_uri',None)
    write_file(shared_path(),shared,True)
    fingerprint=hashlib.sha256(str((url.host,url.port,url.database,url.username)).encode()).hexdigest()[:16]
    role=os.getenv('FAIMQS_REPORTING_DB_USER') or 'faiqm_reader_'+fingerprint
    password=os.getenv('FAIMQS_REPORTING_DB_PASSWORD') or keys['reader_password']
    quote=engine.dialect.identifier_preparer.quote
    try:
        with engine.begin() as connection:
            # Reporting is optional: a maintenance transaction must not block API login.
            connection.execute(text("SET LOCAL lock_timeout = '3s'"))
            connection.execute(text('CREATE SCHEMA IF NOT EXISTS faiqm_reporting'))
            connection.execute(text('CREATE INDEX IF NOT EXISTS ix_reporting_disposition_receipt ON public.quality_dispositions (receipt_id,decided_at)'))
            connection.execute(text('CREATE INDEX IF NOT EXISTS ix_reporting_sample_stage ON public.receipt_workflow_log (sample_id,stage)'))
            connection.execute(text('CREATE INDEX IF NOT EXISTS ix_reporting_receipt_stage ON public.receipt_workflow_log (receipt_id,stage)'))
            connection.execute(text(Path(__file__).with_name('sample_view.sql').read_text()))
            found=connection.execute(text('SELECT rolsuper,rolcreaterole,rolcreatedb,rolbypassrls FROM pg_roles WHERE rolname=:role'),{'role':role}).first()
            if not found:
                if os.getenv('FAIMQS_REPORTING_DB_USER'):raise RuntimeError('Preprovisioned reporting role missing')
                escaped=password.replace("'","''")
                connection.execute(text(f"CREATE ROLE {quote(role)} LOGIN PASSWORD '{escaped}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS"))
            elif any(found):raise RuntimeError('Reporting role must not have privileged attributes')
            if connection.execute(text('SELECT 1 FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member WHERE r.rolname=:role LIMIT 1'),{'role':role}).first():raise RuntimeError('Reporting role must not inherit other roles')
            connection.execute(text(f'GRANT CONNECT ON DATABASE {quote(url.database)} TO {quote(role)}'))
            connection.execute(text(f'GRANT USAGE ON SCHEMA faiqm_reporting TO {quote(role)}'))
            connection.execute(text(f'GRANT SELECT ON faiqm_reporting.sample_results TO {quote(role)}'))
            # Reject broad grants, including privileges inherited through PUBLIC.
            excess=connection.execute(text("SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname !~ '^pg_' AND n.nspname<>'information_schema' AND c.relkind IN ('r','v','m','f','p') AND NOT (n.nspname='faiqm_reporting' AND c.relname='sample_results') AND has_table_privilege(:role,c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') LIMIT 1"),{'role':role}).first()
            if excess:raise RuntimeError('Reporting role has access outside the curated view')
            if connection.execute(text("SELECT 1 FROM pg_namespace n WHERE n.nspname !~ '^pg_' AND n.nspname<>'information_schema' AND has_schema_privilege(:role,n.oid,'CREATE') LIMIT 1"),{'role':role}).first():raise RuntimeError('Reporting role must not create objects')
            if connection.execute(text("SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE p.prosecdef AND n.nspname !~ '^pg_' AND n.nspname<>'information_schema' AND has_function_privilege(:role,p.oid,'EXECUTE') LIMIT 1"),{'role':role}).first():raise RuntimeError('Reporting role must not execute custom security-definer functions')
        from .metadata import provision_metadata
        with engine.begin() as connection:
            connection.execute(text("SET LOCAL lock_timeout = '3s'"))
            metadata_uri=provision_metadata(connection,url,keys['metadata_password'])
        reader_url=url.set(drivername='postgresql+psycopg2',username=role,password=password,query={**url.query,'options':'-c default_transaction_read_only=on -c statement_timeout=60000'})
        # Backend uses psycopg3; Superset uses its own psycopg2 installation.
        test_engine=create_engine(reader_url.set(drivername='postgresql+psycopg'))
        try:
            with test_engine.connect() as connection:connection.execute(text('SELECT sample_id FROM faiqm_reporting.sample_results LIMIT 1'))
        finally:test_engine.dispose()
        shared.update({'metadata_uri':metadata_uri,'source_uri':reader_url.render_as_string(hide_password=False)})
        write_file(shared_path(),shared,True)
        STATE={'ready':True,'message':'Sample dataset is ready.','source_uri':reader_url.render_as_string(hide_password=False),'fingerprint':fingerprint,'host':url.host,'database':url.database}
    except Exception:
        # Never leak SQL or role credentials to the browser/logs.
        STATE={'ready':False,'message':'Reporting dataset provisioning failed. An administrator must grant the dedicated reporting role access to the curated view; see the Superset deployment guide.'}

def service_key():return secrets_state()['service_key']

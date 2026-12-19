"""Superset metadata lives in an isolated schema in the active application DB."""
import hashlib
from sqlalchemy import text
SCHEMA='faiqm_superset'

def provision_metadata(connection,url,password):
    fingerprint=hashlib.sha256(str((url.host,url.port,url.database,url.username)).encode()).hexdigest()[:16]
    role='faiqm_superset_'+fingerprint
    quote=connection.dialect.identifier_preparer.quote
    found=connection.execute(text('SELECT rolsuper,rolcreaterole,rolcreatedb,rolbypassrls FROM pg_roles WHERE rolname=:role'),{'role':role}).first()
    if not found:
        escaped=password.replace("'","''")
        connection.execute(text(f"CREATE ROLE {quote(role)} LOGIN PASSWORD '{escaped}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS"))
    elif any(found):raise RuntimeError('Superset metadata role must not have privileged attributes')
    connection.execute(text(f'GRANT CONNECT ON DATABASE {quote(url.database)} TO {quote(role)}'))
    connection.execute(text(f'CREATE SCHEMA IF NOT EXISTS {SCHEMA} AUTHORIZATION {quote(role)}'))
    owner=connection.execute(text('SELECT pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname=:schema'),{'schema':SCHEMA}).scalar()
    if owner!=role:raise RuntimeError('Superset schema must be owned by its dedicated metadata role')
    connection.execute(text(f'REVOKE ALL ON SCHEMA {SCHEMA} FROM PUBLIC'))
    return url.set(drivername='postgresql+psycopg2',username=role,password=password,query={**url.query,'options':f'-c search_path={SCHEMA} -c statement_timeout=180000'}).render_as_string(hide_password=False)

"""Persistent database selection, independent of the database being selected."""
import json
import os
import tempfile
from pathlib import Path
from sqlalchemy.engine import URL,make_url


def settings_path():
    return Path(os.getenv('FAIMQS_DATABASE_CONFIG_FILE',str(Path(__file__).resolve().parents[1]/'.runtime/database.json')))


def read_settings():
    path=settings_path()
    return json.loads(path.read_text()) if path.exists() else {'mode':'managed'}


def pg_url(value):
    url=make_url(value)
    if url.drivername in ('postgres','postgresql'):url=url.set(drivername='postgresql+psycopg')
    if url.drivername!='postgresql+psycopg':raise ValueError('Only PostgreSQL is supported for application data.')
    return url


def external_url(settings):
    query={'sslmode':settings.get('sslmode','prefer'),'connect_timeout':'5'}
    return URL.create('postgresql+psycopg',username=settings['username'],password=settings.get('password',''),host=settings['host'],port=settings['port'],database=settings['database'],query=query)


def configured_url():
    settings=read_settings()
    if settings.get('mode')=='external':return external_url(settings)
    value=os.getenv('DATABASE_URL')
    if not value:raise RuntimeError('Set DATABASE_URL before starting FA-IQM.')
    return pg_url(value)


def public_url(url):
    # Explicit allowlist: never expose passwords or arbitrary connection query parameters.
    return {'host':url.host,'port':url.port or 5432,'database':url.database,'username':url.username,'sslmode':url.query.get('sslmode','prefer')}


def save_settings(settings):
    path=settings_path();path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd,temp=tempfile.mkstemp(prefix='.database-',dir=path.parent)
    try:
        with os.fdopen(fd,'w') as output:
            os.fchmod(output.fileno(),0o600)
            json.dump(settings,output)
            output.flush();os.fsync(output.fileno())
        os.replace(temp,path)
    finally:
        if os.path.exists(temp):os.unlink(temp)

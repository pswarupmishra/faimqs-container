"""Administrator-only connection testing and durable, restart-bound selection."""
from datetime import datetime,timezone
from fastapi import APIRouter,Depends,HTTPException,Request
from pydantic import BaseModel,Field,ConfigDict
from typing import Literal
from sqlalchemy import create_engine,text
from .database import get_engine
from .database_settings import read_settings,save_settings,external_url,configured_url,public_url,pg_url
import os


def administrator(request:Request):
    user=getattr(request.state,'user',None)
    if not user or not (user.is_master or user.group.group_name=='Administrators'):
        raise HTTPException(403,'Database configuration requires an administrator.')
    return user


class Connection(BaseModel):
    model_config=ConfigDict(extra='forbid')
    mode:Literal['managed','external']='external'
    host:str=Field(default='',max_length=253)
    port:int=Field(default=5432,ge=1,le=65535)
    database:str=Field(default='',max_length=128)
    username:str=Field(default='',max_length=128)
    password:str|None=Field(default=None,max_length=4096)
    sslmode:Literal['disable','allow','prefer','require','verify-ca','verify-full']='prefer'


def candidate(payload):
    if payload.mode=='managed':return {'mode':'managed'}
    data=payload.model_dump()
    for key in ('host','database','username'):
        data[key]=data[key].strip()
        if not data[key] or any(ord(c)<32 for c in data[key]):raise HTTPException(422,f'A valid {key} is required.')
    if '/' in data['host'] or ':' in data['host'] and not all(c in '0123456789abcdefABCDEF:' for c in data['host']):
        raise HTTPException(422,'Enter a hostname or IP address without a URL or port.')
    old=read_settings()
    if data['password'] is None:
        if old.get('mode')=='external' and all(data[k]==old.get(k) for k in ('host','port','database','username')):data['password']=old.get('password','')
        else:raise HTTPException(422,'Enter the database password for this connection.')
    return data


def check_connection(settings):
    url=external_url(settings) if settings['mode']=='external' else pg_url(os.environ['DATABASE_URL'])
    engine=create_engine(url,pool_pre_ping=True,connect_args={'connect_timeout':5})
    try:
        with engine.connect() as connection:
            connection.execute(text('SELECT 1'))
        return {'ok':True,'message':'PostgreSQL connection successful. Schema creation and application access are validated on restart.'}
    except Exception:
        # Driver messages can include credentials or server details. Do not return them.
        raise HTTPException(400,'Connection failed. Check host, network access, database, credentials and TLS settings.')
    finally:engine.dispose()


router=APIRouter(prefix='/api/v1/config/database',tags=['Database configuration'],dependencies=[Depends(administrator)])

@router.get('')
def status():
    saved=read_settings();active=get_engine().url;planned=configured_url()
    public={k:v for k,v in saved.items() if k in {'mode','host','port','database','username','sslmode','saved_at','saved_by'}}
    return {'saved':public,'password_saved':bool(saved.get('password')),'active':public_url(active),'restart_required':active!=planned,'storage':'PostgreSQL only. Docker default: postgres_data named volume. Connection settings: persistent backend volume.'}

@router.post('/test')
def test(payload:Connection):return check_connection(candidate(payload))

@router.put('')
def save(payload:Connection,user=Depends(administrator)):
    settings=candidate(payload)
    check_connection(settings)
    settings.update(saved_by=user.username,saved_at=datetime.now(timezone.utc).isoformat())
    save_settings(settings)
    return {'ok':True,'message':'Database selection saved. Restart the backend to apply it; Superset automatically initializes its schema and reconnects when reporting is enabled. Existing records are not copied. Sign in to the selected database after restart.'}

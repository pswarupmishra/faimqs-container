"""Admin-only proxy to the isolated Superset content reset service."""
import json,os
from urllib.request import Request as UrlRequest,urlopen
from urllib.error import HTTPError,URLError
from fastapi import APIRouter,Request,HTTPException
from pydantic import BaseModel
from . import provision

router=APIRouter(prefix='/api/v1/config/superset-demo',tags=['Superset demonstration'])


def admin(request):
    user=getattr(request.state,'user',None)
    if not user or (not user.is_master and not {'config','config:data'}.intersection(json.loads(user.group.page_permissions_json or '[]'))):
        raise HTTPException(403,'Configuration administrator access required')
    return user


def invoke(method,actor=None):
    if not provision.enabled() or not provision.STATE.get('ready'):
        raise HTTPException(503,'Superset reporting must be enabled and ready before creating the demo.')
    url=os.getenv('FAIMQS_SUPERSET_INTERNAL_URL','http://superset:8088').rstrip('/')+'/faiqm/demo'
    body=json.dumps({'actor':actor}).encode() if method=='POST' else None
    request=UrlRequest(url,data=body,method=method,headers={'Content-Type':'application/json','X-FAIQM-Reporting-Key':provision.service_key()})
    try:
        with urlopen(request,timeout=180) as response:return json.load(response)
    except (HTTPError,URLError,TimeoutError,ValueError):
        raise HTTPException(503,'Superset demo service unavailable. Check that Superset has the latest deployment and is healthy. No success was recorded; refresh the status before retrying.')


class Confirmation(BaseModel):
    replace_all_content:bool=False


@router.get('')
def status(request:Request):
    admin(request)
    return invoke('GET')


@router.post('')
def create(request:Request,payload:Confirmation):
    user=admin(request)
    if not payload.replace_all_content:raise HTTPException(400,'Confirm replacement of all Superset reporting content.')
    return invoke('POST',user.username)

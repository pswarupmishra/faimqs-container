import hashlib,hmac,json,os,secrets
from datetime import datetime,timedelta
from fastapi import APIRouter,Depends,HTTPException,Request
from pydantic import BaseModel,Field
from sqlalchemy.orm import Session,joinedload
from ..database import get_db
from ..models import ReportingTicket,ReportingSession,AuthSession,AppUser
from . import provision as source

router=APIRouter(prefix='/api/v1/reports/self-service',tags=['Self Service Reporting'])
def digest(value):return hashlib.sha256(value.encode()).hexdigest()

def require_service(request:Request):
    if not source.enabled() or not hmac.compare_digest(request.headers.get('x-faiqm-reporting-key',''),source.service_key()):raise HTTPException(403,'Reporting service authentication required')

@router.get('/status')
def status():
    return {'enabled':source.enabled(),'ready':source.STATE['ready'],'message':source.STATE['message'],'dataset':'FAIQM · Entire sample history','grain':'One row per sample and specification attribute; use COUNT(DISTINCT sample_id) for sample counts.','public_url':os.getenv('SUPERSET_PUBLIC_URL',''),'port':int(os.getenv('SUPERSET_PUBLIC_PORT','8088'))}

@router.post('/launch')
def launch(request:Request,db:Session=Depends(get_db)):
    if not source.STATE['ready']:raise HTTPException(503,source.STATE['message'])
    token=request.headers.get('authorization','')[7:]
    auth=db.query(AuthSession).filter(AuthSession.token_hash==digest(token),AuthSession.expires_at>datetime.utcnow()).first()
    if not auth:raise HTTPException(401,'Sign in to FAIQM again')
    if not auth.user.is_master:
        raise HTTPException(403, 'Self-service reporting requires unrestricted location access')
    db.query(ReportingTicket).filter(ReportingTicket.expires_at<datetime.utcnow()).delete(synchronize_session=False)
    db.query(ReportingSession).filter(ReportingSession.expires_at<datetime.utcnow()).delete(synchronize_session=False)
    ticket=secrets.token_urlsafe(48)
    db.add(ReportingTicket(token_hash=digest(ticket),auth_session_id=auth.id,expires_at=datetime.utcnow()+timedelta(seconds=45)));db.commit()
    return {'ticket':ticket,'public_url':os.getenv('SUPERSET_PUBLIC_URL',''),'port':int(os.getenv('SUPERSET_PUBLIC_PORT','8088'))}

class Token(BaseModel):token:str=Field(min_length=16,max_length=256)

def authorized_session(db,id):
    auth=db.query(AuthSession).options(joinedload(AuthSession.user).joinedload(AppUser.group)).filter(AuthSession.id==id,AuthSession.expires_at>datetime.utcnow()).first()
    if not auth or not auth.user.is_master or not auth.user.active or not {'report','report:self-service'}.intersection(json.loads(auth.user.group.page_permissions_json or '[]')):raise HTTPException(403,'FAIQM reporting access expired or was revoked')
    return auth

def identity(auth):return {'id':auth.user.id,'username':auth.user.username,'display_name':auth.user.display_name}

@router.post('/redeem',dependencies=[Depends(require_service)])
def redeem(payload:Token,db:Session=Depends(get_db)):
    ticket=db.query(ReportingTicket).filter(ReportingTicket.token_hash==digest(payload.token)).with_for_update().first()
    if not ticket or ticket.consumed or ticket.expires_at<datetime.utcnow():raise HTTPException(403,'Reporting launch expired; reopen from FAIQM')
    auth=authorized_session(db,ticket.auth_session_id);ticket.consumed=True
    token=secrets.token_urlsafe(48)
    db.add(ReportingSession(token_hash=digest(token),auth_session_id=auth.id,expires_at=auth.expires_at));db.commit()
    return {**identity(auth),'session_token':token,**connection()}

@router.post('/validate',dependencies=[Depends(require_service)])
def validate(payload:Token,db:Session=Depends(get_db)):
    session=db.query(ReportingSession).filter(ReportingSession.token_hash==digest(payload.token),ReportingSession.expires_at>datetime.utcnow()).first()
    if not session:raise HTTPException(403,'Reopen Self Service Reporting from FAIQM')
    return {**identity(authorized_session(db,session.auth_session_id)),**connection()}

def connection():
    if not source.STATE['ready']:raise HTTPException(503,source.STATE['message'])
    return {key:source.STATE[key] for key in ('source_uri','fingerprint')}

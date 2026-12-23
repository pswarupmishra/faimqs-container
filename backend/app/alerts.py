"""Persisted rule configuration reserved for the Alerts Dashboard."""
import json
from uuid import uuid4
from fastapi.encoders import jsonable_encoder
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel, Field, model_validator
from typing import Literal
from sqlalchemy import inspect, text
from .date_scope import DateBasis
from sqlalchemy import Column, String, Integer, Boolean, DateTime, JSON
from sqlalchemy.orm import Session
from .database import Base, get_db, SessionLocal
from .sqi.engine import RULES

class AlertRule(Base):
    __tablename__ = 'alerts_dashboard_rules'
    id = Column(String, primary_key=True)
    family = Column(String, nullable=False)
    description = Column(String, nullable=False)
    window = Column(Integer, nullable=False)
    severity = Column(Integer, nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)
    updated_by = Column(String)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)

class AlertBaselineConfig(Base):
    __tablename__ = 'alerts_dashboard_baseline_config'
    id = Column(String, primary_key=True, default='global')
    date_basis = Column(String, nullable=False, default="mr", server_default="mr")
    window_type = Column(String, nullable=False, default='LAST_SAMPLES')
    window_n = Column(Integer, nullable=True, default=30)
    sample_selection = Column(String, nullable=False, default='FIRST')
    minimum_samples = Column(Integer, nullable=False, default=25)
    updated_by = Column(String)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)

class AlertConfigurationChange(Base):
    __tablename__ = 'alerts_configuration_changes'
    id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    changed_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    changed_by = Column(String, nullable=False)
    scope = Column(String, nullable=False)
    changes = Column(JSON, nullable=False)


def record_changes(db,scope,changes,username,changed_at):
    if changes:
        db.add(AlertConfigurationChange(scope=scope,changes=changes,changed_by=username,changed_at=changed_at))


class AlertEvaluationRun(Base):
    __tablename__ = 'alerts_dashboard_evaluation_runs'
    id = Column(String, primary_key=True)
    completed_at = Column(DateTime, nullable=False, index=True)
    created_by = Column(String, nullable=False)
    result = Column(JSON, nullable=False)


def persist_evaluation(db, result, username):
    snapshot = jsonable_encoder(result)
    snapshot['run_id'] = str(uuid4())
    snapshot['saved_at'] = datetime.utcnow().isoformat()
    snapshot['created_by'] = username
    if 'stores' in db.info:
        snapshot['_stores'] = sorted(db.info['stores'])
    db.add(AlertEvaluationRun(id=snapshot['run_id'], completed_at=datetime.fromisoformat(snapshot['saved_at']),
                             created_by=username, result=snapshot))
    db.commit()
    return snapshot


SEVERITIES = [
    {'value':1,'name':'Watch','definition':'Review the pattern and monitor subsequent observations.'},
    {'value':2,'name':'Warning','definition':'Investigate the process pattern and affected samples.'},
    {'value':3,'name':'Critical','definition':'Prioritize investigation of the affected process and samples.'},
]

def seed_rules(db):
    connection = db.connection()
    columns = inspect(connection).get_columns(AlertBaselineConfig.__tablename__)
    if not any(c["name"]=="date_basis" for c in columns):
        clause = "IF NOT EXISTS " if connection.dialect.name=="postgresql" else ""
        connection.execute(text(f"ALTER TABLE alerts_dashboard_baseline_config ADD COLUMN {clause}date_basis VARCHAR NOT NULL DEFAULT 'mr'"))

    existing={r.id for r in db.query(AlertRule).all()}
    for code,(window,severity,description) in RULES.items():
        if code not in existing:
            db.add(AlertRule(id=code,family='WE' if code.startswith('WE') else 'N',description=description,window=window,severity=severity,enabled=True))
    if not db.get(AlertBaselineConfig,'global'):
        db.add(AlertBaselineConfig(id='global',window_type='LAST_SAMPLES',window_n=30,sample_selection='FIRST',minimum_samples=25))
    db.commit()

def seed_defaults():
    with SessionLocal() as db: seed_rules(db)

class RuleChange(BaseModel):
    id:str
    severity:int=Field(ge=1,le=3,strict=True)
    enabled:bool=Field(strict=True)
class RuleChanges(BaseModel):
    rules:list[RuleChange]=Field(min_length=12,max_length=12)

router=APIRouter(prefix='/api/v1/alerts',tags=['Alerts Dashboard'])
@router.get('/rules')
def get_rules(db:Session=Depends(get_db)):
    rows={r.id:r for r in db.query(AlertRule).all()}
    return {'severities':SEVERITIES,'rules':[{'id':r.id,'family':r.family,'description':r.description,'window':r.window,'severity':r.severity,'enabled':r.enabled,'updated_by':r.updated_by,'updated_at':r.updated_at} for code in RULES if (r:=rows.get(code))]}

@router.put('/rules')
def save_rules(payload:RuleChanges,request:Request,db:Session=Depends(get_db)):
    if 'config' not in json.loads(request.state.user.group.page_permissions_json or '[]'):
        raise HTTPException(403,'Configuration permission is required to save alert rules')
    if len({r.id for r in payload.rules})!=len(RULES) or {r.id for r in payload.rules}!=set(RULES):
        raise HTTPException(400,'Provide each standard rule exactly once')
    existing={r.id:r for r in db.query(AlertRule).order_by(AlertRule.id).with_for_update().all()}
    if set(existing)!=set(RULES): raise HTTPException(409,'Rule catalog is incomplete; restart the service to initialize it')
    changes=[];now=datetime.utcnow()
    for item in payload.rules:
        row=existing[item.id]
        changed=False
        for field in ('severity','enabled'):
            before=getattr(row,field);after=getattr(item,field)
            if before!=after:
                changes.append({'rule':item.id,'field':field,'before':before,'after':after})
                setattr(row,field,after);changed=True
        if changed:row.updated_by=request.state.user.username;row.updated_at=now
    record_changes(db,'RULES',changes,request.state.user.username,now)
    db.commit()
    return get_rules(db)


@router.get('/configuration-history')
def configuration_history(db:Session=Depends(get_db),limit:int=Query(10,ge=1,le=100),offset:int=Query(0,ge=0)):
    query=db.query(AlertConfigurationChange)
    total=query.count()
    rows=query.order_by(AlertConfigurationChange.changed_at.desc(),AlertConfigurationChange.id.desc()).offset(offset).limit(limit).all()
    return {'total':total,'items':[{'id':r.id,'changed_at':r.changed_at.isoformat()+'Z',
            'changed_by':r.changed_by,'scope':r.scope,'changes':r.changes} for r in rows]}


class BaselineInput(BaseModel):
    date_basis: DateBasis = "mr"
    window_type: Literal['LAST_DAYS','LAST_SAMPLES','ALL']
    window_n: int | None = Field(default=None,ge=1,le=100000,strict=True)
    sample_selection: Literal['FIRST','LAST','FINAL','ALL']
    minimum_samples: int = Field(default=25,ge=25,le=100000,strict=True)

    @model_validator(mode='after')
    def validate_window(self):
        if self.window_type=='ALL': self.window_n=None
        elif self.window_n is None: raise ValueError('N is required for a rolling baseline window')
        elif self.window_type=='LAST_SAMPLES' and self.window_n<self.minimum_samples:
            raise ValueError('Last N samples must be at least the minimum baseline sample count')
        return self

@router.get('/baseline')
def get_baseline(db:Session=Depends(get_db)):
    row=db.get(AlertBaselineConfig,'global')
    if not row: raise HTTPException(409,'Baseline configuration is not initialized')
    return {key:getattr(row,key) for key in ('date_basis','window_type','window_n','sample_selection','minimum_samples','updated_by','updated_at')}

@router.put('/baseline')
def save_baseline(payload:BaselineInput,request:Request,db:Session=Depends(get_db)):
    if 'config' not in json.loads(request.state.user.group.page_permissions_json or '[]'):
        raise HTTPException(403,'Configuration permission is required to save baseline rules')
    row=db.query(AlertBaselineConfig).filter_by(id='global').with_for_update().first()
    if not row: raise HTTPException(409,'Baseline configuration is not initialized')
    changes=[];now=datetime.utcnow()
    for key,value in payload.model_dump().items():
        before=getattr(row,key)
        if before!=value:
            changes.append({'rule':'Shared baseline','field':key,'before':before,'after':value})
            setattr(row,key,value)
    if changes:row.updated_by=request.state.user.username;row.updated_at=now
    record_changes(db,'BASELINE',changes,request.state.user.username,now)
    db.commit()
    return get_baseline(db)

@router.get('/entities')
def alert_entities(db:Session=Depends(get_db)):
    """Read-only active master identities for the dashboard permission scope."""
    from .models import Supplier, Material, MasterResetArchive
    def active_rows(model, entity_type):
        archived = db.query(MasterResetArchive.entity_id).filter(MasterResetArchive.entity_type==entity_type)
        return db.query(model).filter(model.active==True, ~model.id.in_(archived))
    suppliers=active_rows(Supplier,'supplier').order_by(Supplier.supplier_code).all()
    materials=active_rows(Material,'material').order_by(Material.material_code).all()
    return {
        'suppliers':[{'id':r.id,'supplier_code':r.supplier_code,'supplier_name':r.supplier_name} for r in suppliers],
        'materials':[{'id':r.id,'material_code':r.material_code,'material_name':r.material_name} for r in materials],
    }

@router.get('/supplier-materials')
def supplier_materials(db:Session=Depends(get_db)):
    from .models import Receipt, Material
    rows=(db.query(Receipt.supplier_id, Material.id, Material.material_code,
                   Material.material_name, Material.base_uom)
          .join(Material,Material.id==Receipt.material_id)
          .filter(Material.material_category=='FERRO_ALLOY')
          .distinct().order_by(Receipt.supplier_id,Material.material_code).all())
    grouped={}
    for row in rows:
        grouped.setdefault(row.supplier_id,[]).append({'id':row.id,'material_code':row.material_code,
            'material_name':row.material_name,'base_uom':row.base_uom})
    return grouped

@router.get('/material-suppliers')
def material_suppliers(db:Session=Depends(get_db)):
    from .models import Receipt, Material, Supplier
    rows=(db.query(Receipt.material_id,Supplier.id,Supplier.supplier_code,Supplier.supplier_name)
          .join(Supplier,Supplier.id==Receipt.supplier_id)
          .join(Material,Material.id==Receipt.material_id)
          .filter(Material.material_category=='FERRO_ALLOY')
          .distinct().order_by(Receipt.material_id,Supplier.supplier_code).all())
    grouped={}
    for row in rows:
        grouped.setdefault(row.material_id,[]).append({'id':row.id,'supplier_code':row.supplier_code,'supplier_name':row.supplier_name})
    return grouped

@router.get('/evaluations/latest')
def latest_evaluation(db:Session=Depends(get_db)):
    scope = sorted(db.info['stores']) if 'stores' in db.info else None
    runs = db.query(AlertEvaluationRun).order_by(AlertEvaluationRun.completed_at.desc(), AlertEvaluationRun.id.desc())
    return next((row.result for row in runs.yield_per(5) if row.result.get('_stores') == scope), None)


@router.post('/evaluate')
def evaluate_alerts(request:Request,db:Session=Depends(get_db)):
    from .alerts_evaluation import run_evaluation
    try:
        return persist_evaluation(db, run_evaluation(db), request.state.user.username)
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc


@router.get('/samples/{sample_id}/logs')
def sample_logs(sample_id:str,db:Session=Depends(get_db)):
    from .models import Sample, Receipt
    from .workflow_log import history
    sample=db.get(Sample,sample_id)
    if not sample: raise HTTPException(404,'Sample not found')
    receipt=db.get(Receipt,sample.receipt_id)
    return {'sample_id':sample.id,'sample_no':sample.sample_no,
        'logs':[row for row in history(db,receipt) if row['sample_no'] in (None,sample.sample_no)],
        'note':'Workflow logs are read from current records; inferred legacy stages are identified separately.'}

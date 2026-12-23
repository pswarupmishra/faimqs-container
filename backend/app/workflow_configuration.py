"""Versioned visual configuration of the supported quality workflow."""
import json
from datetime import datetime
from typing import Annotated
from fastapi import APIRouter,Depends,HTTPException,Request
from pydantic import BaseModel,Field,ConfigDict,model_validator
from sqlalchemy.orm import Session
from .database import get_db,SessionLocal
from .models import WorkflowDefinition,WorkflowDefinitionVersion
from .workflow_log import STAGES

IDS=[str(i) for i in range(1,12)]+['disposition','released','rejected','hold','resample','final']
LINKS=[(str(i),str(i+1)) for i in range(1,11)]+[('11','disposition'),('disposition','released'),('disposition','rejected'),('disposition','hold'),('released','resample'),('rejected','resample'),('resample','1'),('10','final')]
NOTES={1:'Create a receipt and lock its applicable specification.',2:'Submit the receipt for sampling.',3:'Create the initial sample or retest for this sampling sequence.',4:'Record collection of the physical sample.',5:'Transfer the sample to the laboratory.',6:'Record laboratory receipt of the sample.',7:'Start testing. Only this state permits result editing.',8:'Save draft results; evaluate against the locked specification.',9:'All mandatory results must be complete before submission.',10:'Approve submitted results. Approved results remain locked.',11:'Review mandatory approved results and record the quality disposition.'}

def defaults():
    nodes=[]
    for i,label in enumerate(STAGES,1):
        col=(i-1)//4;row=(i-1)%4
        nodes.append({'id':str(i),'position':{'x':col*330,'y':row*150},'data':{'label':label,'description':NOTES[i],'kind':'stage','stage':i}})
    for id,label,x,y,description in [
        ('disposition','Disposition decision',660,450,'Normal acceptance requires no failures. Deviation acceptance or rejection requires a failure and remarks.'),
        ('released','Released',990,150,'Accepted, accepted with deviation, or conditionally accepted.'),
        ('rejected','Rejected',990,300,'A rejected batch remains unavailable for use.'),
        ('hold','On hold',990,450,'Hold does not permit resampling.'),
        ('resample','Create resample',1320,225,'Latest receipt requires completed disposition; final-flagged chains cannot resample. Creates the next receipt sequence.'),
        ('final','Mark sample final',990,0,'Only the latest approved sample can be final. Locks the whole material identity against further sampling; does not release the batch.')]:
        nodes.append({'id':id,'position':{'x':x,'y':y},'data':{'label':label,'description':description,'kind':'decision' if id=='disposition' else 'branch'}})
    edges=[{'id':f'{a}-{b}','source':a,'target':b,'label': 'Next sequence' if (a,b)==('resample','1') else 'Optional' if b=='final' else ''} for a,b in LINKS]
    return {'version':0,'nodes':nodes,'edges':edges,'resampling_enabled':True,'updated_by':None,'updated_at':None}

def serialize(row):
    return {'version':row.version,'nodes':json.loads(row.nodes_json),'edges':json.loads(row.edges_json),'resampling_enabled':row.resampling_enabled,'updated_by':row.updated_by,'updated_at':row.updated_at.isoformat()}

def seed_workflow(db):
    if db.get(WorkflowDefinition,'global'):return
    data=defaults();row=WorkflowDefinition(id='global',version=1,nodes_json=json.dumps(data['nodes']),edges_json=json.dumps(data['edges']),resampling_enabled=True,updated_by='system',updated_at=datetime.utcnow());db.add(row);db.flush()
    db.add(WorkflowDefinitionVersion(version=1,snapshot_json=json.dumps(serialize(row)),created_by='system'));db.commit()

def seed_defaults():
    with SessionLocal() as db:seed_workflow(db)

class Point(BaseModel):
    x:float=Field(ge=-10000,le=10000,allow_inf_nan=False)
    y:float=Field(ge=-10000,le=10000,allow_inf_nan=False)
class NodeData(BaseModel):
    label:str=Field(min_length=1,max_length=80)
    description:str=Field(max_length=600,default='')
    kind:str
    stage:int|None=None
class WorkflowNode(BaseModel):
    id:str
    position:Point
    data:NodeData
class WorkflowEdge(BaseModel):
    id:str
    source:str
    target:str
    label:str=Field(max_length=80,default='')
class WorkflowInput(BaseModel):
    version:int=Field(ge=1)
    nodes:list[WorkflowNode]=Field(min_length=17,max_length=17)
    edges:list[WorkflowEdge]=Field(min_length=18,max_length=18)
    resampling_enabled:bool=Field(strict=True)
    @model_validator(mode='after')
    def protected_topology(self):
        if sorted(n.id for n in self.nodes)!=sorted(IDS):raise ValueError('All defined stages and branches must remain present')
        if sorted((e.source,e.target) for e in self.edges)!=sorted(LINKS):raise ValueError('Mandatory quality transitions cannot be skipped or redirected')
        expected={n['id']:n['data'] for n in defaults()['nodes']}
        for node in self.nodes:
            if not node.data.label.strip():raise ValueError('Stage label cannot be blank')
            if node.data.kind!=expected[node.id]['kind'] or node.data.stage!=expected[node.id].get('stage'):raise ValueError('Stage types and audit references are protected')
        if len({e.id for e in self.edges})!=len(self.edges):raise ValueError('Duplicate connector IDs')
        return self

router=APIRouter(prefix='/api/v1/config/workflow',tags=['Workflow Configuration'])
@router.get('')
def read_workflow(db:Session=Depends(get_db)):
    row=db.get(WorkflowDefinition,'global')
    return serialize(row) if row else defaults()
@router.get('/defaults')
def read_defaults():return defaults()
@router.get('/versions')
def versions(db:Session=Depends(get_db)):
    return [{'version':row.version,'created_at':row.created_at,'created_by':row.created_by} for row in db.query(WorkflowDefinitionVersion).order_by(WorkflowDefinitionVersion.version.desc()).all()]
@router.put('')
def save_workflow(payload:WorkflowInput,request:Request,db:Session=Depends(get_db)):
    if not {'config','config:workflow'}.intersection(json.loads(request.state.user.group.page_permissions_json or '[]')):raise HTTPException(403,'Configuration permission required')
    row=db.query(WorkflowDefinition).filter_by(id='global').with_for_update().first()
    if not row or row.version!=payload.version:raise HTTPException(409,'Workflow changed. Reload before saving a new version.')
    row.nodes_json=json.dumps([n.model_dump(exclude_none=True) for n in payload.nodes]);row.edges_json=json.dumps([e.model_dump() for e in payload.edges]);row.resampling_enabled=payload.resampling_enabled
    row.version+=1;row.updated_at=datetime.utcnow();row.updated_by=request.state.user.username
    snapshot=serialize(row);db.add(WorkflowDefinitionVersion(version=row.version,snapshot_json=json.dumps(snapshot),created_by=row.updated_by));db.commit()
    return snapshot

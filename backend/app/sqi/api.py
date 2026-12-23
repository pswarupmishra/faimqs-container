"""On-demand SQI API. Snapshot lifetime is bounded; no sample-approval hooks."""
from ..date_scope import DateBasis, IST_OFFSET
from collections import defaultdict, OrderedDict, Counter
from datetime import date, datetime, timedelta
from threading import Lock, BoundedSemaphore
from time import monotonic
from uuid import uuid4
import json
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, text, inspect
from sqlalchemy.orm import Session
from ..database import get_db, SessionLocal
from ..models import Material, Supplier, QualityAttribute, AttributeGroup, Specification, SpecificationAttribute, MasterResetArchive
from .models import SQCRule, SQCConfig, SQCBaseline
from .engine import RULES, POPULATIONS, baseline_stats, evaluate, rule_summary, descriptive
from .data import extract, chemistry, spec_conditions

router=APIRouter(prefix='/api/v1/sqi',tags=['Supplier Quality Intelligence'])
TTL=600
_snapshots=OrderedDict(); _lock=Lock(); _slots=BoundedSemaphore(1)

def snapshot_owner(request):
    sites = getattr(request.state, 'sites', None)
    return actor(request), None if sites is None else tuple(sorted(site['id'] for site in sites))


def invalidate_snapshots():
    with _lock: _snapshots.clear()

def actor(request): return request.state.user.username

def manager(request):
    if 'config' not in json.loads(request.state.user.group.page_permissions_json or '[]'):
        raise HTTPException(403,'Configuration access is required to manage SQI rules and baselines')

def stamp(x): return x.isoformat() if x else None

def dates(start,end,basis="mr"):
    if end<start: raise HTTPException(400,'End date must not precede start date')
    offset=timedelta() if basis=="mr" else IST_OFFSET
    return datetime.combine(start,datetime.min.time())-offset,datetime.combine(end+timedelta(days=1),datetime.min.time())-offset

def baseline_payload(b):
    return dict(id=b.id,date_basis=json.loads(b.evidence_json).get('date_basis','legacy'),supplier_id=b.supplier_id,material_id=b.material_id,attribute_id=b.attribute_id,population=b.population,
        start_at=stamp(b.start_at),end_at=stamp(b.end_at),count=b.count,mean=b.mean,sigma=b.sigma,mr_mean=b.mr_mean,lcl=b.mean-3*b.sigma,ucl=b.mean+3*b.sigma,mr_ucl=3.267*b.mr_mean,
        reason=b.reason,status=b.status,created_by=b.created_by,created_at=stamp(b.created_at),approved_by=b.approved_by,approved_at=stamp(b.approved_at),approval_note=b.approval_note,rule_counts=json.loads(b.evidence_json)['rule_counts'])

def seed_defaults():
    # Persist default rule definitions once; never overwrite user configuration.
    db=SessionLocal()
    try:
        if not any(col['name']=='date_basis' for col in inspect(db.connection()).get_columns(SQCConfig.__tablename__)):
            clause='IF NOT EXISTS ' if db.get_bind().dialect.name=='postgresql' else ''
            db.execute(text(f"ALTER TABLE sqc_analysis_config ADD COLUMN {clause}date_basis VARCHAR NOT NULL DEFAULT 'mr'"))
        if db.get_bind().dialect.name=='postgresql':
            from sqlalchemy.dialects.postgresql import insert
            db.execute(insert(SQCRule).values([{'id':k,'description':v[2],'severity':v[1],'updated_at':datetime.utcnow()} for k,v in RULES.items()]).on_conflict_do_nothing(index_elements=['id']))
            db.execute(insert(SQCConfig).values(id='global',days=90,population='FIRST').on_conflict_do_nothing(index_elements=['id']))
        else:
            for k,v in RULES.items():
                if not db.get(SQCRule,k): db.add(SQCRule(id=k,description=v[2],severity=v[1]))
            if not db.get(SQCConfig,'global'): db.add(SQCConfig(id='global'))
        db.commit()
    finally: db.close()

def severity_map(db):
    out={k:v[1] for k,v in RULES.items()}; out.update({r.id:r.severity for r in db.query(SQCRule).all() if r.id in RULES});return out

def catalog(db):
    def active(q,model,entity): return q.filter(model.active==True,~model.id.in_(select(MasterResetArchive.entity_id).where(MasterResetArchive.entity_type==entity)))
    suppliers=active(db.query(Supplier),Supplier,'supplier').order_by(Supplier.supplier_code).all()
    materials=active(db.query(Material).filter(Material.material_category=='FERRO_ALLOY'),Material,'material').order_by(Material.material_code).all()
    attrs=active(db.query(QualityAttribute).join(AttributeGroup,AttributeGroup.id==QualityAttribute.group_id).filter(chemistry()),QualityAttribute,'quality_attribute').order_by(QualityAttribute.attribute_code).all()
    specs=db.query(Specification.id,Specification.material_id,Specification.version,Specification.status).filter(Specification.status.in_(['APPROVED','APPROVED_HISTORY'])).all()
    return {'suppliers':[dict(id=r.id,code=r.supplier_code,name=r.supplier_name) for r in suppliers], 'materials':[dict(id=r.id,code=r.material_code,name=r.material_name) for r in materials], 'attributes':[dict(id=r.id,code=r.attribute_code,name=r.attribute_name,uom=r.uom) for r in attrs], 'versions':sorted(set(r.version for r in specs))}

@router.get('/metadata')
def metadata(request:Request,db:Session=Depends(get_db)):
    c=db.get(SQCConfig,'global'); return {**catalog(db),'defaults':{'date_basis':c.date_basis if c else 'mr','days':c.days if c else 90,'population':c.population if c else 'FIRST'},'can_manage':'config' in json.loads(request.state.user.group.page_permissions_json or '[]')}

class Filters(BaseModel):
    date_basis:DateBasis="mr"
    supplier_ids:list[str]=Field(min_length=1,max_length=100)
    start:date
    end:date
    population:str='FIRST'
    mode:str='CROSS'
    version:str|None=None

class BaselineInput(BaseModel):
    date_basis:DateBasis="mr"
    supplier_id:str;material_id:str;attribute_id:str
    start:date;end:date
    population:str='FIRST'
    reason:str=Field(min_length=10,max_length=2000)

class AutoBaselineInput(BaseModel):
    date_basis:DateBasis="mr"
    supplier_ids:list[str]=Field(min_length=1,max_length=100)
    material_id:str|None=None
    attribute_id:str|None=None
    start:date
    end:date
    population:str='FIRST'
    reason:str=Field(default='Automatic historical baseline generation',max_length=2000)
    auto_approve:bool=False
    representative_confirmed:bool=False

class Approval(BaseModel):
    note:str=Field(min_length=10,max_length=2000)
    reviewed:bool=False

class RuleInput(BaseModel):
    severities:dict[str,int]
    date_basis:DateBasis="mr"
    days:int=90
    population:str='FIRST'

@router.get('/rules')
def rules(db:Session=Depends(get_db)):
    sev=severity_map(db);c=db.get(SQCConfig,'global')
    return {'rules':[dict(id=k,description=v[2],window=v[0],severity=sev[k]) for k,v in RULES.items()],'date_basis':c.date_basis if c else 'mr','days':c.days if c else 90,'population':c.population if c else 'FIRST'}

@router.put('/rules')
def save_rules(data:RuleInput,request:Request,db:Session=Depends(get_db)):
    manager(request)
    if set(data.severities)!=set(RULES) or any(v not in (1,2,3) for v in data.severities.values()) or data.days not in (30,90,180) or data.population not in POPULATIONS:
        raise HTTPException(400,'Invalid severity or analysis defaults')
    for k,v in data.severities.items():
        r=db.get(SQCRule,k) or SQCRule(id=k,description=RULES[k][2]);r.severity=v;r.updated_by=actor(request);r.updated_at=datetime.utcnow();db.add(r)
    c=db.get(SQCConfig,'global') or SQCConfig(id='global');c.date_basis=data.date_basis;c.days=data.days;c.population=data.population;c.updated_by=actor(request);db.add(c);db.commit()
    return {'message':'Saved. Run a new analysis to use the revised configuration.'}

@router.get('/baselines')
def baselines(db:Session=Depends(get_db)):
    return [baseline_payload(b) for b in db.query(SQCBaseline).order_by(SQCBaseline.created_at.desc()).all()]

@router.post('/baselines')
def create_baseline(data:BaselineInput,request:Request,db:Session=Depends(get_db)):
    manager(request);start,end=dates(data.start,data.end,data.date_basis)
    if data.population not in POPULATIONS: raise HTTPException(400,'Invalid population')
    if data.end>=date.today(): raise HTTPException(400,'Baseline must use a completed historical date range')
    try:
        rows=extract(db,[data.supplier_id],start,end,data.population,material=data.material_id,attribute=data.attribute_id,context=False,date_basis=data.date_basis)
        if len(rows)>50000: raise ValueError('Baseline review is limited to 50,000 observations; narrow the fitting period')
        if len({r.material_identity for r in rows})!=len(rows): raise ValueError('Multiple results per receipt: I-MR independence is not established')
        stats=baseline_stats([float(r.value) for r in rows])
    except ValueError as exc: raise HTTPException(400,str(exc)) from exc
    b=SQCBaseline(supplier_id=data.supplier_id,material_id=data.material_id,attribute_id=data.attribute_id,population=data.population,start_at=start,end_at=end,count=stats['count'],mean=stats['mean'],sigma=stats['sigma'],mr_mean=stats['mr_mean'],evidence_json=json.dumps({'date_basis':data.date_basis,'rule_counts':stats['rule_counts'],'result_ids':[r.result_id for r in rows],'values':[str(r.value) for r in rows]}),reason=data.reason.strip(),created_by=actor(request))
    db.add(b);db.commit();db.refresh(b);return baseline_payload(b)

@router.post('/baselines/automatic')
def automatic_baselines(data:AutoBaselineInput,request:Request,db:Session=Depends(get_db)):
    """Generate candidates in bulk; never refit an already approved scope."""
    manager(request)
    start,end=dates(data.start,data.end,data.date_basis)
    if data.end>=date.today(): raise HTTPException(400,'Baseline must use a completed historical date range')
    if data.population not in POPULATIONS: raise HTTPException(400,'Invalid population')
    reason=data.reason.strip()
    if len(reason)<10: raise HTTPException(400,'Baseline justification must contain at least 10 characters')
    if data.auto_approve and (not data.representative_confirmed or data.population!='FIRST'):
        raise HTTPException(400,'Automatic approval requires a confirmed representative historical population and First sample only')
    if not _slots.acquire(blocking=False): raise HTTPException(429,'Another SQI operation is running. Retry shortly.')
    try:
        # Serialize bulk writers across PostgreSQL workers. Normal reads remain available.
        if db.get_bind().dialect.name=='postgresql':
            db.execute(text('LOCK TABLE sqc_process_baseline IN SHARE ROW EXCLUSIVE MODE'))
        meta=catalog(db)
        supplier_ids=set(data.supplier_ids)
        materials={m['id'] for m in meta['materials']}
        attrs={a['id'] for a in meta['attributes']}
        if not supplier_ids.issubset({v['id'] for v in meta['suppliers']}) or (data.material_id and data.material_id not in materials) or (data.attribute_id and data.attribute_id not in attrs):
            raise HTTPException(400,'Select valid active suppliers, grades and chemical elements')
        try:
            rows=extract(db,sorted(supplier_ids),start,end,data.population,material=data.material_id,attribute=data.attribute_id,context=False,date_basis=data.date_basis)
        except ValueError as exc: raise HTTPException(400,str(exc)) from exc
        grouped=defaultdict(list)
        for r in rows:
            if r.material_id in materials and r.attribute_id in attrs:
                grouped[(r.supplier_id,r.material_id,r.attribute_id)].append(r)
        if len(grouped)>2000: raise HTTPException(400,'More than 2,000 observed cells. Narrow the supplier scope.')
        existing=defaultdict(list)
        for b in db.query(SQCBaseline).filter(SQCBaseline.supplier_id.in_(supplier_ids),SQCBaseline.population==data.population).order_by(SQCBaseline.created_at.desc(),SQCBaseline.id.desc()).all():
            existing[(b.supplier_id,b.material_id,b.attribute_id)].append(b)
        results=[]
        for (sid,mid,aid),group in grouped.items():
            item=dict(supplier_id=sid,material_id=mid,attribute_id=aid,count=len(group))
            def record(status,message,b=None):
                results.append({**item,'status':status,'message':message,'baseline_id':b.id if b else None})
            prior=existing[(sid,mid,aid)]
            approved=next((b for b in prior if b.status=='APPROVED'),None)
            if approved:
                record('EXISTING','Approved baseline retained; manual revision is required.',approved);continue
            try:
                if len(group)>50000: raise ValueError('More than 50,000 observations; narrow the fitting period')
                if len({r.material_identity for r in group})!=len(group): raise ValueError('Multiple observations per receipt; I-MR independence not established')
                values=[float(r.value) for r in group]
                stats=baseline_stats(values)
            except ValueError as exc:
                record('SKIPPED',str(exc));continue
            evidence={'date_basis':data.date_basis,'rule_counts':stats['rule_counts'],'result_ids':[r.result_id for r in group],'values':[str(r.value) for r in group]}
            signals=sum(stats['rule_counts'].values())
            mr_signals=int(np.count_nonzero(np.abs(np.diff(values))>stats['mr_ucl']))
            same=next((b for b in prior if b.status=='DRAFT' and b.start_at==start and b.end_at==end and json.loads(b.evidence_json)==evidence),None)
            b=same or SQCBaseline(id=str(uuid4()),supplier_id=sid,material_id=mid,attribute_id=aid,population=data.population,start_at=start,end_at=end,count=stats['count'],mean=stats['mean'],sigma=stats['sigma'],mr_mean=stats['mr_mean'],evidence_json=json.dumps(evidence),reason=reason,created_by=actor(request),status='DRAFT')
            if not same: db.add(b)
            if data.auto_approve and not signals and not mr_signals:
                b.status='APPROVED';b.approved_by=actor(request);b.approved_at=datetime.utcnow();b.approval_note='Automatic approval (explicitly authorized by manager; representative population confirmed; no WE/N or MR signals). Justification: '+reason
                record('APPROVED','Automatically approved; no historical WE/N or moving-range signals.',b)
            elif signals or mr_signals:
                record('REVIEW_REQUIRED',f'{signals} WE/N rule-ending signals; {mr_signals} moving-range limit signals. Manual investigation required.',b)
            else:
                record('DRAFT','Existing matching draft retained.' if same else 'Draft created for review.',b)
        db.commit()
        return {'results':results,'counts':dict(Counter(r['status'] for r in results)),'observations':len(rows)}
    finally:
        _slots.release()

@router.get('/baselines/{bid}/review')
def review_baseline(bid:str,db:Session=Depends(get_db)):
    b=db.get(SQCBaseline,bid)
    if not b: raise HTTPException(404,'Baseline not found')
    ev=json.loads(b.evidence_json)
    return {**baseline_payload(b),'values':[float(v) for v in ev['values']],'result_ids':ev['result_ids']}

@router.post('/baselines/{bid}/approve')
def approve_baseline(bid:str,data:Approval,request:Request,db:Session=Depends(get_db)):
    manager(request);b=db.get(SQCBaseline,bid)
    if not b: raise HTTPException(404,'Baseline not found')
    if b.status!='DRAFT' or not data.reviewed: raise HTTPException(409,'Only reviewed draft baselines may be approved')
    # Recheck input population; never approve stale estimates after data changes.
    rows=extract(db,[b.supplier_id],b.start_at,b.end_at,b.population,material=b.material_id,attribute=b.attribute_id,context=False,date_basis=json.loads(b.evidence_json).get('date_basis','legacy'))
    ev=json.loads(b.evidence_json)
    if ev['result_ids']!=[r.result_id for r in rows] or ev['values']!=[str(r.value) for r in rows]: raise HTTPException(409,'Baseline observations changed; create a new draft')
    b.status='APPROVED';b.approved_by=actor(request);b.approved_at=datetime.utcnow();b.approval_note=data.note.strip();db.commit();return baseline_payload(b)

def empty_rules(): return {f:dict(period=None,current=None,evaluated=[],evaluated_windows={},triggered={},current_rules=[]) for f in ('WE','N')}

def compute_cell(rows,baseline,start,severities):
    # Earlier observations are context only, and must be later than the baseline fitting window.
    rows=[r for r in rows if r.date>=start or (baseline and r.date>=baseline.end_at)]
    offset=next((i for i,r in enumerate(rows) if r.date>=start),len(rows)); selected=rows[offset:]
    independent=len({r.material_identity for r in rows})==len(rows)
    values=[float(r.value) for r in rows]
    if not np.isfinite(values).all(): raise ValueError('Nonfinite numeric laboratory result')
    reason=None; hits={}; rs=empty_rules()
    if not selected: reason='INSUFFICIENT_DATA'
    elif not baseline: reason='NO_APPROVED_BASELINE'
    elif not independent: reason='DEPENDENT_SAMPLES'
    else:
        hits=evaluate(values,baseline.mean,baseline.sigma);rs=rule_summary(hits,severities,len(rows),offset)
        if any(len(v['evaluated'])<sum(k.startswith(f) for k in RULES) for f,v in rs.items()): reason='INSUFFICIENT_DATA'
    limits=[(float(r.lsl) if r.lsl is not None else None,float(r.usl) if r.usl is not None else None) for r in selected]
    stable=all(v['period']==0 for v in rs.values());stats=descriptive(values[offset:],limits,stable,independent)
    # Compare original Numeric/Decimal values for conformance, independent of floating-point SPC.
    measured=[r for r in selected if r.lsl is not None or r.usl is not None]
    if measured: stats['conformance']=100*sum((r.lsl is None or r.value>=r.lsl) and (r.usl is None or r.value<=r.usl) for r in measured)/len(measured)
    summary={'count':len(selected),'rules':rs,'reason':reason,'stats':stats,'baseline_id':baseline.id if baseline else None}
    return summary,{'rows':rows,'offset':offset,'baseline':baseline_payload(baseline) if baseline else None,'hits':hits,'severities':severities,'summary':summary,'independent':independent}

@router.post('/run')
def run(data:Filters,request:Request,db:Session=Depends(get_db)):
    start,end=dates(data.start,data.end,data.date_basis)
    if data.population not in POPULATIONS or data.mode not in ('CROSS','CURRENT','HISTORICAL') or (data.mode=='HISTORICAL' and not data.version): raise HTTPException(400,'Invalid analysis filters')
    if not _slots.acquire(blocking=False): raise HTTPException(429,'Another SQI analysis is running. Retry shortly.')
    try:
        began=monotonic()
        # Read filters, baselines and source data from one consistent PostgreSQL snapshot.
        if db.get_bind().dialect.name=='postgresql' and not db.in_transaction():
            db.connection(execution_options={'isolation_level':'REPEATABLE READ'})
        meta=catalog(db); suppliers={r['id']:r for r in meta['suppliers'] if r['id'] in data.supplier_ids}
        if not suppliers or set(suppliers)!=set(data.supplier_ids): raise HTTPException(400,'Select valid active suppliers')
        material_map={r['id']:r for r in meta['materials']}; attribute_map={r['id']:r for r in meta['attributes']}
        # Applicability is defined by actual approved specification mappings, not by observations.
        applicable=set(db.query(Specification.material_id,SpecificationAttribute.attribute_id).join(SpecificationAttribute,SpecificationAttribute.specification_id==Specification.id).join(QualityAttribute,QualityAttribute.id==SpecificationAttribute.attribute_id).join(AttributeGroup,AttributeGroup.id==QualityAttribute.group_id).filter(Specification.status.in_(['APPROVED','APPROVED_HISTORY']),chemistry(),*spec_conditions(data.mode,data.version)).all())
        applicable={tuple(x) for x in applicable if x[0] in material_map and x[1] in attribute_map}
        if len(applicable)*len(suppliers)>20000: raise HTTPException(400,'Too many matrix cells. Select fewer suppliers.')
        try: observations=extract(db,list(suppliers),start,end,data.population,data.mode,data.version,date_basis=data.date_basis)
        except ValueError as exc: raise HTTPException(400,str(exc)) from exc
        grouped=defaultdict(list)
        for row in observations:
            key=(row.supplier_id,row.material_id,row.attribute_id)
            if (row.material_id,row.attribute_id) in applicable: grouped[key].append(row)
        approved=db.query(SQCBaseline).filter(SQCBaseline.supplier_id.in_(list(suppliers)),SQCBaseline.population==data.population,SQCBaseline.status=='APPROVED',SQCBaseline.end_at<end).order_by(SQCBaseline.end_at.desc(),SQCBaseline.approved_at.desc(),SQCBaseline.id.desc()).all()
        baseline_map={}; revisions=set()
        for b in approved:
            key=(b.supplier_id,b.material_id,b.attribute_id)
            if b.end_at>start: revisions.add(key)
            else: baseline_map.setdefault(key,b)
        severities=severity_map(db); cells=[]; details={}; counts={'WE':Counter(),'N':Counter()}
        for sid in suppliers:
            for mid,aid in sorted(applicable):
                key=(sid,mid,aid);
                try:
                    revised=key in revisions and key in baseline_map
                    summary,detail=compute_cell(grouped.get(key,[]),None if revised else baseline_map.get(key),start,severities)
                    if revised and summary['count']: summary['reason']='BASELINE_REVISION_IN_WINDOW' 
                except ValueError as exc: raise HTTPException(400,f"Invalid observation in supplier {suppliers[sid]['code']}, grade {material_map[mid]['code']}, element {attribute_map[aid]['code']}: {exc}") from exc
                cid=str(len(cells)); cells.append({'id':cid,'supplier_id':sid,'material_id':mid,'attribute_id':aid,**summary});details[cid]=detail
                for f in counts: counts[f][str(summary['rules'][f]['period']) if summary['rules'][f]['period'] is not None else 'unknown']+=1
        token=str(uuid4()); created=monotonic()
        with _lock:
            # At most two immutable revisions per process to bound memory; new run invalidates old snapshots if full.
            for k in list(_snapshots):
                if created-_snapshots[k][0]>TTL: del _snapshots[k]
            while _snapshots and (len(_snapshots)>=2 or sum(v[3] for v in _snapshots.values())+len(observations)>1_000_000): _snapshots.popitem(last=False)
            _snapshots[token]=(created,snapshot_owner(request),details,len(observations))
        return {'run_id':token,'expires_in':TTL,'filters':data.model_dump(mode='json'),'suppliers':list(suppliers.values()),'materials':list(material_map.values()),'attributes':list(attribute_map.values()),'cells':cells,'counts':{k:dict(v) for k,v in counts.items()},'observations':sum(c['count'] for c in cells),'elapsed_ms':round((monotonic()-began)*1000)}
    finally: _slots.release()

@router.get('/run/{run_id}/cell/{cell_id}')
def drilldown(run_id:str,cell_id:str,request:Request,page:int=Query(1,ge=1),limit:int=Query(500,ge=50,le=1000)):
    with _lock:
        snapshot=_snapshots.get(run_id)
        if not snapshot or monotonic()-snapshot[0]>TTL or snapshot[1]!=snapshot_owner(request): raise HTTPException(410,'Analysis snapshot expired or unavailable. Run SQC Analysis again.')
        d=snapshot[2].get(cell_id)
    if d is None: raise HTTPException(404,'Cell not found')
    rows=d['rows'];offset=d['offset'];total=len(rows)-offset; pages=max(1,(total+limit-1)//limit);page=min(page,pages); first=offset+(page-1)*limit;last=min(len(rows),first+limit);violations=[]; flags=defaultdict(list)
    for rule,indices in d['hits'].items():
        for idx in indices:
            i=int(idx)
            if i<first or i>=last: continue
            flags[i].append(rule)
            violations.append({'rule':rule,'severity':d['severities'][rule],'end_index':i-offset,'sample_ids':[r.sample_id for r in rows[i-RULES[rule][0]+1:i+1]],'sample_nos':[r.sample_no for r in rows[i-RULES[rule][0]+1:i+1]],'receipt_refs':[r.receipt_no for r in rows[i-RULES[rule][0]+1:i+1]],'grn_refs':[r.grn_no for r in rows[i-RULES[rule][0]+1:i+1]],'date':stamp(rows[i].date),'sample_date':stamp(rows[i].sample_datetime)})
    points=[]
    for i,r in enumerate(rows):
        if i<first or i>=last: continue
        points.append({'date':stamp(r.date),'sample_date':stamp(r.sample_datetime),'sample_id':r.sample_id,'sample_no':r.sample_no,'sample_type':r.sample_type,'receipt_no':r.receipt_no,'material_identity':r.material_identity,'grn_no':r.grn_no,'value':float(r.value),'lsl':float(r.lsl) if r.lsl is not None else None,'usl':float(r.usl) if r.usl is not None else None,'version':r.version,'rules':flags[i],'mr':abs(float(r.value)-float(rows[i-1].value)) if i and d['independent'] and d['baseline'] else None})
    violations.sort(key=lambda v:(v['end_index'],v['rule']))
    return {**d['summary'],'baseline':d['baseline'],'points':points,'violations':violations,'independent':d['independent'],'page':page,'pages':pages,'total_points':total,'first_index':first-offset}

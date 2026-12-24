"""Lab Performance Report: bounded final-event cohorts and historical WIP.

Receipt dates follow the existing MR transaction-date convention. Final marking
and disposition timestamps are UTC event clocks reported in IST. The two clocks
are intentionally separate. No data is changed.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, case, func, literal, or_, select
from sqlalchemy.orm import Session
from .database import get_db
from .date_scope import IST_OFFSET
from .report_scope import parse_scope
from .models import (Receipt, Sample, Material, Supplier, Disposition, TestResult,
                     SpecificationAttribute, QualityAttribute, ReceiptWorkflowLog)
from .tat_report import TERMINAL

router=APIRouter(prefix='/api/v1/reports',tags=['Lab Performance Report'])
Period=Literal['yesterday','today','mtd','ytd']
YTD=Literal['fy','cy']
OUTCOMES={'ACCEPTED':'accepted','REJECTED':'rejected','ACCEPTED_WITH_DEVIATION':'deviation','CONDITIONALLY_ACCEPTED':'conditional'}
KEYS=(*OUTCOMES.values(),'pending')
DAY=timedelta(days=1)
METHOD={
    'mid_count':'Unique original sequence-0 MIDs by receipt transaction date (basis 1). Resample receipts do not increment intake.',
    'sampling_completed':'Unique MID with exactly one marked-final sample, using recorded finalized_at in IST (basis 2). No inferred or missing final timestamp.',
    'wip':'Original receipt day strictly before selected day; final marking after selected cutoff or not yet recorded. Unknown/duplicate final evidence is excluded and disclosed. Buckets 0–3, >3–7, >7 calendar days.',
    'outcomes':'Latest recorded final-receipt disposition at cutoff. Four terminal outcomes plus pending reconcile to final MIDs.',
    'deviations':'Distinct final MIDs with FAIL per element against locked spec / all final MIDs for that material in period. Any element deduplicates a MID with multiple failures. Applicable and evaluated counts are shown.',
    'tat':'Original receipt to latest terminal disposition across every contiguous sampling sequence, existing full lifecycle definition. Average per eligible MID, with every historical sample counted separately. Not an average weighted by sample count.',
    'examples':'Receipt Dec 20, selected Dec 24, final Dec 26 = 4 days WIP (>3–7). Two of ten final samples failing Si = 20%. One MID failing Si and C counts once in Any element. Two completed MIDs taking 10h and 30h with 1 and 3 samples have 20h mean, 2 MIDs and 4 samples.'
}

def utc_naive(value):
    if value is None:return datetime.utcnow()
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value

def periods_for(day,year_basis):
    mtd=day.replace(day=1)
    ytd=date(day.year-(year_basis=='fy' and day.month<4),4 if year_basis=='fy' else 1,1)
    return {'yesterday':(day-DAY,day-DAY),'today':(day,day),'mtd':(mtd,day),'ytd':(ytd,day)}

def midnight(d):return datetime.combine(d,datetime.min.time())
def event_day(t):return (t+IST_OFFSET).date()
def key(t):return t.c.material_identity

def store_key(c):return func.coalesce(c,literal(''))

def batches(values,size=1000):
    values=list(dict.fromkeys(values))
    for i in range(0,len(values),size):yield values[i:i+size]

def empty_count():
    return {'total':0,**dict.fromkeys(KEYS,0)}

def add_outcome(counter, outcome):
    counter['total']+=1;counter[outcome]+=1

def tat_metrics(rows):
    return {'mids':len(rows),'samples':sum(r['samples'] for r in rows),
            'avg_hours':sum(r['hours'] for r in rows)/len(rows) if rows else None}

def full_tat(initial,chain,samples,decisions,final_sample,approved_at,cutoff):
    """Use only cohort and recorded cutoff evidence; no future disposition."""
    chain=sorted(chain,key=lambda r:(r['resample_sequence'],r['receipt_datetime'],r['id']))
    if not chain or chain[0]['id']!=initial['id'] or [r['resample_sequence'] for r in chain]!=list(range(len(chain))):
        return None,'Incomplete sampling chain'
    if chain[-1]['id']!=final_sample['receipt_id']:
        return None,'Final sample not in latest sequence'
    if not any(s['sample_type']=='INITIAL' for s in samples.get(chain[0]['id'],[])):
        return None,'Missing initial sample'
    last=None;sample_count=0
    for row in chain:
        decision=decisions.get(row['id']);ss=samples.get(row['id'],[])
        if not decision or decision['disposition'] not in TERMINAL or decision['decided_at']>=cutoff:
            return None,'Lifecycle not completed at cutoff'
        if decision['decided_at']<row['receipt_datetime'] or (last and row['receipt_datetime']<last):
            return None,'Invalid chronology'
        if not ss or any(s['sample_status']!='RESULTS_APPROVED' for s in ss):
            return None,'Sample approval incomplete'
        # Recorded approval times protect historical reports. Legacy approved
        # samples may lack an event; terminal disposition itself is recorded
        # evidence of workflow completion, consistent with existing TAT.
        if any(approved_at.get(s['id']) and approved_at[s['id']]>=cutoff for s in ss):
            return None,'Approval after report cutoff'
        sample_count+=len(ss);last=decision['decided_at']
    return {'hours':(last-initial['receipt_datetime']).total_seconds()/3600,'samples':sample_count},None

def load_data(db,day,year_basis,store_ids,as_of=None):
    now=datetime.utcnow();today=(now+IST_OFFSET).date()
    if day>today or day<=date(1900,1,1):raise HTTPException(400,'Choose today or an earlier reporting date.')
    requested_at=utc_naive(as_of)
    if requested_at>now+timedelta(seconds=1):raise HTTPException(400,'Report as-of time cannot be in the future.')
    cutoff=min(now,requested_at,midnight(day+DAY)-IST_OFFSET)
    if cutoff<midnight(day)-IST_OFFSET:raise HTTPException(400,'Report as-of time precedes the selected date.')
    receipt_cutoff=min(midnight(day+DAY),cutoff+IST_OFFSET)
    ranges=periods_for(day,year_basis);trend_start=day-timedelta(days=13)
    lower=min(trend_start,*(p[0] for p in ranges.values()))
    start_receipt=midnight(lower);start_event=start_receipt-IST_OFFSET
    selected=parse_scope(store_ids)
    allowed=db.info.get('stores')
    if allowed is not None:selected=set(allowed) if selected is None else selected & set(allowed)
    r=Receipt.__table__;s=Sample.__table__;m=Material.__table__;sup=Supplier.__table__
    # All Core statements explicitly scope the initiating receipt and every
    # joined receipt to allowed stores; raw Core is not covered by ORM listeners.
    def scope(t):return [t.c.store_id.in_(selected)] if selected is not None else []
    original=(select(r.c.id,r.c.store_id,key(r).label('mid'),r.c.receipt_datetime,r.c.supplier_id,
        r.c.material_id,sup.c.supplier_name,m.c.material_name)
        .select_from(r.join(m,m.c.id==r.c.material_id).join(sup,sup.c.id==r.c.supplier_id))
        .where(r.c.resample_sequence==0,m.c.material_category=='FERRO_ALLOY',r.c.receipt_datetime<receipt_cutoff,*scope(r))).cte('lp_original')
    final_mid=key(r)
    finalinfo=(select(final_mid.label('mid'),r.c.store_id.label('store_id'),func.count(s.c.id).label('final_count'),
        func.min(s.c.finalized_at).label('marked_at'),func.sum(case((s.c.finalized_at.is_(None),1),else_=0)).label('unknown'))
        .select_from(r.join(s,s.c.receipt_id==r.c.id)).where(s.c.is_final.is_(True),*scope(r))
        .group_by(final_mid,r.c.store_id)).cte('lp_final_info')
    same=and_(original.c.mid==finalinfo.c.mid,store_key(original.c.store_id)==store_key(finalinfo.c.store_id))
    jo=original.outerjoin(finalinfo,same)
    intake_rows=db.execute(select(func.date(original.c.receipt_datetime).label('day'),func.count().label('n'))
        .where(original.c.receipt_datetime>=start_receipt).group_by(func.date(original.c.receipt_datetime))).mappings().all()
    intake={date.fromisoformat(str(x['day'])):int(x['n']) for x in intake_rows}
    invalid=or_(finalinfo.c.final_count>1,finalinfo.c.unknown>0)
    open_at=and_(or_(finalinfo.c.final_count.is_(None),and_(finalinfo.c.final_count==1,finalinfo.c.unknown==0,finalinfo.c.marked_at>=cutoff)),
                 original.c.receipt_datetime<midnight(day))
    age=case((original.c.receipt_datetime>=midnight(day-timedelta(days=3)),0),
             (original.c.receipt_datetime>=midnight(day-timedelta(days=7)),1),else_=2)
    wip_rows=db.execute(select(age.label('bucket'),func.count().label('n')).select_from(jo).where(open_at).group_by(age)).mappings().all()
    ages=[0,0,0]
    for row in wip_rows:ages[row['bucket']]=row['n']
    invalid_count=db.execute(select(func.count()).select_from(jo).where(invalid)).scalar_one()
    # Start from the restricted date-bearing final samples. Do not join
    # every historic original receipt to every resampling receipt: on large
    # installations the planner may turn that join into a quadratic loop.
    candidate_q=(select(key(r).label('mid'),r.c.store_id,s.c.id.label('sample_id'),s.c.receipt_id,
        s.c.sample_type,s.c.finalized_at,r.c.specification_id)
        .select_from(s.join(r,s.c.receipt_id==r.c.id))
        .where(s.c.is_final.is_(True),s.c.finalized_at>=start_event,s.c.finalized_at<cutoff,*scope(r)))
    candidates=[dict(x) for x in db.execute(candidate_q).mappings()]
    finals=[]
    originals_by_key={};valid_keys=set()
    for part in batches([f['mid'] for f in candidates]):
        for row in db.execute(select(original).where(original.c.mid.in_(part))).mappings():
            originals_by_key[(row['mid'],row['store_id'])]=dict(row)
        # Reject duplicate/undated final evidence even outside the report period.
        grouped_mid=key(r)
        q=(select(grouped_mid.label('mid'),r.c.store_id,func.count(s.c.id).label('n'),
            func.sum(case((s.c.finalized_at.is_(None),1),else_=0)).label('unknown'))
            .select_from(r.join(s,s.c.receipt_id==r.c.id)).where(grouped_mid.in_(part),s.c.is_final.is_(True),*scope(r))
            .group_by(grouped_mid,r.c.store_id))
        for row in db.execute(q).mappings():
            if row['n']==1 and row['unknown']==0:valid_keys.add((row['mid'],row['store_id']))
    for candidate in candidates:
        k=(candidate['mid'],candidate['store_id']);orig=originals_by_key.get(k)
        if orig is None or k not in valid_keys:continue
        finals.append({**candidate,'initial_id':orig['id'],'initial_at':orig['receipt_datetime'],
                        'supplier_id':orig['supplier_id'],'material_id':orig['material_id'],
                        'supplier_name':orig['supplier_name'],'material_name':orig['material_name']})
    if not finals:return ranges,cutoff,intake,ages,invalid_count,[],{},{}
    # Materialize the *bounded* eligible final cohort once. Reusing its
    # complex CTE in every downstream query can make PostgreSQL repeat the
    # full-history aggregation and select poor nested-loop plans.
    eligible={(f['mid'],f['store_id']) for f in finals}
    chainmap=defaultdict(list);chainrows=[]
    for part in batches([f['mid'] for f in finals]):
        q=select(r.c.id,r.c.store_id,key(r).label('mid'),r.c.receipt_datetime,r.c.resample_sequence).where(
            key(r).in_(part),r.c.receipt_datetime<receipt_cutoff,*scope(r))
        for row in db.execute(q).mappings():
            if (row['mid'],row['store_id']) in eligible:
                x=dict(row);chainrows.append(x);chainmap[(x['mid'],x['store_id'])].append(x)
    receipt_ids=[row['id'] for row in chainrows]
    samplemap=defaultdict(list);disp=Disposition.__table__;decisions={};ev=ReceiptWorkflowLog.__table__;approved={}
    for part in batches(receipt_ids):
        for row in db.execute(select(s.c.id,s.c.receipt_id,s.c.sample_status,s.c.sample_type)
            .where(s.c.receipt_id.in_(part),s.c.sample_datetime<cutoff)).mappings():
            samplemap[row['receipt_id']].append(dict(row))
        for row in db.execute(select(disp.c.id,disp.c.receipt_id,disp.c.disposition,disp.c.decided_at)
            .where(disp.c.receipt_id.in_(part),disp.c.decided_at<cutoff)
            .order_by(disp.c.decided_at,disp.c.id)).mappings():decisions[row['receipt_id']]=dict(row)
        for row in db.execute(select(ev.c.sample_id,func.min(ev.c.changed_at).label('approved_at'))
            .where(ev.c.receipt_id.in_(part),ev.c.stage==10,ev.c.sample_id.is_not(None),
                ~ev.c.changes_json.contains('"Final sample"')).group_by(ev.c.sample_id)).mappings():approved[row['sample_id']]=row['approved_at']
    # Sample IDs were selected through the authorized, unique final-marker
    # query; only locked specification elements of those samples are loaded.
    sa=SpecificationAttribute.__table__;qa=QualityAttribute.__table__;tr=TestResult.__table__;elementmap=defaultdict(list)
    for part in batches([f['sample_id'] for f in finals]):
        for row in db.execute(select(s.c.id.label('sample_id'),qa.c.id.label('attribute_id'),qa.c.attribute_code,qa.c.attribute_name,
            tr.c.evaluation_status,tr.c.result_status)
            .select_from(s.join(r,r.c.id==s.c.receipt_id).join(sa,sa.c.specification_id==r.c.specification_id)
                .join(qa,qa.c.id==sa.c.attribute_id)
                .outerjoin(tr,and_(tr.c.sample_id==s.c.id,tr.c.specification_attribute_id==sa.c.id)))
            .where(s.c.id.in_(part),*scope(r))).mappings():elementmap[row['sample_id']].append(dict(row))
    for f in finals:
        f['day']=event_day(f['finalized_at']);decision=decisions.get(f['receipt_id'])
        f['outcome']=OUTCOMES.get(decision['disposition'],'pending') if decision else 'pending'
        initial={'id':f['initial_id'],'receipt_datetime':f['initial_at']}
        f['tat'],f['tat_excluded']=full_tat(initial,chainmap[(f['mid'],f['store_id'])],samplemap,decisions,
            {'receipt_id':f['receipt_id']},approved,cutoff)
    return ranges,cutoff,intake,ages,invalid_count,finals,elementmap,{'selected':selected}

def summarize(ranges,cutoff,intake,ages,invalid_count,finals,elementmap,day):
    metrics={};groups={};devs={};matrices={};trend=[];excluded={}
    for name,(start,end) in ranges.items():
        rr=[r for r in finals if start<=r['day']<=end]
        counts=empty_count();by_group={};by_mat=defaultdict(list);tatlist=[];matrix=defaultdict(list);reasons=defaultdict(int)
        for row in rr:
            add_outcome(counts,row['outcome'])
            g=by_group.setdefault((row['supplier_id'],row['material_id']),{'supplier_id':row['supplier_id'],'supplier':row['supplier_name'],
                'material_id':row['material_id'],'material':row['material_name'],**empty_count()})
            add_outcome(g,row['outcome']);by_mat[(row['material_id'],row['material_name'])].append(row)
            if row['tat'] is not None:
                tatlist.append(row['tat']);matrix[(row['supplier_id'],row['material_id'])].append(row['tat'])
            elif row['tat_excluded']:reasons[row['tat_excluded']]+=1
        tm=tat_metrics(tatlist)
        metrics[name]={'start':start.isoformat(),'end':end.isoformat(),'mid_count':sum(n for d,n in intake.items() if start<=d<=end),
                      **counts,'tat':tm}
        groups[name]=sorted(by_group.values(),key=lambda r:(r['supplier'],r['material']))
        excluded[name]=dict(reasons)
        # Material / element evidence: denominator is all final MIDs for that
        # material; missing and nonapplicable are distinct, no divide by zero.
        dev=[]
        for (mid,mat),mr in sorted(by_mat.items(),key=lambda p:p[0][1]):
            elems={};any_fail=0
            for row in mr:
                rows=elementmap.get(row['sample_id'],[])
                failed=False
                for el in rows:
                    e=elems.setdefault(el['attribute_id'],{'attribute_id':el['attribute_id'],'code':el['attribute_code'],'name':el['attribute_name'],'failed':0,'applicable':0,'evaluated':0})
                    e['applicable']+=1
                    if el['result_status']=='APPROVED' and el['evaluation_status'] in {'PASS','FAIL'}:
                        e['evaluated']+=1
                        if el['evaluation_status']=='FAIL':e['failed']+=1;failed=True
                any_fail+=int(failed)
            for e in elems.values():e.update(total=len(mr),percentage=100*e['failed']/len(mr))
            dev.append({'material_id':mid,'material':mat,'total':len(mr),'any_failed':any_fail,'any_percentage':100*any_fail/len(mr),
                        'elements':sorted(elems.values(),key=lambda e:e['code'])})
        devs[name]=dev
        # Weighted totals are computed from raw eligible MIDs, not group means.
        sup_rows=defaultdict(list);mat_rows=defaultdict(list)
        sup_names={};mat_names={}
        for r in groups[name]:sup_names[r['supplier_id']]=r['supplier'];mat_names[r['material_id']]=r['material']
        for (si,mi),rows in matrix.items():sup_rows[si]+=rows;mat_rows[mi]+=rows
        matrices[name]={
            'suppliers':[{'id':i,'name':n,**tat_metrics(sup_rows[i])} for i,n in sorted(sup_names.items(),key=lambda p:p[1])],
            'materials':[{'id':i,'name':n,**tat_metrics(mat_rows[i])} for i,n in sorted(mat_names.items(),key=lambda p:p[1])],
            'cells':[{'supplier_id':i,'material_id':j,**tat_metrics(rows)} for (i,j),rows in matrix.items()],
            'total':tm}
    finaldaily=defaultdict(int)
    for r in finals:finaldaily[r['day']]+=1
    for i in range(13,-1,-1):
        d=day-timedelta(days=i);trend.append({'date':d.isoformat(),'receipts':intake.get(d,0),'completed':finaldaily[d]})
    return {'day':day.isoformat(),'as_of':cutoff.isoformat()+'Z','periods':metrics,'wip':{'total':sum(ages),'buckets':dict(zip(('0-3','>3-7','>7'),ages)),
            'unknown_final_evidence':invalid_count},'groups':groups,'deviations':devs,'tat_matrix':matrices,'tat_excluded':excluded,
            'trend':trend,'methodology':METHOD}

def report_data(db,day,year_basis,store_ids=None,as_of=None):
    ranges,cutoff,intake,ages,invalid,finals,elements,_=load_data(db,day,year_basis,store_ids,as_of)
    return {**summarize(ranges,cutoff,intake,ages,invalid,finals,elements,day),'year_basis':year_basis}

@router.get('/lab-performance')
def lab_performance(day:date,year_basis:YTD='fy',store_ids:str|None=None,as_of:datetime|None=None,db:Session=Depends(get_db)):
    return report_data(db,day,year_basis,store_ids,as_of)

@router.get('/lab-performance/export')
def export_lab_performance(day:date,format:Literal['pdf','pptx','xlsx'],year_basis:YTD='fy',detail_period:Period='mtd',
                           store_ids:str|None=None,as_of:datetime|None=None,db:Session=Depends(get_db)):
    from .lab_performance_export import export_report
    data=report_data(db,day,year_basis,store_ids,as_of)
    # Resolve labels from the same authorized location inventory, never echo
    # arbitrary user input as a place or trust browser-supplied report rows.
    from .main import executive_locations
    selected=parse_scope(store_ids)
    places=executive_locations(db)
    data['locations']=[f"{s['plant_name']} / {s['sms_name']} / {s['store_name']}" for s in places if selected is None or s['id'] in selected]
    return export_report(data,format,detail_period)

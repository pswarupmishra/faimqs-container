"""Batch-level resampling KPIs, never quantities or duplicated sample rows."""
from collections import defaultdict
from datetime import date, datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from .date_scope import DateBasis, date_scope
from .database import get_db
from .performance import projected_rows, home_snapshot
from .models import Receipt, Sample, Disposition, Material, TestResult, SpecificationAttribute
from .executive_dimensions import summarize_dimensions

ACCEPTED={'ACCEPTED','ACCEPTED_WITH_DEVIATION','CONDITIONALLY_ACCEPTED'}
TERMINAL=ACCEPTED|{'REJECTED'}
router=APIRouter(prefix='/api/v1/dashboard',tags=['Executive overview'])

def summarize_resampling(receipts,samples,dispositions,start,end):
    chains=defaultdict(list);samplemap=defaultdict(list);decisions={};locations={}
    for r in receipts:chains[r.material_identity or r.id].append(r)
    for s in samples:samplemap[s.receipt_id].append(s)
    for d in sorted(dispositions,key=lambda d:(d.decided_at,d.id)):decisions[d.receipt_id]=d
    def empty():return {'mr_count':0,'initial_samples_created':0,'pending_initial_sampling_count':0,'pending_sampling_count':0,'cohort_batches':0,'resampled_batches':0,'repeat_batches':0,'resample_cycles':0,'resolved_resampled':0,'accepted_resampled':0,'excluded_chains':0,'outcomes':{'accepted':0,'deviation':0,'conditional':0,'rejected':0,'pending':0},'materials':{}}
    for chain in chains.values():
        chain.sort(key=lambda r:(r.resample_sequence,r.receipt_datetime,r.id))
        initial=chain[0]
        if initial.resample_sequence!=0 or (start is not None and not start<=initial.receipt_datetime<end):continue
        if not all((initial.plant_id,initial.sms_id,initial.store_id)):continue
        key=initial.store_id
        loc=locations.setdefault(key,empty())
        loc['mr_count']+=1
        loc['initial_samples_created']+=sum(getattr(s,'sample_type',None)=='INITIAL' for s in samplemap[initial.id])
        if initial.inspection_status in {'PENDING_SAMPLING','SAMPLING_IN_PROGRESS'}:
            loc['pending_initial_sampling_count']+=1
        latest=chain[-1]
        if (latest.plant_id,latest.sms_id,latest.store_id)==(initial.plant_id,initial.sms_id,initial.store_id) and latest.inspection_status in {'PENDING_SAMPLING','SAMPLING_IN_PROGRESS'}:
            loc['pending_sampling_count']+=1
        # A missing sequence cannot be counted as an observed resampling cycle.
        if [r.resample_sequence for r in chain]!=list(range(len(chain))) or any((r.plant_id,r.sms_id,r.store_id)!=(initial.plant_id,initial.sms_id,initial.store_id) for r in chain):
            loc['excluded_chains']+=1;continue
        loc['cohort_batches']+=1
        cycles=len(chain)-1
        if not cycles:continue
        loc['resampled_batches']+=1;loc['resample_cycles']+=cycles;loc['repeat_batches']+=int(cycles>=2)
        latest=chain[-1];decision=decisions.get(latest.id)
        resolved=bool(decision and decision.disposition in TERMINAL and decision.disposition==latest.inspection_status and samplemap[latest.id] and all(s.sample_status=='RESULTS_APPROVED' for s in samplemap[latest.id]) and decision.decided_at>=latest.receipt_datetime)
        outcome={'ACCEPTED':'accepted','ACCEPTED_WITH_DEVIATION':'deviation','CONDITIONALLY_ACCEPTED':'conditional','REJECTED':'rejected'}.get(latest.inspection_status,'pending') if resolved else 'pending'
        loc['outcomes'][outcome]+=1
        loc['resolved_resampled']+=int(resolved)
        loc['accepted_resampled']+=int(resolved and latest.inspection_status in ACCEPTED)
        material=loc['materials'].setdefault(initial.material_id,{'id':initial.material_id,'name':initial.material_name,'resampled_batches':0,'repeat_batches':0,'accepted':0,'rejected':0,'pending':0})
        material['resampled_batches']+=1;material['repeat_batches']+=int(cycles>=2)
        material['accepted']+=int(outcome in {'accepted','deviation','conditional'});material['rejected']+=int(outcome=='rejected');material['pending']+=int(outcome=='pending')
    for loc in locations.values():
        loc['resampling_rate']=100*loc['resampled_batches']/loc['cohort_batches'] if loc['cohort_batches'] else None
        loc['repeat_rate']=100*loc['repeat_batches']/loc['resampled_batches'] if loc['resampled_batches'] else None
        loc['avg_cycles']=loc['resample_cycles']/loc['resampled_batches'] if loc['resampled_batches'] else None
        loc['acceptance_rate']=100*loc['accepted_resampled']/loc['resolved_resampled'] if loc['resolved_resampled'] else None
        loc['materials']=sorted(loc['materials'].values(),key=lambda r:(-r['resampled_batches'],r['name']))
    return locations

@router.get('/resampling')
def resampling_report(date_from:date,date_to:date,db:Session=Depends(get_db),date_basis:DateBasis="mr"):
    if date_from>date_to or (date_to-date_from).days>=3650:raise HTTPException(400,'Select 1–3650 calendar days in order')
    return home_snapshot(db, "resampling", date_from, date_to, date_basis,
                         lambda: _resampling(db,date_from,date_to,date_basis))


def _resampling(db,date_from,date_to,date_basis):
    cohort=select(Receipt.material_identity).where(Receipt.resample_sequence==0,*date_scope(date_from,date_to,date_basis,Receipt,lifecycle=True))
    receipts=projected_rows(db.query(Receipt.id,Receipt.material_identity,Receipt.resample_sequence,Receipt.receipt_datetime,Receipt.plant_id,Receipt.sms_id,Receipt.store_id,Receipt.material_id,Receipt.inspection_status,Receipt.release_state,Receipt.supplier_id,Receipt.specification_id,Material.material_name).join(Material,Material.id==Receipt.material_id).filter(Receipt.material_identity.in_(cohort),Material.material_category=='FERRO_ALLOY'))
    receipt_ids=select(Receipt.id).where(Receipt.material_identity.in_(cohort))
    samples=projected_rows(db.query(Sample.receipt_id,Sample.sample_status,Sample.sample_type,Sample.is_final).filter(Sample.receipt_id.in_(receipt_ids)))
    dispositions=projected_rows(db.query(Disposition.id,Disposition.receipt_id,Disposition.disposition,Disposition.decided_at).filter(Disposition.receipt_id.in_(receipt_ids)))
    results=projected_rows(db.query(Sample.receipt_id,TestResult.result_status,TestResult.evaluation_status,SpecificationAttribute.attribute_id).join(TestResult,TestResult.sample_id==Sample.id).join(SpecificationAttribute,SpecificationAttribute.id==TestResult.specification_attribute_id).filter(Sample.receipt_id.in_(receipt_ids)))
    # The query already selected complete families on the requested clock.
    start=end=None
    locations=summarize_resampling(receipts,samples,dispositions,start,end)
    dimensions=summarize_dimensions(receipts,samples,dispositions,results,start,end)
    for key,loc in locations.items():loc['dimensions']=dimensions.get(key,{})
    return {'kpi_version':6,'date_from':date_from,'date_to':date_to,'generated_at':datetime.utcnow(),'locations':locations}


@router.get('/criticality')
def criticality_report(date_from:date,date_to:date,db:Session=Depends(get_db),date_basis:DateBasis="mr"):
    from .alerts_evaluation import location_criticality
    if date_from>date_to or (date_to-date_from).days>=3650:raise HTTPException(400,'Select 1–3650 calendar days in order')
    start=datetime.combine(date_from,datetime.min.time());end=datetime.combine(date_to+timedelta(days=1),datetime.min.time())
    return home_snapshot(db, "criticality", date_from, date_to, date_basis,
                         lambda: {'evidence_version':1,'locations':location_criticality(db,start,end,date_basis)})

"""MR-level waterfall details with the same cohort and partition as the KPI."""
from collections import defaultdict
from datetime import date,datetime,timedelta
from fastapi import Depends,HTTPException,Query
from sqlalchemy import select
from sqlalchemy.orm import Session
from .date_scope import DateBasis, date_scope
from .database import get_db
from .models import Receipt,Sample,Disposition,Material,Supplier,StoreLocation
from .executive_dimensions import lifecycle_bucket, sampling_pass, pass_result, PASS_OUTCOMES, MARKING
from .executive_resampling import router

@router.get('/lifecycle-details')
def lifecycle_details(date_from:date,date_to:date,store_id:str,bucket:str,search:str='',offset:int=Query(0,ge=0),limit:int=Query(25,ge=1,le=100),db:Session=Depends(get_db),date_basis:DateBasis="mr"):
    if date_from>date_to or (date_to-date_from).days>=3650:raise HTTPException(400,'Select 1–3650 calendar days in order')
    pass_key, separator, outcome = bucket.partition(':')
    combined = separator and pass_key == 'combined'
    stage_filter = separator and pass_key in ('pending_stage','other_stage')
    if stage_filter and outcome not in {'ready_to_mark','DRAFT','PENDING_SAMPLING','SAMPLING_IN_PROGRESS','SAMPLE_SENT_TO_LAB','LAB_IN_PROGRESS','RESULTS_AVAILABLE','UNDER_REVIEW','ON_HOLD',*PASS_OUTCOMES}:
        raise HTTPException(400,'Unknown workflow stage')
    if separator and not stage_filter and (pass_key not in ('single_pass','multi_pass','combined') or outcome not in PASS_OUTCOMES):
        raise HTTPException(400,'Unknown pass outcome')
    if not combined and not stage_filter and pass_key not in MARKING and pass_key not in {'total','marked_open','lifecycle_pending','single_pass','multi_pass','initial_created','no_initial','finalized','ready_to_mark','DRAFT','PENDING_SAMPLING','SAMPLING_IN_PROGRESS','SAMPLE_SENT_TO_LAB','LAB_IN_PROGRESS','RESULTS_AVAILABLE','UNDER_REVIEW','ON_HOLD','ACCEPTED','REJECTED','ACCEPTED_WITH_DEVIATION','CONDITIONALLY_ACCEPTED'}:raise HTTPException(400,'Unknown lifecycle category')
    if not db.get(StoreLocation,store_id):raise HTTPException(404,'Location not found')
    start=datetime.combine(date_from,datetime.min.time());end=datetime.combine(date_to+timedelta(days=1),datetime.min.time())
    cohort=select(Receipt.material_identity).join(Material,Material.id==Receipt.material_id).where(Receipt.resample_sequence==0,Receipt.store_id==store_id,*date_scope(date_from,date_to,date_basis,Receipt,lifecycle=True),Material.material_category=='FERRO_ALLOY')
    receipts=db.query(Receipt).filter(Receipt.material_identity.in_(cohort)).all()
    receipt_ids=select(Receipt.id).where(Receipt.material_identity.in_(cohort))
    samples=db.query(Sample).filter(Sample.receipt_id.in_(receipt_ids)).all()
    dispositions=db.query(Disposition).filter(Disposition.receipt_id.in_(receipt_ids)).order_by(Disposition.decided_at,Disposition.id).all()
    chains=defaultdict(list);samplemap=defaultdict(list);decisions={d.receipt_id:d for d in dispositions}
    for r in receipts:chains[r.material_identity or r.id].append(r)
    for sample in samples:samplemap[sample.receipt_id].append(sample)
    materials={m.id:m for m in db.query(Material).all()};suppliers={s.id:s for s in db.query(Supplier).all()}
    matches=[];term=search.casefold().strip()
    for chain in chains.values():
        chain.sort(key=lambda r:(r.resample_sequence,r.receipt_datetime,r.id));initial,latest=chain[0],chain[-1]
        if initial.resample_sequence!=0 or not all((initial.plant_id,initial.sms_id,initial.store_id)) or any((r.plant_id,r.sms_id,r.store_id)!=(initial.plant_id,initial.sms_id,initial.store_id) for r in chain):continue
        category=lifecycle_bucket(chain,samplemap,decisions)
        if stage_filter:
            if category != outcome:continue
            pending = pass_result(chain,samplemap,decisions)[1] == 'pending_final'
            if pending != (pass_key == 'pending_stage'):continue
        elif bucket=='lifecycle_pending':
            if category=='finalized':continue
        elif bucket=='marked_open':
            if category in ('no_initial','finalized') or pass_result(chain,samplemap,decisions)[1]!='marked_final':continue
        elif combined:
            if category=='no_initial' or pass_result(chain,samplemap,decisions)[0]!=outcome:continue
        elif pass_key in MARKING:
            if category=='no_initial' or pass_result(chain,samplemap,decisions)[1]!=pass_key:continue
        elif pass_key in ('single_pass','multi_pass'):
            if category=='no_initial' or sampling_pass(chain,samplemap)!=pass_key:continue
            if outcome and pass_result(chain,samplemap,decisions)[0]!=outcome:continue
        elif bucket!='total' and not (bucket=='initial_created' and category!='no_initial') and bucket!=category:continue
        m=materials[initial.material_id];supplier=suppliers[initial.supplier_id]
        item={'original_receipt_id':initial.id,'original_mr':initial.receipt_no,'received_at':initial.receipt_datetime,'latest_receipt_id':latest.id,'latest_mr':latest.receipt_no,'material_code':m.material_code,'material_name':m.material_name,'supplier_name':supplier.supplier_name,'supplier_batch':initial.supplier_batch_no,'internal_batch':initial.internal_batch_no,'material_identity':initial.material_identity,'sequence':latest.resample_sequence,'status':latest.inspection_status,'release_state':latest.release_state,'category':category,'samples':[{'sample_no':s.sample_no,'type':s.sample_type,'status':s.sample_status,'is_final':s.is_final} for s in samplemap[latest.id]]}
        if term and term not in ' '.join(str(v) for v in item.values()).casefold():continue
        matches.append(item)
    matches.sort(key=lambda r:(r['received_at'],r['original_mr']),reverse=True)
    return {'total':len(matches),'offset':offset,'limit':limit,'rows':matches[offset:offset+limit]}

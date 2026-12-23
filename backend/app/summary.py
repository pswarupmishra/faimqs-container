"""Shared supplier/material summary over original-MR cohorts and latest sampled dispositions."""
from datetime import date,datetime,time,timedelta
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Query
from sqlalchemy import func,case,and_,or_,select
from sqlalchemy.orm import Session,aliased
from .database import get_db
from .models import Receipt,Supplier,Material,Sample,Disposition
from .summary_export import ExportRequest,export_workbook

router=APIRouter(prefix='/api/v1/dashboard',tags=['Summary'])
FIELDS=('mid_count','total','accepted','deviation','conditional','rejected','pending','resampled','released','samples','final_marked','accepted_first_pass','accepted_multipass','deviation_first_pass','conditional_first_pass','rejected_first_pass')
OUTCOMES={'ACCEPTED':'accepted','ACCEPTED_WITH_DEVIATION':'deviation','CONDITIONALLY_ACCEPTED':'conditional','REJECTED':'rejected'}


def summarize(rows):
    totals={k:0 for k in FIELDS};suppliers={};materials={}
    for row in rows:
        supplier=suppliers.setdefault(row.supplier_id,{'id':row.supplier_id,'code':row.supplier_code,'name':row.supplier_name,**{k:0 for k in FIELDS}})
        material=materials.setdefault(row.material_id,{'id':row.material_id,'code':row.material_code,'name':row.material_name,**{k:0 for k in FIELDS}})
        for target in (totals,supplier,material):
            target['mid_count']+=row.mid_count
            target['total']+=row.count
            target[OUTCOMES.get(row.inspection_status,'pending')]+=row.count
            target['resampled']+=row.resampled
            target['released']+=row.released
            target['samples']+=row.samples
            target['final_marked']+=row.final_marked
            target['accepted_first_pass']+=row.accepted_first_pass
            target['accepted_multipass']+=row.accepted_multipass
            for key in ('deviation','conditional','rejected'):target[key+'_first_pass']+=getattr(row,key+'_first_pass')
    sort=lambda items:sorted(items.values(),key=lambda r:(-r['total'],r['code']))
    return {'totals':totals,'suppliers':sort(suppliers),'materials':sort(materials)}


from .date_scope import DateBasis, date_scope

def cohort(db,date_from,date_to,store_ids=None,date_basis="mr"):
    if date_from>date_to:raise HTTPException(400,'From date must be on or before To date.')
    if (date_to-date_from).days>=3650:raise HTTPException(400,'Select a period of no more than 3,650 days.')
    initial=aliased(Receipt)
    query=(db.query(initial).select_from(initial)
        .join(Supplier,Supplier.id==initial.supplier_id).join(Material,Material.id==initial.material_id)
        .filter(initial.resample_sequence==0,*date_scope(date_from,date_to,date_basis,initial,lifecycle=True)))
    if store_ids is not None:
        ids=list(dict.fromkeys(value.strip() for value in store_ids.split(',') if value.strip()))
        if len(ids)>500:raise HTTPException(400,'Select no more than 500 store locations.')
        query=query.filter(initial.store_id.in_(ids))
    return initial,query


def with_quality(db,initial,query):
    """Partition only selected MID families. Include all their later resamples."""
    original=func.coalesce(func.nullif(initial.material_identity,''),initial.id)
    selected=query.with_entities(original.label('mid')).cte('selected_mids')
    identity=func.coalesce(func.nullif(Receipt.material_identity,''),Receipt.id)
    members=db.query(Receipt.id,identity.label('mid'),Receipt.resample_sequence,
        Receipt.receipt_datetime,Receipt.inspection_status,Receipt.receipt_no).filter(
        identity.in_(select(selected.c.mid))).cte('family_members')
    m=members.c
    order=(m.resample_sequence.desc(),m.receipt_datetime.desc(),m.id.desc())
    latest_rank=db.query(m.id,m.mid,func.row_number().over(
        partition_by=m.mid,order_by=order).label('rn')).subquery()
    latest=aliased(Receipt)
    query=query.join(latest_rank,and_(latest_rank.c.mid==original,latest_rank.c.rn==1)).join(latest,latest.id==latest_rank.c.id)
    # Rank sampled receipts separately. Unsampled resamples retain the prior decision.
    per_receipt=db.query(Sample.receipt_id,func.count().label('n'),
        func.max(case((Sample.sample_type=='INITIAL',1),else_=0)).label('has_initial')
    ).filter(Sample.receipt_id.in_(select(m.id))).group_by(Sample.receipt_id).subquery()
    ranked=db.query(m.mid,m.id,m.resample_sequence,m.inspection_status,m.receipt_no,
        func.sum(per_receipt.c.n).over(partition_by=m.mid).label('samples'),
        func.max(case((m.resample_sequence==0,per_receipt.c.has_initial),else_=0)).over(partition_by=m.mid).label('started'),
        func.row_number().over(partition_by=m.mid,order_by=order).label('rn')
    ).select_from(members).join(per_receipt,per_receipt.c.receipt_id==m.id).subquery()
    decisions=db.query(Disposition.receipt_id,Disposition.disposition,
        func.row_number().over(partition_by=Disposition.receipt_id,
            order_by=(Disposition.decided_at.desc(),Disposition.id.desc())).label('rn')).filter(Disposition.receipt_id.in_(select(m.id))).subquery()
    sampled=db.query(ranked.c.mid,ranked.c.id,ranked.c.receipt_no,ranked.c.resample_sequence,ranked.c.samples,
        case((and_(ranked.c.started==1,ranked.c.inspection_status==decisions.c.disposition,
                   decisions.c.disposition.in_(OUTCOMES)),decisions.c.disposition)).label('outcome')
    ).select_from(ranked).outerjoin(decisions,and_(decisions.c.receipt_id==ranked.c.id,decisions.c.rn==1)
    ).filter(ranked.c.rn==1).subquery()
    return latest,sampled.c,query.outerjoin(sampled,sampled.c.mid==original)


@router.get('/summary')
def summary(date_from:date,date_to:date,db:Session=Depends(get_db),basis:Literal['mr','sampling']='mr',store_ids:str|None=None,date_basis:DateBasis="mr"):
    initial,query=cohort(db,date_from,date_to,store_ids,date_basis)
    latest,quality,query=with_quality(db,initial,query)
    final_samples=db.query(Sample.receipt_id.label('receipt_id')).filter(Sample.is_final==True).distinct().subquery()
    query=query.outerjoin(final_samples,final_samples.c.receipt_id==latest.id)
    rows=(query.with_entities(initial.supplier_id.label('supplier_id'),Supplier.supplier_code,Supplier.supplier_name,
        initial.material_id.label('material_id'),Material.material_code,Material.material_name,
        # Each MID has one sequence-zero receipt, so supplier/material/outcome groups are disjoint.
        func.count(func.distinct(func.nullif(func.trim(initial.material_identity), ''))).label('mid_count'),
        quality.outcome.label('inspection_status'),func.count(initial.id).label('count'),
        func.sum(case((and_(quality.outcome=='ACCEPTED',quality.resample_sequence==0),1),else_=0)).label('accepted_first_pass'),
        func.sum(case((and_(quality.outcome=='ACCEPTED_WITH_DEVIATION',quality.resample_sequence==0),1),else_=0)).label('deviation_first_pass'),
        func.sum(case((and_(quality.outcome=='CONDITIONALLY_ACCEPTED',quality.resample_sequence==0),1),else_=0)).label('conditional_first_pass'),
        func.sum(case((and_(quality.outcome=='REJECTED',quality.resample_sequence==0),1),else_=0)).label('rejected_first_pass'),
        func.sum(case((and_(quality.outcome=='ACCEPTED',quality.resample_sequence>0),1),else_=0)).label('accepted_multipass'),
        func.sum(func.coalesce(quality.samples,0)).label('samples'),
        func.sum(case((latest.resample_sequence>0,1),else_=0)).label('resampled'),
        func.sum(case((latest.release_state=='RELEASED',1),else_=0)).label('released'),
        func.sum(case((and_(latest.release_state=='RELEASED',final_samples.c.receipt_id.isnot(None)),1),else_=0)).label('final_marked'))
        .group_by(initial.supplier_id,Supplier.supplier_code,Supplier.supplier_name,initial.material_id,
                  Material.material_code,Material.material_name,quality.outcome).all())
    result=summarize(rows)
    if basis=='sampling':
        # Aggregate samples separately so one-to-many joins never inflate MR context.
        original,sample_query=cohort(db,date_from,date_to,store_ids,date_basis)
        member=aliased(Receipt)
        original_identity=func.coalesce(func.nullif(original.material_identity,''),original.id)
        member_identity=func.coalesce(func.nullif(member.material_identity,''),member.id)
        sample_query=sample_query.join(member,member_identity==original_identity).join(Sample,Sample.receipt_id==member.id)
        sample_rows=sample_query.with_entities(
            original.supplier_id.label('supplier_id'),original.material_id.label('material_id'),
            member.inspection_status.label('status'),member.release_state.label('release'),
            member.resample_sequence.label('sequence'),Sample.is_final.label('final'),
            func.count(Sample.id).label('count')).group_by(
                original.supplier_id,original.material_id,member.inspection_status,member.release_state,
                member.resample_sequence,Sample.is_final).all()
        keys=['accepted','deviation','conditional','rejected','released','final_marked','sample_pending','resampling_samples','accepted_multipass',
              *[key+'_first_pass' for key in OUTCOMES.values()]]
        for target in [result['totals'],*result['suppliers'],*result['materials']]:
            target.update({key:0 for key in keys})
        suppliers={r['id']:r for r in result['suppliers']};materials={r['id']:r for r in result['materials']}
        for row in sample_rows:
            outcome=OUTCOMES.get(row.status,'sample_pending')
            for target in (result['totals'],suppliers[row.supplier_id],materials[row.material_id]):
                target[outcome]+=row.count
                if outcome!='sample_pending' and row.sequence==0:target[outcome+'_first_pass']+=row.count
                if row.sequence>0:target['resampling_samples']+=row.count
                if outcome=='accepted' and row.sequence>0:target['accepted_multipass']+=row.count
                if row.release=='RELEASED':
                    target['released']+=row.count
                    if row.final:target['final_marked']+=row.count
    return {'date_from':date_from.isoformat(),'date_to':date_to.isoformat(),'basis':basis,**result}


@router.get('/summary/supplier-details')
def supplier_details(supplier_id:str,date_from:date,date_to:date,bucket:str,search:str=Query('',max_length=200),
                     offset:int=Query(0,ge=0),limit:int=Query(25,ge=1,le=100),db:Session=Depends(get_db),basis:Literal['mr','sampling']='mr',store_ids:str|None=None,date_basis:DateBasis="mr"):
    if bucket not in {'total',*OUTCOMES.values(),'pending'}:raise HTTPException(400,'Unknown summary outcome.')
    if not db.get(Supplier,supplier_id):raise HTTPException(404,'Supplier not found.')
    if basis=='sampling':return sampling_details(db,supplier_id,date_from,date_to,bucket,search,offset,limit,store_ids,date_basis)
    initial,query=cohort(db,date_from,date_to,store_ids,date_basis)
    query=query.filter(initial.supplier_id==supplier_id)
    latest,quality,query=with_quality(db,initial,query)
    if bucket=='pending':query=query.filter(quality.outcome.is_(None))
    elif bucket!='total':query=query.filter(quality.outcome==next(status for status,key in OUTCOMES.items() if key==bucket))
    bucket_total=query.count()
    term=search.strip()
    if term:
        query=query.filter(or_(*[column.icontains(term,autoescape=True) for column in
            (initial.receipt_no,latest.receipt_no,Material.material_code,Material.material_name,
             initial.supplier_batch_no,initial.internal_batch_no,initial.material_identity,latest.inspection_status,quality.receipt_no,quality.outcome)]))
    total=query.count() if term else bucket_total
    page=query.with_entities(initial,latest,Material,quality.id,quality.receipt_no,quality.outcome).order_by(initial.receipt_datetime.desc(),initial.id.desc()).offset(offset).limit(limit).all()
    ids=[row[3] for row in page if row[3]];samplemap={}
    for sample in db.query(Sample).filter(Sample.receipt_id.in_(ids)).order_by(Sample.sample_datetime,Sample.id).all():
        samplemap.setdefault(sample.receipt_id,[]).append({'sample_no':sample.sample_no,'type':sample.sample_type,'status':sample.sample_status,'is_final':sample.is_final})
    rows=[{'original_mr':original.receipt_no,'received_at':original.receipt_datetime.isoformat()+'Z',
           'original_receipt_id':original.id,'latest_mr':current.receipt_no,'latest_receipt_id':current.id,
           'supplier_batch':original.supplier_batch_no,'internal_batch':original.internal_batch_no,
           'material_code':material.material_code,'material_name':material.material_name,
           'material_identity':original.material_identity,'sequence':current.resample_sequence,
           'status':current.inspection_status,'release_state':current.release_state,'samples':samplemap.get(sampled_id,[]),
           'quality_receipt_id':sampled_id,'quality_receipt':sampled_no,'outcome':outcome}
          for original,current,material,sampled_id,sampled_no,outcome in page]
    return {'bucket':bucket,'bucket_total':bucket_total,'total':total,'offset':offset,'limit':limit,'rows':rows}


def sampling_details(db,supplier_id,date_from,date_to,bucket,search,offset,limit,store_ids,date_basis):
    original,query=cohort(db,date_from,date_to,store_ids,date_basis)
    member=aliased(Receipt)
    original_identity=func.coalesce(func.nullif(original.material_identity,''),original.id)
    member_identity=func.coalesce(func.nullif(member.material_identity,''),member.id)
    query=query.join(member,member_identity==original_identity).join(Sample,Sample.receipt_id==member.id).filter(original.supplier_id==supplier_id)
    if bucket=='pending':query=query.filter(or_(member.inspection_status.is_(None),~member.inspection_status.in_(OUTCOMES)))
    elif bucket!='total':query=query.filter(member.inspection_status==next(status for status,key in OUTCOMES.items() if key==bucket))
    bucket_total=query.count()
    term=search.strip()
    if term:
        query=query.filter(or_(*[column.icontains(term,autoescape=True) for column in
            (original.receipt_no,member.receipt_no,Sample.sample_no,Material.material_code,Material.material_name,
             member.supplier_batch_no,member.internal_batch_no,original.material_identity,member.inspection_status)]))
    total=query.count() if term else bucket_total
    page=query.with_entities(original,member,Material,Sample).order_by(Sample.sample_datetime.desc(),Sample.id.desc()).offset(offset).limit(limit).all()
    rows=[{'sample_id':sample.id,'sample_no':sample.sample_no,'sampled_at':sample.sample_datetime.isoformat()+'Z' if sample.sample_datetime else None,
           'original_mr':initial.receipt_no,'received_at':initial.receipt_datetime.isoformat()+'Z',
           'original_receipt_id':initial.id,'latest_mr':receipt.receipt_no,'latest_receipt_id':receipt.id,
           'supplier_batch':receipt.supplier_batch_no,'internal_batch':receipt.internal_batch_no,
           'material_code':material.material_code,'material_name':material.material_name,
           'material_identity':initial.material_identity,'sequence':receipt.resample_sequence,
           'status':receipt.inspection_status,'release_state':receipt.release_state,
           'samples':[{'sample_no':sample.sample_no,'type':sample.sample_type,'status':sample.sample_status,'is_final':sample.is_final}]}
          for initial,receipt,material,sample in page]
    return {'basis':'sampling','bucket':bucket,'bucket_total':bucket_total,'total':total,'offset':offset,'limit':limit,'rows':rows}


@router.post('/summary/excel')
def summary_excel(data:ExportRequest):
    return export_workbook(data)

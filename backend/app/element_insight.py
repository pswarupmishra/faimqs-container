"""Read-only element specifications and approved observation history."""
from datetime import datetime,timedelta
from fastapi import HTTPException
from sqlalchemy.orm import joinedload,aliased
from sqlalchemy import func
from sqlalchemy import select
from .tat_report import TERMINAL
from .models import Receipt,Sample,TestResult,Specification,SpecificationAttribute,SpecificationVersionLog,Disposition

def element_insight(rid,attribute_spec_id,scope,days,limit,db,population="all",sample_selection="all",date_basis="mr"):
    receipt=db.get(Receipt,rid);attribute=db.get(SpecificationAttribute,attribute_spec_id)
    if not receipt or not attribute or attribute.specification_id!=receipt.specification_id:raise HTTPException(404,'Receipt specification attribute not found')
    if population not in {'all','completed','final'} or sample_selection not in {'all','initial','final'}:raise HTTPException(400,'Invalid sample population')
    if scope not in {'historical','all'}:raise HTTPException(400,'Invalid trend scope')
    if not 1<=days<=3650 or not 1<=limit<=1000:raise HTTPException(400,'Invalid trend window')
    specs=db.query(Specification).options(joinedload(Specification.attributes).joinedload(SpecificationAttribute.attribute)).filter(Specification.material_id==receipt.material_id).order_by(Specification.created_at.desc(),Specification.id).all()
    logs=db.query(SpecificationVersionLog).filter(SpecificationVersionLog.material_id==receipt.material_id).order_by(SpecificationVersionLog.changed_at,SpecificationVersionLog.id).all()
    revision={log.new_specification_id:log for log in logs}
    def num(v):return float(v) if v is not None else None
    versions=[]
    for spec in specs:
        log=revision.get(spec.id)
        versions.append({'id':spec.id,'version':spec.version,'status':spec.status,'created_at':spec.created_at,'approved_at':spec.approved_at,'revised_at':log.changed_at if log else spec.created_at,'revised_by':log.changed_by if log else None,'change_summary':log.change_summary if log else None,'effective_from':spec.effective_from,'effective_to':spec.effective_to,'attributes':[{'code':a.attribute.attribute_code,'name':a.attribute.attribute_name,'unit':a.attribute.uom,'lsl':num(a.lsl),'aim':num(a.aim_value),'usl':num(a.usl),'target':a.target_value} for a in sorted(spec.attributes,key=lambda a:(a.display_sequence,a.id))]})
    now=datetime.utcnow()
    original=aliased(Receipt)
    mr_date=select(original.receipt_datetime).where(original.material_identity==Receipt.material_identity,
        original.resample_sequence==0).correlate(Receipt).scalar_subquery()
    clock={'mr':func.coalesce(mr_date,Receipt.receipt_datetime),'sample':Sample.sample_datetime,
           'event':TestResult.entered_at}[date_basis]
    query=db.query(TestResult).join(Sample,TestResult.sample_id==Sample.id).join(Receipt,Sample.receipt_id==Receipt.id).join(SpecificationAttribute,TestResult.specification_attribute_id==SpecificationAttribute.id).options(joinedload(TestResult.sample),joinedload(TestResult.specification_attribute)).filter(SpecificationAttribute.attribute_id==attribute.attribute_id,TestResult.numeric_result.isnot(None),clock>=now-timedelta(days=days),clock<=now)
    final_only=population=='final' or (population=='all' and sample_selection=='final')
    if population=='completed' or final_only:
        latest_decision=select(Disposition.disposition).where(Disposition.receipt_id==Receipt.id).order_by(Disposition.decided_at.desc(),Disposition.id.desc()).limit(1).correlate(Receipt).scalar_subquery()
        query=query.filter(TestResult.result_status=='APPROVED',Sample.sample_status=='RESULTS_APPROVED',Receipt.inspection_status.in_(TERMINAL),latest_decision==Receipt.inspection_status)
    if final_only:query=query.filter(Sample.is_final.is_(True))
    if population=='all' and sample_selection=='initial':query=query.filter(Receipt.resample_sequence==0,Sample.sample_type=='INITIAL')
    if scope=='historical':query=query.filter(Receipt.supplier_id==receipt.supplier_id,Receipt.material_id==receipt.material_id)
    total=query.count();rows=query.add_columns(clock).order_by(clock.desc(),TestResult.id.desc()).limit(limit).all()
    receipts={r.id:r for r in db.query(Receipt).options(joinedload(Receipt.supplier),joinedload(Receipt.material),joinedload(Receipt.specification)).filter(Receipt.id.in_({row.sample.receipt_id for row,_ in rows})).all()} if rows else {}
    points=[]
    for row,observed_at in reversed(rows):
        sample=row.sample;r=receipts[sample.receipt_id];a=row.specification_attribute
        points.append({'id':row.id,'sample_id':sample.id,'sample_no':sample.sample_no,'sample_status':sample.sample_status,'result_status':row.result_status,'is_final':sample.is_final,'sample_type':sample.sample_type,'receipt_id':r.id,'receipt_no':r.receipt_no,'date':observed_at,'value':num(row.numeric_result),'supplier':r.supplier.supplier_name,'material':r.material.material_name,'unit':a.attribute.uom,'version':r.specification.version,'lsl':num(a.lsl),'aim':num(a.aim_value),'usl':num(a.usl),'series':f'{r.supplier_id}:{r.material_id}:{a.attribute.uom or ""}'})
    return {'versions':versions,'points':points,'total':total,'limit':limit,'scope':scope,'days':days,'population':population,'sample_selection':sample_selection,'code':attribute.attribute.attribute_code,'name':attribute.attribute.attribute_name,'unit':attribute.attribute.uom,'basis':'Numeric results filtered by sample population, ordered by the selected date basis. Completed means an approved sample/result and a latest matching terminal receipt disposition. Final additionally requires the explicit final flag. Each point uses its locked specification. All trends includes all materials and suppliers for this element; units must be viewed separately.'}

"""Batch reference report. Filter samples, group receipts, then filter and page references."""
import csv
import io
import json
import re
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import String, and_, case, cast, func, literal, or_, select
from sqlalchemy.orm import Session

from .database import get_db
from .date_scope import DateBasis, date_scope, identity, within
from .models import Material, Receipt as R, Sample as S, SpecificationAttribute, Supplier, TestResult
from .report_scope import receipt_scope, selected_samples

router = APIRouter(prefix='/api/v1/analysis', tags=['Analysis'])
ANALYSIS_REFERENCE_FIELDS = {
    'material_identity', 'supplier_batch_no', 'internal_batch_no', 'receipt_no',
    'grn_no', 'po_no', 'vehicle_no', 'plant_code', 'sms_code', 'store_code',
}


def reference_expression(fields):
    parts = [func.trim(getattr(R, field)) for field in fields]
    key = parts[0]
    for part in parts[1:]:
        key = key + literal(' | ') + part
    complete = and_(*(func.coalesce(p, '') != '' for p in parts))
    return case((complete, key), else_=literal('Receipt ') + R.receipt_no)


def match(columns, text, numeric=False):
    value = text.strip()
    comparison = re.match(r'^(>=|<=|!=|=|>|<)\s*(.*)$', value)
    if comparison:
        op, value = comparison.groups()
        if op in ('=', '!='):
            exact = or_(*(func.lower(cast(c, String)) == value.lower() for c in columns))
            return exact if op == '=' else ~exact
        if not numeric:
            raise HTTPException(400, 'Use numeric comparisons on count or sampling sequence columns.')
        try:
            number = float(value.replace(',', ''))
        except ValueError:
            raise HTTPException(400, 'Enter a number after the comparison operator.')
        return columns[0].op(op)(number)
    return or_(*(cast(c, String).icontains(value, autoescape=True) for c in columns))


def csv_rows(rows):
    output = io.StringIO()
    writer = csv.writer(output)
    fields = ['reference_id','latest_receipt_no','receipt_datetime','supplier_code','supplier_name',
              'material_code','material_name','receipt_count','numeric_attributes','status',
              'resample_sequence','material_identity']
    writer.writerow(fields)
    yield '\ufeff' + output.getvalue()
    output.seek(0)
    output.truncate()
    for row in rows:
        writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(('=', '+', '-', '@')) else v
                         for v in (row[k] for k in fields)])
        if output.tell() >= 65536:
            yield output.getvalue()
            output.seek(0)
            output.truncate()
    if output.tell():
        yield output.getvalue()


@router.get('/references')
def references(db:Session=Depends(get_db), reference_fields:str='material_identity',
               store_ids:str|None=None, supplier_id:str|None=None, material_id:str|None=None,
               search:str='', date_from:date|None=None, date_to:date|None=None, date_basis:DateBasis='mr',
               sample_filter:Literal['all','final','latest']='all',
               approval:Literal['all','approved','unapproved']='all',
               grid_search:str='', headers:str='{}', sort:int=1, direction:Literal['asc','desc']='desc',
               page:int=1, size:int=25, export:bool=False):
    fields = reference_fields.split(',')
    if not set(fields)<=ANALYSIS_REFERENCE_FIELDS or len(set(fields))!=len(fields):
        raise HTTPException(400,'Select valid reference fields.')
    if not 0<=sort<8 or page<1 or not 1<=size<=100:
        raise HTTPException(400,'Invalid sort or page.')
    try:
        filters = json.loads(headers)
        if not isinstance(filters, dict) or any(k not in list('01234567') or not isinstance(v,str)
                                                for k,v in filters.items()):
            raise ValueError
    except ValueError:
        raise HTTPException(400,'Invalid column filters.')

    scope = receipt_scope(store_ids) + date_scope(date_from,date_to,date_basis)
    if supplier_id:
        scope.append(R.supplier_id==supplier_id)
    if material_id:
        scope.append(R.material_id==material_id)
    if search.strip():
        scope.append(or_(*(getattr(R,k).icontains(search.strip(),autoescape=True) for k in
                           ('receipt_no','supplier_batch_no','internal_batch_no','po_no','grn_no','vehicle_no','material_identity'))))
    sample_rules = []
    if sample_filter!='all':
        sample_rules.append(S.id.in_(selected_samples(sample_filter)))
    if approval!='all':
        approved = S.sample_status=='RESULTS_APPROVED'
        sample_rules.append(approved if approval=='approved' else ~approved)
    if date_basis=='sample':
        sample_rules.extend(within(S.sample_datetime,date_from,date_to,date_basis))
    scoped = select(R.id,identity(R).label('mid'),reference_expression(fields).label('ref'),
                    R.receipt_datetime).where(*scope).cte('scoped')
    samples = select(S.id,S.receipt_id,S.sample_status,S.is_final).join(
        scoped,scoped.c.id==S.receipt_id).where(*sample_rules).cte('eligible')
    if sample_rules:
        scope_ids = select(samples.c.receipt_id)
        members = select(scoped).where(scoped.c.id.in_(scope_ids)).cte('members')
    else:
        members = scoped
    m = members.c
    ranked = select(m.id,m.ref,func.count().over(partition_by=m.ref).label('receipt_count'),
                    func.row_number().over(partition_by=m.ref,order_by=(m.receipt_datetime.desc(),m.id.desc())).label('rn')
                    ).cte('ranked')
    attrs = select(m.ref,func.count(func.distinct(SpecificationAttribute.attribute_id)).label('n')).select_from(
        members).join(samples,samples.c.receipt_id==m.id).join(TestResult,TestResult.sample_id==samples.c.id).join(
        SpecificationAttribute,SpecificationAttribute.id==TestResult.specification_attribute_id
        ).where(TestResult.numeric_result.isnot(None)).group_by(m.ref).cte('attrs')
    numeric = func.coalesce(attrs.c.n,0)
    columns = [[ranked.c.ref],[R.receipt_no,R.receipt_datetime],[Supplier.supplier_code,Supplier.supplier_name],
               [Material.material_code,Material.material_name],[ranked.c.receipt_count],[numeric],
               [R.inspection_status],[R.resample_sequence,R.material_identity,
               case((R.resample_sequence==0,'Initial'),else_='Resampling')]]
    query = select(ranked.c.ref.label('reference_id'),R.id.label('latest_receipt_id'),
                   R.receipt_no.label('latest_receipt_no'),R.receipt_datetime, Supplier.supplier_code,
                   Supplier.supplier_name, Material.material_code,Material.material_name,ranked.c.receipt_count,
                   numeric.label('numeric_attributes'),R.inspection_status.label('status'),
                   R.resample_sequence,R.material_identity).select_from(ranked).join(R,R.id==ranked.c.id).join(
                   Supplier,Supplier.id==R.supplier_id).join(Material,Material.id==R.material_id).outerjoin(
                   attrs,attrs.c.ref==ranked.c.ref).where(ranked.c.rn==1)
    for k,v in filters.items():
        if v.strip():
            query = query.where(match(columns[int(k)],v,k in ('4','5','7')))
    if grid_search.strip():
        query = query.where(or_(*(cast(c,String).icontains(grid_search.strip(),autoescape=True)
                                   for group in columns for c in group)))
    filtered = query.cte('filtered')
    f = filtered.c
    key = [f.reference_id,f.receipt_datetime,f.supplier_name,f.material_name,f.receipt_count,
           f.numeric_attributes,f.status,f.resample_sequence][sort]
    ordered = select(filtered).order_by(key.desc() if direction=='desc' else key.asc(),f.reference_id)
    if export:
        return StreamingResponse(csv_rows(db.execute(ordered).mappings()),media_type='text/csv',
                                 headers={'Content-Disposition':'attachment; filename="batch-references.csv"'})
    count = func.count
    totals = db.execute(select(count(func.distinct(m.mid)).label('mids'),count(func.distinct(m.id)).label('receipts'),
        count(samples.c.id).label('samples'),count(case((samples.c.sample_status=='RESULTS_APPROVED',1))).label('approved'),
        count(case((samples.c.is_final,1))).label('final'),count(func.distinct(m.ref)).label('references'))
        .select_from(members).join(filtered,f.reference_id==m.ref).outerjoin(samples,samples.c.receipt_id==m.id)).mappings().one()
    page = min(page,max(1,(totals['references']+size-1)//size))
    rows = db.execute(ordered.limit(size).offset((page-1)*size)).mappings().all()
    flags = dict(db.execute(select(R.id,R.can_resample).where(R.id.in_([r.latest_receipt_id for r in rows]))).all())
    return {'counts':dict(totals),'page':page,'batches':[dict(r,can_resample=flags[r.latest_receipt_id]) for r in rows]}

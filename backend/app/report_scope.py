"""Shared report scope. Ranking precedes date/location filters to preserve history."""
from fastapi import HTTPException
from sqlalchemy import select,func
from .models import Receipt,Sample

MODES={'all','final','latest'}
def parse_scope(store_ids=None,sample_filter='all'):
    if sample_filter not in MODES:raise HTTPException(400,'Invalid sample filter')
    ids=None if store_ids is None else set(x.strip() for x in store_ids.split(',') if x.strip())
    if ids is not None and len(ids)>500:raise HTTPException(400,'Select no more than 500 store locations.')
    return ids

def selected_samples(sample_filter='all'):
    parse_scope(sample_filter=sample_filter)
    query=select(Sample.id)
    if sample_filter=='final':query=query.where(Sample.is_final.is_(True))
    if sample_filter=='latest':
        ranked=select(Receipt.id.label('id'),func.row_number().over(partition_by=func.coalesce(Receipt.material_identity,Receipt.id),order_by=(Receipt.resample_sequence.desc(),Receipt.receipt_datetime.desc(),Receipt.id.desc())).label('rank')).subquery()
        query=query.where(Sample.receipt_id.in_(select(ranked.c.id).where(ranked.c.rank==1)))
    return query

def receipt_scope(store_ids=None,sample_filter='all',receipt=Receipt):
    ids=parse_scope(store_ids,sample_filter)
    filters=[]
    if ids is not None:filters.append(receipt.store_id.in_(ids))
    # All preserves receipts awaiting their first sample; narrower modes require a matching sample.
    if sample_filter!='all':filters.append(receipt.id.in_(select(Sample.receipt_id).where(Sample.id.in_(selected_samples(sample_filter)))))
    return filters

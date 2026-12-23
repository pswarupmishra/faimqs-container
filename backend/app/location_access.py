"""Apply each authenticated user's allowed stores before queries are aggregated."""
from sqlalchemy import event, select
from sqlalchemy.orm import with_loader_criteria
from .models import (Plant, SmsLocation, StoreLocation, Receipt, ReceiptWorkflowLog,
                     Sample, TestResult, Disposition, AttentionEvent)


def assigned(user):
    primary = [user.location.store_id] if user.location else []
    return primary + sorted(x.store_id for x in user.additional_locations if x.store_id not in primary)


def restrict_session(db, sites):
    if sites is None:
        return
    stores = tuple(s['id'] for s in sites)
    db.info['stores'] = stores
    receipt = Receipt.__table__.alias('allowed_receipts')
    sample = Sample.__table__.alias('allowed_samples')
    receipts = select(receipt.c.id).where(receipt.c.store_id.in_(stores)).correlate(None)
    samples = select(sample.c.id).where(sample.c.receipt_id.in_(receipts)).correlate(None)
    rules = {
        Plant: Plant.id.in_({s['plant_id'] for s in sites}),
        SmsLocation: SmsLocation.id.in_({s['sms_id'] for s in sites}),
        StoreLocation: StoreLocation.id.in_(stores),
        Receipt: Receipt.store_id.in_(stores),
        Sample: Sample.receipt_id.in_(receipts),
        Disposition: Disposition.receipt_id.in_(receipts),
        ReceiptWorkflowLog: ReceiptWorkflowLog.receipt_id.in_(receipts),
        AttentionEvent: AttentionEvent.receipt_id.in_(receipts),
        TestResult: TestResult.sample_id.in_(samples),
    }
    options = [with_loader_criteria(model, condition, include_aliases=True,
                                    propagate_to_loaders=False) for model,condition in rules.items()]

    @event.listens_for(db, 'do_orm_execute')
    def apply_scope(query):
        if query.is_orm_statement and (query.is_select or query.is_update or query.is_delete):
            query.statement = query.statement.options(*options)

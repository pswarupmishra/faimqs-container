"""Date ranges select MR families, individual samples or workflow activity."""
from datetime import date, datetime, timedelta
from typing import Literal

from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import aliased

from .models import Receipt, ReceiptWorkflowLog, Sample

DateBasis = Literal["mr", "sample", "event"]
IST_OFFSET = timedelta(hours=5, minutes=30)


def bounds(start, end, basis):
    try:
        start = date.fromisoformat(start) if isinstance(start, str) else start
        end = date.fromisoformat(end) if isinstance(end, str) else end
        if start and end and start > end:
            raise ValueError
        offset = IST_OFFSET if basis != "mr" else timedelta()
        lo = datetime.combine(start, datetime.min.time()) - offset if start and start > date.min else None
        hi = datetime.combine(end + timedelta(days=1), datetime.min.time()) - offset if end and end < date.max else None
        return lo, hi
    except ValueError:
        raise HTTPException(400, "Select a valid date range (YYYY-MM-DD).")


def within(column, start, end, basis):
    lo, hi = bounds(start, end, basis)
    return ([column >= lo] if lo else []) + ([column < hi] if hi else [])


def identity(receipt):
    return func.coalesce(func.nullif(receipt.material_identity, ''), receipt.id)


def date_scope(start, end, basis, receipt=Receipt, *, lifecycle=False):
    if not (start or end):
        return []
    source = aliased(Receipt)
    if basis == 'mr':
        if lifecycle:
            return within(receipt.receipt_datetime, start, end, basis)
        members = select(identity(source)).where(source.resample_sequence == 0,
            *within(source.receipt_datetime, start, end, basis))
    else:
        target, timestamp = ((Sample, Sample.sample_datetime) if basis == 'sample'
                             else (ReceiptWorkflowLog, ReceiptWorkflowLog.changed_at))
        matches = select(target.receipt_id).where(*within(timestamp, start, end, basis)).correlate(None)
        if not lifecycle:
            return [receipt.id.in_(matches)]
        members = select(identity(source)).where(source.id.in_(matches))
    return [identity(receipt).in_(members)]

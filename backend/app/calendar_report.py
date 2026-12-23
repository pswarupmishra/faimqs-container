"""Read-only month report; auth and report permissions are enforced by main middleware."""
from calendar import monthrange
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from .calendar_counts import summarize_calendar, KEYS
from .database import get_db
from .date_scope import identity
from .models import Receipt, Sample, Disposition, Material
from .report_scope import parse_scope

router = APIRouter(prefix="/api/v1/reports", tags=["MID Calendar"])


@router.get("/mid-calendar")
def mid_calendar(month: str, store_ids: str | None = None, db: Session = Depends(get_db)):
    try:
        if len(month) != 7:
            raise ValueError
        start = date.fromisoformat(month + "-01")
        end = start + timedelta(days=monthrange(start.year, start.month)[1])
    except (ValueError, OverflowError):
        raise HTTPException(400, "Select a valid month (YYYY-MM).")
    locations = parse_scope(store_ids)
    initial = aliased(Receipt)
    cohort = (
        select(identity(initial))
        .join(Material, Material.id == initial.material_id)
        .where(initial.resample_sequence == 0,
               initial.receipt_datetime >= datetime.combine(start, datetime.min.time()),
               initial.receipt_datetime < datetime.combine(end, datetime.min.time()),
               Material.material_category == "FERRO_ALLOY")
    )
    if locations is not None:
        cohort = cohort.where(initial.store_id.in_(locations))
    # Select all sequences, even when a later resample occurs outside the report month.
    receipts = (
        db.query(Receipt.id, Receipt.material_identity, Receipt.resample_sequence,
                 Receipt.receipt_datetime, Receipt.inspection_status)
        .filter(identity(Receipt).in_(cohort)).all()
    )
    members = select(Receipt.id).where(identity(Receipt).in_(cohort))
    samples = db.query(Sample.receipt_id, Sample.sample_status, Sample.is_final).filter(
        Sample.receipt_id.in_(members)).all()
    dispositions = db.query(Disposition.id, Disposition.receipt_id, Disposition.disposition,
                            Disposition.decided_at).filter(Disposition.receipt_id.in_(members)).all()
    days = summarize_calendar(receipts, samples, dispositions)
    return {
        "month": month,
        "days": days,
        "totals": {key: sum(row[key] for row in days.values()) for key in KEYS},
    }

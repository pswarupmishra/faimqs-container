"""Read-only month report; auth and report permissions are enforced by main middleware."""
from calendar import monthrange
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased, joinedload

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
    days = calendar_data(db, start, end, store_ids)
    return {
        "month": month,
        "days": days,
        "totals": {key: sum(row[key] for row in days.values()) for key in KEYS},
    }


def calendar_data(db, start, end, store_ids, on_mid=None):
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
    query = (
        db.query(Receipt.id, Receipt.material_identity, Receipt.resample_sequence,
                 Receipt.receipt_datetime, Receipt.inspection_status)
    )
    if on_mid:
        query = db.query(Receipt).options(*(joinedload(rel) for rel in (
            Receipt.material, Receipt.supplier, Receipt.plant, Receipt.sms, Receipt.store)))
    receipts = query.filter(identity(Receipt).in_(cohort)).all()
    members = select(Receipt.id).where(identity(Receipt).in_(cohort))
    samples = db.query(Sample.receipt_id, Sample.sample_type, Sample.is_final, Sample.sample_no).filter(
        Sample.receipt_id.in_(members)).all()
    dispositions = db.query(Disposition.id, Disposition.receipt_id, Disposition.disposition,
                            Disposition.decided_at).filter(Disposition.receipt_id.in_(members)).all()
    return summarize_calendar(receipts, samples, dispositions, on_mid)


@router.get("/mid-calendar/details")
def calendar_details(day: date, metric: str = "mid", store_ids: str | None = None,
                     db: Session = Depends(get_db)):
    if metric not in KEYS or day == date.max:
        raise HTTPException(400, "Select a valid calendar day and outcome.")
    rows = []

    def collect(chain, samples, outcome):
        first, latest = chain[0], chain[-1]
        if first.receipt_datetime.date() != day or metric not in ("mid", outcome):
            return
        rows.append(dict(
            mid=first.material_identity or first.id, receipt=first.receipt_no,
            time=first.receipt_datetime.strftime("%H:%M"), material=first.material.material_name,
            supplier=first.supplier.supplier_name, batch=first.supplier_batch_no,
            location=" / ".join((first.plant.plant_name, first.sms.sms_name, first.store.store_name)),
            latest=latest.receipt_no, status=latest.inspection_status, outcome=outcome,
            samples=[s.sample_no + (" (final)" if s.is_final else "")
                     for r in chain for s in sorted(samples[r.id], key=lambda x: x.sample_no)]))

    calendar_data(db, day, day + timedelta(days=1), store_ids, collect)
    return sorted(rows, key=lambda row: (row["time"], row["receipt"]))

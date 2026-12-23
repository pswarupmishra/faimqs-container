"""Live technician queue, one next action per incomplete material identity."""
from collections import defaultdict
import json
from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, aliased, joinedload, selectinload

from .database import get_db
from .date_scope import IST_OFFSET
from .mid_lifecycle import _full_lifecycle
from .models import Receipt, Material, Sample, ReceiptWorkflowLog, Disposition, Specification, SpecificationAttribute
from .report_scope import parse_scope
from .worklist_report import classify, receipt_snapshot

router = APIRouter(prefix="/api/v1/reports", tags=["Pending Jobs"])


def recorded_stages(events, sample_id):
    stages = set()
    for event in events:
        if 3 <= event.stage <= 10 and event.sample_id != sample_id:
            continue
        if event.stage == 10:
            try:
                if any(c.get("field") == "Final sample" for c in json.loads(event.changes_json)):
                    continue
            except (ValueError, TypeError, AttributeError):
                continue
        if 1 <= event.stage <= 11:
            stages.add(event.stage)
    return sorted(stages)


@router.get("/pending-jobs")
def pending_jobs(store_ids: str | None = None, db: Session = Depends(get_db)):
    now = datetime.utcnow()
    stores = parse_scope(store_ids)
    cohort = db.query(Receipt.material_identity).join(Receipt.material).filter(
        Receipt.resample_sequence == 0, Receipt.material_identity != "",
        Receipt.receipt_datetime <= now + IST_OFFSET, Material.material_category == "FERRO_ALLOY",
        _full_lifecycle(aliased(Receipt)) == "No")
    if stores is not None:
        cohort = cohort.filter(Receipt.store_id.in_(stores))
    mids = [mid for mid, in cohort]
    jobs = []
    for offset in range(0, len(mids), 500):
        jobs.extend(_jobs(db, mids[offset:offset+500], now))
    return {"as_of": now.isoformat()+"Z", "jobs": jobs}


def _jobs(db, mids, now):
    chains = defaultdict(list)
    samples = defaultdict(list)
    saved = set()
    receipts = db.query(Receipt).options(
        joinedload(Receipt.material), joinedload(Receipt.supplier),
        joinedload(Receipt.plant), joinedload(Receipt.sms), joinedload(Receipt.store),
        selectinload(Receipt.samples).selectinload(Sample.results),
        selectinload(Receipt.specification).selectinload(Specification.attributes)
        .joinedload(SpecificationAttribute.attribute)
    ).filter(Receipt.material_identity.in_(mids)).order_by(Receipt.resample_sequence)
    for r in receipts:
        chains[r.material_identity].append(r)
        samples[r.id] = r.samples
        saved.update(s.id for s in r.samples if s.results)
    ids = [chain[-1].id for chain in chains.values()]
    decisions = {d.receipt_id: d for d in db.query(Disposition).filter(
        Disposition.receipt_id.in_(ids)).order_by(Disposition.decided_at, Disposition.id)}
    logs = defaultdict(list)
    for event in db.query(ReceiptWorkflowLog).filter(ReceiptWorkflowLog.receipt_id.in_(ids),
            ReceiptWorkflowLog.changed_at < now).order_by(ReceiptWorkflowLog.changed_at, ReceiptWorkflowLog.id):
        logs[event.receipt_id].append(event)
    for mid, chain in chains.items():
        key, r, stamp = receipt_snapshot(chain, samples, decisions, logs, saved, now, True)
        if key == "completed":
            continue
        _, sid = classify(chain, samples, decisions, saved)
        if sid is None:
            sid = next((e.sample_id for e in reversed(logs[r.id]) if e.stage == 11 and e.sample_id), None)
        sample = next((s for s in r.samples if s.id == sid), None)
        if sid is None and len(r.samples) == 1:
            sample = r.samples[0]
        results = {t.specification_attribute_id for t in sample.results} if sample else set()
        missing = [a.attribute.attribute_name for a in sorted(r.specification.attributes,
                   key=lambda a: a.display_sequence) if a.mandatory and a.id not in results]
        if key == "result_submission" and missing:
            key = "result_entry"
            stamp = next((e.changed_at for e in reversed(logs[r.id]) if e.stage == 7 and e.sample_id == sid), None)
        last = logs[r.id][-1] if logs[r.id] else None
        yield dict(final_sample=next((s.sample_no for s in r.samples if s.is_final), None),
                   stages=recorded_stages(logs[r.id], sample.id if sample else None),
                   mid=mid, original=chain[0].receipt_no, receipt=r.receipt_no,
                   received=chain[0].receipt_datetime.isoformat(), sequence=r.resample_sequence,
                   material=r.material.material_name, supplier=r.supplier.supplier_name,
                   location=" / ".join([r.plant.plant_name if r.plant else r.plant_code or "—",
                                        r.sms.sms_name if r.sms else r.sms_code or "—",
                                        r.store.store_name if r.store else r.store_code or "—"]),
                   batch=r.supplier_batch_no, internal=r.internal_batch_no, quantity=f"{r.quantity} {r.uom}",
                   po=r.po_no, grn=r.grn_no, vehicle=r.vehicle_no, spec=r.specification.version,
                   sample=sample.sample_no if sample else ", ".join(s.sample_no for s in r.samples),
                   kind=sample.sample_type if sample else None, status=sample.sample_status if sample else None,
                   inspection=r.inspection_status, release=r.release_state, missing=missing if sample else [],
                   remarks=[v for v in (r.remarks, sample and sample.remarks,
                            decisions[r.id].reason_text if r.id in decisions else None) if v],
                   actor=(last.display_name or last.username) if last else None,
                   action=key, since=stamp.isoformat()+"Z" if stamp else None)

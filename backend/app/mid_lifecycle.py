"""Read-only, paged MID search and recorded lifecycle events for a calendar."""
import json
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import String, case, cast, and_, func, or_, select
from sqlalchemy.orm import Session, aliased, joinedload
from .database import get_db
from .date_scope import within
from .tat_report import TERMINAL
from .models import Disposition, Receipt, Sample, Material, Supplier, ReceiptWorkflowLog
from .report_scope import parse_scope
from .workflow_log import STAGES, utc_iso
from .disposition_quality import comparisons

router = APIRouter(prefix="/api/v1/reports/mid-lifecycle", tags=["MID Lifecycle"])
IST = timezone(timedelta(hours=5, minutes=30))
FILTER_FIELDS = {"mid", "receipt", "sample", "material", "supplier", "supplier_batch",
                 "internal_batch", "po", "grn", "vehicle", "status", "release_state"}


def _match(column, operator, value):
    if operator == "equals":
        return func.lower(column) == value.lower()
    return column.icontains(value, autoescape=True)


def _criteria(raw):
    try:
        rules = json.loads(raw)
    except (ValueError, TypeError):
        raise HTTPException(400, "Invalid filter builder.")
    if not isinstance(rules, list) or len(rules) > 12:
        raise HTTPException(400, "Use at most twelve filter conditions.")
    validated = []
    for rule in rules:
        if not isinstance(rule, dict) or rule.get("field") not in FILTER_FIELDS or rule.get("operator") not in {"contains", "equals"}:
            raise HTTPException(400, "Unsupported filter field or operator.")
        value = rule.get("value")
        if not isinstance(value, str) or not value.strip() or len(value) > 200:
            raise HTTPException(400, "Provide a filter value of 1–200 characters.")
        validated.append((rule["field"], rule["operator"], value.strip()))
    return validated


def _condition(field, operator, value):
    member = aliased(Receipt)
    family = member.material_identity == Receipt.material_identity
    if field == "mid":
        return _match(Receipt.material_identity, operator, value)
    if field == "material":
        return or_(_match(Material.material_name, operator, value), _match(Material.material_code, operator, value))
    if field == "supplier":
        return or_(_match(Supplier.supplier_name, operator, value), _match(Supplier.supplier_code, operator, value))
    if field == "sample":
        return select(Sample.id).join(member, member.id == Sample.receipt_id).where(
            family, _match(Sample.sample_no, operator, value)).correlate(Receipt).exists()
    attr = {"receipt": "receipt_no", "supplier_batch": "supplier_batch_no", "internal_batch": "internal_batch_no",
            "po": "po_no", "grn": "grn_no", "vehicle": "vehicle_no", "status": "inspection_status",
            "release_state": "release_state"}[field]
    return select(member.id).where(family, _match(getattr(member, attr), operator, value)).correlate(Receipt).exists()


def _full_lifecycle(member):
    """SQL equivalent of the Sankey's initial sample gate and pass_result."""
    initial = select(Sample.id).where(
        Sample.receipt_id == Receipt.id, Sample.sample_type == "INITIAL"
    ).correlate(Receipt).exists()
    sampled = select(Sample.id).where(Sample.receipt_id == member.id).correlate(member)
    final = sampled.where(Sample.is_final.is_(True)).exists()
    decision = select(Disposition.disposition).where(
        Disposition.receipt_id == member.id
    ).order_by(Disposition.decided_at.desc(), Disposition.id.desc()).limit(1).correlate(member).scalar_subquery()
    completed = select(and_(final, member.inspection_status.in_(TERMINAL),
                            decision == member.inspection_status)).where(
        member.material_identity == Receipt.material_identity, sampled.exists()
    ).order_by(member.resample_sequence.desc(), member.receipt_datetime.desc(),
               member.id.desc()).limit(1).correlate(Receipt).scalar_subquery()
    return case((and_(initial, completed), "Yes"), else_="No")


@router.post("/search")
@router.get("/search")
def search_mids(date_from: date, date_to: date, store_ids: str | None = None,
                search: str = "", filters: str = "[]", page: int = Query(1, ge=1, le=100000),
                size: int = Query(10, ge=1, le=50), db: Session = Depends(get_db),
                columns: dict[str, list[str] | str] | None = None,
                options_for: str = "", option_search: str = ""):
    """Original receipt date selects the family; filters match any member as labelled."""
    if date_from > date_to:
        raise HTTPException(400, "From date must be on or before To date.")
    if len(search) > 200:
        raise HTTPException(400, "Search is limited to 200 characters.")
    rules = _criteria(filters)
    locations = parse_scope(store_ids)
    member = aliased(Receipt)
    latest = select(member.inspection_status).where(
        member.material_identity == Receipt.material_identity).order_by(
        member.resample_sequence.desc(), member.id.desc()).limit(1).correlate(Receipt).scalar_subquery()
    cycles = select(func.count(member.id)).where(member.material_identity == Receipt.material_identity).correlate(Receipt).scalar_subquery()
    full = _full_lifecycle(member)
    q = db.query(Receipt.material_identity, Receipt.receipt_no, Receipt.receipt_datetime,
                 Material.material_name, Supplier.supplier_name, Receipt.supplier_batch_no,
                 full.label("full_lifecycle"), cycles.label("sequences"), latest.label("latest_status")).join(
        Material, Material.id == Receipt.material_id).join(Supplier, Supplier.id == Receipt.supplier_id).filter(
        Receipt.resample_sequence == 0, Receipt.material_identity.is_not(None), Receipt.material_identity != "",
        *within(Receipt.receipt_datetime, date_from, date_to, "mr"))
    if locations is not None:
        q = q.filter(Receipt.store_id.in_(locations))
    if search.strip():
        q = q.filter(or_(*[_condition(field, "contains", search.strip()) for field in
                           ("mid", "receipt", "sample", "material", "supplier", "supplier_batch", "internal_batch", "grn")]))
    for field, operator, value in rules:
        q = q.filter(_condition(field, operator, value))
    fields = {
        "mid": Receipt.material_identity, "receipt": Receipt.receipt_no,
        "date": func.substr(cast(Receipt.receipt_datetime, String), 1, 10),
        "material": Material.material_name, "supplier": Supplier.supplier_name,
        "batch": func.coalesce(Receipt.supplier_batch_no, ""),
        "full_lifecycle": full, "sequences": cast(cycles, String), "status": func.replace(latest, "_", " "),
    }
    for key, values in (columns or {}).items():
        if key not in fields:
            raise HTTPException(400, "Unknown grid column")
        if key != options_for and values:
            field = fields[key]
            q = q.filter(field.in_(values) if isinstance(values, list)
                         else field.icontains(values, autoescape=True))
    if options_for:
        if options_for not in fields:
            raise HTTPException(400, "Unknown grid column")
        field = fields[options_for].label("choice")
        if option_search:
            q = q.filter(field.icontains(option_search, autoescape=True))
        choices = q.with_entities(field).distinct().order_by(field).limit(101).all()
        return {"values": [row.choice for row in choices[:100]], "more": len(choices) > 100}
    rows = q.order_by(Receipt.receipt_datetime.desc(), Receipt.id.desc()).offset((page-1)*size).limit(size+1).all()
    return {"page": page, "has_next": len(rows) > size, "rows": [
        {"mid": r.material_identity, "receipt_no": r.receipt_no, "receipt_date": r.receipt_datetime.date().isoformat(),
         "material": r.material_name, "supplier": r.supplier_name, "supplier_batch": r.supplier_batch_no,
         "full_lifecycle": r.full_lifecycle, "sequences": r.sequences, "latest_status": r.latest_status}
        for r in rows[:size]]}


def _event_clock(dt):
    if dt is None:
        return None, None
    aware = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return utc_iso(dt), aware.astimezone(IST).date().isoformat()


@router.get("")
def lifecycle(mids: list[str] = Query(..., min_length=1, max_length=5), db: Session = Depends(get_db)):
    """Only observed workflow events; full family including resampling outside search date."""
    if not 1 <= len(mids) <= 5 or len(mids) != len(set(mids)) or not all(0 < len(mid) <= 200 for mid in mids):
        raise HTTPException(400, "Select one to five distinct valid MIDs.")
    receipts = db.query(Receipt).options(joinedload(Receipt.material), joinedload(Receipt.supplier),
        joinedload(Receipt.specification)).filter(Receipt.material_identity.in_(mids)).order_by(
        Receipt.material_identity, Receipt.resample_sequence, Receipt.id).all()
    by_mid = defaultdict(list)
    for r in receipts:
        by_mid[r.material_identity].append(r)
    if any(mid not in by_mid or not any(r.resample_sequence == 0 for r in by_mid[mid]) for mid in mids):
        raise HTTPException(404, "One or more selected MIDs do not have an original receipt.")
    if not receipts:
        return {"mids": []}
    logs = defaultdict(list)
    # Fetch only these selected family members, never all workflow logs.
    for log in db.query(ReceiptWorkflowLog).filter(ReceiptWorkflowLog.receipt_id.in_([r.id for r in receipts])).order_by(
            ReceiptWorkflowLog.changed_at, ReceiptWorkflowLog.id):
        logs[log.receipt_id].append(log)
    quality = comparisons(db, receipts, logs)
    families = []
    for mid in mids:
        chain = by_mid[mid]
        original = next(r for r in chain if r.resample_sequence == 0)
        events = []
        sequences = []
        missing_timestamps = 0
        for r in chain:
            observed = set()
            for log in logs[r.id]:
                if not 1 <= log.stage <= len(STAGES):
                    continue
                changes = json.loads(log.changes_json)
                final_mark = any(c.get("field") == "Final sample" for c in changes)
                # Final marking shares stage 10 but is not result approval.
                if not final_mark:
                    observed.add(log.stage)
                stamp, day = _event_clock(log.changed_at)
                if not day:
                    missing_timestamps += 1
                    continue
                events.append({"id": log.id, "day": day, "changed_at": stamp, "stage": log.stage,
                               "action": "Sample marked final" if final_mark else STAGES[log.stage-1],
                               "final_mark": final_mark, "sequence": r.resample_sequence,
                               "receipt_no": r.receipt_no, "sample_no": log.sample_no,
                               "actor": log.display_name or log.username, "changes": changes,
                               "spec_version": r.specification.version, "supplier_batch": r.supplier_batch_no,
                               "internal_batch": r.internal_batch_no, "grn": r.grn_no,
                               "receipt_status": r.inspection_status,
                               **({"quality_status": quality[log.id]["status"]} if log.id in quality else {})})
            sequences.append({"sequence": r.resample_sequence, "receipt_no": r.receipt_no,
                              "status": r.inspection_status, "recorded_stages": sorted(observed)})
        events.sort(key=lambda e: (datetime.fromisoformat(e["changed_at"]), e["sequence"], e["stage"], e["id"]))
        families.append({"mid": mid, "material": original.material.material_name,
                         "supplier": original.supplier.supplier_name, "original_receipt": original.receipt_no,
                         "receipt_date": original.receipt_datetime.date().isoformat(),
                         "latest_status": chain[-1].inspection_status, "sequences": sequences, "events": events,
                         "missing_timestamps": missing_timestamps})
    return {"mids": families, "timezone": "Asia/Kolkata", "stages": list(STAGES)}

@router.get("/disposition-quality")
def disposition_quality(mid: str, day: date, db: Session = Depends(get_db)):
    """Read comparisons on demand for one grouped disposition node (MID / IST day)."""
    if not 0 < len(mid) <= 200:
        raise HTTPException(400, "Select a valid MID.")
    receipts = db.query(Receipt).options(joinedload(Receipt.specification)).filter(
        Receipt.material_identity == mid).all()
    if not receipts or not any(r.resample_sequence == 0 for r in receipts):
        raise HTTPException(404, "MID not found.")
    logs = defaultdict(list)
    for log in db.query(ReceiptWorkflowLog).filter(
            ReceiptWorkflowLog.receipt_id.in_([r.id for r in receipts]),
            ReceiptWorkflowLog.stage.in_([10, 11])).order_by(
            ReceiptWorkflowLog.changed_at, ReceiptWorkflowLog.id):
        logs[log.receipt_id].append(log)
    events = list(comparisons(db, receipts, logs, detail=True, day=(day, IST)).values())
    events.sort(key=lambda e: (e["changed_at"], e["sequence"], e["event_id"]))
    return {"events": events}

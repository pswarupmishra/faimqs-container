"""MID worklist: mutually exclusive next actions at an IST reporting cutoff.

Historical state is replayed from recorded workflow changes, not inferred from
today's status. Legacy chains whose history cannot be reconstructed are unknown.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta
from io import BytesIO
import json
from types import SimpleNamespace

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .database import get_db
from .date_scope import IST_OFFSET, identity, within
from .executive_dimensions import lifecycle_bucket
from .models import Receipt, ReceiptWorkflowLog, Sample, Disposition, TestResult, Material, Supplier
from .report_scope import parse_scope
from .workflow_log import SAMPLE_RANK

router = APIRouter(prefix="/api/v1/reports", tags=["MID Worklist"])
PENDING = {
    "receipt_submission": "Pending receipt submission",
    "sample_creation": "Pending sample creation",
    "sample_collection": "Pending sample collection",
    "send_to_lab": "Pending send to lab",
    "lab_receipt": "Pending lab receipt",
    "testing": "Pending testing",
    "result_entry": "Pending result entry",
    "result_submission": "Pending result submission",
    "lab_approval": "Pending lab approval",
    "quality_disposition": "Pending quality disposition",
    "final_marking": "Pending final sample marking",
    "on_hold": "On hold",
    "other_pending": "Other pending",
}
LABELS = {"total": "Total MIDs", "completed": "Lifecycle completed",
          "pending": "Lifecycle pending", **PENDING, "unknown": "History unavailable"}
STAGE_BUCKET = {"CREATED": "sample_collection", "COLLECTED": "send_to_lab",
                "SENT_TO_LAB": "lab_receipt", "RECEIVED_AT_LAB": "testing",
                "RESULTS_SUBMITTED": "lab_approval"}
STAGE_STATUS = {rank: status for status, rank in SAMPLE_RANK.items()}


def classify(chain, samples, decisions, saved):
    """Partition based on the homepage completion rule, then first open action."""
    latest = chain[-1]
    bucket = lifecycle_bucket(chain, samples, decisions)
    if bucket == "finalized":
        return "completed", None
    if latest.inspection_status == "ON_HOLD":
        return "on_hold", None
    if bucket == "ready_to_mark":
        return "final_marking", None
    if bucket == "no_initial" and latest.resample_sequence:
        return "other_pending", None
    items = samples[latest.id]
    if not items:
        return ("receipt_submission" if latest.inspection_status == "DRAFT" else
                "sample_creation" if latest.inspection_status == "PENDING_SAMPLING" else "other_pending"), None
    if bucket == "no_initial" and not any(s.sample_type == "INITIAL" for s in items):
        return "sample_creation", None
    # Disposition is possible once the backend's approval criteria are satisfied;
    # if no related sample is open beyond the approved state, it is the next step.
    candidates = []
    for sample in items:
        status = sample.sample_status
        if status == "TESTING":
            key = "result_submission" if sample.id in saved else "result_entry"
        elif status == "RESULTS_APPROVED":
            key = "quality_disposition"
        else:
            key = STAGE_BUCKET.get(status, "other_pending")
        candidates.append((list(PENDING).index(key), sample.id, key))
    _, sid, key = min(candidates)
    return key, sid


def replay(receipt, events, cutoff):
    """Replay one receipt. Return None for missing/contradictory action evidence."""
    state = None
    samples = {}
    saved = set()
    decision = None
    stamps = {}
    for event in events:
        if event.changed_at >= cutoff:
            break
        try:
            changes = {x["field"]: x for x in json.loads(event.changes_json)}
        except (ValueError, TypeError, KeyError):
            raise ValueError("Invalid workflow history")
        stage, sid = event.stage, event.sample_id
        status_change = changes.get("Inspection status")
        if stage == 1:
            if state is not None or not status_change or status_change["after"] != "DRAFT":
                raise ValueError("Receipt creation history missing")
            state = SimpleNamespace(id=receipt.id, resample_sequence=receipt.resample_sequence,
                                    inspection_status="DRAFT")
        elif state is None:
            raise ValueError("Receipt creation history missing")
        if status_change:
            if stage != 1 and status_change["before"] != state.inspection_status:
                raise ValueError("Unrecorded receipt status transition")
            state.inspection_status = status_change["after"]
        if stage == 3:
            kind = changes.get("Sample type", {}).get("after")
            if not sid or not kind or sid in samples:
                raise ValueError("Sample creation history missing")
            samples[sid] = SimpleNamespace(id=sid, sample_type=kind, sample_status="CREATED", is_final=False)
        if 4 <= stage <= 10:
            if not sid or sid not in samples:
                raise ValueError("Sample history missing")
            sample = samples[sid]
            if "Final sample" in changes:
                if sample.sample_status != "RESULTS_APPROVED":
                    raise ValueError("Final flag without approval")
                sample.is_final = changes["Final sample"]["after"] == "True"
            elif stage == 8:
                if sample.sample_status != "TESTING":
                    raise ValueError("Result entry without testing")
                saved.add(sid)
            else:
                change = changes.get("Sample status")
                if not change or change["before"] != sample.sample_status or change["after"] != STAGE_STATUS.get(stage):
                    raise ValueError("Unrecorded sample status transition")
                rank = SAMPLE_RANK.get(sample.sample_status)
                if rank != ({9: 7, 10: 9}.get(stage, stage - 1)):
                    raise ValueError("Missing sample milestone")
                sample.sample_status = change["after"]
        if stage == 11:
            if not status_change:
                raise ValueError("Disposition history missing")
            decision = SimpleNamespace(disposition=status_change["after"])
        if "Final sample" in changes:
            stamps[(12, sid)] = event.changed_at
        elif stage == 8:
            stamps.setdefault((stage, sid), event.changed_at)
        else:
            stamps[(stage, sid)] = event.changed_at
    return state, samples, saved, decision, stamps


def history_matches(replayed, receipt, actual, decision, result_saved):
    state, samples, saved, logged_decision, _ = replayed
    return (state is not None and state.inspection_status == receipt.inspection_status
            and {(s.id, s.sample_type, s.sample_status, bool(s.is_final)) for s in actual}
            == {(s.id, s.sample_type, s.sample_status, s.is_final) for s in samples.values()}
            and getattr(logged_decision, "disposition", None) == getattr(decision, "disposition", None)
            and all(s.id in saved for s in actual if s.sample_status == "TESTING" and s.id in result_saved))


def receipt_snapshot(chain, samplemap, decisions, logs, saved, cutoff, live):
    """Return one category, latest receipt and evidential pending-since timestamp."""
    if live:
        key, sid = classify(chain, samplemap, decisions, saved)
        latest = chain[-1]
        # Use relevant actual action only; never fabricate a workflow timestamp.
        stamps = {}
        for event in logs[latest.id]:
            if event.changed_at < cutoff:
                try:
                    fields = {c["field"] for c in json.loads(event.changes_json)}
                except (ValueError, TypeError, KeyError):
                    continue
                if "Final sample" in fields:
                    continue
                if event.stage == 8:
                    stamps.setdefault((event.stage, event.sample_id), event.changed_at)
                else:
                    stamps[(event.stage, event.sample_id)] = event.changed_at
        if key == "final_marking":
            stamp = max((v for (stage, _), v in stamps.items() if stage == 11), default=None)
        else:
            stamp = pending_since(key, sid, stamps)
        return key, latest, stamp
    eligible, historical_samples, historical_decisions, historical_saved = [], defaultdict(list), {}, set()
    latest_stamps = {}
    for r in chain:
        events = logs[r.id]
        # Creation event defines when a resampling sequence became available.
        creation = next((e.changed_at for e in events if e.stage == 1), None)
        if creation is not None and creation >= cutoff:
            if r.resample_sequence == 0:
                return "unknown", r, None
            continue
        if creation is None:
            # No creation audit means a pre-cutoff receipt cannot be reconstructed.
            if r.receipt_datetime >= cutoff + IST_OFFSET and r.resample_sequence:
                continue
            return "unknown", r, None
        try:
            full = replay(r, events, datetime.max)
            if not history_matches(full, r, samplemap[r.id], decisions.get(r.id), saved):
                return "unknown", r, None
            state, samples, entered, decision, stamps = replay(r, events, cutoff)
        except (ValueError, KeyError, TypeError):
            return "unknown", r, None
        if state is None:
            return "unknown", r, None
        # A submitted result proves entry occurred but not the date of entry.
        for s in samples.values():
            if s.sample_status == "TESTING" and s.id not in entered and s.id in saved and s.id not in full[2]:
                return "unknown", r, None
        eligible.append(state)
        historical_samples[r.id] = list(samples.values())
        historical_saved.update(entered)
        if decision:
            historical_decisions[r.id] = decision
        latest_stamps = stamps
    if not eligible:
        return "unknown", chain[0], None
    key, sid = classify(eligible, historical_samples, historical_decisions, historical_saved)
    latest = next(r for r in chain if r.id == eligible[-1].id)
    return key, latest, pending_since(key, sid, latest_stamps)


def pending_since(key, sid, stamps):
    if key in ("quality_disposition", "final_marking", "on_hold"):
        stage = 10 if key == "quality_disposition" else 11
        # Earliest action backlog is counted once; avoid pretending a missing log is dated.
        return stamps.get((stage, sid)) if stage == 10 else stamps.get((stage, None))
    predecessor = {"receipt_submission": 1, "sample_creation": 2, "sample_collection": 3,
                   "send_to_lab": 4, "lab_receipt": 5, "testing": 6, "result_entry": 7,
                   "result_submission": 8}.get(key)
    if predecessor == 8:
        return stamps.get((8, sid))
    if key == "lab_approval":
        return stamps.get((9, sid))
    return stamps.get((predecessor, sid))


def build_report(db, as_of, date_from, date_to, store_ids, now=None):
    now = now or datetime.utcnow()
    today = (now + IST_OFFSET).date()
    as_of = as_of or today
    if as_of > today or as_of == date.max or (date_from and date_from > as_of) or (date_to and date_to > as_of) or (date_from and date_to and date_from > date_to):
        raise HTTPException(400, "Select receipt dates on or before the as-of date (not in the future).")
    live = as_of == today
    cutoff = now if live else datetime.combine(as_of + timedelta(days=1), datetime.min.time()) - IST_OFFSET
    wall_cutoff = cutoff + IST_OFFSET
    stores = parse_scope(store_ids)
    cohort = select(identity(Receipt)).join(Material, Material.id == Receipt.material_id).where(
        Receipt.resample_sequence == 0, Material.material_category == "FERRO_ALLOY",
        *within(Receipt.receipt_datetime, date_from, date_to or as_of, "mr"),
        Receipt.receipt_datetime < wall_cutoff)
    if stores is not None:
        cohort = cohort.where(Receipt.store_id.in_(stores))
    receipts = db.query(Receipt.id, Receipt.receipt_no, Receipt.material_identity, Receipt.resample_sequence,
        Receipt.receipt_datetime, Receipt.plant_id, Receipt.sms_id, Receipt.store_id, Receipt.inspection_status,
        Receipt.supplier_id, Receipt.material_id, Material.material_name, Supplier.supplier_name
    ).join(Material, Material.id == Receipt.material_id).join(Supplier, Supplier.id == Receipt.supplier_id).filter(identity(Receipt).in_(cohort)).all()
    members = select(Receipt.id).where(identity(Receipt).in_(cohort))
    samplemap = defaultdict(list)
    for s in db.query(Sample.id, Sample.receipt_id, Sample.sample_status, Sample.sample_type, Sample.is_final).filter(Sample.receipt_id.in_(members)):
        samplemap[s.receipt_id].append(s)
    decisions = {d.receipt_id: d for d in db.query(Disposition.id, Disposition.receipt_id,
        Disposition.disposition, Disposition.decided_at).filter(Disposition.receipt_id.in_(members)).order_by(Disposition.decided_at, Disposition.id)}
    logs = defaultdict(list)
    for event in db.query(ReceiptWorkflowLog).filter(ReceiptWorkflowLog.receipt_id.in_(members)).order_by(ReceiptWorkflowLog.changed_at, ReceiptWorkflowLog.id):
        logs[event.receipt_id].append(event)
    saved = {sid for (sid,) in db.query(TestResult.sample_id).join(Sample).filter(Sample.receipt_id.in_(members)).distinct()}
    chains = defaultdict(list)
    for r in receipts:
        chains[r.material_identity or r.id].append(r)
    groups = {}
    excluded = 0
    totals = dict.fromkeys(LABELS, 0)
    for chain in chains.values():
        chain.sort(key=lambda r: (r.resample_sequence, r.receipt_datetime, r.id))
        initial = chain[0]
        location = (initial.plant_id, initial.sms_id, initial.store_id)
        relevant = chain
        if not live:
            relevant = [initial]
            for r in chain[1:]:
                creation = next((e.changed_at for e in logs[r.id] if e.stage == 1), None)
                if (creation is not None and creation < cutoff) or (creation is None and r.receipt_datetime < wall_cutoff):
                    relevant.append(r)
        # Exclude location discrepancies in the same way as the homepage.
        if initial.resample_sequence != 0 or not all(location) or any((r.plant_id,r.sms_id,r.store_id)!=location for r in relevant):
            excluded += 1
            continue
        key, latest, stamp = receipt_snapshot(chain, samplemap, decisions, logs, saved, cutoff, live)
        group_key = (initial.receipt_datetime.date(), initial.supplier_id, initial.material_id)
        group = groups.setdefault(group_key, {
            "date": group_key[0], "supplier_id": initial.supplier_id, "supplier_name": initial.supplier_name,
            "material_id": initial.material_id, "material_name": initial.material_name,
            "counts": dict.fromkeys(LABELS, 0), "mids": [],
        })
        for name in ("total", key, *(("pending",) if key in PENDING else ())):
            group["counts"][name] += 1
            totals[name] += 1
        group["mids"].append({"mid": initial.material_identity or initial.id,
            "receipt_no": initial.receipt_no, "latest_receipt_no": latest.receipt_no,
            "latest_receipt_id": latest.id, "sequence": latest.resample_sequence,
            "bucket": key, "pending_since": stamp.isoformat()+"Z" if stamp and key in PENDING else None,
            "days_pending": round((cutoff-stamp).total_seconds()/86400, 2) if stamp and key in PENDING else None})
    rows = sorted(groups.values(), key=lambda r: (r["date"], r["supplier_name"].casefold(), r["material_name"].casefold(), r["supplier_id"], r["material_id"]))
    for r in rows:
        r["mids"].sort(key=lambda m: m["receipt_no"])
    return {"as_of": as_of, "cutoff": cutoff.isoformat()+"Z", "live": live, "rows": rows, "totals": totals, "excluded": excluded}


@router.get("/worklist")
def worklist(as_of: date | None = None, date_from: date | None = None, date_to: date | None = None,
             store_ids: str | None = None, db: Session = Depends(get_db)):
    return build_report(db, as_of, date_from, date_to, store_ids)


@router.post("/worklist/export")
def export_worklist(payload: dict, as_of: date | None = None, date_from: date | None = None,
                    date_to: date | None = None, store_ids: str | None = None, db: Session = Depends(get_db)):
    report = build_report(db, as_of, date_from, date_to, store_ids)
    # Export visible groups in the client's displayed sort order, recomputed server-side.
    selected = payload.get("groups")
    if not isinstance(selected, list) or any(not isinstance(g, list) or len(g) != 3 or not all(isinstance(x,str) for x in g) for g in selected):
        raise HTTPException(400, "Invalid visible groups")
    lookup = {(r["date"].isoformat(),r["supplier_id"],r["material_id"]):r for r in report["rows"]}
    rows = [lookup[key] for key in dict.fromkeys(tuple(g) for g in selected) if key in lookup]
    wb = Workbook()
    ws = wb.active
    ws.title = "MID Worklist"
    ws.append(["MID Date", "Supplier name", "Ferroalloy name", *LABELS.values()])
    for r in rows:
        ws.append([r["date"],r["supplier_name"],r["material_name"],*(r["counts"][k] for k in LABELS)])
        ws.cell(ws.max_row,1).number_format = "dd mmm yyyy"
    for cell in ws[1]:
        cell.font = Font(bold=True,color="FFFFFF")
        cell.fill = PatternFill("solid",fgColor="24456B")
    for i in range(1,ws.max_column+1):
        ws.column_dimensions[get_column_letter(i)].width = 25 if i>3 else 32
    # Force all names to literal text, including names starting with '='.
    for row in ws.iter_rows(min_row=2,min_col=2,max_col=3):
        for cell in row:
            cell.data_type = "s"
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = ws.dimensions
    notes = wb.create_sheet("Report scope")
    notes.append(["As of (IST)",report["as_of"].isoformat()])
    notes.append(["Cutoff (UTC)",report["cutoff"]])
    notes.append(["Excluded location mismatches", report["excluded"]])
    notes.append(["Total MIDs","Completed + Pending + History unavailable"])
    notes.append(["Pending","Sum of mutually exclusive pending stage counts"])
    notes.column_dimensions["A"].width=35
    notes.column_dimensions["B"].width=70
    output=BytesIO()
    wb.save(output)
    output.seek(0)
    return StreamingResponse(output,media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition":f'attachment; filename="FAiQMS-worklist-{report["as_of"]}.xlsx"'})

"""Original receipt-day Sankey membership, using the executive lifecycle rules."""
from collections import defaultdict
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session
from openpyxl import Workbook
from .report_excel import visible_groups, style_report_grid, report_scope_sheet, workbook_response

from .database import get_db
from .date_scope import date_scope
from .executive_dimensions import lifecycle_bucket, sampling_pass, pass_result, PASS_OUTCOMES, MARKING
from .models import Receipt, Sample, Disposition, Material, Supplier
from .report_scope import parse_scope

router = APIRouter(prefix="/api/v1/reports", tags=["Daily Report"])


def summarize_daily(receipts, samples, dispositions):
    """One path per original MID. Never count samples or resampling receipts as new MIDs."""
    chains = defaultdict(list)
    samplemap = defaultdict(list)
    for receipt in receipts:
        chains[receipt.material_identity or receipt.id].append(receipt)
    for sample in samples:
        samplemap[sample.receipt_id].append(sample)
    decisions = {
        decision.receipt_id: decision
        for decision in sorted(dispositions, key=lambda d: (d.decided_at, d.id))
    }
    passes = ("single_pass", "multi_pass")
    keys = (
        "total", "initial_created", "no_initial", *passes,
        *(f"{p}:{outcome}" for p in passes for outcome in PASS_OUTCOMES),
        *(f"combined:{outcome}" for outcome in PASS_OUTCOMES),
        *MARKING, "finalized", "lifecycle_pending",
    )
    totals = dict.fromkeys(keys, 0)
    rows = []
    excluded = 0
    for chain in chains.values():
        chain.sort(key=lambda r: (r.resample_sequence, r.receipt_datetime, r.id))
        initial = chain[0]
        location = (initial.plant_id, initial.sms_id, initial.store_id)
        # Match summarize_dimensions: single consistent and complete location per MID.
        if (
            initial.resample_sequence != 0
            or not all(location)
            or any((r.plant_id, r.sms_id, r.store_id) != location for r in chain)
        ):
            excluded += 1
            continue
        bucket = lifecycle_bucket(chain, samplemap, decisions)
        nodes = ["total"]
        if bucket == "no_initial":
            nodes.append("no_initial")
        else:
            pass_key = sampling_pass(chain, samplemap)
            outcome, marking = pass_result(chain, samplemap, decisions)
            nodes.extend(("initial_created", pass_key, f"{pass_key}:{outcome}",
                          f"combined:{outcome}", marking))
        nodes.append("finalized" if bucket == "finalized" else "lifecycle_pending")
        for node in nodes:
            totals[node] += 1
        rows.append({
            "receipt_id": initial.id,
            "received_at": initial.receipt_datetime,
            "supplier_id": initial.supplier_id,
            "material_id": initial.material_id,
            "supplier_name": initial.supplier_name,
            "material_name": initial.material_name,
            "material_identity": initial.material_identity or initial.id,
            "nodes": nodes,
        })
    rows.sort(key=lambda row: (row["received_at"], row["material_identity"]))
    return {"rows": rows, "totals": totals, "excluded": excluded}


def group_daily(report):
    """Aggregate Sankey membership at receipt date × supplier × ferroalloy grain."""
    groups = {}
    for row in report["rows"]:
        day = row["received_at"].date()
        key = (day, row["supplier_id"], row["material_id"])
        if key not in groups:
            groups[key] = {
                "date": day,
                "supplier_id": row["supplier_id"],
                "supplier_name": row["supplier_name"],
                "material_id": row["material_id"],
                "material_name": row["material_name"],
                "counts": dict.fromkeys(report["totals"], 0),
            }
        for node in row["nodes"]:
            groups[key]["counts"][node] += 1
    rows = sorted(groups.values(), key=lambda r: (r["date"], r["supplier_name"].casefold(),
                   r["material_name"].casefold(), r["supplier_id"], r["material_id"]))
    return {"rows": rows, "totals": report["totals"], "excluded": report["excluded"]}


@router.get("/daily")
def daily_report(
    report_date: Annotated[date | None, Query(alias="date")] = None,
    store_ids: str | None = None,
    db: Session = Depends(get_db),
    date_from: date | None = None,
    date_to: date | None = None,
):
    if report_date is not None:
        if date_from is not None or date_to is not None:
            raise HTTPException(400, "Use a receipt date or a date range, not both.")
        date_from = date_to = report_date
    if date_from is None or date_to is None or date_from > date_to or (date_to - date_from).days >= 3650:
        raise HTTPException(400, "Select 1–3650 receipt dates in order.")
    report = receipt_paths(db, date_from, date_to, store_ids)
    return {"date_from": date_from, "date_to": date_to, **group_daily(report)}


def receipt_paths(db, date_from, date_to, store_ids):
    stores = parse_scope(store_ids)
    # Homepage MR date scope: filter the initial ferroalloy receipt, then include
    # every linked sequence, including resampling after the selected day.
    cohort = (
        select(Receipt.material_identity)
        .join(Material, Material.id == Receipt.material_id)
        .where(Receipt.resample_sequence == 0,
               Material.material_category == "FERRO_ALLOY",
               *date_scope(date_from, date_to, "mr", Receipt, lifecycle=True))
    )
    if stores is not None:
        cohort = cohort.where(Receipt.store_id.in_(stores))
    receipts = (
        db.query(Receipt.id, Receipt.material_identity, Receipt.resample_sequence,
                 Receipt.receipt_datetime, Receipt.plant_id, Receipt.sms_id,
                 Receipt.store_id, Receipt.inspection_status,
                 Receipt.supplier_id, Receipt.material_id,
                 Material.material_name, Supplier.supplier_name)
        .join(Material, Material.id == Receipt.material_id)
        .join(Supplier, Supplier.id == Receipt.supplier_id)
        .filter(Receipt.material_identity.in_(cohort), Material.material_category == "FERRO_ALLOY")
        .all()
    )
    members = select(Receipt.id).where(Receipt.material_identity.in_(cohort))
    samples = db.query(Sample.receipt_id, Sample.sample_status, Sample.sample_type,
                       Sample.is_final).filter(Sample.receipt_id.in_(members)).all()
    dispositions = db.query(Disposition.id, Disposition.receipt_id, Disposition.disposition,
                            Disposition.decided_at).filter(Disposition.receipt_id.in_(members)).all()
    return summarize_daily(receipts, samples, dispositions)

# Flatten the grouped on-screen headings so every Excel filter has a unique label.
OUTCOME_LABELS = {
    "ACCEPTED": "Accepted", "ACCEPTED_WITH_DEVIATION": "Accepted with deviation",
    "CONDITIONALLY_ACCEPTED": "Conditional", "REJECTED": "Rejected", "WIP": "WIP",
}
DAILY_LABELS = {
    "total": "MID count",
    "initial_created": "Sampling — Sampling done (Received)",
    "no_initial": "Sampling — Not done (Blocked)",
    "single_pass": "Passes — Single pass",
    "multi_pass": "Passes — Multi pass",
    **{f"{prefix}:{outcome}": f"{label} — {OUTCOME_LABELS[outcome]}"
       for prefix, label in (("single_pass", "Single pass · Disposition"),
                              ("multi_pass", "Multi pass · Disposition"),
                              ("combined", "Combined · Disposition"))
       for outcome in PASS_OUTCOMES},
    "marked_final": "Marking — Marked Final",
    "pending_final": "Marking — Pending Marked Final",
    "marking_wip": "Marking — WIP",
    "finalized": "Lifecycle — Full lifecycle completed",
    "lifecycle_pending": "Lifecycle — Pending",
}


@router.post("/daily/export")
def export_daily(payload: dict, date_from: date, date_to: date,
                 store_ids: str | None = None, db: Session = Depends(get_db)):
    report = daily_report(store_ids=store_ids, db=db, date_from=date_from, date_to=date_to)
    rows = visible_groups(report, payload)
    wb = Workbook()
    ws = wb.active
    ws.title = "Daily report"
    ws.append(["Date", "Supplier name", "Ferroalloy name", *DAILY_LABELS.values()])
    for row in rows:
        ws.append([row["date"], row["supplier_name"], row["material_name"],
                   *(row["counts"][key] for key in DAILY_LABELS)])
    style_report_grid(ws)
    report_scope_sheet(wb, [
        ("From (IST)", date_from.isoformat()),
        ("To (IST)", date_to.isoformat()),
        ("Location scope", "All locations" if store_ids is None else store_ids or "No locations selected"),
        ("Visible grouped rows", len(rows)),
        ("Excluded location mismatches", report["excluded"]),
        ("Cohort", "Original sequence-0 MID receipt date; later resamples update the original group."),
        ("Filtered MID count", sum(row["counts"]["total"] for row in rows)),
    ])
    return workbook_response(wb, f"FAiQMS-daily-{date_from}-{date_to}.xlsx")

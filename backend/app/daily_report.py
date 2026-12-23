"""Original receipt-day Sankey membership, using the executive lifecycle rules."""
from collections import defaultdict
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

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
            "supplier_name": initial.supplier_name,
            "material_name": initial.material_name,
            "material_identity": initial.material_identity or initial.id,
            "nodes": nodes,
        })
    rows.sort(key=lambda row: (row["received_at"], row["material_identity"]))
    return {"rows": rows, "totals": totals, "excluded": excluded}


@router.get("/daily")
def daily_report(
    report_date: date = Query(..., alias="date"),
    store_ids: str | None = None,
    db: Session = Depends(get_db),
):
    stores = parse_scope(store_ids)
    # Homepage MR date scope: filter the initial ferroalloy receipt, then include
    # every linked sequence, including resampling after the selected day.
    cohort = (
        select(Receipt.material_identity)
        .join(Material, Material.id == Receipt.material_id)
        .where(Receipt.resample_sequence == 0,
               Material.material_category == "FERRO_ALLOY",
               *date_scope(report_date, report_date, "mr", Receipt, lifecycle=True))
    )
    if stores is not None:
        cohort = cohort.where(Receipt.store_id.in_(stores))
    receipts = (
        db.query(Receipt.id, Receipt.material_identity, Receipt.resample_sequence,
                 Receipt.receipt_datetime, Receipt.plant_id, Receipt.sms_id,
                 Receipt.store_id, Receipt.inspection_status,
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
    return {"date": report_date, **summarize_daily(receipts, samples, dispositions)}

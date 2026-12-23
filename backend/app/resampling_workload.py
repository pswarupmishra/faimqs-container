"""Receipt-cohort and event-date resampling workload. Read-only, MID-grain.

Receipt mode assigns every observed extra sequence/sample/result to the original
MID date. Activity mode dates each actual unit by its own timestamp, and distinct
MID metrics are de-duplicated across activity days. Outcomes and backlog are
always current (not a retroactive status snapshot).
"""
from collections import defaultdict
from datetime import date, datetime, timedelta
from io import BytesIO
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select, or_
from sqlalchemy.orm import Session
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .database import get_db
from .date_scope import identity, within, IST_OFFSET
from .executive_dimensions import lifecycle_bucket
from .models import (Receipt, Sample, TestResult, Disposition, ReceiptWorkflowLog, Material, Supplier,
                     SpecificationAttribute, QualityAttribute)
from .report_scope import parse_scope
from .tat_report import TERMINAL
from .worklist_report import classify, PENDING

router = APIRouter(prefix="/api/v1/reports", tags=["Resampling Workload"])
Basis = Literal["mr", "activity"]
OUTCOMES = ("ACCEPTED", "ACCEPTED_WITH_DEVIATION", "CONDITIONALLY_ACCEPTED", "REJECTED", "WIP")
OUTCOME_LABELS = {"ACCEPTED": "Accepted", "ACCEPTED_WITH_DEVIATION": "Accepted with deviation",
                  "CONDITIONALLY_ACCEPTED": "Conditionally accepted", "REJECTED": "Rejected", "WIP": "WIP"}
ADDITIVE = ("additional_mrs", "additional_samples", "additional_tests", "lab_approved", "lab_timed", "lab_hours")
METRICS = {
    "total": ("Total MIDs", "Distinct original MID identities in the selected groups. Activity mode counts only MIDs with a dated resampling workload event; a MID may appear on multiple days, but totals de-duplicate it."),
    "r0": ("Single sequence MIDs (R0)", "MIDs with exactly zero additional MR receipt sequences, including unsampled receipts. A single sequence does not imply quality completion."),
    "resampled": ("Resampled MIDs", "Distinct MIDs with at least one additional MR sequence (sequence > 0), including draft resampling receipts. Does not imply a sample was created."),
    "rate": ("Resampling %", "100 × unique resampled MIDs / total unique MIDs received in the original-date cohort. Undefined for zero MIDs and not applicable in activity mode."),
    "r1": ("R1", "Distinct MIDs with exactly one additional MR sequence in the complete current chain, not one sample."),
    "r2": ("R2", "Distinct MIDs with exactly two additional MR sequences in the complete current chain."),
    "r3": ("R3", "Distinct MIDs with exactly three additional MR sequences in the complete current chain."),
    "r4plus": ("R4+", "Distinct MIDs with four or more additional MR sequences in the complete current chain."),
    "additional_mrs": ("Additional MR count", "Number of linked receipts with sequence > 0. Original-date mode includes the full chain; activity mode uses the additional MR receipt transaction date (IST wall time)."),
    "additional_samples": ("Additional sample count", "Actual sample records belonging to additional receipts only. Activity mode dates each sample by sample_datetime (UTC converted to IST). Multiple samples on one sequence count separately."),
    "additional_tests": ("Additional test count", "Stored laboratory test-result records with an entered numeric or text value on additional samples only, regardless of approval. Activity mode uses entered_at (UTC converted to IST). This is result-record workload, not instrument runs or repeated edits."),
    "pending": ("Pending resampled MIDs", "Distinct resampled MIDs whose current homepage lifecycle is not finalized. A terminal disposition without eligible final marking remains pending. A MID is counted once at its next Worklist action."),
    "workload_pct": ("Resampling workload %", "100 × additional MR count / total original MIDs in the receipt cohort. This measures additional receipt-sequence effort, not time or test count. Not applicable in activity mode."),
    "avg_extra_tat": ("Average additional TAT (h)", "Mean elapsed hours from original terminal disposition to latest terminal disposition among resampled MIDs with both valid, matching decisions and approved samples. Includes wait between dispositions; excludes unresolved/invalid chronology. Counted once per MID."),
    "tat_n": ("Additional TAT eligible MIDs", "Number of distinct resampled MIDs with valid original and latest terminal disposition timestamps used in average additional TAT."),
    "avg_resample_tat": ("Average resampling TAT (h)", "Mean elapsed hours from the first additional receipt's recorded creation event (stage 1) to the latest matching terminal disposition, among eligible resolved resampled MIDs. No receipt-date fallback for missing audit timestamps."),
    "resample_tat_n": ("Resampling TAT eligible MIDs", "Distinct resampled MIDs with valid first-resample creation and latest terminal disposition evidence."),
    "lab_approved": ("Lab-approved additional samples", "Additional samples with a recorded RESULTS_APPROVED transition; activity mode allocates each sample once to the approval event date."),
    "lab_timed": ("Lab timed samples", "Additional samples with recorded laboratory receipt and later approval events. Only these samples contribute lab elapsed hours."),
    "lab_hours": ("Lab elapsed hours", "Sum of nonnegative elapsed hours from laboratory receipt (stage 6) to results approval (stage 10) for additional samples with both events. Includes waiting, not measured hands-on processing time. Activity mode allocates hours on approval day."),
}
DIMENSIONS = {
    "date": ("Date", "Original sequence-0 MID receipt date in MID mode; actual additional MR, sample, result-entry or lab-approval day in activity mode. Dates use IST."),
    "supplier_name": ("Supplier name", "Original sequence-0 receipt supplier, grouped by supplier ID."),
    "material_name": ("Ferroalloy name", "Original sequence-0 receipt material, grouped by material ID; FERRO_ALLOY only."),
}
ACTIVITY_OMIT = {"r0", "rate", "workload_pct"}


def empty_activity():
    return {**dict.fromkeys(ADDITIVE, 0), "elements": {}}


def add_activity(target, activity):
    for k in ADDITIVE:
        target[k] += activity[k]
    for k, v in activity["elements"].items():
        item = target["elements"].setdefault(k, {"label": v["label"], "count": 0})
        item["count"] += v["count"]


def finite_hours(start, finish):
    if start is None or finish is None or finish < start:
        return None
    return (finish-start).total_seconds()/3600


def terminal_outcome(receipt, samplemap, decisions):
    decision = decisions.get(receipt.id)
    if (decision and decision.disposition in TERMINAL and decision.disposition == receipt.inspection_status
            and any(s.sample_status == "RESULTS_APPROVED" for s in samplemap[receipt.id])):
        return decision.disposition, decision.decided_at
    return "WIP", None


def aggregate(mids, basis):
    """MID metrics are distinct; workload activity belongs to exactly one group/day."""
    uniq = {}
    counts = dict.fromkeys(METRICS, 0)
    transitions, stages, elements, locations = {}, defaultdict(int), {}, {}
    for m in mids:
        uniq[m["mid"]] = m
        for key in ADDITIVE:
            counts[key] += m[key]
        for key, val in m["elements"].items():
            item = elements.setdefault(key, {"label": val["label"], "count": 0})
            item["count"] += val["count"]
        loc = locations.setdefault(m["store_id"], {"label": m["location"], "count": 0})
        loc["count"] += m["additional_tests"]
    extra, tat = [], []
    for m in uniq.values():
        counts["total"] += 1
        cycles = m["cycles"]
        counts[f"r{cycles}" if cycles < 4 else "r4plus"] += 1
        if not cycles:
            continue
        counts["resampled"] += 1
        if m["pending_stage"] != "completed":
            counts["pending"] += 1
            stages[m["pending_stage"]] += 1
        key = (m["initial_outcome"], m["latest_outcome"])
        transitions[key] = transitions.get(key, 0)+1
        if m["extra_tat"] is not None:
            extra.append(m["extra_tat"])
        if m["resample_tat"] is not None:
            tat.append(m["resample_tat"])
    counts["tat_n"] = len(extra)
    counts["resample_tat_n"] = len(tat)
    counts["avg_extra_tat"] = round(sum(extra)/len(extra), 2) if extra else None
    counts["avg_resample_tat"] = round(sum(tat)/len(tat), 2) if tat else None
    counts["lab_hours"] = round(counts["lab_hours"], 2)
    counts["rate"] = round(100*counts["resampled"]/counts["total"], 2) if basis == "mr" and counts["total"] else None
    counts["workload_pct"] = round(100*counts["additional_mrs"]/counts["total"], 2) if basis == "mr" and counts["total"] else None
    if basis == "activity":
        counts["r0"] = None
    return {"counts": counts,
            "transitions": [{"initial": k[0], "latest": k[1], "count": v} for k,v in sorted(transitions.items())],
            "stages": dict(stages), "elements": list(elements.values()), "locations": list(locations.values())}


def summarize_workload(receipts, samples, dispositions, results, events, start, end, basis):
    chains, samplemap, resultsmap, eventmap = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
    for r in receipts:
        chains[r.material_identity or r.id].append(r)
    for s in samples:
        samplemap[s.receipt_id].append(s)
    saved = set()
    for t in results:
        saved.add(t.sample_id)
        if t.numeric_result is not None or t.text_result not in (None, ""):
            resultsmap[t.sample_id].append(t)
    for event in events:
        eventmap[event.receipt_id].append(event)
    decisions = {d.receipt_id: d for d in sorted(dispositions, key=lambda d: (d.decided_at, d.id))}
    groups = {}
    excluded = 0

    def group_for(initial, day):
        key = (day, initial.supplier_id, initial.material_id)
        return groups.setdefault(key, {"date": day, "supplier_id": initial.supplier_id,
            "supplier_name": initial.supplier_name, "material_id": initial.material_id,
            "material_name": initial.material_name, "mids": []})

    for chain in chains.values():
        chain.sort(key=lambda r: (r.resample_sequence, r.receipt_datetime, r.id))
        initial, latest = chain[0], chain[-1]
        location = (initial.plant_id, initial.sms_id, initial.store_id)
        if (not all(location) or [r.resample_sequence for r in chain] != list(range(len(chain)))
                or any((r.plant_id, r.sms_id, r.store_id) != location for r in chain)):
            excluded += 1
            continue
        if basis == "mr" and not start <= initial.receipt_datetime.date() <= end:
            continue
        cycles = len(chain)-1
        if basis == "activity" and not cycles:
            continue
        activities = defaultdict(empty_activity)
        first_created = None
        for receipt in chain[1:]:
            if receipt.receipt_datetime:
                activities[receipt.receipt_datetime.date()]["additional_mrs"] += 1
            lab_received, lab_approved = {}, {}
            for event in sorted(eventmap[receipt.id], key=lambda e: (e.changed_at, e.id)):
                if event.stage == 1 and receipt.id == chain[1].id and first_created is None:
                    first_created = event.changed_at
                if not event.sample_id or event.stage not in (6,10):
                    continue
                try:
                    change = next((c for c in json.loads(event.changes_json) if c["field"]=="Sample status"), {})
                except (TypeError, ValueError, KeyError):
                    continue
                if event.stage == 6 and change.get("after") == "RECEIVED_AT_LAB":
                    lab_received.setdefault(event.sample_id,event.changed_at)
                if event.stage == 10 and change.get("after") == "RESULTS_APPROVED":
                    lab_approved.setdefault(event.sample_id,event.changed_at)
            for sample in samplemap[receipt.id]:
                if sample.sample_datetime:
                    activities[(sample.sample_datetime+IST_OFFSET).date()]["additional_samples"] += 1
                else:
                    # Undated records still count in the receipt cohort.
                    activities[None]["additional_samples"] += 1
                for t in resultsmap[sample.id]:
                    activity = activities[(t.entered_at+IST_OFFSET).date() if t.entered_at else None]
                    activity["additional_tests"] += 1
                    elem = activity["elements"].setdefault(t.attribute_id, {"label": t.attribute_code, "count": 0})
                    elem["count"] += 1
                approved_at = lab_approved.get(sample.id)
                if approved_at:
                    a = activities[(approved_at+IST_OFFSET).date()]
                    a["lab_approved"] += 1
                    duration = finite_hours(lab_received.get(sample.id), approved_at)
                    if duration is not None:
                        a["lab_hours"] += duration
                        a["lab_timed"] += 1
        initial_outcome, initial_decided = terminal_outcome(initial, samplemap, decisions)
        latest_outcome, latest_decided = terminal_outcome(latest, samplemap, decisions)
        stage = classify(chain, samplemap, decisions, saved)[0] if cycles else "not_resampled"
        # TAT clocks are recorded UTC event/decision timestamps, not mixed receipt wall time.
        details = {"mid": initial.material_identity or initial.id, "receipt_no": initial.receipt_no,
            "mid_date": initial.receipt_datetime.date(), "latest_receipt_no": latest.receipt_no,
            "cycles": cycles, "initial_outcome": initial_outcome, "latest_outcome": latest_outcome,
            "pending_stage": stage, "extra_tat": finite_hours(initial_decided, latest_decided) if cycles else None,
            "resample_tat": finite_hours(first_created, latest_decided) if cycles else None,
            "store_id": initial.store_id, "location": " / ".join(str(x or "") for x in
                (initial.plant_code, initial.sms_code, initial.store_code))}
        if basis == "mr":
            total = empty_activity()
            for activity in activities.values():
                add_activity(total, activity)
            group_for(initial, initial.receipt_datetime.date())["mids"].append({**details, **total})
        else:
            for day, activity in activities.items():
                if day is not None and start <= day <= end:
                    group_for(initial,day)["mids"].append({**details, **activity})
    rows = sorted(groups.values(), key=lambda r:(r["date"],r["supplier_name"].casefold(),r["material_name"].casefold(),r["supplier_id"],r["material_id"]))
    for row in rows:
        row["mids"].sort(key=lambda m:m["receipt_no"])
        row["counts"] = aggregate(row["mids"],basis)["counts"]
    return {"rows":rows, "totals":aggregate([m for row in rows for m in row["mids"]],basis), "excluded":excluded}


def build_report(db, date_from, date_to, basis, store_ids):
    if date_from > date_to or date_to == date.max or (date_to-date_from).days >= 3650:
        raise HTTPException(400, "Select 1–3650 calendar days in order.")
    stores = parse_scope(store_ids)
    cohort = select(identity(Receipt)).join(Material, Material.id == Receipt.material_id).where(
        Receipt.resample_sequence == 0, Material.material_category == "FERRO_ALLOY")
    if stores is not None:
        cohort = cohort.where(Receipt.store_id.in_(stores))
    if basis == "mr":
        cohort = cohort.where(*within(Receipt.receipt_datetime,date_from,date_to,"mr"))
    else:
        # Constrain by all supported workload clocks, including records on older MIDs.
        additional = select(identity(Receipt)).where(Receipt.resample_sequence>0, or_(
            Receipt.id.in_(select(Receipt.id).where(*within(Receipt.receipt_datetime,date_from,date_to,"mr")).correlate(None)),
            Receipt.id.in_(select(Sample.receipt_id).where(*within(Sample.sample_datetime,date_from,date_to,"sample"))),
            Receipt.id.in_(select(Sample.receipt_id).join(TestResult,TestResult.sample_id==Sample.id).where(
                *within(TestResult.entered_at,date_from,date_to,"event"))),
            Receipt.id.in_(select(ReceiptWorkflowLog.receipt_id).where(ReceiptWorkflowLog.stage==10,
                *within(ReceiptWorkflowLog.changed_at,date_from,date_to,"event")))))
        cohort = cohort.where(identity(Receipt).in_(additional.correlate(None)))
    members = select(Receipt.id).where(identity(Receipt).in_(cohort))
    receipts = db.query(Receipt.id,Receipt.receipt_no,Receipt.material_identity,Receipt.resample_sequence,Receipt.receipt_datetime,
        Receipt.plant_id,Receipt.sms_id,Receipt.store_id,Receipt.plant_code,Receipt.sms_code,Receipt.store_code,
        Receipt.inspection_status,Receipt.supplier_id,Receipt.material_id,Material.material_name,Supplier.supplier_name
    ).join(Material,Material.id==Receipt.material_id).join(Supplier,Supplier.id==Receipt.supplier_id).filter(identity(Receipt).in_(cohort)).all()
    samples = db.query(Sample.id,Sample.receipt_id,Sample.sample_datetime,Sample.sample_status,Sample.sample_type,Sample.is_final).filter(Sample.receipt_id.in_(members)).all()
    decisions = db.query(Disposition.id,Disposition.receipt_id,Disposition.disposition,Disposition.decided_at).filter(Disposition.receipt_id.in_(members)).all()
    results = db.query(TestResult.sample_id,TestResult.numeric_result,TestResult.text_result,TestResult.entered_at,
        QualityAttribute.id.label("attribute_id"),QualityAttribute.attribute_code).join(Sample,Sample.id==TestResult.sample_id
        ).join(SpecificationAttribute,SpecificationAttribute.id==TestResult.specification_attribute_id
        ).join(QualityAttribute,QualityAttribute.id==SpecificationAttribute.attribute_id).filter(Sample.receipt_id.in_(members)).all()
    events = db.query(ReceiptWorkflowLog.id,ReceiptWorkflowLog.receipt_id,ReceiptWorkflowLog.sample_id,
        ReceiptWorkflowLog.stage,ReceiptWorkflowLog.changed_at,ReceiptWorkflowLog.changes_json).filter(
        ReceiptWorkflowLog.receipt_id.in_(members),ReceiptWorkflowLog.stage.in_((1,6,10))).all()
    return {"date_from":date_from,"date_to":date_to,"basis":basis,"generated_at":datetime.utcnow().isoformat()+"Z",
            **summarize_workload(receipts,samples,decisions,results,events,date_from,date_to,basis),
            "metrics":{k:{"label":label,"logic":logic} for k,(label,logic) in {**DIMENSIONS,**METRICS}.items()},
            "pending_labels":PENDING,"outcome_labels":OUTCOME_LABELS}


@router.get("/resampling-workload")
def workload(date_from: date, date_to: date, basis: Basis="mr", store_ids: str|None=None, db: Session=Depends(get_db)):
    return build_report(db,date_from,date_to,basis,store_ids)


def worked_example(row, key):
    counts = row["counts"]
    if key in DIMENSIONS:
        return str(row[key])
    value = counts[key]
    if value is None:
        return "N/A (no eligible evidence or denominator)"
    if key == "rate":
        return f'{counts["resampled"]} / {counts["total"]} × 100 = {value}%'
    if key == "workload_pct":
        return f'{counts["additional_mrs"]} / {counts["total"]} × 100 = {value}%'
    if key == "resampled":
        return f'{counts["r1"]} R1 + {counts["r2"]} R2 + {counts["r3"]} R3 + {counts["r4plus"]} R4+ = {value}'
    if key == "total":
        return f'{value} distinct MIDs in this group'
    if key in ("avg_extra_tat","avg_resample_tat"):
        field = "extra_tat" if key == "avg_extra_tat" else "resample_tat"
        values = [m[field] for m in row["mids"] if m[field] is not None]
        return f'{sum(values):.2f} hours / {len(values)} eligible MIDs = {value} hours'
    if key in ADDITIVE:
        vals = [m[key] for m in row["mids"] if m[key]]
        shown = [f"{v:.2f}" if key == "lab_hours" else str(v) for v in vals[:5]]
        if len(vals) > 5:
            shown.append(f"{sum(vals[5:]):.2f} (remaining)" if key == "lab_hours" else f"{sum(vals[5:])} (remaining)")
        return (" + ".join(shown) if shown else "0") + f" = {value}"
    return f'{value} matching distinct MIDs out of {counts["total"]}'

@router.post("/resampling-workload/export")
def export_workload(payload:dict,date_from:date,date_to:date,basis:Basis="mr",store_ids:str|None=None,db:Session=Depends(get_db)):
    report=build_report(db,date_from,date_to,basis,store_ids)
    selected=payload.get("groups")
    if not isinstance(selected,list) or any(not isinstance(g,list) or len(g)!=3 or not all(isinstance(x,str) for x in g) for g in selected):
        raise HTTPException(400,"Invalid visible groups")
    lookup={(r["date"].isoformat(),r["supplier_id"],r["material_id"]):r for r in report["rows"]}
    rows=[lookup[key] for key in dict.fromkeys(tuple(g) for g in selected) if key in lookup]
    keys=[k for k in METRICS if basis=="mr" or k not in ACTIVITY_OMIT]
    wb=Workbook(); ws=wb.active;ws.title="Resampling workload"
    headers=["MID date" if basis=="mr" else "Activity date","Supplier name","Ferroalloy name",*(METRICS[k][0] for k in keys)]
    ws.append(headers)
    for row in rows:
        ws.append([row["date"],row["supplier_name"],row["material_name"],*(row["counts"][k] for k in keys)])
        ws.cell(ws.max_row,1).number_format="dd mmm yyyy"
        ws.cell(ws.max_row,2).data_type="s";ws.cell(ws.max_row,3).data_type="s"
    ws.freeze_panes="D2";ws.auto_filter.ref=ws.dimensions
    for i,k in enumerate((*DIMENSIONS,*keys),1):
        cell=ws.cell(1,i);cell.font=Font(bold=True,color="FFFFFF");cell.fill=PatternFill("solid",fgColor="24456B")
        logic=report["metrics"][k]["logic"]
        examples=[]
        for j,row in enumerate(rows[:3],1):
            examples.append(f"Row {j}: {worked_example(row,k)}")
        cell.comment=Comment(logic+"\n"+"\n".join(examples),"FAiQMS")
        ws.column_dimensions[get_column_letter(i)].width=28
    total=aggregate([m for row in rows for m in row["mids"]],basis)
    summary=wb.create_sheet("Filtered totals")
    summary.append(["Date basis",basis]);summary.append(["From",date_from]);summary.append(["To",date_to])
    summary.append(["Current state generated at (UTC)",report["generated_at"]])
    summary.append(["Metric","Value","Logic"])
    for k in keys:summary.append([METRICS[k][0],total["counts"][k],METRICS[k][1]])
    summary.column_dimensions["A"].width=38;summary.column_dimensions["B"].width=28;summary.column_dimensions["C"].width=100
    detail=wb.create_sheet("MID detail")
    detail.append(["Report date","Original MID date","Supplier","Ferroalloy","MID","Original receipt","Latest receipt","Location","Current cycles","Initial outcome","Latest outcome","Pending stage","Additional MR count","Additional sample count","Additional test count","Additional TAT (h)","Resample TAT (h)","Lab elapsed hours"])
    for row in rows:
        for m in row["mids"]:
            detail.append([row["date"],m["mid_date"],row["supplier_name"],row["material_name"],m["mid"],m["receipt_no"],m["latest_receipt_no"],m["location"],m["cycles"],m["initial_outcome"],m["latest_outcome"],m["pending_stage"],m["additional_mrs"],m["additional_samples"],m["additional_tests"],m["extra_tat"],m["resample_tat"],m["lab_hours"]])
            for c in detail[detail.max_row]:
                if isinstance(c.value,str):c.data_type="s"
    detail.freeze_panes="E2";detail.auto_filter.ref=detail.dimensions
    out=BytesIO();wb.save(out);out.seek(0)
    return StreamingResponse(out,media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition":"attachment; filename=FAiQMS-resampling-workload.xlsx"})

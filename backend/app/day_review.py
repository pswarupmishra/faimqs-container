"""Daily executive brief. Receipt outcomes and lab event clocks are independent."""
from datetime import date, datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case, func, or_
from sqlalchemy.orm import Session

from .calendar_counts import OUTCOMES
from .daily_report import receipt_paths
from .database import get_db
from .date_scope import IST_OFFSET
from .models import Receipt, ReceiptWorkflowLog as Event, Material, StoreLocation

router = APIRouter(prefix="/api/v1/reports", tags=["Day in Review"])


def supplier_results(rows):
    by_id = {}
    for row in rows:
        supplier = by_id.setdefault(row["supplier_id"], {
            "name": row["supplier_name"], "total": 0, "multi": 0,
            **dict.fromkeys((*OUTCOMES.values(), "wip"), 0)})
        nodes = row["nodes"]
        supplier["total"] += 1
        supplier["multi"] += int("multi_pass" in nodes)
        outcome = "wip"
        if "marked_final" in nodes:
            outcome = next(label for status, label in OUTCOMES.items() if "combined:"+status in nodes)
        supplier[outcome] += 1
    return sorted(by_id.values(), key=lambda s: (-s["rejected"], -s["total"], s["name"]))


def lab_activity(db, store_id, start, end):
    # One first timestamp per sample per milestone. Stage 10 also logs final marking.
    milestones = [func.min(case((Event.stage == stage, Event.changed_at))).label(key)
                  for stage, key in [(6, "received"), (7, "started"), (9, "submitted"), (10, "approved")]]
    q = db.query(*milestones).select_from(Event).join(Receipt, Receipt.id == Event.receipt_id).join(
        Material, Material.id == Receipt.material_id).filter(
        Material.material_category == "FERRO_ALLOY", Event.sample_id.isnot(None),
        Event.stage.in_([6, 7, 9, 10]), Event.changed_at < end,
        or_(Event.stage != 10, ~Event.changes_json.contains('"Final sample"')))
    if store_id:
        q = q.filter(Receipt.store_id == store_id)
    lab = dict.fromkeys(("opening", "received", "started", "submitted", "approved",
                         "waiting", "testing", "review", "over24", "unmatched"), 0)
    for r in q.group_by(Event.sample_id):
        if not r.received or (r.approved and r.approved < r.received):
            if any(t and t >= start for t in r):
                lab["unmatched"] += 1
            continue
        if r.approved and r.approved < start:
            continue
        lab["opening" if r.received < start else "received"] += 1
        for key in ("started", "submitted", "approved"):
            t = getattr(r, key)
            if t and t >= start:
                lab[key] += 1
        if not r.approved:
            lab["review" if r.submitted else "testing" if r.started else "waiting"] += 1
            lab["over24"] += int(end-r.received >= timedelta(days=1))
    lab["closing"] = lab["waiting"] + lab["testing"] + lab["review"]
    return lab


@router.get("/day-review")
def day_review(day: date, store_id: str | None = None, db: Session = Depends(get_db)):
    now = datetime.utcnow()
    today = (now+IST_OFFSET).date()
    if day > today or day <= date.min + timedelta(days=1):
        raise HTTPException(400, "Choose today or an earlier reporting date.")
    location = "All locations"
    if store_id:
        store = db.get(StoreLocation, store_id)
        if not store:
            raise HTTPException(404, "Unknown store.")
        location = " / ".join([store.sms.plant.plant_name, store.sms.sms_name, store.store_name])
    start = datetime.combine(day, datetime.min.time()) - IST_OFFSET
    paths = receipt_paths(db, day, day, store_id)
    suppliers = supplier_results(paths["rows"])
    return {"day": day, "location": location, "as_of": now.isoformat()+"Z", "live": day == today,
            "suppliers": suppliers, "excluded": paths["excluded"],
            "totals": paths["totals"],
            "lab": lab_activity(db, store_id, start, min(now, start+timedelta(days=1)))}

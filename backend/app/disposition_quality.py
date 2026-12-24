"""Read-only, disposition-scoped comparisons using the Sampling Workflow's stored results."""
import json
from collections import defaultdict
from datetime import timezone

from sqlalchemy.orm import joinedload

from .models import Sample, SpecificationAttribute, TestResult


def _clock(value):
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def is_final_mark(log):
    return any(c.get("field") == "Final sample" for c in json.loads(log.changes_json))


def is_disposition(log):
    return log.stage == 11 and not is_final_mark(log) and log.changed_at is not None


def combine_status(statuses):
    """A failure is never masked by a passing or missing comparison."""
    if "FAIL" in statuses:
        return "FAIL"
    if statuses and all(s == "PASS" for s in statuses):
        return "PASS"
    if any(s != "NO_DATA" for s in statuses):
        return "PENDING"
    return "NO_DATA"


def comparisons(db, receipts, logs, *, detail=False, day=None):
    """Batch-load the locked specification and approved sample results.

    A disposition is a receipt-level decision. For older logs without a sample
    reference, use only the samples with a recorded approval at or before that
    decision, on that receipt. Never use a later resampling receipt or guess
    from the disposition label. Final-mark entries are not approval events.
    """
    candidates = {}
    receipt_by_id = {r.id: r for r in receipts}
    for receipt in receipts:
        receipt_logs = logs.get(receipt.id, [])
        approvals = defaultdict(list)
        for log in receipt_logs:
            if (log.stage == 10 and log.sample_id and log.changed_at is not None
                    and not is_final_mark(log)):
                approvals[log.sample_id].append(_clock(log.changed_at))
        for log in receipt_logs:
            if not is_disposition(log):
                continue
            at = _clock(log.changed_at)
            if day is not None and at.astimezone(day[1]).date() != day[0]:
                continue
            ids = {sid for sid, dates in approvals.items() if any(d <= at for d in dates)}
            # A recorded sample reference narrows the comparison. Receipt-level
            # decisions otherwise cover all samples approved at decision time.
            if log.sample_id:
                ids.intersection_update({log.sample_id})
            candidates[log.id] = (log, ids)

    if not candidates:
        return {}
    sample_ids = set().union(*(ids for _, ids in candidates.values()))
    samples = {s.id: s for s in db.query(Sample).filter(Sample.id.in_(sample_ids)).all()} if sample_ids else {}
    attrs = defaultdict(list)
    spec_ids = {receipt_by_id[log.receipt_id].specification_id for log, _ in candidates.values()}
    if samples:
        for a in db.query(SpecificationAttribute).options(joinedload(SpecificationAttribute.attribute)).filter(
                SpecificationAttribute.specification_id.in_(spec_ids)).order_by(
                SpecificationAttribute.display_sequence, SpecificationAttribute.id):
            attrs[a.specification_id].append(a)
    results = {}
    if samples:
        for result in db.query(TestResult).filter(
                TestResult.sample_id.in_(samples), TestResult.result_status == "APPROVED"):
            results[(result.sample_id, result.specification_attribute_id)] = result

    output = {}
    for event_id, (log, ids) in candidates.items():
        receipt = receipt_by_id[log.receipt_id]
        sample_details = []
        sample_statuses = []
        for sid in sorted(ids, key=lambda sid: samples[sid].sample_no if sid in samples else sid):
            sample = samples.get(sid)
            if not sample or sample.receipt_id != receipt.id:
                continue
            rows = []
            evaluations = []
            has_result = False
            for a in attrs[receipt.specification_id]:
                result = results.get((sid, a.id))
                if result and (result.entered_at is None or _clock(result.entered_at) > _clock(log.changed_at)):
                    result = None
                actual = (result.numeric_result if result.numeric_result is not None else result.text_result) if result else None
                has_result |= result is not None
                evaluation = result.evaluation_status if actual is not None and result.evaluation_status in {"PASS", "FAIL"} else "PENDING"
                evaluations.append(evaluation)
                if detail:
                    rows.append({"specification_attribute_id": a.id, "code": a.attribute.attribute_code,
                                 "name": a.attribute.attribute_name, "uom": a.attribute.uom,
                                 "lsl": float(a.lsl) if a.lsl is not None else None,
                                 "aim_value": float(a.aim_value) if a.aim_value is not None else None,
                                 "target_value": a.target_value,
                                 "usl": float(a.usl) if a.usl is not None else None,
                                 "result": float(actual) if result and result.numeric_result is not None else actual,
                                 "evaluation": evaluation})
            status = combine_status(evaluations) if has_result else "NO_DATA"
            sample_statuses.append(status)
            if detail:
                sample_details.append({"sample_id": sid, "sample_no": sample.sample_no,
                                       "status": status, "tests": rows})
        status = combine_status(sample_statuses)
        output[event_id] = {"status": status}
        if detail:
            output[event_id].update(event_id=event_id, receipt_no=receipt.receipt_no,
                                    sequence=receipt.resample_sequence, spec_version=receipt.specification.version,
                                    changed_at=_clock(log.changed_at).isoformat(), samples=sample_details)
    return output

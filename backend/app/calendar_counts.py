"""Calendar MID reconciliation, using the current state of an original-receipt cohort."""
from collections import defaultdict

OUTCOMES = {
    "ACCEPTED": "accepted",
    "ACCEPTED_WITH_DEVIATION": "deviation",
    "CONDITIONALLY_ACCEPTED": "conditional",
    "REJECTED": "rejected",
}
KEYS = ("mid", "resampled", *OUTCOMES.values(), "pending", "wip")


def summarize_calendar(receipts, samples, dispositions):
    chains, samplemap, decisions = defaultdict(list), defaultdict(list), {}
    for receipt in receipts:
        chains[receipt.material_identity or receipt.id].append(receipt)
    for sample in samples:
        samplemap[sample.receipt_id].append(sample)
    for decision in sorted(dispositions, key=lambda row: (row.decided_at, row.id)):
        decisions[decision.receipt_id] = decision

    days = defaultdict(lambda: dict.fromkeys(KEYS, 0))
    for chain in chains.values():
        chain.sort(key=lambda row: (row.resample_sequence, row.receipt_datetime, row.id))
        initial, current = chain[0], chain[-1]
        if initial.resample_sequence != 0:
            continue
        counts = days[initial.receipt_datetime.date().isoformat()]
        counts["mid"] += 1
        # As in executive sampling_pass, creation of a draft MR alone is not a pass.
        if any(row.resample_sequence > 0 and samplemap[row.id] for row in chain):
            counts["resampled"] += 1
        # Superseded final samples must never count as the current disposition.
        decision = decisions.get(current.id)
        approved = [s for s in samplemap[current.id] if s.sample_status == "RESULTS_APPROVED"]
        if decision and decision.disposition in OUTCOMES and decision.disposition == current.inspection_status and approved:
            if any(s.is_final for s in approved):
                counts[OUTCOMES[decision.disposition]] += 1
            else:
                counts["pending"] += 1
        else:
            counts["wip"] += 1
    return dict(sorted(days.items()))

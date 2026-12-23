"""Calendar MID reconciliation, using the current state of an original-receipt cohort."""
from collections import defaultdict

from .executive_dimensions import pass_result

OUTCOMES = {
    "ACCEPTED": "accepted",
    "ACCEPTED_WITH_DEVIATION": "deviation",
    "CONDITIONALLY_ACCEPTED": "conditional",
    "REJECTED": "rejected",
}
KEYS = ("mid", *OUTCOMES.values(), "wip")


def summarize_calendar(receipts, samples, dispositions, on_mid=None):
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
        initial = chain[0]
        if initial.resample_sequence != 0:
            continue
        counts = days[initial.receipt_datetime.date().isoformat()]
        counts["mid"] += 1
        outcome = "wip"
        if any(s.sample_type == "INITIAL" for s in samplemap[initial.id]):
            status, marking = pass_result(chain, samplemap, decisions)
            if marking == "marked_final":
                outcome = OUTCOMES[status]
        counts[outcome] += 1
        if on_mid:
            on_mid(chain, samplemap, outcome)
    return dict(sorted(days.items()))

from datetime import datetime
from types import SimpleNamespace as Row
import unittest

from app.calendar_counts import summarize_calendar


def receipt(id, mid, seq=0, state="ACCEPTED", date=datetime(2026, 12, 2)):
    return Row(id=id, material_identity=mid, resample_sequence=seq,
               receipt_datetime=date, inspection_status=state)


def sample(id, final=True, approved=True):
    return Row(receipt_id=id, sample_type="INITIAL", is_final=final,
               sample_status="RESULTS_APPROVED" if approved else "LAB_IN_PROGRESS")


def decision(id, outcome="ACCEPTED"):
    return Row(id=id, receipt_id=id, disposition=outcome, decided_at=datetime(2026, 12, 3))


class CalendarCountsTests(unittest.TestCase):
    def test_unique_mids_latest_final_and_reconciliation(self):
        receipts = [
            receipt("a", "M1"), receipt("b", "M1", 1, "REJECTED", datetime(2027, 1, 1)),
            receipt("c", "M2", state="ACCEPTED_WITH_DEVIATION"),
            receipt("d", "M3", state="CONDITIONALLY_ACCEPTED"),
            receipt("e", "M4"),
            receipt("f", "M5", state="LAB_IN_PROGRESS"),
            receipt("g", "M6"), receipt("h", "M6", 1, "DRAFT"),
            receipt("i", "M7"),
            receipt("j", "M8", state="PENDING_SAMPLING"),
        ]
        samples = [sample("a"), sample("b"), sample("b"), sample("c"), sample("d"),
                   sample("e", final=False), sample("f", approved=False),
                   sample("g"), sample("i"), sample("i")]
        decisions = [decision("a"), decision("b", "REJECTED"),
                     decision("c", "ACCEPTED_WITH_DEVIATION"), decision("d", "CONDITIONALLY_ACCEPTED"),
                     decision("e"), decision("g"), decision("i")]
        details = {}
        def collect(chain, samplemap, outcome):
            details[chain[0].material_identity] = outcome

        result = summarize_calendar(receipts, samples, decisions, collect)
        counts = result["2026-12-02"]
        self.assertEqual(len(details), counts["mid"])
        self.assertEqual(details["M1"], "rejected")
        for key in counts.keys() - {"mid"}:
            self.assertEqual(list(details.values()).count(key), counts[key])
        self.assertEqual(list(result), ["2026-12-02"])
        self.assertEqual(result["2026-12-02"], {
            "mid":8, "accepted":2, "deviation":1,
            "conditional":1, "rejected":1, "wip":3,
        })

    def test_missing_initial_or_mismatched_decision_not_final(self):
        receipts = [receipt("a", "M1"), receipt("b", "M2")]
        samples = [sample("a"), sample("b")]
        samples[0].sample_type = "RETEST"
        result = summarize_calendar(receipts, samples, [decision("a"), decision("b", "REJECTED")])
        self.assertEqual(result["2026-12-02"]["wip"], 2)
        self.assertEqual(result["2026-12-02"]["accepted"], 0)

if __name__ == "__main__":
    unittest.main()

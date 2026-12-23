import unittest
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi import HTTPException

from app.database import Base
from app.daily_report import daily_report, group_daily, summarize_daily
from app.demo_data import load_demo_data
from app.executive_dimensions import PASS_OUTCOMES, MARKING, summarize_dimensions
from app.executive_resampling import resampling_report
from app.models import Receipt
from test_executive_resampling import receipt, decision, START
from test_executive_dimensions import sample


def row(mid, seq, **kw):
    return receipt(mid, seq, supplier_id="supplier", supplier_name="Supplier",
                   **kw)


class DailyReportTests(unittest.TestCase):
    def test_group_by_original_date_supplier_material_not_receipt_or_location(self):
        first = row('first', 0, inspection_status='ACCEPTED')
        second = row('second', 0, store_id='another-store', inspection_status='REJECTED')
        later = row('first', 1, inspection_status='ACCEPTED')
        next_day = row('next-day', 0, receipt_datetime=START+timedelta(days=1))
        other_grade = row('other-grade', 0, material_id='other-material', material_name='Ferro Chrome')
        report = group_daily(summarize_daily(
            [first, second, later, next_day, other_grade],
            [sample(first), sample(later, kind='RETEST', final=True), sample(second, final=True)],
            [decision(later, 'ACCEPTED'), decision(second, 'REJECTED')]))
        self.assertEqual(len(report['rows']), 3)
        merged = next(r for r in report['rows'] if r['date']==START.date() and r['material_id']=='m')
        self.assertEqual(merged['counts']['total'], 2)
        self.assertEqual(merged['counts']['single_pass'], 1)
        self.assertEqual(merged['counts']['multi_pass'], 1)
        self.assertEqual(merged['counts']['finalized'], 2)
        self.assertEqual(merged['counts']['combined:ACCEPTED'], 1)
        self.assertEqual(merged['counts']['combined:REJECTED'], 1)
        for key, total in report['totals'].items():
            self.assertEqual(sum(r['counts'][key] for r in report['rows']), total)

    def test_every_node_reconciles_with_homepage_and_duplicate_samples_count_once(self):
        receipts, samples, decisions = [], [], []
        for pass_key in ("single_pass", "multi_pass"):
            for outcome in PASS_OUTCOMES:
                mid = f"{pass_key}-{outcome}"
                first = row(mid, 0, inspection_status=outcome)
                receipts.append(first)
                samples.append(sample(first, final=True))
                last = first
                if pass_key == "multi_pass":
                    last = row(mid, 1, inspection_status=outcome)
                    receipts.append(last)
                    samples.extend([sample(last, kind="RETEST"), sample(last, kind="RETEST")])
                if outcome != "WIP":
                    decisions.append(decision(last, outcome))
        blocked = row("blocked", 0, inspection_status="PENDING_SAMPLING")
        receipts.append(blocked)
        marked_open = row("open", 0, inspection_status="ACCEPTED")
        receipts.extend([marked_open, row("open", 1)])
        samples.append(sample(marked_open, final=True))
        decisions.append(decision(marked_open, "ACCEPTED"))
        receipts.extend([row("moved", 0), row("moved", 1, store_id="other")])
        result = summarize_daily(receipts, samples, decisions)
        expected = summarize_dimensions(receipts, samples, decisions, [], None, None)["store"]["lifecycle"]
        totals = result["totals"]
        self.assertEqual(result["excluded"], 1)
        self.assertEqual(len(result["rows"]), expected["total"])
        self.assertEqual(totals["total"], expected["total"])
        self.assertEqual(totals["no_initial"], expected["no_initial"])
        self.assertEqual(totals["initial_created"], expected["total"] - expected["no_initial"])
        for outcome in PASS_OUTCOMES:
            self.assertEqual(totals[f"combined:{outcome}"], sum(expected["pass_outcomes"][p][outcome] for p in ("single_pass", "multi_pass")))
        for p in ("single_pass", "multi_pass"):
            self.assertEqual(totals[p], expected[p])
            for outcome in PASS_OUTCOMES:
                self.assertEqual(totals[f"{p}:{outcome}"], expected["pass_outcomes"][p][outcome])
        for mark in MARKING:
            self.assertEqual(totals[mark], sum(expected["marking_links"][p][o][mark] for p in ("single_pass", "multi_pass") for o in PASS_OUTCOMES))
        self.assertEqual(totals["finalized"], expected["finalized"])
        self.assertEqual(totals["lifecycle_pending"], expected["total"] - expected["finalized"])
        paths = {r["material_identity"]: r["nodes"] for r in result["rows"]}
        self.assertEqual(paths["blocked"], ["total", "no_initial", "lifecycle_pending"])
        self.assertEqual(paths["open"], ["total", "initial_created", "single_pass", "single_pass:ACCEPTED", "combined:ACCEPTED", "marked_final", "lifecycle_pending"])
        self.assertEqual(len(totals), 25)

    def test_endpoint_scope_and_later_sequences(self):
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        db = sessionmaker(bind=engine)()
        try:
            load_demo_data(db, sample_count=36, anchor=datetime(2026, 12, 20))
            repeat = db.query(Receipt).filter(Receipt.resample_sequence > 0).first()
            self.assertIsNotNone(repeat)
            initial = db.query(Receipt).filter_by(material_identity=repeat.material_identity, resample_sequence=0).one()
            day = START.date()
            initial.receipt_datetime = START + timedelta(hours=23, minutes=59, seconds=59)
            repeat.receipt_datetime = START + timedelta(days=1, hours=2)
            db.commit()
            daily = daily_report(day, initial.store_id, db)
            self.assertTrue(any(r['supplier_id']==initial.supplier_id and r['material_id']==initial.material_id and r['date']==day for r in daily['rows']))
            next_day = daily_report(day+timedelta(days=1), initial.store_id, db)
            date_range = daily_report(store_ids=initial.store_id, db=db, date_from=day, date_to=day+timedelta(days=1))
            for key, total in date_range['totals'].items():
                self.assertEqual(total, daily['totals'][key]+next_day['totals'][key])
                self.assertEqual(total, sum(r['counts'][key] for r in date_range['rows']))
            with self.assertRaises(HTTPException):
                daily_report(db=db, date_from=day+timedelta(days=1), date_to=day)
            self.assertEqual(daily_report(day, "", db)["rows"], [])
            self.assertEqual(daily_report(day, "unknown", db)["rows"], [])
            home = resampling_report(day, day, db)["locations"][initial.store_id]["dimensions"]["lifecycle"]
            self.assertEqual(daily["totals"]["total"], home["total"])
            self.assertEqual(daily["totals"]["multi_pass"], home["multi_pass"])
            self.assertEqual(daily["totals"]["finalized"], home["finalized"])
            report_row = next(r for r in daily["rows"] if r['supplier_id']==initial.supplier_id and r['material_id']==initial.material_id)
            self.assertEqual(report_row["date"], initial.receipt_datetime.date())
            self.assertEqual(report_row["supplier_name"], initial.supplier.supplier_name)
            self.assertEqual(report_row["material_name"], initial.material.material_name)
        finally:
            db.close()
            engine.dispose()

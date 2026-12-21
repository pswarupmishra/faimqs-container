import json
import unittest
from datetime import date, datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.ilog import read_ilog, mr_network, comparison_metadata
from app.models import Receipt, ReceiptWorkflowLog, Sample, Supplier, Specification, Disposition


class ILogTest(unittest.TestCase):
    def test_resample_history_and_ist_midnight(self):
        engine = create_engine("sqlite://")
        Supplier.__table__.create(engine)
        Receipt.__table__.create(engine)
        Sample.__table__.create(engine)
        ReceiptWorkflowLog.__table__.create(engine)
        with Session(engine) as db:
            db.add(Supplier(id="b", supplier_name="Test Supplier", supplier_code="SUP1"))
            for seq in range(2):
                db.add(Receipt(id=str(seq), receipt_no=f"R{seq}", material_identity="m",
                               receipt_datetime=datetime(2025,12,15+seq), resample_sequence=seq, store_id=f"store{seq}", material_id="a", supplier_id="b",
                               specification_id="c", supplier_batch_no="d", internal_batch_no="e",
                               po_no="p", quantity=1, inspection_status="ACCEPTED"))
            db.add(Sample(id="s", receipt_id="1", sample_no="S1", sample_datetime=datetime(2025,12,25), is_final=True))
            db.add(Sample(id="t", receipt_id="1", sample_no="S2", is_final=False))
            for minute in range(29,32):
                db.add(ReceiptWorkflowLog(receipt_id="1", stage=4, sample_id="s" if minute==31 else "t",
                    sample_no="S1" if minute==31 else "S2", username="tester",
                    changed_at=datetime(2026,1,1,18,minute),
                    changes_json=json.dumps([dict(field="Sample status", after="COLLECTED")])))
            graph = mr_network(db, "m", "store0")
            self.assertEqual(graph["supplier"], {"name":"Test Supplier", "code":"SUP1"})
            self.assertEqual(graph["receipt_date"], "2025-12-15")
            self.assertEqual(graph["mr"], "m")
            self.assertEqual(read_ilog(db,None,None,1,options_for="mr")["values"],["m"])
            self.assertEqual(read_ilog(db,None,None,1,pivot=True,filters={"mr":["R0"]})["rows"],[])
            network = graph["receipts"]
            self.assertEqual([node["receipt"] for node in network], ["R0", "R1"])
            self.assertEqual(network[0]["samples"], [])
            self.assertEqual({s["sample"]:s["id"] for s in network[1]["samples"]}, {"S1":"s","S2":"t"})
            self.assertEqual(network[1]["disposition"], "ACCEPTED")
            self.assertEqual({s["sample"]:s["final"] for s in network[1]["samples"]}, {"S1":True,"S2":False})
            day = date(2026,1,2)
            rows = read_ilog(db, day, day, 1, date_basis="event")["rows"]
            self.assertEqual([row["final_sample"] for row in rows], ["N", "Y"])
            self.assertEqual([row["final_sample_status"] for row in rows], [None, "ACCEPTED"])
            self.assertEqual(rows[0]["changed_at"],"2026-01-01T18:30:00+00:00")
            self.assertEqual((rows[0]["mr"],rows[0]["receipt"],rows[0]["sample"]),("m","R1","S2"))
            self.assertEqual(rows[0]["sample_status"],"COLLECTED")
            self.assertIsNone(rows[0]["disposition"])
            for stage in (11, 1):
                db.add(ReceiptWorkflowLog(receipt_id="1", stage=stage,
                    changed_at=datetime(2026,1,1,18,32), changes_json="[]"))
            db.add(ReceiptWorkflowLog(receipt_id="0", stage=1,
                changed_at=datetime(2026,1,1,18,33), changes_json="[]"))
            history = read_ilog(db, None, None, 1)["rows"]
            self.assertEqual([r["receipt"] for r in history], ["R1"] * 5 + ["R0"])
            self.assertEqual([r["sample"] for r in history], ["S2", "S2", "S1", None, None, None])
            times = [row["changed_at"] for row in history]
            self.assertEqual(times, sorted(times))
            self.assertEqual(history[-2]["action"], "Quality disposition")
            from unittest.mock import patch
            with patch("app.ilog.PAGE_SIZE", 1):
                pivot = read_ilog(db, None, None, 1, pivot=True)
                self.assertEqual(pivot["rows"], history)
                self.assertFalse(pivot["has_next"])
                self.assertEqual(read_ilog(db, day, day, 1, date_basis="event", pivot=True)["rows"], history[1:])
                self.assertEqual(read_ilog(db, None, None, 2, pivot=True)["rows"], [])
                matching = read_ilog(db, None, None, 1, filters={"sample":["S1"],"final_sample":["Y"]})
                self.assertEqual(matching["rows"], [history[2]])
                self.assertFalse(matching["has_next"])
                options = read_ilog(db, None, None, 1, filters={"sample":["S1"],"receipt":"R1"}, options_for="sample")
                self.assertEqual(options["values"], ["","S1","S2"])
                self.assertEqual(read_ilog(db, day, day, 1, date_basis="event", filters={"sample_status":["COLLECTED"],
                    "changed_at":"2026-01-02 00:01","action":["Sample collected"]})["rows"], [history[2]])
                filtered_pivot = read_ilog(db, day, day, 1, date_basis="event", pivot=True,
                    filters={"sample_status":["COLLECTED"], "receipt":"R1", "final_sample":["Y","N"]})
                self.assertEqual(filtered_pivot["rows"], history[1:3])
                self.assertFalse(filtered_pivot["has_next"])
                self.assertIn("Sample collected", filtered_pivot["columns"])

                scoped = read_ilog(db, day, day, 1, date_basis="event", pivot=True, store_ids="store0", filters={"sample":["S1"]})
                self.assertEqual(scoped["rows"], [history[2]])
                self.assertEqual(read_ilog(db, day, day, 1, date_basis="event", store_ids="store1")["rows"], [])
                self.assertEqual(read_ilog(db, day, day, 1, date_basis="event", store_ids="", options_for="receipt")["values"], [])

            mr_day = date(2025,12,15)
            self.assertEqual(read_ilog(db,mr_day,mr_day,1)["rows"],history)
            sample_day = date(2025,12,25)
            sample_events = read_ilog(db,sample_day,sample_day,1,date_basis="sample")["rows"]
            self.assertEqual([r["sample"] for r in sample_events],["S1",None,None])
            db.add(Receipt(id="other",receipt_no="R9",material_identity="other",resample_sequence=0,
                           material_id="a",supplier_id="b",specification_id="c",supplier_batch_no="d",
                           internal_batch_no="e",po_no="p",quantity=1))
            db.add(ReceiptWorkflowLog(receipt_id="other",stage=1,changes_json="[]"))
            with patch("app.ilog.PAGE_SIZE", 3):
                self.assertFalse(read_ilog(db,None,None,1)["ends_group"])
                self.assertTrue(read_ilog(db,None,None,2)["ends_group"])
                self.assertFalse(read_ilog(db,None,None,3)["ends_group"])

    def test_comparison_uses_receipt_version_and_sample_testing_event(self):
        engine = create_engine("sqlite://")
        for model in (Receipt, Sample, Specification, Disposition, ReceiptWorkflowLog):
            model.__table__.create(engine)
        with Session(engine) as db:
            db.add(Specification(id="spec", material_id="m", version="V2"))
            db.add(Receipt(id="r", receipt_no="R", material_id="m", supplier_id="s",
                           specification_id="spec", supplier_batch_no="b", internal_batch_no="i", po_no="p", quantity=1))
            sample = Sample(id="s", receipt_id="r", sample_no="S")
            db.add(sample)
            self.assertIsNone(comparison_metadata(db, sample)["tested_at"])
            self.assertIsNone(comparison_metadata(db, sample)["disposition_remark"])
            for day, rid, reason in [(1,"r","Earlier"),(2,"r","Carbon above limit"),(3,"other","Other receipt")]:
                db.add(Disposition(receipt_id=rid, disposition="REJECTED", reason_text=reason,
                                   decided_at=datetime(2026,1,day)))
            for stage, sid, user in [(7,"s","tester"),(7,"other","other"),(10,"s","approver")]:
                db.add(ReceiptWorkflowLog(receipt_id="r", sample_id=sid, stage=stage, username=user,
                                         changed_at=datetime(2026,1,1,19), changes_json="[]"))
            self.assertEqual(comparison_metadata(db, sample), dict(
                version="V2", disposition_remark="Carbon above limit", tested_by="tester", tested_at="2026-01-01T19:00:00+00:00"))

    def test_network_neighbors(self):
        engine = create_engine("sqlite://")
        for model in (Supplier, Receipt, Sample):
            model.__table__.create(engine)
        with Session(engine) as db:
            def add(name, day, **changes):
                fields = dict(plant_id="p", sms_id="sms", store_id="store", material_id="m", supplier_id="s")
                fields.update(changes)
                db.add(Receipt(id=name, material_identity=name, receipt_no=name, resample_sequence=0,
                               receipt_datetime=datetime(2025,12,day), specification_id="c",
                               supplier_batch_no="d", internal_batch_no="e", po_no="p", quantity=1, **fields))
            for day in range(1,10):
                add(str(day), day)
            for field in ("supplier_id", "material_id", "plant_id", "sms_id", "store_id"):
                add(field, 5, **{field:"other"})
            graph = mr_network(db, "5")
            self.assertEqual([r["mr"] for r in graph["before"]], ["2","3","4"])
            self.assertEqual([r["mr"] for r in graph["after"]], ["6","7","8"])
            self.assertEqual(graph["before"][-1]["receipt_date"], "2025-12-04")
            self.assertEqual(graph["after"][0]["receipt_date"], "2025-12-06")
            self.assertEqual(graph["after"][0]["receipts"][0]["receipt"], "6")
            self.assertEqual(mr_network(db, "1")["before"], [])
            self.assertEqual(mr_network(db, "9")["after"], [])

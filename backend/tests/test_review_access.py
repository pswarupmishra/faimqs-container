from datetime import datetime, timedelta
import unittest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.database import Base
from app.main import group_grants
from app.page_access import permits
from app.day_review import lab_activity, supplier_results
from app.models import Material, Receipt, ReceiptWorkflowLog


class AccessTests(unittest.TestCase):
    def test_nested_permissions(self):
        keys = group_grants({"pages":["report:day-review","docs:overview","dashboard:home"]})
        self.assertEqual(set(keys), {"report:day-review","docs:overview","dashboard:home"})
        self.assertTrue(permits(set(keys), "/api/v1/reports/day-review","GET",{"report"}))
        self.assertTrue(permits(set(keys), "/api/v1/reports/tat/locations","GET",{"report"}))
        self.assertFalse(permits(set(keys), "/api/v1/reports/daily/export","POST",{"report"}))
        self.assertFalse(permits(set(keys), "/api/v1/documentation/data-model","GET",{"docs"}))
        self.assertFalse(permits(set(keys), "/api/v1/dashboard/summary","GET",{"dashboard"}))
        self.assertTrue(permits({"report"}, "/api/v1/reports/day-review","GET",{"report"}))
        self.assertTrue(permits({"report:mid-lifecycle-v2"}, "/api/v1/reports/mid-lifecycle/search","POST",{"report"}))
        self.assertFalse(permits({"config:specs"}, "/api/v1/config/materials","POST",{"config"}))
        self.assertFalse(permits({"users:accounts"}, "/api/v1/admin/groups","POST",{"users"}))
        self.assertFalse(permits({"users:groups"}, "/api/v1/admin/users","GET",{"users"}))
        self.assertTrue(permits({"users:accounts"}, "/api/v1/admin/groups","GET",{"users"}))
        self.assertFalse(permits({"sqi:documents"}, "/api/v1/sqi/catalog","GET",{"sqi"}))
        with self.assertRaises(HTTPException):
            group_grants({"pages":["report:unknown"]})
        self.assertEqual(group_grants({"pages":["report","report:daily"]}), ["report"])


class ReviewTests(unittest.TestCase):
    def test_supplier_final_only(self):
        rows=[dict(supplier_name="Example", supplier_id="a",nodes=[flag,"combined:REJECTED"])
              for flag in ["pending_final","marked_final"]]
        result=supplier_results(rows)[0]
        self.assertEqual((result["total"],result["rejected"],result["wip"]),(2,1,1))

    def test_lab_carry_over_and_day_boundary(self):
        engine=create_engine("sqlite://")
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            start=datetime(2026,12,1,18,30)
            db.add(Material(id="m",material_name="Test",material_description="Test",material_code="F",material_category="FERRO_ALLOY"))
            db.add(Receipt(id="r", material_id="m",material_identity="mid",supplier_id="s",store_id="x",
                receipt_no="a",supplier_batch_no="b",internal_batch_no="c",po_no="p",quantity=1,specification_id="v"))
            for sid,stage,hour in [("a",6,-35),("a",10,1),("b",6,0),("b",7,1),("b",9,2),("b",10,24),
                                   ("c",6,2),("d",6,24)]:
                db.add(ReceiptWorkflowLog(receipt_id="r",sample_id=sid,stage=stage,
                    changed_at=start+timedelta(hours=hour),changes_json="[]"))
            db.flush()
            lab=lab_activity(db,"x",start,start+timedelta(days=1))
            self.assertEqual([lab[k] for k in ("opening","received","approved","closing","review","over24")],
                             [1,2,1,2,1,1])
            self.assertEqual(lab_activity(db,"y",start,start+timedelta(days=1))["closing"],0)

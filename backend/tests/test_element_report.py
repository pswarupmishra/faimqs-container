import unittest
from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi import HTTPException

from app.database import Base
from app.models import (Material, Supplier, Specification, SpecificationAttribute, QualityAttribute,
                        AttributeGroup, Receipt, Sample, TestResult, Plant, SmsLocation, StoreLocation)
from app.element_report import element_catalog, element_series, utc_boundary


class ElementReportTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine)()
        db = self.db
        plant = Plant(plant_code="P", plant_name="Plant")
        db.add(plant); db.flush()
        sms = SmsLocation(plant_id=plant.id, sms_code="SMS", sms_name="SMS")
        db.add(sms); db.flush()
        self.stores = [StoreLocation(sms_id=sms.id, store_code=f"S{i}", store_name=f"Store {i}") for i in range(2)]
        self.suppliers = [Supplier(supplier_code=f"V{i}", supplier_name=f"Supplier {i}") for i in range(2)]
        self.material = Material(material_code="FA", material_name="FeMn", material_description="FeMn")
        group = AttributeGroup(group_code="CHEMISTRY", group_name="Chemistry")
        db.add_all([*self.stores, *self.suppliers, self.material, group]); db.flush()
        self.element = QualityAttribute(attribute_code="Mn", attribute_name="Manganese", group_id=group.id, uom="%")
        db.add(self.element); db.flush()
        for i in range(3):
            spec = Specification(material_id=self.material.id, version=f"V{i+1}")
            db.add(spec); db.flush()
            sa = SpecificationAttribute(specification_id=spec.id, attribute_id=self.element.id,
                                        lsl=Decimal("70.1")+i, usl=None if i==2 else Decimal("78.5")+i)
            db.add(sa); db.flush()
            r = Receipt(receipt_no=f"MR{i}", material_identity=f"MID{i}", material_id=self.material.id,
                        supplier_id=self.suppliers[i%2].id, specification_id=spec.id,
                        store_id=self.stores[i%2].id, supplier_batch_no=f"B{i}", internal_batch_no=f"I{i}",
                        po_no="PO", quantity=20)
            db.add(r); db.flush()
            s = Sample(receipt_id=r.id, sample_no=f"S{i}", is_final=i!=1,
                       sample_status="RESULTS_APPROVED" if i!=1 else "TESTING")
            db.add(s); db.flush()
            db.add(TestResult(sample_id=s.id, specification_attribute_id=sa.id,
                              numeric_result=Decimal("74.123456")+i,
                              result_status="APPROVED" if i!=1 else "DRAFT",
                              entered_at=datetime(2026, 12, 1, 18, 30+i)))
        db.commit()

    def tearDown(self):
        self.db.close(); self.engine.dispose()

    def series(self, **kw):
        return element_series(self.material.id, self.element.id, date(2026,12,2), date(2026,12,2),
                              db=self.db, **kw)["points"]

    def test_catalog_and_location_filter(self):
        all_materials = element_catalog(db=self.db)["materials"]
        self.assertEqual(len(all_materials), 1)
        self.assertEqual([e["code"] for e in all_materials[0]["elements"]], ["Mn"])
        self.assertEqual(len(all_materials[0]["suppliers"]), 2)
        one = element_catalog(store_ids=self.stores[1].id, db=self.db)["materials"][0]
        self.assertEqual([v["id"] for v in one["suppliers"]], [self.suppliers[1].id])
        self.assertEqual(len(self.series(store_ids=self.stores[1].id)), 1)
        self.assertEqual(self.series(store_ids=""), [])

    def test_multi_supplier_and_final(self):
        points = self.series(supplier_ids=",".join(v.id for v in self.suppliers))
        self.assertEqual(len(points), 3)
        self.assertEqual(len({p["supplier_id"] for p in points}), 2)
        self.assertEqual(len(self.series(supplier_ids=self.suppliers[0].id)), 2)
        self.assertEqual(len(self.series(sample_filter="final")), 2)
        self.assertEqual(self.series(supplier_ids=""), [])

    def test_exact_locked_spec_versions_and_ist(self):
        points = self.series()
        self.assertEqual([p["version"] for p in points], ["V1", "V2", "V3"])
        self.assertEqual(Decimal(points[0]["value"]), Decimal("74.123456"))
        self.assertEqual(Decimal(points[0]["lsl"]), Decimal("70.1"))
        self.assertEqual(Decimal(points[1]["usl"]), Decimal("79.5"))
        self.assertIsNone(points[2]["usl"])
        self.assertEqual(utc_boundary(date(2026,12,2)), datetime(2026,12,1,18,30))
        self.assertTrue(points[0]["date"].endswith("+00:00"))
        with self.assertRaises(HTTPException):
            self.series(sample_filter="latest")

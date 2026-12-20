import unittest
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.main import disposition, save_results
from app.models import Material, QualityAttribute, Receipt, Sample, Specification, SpecificationAttribute, Supplier, TestResult
from app.schemas import DispositionIn


class QualityResultLockTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()
        material = Material(material_code="MAT", material_name="Material", material_description="Material")
        supplier = Supplier(supplier_code="SUP", supplier_name="Supplier")
        self.db.add_all([material, supplier]); self.db.flush()
        specification = Specification(material_id=material.id, version="V1", status="APPROVED")
        self.db.add(specification); self.db.flush()
        attribute = QualityAttribute(attribute_code="SI", attribute_name="Silicon", data_type="NUMERIC", uom="%")
        self.db.add(attribute); self.db.flush()
        self.spec_attribute = SpecificationAttribute(specification_id=specification.id, attribute_id=attribute.id, mandatory=True, lsl=Decimal("70"), aim_value=Decimal("72.5"), usl=Decimal("75"))
        self.db.add(self.spec_attribute); self.db.flush()
        self.receipt = Receipt(receipt_no="RCV", material_id=material.id, supplier_id=supplier.id, specification_id=specification.id, supplier_batch_no="B1", internal_batch_no="I1", po_no="PO1", quantity=Decimal("1"), inspection_status="UNDER_REVIEW")
        self.db.add(self.receipt); self.db.flush()
        self.sample = Sample(sample_no="S1", receipt_id=self.receipt.id, sample_status="RESULTS_SUBMITTED")
        self.db.add(self.sample); self.db.flush()
        self.result = TestResult(sample_id=self.sample.id, specification_attribute_id=self.spec_attribute.id, numeric_result=Decimal("80"), evaluation_status="FAIL", result_status="APPROVED")
        self.db.add(self.result); self.db.commit()

    def tearDown(self):
        self.db.close()

    def test_submitted_results_cannot_be_edited(self):
        with self.assertRaises(HTTPException) as raised:
            save_results(self.sample.id, [], self.db)
        self.assertEqual(409, raised.exception.status_code)

    def test_accept_with_deviation_releases_batch(self):
        result = disposition(self.receipt.id, DispositionIn(disposition="ACCEPTED_WITH_DEVIATION", reason_text="Approved engineering deviation"), self.db)
        self.assertEqual("ACCEPTED_WITH_DEVIATION", result["inspection_status"])
        self.assertEqual("RELEASED", result["release_state"])

    def test_accept_with_deviation_requires_reason(self):
        with self.assertRaises(HTTPException) as raised:
            disposition(self.receipt.id, DispositionIn(disposition="ACCEPTED_WITH_DEVIATION"), self.db)
        self.assertEqual(400, raised.exception.status_code)

    def test_normal_acceptance_requires_all_results_to_pass(self):
        with self.assertRaises(HTTPException) as raised:
            disposition(self.receipt.id, DispositionIn(disposition="ACCEPTED"), self.db)
        self.assertEqual(409, raised.exception.status_code)
        self.result.evaluation_status = "PASS"; self.db.commit()
        result = disposition(self.receipt.id, DispositionIn(disposition="ACCEPTED", reason_text="All results conform"), self.db)
        self.assertEqual("RELEASED", result["release_state"])

    def test_deviation_and_rejection_require_an_out_of_spec_result(self):
        self.result.evaluation_status = "PASS"; self.db.commit()
        for value in ("ACCEPTED_WITH_DEVIATION", "REJECTED"):
            with self.assertRaises(HTTPException) as raised:
                disposition(self.receipt.id, DispositionIn(disposition=value, reason_text="Review remark"), self.db)
            self.assertEqual(409, raised.exception.status_code)

    def test_rejection_with_failed_result_is_blocked_and_rejected(self):
        result = disposition(self.receipt.id, DispositionIn(disposition="REJECTED", reason_text="Deviation not acceptable"), self.db)
        self.assertEqual("REJECTED", result["inspection_status"])
        self.assertEqual("REJECTED", result["release_state"])

    def test_grade_restriction_classifies_deviation_as_conditional_and_preserves_remarks(self):
        import json
        from app.models import Disposition,ReceiptWorkflowLog
        from app.main import receipt_detail
        result=disposition(self.receipt.id,DispositionIn(disposition='ACCEPTED_WITH_DEVIATION',reason_text='Approved engineering deviation',applicable_grade='  Grade X / Grade Y  '),self.db)
        self.assertEqual(result['inspection_status'],'CONDITIONALLY_ACCEPTED');self.assertEqual(result['release_state'],'RELEASED')
        self.db.expire_all()
        decision=self.db.query(Disposition).one()
        self.assertEqual(decision.applicable_grade,'Grade X / Grade Y');self.assertEqual(decision.reason_text,'Approved engineering deviation')
        changes=json.loads(self.db.query(ReceiptWorkflowLog).one().changes_json)
        self.assertIn({'field':'Applicable only for grade','before':None,'after':'Grade X / Grade Y'},changes)
        detail=receipt_detail(self.receipt.id,self.db)
        self.assertEqual(detail['quality_disposition']['applicable_grade'],'Grade X / Grade Y')
        self.assertEqual(detail['quality_disposition']['reason_text'],'Approved engineering deviation')
    def test_blank_grade_keeps_acceptance_with_deviation(self):
        from app.models import Disposition
        result=disposition(self.receipt.id,DispositionIn(disposition='ACCEPTED_WITH_DEVIATION',reason_text='Existing remarks',applicable_grade='   '),self.db)
        self.assertEqual(result['inspection_status'],'ACCEPTED_WITH_DEVIATION')
        self.assertIsNone(self.db.query(Disposition).one().applicable_grade)
    def test_grade_cannot_bypass_out_of_spec_or_reason_validation(self):
        self.result.evaluation_status='PASS';self.db.commit()
        with self.assertRaises(HTTPException) as error:
            disposition(self.receipt.id,DispositionIn(disposition='ACCEPTED_WITH_DEVIATION',reason_text='Reviewed',applicable_grade='Grade X'),self.db)
        self.assertEqual(error.exception.status_code,409)
        self.result.evaluation_status='FAIL';self.db.commit()
        with self.assertRaises(HTTPException) as error:
            disposition(self.receipt.id,DispositionIn(disposition='ACCEPTED_WITH_DEVIATION',reason_text='   ',applicable_grade='Grade X'),self.db)
        self.assertEqual(error.exception.status_code,400)
        self.assertEqual(self.receipt.inspection_status,'UNDER_REVIEW');self.assertEqual(self.receipt.release_state,'BLOCKED')
    def test_explicit_conditional_requires_grade_and_grade_cannot_attach_to_normal_acceptance(self):
        for decision,grade in [('CONDITIONALLY_ACCEPTED',None),('ACCEPTED','Grade X'),('REJECTED','Grade X')]:
            with self.assertRaises(HTTPException):disposition(self.receipt.id,DispositionIn(disposition=decision,reason_text='Reviewed',applicable_grade=grade),self.db)
        self.assertEqual(self.receipt.inspection_status,'UNDER_REVIEW')
    def test_optional_approved_result_does_not_substitute_for_missing_mandatory_result(self):
        self.result.result_status='DRAFT'
        attr=QualityAttribute(attribute_code='OPTIONAL',attribute_name='Optional',data_type='NUMERIC',uom='%')
        self.db.add(attr);self.db.flush()
        spec=SpecificationAttribute(specification_id=self.receipt.specification_id,attribute_id=attr.id,mandatory=False)
        self.db.add(spec);self.db.flush()
        self.db.add(TestResult(sample_id=self.sample.id,specification_attribute_id=spec.id,numeric_result=1,evaluation_status='FAIL',result_status='APPROVED'));self.db.commit()
        with self.assertRaises(HTTPException) as error:
            disposition(self.receipt.id,DispositionIn(disposition='ACCEPTED_WITH_DEVIATION',reason_text='Reviewed',applicable_grade='Grade X'),self.db)
        self.assertEqual(error.exception.status_code,409)
        self.assertEqual(self.receipt.release_state,'BLOCKED')

class DispositionSchemaTests(unittest.TestCase):
    def test_nullable_grade_column_added_idempotently_without_changing_history(self):
        from sqlalchemy import text,inspect
        from app.disposition_schema import ensure_disposition_schema
        engine=create_engine('sqlite:///:memory:')
        with engine.begin() as connection:
            connection.execute(text('CREATE TABLE quality_dispositions (id TEXT PRIMARY KEY, reason_text TEXT)'))
            connection.execute(text("INSERT INTO quality_dispositions VALUES ('old','Historical decision')"))
        ensure_disposition_schema(engine);ensure_disposition_schema(engine)
        self.assertIn('applicable_grade',{column['name'] for column in inspect(engine).get_columns('quality_dispositions')})
        with engine.connect() as connection:
            self.assertEqual(tuple(connection.execute(text('SELECT reason_text,applicable_grade FROM quality_dispositions')).one()),('Historical decision',None))
        engine.dispose()


if __name__ == "__main__":
    unittest.main()

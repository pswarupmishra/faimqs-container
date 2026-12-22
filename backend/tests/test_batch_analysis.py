import unittest
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.main import batch_analysis, supplier_performance_attribute_trend, supplier_performance_report
from app.models import (
    Material, QualityAttribute, Receipt, Sample, Specification,
    SpecificationAttribute, Supplier, TestResult,
)


class BatchAnalysisTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()
        material = Material(material_code="MAT", material_name="Material", material_description="Material")
        supplier = Supplier(supplier_code="SUP", supplier_name="Supplier")
        attribute = QualityAttribute(attribute_code="SI", attribute_name="Silicon", data_type="NUMERIC", uom="%")
        self.db.add_all([material, supplier, attribute]); self.db.flush()
        specification = Specification(material_id=material.id, version="V1", status="APPROVED", created_at=datetime(2026, 1, 1))
        self.db.add(specification); self.db.flush()
        spec_attribute = SpecificationAttribute(specification_id=specification.id, attribute_id=attribute.id, lsl=Decimal("5"), aim_value=Decimal("15"), usl=Decimal("25"))
        self.db.add(spec_attribute); self.db.flush()
        for index, value in enumerate((Decimal("10"), Decimal("20")), start=1):
            at = datetime(2026, 1, index)
            receipt = Receipt(receipt_no=f"R{index}", material_id=material.id, supplier_id=supplier.id, specification_id=specification.id, supplier_batch_no="LOT-1", internal_batch_no=f"I{index}", po_no="PO", quantity=Decimal("1"), receipt_datetime=at)
            self.db.add(receipt); self.db.flush()
            sample = Sample(sample_no=f"S{index}", receipt_id=receipt.id)
            self.db.add(sample); self.db.flush()
            self.db.add(TestResult(sample_id=sample.id, specification_attribute_id=spec_attribute.id, numeric_result=value, entered_at=at + timedelta(hours=1)))
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def test_history_uses_full_location_and_excludes_selected_mid(self):
        from app.alerts import AlertBaselineConfig
        first, target = self.db.query(Receipt).order_by(Receipt.receipt_no).all()
        first.supplier_batch_no = 'prior'
        first.material_identity, target.material_identity = 'past', 'selected'
        for receipt in (first, target):
            sample = receipt.samples[0]
            sample.sample_datetime = receipt.receipt_datetime
            sample.sample_status = 'RESULTS_APPROVED'
            sample.results[0].result_status = 'APPROVED'
        first.samples[0].is_final = True
        self.db.add(AlertBaselineConfig(id='global', sample_selection='FIRST'))
        self.db.commit()

        def chart(mode='final'):
            return batch_analysis(selected_reference='LOT-1', search='LOT-1', receipt_limit=1,
                                  baseline=mode, db=self.db)['series'][0]

        row = chart()
        self.assertEqual([10], [p['value'] for p in row['points']])
        self.assertEqual(row['selected']['value'],20)
        self.assertEqual(row['stats']['mean'],10)
        self.assertIsNone(row['stats']['ucl'])
        self.assertIsNone(row['stats']['cpk'])
        first.samples[0].is_final = False
        target.samples[0].results[0].result_status = 'DRAFT'
        self.db.commit()
        self.assertEqual(chart()['points'],[])
        self.assertIsNone(chart()['selected'])
        self.assertEqual(chart('saved')['stats']['count'],1)
        first.store_id = 'other'
        self.db.commit()
        self.assertEqual(chart('saved')['stats']['count'],0)
        first.store_id = target.store_id
        target.resample_sequence = 1
        self.db.flush()
        first.material_identity = target.material_identity
        self.db.commit()
        self.assertEqual(chart('saved')['stats']['count'],0)

    def test_control_limit_threshold_and_selected_specification(self):
        from app.batch_history import statistics
        limits = dict(lsl=0,usl=24)
        points = [dict(value=i) for i in range(25)]
        self.assertIsNone(statistics(points[:-1],limits,25)['lcl'])
        stats = statistics(points,limits,25)
        self.assertAlmostEqual(stats['ucl'],12+3*52**0.5)
        self.assertAlmostEqual(stats['cpk'],12/(3*52**0.5))
        self.assertIsNone(statistics(points[:1]*25,limits,25)['cpk'])

    def test_mid_search_and_consolidation(self):
        for sequence,receipt in enumerate(self.db.query(Receipt).order_by(Receipt.receipt_no)):
            receipt.material_identity='MID-ABC123'
            receipt.resample_sequence=sequence
        self.db.commit()
        data=batch_analysis(reference_fields='material_identity',search='mid-abc',db=self.db)
        self.assertEqual([(b['reference_id'],b['receipt_count']) for b in data['batches']],[('MID-ABC123',2)])
        self.assertEqual(batch_analysis(search='MID-other',db=self.db)['total_receipts'],0)
        combined=batch_analysis(reference_fields='material_identity,internal_batch_no',db=self.db)
        self.assertEqual(len(combined['batches']),2)

    def test_location_scope_filters_before_limit_grouping_and_series(self):
        rows=self.db.query(Receipt).order_by(Receipt.receipt_no).all()
        rows[0].store_id='location-a';rows[1].store_id='location-b';self.db.commit()
        scoped=batch_analysis(store_ids='location-a',db=self.db)
        self.assertEqual(scoped['total_receipts'],1)
        self.assertEqual(scoped['batches'][0]['receipt_count'],1)
        self.assertEqual(batch_analysis(store_ids='',db=self.db)['total_receipts'],0)
        self.assertEqual(batch_analysis(db=self.db)['total_receipts'],2)

    def analyze(self, policy):
        return batch_analysis(
            reference_fields="supplier_batch_no", consolidation=policy, db=self.db,
        )

    def test_supplier_material_list_deduplicates_receipts(self):
        from app.alerts import supplier_materials
        result=supplier_materials(self.db)
        supplier=self.db.query(Supplier).one()
        self.assertEqual(1,len(result[supplier.id]))
        self.assertEqual('MAT',result[supplier.id][0]['material_code'])

    def test_material_supplier_list_deduplicates_receipts(self):
        from app.alerts import material_suppliers
        result=material_suppliers(self.db)
        material=self.db.query(Material).one()
        self.assertEqual(1,len(result[material.id]))
        self.assertEqual('SUP',result[material.id][0]['supplier_code'])

    def test_alert_sample_logs_are_scoped_to_selected_sample(self):
        from app.alerts import sample_logs
        sample=self.db.query(Sample).filter_by(sample_no='S1').one()
        result=sample_logs(sample.id,self.db)
        self.assertEqual('S1',result['sample_no'])
        self.assertTrue(result['logs'])
        self.assertTrue(all(row['sample_no'] in (None,'S1') for row in result['logs']))

    def test_summary_can_skip_large_series_payload(self):
        data = batch_analysis(
            reference_fields="supplier_batch_no", consolidation="ALL",
            include_series=False, db=self.db,
        )
        self.assertEqual(1, len(data["batches"]))
        self.assertEqual([], data["series"])

    def test_selected_reference_only_returns_its_series(self):
        data = batch_analysis(
            reference_fields="supplier_batch_no", consolidation="ALL",
            selected_reference="LOT-1", db=self.db,
        )
        self.assertEqual(["LOT-1"], [batch["reference_id"] for batch in data["batches"]])
        self.assertEqual(2, len(data["series"][0]["points"]))

    def test_all_keeps_every_observation(self):
        data = self.analyze("ALL")
        self.assertEqual(1, len(data["batches"]))
        self.assertEqual(2, data["batches"][0]["receipt_count"])
        self.assertEqual([10.0, 20.0], [point["value"] for point in data["series"][0]["points"]])
        point = data["series"][0]["points"][0]
        self.assertEqual("SUP", point["supplier_code"])
        self.assertEqual("LOT-1", point["supplier_batch_no"])
        self.assertEqual("I1", point["internal_batch_no"])
        self.assertEqual("PO", point["po_no"])
        self.assertEqual("V1", point["specification_version"])

    def test_latest_keeps_newest_observation(self):
        data = self.analyze("LATEST")
        self.assertEqual(20.0, data["series"][0]["points"][0]["value"])
        self.assertEqual(2, data["series"][0]["points"][0]["source_count"])

    def test_mean_consolidates_matching_reference(self):
        data = self.analyze("MEAN")
        self.assertEqual(15.0, data["series"][0]["points"][0]["value"])
        self.assertEqual(2, data["series"][0]["points"][0]["source_count"])

    def test_supplier_performance_groups_outcomes_and_failed_attributes(self):
        receipts = self.db.query(Receipt).order_by(Receipt.receipt_no).all()
        receipts[0].inspection_status = "ACCEPTED_WITH_DEVIATION"
        receipts[1].inspection_status = "REJECTED"
        for result in self.db.query(TestResult).all():
            result.evaluation_status = "FAIL"
        self.db.commit()
        data = supplier_performance_report(db=self.db)
        self.assertEqual(2, data["summary"]["total"])
        self.assertEqual(1, data["summary"]["ACCEPTED_WITH_DEVIATION"])
        self.assertEqual(1, data["summary"]["REJECTED"])
        self.assertEqual(2, data["by_supplier"][0]["total"])
        self.assertEqual({"ACCEPTED_WITH_DEVIATION", "REJECTED"}, {row["quality_state"] for row in data["attribute_contributors"]})
        attribute_id = self.db.query(QualityAttribute.id).scalar()
        trend = supplier_performance_attribute_trend(attribute_id=attribute_id, db=self.db)
        self.assertEqual([10.0, 20.0], [point["value"] for point in trend["points"]])
        self.assertEqual("SUP", trend["points"][0]["supplier_code"])
        self.assertEqual(15.0, trend["stats"]["mean"])


if __name__ == "__main__":
    unittest.main()

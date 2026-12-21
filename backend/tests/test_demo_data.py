import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.demo_data import DemoMasterConflict, clear_all_data, load_demo_data, load_demo_master_data
from app.models import Plant, SmsLocation, StoreLocation, AttributeGroup, QualityAttribute, Specification, SpecificationAttribute, MasterResetArchive, DemoDataLoad, AppUser, Material, Receipt, Sample, Supplier, TestResult, UserGroup, Disposition, ReceiptWorkflowLog
from datetime import datetime
from collections import defaultdict
from sqlalchemy import func


class DemoDataTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()

    def tearDown(self):
        self.db.close()

    def test_master_only_load_creates_grade_specific_chemistry_and_locations(self):
        summary = load_demo_master_data(self.db)
        self.assertEqual(summary, dict(plants=2, sms_locations=3, stores=3, materials=8,
                                       suppliers=12, quality_attributes=10, specifications=8,
                                       specification_attributes=40))
        self.assertEqual(0, self.db.query(Receipt).count())
        self.assertEqual(0, self.db.query(DemoDataLoad).count())
        self.assertEqual(3, self.db.query(StoreLocation).join(SmsLocation).join(Plant).count())
        expected = {
            "Ferro Silicon": ("SI", 70, 72.5, 75),
            "High Carbon Ferro Manganese": ("MN", 70, 75, 80),
            "Silico Manganese": ("SI", 14, 16.5, 19),
            "High Carbon Ferro Chrome": ("CR", 60, 65, 70),
            "Low Carbon Ferro Chrome": ("C", 0, 0.05, 0.10),
            "Ferro Vanadium": ("V", 75, 78, 82),
            "Ferro Molybdenum": ("MO", 60, 65, 70),
            "Ferro Titanium": ("TI", 65, 70, 75),
        }
        for spec in self.db.query(Specification).all():
            self.assertEqual("FERRO_ALLOY", spec.material.material_category)
            self.assertEqual("APPROVED", spec.status)
            self.assertEqual(5, len(spec.attributes))
            code, lsl, aim, usl = expected[spec.material.material_name]
            primary = next(a for a in spec.attributes if a.attribute.attribute_code == code)
            self.assertEqual((lsl, aim, usl), tuple(map(float, (primary.lsl, primary.aim_value, primary.usl))))
            for attr in spec.attributes:
                self.assertEqual("%", attr.attribute.uom)
                self.assertTrue(attr.mandatory)
                self.assertLessEqual(attr.lsl, attr.aim_value)
                self.assertLessEqual(attr.aim_value, attr.usl)

    def test_master_only_load_is_idempotent_and_preserves_history(self):
        load_demo_data(self.db, sample_count=25)
        models = (Plant, SmsLocation, StoreLocation, Material, Supplier, QualityAttribute,
                  Specification, SpecificationAttribute, Receipt, Sample, TestResult, ReceiptWorkflowLog, DemoDataLoad)
        before = {model: {row.id for row in self.db.query(model).all()} for model in models}
        first = load_demo_master_data(self.db)
        self.assertEqual(first, load_demo_master_data(self.db))
        self.assertEqual(before, {model: {row.id for row in self.db.query(model).all()} for model in models})

    def test_master_only_load_restores_identical_archived_catalogue(self):
        from app.main import reset_masters
        load_demo_data(self.db, sample_count=5)
        original = {r.id for r in self.db.query(Receipt).all()}
        reset_masters(self.db)
        self.assertGreater(self.db.query(MasterResetArchive).count(), 0)
        load_demo_master_data(self.db)
        self.assertEqual(0, self.db.query(MasterResetArchive).count())
        self.assertEqual(original, {r.id for r in self.db.query(Receipt).all()})

    def test_master_only_conflict_rolls_back_all_new_masters(self):
        self.db.add(Material(material_code="FA000127", material_name="Different grade",
                             material_description="Existing production master"))
        self.db.commit()
        with self.assertRaises(DemoMasterConflict):
            load_demo_master_data(self.db)
        self.assertEqual(0, self.db.query(Plant).count())
        self.assertEqual(1, self.db.query(Material).count())
        self.assertEqual("Different grade", self.db.query(Material).one().material_name)

    def test_master_only_does_not_replace_changed_specification(self):
        load_demo_master_data(self.db)
        attr = self.db.query(SpecificationAttribute).first()
        attr.usl += 1
        self.db.commit()
        changed_limit = attr.usl
        with self.assertRaises(DemoMasterConflict):
            load_demo_master_data(self.db)
        self.assertEqual(changed_limit, self.db.get(SpecificationAttribute, attr.id).usl)
        self.assertEqual(8, self.db.query(Specification).count())

    def test_demo_generator_creates_complete_quality_transactions(self):
        summary = load_demo_data(self.db, sample_count=25)
        self.assertEqual(8, summary["materials"])
        self.assertEqual(12, summary["suppliers"])
        self.assertEqual(25, self.db.query(Receipt).filter(Receipt.resample_sequence==0).count())
        self.assertEqual(summary['receipts'],self.db.query(Receipt).count())
        self.assertEqual(summary['samples'],self.db.query(Sample).count())
        self.assertEqual(summary['test_results'],self.db.query(TestResult).count())
        self.assertGreater(summary['final_samples'],0)
        self.assertGreater(summary['resampled_mrs'],0)
        self.assertGreater(summary['repeat_resampled_mrs'],0)
        self.assertGreater(summary['disposition_transitions'],0)

    def test_complete_demo_endpoint_loads_master_hierarchy_and_chemistry(self):
        from app.main import load_demo_complete
        from decimal import Decimal

        # A newly deployed database needs no manual master-data preparation.
        group = UserGroup(group_name="Administrators", page_permissions_json='["config"]', is_system=True)
        self.db.add(group)
        self.db.commit()
        summary = load_demo_complete(self.db)
        self.assertEqual(1000, summary["original_mrs"])
        self.assertEqual(1000, self.db.query(Receipt).filter_by(resample_sequence=0).count())
        self.assertEqual(1, self.db.query(UserGroup).count())
        for key, model, expected in [
            ("plants", Plant, 2), ("sms_locations", SmsLocation, 3),
            ("stores", StoreLocation, 3), ("materials", Material, 8),
            ("suppliers", Supplier, 12), ("attribute_groups", AttributeGroup, 1),
            ("quality_attributes", QualityAttribute, 10), ("specifications", Specification, 8),
            ("specification_attributes", SpecificationAttribute, 40),
        ]:
            self.assertEqual(expected, summary[key], key)
            self.assertEqual(expected, self.db.query(model).count(), key)

        # Each grade must use the appropriate elements and distinct, valid limits.
        expected_elements = {
            "FA000123": ("SI", {"SI", "C", "P", "S", "AL"}, "70", "75"),
            "FA000124": ("MN", {"MN", "C", "SI", "P", "S"}, "70", "80"),
            "FA000125": ("MN", {"MN", "SI", "C", "P", "S"}, "60", "70"),
            "FA000126": ("CR", {"CR", "C", "SI", "P", "S"}, "60", "70"),
            "FA000127": ("CR", {"CR", "C", "SI", "P", "S"}, "60", "70"),
            "FA000128": ("V", {"V", "C", "SI", "AL", "P"}, "75", "82"),
            "FA000129": ("MO", {"MO", "C", "SI", "P", "S"}, "60", "70"),
            "FA000130": ("TI", {"TI", "AL", "SI", "C", "P"}, "65", "75"),
        }
        for material in self.db.query(Material):
            self.assertEqual("FERRO_ALLOY", material.material_category)
            spec = self.db.query(Specification).filter_by(material_id=material.id).one()
            self.assertEqual("APPROVED", spec.status)
            limits = {a.attribute.attribute_code: a for a in spec.attributes}
            major, elements, lsl, usl = expected_elements[material.material_code]
            self.assertEqual(elements, set(limits))
            self.assertEqual(Decimal(lsl), limits[major].lsl)
            self.assertEqual(Decimal(usl), limits[major].usl)
            for attr in limits.values():
                self.assertEqual("%", attr.attribute.uom)
                self.assertTrue(attr.mandatory)
                self.assertTrue(0 <= attr.lsl <= attr.aim_value <= attr.usl <= 100)

        # Receipts, locations, and results always point to the masters seeded above.
        receipts = self.db.query(Receipt).join(Plant, Receipt.plant_id == Plant.id).join(
            SmsLocation, Receipt.sms_id == SmsLocation.id).join(
            StoreLocation, Receipt.store_id == StoreLocation.id).join(
            Specification, Receipt.specification_id == Specification.id).join(
            Supplier, Receipt.supplier_id == Supplier.id).filter(
            SmsLocation.plant_id == Receipt.plant_id,
            StoreLocation.sms_id == Receipt.sms_id,
            Specification.material_id == Receipt.material_id)
        self.assertEqual(summary["receipts"], receipts.count())
        results = self.db.query(TestResult).join(Sample, TestResult.sample_id == Sample.id).join(
            Receipt, Sample.receipt_id == Receipt.id).join(
            SpecificationAttribute, TestResult.specification_attribute_id == SpecificationAttribute.id).filter(
            SpecificationAttribute.specification_id == Receipt.specification_id)
        self.assertEqual(summary["test_results"], results.count())
        self.assertGreater(summary["final_samples"], 0)
        self.assertGreater(summary["resampled_mrs"], 0)

    def test_demo_has_coherent_final_flags_multiround_links_and_varied_completed_tat(self):
        now=datetime(2026,12,19,12)
        summary=load_demo_data(self.db,sample_count=160,anchor=now)
        receipts=self.db.query(Receipt).all();chains=defaultdict(list)
        samples={s.receipt_id:s for s in self.db.query(Sample).all()}
        decisions={d.receipt_id:d for d in self.db.query(Disposition).all()}
        for r in receipts:chains[r.material_identity].append(r)
        hours=[];changed=0;final_outcomes=set();latest_states=set()
        for chain in chains.values():
            chain.sort(key=lambda r:r.resample_sequence)
            self.assertEqual(list(range(len(chain))),[r.resample_sequence for r in chain])
            self.assertEqual(len({r.quantity for r in chain}),1)
            latest_states.add(chain[-1].inspection_status)
            for i,r in enumerate(chain):
                self.assertLessEqual(r.receipt_datetime,now)
                if i:
                    self.assertEqual(r.resample_of_id,chain[i-1].id)
                    self.assertGreater(r.receipt_datetime,decisions[chain[i-1].id].decided_at)
                    self.assertFalse(samples[chain[i-1].id].is_final)
                    if r.id in samples:self.assertEqual(samples[r.id].parent_sample_id,samples[chain[i-1].id].id)
                    changed+=r.inspection_status!=chain[i-1].inspection_status
                s=samples.get(r.id)
                if s and s.is_final:
                    self.assertEqual(i,len(chain)-1);self.assertEqual(s.sample_status,'RESULTS_APPROVED')
                    self.assertIsNotNone(s.finalized_by);self.assertLessEqual(s.finalized_at,now)
                    self.assertGreaterEqual(s.finalized_at,decisions[r.id].decided_at)
                    final_outcomes.add(r.inspection_status)
            if all(r.id in decisions and decisions[r.id].disposition!='ON_HOLD' for r in chain):hours.append((decisions[chain[-1].id].decided_at-chain[0].receipt_datetime).total_seconds()/3600)
        self.assertGreater(len(set(round(h,1) for h in hours)),20)
        self.assertGreater(changed,20)
        self.assertEqual(final_outcomes,{'ACCEPTED','ACCEPTED_WITH_DEVIATION','CONDITIONALLY_ACCEPTED','REJECTED'})
        self.assertTrue({'DRAFT','PENDING_SAMPLING','SAMPLING_IN_PROGRESS','LAB_IN_PROGRESS','UNDER_REVIEW','ON_HOLD'}<=latest_states)
        self.assertEqual(3,len({r.store_id for r in receipts}))
        for r in receipts:
            logs=self.db.query(ReceiptWorkflowLog).filter_by(receipt_id=r.id).order_by(ReceiptWorkflowLog.changed_at).all()
            self.assertTrue(logs);self.assertTrue(all(e.username and e.display_name for e in logs))
            self.assertTrue(all(r.receipt_datetime<=e.changed_at<=now for e in logs))
        self.assertEqual(summary['final_samples'],self.db.query(Sample).filter(Sample.is_final==True).count())

    def test_failure_rolls_back_demo_replacement(self):
        from unittest.mock import patch
        load_demo_data(self.db,sample_count=5)
        ids={r.id for r in self.db.query(Receipt).all()}
        with patch('app.demo_data._populate_demo_data',side_effect=RuntimeError('simulated failure')):
            with self.assertRaises(RuntimeError):load_demo_data(self.db,sample_count=10)
        self.assertEqual(ids,{r.id for r in self.db.query(Receipt).all()})

    def test_reloading_demo_replaces_previous_demo_without_duplicate_records(self):
        first=load_demo_data(self.db,sample_count=25)
        old_receipts={r.id for r in self.db.query(Receipt).all()}
        old_samples={s.id for s in self.db.query(Sample).all()}
        old_events={e.id for e in self.db.query(ReceiptWorkflowLog).all()}
        second=load_demo_data(self.db,sample_count=40)
        self.assertEqual(self.db.query(Receipt).filter(Receipt.resample_sequence==0).count(),40)
        self.assertEqual(self.db.query(Receipt).count(),second['receipts'])
        self.assertEqual(self.db.query(Sample).count(),second['samples'])
        self.assertEqual(self.db.query(TestResult).count(),second['test_results'])
        self.assertEqual(self.db.query(ReceiptWorkflowLog).count(),second['workflow_events'])
        self.assertFalse(old_receipts & {r.id for r in self.db.query(Receipt).all()})
        self.assertFalse(old_samples & {r.id for r in self.db.query(Sample).all()})
        self.assertFalse(old_events & {r.id for r in self.db.query(ReceiptWorkflowLog).all()})

    def test_demo_load_status_persists_only_successful_loads(self):
        from unittest.mock import patch
        from app.main import demo_status
        self.assertIsNone(demo_status(self.db)['last_loaded_at'])
        load_demo_data(self.db, sample_count=5)
        status = demo_status(self.db)
        self.assertTrue(status['last_loaded_at'].endswith('Z'))
        self.assertEqual(status['loaded_database']['database'], ':memory:')
        self.assertNotIn('password', str(status))
        with patch('app.demo_data._populate_demo_data', side_effect=RuntimeError('failed')):
            with self.assertRaises(RuntimeError): load_demo_data(self.db, sample_count=5)
        self.assertEqual(status, demo_status(self.db))
        load_demo_data(self.db, sample_count=5)
        self.assertEqual(self.db.query(DemoDataLoad).count(), 1)
        clear_all_data(self.db)
        self.assertIsNone(demo_status(self.db)['last_loaded_at'])

    def test_full_reset_removes_master_and_transaction_data(self):
        group = UserGroup(group_name="Administrators", page_permissions_json='["users"]', is_system=True)
        self.db.add(group); self.db.flush()
        self.db.add(AppUser(username="admin", display_name="Administrator", password_hash="test", group_id=group.id, is_master=True))
        self.db.commit()
        load_demo_data(self.db, sample_count=5)
        clear_all_data(self.db)
        self.assertEqual(0, self.db.query(Material).count())
        self.assertEqual(0, self.db.query(Supplier).count())
        self.assertEqual(0, self.db.query(Receipt).count())
        self.assertEqual(0, self.db.query(Sample).count())
        self.assertEqual(0, self.db.query(TestResult).count())
        self.assertEqual(1, self.db.query(UserGroup).count())
        self.assertEqual(1, self.db.query(AppUser).count())


if __name__ == "__main__":
    unittest.main()


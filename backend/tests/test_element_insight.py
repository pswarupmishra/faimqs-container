import unittest
from fastapi import HTTPException
import test_receipt_resampling as fixture_module
from app.element_insight import element_insight
from app.models import Supplier,Specification,SpecificationAttribute,SpecificationVersionLog
from datetime import datetime

class ElementInsightTests(unittest.TestCase):
    setUp=fixture_module.ReceiptResamplingTests.setUp
    tearDown=fixture_module.ReceiptResamplingTests.tearDown
    create=fixture_module.ReceiptResamplingTests.create
    sample=fixture_module.ReceiptResamplingTests.sample
    def test_scope_spec_versions_and_locked_limits(self):
        first=self.create();sample=self.sample(first,7)
        supplier=Supplier(supplier_code='ALT',supplier_name='Other supplier');self.db.add(supplier);self.db.commit()
        second=self.create(supplier_id=supplier.id);self.sample(second,8)
        spec=Specification(material_id=self.m,version='V2',status='DRAFT');self.db.add(spec);self.db.flush()
        self.db.add(SpecificationAttribute(specification_id=spec.id,attribute_id=self.db.get(SpecificationAttribute,self.sa).attribute_id,lsl=1,usl=2))
        self.db.add(SpecificationVersionLog(material_id=self.m,new_specification_id=spec.id,new_version='V2',change_summary='Revised limits',changed_by='qa',changed_at=datetime.utcnow()));self.db.commit()
        historical=element_insight(first.id,self.sa,'historical',365,500,self.db)
        self.assertEqual(historical['total'],1)
        self.assertEqual(historical['points'][0]['sample_id'],sample.id)
        self.assertEqual(historical['points'][0]['lsl'],6)
        self.assertEqual(historical['points'][0]['usl'],8)
        self.assertEqual(len(historical['versions']),2)
        self.assertEqual(next(v for v in historical['versions'] if v['version']=='V2')['revised_by'],'qa')
        self.assertEqual(element_insight(first.id,self.sa,'all',365,500,self.db)['total'],2)
        limited=element_insight(first.id,self.sa,'all',365,1,self.db)
        self.assertEqual(limited['total'],2);self.assertEqual(len(limited['points']),1)
        with self.assertRaises(HTTPException):element_insight(first.id,'missing','all',365,500,self.db)
        with self.assertRaises(HTTPException):element_insight(first.id,self.sa,'invalid',365,500,self.db)

    def test_sample_population_filters_run_before_limit_and_count(self):
        from app.models import Sample,TestResult,Disposition
        first=self.create();a=self.sample(first,7)
        second=self.create(vehicle_no='SECOND');b=self.sample(second,8)
        third=self.create(vehicle_no='THIRD');c=self.sample(third,7)
        a.is_final=True;b.sample_type='RETEST'
        c.sample_status='TESTING'
        self.db.query(TestResult).filter_by(sample_id=c.id).one().result_status='DRAFT'
        self.db.commit()
        def report(population='all',selection='all',limit=500):
            return element_insight(first.id,self.sa,'historical',365,limit,self.db,population,selection)
        self.assertEqual(report()['total'],3)
        self.assertEqual(report('completed')['total'],2)
        self.assertEqual(report('final')['total'],1)
        self.assertEqual(report('all','final')['points'][0]['sample_id'],a.id)
        initial=report('all','initial')
        self.assertEqual(initial['total'],2)
        self.assertNotIn(b.id,[p['sample_id'] for p in initial['points']])
        self.assertEqual(report('completed',limit=1)['total'],2)
        self.assertEqual(len(report('completed',limit=1)['points']),1)
        self.db.add(Disposition(receipt_id=first.id,disposition='ON_HOLD',decided_at=datetime.utcnow()));self.db.commit()
        self.assertEqual(report('final')['total'],0)
        with self.assertRaises(HTTPException):report('invalid')
        with self.assertRaises(HTTPException):report('all','invalid')

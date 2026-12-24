"""Date bases, historical cutoff, final-only outcomes and export contracts."""
import unittest
from datetime import datetime,date,timedelta
from io import BytesIO
from zipfile import ZipFile
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.database import Base
from app.models import Material,Supplier,Receipt,Sample,Disposition,Specification,SpecificationAttribute,QualityAttribute,TestResult
from app.lab_performance import report_data
from app.lab_performance_export import pdf,pptx,xlsx
from app.page_access import permits
from openpyxl import load_workbook
from pptx import Presentation

D=date(2025,12,24)
def t(day,h=0):return datetime(2025,12,day,h)
class LabPerformanceTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine('sqlite://');Base.metadata.create_all(self.engine);self.db=Session(self.engine)
        self.db.add_all([Material(id='m',material_code='FA',material_name='Ferro Silicon',material_description='test',material_category='FERRO_ALLOY'),Supplier(id='sup',supplier_code='S',supplier_name='Supplier A'),
            Specification(id='spec',material_id='m',version='V1'),QualityAttribute(id='si',attribute_code='Si',attribute_name='Silicon'),QualityAttribute(id='c',attribute_code='C',attribute_name='Carbon'),
            SpecificationAttribute(id='a1',specification_id='spec',attribute_id='si'),SpecificationAttribute(id='a2',specification_id='spec',attribute_id='c')])
        self.db.commit()
    def tearDown(self):self.db.close();self.engine.dispose()
    def batch(self,mid,received,marked=None,disposition=None,decided=None,store='A',sequence=0,final=False,sample=True,fail=False):
        rid=mid+'-'+str(sequence);sid='s'+rid
        self.db.add(Receipt(id=rid,material_identity=mid,receipt_no=rid,resample_sequence=sequence,store_id=store,material_id='m',supplier_id='sup',specification_id='spec',
            supplier_batch_no=rid,internal_batch_no=rid,po_no='PO',quantity=1,receipt_datetime=received,inspection_status=disposition or 'DRAFT'))
        if sample:
            self.db.add(Sample(id=sid,sample_no=sid,receipt_id=rid,sample_type='INITIAL' if sequence==0 else 'RETEST',sample_status='RESULTS_APPROVED',is_final=final,finalized_at=marked,sample_datetime=received))
            for att in ['a1','a2']:self.db.add(TestResult(sample_id=sid,specification_attribute_id=att,result_status='APPROVED',evaluation_status='FAIL' if fail else 'PASS'))
        if disposition:self.db.add(Disposition(receipt_id=rid,disposition=disposition,decided_at=decided))
        self.db.commit()
    def fixture(self):
        # Dec 23 19:00 UTC is Dec 24 00:30 IST. One MID with 10h TAT.
        self.batch('ONE',t(23,8),t(23,19),'ACCEPTED',t(23,18),final=True)
        # Three samples / sequences; 30h full-cycle TAT, final on Dec 24 IST.
        self.batch('THREE',t(23,4),None,'REJECTED',t(23,8))
        self.batch('THREE',t(23,9),None,'REJECTED',t(23,15),sequence=1)
        self.batch('THREE',t(23,16),t(24,12),'ACCEPTED_WITH_DEVIATION',t(24,10),sequence=2,final=True,fail=True)
        # marked final today, disposition after the historical cutoff.
        self.batch('PENDING',t(24,1),t(24,8),'CONDITIONALLY_ACCEPTED',t(25,1),final=True)
        # WIP buckets: prior receipts, not finalized by end of report date.
        self.batch('OPEN3',t(21),sample=False)
        self.batch('OPEN4',t(20),t(26),'ACCEPTED',t(26),final=True)
        self.batch('OPEN8',t(16),sample=False)
        self.batch('TODAYOPEN',t(24,2),sample=False)
        # final marker with unknown time cannot be assigned to a historical cohort.
        self.batch('UNKNOWN',t(12),None,'ACCEPTED',t(13),final=True)
        self.batch('OTHER',t(23),t(24,1),'REJECTED',t(24,2),store='B',final=True,fail=True)
    def test_date_cutoff_and_final_only(self):
        self.fixture()
        r=report_data(self.db,D,'fy','A');s=r['periods']['today']
        self.assertEqual(s['mid_count'],2) # PENDING and TODAYOPEN
        self.assertEqual(s['total'],3)
        self.assertEqual((s['accepted'],s['deviation'],s['conditional'],s['pending']),(1,1,0,1))
        self.assertEqual(s['tat']['mids'],2);self.assertEqual(s['tat']['samples'],4)
        self.assertEqual(s['tat']['avg_hours'],20)
        self.assertEqual(r['wip']['buckets'],{'0-3':1,'>3-7':1,'>7':1})
        self.assertEqual(r['wip']['unknown_final_evidence'],1)
        dev=r['deviations']['today'][0]
        self.assertEqual(dev['any_failed'],1);self.assertEqual(dev['total'],3)
        self.assertEqual(sum(e['failed'] for e in dev['elements']),2)
        self.assertAlmostEqual(dev['any_percentage'],100/3)
        self.assertEqual(r['tat_matrix']['today']['total']['avg_hours'],20)
    def test_authorized_scope_intersection_and_empty(self):
        self.fixture();self.db.info['stores']=('A',)
        self.assertEqual(report_data(self.db,D,'fy','A,B')['periods']['today']['total'],3)
        self.assertEqual(report_data(self.db,D,'fy','B')['periods']['today']['total'],0)
        self.assertEqual(report_data(self.db,D,'fy','')['wip']['total'],0)
    def test_report_access(self):
        self.assertTrue(permits({'report:lab-performance'},'/api/v1/reports/lab-performance','GET',{'report'}))
        self.assertTrue(permits({'report:lab-performance'},'/api/v1/reports/lab-performance/export','GET',{'report'}))
        self.assertFalse(permits({'report:daily'},'/api/v1/reports/lab-performance/export','GET',{'report'}))
    def test_exports(self):
        self.fixture();r=report_data(self.db,D,'fy','A');r['locations']=['Demo store A']
        self.assertTrue(pdf(r,'today').startswith(b'%PDF'))
        book=load_workbook(BytesIO(xlsx(r,'today')))
        self.assertIn('TAT Matrix',book.sheetnames)
        self.assertEqual(book['Summary']['D3'].value,3)
        self.assertEqual(book['TAT Numeric']['C2'].value,20)
        self.assertEqual(book['Element Deviations']['H2'].number_format,'0.0%')
        slides=Presentation(BytesIO(pptx(r,'today')));self.assertGreaterEqual(len(slides.slides),7)
        self.assertTrue(any(shape.has_table for slide in slides.slides for shape in slide.shapes))

if __name__=='__main__':unittest.main()

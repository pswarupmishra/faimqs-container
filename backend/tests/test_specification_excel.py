import unittest
from io import BytesIO
from decimal import Decimal
from openpyxl import load_workbook
from fastapi import HTTPException
import test_receipt_resampling as fixture_module
from app.specification_excel import template,review,commit,parse,HEADERS
from app.models import Specification,SpecificationAttribute,SpecificationVersionLog,QualityAttribute,Receipt

class SpecificationExcelTests(unittest.TestCase):
    setUp=fixture_module.ReceiptResamplingTests.setUp
    tearDown=fixture_module.ReceiptResamplingTests.tearDown
    create=fixture_module.ReceiptResamplingTests.create
    def workbook(self,changes=None):
        content=template(self.db,self.m)
        if changes:
            wb=load_workbook(BytesIO(content));ws=wb['Specifications']
            for cell,value in changes.items():ws[cell]=value
            out=BytesIO();wb.save(out);content=out.getvalue()
        return content
    def test_template_preview_and_version_commit_preserve_locked_receipts(self):
        r=self.create();content=self.workbook({'I2':7.25,'N2':'Updated carbon aim'})
        wb=load_workbook(BytesIO(content));self.assertEqual(wb.sheetnames,['Specifications','Instructions','Materials','Attribute groups','Attributes'])
        self.assertEqual([c.value for c in wb['Specifications'][1]],HEADERS)
        self.assertEqual(len(wb['Specifications'].data_validations.dataValidation),4)
        before=self.db.query(Specification).count()
        checked,_=review(content,self.db)
        self.assertTrue(checked['valid']);self.assertEqual(checked['materials'][0]['next_version'],'V2')
        self.assertEqual(self.db.query(Specification).count(),before)
        saved=commit(content,checked['fingerprint'],self.db,'qa_admin')
        spec=self.db.get(Specification,saved['created'][0]['id'])
        self.assertEqual(spec.version,'V2');self.assertEqual(spec.status,'APPROVED')
        self.assertEqual(spec.attributes[0].aim_value,Decimal('7.25'))
        self.assertEqual(self.db.get(Receipt,r.id).specification_id,self.spec)
        self.assertEqual(self.db.get(Specification,self.spec).attributes[0].aim_value,Decimal('7'))
        self.assertEqual(self.db.get(Specification,self.spec).status,'APPROVED_HISTORY')
        self.assertEqual(self.db.query(SpecificationVersionLog).one().changed_by,'qa_admin')
        with self.assertRaises(HTTPException) as ex:commit(content,checked['fingerprint'],self.db,'qa_admin')
        self.assertEqual(ex.exception.status_code,409);self.assertEqual(self.db.query(Specification).count(),before+1)
    def test_cell_validation_and_no_partial_insert(self):
        content=self.workbook({'C2':'OTHER','H2':9,'I2':7,'J2':6,'L2':'Maybe','M2':0})
        checked,_=review(content,self.db)
        self.assertFalse(checked['valid'])
        errors=checked['rows'][0]['errors']
        for key in ['Attribute group','Minimum','Aim','Maximum','Mandatory','Display order']:self.assertIn(key,errors)
        with self.assertRaises(HTTPException) as ex:commit(content,checked['fingerprint'],self.db,'qa')
        self.assertEqual(ex.exception.status_code,422);self.assertEqual(self.db.query(Specification).count(),1)
        self.assertEqual(self.db.get(Specification,self.spec).status,'APPROVED')
        formula=self.workbook({'I2':'=1+6'})
        self.assertIn('Aim',review(formula,self.db)[0]['rows'][0]['errors'])
    def test_duplicate_rows_and_stale_master_are_rejected(self):
        content=self.workbook();wb=load_workbook(BytesIO(content));ws=wb['Specifications'];ws.append([c.value for c in ws[2]])
        out=BytesIO();wb.save(out);checked,_=review(out.getvalue(),self.db)
        self.assertEqual(len(checked['rows']),2)
        self.assertTrue(all('Attribute code' in r['errors'] for r in checked['rows']))
        checked,_=review(content,self.db)
        a=self.db.get(QualityAttribute,self.db.get(SpecificationAttribute,self.sa).attribute_id);a.category_options='changed';self.db.commit()
        with self.assertRaises(HTTPException) as ex:commit(content,checked['fingerprint'],self.db,'qa')
        self.assertEqual(ex.exception.status_code,409)
        with self.assertRaises(HTTPException):parse(b'not excel')
    def test_multiple_materials_save_atomically_and_categorical_targets_validate(self):
        from app.models import Material,AttributeGroup
        material=Material(material_code='FA2',material_name='Other ferro alloy',material_description='Other ferro alloy')
        group=self.db.query(AttributeGroup).first()
        attribute=QualityAttribute(group_id=group.id,attribute_code='GRADE',attribute_name='Grade',data_type='CATEGORY',category_options='A|B')
        self.db.add_all([material,attribute]);self.db.commit()
        content=self.workbook();wb=load_workbook(BytesIO(content));ws=wb['Specifications']
        ws.append(['FA2','Other ferro alloy',group.group_code,'GRADE','Grade','CATEGORY','',None,None,None,'invalid','Yes',1,'New grade'])
        out=BytesIO();wb.save(out);invalid=out.getvalue();checked,_=review(invalid,self.db)
        self.assertFalse(checked['valid']);self.assertIn('Target',checked['rows'][1]['errors'])
        with self.assertRaises(HTTPException):commit(invalid,checked['fingerprint'],self.db,'qa')
        self.assertEqual(self.db.query(Specification).count(),1)
        ws.cell(ws.max_row,11,'A');out=BytesIO();wb.save(out);content=out.getvalue();checked,_=review(content,self.db)
        self.assertTrue(checked['valid']);saved=commit(content,checked['fingerprint'],self.db,'qa')
        self.assertEqual(len(saved['created']),2)
        self.assertEqual(sorted(r['version'] for r in saved['created']),['V1','V2'])
        self.assertEqual(self.db.query(Specification).count(),3)

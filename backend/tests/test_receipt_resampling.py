import unittest
from types import SimpleNamespace
from datetime import datetime, timedelta
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from fastapi import HTTPException
from app.database import Base
from app.models import (Plant,SmsLocation,StoreLocation,Material,Supplier,Specification,SpecificationAttribute,
                        QualityAttribute,AttributeGroup,Receipt,Sample,TestResult,ReceiptWorkflowLog)
from app.schemas import ReceiptCreate,ReceiptOut,SampleCreate,ResultIn,DispositionIn
from app.main import (suggest_internal_batch,create_receipt,receipt_identity_check,resample_form,receipt_detail,submit_receipt,create_sample,
                      mark_sample_final,sample_action,save_results,submit_results,approve_results,disposition,receipts,material_quality_register,batch_analysis)
from app.receipt_identity import identity,ensure_receipt_identity_schema
from app.sqi.data import extract

class ReceiptResamplingTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine('sqlite:///:memory:'); Base.metadata.create_all(self.engine);self.db=sessionmaker(bind=self.engine)()
        db=self.db; p=Plant(plant_code='P',plant_name='Plant');m=Material(material_code='FA',material_name='FeMn',material_description='FeMn');v=Supplier(supplier_code='SUP',supplier_name='Supplier');g=AttributeGroup(group_code='CHEMISTRY',group_name='Chemistry')
        db.add_all([p,m,v,g]);db.flush();sms=SmsLocation(plant_id=p.id,sms_code='SMS',sms_name='SMS');db.add(sms);db.flush();store=StoreLocation(sms_id=sms.id,store_code='STORE',store_name='Store');a=QualityAttribute(group_id=g.id,attribute_code='C',attribute_name='Carbon',uom='%');db.add_all([store,a]);db.flush();self.start=datetime(2026,1,1)
        sp=Specification(material_id=m.id,version='V1',status='APPROVED',created_at=self.start-timedelta(days=1));db.add(sp);db.flush();sa=SpecificationAttribute(specification_id=sp.id,attribute_id=a.id,lsl=6,aim_value=7,usl=8,mandatory=True);db.add(sa);db.flush();self.sa=sa.id;self.spec=sp.id;self.m=m.id;self.v=v.id
        self.fields=dict(plant_id=p.id,sms_id=sms.id,store_id=store.id,material_id=m.id,supplier_id=v.id,supplier_batch_no='SB-1',internal_batch_no='IB-1',po_no='PO-1',grn_no='GRN-1',vehicle_no='KA01AB1234',quantity=20,uom='MT',receipt_datetime=self.start)
        db.commit()
    def tearDown(self):self.db.close();self.engine.dispose()
    def create(self,**changes): return create_receipt(ReceiptCreate(**dict(self.fields,**changes)),self.db)
    def test_auto_batch_rechecks_on_save_but_manual_reuse_is_allowed(self):
        number=suggest_internal_batch(self.db)["internal_batch_no"]
        first=self.create(internal_batch_no=number,auto_internal_batch=True)
        self.assertEqual(first.internal_batch_no,number)
        second=self.create(internal_batch_no=number,auto_internal_batch=True)
        self.assertNotEqual(second.internal_batch_no,number)
        self.assertNotEqual(second.material_identity,first.material_identity)
        manual=self.create(internal_batch_no=number,po_no="PO-2")
        self.assertEqual(manual.internal_batch_no,number)

    def test_receipt_grid_sample_numbers(self):
        receipt=self.create()
        self.assertEqual(ReceiptOut.model_validate(receipt).sample_numbers, [])
        for number in ("LAB-02","LAB-01"):
            self.db.add(Sample(receipt_id=receipt.id, sample_no=number))
        self.db.commit()
        rows=receipts(limit=10, search="lab-02", db=self.db)
        self.assertEqual(len(rows),1)
        self.assertEqual(ReceiptOut.model_validate(rows[0]).sample_numbers, ["LAB-01","LAB-02"])

    def sample(self,r,value):
        db=self.db;submit_receipt(r.id,db); s=create_sample(r.id,SampleCreate(),db); sid=s['id']
        for action in ['collect','send-to-lab','receive-at-lab','start-testing']:sample_action(sid,action,db)
        save_results(sid,[ResultIn(specification_attribute_id=self.sa,numeric_result=value)],db);submit_results(sid,db);approve_results(sid,db)
        disposition(r.id,DispositionIn(disposition='ACCEPTED' if value<=8 else 'REJECTED',reason_text='Test decision'),db)
        return db.get(Sample,sid)
    def test_final_locks_resampling_and_drives_population(self):
        r=self.create();sample=self.sample(r,9)
        request=SimpleNamespace(state=SimpleNamespace(user=SimpleNamespace(username='admin',display_name='Administrator')))
        self.assertEqual([],extract(self.db,[self.v],self.start-timedelta(days=1),self.start+timedelta(days=5),'FINAL',context=False))
        result=mark_sample_final(sample.id,self.db,request)
        self.assertTrue(result['is_final']);self.assertEqual('admin',result['finalized_by'])
        self.db.expire_all()
        self.assertFalse(self.db.get(Receipt,r.id).can_resample)
        self.assertFalse(receipt_identity_check(self.fields,self.db)['can_resample'])
        with self.assertRaises(HTTPException):resample_form(r.id,self.db)
        with self.assertRaises(HTTPException):self.create(resample_of_id=r.id)
        with self.assertRaises(HTTPException):create_sample(r.id,SampleCreate(),self.db)
        rows=extract(self.db,[self.v],self.start-timedelta(days=1),self.start+timedelta(days=5),'FINAL',context=False)
        self.assertEqual([sample.id],[row.sample_id for row in rows])
        self.assertEqual('REJECTED',self.db.get(Receipt,r.id).release_state)
    def test_older_sequence_cannot_be_finalized(self):
        r=self.create();sample=self.sample(r,9)
        self.create(resample_of_id=r.id,receipt_datetime=self.start+timedelta(days=2))
        with self.assertRaises(HTTPException):mark_sample_final(sample.id,self.db,SimpleNamespace(state=SimpleNamespace(user=SimpleNamespace(username='admin',display_name='Administrator'))))
    def test_unapproved_sample_cannot_be_final(self):
        r=self.create();submit_receipt(r.id,self.db);sample=create_sample(r.id,SampleCreate(),self.db)
        with self.assertRaises(HTTPException):mark_sample_final(sample['id'],self.db,SimpleNamespace(state=SimpleNamespace(user=SimpleNamespace(username='admin',display_name='Administrator'))))
    def test_resampling_requires_completed_disposition(self):
        r=self.create();submit_receipt(r.id,self.db);sid=create_sample(r.id,SampleCreate(),self.db)['id']
        for action in ['collect','send-to-lab','receive-at-lab','start-testing']:
            sample_action(sid,action,self.db)
            self.db.expire_all();self.assertFalse(self.db.get(Receipt,r.id).can_resample)
        save_results(sid,[ResultIn(specification_attribute_id=self.sa,numeric_result=7)],self.db)
        submit_results(sid,self.db);approve_results(sid,self.db)
        self.db.expire_all();self.assertFalse(self.db.get(Receipt,r.id).can_resample)
        self.assertTrue(receipt_detail(r.id,self.db)['can_mark_final'])
        self.assertFalse(receipt_identity_check(self.fields,self.db)['can_resample'])
        with self.assertRaises(HTTPException):resample_form(r.id,self.db)
        with self.assertRaises(HTTPException):self.create(resample_of_id=r.id)
        disposition(r.id,DispositionIn(disposition='ACCEPTED'),self.db)
        self.db.expire_all();self.assertTrue(self.db.get(Receipt,r.id).can_resample)
        self.assertEqual(r.id,resample_form(r.id,self.db)['resample_of_id'])
        self.create(resample_of_id=r.id,receipt_datetime=self.start+timedelta(days=1))
    def test_hold_is_not_completed_disposition_for_resampling(self):
        r=self.create();self.sample(r,7)
        r.inspection_status='ON_HOLD';r.release_state='BLOCKED';self.db.commit();self.db.expire_all()
        self.assertFalse(self.db.get(Receipt,r.id).can_resample)
        with self.assertRaises(HTTPException):self.create(resample_of_id=r.id)
    def test_overview_filters_match_dashboard_categories_and_search(self):
        from app.main import dashboard
        released=self.create();self.sample(released,7)
        pending=self.create(vehicle_no='KA02AB1234');submit_receipt(pending.id,self.db)
        counts=dashboard(self.db)
        self.assertEqual(counts['released'],len(receipts(limit=500,overview='released',db=self.db)))
        self.assertEqual([pending.id],[row.id for row in receipts(limit=500,overview='pending_sampling',db=self.db)])
        self.assertEqual([],receipts(limit=500,overview='released',search=pending.receipt_no,db=self.db))
        with self.assertRaises(HTTPException):receipts(limit=500,overview='invalid',db=self.db)
    def test_workflow_policy_can_disable_resampling(self):
        from app.models import WorkflowDefinition
        r=self.create();self.sample(r,7)
        self.db.add(WorkflowDefinition(id='global',version=1,nodes_json='[]',edges_json='[]',resampling_enabled=False,updated_by='admin'));self.db.commit();self.db.expire_all()
        self.assertFalse(self.db.get(Receipt,r.id).can_resample)
        self.assertTrue(self.db.get(Receipt,r.id).can_mark_final)
        with self.assertRaises(HTTPException):self.create(resample_of_id=r.id)
    def test_full_workflow_and_populations(self):
        db=self.db; r=self.create(); rid=r.id;key=r.material_identity
        self.assertEqual(r.resample_sequence,0);self.assertEqual(key,identity(self.fields));self.assertFalse(r.has_sample)
        chk=receipt_identity_check(self.fields,db);self.assertTrue(chk['existing']);self.assertFalse(chk['can_resample'])
        with self.assertRaises(HTTPException):self.create(quantity=25,receipt_datetime=self.start+timedelta(days=2))
        first=self.sample(r,9); first_id=first.id
        chk=receipt_identity_check(dict(self.fields,vehicle_no=' ka01ab1234 '),db);self.assertTrue(chk['can_resample']);self.assertEqual(chk['next_sequence'],1)
        copy=resample_form(rid,db);self.assertEqual(copy['quantity'],20);self.assertEqual(copy['resample_of_id'],rid)
        # A new spec must not silently alter the acceptance basis for the same physical receipt.
        db.add(Specification(material_id=self.m,version='V2',status='APPROVED',created_at=self.start+timedelta(days=1)));db.commit()
        rr=self.create(resample_of_id=rid,receipt_datetime=self.start+timedelta(days=2)); rrid=rr.id
        self.assertEqual(rr.material_identity,key);self.assertEqual(rr.resample_sequence,1);self.assertEqual(rr.specification_id,self.spec);self.assertNotEqual(rr.receipt_no,r.receipt_no);self.assertEqual(rr.inspection_status,'DRAFT')
        self.assertEqual(len(rr.samples),0)
        with self.assertRaises(HTTPException):self.create(resample_of_id=rid,receipt_datetime=self.start+timedelta(days=3))
        second=self.sample(rr,7);self.assertEqual(second.sample_type,'RETEST');self.assertEqual(second.parent_sample_id,first_id)
        third=self.create(resample_of_id=rrid,receipt_datetime=self.start+timedelta(days=4));self.assertEqual(third.resample_sequence,2);self.assertEqual(third.material_identity,key)
        self.assertEqual(db.get(Receipt,rid).inspection_status,'REJECTED');self.assertEqual(db.query(TestResult).filter_by(sample_id=first_id).one().numeric_result,9)
        d=receipt_detail(rrid,db);self.assertEqual(d['resample_source_receipt'],r.receipt_no);self.assertEqual(d['resample_sequence'],1);self.assertTrue(d['has_sample']);self.assertEqual(len(d['workflow_log']),11)
        self.assertTrue(any(x['field']=='Sampling sequence' for x in d['workflow_log'][0]['changes']))
        audit=d['sample_audit_log']
        self.assertEqual([0,1,2],[group['sequence'] for group in audit])
        self.assertEqual([rid,rrid,third.id],[group['receipt_id'] for group in audit])
        self.assertEqual(second.sample_no,audit[1]['samples'][0]['sample_no'])
        for group in audit:
            self.assertEqual(sorted(event['changed_at'] for event in group['events']),[event['changed_at'] for event in group['events']])
            self.assertTrue(all('username' in event and 'changes' in event for event in group['events']))

        self.assertEqual(len(receipts(limit=10,db=db)),3);self.assertEqual(len(material_quality_register(limit=10,db=db)),3)
        args=(db,[self.v],self.start,self.start+timedelta(days=10))
        initial=extract(*args,'FIRST',context=False);final=extract(*args,'FINAL',context=False);retests=extract(*args,'RESAMPLES',context=False);all_rows=extract(*args,'ALL',context=False)
        self.assertEqual([float(x.value) for x in initial],[9]);self.assertEqual(list(final),[]);self.assertEqual([float(x.value) for x in retests],[7]);self.assertEqual(len(all_rows),2);self.assertEqual(len({x.material_identity for x in all_rows}),1)
    def test_only_latest_sampling_sequence_can_resample(self):
        db=self.db
        r=self.create(); rid=r.id
        self.assertFalse(receipt_detail(rid,db)['can_resample'])
        self.sample(r,9)
        self.assertTrue(receipt_detail(rid,db)['can_resample'])
        self.assertTrue(ReceiptOut.model_validate(receipts(limit=10,db=db)[0]).can_resample)
        # A newer draft blocks all actions on the chain immediately.
        rr=self.create(resample_of_id=rid,receipt_datetime=self.start+timedelta(days=2)); rrid=rr.id
        self.assertFalse(receipt_detail(rid,db)['can_resample'])
        self.assertFalse(receipt_detail(rrid,db)['can_resample'])
        self.assertFalse(receipt_identity_check(self.fields,db)['can_resample'])
        with self.assertRaises(HTTPException) as ex: resample_form(rid,db)
        self.assertEqual(ex.exception.status_code,409)
        self.sample(rr,7)
        # Once the retest is sampled, only that sequence can be used.
        self.assertFalse(receipt_detail(rid,db)['can_resample'])
        self.assertTrue(receipt_detail(rrid,db)['can_resample'])
        chk=receipt_identity_check(self.fields,db)
        self.assertEqual(chk['source_id'],rrid); self.assertEqual(chk['next_sequence'],2)
        with self.assertRaises(HTTPException) as ex: self.create(resample_of_id=rid)
        self.assertEqual(ex.exception.status_code,409)
        with self.assertRaises(HTTPException) as ex: resample_form(rid,db)
        self.assertEqual(ex.exception.status_code,409)
        self.assertEqual(resample_form(rrid,db)['resample_of_id'],rrid)
        # Reports must use global sequence order, not visible/filtered rows.
        self.assertEqual({x.id:ReceiptOut.model_validate(x).can_resample for x in receipts(limit=10,db=db)}, {rid:False,rrid:True})
        report=material_quality_register(limit=10,db=db)
        self.assertEqual({x['id']:x['can_resample'] for x in report},{rid:False,rrid:True})
        # MR date includes the original and its later resample. Filtering the
        # displayed receipts must still preserve global resampling eligibility.
        family=material_quality_register(date_to='2026-01-01',limit=10,db=db)
        self.assertEqual({x['id']:x['can_resample'] for x in family},{rid:False,rrid:True})
        old_only=material_quality_register(search=db.get(Receipt,rid).receipt_no,date_to='2026-01-01',limit=10,db=db)
        self.assertEqual([(x['id'],x['can_resample']) for x in old_only],[(rid,False)])
        batches=batch_analysis(reference_fields='receipt_no',db=db)['batches']
        self.assertEqual({x['latest_receipt_id']:x['can_resample'] for x in batches},{rid:False,rrid:True})
        # Sequence, not transaction date, is authoritative, even for backdated entries.
        third=self.create(resample_of_id=rrid,receipt_datetime=self.start-timedelta(days=1)); tid=third.id
        self.assertEqual(third.resample_sequence,2)
        self.assertFalse(receipt_detail(rrid,db)['can_resample'])
        self.sample(third,7)
        self.assertTrue(receipt_detail(tid,db)['can_resample'])
        self.assertEqual(receipt_identity_check(self.fields,db)['source_id'],tid)
        self.assertEqual(db.query(Receipt).count(),3)

    def test_supplier_sampling_matrix(self):
        from app.main import supplier_sampling_matrix
        db=self.db
        a=self.create();self.sample(a,9)
        b=self.create(resample_of_id=a.id,receipt_datetime=self.start+timedelta(days=2));self.sample(b,7)
        c=self.create(vehicle_no='KA02AB1234');self.sample(c,7)
        d=self.create(vehicle_no='KA03AB1234');self.sample(d,9)
        pending=self.create(vehicle_no='KA03AB1234',resample_of_id=d.id,receipt_datetime=self.start+timedelta(days=3))
        report=supplier_sampling_matrix(db=db,date_from='2026-01-01',date_to='2026-01-01')
        self.assertEqual(len(report['suppliers']),1)
        group=report['suppliers'][0]
        self.assertEqual(group['total'],3);self.assertEqual(group['resampled'],2)
        self.assertEqual(group['counts']['REJECTED']['ACCEPTED'],1)
        self.assertEqual(group['counts']['REJECTED']['OTHER'],1)
        self.assertEqual(group['counts']['ACCEPTED']['ACCEPTED'],1)
        self.assertAlmostEqual(group['percentages']['REJECTED']['ACCEPTED'],100/3)
        self.assertAlmostEqual(sum(sum(r.values()) for r in group['percentages'].values()),100)
        self.assertEqual(group['materials'][0]['counts'],group['counts'])
        self.assertEqual(supplier_sampling_matrix(db=db,supplier_id='missing')['suppliers'],[])
        self.assertEqual(supplier_sampling_matrix(db=db,date_from='2026-01-02')['suppliers'],[])
        # Highest sequence is authoritative even with an earlier transaction date.
        e=self.create(resample_of_id=b.id,receipt_datetime=self.start-timedelta(days=1));self.sample(e,9)
        group=supplier_sampling_matrix(db=db)['suppliers'][0]
        self.assertEqual(group['total'],3);self.assertEqual(group['counts']['REJECTED']['REJECTED'],1)
        self.assertEqual(group['counts']['REJECTED']['ACCEPTED'],0)

    def test_supplier_sampling_matrix_material_and_supplier_groups(self):
        from app.main import supplier_sampling_matrix
        db=self.db
        a=self.create();self.sample(a,7)
        material=Material(material_code='FA2',material_name='FeCr',material_description='FeCr')
        supplier=Supplier(supplier_code='SUP2',supplier_name='Supplier 2')
        db.add_all([material,supplier]);db.flush()
        spec=Specification(material_id=material.id,version='V1',status='APPROVED',created_at=self.start-timedelta(days=1))
        db.add(spec);db.commit()
        other_material=self.create(material_id=material.id)
        other_supplier=self.create(supplier_id=supplier.id)
        rows=supplier_sampling_matrix(db=db)['suppliers']
        self.assertEqual([row['total'] for row in rows],[2,1])
        self.assertEqual(len(rows[0]['materials']),2)
        self.assertEqual(rows[0]['counts']['OTHER']['OTHER'],1)
        filtered=supplier_sampling_matrix(db=db,material_id=material.id)['suppliers']
        self.assertEqual(len(filtered),1);self.assertEqual(filtered[0]['total'],1)
        self.assertEqual(filtered[0]['materials'][0]['id'],material.id)
        self.assertEqual(filtered[0]['percentages']['OTHER']['OTHER'],100)
        self.assertEqual(supplier_sampling_matrix(db=db,supplier_id=supplier.id)['suppliers'][0]['total'],1)

    def test_changed_identity_rejected_and_independent_receipt(self):
        r=self.create();self.sample(r,7)
        with self.assertRaises(HTTPException):self.create(resample_of_id=r.id,vehicle_no='KA02AB1234')
        other=self.create(vehicle_no='KA02AB1234');self.assertEqual(other.resample_sequence,0);self.assertNotEqual(other.material_identity,r.material_identity)
    def test_legacy_upgrade(self):
        eng=create_engine('sqlite:///:memory:')
        with eng.begin() as c:
            c.execute(text('CREATE TABLE receipts(id VARCHAR PRIMARY KEY, plant_id VARCHAR, sms_id VARCHAR, store_id VARCHAR, plant_code VARCHAR, sms_code VARCHAR, store_code VARCHAR, material_id VARCHAR, supplier_id VARCHAR, supplier_batch_no VARCHAR, internal_batch_no VARCHAR, po_no VARCHAR, grn_no VARCHAR, vehicle_no VARCHAR, receipt_datetime VARCHAR)'))
            fields={k:self.fields[k] for k in ('plant_id','sms_id','store_id','material_id','supplier_id','supplier_batch_no','internal_batch_no','po_no','grn_no','vehicle_no')}
            c.execute(text('INSERT INTO receipts (id,plant_id,sms_id,store_id,material_id,supplier_id,supplier_batch_no,internal_batch_no,po_no,grn_no,vehicle_no,receipt_datetime) VALUES (:id,:plant_id,:sms_id,:store_id,:material_id,:supplier_id,:supplier_batch_no,:internal_batch_no,:po_no,:grn_no,:vehicle_no,:dt)'),[dict(fields,id='a',dt='2025-01-01'),dict(fields,id='b',dt='2025-01-02')])
        ensure_receipt_identity_schema(eng);ensure_receipt_identity_schema(eng)
        with eng.connect() as c:self.assertEqual(c.execute(text('SELECT material_identity,resample_sequence FROM receipts ORDER BY id')).all(),[(identity(self.fields),0),(identity(self.fields),1)])
        eng.dispose()

    def test_no_initial_sample_blocks_resampling_even_with_completed_disposition(self):
        r=self.create();s=self.sample(r,7)
        # A sample of another type cannot substitute for the initial sample.
        s.sample_type='RETEST';self.db.commit();self.db.expire_all()
        self.assertFalse(receipt_detail(r.id,self.db)['can_resample'])
        self.assertFalse(receipt_identity_check(self.fields,self.db)['can_resample'])
        with self.assertRaises(HTTPException) as error:resample_form(r.id,self.db)
        self.assertEqual(error.exception.status_code,409)
        with self.assertRaises(HTTPException) as error:self.create(resample_of_id=r.id)
        self.assertEqual(error.exception.status_code,409)

    def test_no_samples_blocks_resampling_actions(self):
        r=self.create()
        self.assertFalse(receipt_detail(r.id,self.db)['can_resample'])
        with self.assertRaises(HTTPException):resample_form(r.id,self.db)
        with self.assertRaises(HTTPException):self.create(resample_of_id=r.id)

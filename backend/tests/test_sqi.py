from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest import TestCase
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from fastapi import HTTPException
import numpy as np
from app.database import Base
from app.models import Material, Supplier, AttributeGroup, QualityAttribute, Specification, SpecificationAttribute, Receipt, Sample, TestResult
from app.sqi.engine import evaluate, RULES, rule_summary, baseline_stats, descriptive
from app.sqi.data import extract
from app.sqi.api import (Filters, BaselineInput, AutoBaselineInput, automatic_baselines, Approval, RuleInput, run, drilldown, create_baseline, approve_baseline, save_rules, rules, invalidate_snapshots)

class RuleTests(TestCase):
    def test_all_rule_conditions(self):
        fixtures={'WE1':[3.1], 'WE2':[2.1,0,2.2], 'WE3':[1.1,1.2,0,1.3,1.4], 'WE4':[.4]*8,
                  'N1':[-3.2],'N2':[-.5]*9,'N3':[.1,.2,.3,.4,.5,.6], 'N4':[.3,-.3]*7,
                  'N5':[-2.1,0,-2.2], 'N6':[-1.1,-1.2,0,-1.3,-1.4], 'N7':[.5,-.5,0]*5,'N8':[1.2,-1.2]*4}
        for rule,points in fixtures.items():
            with self.subTest(rule=rule): self.assertIn(len(points)-1,evaluate(points,0,1)[rule])
    def test_boundaries_and_ties(self):
        self.assertEqual(len(evaluate([3,-3],0,1)['WE1']),0)
        self.assertEqual(len(evaluate([2,0,2],0,1)['WE2']),0)
        self.assertEqual(len(evaluate([1]*5,0,1)['WE3']),0)
        self.assertEqual(len(evaluate([.1,.2,.3,.3,.5,.6],0,1)['N3']),0)
        self.assertEqual(len(evaluate([1.5]*8,0,1)['N8']),0)
        self.assertEqual(len(evaluate([1]*15,0,1)['N7']),0)
        self.assertEqual(len(evaluate([0]*14,0,1)['N4']),0)
    def test_summary_period_current_and_coverage(self):
        sev={k:v[1] for k,v in RULES.items()}
        v=[4,0,-.2,.3,-.4,.2,-.3,.5,-.2,.3,-.4,.2,-.1,.3,-.4,0]
        s=rule_summary(evaluate(v,0,1),sev,len(v),0)
        self.assertEqual(s['WE']['period'],3); self.assertEqual(s['WE']['current'],0)
        self.assertIsNone(rule_summary(evaluate([0],0,1),sev,1,0)['N']['period'])
        self.assertEqual(rule_summary(evaluate([.5]*8,0,1),sev,8,7)['WE']['period'],1)
    def test_baseline_and_capability(self):
        with self.assertRaises(ValueError):baseline_stats([1]*25)
        with self.assertRaises(ValueError):baseline_stats([1,2,3])
        x=np.random.default_rng(2).normal(10,.4,40);b=baseline_stats(x)
        self.assertAlmostEqual(b['sigma'],np.abs(np.diff(x)).mean()/1.128)
        d=descriptive(x,[(5,15)]*40,True,True);self.assertIsNotNone(d['cpk'])
        self.assertIsNone(descriptive(x,[(5,15)]*40,False,True)['cpk'])
        self.assertIsNone(descriptive(x,[(5,15)]*39+[(5,16)],True,True)['cpk'])
        self.assertIsNone(descriptive(x,[(None,15)]*40,True,True)['cp']);self.assertIsNotNone(descriptive(x,[(None,15)]*40,True,True)['cpk'])

class SQIIntegrationTests(TestCase):
    def setUp(self):
        self.engine=create_engine('sqlite:///:memory:');Base.metadata.create_all(self.engine);self.db=sessionmaker(bind=self.engine)()
        self.request=SimpleNamespace(state=SimpleNamespace(user=SimpleNamespace(username='tester',group=SimpleNamespace(page_permissions_json='["sqi","config"]'))))
        self.reader=SimpleNamespace(state=SimpleNamespace(user=SimpleNamespace(username='reader',group=SimpleNamespace(page_permissions_json='["sqi"]'))))
        m=Material(material_code='FA',material_name='FeMn',material_description='FA');s=Supplier(supplier_code='S',supplier_name='Supplier');g=AttributeGroup(group_code='CHEMISTRY',group_name='Chemistry');self.db.add_all([m,s,g]);self.db.flush()
        a=QualityAttribute(group_id=g.id,attribute_code='C',attribute_name='Carbon',uom='%');self.db.add(a);self.db.flush();self.mid=m.id;self.sid=s.id;self.aid=a.id
        self.spec=[]
        for i in (1,2):
            sp=Specification(material_id=m.id,version=f'V{i}',status='APPROVED' if i==2 else 'APPROVED_HISTORY',created_at=datetime(2025,i,1));self.db.add(sp);self.db.flush()
            sa=SpecificationAttribute(specification_id=sp.id,attribute_id=a.id,lsl=0,usl=20+i);self.db.add(sa);self.db.flush();self.spec.append((sp.id,sa.id))
        rng=np.random.default_rng(1)
        self.ids=[]
        for i in range(65):
            dt=datetime(2025,1,1)+timedelta(days=i);sp,sa=self.spec[int(i>=40)]
            r=Receipt(receipt_no=f'R{i}',supplier_id=self.sid,material_id=self.mid,specification_id=sp,supplier_batch_no=f'SB{i}',internal_batch_no=f'IB{i}',po_no='PO',grn_no=f'G{i}',quantity=1,receipt_datetime=dt,release_state='RELEASED');self.db.add(r);self.db.flush()
            sam=Sample(sample_no=f'S{i}',receipt_id=r.id,sample_type='INITIAL',sample_status='RESULTS_APPROVED',is_final=i<64,sample_datetime=dt);self.db.add(sam);self.db.flush()
            self.db.add(TestResult(sample_id=sam.id,specification_attribute_id=sa,numeric_result=float(rng.normal(10,.5)) if i<40 else 14,result_status='APPROVED',evaluation_status='PASS'));self.ids.append((r.id,sam.id,sa))
        r,sam,sa=self.ids[-1];ret=Sample(sample_no='RETEST',is_final=True,receipt_id=r,parent_sample_id=sam,sample_type='RETEST',sample_status='RESULTS_APPROVED',sample_datetime=datetime(2025,3,7));self.db.add(ret);self.db.flush();self.db.add(TestResult(sample_id=ret.id,specification_attribute_id=sa,numeric_result=10,result_status='APPROVED',evaluation_status='PASS'))
        self.db.commit()
    def tearDown(self):self.db.close();self.engine.dispose();invalidate_snapshots()
    def test_populations_and_versions_context(self):
        start=datetime(2025,2,10);end=datetime(2025,4,1)
        rows=extract(self.db,[self.sid],start,end,'FIRST',context=True);self.assertEqual(sum(r.date<start for r in rows),14);self.assertEqual(rows[-1].sample_type,'INITIAL');self.assertEqual(rows[-1].value,14)
        final=extract(self.db,[self.sid],start,end,'FINAL',context=False);self.assertEqual(final[-1].sample_no,'RETEST');self.assertEqual(final[-1].value,10)
        res=extract(self.db,[self.sid],start,end,'RESAMPLES',context=False);self.assertEqual(len(res),1)
        all_rows=extract(self.db,[self.sid],start,end,'ALL',context=False);self.assertEqual(len(all_rows),len(final)+1)
        current=extract(self.db,[self.sid],datetime(2025,1,1),end,'FIRST','CURRENT',context=False);self.assertTrue(all(r.version=='V2' for r in current));self.assertEqual(len(current),25)
        historical=extract(self.db,[self.sid],datetime(2025,1,1),end,'FIRST','HISTORICAL','V1',context=False);self.assertEqual(len(historical),40)
    def test_final_requires_explicit_flag_not_release(self):
        self.db.query(Sample).update({Sample.is_final:False});self.db.commit()
        self.assertEqual([],extract(self.db,[self.sid],datetime(2025,1,1),datetime(2025,4,1),'FINAL',context=False))
    def test_first_not_replaced_if_unapproved(self):
        rid,sid,sa=self.ids[-1];self.db.query(TestResult).filter_by(sample_id=sid).update({'result_status':'DRAFT'});self.db.commit()
        rows=extract(self.db,[self.sid],datetime(2025,3,5),datetime(2025,4,1),'FIRST',context=False);self.assertEqual(len(rows),1);self.assertNotEqual(rows[-1].sample_no,'RETEST')
    def test_baseline_run_drilldown_ownership_and_config(self):
        filters=Filters(supplier_ids=[self.sid],start=date(2025,2,10),end=date(2025,4,1))
        before=run(filters,self.request,self.db);self.assertEqual(before['cells'][0]['reason'],'NO_APPROVED_BASELINE')
        inp=BaselineInput(supplier_id=self.sid,material_id=self.mid,attribute_id=self.aid,start=date(2025,1,1),end=date(2025,2,9),reason='Representative historical period')
        with self.assertRaises(HTTPException):create_baseline(inp,self.reader,self.db)
        b=create_baseline(inp,self.request,self.db);self.assertEqual(b['status'],'DRAFT');self.assertEqual(b['count'],40)
        with self.assertRaises(HTTPException):approve_baseline(b['id'],Approval(note='Not reviewed yet',reviewed=False),self.request,self.db)
        b=approve_baseline(b['id'],Approval(note='Reviewed historical population',reviewed=True),self.request,self.db);self.assertEqual(b['status'],'APPROVED')
        matrix=run(filters,self.request,self.db);c=matrix['cells'][0];self.assertEqual(c['rules']['WE']['period'],3);self.assertEqual(c['rules']['N']['period'],3);self.assertEqual(c['stats']['conformance'],100)
        d=drilldown(matrix['run_id'],c['id'],self.request,page=1,limit=500);self.assertEqual(d['baseline']['id'],b['id']);self.assertEqual(len(d['points']),25);self.assertEqual(d['points'][-1]['version'],'V2');self.assertTrue(d['violations']);self.assertTrue(d['points'][-1]['rules'])
        with self.assertRaises(HTTPException):drilldown(matrix['run_id'],c['id'],self.reader,page=1,limit=500)
        sev={k:1 for k in RULES};save_rules(RuleInput(severities=sev,days=30,population='FIRST'),self.request,self.db)
        self.assertEqual(rules(self.db)['days'],30)
        # Immutable prior run retains the original severity configuration.
        self.assertEqual(drilldown(matrix['run_id'],c['id'],self.request,page=1,limit=500)['rules']['WE']['period'],3)
        revised=run(filters,self.request,self.db);self.assertEqual(revised['cells'][0]['rules']['WE']['period'],1)
    def test_bulk_query_and_no_n_plus_one(self):
        count=[]
        def trace(*args):count.append(1)
        event.listen(self.engine,'before_cursor_execute',trace)
        try: rows=extract(self.db,[self.sid],datetime(2025,2,10),datetime(2025,4,1),'FIRST');self.assertEqual(len(count),1);self.assertTrue(rows)
        finally:event.remove(self.engine,'before_cursor_execute',trace)

    def auto_input(self, **kw):
        return AutoBaselineInput(**dict(dict(supplier_ids=[self.sid],start=date(2025,1,1),end=date(2025,2,9),reason='Representative historical process population'),**kw))

    def test_auto_baseline_draft_and_repeat(self):
        first=automatic_baselines(self.auto_input(),self.request,self.db)
        self.assertEqual(len(first['results']),1)
        item=first['results'][0];self.assertIn(item['status'],('DRAFT','REVIEW_REQUIRED'))
        second=automatic_baselines(self.auto_input(),self.request,self.db)
        self.assertEqual(second['results'][0]['baseline_id'],item['baseline_id'])
        from app.sqi.models import SQCBaseline
        self.assertEqual(self.db.query(SQCBaseline).count(),1)
        self.assertEqual(self.db.get(SQCBaseline,item['baseline_id']).status,'DRAFT')

    def test_auto_approval_and_existing_retained(self):
        values=np.random.default_rng(5).normal(10,.5,40)
        for (_,sid,_),value in zip(self.ids,values):
            self.db.query(TestResult).filter_by(sample_id=sid).update({'numeric_result':float(value)})
        self.db.commit()
        draft=automatic_baselines(self.auto_input(),self.request,self.db)['results'][0]
        self.assertEqual(draft['status'],'DRAFT')
        data=self.auto_input(auto_approve=True,representative_confirmed=True)
        item=automatic_baselines(data,self.request,self.db)['results'][0]
        self.assertEqual(item['status'],'APPROVED');self.assertEqual(item['baseline_id'],draft['baseline_id'])
        from app.sqi.models import SQCBaseline
        b=self.db.get(SQCBaseline,item['baseline_id']);self.assertEqual(b.approved_by,'tester');self.assertIn('Automatic approval',b.approval_note)
        second=automatic_baselines(data,self.request,self.db)['results'][0];self.assertEqual(second['status'],'EXISTING');self.assertEqual(second['baseline_id'],b.id)
        matrix=run(Filters(supplier_ids=[self.sid],start=date(2025,2,10),end=date(2025,4,1)),self.request,self.db)
        self.assertEqual(matrix['cells'][0]['baseline_id'],b.id)

    def test_auto_approval_signals_and_insufficient_data(self):
        for i,(_,sid,_) in enumerate(self.ids[:40]):
            self.db.query(TestResult).filter_by(sample_id=sid).update({'numeric_result':float(i)})
        self.db.commit()
        r=automatic_baselines(self.auto_input(auto_approve=True,representative_confirmed=True),self.request,self.db)['results'][0]
        self.assertEqual(r['status'],'REVIEW_REQUIRED')
        from app.sqi.models import SQCBaseline
        self.assertEqual(self.db.get(SQCBaseline,r['baseline_id']).status,'DRAFT')
        r=automatic_baselines(self.auto_input(end=date(2025,1,10)),self.request,self.db)['results'][0]
        self.assertEqual(r['status'],'SKIPPED');self.assertIn('25',r['message'])

    def test_auto_baseline_permissions_and_confirmation(self):
        with self.assertRaises(HTTPException) as e:automatic_baselines(self.auto_input(),self.reader,self.db)
        self.assertEqual(e.exception.status_code,403)
        with self.assertRaises(HTTPException) as e:automatic_baselines(self.auto_input(auto_approve=True),self.request,self.db)
        self.assertEqual(e.exception.status_code,400)
        with self.assertRaises(HTTPException):automatic_baselines(self.auto_input(auto_approve=True,representative_confirmed=True,population='ALL'),self.request,self.db)

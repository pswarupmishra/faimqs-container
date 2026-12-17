"""Offline demonstration dataset validation using the actual SQI API."""
from datetime import date, timedelta
from types import SimpleNamespace
from unittest import TestCase
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from app.database import Base
from app.models import Supplier, Material, QualityAttribute, Receipt
from app.sqi.api import (automatic_baselines, AutoBaselineInput, run, Filters,
    drilldown, create_baseline, BaselineInput, approve_baseline, Approval, invalidate_snapshots)
from seed_sqi_demo import seed, CASES, P
from rename_sqi_demo import SUPPLIER_NAMES, MATERIAL_NAMES, normalize_demo_names
from app.models import Sample, TestResult
from app.sqi.models import SQCBaseline

class SQIDemoTest(TestCase):
    def test_demo_walkthrough(self):
        engine=create_engine('sqlite:///:memory:')
        event.listen(engine,'connect',lambda c,r:c.execute('PRAGMA foreign_keys=ON'))
        Base.metadata.create_all(engine)
        req=SimpleNamespace(state=SimpleNamespace(user=SimpleNamespace(username='demo-test',group=SimpleNamespace(page_permissions_json='["sqi","config"]'))))
        try:
            with Session(engine) as db:
                anchor=date.today()-timedelta(days=1)
                info=seed(db,anchor)
                self.assertEqual((info['receipts'],info['samples'],info['results']),(1800,1831,8965))
                ss={k:db.query(Supplier).filter_by(supplier_code=v[0]).one().id for k,v in SUPPLIER_NAMES.items()}
                mm={k:db.query(Material).filter_by(material_code=v[0]).one().id for k,v in MATERIAL_NAMES.items()}
                aa={a.attribute_code:a.id for a in db.query(QualityAttribute)}
                def cell(out,sk,g,el):
                    return next(c for c in out['cells'] if (c['supplier_id'],c['material_id'],c['attribute_id'])==(ss[sk],mm[g],aa[el]))
                fit=dict(start=date.fromisoformat(info['baseline_start']),end=date.fromisoformat(info['baseline_end']))
                fl=Filters(supplier_ids=list(ss.values()),start=date.fromisoformat(info['monitoring_start']),end=date.fromisoformat(info['monitoring_end']))
                self.assertEqual(cell(run(fl,req,db),'A','SIMN','C')['reason'],'NO_APPROVED_BASELINE')
                cfg=AutoBaselineInput(supplier_ids=list(ss.values()),**fit,auto_approve=True,representative_confirmed=True,reason='Representative synthetic demonstration data')
                auto=automatic_baselines(cfg,req,db)
                self.assertEqual(auto['counts'],{'APPROVED':56,'REVIEW_REQUIRED':1,'SKIPPED':2})
                self.assertEqual(automatic_baselines(cfg,req,db)['counts']['EXISTING'],56)
                out=run(fl,req,db)
                self.assertEqual(out['observations'],5318)
                self.assertEqual(out['counts'],{'WE':{'0':49,'1':2,'2':2,'3':3,'unknown':4},'N':{'0':46,'1':2,'2':5,'3':3,'unknown':4}})
                for (sk,g,el),(name,ids,tail) in CASES.items():
                    c=cell(out,sk,g,el); rules={**c['rules']['WE']['triggered'],**c['rules']['N']['triggered']}
                    self.assertTrue(set(ids.split(','))<=rules.keys(),name)
                    self.assertEqual(len(drilldown(out['run_id'],c['id'],req,page=1,limit=500)['points']),90)
                self.assertIsNotNone(cell(out,'A','SIMN','C')['stats']['cpk'])
                self.assertEqual(cell(out,'B','FEMN-HC','C')['stats']['conformance'],100)
                spike=cell(out,'B','FECR-HC','CR')['rules']; self.assertEqual((spike['WE']['period'],spike['WE']['current']),(3,0))
                for mode,version,n in [('CURRENT',None,60),('HISTORICAL','V1',30),('CROSS',None,90)]:
                    result=run(Filters(**{**fl.model_dump(),'mode':mode,'version':version}),req,db)
                    c=cell(result,'C','FEMN-HC','C');self.assertEqual(c['count'],n)
                    self.assertEqual(c['baseline_id'],cell(out,'C','FEMN-HC','C')['baseline_id'])
                for pop in ('ALL','FINAL'):
                    b=create_baseline(BaselineInput(supplier_id=ss['C'],material_id=mm['FEMN-HC'],attribute_id=aa['C'],population=pop,**fit,reason='Synthetic historical population for training'),req,db)
                    approve_baseline(b['id'],Approval(note='Reviewed synthetic historical data',reviewed=True),req,db)
                for pop,n,conf,reason in [('ALL',121,100*120/121,'DEPENDENT_SAMPLES'),('FINAL',90,100,None),('RESAMPLES',31,100,'NO_APPROVED_BASELINE')]:
                    result=run(Filters(**{**fl.model_dump(),'population':pop}),req,db);c=cell(result,'C','FEMN-HC','C')
                    self.assertEqual(c['count'],n);self.assertAlmostEqual(c['stats']['conformance'],conf);self.assertEqual(c['reason'],reason)
                with self.assertRaises(ValueError):seed(db,anchor)
                self.assertEqual(db.query(Receipt).count(),1800)
        finally:
            invalidate_snapshots();engine.dispose()

    def test_rename_existing_dataset_keeps_ids_and_baselines(self):
        engine=create_engine('sqlite:///:memory:')
        event.listen(engine,'connect',lambda c,r:c.execute('PRAGMA foreign_keys=ON'))
        Base.metadata.create_all(engine)
        req=SimpleNamespace(state=SimpleNamespace(user=SimpleNamespace(username='demo-test',group=SimpleNamespace(page_permissions_json='["sqi","config"]'))))
        try:
            with Session(engine) as db:
                info=seed(db,date.today()-timedelta(days=1),_legacy_names=True)
                ids=[x.id for x in db.query(Supplier)]
                fit=dict(start=date.fromisoformat(info['baseline_start']),end=date.fromisoformat(info['baseline_end']))
                cfg=AutoBaselineInput(supplier_ids=ids,**fit,auto_approve=True,representative_confirmed=True,reason='Representative synthetic demonstration data')
                self.assertEqual(automatic_baselines(cfg,req,db)['counts']['APPROVED'],56)
                fl=Filters(supplier_ids=ids,start=date.fromisoformat(info['monitoring_start']),end=date.fromisoformat(info['monitoring_end']))
                before=run(fl,req,db); baseline_ids={b.id for b in db.query(SQCBaseline)}
                refs={r.id:r.receipt_no for r in db.query(Receipt)}
                results={r.id:r.numeric_result for r in db.query(TestResult)}
                self.assertEqual(len(normalize_demo_names(db)['renamed']),17)
                self.assertTrue(db.query(Supplier).filter_by(supplier_code='SQIDEMO-A').first())
                db.add(Supplier(supplier_code='SUP001',supplier_name='Unrelated supplier',active=True));db.commit()
                with self.assertRaises(ValueError):normalize_demo_names(db,apply=True)
                db.rollback();db.query(Supplier).filter_by(supplier_code='SUP001').delete();db.commit()
                normalize_demo_names(db,apply=True);db.commit()
                self.assertEqual(normalize_demo_names(db,apply=True)['already_normalized'],17)
                self.assertEqual({b.id for b in db.query(SQCBaseline)},baseline_ids)
                self.assertEqual({r.id:r.receipt_no for r in db.query(Receipt)},refs)
                self.assertEqual({r.id:r.numeric_result for r in db.query(TestResult)},results)
                self.assertEqual(run(fl,req,db)['counts'],before['counts'])
                self.assertEqual(db.query(Receipt).filter_by(plant_code='VJNR').count(),1800)
                self.assertEqual(db.query(Sample).filter_by(sampling_location='Ferro Alloy Store').count(),1831)
        finally:
            invalidate_snapshots();engine.dispose()

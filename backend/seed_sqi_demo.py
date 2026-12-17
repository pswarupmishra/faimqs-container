"""Add isolated SQI training data. No deletes, no changes to existing records.
Run from backend: python seed_sqi_demo.py --load
Use a dedicated PostgreSQL demo database. See README_SQI_DEMO.md.
"""
from argparse import ArgumentParser
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from uuid import uuid4
import json
import numpy as np
from sqlalchemy import insert
from sqlalchemy.orm import Session
from app.database import Base, get_engine
from app.models import (Material, Supplier, Plant, SmsLocation, StoreLocation,
    AttributeGroup, QualityAttribute, Specification, SpecificationAttribute,
    SpecificationVersionLog, Receipt, Sample, TestResult, Disposition)
from app.sqi.engine import baseline_stats, evaluate
from rename_sqi_demo import normalize_demo_names, SUPPLIER_NAMES, MATERIAL_NAMES, DESCRIPTION
from app.sqi.models import SQCBaseline  # register SQI models before creating tables

P = 'SQIDEMO-'
GRADES = {
    'FEMN-HC': ('FeMn HC', {'C':(7,.10,6,8),'MN':(75,.4,70,80),'SI':(1.2,.08,.3,2),'P':(.20,.012,.02,.35),'S':(.025,.002,.001,.05)}),
    'FEMN-LC': ('FeMn LC', {'C':(.5,.025,.1,.9),'MN':(80,.4,75,85),'SI':(1,.07,.2,2),'P':(.15,.01,.01,.30),'S':(.02,.002,.001,.04)}),
    'SIMN': ('SiMn', {'C':(1.5,.06,.3,2.5),'MN':(65,.4,60,70),'SI':(16.5,.2,14,19),'P':(.20,.012,.02,.35),'S':(.02,.002,.001,.04)}),
    'FECR-HC': ('FeCr HC', {'C':(7,.10,6,8),'CR':(65,.4,60,70),'SI':(2,.12,.2,4),'P':(.03,.002,.001,.05),'S':(.03,.002,.001,.05)}),
}
SUPPLIERS={'A':'SQI DEMO A - Stable reference','B':'SQI DEMO B - Process drift','C':'SQI DEMO C - Special causes and baseline review'}
ELEMENTS={'C':'Carbon','MN':'Manganese','SI':'Silicon','P':'Phosphorus','S':'Sulphur','CR':'Chromium'}
# Each special cell has a deliberately designed rule ending in the monitoring window.
CASES={
 ('B','FEMN-HC','C'):('upward trend','N3',[.2,.5,.8,1.1,1.4,1.7]),
 ('B','FEMN-HC','MN'):('2 of 3 high','WE2,N5',[2.2,0,2.3]),
 ('B','FEMN-HC','SI'):('4 of 5 high','WE3,N6',[1.3,1.4,0,1.5,1.6]),
 ('B','FEMN-HC','P'):('8 above mean','WE4',[.5]*8),
 ('B','FEMN-HC','S'):('9 below mean','N2',[-.5]*9),
 ('B','SIMN','C'):('point above 3 sigma','WE1,N1',[3.5]),
 ('B','SIMN','MN'):('14 alternating','N4',[.4,-.4]*7),
 ('B','SIMN','SI'):('15 inside one sigma','N7',[.4,-.3,.1]*5),
 ('B','SIMN','P'):('8 outside one sigma both sides','N8',[1.3,-1.4,1.2,-1.3,1.4,-1.2,1.5,-1.4]),
 ('B','FECR-HC','CR'):('early spike, recent recovery','WE1,N1',None),
 ('C','FEMN-HC','C'):('initial out-of-spec, accepted retest','WE1,N1',[12]),
}
# Deliberately problematic fitting sets. No baseline is fabricated for these.
SPECIAL_BASE={('C','FEMN-LC','C'):'review',('C','FEMN-LC','MN'):'zero',('C','FEMN-LC','SI'):'short',('C','FEMN-LC','P'):'missing'}

def uid(): return str(uuid4())
def dt(d): return datetime.combine(d,time(8,0))
def bulk(db,model,rows):
    for i in range(0,len(rows),1000): db.execute(insert(model),rows[i:i+1000])

def quiet_history(rng,mu,scale):
    for _ in range(10000):
        x=np.round(mu+scale*rng.normal(size=60),6);s=baseline_stats(x)
        if not any(s['rule_counts'].values()) and np.max(np.abs(np.diff(x)))<=s['mr_ucl']: return x,s
    raise RuntimeError('Could not generate a signal-free demonstration fitting period')

def quiet_monitor(rng,s,n=90):
    for _ in range(10000):
        x=np.round(s['mean']+s['sigma']*rng.normal(size=n),6)
        if not any(len(v) for v in evaluate(x,s['mean'],s['sigma']).values()): return x
    raise RuntimeError('Could not generate a signal-free monitoring sequence')

def seed(db,anchor,allow_existing=False,*,_legacy_names=False):
    if db.query(Material.id).filter(Material.material_description==DESCRIPTION).first():
        raise ValueError('SQI demo already exists. No data changed.')
    if db.query(Supplier.id).filter(Supplier.supplier_code.like(P+'%')).first() or db.query(Material.id).filter(Material.material_code.like(P+'%')).first():
        raise ValueError('SQI demo already exists. No data changed. Use a new demo database for another date range.')
    if allow_existing and not _legacy_names:
        raise ValueError('Classic demo nomenclature requires a dedicated empty database; do not append to existing masters.')
    if not allow_existing and any(db.query(model.id).first() for model in (Supplier,Material,Receipt,QualityAttribute,Plant)):
        raise ValueError('Database already has master or receipt data. Use a separate demo database, or explicitly pass --allow-existing to append synthetic records.')
    start=anchor-timedelta(days=149); monitoring=start+timedelta(days=60); revision=monitoring+timedelta(days=30)
    rng=np.random.default_rng(20261210)
    plant,sms,store,group=(uid() for _ in range(4))
    bulk(db,Plant,[dict(id=plant,plant_code=P+'PLANT',plant_name='SQI DEMO Plant',active=True)])
    bulk(db,SmsLocation,[dict(id=sms,plant_id=plant,sms_code=P+'SMS',sms_name='SQI DEMO SMS',active=True)])
    bulk(db,StoreLocation,[dict(id=store,sms_id=sms,store_code=P+'STORE',store_name='SQI DEMO Store',active=True)])
    bulk(db,AttributeGroup,[dict(id=group,group_code=P+'CHEM',group_name='SQI Demo Chemical Composition',active=True)])
    suppliers={k:uid() for k in SUPPLIERS}; materials={k:uid() for k in GRADES}; attrs={k:uid() for k in ELEMENTS}
    bulk(db,Supplier,[dict(id=v,supplier_code=P+k,supplier_name=SUPPLIERS[k],active=True) for k,v in suppliers.items()])
    bulk(db,Material,[dict(id=v,material_code=P+k,material_name='SQI DEMO '+GRADES[k][0],material_description='Synthetic training grade, not a commercial specification',material_category='FERRO_ALLOY',active=True) for k,v in materials.items()])
    bulk(db,QualityAttribute,[dict(id=v,group_id=group,attribute_code=P+k,attribute_name=ELEMENTS[k]+' (SQI DEMO)',data_type='NUMERIC',uom='%',precision_scale=6,active=True) for k,v in attrs.items()])
    specs={}; sa={}; bounds={}; specrows=[]; sarows=[]; versionlogs=[]
    for g,(_,chem) in GRADES.items():
        # One grade revises its specification during monitoring. Others retain V1 for capability examples.
        versions=(1,2) if g=='FEMN-HC' else (1,)
        for ver in versions:
            sp=specs[g,ver]=uid(); effective=start-timedelta(days=1) if ver==1 else revision
            specrows.append(dict(id=sp,material_id=materials[g],version=f'V{ver}',status='APPROVED_HISTORY' if ver==1 and len(versions)==2 else 'APPROVED',effective_from=dt(effective),effective_to=dt(revision)-timedelta(seconds=1) if ver==1 and len(versions)==2 else datetime(2099,12,31),created_at=dt(effective),approved_at=dt(effective)))
            for seq,(el,(mu,scale,lo,hi)) in enumerate(chem.items(),1):
                if ver==2: hi=round(hi-(hi-mu)*.10,6)
                ident=sa[g,ver,el]=uid();bounds[g,ver,el]=(lo,hi)
                sarows.append(dict(id=ident,specification_id=sp,attribute_id=attrs[el],mandatory=True,lsl=lo,usl=hi,aim_value=mu,display_sequence=seq))
        if len(versions)==2:
            versionlogs.append(dict(id=uid(),material_id=materials[g],previous_specification_id=specs[g,1],new_specification_id=specs[g,2],previous_version='V1',new_version='V2',change_summary=json.dumps({'added':0,'modified':len(chem),'removed':0,'total_attributes':len(chem)}),changed_by='SQI DEMO',changed_at=dt(revision)))
    bulk(db,Specification,specrows);bulk(db,SpecificationAttribute,sarows);bulk(db,SpecificationVersionLog,versionlogs)
    receipts=[]; initial=[]; retests=[]; tests=[]; dispos=[]; scenarios=[]
    for sk in suppliers:
        for g,(_,chem) in GRADES.items():
            series={}
            for el,(mu,scale,_,_) in chem.items():
                key=sk,g,el; x,s=quiet_history(rng,mu,scale); y=quiet_monitor(rng,s)
                if key in CASES:
                    name,rules,tail=CASES[key]
                    if tail is None: y[10]=round(s['mean']+3.7*s['sigma'],6)
                    else: y[-len(tail):]=np.round(s['mean']+s['sigma']*np.array(tail),6)
                    if key==('C','FEMN-HC','C'): y[-1]=8.2  # demonstrable failure against V2
                    # For the early-only spike, confirm no latest-ending rule.
                    hits=evaluate(y,s['mean'],s['sigma'])
                    assert all(len(hits[k]) for k in rules.split(',')), (key,rules)
                    if tail is not None: assert all(89 in hits[k] for k in rules.split(',')), key
                    else: assert not any(89 in v for v in hits.values()),key
                    scenarios.append((sk,g,el,name,rules))
                state=SPECIAL_BASE.get(key)
                if state=='review': x=np.round(np.linspace(mu-scale*2,mu+scale*2,60),6)
                elif state=='zero': x=np.full(60,mu)
                elif state=='short': x=[None]*48+list(x[-12:]);y=[None]*82+list(y[-8:])
                elif state=='missing': x=[None]*60
                series[el]=list(x)+list(y)
            for i in range(150):
                d=start+timedelta(days=i); received=dt(d); ver=2 if g=='FEMN-HC' and d>=revision else 1
                rid,sid=uid(),uid(); index=len(receipts)+1; tag=f'{P}{sk}-{g}-{i+1:03d}' if _legacy_names else f'FA-RCV-{d:%Y%m%d}-{index:05d}'; values={el:seq[i] for el,seq in series.items() if seq[i] is not None}
                # Resampling scenario: first results are retained; final sample may pass.
                retest=sk=='C' and g=='FEMN-HC' and i>=120
                has_fail=any(not (bounds[g,ver,el][0]<=v<=bounds[g,ver,el][1]) for el,v in values.items())
                status='ACCEPTED' if retest or not has_fail else 'REJECTED'
                receipts.append(dict(id=rid,receipt_no=tag,plant_code=P+'PLANT',sms_code=P+'SMS',store_code=P+'STORE',plant_id=plant,sms_id=sms,store_id=store,material_id=materials[g],supplier_id=suppliers[sk],specification_id=specs[g,ver],supplier_batch_no=tag+'-SB' if _legacy_names else f'{SUPPLIER_NAMES[sk][0]}-{d:%y}-{index:04d}',internal_batch_no=tag+'-IB' if _legacy_names else f'IB-{d:%y%m}-{index:06d}',po_no=tag+'-PO' if _legacy_names else f'PO-{d:%Y}-{1000+index}',grn_no=tag+'-GRN' if _legacy_names else f'GRN-{d:%Y}-{index:06d}',vehicle_no=f'DEMO-{sk}-{i+1:03d}' if _legacy_names else f'KA-{10+index%36:02d}-AB-{1000+index:04d}',quantity=20,uom='MT',receipt_datetime=received,inspection_status=status,release_state='RELEASED' if status=='ACCEPTED' else 'REJECTED',remarks='Synthetic SQI training data'))
                initial.append(dict(id=sid,sample_no=tag+'-S1' if _legacy_names else f'FA-VJNR-{index:06d}',receipt_id=rid,sample_type='INITIAL',sample_status='RESULTS_APPROVED',sample_datetime=received+timedelta(hours=1),sampling_location='SQI DEMO Store',remarks='Synthetic initial sample'))
                def record(sample_id,vals,at):
                    for el,v in vals.items():
                        lo,hi=bounds[g,ver,el];tests.append(dict(id=uid(),sample_id=sample_id,specification_attribute_id=sa[g,ver,el],numeric_result=float(v),evaluation_status='PASS' if lo<=v<=hi else 'FAIL',result_status='APPROVED',entered_at=at))
                record(sid,values,received+timedelta(hours=2))
                if retest:
                    for n in range(1,3 if i==149 else 2):
                        rsid=uid();retests.append(dict(id=rsid,sample_no=tag+f'-R{n}' if _legacy_names else f'FA-VJNR-{index:06d}-R{n}',receipt_id=rid,parent_sample_id=sid,sample_type='RETEST',sample_status='RESULTS_APPROVED',sample_datetime=received+timedelta(hours=2+n),sampling_location='SQI DEMO Store',remarks='Synthetic resample; initial result retained'))
                        record(rsid,{el:round(mu+scale*rng.uniform(-.4,.4),6) for el,(mu,scale,_,_) in chem.items()},received+timedelta(hours=3+n))
                dispos.append(dict(id=uid(),receipt_id=rid,disposition=status,reason_text='Synthetic demo: accepted after retest' if retest else 'Synthetic demo disposition',decided_at=received+timedelta(hours=6)))
    # Synthetic training fixtures explicitly designate the last sample for released lots.
    # This is not a backfill of production or existing historical records.
    released_ids={r['id'] for r in receipts if r.get('release_state')=='RELEASED'}
    final_by_receipt={}
    for sample in initial+retests:
        if sample['receipt_id'] in released_ids:
            old=final_by_receipt.get(sample['receipt_id'])
            if not old or sample['sample_datetime']>old['sample_datetime']: final_by_receipt[sample['receipt_id']]=sample
    for sample in final_by_receipt.values():
        sample.update(is_final=True,finalized_by='synthetic-demo',finalized_at=sample['sample_datetime'])
    bulk(db,Receipt,receipts);bulk(db,Sample,initial);bulk(db,Sample,retests);bulk(db,TestResult,tests);bulk(db,Disposition,dispos)
    if not _legacy_names:
        normalize_demo_names(db,apply=True)
    db.commit()
    return dict(baseline_start=str(start),baseline_end=str(monitoring-timedelta(days=1)),monitoring_start=str(monitoring),monitoring_end=str(anchor),spec_revision=str(revision),suppliers=len(suppliers),grades=len(materials),elements=len(attrs),receipts=len(receipts),samples=len(initial)+len(retests),results=len(tests),scenarios=scenarios)

def main():
    p=ArgumentParser(description=__doc__);p.add_argument('--load',action='store_true',help='Confirm inserting synthetic training records');p.add_argument('--allow-existing',action='store_true',help='Explicitly allow appending demo records to a database with existing masters or receipts');p.add_argument('--end-date',type=date.fromisoformat,default=date.today()-timedelta(days=1),help='Last monitoring date (YYYY-MM-DD; default yesterday)');args=p.parse_args()
    if not args.load: p.error('Pass --load to confirm insertion. A dedicated demo database is recommended.')
    if args.end_date>=date.today(): p.error('--end-date must be before today')
    engine=get_engine();print('Target:',engine.url.render_as_string(hide_password=True))
    with Session(engine) as db:
        try:
            Base.metadata.create_all(engine)
            result=seed(db,args.end_date,args.allow_existing)
        except Exception as e:
            db.rollback();raise SystemExit('Demo load failed; data transaction rolled back: '+str(e)) from e
    print(json.dumps(result,indent=2)); print('No baselines pre-approved. Use Baseline Management with the fitting dates above, then monitor the later window.')

if __name__=='__main__':main()

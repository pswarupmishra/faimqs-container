"""Latest-observation checks for Alerts Dashboard using its shared saved policy."""
from collections import defaultdict
from datetime import datetime, timedelta
import numpy as np
from .sqi.engine import evaluate, RULES


def evaluate_series(rows, config, rules):
    if not rows:
        return {'status':'NO_DATA','reason':'No eligible approved numerical results','violations':[]}
    current=rows[-1]
    # Receipt timestamps define the configured time window. Never fit the tested observation.
    baseline=[r for r in rows[:-1] if r.date<=current.date]
    if config['window_type']=='LAST_DAYS':
        baseline=[r for r in baseline if r.date>=current.date-timedelta(days=config['window_n'])]
    elif config['window_type']=='LAST_SAMPLES': baseline=baseline[-config['window_n']:]
    result={'status':'INSUFFICIENT','reason':None,'violations':[],
            'baseline_n':len(baseline),'observed':float(current.value),
            'receipt_no':current.receipt_no,'sample_no':current.sample_no,'date':current.date,
            'baseline_start':baseline[0].date if baseline else None,'baseline_end':baseline[-1].date if baseline else None}
    if len(baseline)<config['minimum_samples']:
        return {**result,'reason':f"{len(baseline)} baseline observations; {config['minimum_samples']} required"}
    if len({r.material_identity for r in baseline+[current]})!=len(baseline)+1:
        return {**result,'status':'DEPENDENT','reason':'Repeated material identities: independence is not established'}
    values=np.asarray([float(r.value) for r in baseline],dtype=float)
    if not np.isfinite(values).all() or not np.isfinite(float(current.value)):
        return {**result,'status':'INVALID','reason':'Nonfinite result value'}
    center=float(values.mean()); sigma=float(np.abs(np.diff(values)).mean()/1.128)
    result.update(mean=center,sigma=sigma)
    if sigma<=0:
        return {**result,'status':'ZERO_VARIATION','reason':'Baseline has zero moving-range variation'}
    sequence=baseline+[current]; hits=evaluate([float(r.value) for r in sequence],center,sigma)
    violations=[]
    for code in RULES:
        rule=rules[code]
        if rule['enabled'] and len(hits[code]) and int(hits[code][-1])==len(sequence)-1:
            window=sequence[-RULES[code][0]:]
            violations.append({'rule':code,'severity':rule['severity'],'description':rule['description'],
                'values':[float(r.value) for r in window],
                'z_scores':[(float(r.value)-center)/sigma for r in window],
                'receipts':[r.receipt_no for r in window]})
    return {**result,'status':'VIOLATION' if violations else 'CLEAR','violations':violations}


def run_evaluation(db):
    from .alerts import get_baseline, get_rules
    from .models import Supplier, Material, QualityAttribute, Sample, Receipt
    from .sqi.data import extract
    config=get_baseline(db); catalog=get_rules(db); rules={r['id']:r for r in catalog['rules']}
    now=datetime.utcnow()
    suppliers=[sid for (sid,) in db.query(Supplier.id).filter(Supplier.active==True).all()]
    population={'FIRST':'FIRST','FINAL':'FINAL','LAST':'ALL','ALL':'ALL'}[config['sample_selection']]
    observations=extract(db,suppliers,datetime(1,1,1),now,population,context=False)
    if config['sample_selection']=='LAST':
        # Rank every sample before filtering approval, so an unapproved latest sample
        # cannot silently fall back to an older approved measurement.
        candidates=(db.query(Sample.id,Receipt.material_identity,Receipt.id,Receipt.resample_sequence,Sample.sample_datetime)
            .join(Receipt,Receipt.id==Sample.receipt_id)
            .filter(Receipt.supplier_id.in_(suppliers),Receipt.receipt_datetime<now)
            .order_by(Receipt.resample_sequence,Sample.sample_datetime,Sample.id).all())
        latest={}
        for row in candidates: latest[row.material_identity or row[2]]=row[0]
        observations=[r for r in observations if latest.get(r.material_identity)==r.sample_id]
    attributes={r.id:r for r in db.query(QualityAttribute).all()}
    groups=defaultdict(list)
    for r in observations: groups[(r.supplier_id,r.material_id,r.attribute_id)].append(r)
    checks=[]
    for (supplier_id,material_id,attribute_id),rows in groups.items():
        outcome=evaluate_series(rows,config,rules)
        if outcome['violations']:
            start=outcome['baseline_start'];end=outcome['baseline_end']
            baseline_ids={r.result_id for r in rows[:-1] if start<=r.date<=end}
            if config['window_type']=='LAST_SAMPLES':
                baseline_ids={r.result_id for r in rows[:-1][-config['window_n']:]}
            outcome['history']=[{'index':i,'receipt_id':r.receipt_id,'receipt_no':r.receipt_no,
                'sample_id':r.sample_id,'sample_no':r.sample_no,'sample_type':r.sample_type,'is_final':r.is_final,
                'material_identity':r.material_identity,'result_id':r.result_id,'date':r.date,
                'sample_date':r.sample_datetime,'value':float(r.value),'version':r.version,
                'lsl':float(r.lsl) if r.lsl is not None else None,
                'usl':float(r.usl) if r.usl is not None else None,
                'z':(float(r.value)-outcome['mean'])/outcome['sigma'],
                'in_baseline':r.result_id in baseline_ids} for i,r in enumerate(rows)]
            historical_hits=evaluate([float(r.value) for r in rows],outcome['mean'],outcome['sigma'])
            for violation in outcome['violations']:
                code=violation['rule'];width=RULES[code][0]
                violation['windows']=[{'start':int(i)-width+1,'end':int(i)} for i in historical_hits[code]]
        attribute=attributes[attribute_id]
        checks.append({'supplier_id':supplier_id,'material_id':material_id,'attribute_id':attribute_id,
            'attribute_code':attribute.attribute_code,'attribute_name':attribute.attribute_name,**outcome})
    return {'generated_at':now,'baseline':config,'rules':catalog['rules'],
            'scope':'Latest eligible observation per supplier, material and attribute; baseline excludes that observation',
            'checks':checks}

"""Latest-observation checks for Alerts Dashboard using its shared saved policy."""
from collections import defaultdict
from datetime import datetime, timedelta
import numpy as np
from .sqi.engine import evaluate, RULES


def evaluate_series(rows, config, rules):
    if not rows:
        return {'status':'NO_DATA','reason':'No eligible approved numerical results','violations':[]}
    current=rows[-1]
    # The selected timestamps define the configured time window. Never fit the tested observation.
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
    # Only a rule ending at the current point can fire. Keep the full baseline
    # for mean/sigma, then vectorize only the widest rule window.
    width = max(rule[0] for rule in RULES.values())
    sequence = baseline[-(width-1):] + [current]
    hits = evaluate(np.append(values[-(width-1):], float(current.value)), center, sigma)
    violations=[]
    for code in RULES:
        rule=rules[code]
        if rule['enabled'] and len(hits[code]) and int(hits[code][-1])==len(sequence)-1:
            window=sequence[-RULES[code][0]:]
            violations.append({'rule':code,'severity':rule['severity'],'description':rule['description'],
                'values':[float(r.value) for r in window],
                'z_scores':[(float(r.value)-center)/sigma for r in window],
                'receipts':[r.receipt_no for r in window]})
    evidence=[{'value':float(r.value),'z':(float(r.value)-center)/sigma,'receipt_no':r.receipt_no,'sample_no':r.sample_no} for r in sequence[-15:]]
    return {**result,'status':'VIOLATION' if violations else 'CLEAR','violations':violations,'evidence':evidence}


def run_evaluation(db, *, location_scope=None, cohort_receipt_ids=None, include_history=True):
    from .alerts import get_baseline, get_rules
    from .models import Supplier, Material, QualityAttribute, Sample, Receipt
    from .sqi.data import extract
    config=get_baseline(db); catalog=get_rules(db); rules={r['id']:r for r in catalog['rules']}
    now=datetime.utcnow()
    suppliers=[sid for (sid,) in db.query(Supplier.id).filter(Supplier.active==True).all()]
    population={'FIRST':'FIRST','FINAL':'FINAL','LAST':'ALL','ALL':'ALL'}[config['sample_selection']]
    basis=config.get('date_basis','mr') if config.get('window_type')=='LAST_DAYS' else 'legacy'
    observations=extract(db,suppliers,datetime(1,1,1),now,population,context=False,date_basis=basis,compact=not include_history)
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
    for r in observations:
        location = location_scope.get(r.receipt_id) if location_scope is not None else None
        if location_scope is not None and location is None: continue
        groups[(location,r.supplier_id,r.material_id,r.attribute_id)].append(r)
    checks=[]
    # Stable series order across the full and per-sample projections. Locations
    # sharing a series retain chronological first appearance.
    for location,supplier_id,material_id,attribute_id in sorted(groups, key=lambda key:key[1:]):
        rows=groups[(location,supplier_id,material_id,attribute_id)]
        if cohort_receipt_ids is not None:
            eligible=[i for i,r in enumerate(rows) if r.receipt_id in cohort_receipt_ids]
            if not eligible: continue
            # Home selects the tested cohort; the saved baseline can use prior history.
            rows=rows[:eligible[-1]+1]
        outcome=evaluate_series(rows,config,rules)
        if include_history and outcome['violations']:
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
        checks.append({'location_id':location,'supplier_id':supplier_id,'material_id':material_id,'attribute_id':attribute_id,
            'attribute_code':attribute.attribute_code,'attribute_name':attribute.attribute_name,**outcome})
    return {'generated_at':now,'baseline':config,'rules':catalog['rules'],
            'scope':'Latest eligible observation per supplier, material and attribute; baseline excludes that observation',
            'checks':checks}


def location_criticality(db, start, end, date_basis="mr"):
    """Same rule engine and saved policy, independently scoped per Home location."""
    from .models import Receipt, Material, Supplier
    from .performance import projected_rows
    query=db.query(Receipt.id,Receipt.material_identity,Receipt.resample_sequence,Receipt.receipt_datetime,
                   Receipt.plant_id,Receipt.sms_id,Receipt.store_id,Receipt.material_id)
    rows=projected_rows(query) if db.get_bind().dialect.name == "postgresql" else query.all()
    cohort={r.material_identity for r in rows if r.resample_sequence==0 and start<=r.receipt_datetime<end}
    if date_basis != 'mr':
        from .date_scope import date_scope
        cohort={identity for identity, in db.query(Receipt.material_identity).filter(
            Receipt.resample_sequence==0,
            *date_scope(start.date(),(end-timedelta(days=1)).date(),date_basis,Receipt,lifecycle=True))}
    scope={r.id:r.store_id for r in rows if r.plant_id and r.sms_id and r.store_id}
    ids={r.id for r in rows if r.material_identity in cohort}
    result=run_evaluation(db,location_scope=scope,cohort_receipt_ids=ids,include_history=False)
    materials={m.id:m for m in db.query(Material).all()}
    suppliers={s.id:s for s in db.query(Supplier).all()}
    locations={}
    for r in rows:
        if r.id in ids and r.id in scope:
            locations.setdefault(r.store_id,{'materials':set(),'affected':set(),'classification':{},1:set(),2:set(),3:set()})['materials'].add(r.material_id)
            material=materials.get(r.material_id)
            locations[r.store_id]['classification'].setdefault(r.material_id,{'id':r.material_id,'code':material.material_code if material else '', 'name':material.material_name if material else r.material_id,'severities':set(),'checks':[],'evaluated':False})
    for check in result['checks']:
        loc=locations.get(check['location_id'])
        if loc is None: continue
        material=materials.get(check['material_id'])
        supplier=suppliers.get(check['supplier_id'])
        item=loc['classification'].setdefault(check['material_id'],{'id':check['material_id'],
            'code':material.material_code if material else '', 'name':material.material_name if material else check['material_id'],
            'severities':set(),'checks':[]})
        item['evaluated']=True
        if check['violations']:
            item['checks'].append({'supplier':supplier.supplier_name if supplier else check['supplier_id'],
                'attribute':check['attribute_code']+' · '+check['attribute_name'],
                'receipt_no':check.get('receipt_no'),'sample_no':check.get('sample_no'),
                'mean':check.get('mean'),'sigma':check.get('sigma'),'evidence':check.get('evidence',[]),
                'violations':[{'rule':v['rule'],'severity':v['severity'],'description':v['description'],'values':v.get('values',[]),'z_scores':v.get('z_scores',[])} for v in check['violations']]})
        for violation in check['violations']:
            item['severities'].add(violation['severity'])
            loc[violation['severity']].add(check['material_id']);loc['affected'].add(check['material_id'])
    return {key:{'materials':len(v['materials']),'affected':len(v['affected']),
                 'critical':len(v[3]),'warning':len(v[2]),'watch':len(v[1]),
                 'evaluated_at':result['generated_at'],'baseline':result['baseline'],
                 'classification':[{**item,'severities':sorted(item['severities'],reverse=True)} for item in sorted(v['classification'].values(),key=lambda x:x['name'])]} for key,v in locations.items()}

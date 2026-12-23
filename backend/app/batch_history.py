"""Historical batch comparisons independent of the receipt search page."""
from datetime import timedelta
from statistics import mean, pstdev
from collections import defaultdict
from sqlalchemy.orm import joinedload
from .alerts import get_baseline
from .models import Receipt, Sample, SpecificationAttribute, TestResult


def reference(receipt, fields):
    parts = [str(getattr(receipt, field, None) or "").strip() for field in fields]
    return " | ".join(parts) if all(parts) else f"Receipt {receipt.receipt_no}"


def limits(spec):
    return {key: float(value) if value is not None else None for key, value in
            [('lsl', spec.lsl), ('aim', spec.aim_value), ('usl', spec.usl)]}


def statistics(points, spec, minimum):
    values = [p['value'] for p in points]
    center = mean(values) if values else None
    sigma = pstdev(values) if len(values) >= minimum else None
    distances = []
    if sigma:
        if spec['usl'] is not None:
            distances.append(spec['usl'] - center)
        if spec['lsl'] is not None:
            distances.append(center - spec['lsl'])
    return dict(count=len(values), mean=center, sigma=sigma,
                minimum=min(values, default=None), maximum=max(values, default=None),
                lcl=center-3*sigma if sigma else None, ucl=center+3*sigma if sigma else None,
                cpk=min(distances)/(3*sigma) if distances else None)


def history(db, target, fields, policy, mode):
    config = get_baseline(db) if mode == 'saved' else dict(
        window_type='LAST_SAMPLES', window_n=30, minimum_samples=25, sample_selection='FINAL', date_basis='mr')
    selection = config['sample_selection']
    cutoff = target.receipt_datetime
    specs = db.query(SpecificationAttribute).options(joinedload(SpecificationAttribute.attribute)).filter_by(
        specification_id=target.specification_id).order_by(SpecificationAttribute.display_sequence).all()
    series = {}
    for spec in specs:
        attr = spec.attribute
        if attr.data_type == 'NUMERIC':
            series[attr.id] = dict(attribute_id=attr.id, code=attr.attribute_code, name=attr.attribute_name,
                                   uom=attr.uom, spec=limits(spec), version=target.specification.version,
                                   baseline=config, cutoff=cutoff, receipt=target.receipt_no, points=[], selected=None)

    # Never use the search text or the search page limit to determine the baseline.
    receipts = db.query(Receipt).options(joinedload(Receipt.specification)).filter_by(
        supplier_id=target.supplier_id, material_id=target.material_id, plant_id=target.plant_id,
        sms_id=target.sms_id, store_id=target.store_id).filter(Receipt.receipt_datetime <= cutoff).all()
    by_id = {r.id:r for r in receipts}
    original = {r.material_identity:r.receipt_datetime for r in receipts if r.material_identity and not r.resample_sequence}
    candidates = defaultdict(list)
    selected = max(target.samples, key=lambda s:(s.sample_datetime,s.id), default=None)
    for sample in db.query(Sample).filter(Sample.receipt_id.in_(by_id), Sample.sample_datetime < cutoff):
        r = by_id[sample.receipt_id]
        if r.receipt_datetime >= cutoff or (target.material_identity and r.material_identity == target.material_identity):
            continue
        if selection == 'FIRST' and (r.resample_sequence or sample.parent_sample_id or sample.sample_type != 'INITIAL'):
            continue
        if selection == 'FINAL' and not sample.is_final:
            continue
        candidates[r.material_identity or r.id].append(sample)

    # Select the sample before checking approval so an older result cannot replace an unapproved last sample.
    samples = {}
    for group in candidates.values():
        group.sort(key=lambda s:(by_id[s.receipt_id].resample_sequence,s.sample_datetime,s.id))
        for s in (group if selection=='ALL' else group[:1] if selection=='FIRST' else group[-1:]):
            if s.sample_status == 'RESULTS_APPROVED':
                samples[s.id] = s
    if selected:
        samples[selected.id] = selected
    groups = defaultdict(list)
    results = db.query(TestResult).options(joinedload(TestResult.specification_attribute)).filter(
        TestResult.sample_id.in_(samples), TestResult.numeric_result.isnot(None), TestResult.result_status=='APPROVED')
    for result in results:
        sample = samples[result.sample_id]
        receipt = by_id[sample.receipt_id]
        spec = result.specification_attribute
        item = series.get(spec.attribute_id)
        if not item or spec.specification_id != receipt.specification_id or sample.sample_status!='RESULTS_APPROVED':
            continue
        entered = result.entered_at or sample.sample_datetime
        if sample != selected:
            if entered >= cutoff:
                continue
            if config['window_type']=='LAST_DAYS':
                clock = {'mr':original.get(receipt.material_identity,receipt.receipt_datetime),
                         'sample':sample.sample_datetime,'event':entered}[config['date_basis']]
                if clock < cutoff-timedelta(days=config['window_n']) or clock >= cutoff:
                    continue
        point = {k:getattr(receipt,k) for k in ('receipt_no','supplier_batch_no','internal_batch_no','po_no',
                 'grn_no','vehicle_no','material_identity','resample_sequence')}
        point.update(**limits(spec), reference_id=reference(receipt,fields), receipt_id=receipt.id,
                     supplier_code=target.supplier.supplier_code, supplier_name=target.supplier.supplier_name,
                     material_code=target.material.material_code, material_name=target.material.material_name,
                     specification_version=receipt.specification.version, sample_no=sample.sample_no,
                     date=entered, value=float(result.numeric_result), status=result.evaluation_status,
                     is_final=sample.is_final, source_count=1, selected=sample==selected)
        if sample == selected:
            item['selected'] = point
        else:
            groups[spec.attribute_id,point['reference_id']].append(point)

    order = lambda p:(p['date'],p['receipt_id'],p['sample_no'])
    for (attr,_), group in groups.items():
        group.sort(key=order)
        if policy == 'ALL':
            series[attr]['points'].extend(group)
        else:
            point = dict(group[-1],source_count=len(group))
            if policy == 'MEAN' and len(group)>1:
                point.update(value=mean(p['value'] for p in group),status='MEAN',sample_no='—',receipt_no='Multiple results')
            series[attr]['points'].append(point)
    for item in series.values():
        points = sorted(item['points'],key=order)
        if config['window_type']=='LAST_SAMPLES':
            points = points[-config['window_n']:]
        item['stats'] = statistics(points,item['spec'],config['minimum_samples'])
        item['points'] = points
    return list(series.values())

"""Receipt workflow history. Write events in the same transaction as the action."""
import json
from datetime import datetime, timezone
from .models import ReceiptWorkflowLog, TestResult, Disposition

STAGES = (
    'Receipt created', 'Submitted for sampling', 'Sample created',
    'Sample collected', 'Sent to laboratory', 'Received at laboratory',
    'Testing started', 'Lab results saved', 'Lab results submitted',
    'Lab results approved', 'Quality disposition',
)
SAMPLE_RANK = {'CREATED':3, 'COLLECTED':4, 'SENT_TO_LAB':5,
               'RECEIVED_AT_LAB':6, 'TESTING':7, 'RESULTS_SUBMITTED':9,
               'RESULTS_APPROVED':10}
FINAL = {'ACCEPTED','ACCEPTED_WITH_DEVIATION','CONDITIONALLY_ACCEPTED','ON_HOLD','REJECTED'}


def value_text(value):
    if value is None: return None
    if isinstance(value, datetime): return value.isoformat(sep=' ')
    return str(value)


def change(field, before, after):
    return {'field':field, 'before':value_text(before), 'after':value_text(after)}


def record(db, receipt_id, stage, changes, request=None, sample=None):
    actor = getattr(request.state, 'user', None) if request is not None else None
    db.add(ReceiptWorkflowLog(receipt_id=receipt_id, stage=stage,
        sample_id=sample.id if sample else None, sample_no=sample.sample_no if sample else None,
        username=actor.username if actor else None,
        display_name=actor.display_name if actor else None,
        changes_json=json.dumps(changes, ensure_ascii=False)))


def receipt_changes(r):
    return [change(label, None, val) for label,val in (
        ('Material ID', r.material_identity), ('Sampling sequence', r.resample_sequence), ('Resampling source receipt ID', r.resample_of_id),
        ('Material', f'{r.material.material_code} · {r.material.material_name}'),
        ('Supplier', f'{r.supplier.supplier_code} · {r.supplier.supplier_name}'),
        ('Internal batch', r.internal_batch_no), ('Supplier batch', r.supplier_batch_no),
        ('PO number', r.po_no), ('GRN number', r.grn_no), ('Vehicle number', r.vehicle_no),
        ('Quantity', f'{r.quantity} {r.uom}'), ('Receipt date', r.receipt_datetime),
        ('Location', ' / '.join(x for x in (r.plant_code,r.sms_code,r.store_code) if x)),
        ('Specification', r.specification.version), ('Remarks', r.remarks),
        ('Inspection status', r.inspection_status), ('Release state', r.release_state),
    ) if val is not None]


def utc_iso(dt):
    return dt.replace(tzinfo=timezone.utc).isoformat() if dt and dt.tzinfo is None else dt.isoformat() if dt else None


def history(db, r):
    """Stage-order checklist with actual events; legacy completion is explicitly inferred."""
    logs = db.query(ReceiptWorkflowLog).filter_by(receipt_id=r.id).order_by(
        ReceiptWorkflowLog.changed_at, ReceiptWorkflowLog.id).all()
    buckets = {}
    for log in logs:
        buckets.setdefault((log.stage,log.sample_id), []).append(log)
    results = db.query(TestResult).join(TestResult.sample).filter_by(receipt_id=r.id).all()
    by_sample = {}
    for result in results: by_sample.setdefault(result.sample_id, []).append(result)
    dispositions = db.query(Disposition).filter_by(receipt_id=r.id).order_by(Disposition.decided_at,Disposition.id).all()
    rows = []
    def stage_row(stage, complete, sample=None, legacy_changes=None, known_date=None, date_label=None):
        entries = buckets.pop((stage,sample.id if sample else None), [])
        common = {'stage_order':stage,'stage':STAGES[stage-1], 'sample_no':sample.sample_no if sample else None}
        if entries:
            for log in entries:
                rows.append({**common,'id':log.id,'completed':True,'source':'recorded',
                    'changes':json.loads(log.changes_json),'username':log.username,'user':log.display_name,
                    'changed_at':utc_iso(log.changed_at),'date_label':None})
        else:
            rows.append({**common,'id':f'{stage}-{sample.id if sample else "receipt"}',
                'completed':bool(complete),'source':'historical' if complete else 'pending',
                'changes':legacy_changes or [] if complete else [],'username':None,'user':None,
                'changed_at':utc_iso(known_date) if complete else None,'date_label':date_label if complete else None})
    # Receipt timestamp is transaction time, not necessarily the creation action time.
    stage_row(1,True,legacy_changes=[change('Recorded material',None,r.material.material_name)],known_date=r.receipt_datetime,date_label='Receipt date')
    stage_row(2,r.inspection_status not in (None,'DRAFT') or bool(r.samples))
    samples=sorted(r.samples,key=lambda s:(s.sample_datetime or datetime.min,s.id)) or [None]
    for stage in range(3,11):
        for sample in samples:
            rank=SAMPLE_RANK.get(sample.sample_status,0) if sample else 0
            sample_results=by_sample.get(sample.id,[]) if sample else []
            complete=rank>=stage if stage!=8 else bool(sample_results)
            legacy_changes=None
            date=None
            date_label=None
            if sample and stage==3:
                legacy_changes=[change('Recorded sample',None,sample.sample_no)]
                date=sample.sample_datetime; date_label='Sample date'
            if stage==8 and sample_results:
                legacy_changes=[change(f'Recorded {x.specification_attribute.attribute.attribute_code}',None,x.numeric_result if x.numeric_result is not None else x.text_result) for x in sample_results]
                date=max((x.entered_at for x in sample_results if x.entered_at),default=None); date_label='Latest stored entry date'
            stage_row(stage,complete,sample,legacy_changes,date,date_label)
    last=dispositions[-1] if dispositions else None
    stage_row(11,bool(last) or r.inspection_status in FINAL,
        legacy_changes=[change('Recorded disposition',None,last.disposition if last else r.inspection_status),change('Recorded release state',None,r.release_state)]+([change('Reason',None,last.reason_text)] if last and last.reason_text else []),
        known_date=last.decided_at if last else None,date_label='Decision date')
    # Preserve any logged sample reference no longer in the current relationship.
    for (stage,_),entries in buckets.items():
        for log in entries:
            rows.append({'stage_order':stage,'stage':STAGES[stage-1],'sample_no':log.sample_no,'id':log.id,'completed':True,'source':'recorded','changes':json.loads(log.changes_json),'username':log.username,'user':log.display_name,'changed_at':utc_iso(log.changed_at),'date_label':None})
    return sorted(rows,key=lambda row:(row['stage_order'],row['changed_at'] or '',row['id']))


def material_audit(db, receipt):
    """Immutable recorded actions in receipt-chain order, then actual event time."""
    from .models import Receipt
    chain=db.query(Receipt).filter(Receipt.material_identity==receipt.material_identity).order_by(Receipt.resample_sequence,Receipt.receipt_datetime,Receipt.id).all()
    if not receipt.material_identity: chain=[receipt]
    groups=[]
    for item in chain:
        logs=db.query(ReceiptWorkflowLog).filter_by(receipt_id=item.id).order_by(ReceiptWorkflowLog.changed_at,ReceiptWorkflowLog.id).all()
        events=[]
        for log in logs:
            changes=json.loads(log.changes_json)
            name='Sample marked final' if any(c['field']=='Final sample' for c in changes) else STAGES[log.stage-1]
            events.append({'id':log.id,'action':name,'stage_order':log.stage,'sample_id':log.sample_id,'sample_no':log.sample_no,
                'username':log.username,'user':log.display_name,'changed_at':utc_iso(log.changed_at),'changes':changes})
        groups.append({'receipt_id':item.id,'receipt_no':item.receipt_no,'sequence':item.resample_sequence,
            'status':item.inspection_status,'release_state':item.release_state,
            'samples':[{'id':sample.id,'sample_no':sample.sample_no,'sample_type':sample.sample_type,'status':sample.sample_status,'is_final':sample.is_final} for sample in sorted(item.samples,key=lambda sample:(sample.sample_datetime,sample.id))],
            'events':events,'historical':[row for row in history(db,item) if row['source']=='historical' and row['completed']]})
    return groups

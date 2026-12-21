"""Read-only workflow events, filtered by the event's IST calendar day."""
import json
from datetime import date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import String, case, cast, func, select, tuple_
from sqlalchemy.dialects.postgresql import JSONB, JSONPATH
from sqlalchemy.orm import aliased

from .models import Receipt, ReceiptWorkflowLog as Log, Sample, Supplier, Specification, Disposition
from .date_scope import DateBasis, within
from .report_scope import receipt_scope
from .workflow_log import STAGES, utc_iso

PAGE_SIZE = 50
IST_OFFSET = timedelta(hours=5, minutes=30)


def filter_columns(db, original):
    postgres = db.get_bind().dialect.name == 'postgresql'

    def change(field):
        if postgres:
            path = cast(f'$[*] ? (@.field == "{field}")', JSONPATH)
            item = func.jsonb_path_query_first(cast(Log.changes_json, JSONB), path)
            return item.op('->>', return_type=String)('after')
        items = func.json_each(Log.changes_json).table_valued('value')
        return (select(func.json_extract(items.c.value, '$.after'))
                .where(func.json_extract(items.c.value, '$.field') == field)
                .limit(1).scalar_subquery())

    timestamp = (func.to_char(Log.changed_at + IST_OFFSET, 'YYYY-MM-DD HH24:MI:SS') if postgres else
                 func.strftime('%Y-%m-%d %H:%M:%S', Log.changed_at, '+330 minutes'))
    sample_status = func.coalesce(change('Sample status'), case((Log.stage == 3, 'CREATED')))
    action = case((change('Final sample').is_not(None), 'Sample marked final'),
                  else_=case(dict(enumerate(STAGES, 1)), value=Log.stage))
    return {
        'mr': Receipt.material_identity, 'receipt': Receipt.receipt_no,
        'sample': func.coalesce(func.nullif(Log.sample_no, ''), Log.sample_id),
        'final_sample': case((Sample.is_final, 'Y'), else_='N'),
        'sequence': cast(Receipt.resample_sequence, String),
        'action': action, 'disposition': func.replace(change('Inspection status'), '_', ' '),
        'sample_status': func.replace(sample_status, '_', ' '), 'changed_at': timestamp,
        'user': func.coalesce(func.nullif(Log.username, ''), Log.display_name),
    }


def filter_events(db, events, original, filters, options_for, search):
    columns = filter_columns(db, original)
    if (set(filters) | ({options_for} if options_for else set())) - columns.keys():
        raise HTTPException(422, 'Unknown iLog column')
    if 'final_sample' in filters or options_for == 'final_sample':
        events = events.outerjoin(Sample, Sample.id == Log.sample_id)
    for key, values in filters.items():
        if key == options_for:
            continue
        field = func.coalesce(columns[key], '')
        if isinstance(values, str):
            events = events.filter(func.lower(field).contains(values.lower(), autoescape=True))
        else:
            events = events.filter(field.in_(values))
    if options_for:
        field = func.coalesce(columns[options_for], '')
        if search:
            events = events.filter(func.lower(field).contains(search.lower(), autoescape=True))
        options = events.with_entities(field).distinct().order_by(field).limit(101).all()
        return dict(values=[v for v, in options[:100]], more=len(options) > 100)
    return events


def read_ilog(db, date_from: date | None, date_to: date | None, page: int, pivot: bool = False,
              filters=None, options_for=None, search="", store_ids=None, date_basis: DateBasis="mr"):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "From date must be on or before To date.")
    events = db.query(Log).select_from(Log)
    original = aliased(Receipt)
    events = (events.join(Receipt, Receipt.id == Log.receipt_id)
              .outerjoin(original, (original.material_identity == Receipt.material_identity)
                         & (original.resample_sequence == 0)))
    events = events.filter(*receipt_scope(store_ids, receipt=original))
    if date_from or date_to:
        if date_basis == 'sample':
            samples = select(Sample.id, Sample.receipt_id).where(
                *within(Sample.sample_datetime,date_from,date_to,date_basis)).subquery()
            events = events.filter(Log.sample_id.in_(select(samples.c.id)) |
                (Log.sample_id.is_(None) & Log.receipt_id.in_(select(samples.c.receipt_id))))
        else:
            field = Log.changed_at if date_basis == 'event' else original.receipt_datetime
            events = events.filter(*within(field,date_from,date_to,date_basis))
    if filters or options_for:
        events = filter_events(db, events, original, filters or {}, options_for, search)
        if options_for:
            return events
    offset = (page - 1) * PAGE_SIZE
    if pivot:
        # Page whole MR families, keeping the date predicate on their events too.
        families = (events.with_entities(Receipt.material_identity)
                    .distinct().order_by(Receipt.material_identity)
                    .offset(offset).limit(PAGE_SIZE + 1).all())
        has_next = len(families) > PAGE_SIZE
        events = events.filter(Receipt.material_identity.in_([identity for identity, in families[:PAGE_SIZE]]))

    sample_key = func.coalesce(func.nullif(Log.sample_no, ''), Log.sample_id)
    group = case((sample_key.is_not(None), 1), (Log.stage == 11, 2), else_=0)
    window = events.with_entities(Log.id, Receipt.receipt_no.label("receipt"),
                                  Receipt.resample_sequence, Receipt.inspection_status, Receipt.material_identity.label("mr"),
                                  group.label("event_group"), sample_key.label("sample_key"), Log.changed_at)
    if not pivot:
        window = (window.order_by(Receipt.material_identity, Log.changed_at, Receipt.receipt_no, group, sample_key, Log.id)
                  .offset(offset).limit(PAGE_SIZE + 1))
    window = window.subquery()
    # Fetch the audit payload and final flag only for this page.
    w = window.c
    records = (db.query(Log, w.receipt, w.resample_sequence, w.mr, Sample.is_final, w.inspection_status)
               .select_from(window).join(Log, Log.id == w.id)
               .outerjoin(Sample, Sample.id == Log.sample_id)
               .order_by(w.mr, w.changed_at, w.receipt, w.event_group, w.sample_key, w.id).all())
    if not pivot:
        has_next = len(records) > PAGE_SIZE
        # Use the lookahead row to distinguish a page break from an MR change.
        ends_group = has_next and records[PAGE_SIZE-1].mr != records[PAGE_SIZE].mr
        records = records[:PAGE_SIZE]
    rows = []
    for log, receipt, sequence, mr, is_final, current_status in records:
        changes = {item['field']: item['after'] for item in json.loads(log.changes_json)}
        action = 'Sample marked final' if 'Final sample' in changes else STAGES[log.stage-1]
        rows.append(dict(id=log.id, mr=mr, receipt=receipt, sample=log.sample_no or log.sample_id,
                         final_sample='Y' if is_final else 'N', final_sample_status=current_status if is_final else None,
                         sequence=sequence, action=action, disposition=changes.get('Inspection status'),
                         sample_status=changes.get('Sample status', 'CREATED' if log.stage == 3 else None),
                         changed_at=utc_iso(log.changed_at), user=log.username or log.display_name))
    result = dict(rows=rows, has_next=has_next)
    if pivot:
        result["columns"] = [*STAGES, "Sample marked final"]
    else:
        result["ends_group"] = ends_group
    return result


def mr_network(db, mr, store_ids=None):
    """Return the complete receipt family independently of event pagination."""
    originals = db.query(
        Receipt.receipt_no, Receipt.receipt_datetime, Receipt.material_identity,
        Receipt.supplier_id, Receipt.material_id, Receipt.plant_id, Receipt.plant_code,
        Receipt.sms_id, Receipt.sms_code, Receipt.store_id, Receipt.store_code,
        Supplier.supplier_name, Supplier.supplier_code
    ).outerjoin(Supplier, Supplier.id == Receipt.supplier_id).filter(
        Receipt.resample_sequence == 0, *receipt_scope(store_ids, receipt=Receipt))
    original = originals.filter(Receipt.material_identity == mr).first()
    if not original:
        raise HTTPException(404, "MID unavailable in this location.")

    peers = originals.filter(Receipt.supplier_id == original.supplier_id,
                             Receipt.material_id == original.material_id)
    for level in ('plant', 'sms', 'store'):
        key = level + '_id'
        peers = peers.filter(getattr(Receipt, key) == getattr(original, key))
        if getattr(original, key) is None:
            code = level + '_code'
            peers = peers.filter(getattr(Receipt, code) == getattr(original, code))

    before, after = [], []
    if original.receipt_datetime:
        order = (Receipt.receipt_datetime, Receipt.receipt_no)
        anchor = (original.receipt_datetime, original.receipt_no)
        before = peers.filter(tuple_(*order) < anchor).order_by(
            *(field.desc() for field in order)).limit(3).all()[::-1]
        after = peers.filter(tuple_(*order) > anchor).order_by(*order).limit(3).all()

    families = {r.material_identity: {} for r in [*before, original, *after]}
    rows = (db.query(Receipt.material_identity, Receipt.id, Receipt.receipt_no,
                     Receipt.resample_sequence, Receipt.inspection_status, Sample.id.label("sample_id"), Sample.sample_no, Sample.is_final)
            .outerjoin(Sample, Sample.receipt_id == Receipt.id)
            .filter(Receipt.material_identity.in_(families.keys()))
            .order_by(Receipt.resample_sequence, Receipt.id, Sample.sample_datetime, Sample.id))
    for receipt in rows:
        node = families[receipt.material_identity].setdefault(receipt.id, dict(
            receipt=receipt.receipt_no, sequence=receipt.resample_sequence,
            disposition=receipt.inspection_status, samples=[]))
        if receipt.sample_no:
            node['samples'].append(dict(id=receipt.sample_id, sample=receipt.sample_no, final=bool(receipt.is_final)))

    def branch(row):
        return dict(mr=row.material_identity,
                    receipt_date=row.receipt_datetime.date().isoformat() if row.receipt_datetime else None,
                    receipts=list(families[row.material_identity].values()))

    return dict(supplier=dict(name=original.supplier_name, code=original.supplier_code),
                **branch(original), before=[branch(r) for r in before], after=[branch(r) for r in after])


def comparison_metadata(db, sample):
    version = db.query(Specification.version).join(
        Receipt, Receipt.specification_id == Specification.id
    ).filter(Receipt.id == sample.receipt_id).scalar()
    event = db.query(Log).filter(
        Log.receipt_id == sample.receipt_id, Log.sample_id == sample.id, Log.stage == 7
    ).order_by(Log.changed_at.desc(), Log.id.desc()).first()
    decision = db.query(Disposition.reason_text).filter(
        Disposition.receipt_id == sample.receipt_id
    ).order_by(Disposition.decided_at.desc(), Disposition.id.desc()).first()
    remark = (decision.reason_text or "").strip() if decision else None
    return dict(version=version, disposition_remark=remark or None, tested_by=(event.display_name or event.username) if event else None,
                tested_at=utc_iso(event.changed_at) if event else None)

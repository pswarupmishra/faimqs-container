"""Stable business identity for one incoming lot; resampling has its own receipt UUID."""
import hashlib
import json
from sqlalchemy import inspect, text

IDENTITY_FIELDS = ('plant_id','sms_id','store_id','material_id','supplier_id',
                   'supplier_batch_no','internal_batch_no','po_no','grn_no','vehicle_no')

def identity(values):
    def norm(key):
        value = values.get(key)
        if not value and key in ('plant_id','sms_id','store_id'):
            value = values.get(key.replace('_id','_code'))
        return str(value or '').strip().upper()
    return 'MID-' + hashlib.sha256(json.dumps([norm(k) for k in IDENTITY_FIELDS], separators=(',',':'), ensure_ascii=False).encode()).hexdigest()[:32].upper()

def identity_default(context):
    return identity(context.get_current_parameters())

def ensure_receipt_identity_schema(engine):
    """Additive PostgreSQL upgrade, including deterministic legacy sequence assignment."""
    with engine.begin() as conn:
        if conn.dialect.name == 'postgresql':
            conn.execute(text('LOCK TABLE receipts IN ACCESS EXCLUSIVE MODE'))
        columns = {c['name'] for c in inspect(conn).get_columns('receipts')}
        for name, ddl in [('material_identity','VARCHAR'),('resample_sequence','INTEGER DEFAULT 0'),('resample_of_id','VARCHAR')]:
            if name not in columns:
                conn.execute(text(f'ALTER TABLE receipts ADD COLUMN {name} {ddl}'))
        # Only legacy/missing identities are backfilled. Preserve previously assigned sequences.
        rows = conn.execute(text('SELECT id, plant_id, sms_id, store_id, plant_code, sms_code, store_code, material_id, supplier_id, supplier_batch_no, internal_batch_no, po_no, grn_no, vehicle_no, material_identity, resample_sequence FROM receipts WHERE material_identity IS NULL ORDER BY receipt_datetime, id')).mappings().all()
        if rows:
            maxima = dict(conn.execute(text('SELECT material_identity, MAX(resample_sequence) FROM receipts WHERE material_identity IS NOT NULL GROUP BY material_identity')).all())
            updates=[]
            for row in rows:
                key=identity(row); seq=(maxima.get(key) if maxima.get(key) is not None else -1)+1; maxima[key]=seq
                updates.append({'key':key,'seq':seq,'rid':row['id']})
            conn.execute(text('UPDATE receipts SET material_identity=:key, resample_sequence=:seq WHERE id=:rid'),updates)
        if conn.dialect.name == 'postgresql' and rows:
            conn.execute(text('ALTER TABLE receipts ALTER COLUMN material_identity SET NOT NULL'))
            conn.execute(text('ALTER TABLE receipts ALTER COLUMN resample_sequence SET NOT NULL'))
        conn.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS uq_receipt_identity_sequence ON receipts (material_identity,resample_sequence)'))


def ensure_final_sample_schema(engine):
    """Add explicit final designation without inferring or changing historical samples."""
    with engine.begin() as conn:
        columns={c['name'] for c in inspect(conn).get_columns('samples')}
        for name,ddl in [('is_final','BOOLEAN NOT NULL DEFAULT FALSE'),('finalized_at','TIMESTAMP'),('finalized_by','VARCHAR')]:
            if name not in columns:
                conn.execute(text(f'ALTER TABLE samples ADD COLUMN {name} {ddl}'))

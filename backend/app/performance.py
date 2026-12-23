"""Additive indexes for both existing and newly provisioned PostgreSQL databases."""
import logging

from sqlalchemy.exc import SQLAlchemyError

log = logging.getLogger(__name__)

# The MID/sequence and result/sample uniqueness constraints already cover those joins.
INDEXES = {
    "ix_perf_samples_receipt": "samples (receipt_id, sample_type) INCLUDE (is_final)",
    "ix_perf_samples_clock": "samples (sample_datetime, receipt_id)",
    "ix_perf_receipts_clock": "receipts (receipt_datetime DESC, id DESC)",
    "ix_perf_receipts_state_clock": "receipts (release_state, receipt_datetime DESC, id DESC)",
    "ix_perf_original_clock": "receipts (receipt_datetime, material_identity) WHERE resample_sequence = 0",
    "ix_perf_events_clock": "receipt_workflow_log (changed_at, receipt_id)",
    "ix_perf_decision_latest": "quality_dispositions (receipt_id, decided_at DESC, id DESC) INCLUDE (disposition)",
    "ix_perf_samples_final": "samples (receipt_id) WHERE is_final IS TRUE",
}


def ensure_indexes(engine):
    if engine.dialect.name != "postgresql":
        return
    # Concurrent builds cannot run inside a transaction. Never drop existing indexes
    # or block normal application startup on a missing external DB privilege.
    try:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            for name, definition in INDEXES.items():
                conn.exec_driver_sql(f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {name} ON {definition}")
            invalid = conn.exec_driver_sql(
                "SELECT indexrelid::regclass::text FROM pg_index WHERE NOT indisvalid "
                "AND indrelid IN ('samples'::regclass, 'receipts'::regclass, "
                "'receipt_workflow_log'::regclass, 'quality_dispositions'::regclass)"
            ).scalars().all()
            if invalid:
                log.warning("Check invalid PostgreSQL indexes before retrying builds: %s", invalid)
    except SQLAlchemyError as error:
        log.warning("Performance index setup incomplete. Check database privileges and indexes: %s", error)


def projected_rows(query):
    """Stream scalar projections into lightweight records for multi-pass reports."""
    from collections import namedtuple
    columns = [item["name"] for item in query.column_descriptions]
    record = namedtuple("ReportRow", columns)
    return [record(*row) for row in query.session.execute(query.statement)]


# Only user-independent Home aggregates may enter this worker-local cache.
# A different snapshot (even an unrelated write) is a miss. Authorization
# always runs before the endpoint. Never cache a workflow or release decision.
from threading import Lock
from time import monotonic
from sqlalchemy import text

_home = {}
_lock = Lock()


def _snapshot(db):
    return db.execute(text("""
        SELECT current_database(), current_user, current_schema(),
               pg_current_snapshot()::text, pg_current_xact_id_if_assigned()::text
    """)).one()


def home_snapshot(db, report, start, end, basis, calculate):
    engine = db.get_bind()
    if engine.dialect.name != "postgresql" or (db.connection().dialect.server_version_info or ()) < (13,):
        return calculate()
    version = _snapshot(db)
    if version[-1] is not None:
        return calculate()
    key = (engine, tuple(version), start, end, basis)
    now = monotonic()
    with _lock:
        previous = _home.get(report)
        if previous and previous[0] == key and now < previous[1]:
            return previous[2]
    # LAST_DAYS can depend on time crossing a sample or event boundary.
    # For other policies only the receipt clock is used. Skip reuse when
    # any future receipt could enter the population during the cache lifetime.
    if report == "criticality":
        from datetime import datetime
        if db.execute(text("""
            SELECT EXISTS (SELECT FROM alerts_dashboard_baseline_config WHERE window_type='LAST_DAYS')
                OR EXISTS (SELECT FROM receipts WHERE receipt_datetime >= :now)
        """), {"now": datetime.utcnow()}).scalar_one():
            return calculate()
    result = calculate()
    if _snapshot(db) == version:
        with _lock:
            _home[report] = (key, now + 90, result)
    return result

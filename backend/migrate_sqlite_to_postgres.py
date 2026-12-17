"""One-time, non-destructive migration of the supplied FA-IQM SQLite database."""
import argparse
import sqlite3
from contextlib import closing
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import Boolean, DateTime, Numeric, bindparam, func, inspect, select

from app.database import Base, get_engine
from app import models  # register every application table


def source_connection(path):
    path = Path(path).resolve(strict=True)
    connection = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def check_source(source):
    if source.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
        raise ValueError('SQLite integrity check failed.')
    if source.execute('PRAGMA foreign_key_check').fetchone() is not None:
        raise ValueError('SQLite contains broken foreign-key links.')
    actual = {row[0] for row in source.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    expected = set(Base.metadata.tables)
    if actual != expected:
        raise ValueError(f'Source table mismatch: missing={expected-actual}, extra={actual-expected}')
    counts = {}
    for table in Base.metadata.sorted_tables:
        columns = {row[1] for row in source.execute(f'PRAGMA table_info({quote(table.name)})')}
        expected_columns = set(table.columns.keys())
        if columns != expected_columns:
            raise ValueError(f'{table.name}: missing={expected_columns-columns}, extra={columns-expected_columns}; no rows copied.')
        counts[table.name] = source.execute(f'SELECT COUNT(*) FROM {quote(table.name)}').fetchone()[0]
    return counts


def convert_value(column, value):
    if value is None:
        if not column.nullable:
            raise ValueError(f'NULL in required column {column.table.name}.{column.name}')
        return None
    if isinstance(column.type, Boolean):
        if value not in (0, 1):
            raise ValueError(f'Invalid boolean in {column.table.name}.{column.name}')
        return bool(value)
    if isinstance(column.type, DateTime):
        return datetime.fromisoformat(value)
    if isinstance(column.type, Numeric):
        # Match the declared precision used by the original SQLAlchemy models.
        return Decimal(str(value)).quantize(Decimal(1).scaleb(-column.type.scale))
    return value


def copy_rows(source, destination, counts, batch_size=1000):
    """Copy in FK dependency order; caller owns a single destination transaction."""
    for table in Base.metadata.sorted_tables:
        # All columns are passed explicitly: IDs, NULLs, timestamps, status and
        # password hashes are retained instead of triggering model defaults.
        cursor = source.execute(f'SELECT * FROM {quote(table.name)}')
        parents = []
        while rows := cursor.fetchmany(batch_size):
            payload = []
            for row in rows:
                data = {col.name: convert_value(col, row[col.name]) for col in table.columns}
                # Self-references may point to a sample inserted in a later batch.
                if table.name == 'samples' and data['parent_sample_id'] is not None:
                    parents.append({'sample_key': data['id'], 'parent_key': data['parent_sample_id']})
                    data['parent_sample_id'] = None
                payload.append(data)
            destination.execute(table.insert(), payload)
        if parents:
            statement = table.update().where(table.c.id == bindparam('sample_key')).values(parent_sample_id=bindparam('parent_key'))
            for start in range(0, len(parents), batch_size):
                destination.execute(statement, parents[start:start+batch_size])
        copied = destination.scalar(select(func.count()).select_from(table))
        if copied != counts[table.name]:
            raise RuntimeError(f'{table.name}: expected {counts[table.name]}, copied {copied}')
        print(f'{table.name}: {copied:,} rows verified', flush=True)


def migrate(source_path, check_only=False):
    with closing(source_connection(source_path)) as source:
        # Hold a consistent read snapshot of the original database.
        source.execute('BEGIN')
        counts = check_source(source)
        print(f'Source verified: {len(counts)} tables, {sum(counts.values()):,} rows.')
        if check_only:
            for name, count in counts.items():
                print(f'{name}: {count:,}')
            return
        engine = get_engine()
        try:
            with engine.begin() as destination:
                Base.metadata.create_all(destination)
                schema = inspect(destination).default_schema_name
                preparer = destination.dialect.identifier_preparer
                names = ', '.join(f'{preparer.quote_schema(schema)}.{preparer.quote(t.name)}' for t in Base.metadata.sorted_tables)
                destination.exec_driver_sql('LOCK TABLE ' + names + ' IN ACCESS EXCLUSIVE MODE')
                for table in Base.metadata.sorted_tables:
                    if destination.scalar(select(table.c.id).limit(1)) is not None:
                        raise RuntimeError(f'Target table {table.name} is not empty. Use a fresh PostgreSQL database; no existing data will be overwritten.')
                copy_rows(source, destination, counts)
            print(f'Migration committed successfully: {sum(counts.values()):,} rows.')
        finally:
            engine.dispose()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite_file', nargs='?', default=str(Path(__file__).with_name('fa_iqm.db')))
    parser.add_argument('--check-only', action='store_true', help='Validate the source without connecting to PostgreSQL.')
    args = parser.parse_args()
    try:
        migrate(args.sqlite_file, args.check_only)
    except Exception as exc:
        # Avoid displaying connection credentials or migrated row contents.
        if isinstance(exc, (ValueError, RuntimeError)):
            print(f'Migration stopped: {exc}')
        else:
            print(f'Migration failed ({type(exc).__name__}). Check source/target connectivity and schema; target transaction rolled back if started.')
        raise SystemExit(1)

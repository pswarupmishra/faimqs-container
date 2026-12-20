"""Add optional grade restrictions without rewriting historical dispositions."""
from sqlalchemy import inspect,text


def ensure_disposition_schema(engine):
    schema=inspect(engine)
    if 'quality_dispositions' not in schema.get_table_names():return
    if 'applicable_grade' in {column['name'] for column in schema.get_columns('quality_dispositions')}:return
    clause=' IF NOT EXISTS' if engine.dialect.name=='postgresql' else ''
    with engine.begin() as connection:
        connection.execute(text(f'ALTER TABLE quality_dispositions ADD COLUMN{clause} applicable_grade TEXT'))

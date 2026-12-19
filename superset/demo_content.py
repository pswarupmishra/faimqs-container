"""Atomic administrator-requested replacement of reporting content only."""
import json
from datetime import datetime, timezone
from sqlalchemy import text
from demo_catalog import catalog,layout,query_context


def status():
    from superset import db
    exists=db.session.execute(text("SELECT to_regclass('faiqm_demo_refresh')")).scalar()
    if not exists:return {'last_refreshed_at':None,'dashboards':[],'charts':0}
    row=db.session.execute(text('SELECT payload FROM faiqm_demo_refresh WHERE id=1')).scalar()
    return json.loads(row) if row else {'last_refreshed_at':None,'dashboards':[],'charts':0}


def replace_content(actor):
    from superset import db,security_manager as sm
    from superset.models.slice import Slice
    from superset.models.dashboard import Dashboard
    from superset.models.core import Database
    from superset.connectors.sqla.models import SqlaTable
    from faiqm_security import DATABASE,ROLE
    dataset=db.session.query(SqlaTable).join(Database).filter(Database.database_name==DATABASE,SqlaTable.schema=='faiqm_reporting',SqlaTable.table_name=='sample_results').one()
    dataset_id=dataset.id
    role=sm.find_role(ROLE)
    if role is None:raise RuntimeError('Reporting role unavailable')
    try:
        db.session.execute(text("SET LOCAL lock_timeout = '5s'"))
        if not db.session.execute(text("SELECT pg_try_advisory_xact_lock(193278,20)")).scalar():
            raise RuntimeError('Another reporting refresh is in progress')
        # Clear content and dependent associations/history in the dedicated metadata
        # schema. Security, users, encryption settings and Alembic stay intact.
        roots=['dashboards','slices','saved_query','query','logs','report_schedule']
        existing=[name for name in roots if db.session.execute(text('SELECT to_regclass(:name)'),{'name':name}).scalar()]
        db.session.execute(text('TRUNCATE '+','.join('"'+name+'"' for name in existing)+' CASCADE'))
        # The only managed connection survives; remove any older imported sources.
        for table in db.session.query(SqlaTable).filter(SqlaTable.id!=dataset_id).all():db.session.delete(table)
        db.session.flush()
        for database in db.session.query(Database).filter(Database.id!=dataset.database_id).all():db.session.delete(database)
        db.session.flush()
        dashboards=[]
        for group in catalog(dataset_id):
            charts=[]
            for definition in group['charts']:
                chart=Slice(slice_name=definition['name'],viz_type=definition['viz'],datasource_id=dataset_id,datasource_type='table',
                    params=json.dumps(definition['form']),query_context=json.dumps(query_context(dataset_id,definition['form'])),description='FAIQMS demo · Live transaction data. Counts use distinct identifiers; missing timestamps and null dispositions represent incomplete workflows. Disposition is the latest recorded decision for each receipt.')
                db.session.add(chart);db.session.flush();charts.append(chart)
            dashboard=Dashboard(dashboard_title=group['title'],slug='faiqms-demo-'+group['title'].lower().replace(' ','-'),published=True,
                position_json=layout(charts),json_metadata=json.dumps({'color_scheme':'supersetColors','refresh_frequency':0,'timed_refresh_immune_slices':[]}),
                slices=charts,roles=[role])
            db.session.add(dashboard);db.session.flush()
            dashboards.append({'id':dashboard.id,'title':group['title'],'path':f'/superset/dashboard/{dashboard.id}/'})
        payload={'last_refreshed_at':datetime.now(timezone.utc).isoformat(),'refreshed_by':actor,'charts':20,'dashboards':dashboards}
        db.session.execute(text('CREATE TABLE IF NOT EXISTS faiqm_demo_refresh (id integer PRIMARY KEY CHECK (id=1), payload text NOT NULL)'))
        db.session.execute(text('INSERT INTO faiqm_demo_refresh(id,payload) VALUES(1,:payload) ON CONFLICT(id) DO UPDATE SET payload=EXCLUDED.payload'),{'payload':json.dumps(payload)})
        db.session.commit()
        return payload
    except Exception:
        db.session.rollback()
        raise

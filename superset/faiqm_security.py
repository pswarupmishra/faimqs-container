"""FAIQM single-use handoff and dataset-scoped native Superset authoring."""
import json,os,threading,hmac
from datetime import datetime
from pathlib import Path
import requests
from flask import abort,redirect,request,session
from flask_login import current_user,login_user,logout_user
from superset.security import SupersetSecurityManager

LOCK=threading.RLock()
ROLE='FAIQM Sample Author'
DATABASE='FAIQM Samples (read only)'

def shared():return json.loads(Path(os.environ['FAIMQS_REPORTING_SHARED_FILE']).read_text())

def backend(path,token):
    result=requests.post(os.environ.get('FAIMQS_INTERNAL_URL','http://backend:8000')+'/api/v1/reports/self-service/'+path,json={'token':token},headers={'X-FAIQM-Reporting-Key':shared()['service_key']},timeout=15)
    if result.status_code!=200:abort(403,'Return to FAIQM and reopen Self Service Reporting. Reporting access may have expired or require administrator setup.')
    return result.json()


def sync_dataset(info):
    from superset import db,security_manager as sm
    from superset.models.core import Database
    from superset.connectors.sqla.models import SqlaTable,SqlMetric
    with LOCK:
        database=db.session.query(Database).filter_by(database_name=DATABASE).first()
        fresh=database is None
        if fresh:database=Database(database_name=DATABASE);db.session.add(database)
        changed=fresh or database.sqlalchemy_uri_decrypted!=info['source_uri']
        if changed:
            database.set_sqlalchemy_uri(info['source_uri'])
            database.expose_in_sqllab=False;database.allow_dml=False;database.allow_ctas=False;database.allow_cvas=False;database.allow_file_upload=False;database.allow_run_async=False
            database.extra=json.dumps({'allows_virtual_table_explore':False,'schemas_allowed_for_file_upload':[]})
            db.session.flush()
        dataset=db.session.query(SqlaTable).filter_by(database_id=database.id,schema='faiqm_reporting',table_name='sample_results').first()
        if dataset is None:
            dataset=SqlaTable(database=database,schema='faiqm_reporting',table_name='sample_results',description='Entire sample history. Grain: one sample × specification attribute. Use distinct sample_id for sample counts. Includes incomplete samples and resamples; no source-row limit.')
            db.session.add(dataset);db.session.flush();dataset.fetch_metadata()
            dataset.main_dttm_col='sample_datetime'
            dataset.metrics.append(SqlMetric(metric_name='distinct_samples',verbose_name='Distinct samples',expression='COUNT(DISTINCT sample_id)'))
        if changed:dataset.changed_on=datetime.utcnow()
        db.session.commit()
        gamma=sm.find_role('Gamma');role=sm.add_role(ROLE)
        denied={'all_datasource_access','all_database_access','all_query_access','database_access','schema_access','catalog_access','datasource_access','can_execute_sql_query','can_upload','can_import'}
        permissions=[p for p in gamma.permissions if p.permission.name not in denied and not ('SQL' in p.view_menu.name or p.view_menu.name in {'SavedQuery','Query','ReportSchedule','Security'})]
        access=sm.add_permission_view_menu('datasource_access',dataset.get_perm())
        permissions.append(access);role.permissions=permissions;db.session.commit()
        return dataset.id,role


class FaiqmSecurityManager(SupersetSecurityManager):
    # No password, JWT, self-registration, or administrative Superset sign-in.
    register_superset_auth_view=False
    register_superset_registeruser_view=False


def configure_app(app):
    from superset.extensions import csrf

    @app.route('/faiqm/launch',methods=['POST'])
    @csrf.exempt
    def faiqm_launch():
        from superset import db,security_manager as sm
        info=backend('redeem',request.form.get('ticket',''))
        dataset_id,role=sync_dataset(info)
        username='faiqm_'+info['id']
        user=sm.find_user(username=username)
        if user is None:
            user=sm.add_user(username=username,first_name=info['display_name'],last_name='',email=username+'@faiqm.invalid',role=role,password=os.urandom(32).hex())
        user.roles=[role];user.active=True;db.session.commit()
        session.clear();login_user(user,remember=False);session['faiqm_token']=info['session_token'];session['faiqm_user_id']=info['id']
        session.permanent=True
        return redirect('/explore/?datasource_type=table&datasource_id='+str(dataset_id))

    @app.route('/faiqm/demo',methods=['GET','POST'])
    @csrf.exempt
    def faiqm_demo():
        from demo_content import status,replace_content
        if not hmac.compare_digest(request.headers.get('X-FAIQM-Reporting-Key',''),shared()['service_key']):abort(403)
        if request.method=='GET':return status()
        return replace_content((request.get_json(silent=True) or {}).get('actor','Administrator'))

    @app.before_request
    def require_faiqm_session():
        if request.path.startswith('/static/') or request.path in {'/health','/faiqm/launch','/faiqm/demo'}:return None
        if not current_user.is_authenticated or not session.get('faiqm_token'):
            abort(401,'Open this workbook from FAIQM → Report → Self Service Reporting.')
        # Every page/API request rechecks the originating live FAIQM session and
        # permission. A removed role, disabled user or app logout revokes access.
        info=backend('validate',session['faiqm_token'])
        if info['id']!=session.get('faiqm_user_id'):logout_user();abort(403)
        _,role=sync_dataset(info)
        if [r.name for r in current_user.roles]!=[ROLE]:
            from superset import db
            current_user.roles=[role];db.session.commit()
        # Defense in depth over FAB permissions; mutation endpoints for datasets,
        # connections, uploads, imports, SQL Lab and security remain inaccessible.
        path=request.path.lower()
        if path.startswith(('/api/v1/security/login','/api/v1/security/guest_token','/api/v1/sqllab','/sqllab','/api/v1/query','/api/v1/saved_query','/api/v1/import','/databaseview','/tablemodelview','/users/','/roles/')):abort(403)
        if request.method not in {'GET','HEAD','OPTIONS'} and path.startswith(('/api/v1/database','/api/v1/dataset')):
            # Read-only dataset/column previews use GET; chart queries use /chart/data.
            abort(403)
        return None

"""Docker integration test: SSO, dataset scope, authoring and PostgreSQL ACLs."""
import json,os
from pathlib import Path
from http.cookiejar import CookieJar
from urllib.request import Request,build_opener,HTTPCookieProcessor
from urllib.error import HTTPError
from sqlalchemy import create_engine,text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from . import provision


def run():
    api=os.getenv('SMOKE_API','http://127.0.0.1:8000')
    superset=os.getenv('SMOKE_SUPERSET','http://superset:8088')
    opener=build_opener(HTTPCookieProcessor(CookieJar()))
    def call(url,method='GET',body=None,headers=None,expected=(200,)):
        data=json.dumps(body).encode() if isinstance(body,dict) else body
        h={**({'Content-Type':'application/json'} if isinstance(body,dict) else {}),**(headers or {})}
        try:
            response=opener.open(Request(url,data=data,headers=h,method=method),timeout=120);status=response.status;raw=response.read()
        except HTTPError as error:status=error.code;raw=error.read()
        assert status in expected,(method,url.split('?')[0],status,raw[:250])
        try:return json.loads(raw)
        except ValueError:return raw
    password=os.getenv('FAIMQS_ADMIN_PASSWORD') or Path(os.environ['FAIMQS_ADMIN_PASSWORD_FILE']).read_text().strip()
    login=call(api+'/api/v1/auth/login','POST',{'username':'admin','password':password})
    app_auth={'Authorization':'Bearer '+login['token']}
    launch=call(api+'/api/v1/reports/self-service/launch','POST',headers=app_auth)
    from urllib.parse import urlencode
    call(superset+'/faiqm/launch','POST',urlencode({'ticket':launch['ticket']}).encode(),{'Content-Type':'application/x-www-form-urlencoded'})
    csrf=call(superset+'/api/v1/security/csrf_token/')['result'];headers={'X-CSRFToken':csrf,'Referer':superset+'/'}
    datasets=call(superset+'/api/v1/dataset/');assert datasets['count']==1
    dataset=datasets['result'][0];assert dataset['table_name']=='sample_results';dataset_id=dataset['id']
    print('PASS: FAIQM handoff opens exactly one managed dataset')
    call(superset+'/api/v1/dataset/','POST',{'table_name':'unauthorized'},headers,expected=(403,))
    call(superset+'/api/v1/database/','POST',{'database_name':'unauthorized'},headers,expected=(403,))
    call(superset+'/api/v1/sqllab/execute/','POST',{},headers,expected=(403,))
    print('PASS: dataset creation, database creation and SQL Lab blocked')
    params={'viz_type':'big_number_total','datasource':str(dataset_id)+'__table','metric':'distinct_samples','adhoc_filters':[],'time_range':'No filter'}
    chart=call(superset+'/api/v1/chart/','POST',{'slice_name':'Sample history · total samples','datasource_id':dataset_id,'datasource_type':'table','viz_type':'big_number_total','params':json.dumps(params)},headers,expected=(201,))
    call(superset+'/api/v1/chart/'+str(chart['id']),'PUT',{'slice_name':'Sample history · total samples (saved)'},headers)
    dashboard=call(superset+'/api/v1/dashboard/','POST',{'dashboard_title':'Sample history workbook','published':False},headers,expected=(201,))
    call(superset+'/api/v1/dashboard/'+str(dashboard['id']),'PUT',{'dashboard_title':'Sample history workbook (saved)'},headers)
    print('PASS: native chart and dashboard creation/editing')
    provision.provision();assert provision.STATE['ready']
    reader=create_engine(make_url(provision.STATE['source_uri']).set(drivername='postgresql+psycopg'))
    with reader.connect() as c:sample_count=c.execute(text('SELECT COUNT(DISTINCT sample_id) FROM faiqm_reporting.sample_results')).scalar()
    from ..database import get_engine
    with get_engine().connect() as c:assert sample_count==c.execute(text('SELECT COUNT(*) FROM public.samples')).scalar()
    for sql in ('SELECT * FROM public.app_users LIMIT 1','UPDATE public.samples SET sample_status=sample_status WHERE FALSE'):
        blocked=False
        try:
            with reader.begin() as c:c.execute(text(sql))
        except DBAPIError:blocked=True
        assert blocked,'Reporting role accessed a protected source table'
    reader.dispose();print('PASS: reporting role cannot read unrelated tables or write source records')
    call(api+'/api/v1/auth/logout','POST',headers=app_auth)
    call(superset+'/api/v1/dataset/',expected=(403,))
    print('PASS: FAIQM logout revokes the native workbook session')

if __name__=='__main__':run()

"""Dedicated, persistent FAIQM authoring instance; no sample data writes."""
import os
from datetime import timedelta
from pathlib import Path
from sqlalchemy.engine import URL
from faiqm_security import shared,FaiqmSecurityManager,configure_app

SECRET_KEY=shared()['superset_secret']
SQLALCHEMY_DATABASE_URI=os.environ.get('SUPERSET_METADATA_URL') or URL.create('postgresql+psycopg2',username='superset',password=os.environ['SUPERSET_DB_PASSWORD'],host='superset-db',database='superset').render_as_string(hide_password=False)
CUSTOM_SECURITY_MANAGER=FaiqmSecurityManager
FLASK_APP_MUTATOR=configure_app
APP_NAME='FAIQM · Self Service Reporting'
APP_ICON='/static/assets/images/superset-logo-horiz.png'
ENABLE_PROXY_FIX=True
SESSION_COOKIE_NAME='faiqm_superset_session'
SESSION_COOKIE_HTTPONLY=True
SESSION_COOKIE_SAMESITE='Lax'
SESSION_COOKIE_SECURE=os.getenv('SUPERSET_COOKIE_SECURE','0')=='1'
PERMANENT_SESSION_LIFETIME=timedelta(hours=8)
WTF_CSRF_ENABLED=True
TALISMAN_ENABLED=True
TALISMAN_CONFIG={'force_https':False,'session_cookie_secure':SESSION_COOKIE_SECURE,'content_security_policy':{'default-src':["'self'"],'img-src':["'self'",'data:','blob:'],'worker-src':["'self'",'blob:'],'connect-src':["'self'"],'object-src':["'none'"],'base-uri':["'self'"],'frame-ancestors':["'self'"],'style-src':["'self'","'unsafe-inline'"],'script-src':["'self'","'strict-dynamic'"]},'content_security_policy_nonce_in':['script-src']}
PUBLIC_ROLE_LIKE=None
AUTH_USER_REGISTRATION=False
FAB_ADD_SECURITY_API=False
FEATURE_FLAGS={'ENABLE_TEMPLATE_PROCESSING':False,'ALERT_REPORTS':False,'SQLLAB_BACKEND_PERSISTENCE':False,'EMBEDDED_SUPERSET':False,'GLOBAL_ASYNC_QUERIES':False}
DATA_CACHE_CONFIG={'CACHE_TYPE':'NullCache'}
CACHE_CONFIG={'CACHE_TYPE':'SimpleCache','CACHE_DEFAULT_TIMEOUT':60}
THUMBNAILS=False
ROW_LIMIT=50000
SQL_MAX_ROW=100000
SUPERSET_WEBSERVER_TIMEOUT=120
PREVENT_UNSAFE_DB_CONNECTIONS=True

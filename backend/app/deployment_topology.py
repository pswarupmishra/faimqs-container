"""Sanitized deployment discovery with an atomic, persisted last-refresh snapshot."""
import json,os,re,shutil,socket,subprocess,tempfile,threading
from pathlib import Path
from datetime import datetime,timezone
from urllib.parse import urlsplit
from fastapi import APIRouter,Request,HTTPException
from sqlalchemy import text
from .database import get_engine
from .database_settings import configured_url,settings_path

router=APIRouter(prefix='/api/v1/config/deployment',tags=['Deployment'])
LOCK=threading.Lock()
SERVICES={'frontend':('Web application','Nginx / React',80),'backend':('Application API','FastAPI / Python',8000),'superset':('Analytics workspace','Apache Superset',8088),'db':('PostgreSQL','Application + Superset metadata',5432)}

def snapshot_path():return Path(os.getenv('FAIMQS_TOPOLOGY_FILE',str(settings_path().with_name('deployment-topology.json'))))
def clock():return datetime.now(timezone.utc).isoformat()
def tcp(host,port):
    try:
        with socket.create_connection((host,port),timeout=.4):return True
    except OSError:return False

def docker_json(args):
    result=subprocess.run(['docker',*args],capture_output=True,text=True,timeout=8,check=True)
    return json.loads(result.stdout)

def docker_inventory(project):
    result=subprocess.run(['docker','ps','-a','--filter',f'label=com.docker.compose.project={project}','--format','{{.ID}}'],capture_output=True,text=True,timeout=8,check=True)
    ids=result.stdout.split()[:100]
    if not ids:return [],[]
    raw=docker_json(['inspect',*ids]);containers=[];network_names=set()
    for c in raw:
        labels=c.get('Config',{}).get('Labels') or {};service=labels.get('com.docker.compose.service')
        if not service:continue
        networks=[]
        for name,n in (c.get('NetworkSettings',{}).get('Networks') or {}).items():
            network_names.add(name);networks.append({'name':name,'ip':n.get('IPAddress') or None,'ipv6':n.get('GlobalIPv6Address') or None,'gateway':n.get('Gateway') or None,'aliases':n.get('Aliases') or []})
        ports=[]
        for internal,bindings in (c.get('NetworkSettings',{}).get('Ports') or {}).items():
            for b in bindings or []:ports.append({'container':internal,'host_ip':b.get('HostIp'),'host_port':b.get('HostPort')})
        state=c.get('State') or {}
        containers.append({'service':service,'name':str(c.get('Name','')).lstrip('/'),'container_id':c.get('Id','')[:12],'image':c.get('Config',{}).get('Image'),'state':state.get('Status','unknown'),'health':(state.get('Health') or {}).get('Status','not configured'),'started_at':state.get('StartedAt'),'restart_count':c.get('RestartCount',0),'networks':networks,'ports':ports,'internal_ports':list((c.get('Config',{}).get('ExposedPorts') or {}).keys()),'mounts':[{'type':m.get('Type'),'name':m.get('Name'),'destination':m.get('Destination'),'read_only':not m.get('RW',False)} for m in c.get('Mounts',[])]})
    networks=[]
    for n in docker_json(['network','inspect',*sorted(network_names)]) if network_names else []:
        networks.append({'name':n.get('Name'),'driver':n.get('Driver'),'internal':n.get('Internal',False),'subnets':(n.get('IPAM') or {}).get('Config') or [],'members':[{'name':m.get('Name'),'ipv4':m.get('IPv4Address'),'ipv6':m.get('IPv6Address')} for m in (n.get('Containers') or {}).values()]})
    return containers,networks

def manifest():
    # The root manifest is available in a checkout; packaged backends carry the
    # same four-service manifest, with environment-derived published ports.
    path=Path(__file__).resolve().parents[2]/'docker-compose.yml'
    if path.exists():
        import yaml
        data=yaml.safe_load(path.read_text()) or {}
        return {name:{'image':s.get('image') or f'faimqs-{name} (local build)','depends_on':list(s.get('depends_on') or {}),'published':s.get('ports') or []} for name,s in (data.get('services') or {}).items()},'docker-compose.yml'
    return {name:{'image':'postgres:16-alpine' if name=='db' else 'apache/superset:6.1.0' if name=='superset' else f'faimqs-{name} (local build)','depends_on':[],'published':[]} for name in SERVICES},'Packaged four-service deployment model'

def build_snapshot(inventory=None,network_inventory=None,engine=None,selected_url=None,probe=tcp):
    engine=engine or get_engine();active=engine.url;selected=selected_url or configured_url()
    declarations,manifest_source=manifest();warnings=[];project=os.getenv('COMPOSE_PROJECT_NAME','faimqs')
    observed=inventory
    networks=network_inventory or []
    if observed is None:
        if shutil.which('docker'):
            try:observed,networks=docker_inventory(project)
            except (OSError,ValueError,subprocess.SubprocessError):observed=[];warnings.append('Docker inspection is unavailable. Container fields below are configuration, not observed runtime state.')
        else:observed=[];warnings.append('Docker CLI is unavailable to this backend. Container names, bridge IPs and health cannot be inspected here.')
    containerized=bool(observed) or Path('/.dockerenv').exists()
    mode='docker' if observed else 'container-configured' if containerized else 'local'
    services={}
    for c in observed:
        key=c['service'] if c['service'] not in services else 'replica-'+c['container_id']
        services[key]=c
    service_specs=dict(SERVICES)
    for key,c in services.items():
        if key not in service_specs:
            exposed=(c.get('internal_ports') or ['0/tcp'])[0].split('/')[0]
            service_specs[key]=(c['name'],c.get('image') or c['service'],int(exposed) if exposed.isdigit() else 0)
    nodes=[{'id':'client','kind':'client','label':'User workstation','subtitle':'Browser / HTTPS client','status':'reference','evidence':'Reference endpoint','details':{'Role':'Application and analytics access'}}]
    links=[]
    host_label='Docker deployment' if containerized else 'Local development host'
    nodes.append({'id':'host','kind':'host','label':host_label,'subtitle':project if containerized else socket.gethostname(),'status':'observed' if observed else 'reference','evidence':'Docker inspection' if observed else 'Runtime / configured manifest','details':{'Runtime':mode,'Compose project':project,'Manifest':manifest_source}})
    if not networks:
        networks=[{'name':f'{project}_default' if containerized else 'Loopback TCP/IP','driver':'bridge (configured)' if containerized else 'loopback','internal':False,'subnets':[] if containerized else [{'Subnet':'127.0.0.0/8','Gateway':'Local host'}],'members':[]}]
    for i,n in enumerate(networks):
        nodes.append({'id':f'network-{i}','kind':'network','label':n['name'],'subtitle':n['driver'],'status':'observed' if observed else 'reference','evidence':'Docker inspection' if observed else 'Configured bridge' if containerized else 'Local TCP/IP','parent':'host','details':{'Driver':n['driver'],'Internal network':n['internal'],'Address space':n['subnets'],'Attached endpoints':n['members']}})
    network_ids={n['name']:f'network-{i}' for i,n in enumerate(networks)}
    for service,(label,description,port) in service_specs.items():
        c=services.get(service);declaration=declarations.get(service,{})
        local_port={'frontend':int(os.getenv('FAIMQS_FRONTEND_PORT','5173')),'backend':int(os.getenv('FAIMQS_BACKEND_PORT','8000')),'superset':int(os.getenv('SUPERSET_PUBLIC_PORT','8088')),'db':active.port or 5432}.get(service,port)
        if c:
            status='healthy' if c['health']=='healthy' else 'unhealthy' if c['health']=='unhealthy' else 'running' if c['state']=='running' else c['state'];evidence='Docker inspection';details=c.copy();details.pop('service',None)
        elif mode=='local':
            reachable=probe(active.host or '127.0.0.1',local_port) if service=='db' else probe('127.0.0.1',local_port)
            status='reachable' if reachable else 'unreachable'
            evidence='TCP probe of configured endpoint';details={'Runtime':'Local process; not a Docker container','Endpoint':f'{active.host if service=="db" else "127.0.0.1"}:{local_port}','Declared Docker image':declaration.get('image')}
        else:status='configured';evidence='Manifest only; not inspected';details={'Declared image':declaration.get('image'),'Container port':port,'Published ports':declaration.get('published',[]),'Dependencies':declaration.get('depends_on',[])}
        nodes.append({'id':service,'kind':'database' if service=='db' else 'container' if containerized else 'process','label':label,'subtitle':description,'status':status,'evidence':evidence,'parent':'host','details':details})
        attached=(c or {}).get('networks') or [{'name':networks[0]['name']}]
        for attached_net in attached:
            net_id=network_ids.get(attached_net['name'])
            if net_id:links.append({'id':f'{service}-{net_id}','source':net_id,'target':service,'label':f'{attached_net.get("ip") or "TCP"} :{port if containerized else local_port}','kind':'network','details':{'Protocol':'TCP','Service port':port if containerized else local_port,'Address':attached_net.get('ip') or 'Not inspected' if containerized else '127.0.0.1'}})
    for service,default_port in [('frontend',int(os.getenv('APP_PORT','8080')) if containerized else int(os.getenv('FAIMQS_FRONTEND_PORT','5173'))),('superset',int(os.getenv('SUPERSET_PUBLIC_PORT','8088')))]:
        ports=services.get(service,{}).get('ports') or []
        label=', '.join(f"{p['host_ip']}:{p['host_port']} → {p['container']}" for p in ports) if ports else f'HTTP :{default_port}'+(' (configured)' if containerized else '')
        links.append({'id':'ingress-'+service,'source':'client','target':service,'label':label,'kind':'ingress','details':{'Purpose':'Web access','Published ports':ports or 'Configured endpoint; no Docker binding inspected'}})
    aliases={alias for n in services.get('db',{}).get('networks',[]) for alias in n.get('aliases',[])}|{'db','localhost','127.0.0.1','::1'}
    database_local=active.host in aliases
    database_node='db'
    if not database_local and 'db' not in services:
        bundled=next(n for n in nodes if n['id']=='db')
        bundled.update({'status':'configured','evidence':'Bundled service declaration','subtitle':'Not the active database','details':{'Service':'db','Declared port':5432,'Use':'Active database is external'}})
    if not database_local:
        database_node='external-db';nodes.append({'id':database_node,'kind':'external','label':'External PostgreSQL','subtitle':f'{active.host}:{active.port or 5432}','status':'configured','evidence':'Active application connection','details':{'Host':active.host,'Port':active.port or 5432,'Database':active.database,'TLS mode':active.query.get('sslmode','default'),'Schemas':['public — application','faiqm_reporting — curated data','faiqm_superset — analytics metadata']}})
    for node in nodes:
        if node['id']==database_node:node['details'].update({'Active database':active.database,'Database host':active.host,'Database port':active.port or 5432,'Schemas':['public','faiqm_reporting','faiqm_superset']})
    for source,purpose in [('backend','Application data · public'),('superset','Metadata + read-only dataset')]:links.append({'id':f'data-{source}','source':source,'target':database_node,'label':f'PostgreSQL :{active.port or 5432}','kind':'data','details':{'Purpose':purpose,'Host':active.host,'Database':active.database,'Port':active.port or 5432}})
    links.append({'id':'api-handoff','source':'superset','target':'backend','label':'HTTP :8000 · SSO / dataset','kind':'control','details':{'Purpose':'Single sign-on and managed dataset handoff'}})
    if (selected.host,selected.port,selected.database)!=(active.host,active.port,active.database):warnings.append('Database Configuration has a pending change. This snapshot shows the running connection; restart services to apply the saved selection.')
    external_url=os.getenv('SUPERSET_PUBLIC_URL','');parsed=urlsplit(external_url)
    if parsed.hostname and parsed.hostname not in {'localhost','127.0.0.1',socket.gethostname()}:
        nodes.append({'id':'external-analytics','kind':'external','label':'Analytics access endpoint','subtitle':parsed.hostname,'status':'configured','evidence':'SUPERSET_PUBLIC_URL','details':{'Host':parsed.hostname,'Port':parsed.port or (443 if parsed.scheme=='https' else 80),'Protocol':parsed.scheme,'Scope':'Configured public endpoint; may be a reverse proxy'}})
        links.append({'id':'analytics-proxy','source':'client','target':'external-analytics','label':parsed.scheme.upper(),'kind':'ingress','details':{'Role':'Configured external analytics endpoint'}})
    return {'version':1,'refreshed_at':clock(),'mode':mode,'project':project,'nodes':nodes,'links':links,'warnings':warnings,'container_count':len(observed),'network_count':len(networks),'external_count':sum(n['kind']=='external' for n in nodes),'method':'Project-scoped, read-only Docker inspection where available; otherwise declared services and bounded TCP probes. No environment values, credentials, logs or container commands are returned.'}

def save_snapshot(data):
    path=snapshot_path();path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.topology-')
    try:
        with os.fdopen(fd,'w') as f:os.fchmod(f.fileno(),0o600);json.dump(data,f);f.flush();os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.unlink(name)

def authorize(request):
    if not {'config','config:deployment'}.intersection(json.loads(request.state.user.group.page_permissions_json or '[]')):raise HTTPException(403,'Configuration access is required')

@router.get('')
def last_topology(request:Request):
    authorize(request);path=snapshot_path()
    if not path.exists():return {'snapshot':None}
    try:return {'snapshot':json.loads(path.read_text())}
    except (ValueError,OSError):raise HTTPException(503,'Saved topology is unavailable. Refresh to recreate it.')

@router.post('/refresh')
def refresh_topology(request:Request):
    authorize(request)
    if not LOCK.acquire(blocking=False):raise HTTPException(409,'A topology refresh is already in progress')
    try:
        snapshot=build_snapshot();save_snapshot(snapshot);return {'snapshot':snapshot}
    except Exception:raise HTTPException(503,'Topology refresh failed. The previous snapshot has been preserved.')
    finally:LOCK.release()

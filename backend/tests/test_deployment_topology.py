import json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace as Object
from unittest.mock import patch
from sqlalchemy.engine import URL
from fastapi import HTTPException
from app import deployment_topology as topo
class DeploymentTopologyTests(unittest.TestCase):
    def engine(self,host='db',database='active'):
        return Object(url=URL.create('postgresql+psycopg',host=host,port=5432,database=database,username='app',password='DO_NOT_EXPOSE',query={'sslmode':'require'}))
    def request(self,pages):return Object(state=Object(user=Object(group=Object(page_permissions_json=json.dumps(pages)))))
    def test_docker_inventory_allowlists_fields_and_excludes_secrets(self):
        raw={'Id':'123456789012345','Name':'/faimqs-backend-1','Config':{'Image':'backend:local','Env':['DATABASE_URL=TOP_SECRET'],'Labels':{'com.docker.compose.service':'backend','secret':'HIDDEN'}},'State':{'Status':'running','Health':{'Status':'healthy','Log':[{'Output':'SECRET_LOG'}]}},'NetworkSettings':{'Networks':{'faimqs_default':{'IPAddress':'172.20.0.3','Gateway':'172.20.0.1','Aliases':['backend']}},'Ports':{'8000/tcp':None}},'Mounts':[{'Type':'volume','Name':'bootstrap_data','Destination':'/run/faimqs','RW':True}]}
        network={'Name':'faimqs_default','Driver':'bridge','IPAM':{'Config':[{'Subnet':'172.20.0.0/16','Gateway':'172.20.0.1'}]},'Containers':{'id':{'Name':'faimqs-backend-1','IPv4Address':'172.20.0.3/16'}}}
        with patch.object(topo.subprocess,'run',return_value=Object(stdout='123456\n')) as run,patch.object(topo,'docker_json',side_effect=[[raw],[network]]):
            containers,networks=topo.docker_inventory('faimqs')
        serialized=json.dumps([containers,networks])
        for secret in ['TOP_SECRET','SECRET_LOG','HIDDEN','Env']:self.assertNotIn(secret,serialized)
        self.assertEqual(containers[0]['networks'][0]['ip'],'172.20.0.3');self.assertEqual(networks[0]['subnets'][0]['Subnet'],'172.20.0.0/16')
        self.assertIn('label=com.docker.compose.project=faimqs',run.call_args.args[0])
    def test_external_database_and_pending_selection_are_explicit(self):
        engine=self.engine('postgres.external')
        snapshot=topo.build_snapshot(inventory=[],engine=engine,selected_url=self.engine('new.external').url,probe=lambda *args:True)
        external=next(n for n in snapshot['nodes'] if n['id']=='external-db')
        self.assertEqual(external['details']['Database'],'active');self.assertEqual(snapshot['external_count'],1)
        self.assertTrue(any('pending change' in w for w in snapshot['warnings']))
        self.assertNotIn('DO_NOT_EXPOSE',json.dumps(snapshot))
        self.assertEqual(next(n for n in snapshot['nodes'] if n['id']=='db')['subtitle'],'Not the active database')
        self.assertEqual({e['source'] for e in snapshot['links'] if e['target']=='external-db'},{'backend','superset'})
    def test_observed_bridge_and_container_details_are_preserved(self):
        container={'service':'backend','name':'api','state':'running','health':'healthy','image':'app:local','networks':[{'name':'faimqs_default','ip':'172.20.0.3'}],'ports':[]}
        net={'name':'faimqs_default','driver':'bridge','internal':True,'subnets':[{'Subnet':'172.20.0.0/16'}],'members':[]}
        snapshot=topo.build_snapshot(inventory=[container],network_inventory=[net],engine=self.engine(),selected_url=self.engine().url)
        self.assertEqual(snapshot['mode'],'docker');self.assertEqual(snapshot['container_count'],1)
        backend=next(n for n in snapshot['nodes'] if n['id']=='backend')
        self.assertEqual(backend['status'],'healthy');self.assertEqual(backend['evidence'],'Docker inspection')
        self.assertTrue(any('172.20.0.3' in e['label'] for e in snapshot['links']))
    def test_saved_snapshot_is_loaded_without_rediscovery_and_failed_refresh_preserves_it(self):
        with tempfile.TemporaryDirectory() as directory,patch.object(topo,'snapshot_path',return_value=Path(directory)/'topology.json'):
            self.assertIsNone(topo.last_topology(self.request(['config']))['snapshot'])
            snapshot={'refreshed_at':'2026-12-19T10:00:00+00:00','nodes':[]}
            topo.save_snapshot(snapshot)
            with patch.object(topo,'build_snapshot',side_effect=RuntimeError('private failure')):
                self.assertEqual(topo.last_topology(self.request(['config']))['snapshot'],snapshot)
                with self.assertRaises(HTTPException) as ex:topo.refresh_topology(self.request(['config']))
                self.assertEqual(ex.exception.status_code,503)
            self.assertEqual(topo.last_topology(self.request(['config']))['snapshot'],snapshot)
            with self.assertRaises(HTTPException):topo.last_topology(self.request(['new']))

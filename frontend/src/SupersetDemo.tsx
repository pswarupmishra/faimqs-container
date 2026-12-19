import React,{useEffect,useState} from 'react';

export default function SupersetDemo({api,fetcher,busy,onBusy}:{api:string;fetcher:typeof fetch;busy:boolean;onBusy:(value:boolean)=>void}){
 const [status,setStatus]=useState<any>(null),[error,setError]=useState(''),[creating,setCreating]=useState(false);
 const refresh=async()=>{try{const r=await fetcher(api+'/config/superset-demo');const data=await r.json();if(!r.ok)throw Error(data.detail||'Status unavailable');setStatus(data);setError('');}catch(e:any){setError(e.message);}};
 useEffect(()=>{void refresh();},[]);
 const create=async()=>{
  if(!window.confirm('Replace ALL Superset reporting content?\n\nThis permanently deletes existing dashboards, charts, saved queries and reporting history, then creates 20 example reports across 4 dashboards. Application transactions, users, permissions and the managed connection are preserved. This cannot be undone.'))return;
  onBusy(true);setCreating(true);setError('');
  try{const r=await fetcher(api+'/config/superset-demo',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({replace_all_content:true})});const data=await r.json();if(!r.ok)throw Error(data.detail||'Demo creation failed');setStatus(data);}
  catch(e:any){setError(e.message);}finally{onBusy(false);setCreating(false);}
 };
 return <article className="dataActionCard demoDataAction"><div className="dataActionIcon">S</div><div><h3>Superset Demonstration Reports</h3><p>Replace Superset content with live examples using the current FAIQMS transactions.</p><ul><li>20 charts across 4 published dashboards</li><li>Operations, suppliers, laboratory TAT and quality</li><li>Transaction dimensions and receipt, result and finalization dates</li><li>Existing Superset charts, dashboards and saved queries are deleted</li></ul><dl className="demoLoadMetadata"><div><dt>Last successful refresh</dt><dd>{status?status.last_refreshed_at?new Date(status.last_refreshed_at).toLocaleString():'Never created':error?'Unavailable':'Loading…'}</dd></div>{status?.refreshed_by&&<div><dt>Created by</dt><dd>{status.refreshed_by}</dd></div>}{status?.last_refreshed_at&&<div><dt>Examples</dt><dd>{status.charts} charts · {status.dashboards.length} dashboards</dd></div>}</dl>{status?.dashboards?.map((d:any)=><small key={d.id} style={{display:'block'}}>{d.title}</small>)}<p className="muted">Open Report → Self Service Reporting to view the dashboards. Charts use live data; the refresh date records creation of the demo definitions.</p>{error&&<p role="alert">{error} <button type="button" onClick={refresh}>Retry status</button></p>}</div><button type="button" className="primary" disabled={busy} onClick={create}>{creating?'Creating Superset demo…':'Create Superset demo'}</button></article>;
}

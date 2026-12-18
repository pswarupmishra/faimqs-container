import React,{useEffect,useState} from 'react';
export async function openSuperset(api:string,fetcher:any){
 const name='faiqm_superset_'+Date.now();const workbook=window.open('about:blank',name);
 if(!workbook)throw new Error('Allow popups for FAIQM, then open the workbook again.');
 workbook.opener=null;
 try{
  const response=await fetcher(api+'/reports/self-service/launch',{method:'POST'});const data=await response.json();
  if(!response.ok)throw new Error(data.detail||'Unable to open Superset');
  const base=data.public_url||`${window.location.protocol}//${window.location.hostname}:${data.port}`;
  const target=new URL('/faiqm/launch',base);
  if(!['http:','https:'].includes(target.protocol))throw new Error('Invalid Superset public URL');
  const form=document.createElement('form');form.method='POST';form.action=target.toString();form.target=name;
  const input=document.createElement('input');input.type='hidden';input.name='ticket';input.value=data.ticket;form.appendChild(input);document.body.appendChild(form);form.submit();form.remove();
 }catch(error){workbook.close();throw error}
}
export default function SelfServiceReporting({api,fetcher,error:initialError=''}:any){
 const [status,setStatus]=useState<any>(null),[error,setError]=useState(initialError),[busy,setBusy]=useState(false);
 useEffect(()=>{fetcher(api+'/reports/self-service/status').then(async(r:Response)=>{const body=await r.json();if(!r.ok)throw new Error(body.detail||'Unable to load reporting status');setStatus(body)}).catch((e:Error)=>setError(e.message))},[api,fetcher]);
 useEffect(()=>setError(initialError),[initialError]);
 const open=async()=>{setBusy(true);setError('');try{await openSuperset(api,fetcher)}catch(e){setError(e instanceof Error?e.message:'Unable to launch Superset')}finally{setBusy(false)}};
 return <section className="panel selfServiceReporting"><div className="panelTitle"><div><span className="eyebrow">NATIVE ANALYTICS WORKSPACE</span><h2>Self Service Reporting</h2><p className="muted">Build charts and dashboards with Apache Superset using the full sample history.</p></div><span className="badge">{status?.ready?'Dataset ready':'Setup required'}</span></div>{error&&<p className="message" role="alert">{error}</p>}<div className="selfServiceHero"><div><h3>FAIQM sample workbook</h3><p>Use Superset’s native chart builder, filters, aggregations, visualizations and dashboard editor. Save and edit your own charts and dashboards.</p><button className="primary" disabled={busy||!status?.ready} onClick={open}>{busy?'Opening…':'Open Superset workbook ↗'}</button></div><dl><div><dt>Data access</dt><dd>Read only · one managed dataset</dd></div><div><dt>History</dt><dd>Initial samples, resamples and final flags</dd></div><div><dt>Connection</dt><dd>Follows the active FAIQM PostgreSQL database</dd></div></dl></div><div className="selfServiceNote"><h3>Dataset grain</h3><p>Each row represents one sample and specification attribute, including samples without entered results. Use <b>Distinct samples</b> or <code>COUNT(DISTINCT sample_id)</code> when counting samples. Data is queried live; the workbook’s display/query limits do not truncate the underlying dataset.</p><p>Database and dataset creation, uploads and SQL Lab are disabled. Source records and laboratory results cannot be edited from this workspace. Charts and dashboards are saved separately in Superset’s persistent PostgreSQL metadata database.</p>{status&&!status.ready&&<p role="status">{status.message} Start the complete Docker deployment, or configure the local Superset runtime.</p>}</div></section>
}

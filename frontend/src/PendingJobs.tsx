import PopupBrand from './PopupBrand';
import React,{useEffect,useMemo,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import {useReportLocations} from './ReportScope';
import LocationTreeFilter from './LocationTreeFilter';
import './pending-jobs.css';

const actions:Record<string,[string,string]>={
 receipt_submission:['Submit receipt for sampling','Store'],sample_creation:['Create sample','Sampling'],
 sample_collection:['Collect sample','Sampling'],send_to_lab:['Dispatch sample to lab','Sampling'],
 lab_receipt:['Receive sample in lab','Laboratory'],testing:['Start testing','Laboratory'],
 result_entry:['Enter test results','Laboratory'],result_submission:['Submit results','Laboratory'],
 lab_approval:['Review and approve results','Lab approval'],quality_disposition:['Record quality disposition','Quality'],
 final_marking:['Verify and mark final sample','Quality'],on_hold:['Review hold and decide next step','Quality'],
 other_pending:['Check workflow history','Review']
};
type Job={final_sample:string|null;stages:number[];mid:string;original:string;receipt:string;received:string;sequence:number;material:string;supplier:string;
 location:string;batch:string;internal:string;quantity:string;po:string;grn:string;vehicle:string;spec:string;
 sample:string;kind:string;status:string;inspection:string;release:string;missing:string[];remarks:string[];
 actor:string;action:string;since:string|null};
type Snapshot={as_of:string;jobs:Job[]};
const defaults={urgent:24,warning:8,first:''};
const stamp=(date:string)=>new Date(date).toLocaleString('en-GB',{timeZone:'Asia/Kolkata',day:'2-digit',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'});
function age(h:number){
 if(h<0)return 'Unknown';
 if(h<1)return Math.floor(h*60)+' min';
 return h>=24?Math.floor(h/24)+'d '+Math.floor(h%24)+'h':Math.floor(h)+'h '+Math.floor(h*60%60)+'m';
}
const teams=[...new Set(Object.values(actions).map(a=>a[1]))];
const size=20;
const steps=[
 'Receipt created','Submitted for sampling','Sample created','Sample collected','Sent to lab',
 'Received at lab','Testing started','Results saved','Results submitted','Results approved','Quality disposition'
];
const nextStep:Record<string,number>={
 receipt_submission:2,sample_creation:3,sample_collection:4,send_to_lab:5,lab_receipt:6,
 testing:7,result_entry:8,result_submission:9,lab_approval:10,quality_disposition:11,on_hold:11
};
function StageTracker({j}:{j:Job}){
 const next=nextStep[j.action];
 const states=steps.map((_,i)=>{
  const n=i+1;
  if(n===next)return j.action==='on_hold'?'On hold':'Next';
  if(j.stages?.includes(n))return 'Done';
  return next&&n>next?'Remaining':'Unverified';
 });
 const done=states.filter(s=>s==='Done').length;
 return <section className="pjTrack" aria-label="MID lifecycle progress">
  <div><b>{j.sequence?'Resample '+j.sequence:'Initial receipt'} · {done} of 11 stages complete</b>
   <span>{11-done} open or unverified</span></div>
  <ol>{steps.map((label,i)=><li key={label} data-state={states[i]} aria-current={next===i+1?'step':undefined}>
    <b>{i+1}</b>{label}<small>{states[i]==='Done'?'✓ Done':states[i]}</small>
  </li>)}</ol>
  <div className="pjFinal" data-marked={!!j.final_sample}>
   <b>{j.final_sample?'✓ Sample marked final · '+j.final_sample:j.action==='final_marking'?'Next · Mark sample final':'○ Sample not marked final'}</b>
   <span>Completion requires both a final sample and a terminal quality disposition.</span>
  </div>
 </section>
}
function Details({j}:{j:Job}){
 const fields=[
 ['Material ID',j.mid],['Original receipt',j.original+' · '+j.received.slice(0,10)],['Current receipt',j.receipt+' · Sequence '+j.sequence],
 ['Sample',[j.sample||'No sample',j.kind,j.status].filter(Boolean).join(' · ')],
 ['Location',j.location],['Supplier',j.supplier],['Supplier / internal batch',j.batch+' / '+j.internal],
 ['PO / GRN / vehicle',[j.po,j.grn,j.vehicle].map(v=>v||'—').join(' / ')],['Quantity / specification',j.quantity+' · '+j.spec],
 ['Inspection / release',j.inspection+' · '+j.release],['Last recorded by',j.actor||'—'],['Pending since',j.since?stamp(j.since)+' IST':'Time unavailable']
 ];
 return <><StageTracker j={j}/><dl>{fields.map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
 {j.missing.length>0&&<p><b>Required results outstanding</b> · {j.missing.join(', ')}</p>}
 {j.remarks.map((v,i)=><p key={i}>{v}</p>)}</>
}
export default function PendingJobs({api,userId,fetcher}:{api:string;userId:string;fetcher:typeof fetch}){
 const scope=useReportLocations('pending-jobs',userId,api,fetcher);
 const storage='pending.priority.v1:'+api+':'+userId;
 const [rule,setRule]=useState(()=>{try{return JSON.parse(localStorage.getItem(storage)||'null') as typeof defaults||defaults}catch{return defaults}});
 const [draft,setDraft]=useState(rule),gear=useRef<HTMLDialogElement>(null);
 const [data,setData]=useState<Snapshot>(),[error,setError]=useState(''),[refresh,reload]=useState(0);
 const [team,setTeam]=useState(''),[task,setTask]=useState(''),[search,setSearch]=useState(''),[priority,setPriority]=useState(''),[page,setPage]=useState(0);
 const [print,setPrint]=useState(''),[notice,setNotice]=useState('');
 useEffect(()=>{
  const c=new AbortController();
  setPage(0);setData(undefined);setError('');
  const params=new URLSearchParams();
  if(scope.selected!==null)params.set('store_ids',scope.selected.join(','));
  fetcher(api+'/reports/pending-jobs?'+params,{signal:c.signal}).then(async r=>{
   if(!r.ok){
    if(!c.signal.aborted)setError('Could not load jobs (HTTP '+r.status+'). Refresh to retry.');
    return;
   }
   const result=await r.json();
   if(!c.signal.aborted)setData(result);
  }).catch(()=>{if(!c.signal.aborted)setError('Could not load jobs. Refresh to retry.')});
  return ()=>c.abort();
 },[api,fetcher,scope.selected,refresh]);
 const ranked=useMemo(()=>{
  if(!data)return [];
  const query=search.trim().toLowerCase();
  return data.jobs.map(j=>{
   const [action,owner]=actions[j.action]||actions.other_pending;
   const hours=j.since?(Date.parse(data.as_of)-Date.parse(j.since))/3600000:-1;
   const band=hours<0?'Check age':hours>=rule.urgent?'Urgent':hours>=rule.warning?'Due soon':'Routine';
   return {j,action,owner,hours,band};
  }).filter(({j,owner,action})=>(!team||owner===team)&&(!task||task===j.action)&&
   (!query||[...Object.values(j),owner,action].join(' ').toLowerCase().includes(query)))
   .sort((a,b)=>Number(b.owner===rule.first)-Number(a.owner===rule.first)||b.hours-a.hours||a.j.mid.localeCompare(b.j.mid));
 },[data,search,team,task,rule]);
 const rows=priority?ranked.filter(r=>r.band===priority):ranked;
 const visible=rows.slice(page*size,(page+1)*size);
 const paper=print==='all'?rows:visible;
 useEffect(()=>{
  if(!print)return;
  const done=()=>setPrint('');
  window.addEventListener('afterprint',done);
  const timer=setTimeout(()=>window.print(),100);
  return ()=>{clearTimeout(timer);window.removeEventListener('afterprint',done)};
 },[print]);
 const order=(rule.first?rule.first+' first · ':'')+'Oldest first';
 return <section className="panel pj">
  <header><div><small>LABORATORY OPERATIONS</small><h2>Pending Jobs</h2>
  <span>{data?'As of '+stamp(data.as_of)+' IST':'Live queue'} · One next action per open MID</span></div>
  <div className="pjTools"><button onClick={()=>{reload(n=>n+1);scope.setAttempt(n=>n+1)}}>Refresh</button>
  <button aria-label="Priority settings" title="Priority settings" onClick={()=>{setDraft(rule);gear.current?.showModal()}}>
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" aria-hidden="true"><path d="M10 2h4l.6 2.6 2 .9 2.4-1.3 2.8 3-1.4 2.2.8 2 2 .6v3l-2.7.6-1 2 .9 2-3 2-2-1.5-2 .5L13 23H9l-.5-2.8-2-.9-2 1-2.5-3 1.4-2.1-.7-2L1 12V9l2.7-.5 1-2-.8-2 3-2 2 1.5Z"/><circle cx="12" cy="12" r="4"/></svg></button>
  <button className="primary" disabled={!visible.length} onClick={()=>setPrint('page')} title="Print current page on A4">Print A4</button></div></header>
  <div className="pjFilters" onChange={()=>setPage(0)}>
   <LocationTreeFilter locations={scope.locations} selected={scope.selected} onChange={scope.change} disabled={scope.busy||!!scope.error}/>
   <label>Team<select value={team} onChange={e=>{setTeam(e.target.value);setTask('')}}><option value="">All teams</option>{teams.map(t=><option key={t}>{t}</option>)}</select></label>
   <label>Next action<select value={task} onChange={e=>setTask(e.target.value)}><option value="">All actions</option>{Object.entries(actions).filter(([,a])=>!team||a[1]===team).map(([k,a])=><option key={k} value={k}>{a[0]}</option>)}</select></label>
   <label>Search<input type="search" placeholder="MID, sample, batch, supplier…" value={search} onChange={e=>setSearch(e.target.value)}/></label>
  </div>
  {scope.error&&<p role="alert">{scope.error}</p>}
  {notice&&<p>{notice}</p>}
  {error?<p role="alert">{error}</p>:!data?<p role="status">Loading open MIDs and workflow times…</p>:<>
  <div className="pjBands">{['','Urgent','Due soon','Routine','Check age'].map((b,i)=><button key={b} aria-pressed={priority===b} onClick={()=>{setPriority(b);setPage(0)}}>
   {b||'All jobs'}<strong>{(b?ranked.filter(r=>r.band===b):ranked).length.toLocaleString()}</strong>
   <span>{['Matching MIDs','≥ '+rule.urgent+' hours',rule.warning+' to < '+rule.urgent+' hours','< '+rule.warning+' hours','Missing timestamp'][i]}</span>
  </button>)}</div>
  <div className="pjLine"><b>{rows.length.toLocaleString()} jobs · {order}</b><button disabled={!rows.length} onClick={()=>{if(rows.length<=size||window.confirm('Print all '+rows.length+' jobs? This may use many sheets.'))setPrint('all')}}>Print all filtered jobs</button></div>
  {visible.map(({j,action,owner,hours,band},i)=><details key={j.mid}>
   <summary><span>{page*size+i+1}</span><div><b className="pjTag" data-band={band}>{band}</b><strong title="Pending age">{age(hours)}</strong></div>
    <div><b>{action}</b><span>{owner} · {j.sequence?'Resample '+j.sequence:'Initial'}</span></div>
    <div><b>{j.material}</b><span>{j.supplier}</span></div>
    <div><b>{j.sample||j.receipt}</b><span>Batch {j.batch}</span></div></summary>
   <Details j={j}/>
  </details>)}
  {!rows.length&&<p>No pending jobs match these filters.</p>}
  <div className="pjLine"><span>Expand a job for details. Age starts at the recorded step that opened the job. Unknown ages appear last within each priority group.</span>
   <button disabled={!page} onClick={()=>setPage(page-1)}>Previous</button>{page+1} / {Math.max(1,Math.ceil(rows.length/size))}
   <button disabled={(page+1)*size>=rows.length} onClick={()=>setPage(page+1)}>Next</button></div>
  </>}
  <dialog ref={gear} aria-label="Priority settings"><form onSubmit={e=>{
   e.preventDefault();setRule(draft);setPage(0);setNotice('');
   try{localStorage.setItem(storage,JSON.stringify(draft))}catch{setNotice('Priority settings apply only until you leave this page.')}
   gear.current?.close();
  }}>
   <PopupBrand/><h2>Job priority</h2><p>Set the age bands and choose a team to move to the top. Each group runs oldest first. These preferences apply to your account in this browser.</p>
   <label>Prioritize<select value={draft.first} onChange={e=>setDraft({...draft,first:e.target.value})}><option value="">All teams equally</option>{teams.map(t=><option key={t}>{t}</option>)}</select></label>
   <label>Due soon after (hours)<input type="number" min="1" required value={draft.warning||''} onChange={e=>setDraft({...draft,warning:Number(e.target.value)})}/></label>
   <label>Urgent after (hours)<input type="number" min={draft.warning+1} required value={draft.urgent||''} onChange={e=>setDraft({...draft,urgent:Number(e.target.value)})}/></label>
   <div className="pjLine"><button type="button" onClick={()=>setDraft(defaults)}>Defaults</button><button type="button" onClick={()=>gear.current?.close()}>Cancel</button><button className="primary">Save</button></div>
  </form></dialog>
  {print&&data&&createPortal(<div className="pjPaper">
   <table><thead><tr><th><img src="/jsw-group-logo.webp" width="65" alt="JSW"/>Pending Jobs · {stamp(data.as_of)} IST
    <div>{paper.length} jobs · {order} · Due soon ≥ {rule.warning}h · Urgent ≥ {rule.urgent}h</div></th></tr></thead>
   <tbody>{paper.map(({j,action,owner,hours,band},i)=><tr key={j.mid}><td>
    <b>□ {(print==='all'?0:page*size)+i+1}. {action} · {owner} · {j.material}</b>
    <strong> {band} · {age(hours)}</strong><Details j={j}/></td></tr>)}</tbody></table>
  </div>,document.body)}
 </section>
}

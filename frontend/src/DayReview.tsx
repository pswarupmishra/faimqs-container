import React,{useEffect,useState} from 'react';
import {useReportLocations} from './ReportScope';
import {reviewPdf} from './dayReviewPdf';

export default function DayReview({api,userId,fetcher}:{api:string;userId:string;fetcher:typeof fetch}){
 const today=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
 const scope=useReportLocations('day-review',userId,api,fetcher);
 const [day,setDay]=useState(today),[store,setStore]=useState(''),[version,refresh]=useState(0);
 const [url,setUrl]=useState(''),[error,setError]=useState('');
 useEffect(()=>{
  const controller=new AbortController();
  let src='';
  setUrl('');setError('');
  if(!day||day>today){setError('Choose a reporting day up to today.');return}
  const params=new URLSearchParams({day});
  if(store)params.set('store_id',store);
  fetcher(api+'/reports/day-review?'+params,{signal:controller.signal}).then(async res=>{
   if(!res.ok){const body=await res.json().catch(()=>null);throw Error(typeof body?.detail==='string'?body.detail:'Could not load Day in Review ('+res.status+').')}
   const blob=await reviewPdf(await res.json());
   if(!controller.signal.aborted){src=URL.createObjectURL(blob);setUrl(src)}
  }).catch(e=>{if(!controller.signal.aborted)setError(e.message||'Unable to prepare PDF.')});
  return ()=>{controller.abort();if(src)URL.revokeObjectURL(src)};
 },[api,day,today,store,version,fetcher]);
 return <section className="panel">
  <div style={{display:'flex',alignItems:'end',flexWrap:'wrap',gap:14}}>
   <label style={{display:"grid",gap:6}}>Reporting day · IST<input type="date" value={day} max={today} onChange={e=>setDay(e.target.value)}/></label>
   <label style={{flex:'1 1 270px',minWidth:0,display:'grid',gap:6}}>Plant / SMS / Store<select value={store} onChange={e=>setStore(e.target.value)}>
    <option value="">All locations</option>
    {scope.locations.map(s=><option key={s.id} value={s.id}>{s.plant_name} / {s.sms_name} / {s.store_name}</option>)}
   </select></label>
   <button onClick={()=>{refresh(x=>x+1);scope.setAttempt(x=>x+1)}}>Refresh</button>
   {url&&<a href={url} download={'JSW-Day-in-Review-'+day+'.pdf'}>Download PDF ↓</a>}
  </div>
  <p className="muted">MID and supplier outcomes follow original receipts through the latest recorded decision. Lab activity covers the selected day in IST.</p>
  {scope.error&&<p role="alert">{scope.error}</p>}
  {error?<p role="alert">{error}</p>:url?<iframe title="Day in Review PDF" src={url+'#view=FitH'} style={{width:'100%',height:'80vh',border:0,borderRadius:12}}/>:<p role="status">Preparing the executive brief…</p>}
 </section>
}

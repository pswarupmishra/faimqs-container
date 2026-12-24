import React, {useEffect, useRef, useState} from 'react';
import FilterableTable from './FilterableTable';

export type QualityStatus = 'PASS' | 'FAIL' | 'PENDING' | 'NO_DATA';
export const qualityLabel: Record<QualityStatus, string> = {
 PASS:'Within specification', FAIL:'Deviation detected', PENDING:'Result pending or incomplete', NO_DATA:'No approved quality data'
};
export function combinedQuality(statuses: QualityStatus[]): QualityStatus {
 if(statuses.includes('FAIL')) return 'FAIL';
 if(statuses.length && statuses.every(s=>s==='PASS')) return 'PASS';
 return statuses.some(s=>s!=='NO_DATA')?'PENDING':'NO_DATA';
}

function QualityCheckIcon({status}:{status:QualityStatus}){
 return <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
   <path d="M9 4H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2h-3"/><rect x="9" y="2" width="6" height="4" rx="1"/>
   {status==='FAIL'?<path d="m9 11 6 6m0-6-6 6"/>:status==='PENDING'?<path d="M12 10v5m0 3h.01"/>:status==='NO_DATA'?<path d="M9 14h6"/>:<path d="m8 14 3 3 5-6"/>}
  </svg>;
}
export function QualityCheckButton({status,expanded,onClick}:{status:QualityStatus;expanded:boolean;onClick:()=>void}){
 const label='Quality check: '+qualityLabel[status];
 return <button type="button" className="mlQualityButton" data-quality={status} aria-label={label} title={label} aria-expanded={expanded} aria-controls={expanded?'ml-disposition-quality':undefined} onClick={onClick}><QualityCheckIcon status={status}/></button>;
}
export function QualityCheckLegend(){
 return <div className="mlQualityLegend" role="group" aria-label="Quality check legend"><strong>Quality check</strong>{(Object.keys(qualityLabel) as QualityStatus[]).map(status=><span className="mlQualityLegendItem" key={status} data-quality={status}><QualityCheckIcon status={status}/><span>{qualityLabel[status]}</span></span>)}</div>;
}

type Test={specification_attribute_id:string;code:string;name:string;uom:string|null;lsl:number|null;aim_value:number|null;target_value:string|null;usl:number|null;result:number|string|null;evaluation:string};
type Sample={sample_id:string;sample_no:string;status:QualityStatus;tests:Test[]};
type Decision={event_id:string;receipt_no:string;sequence:number;spec_version:string;changed_at:string;status:QualityStatus;samples:Sample[]};
const dateTime=(value:string)=>new Date(value).toLocaleString('en-IN',{timeZone:'Asia/Kolkata',day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false})+' IST';
const sequence=(n:number)=>n===0?'S0':'R'+n;

function ComparisonTable({tests}:{tests:Test[]}){
 return <div className="tablewrap mlQualityTableScroll"><FilterableTable className="mlQualityTable">
  <thead><tr><th>Attribute</th><th>Min</th><th>Aim / Target</th><th>Max</th><th>Actual</th><th>Evaluation</th></tr></thead>
  <tbody>{tests.map(test=><tr className={test.evaluation==='FAIL'?'comparisonFail':test.evaluation==='PASS'?'comparisonPass':'comparisonPending'} key={test.specification_attribute_id}>
   <td><span className="mlQualityAttribute"><span><b>{test.code}</b>{test.uom&&' · '+test.uom}</span><small>{test.name}</small></span></td><td>{test.lsl??'—'}</td><td>{test.aim_value??test.target_value??'—'}</td><td>{test.usl??'—'}</td><td className="actualValue">{test.result??'Pending'}</td><td><span className="badge" data-status={test.evaluation}>{test.evaluation}</span></td>
  </tr>)}</tbody></FilterableTable>{!tests.length&&<div className="mlEmpty">No quality attributes are available for comparison.</div>}</div>;
}

export function DispositionQuality({mid,day,api,fetcher,onClose}:{mid:string;day:string;api:string;fetcher:typeof fetch;onClose:()=>void}){
 const [events,setEvents]=useState<Decision[]>([]),[busy,setBusy]=useState(true),[error,setError]=useState(''),[retry,setRetry]=useState(0);
 const panel=useRef<HTMLElement>(null);
 useEffect(()=>{panel.current?.scrollIntoView({block:'nearest',inline:'nearest'})},[]);
 const [eventId,setEventId]=useState(''),[sampleId,setSampleId]=useState('');
 useEffect(()=>{
  const controller=new AbortController();let active=true;
  setBusy(true);setError('');setEvents([]);setEventId('');setSampleId('');
  fetcher(api+'/reports/mid-lifecycle/disposition-quality?'+new URLSearchParams({mid,day}),{signal:controller.signal})
   .then(async r=>{const body=await r.json();if(!r.ok)throw Error(typeof body.detail==='string'?body.detail:'Unable to load quality comparison');return body.events as Decision[]})
   .then(items=>{if(active){setEvents(items);setEventId(items[0]?.event_id||'')}})
   .catch(e=>{if(active)setError(e.message||'Unable to load quality comparison')})
   .finally(()=>{if(active)setBusy(false)});
  return()=>{active=false;controller.abort()};
 },[mid,day,api,fetcher,retry]);
 const event=events.find(e=>e.event_id===eventId),sample=event?.samples.find(s=>s.sample_id===sampleId)||event?.samples[0];
 return <section ref={panel} id="ml-disposition-quality" className="mlQualityPanel" aria-label="Disposition quality check" onKeyDown={e=>{if(e.key==='Escape'){e.stopPropagation();onClose()}}}>
  <header className="mlQualityHeader"><div><h3>Specification vs Actual</h3>{event&&<p>{sample&&sample.sample_no+' · '}{event.receipt_no}</p>}</div>
   {event&&<span className="mlQualityStatus" data-quality={event.status}>{qualityLabel[event.status]}</span>}
   <button type="button" className="mlQualityClose" onClick={onClose} aria-label="Close quality comparison">×</button>
  </header>
  {busy?<div className="mlEmpty" role="status">Loading quality comparison…</div>:error?<div className="mlEmpty" role="alert">{error} <button type="button" onClick={()=>setRetry(n=>n+1)}>Retry</button></div>:!event?<div className="mlEmpty">No recorded disposition quality data is available.</div>:<>
   {(events.length>1||event.samples.length>1)&&<div className="mlQualitySelectors">
    {events.length>1&&<label>Disposition event <select value={eventId} onChange={e=>{setEventId(e.target.value);setSampleId('')}}>{events.map(e=><option key={e.event_id} value={e.event_id}>{sequence(e.sequence)} · {e.receipt_no} · {dateTime(e.changed_at)} · {qualityLabel[e.status]}</option>)}</select></label>}
    {event.samples.length>1&&<label>Sample <select value={sample?.sample_id||''} onChange={e=>setSampleId(e.target.value)}>{event.samples.map(s=><option key={s.sample_id} value={s.sample_id}>{s.sample_no} · {qualityLabel[s.status]}</option>)}</select></label>}
   </div>}
   <dl className="mlQualityInfo">
    <div><dt>Specification version</dt><dd>{event.spec_version}</dd></div>
    <div><dt>Sequence</dt><dd>{sequence(event.sequence)}</dd></div>
    <div><dt>Disposition date (IST)</dt><dd><time dateTime={event.changed_at}>{dateTime(event.changed_at).replace(/ IST$/,'')}</time></dd></div>
    {sample&&sample.status!==event.status&&<div className="mlQualitySampleStatus"><dt>Sample evaluation</dt><dd><span className="mlQualityStatus" data-quality={sample.status}>{qualityLabel[sample.status]}</span></dd></div>}
   </dl>
   {sample?<ComparisonTable key={event.event_id+'-'+sample.sample_id} tests={sample.tests}/>:<div className="mlEmpty">No sample approval was recorded for this disposition. No quality result has been inferred.</div>}
  </>}
 </section>;
}

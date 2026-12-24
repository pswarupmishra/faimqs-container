import React, {useEffect, useId, useLayoutEffect, useRef, useState} from 'react';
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
 return <div className="mlQualityLegend" role="group" aria-label="Quality check legend"><strong>Quality check icons</strong>{(Object.keys(qualityLabel) as QualityStatus[]).map(status=><span className="mlQualityLegendItem" key={status} data-quality={status}><QualityCheckIcon status={status}/><span>{status==='FAIL'?'Deviation detected (at least one failed attribute)':qualityLabel[status]}</span></span>)}</div>;
}

type Test={specification_attribute_id:string;code:string;name:string;uom:string|null;lsl:number|null;aim_value:number|null;target_value:string|null;usl:number|null;result:number|string|null;evaluation:string};
type Sample={sample_id:string;sample_no:string;status:QualityStatus;tests:Test[]};
type Decision={event_id:string;receipt_no:string;sequence:number;spec_version:string;changed_at:string;status:QualityStatus;samples:Sample[]};
const dateTime=(value:string)=>new Date(value).toLocaleString('en-IN',{timeZone:'Asia/Kolkata',day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false})+' IST';
const sequence=(n:number)=>n===0?'S0':'R'+n;
const dispositionLabels={
 ACCEPTED:'Accepted', REJECTED:'Rejected', ACCEPTED_WITH_DEVIATION:'Accepted with deviation',
 CONDITIONALLY_ACCEPTED:'Conditionally accepted', ON_HOLD:'On hold'
} as const;
type DispositionStatus=keyof typeof dispositionLabels;

function DispositionStatusBadge({event}:{event:QualityEventRef|undefined}){
 // Use the recorded inspection status transition for this event, not today's receipt status or test evaluation.
 const recorded=event?.changes.find(c=>c.field==='Inspection status')?.after;
 const status=recorded&&Object.prototype.hasOwnProperty.call(dispositionLabels,recorded)?recorded as DispositionStatus:null;
 return <span className="mlQualityDisposition" role="status" aria-label="Quality disposition"><span className="mlQualityStatus" data-disposition={status??'NOT_RECORDED'}>{status?dispositionLabels[status]:'Not recorded'}</span></span>;
}

function ComparisonTable({tests}:{tests:Test[]}){
 return <div className="tablewrap mlQualityTableScroll"><FilterableTable className="mlQualityTable">
  <thead><tr><th>Attribute</th><th>Min</th><th>Aim / Target</th><th>Max</th><th>Actual</th><th>Evaluation</th></tr></thead>
  <tbody>{tests.map(test=><tr className={test.evaluation==='FAIL'?'comparisonFail':test.evaluation==='PASS'?'comparisonPass':'comparisonPending'} key={test.specification_attribute_id}>
   <td><span className="mlQualityAttribute"><span><b>{test.code}</b>{test.uom&&' · '+test.uom}</span><small>{test.name}</small></span></td><td>{test.lsl??'—'}</td><td>{test.aim_value??test.target_value??'—'}</td><td>{test.usl??'—'}</td><td className="actualValue">{test.result??'Pending'}</td><td><span className="badge" data-status={test.evaluation}>{test.evaluation}</span></td>
  </tr>)}</tbody></FilterableTable>{!tests.length&&<div className="mlEmpty">No quality attributes are available for comparison.</div>}</div>;
}

export type QualityEventRef={id:string;day:string;changed_at:string;sample_no:string|null;quality_status?:QualityStatus;changes:{field:string;before:string|null;after:string|null}[]};
export type QualitySampleSet={sequence:number;receipt_no:string;events:QualityEventRef[]};
type TabItem={id:string;label:string;detail?:string;title?:string};

function QualityTabs({items,activeId,onSelect,label,baseId,panelId}:{items:TabItem[];activeId:string;onSelect:(id:string)=>void;label:string;baseId:string;panelId:string}){
 return <div className="mlQualityTabs" role="tablist" aria-label={label} onKeyDown={e=>{
  const buttons=Array.from(e.currentTarget.querySelectorAll<HTMLButtonElement>('[role="tab"]'));
  const index=buttons.indexOf(e.target as HTMLButtonElement);
  if(index<0)return;
  const next=e.key==='ArrowRight'?(index+1)%items.length:e.key==='ArrowLeft'?(index-1+items.length)%items.length:e.key==='Home'?0:e.key==='End'?items.length-1:-1;
  if(next<0)return;
  e.preventDefault();onSelect(items[next].id);buttons[next].focus();
 }}>
  {items.map(item=><button key={item.id} id={baseId+'-'+item.id} type="button" role="tab" aria-selected={item.id===activeId} aria-controls={panelId} tabIndex={item.id===activeId?0:-1} className="mlQualityTab" title={item.title} onClick={()=>onSelect(item.id)}>
   <span>{item.label}</span>{item.detail&&<small>{item.detail}</small>}
  </button>)}
 </div>;
}

export function DispositionQuality({mid,sets,requestedSequence,requestedEventId,api,fetcher,onClose}:{mid:string;sets:QualitySampleSet[];requestedSequence:number;requestedEventId:string;api:string;fetcher:typeof fetch;onClose:()=>void}){
 const panel=useRef<HTMLElement>(null),lastHeight=useRef(0),uid=useId();
 const [selection,setSelection]=useState<{requestedEventId:string;activeSequence:number;eventIds:Record<number,string>}>(()=>({requestedEventId,activeSequence:requestedSequence,eventIds:{[requestedSequence]:requestedEventId}}));
 // A new graph click selects its exact event without remounting the panel or clearing loaded days.
 // Adjust during render so no previous sample's results can flash on the new selection.
 if(selection.requestedEventId!==requestedEventId){
  setSelection(old=>({...old,requestedEventId,activeSequence:requestedSequence,eventIds:{...old.eventIds,[requestedSequence]:requestedEventId}}));
 }
 const {activeSequence,eventIds}=selection;
 const [sampleIds,setSampleIds]=useState<Record<string,string>>({});
 const activeSet=sets.find(s=>s.sequence===activeSequence);
 // Preserve the exact clicked event. Other sets default to their latest recorded disposition.
 const selectedEvent=activeSet?.events.find(e=>e.id===eventIds[activeSequence])||activeSet?.events.slice(-1)[0];
 const day=selectedEvent?.day;
 const [responses,setResponses]=useState<Record<string,{events:Decision[];error?:string}>>({});
 const response=day?responses[day]:undefined;
 const event=response?.events.find(e=>e.event_id===selectedEvent?.id&&e.sequence===activeSequence);
 const sample=event?.samples.find(s=>s.sample_id===sampleIds[event.event_id])||
  event?.samples.find(s=>s.sample_no===selectedEvent?.sample_no)||event?.samples[0];
 const busy=!!day&&!response;
 const sampleNo=sample?.sample_no||selectedEvent?.sample_no;
 const comparisonStatus=event?.status||(busy?selectedEvent?.quality_status:undefined);
 // Reveal the panel on first open only; moving between dispositions does not scroll.
 useEffect(()=>{panel.current?.scrollIntoView({block:'nearest',inline:'nearest'})},[]);
 // Retain the last settled height while an uncached day loads, so the page does not
 // collapse around the loader. Never display a previous event's results as the new one.
 useLayoutEffect(()=>{
  const el=panel.current;if(!el||busy)return;
  const measure=()=>{lastHeight.current=el.getBoundingClientRect().height};
  measure();const observer=new ResizeObserver(measure);observer.observe(el);return()=>observer.disconnect();
 },[busy]);
 useEffect(()=>{
  if(!day||responses[day])return;
  const controller=new AbortController();let active=true;
  fetcher(api+'/reports/mid-lifecycle/disposition-quality?'+new URLSearchParams({mid,day}),{signal:controller.signal})
   .then(async r=>{const body=await r.json();if(!r.ok)throw Error(typeof body.detail==='string'?body.detail:'Unable to load quality comparison');return body.events as Decision[]})
   .then(items=>{if(active)setResponses(old=>({...old,[day]:{events:items}}))})
   .catch(e=>{if(active)setResponses(old=>({...old,[day]:{events:[],error:e.message||'Unable to load quality comparison'}}))});
  return()=>{active=false;controller.abort()};
 },[mid,day,api,fetcher,responses]);
 const setTabs=sets.map(s=>{
  const reference=s.events.find(e=>e.id===eventIds[s.sequence])||s.events.slice(-1)[0];
  return {id:String(s.sequence),label:sequence(s.sequence),title:s.receipt_no+(reference?' · '+dateTime(reference.changed_at):' · No recorded disposition')};
 });
 const setTabId=uid+'-set',setPanelId=uid+'-set-panel',sampleTabId=uid+'-sample',samplePanelId=uid+'-sample-panel';
 const retry=()=>{if(day)setResponses(old=>{const next={...old};delete next[day];return next})};
 return <section ref={panel} id="ml-disposition-quality" className="mlQualityPanel" style={busy?{minHeight:lastHeight.current||260,alignContent:'start'}:undefined} aria-label="Disposition quality check" onKeyDown={e=>{if(e.key==='Escape'){e.stopPropagation();onClose()}}}>
  <header className="mlQualityHeader"><div><h3>Specification vs Actual</h3>{activeSet&&<p className="mlQualitySubtitle"><span>{sampleNo&&sampleNo+' · '}{activeSet.receipt_no}</span><DispositionStatusBadge event={selectedEvent}/></p>}</div>
   {comparisonStatus&&<span className="mlQualityStatus" data-quality={comparisonStatus}>{qualityLabel[comparisonStatus]}</span>}
   <button type="button" className="mlQualityClose" onClick={onClose} aria-label="Close quality comparison">×</button>
  </header>
  <QualityTabs items={setTabs} activeId={String(activeSequence)} onSelect={id=>setSelection(old=>({...old,activeSequence:Number(id)}))} label="Sample sets" baseId={setTabId} panelId={setPanelId}/>
  <div className="mlQualityTabPanel" id={setPanelId} role="tabpanel" aria-busy={busy} aria-labelledby={setTabId+'-'+activeSequence}>
   {activeSet&&activeSet.events.length>1&&<div className="mlQualitySelectors"><label>Disposition event <select value={selectedEvent?.id||''} onChange={e=>{const id=e.target.value;setSelection(old=>({...old,eventIds:{...old.eventIds,[activeSequence]:id}}))}}>{activeSet.events.map(e=><option key={e.id} value={e.id}>{dateTime(e.changed_at)}{e.sample_no?' · '+e.sample_no:''} · {qualityLabel[e.quality_status||'NO_DATA']}</option>)}</select></label></div>}
   {busy?<div className="mlEmpty" role="status">Loading quality comparison…</div>:response?.error?<div className="mlEmpty" role="alert">{response.error} <button type="button" onClick={retry}>Retry</button></div>:!event?<div className="mlEmpty">{selectedEvent?'No recorded quality comparison is available for this disposition.':'No disposition has been recorded for this sample set.'}</div>:<>
    {event.samples.length>1&&<QualityTabs items={event.samples.map(s=>({id:s.sample_id,label:s.sample_no,title:qualityLabel[s.status]}))} activeId={sample?.sample_id||''} onSelect={id=>setSampleIds(old=>({...old,[event.event_id]:id}))} label="Samples in selected set" baseId={sampleTabId} panelId={samplePanelId}/>}
    <div className="mlQualityTabPanel" id={event.samples.length>1?samplePanelId:undefined} role={event.samples.length>1?'tabpanel':undefined} aria-labelledby={event.samples.length>1?sampleTabId+'-'+sample?.sample_id:undefined}>
     <dl className="mlQualityInfo">
      <div><dt>Specification version</dt><dd>{event.spec_version}</dd></div>
      <div><dt>Sequence</dt><dd>{sequence(event.sequence)}</dd></div>
      <div><dt>Disposition date (IST)</dt><dd><time dateTime={event.changed_at}>{dateTime(event.changed_at).replace(/ IST$/,'')}</time></dd></div>
      {sample&&sample.status!==event.status&&<div className="mlQualitySampleStatus"><dt>Sample evaluation</dt><dd><span className="mlQualityStatus" data-quality={sample.status}>{qualityLabel[sample.status]}</span></dd></div>}
     </dl>
     {sample?<ComparisonTable key={event.event_id+'-'+sample.sample_id} tests={sample.tests}/>:<div className="mlEmpty">No sample approval was recorded for this disposition. No quality result has been inferred.</div>}
    </div>
   </>}
  </div>
 </section>;
}

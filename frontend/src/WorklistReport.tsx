import React,{useEffect,useMemo,useRef,useState} from 'react';
import LocationTreeFilter from './LocationTreeFilter';
import {useReportLocations} from './ReportScope';
import DailyGridColumnFilter from './DailyGridColumnFilter';
import {Column,ColumnFilters,ColumnFilter,GridSort,uniqueValues,visibleRows,sumNodeCounts} from './dailyGridFilters';
import './daily-report.css';
import './worklist-report.css';

type Mid={mid:string;receipt_no:string;latest_receipt_no:string;latest_receipt_id:string;sequence:number;bucket:string;pending_since:string|null;days_pending:number|null};
type Row={date:string;supplier_id:string;supplier_name:string;material_id:string;material_name:string;counts:Record<string,number>;mids:Mid[]};
type Report={as_of:string;cutoff:string;live:boolean;rows:Row[];totals:Record<string,number>;excluded:number};
type WorkColumn=Column<Row>&{logic:string};
const stages=[
 ['receipt_submission','Pending receipt submission','Latest receipt is in DRAFT with no sample; next action is submission for sampling.'],
 ['sample_creation','Pending sample creation','Receipt submitted but the required sample has not been created (including missing INITIAL sample).'],
 ['sample_collection','Pending sample collection','Sample is CREATED; collection has not been recorded.'],
 ['send_to_lab','Pending send to lab','Sample is COLLECTED; dispatch to laboratory is outstanding.'],
 ['lab_receipt','Pending lab receipt','Sample is SENT_TO_LAB; laboratory acknowledgement is outstanding.'],
 ['testing','Pending testing','Sample is RECEIVED_AT_LAB; testing has not started.'],
 ['result_entry','Pending result entry','Sample is TESTING and no result save is evidenced.'],
 ['result_submission','Pending result submission','Sample is TESTING with recorded result entry; submission is outstanding. Entry may be partial; the submission workflow still validates mandatory tests.'],
 ['lab_approval','Pending lab approval','Sample results have been submitted but not approved by the laboratory.'],
 ['quality_disposition','Pending quality disposition','Lab approval exists, but terminal quality disposition is not complete. Acceptance, rejection, conditional acceptance and deviation acceptance are terminal.'],
 ['final_marking','Pending final sample marking','Latest sequence has an approved sample and matching terminal disposition, but no eligible sample is marked final.'],
 ['on_hold','On hold','Latest receipt is ON_HOLD, which is not a terminal quality disposition.'],
 ['other_pending','Other pending','The MID is known to be incomplete but its state does not map to a standard next action.'],
] as const;
const pendingKeys=new Set<string>(stages.map(s=>s[0]));
const formatCount=(n:number)=>n.toLocaleString('en-IN');
const formatDate=(day:string)=>new Date(day+'T00:00:00Z').toLocaleDateString('en-IN',{timeZone:'UTC',day:'numeric',month:'short',year:'numeric'});
const today=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
const shift=(day:string,n:number)=>{const d=new Date(day+'T00:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)};
const numberColumn=(key:string,label:string,logic:string):WorkColumn=>({key,label,logic,kind:'number',value:r=>r.counts[key]??0,format:v=>formatCount(Number(v))});
const cols:WorkColumn[]=[
 {key:'date',label:'MID date',kind:'date',value:r=>r.date,format:v=>formatDate(String(v)),logic:'Calendar date of the original sequence-0 receipt (IST receipt-date convention). A later resample never changes this date.'},
 {key:'supplier_name',label:'Supplier name',kind:'text',value:r=>r.supplier_name,format:String,logic:'Supplier from the original MID receipt; grouped by supplier ID, not by sample or receipt sequence.'},
 {key:'material_name',label:'Ferroalloy name',kind:'text',value:r=>r.material_name,format:String,logic:'Ferroalloy material from the original MID receipt; grouped by material ID. Only FERRO_ALLOY materials are included.'},
 numberColumn('total','Total MIDs','Count distinct eligible original MIDs in this date/supplier/material group. Total = completed + pending + history unavailable.'),
 numberColumn('completed','Lifecycle completed','Homepage lifecycle completion: an original INITIAL sample exists, the latest sequence has an approved sample, a matching terminal disposition and that approved sample is marked final. Rejected MIDs meeting these conditions are also complete.'),
 numberColumn('pending','Lifecycle pending','Sum of the mutually exclusive action-stage columns, including on hold and other pending. Excludes MIDs whose historical state is unknown.'),
 ...stages.map(([key,label,logic])=>numberColumn(key,label,logic+' Each MID is counted once, at its earliest outstanding action on the latest sequence unless complete or on hold.')),
 numberColumn('unknown','History unavailable','For past as-of dates, the recorded audit trail cannot establish a reliable state. These MIDs are neither credited as complete nor counted as known pending; current status is not substituted.'),
];
const colMap=new Map(cols.map(c=>[c.key,c]));
const nodeKeys=cols.filter(c=>c.kind==='number').map(c=>c.key);
const bucketLabel=(key:string)=>colMap.get(key)?.label??key;
const matching=(r:Row,key:string)=>r.mids.filter(m=>key==='total'||key==='date'||key==='supplier_name'||key==='material_name'||(key==='pending'?pendingKeys.has(m.bucket):m.bucket===key));
const groupKey=(r:Row)=>[r.date,r.supplier_id,r.material_id];
const stamp=(v:string|null)=>v?new Date(v).toLocaleString('en-IN',{timeZone:'Asia/Kolkata',dateStyle:'medium',timeStyle:'short'}):'Not recorded';
function Modal({label,onClose,children}:{label:string;onClose:()=>void;children:React.ReactNode}){
 const ref=useRef<HTMLDialogElement>(null);
 useEffect(()=>{const el=ref.current;el?.showModal();return()=>el?.close()},[]);
 return <dialog ref={ref} className="worklistDialog" aria-label={label} onCancel={e=>{e.preventDefault();onClose()}} onClick={e=>{if(e.target===ref.current)onClose()}}>
  <header><h3>{label}</h3><button type="button" autoFocus aria-label="Close dialog" onClick={onClose}>×</button></header>{children}
 </dialog>;
}
function WorkedExamples({column,rows,report,onClose}:{column:WorkColumn;rows:Row[];report:Report|null;onClose:()=>void}){
 return <Modal label={column.label+' — calculation logic'} onClose={onClose}>
   <div className="worklistDialogBody"><p>{column.logic}</p><p className="worklistMuted">As of {report?formatDate(report.as_of):'—'} · first {Math.min(3,rows.length)} rows of the currently filtered and sorted grid.</p>
   {rows.length===0?<p>No report rows available for a worked example. Adjust the report filters.</p>:rows.slice(0,3).map((row,i)=>{
    const members=matching(row,column.key),value=column.value(row),c=row.counts;
    const breakdown=stages.filter(([k])=>c[k]>0).map(([k,label])=>`${label}: ${c[k]}`);
    const equation=column.key==='total'?`${c.completed} completed + ${c.pending} pending + ${c.unknown} unknown = ${c.total} MIDs`:
     column.key==='pending'?(breakdown.length?breakdown.join(' + '):'No pending stages')+` = ${c.pending} MIDs`:
     column.kind==='number'?`${members.length} distinct MID(s) matching this column out of ${c.total} = ${value}`:
     `${members.length} distinct original MID(s) grouped under ${column.format(value)}`;
    return <section className="worklistExample" key={JSON.stringify(groupKey(row))}>
      <div className="worklistExampleTitle"><b>Row {i+1}</b><strong>{column.format(value)}</strong></div>
      <div className="worklistMuted">{formatDate(row.date)} · {row.supplier_name} · {row.material_name}</div>
      <p>{equation}</p>
      {members.length?<details><summary>Contributing MIDs ({members.length})</summary><ul>{members.map(m=><li key={m.mid}>{m.mid} · {m.receipt_no} · seq {m.sequence} · {bucketLabel(m.bucket)}</li>)}</ul></details>:<small>No matching MIDs in this row.</small>}
    </section>
   })}</div>
 </Modal>;
}
export default function WorklistReport({userId,api,fetcher}:{userId:string;api:string;fetcher:typeof fetch}){
 const [asOf,setAsOf]=useState(today),[from,setFrom]=useState(''),[to,setTo]=useState('');
 const [report,setReport]=useState<Report|null>(null),[loading,setLoading]=useState(true),[error,setError]=useState(''),[attempt,setAttempt]=useState(0);
 const [filters,setFilters]=useState<ColumnFilters>({}),[sort,setSort]=useState<GridSort>(null),[openColumn,setOpenColumn]=useState<string|null>(null),[info,setInfo]=useState<string|null>(null);
 const [drill,setDrill]=useState<{row:Row;key:string}|null>(null),[exporting,setExporting]=useState(false),[exportError,setExportError]=useState('');
 const {locations,selected,change,busy,error:locationError,setAttempt:setLocationAttempt}=useReportLocations('report-worklist',userId,api,fetcher);
 const stores=selected?.join(',')??null;
 const params=useMemo(()=>{const p=new URLSearchParams({as_of:asOf});if(from)p.set('date_from',from);if(to)p.set('date_to',to);if(stores!==null)p.set('store_ids',stores);return p.toString()},[asOf,from,to,stores]);
 useEffect(()=>{setFilters({});setSort(null);setOpenColumn(null);setInfo(null);setDrill(null);setExportError('')},[params]);
 useEffect(()=>{
   const controller=new AbortController();let active=true;
   setReport(null);setLoading(true);setError('');
   if((from&&from>asOf)||(to&&to>asOf)||(from&&to&&from>to)||asOf>today()){
    setError('Receipt dates must be in order and on or before the as-of date.');setLoading(false);return()=>{active=false;controller.abort()}
   }
   fetcher(api+'/reports/worklist?'+params,{signal:controller.signal}).then(async r=>{const body=await r.json();if(!r.ok)throw Error(typeof body.detail==='string'?body.detail:'Unable to load worklist.');return body as Report})
    .then(body=>{if(active)setReport(body)}).catch(e=>{if(active)setError(e.message)}).finally(()=>{if(active)setLoading(false)});
   return()=>{active=false;controller.abort()};
 },[params,api,fetcher,attempt,from,to,asOf]);
 const rows=useMemo(()=>visibleRows(report?.rows??[],cols,filters,sort),[report,filters,sort]);
 const options=useMemo(()=>new Map(cols.map(c=>[c.key,uniqueValues(report?.rows??[],c)])),[report]);
 const totals=useMemo(()=>sumNodeCounts(rows,nodeKeys),[rows]);
 const hasFilters=Object.keys(filters).length>0;
 const update=(key:string,filter:ColumnFilter|null)=>setFilters(prev=>{const next={...prev};if(filter)next[key]=filter;else delete next[key];return next});
 const clear=()=>{setFilters({});setOpenColumn(null)};
 const exportExcel=async()=>{setExporting(true);setExportError('');try{
   const r=await fetcher(api+'/reports/worklist/export?'+params,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({groups:rows.map(groupKey)})});
   if(!r.ok)throw Error('Unable to export the worklist.');
   const url=URL.createObjectURL(await r.blob()),a=document.createElement('a');a.href=url;a.download='FAiQMS-worklist-'+asOf+'.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
 }catch(e){setExportError(e instanceof Error?e.message:'Export failed')}finally{setExporting(false)}};
 const klass=(c:WorkColumn)=>c.key==='date'?'dailyReportTime':c.key==='supplier_name'?'dailyReportSupplier':c.key==='material_name'?'dailyReportMaterial':'worklistNumber';
 return <section className="dailyReport worklistReport" aria-label="MID worklist report">
   <div className="dailyReportFilters">
     <LocationTreeFilter locations={locations} selected={selected} onChange={change} disabled={busy||!!locationError}/>
     <label className="dailyReportDate">MID date from (optional)<input aria-label="MID date from" type="date" max={to||asOf} value={from} onChange={e=>setFrom(e.target.value)}/></label>
     <label className="dailyReportDate">MID date to (optional)<input aria-label="MID date to" type="date" min={from||undefined} max={asOf} value={to} onChange={e=>setTo(e.target.value)}/></label>
     <label className="dailyReportDate">As-of date (IST)<input type="date" value={asOf} max={today()} onChange={e=>{if(e.target.value)setAsOf(e.target.value)}}/></label>
     <button type="button" onClick={()=>{setFrom('');setTo('')}}>All receipt dates</button>
     <button type="button" onClick={()=>{setFrom(shift(asOf,-6));setTo(asOf)}}>Last 7 days</button>
     <button type="button" onClick={()=>setAttempt(n=>n+1)}>Refresh</button>
   </div>
   {locationError&&<div role="alert" className="dailyReportMessage">{locationError} <button onClick={()=>setLocationAttempt(n=>n+1)}>Retry locations</button></div>}
   <div className="worklistMetrics">{[['total','Total MIDs'],['completed','Lifecycle completed'],['pending','Lifecycle pending'],['unknown','History unavailable']].map(([key,label])=><div key={key}><span>{label}</span><strong className={'worklistMetric-'+key}>{report?formatCount(totals[key]):'—'}</strong></div>)}</div>
   <section className="dailyReportPanel" aria-busy={loading}>
    <header className="dailyReportHeader"><div><h2>Worklist as of {formatDate(asOf)}</h2><span>{report?(report.live?'Live snapshot · '+stamp(report.cutoff):'End of selected day (IST)')+' · '+rows.length+' grouped rows':'Loading receipt cohort…'}</span></div>
      <button type="button" onClick={()=>void exportExcel()} disabled={!report||!rows.length||exporting}>{exporting?'Exporting…':'Export Excel'}</button>
      <small>Use ⓘ for column logic and worked examples; select a count for contributing MIDs.</small>
    </header>
    {report&&(hasFilters||sort)&&<div className="dailyReportFilterStatus"><span>{rows.length} of {report.rows.length} rows {Object.keys(filters).map(k=><span className="dailyReportActiveFilter" key={k}>{colMap.get(k)?.label}<button aria-label={'Remove '+colMap.get(k)?.label+' filter'} onClick={()=>update(k,null)}>×</button></span>)}{sort&&<span className="dailyReportActiveFilter">{colMap.get(sort.key)?.label} {sort.direction==='asc'?'↑':'↓'}<button aria-label="Clear sorting" onClick={()=>setSort(null)}>×</button></span>}</span>{hasFilters&&<button onClick={clear}>Clear all filters</button>}</div>}
    {exportError&&<div className="dailyReportMessage" role="alert">{exportError}</div>}
    {error?<div className="dailyReportMessage" role="alert">{error} <button onClick={()=>setAttempt(n=>n+1)}>Retry</button></div>:<div className="dailyReportScroll" role="region" tabIndex={0} aria-label="MID worklist grid">
      <table className="dailyReportTable worklistTable"><thead><tr>{cols.map(c=><th key={c.key} className={klass(c)} scope="col" aria-sort={sort?.key===c.key?(sort.direction==='asc'?'ascending':'descending'):undefined}>
        <div className="worklistColumnHeader"><DailyGridColumnFilter columnKey={c.key} label={c.label} kind={c.kind} values={options.get(c.key)??[]} format={c.format} filter={filters[c.key]} sort={sort} open={openColumn===c.key} disabled={!report?.rows.length} onOpen={()=>setOpenColumn(c.key)} onClose={()=>setOpenColumn(null)} onApply={v=>update(c.key,v)} onSort={setSort}>{c.label}</DailyGridColumnFilter>
        <button type="button" className="worklistInfo" title={'View logic and examples for '+c.label} aria-label={'Explain '+c.label} aria-haspopup="dialog" onClick={()=>{setOpenColumn(null);setInfo(c.key)}}>ⓘ</button></div>
      </th>)}</tr></thead><tbody>
        {report&&<tr className="dailyReportTotals">{cols.map((c,i)=><td key={c.key} className={klass(c)}>{i===0?(hasFilters?'Filtered total':'Total'):c.kind==='number'?formatCount(totals[c.key]):''}</td>)}</tr>}
        {rows.map(r=><tr key={JSON.stringify(groupKey(r))}>{cols.map(c=><td key={c.key} className={klass(c)}>{c.kind==='number'?(Number(c.value(r))>0?<button className={'worklistCount '+(c.key==='completed'?'dr-accepted':c.key==='total'?'dr-blue':c.key==='unknown'?'dr-wip':'dr-deviation')} type="button" onClick={()=>setDrill({row:r,key:c.key})} aria-label={`${c.label}: ${c.value(r)} MIDs for ${r.supplier_name}, ${r.material_name}, ${formatDate(r.date)}`}>{c.format(c.value(r))}</button>:<span className="dailyReportInactive">0</span>):c.format(c.value(r))}</td>)}</tr>)}
      </tbody></table>
      {loading&&<div className="dailyReportMessage" role="status">Loading MID worklist…</div>}
      {!loading&&report&&!rows.length&&<div className="dailyReportMessage">{hasFilters?'No groups match the column filters.':'No eligible MIDs for this scope.'}</div>}
    </div>}
    <footer className="dailyReportFooter">Each row groups original MID date, supplier and ferroalloy. Pending = sum of exclusive action buckets; total = completed + pending + history unavailable. Historical states use recorded audit events; missing history is not guessed. Pending-since dates are shown only when an applicable recorded action is available.{!!report?.excluded&&<strong> {report.excluded} MID(s) excluded for incomplete/inconsistent location or original receipt.</strong>}</footer>
   </section>
   {info&&<WorkedExamples column={colMap.get(info)!} rows={rows} report={report} onClose={()=>setInfo(null)}/>}
   {drill&&<Modal label={bucketLabel(drill.key)+' · MID details'} onClose={()=>setDrill(null)}><div className="worklistDialogBody"><p>{formatDate(drill.row.date)} · {drill.row.supplier_name} · {drill.row.material_name}</p><div className="worklistDrillScroll"><table><thead><tr><th>MID</th><th>Original receipt</th><th>Latest sequence</th><th>Latest receipt</th><th>Stage</th><th>Pending since (IST)</th><th>Days pending</th></tr></thead><tbody>{matching(drill.row,drill.key).map(m=><tr key={m.mid}><td>{m.mid}</td><td>{m.receipt_no}</td><td>{m.sequence}</td><td>{m.latest_receipt_no}</td><td>{bucketLabel(m.bucket)}</td><td>{stamp(m.pending_since)}</td><td>{m.days_pending??'—'}</td></tr>)}</tbody></table></div></div></Modal>}
 </section>
}

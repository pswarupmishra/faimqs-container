import React,{useEffect,useMemo,useRef,useState} from 'react';
import LocationTreeFilter from './LocationTreeFilter';
import {useReportLocations} from './ReportScope';
import DailyGridColumnFilter from './DailyGridColumnFilter';
import {Column,ColumnFilters,ColumnFilter,GridSort,uniqueValues,visibleRows} from './dailyGridFilters';
import {Basis,Row,Mid,numericKeys,omittedActivity,aggregateRows,contributing,groupKey,worked} from './resamplingWorkloadMath';
import './daily-report.css';
import './worklist-report.css';
import './resampling-workload.css';

type Definition={label:string;logic:string};
type Report={date_from:string;date_to:string;basis:Basis;generated_at:string;rows:Row[];excluded:number;metrics:Record<string,Definition>;pending_labels:Record<string,string>;outcome_labels:Record<string,string>};
const today=()=>{
 const p=new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Kolkata',day:'2-digit',month:'2-digit',year:'numeric'}).formatToParts(new Date());const get=(type:string)=>p.find(v=>v.type===type)?.value;return [get('year'),get('month'),get('day')].join('-')
};
const shift=(day:string,n:number)=>{const d=new Date(day+'T00:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)};
const fmtDate=(d:string)=>new Date(d+'T00:00:00Z').toLocaleDateString('en-IN',{timeZone:'UTC',day:'numeric',month:'short',year:'numeric'});
const percentages=new Set(['rate','workload_pct']);
const hours=new Set(['avg_extra_tat','avg_resample_tat','lab_hours']);
const fmt=(v:number|null|string|undefined,k:string)=>v===null||v===undefined||v==='N/A'?'N/A':typeof v==='string'?v:percentages.has(k)?v.toFixed(2)+'%':hours.has(k)?v.toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2})+' h':v.toLocaleString('en-IN');
const stamp=(s:string)=>new Date(s).toLocaleString('en-IN',{timeZone:'Asia/Kolkata',dateStyle:'medium',timeStyle:'short'});
const outcomes=['ACCEPTED','ACCEPTED_WITH_DEVIATION','CONDITIONALLY_ACCEPTED','REJECTED','WIP'];
const visualDocs:Record<string,Definition>={
 frequency:{label:'Resampling frequency',logic:'Distinct MIDs grouped by the number of linked additional receipt sequences in their complete current chain. R0 includes unsampled receipts. In activity mode only active resampled MIDs are included. A MID belongs to one frequency band in the total.'},
 matrix:{label:'Supplier × ferroalloy workload matrix',logic:'Aggregate the selected metric from the same filtered date/supplier/material groups. Percentages use a distinct-MID denominator, never an average of daily percentages. Activity-mode MID counts de-duplicate across days; workload records sum. Rate thresholds are configurable review cues, not quality specification limits.'},
 outcome:{label:'Initial to latest quality disposition',logic:'Distinct resampled MIDs only. Original sequence disposition is compared to latest receipt disposition if a matching terminal decision and approved sample exist. Otherwise WIP. A committed rejection is terminal but does not release material. Pending lifecycle may still include a terminal outcome awaiting final marking. This is descriptive, not proof that an original result was wrong.'},
 pending_stages:{label:'Pending resampling workload',logic:'Resampled MIDs whose current lifecycle is not complete are allocated once to their next Worklist action. Excludes MIDs merely eligible to resample without an additional receipt. Counts de-duplicate across activity days.'},
 elements:{label:'Additional tests by element',logic:'Count entered result records on samples belonging to additional receipt sequences, using the actual configured quality attribute. In activity mode count only result entry dates in the selected groups. Each entered result record contributes to exactly one element.'},
 locations:{label:'Additional tests by location',logic:'Count entered result records on additional samples by the original MID plant/SMS/store. Chains with inconsistent locations are excluded. Location totals reconcile to the additional test count.'}
};
function Dialog({label,onClose,children}:{label:string;onClose:()=>void;children:React.ReactNode}){
 const ref=useRef<HTMLDialogElement>(null);useEffect(()=>{ref.current?.showModal();return()=>ref.current?.close()},[]);
 return <dialog className="worklistDialog" ref={ref} aria-label={label} onCancel={e=>{e.preventDefault();onClose()}} onClick={e=>{if(e.currentTarget===e.target)onClose()}}><header><h3>{label}</h3><button type="button" autoFocus aria-label="Close dialog" onClick={onClose}>×</button></header>{children}</dialog>
}
function Info({label,onClick}:{label:string;onClick:()=>void}){
 return <button type="button" className="worklistInfo" aria-label={'Explain '+label} title={'View calculation logic for '+label} aria-haspopup="dialog" onClick={onClick}>ⓘ</button>
}
function BarList({items,empty}:{items:{label:string;count:number}[];empty:string}){
 const max=Math.max(1,...items.map(i=>i.count));
 return <div className="rwBars">{items.length?items.map((item,i)=><div className="rwBarRow" key={i}><span>{item.label}</span><div className="rwBarTrack"><div style={{width:(100*item.count/max)+'%'}}/></div><b>{fmt(item.count,'total')}</b></div>):<p className="worklistMuted">{empty}</p>}</div>
}
const rowDisplay=(r:Row)=>fmtDate(r.date)+' · '+r.supplier_name+' · '+r.material_name;
export default function ResamplingWorkload({userId,api,fetcher}:{userId:string;api:string;fetcher:typeof fetch}){
 const [from,setFrom]=useState(()=>shift(today(),-6)),[to,setTo]=useState(today),[basis,setBasis]=useState<Basis>('mr'),[attempt,setAttempt]=useState(0);
 const [report,setReport]=useState<Report|null>(null),[loading,setLoading]=useState(true),[error,setError]=useState('');
 const [filters,setFilters]=useState<ColumnFilters>({}),[sort,setSort]=useState<GridSort>(null),[openColumn,setOpenColumn]=useState<string|null>(null);
 const [info,setInfo]=useState<string|null>(null),[drill,setDrill]=useState<{label:string;rows:Row[];key:string}|null>(null);
 const [matrixMetric,setMatrixMetric]=useState('rate'),[lower,setLower]=useState(15),[upper,setUpper]=useState(30);
 const [exporting,setExporting]=useState(false),[exportError,setExportError]=useState('');
 const {locations,selected,change,busy,error:locError,setAttempt:setLocAttempt}=useReportLocations('report-resampling-workload',userId,api,fetcher);
 const stores=selected?.join(',')??null;
 const params=useMemo(()=>{const p=new URLSearchParams({date_from:from,date_to:to,basis});if(stores!==null)p.set('store_ids',stores);return p.toString()},[from,to,basis,stores]);
 useEffect(()=>{setFilters({});setSort(null);setOpenColumn(null);setInfo(null);setDrill(null);setExportError('');if(basis==='activity')setMatrixMetric(v=>v==='rate'?'additional_tests':v)},[params,basis]);
 useEffect(()=>{
  let active=true;const controller=new AbortController();setLoading(true);setError('');setReport(null);
  if(!from||!to||from>to){setError('Select dates in chronological order.');setLoading(false);return()=>controller.abort()}
  fetcher(api+'/reports/resampling-workload?'+params,{signal:controller.signal}).then(async r=>{const body=await r.json();if(!r.ok)throw Error(typeof body.detail==='string'?body.detail:'Unable to load workload.');return body as Report})
  .then(body=>{if(active)setReport(body)}).catch(e=>{if(active)setError(e.message)}).finally(()=>{if(active)setLoading(false)});
  return()=>{active=false;controller.abort()};
 },[api,fetcher,params,attempt,from,to]);
 const columns=useMemo<Column<Row>[]>(()=>[
   {key:'date',label:basis==='mr'?'MID date':'Activity date',kind:'date',value:r=>r.date,format:v=>fmtDate(String(v))},
   {key:'supplier_name',label:'Supplier name',kind:'text',value:r=>r.supplier_name,format:String},
   {key:'material_name',label:'Ferroalloy name',kind:'text',value:r=>r.material_name,format:String},
   ...(report?numericKeys.filter(k=>basis==='mr'||!omittedActivity.has(k)).map(k=>({key:k,label:report.metrics[k].label,kind:'number' as const,value:(r:Row)=>r.counts[k]??'N/A',format:(v:string|number)=>fmt(v,k)})):[])
 ],[report,basis]);
 const byKey=new Map(columns.map(c=>[c.key,c]));
 const rows=useMemo(()=>visibleRows(report?.rows??[],columns,filters,sort),[report,columns,filters,sort]);
 const totals=useMemo(()=>aggregateRows(rows,basis),[rows,basis]);
 const options=useMemo(()=>new Map(columns.map(c=>[c.key,uniqueValues(report?.rows??[],c)])),[columns,report]);
 const matrix=useMemo(()=>{
   const suppliers=new Map<string,string>(),materials=new Map<string,string>(),pairs=new Map<string,Row[]>();
   for(const r of rows){suppliers.set(r.supplier_id,r.supplier_name);materials.set(r.material_id,r.material_name);const key=JSON.stringify([r.supplier_id,r.material_id]);const list=pairs.get(key)??[];list.push(r);pairs.set(key,list)}
   const cells=new Map<string,{value:number|null;rows:Row[]}>();
   for(const [k,pair] of pairs)cells.set(k,{value:aggregateRows(pair,basis).counts[matrixMetric],rows:pair});
   return {suppliers:[...suppliers.entries()].sort((a,b)=>a[1].localeCompare(b[1])),materials:[...materials.entries()].sort((a,b)=>a[1].localeCompare(b[1])),cells,max:Math.max(1,...[...cells.values()].map(v=>v.value??0))};
 },[rows,basis,matrixMetric]);
 const update=(key:string,filter:ColumnFilter|null)=>setFilters(p=>{const next={...p};if(filter)next[key]=filter;else delete next[key];return next});
 const hasFilters=Object.keys(filters).length>0,clear=()=>{setFilters({});setOpenColumn(null)};
 const showInfo=(k:string)=>{setOpenColumn(null);setInfo(k)};
 const label=(k:string)=>byKey.get(k)?.label??report?.metrics[k]?.label??visualDocs[k]?.label??k;
 const explain=(k:string)=><Info label={label(k)} onClick={()=>showInfo(k)}/>;
 const exportExcel=async()=>{setExporting(true);setExportError('');try{const response=await fetcher(api+'/reports/resampling-workload/export?'+params,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({groups:rows.map(groupKey)})});if(!response.ok)throw Error('Unable to export workload.');const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');a.href=url;a.download='FAiQMS-resampling-workload-'+from+'-'+to+'.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){setExportError(e instanceof Error?e.message:'Export failed')}finally{setExporting(false)}};
 const tone=(v:number|null)=>v===null?'rwHeatNone':matrixMetric==='rate'?(v>=upper?'rwHeatHigh':v>=lower?'rwHeatMedium':'rwHeatLow'):(v===0?'rwHeatNone':v/matrix.max>=.66?'rwHeatHigh':v/matrix.max>=.33?'rwHeatMedium':'rwHeatLow');
 const outcomeLabel=(k:string)=>report?.outcome_labels[k]??k;
 const stageLabel=(k:string)=>k==='completed'?'Lifecycle completed':report?.pending_labels[k]??k;
 const kpis=basis==='mr'?['total','resampled','rate','additional_mrs','additional_samples','additional_tests','workload_pct','pending']:['resampled','additional_mrs','additional_samples','additional_tests','pending','lab_hours'];
 const css=(c:Column<Row>)=>c.key==='date'?'dailyReportTime':c.key==='supplier_name'?'dailyReportSupplier':c.key==='material_name'?'dailyReportMaterial':'worklistNumber';
 const detailMids=useMemo(()=>drill?drill.rows.flatMap(r=>r.mids.filter(m=>contributing(m,drill.key)).map(m=>({date:r.date,m}))):[],[drill]);
 const infoDef=info?(report?.metrics[info]??visualDocs[info]):null;
 const example=(r:Row,k:string)=>{
  if(k==='frequency')return ['r0','r1','r2','r3','r4plus'].filter(b=>basis==='mr'||b!=='r0').map(b=>`${b.toUpperCase()}: ${r.counts[b]??0}`).join(', ');
  if(k==='matrix')return worked(r,matrixMetric,basis);
  if(k==='outcome'){const a=aggregateRows([r],basis);return a.transitions.map(t=>`${outcomeLabel(t.initial)} → ${outcomeLabel(t.latest)}: ${t.count}`).join('; ')||'No resampled MIDs';}
  if(k==='pending_stages'){return Object.entries(aggregateRows([r],basis).stages).map(([stage,n])=>stageLabel(stage)+': '+n).join('; ')||'No pending resampled MIDs';}
  if(k==='elements'||k==='locations'){return aggregateRows([r],basis)[k].filter(v=>v.count>0).map(v=>v.label+': '+v.count).join('; ')||'No additional test records';}
  return worked(r,k,basis)
 };
 return <section className="dailyReport worklistReport rwReport" aria-label="Resampling workload report">
   <div className="dailyReportFilters">
    <LocationTreeFilter locations={locations} selected={selected} onChange={change} disabled={busy||!!locError}/>
    <label className="dailyReportDate">Date perspective<select aria-label="Date perspective" value={basis} onChange={e=>setBasis(e.target.value as Basis)}><option value="mr">MID receipt date</option><option value="activity">Resampling activity date</option></select></label>
    <label className="dailyReportDate">From date (IST)<input type="date" value={from} max={to} onChange={e=>{if(e.target.value)setFrom(e.target.value)}}/></label>
    <label className="dailyReportDate">To date (IST)<input type="date" value={to} min={from} onChange={e=>{if(e.target.value)setTo(e.target.value)}}/></label>
    <button type="button" onClick={()=>{setFrom(shift(today(),-6));setTo(today())}}>Last 7 days</button><button type="button" onClick={()=>setAttempt(v=>v+1)}>Refresh</button>
   </div>
   {locError&&<div className="dailyReportMessage" role="alert">{locError} <button onClick={()=>setLocAttempt(v=>v+1)}>Retry locations</button></div>}
   <div className="rwContext">{basis==='mr'?'Original receipt cohort: all observed linked resampling activity and current outcomes, including later dates.':'Activity period: dated additional receipts, samples, entered results and lab approvals. Count MIDs once across dates in totals; incidence and workload percentages are not applicable.'} {report&&'Current state as of '+stamp(report.generated_at)+' IST.'}</div>
   {error?<div className="dailyReportPanel dailyReportMessage" role="alert">{error} <button onClick={()=>setAttempt(v=>v+1)}>Retry</button></div>:null}
   {loading&&<div className="dailyReportMessage" role="status">Loading resampling workload…</div>}
   {report&&<>
    <div className="worklistMetrics rwMetrics">{kpis.map(k=><div key={k}><div className="rwMetricHeader"><span>{basis==='activity'&&k==='resampled'?'Active resampled MIDs':label(k)}</span>{explain(k)}</div><strong>{fmt(totals.counts[k],k)}</strong></div>)}</div>
    <div className="rwDashboard">
     <section className="dailyReportPanel rwChart"><div className="rwTitle"><h3>Resampling frequency</h3>{explain('frequency')}</div><BarList items={['r0','r1','r2','r3','r4plus'].filter(k=>basis==='mr'||k!=='r0').map(k=>({label:k==='r0'?'No resampling':k==='r4plus'?'4+ resamples':k.slice(1)+' resample'+(k==='r1'?'':'s'),count:totals.counts[k]??0}))} empty="No matching MIDs."/></section>
     <section className="dailyReportPanel rwChart"><div className="rwTitle"><h3>Pending resampling workload</h3>{explain('pending_stages')}</div><BarList items={Object.entries(report.pending_labels).map(([k,v])=>({label:v,count:totals.stages[k]??0})).filter(v=>v.count>0)} empty="No outstanding resampled MIDs."/></section>
     <section className="dailyReportPanel rwChart rwWide">
      <div className="rwTitle"><h3>Supplier × ferroalloy workload matrix</h3>{explain('matrix')}<div className="rwMatrixControls"><label>Measure<select aria-label="Matrix measure" value={matrixMetric} onChange={e=>setMatrixMetric(e.target.value)}>{['rate','resampled','additional_samples','additional_tests','avg_extra_tat'].filter(k=>basis==='mr'||k!=='rate').map(k=><option key={k} value={k}>{label(k)}</option>)}</select></label>
      {matrixMetric==='rate'&&<><label>Medium %<input aria-label="Medium threshold %" type="number" min={0} max={upper} value={lower} onChange={e=>setLower(Math.min(upper,Math.max(0,Number(e.target.value))))}/></label><label>High %<input aria-label="High threshold %" type="number" min={lower} max={100} value={upper} onChange={e=>setUpper(Math.min(100,Math.max(lower,Number(e.target.value))))}/></label></>}</div></div>
      <div className="rwMatrixScroll" role="region" tabIndex={0} aria-label="Supplier material workload matrix"><table className="rwMatrix"><thead><tr><th>Supplier</th>{matrix.materials.map(([id,name])=><th key={id}>{name}</th>)}</tr></thead><tbody>{matrix.suppliers.map(([id,name])=><tr key={id}><th scope="row">{name}</th>{matrix.materials.map(([material,materialName])=>{const cell=matrix.cells.get(JSON.stringify([id,material]));return <td key={material} className={tone(cell?.value??null)}>{cell&&cell.value!==null?<button type="button" onClick={()=>setDrill({label:name+' · '+materialName,rows:cell.rows,key:matrixMetric})}>{fmt(cell.value,matrixMetric)}</button>:'—'}</td>})}</tr>)}</tbody></table>{!matrix.suppliers.length&&<p className="worklistMuted">No matching supplier/material groups.</p>}</div>
      <div className="rwLegend"><span className="rwHeatLow">Low</span><span className="rwHeatMedium">Medium</span><span className="rwHeatHigh">High</span><small>{matrixMetric==='rate'?'Configurable review thresholds; not specification limits.':'Colour intensity relative to largest visible measure.'}</small></div>
     </section>
     <section className="dailyReportPanel rwChart rwWide"><div className="rwTitle"><h3>Initial to latest quality disposition</h3>{explain('outcome')}</div><div className="rwMatrixScroll" role="region" tabIndex={0} aria-label="Disposition transition matrix"><table className="rwMatrix rwOutcome"><thead><tr><th>Initial ↓ / Latest →</th>{outcomes.map(k=><th key={k}>{outcomeLabel(k)}</th>)}<th>Total</th></tr></thead><tbody>{outcomes.map(initial=><tr key={initial}><th>{outcomeLabel(initial)}</th>{outcomes.map(latest=>{const v=totals.transitions.find(t=>t.initial===initial&&t.latest===latest)?.count??0;return <td key={latest} className={v?'rwHeatLow':''}>{v}</td>})}<td><b>{totals.transitions.filter(t=>t.initial===initial).reduce((n,t)=>n+t.count,0)}</b></td></tr>)}</tbody></table></div><p className="worklistMuted">Current outcomes of {fmt(totals.counts.resampled,'total')} distinct resampled MIDs. Terminal disposition is not the same as full lifecycle completion.</p></section>
     <section className="dailyReportPanel rwChart"><div className="rwTitle"><h3>Additional tests by element</h3>{explain('elements')}</div><BarList items={totals.elements.filter(v=>v.count>0).sort((a,b)=>b.count-a.count)} empty="No additional recorded results."/></section>
     <section className="dailyReportPanel rwChart"><div className="rwTitle"><h3>Additional tests by location</h3>{explain('locations')}</div><BarList items={totals.locations.filter(v=>v.count>0).sort((a,b)=>b.count-a.count)} empty="No additional recorded results."/></section>
    </div>
    <section className="dailyReportPanel"><header className="dailyReportHeader"><div><h2>Resampling workload detail</h2><span>{rows.length} of {report.rows.length} grouped rows</span></div><button type="button" disabled={exporting||!rows.length} onClick={()=>void exportExcel()}>{exporting?'Exporting…':'Export Excel'}</button><small>ⓘ shows definitions and the first three visible row calculations.</small></header>
     {(hasFilters||sort)&&<div className="dailyReportFilterStatus"><span>{Object.keys(filters).map(k=><span key={k} className="dailyReportActiveFilter">{label(k)}<button aria-label={'Remove '+label(k)+' filter'} onClick={()=>update(k,null)}>×</button></span>)}{sort&&<span className="dailyReportActiveFilter">{label(sort.key)} {sort.direction==='asc'?'↑':'↓'}<button aria-label="Clear sorting" onClick={()=>setSort(null)}>×</button></span>}</span>{hasFilters&&<button onClick={clear}>Clear all filters</button>}</div>}
     {exportError&&<div role="alert" className="dailyReportMessage">{exportError}</div>}
     <div className="dailyReportScroll" tabIndex={0} role="region" aria-label="Resampling workload grid"><table className="dailyReportTable worklistTable"><thead><tr>{columns.map(c=><th key={c.key} scope="col" className={css(c)} aria-sort={sort?.key===c.key?(sort.direction==='asc'?'ascending':'descending'):undefined}><div className="worklistColumnHeader"><DailyGridColumnFilter columnKey={c.key} label={c.label} kind={c.kind} format={c.format} values={options.get(c.key)??[]} filter={filters[c.key]} sort={sort} open={openColumn===c.key} disabled={!report.rows.length} onOpen={()=>setOpenColumn(c.key)} onClose={()=>setOpenColumn(null)} onApply={v=>update(c.key,v)} onSort={setSort}>{c.label}</DailyGridColumnFilter>{explain(c.key)}</div></th>)}</tr></thead><tbody>
      <tr className="dailyReportTotals">{columns.map((c,i)=><td key={c.key} className={css(c)}>{i===0?(hasFilters?'Filtered total':'Total'):c.kind==='number'?fmt(totals.counts[c.key],c.key):''}</td>)}</tr>
      {rows.map(r=><tr key={JSON.stringify(groupKey(r))}>{columns.map(c=><td key={c.key} className={css(c)}>{c.kind==='number'&&r.counts[c.key]!==null&&Number(c.value(r))>0?<button type="button" className="worklistCount dr-blue" aria-label={c.label+': '+c.format(c.value(r))+' for '+rowDisplay(r)} onClick={()=>setDrill({label:c.label,rows:[r],key:c.key})}>{c.format(c.value(r))}</button>:c.format(c.value(r))}</td>)}</tr>)}
     </tbody></table>{!rows.length&&<div className="dailyReportMessage">{hasFilters?'No groups match the column filters.':'No eligible MIDs for the selected scope.'}</div>}</div>
     <footer className="dailyReportFooter">R1–R4+ are mutually exclusive current-chain bands. Additional workload records count actual additional sequences, samples and entered result records. Totals de-duplicate MIDs across rows; means use eligible timestamp pairs only. N/A means no valid denominator or timestamp evidence. Export recomputes the selected groups from current data.{!!report.excluded&&<strong> {report.excluded} inconsistent/incomplete receipt chains excluded.</strong>}</footer>
    </section>
   </>}
   {info&&infoDef&&<Dialog label={label(info)+' — calculation logic'} onClose={()=>setInfo(null)}><div className="worklistDialogBody"><p>{infoDef.logic}</p><p className="worklistMuted">First {Math.min(3,rows.length)} rows of the currently sorted and filtered grid.</p>{rows.slice(0,3).map((r,i)=><section className="worklistExample" key={JSON.stringify(groupKey(r))}><div className="worklistExampleTitle"><b>Row {i+1}</b>{byKey.has(info)&&<strong>{byKey.get(info)!.format(byKey.get(info)!.value(r))}</strong>}</div><div className="worklistMuted">{rowDisplay(r)}</div><p>{example(r,info)}</p><details><summary>Contributing MID evidence</summary><ul>{r.mids.filter(m=>contributing(m,info==='matrix'?matrixMetric:info==='elements'||info==='locations'?'additional_tests':info==='outcome'?'resampled':info==='pending_stages'?'pending':info)).map(m=><li key={m.mid}>{m.mid} · {m.receipt_no} · {m.cycles} resample(s) · {m.additional_mrs} MR, {m.additional_samples} samples, {m.additional_tests} tests · lab {fmt(m.lab_hours,'lab_hours')} · extra TAT {fmt(m.extra_tat,'avg_extra_tat')} · resample TAT {fmt(m.resample_tat,'avg_resample_tat')}</li>)}</ul></details></section>)}{!rows.length&&<p>No rows to use for examples.</p>}</div></Dialog>}
   {drill&&<Dialog label={drill.label+' · MID evidence'} onClose={()=>setDrill(null)}><div className="worklistDialogBody"><p>{detailMids.length} contributing date/MID record(s); the same MID may occur on different activity dates.</p><div className="worklistDrillScroll"><table><thead><tr><th>Report date</th><th>Original MID date</th><th>MID</th><th>Original MR</th><th>Latest MR</th><th>Current cycles</th><th>Additional MRs</th><th>Samples</th><th>Tests</th><th>Initial outcome</th><th>Latest outcome</th><th>Pending action</th><th>Additional TAT</th><th>Resample TAT</th><th>Lab hours</th></tr></thead><tbody>{detailMids.map(({date,m})=><tr key={date+'-'+m.mid}><td>{fmtDate(date)}</td><td>{fmtDate(m.mid_date)}</td><td>{m.mid}</td><td>{m.receipt_no}</td><td>{m.latest_receipt_no}</td><td>{m.cycles}</td><td>{m.additional_mrs}</td><td>{m.additional_samples}</td><td>{m.additional_tests}</td><td>{outcomeLabel(m.initial_outcome)}</td><td>{outcomeLabel(m.latest_outcome)}</td><td>{m.pending_stage==='not_resampled'?'Not resampled':stageLabel(m.pending_stage)}</td><td>{fmt(m.extra_tat,'avg_extra_tat')}</td><td>{fmt(m.resample_tat,'avg_resample_tat')}</td><td>{fmt(m.lab_hours,'lab_hours')}</td></tr>)}</tbody></table></div></div></Dialog>}
 </section>
}

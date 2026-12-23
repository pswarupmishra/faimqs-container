import React, {useEffect, useState} from 'react';
import LocationTreeFilter from './LocationTreeFilter';
import {useReportLocations} from './ReportScope';
import './daily-report.css';

type Node = {key:string; label:string; tone:string};
type Group = {label:string; nodes:Node[]};
const outcomes:Node[] = [
  {key:'ACCEPTED',label:'Accepted',tone:'accepted'},
  {key:'ACCEPTED_WITH_DEVIATION',label:'Accepted with deviation',tone:'deviation'},
  {key:'CONDITIONALLY_ACCEPTED',label:'Conditional',tone:'conditional'},
  {key:'REJECTED',label:'Rejected',tone:'rejected'},
  {key:'WIP',label:'WIP',tone:'wip'},
];
const groups:Group[] = [
  {label:'Sampling',nodes:[
    {key:'initial_created',label:'Sampling done (Received)',tone:'accepted'},
    {key:'no_initial',label:'Not done (Blocked)',tone:'deviation'},
  ]},
  {label:'Passes',nodes:[
    {key:'single_pass',label:'Single pass',tone:'blue'},
    {key:'multi_pass',label:'Multi pass',tone:'conditional'},
  ]},
  ...[['single_pass','Single pass · Disposition'],['multi_pass','Multi pass · Disposition'],['combined','Combined · Disposition']].map(([prefix,label])=>({
    label,nodes:outcomes.map(node=>({...node,key:prefix+':'+node.key}))
  })),
  {label:'Marking',nodes:[
    {key:'marked_final',label:'Marked Final',tone:'accepted'},
    {key:'pending_final',label:'Pending Marked Final',tone:'deviation'},
    {key:'marking_wip',label:'WIP',tone:'wip'},
  ]},
  {label:'Lifecycle',nodes:[
    {key:'finalized',label:'Full lifecycle completed',tone:'accepted'},
    {key:'lifecycle_pending',label:'Pending',tone:'deviation'},
  ]},
];
type ReportRow = {receipt_id:string; received_at:string; supplier_name:string; material_name:string; material_identity:string; nodes:string[]};
type Report = {date:string; rows:ReportRow[]; totals:Record<string,number>; excluded:number};
const today = () => {
  const parts=new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());
  const part=(type:string)=>parts.find(p=>p.type===type)?.value;
  return [part('year'),part('month'),part('day')].join('-');
};
const formatCount=(n:number)=>n.toLocaleString('en-IN');
// Original receipt dates are stored as local IST wall time, just as on the homepage.
const receiptTime=(stamp:string)=>stamp.slice(11,19);

export default function DailyReport({userId,api,fetcher}:{userId:string;api:string;fetcher:typeof fetch}){
  const [day,setDay]=useState(today);
  const [report,setReport]=useState<Report|null>(null),[loading,setLoading]=useState(true);
  const [error,setError]=useState(''),[attempt,setAttempt]=useState(0);
  const {locations,selected,change,busy,error:locationError,setAttempt:setLocationAttempt}=useReportLocations('report-daily',userId,api,fetcher);
  const stores=selected?.join(',')??null;
  useEffect(()=>{
    const controller=new AbortController();let active=true;
    setReport(null);setLoading(true);setError('');
    const params=new URLSearchParams({date:day});if(stores!==null)params.set('store_ids',stores);
    fetcher(api+'/reports/daily?'+params,{signal:controller.signal})
      .then(async response=>{
        const body=await response.json();
        if(!response.ok)throw Error(typeof body.detail==='string'?body.detail:'Unable to load daily report.');
        return body as Report;
      })
      .then(body=>{if(active)setReport(body)})
      .catch(reason=>{if(active)setError(reason instanceof Error?reason.message:'Unable to load daily report.')})
      .finally(()=>{if(active)setLoading(false)});
    return()=>{active=false;controller.abort()};
  },[day,stores,api,fetcher,attempt]);
  const totals=report?.totals;
  return <section className="dailyReport" aria-label="Daily report">
    <div className="dailyReportFilters">
      <LocationTreeFilter locations={locations} selected={selected} onChange={change} disabled={busy||!!locationError}/>
      <label className="dailyReportDate">Receipt date (IST)<input type="date" value={day} onChange={e=>{if(e.target.value)setDay(e.target.value)}}/></label>
      <button type="button" onClick={()=>setDay(today())}>Today</button>
    </div>
    {locationError&&<div className="dailyReportMessage" role="alert">{locationError} <button type="button" onClick={()=>setLocationAttempt(v=>v+1)}>Retry locations</button></div>}
    <section className="dailyReportPanel" aria-busy={loading}>
      <header className="dailyReportHeader">
        <div><h2>{new Date(day+'T00:00:00Z').toLocaleDateString('en-IN',{timeZone:'UTC',day:'numeric',month:'long',year:'numeric'})}</h2>
          <span>{loading?'Loading receipts…':totals?formatCount(totals.total)+' unique MIDs':'Daily receipt cohort'}</span></div>
        <small>Scroll horizontally to see every Sankey node. <b>1</b> = MID passes through the node; — = not applicable.</small>
      </header>
      {error?<div className="dailyReportMessage" role="alert">{error} <button type="button" onClick={()=>setAttempt(n=>n+1)}>Retry</button></div>:
      <div className="dailyReportScroll" tabIndex={0} role="region" aria-label="Daily Sankey data, scroll horizontally for all columns">
        <table className="dailyReportTable" aria-label="Daily MID Sankey reconciliation">
          <thead>
            <tr><th colSpan={4} scope="colgroup" className="dailyReportGroup">Original receipt</th>
              {groups.map(group=><th key={group.label} colSpan={group.nodes.length} scope="colgroup" className="dailyReportGroup dailyReportBoundary">{group.label}</th>)}</tr>
            <tr><th scope="col" className="dailyReportTime">Receipt time</th><th scope="col" className="dailyReportSupplier">Supplier</th><th scope="col" className="dailyReportMaterial">Material</th><th scope="col" className="dailyReportMid">MID</th>
              {groups.map(group=>group.nodes.map((node,i)=><th scope="col" key={node.key} className={'dailyReportNodeHeading'+(i===0?' dailyReportBoundary':'')}>{node.label}</th>))}</tr>
          </thead>
          <tbody>
            {report&&<tr className="dailyReportTotals"><th scope="row" className="dailyReportTime">Total</th><td/><td/><td>{formatCount(report.totals.total)}</td>
              {groups.map(group=>group.nodes.map((node,i)=><td key={node.key} className={'dailyReportNode'+(i===0?' dailyReportBoundary':'')}>{formatCount(report.totals[node.key]??0)}</td>))}</tr>}
            {report?.rows.map(row=>{
              const membership=new Set(row.nodes);
              return <tr key={row.receipt_id}>
                <th scope="row" className="dailyReportTime"><time dateTime={row.received_at}>{receiptTime(row.received_at)}</time></th>
                <td className="dailyReportSupplier">{row.supplier_name}</td><td className="dailyReportMaterial">{row.material_name}</td>
                <td className="dailyReportMid"><span title={row.material_identity}>{row.material_identity}</span></td>
                {groups.map(group=>group.nodes.map((node,i)=><td key={node.key} className={'dailyReportNode'+(i===0?' dailyReportBoundary':'')}>
                  {membership.has(node.key)?<span className={'dailyReportMark dr-'+node.tone}>1</span>:<span className="dailyReportInactive">—</span>}
                </td>))}
              </tr>
            })}
          </tbody>
        </table>
        {!loading&&report?.rows.length===0&&<div className="dailyReportMessage">No eligible MIDs were received on this date in the selected locations.</div>}
        {loading&&<div className="dailyReportMessage" role="status">Loading daily receipt data…</div>}
      </div>}
      <footer className="dailyReportFooter">The date and time refer to the original receipt (sequence 0). Later resamples update the same MID row. Disposition, final marking and lifecycle completion follow the homepage Sankey.{!!report?.excluded&&<strong> {formatCount(report.excluded)} MID(s) excluded because their original or linked receipt locations are incomplete or inconsistent.</strong>}</footer>
    </section>
  </section>;
}

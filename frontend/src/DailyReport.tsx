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
type ReportRow = {date:string; supplier_id:string; supplier_name:string; material_id:string; material_name:string; counts:Record<string,number>};
type Report = {date_from:string; date_to:string; rows:ReportRow[]; totals:Record<string,number>; excluded:number};
const today = () => {
  const parts=new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());
  const part=(type:string)=>parts.find(p=>p.type===type)?.value;
  return [part('year'),part('month'),part('day')].join('-');
};
const formatCount=(n:number)=>n.toLocaleString('en-IN');
const formatDate=(day:string)=>new Date(day+'T00:00:00Z').toLocaleDateString('en-IN',{timeZone:'UTC',day:'numeric',month:'short',year:'numeric'});
const shiftDate=(day:string,days:number)=>{const date=new Date(day+'T00:00:00Z');date.setUTCDate(date.getUTCDate()+days);return date.toISOString().slice(0,10)};

export default function DailyReport({userId,api,fetcher}:{userId:string;api:string;fetcher:typeof fetch}){
  const [from,setFrom]=useState(today),[to,setTo]=useState(today);
  const [report,setReport]=useState<Report|null>(null),[loading,setLoading]=useState(true);
  const [error,setError]=useState(''),[attempt,setAttempt]=useState(0);
  const {locations,selected,change,busy,error:locationError,setAttempt:setLocationAttempt}=useReportLocations('report-daily',userId,api,fetcher);
  const stores=selected?.join(',')??null;
  useEffect(()=>{
    const controller=new AbortController();let active=true;
    setReport(null);setLoading(true);setError('');
    if(from>to){setError('Select an end date on or after the start date.');setLoading(false);return()=>{active=false;controller.abort()}}
    const params=new URLSearchParams({date_from:from,date_to:to});if(stores!==null)params.set('store_ids',stores);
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
  },[from,to,stores,api,fetcher,attempt]);
  const totals=report?.totals;
  return <section className="dailyReport" aria-label="Daily report">
    <div className="dailyReportFilters">
      <LocationTreeFilter locations={locations} selected={selected} onChange={change} disabled={busy||!!locationError}/>
      <label className="dailyReportDate">From date (IST)<input type="date" value={from} onChange={e=>{if(e.target.value)setFrom(e.target.value)}}/></label>
      <label className="dailyReportDate">To date (IST)<input type="date" min={from} value={to} onChange={e=>{if(e.target.value)setTo(e.target.value)}}/></label>
      <button type="button" onClick={()=>{const day=today();setFrom(day);setTo(day)}}>Today</button>
      <button type="button" onClick={()=>{const day=today();setFrom(shiftDate(day,-6));setTo(day)}}>Last 7 days</button>
    </div>
    {locationError&&<div className="dailyReportMessage" role="alert">{locationError} <button type="button" onClick={()=>setLocationAttempt(v=>v+1)}>Retry locations</button></div>}
    <section className="dailyReportPanel" aria-busy={loading}>
      <header className="dailyReportHeader">
        <div><h2>{formatDate(from)}{from!==to?' – '+formatDate(to):''}</h2>
          <span>{loading?'Loading receipts…':totals?formatCount(totals.total)+' unique MIDs':'Daily receipt cohort'}</span></div>
        <small>Counts of unique MIDs by date, supplier and ferroalloy. Scroll horizontally to see every Sankey node.</small>
      </header>
      {error?<div className="dailyReportMessage" role="alert">{error} <button type="button" onClick={()=>setAttempt(n=>n+1)}>Retry</button></div>:
      <div className="dailyReportScroll" tabIndex={0} role="region" aria-label="Daily Sankey data, scroll horizontally for all columns">
        <table className="dailyReportTable" aria-label="Daily MID Sankey reconciliation">
          <thead>
            <tr><th colSpan={4} scope="colgroup" className="dailyReportGroup">Original receipt</th>
              {groups.map(group=><th key={group.label} colSpan={group.nodes.length} scope="colgroup" className="dailyReportGroup dailyReportBoundary">{group.label}</th>)}</tr>
            <tr><th scope="col" className="dailyReportTime">Date</th><th scope="col" className="dailyReportSupplier">Supplier name</th><th scope="col" className="dailyReportMaterial">Ferroalloy name</th><th scope="col" className="dailyReportMid">MID count</th>
              {groups.map(group=>group.nodes.map((node,i)=><th scope="col" key={node.key} className={'dailyReportNodeHeading'+(i===0?' dailyReportBoundary':'')}>{node.label}</th>))}</tr>
          </thead>
          <tbody>
            {report&&<tr className="dailyReportTotals"><th scope="row" className="dailyReportTime">Total</th><td className="dailyReportSupplier"/><td className="dailyReportMaterial"/><td className="dailyReportMid">{formatCount(report.totals.total)}</td>
              {groups.map(group=>group.nodes.map((node,i)=><td key={node.key} className={'dailyReportNode'+(i===0?' dailyReportBoundary':'')}>{formatCount(report.totals[node.key]??0)}</td>))}</tr>}
            {report?.rows.map(row=>{
              return <tr key={JSON.stringify([row.date,row.supplier_id,row.material_id])}>
                <th scope="row" className="dailyReportTime"><time dateTime={row.date}>{formatDate(row.date)}</time></th>
                <td className="dailyReportSupplier">{row.supplier_name}</td><td className="dailyReportMaterial">{row.material_name}</td>
                <td className="dailyReportMid">{formatCount(row.counts.total)}</td>
                {groups.map(group=>group.nodes.map((node,i)=><td key={node.key} className={'dailyReportNode'+(i===0?' dailyReportBoundary':'')}>
                  {row.counts[node.key]>0?<span className={'dailyReportMark dr-'+node.tone}>{formatCount(row.counts[node.key])}</span>:<span className="dailyReportInactive">0</span>}
                </td>))}
              </tr>
            })}
          </tbody>
        </table>
        {!loading&&report?.rows.length===0&&<div className="dailyReportMessage">No eligible MIDs were received within the selected dates and locations.</div>}
        {loading&&<div className="dailyReportMessage" role="status">Loading daily receipt data…</div>}
      </div>}
      <footer className="dailyReportFooter">Each MID belongs to its original receipt date, supplier and ferroalloy (sequence 0). Later resamples update its original group, never the MID count. Disposition, final marking and lifecycle completion follow the homepage Sankey.{!!report?.excluded&&<strong> {formatCount(report.excluded)} MID(s) excluded because their original or linked receipt locations are incomplete or inconsistent.</strong>}</footer>
    </section>
  </section>;
}

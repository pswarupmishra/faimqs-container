import React, {useEffect, useMemo, useState} from 'react';
import LocationTreeFilter from './LocationTreeFilter';
import {useReportLocations} from './ReportScope';
import DailyGridColumnFilter from './DailyGridColumnFilter';
import {Column,ColumnFilters,ColumnFilter,GridSort,uniqueValues,visibleRows,sumNodeCounts} from './dailyGridFilters';
import './daily-report.css';
import {downloadReportExcel} from './reportExcel';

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
const numberColumn=(key:string,label:string):Column<ReportRow>=>({key,label,kind:'number',value:row=>row.counts[key]??0,format:value=>formatCount(Number(value))});
const columns:Column<ReportRow>[]=[
  {key:'date',label:'Date',kind:'date',value:row=>row.date,format:value=>formatDate(String(value))},
  {key:'supplier_name',label:'Supplier name',kind:'text',value:row=>row.supplier_name,format:String},
  {key:'material_name',label:'Ferroalloy name',kind:'text',value:row=>row.material_name,format:String},
  numberColumn('total','MID count'),
  ...groups.flatMap(group=>group.nodes.map(node=>numberColumn(node.key,group.label+' — '+node.label))),
];
const columnMap=new Map(columns.map(column=>[column.key,column]));
const nodeKeys=columns.filter(column=>column.kind==='number').map(column=>column.key);

export default function DailyReport({userId,api,fetcher}:{userId:string;api:string;fetcher:typeof fetch}){
  const [from,setFrom]=useState(today),[to,setTo]=useState(today);
  const [report,setReport]=useState<Report|null>(null),[loading,setLoading]=useState(true);
  const [error,setError]=useState(''),[attempt,setAttempt]=useState(0);
  const [columnFilters,setColumnFilters]=useState<ColumnFilters>({}),[sort,setSort]=useState<GridSort>(null),[openColumn,setOpenColumn]=useState<string|null>(null);
  const [exporting,setExporting]=useState(false),[exportError,setExportError]=useState('');
  const {locations,selected,change,busy,error:locationError,setAttempt:setLocationAttempt}=useReportLocations('report-daily',userId,api,fetcher);
  const stores=selected?.join(',')??null;
  const params=useMemo(()=>{const p=new URLSearchParams({date_from:from,date_to:to});if(stores!==null)p.set('store_ids',stores);return p.toString()},[from,to,stores]);
  useEffect(()=>{setColumnFilters({});setSort(null);setOpenColumn(null);setExportError('')},[params]);
  useEffect(()=>{
    const controller=new AbortController();let active=true;
    setReport(null);setLoading(true);setError('');
    if(from>to){setError('Select an end date on or after the start date.');setLoading(false);return()=>{active=false;controller.abort()}}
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
  },[from,to,params,api,fetcher,attempt]);
  const options=useMemo(()=>new Map(columns.map(column=>[column.key,uniqueValues(report?.rows??[],column)])),[report]);
  const rows=useMemo(()=>visibleRows(report?.rows??[],columns,columnFilters,sort),[report,columnFilters,sort]);
  const hasFilters=Object.keys(columnFilters).length>0;
  const totals=useMemo(()=>report?(hasFilters?sumNodeCounts(rows,nodeKeys):report.totals):undefined,[report,hasFilters,rows]);
  const updateFilter=(key:string,filter:ColumnFilter|null)=>setColumnFilters(previous=>{const next={...previous};if(filter)next[key]=filter;else delete next[key];return next});
  const clearFilters=()=>{setColumnFilters({});setOpenColumn(null)};
  const exportExcel=async()=>{setExporting(true);setExportError('');try{
    await downloadReportExcel(fetcher,api+'/reports/daily/export',params,rows.map(r=>[r.date,r.supplier_id,r.material_id]),'FAiQMS-daily-'+from+'-'+to+'.xlsx');
  }catch(e){setExportError(e instanceof Error?e.message:'Export failed')}finally{setExporting(false)}};
  const renderHeader=(key:string,label:string,className:string)=>{
    const column=columnMap.get(key)!;
    return <th key={key} scope="col" className={className} aria-sort={sort?.key===key?(sort.direction==='asc'?'ascending':'descending'):undefined}>
      <DailyGridColumnFilter columnKey={key} label={column.label} kind={column.kind} values={options.get(key)??[]} format={column.format} filter={columnFilters[key]} sort={sort} open={openColumn===key} disabled={!report||loading||!report.rows.length} onOpen={()=>setOpenColumn(key)} onClose={()=>setOpenColumn(null)} onApply={value=>updateFilter(key,value)} onSort={setSort}>{label}</DailyGridColumnFilter>
    </th>;
  };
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
          <span>{loading?'Loading receipts…':totals?formatCount(totals.total)+(hasFilters?' of '+formatCount(report!.totals.total):'')+' unique MIDs':'Daily receipt cohort'}</span></div>
        <button className="reportExcelButton" type="button" onClick={()=>void exportExcel()} disabled={!report||loading||!rows.length||exporting}>{exporting?'Exporting…':'Export Excel'}</button>
        <small>Filter or sort any column from its header. Scroll horizontally to see every Sankey node.</small>
      </header>
      {report&&(hasFilters||sort)&&<div className="dailyReportFilterStatus"><span>{formatCount(rows.length)} of {formatCount(report.rows.length)} grouped rows
        {Object.keys(columnFilters).map(key=><span className="dailyReportActiveFilter" key={key}>{columnMap.get(key)?.label}<button type="button" aria-label={'Remove '+columnMap.get(key)?.label+' filter'} onClick={()=>updateFilter(key,null)}>×</button></span>)}
        {sort&&<span className="dailyReportActiveFilter">{columnMap.get(sort.key)?.label} {sort.direction==='asc'?'↑':'↓'}<button type="button" aria-label="Clear sorting" onClick={()=>setSort(null)}>×</button></span>}</span>{hasFilters&&<button type="button" onClick={clearFilters}>Clear all filters</button>}</div>}
      {exportError&&<div className="dailyReportMessage" role="alert">{exportError}</div>}
      {error?<div className="dailyReportMessage" role="alert">{error} <button type="button" onClick={()=>setAttempt(n=>n+1)}>Retry</button></div>:
      <div className="dailyReportScroll" tabIndex={0} role="region" aria-label="Daily Sankey data, scroll horizontally for all columns">
        <table className="dailyReportTable" aria-label="Daily MID Sankey reconciliation">
          <thead>
            <tr><th colSpan={4} scope="colgroup" className="dailyReportGroup">Original receipt</th>
              {groups.map(group=><th key={group.label} colSpan={group.nodes.length} scope="colgroup" className="dailyReportGroup dailyReportBoundary">{group.label}</th>)}</tr>
            <tr>{renderHeader('date','Date','dailyReportTime')}{renderHeader('supplier_name','Supplier name','dailyReportSupplier')}{renderHeader('material_name','Ferroalloy name','dailyReportMaterial')}{renderHeader('total','MID count','dailyReportMid')}
              {groups.map(group=>group.nodes.map((node,i)=>renderHeader(node.key,node.label,'dailyReportNodeHeading'+(i===0?' dailyReportBoundary':''))))}</tr>
          </thead>
          <tbody>
            {totals&&<tr className="dailyReportTotals"><th scope="row" className="dailyReportTime">{hasFilters?'Filtered total':'Total'}</th><td className="dailyReportSupplier"/><td className="dailyReportMaterial"/><td className="dailyReportMid">{formatCount(totals.total)}</td>
              {groups.map(group=>group.nodes.map((node,i)=><td key={node.key} className={'dailyReportNode'+(i===0?' dailyReportBoundary':'')}>{formatCount(totals[node.key]??0)}</td>))}</tr>}
            {rows.map(row=>{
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
        {!loading&&hasFilters&&!!report?.rows.length&&!rows.length&&<div className="dailyReportMessage" role="status">No grouped rows match the column filters. <button type="button" onClick={clearFilters}>Clear all filters</button></div>}
        {loading&&<div className="dailyReportMessage" role="status">Loading daily receipt data…</div>}
      </div>}
      <footer className="dailyReportFooter">Each MID belongs to its original receipt date, supplier and ferroalloy (sequence 0). Later resamples update its original group, never the MID count. Disposition, final marking and lifecycle completion follow the homepage Sankey.{!!report?.excluded&&<strong> {formatCount(report.excluded)} MID(s) excluded because their original or linked receipt locations are incomplete or inconsistent.</strong>}</footer>
    </section>
  </section>;
}

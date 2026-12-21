import MRNetwork,{MRLink} from './MRNetwork';
import DateBasis,{useDateBasis} from './DateBasis';
import React, {useEffect, useState} from 'react';

import LocationTreeFilter from './LocationTreeFilter';
import {useReportLocations} from './ReportScope';
import './ilog.css';
import {FilterHeader,filterRequest,labels,type FilterControls,type Filters} from './ILogFilter';

const borderModes = [
  ['standard','Standard table'],
  ['grid','Full grid with MID dividers'],
  ['dividers','MID dividers only'],
] as const;
type BorderMode = typeof borderModes[number][0];

type Entry = {
  id:string; mr:string|null; receipt:string; sample:string|null; final_sample:'Y'|'N'; final_sample_status:string|null; sequence:number;
  action:string; disposition:string|null; sample_status:string|null; changed_at:string; user:string|null;
};
type Result = {ends_group?:boolean; columns?:string[]; rows:Entry[]; has_next:boolean};
const stamp = new Intl.DateTimeFormat('en-GB', {
  timeZone:'Asia/Kolkata', dateStyle:'medium', timeStyle:'medium'
});
const status = (value:string|null) => value?.replace(/_/g,' ') || '—';

const finalColors:Record<string,string> = {
  ACCEPTED:'#167345',
  REJECTED:'#bb2835',
  ACCEPTED_WITH_DEVIATION:'#985700',
  CONDITIONALLY_ACCEPTED:'#985700',
};

function FinalSample({row}:{row:Entry}) {
  if (row.final_sample !== 'Y') return <>N</>;
  const outcome = row.final_sample_status || '';
  const label = 'Final sample · Current receipt status · '+status(outcome);
  return <span role="img" aria-label={label} title={label} style={{
    display:'inline-block', minWidth:28, borderRadius:999, lineHeight:'20px',
    fontWeight:700, textAlign:'center', color:'#fff', background:finalColors[outcome] || '#546276'
  }}>Y</span>;
}

export default function ILog({api, fetcher,userId}:{api:string; fetcher:typeof fetch; userId:string}) {
  const [network,setNetwork]=useState<string|null>(null);
  const scope = useReportLocations('report-ilog',userId,api,fetcher);
  const storeIds = scope.selected?.join(',');
  const [dateBasis,setDateBasis] = useDateBasis('ilog');
  const [period,setPeriod] = useState('all');
  function selectPeriod(value:string) {
    setPeriod(value);
    setPage(1);
    if (value==='custom') return;
    if (value==='all') {
      setFrom('');
      setTo('');
      return;
    }
    // Offset UTC to the current IST day before taking calendar dates.
    const today = new Date(Date.now()+330*60000);
    setTo(today.toISOString().slice(0,10));
    today.setUTCDate(today.getUTCDate()-Number(value)+1);
    setFrom(today.toISOString().slice(0,10));
  }
  const [filters,setFilters] = useState<Filters>({});
  const [borderMode,setBorderMode] = useState<BorderMode>('standard');
  const [pivot,setPivot] = useState(false);
  const [useTableFilters,setUseTableFilters] = useState(true);
  const filterCount = Object.keys(filters).length;
  const filtered = filterCount>0 && (!pivot || useTableFilters);
  const [from,setFrom] = useState('');
  const [to,setTo] = useState('');
  const [page,setPage] = useState(1);
  const [refresh,setRefresh] = useState(0);
  const [data,setData] = useState<Result|null>(null);
  const [error,setError] = useState('');
  const invalid = from && to && from > to;

  useEffect(()=>{
    setData(null);
    setError('');
    if (invalid) return;
    const controller = new AbortController();
    const params = new URLSearchParams({page:String(page),date_basis:dateBasis});
    if (storeIds!==undefined) params.set('store_ids',storeIds);
    if (pivot) params.set('pivot','true');
    if (from) params.set('date_from',from);
    if (to) params.set('date_to',to);

    fetcher(api+'/reports/ilog'+(filtered?'/filter':'')+'?'+params,
      filtered?filterRequest(filters,controller.signal):{signal:controller.signal})
      .then(async response=>{
        if (!response.ok) throw new Error('Unable to load workflow events.');
        const result = await response.json();
        if (!controller.signal.aborted) setData(result);
      }).catch(e=>{if (!controller.signal.aborted) setError(e.message)});
    return ()=>controller.abort();
  },[api,fetcher,from,to,page,refresh,invalid,pivot,filters,filtered,storeIds,dateBasis]);

  function changeLayout(nextPivot:boolean) {
    setData(null);
    setPage(1);
    setUseTableFilters(true);
    setPivot(nextPivot);
  }

  function apply(key:string,value?:string|string[]) {
    const next = {...filters};
    if(value) next[key]=value;
    else delete next[key];
    setFilters(next);
    setPage(1);
  }

  return <section className="panel">
    {network && <MRNetwork mr={network} api={api} fetcher={fetcher} storeIds={storeIds} close={()=>setNetwork(null)}/> }
    <div className="tatTop ilogHeading">
      <div><h2>Workflow history</h2><p>{pivot ? 'Event counts by MID, receipt and sample' : 'Grouped by MID · Earliest events first within each MID'} · Original MR location · {dateBasis==='mr'?'Complete history of MRs received in the period':dateBasis==='sample'?'History of samples created in the period and their receipt actions':'Only events in the period'} · Both dates inclusive.</p></div>
      <div className="ilogFilters">
        <LocationTreeFilter locations={scope.locations} selected={scope.selected}
          disabled={scope.busy||!!scope.error} onChange={ids=>{scope.change(ids);setPage(1)}}/>
        <DateBasis mode="ilog" value={dateBasis} onChange={value=>{setDateBasis(value);setPage(1)}}/>
        <label>Period<select value={period} onChange={e=>selectPeriod(e.target.value)}>
          <option value="all">All dates</option>
          {[7,14,30,60,90,180,365,730].map(days=><option key={days} value={days}>Last {days} days</option>)}
          <option value="custom">Custom date range</option>
        </select></label>
        <label>From<input type="date" value={from} onChange={e=>{setPeriod('custom');setFrom(e.target.value);setPage(1)}}/></label>
        <label>To<input type="date" value={to} onChange={e=>{setPeriod('custom');setTo(e.target.value);setPage(1)}}/></label>
        <button onClick={()=>{selectPeriod(period);setRefresh(n=>n+1)}}>Refresh</button>
      </div>
    </div>
    {scope.error && <p role="alert">{scope.error} <button onClick={()=>scope.setAttempt(n=>n+1)}>Retry locations</button></p>}
    <div className="summaryBasisBar">
      <span>Layout</span>
      <div className="configTabs" role="group" aria-label="Report layout">
        {['Table','Classic pivot'].map((label,index)=><button type="button" key={label}
          aria-pressed={pivot===Boolean(index)} className={pivot===Boolean(index)?'active':''}
          onClick={()=>{if(pivot!==Boolean(index)){changeLayout(Boolean(index))}}}>{label}</button>)}
      </div>
    </div>
    {pivot ? <p className="muted">A checkmark means one event. Select a checkmark or count to view details. Each page includes up to 50 MIDs. Receipt-only events have no linked sample.</p> :
    <p className="muted">MID is the Material ID shared by the original receipt and all its resamples. Final sample shows whether the linked sample is currently marked final. Statuses reflect the event time. A dash means no value was recorded for that event.</p>}
    {filtered && <div className="gridHeaderFilterStatus" style={{flexWrap:'wrap'}}>
      {Object.entries(filters).map(([key,value])=><button key={key} onClick={()=>apply(key)}
        title={Array.isArray(value)?value.map(v=>v||'(Blanks)').join(', '):value}>
        {labels[key]} · {typeof value==='string'?'Contains “'+value+'”':value.length===1?(value[0]||'(Blanks)'):value.length+' selected'} ×
      </button>)}
      <button onClick={()=>{setFilters({});setPage(1)}}>Clear all column filters</button>
    </div>}
    {invalid ? <p role="alert">From date must be on or before To date.</p> :
      error ? <p role="alert">{error}</p> : !data ? <p role="status">Loading workflow events…</p> :
      <>
        <div className="ilogToolbar">
          {!pivot ? <button type="button" className="ilogCreate" onClick={()=>changeLayout(true)}>
            <svg width="17" height="17" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
              <rect x="2" y="2" width="16" height="16" rx="3"/><path d="M2 7h16M7 7v11M10 11h5m-2.5-2.5v5"/>
            </svg>
            {filtered?'Create filtered pivot':'Create pivot'}
          </button> : filterCount>0 ?
            <label className="ilogScope">
              <input type="checkbox" checked={useTableFilters} onChange={e=>{setUseTableFilters(e.target.checked);setPage(1)}}/>
              Use table filters ({filterCount})
            </label> : <button type="button" onClick={()=>changeLayout(false)}>Edit table filters</button>}
          <span className="ilogPageCount">{pivot && <>{new Set(data.rows.map(row=>row.mr||row.receipt)).size} MIDs · </>}
            {data.rows.length.toLocaleString()} {data.rows.length===1?'event':'events'} on this page
          </span>
          {!pivot && <div className="ilogBorderSwitch" role="group" aria-label="Table borders">
            {borderModes.map(([mode,label])=>
              <button key={label} type="button" aria-label={label} title={label}
                aria-pressed={borderMode===mode} onClick={()=>setBorderMode(mode)}>
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                  strokeWidth="1.5" strokeLinejoin="round" aria-hidden="true">
                  {mode==='dividers' ? <>
                    <path d="M4 5h.1M12 5h.1M20 5h.1M4 12h.1M12 12h.1M20 12h.1" strokeLinecap="round" strokeWidth="2.6" opacity=".5"/>
                    <path d="M3 19h18" strokeWidth="3.5" strokeLinecap="round"/>
                  </> : <>
                  <rect x="2.5" y="3.5" width="19" height="17" rx="2.5"/>
                  <path d="M3 9h18M3 14.5h18" opacity={mode==='grid'?1:0.45}/>
                  {mode==='grid' && <><path d="M9 4v16M15 4v16"/><path d="M3 14.5h18" strokeWidth="2.5"/></>}
                  </>}
                </svg>
              </button>)}
          </div>}
          <nav className="ilogPager" aria-label="Workflow history pages">
            <button aria-label="Previous page" disabled={page===1} onClick={()=>setPage(page-1)}>
              <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M10 3 5 8l5 5"/></svg>
            </button>
            <span aria-live="polite">Page {page}</span>
            <button aria-label="Next page" disabled={!data.has_next} onClick={()=>setPage(page+1)}>
              <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="m6 3 5 5-5 5"/></svg>
            </button>
          </nav>
        </div>
        {data.columns ? <ClassicPivot open={setNetwork} rows={data.rows} columns={data.columns}/> : <EventTable open={setNetwork} rows={data.rows} endsGroup={data.ends_group} borderMode={borderMode} controls={{api,fetcher,from,to,storeIds,dateBasis,filters,apply}}/>}
        {!data.rows.length && <p role="status">No events match the selected dates and filters.</p>}
      </>}
  </section>;
}

function EventTable({open,rows,controls,borderMode='standard',endsGroup=false }:{open:(mr:string)=>void;rows:Entry[];endsGroup?:boolean;controls?:FilterControls;borderMode?:BorderMode}) {
  return (
        <div className="tablewrap"><table className={borderMode==='grid'?'ilogBordered':borderMode==='dividers'?'ilogDividersOnly':undefined} aria-label="iLog workflow events">
          <thead><tr>{Object.keys(labels).map(key=><FilterHeader key={key} column={key} controls={controls}/>)}</tr></thead>
          <tbody>{rows.map((row,index)=><React.Fragment key={row.id}>
            <tr>
            <td>{row.mr ? <MRLink mr={row.mr} open={open}/> : '—'}</td><td>{row.receipt}</td><td>{row.sample || '—'}</td><td><FinalSample row={row}/></td><td>{row.sequence}</td>
            <td>{row.action}</td><td>{status(row.disposition)}</td><td>{status(row.sample_status)}</td>
            <td><time dateTime={row.changed_at}>{stamp.format(new Date(row.changed_at))}</time></td><td>{row.user || '—'}</td>
            </tr>
            {borderMode!=='standard' && (index+1<rows.length ? row.mr!==rows[index+1].mr : endsGroup) &&
              <tr className="ilogMrDivider" aria-hidden="true">
                <td colSpan={Object.keys(labels).length}><div/></td>
              </tr>}
          </React.Fragment>)}</tbody>
        </table></div>
  );
}

function groupRows(rows:Entry[], key:(row:Entry)=>string) {
  const groups = new Map<string,Entry[]>();
  for (const row of rows) {
    const id = key(row);
    const group = groups.get(id);
    if (group) group.push(row);
    else groups.set(id,[row]);
  }
  return groups;
}

function ClassicPivot({open,rows,columns }:{open:(mr:string)=>void;rows:Entry[]; columns:string[]}) {
  const [selection,setSelection] = useState<{label:string; events:Entry[]}|null>(null);
  const families = groupRows(rows, row=>row.mr || row.receipt);
  const cells = (events:Entry[], label:string, detail=false) => {
    const byAction = groupRows(events, row=>row.action);
    const count = (name:string, items:Entry[]=[]) => {
      const showTick = detail && name !== 'Total' && items.length === 1;
      const title = label+' · '+name;
      return <td key={name} style={{textAlign:'center'}}>
        {items.length ? <button type="button" style={showTick
          ? {padding:4,width:32,height:32,borderRadius:'50%',background:'transparent',boxShadow:'none',verticalAlign:'middle'}
          : {padding:'4px 9px',minWidth:32}}
          aria-label={title+' · '+items.length} title={showTick ? title+' · 1 event' : title}
          onClick={()=>setSelection({label:title,events:items})}>
          {showTick ? <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true" style={{display:'block',margin:'auto'}}>
            <circle cx="12" cy="12" r="11" fill="#16834a"/>
            <path d="m7 12 3.3 3.4L17 8.5" fill="none" stroke="white" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"/>
          </svg> : items.length}
        </button> : '—'}
      </td>;
    };
    return <>{columns.map(name=>count(name,byAction.get(name)))}{count('Total',events)}</>;
  };
  if (selection) return <>
    <button onClick={()=>setSelection(null)}>← Back to pivot</button>
    <h3>{selection.label}</h3>
    <EventTable open={open} rows={selection.events}/>
  </>;
  return <div className="tablewrap">
    <table aria-label="iLog classic pivot" style={{fontVariantNumeric:'tabular-nums'}}>
      <thead><tr>{['MID','Receipt ID','Resample sequence','Sample ID','Final sample',...columns,'Total'].map(name=>
        <th key={name} scope="col" style={{whiteSpace:'normal',minWidth:88}}>{name}</th>)}</tr></thead>
      {[...families].map(([mr,events])=>{
        const groups = groupRows(events, row=>JSON.stringify([row.receipt,row.sample]));
        return <tbody key={mr}>
          {[...groups].map(([key,items],index)=>{
            const row = items[0];
            return <tr key={key}>
              {index===0 && <th scope="rowgroup" rowSpan={groups.size}><MRLink mr={mr} open={open}/></th>}
              <td>{row.receipt}</td><td>{row.sequence}</td><td>{row.sample || 'Receipt only'}</td>
              <td>{row.sample ? <FinalSample row={row}/> : '—'}</td>
              {cells(items,[row.receipt,row.sample || 'Receipt only'].join(' · '),true)}
            </tr>;
          })}
          <tr style={{background:'rgba(100,145,210,.12)'}}><th scope="row" colSpan={5}>{mr} · Subtotal</th>{cells(events,mr)}</tr>
        </tbody>;
      })}
      {rows.length>0 && <tfoot><tr><th scope="row" colSpan={5}>Page total</th>{cells(rows,'Page total')}</tr></tfoot>}
    </table>
  </div>;
}

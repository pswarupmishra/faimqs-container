import ReportDialog from './ReportDialog';
import React, {useEffect, useState} from 'react';
import LocationTreeFilter from './LocationTreeFilter';
import {useReportLocations} from './ReportScope';
import './mid-calendar.css';

const METRICS = [
  {key:'mid', label:'MIDs', name:'Total unique MIDs', tone:'total'},
  {key:'accepted', label:'Accepted', name:'Accepted', tone:'accepted'},
  {key:'deviation', label:'With deviation', name:'Accepted with deviation', tone:'deviation'},
  {key:'conditional', label:'Conditional', name:'Conditionally accepted', tone:'conditional'},
  {key:'rejected', label:'Rejected', name:'Rejected', tone:'rejected'},
  {key:'wip', label:'WIP', name:'Work in progress', tone:'wip'}
] as const;
type MetricKey=typeof METRICS[number]['key'];
type Counts=Record<MetricKey,number>;
type Report={month:string;days:Record<string,Counts>;totals:Counts};
const ZERO=Object.fromEntries(METRICS.map(metric=>[metric.key,0])) as Counts;
// Older API responses separate pending final marking from WIP.
function reconcile(report:Report){
  const totals={...ZERO};
  for(const counts of Object.values(report.days)){
    const completed=counts.accepted+counts.deviation+counts.conditional+counts.rejected;
    const remaining=counts.mid-completed;
    if(!Number.isInteger(remaining)||remaining<0)throw Error('Calendar outcomes exceed the received MIDs. Please refresh.');
    counts.wip=remaining;
    for(const {key} of METRICS)totals[key]+=counts[key];
  }
  return {...report,totals};
}
const formatCount=(n:number)=>n.toLocaleString('en-IN');
const istDate=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
const dateKey=(date:Date)=>date.toISOString().slice(0,10);
const getMonth=(key:string,offset=0)=>new Date(Date.UTC(Number(key.slice(0,4)),Number(key.slice(5,7))-1+offset,1));
const dateLabel=(date:Date)=>date.toLocaleDateString('en-IN',{timeZone:'UTC',weekday:'long',day:'numeric',month:'long',year:'numeric'});

export default function MidCalendarReport({userId,api,fetcher}:{userId:string;api:string;fetcher:typeof fetch}){
  const [month,setMonth]=useState(()=>istDate().slice(0,7));
  const [report,setReport]=useState<Report|null>(null),[loading,setLoading]=useState(true),[error,setError]=useState(''),[attempt,setAttempt]=useState(0);
  const {locations,selected,change,busy,error:locationError,setAttempt:setLocationAttempt}=useReportLocations('report-calendar',userId,api,fetcher);
  const [detail,open]=useState<{day:string;metric:typeof METRICS[number]}|null>(null);
  const stores=selected?.join(',')??null;
  useEffect(()=>{
    const controller=new AbortController();let active=true;
    setLoading(true);setError('');setReport(null);
    const params=new URLSearchParams({month,version:'2'});if(stores!==null)params.set('store_ids',stores);
    fetcher(api+'/reports/mid-calendar?'+params,{signal:controller.signal})
    .then(async response=>{const body=await response.json();if(!response.ok)throw Error(body.detail||'Unable to load MID calendar');return body as Report})
    .then(body=>{if(active)setReport(reconcile(body))})
    .catch(reason=>{if(active)setError(reason instanceof Error?reason.message:'Unable to load MID calendar')})
    .finally(()=>{if(active)setLoading(false)});
    return()=>{active=false;controller.abort()};
  },[month,stores,api,fetcher,attempt]);
  const first=getMonth(month),next=getMonth(month,1);
  const leading=(first.getUTCDay()+6)%7;
  const numDays=Math.round((next.getTime()-first.getTime())/86400000);
  const cells=Array.from({length:Math.ceil((leading+numDays)/7)*7},(_,i)=>new Date(first.getTime()+(i-leading)*86400000));
  const today=istDate(), totals=report?.totals;
  return <section className="midCalendar" aria-label="MID calendar report">
    <div className="midCalendarControls">
      <div className="midCalendarScope"><LocationTreeFilter locations={locations} selected={selected} onChange={change} disabled={busy||!!locationError}/></div>
      <div className="midCalendarScopeNote"><strong>Receipt date · IST</strong><span>Each MID stays on its original receipt date. Only completed lifecycles count toward quality outcomes.</span></div>
    </div>
    {locationError&&<div role="alert" className="message">{locationError} <button onClick={()=>setLocationAttempt(n=>n+1)}>Retry</button></div>}
    <section className="midCalendarPanel">
      <header className="midCalendarHeader">
        <div className="midCalendarMonthTitle"><h2>{first.toLocaleDateString('en-IN',{month:'long',year:'numeric',timeZone:'UTC'})}</h2><span>{loading?'Loading MIDs…':totals?formatCount(totals.mid)+' unique MIDs this month':'Monthly receipt cohort'}</span></div>
        <div className="midCalendarNav">
          <button type="button" aria-label="Previous month" onClick={()=>setMonth(dateKey(getMonth(month,-1)).slice(0,7))}><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="m15 18-6-6 6-6"/></svg></button>
          <button type="button" onClick={()=>setMonth(today.slice(0,7))}>Today</button>
          <button type="button" aria-label="Next month" onClick={()=>setMonth(dateKey(getMonth(month,1)).slice(0,7))}><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="m9 18 6-6-6-6"/></svg></button>
        </div>
      </header>
      <div className="midCalendarLegend" aria-label="Monthly totals and badge legend">{METRICS.map(metric=><div key={metric.key} className={'midCalendarLegendItem mc-'+metric.tone}><span className="mcLegendDot"/><span title={metric.name}>{metric.name}</span><strong>{totals?formatCount(totals[metric.key]):'—'}</strong></div>)}</div>
      {error?<div className="midCalendarError" role="alert">{error} <button onClick={()=>setAttempt(n=>n+1)}>Retry</button></div>:<div className="midCalendarScroll">
        <div className="midCalendarGrid" role="table" aria-label="Daily MID counts" aria-busy={loading}>
          <div className="midCalendarWeekdays" role="row">{['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map(day=><div role="columnheader" key={day}>{day}</div>)}</div>
          {Array.from({length:cells.length/7},(_,week)=><div className="midCalendarWeek" role="row" key={week}>{cells.slice(week*7,week*7+7).map(date=>{
            const key=dateKey(date),inMonth=key.startsWith(month),isToday=key===today,counts=report?.days[key]??ZERO;
            return <div role="cell" aria-label={dateLabel(date)} key={key} className={'midCalendarDay'+(!inMonth?' midCalendarOutside':'')+(isToday?' midCalendarToday':'')+(inMonth&&report&&!counts.mid?' midCalendarEmpty':'')}>
              <div className="midCalendarDayHead"><span className="midCalendarDayNumber" aria-current={isToday?'date':undefined}>{date.getUTCDate()}</span>{isToday&&<span className="midCalendarTodayText">Today</span>}</div>
              {inMonth&&<div className="midCalendarBadges">{METRICS.map(metric=><div key={metric.key} role="button" aria-haspopup="dialog" tabIndex={loading?-1:0}
                onDoubleClick={()=>!loading&&open({day:key,metric})}
                onPointerUp={event=>{if(!loading&&event.pointerType==='touch')open({day:key,metric})}}
                onKeyDown={event=>{if(!loading&&['Enter',' '].includes(event.key)){event.preventDefault();open({day:key,metric})}}}
                className={'midCalendarBadge mc-'+metric.tone} title={metric.name+': '+(loading?'loading':formatCount(counts[metric.key]))} aria-label={metric.name+(loading?' loading':': '+formatCount(counts[metric.key]))}><span>{metric.label}</span><b>{loading?'–':formatCount(counts[metric.key])}</b></div>)}</div>}
            </div>;
          })}</div>)}
        </div>
      </div>}
      <footer className="midCalendarFooter">Double-click a daily count for MID details. WIP includes all incomplete MIDs, including those awaiting sampling or final marking. Later samples update the original day.</footer>
    </section>
    {detail&&<CalendarDetails {...detail} stores={stores} api={api} fetcher={fetcher} close={()=>open(null)}/>}
  </section>;
}

type CalendarRow={mid:string;receipt:string;time:string;latest:string;material:string;supplier:string;batch:string;location:string;status:string;outcome:MetricKey;samples:string[]};
function CalendarDetails({day,metric,stores,api,fetcher,close}:{
  day:string;metric:typeof METRICS[number];stores:string|null;api:string;fetcher:typeof fetch;close:()=>void
}){
  const [rows,setRows]=useState<CalendarRow[]>([]),[search,setSearch]=useState('');
  const [state,setState]=useState('loading'),[retry,setRetry]=useState(0);
  useEffect(()=>{
    const controller=new AbortController();
    const params=new URLSearchParams({day,metric:metric.key});
    if(stores!==null)params.set('store_ids',stores);
    setState('loading');
    fetcher(api+'/reports/mid-calendar/details?'+params,{signal:controller.signal})
      .then(async response=>{
        if(!response.ok)throw Error();
        const data=await response.json();
        if(!controller.signal.aborted){setRows(data);setState('ready')}
      }).catch(()=>{if(!controller.signal.aborted)setState('error')});
    return ()=>controller.abort();
  },[day,metric,stores,api,fetcher,retry]);
  const matches=rows.filter(row=>Object.values(row).join(' ').toLowerCase().includes(search.trim().toLowerCase()));
  return <ReportDialog label={metric.name+' · '+dateLabel(new Date(day))} onClose={close}>
    <div className="worklistDialogBody">
      {state==='loading'?<p role="status">Loading MIDs…</p>:state==='error'?<p role="alert">Unable to load details. <button onClick={()=>setRetry(n=>n+1)}>Retry</button></p>:<>
        <p><input type="search" aria-label="Search MID details" placeholder="Search details…" value={search} onChange={e=>setSearch(e.target.value)}/> {formatCount(matches.length)} of {formatCount(rows.length)} MIDs</p>
        {!matches.length?<p>No matching MIDs.</p>:<div className="mcTable"><table>
          <thead><tr>{['MID','Original receipt · IST','Sample IDs','Material / Supplier','Supplier batch','Location','Latest receipt / Status','Outcome'].map(h=><th key={h}>{h}</th>)}</tr></thead>
          <tbody>{matches.map(r=><tr key={r.mid}><td>{r.mid}</td><td>{r.receipt}<br/>{r.time}</td>
            <td>{r.samples.join(', ')||'—'}</td><td>{r.material}<br/>{r.supplier}</td><td>{r.batch}</td><td>{r.location}</td>
            <td>{r.latest}<br/>{r.status.replace(/_/g,' ')}</td><td>{METRICS.find(m=>m.key===r.outcome)?.name}</td></tr>)}</tbody>
        </table></div>}
      </>}
    </div>
  </ReportDialog>
}

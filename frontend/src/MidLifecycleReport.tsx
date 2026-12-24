import {FilterHeader,filterRequest,type Filters,type FilterControls} from './ILogFilter';
import React, {useEffect,useLayoutEffect,useMemo,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import LocationTreeFilter from './LocationTreeFilter';
import {useReportLocations} from './ReportScope';
import './mid-lifecycle.css';
import {DispositionQuality, QualityCheckButton, QualityCheckLegend, combinedQuality, type QualityStatus, type QualitySampleSet} from './DispositionQuality';

type Match={full_lifecycle:'Yes'|'No';mid:string;receipt_no:string;receipt_date:string;material:string;supplier:string;supplier_batch:string;sequences:number;latest_status:string};
type Event={id:string;day:string;changed_at:string;stage:number;action:string;final_mark:boolean;sequence:number;receipt_no:string;sample_no:string|null;actor:string|null;changes:{field:string;before:string|null;after:string|null}[];spec_version:string;supplier_batch:string;internal_batch:string;grn:string|null;receipt_status:string;quality_status?:QualityStatus};
type Family={mid:string;material:string;supplier:string;original_receipt:string;receipt_date:string;latest_status:string;sequences:{sequence:number;receipt_no:string;status:string;recorded_stages:number[]}[];events:Event[];missing_timestamps:number};
type Rule={field:string;operator:string;value:string};
type Node={id:string;day:string;stage:number;action:string;final:boolean;events:Event[];sequences:number[]};
const FIELDS=[['mid','MID'],['receipt','Receipt number'],['sample','Sample ID'],['material','Material'],['supplier','Supplier'],['supplier_batch','Supplier batch'],['internal_batch','Internal batch'],['grn','GRN'],['po','PO'],['vehicle','Vehicle'],['status','Quality status (any sequence)'],['release_state','Release state (any sequence)']];
const WEEKDAYS=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
const SHORT=['Receipt created','Sampling request','Sample created','Sample collected','Sent to lab','Lab received','Testing started','Results saved','Results submitted','Results approved','Disposition'];
const STAGE_COLORS=['#2876d2','#6278c9','#8259c5','#a155a8','#b95776','#d16f41','#b47a1d','#368d91','#258474','#478a46','#58677b'];
const stageColor=(node:Node)=>node.final?'#187b45':STAGE_COLORS[node.stage-1];
const PALETTE=['#1769d2','#8c4cc4','#0d927c','#bd7417','#cc4e76','#447bbb','#866333','#5e8a3b'];
const seqColor=(n:number)=>PALETTE[n%PALETTE.length];
const seqLabel=(n:number)=>n===0?'S0':'R'+n;
const dateKey=(d:Date)=>d.toISOString().slice(0,10);
const offset=(d:string,n:number)=>dateKey(new Date(Date.parse(d+'T00:00:00Z')+n*86400000));
const windowStart=(first:string,d:string)=>offset(first,Math.floor((Date.parse(d)-Date.parse(first))/(7*86400000))*7);
const dateLabel=(d:string)=>new Date(d+'T00:00:00Z').toLocaleDateString('en-IN',{timeZone:'UTC',day:'numeric',month:'short'});
const stamp=(d:string)=>new Date(d).toLocaleString('en-IN',{timeZone:'Asia/Kolkata',day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false})+' IST';
const today=()=>new Date(Date.now()+330*60000).toISOString().slice(0,10);
const fmt=(s:string)=>s.replace(/_/g,' ');
const DEFAULT_RULE:Rule={field:'mid',operator:'contains',value:''};

function nodesFor(f:Family):Node[]{
 const byKey=new Map<string,Node>();
 // API delivers exact chronology. Aggregate repeats within the same day and stage.
 for(const event of f.events){
  const id=event.day+'-'+(event.final_mark?'final':event.stage);
  const node=byKey.get(id)||{id,day:event.day,stage:event.stage,action:event.action,final:event.final_mark,events:[],sequences:[]};
  node.events.push(event);if(!node.sequences.includes(event.sequence))node.sequences.push(event.sequence);
  byKey.set(id,node);
 }
 return [...byKey.values()];
}

function Sequence({seq}:{seq:number}){return <span className="mlSeq" style={{'--seq':seqColor(seq)} as React.CSSProperties} title={seq===0?'Initial sequence 0':'Resampling sequence '+seq}>{seqLabel(seq)}</span>}

function NodeTooltip({node,anchor,onClose}:{node:Node;anchor:HTMLElement;onClose:()=>void}){
 const box=anchor.getBoundingClientRect(),width=Math.min(350,window.innerWidth-24);
 const left=Math.min(window.innerWidth-width-12,Math.max(12,box.right+10+width<innerWidth?box.right+10:box.left-width-10));
 const top=Math.max(12,Math.min(box.top,window.innerHeight-320));
 return createPortal(<div role="tooltip" className="mlTooltip" style={{width,left,top}} onPointerLeave={onClose}>
   <div className="mlTooltipHead"><span className="mlStageNumber">{node.final?'✓':node.stage}</span><div><strong>{node.action}</strong><small>{dateLabel(node.day)} · {node.events.length} recorded {node.events.length===1?'event':'events'}</small></div></div>
   <div className="mlTooltipEvents">{node.events.map(e=><section key={e.id}><div className="mlTooltipStamp"><Sequence seq={e.sequence}/><b>{stamp(e.changed_at)}</b></div><dl><dt>Receipt</dt><dd>{e.receipt_no}</dd><dt>Sample</dt><dd>{e.sample_no||'—'}</dd><dt>Supplier batch</dt><dd>{e.supplier_batch||'—'}</dd><dt>Internal batch</dt><dd>{e.internal_batch||'—'}</dd><dt>Spec version</dt><dd>{e.spec_version}</dd><dt>Recorded by</dt><dd>{e.actor||'Not recorded'}</dd></dl>{e.changes.length>0&&<div className="mlChanges">{e.changes.map((c,i)=><div key={i}><b>{c.field}</b><span>{c.before!==null&&c.before!==''?c.before+' → ':''}{c.after??'—'}</span></div>)}</div>}</section>)}</div>
 </div>,document.body);
}

type QualityControls={activeNodeId:string|null;onQuality:(node:Node)=>void};
function QualityNode({node,quality,children,style}:{node:Node;quality:QualityControls;children:React.ReactNode;style?:React.CSSProperties}){
 if(node.stage!==11||node.final)return <>{children}</>;
 const status=combinedQuality(node.events.map(e=>e.quality_status||'NO_DATA'));
 return <div className="mlQualityNode" style={style}>{children}<QualityCheckButton status={status} expanded={quality.activeNodeId===node.id} onClick={()=>quality.onQuality(node)}/></div>;
}

function WeekCalendar({week,daysCount,nodes,previous,next,showTooltip,quality}:{week:string;daysCount:number;nodes:Node[];previous:Node|null;next:Node|null;showTooltip:(node:Node,anchor:HTMLElement)=>void;quality:QualityControls}){
 const ref=useRef<HTMLDivElement>(null);
 const [lines,setLines]=useState<{d:string;color:string}[]>([]);
 const byDay=useMemo(()=>new Map(Array.from({length:daysCount},(_,i)=>{const day=offset(week,i);return [day,nodes.filter(n=>n.day===day)] as const})),[week,daysCount,nodes]);
 useLayoutEffect(()=>{
  const el=ref.current;if(!el)return;
  const measure=()=>{
   const rect=el.getBoundingClientRect(),paths:{d:string;color:string}[]=[];
   const occupied=[...byDay.values()].filter(x=>x.length);
   for(let i=1;i<occupied.length;i++){
    const a=occupied[i-1][occupied[i-1].length-1],b=occupied[i][0];
    const r1=el.querySelector<HTMLElement>('[data-node="'+a.id+'"]')?.getBoundingClientRect(),r2=el.querySelector<HTMLElement>('[data-node="'+b.id+'"]')?.getBoundingClientRect();
    if(!r1||!r2)continue;
    const x1=r1.left+r1.width/2-rect.left,y1=r1.bottom-rect.top,x2=r2.left-rect.left,y2=r2.top+r2.height/2-rect.top;
    const track=rect.height-13;
    paths.push({d:`M ${x1} ${y1} V ${track} H ${x2-5} V ${y2} H ${x2}`,color:'#91a0b0'});
   }
   setLines(old=>old.length===paths.length&&old.every((p,i)=>p.d===paths[i].d&&p.color===paths[i].color)?old:paths);
  };
  measure();const resize=new ResizeObserver(measure);resize.observe(el);return()=>resize.disconnect();
 },[byDay]);
 const marker=React.useId().replace(/:/g,'');
 return <div className="mlWeek">
   <div className="mlWeekHeading"><strong>{dateLabel(week)} – {dateLabel(offset(week,daysCount-1))}</strong><div>{previous&&<span>↳ Continued from {dateLabel(previous.day)} · {previous.action}</span>}{next&&<span>Next · {dateLabel(next.day)} →</span>}</div></div>
   <div className={"mlDays"+(daysCount<=4?" mlDaysWide":"")} style={{gridTemplateColumns:`repeat(${daysCount},minmax(0,1fr))`}} ref={ref}>
    <svg className="mlConnectors" aria-hidden="true"><defs><marker id={marker} markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto"><path d="M0 0 L6 3 L0 6 Z" fill="#91a0b0"/></marker></defs>{lines.map((l,i)=><path key={i} d={l.d} fill="none" stroke={l.color} strokeWidth="1.5" strokeLinejoin="round" markerEnd={'url(#'+marker+')'}/>)}</svg>
    {[...byDay].map(([day,list],i)=><div className={'mlDay'+(list.length?' mlDayActive':'')} key={day}><div className="mlDayHead"><span>{WEEKDAYS[(new Date(day+'T00:00:00Z').getUTCDay()+6)%7]}</span><b>{dateLabel(day)}</b>{list.length>0&&<small>{list.length}</small>}</div>
     {list.length===0?<span className="mlNoEvent">—</span>:list.map((node,j)=><React.Fragment key={node.id}>{j>0&&<div aria-hidden="true" className="mlVerticalArrow">↓</div>}<QualityNode node={node} quality={quality}><button type="button" data-node={node.id} className={'mlNode'+(node.final?' mlFinal':'')} style={{'--node-color':node.sequences.length===1?seqColor(node.sequences[0]):'var(--ml-muted)'} as React.CSSProperties}
       aria-label={node.action+', '+dateLabel(node.day)+', '+node.sequences.map(seqLabel).join(', ')+', '+node.events.length+' events'}
       aria-expanded={node.stage===11&&!node.final?quality.activeNodeId===node.id:undefined} aria-controls={node.stage===11&&!node.final&&quality.activeNodeId===node.id?'ml-disposition-quality':undefined}
       onPointerEnter={e=>showTooltip(node,e.currentTarget)} onFocus={e=>showTooltip(node,e.currentTarget)} onClick={e=>node.stage===11&&!node.final?quality.onQuality(node):showTooltip(node,e.currentTarget)}>
       <div className="mlNodeTitle"><span className="mlStageNumber">{node.final?'✓':node.stage}</span><span>{node.final?'Final sample':SHORT[node.stage-1]}</span>{node.events.length>1&&<small className="mlRepeat">×{node.events.length}</small>}</div>
       <div className="mlNodeSequences">{node.sequences.map(s=><Sequence key={s} seq={s}/>)}</div></button></QualityNode></React.Fragment>)}
    </div>)}
   </div>
 </div>;
}

function StageLegend(){
 return <div className="mlStageLegend" aria-label="Stage colour legend"><strong>Stage legend</strong><div className="mlStageLegendItems">{SHORT.map((label,i)=><span key={label}><b style={{'--stage-color':STAGE_COLORS[i]} as React.CSSProperties}>{i+1}</b>{label}</span>)}<span><b style={{'--stage-color':'#187b45'} as React.CSSProperties}>✓</b>Final sample</span></div></div>
}

function CompactWeekCalendar({week,daysCount,nodes,previous,next,showTooltip,quality}:{week:string;daysCount:number;nodes:Node[];previous:Node|null;next:Node|null;showTooltip:(node:Node,anchor:HTMLElement)=>void;quality:QualityControls}){
 const ref=useRef<HTMLDivElement>(null);
 const [columns,setColumns]=useState(3);
 const [paths,setPaths]=useState<string[]>([]);
 const marker=React.useId().replace(/:/g,'');
 const byDay=useMemo(()=>Array.from({length:daysCount},(_,i)=>{const day=offset(week,i);return {day,nodes:nodes.filter(n=>n.day===day)}}),[week,daysCount,nodes]);
 useLayoutEffect(()=>{
  const el=ref.current;if(!el)return;
  const resize=new ResizeObserver(()=>setColumns(Math.max(1,Math.min(5,Math.floor((el.clientWidth/daysCount-24)/74)))));
  resize.observe(el);setColumns(Math.max(1,Math.min(5,Math.floor((el.clientWidth/daysCount-24)/74))));return()=>resize.disconnect();
 },[daysCount]);
 useLayoutEffect(()=>{
  const el=ref.current;if(!el)return;
  const measure=()=>{
   const rect=el.getBoundingClientRect(),result:string[]=[];
   const position=(n:Node)=>el.querySelector<HTMLElement>('[data-node="'+n.id+'"]')?.getBoundingClientRect();
   const cx=(r:DOMRect)=>r.left+r.width/2-rect.left,cy=(r:DOMRect)=>r.top+r.height/2-rect.top;
   for(const day of byDay){
    for(let i=1;i<day.nodes.length;i++){
     const a=position(day.nodes[i-1]),b=position(day.nodes[i]);if(!a||!b)continue;
     if(Math.abs(a.top-b.top)<4){
      const forward=b.left>a.left;result.push(`M ${(forward?a.right:a.left)-rect.left} ${cy(a)} H ${(forward?b.left:b.right)-rect.left}`);
     }else{
      result.push(`M ${cx(a)} ${a.bottom-rect.top} V ${b.top-rect.top-3} H ${cx(b)} V ${b.top-rect.top}`);
     }
    }
   }
   const occupied=byDay.filter(d=>d.nodes.length);
   for(let i=1;i<occupied.length;i++){
    const previousDay=occupied[i-1],nextDay=occupied[i],a=position(previousDay.nodes[previousDay.nodes.length-1]),b=position(nextDay.nodes[0]);if(!a||!b)continue;
    const track=rect.height-12,x2=b.left-rect.left;
    result.push(`M ${cx(a)} ${a.bottom-rect.top} V ${track} H ${x2-6} V ${cy(b)} H ${x2}`);
   }
   setPaths(old=>old.length===result.length&&old.every((path,i)=>path===result[i])?old:result);
  };
  measure();const resize=new ResizeObserver(measure);resize.observe(el);return()=>resize.disconnect();
 },[byDay,columns]);
 return <div className="mlWeek mlCompactWeek">
   <div className="mlWeekHeading"><strong>{dateLabel(week)} – {dateLabel(offset(week,daysCount-1))}</strong><div>{previous&&<span>↳ Continued from {dateLabel(previous.day)}</span>}{next&&<span>Next · {dateLabel(next.day)} →</span>}</div></div>
   <div className="mlDays mlCompactDays" style={{gridTemplateColumns:`repeat(${daysCount},minmax(0,1fr))`}} ref={ref}>
    <svg className="mlConnectors" aria-hidden="true"><defs><marker id={marker} markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto"><path d="M0 0 L6 3 L0 6 Z" fill="#91a0b0"/></marker></defs>{paths.map((d,i)=><path key={i} d={d} fill="none" stroke="#91a0b0" strokeWidth="1.5" strokeLinejoin="round" markerEnd={'url(#'+marker+')'}/>)}</svg>
    {byDay.map(({day,nodes:list})=><div className={'mlDay'+(list.length?' mlDayActive':'')} key={day}><div className="mlDayHead"><span>{WEEKDAYS[(new Date(day+'T00:00:00Z').getUTCDay()+6)%7]}</span><b>{dateLabel(day)}</b>{list.length>0&&<small>{list.length}</small>}</div>
     {list.length===0?<span className="mlNoEvent">—</span>:<div className="mlCompactNodeGrid" style={{gridTemplateColumns:`repeat(${columns},minmax(0,1fr))`}}>{list.map((node,i)=>{
      const row=Math.floor(i/columns),col=i%columns,gridColumn=row%2===0?col+1:columns-col;
      return <QualityNode key={node.id} node={node} quality={quality} style={{gridRow:row+1,gridColumn}}><button type="button" data-node={node.id} className="mlCompactNode" style={{gridRow:row+1,gridColumn,'--stage-color':stageColor(node)} as React.CSSProperties}
       aria-label={node.action+', '+dateLabel(node.day)+', '+node.sequences.map(seqLabel).join(', ')+', '+node.events.length+' events'}
       aria-expanded={node.stage===11&&!node.final?quality.activeNodeId===node.id:undefined} aria-controls={node.stage===11&&!node.final&&quality.activeNodeId===node.id?'ml-disposition-quality':undefined}
       onPointerEnter={e=>showTooltip(node,e.currentTarget)} onFocus={e=>showTooltip(node,e.currentTarget)} onClick={e=>node.stage===11&&!node.final?quality.onQuality(node):showTooltip(node,e.currentTarget)}>
       <span className="mlCompactNumber">{node.final?'✓':node.stage}</span>{node.events.length>1&&<small className="mlCompactRepeat">×{node.events.length}</small>}
       <div className="mlCompactSequences">{node.sequences.map(seq=><Sequence key={seq} seq={seq}/>)}</div></button></QualityNode>
     })}</div>}
    </div>)}
   </div>
 </div>;
}

function FamilyCalendar({family,index,showTooltip,remove,quality,api,fetcher,closeQuality,compact=false}:{family:Family;index:number;showTooltip:(node:Node,anchor:HTMLElement)=>void;remove:()=>void;quality:QualityControls;api:string;fetcher:typeof fetch;closeQuality:()=>void;compact?:boolean}){
 const nodes=useMemo(()=>nodesFor(family),[family]),first=nodes[0]?.day,last=nodes[nodes.length-1]?.day, weeks=useMemo(()=>first?[...new Set(nodes.map(n=>windowStart(first,n.day)))]:[],[nodes,first]);
 // Keep per-week node arrays stable when only the selected disposition changes.
 // The connector effects depend on these arrays and should not remeasure on selection.
 const weekModels=useMemo(()=>weeks.map((week,i)=>({
  week,skipped:i>0?Math.round((Date.parse(week)-Date.parse(weeks[i-1]))/(7*86400000))-1:0,
  daysCount:Math.min(7,Math.round((Date.parse(last)-Date.parse(week))/86400000)+1),
  nodes:nodes.filter(n=>windowStart(first,n.day)===week),
  previous:i>0?nodes.filter(n=>n.day<week).slice(-1)[0]:null,
  next:i<weeks.length-1?nodes.find(n=>n.day>=weeks[i+1])||null:null
 })),[weeks,nodes,first,last]);
 const activeNode=nodes.find(n=>n.id===quality.activeNodeId);
 const qualitySets=useMemo<QualitySampleSet[]>(()=>{
  const bySequence=new Map<number,QualitySampleSet>(family.sequences.map(s=>[s.sequence,{sequence:s.sequence,receipt_no:s.receipt_no,events:[]}]));
  for(const event of family.events){
   if(event.stage===11&&!event.final_mark)bySequence.get(event.sequence)?.events.push(event);
  }
  return [...bySequence.values()].sort((a,b)=>a.sequence-b.sequence);
 },[family]);
 const records=family.events.length;
 const Calendar=compact?CompactWeekCalendar:WeekCalendar;
 return <article className="mlCalendarCard" aria-label={'Lifecycle of '+family.mid}>
  <header className="mlFamilyHeader"><div className="mlFamilyIdentity"><div className="mlFamilyIndex">{String(index+1).padStart(2,'0')}</div><div><div className="mlEyebrow">MATERIAL ID · {family.original_receipt}</div><h3>{family.material} <span>· {family.supplier}</span></h3><code className="mlMidFull">{family.mid}</code></div></div>
  <div className="mlFamilyMetrics"><div><small>Sequences</small><strong>{family.sequences.length}</strong></div><div><small>Recorded events</small><strong>{records}</strong></div><div><small>Graph nodes</small><strong>{nodes.length}</strong></div><button type="button" className="mlRemove" onClick={remove} aria-label={'Remove '+family.mid}>×</button></div></header>
  <div className="mlFamilySummary"><span className="mlStatus">{fmt(family.latest_status)}</span><span>Original receipt: {dateLabel(family.receipt_date)}</span>{nodes.length>0&&<span>Event range: {dateLabel(nodes[0].day)} – {dateLabel(nodes[nodes.length-1].day)}</span>}
   <div className="mlSequenceLegend">{family.sequences.map(s=><span key={s.sequence}><Sequence seq={s.sequence}/><span title={s.receipt_no+' · '+fmt(s.status)}>{s.recorded_stages.length}/11 stages</span></span>)}</div>
   {qualitySets.some(set=>set.events.length>0)&&<QualityCheckLegend/>}
  </div>
  {nodes.length===0?<div className="mlEmpty">No timestamped workflow events recorded; no stage dates are inferred.</div>:<div className="mlCalendarScroll">{weekModels.map(({week,skipped,...model})=><React.Fragment key={week}>{skipped>0&&<div className="mlSkipped">⋯ {skipped} inactive week(s) omitted · no recorded events</div>}<Calendar week={week} {...model} showTooltip={showTooltip} quality={quality}/></React.Fragment>)}</div>}
  {activeNode&&<DispositionQuality mid={family.mid} sets={qualitySets} requestedSequence={activeNode.events[0].sequence} requestedEventId={activeNode.events[0].id} api={api} fetcher={fetcher} onClose={closeQuality}/>}
  {family.missing_timestamps>0&&<p className="mlFootnote">{family.missing_timestamps} records have no date and cannot be plotted.</p>}
 </article>;
}

export default function MidLifecycleReport({userId,api,fetcher,compact=false}:{userId:string;api:string;fetcher:typeof fetch;compact?:boolean}){
 const scope=useReportLocations(compact?'report-mid-lifecycle-v2':'report-mid-lifecycle',userId,api,fetcher);
 const [from,setFrom]=useState(offset(today(),-29)),[to,setTo]=useState(today()),[search,setSearch]=useState(''),[rules,setRules]=useState<Rule[]>([]);
 const [applied,setApplied]=useState({from:offset(today(),-29),to:today(),search:'',rules:[] as Rule[],stores:scope.selected as string[]|null});
 const [page,setPage]=useState(1),[matches,setMatches]=useState<Match[]>([]),[hasNext,setHasNext]=useState(false),[searchBusy,setSearchBusy]=useState(true),[searchError,setSearchError]=useState('');
 const [selected,setSelected]=useState<Match[]>([]),[families,setFamilies]=useState<Family[]>([]),[lifeBusy,setLifeBusy]=useState(false),[lifeError,setLifeError]=useState(''),[expanded,setExpanded]=useState(true);
 const [tip,setTip]=useState<{node:Node;anchor:HTMLElement}|null>(null);
 const [qualitySelection,setQualitySelection]=useState<{mid:string;nodeId:string}|null>(null);
 const selectedKey=selected.map(x=>x.mid).join('|');
 const [columns,setColumns]=useState<Filters>({});
 const params=new URLSearchParams({date_from:applied.from,date_to:applied.to,search:applied.search,filters:JSON.stringify(applied.rules),page:String(page),size:'8'});
 if(applied.stores!==null)params.set('store_ids',applied.stores.join(','));
 const gridUrl=api+'/reports/mid-lifecycle/search?'+params;
 const controls:FilterControls={
  api,fetcher,from:applied.from,to:applied.to,storeIds:applied.stores?.join(','),dateBasis:'mr',
  optionsUrl:gridUrl,filters:columns,
  columnLabels:{full_lifecycle:'Full lifecycle',mid:'MID',receipt:'Original receipt',date:'Receipt date',material:'Material',supplier:'Supplier',batch:'Batch',sequences:'Sequences',status:'Current status'},
  apply(key,value){
   const next={...columns};
   if(value)next[key]=value;else delete next[key];
   setColumns(next);setPage(1);
  }
 };
 useEffect(()=>{
  const controller=new AbortController();
  let active=true;setSearchBusy(true);setSearchError('');
  fetcher(gridUrl,filterRequest(columns,controller.signal)).then(async r=>{const b=await r.json();if(!r.ok)throw Error(typeof b.detail==='string'?b.detail:'Unable to search MIDs');return b}).then(b=>{if(active){setMatches(b.rows);setHasNext(b.has_next)}}).catch(e=>{if(active){setSearchError(e.message);setMatches([]);setHasNext(false)}}).finally(()=>{if(active)setSearchBusy(false)});
  return()=>{active=false;controller.abort()};
 },[gridUrl,columns,fetcher]);
 useEffect(()=>{
  setTip(null);setQualitySelection(null);if(!selectedKey){setFamilies([]);setLifeBusy(false);setLifeError('');return}
  const controller=new AbortController(),params=new URLSearchParams();selected.forEach(x=>params.append('mids',x.mid));
  let active=true;setLifeBusy(true);setLifeError('');
  fetcher(api+'/reports/mid-lifecycle?'+params,{signal:controller.signal}).then(async r=>{const b=await r.json();if(!r.ok)throw Error(typeof b.detail==='string'?b.detail:'Unable to load lifecycle');return b}).then(b=>{if(active)setFamilies(b.mids)}).catch(e=>{if(active){setLifeError(e.message);setFamilies([])}}).finally(()=>{if(active)setLifeBusy(false)});
  return()=>{active=false;controller.abort()};
 },[selectedKey,api,fetcher]);
 useEffect(()=>{if(!tip)return;const close=()=>setTip(null);const key=(e:KeyboardEvent)=>{if(e.key==='Escape')close()};const outside=(e:PointerEvent)=>{if(e.target instanceof Element&&!tip.anchor.contains(e.target)&&!e.target.closest('.mlTooltip'))close()};const scroll=(e:globalThis.Event)=>{if(!(e.target instanceof Element)||!e.target.closest('.mlTooltip'))close()};document.addEventListener('keydown',key);document.addEventListener('pointerdown',outside);window.addEventListener('scroll',scroll,true);window.addEventListener('resize',close);return()=>{document.removeEventListener('keydown',key);document.removeEventListener('pointerdown',outside);window.removeEventListener('scroll',scroll,true);window.removeEventListener('resize',close)}},[tip]);
 const apply=(e:React.FormEvent)=>{e.preventDefault();setPage(1);setApplied({from,to,search:search.trim(),rules:rules.filter(r=>r.value.trim()),stores:scope.selected});};
 const toggle=(row:Match)=>setSelected(old=>old.some(x=>x.mid===row.mid)?old.filter(x=>x.mid!==row.mid):old.length<5?[...old,row]:old);
 const ruleChange=(i:number,patch:Partial<Rule>)=>setRules(old=>old.map((r,j)=>i===j?{...r,...patch}:r));
 const clear=()=>{setColumns({});setFrom(offset(today(),-29));setTo(today());setSearch('');setRules([]);scope.change(null);setPage(1);setApplied({from:offset(today(),-29),to:today(),search:'',rules:[],stores:null})};
 return <section className={"midLifecycle"+(!expanded?" mlFocused":"")+(compact?" mlCompact":"")} aria-label="MID lifecycle report">
  <div className="mlIntro"><div><span className="mlEyebrow">QUALITY TRACEABILITY / EVENT CALENDAR</span><h2>{compact?"Lifecycle at a glance.":"One MID. Every stage."}</h2><p>Follow actual sampling, laboratory and quality actions, including every resampling sequence, across dates.</p></div><span className="mlTimezone">Calendar dates · IST</span></div>
  <section className="mlSearchPanel">
   <div className="mlSearchHeading"><div><h3>Find material identities</h3><p>Original receipt date selects the MID. Its entire history remains visible, even after the search date.</p></div><button onClick={()=>setExpanded(!expanded)} aria-expanded={expanded}>{expanded?'Hide filters & matches':'Show filters & matches'} {expanded?'⌃':'⌄'}</button></div>
   {expanded&&<><form onSubmit={apply} className="mlFilterBuilder"><div className="mlDateFilters"><label>From<input aria-label="Receipt date from" type="date" required value={from} onChange={e=>setFrom(e.target.value)}/></label><label>To<input aria-label="Receipt date to" type="date" required min={from} value={to} onChange={e=>setTo(e.target.value)}/></label><LocationTreeFilter locations={scope.locations} selected={scope.selected} onChange={scope.change} disabled={scope.busy||!!scope.error}/><label className="mlSearchField">Search MID, receipt, sample or batch<input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Search across identifiers…" maxLength={200}/></label></div>
    {scope.error&&<p role="alert">{scope.error}</p>}
    {rules.length>0&&<div className="mlRules">{rules.map((rule,i)=><div key={i} className="mlRule"><span className="mlAnd">{i?'AND':'WHERE'}</span><select aria-label={'Filter field '+(i+1)} value={rule.field} onChange={e=>ruleChange(i,{field:e.target.value})}>{FIELDS.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select><select aria-label={'Filter operator '+(i+1)} value={rule.operator} onChange={e=>ruleChange(i,{operator:e.target.value})}><option value="contains">Contains</option><option value="equals">Equals</option></select><input aria-label={'Filter value '+(i+1)} placeholder="Enter value" value={rule.value} maxLength={200} onChange={e=>ruleChange(i,{value:e.target.value})}/><button type="button" aria-label={'Remove condition '+(i+1)} onClick={()=>setRules(old=>old.filter((_,j)=>i!==j))}>×</button></div>)}</div>}
    <div className="mlFilterActions"><button type="button" disabled={rules.length>=12} onClick={()=>setRules(old=>[...old,{...DEFAULT_RULE}])}>＋ Add filter condition</button><span>Conditions are combined with AND.</span><button type="button" onClick={clear}>Reset</button><button type="submit" className="primary">Apply filters</button></div></form>
    <div className="mlMatchBar"><b>Matching MIDs</b><span>{searchBusy?'Searching…':matches.length+' on this page'}</span>{Object.keys(columns).length>0&&<button onClick={()=>{setColumns({});setPage(1)}}>Clear column filters ({Object.keys(columns).length})</button>}<strong>{selected.length}/5 selected</strong></div>
    {searchError?<div role="alert" className="mlEmpty">{searchError}</div>:<div className="mlMatchScroll"><table className="mlMatches"><thead><tr><th>Select</th>{[['full_lifecycle'],['mid','receipt'],['date'],['material','supplier'],['batch'],['sequences'],['status']].map(keys=>
      <th key={keys[0]} scope="col">{keys.map(key=><FilterHeader key={key} column={key} controls={controls}/>)}</th>
    )}</tr></thead><tbody>{matches.map(row=>{const checked=selected.some(x=>x.mid===row.mid);return <tr key={row.mid} className={checked?'mlSelected':''}><td><input type="checkbox" aria-label={'Select '+row.mid} checked={checked} disabled={!checked&&selected.length>=5||searchBusy} onChange={()=>toggle(row)}/></td><td><span className="mlCompletion" data-complete={row.full_lifecycle==="Yes"}>{row.full_lifecycle}</span></td><td><b title={row.mid}>{row.mid.slice(0,17)}…{row.mid.slice(-5)}</b><small>{row.receipt_no}</small></td><td>{dateLabel(row.receipt_date)}</td><td><b>{row.material}</b><small>{row.supplier}</small></td><td>{row.supplier_batch}</td><td>{row.sequences}</td><td><span className="mlStatus">{fmt(row.latest_status)}</span></td></tr>})}</tbody></table>{!searchBusy&&!matches.length&&<div className="mlEmpty">No matching MIDs. Try widening your date range or filters.</div>}</div>}
    <div className="mlPagination"><span>Page {page} · up to 5 selected across pages</span><button disabled={page<=1||searchBusy} onClick={()=>setPage(p=>p-1)}>Previous</button><button disabled={!hasNext||searchBusy} onClick={()=>setPage(p=>p+1)}>Next</button></div>
   </>}
  </section>
  <section className="mlSelectionBar"><div><b>Lifecycle calendar</b><small>{selected.length} of 5 selected · complete date range · one node per stage / day / MID</small></div>{selected.length>0&&<button onClick={()=>{setSelected([]);setTip(null)}}>Clear selection</button>}</section>
  {selected.length===0?<div className="mlEmpty mlSelectPrompt">Select one or more matching MIDs to view their lifecycle calendars.</div>:<><div className="mlSelectedChips">{selected.map((m,i)=><span key={m.mid} title={m.mid}><b>{i+1}</b>{m.material} · {m.receipt_no}<button onClick={()=>toggle(m)} aria-label={'Remove selected '+m.mid}>×</button></span>)}</div>
   {compact&&<StageLegend/>}<div className="mlGraphNote"><span><Sequence seq={0}/> Initial</span><span><Sequence seq={1}/> First resampling</span><span><Sequence seq={2}/> Second resampling</span><span>↓ / → First occurrence order</span><span>×n · Repeated actions grouped</span><span>Hover or tap nodes for exact event history.</span></div>
   {lifeError&&<div role="alert" className="mlEmpty">{lifeError}</div>}
   {lifeBusy?<div role="status" className="mlEmpty">Loading selected lifecycle histories…</div>:families.map((family,i)=><FamilyCalendar key={family.mid} family={family} index={i} compact={compact} showTooltip={(node,anchor)=>setTip({node,anchor})} remove={()=>setSelected(old=>old.filter(m=>m.mid!==family.mid))} api={api} fetcher={fetcher} quality={{activeNodeId:qualitySelection?.mid===family.mid?qualitySelection.nodeId:null,onQuality:node=>{setTip(null);setQualitySelection(old=>old?.mid===family.mid&&old.nodeId===node.id?null:{mid:family.mid,nodeId:node.id})}}} closeQuality={()=>{document.querySelector<HTMLButtonElement>('.midLifecycle .mlQualityButton[aria-expanded=true]')?.focus({preventScroll:true});setQualitySelection(null)}}/>)}
   <p className="mlFootnote">Graph arrows connect distinct stage nodes by their first recorded timestamp. Repeated actions on the same date are grouped, not lost; colours and sequence labels distinguish resampling. Later repeated events are in the node details. Only recorded, timestamped events are plotted. Empty dates are not inferred.</p>
  </>}
  {tip&&<NodeTooltip node={tip.node} anchor={tip.anchor} onClose={()=>setTip(null)}/>}
 </section>;
}

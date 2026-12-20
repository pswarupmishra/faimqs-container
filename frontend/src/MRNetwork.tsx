import React,{useLayoutEffect,useEffect,useRef,useState} from 'react';
import './mr-network.css';

type Supplier={name:string|null;code:string|null};
type Receipt={receipt:string;sequence:number;disposition:string;samples:{id:string;sample:string;final:boolean}[]};
// iLog keys the MR by its original receipt. Keep the full key for API calls.
const mrNumber=(id:string)=>'MR No. '+id.replace(/^FA-RCV-/, '');
const receiptDate=new Intl.DateTimeFormat('en-GB',{dateStyle:'medium',timeZone:'UTC'});
type Branch={mr:string;receipt_date:string|null;receipts:Receipt[]};
type Network=Branch & {supplier:Supplier;before:Branch[];after:Branch[]};
const outcomes:Record<string,string>={
  ACCEPTED:'Accepted', REJECTED:'Rejected', ACCEPTED_WITH_DEVIATION:'Accepted with deviation',
  CONDITIONALLY_ACCEPTED:'Conditionally accepted', ON_HOLD:'On hold'
};

export function MRLink({mr,open}:{mr:string;open:(mr:string)=>void}){
  return <span className="mrLink"><span>{mr}</span>
    <button type="button" aria-haspopup="dialog" aria-label={'View network for '+mr} title="View MR network" onClick={()=>open(mr)}>
      <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
        <path d="M7 11 16 6M7 13l9 5"/><circle cx="5" cy="12" r="3"/><circle cx="18.5" cy="5" r="3"/><circle cx="18.5" cy="19" r="3"/>
      </svg>
    </button>
  </span>
}

export default function MRNetwork({mr,api,fetcher,storeIds,close}:{mr:string;api:string;fetcher:typeof fetch;storeIds?:string;close:()=>void}){
  const dialog=useRef<HTMLDialogElement>(null);
  const [graph,setGraph]=useState<Network>();
  const rows=graph?.receipts;
  const [selected,select]=useState<Selection>();
  const [error,setError]=useState(false);
  const [retry,setRetry]=useState(0);
  useEffect(()=>{
    const el=dialog.current!;
    el.showModal();
    return ()=>el.close();
  },[]);
  useEffect(()=>{
    const controller=new AbortController();
    const params=new URLSearchParams({mr});
    if(storeIds!==undefined) params.set('store_ids',storeIds);
    setError(false);setGraph(undefined);
    fetcher(api+'/reports/ilog/network?'+params,{signal:controller.signal})
      .then(response=>{if(!response.ok) throw Error();return response.json()})
      .then(data=>{if(!controller.signal.aborted)setGraph(data)})
      .catch(()=>{if(!controller.signal.aborted)setError(true)});
    return ()=>controller.abort();
  },[api,mr,fetcher,storeIds,retry]);
  const count=rows?.reduce((n,r)=>n+r.samples.length,0);
  return <dialog ref={dialog} className="mrNetwork" aria-labelledby="networkTitle" onCancel={close}
    onClick={e=>{if(e.target===dialog.current)close()}}>
    <header><img src="/jsw-group-logo.webp" alt="JSW"/>
      <div><h2 id="networkTitle">MR network</h2>
        <small>{rows ? 'Current MR · '+rows.length+' receipt'+(rows.length===1?'':'s')+' · '+count+' sample'+(count===1?'':'s') : mr}</small>
      </div>
      <button type="button" aria-label="Close MR network" onClick={close}>×</button>
    </header>
    {graph ? <Graph graph={graph} inspect={select}/> : <div role="status" style={{padding:32}}>
      {error ? <>Unable to load this network. <button onClick={()=>setRetry(n=>n+1)}>Retry</button></> : 'Loading receipt history…'}
    </div>}
    {selected && <Comparison sample={selected} api={api} fetcher={fetcher} close={()=>select(undefined)}/>}
    <footer>Final shows the marked sample’s disposition. Latest shows the last recorded disposition when no sample is marked final. Select a sample badge to compare results. Select the supplier to compare up to three earlier and three later MRs for this material, plant, SMS and store. Each sample shows its receipt’s disposition. The Final badge marks the individual sample.</footer>
  </dialog>
}

type Selection={id:string;sample:string;receipt:string};
type Node={receiptDate?:string|null;summary?:React.ReactNode;selection?:Selection;kind?:string;hint?:string;toggle?:()=>void;expanded?:boolean;id:string;label:string;x:number;y:number;width:number;parent?:number;status?:string;final?:boolean};
type Motion={x:number;y:number;vx:number;vy:number};
const resting=()=>({x:0,y:0,vx:0,vy:0});
function MRStatus({receipts}:{receipts:Receipt[]}){
  const newest=[...receipts].reverse();
  const marked=newest.find(r=>r.samples.some(s=>s.final));
  const source=marked || newest.find(r=>outcomes[r.disposition]) || newest[0];
  if(!source)return null;
  const sample=marked?.samples.find(s=>s.final);
  const label=outcomes[source.disposition] || 'Pending';
  const detail=sample ? 'Marked final · '+sample.sample :
    'No final sample marked · Latest disposition';
  return <div className="mrSummary" title={detail+' · '+source.receipt+' · '+source.disposition.replace(/_/g,' ')}>
    <span data-result={source.disposition} aria-label={detail+' · '+label}>
      <svg width="12" height="12" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="8" cy="8" r="6.7"/>
        <path d={marked?'M4.5 8 7 10.5 11.5 5.7':'M8 4v4l3 1.5'}/>
      </svg>
      {marked?'Final':'Latest'} · {label}
    </span>
  </div>
}

function Graph({graph,inspect}:{graph:Network;inspect:(s:Selection)=>void}){
  const {supplier,before,after}=graph;
  const [expanded,setExpanded]=useState(false);
  const [collapsed,setCollapsed]=useState(false);
  const width=collapsed?660:1208;
  const [opened,setOpened]=useState<string[]>([]);
  const viewport=useRef<HTMLDivElement>(null);
  const clicked=useRef(0);
  const dragged=useRef(false);
  const related=before.length+after.length;
  const nodes:Node[]=[{
    id:supplier.name || 'Supplier unavailable',label:['Supplier',supplier.code].filter(Boolean).join(' · '),
    x:30,y:0,width:204,kind:'mrSupplier',expanded,
    hint:related ? (expanded?'−  Hide nearby MRs':'+  Show nearby MRs'):'No other matching MRs',
    toggle:related ? ()=>{setExpanded(!expanded);setOpened([])} : undefined
  }];
  const branches=expanded?[...before,graph,...after]:[graph];
  let y=84;
  let currentY=0;
  for(const branch of branches){
    const current=branch===graph;
    const previous=before.includes(branch);
    const visible=!collapsed && (current||opened.includes(branch.mr));
    const samples=branch.receipts.reduce((n,r)=>n+r.samples.length,0);
    const slots=visible?branch.receipts.reduce((n,r)=>n+Math.max(1,r.samples.length),0):1;
    const center=y+(slots-1)*57;
    if(current)currentY=center;
    const index=nodes.length;
    nodes.push({
      id:branch.mr,receiptDate:branch.receipt_date,summary:<MRStatus receipts={branch.receipts}/>,label:current?'Current MR':previous?'Previous MR':'Later MR',
      kind:current?'mrOrigin':previous?'mrPrevious':'mrLater',
      x:collapsed?384:294,y:center,width:246,parent:0,expanded:visible,
      hint:collapsed||current?undefined:(visible?'−  Hide receipts':'+  '+branch.receipts.length+' receipt'+(branch.receipts.length===1?'':'s')+' · '+samples+' sample'+(samples===1?'':'s')),
      toggle:collapsed||current?undefined:()=>setOpened(visible?opened.filter(id=>id!==branch.mr):[...opened,branch.mr])
    });
    if(!visible){y+=114;continue}
    for(const r of branch.receipts){
      const n=Math.max(1,r.samples.length);
      const parent=nodes.length;
      nodes.push({id:r.receipt,label:'Receipt · '+(r.sequence?'Resample '+r.sequence:'Initial'),x:600,y:y+(n-1)*57,width:220,parent:index});
      r.samples.forEach((s,i)=>nodes.push({selection:{id:s.id,sample:s.sample,receipt:r.receipt},id:s.sample,label:'Sample',x:900,y:y+i*114,width:278,parent,status:r.disposition,final:s.final}));
      y+=114*n;
    }
  }
  let height=Math.max(308,y-30);
  // With only the current branch open, pack the MR column independently.
  if(collapsed){
    currentY=height/2;
  }else if(expanded && !opened.length){
    const mrNodes=nodes.filter(node=>node.parent===0);
    const spacing=114;
    const treeHeight=height-related*114;
    height=Math.max(treeHeight,related*spacing+144);
    mrNodes.forEach((node,i)=>{node.y=height/2+(i-related/2)*spacing});
    const shift=height/2-currentY;
    for(const node of nodes)if(!node.kind)node.y+=shift;
    currentY=height/2;
  }
  if(branches.length===1 && y===198){
    for(const node of nodes)node.y=height/2;
    currentY=height/2;
  }
  nodes[0].y=currentY;
  useLayoutEffect(()=>{
    const el=viewport.current!;
    const target=nodes[clicked.current]||nodes[0];
    el.scrollTop=(!collapsed && opened.length?target.y:height/2)-el.clientHeight/2;
  },[expanded,opened,collapsed]);
  // Spring anchors preserve the reading order. Neighboring nodes respond to the pull.
  const [offsets,setOffsets]=useState<Motion[]>([]);
  const drag=useRef<{index:number;x:number;y:number} | null>(null);
  const frame=useRef(0);
  useEffect(()=>()=>cancelAnimationFrame(frame.current),[]);
  function move(index:number,x:number,y:number){
    cancelAnimationFrame(frame.current);
    const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
    let state=nodes.map((_,i)=>offsets[i]||resting());
    state[index]={...resting(),x,y};
    function step(){
      let moving=false;
      state=state.map((p,i)=>{
        if(drag.current?.index===i)return p;
        if(reduced)return resting();
        const parent=nodes[i].parent;
        const anchor=parent===undefined?resting():state[parent];
        const vx=(p.vx+(anchor.x*.35-p.x)*.14)*.76;
        const vy=(p.vy+(anchor.y*.35-p.y)*.14)*.76;
        if(Math.abs(vx)+Math.abs(vy)+Math.abs(anchor.x*.35-p.x)+Math.abs(anchor.y*.35-p.y)>.1) moving=true;
        return {x:p.x+vx,y:p.y+vy,vx,vy};
      });
      setOffsets(state);
      if(moving)
        frame.current=requestAnimationFrame(step);
    }
    step();
  }
  const placed=nodes.map((node,i)=>({...node,x:node.x+(offsets[i]?.x||0),y:node.y+(offsets[i]?.y||0)}));
  function activate(node:Node,index:number){
    if(!node.toggle)return;
    clicked.current=index;
    cancelAnimationFrame(frame.current);
    setOffsets([]);
    node.toggle();
  }
  return <>
    <div className="mrCompare">
      {expanded && <>
      <span>{before.length} previous</span><b>Current · {mrNumber(graph.mr)}</b><span>{after.length} later</span>
      </>}
      <button type="button" aria-expanded={!collapsed} title={collapsed?'Restore receipts and samples':'Show supplier and MRs only'}
        onClick={()=>{
          cancelAnimationFrame(frame.current);
          setOffsets([]);
          clicked.current=0;
          setCollapsed(!collapsed);
        }}>{collapsed?'Expand':'Collapse'}</button>
      {expanded && <button type="button" onClick={()=>activate(nodes[0],0)}>Current only</button>}
    </div>
    <div ref={viewport} className="mrViewport" tabIndex={0} aria-label={collapsed?'Supplier and MRs only':'Supplier to MR to receipts to samples'}>
    <div className="mrCanvas" style={{height,width}}>
      <svg width={width} height={height} aria-hidden="true">
        <defs><marker id="mrArrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0 10 5 0 10Z" fill="#6598da"/></marker></defs>
        {placed.map((node,i)=>{
          if(node.parent===undefined)return null;
          const p=placed[node.parent],x=p.x+p.width,end=node.x-5,mid=(x+end)/2;
          return <path key={i} d={`M${x},${p.y} C${mid},${p.y} ${mid},${node.y} ${end},${node.y}`} fill="none" stroke="#85abe0" strokeWidth="1.8" markerEnd="url(#mrArrow)"/>
        })}
      </svg>
      {placed.map((node,i)=><div key={(node.kind||node.label)+node.id} className={'mrNode '+(node.kind||'')}
        role={node.toggle?'button':undefined} tabIndex={node.toggle?0:undefined} aria-expanded={node.toggle?node.expanded:undefined}
        onClick={e=>{if(!dragged.current||e.detail===0)activate(node,i)}}
        onKeyDown={e=>{if(node.toggle&&(e.key==='Enter'||e.key===' ')){e.preventDefault();activate(node,i)}}} style={{left:node.x,top:node.y,width:node.width}}
        onPointerDown={e=>{
          if(e.button!==0||drag.current)return;
          cancelAnimationFrame(frame.current);
          dragged.current=false;
          e.currentTarget.setPointerCapture(e.pointerId);
          drag.current={index:i,x:e.clientX-(offsets[i]?.x||0),y:e.clientY-(offsets[i]?.y||0)};
        }}
        onPointerMove={e=>{
          const d=drag.current;
          if(d?.index!==i)return;
          if(!dragged.current && Math.hypot(e.clientX-d.x,e.clientY-d.y)<5)return;
          dragged.current=true;
          const limit=expanded?node.kind?5:10:i<2?height/2-65:node.status?12:20;
          move(i,Math.max(-25,Math.min(25,e.clientX-d.x)),Math.max(-limit,Math.min(limit,e.clientY-d.y)));
        }}
        onLostPointerCapture={()=>{drag.current=null;move(i,offsets[i]?.x||0,offsets[i]?.y||0)}}>
        <div className="mrNodeHeading">
          <small>{node.label}</small>
          {node.receiptDate && <time dateTime={node.receiptDate} title="Original MR receipt date"
            aria-label={'Receipt date '+receiptDate.format(new Date(node.receiptDate))}>
            <svg width="12" height="12" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
              <rect x="2" y="4" width="16" height="14" rx="3"/><path d="M6 2v4m8-4v4M2 9h16"/>
            </svg>
            {receiptDate.format(new Date(node.receiptDate))}
          </time>}
        </div>
        <strong title={node.summary ? 'Original receipt · '+node.id : undefined}>
          {node.summary ? mrNumber(node.id) : node.id}
        </strong>
        {node.summary}
        {node.hint && <em>{node.hint}</em>}
        {node.selection && <div><button type="button" className="mrOutcome" data-result={node.status}
          aria-haspopup="dialog" title="Compare specification and actual results"
          aria-label={(outcomes[node.status||'']||'Pending disposition')+' · Specification vs actual for '+node.id}
          onPointerDown={e=>e.stopPropagation()}
          onClick={e=>{e.stopPropagation();inspect(node.selection!)}}>
          {outcomes[node.status||'']||'Pending disposition'} <b aria-hidden="true">›</b>
        </button>
          {node.final && <span className="mrFinal">✓ Final</span>}</div>}
      </div>)}
    </div>
  </div></>
}

type Test={specification_attribute_id:string;code:string;name:string;uom:string|null;
  lsl:number|null;usl:number|null;aim_value:number|null;target_value:string|null;
  result:number|string|null;evaluation:string};

function Comparison({sample,api,fetcher,close}:{sample:Selection;api:string;fetcher:typeof fetch;close:()=>void}){
  const panel=useRef<HTMLDialogElement>(null);
  const [details,setDetails]=useState<{tests:Test[];version:string|null;tested_by:string|null;tested_at:string|null;disposition_remark:string|null}>();
  const tests=details?.tests;
  const [failed,setFailed]=useState(false);
  const [retry,setRetry]=useState(0);
  useEffect(()=>{
    const el=panel.current!;
    el.showModal();
    return ()=>el.close();
  },[]);
  useEffect(()=>{
    const controller=new AbortController();
    setFailed(false);
    fetcher(api+'/samples/'+encodeURIComponent(sample.id)+'/comparison',{signal:controller.signal})
      .then(response=>{if(!response.ok)throw Error();return response.json()})
      .then(data=>{if(!controller.signal.aborted)setDetails(data)})
      .catch(()=>{if(!controller.signal.aborted)setFailed(true)});
    return ()=>controller.abort();
  },[api,fetcher,sample.id,retry]);
  return <dialog ref={panel} className="mrComparison" aria-labelledby="mrComparisonTitle"
    onCancel={e=>{e.stopPropagation();close()}} onClick={e=>{if(e.target===panel.current)close()}}>
    <header>
      <img src="/jsw-group-logo.webp" alt="JSW"/>
      <div><h2 id="mrComparisonTitle">Specification vs actual</h2>
        <small>{sample.sample} · {sample.receipt}</small></div>
      <button type="button" onClick={close} aria-label="Close comparison">×</button>
    </header>
    {details && <dl className="mrTestInfo">
      <div><dt>Specification version</dt><dd>{details.version || 'Unavailable'}</dd></div>
      <div><dt>Tested by</dt><dd>{details.tested_by || 'Not recorded'}</dd></div>
      <div><dt>Tested date (IST)</dt><dd>{details.tested_at ?
        <time dateTime={details.tested_at}>{new Date(details.tested_at).toLocaleString('en-GB',{
          timeZone:'Asia/Kolkata',dateStyle:'medium',timeStyle:'short'
        })}</time> : 'Not recorded'}</dd></div>
      <div className="mrRemark"><dt>Disposition remark</dt>
        <dd>{details.disposition_remark || 'No remark recorded'}</dd>
      </div>
    </dl>}
    {tests?.length ? <div className="mrTests">
      <table aria-label="Sample results compared with receipt specification">
        <thead><tr><th>Attribute</th><th>Min</th><th>Aim / Target</th><th>Max</th><th>Actual</th><th>Evaluation</th></tr></thead>
        <tbody>{tests.map(t=><tr key={t.specification_attribute_id}>
          <td><strong>{t.code}</strong>{t.uom && ' · '+t.uom}<br/><small>{t.name}</small></td>
          <td>{t.lsl??'—'}</td><td>{t.aim_value??t.target_value??'—'}</td><td>{t.usl??'—'}</td>
          <td><strong>{t.result??'Pending'}</strong></td>
          <td><span data-evaluation={t.evaluation}>{t.evaluation}</span></td>
        </tr>)}</tbody>
      </table>
    </div> : <p role="status">{failed ? <>Unable to load results. <button onClick={()=>setRetry(n=>n+1)}>Retry</button></>
      : tests ? 'No quality attributes are configured for this specification.' : 'Loading sample results…'}</p>}
  </dialog>
}

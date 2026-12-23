import PopupBrand from './PopupBrand';
import React,{useEffect,useMemo,useRef,useState,useId} from 'react';
import LocationTreeFilter from './LocationTreeFilter';
import {useReportLocations} from './ReportScope';
import {ElementPoint,TimeMode,dayIST,dateTimeIST,groupedBoxes,supplierSeries,timestampMeans,TimestampMean} from './elementReportStats';
import './element-reports.css';

type Option={id:string;code:string;name:string;unit?:string|null};
type Material=Option&{suppliers:Option[];elements:Option[]};
type Series={points:ElementPoint[];code:string;name:string;unit:string|null};
type Mode='line'|TimeMode;
type Range=[number,number];
type HoverPoint={date:string;value:number;raw?:ElementPoint;mean?:TimestampMean};
type Menu={x:number;y:number;scope?:ElementPoint[];label?:string};
const palette=['#1769cf','#c47c11','#8a55c5','#159b90','#cf4e86','#547897','#a35d37','#5b8b34','#6565d7','#ad4462'];
const meanLabel=(n:number)=>n.toLocaleString('en-IN',{useGrouping:false,maximumFractionDigits:6});
const format=(n:number|null)=>n===null?'—':Number(n.toPrecision(6)).toString();
const bound=(n:number,min:number,max:number)=>Math.min(max,Math.max(min,n));
const all={id:'all',code:'',name:'All Suppliers'};
const dragType='application/x-faiqms-element-report';

async function getJSON(fetcher:typeof fetch,url:string,signal:AbortSignal){
 const response=await fetcher(url,{signal});const body=await response.json();
 if(!response.ok)throw Error(typeof body.detail==='string'?body.detail:'Unable to load Element Reports');
 return body;
}
function useEsc(close:()=>void){useEffect(()=>{const fn=(e:KeyboardEvent)=>{if(e.key==='Escape')close()};document.addEventListener('keydown',fn);return()=>document.removeEventListener('keydown',fn)},[close]);}

function Details({rows,heading,close}:{rows:ElementPoint[];heading:string;close:()=>void}){
 const [page,setPage]=useState(0),[search,setSearch]=useState('');
 const ref=useRef<HTMLDialogElement>(null);
 useEffect(()=>{ref.current?.showModal()},[]);
 const filtered=useMemo(()=>rows.filter(p=>[p.sample_no,p.receipt_no,p.mid,p.supplier,p.location,p.version,p.disposition].some(v=>String(v).toLowerCase().includes(search.toLowerCase()))),[rows,search]);
 const count=100,pages=Math.max(1,Math.ceil(filtered.length/count));
 return <dialog ref={ref} className="erDetails" onCancel={e=>{e.preventDefault();close()}} onClick={e=>{if(e.target===e.currentTarget)close()}} aria-label="Sample details">
  <div className="erDetailsBody"><header><div><PopupBrand/><h2>Sample details</h2><p>{heading} · {rows.length.toLocaleString('en-IN')} observations</p></div><button autoFocus onClick={close} aria-label="Close sample details">×</button></header>
   <label className="erDetailsSearch">Search samples <input placeholder="MR, MID, supplier, location…" value={search} onChange={e=>{setSearch(e.target.value);setPage(0)}}/></label>
   <div className="erTableWrap"><table><thead><tr>{['Sample','MR','MID','Sequence','Supplier','Location','Receipt time','Sample time','Analysis time (IST)','Value','Unit','Spec version','LSL','USL','Final','Result status','Evaluation','Disposition'].map(x=><th key={x}>{x}</th>)}</tr></thead>
   <tbody>{filtered.slice(page*count,(page+1)*count).map(p=><tr key={p.id}><td>{p.sample_no}</td><td>{p.receipt_no}</td><td>{p.mid}</td><td>{p.sequence} · {p.sample_type}</td><td>{p.supplier}</td><td>{p.location}</td><td>{dateTimeIST(p.receipt_date)}</td><td>{dateTimeIST(p.sample_date)}</td><td>{dateTimeIST(p.date)}</td><td className="erNumeric">{p.value}</td><td>{p.unit||'—'}</td><td>{p.version}</td><td>{p.lsl??'—'}</td><td>{p.usl??'—'}</td><td>{p.is_final?'Yes':'No'}</td><td>{p.result_status}</td><td>{p.evaluation_status}</td><td>{p.disposition}</td></tr>)}</tbody></table>{!filtered.length&&<p className="erEmpty">No matching samples.</p>}</div>
   <footer><span>{filtered.length.toLocaleString('en-IN')} rows · Page {page+1} of {pages}</span><button disabled={page===0} onClick={()=>setPage(n=>n-1)}>Previous</button><button disabled={page+1>=pages} onClick={()=>setPage(n=>n+1)}>Next</button></footer>
  </div>
 </dialog>;
}

function Chart({series,combined,zoom,setZoom,mode,setMode}:{series:Series;combined:boolean;zoom:Range|null;setZoom:(v:Range|null)=>void;mode:Mode;setMode:(v:Mode)=>void}){
 const points=series.points;
 const clip=useId().replace(/:/g,'');
 const [menu,setMenu]=useState<Menu|null>(null),[analysis,setAnalysis]=useState(false),[details,setDetails]=useState<{rows:ElementPoint[];heading:string}|null>(null);
 const [analysisSupplier,setAnalysisSupplier]=useState<string|null>(null);
 const [hover,setHover]=useState<{p:HoverPoint;x:number;y:number}|null>(null);
 const [brush,setBrush]=useState<Range|null>(null);
 const brushStart=useRef<number|null>(null),svgRef=useRef<SVGSVGElement>(null),menuRef=useRef<HTMLDivElement>(null);
 const closeMenu=()=>{setMenu(null);setAnalysis(false)};
 useEsc(closeMenu);
 useEffect(()=>{if(!menu)return;const close=(e:PointerEvent)=>{if(!menuRef.current?.contains(e.target as Node))closeMenu()};document.addEventListener('pointerdown',close);return()=>document.removeEventListener('pointerdown',close)},[menu]);
 useEffect(()=>{if(menu)menuRef.current?.querySelector('button')?.focus()},[menu]);
 const full:Range=points.length?[Date.parse(points[0].date),Date.parse(points[points.length-1].date)]:[0,1];
 const domain=zoom??full;
 const allVisible=useMemo(()=>points.filter(p=>Date.parse(p.date)>=domain[0]&&Date.parse(p.date)<=domain[1]),[points,domain[0],domain[1]]);
 const visible=useMemo(()=>mode==='line'||!analysisSupplier?allVisible:allVisible.filter(p=>p.supplier_id===analysisSupplier),[mode,analysisSupplier,allVisible]);
 const activeSeries=useMemo(()=>supplierSeries(visible),[visible]);
 const combinedLine=combined&&mode==='line';
 const means=useMemo(()=>combinedLine?timestampMeans(visible):[],[combinedLine,visible]);
 const plotted=useMemo<HoverPoint[]>(()=>combinedLine?means.map(mean=>({date:mean.date,value:mean.value,mean})):visible.map(raw=>({date:raw.date,value:Number(raw.value),raw})),[combinedLine,means,visible]);
 const colorMap=useMemo(()=>new Map(supplierSeries(points).map(([id],i)=>[id,palette[i]??`hsl(${(i*137.508)%360} 65% 43%)`])),[points]);
 const boxes=useMemo(()=>mode==='line'?[]:groupedBoxes(visible,mode),[visible,mode]);
 const values=visible.flatMap(p=>[Number(p.value),...(p.lsl===null?[]:[Number(p.lsl)]),...(p.usl===null?[]:[Number(p.usl)])]);
 const min=values.length?Math.min(...values):0,max=values.length?Math.max(...values):1;
 const pad=(max-min)*.09||Math.max(Math.abs(min)*.04,.001),lo=min-pad,hi=max+pad;
 const W=mode==='line'?1000:Math.max(1000,boxes.length*105+110),H=400,L=76,R=25,T=22,B=mode==='line'?65:91,span=W-L-R,ph=H-T-B;
 const y=(n:number)=>T+(hi-n)/(hi-lo)*ph;
 const timeX=(t:number)=>L+(domain[1]===domain[0]?.5:(t-domain[0])/(domain[1]-domain[0]))*span;
 const pos=(p:{date:string})=>timeX(Date.parse(p.date));
 const xAt=(e:React.PointerEvent<SVGSVGElement>)=>bound((e.clientX-e.currentTarget.getBoundingClientRect().left)*W/e.currentTarget.getBoundingClientRect().width,L,W-R);
 const zoomAt=(a:number,b:number)=>{const start=domain[0]+(Math.min(a,b)-L)/span*(domain[1]-domain[0]),end=domain[0]+(Math.max(a,b)-L)/span*(domain[1]-domain[0]);if(points.some(p=>Date.parse(p.date)>=start&&Date.parse(p.date)<=end))setZoom([start,end])};
 const zoomButton=(factor:number)=>{const middle=(domain[0]+domain[1])/2,half=(domain[1]-domain[0])*factor/2;if(half<=0)return;const next:Range=[Math.max(full[0],middle-half),Math.min(full[1],middle+half)];if(points.some(p=>Date.parse(p.date)>=next[0]&&Date.parse(p.date)<=next[1]))setZoom(next)};
 const openMenu=(e:React.MouseEvent,scope?:ElementPoint[],label?:string)=>{e.preventDefault();e.stopPropagation();setHover(null);setAnalysis(false);setMenu({x:bound(e.clientX,8,Math.max(8,window.innerWidth-255)),y:bound(e.clientY,8,Math.max(8,window.innerHeight-380)),scope,label})};
 const openDetails=(rows:ElementPoint[],heading:string)=>{closeMenu();setDetails({rows,heading})};
 const changeMode=(next:Mode,supplier:string|null=null)=>{setAnalysisSupplier(next==='line'?null:supplier);setMode(next);setHover(null);closeMenu()};
 const heading=zoom?dayIST(domain[0])+' – '+dayIST(domain[1])+' · zoomed range':'Selected date range';
 // Draw specification limits as steps only across successive samples of the same supplier.
 // Null gaps break paths. Exact markers retain version-specific bounds at observations.
 function specPath(rows:{date:string;lsl:string|null;usl:string|null}[],key:'lsl'|'usl'){
  let path='',previous:typeof rows[number]|null=null;
  for(const p of rows){const val=p[key];if(val===null){previous=null;continue}const px=pos(p),py=y(Number(val));
   if(previous&&previous[key]!==null)path+=' H'+px+' V'+py;
   else path+=' M'+px+' '+py;
   previous=p;
  }return path;
 }
 return <section className="erChart">
  <header className="erChartHeader"><div><h2>{series.code} · {mode==='line'?'Lab analysis':mode==='weekly'?'Weekly distributions':'Monthly distributions'}</h2><p>{visible.length.toLocaleString('en-IN')} observations{combinedLine?' · '+means.length.toLocaleString('en-IN')+' timestamps':''} · {activeSeries.length} supplier{activeSeries.length===1?'':'s'} · {heading}</p></div>
   <div className="erTools">
    {mode!=='line'?<button onClick={()=>changeMode('line')}>← Return to Main Chart</button>:<><button disabled={!points.length||domain[1]===domain[0]} onClick={()=>zoomButton(.5)} aria-label="Zoom in">＋</button><button disabled={!zoom} onClick={()=>zoomButton(2)} aria-label="Zoom out">−</button><button disabled={!zoom} onClick={()=>setZoom(null)}>Reset zoom</button></>}
    <button disabled={!visible.length} onClick={e=>openMenu(e)} aria-label="Chart actions">⋯</button>
   </div>
  </header>
  <div className="erLegend">{combinedLine?<span><i style={{background:palette[0]}}/>All suppliers · timestamp mean</span>:activeSeries.map(([id,rows])=><span key={id}><i style={{background:colorMap.get(id)}}/>{rows[0].supplier}</span>)}<span><i className="erLimit erUpper"/>USL</span><span><i className="erLimit erLower"/>LSL</span></div>
  {!visible.length?<div className="erEmpty">No numerical analysis values in the selected scope.</div>:<div className="erPlotScroll"><div className="erPlot" style={{minWidth:mode==='line'?600:W}}>
   <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={mode==='line'?'Interactive time series; drag along the chart to zoom. Use Chart actions for time analysis or sample details.':'Grouped supplier and specification version box plots'} onContextMenu={e=>openMenu(e)}
     onPointerDown={e=>{if(mode!=='line'||e.button!==0||domain[0]===domain[1])return;const x=xAt(e);brushStart.current=x;setBrush([x,x]);setHover(null);e.currentTarget.setPointerCapture(e.pointerId)}}
     onPointerMove={e=>{if(brushStart.current!==null){setBrush([brushStart.current,xAt(e)]);return}if(mode==='line'&&plotted.length){const x=xAt(e),rect=e.currentTarget.getBoundingClientRect(),mouseY=(e.clientY-rect.top)*H/rect.height;let nearest=plotted[0],distance=Infinity;for(const p of plotted){const d=(pos(p)-x)**2+(y(Number(p.value))-mouseY)**2;if(d<distance){distance=d;nearest=p}}if(distance<28**2)setHover({p:nearest,x:pos(nearest)/W*100,y:y(Number(nearest.value))/H*100});else setHover(null)}}}
     onPointerUp={e=>{if(brushStart.current===null)return;const a=brushStart.current,b=xAt(e);brushStart.current=null;setBrush(null);if(Math.abs(a-b)>7)zoomAt(a,b)}}
     onPointerCancel={()=>{brushStart.current=null;setBrush(null)}} onPointerLeave={()=>setHover(null)}>
    <defs><clipPath id={clip}><rect x={L} y={T} width={span} height={ph}/></clipPath></defs>
    {Array.from({length:6},(_,i)=>lo+(hi-lo)*i/5).map((v,i)=><g key={i}><line className="erGridLine" x1={L} x2={W-R} y1={y(v)} y2={y(v)}/><text className="erAxis" textAnchor="end" x={L-10} y={y(v)+4}>{format(v)}</text></g>)}
    <text className="erAxis" x={20} y={T+ph/2} transform={`rotate(-90 20 ${T+ph/2})`} textAnchor="middle">{series.code}{series.unit?' ('+series.unit+')':''}</text>
    {mode==='line'?<>
     {Array.from({length:6},(_,i)=>domain[0]+(domain[1]-domain[0])*i/5).filter((v,i,a)=>i===0||v!==a[i-1]).map((t,i)=><text className="erAxis" key={i} x={timeX(t)} y={H-37} textAnchor={i===0?'start':i===5?'end':'middle'}>{new Date(t).toLocaleDateString('en-IN',{timeZone:'Asia/Kolkata',day:'numeric',month:'short',year:'2-digit'})}</text>)}
     <text className="erAxis" x={W/2} y={H-12} textAnchor="middle">Analysis date · IST</text>
     <g clipPath={`url(#${clip})`}>
      {combinedLine?<>{(['lsl','usl'] as const).map(key=><g key={key}><path d={specPath(means,key)} className={key==='lsl'?'erLower':'erUpper'} fill="none"/>{means.flatMap(p=>p.specs.filter(spec=>spec[key]!==null).map((spec,i)=><line key={p.date+'-'+i} x1={pos(p)-4} x2={pos(p)+4} y1={y(Number(spec[key]))} y2={y(Number(spec[key]))} className={key==='lsl'?'erLower':'erUpper'}><title>{spec.version} · {key.toUpperCase()} {spec[key]}</title></line>))}</g>)}</>:activeSeries.map(([id,rows])=><g key={id}>{(['lsl','usl'] as const).map(key=><g key={key}><path d={specPath(rows,key)} className={key==='lsl'?'erLower':'erUpper'} fill="none"/>{rows.filter(p=>p[key]!==null).map(p=><line key={p.id} x1={pos(p)-2} x2={pos(p)+2} y1={y(Number(p[key]))} y2={y(Number(p[key]))} className={key==='lsl'?'erLower':'erUpper'}/>)}</g>)}</g>)}
      {combinedLine?<g onContextMenu={e=>openMenu(e,undefined,'All suppliers · timestamp mean')}>
       <polyline points={means.map(p=>pos(p)+','+y(p.value)).join(' ')} fill="none" stroke={palette[0]} strokeWidth="1.8" strokeLinejoin="round"/>
       <polyline points={means.map(p=>pos(p)+','+y(p.value)).join(' ')} fill="none" stroke="transparent" strokeWidth="12" pointerEvents="stroke"/>
       {means.map(p=><circle key={p.date} cx={pos(p)} cy={y(p.value)} r={means.length>400?1.35:3} fill={palette[0]}><title>{dateTimeIST(p.date)} · Mean {meanLabel(p.value)} {series.unit} · n={p.rows.length}</title></circle>)}
      </g>:activeSeries.map(([id,rows])=><g key={id} onContextMenu={e=>openMenu(e,rows,rows[0].supplier)}><polyline points={rows.map(p=>pos(p)+','+y(Number(p.value))).join(' ')} fill="none" stroke={colorMap.get(id)} strokeWidth="1.8" strokeLinejoin="round"/><polyline points={rows.map(p=>pos(p)+','+y(Number(p.value))).join(' ')} fill="none" stroke="transparent" strokeWidth="12" pointerEvents="stroke"/>{rows.map(p=><circle key={p.id} cx={pos(p)} cy={y(Number(p.value))} r={rows.length>400?1.35:3} fill={colorMap.get(id)}><title>{p.supplier} · {p.sample_no} · {p.value} {p.unit} · Spec {p.version}</title></circle>)}</g>)}
      {brush&&<rect x={Math.min(...brush)} width={Math.abs(brush[1]-brush[0])} y={T} height={ph} className="erBrush" pointerEvents="none"/>}
      {hover&&<circle cx={pos(hover.p)} cy={y(Number(hover.p.value))} r="5" stroke={hover.p.mean?palette[0]:colorMap.get(hover.p.raw!.supplier_id)} strokeWidth="2" fill="var(--er-surface)" pointerEvents="none"/>}
     </g>
    </>:<>
     {boxes.map((g,i)=>{const gap=span/boxes.length,x=L+(i+.5)*gap,w=Math.min(64,gap*.63),color=colorMap.get(g.supplier_id);const label=mode==='monthly'?new Date(g.period+'T00:00:00Z').toLocaleDateString('en-IN',{month:'short',year:'2-digit',timeZone:'UTC'}):'Week of '+new Date(g.period+'T00:00:00Z').toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'2-digit',timeZone:'UTC'});return <g key={i} onContextMenu={e=>openMenu(e,g.points,g.supplier+' · '+label+' · v'+g.version)} onClick={()=>openDetails(g.points,g.supplier+' · '+label+' · '+g.version)} className="erBoxGroup">
      <rect x={x-gap/2} y={T} width={gap} height={ph} fill="transparent"/>
      {g.lsl!==null&&<line x1={x-w/2-7} x2={x+w/2+7} y1={y(Number(g.lsl))} y2={y(Number(g.lsl))} className="erLower"/>}
      {g.usl!==null&&<line x1={x-w/2-7} x2={x+w/2+7} y1={y(Number(g.usl))} y2={y(Number(g.usl))} className="erUpper"/>}
      <line x1={x} x2={x} y1={y(g.lower)} y2={y(g.upper)} stroke={color} strokeWidth="1.5"/>{[g.lower,g.upper].map((v,j)=><line key={j} x1={x-w/4} x2={x+w/4} y1={y(v)} y2={y(v)} stroke={color}/>)}
      <rect x={x-w/2} y={y(g.q3)} width={w} height={Math.max(1,y(g.q1)-y(g.q3))} stroke={color} fill={color} fillOpacity=".17" rx="2"/><line x1={x-w/2} x2={x+w/2} y1={y(g.median)} y2={y(g.median)} stroke={color} strokeWidth="2.5"/>
      {g.outliers.map((v,j)=><circle key={j} cx={x} cy={y(v)} r="3" fill="var(--er-surface)" stroke={color}/>)}
      <text className="erAxis" x={x} y={H-63} textAnchor="middle">{label}</text><text className="erAxis" x={x} y={H-47} textAnchor="middle" fill={color}>{g.supplier.length>16?g.supplier.slice(0,14)+'…':g.supplier}</text><text className="erAxis" x={x} y={H-31} textAnchor="middle">{g.version} · n={g.count}</text>
      <title>{g.supplier} | {label} | Spec {g.version} | n={g.count}\nMinimum {format(g.min)} · Maximum {format(g.max)}\nQ1 {format(g.q1)} · Median {format(g.median)} · Q3 {format(g.q3)}\nMean {format(g.mean)} · SD {format(g.sd)} · IQR {format(g.iqr)}\nWhiskers {format(g.lower)} – {format(g.upper)} · Outliers {g.outliers.length}\nLSL {g.lsl??'not set'} · USL {g.usl??'not set'}</title>
     </g>})}
     <text className="erAxis" x={W/2} y={H-9} textAnchor="middle">{mode==='weekly'?'ISO weeks (Monday–Sunday)':'Calendar months'} · grouped by supplier and specification version</text>
    </>}
   </svg>
   {hover&&mode==='line'&&<div className="erTooltip" style={{left:`${bound(hover.x,4,73)}%`,top:`${bound(hover.y,6,63)}%`}}>{hover.p.mean?<><b>All suppliers · timestamp mean</b><span>{dateTimeIST(hover.p.date)} IST</span><strong>{meanLabel(hover.p.mean.value)} {series.unit}</strong><span>n={hover.p.mean.rows.length} samples · {new Set(hover.p.mean.rows.map(p=>p.supplier_id)).size} suppliers</span>{hover.p.mean.specs.map((spec,i)=><span key={i}>Spec {spec.version} · LSL {spec.lsl??'—'} · USL {spec.usl??'—'}</span>)}</>:hover.p.raw&&<><b>{hover.p.raw.supplier}</b><span>{dateTimeIST(hover.p.date)} · {hover.p.raw.sample_no}</span><strong>{hover.p.raw.value} {series.unit}</strong><span>Spec {hover.p.raw.version} · LSL {hover.p.raw.lsl??'—'} · USL {hover.p.raw.usl??'—'}</span><span>{hover.p.raw.is_final?'Final sample':hover.p.raw.result_status}</span></>}</div>}
  </div></div>}
  <footer className="erChartFoot">{combinedLine?'Drag to zoom. Mean of all raw observations sharing an exact analysis timestamp. Conflicting or missing specification limits are not averaged; individual limits are marked. Right-click for original sample details.':mode==='line'?'Drag to zoom. Right-click a series for supplier details or the chart for all visible samples. Dashed limits follow each sample’s locked specification.':'Click a box for samples; right-click for actions. Boxes use Tukey 1.5 × IQR whiskers. Different specification versions are never pooled.'}</footer>
  {menu&&<div ref={menuRef} role="region" aria-label="Chart context menu" className="erMenu" style={{left:menu.x,top:menu.y}}>
   <span>{menu.label??(analysisSupplier?visible[0]?.supplier:'All visible suppliers')}</span><button onClick={()=>openDetails(menu.scope??visible,menu.label??heading)}>Details</button>
   {(menu.scope||analysisSupplier)&&<button onClick={()=>openDetails(allVisible,heading)}>Details · all visible suppliers</button>}
   <button aria-expanded={analysis} onClick={()=>setAnalysis(v=>!v)}>Time Analysis <span>{analysis?'⌄':'›'}</span></button>
   {analysis&&<div className="erSubmenu"><button onClick={()=>changeMode('weekly')}>Weekly · all suppliers</button><button onClick={()=>changeMode('monthly')}>Monthly · all suppliers</button>{menu.scope&&allVisible.some(p=>p.supplier_id!==menu.scope![0].supplier_id)&&<><button onClick={()=>changeMode('weekly',menu.scope![0].supplier_id)}>Weekly · selected supplier</button><button onClick={()=>changeMode('monthly',menu.scope![0].supplier_id)}>Monthly · selected supplier</button></>}</div>}
   {mode!=='line'&&<button onClick={()=>changeMode('line')}>Return to Main Chart</button>}
   {zoom&&mode==='line'&&<button onClick={()=>{setZoom(null);closeMenu()}}>Reset zoom</button>}
  </div>}
  {details&&<Details rows={details.rows} heading={details.heading} close={()=>setDetails(null)}/>}
 </section>;
}

export default function ElementReports({userId,api,fetcher}:{userId:string;api:string;fetcher:typeof fetch}){
 const {locations,selected,change,busy,error:locationError,setAttempt:setLocationAttempt}=useReportLocations('report-elements',userId,api,fetcher);
 const stores=selected===null?null:selected.join(',');
 const [catalog,setCatalog]=useState<Material[]>([]),[catalogBusy,setCatalogBusy]=useState(true),[catalogError,setCatalogError]=useState(''),[retry,setRetry]=useState(0);
 const [materialId,setMaterialId]=useState(''),[suppliers,setSuppliers]=useState<string[]>([]),[elementId,setElementId]=useState(''),[samples,setSamples]=useState('all');
 const [from,setFrom]=useState(()=>dayIST(Date.now()-89*86400000)),[to,setTo]=useState(()=>dayIST(Date.now()));
 const [mode,setMode]=useState<Mode>('line'),[zoom,setZoom]=useState<Range|null>(null);
 const [series,setSeries]=useState<Series|null>(null),[loading,setLoading]=useState(false),[error,setError]=useState(''),[dragOver,setDragOver]=useState(false);
 const [search,setSearch]=useState('');
 const reset=()=>{setZoom(null);setMode('line');setSeries(null)};
 const scopeParams=()=>{const p=new URLSearchParams();if(stores!==null)p.set('store_ids',stores);return p};
 useEffect(()=>{let active=true;const controller=new AbortController();setCatalogBusy(true);setCatalogError('');
  getJSON(fetcher,api+'/reports/element-reports/catalog?'+scopeParams(),controller.signal)
  .then(body=>{if(!active)return;setCatalog(body.materials);setMaterialId(id=>body.materials.some((m:Material)=>m.id===id)?id:body.materials[0]?.id??'')})
  .catch(e=>{if(active)setCatalogError(e.message)}).finally(()=>{if(active)setCatalogBusy(false)});
  return()=>{active=false;controller.abort()}
 },[api,fetcher,stores,retry]);
 const material=catalog.find(m=>m.id===materialId);
 const validSuppliers=suppliers.includes('all')?['all']:suppliers.filter(id=>material?.suppliers.some(s=>s.id===id));
 const validKey=validSuppliers.join(',');
 const element=material?.elements.find(e=>e.id===elementId);
 useEffect(()=>{if(catalogBusy)return;setSuppliers(prev=>prev.includes('all')?['all']:prev.filter(id=>material?.suppliers.some(s=>s.id===id)));setElementId(prev=>material?.elements.some(e=>e.id===prev)?prev:'')},[catalog,materialId,catalogBusy]);
 useEffect(()=>{let active=true;const controller=new AbortController();setSeries(null);setError('');setLoading(false);
  if(catalogBusy||catalogError||busy||locationError||!material||!element)return;
  if(!from||!to||from>to){setError('Select a valid date range.');return;}
  const p=scopeParams();p.set('material_id',material.id);p.set('attribute_id',element.id);p.set('sample_filter',samples);p.set('date_from',from);p.set('date_to',to);if(validKey&&validKey!=='all')p.set('supplier_ids',validKey);
  setLoading(true);getJSON(fetcher,api+'/reports/element-reports/series?'+p,controller.signal).then(body=>{if(active)setSeries(body)}).catch(e=>{if(active)setError(e.message)}).finally(()=>{if(active)setLoading(false)});
  return()=>{active=false;controller.abort()};
 },[api,fetcher,stores,materialId,elementId,validKey,samples,from,to,catalogBusy,catalogError,busy,locationError,retry]);
 const chooseSupplier=(id:string,drop=false)=>{if(drop&&validSuppliers.includes(id))return;reset();setSuppliers(prev=>prev.includes(id)?prev.filter(s=>s!==id):id==='all'?['all']:[...prev.filter(s=>s!=='all'),id])};
 const chooseElement=(id:string)=>{if(elementId===id)return;reset();setElementId(id)};
 const drag=(e:React.DragEvent,kind:'supplier'|'element',id:string)=>{e.dataTransfer.setData(dragType,JSON.stringify({kind,id,materialId}));e.dataTransfer.effectAllowed='copy'};
 const drop=(e:React.DragEvent)=>{e.preventDefault();setDragOver(false);try{const data=JSON.parse(e.dataTransfer.getData(dragType));if(data.materialId!==materialId)return;if(data.kind==='supplier'&&(data.id==='all'||material?.suppliers.some(s=>s.id===data.id)))chooseSupplier(data.id,true);if(data.kind==='element'&&material?.elements.some(s=>s.id===data.id))chooseElement(data.id)}catch{/* Ignore external drops. */}};
 const matches=(m:Material)=>[m.name,m.code].some(v=>v.toLowerCase().includes(search.toLowerCase()));
 return <section className="erRoot" aria-label="Element reports">
  <div className="erTop"><LocationTreeFilter locations={locations} selected={selected} onChange={value=>{reset();change(value)}} disabled={busy||!!locationError}/><div className="erDates"><label>From (IST)<input type="date" value={from} max={to||undefined} onChange={e=>{reset();setFrom(e.target.value)}}/></label><label>To (IST)<input type="date" value={to} min={from||undefined} onChange={e=>{reset();setTo(e.target.value)}}/></label></div></div>
  {locationError&&<div className="erError" role="alert">{locationError} <button onClick={()=>setLocationAttempt(i=>i+1)}>Retry</button></div>}
  {catalogError&&<div className="erError" role="alert">{catalogError} <button onClick={()=>setRetry(i=>i+1)}>Retry</button></div>}
  <div className="erLayout">
   <aside className="erMaterials"><header><h3>Ferroalloys</h3><input aria-label="Find ferroalloy" placeholder="Search ferroalloys" value={search} onChange={e=>setSearch(e.target.value)}/></header><div>{catalog.filter(matches).map(m=><button type="button" key={m.id} aria-pressed={materialId===m.id} className={materialId===m.id?'erMaterialActive':''} onClick={()=>{if(materialId===m.id)return;reset();setMaterialId(m.id);setSuppliers([]);setElementId('')}}><strong>{m.name}</strong><small>{m.code}</small></button>)}{catalogBusy?<p>Loading ferroalloys…</p>:!catalog.filter(matches).length&&<p>No ferroalloys found.</p>}</div></aside>
   <div className="erWorkspace">
    <section className="erChoiceBars"><div className="erChoiceRow"><h3>Suppliers</h3><div className="erChips">{material&&[all,...material.suppliers].map(s=><button type="button" key={s.id} title={s.id==='all'?'Compare every supplier as a separate line':s.name} draggable onDragStart={e=>drag(e,'supplier',s.id)} aria-pressed={validSuppliers.includes(s.id)} className={validSuppliers.includes(s.id)?'erSelected':''} onClick={()=>chooseSupplier(s.id)}>{s.name}</button>)}</div></div>
    <div className="erChoiceRow"><h3>Elements</h3><div className="erChips">{material?.elements.map(e=><button type="button" key={e.id} title={e.name+(e.unit?' ('+e.unit+')':'')} draggable onDragStart={ev=>drag(ev,'element',e.id)} aria-pressed={elementId===e.id} className={elementId===e.id?'erSelected':''} onClick={()=>chooseElement(e.id)}>{e.code} <small>{e.name}</small></button>)}{material&&!material.elements.length&&<span className="erMuted">No configured chemistry elements.</span>}</div></div></section>
    <section className={'erAnalysis'+(dragOver?' erDragOver':'')} onDragOver={e=>{if(e.dataTransfer.types.includes(dragType)){e.preventDefault();e.dataTransfer.dropEffect='copy';setDragOver(true)}}} onDragLeave={e=>{if(!e.currentTarget.contains(e.relatedTarget as Node))setDragOver(false)}} onDrop={drop}>
     <header className="erAnalysisHeader"><div><h3>Analysis workspace</h3><p>Select one element. Add suppliers to compare individual series.</p></div><label>Samples<select value={samples} onChange={e=>{setSamples(e.target.value);reset()}}><option value="all">All Samples</option><option value="final">Final Samples</option></select></label></header>
     <div className="erSlots"><div><span>Suppliers</span><div className="erSlotChips">{validSuppliers.length?validSuppliers.map(id=><button key={id} className="erSelected" onClick={()=>{reset();setSuppliers(p=>p.filter(s=>s!==id))}} title="Remove supplier">{id==='all'?'All Suppliers · separate series':material?.suppliers.find(s=>s.id===id)?.name} ×</button>):<span>All suppliers combined · timestamp mean</span>}</div></div><div><span>Element</span><div className="erSlotChips">{element?<button className="erSelected" onClick={()=>chooseElement('')} title="Remove element">{element.code} · {element.name} ×</button>:<span>Drop an element</span>}</div></div></div>
     {error?<div className="erError" role="alert">{error} <button onClick={()=>setRetry(i=>i+1)}>Retry</button></div>:loading||catalogBusy||busy?<div className="erEmpty" role="status">Loading analysis…</div>:series?<Chart key={materialId+'|'+validKey+'|'+elementId+'|'+samples+'|'+from+'|'+to+'|'+stores} series={series} combined={!validKey} zoom={zoom} setZoom={setZoom} mode={mode} setMode={setMode}/>:<div className="erEmpty"><strong>Select an element</strong><span>Without a supplier selection, the chart shows the mean across samples sharing a timestamp. Select suppliers to compare individual series.</span></div>}
    </section>
   </div>
  </div>
 </section>;
}

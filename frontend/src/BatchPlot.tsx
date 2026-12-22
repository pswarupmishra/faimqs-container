import React,{useState} from 'react';
import './batch-plot.css';

const fmt=(v:number)=>v.toLocaleString(undefined,{maximumSignificantDigits:6});
const date=(v:string)=>new Date(v).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'2-digit'});

function baselineLabel(b:Record<string,any>){
  const selection:Record<string,string>={FINAL:'final-marked samples',FIRST:'initial samples on sequence zero',LAST:'the last sample per MID',ALL:'all samples'};
  const clock:Record<string,string>={mr:'original MR receipt date',sample:'sample date',event:'result entry date'};
  const window=b.window_type==='LAST_DAYS'?`the preceding ${b.window_n} days by ${clock[b.date_basis]}`:b.window_type==='ALL'?'all eligible history':`the last ${b.window_n} observations`;
  return {samples:selection[b.sample_selection],window};
}

export function BaselineNote({series,mode}:any){
  const {samples,window}=baselineLabel(series.baseline);
  const n=series.stats.count;
  return <div className="baselineNote"><b>{mode==='saved'?'Predictive Insights baseline':'Baseline'}</b> · {samples} · {window} · Approved results only · {n.toLocaleString()} {n===1?'observation':'observations'} used</div>;
}

export function ConstructionNote({series:s,policy}:any){
  const b=s.baseline;
  const {samples,window}=baselineLabel(b);
  return <details className="plotNote"><summary>How this chart is built · {samples} · {window}</summary>
    <p><b>History.</b> We compare the same supplier, material, plant, SMS and store before receipt {s.receipt} ({date(s.cutoff)}). Search text and the receipt list limit do not restrict history. The selected MID is excluded. We count only results entered before the receipt, using their current approval and final flags.</p>
    <p><b>Selection.</b> We use approved numerical results from approved samples, selecting {samples}. {policy==='MEAN'?'Each reference contributes its mean. Details use the latest source specification.':policy==='LATEST'?'Each reference contributes its latest result.':'Every eligible result contributes one point.'} The window covers {window}. Points are equally spaced in result entry order. The latest sample on the selected receipt appears separately in green at the end of the history once approved and never changes the baseline.</p>
    <p><b>SPC / SQC.</b> The mean is the arithmetic average. Population sigma is the square root of the average squared distance from the mean. Control limits are the mean ± 3σ. Limits, Cpk and Western Electric checks require at least {b.minimum_samples} observations and nonzero variation. Cpk uses the smaller available distance from the mean to a specification limit divided by 3σ.</p>
    <p><b>Trend.</b> LSL, Aim and USL are the lower limit, target and upper limit from the selected receipt’s specification ({s.version}). Historical specifications may differ. Select a point to see its own specification and result. Hiding a guide or changing the visible range leaves calculations unchanged.</p>
  </details>;
}

export function BatchPlot({series:s,spc,inspect}:any){
  const [hover,setHover]=useState<number|null>(null);
  const [hidden,hide]=useState<string[]>([]);
  const [back,setBack]=useState(0);
  const end=s.points.length-back,start=Math.max(0,end-30);
  const points=s.points.slice(start,end);
  if(!back&&s.selected)points.push(s.selected);
  const guides=(spc?[
    ['UCL',s.stats.ucl,'#d45160'],['Mean',s.stats.mean,'#5981c7'],['LCL',s.stats.lcl,'#d45160']
  ]:[['USL',s.spec.usl,'#d45160'],['Aim',s.spec.aim,'#19986e'],['LSL',s.spec.lsl,'#d45160']]).filter(g=>g[1]!=null);
  const active=guides.filter(g=>!hidden.includes(g[0]));
  const values=[...points.map((p:any)=>p.value),...active.map(g=>g[1])];
  const lo=Math.min(...values),hi=Math.max(...values),span=hi-lo||Math.abs(lo)*.1||1;
  const x=(i:number)=>points.length===1?466:84+i*772/(points.length-1);
  const y=(v:number)=>200-(v-lo+span*.1)*180/(1.2*span);
  const index=hover??points.length-1,point=points[index];
  const describe=(p:any)=>[p.reference_id,date(p.date),fmt(p.value)+' '+s.uom,p.selected?'Selected batch':'History'].join(' · ');
  if(!points.length)return <p className="analysisNoData">No eligible observations for this attribute.</p>;
  return <div className="batchPlot">
    <div className="plotControls">{guides.map(([label,value,color])=><button type="button" key={label} aria-pressed={!hidden.includes(label)} onClick={()=>hide(hidden.includes(label)?hidden.filter(l=>l!==label):[...hidden,label])}><i style={{background:color}}/>{label} {fmt(value)}</button>)}
      {s.points.length>30&&<label>History {start+1}–{end} <input type="range" min={30} max={s.points.length} value={end} onChange={e=>{setHover(null);setBack(s.points.length-Number(e.target.value))}}/></label>}
    </div>
    <svg viewBox="0 0 880 238" role="group" aria-label={s.name+' history'}>
      {[0,.25,.5,.75,1].map(t=>{const v=lo+span*(t*1.2-.1);return <g key={t}><line x1="78" x2="862" y1={y(v)} y2={y(v)} stroke="currentColor" opacity=".1"/><text x="68" y={y(v)+4} textAnchor="end">{Number(v.toPrecision(4))}</text></g>})}
      {active.map(([label,value,color])=><line key={label} x1="78" x2="862" y1={y(value)} y2={y(value)} stroke={color} strokeDasharray="5 5"/>)}
      <polyline fill="none" stroke="#4683da" strokeWidth="2" strokeLinejoin="round" points={points.map((p:any,i:number)=>p.selected?'':x(i)+','+y(p.value)).join(' ')}/>
      {points.map((p:any,i:number)=><g key={i} role="button" tabIndex={0} aria-label={describe(p)} onMouseEnter={()=>setHover(i)} onFocus={()=>setHover(i)} onClick={()=>inspect(p,i)} onKeyDown={e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();inspect(p,i)}}}>
        <rect x={x(i)-12} y="10" width="24" height="198" fill="transparent"/>
        {(hover===i||p.selected)&&<circle cx={x(i)} cy={y(p.value)} r="10" fill={p.selected?'#13b58a':'#4683da'} opacity=".22"/>}
        <circle cx={x(i)} cy={y(p.value)} r={hover===i||p.selected?5:3.6} fill={p.selected?'#00956d':'#3675ca'} stroke="white" strokeWidth="1.4"/>
      </g>)}
      <text x="78" y="227">{date(points[0].date)}</text>
      {points.length>1&&<text x="862" y="227" textAnchor="end">{points.at(-1).selected?'Selected batch':date(points.at(-1).date)}</text>}
    </svg>
    {point&&<button className="plotReadout" type="button" onClick={()=>inspect(point,index)}>{describe(point)} · View details →</button>}
  </div>
}

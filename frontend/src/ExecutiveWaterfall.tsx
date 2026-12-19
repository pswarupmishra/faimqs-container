import React,{useState} from 'react';
import WaterfallDetails,{DrillScope} from './WaterfallDetails';
type Lifecycle={total:number;no_initial:number;finalized:number;ready_to_mark:number;incomplete:Record<string,number>};
const fmt=(n:number)=>n.toLocaleString('en-IN');
export default function ExecutiveWaterfall({data,excluded=0,drilldown}:{data?:Lifecycle;excluded?:number;drilldown:DrillScope}) {
  const [selected,setSelected]=useState<{bucket:string;label:string;value:number}|null>(null);
  if(!data)return null;
  const stages:[string,string][]=[['DRAFT','Resample draft'],['PENDING_SAMPLING','Awaiting sampling'],['SAMPLING_IN_PROGRESS','Sampling in progress'],['SAMPLE_SENT_TO_LAB','Sent to lab'],['LAB_IN_PROGRESS','Lab in progress'],['RESULTS_AVAILABLE','Results available'],['UNDER_REVIEW','Quality review'],['ON_HOLD','On hold']];
  const steps:{key:string;label:string;value:number;total?:boolean;final?:boolean}[]=[{key:'total',label:'Original MRs',value:data.total,total:true},{key:'no_initial',label:'No initial sample',value:data.no_initial},{key:'initial_created',label:'Initial sample created',value:data.total-data.no_initial,total:true},{key:'ready_to_mark',label:'Awaiting final flag',value:data.ready_to_mark},...stages.map(([key,label])=>({key,label,value:data.incomplete[key]||0})),...Object.entries(data.incomplete).filter(([key])=>!stages.some(([k])=>k===key)).map(([label,value])=>({key:label,label:label.toLowerCase().replace(/_/g,' '),value})),{key:'finalized',label:'Final marked',value:data.finalized,total:true,final:true}];
  const width=Math.max(960,steps.length*84),height=242,top=28,base=166,bar=38,gap=(width-36)/steps.length;
  const y=(v:number)=>base-v/Math.max(data.total,1)*(base-top);
  let remaining=data.total;
  const bars=steps.map(step=>{const high=step.total?step.value:remaining;const low=step.total?0:remaining-step.value;if(!step.total)remaining=low;return {...step,high,low,after:step.total?step.value:low}});
  const incomplete=Object.values(data.incomplete).reduce((sum,n)=>sum+n,0);
  return <section className="executiveWaterfall" aria-label="MR lifecycle reconciliation">
    <header><div><h4>MR lifecycle reconciliation</h4><p>One MR counted once · latest sampling sequence determines its current stage</p></div><span>Waterfall</span></header>
    <div className="executiveWaterfallScroll" tabIndex={0} role="region" aria-label="Scrollable lifecycle waterfall">
      <svg viewBox={`0 0 ${width} ${height}`} style={{minWidth:760}} role="group" aria-label={`${fmt(data.total)} original MRs minus ${fmt(data.no_initial)} without an initial sample, minus ${fmt(data.ready_to_mark)} awaiting final marking, minus ${fmt(incomplete)} unfinished workflows equals ${fmt(data.finalized)} final-marked MRs.`}>
        <line x1="10" x2={width-10} y1={base} y2={base} stroke="#e8ecf2"/>
        {bars.map((b,i)=>{const x=18+i*gap;const color=b.final?'#7ba992':b.total?'#7f9fcb':i===3?'#c6a66a':'#b5bfcd';const words=b.label.split(' ');let lines:string[]=[];for(const word of words){if(!lines.length||lines[lines.length-1].length+word.length>14)lines.push(word);else lines[lines.length-1]+=' '+word}return <g key={i} role="button" tabIndex={0} className="executiveWaterfallBar" aria-label={`${b.label}: ${fmt(b.value)} MRs. Show batch details`} onClick={()=>setSelected({bucket:b.key,label:b.label,value:b.value})} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();setSelected({bucket:b.key,label:b.label,value:b.value})}}}><rect x={x-8} y="4" width={gap-6} height={height-12} fill="transparent"/><title>{b.label}: {fmt(b.value)}{b.total?'':` deducted; ${fmt(b.after)} remaining`}</title>{i>0&&<line x1={18+(i-1)*gap+bar} x2={x} y1={y(bars[i-1].after)} y2={y(bars[i-1].after)} stroke="#cfd7e2" strokeDasharray="3 3"/>}<rect x={x} y={y(b.high)} width={bar} height={Math.max(2,y(b.low)-y(b.high))} rx="3" fill={color}/><text x={x+bar/2} y={y(b.high)-8} textAnchor="middle" fill="#526177" fontSize="11" fontWeight="550">{b.total?'':'−'}{fmt(b.value)}</text><text x={x+bar/2} y={base+18} textAnchor="middle" fill="#8994a4" fontSize="9">{lines.map((line,j)=><tspan key={j} x={x+bar/2} dy={j?12:0}>{line}</tspan>)}</text></g>})}
      </svg>
    </div>
    <p className="executiveWaterfallMath"><b>{fmt(data.total)} MRs</b><span>− {fmt(data.no_initial)} no initial sample</span><span>− {fmt(data.ready_to_mark)} awaiting final flag</span><span>− {fmt(incomplete)} workflow incomplete</span><b>= {fmt(data.finalized)} final marked</b></p>
    {selected&&<WaterfallDetails scope={drilldown} bucket={selected.bucket} label={selected.label} expected={selected.value} close={()=>setSelected(null)}/>}
    <small>Click a bar for MR and batch details. “Initial sample created” is an intermediate subtotal. This chart counts MRs, including their resampling history; the final-disposition chart counts sample records.{excluded>0&&` ${fmt(excluded)} location-inconsistent MRs excluded.`}</small>
  </section>;
}

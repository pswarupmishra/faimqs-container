import React,{useId,useState,useEffect,useLayoutEffect,useRef} from 'react';
import {createPortal} from 'react-dom';

const categories=[
 {key:'accepted',label:'Accepted',short:'A',color:'#7ba68f',rule:'Receipt workflow status: ACCEPTED.'},
 {key:'deviation',label:'With deviation',short:'D',color:'#c4a45b',rule:'Receipt workflow status: ACCEPTED_WITH_DEVIATION.'},
 {key:'conditional',label:'Conditional',short:'C',color:'#a197bd',rule:'Receipt workflow status: CONDITIONALLY_ACCEPTED.'},
 {key:'rejected',label:'Rejected',short:'R',color:'#cb8492',rule:'Receipt workflow status: REJECTED.'},
 {key:'pending',label:'In progress',short:'IP',color:'#b6c0ce',rule:'Receipt workflow status is outside the four resolved outcomes.'},
];

export type SummaryChartType='pareto'|'bar'|'stacked'|'donut';
export const chartNames:Record<SummaryChartType,string>={pareto:'Pareto',bar:'Bar',stacked:'Stacked bar',donut:'Donut'};
export const chartExplanation=(type:SummaryChartType)=>type==='pareto'?'Bars are ranked by descending count. Bar height represents count; the blue line shows cumulative percentage.':type==='bar'?'Bars show category counts in the fixed order Accepted, With deviation, Conditional, Rejected and In progress.':type==='stacked'?'Stacked segments show each category’s share of the total; segment width equals count divided by the report-basis total.':'Donut segments show each category’s share of the total; the centre displays the report-basis total.';
export default function SummaryPareto({row,basis,chartType='pareto'}:{row:any;basis:'mr'|'sampling';chartType?:SummaryChartType}){
 const id=useId(),tooltip=useRef<HTMLDivElement>(null),anchor=useRef<SVGGElement>(null),[hover,setHover]=useState<{key:string;left:number;top:number;bottom:number}|null>(null),[position,setPosition]=useState({left:0,top:0});
 useEffect(()=>{const other=(event:Event)=>{if((event as CustomEvent<string>).detail!==id)setHover(null);},dismiss=()=>{const element=anchor.current;if(!element||document.activeElement!==element){setHover(null);return;}const r=element.getBoundingClientRect();if(r.bottom<0||r.top>window.innerHeight){setHover(null);return;}setHover(old=>old?{...old,left:r.left,top:r.top,bottom:r.bottom}:null);};window.addEventListener('summary-chart-tooltip',other);window.addEventListener('scroll',dismiss,true);window.addEventListener('resize',dismiss);return()=>{window.removeEventListener('summary-chart-tooltip',other);window.removeEventListener('scroll',dismiss,true);window.removeEventListener('resize',dismiss);};},[id]);
 useLayoutEffect(()=>{if(!hover||!tooltip.current)return;const r=tooltip.current.getBoundingClientRect(),gap=10;const below=hover.bottom+gap;const top=below+r.height<=window.innerHeight-8?below:hover.top-r.height-gap;setPosition({left:Math.max(8,Math.min(hover.left-70,window.innerWidth-r.width-8)),top:Math.max(8,Math.min(top,window.innerHeight-r.height-8))});},[hover,chartType]);
 const sampling=basis==='sampling',unit=sampling?'samples':'MRs',total=(sampling?row.samples:row.total)||0;
 let cumulative=0;
 const items=categories.map(c=>({...c,value:(sampling&&c.key==='pending'?row.sample_pending:row[c.key])||0}))
  .sort((a,b)=>chartType==='pareto'?b.value-a.value:0).map(c=>{cumulative+=c.value;return {...c,share:total?c.value/total*100:0,cumulativeCount:cumulative,cumulative:total?cumulative/total*100:0};});
 const max=Math.max(1,...items.map(c=>c.value)),base=49,top=9,step=27,start=12,bar=17;
 const basisColumn=sampling?'Total samples':'Original MRs';
 const selected=items.find(c=>c.key===hover?.key);
 const show=(key:string,element:SVGGElement)=>{anchor.current=element;const r=element.getBoundingClientRect();window.dispatchEvent(new CustomEvent('summary-chart-tooltip',{detail:id}));setHover({key,left:r.left,top:r.top,bottom:r.bottom});};
 return <div className="summaryPareto" onClick={e=>e.stopPropagation()} onKeyDown={e=>{e.stopPropagation();if(e.key===' ')e.preventDefault();if(e.key==='Escape')setHover(null);}}>
  <svg viewBox="0 0 154 70" role="group" aria-label={`Quality ${chartNames[chartType]}, ${unit}. ${chartExplanation(chartType)} ${items.map(c=>`${c.label}: ${c.value}`).join(', ')} Percentage basis: ${basisColumn} = ${total.toLocaleString()} ${unit}.`}>
   {(chartType==='pareto'||chartType==='bar')&&<line x1="8" x2="149" y1={base} y2={base} stroke="#e4e9f0"/>}
   {chartType==='pareto'&&<text x="149" y="7" textAnchor="end" fontSize="calc(6px * var(--user-font-scale,1))" fill="var(--faiqm-readable-label, #7e91aa)">100%</text>}
   {chartType==='donut'&&<><circle cx="77" cy="32" r="23" fill="none" stroke="#edf0f5" strokeWidth="10"/><text x="77" y="33" textAnchor="middle" fontSize="calc(9px * var(--user-font-scale,1))" fontWeight="600" fill="#4d6079">{total.toLocaleString()}</text><text x="77" y="43" textAnchor="middle" fontSize="calc(6px * var(--user-font-scale,1))" fill="var(--faiqm-readable-label, #8290a4)">{unit}</text></>}
   {items.map((item,index)=>{const x=start+index*step,height=item.value/max*(base-top),before=(item.cumulativeCount-item.value)/(total||1),fraction=item.value/(total||1),circumference=2*Math.PI*23;
    const description=`${item.label}: ${item.value.toLocaleString()} ${unit}; share ${total?item.share.toFixed(1)+'%':'not applicable'}. Percentage basis: ${basisColumn} = ${total.toLocaleString()} ${unit}.${chartType==='pareto'?` Cumulative ${item.cumulative.toFixed(1)}%, using the same denominator.`:''}`;
    return <g key={item.key} tabIndex={0} role="img" aria-label={description} aria-describedby={hover?.key===item.key?id:undefined} onPointerEnter={e=>show(item.key,e.currentTarget)} onPointerLeave={()=>setHover(null)} onFocus={e=>show(item.key,e.currentTarget)} onBlur={()=>setHover(null)}>
     {(chartType==='pareto'||chartType==='bar')&&<><rect className="summaryParetoHit" x={x-4} y="6" width={step} height="59" fill="transparent" rx="4"/><rect x={x} y={base-height} width={bar} height={item.value?Math.max(1,height):0} rx="2" fill={item.color} pointerEvents="none"/><text x={x+bar/2} y="62" textAnchor="middle" fontSize="calc(7px * var(--user-font-scale,1))" fill="var(--faiqm-readable-label, #718197)" pointerEvents="none">{item.short}</text></>}
     {chartType==='stacked'&&<rect x={8+before*138} y="25" width={fraction*138} height="18" fill={item.color} stroke="#fff" strokeWidth=".5"/>}
     {chartType==='donut'&&item.value>0&&<circle cx="77" cy="32" r="23" fill="none" stroke={item.color} strokeWidth="10" strokeDasharray={`${fraction*circumference} ${circumference}`} strokeDashoffset={-before*circumference} transform="rotate(-90 77 32)"/>}
    </g>;
   })}
   {chartType==='pareto'&&<><polyline points={items.map((c,i)=>`${start+i*step+bar/2},${base-c.cumulative/100*(base-top)}`).join(' ')} fill="none" stroke="#4b89d0" strokeWidth="1.25" strokeLinejoin="round" pointerEvents="none"/>{items.map((c,i)=><circle key={c.key} cx={start+i*step+bar/2} cy={base-c.cumulative/100*(base-top)} r="1.7" fill="#fff" stroke="#4b89d0" strokeWidth="1" pointerEvents="none"/>)}</>}
  </svg>
  {hover&&selected&&createPortal(<div ref={tooltip} id={id} role="tooltip" className="summaryParetoTooltip" style={position}><strong>{selected.label}</strong><dl><div><dt>Count</dt><dd>{selected.value.toLocaleString()} {unit}</dd></div><div><dt>Share</dt><dd>{total?`${selected.share.toFixed(1)}%`:'—'}</dd></div>{chartType==='pareto'&&<div><dt>Cumulative share</dt><dd>{total?`${selected.cumulative.toFixed(1)}%`:'—'}</dd></div>}</dl><p className="summaryPercentBasis"><b>Percentage basis: {basisColumn}</b><br/>{total.toLocaleString()} {unit} in this row.<br/>Share = {selected.value.toLocaleString()} ÷ {total.toLocaleString()} × 100 {total?`= ${selected.share.toFixed(1)}%`:'(no population)'}.{chartType==='pareto'&&<><br/>Cumulative = {selected.cumulativeCount.toLocaleString()} ÷ {total.toLocaleString()} × 100 {total?`= ${selected.cumulative.toFixed(1)}%`:'(no population)'}.</>}</p><p>{sampling?selected.rule+' Each sample uses its own receipt state.':'Each MID uses the matching decision on its latest sampled receipt. Missing or unmatched decisions count as in progress.'}</p>{chartType==='pareto'&&<small>Cumulative includes this bar and all bars to its left.</small>}</div>,document.body)}
 </div>;
}

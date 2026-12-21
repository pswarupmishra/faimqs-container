import React,{useEffect,useRef,useState} from 'react';
import PopupBrand from './PopupBrand';
import './marking-breakdown.css';

type Row={name:string;color:string;single:number;multi:number};
type Props={label:string;definition:string;scope:string;period:string;basis:string;simple?:boolean;received:number;rows:Row[];close:()=>void};
const fmt=(n:number)=>n.toLocaleString('en-IN');
const pct=(n:number,total:number)=>total?(100*n/total).toFixed(1)+'%':'—';
const charts=[
  ['Bars','M3 5h16M3 10h9M3 15h13'],
  ['Donut','M18 10a8 8 0 1 1-8-8m4 1 3 3'],
  ['Stacked','M2 10h4m5 0h2m5 0h1']
];

export default function MarkingBreakdown({label,definition,scope,period,basis,simple,received,rows,close}:Props){
  const ref=useRef<HTMLDialogElement>(null);
  const [chart,setChart]=useState('Bars');
  const [byPass,setByPass]=useState(!simple);
  useEffect(()=>{
    const el=ref.current!;
    el.showModal();
    return ()=>el.close();
  },[]);
  const single=rows.reduce((n,r)=>n+r.single,0);
  const multi=rows.reduce((n,r)=>n+r.multi,0);
  const total=single+multi;
  const parts=byPass?[
    {name:'Single pass',color:'#367ed1',value:single},
    {name:'Multi pass',color:'#8461cb',value:multi}
  ]:rows.map(r=>({...r,value:r.single+r.multi}));
  const tip=(n:number)=>fmt(n)+' of '+fmt(total)+' '+label+' MIDs · '+pct(n,total);
  let offset=0;
  return <dialog ref={ref} className="executiveKpiDialog markingBreakdown" aria-labelledby="markingTitle"
    onCancel={close} onClick={e=>{if(e.target===ref.current)close()}}>
    <div className="mbTop"><PopupBrand/><button type="button" aria-label="Close breakdown" onClick={close}>×</button></div>
    <h2 id="markingTitle">{label} breakdown</h2>
    <div className="mbSub">{period} · {scope}</div>
    <div className="mbTotal"><strong>{fmt(total)}</strong> MIDs <span>{pct(total,received)} of {fmt(received)} {basis}</span></div>
    <div className="mbSub">{definition} Each MID counts once.</div>
    <div className="mbTools">
      {!simple && <div role="group" aria-label="Group by">
        <button aria-pressed={byPass} onClick={()=>setByPass(true)}>Pass</button>
        <button aria-pressed={!byPass} onClick={()=>setByPass(false)}>Disposition</button>
      </div>}
      <div role="group" aria-label="Chart type">
        {charts.map(([name,path])=><button key={name} aria-pressed={chart===name} onClick={()=>setChart(name)}>
          <svg width="16" height="16" viewBox="0 0 21 20" aria-hidden="true"><path d={path} stroke="currentColor" strokeWidth={name==='Stacked'?4:2.5} strokeLinecap="round" fill="none"/></svg>{name}
        </button>)}
      </div>
    </div>
    <div className="mbPlot" data-chart={chart} aria-live="polite">
      {!total ? <div>No matching MIDs for this selection.</div> : <>
        {chart==='Donut' && <div className="mbRing">
          <svg viewBox="0 0 100 100" aria-hidden="true">{parts.map(p=>{
            const start=offset;
            offset+=p.value;
            return p.value>0 && <circle key={p.name} cx="50" cy="50" r="41" fill="none"
              transform="rotate(-90 50 50)" stroke={p.color} strokeWidth="14" pathLength={total}
              strokeDasharray={p.value+' '+total} strokeDashoffset={-start}>
              <title>{p.name+' · '+tip(p.value)}</title></circle>;
          })}</svg><b>{fmt(total)}</b>
        </div>}
        {chart==='Stacked' && <div className="mbStack">{parts.map(p=>
          <div key={p.name} title={p.name+' · '+tip(p.value)} style={{flex:p.value,background:p.color}}/>)}</div>}
        <div className="mbLegend">{parts.map(p=><div key={p.name} title={tip(p.value)}>
          <i style={{background:p.color}}/><span>{p.name}</span><b>{fmt(p.value)}</b><span>{pct(p.value,total)}</span>
          {chart==='Bars' && <div className="mbTrack"><div style={{width:100*p.value/total+'%',background:p.color}}/></div>}
        </div>)}</div>
      </>}
    </div>
    <div className="mbTable"><table aria-label={label+' breakdown'}>
      <thead><tr><th>{simple?'Category':'Quality disposition'}</th>{!simple && <><th>Single pass</th><th>Multi pass</th></>}<th>Total</th></tr></thead>
      <tbody>{rows.map(r=><tr key={r.name}><th scope="row">{r.name}</th>{!simple && <><td>{fmt(r.single)}</td><td>{fmt(r.multi)}</td></>}<td>{fmt(r.single+r.multi)}</td></tr>)}</tbody>
      <tfoot><tr><th scope="row">Total</th>{!simple && <><td>{fmt(single)}</td><td>{fmt(multi)}</td></>}<td>{fmt(total)}</td></tr></tfoot>
    </table></div>
  </dialog>
}

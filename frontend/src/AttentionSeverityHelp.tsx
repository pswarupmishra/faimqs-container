import PopupBrand from "./PopupBrand";
import React, {useEffect, useRef, useState} from 'react';
import './sqi-documents.css';
type Obj=Record<string,any>;
const fmt=(v:any)=>v==null?'—':Number(v).toLocaleString('en-IN',{maximumFractionDigits:6});
function EvidenceChart({event:e}:{event:Obj}) {
  const zs:number[]=e.evidence?.z_scores || [];
  if(zs.length){
    const max=Math.max(4,...zs.map(Math.abs)), y=(v:number)=>155-v/max*110, x=(i:number)=>80+i*600/Math.max(1,zs.length-1);
    return <svg viewBox="0 0 800 320" role="img" aria-label="Triggering observation window in standard deviations from the baseline mean" style={{width:'100%',background:'#f5f8ff',borderRadius:8}}>
      {[-3,-2,-1,0,1,2,3].map(z=><g key={z}><line x1="65" x2="710" y1={y(z)} y2={y(z)} stroke={Math.abs(z)===3?'#b42318':'#b8c9e0'} strokeDasharray={z?'5 4':undefined}/><text x="720" y={y(z)+4} fontSize="calc(12px * var(--user-font-scale,1))">{z>0?'+':''}{z}σ</text></g>)}
      <polyline points={zs.map((z,i)=>`${x(i)},${y(z)}`).join(' ')} fill="none" stroke="#2454ac" strokeWidth="3"/>
      {zs.map((z,i)=><g key={i}><circle cx={x(i)} cy={y(z)} r="6" fill="#b42318"/><text x={x(i)} y={y(z)-12} fontSize="calc(12px * var(--user-font-scale,1))" textAnchor="middle">{fmt(z)}σ</text><text x={x(i)} y="290" fontSize="calc(12px * var(--user-font-scale,1))" textAnchor="middle">{i===zs.length-1?'Triggered result':`Point ${i+1}`}</text></g>)}
    </svg>;
  }
  const value=Number(e.observed_value),lo=e.lsl,hi=e.usl;
  const vals=[value,lo,hi].filter(v=>v!=null&&Number.isFinite(Number(v))).map(Number);
  if(e.data_type!=='NUMERIC'||!Number.isFinite(value))return <div className="sqiWikiNote"><b>Observed:</b> {e.observed_value} → <b>Required:</b> {e.target_value || 'See rule evidence'}</div>;
  let low=Math.min(...vals),high=Math.max(...vals);const pad=(high-low||Math.abs(high)||1)*.2;low-=pad;high+=pad;const x=(v:number)=>80+(v-low)/(high-low)*620;
  return <svg viewBox="0 0 800 180" role="img" aria-label="Observed result compared with specification limits" style={{width:'100%',background:'#f5f8ff',borderRadius:8}}>
    <line x1="80" x2="700" y1="90" y2="90" stroke="#9eb2ce" strokeWidth="5"/>
    {lo!=null&&hi!=null&&<line x1={x(lo)} x2={x(hi)} y1="90" y2="90" stroke="#8cc8a6" strokeWidth="14"/>}
    {[[lo,'LSL'],[hi,'USL']].map(([v,label])=>v==null?null:<g key={label}><line x1={x(Number(v))} x2={x(Number(v))} y1="60" y2="120" stroke="#b42318" strokeDasharray="4 3"/><text x={x(Number(v))} y="145" textAnchor="middle" fontSize="calc(14px * var(--user-font-scale,1))">{label} {fmt(v)}</text></g>)}
    <circle cx={x(value)} cy="90" r="8" fill="#b42318"/><text x={x(value)} y="40" fontSize="calc(15px * var(--user-font-scale,1))" textAnchor="middle">Actual {fmt(value)}</text>
  </svg>;
}
function Calculation({event:e}:{event:Obj}){
  const v=Number(e.observed_value),mu=e.baseline_mean,s=e.baseline_sigma,z=e.evidence?.z_scores||[];
  return <><h3>Calculation and severity decision</h3>
    {e.rule_code==='SPEC_FAIL'?<><p>Compare the observed value with the specification limits saved on this event. A result below LSL or above USL triggers <strong>SPEC_FAIL → CRITICAL</strong>.</p><ul>{e.lsl!=null&&<li>Lower check: {fmt(v)} &lt; {fmt(e.lsl)} = <strong>{v<e.lsl?'true — below LSL':'false'}</strong></li>}{e.usl!=null&&<li>Upper check: {fmt(v)} &gt; {fmt(e.usl)} = <strong>{v>e.usl?'true — above USL':'false'}</strong></li>}</ul><p>Distance outside the breached limit: <strong>{fmt(e.lsl!=null&&v<e.lsl?e.lsl-v:e.usl!=null&&v>e.usl?v-e.usl:0)}</strong> in the result's measurement units. This rule does not require a statistical baseline.</p></>:
    e.rule_code.startsWith('WE')?<><p>The Attention Engine uses preceding selected results, excluding the triggering observation, to calculate its rolling mean and population standard deviation. This is separate from SQI's approved I–MR baseline.</p><p>Baseline n = <b>{e.baseline_n}</b>; μ = <b>{fmt(mu)}</b>; σ = <b>{fmt(s)}</b>.</p><p>z = (actual − μ) ÷ σ = ({fmt(v)} − {fmt(mu)}) ÷ {fmt(s)} = <strong>{s?fmt((v-mu)/s):'unavailable'}</strong>.</p>
    {e.rule_code==='WE1'&&<p>|z| = {fmt(Math.abs(z[z.length-1]??(v-mu)/s))} &gt; 3. One point is more than three standard deviations from the baseline mean: <strong>WE1 → CRITICAL</strong>.</p>}
    {e.rule_code==='WE2'&&<p>Window z-scores: {z.map(fmt).join(', ')}. Above +2σ: {z.filter((n:number)=>n>2).length}; below −2σ: {z.filter((n:number)=>n< -2).length}. At least two of three on the same side beyond 2σ triggers <strong>WE2 → HIGH</strong>.</p>}
    {e.rule_code==='WE3'&&<p>Window z-scores: {z.map(fmt).join(', ')}. Above +1σ: {z.filter((n:number)=>n>1).length}; below −1σ: {z.filter((n:number)=>n< -1).length}. At least four of five on the same side beyond 1σ triggers <strong>WE3 → MEDIUM</strong>.</p>}
    {e.rule_code==='WE4'&&<p>Window z-scores: {z.map(fmt).join(', ')}. Above mean: {z.filter((n:number)=>n>0).length}; below mean: {z.filter((n:number)=>n<0).length}. Eight consecutive points on one side triggers <strong>WE4 → MEDIUM</strong>.</p>}
    <p>The chart shows only the stored triggering window, not the full baseline history. μ = Σx/n; population σ = √(Σ(x−μ)²/n). Values displayed here are rounded; the event was evaluated at stored precision.</p></>:
    e.rule_code==='NEAR_SPEC'?<><p>Saved near-limit margin = <b>{fmt(e.evidence?.margin)}</b>. The result is within specification and falls inside the configured near-limit band: <strong>NEAR_SPEC → WATCH</strong>.</p><p>Distance from LSL: {e.lsl==null?'not applicable':fmt(v-e.lsl)}; distance from USL: {e.usl==null?'not applicable':fmt(e.usl-v)}. At least one distance is no greater than the saved margin.</p></>:
    <><p>{e.message}. The recorded rule assigned <strong>{e.severity}</strong>.</p>{e.rule_code==='DISCRETE_SPEC_FAIL'&&<p>Observed state “{e.observed_value}” differs from required state “{e.target_value}”: <strong>CRITICAL</strong>.</p>}{e.evidence?.rate!=null&&<p>Adverse rate = adverse references ÷ total references = {fmt(e.evidence.rate*e.evidence.n)} ÷ {e.evidence.n} = {fmt(e.evidence.rate*100)}%. Exact historical threshold values are not saved in this event; its stored severity and configuration version are shown instead.</p>}{e.evidence?.references&&<p>Consecutive adverse references: {e.evidence.references.join(' → ')} ({e.evidence.references.length} references).</p>}</>}
    <p><b>Recorded configuration version:</b> {e.config_version}. This explanation reads the saved event; it does not recalculate or change its severity.</p>
  </>;
}
export default function AttentionSeverityHelp({row,close}:{row:Obj;close:()=>void}){
 const choices=(row.events||[]).filter((e:Obj)=>e.severity===row.severity);const [id,setId]=useState(choices[0]?.id);const e=choices.find((x:Obj)=>x.id===id)||choices[0];const ref=useRef<HTMLDialogElement>(null);
 useEffect(()=>{const previous=document.activeElement as HTMLElement|null;const d=ref.current;d?.showModal();const old=document.body.style.overflow;document.body.style.overflow='hidden';return()=>{d?.close();document.body.style.overflow=old;previous?.focus();}},[]);
 return <dialog ref={ref} className="sqiBaselineHelp" aria-labelledby="attention-severity-title" onCancel={close} onClick={ev=>{if(ev.target===ref.current)close();}}><div className="sqiBaselineHelpHeader"><div><PopupBrand/><span className="eyebrow">ATTENTION ENGINE · SEVERITY EVIDENCE</span><h2 id="attention-severity-title">Why {row.code} is {row.severity}</h2></div><button autoFocus type="button" onClick={close}>Close ×</button></div><div className="sqiBaselineHelpBody"><p><b>{row.name}</b> takes the highest severity across its OPEN and ACKNOWLEDGED events: CRITICAL &gt; HIGH &gt; MEDIUM &gt; WATCH. This is a worst-event classification, not an average or event count. The latest event can have a different severity.</p><p>{choices.length.toLocaleString()} contributing {row.severity} events; {row.open_events.toLocaleString()} open events across all severities.</p>{e?<><label>Inspect contributing event<select style={{display:'block',width:'100%',padding:10,margin:'8px 0 20px'}} value={id} onChange={ev=>setId(ev.target.value)}>{choices.map((v:Obj)=><option key={v.id} value={v.id}>{v.rule_code} · {v.attribute_code} · {v.supplier_code} · {v.material_code} · {v.reference_id} · {v.event_time}</option>)}</select></label><h3>{e.rule_code} · {e.severity}</h3><p>{e.message}</p><p><b>Supplier:</b> {e.supplier_code} · {e.supplier_name}<br/><b>Material / attribute:</b> {e.material_code} · {e.attribute_code} · {e.attribute_name}<br/><b>Reference:</b> {e.reference_id} · <b>Status:</b> {e.status}<br/><b>Event date:</b> {new Date(e.event_time).toLocaleString()}</p><EvidenceChart event={e}/><Calculation event={e}/></>:<p>No contributing event evidence is available. Refresh the Attention Engine summary.</p>}<div className="sqiWikiNote">Attention severity flags a quality or process concern. It does not itself release, reject, or change any batch.</div></div></dialog>;
}

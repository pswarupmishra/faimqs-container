import {locationMetrics} from './locationMetrics';
import FilterableTable from './FilterableTable';
import React, {useEffect,useRef,useState} from 'react';
import PopupBrand from './PopupBrand';
import ExecutiveWaterfall from './ExecutiveWaterfall';
import {DrillScope} from './WaterfallDetails';
type Metric={title:string;value:number|null;unit?:string;formula:string;example:string;basis:string;detail?:string};
type Data=Record<string,any>;
const number=(v:number|null,unit='')=>v==null?'—':v.toLocaleString('en-IN',{maximumFractionDigits:unit?1:0})+unit;
function Explanation({metric:m,scope,period,close}:{metric:Metric;scope:string;period:string;close:()=>void}){
  const ref=useRef<HTMLDialogElement>(null);
  useEffect(()=>{const previous=document.activeElement as HTMLElement|null;ref.current?.showModal();const overflow=document.body.style.overflow;document.body.style.overflow='hidden';return()=>{ref.current?.close();document.body.style.overflow=overflow;previous?.focus()}},[]);
  return <dialog ref={ref} className="executiveKpiDialog" aria-labelledby="executive-kpi-title" onCancel={close} onClick={e=>{if(e.target===ref.current)close()}}><div className="executiveKpiDialogHeader"><div><PopupBrand/><span>KPI METHODOLOGY</span><h2 id="executive-kpi-title">{m.title}</h2></div><button autoFocus onClick={close} aria-label="Close KPI explanation">Close ×</button></div><div className="executiveKpiDialogBody"><p className="executiveHelpScope">{scope}<br/>{period}</p><p>{m.basis}</p><h3>Calculation</h3><div className="executiveFormula">{m.formula}</div><h3>This location and period</h3><p><strong>{number(m.value,m.unit)}</strong>{m.value==null?' · No eligible denominator or completed lifecycle.':''}</p>{m.detail&&<p>{m.detail}</p>}<h3>Worked example</h3><p>{m.example}</p><details><summary>Scope and exclusions</summary><p>The period uses the date basis selected on Home, including today. Subsequent sampling sequences remain attached to those MRs, even if created later. These are current statuses for the selected receipt cohort, not historical snapshots at period end.</p><p>MR totals count material identities once. Workflow and quality counts use the latest sequence. Sample/test counts include recorded rows across all sequences. Resampling rates exclude missing sequences and inconsistent location chains; dimensional counts exclude inconsistent location mappings. No quantity measures are used.</p><p>Ratios with no denominator and TAT without complete lifecycles show a dash. Counts of zero mean no matching records. Categories overlap across sections and should not be added together. Final-sample flags do not substitute for quality disposition. No performance targets or thresholds have been assumed.</p></details></div></dialog>;
}
function RuleSparkline({check,family,severity}:{check:Data;family:'WE'|'N';severity:number}) {
  const [open,setOpen]=useState(false),[rule,setRule]=useState('');
  const root=useRef<HTMLDivElement>(null);
  const violations=check.violations.filter((v:Data)=>v.rule.startsWith(family)&&(!severity||v.severity===severity));
  useEffect(()=>{if(!open)return;const outside=(e:PointerEvent)=>{if(!root.current?.contains(e.target as Node))setOpen(false)};document.addEventListener('pointerdown',outside);return()=>document.removeEventListener('pointerdown',outside)},[open]);
  if(!violations.length)return <span className="executiveSparkEmpty">—</span>;
  const selected=violations.find((v:Data)=>v.rule===rule)||violations[0];
  const points=check.evidence||[];
  const extent=Math.max(3.5,...points.map((p:Data)=>Math.abs(p.z)))*1.12;
  const x=(i:number)=>8+i*124/Math.max(1,points.length-1),y=(z:number)=>28-z*23/extent;
  const windowSize=selected.values?.length||1;
  const colors:Record<number,string>={3:'#c55b70',2:'#bc923e',1:'#5886c7'};
  const label=family==='WE'?'Western Electric':'Nelson';
  return <div className="executiveSparkCell" ref={root} onKeyDown={e=>{if(e.key==='Escape'&&open){e.stopPropagation();setOpen(false)}}}>
    <button type="button" className="executiveSparkButton" aria-label={`Explain ${label} rules for ${check.supplier}, ${check.attribute}`} aria-expanded={open} onClick={()=>setOpen(v=>!v)}>
      {points.length?<svg viewBox="0 0 140 56" role="img" aria-label={`${label}: ${points.length} observations; ${selected.rule} highlights the final ${windowSize} points`}><line x1="5" x2="135" y1={y(0)} y2={y(0)} stroke="#dce4ef"/>{[-3,3].map(z=><line key={z} x1="5" x2="135" y1={y(z)} y2={y(z)} stroke="#d8b4bd" strokeDasharray="3 3"/>)}<polyline points={points.map((p:Data,i:number)=>`${x(i)},${y(p.z)}`).join(' ')} fill="none" stroke="#92a6bf" strokeWidth="1.25"/>{points.map((p:Data,i:number)=><circle key={i} cx={x(i)} cy={y(p.z)} r={i>=points.length-windowSize?2.8:1.7} fill={i>=points.length-windowSize?colors[selected.severity]:'#a5b3c3'}/>)}</svg>:<span>Evidence unavailable</span>}
      <span className="executiveSparkCallout" style={{color:colors[selected.severity]}}>{violations.map((v:Data)=>v.rule).join(' · ')} <b>i</b></span>
    </button>
    {open&&<div className="executiveSparkPopover" role="region" aria-label={`${label} rule explanation`}><header><strong>{label}</strong><button type="button" onClick={()=>setOpen(false)} aria-label="Close rule explanation">×</button></header><div className="executiveSparkRuleTabs">{violations.map((v:Data)=><button key={v.rule} aria-pressed={selected.rule===v.rule} onClick={()=>setRule(v.rule)}>{v.rule}</button>)}</div><p><b>{selected.rule}</b> · {selected.description}</p><small>Highlighted points are the rule’s final {windowSize}-observation window. Dashed lines show ±3σ; the centre line is the baseline mean.</small><dl><div><dt>Baseline mean</dt><dd>{check.mean?.toPrecision(6)??'—'}</dd></div><div><dt>Within sigma</dt><dd>{check.sigma?.toPrecision(6)??'—'}</dd></div></dl><p className="executiveSparkValues">Values: {(selected.values||[]).map((n:number)=>Number(n.toPrecision(6))).join(', ')}</p><p className="executiveSparkValues">z scores: {(selected.z_scores||[]).map((n:number)=>n.toFixed(2)+'σ').join(', ')}</p><small>{check.receipt_no}<br/>{check.sample_no}</small></div>}
  </div>;
}
function MaterialClassification({data,scope,period,close,openBaseline}:{data:Data;scope:string;period:string;close:()=>void;openBaseline:()=>void}) {
  const ref=useRef<HTMLDialogElement>(null);
  const [severity,setSeverity]=useState(0),[search,setSearch]=useState('');
  useEffect(()=>{const previous=document.activeElement as HTMLElement|null;ref.current?.showModal();return()=>{ref.current?.close();previous?.focus()}},[]);
  const names:Record<number,string>={3:'Critical',2:'Warning',1:'Watch'};
  const rows=(data.classification||[]).filter((m:Data)=>(!severity||m.severities.includes(severity))&&`${m.code} ${m.name}`.toLowerCase().includes(search.toLowerCase().trim()));
  return <dialog ref={ref} className="executiveKpiDialog executiveClassificationDialog" aria-labelledby="classification-title" onCancel={close} onClick={e=>{if(e.target===ref.current)close()}}>
    <div className="executiveKpiDialogHeader"><div><PopupBrand/><span>STATISTICAL CRITICALITY</span><h2 id="classification-title">Material classification</h2></div><button autoFocus onClick={close} aria-label="Close material classification">Close ×</button></div>
    <div className="executiveKpiDialogBody"><p className="executiveHelpScope">{scope}<br/>{period}</p>
      <div className="executiveClassificationTools"><div role="group" aria-label="Filter material classification">{[0,3,2,1].map(value=><button key={value} aria-pressed={severity===value} onClick={()=>setSeverity(value)}>{value?names[value]:'All materials'} <b>{value?(data.classification||[]).filter((m:Data)=>m.severities.includes(value)).length:(data.classification||[]).length}</b></button>)}</div><input type="search" aria-label="Search material classification" placeholder="Find material" value={search} onChange={e=>setSearch(e.target.value)}/></div>
      <p className="muted">Materials may have more than one severity. Labels use the same configured WE / Nelson rule severity as Predictive Insights.</p>
      <p className="executiveBaselineUsed"><span><b>Baseline used:</b> {data.baseline?.window_type==='LAST_SAMPLES'?`Last ${data.baseline.window_n} samples`:data.baseline?.window_type==='LAST_DAYS'?`Last ${data.baseline.window_n} days`:'All eligible samples'} · {{FIRST:'First sample',LAST:'Last sample',FINAL:'Final flagged sample only',ALL:'All samples'}[data.baseline?.sample_selection as string]||data.baseline?.sample_selection} · Minimum {data.baseline?.minimum_samples} observations · Tested observation excluded.</span><button type="button" onClick={()=>{close();openBaseline()}}>Baseline configuration →</button></p>
      <div className="executiveClassificationList">{rows.map((m:Data)=><article key={m.id}><header><div><small>{m.code}</small><h3>{m.name}</h3></div><div>{m.severities.map((v:number)=><span key={v} className={`executiveSeverity severity${v}`}>{names[v]}</span>)}</div></header>
        {m.checks.length?<FilterableTable><thead><tr><th>Supplier</th><th>Element</th><th>Rule violations</th><th>WE</th><th>Nelson</th></tr></thead><tbody>{m.checks.filter((c:Data)=>!severity||c.violations.some((v:Data)=>v.severity===severity)).map((c:Data,i:number)=><tr key={i}><td>{c.supplier}</td><td>{c.attribute}</td><td>{c.violations.filter((v:Data)=>!severity||v.severity===severity).map((v:Data)=><span key={v.rule} className={`executiveSeverity severity${v.severity}`} title={v.description}>{v.rule} · {names[v.severity]}</span>)}<small className="executiveReceiptRef" title={`${c.receipt_no} · ${c.sample_no}`}>{c.sample_no}</small></td><td><RuleSparkline check={c} family="WE" severity={severity}/></td><td><RuleSparkline check={c} family="N" severity={severity}/></td></tr>)}</tbody></FilterableTable>:<p>{m.evaluated?'No rule deviations in the eligible evaluated observations.':'No eligible approved observations to evaluate in this scope.'}</p>}
      </article>)}{!rows.length&&<p>No materials match these filters.</p>}</div>
    </div></dialog>;
}
function Calculating({label='Calculating…'}:{label?:string}) {
  return <span className="executiveCalculating" role="status"><span className="executiveCalculationSpinner" aria-hidden="true"/>{label}</span>;
}

export default function ExecutiveMrCard({data,busy,error,scope,period,retry,criticality,criticalityBusy,criticalityError,openBaseline,drilldown}:{drilldown:DrillScope;openBaseline:()=>void;criticality?:Data;criticalityBusy:boolean;criticalityError:string;data?:Data;busy:boolean;error:string;scope:string;period:string;retry:()=>void}){
  const [help,setHelp]=useState<Metric|null>(null);
  const [showClassification,setShowClassification]=useState(false);
  const [dispositionMode,setDispositionMode]=useState<'absolute'|'percentage'>('absolute');
  if(busy)return <div className="executiveKpiLoading"><Calculating label="Calculating location KPIs…"/></div>;
  if(error)return <div className="executiveKpiLoading" role="alert"><p>{error}</p><button onClick={retry}>Retry KPIs</button></div>;
  const {d,dim,metric,count,mr,initialCreated,pending,groups,mids,final,finalSegments,finalHelp,completedLifecycle,pendingMarking}=locationMetrics(data);
  const charts=[
    {column:'Latest MID',help:metric('Latest MID quality disposition',mids?.eligible??null,
      'Each MID counts once using the latest receipt with a sample. A newer receipt without a sample leaves that disposition in place.',
      'If 8 of 10 MIDs with a disposition are accepted, the accepted share is 80%.',
      'The denominator is Marked Final plus Pending Marked Final in the Sankey. Blocked and WIP MIDs are excluded.'),
      total:mids?.eligible,counts:mids?.counts||{},unit:'MIDs',
      note:mids && <>{number(mids.marked)} marked final + {number(mids.awaiting)} pending marking<br/>{number(mids.wip)} WIP MIDs excluded</>},
    {column:'Pending final',help:metric('Pending final quality disposition',pendingMarking.value,
      pendingMarking.formula!,pendingMarking.example!,
      'Each percentage uses all MIDs awaiting final marking in the Sankey. MIDs without a quality decision are excluded.'),
      total:mids?.awaiting,counts:mids?.pendingCounts||{},unit:'MIDs',
      note:'Quality decision recorded · Awaiting final marking'},
    {column:'Final',help:finalHelp,total:final.eligible,counts:final.counts,unit:'final samples',
      note:<>{number(final.pending)} pending verification · {number(final.superseded)} superseded flags excluded</>}
  ];
  const info=(m:Metric)=><button type="button" className="executiveInfo" aria-label={`About ${m.title}`} onClick={()=>setHelp(m)}>i</button>;
  return <div className="executiveCompactCard">
    <div className="executiveCompactHeadline"><div><div><span>Number of MRs</span>{info(mr)}</div><strong>{number(count)}</strong><small>Original receipts · resampling excluded</small></div><div className="executiveCompactPending"><div><span>Initial samples created</span>{info(initialCreated)}</div><b>{number(initialCreated.value)}</b><small>Original sequence · initial samples only</small></div><div className="executiveCompactPending"><div><span>Pending initial samples</span>{info(pending)}</div><b>{number(pending.value)}</b><small>Awaiting sampling or dispatch · sequence 0</small></div><div className="executiveCompactPending"><div><span>Pending final marking</span>{info(pendingMarking)}</div><b>{number(pendingMarking.value)}</b><small>MIDs · disposition recorded, final flag pending</small></div><div className="executiveCompactPending executiveCompactCompleted"><div><span>Full lifecycle completed</span>{info(completedLifecycle)}</div><b>{number(completedLifecycle.value)}</b><small>MRs · disposition complete and final marked</small></div><p>Receipt cohort<br/><b>{period.split(' · ')[0]}</b></p></div>
    <ExecutiveWaterfall drilldown={drilldown} data={dim.lifecycle} excluded={dim.location_mismatches||0}/>
    <section className="executiveCriticality" aria-label="Statistical criticality" aria-busy={criticalityBusy}>
      <div className="executiveCriticalityHeading"><span>Statistical criticality</span>{criticalityBusy&&<Calculating/>}{info(metric('Statistical criticality',criticality?.affected??null,'Count distinct materials with at least one latest eligible observation triggering an enabled Western Electric or Nelson rule. Use the saved Predictive Insights baseline, sample-selection policy and configured rule severity. A material may appear in more than one severity.','If two suppliers of Ferro Silicon trigger Critical rules, Ferro Silicon counts once in Critical. If it also triggers Warning, it appears in both counts.','Scoped independently to this Plant / SMS / Store. The tested observation belongs to the selected original-MR receipt cohort. Earlier eligible history in this location can fit the saved baseline; the tested observation is excluded. Counts are calculated live, so a global saved alert run may differ from this location-scoped calculation.'))}</div>
      {criticalityError?<p role="alert">Criticality unavailable. <button onClick={retry}>Retry</button></p>:<div className="executiveCriticalityCounts">{[{key:'affected',label:'With deviations'},{key:'critical',label:'Critical'},{key:'warning',label:'Warning'},{key:'watch',label:'Watch'}].map(item=><div key={item.key} className={item.key}><span><i/>{item.label}</span><b>{criticalityBusy?'…':number(criticality?.[item.key]??0)}</b></div>)}</div>}
      <small>Material counts · same saved WE / Nelson rules · severities can overlap</small><button type="button" className="executiveMoreInfo" disabled={criticalityBusy||!!criticalityError||!criticality} onClick={()=>setShowClassification(true)}>More info →</button>
      {showClassification&&criticality&&<MaterialClassification openBaseline={openBaseline} data={criticality} scope={scope} period={period} close={()=>setShowClassification(false)}/>}
    </section>
    <section className="qualityPanel" aria-label="Sample and MID quality">
      <div className="executiveFinalTitle">
        <h4>Sample and MID quality</h4>
        <div className="executiveDispositionSwitch" role="group" aria-label="Quality chart display">
          {(['absolute','percentage'] as const).map(mode=><button key={mode} type="button"
            aria-pressed={dispositionMode===mode} onClick={()=>setDispositionMode(mode)}>
            {mode==='absolute'?'Absolute':'Percentage'}
          </button>)}
        </div>
      </div>
      <div className="qualityRings">{charts.map(({help,total,counts,unit,note})=>{
        let progress=0;
        const gradient=finalSegments.map(({key,color})=>{
          const from=progress;
          progress+=total?100*(counts[key]||0)/total:0;
          return `${color} ${from}% ${progress}%`;
        }).join(',');
        return <section key={help.title} aria-label={help.title}>
          <h5>{help.title}{info(help)}</h5>
          {total==null?<p>Refresh to load the breakdown.</p>:<>
            <div className="executiveFinalDonut" role="img" aria-label={help.title+' · '+number(total)+' '+unit}
              style={{background:total?`conic-gradient(${gradient})`:'var(--exec-line)'}}>
              <div><b>{number(total)}</b><span>{unit}</span></div>
            </div>
            <p>{note}</p>
          </>}
        </section>;
      })}</div>
      <div className="qualityLegend" role="table" aria-label="Quality disposition breakdown">
        <div role="row"><span role="columnheader">Disposition</span>
          {charts.map(({column})=><span role="columnheader" key={column}>{column}</span>)}
        </div>
        {finalSegments.map(({key,label,color})=><div role="row" key={key}>
          <span role="rowheader"><i style={{background:color}}/>{label}</span>
          {charts.map(({column,total,counts,unit})=>{
            const count=counts[key]||0;
            const percent=total?100*count/total:0;
            const share=total?number(percent,'%'):'—';
            return <span role="cell" key={column}
              title={total==null?undefined:column+' · '+label+' · '+number(count)+' of '+number(total)+' '+unit+' · '+share}>
              <span className="qualityTrack" aria-hidden="true">
                <span style={{width:percent+'%',backgroundColor:color}}/>
              </span>
              {total==null?'—':dispositionMode==='absolute'?number(count):share}
            </span>;
          })}
        </div>)}
      </div>
    </section>
    <div className="executiveDimensionGrid">{groups.map(group=><section className="executiveDimension" key={group.title} aria-label={group.title}><h4>{group.title}</h4><dl>{group.items.map(m=><div key={m.title}><dt><span>{m.title}</span>{info(m)}</dt><dd>{number(m.value,m.unit)}</dd></div>)}</dl></section>)}</div>
    {(!!d.excluded_chains||!!dim.location_mismatches)&&<p className="executiveCompactNote">{d.excluded_chains||0} chains excluded from resampling rates; {dim.location_mismatches||0} location mismatches excluded from dimensional counts. Original MR totals remain included.</p>}
    {help&&<Explanation metric={help} scope={scope} period={period} close={()=>setHelp(null)}/>}
  </div>;
}

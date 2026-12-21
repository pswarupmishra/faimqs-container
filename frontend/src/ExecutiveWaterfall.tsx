import MarkingBreakdown from './MarkingBreakdown';
import React,{useState} from 'react';
import WaterfallDetails,{DrillScope} from './WaterfallDetails';
const outcomes=[
  ['ACCEPTED','Accepted','#229868'],
  ['ACCEPTED_WITH_DEVIATION','Accepted with deviation','#cc8614'],
  ['CONDITIONALLY_ACCEPTED','Conditional','#9061cc'],
  ['REJECTED','Rejected','#d34b5c'],
  ['WIP','WIP','#788ba5'],
];
const marking=[
  {bucket:'marked_final',label:'Marked Final',color:'#199368',center:20,definition:'Disposition recorded and a sample marked final.'},
  {bucket:'pending_final',label:'Pending Marked Final',color:'#cf8614',center:50,definition:'Disposition recorded, awaiting final marking.'},
  {bucket:'marking_wip',label:'WIP',color:'#788ba5',center:80,definition:'No matching final disposition on the latest sampled receipt.'},
];
type NodeProps=React.ButtonHTMLAttributes<HTMLButtonElement> & {
  bucket:string; label:string; open:(key:string)=>void
};
function FlowNode({bucket,label,open,className,style,...props}:NodeProps){
  return <div className={'midNode '+className} style={style}>
    <button type="button" className="midCard" {...props}/>
    <button type="button" className="midChartIcon" aria-haspopup="dialog" title={label+' breakdown'}
      aria-label={'Show '+label+' breakdown'} onClick={()=>open(bucket)}>
      <svg width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2.3" strokeLinecap="round" aria-hidden="true">
        <path d="M5 15v-4m5 4V5m5 10V8"/>
      </svg>
    </button>
  </div>
}
type Lifecycle={node_details:Record<string,Record<string,number>>;marking_links:Record<string,Record<string,Record<string,number>>>;pass_outcomes:Record<string,Record<string,number>>;total:number;single_pass:number;multi_pass:number;no_initial:number;finalized:number;ready_to_mark:number;incomplete:Record<string,number>};
const views=[
  {name:'Sankey',title:'Sankey flow',path:'M2 4h3c5 0 5 5 10 5h3M2 7h3c5 0 5 9 10 9h3M2 16h3c5 0 5-12 10-12h3'},
  {name:'VDT',title:'Value driver tree',path:'M2 8h4v4H2zM6 10h4M10 4v12M10 4h4m-4 12h4M14 2h4v4h-4zM14 14h4v4h-4z'},
  {name:'Bars',title:'Hierarchical bars',path:'M2 3h16M3 7v9h3M3 10h3M9 10h8M9 16h5'}
] as const;
type Branch={bucket:string;label:string;color:string;value:number;children?:Branch[]};
const fmt=(n:number)=>n.toLocaleString('en-IN');
export default function ExecutiveWaterfall({data,excluded=0,drilldown}:{data?:Lifecycle;excluded?:number;drilldown:DrillScope}) {
  const [selected,setSelected]=useState<{bucket:string;label:string;value:number}|null>(null);
  const [breakdown,setBreakdown]=useState('');
  const [view,setView]=useState<typeof views[number]['name']>('Sankey');
  const [group,setGroup]=useState('Sampling pass');
  const [highlight,setHighlight]=useState('');
  const trace=(id:string)=>({
    onMouseEnter:()=>setHighlight(id),onMouseLeave:()=>setHighlight(''),
    onFocus:()=>setHighlight(id),onBlur:()=>setHighlight('')
  });
  const [hoveredLink,setHoveredLink]=useState('');
  const ribbon=(from:string,to:string,color:string,rest=.48)=>{
    const id=from+'>'+to;
    const active=hoveredLink?hoveredLink===id:highlight===from || highlight===to;
    return {
      onMouseEnter:()=>setHoveredLink(id),onMouseLeave:()=>setHoveredLink(''),
      opacity:active ? 1 : (highlight||hoveredLink) ? .1 : rest,
      stroke:color,strokeWidth:active ? 2 : from.includes(':') ? .6 : 0,
      vectorEffect:'non-scaling-stroke'
    };
  };
  const flowId=React.useId().replace(/:/g,'');
  if(!data)return null;
  const sampling=[
    {bucket:'initial_created',label:'Sampling Done (Received)',definition:'Received: MIDs with an initial sample created.',value:data.total-data.no_initial,color:'#299874'},
    {bucket:'no_initial',label:'Not Done (Blocked)',definition:'Blocked: MIDs awaiting initial sample creation.',value:data.no_initial,color:'#d68c22'},
  ];
  const received=data.total-data.no_initial;
  const passes=[
    {bucket:'single_pass',label:'Single pass',definition:'Samples exist only on sequence 0.',value:data.single_pass,color:'#367ed1'},
    {bucket:'multi_pass',label:'Multi pass',definition:'At least one sample exists on a resampling sequence above 0.',value:data.multi_pass,color:'#8461cb'},
  ];
  const sources=outcomes.map(([key,label,color],i)=>{
    const parts=passes.map(pass=>({...pass,id:pass.bucket+':'+key,value:data.pass_outcomes?.[pass.bucket][key]??0}));
    const counts=Object.fromEntries(marking.map(({bucket})=>[
      bucket,parts.reduce((sum,p)=>sum+(data.marking_links?.[p.bucket][key][bucket]??0),0)
    ]));
    return {id:'combined:'+key,label,color,parts,counts,center:10+20*i,value:parts[0].value+parts[1].value};
  });
  const targets=marking.map(target=>({...target,
    value:sources.reduce((sum,s)=>sum+(s.counts?.[target.bucket]??0),0)
  }));
  const scaleY=8/Math.max(data.total,1);
  const completion=[
    {bucket:'finalized',label:'Full lifecycle completed',value:data.finalized,color:'#15865c',center:25,
      definition:'Approved sample marked final with a matching disposition on the latest receipt.'},
    {bucket:'lifecycle_pending',label:'Pending',value:data.total-data.finalized,color:'#c17b14',center:75,
      definition:'All remaining MIDs, including those awaiting an initial sample.'}
  ];
  // The marking stage uses the last sampled receipt. A newer draft can still keep the lifecycle open.
  function describe(d:Lifecycle,id:string){
    const all={received:d.total,basis:'unique MIDs'};
    const sampled={received,basis:'Sampling Done MIDs'};
    const part=(name:string,color:string,single:number)=>({name,color,single,multi:0});
    const categories=(nodes:typeof sampling)=>nodes.map(n=>part(n.label,n.color,n.value));
    const statuses=()=>Object.entries(d.node_details?.[id]??{}).map(([status,n],i)=>
      part(status.replace(/_/g,' ').toLowerCase(),['#447ecd','#8461cb','#299874','#cc8614','#d34b5c','#788ba5'][i%6],n));
    const basic={...all,simple:true};
    if(id==='total')return {...basic,label:'Unique MIDs',definition:'Material IDs in the selected location and period.',rows:categories(sampling)};
    if(id==='no_initial')return {...basic,...sampling[1],rows:statuses()};
    if(id==='finalized')return {...basic,...completion[0],rows:outcomes.slice(0,4).map(([key,name,color])=>
      part(name,color,d.node_details?.finalized[key]??0))};
    if(id==='lifecycle_pending'){
      const rows=categories([sampling[1],targets[1],targets[2]]);
      const open=targets[0].value-d.finalized;
      if(open>0)rows.push(part('Marked final, lifecycle open',targets[0].color,open));
      return {...basic,...completion[1],rows};
    }
    const [passKey,code]=id.split(':');
    const combined=sources.find(s=>s.id===id);
    if(combined)return {...basic,...sampled,label:'Combined · '+combined.label,
      definition:'Single and multi pass MIDs grouped by the latest sampled receipt’s disposition.',
      rows:categories(combined.parts)};
    const pass=passes.find(p=>p.bucket===passKey);
    if(pass){
      if(!code)return {...basic,...sampled,...pass,rows:outcomes.map(([k,name,color])=>
        part(name,color,d.pass_outcomes[id][k]))};
      const name=outcomes.find(o=>o[0]===code)![1];
      const wip=code==='WIP';
      return {...basic,received:pass.value,basis:pass.label+' MIDs',label:pass.label+' · '+name,
        definition:wip?'Workflow status of the latest sampled receipt.':'Final marking on the latest sampled receipt.',
        rows:wip?statuses():targets.slice(0,2).map(t=>part(t.label,t.color,d.marking_links[passKey][code][t.bucket]))};
    }
    const target=targets.find(t=>t.bucket===id);
    const count=(pass:string,key:string)=>target?d.marking_links[pass][key][id]:d.pass_outcomes[pass][key];
    return {...(target?sampled:all),...(target??sampling[0]),simple:false,
      rows:outcomes.filter(([key])=>!target||(key==='WIP')===(id==='marking_wip')).map(([key,name,color])=>({
        name,color,single:count('single_pass',key),multi:count('multi_pass',key)
      }))};
  }
  const pending=completion[1];
  let pendingY=pending.center-pending.value*scaleY/2;
  const finalLinks=[...targets,{bucket:'no_initial',value:data.no_initial,center:110}].flatMap(source=>{
    const completed=source.bucket==='marked_final'?data.finalized:0;
    let start=source.center-source.value*scaleY/2;
    return completion.flatMap((target,i)=>{
      const value=i?source.value-completed:completed;
      if(value<=0)return [];
      const size=value*scaleY;
      const end=i?pendingY:target.center-size/2;
      const path=`M0 ${start} C46 ${start} 54 ${end} 100 ${end} v${size} C54 ${end+size} 46 ${start+size} 0 ${start+size} Z`;
      if(i)pendingY+=size;
      start+=size;
      return [{source,target,path}];
    });
  });
  const ends=targets.map(t=>t.center-t.value*scaleY/2);
  const merges=sources.flatMap((source,row)=>{
    let end=source.center-source.value*scaleY/2;
    return source.parts.map((part,i)=>{
      const size=part.value*scaleY;
      const start=5+10*row+50*i-size/2;
      const path=`M0 ${start} C46 ${start} 54 ${end} 100 ${end} v${size} C54 ${end+size} 46 ${start+size} 0 ${start+size} Z`;
      end+=size;
      return {part,source,path};
    });
  });
  const links=sources.flatMap(source=>{
    let start=source.center-source.value*scaleY/2;
    return targets.flatMap((target,i)=>{
      const value=source.counts[target.bucket];
      if(!value)return [];
      const size=value*scaleY,end=ends[i];
      const path=`M0 ${start} C46 ${start} 54 ${end} 100 ${end} v${size} C54 ${end+size} 46 ${start+size} 0 ${start+size} Z`;
      ends[i]+=size;
      start+=size;
      return [{source,target,value,path}];
    });
  });
  const stages:[string,string][]=[['DRAFT','Resample draft'],['PENDING_SAMPLING','Awaiting sampling'],['SAMPLING_IN_PROGRESS','Sampling in progress'],['SAMPLE_SENT_TO_LAB','Sent to lab'],['LAB_IN_PROGRESS','Lab in progress'],['RESULTS_AVAILABLE','Results available'],['UNDER_REVIEW','Quality review'],['ON_HOLD','On hold']];
  const steps:{key:string;label:string;value:number;total?:boolean;final?:boolean}[]=[{key:'total',label:'Original MRs',value:data.total,total:true},{key:'no_initial',label:'No initial sample',value:data.no_initial},{key:'initial_created',label:'Initial sample created',value:data.total-data.no_initial,total:true},{key:'ready_to_mark',label:'Awaiting final flag',value:data.ready_to_mark},...stages.map(([key,label])=>({key,label,value:data.incomplete[key]||0})),...Object.entries(data.incomplete).filter(([key])=>!stages.some(([k])=>k===key)).map(([label,value])=>({key:label,label:label.toLowerCase().replace(/_/g,' '),value})),{key:'finalized',label:'Final marked',value:data.finalized,total:true,final:true}];
  const width=Math.max(960,steps.length*84),height=242,top=28,base=166,bar=38,gap=(width-36)/steps.length;
  const y=(v:number)=>base-v/Math.max(data.total,1)*(base-top);
  let remaining=data.total;
  const bars=steps.map(step=>{const high=step.total?step.value:remaining;const low=step.total?0:remaining-step.value;if(!step.total)remaining=low;return {...step,high,low,after:step.total?step.value:low}});
  const incomplete=Object.values(data.incomplete).reduce((sum,n)=>sum+n,0);
  function hierarchy(d:Lifecycle){
    const passBranches=passes.map(pass=>({...pass,children:outcomes.map(([key,label,color])=>({
      bucket:pass.bucket+':'+key,label,color,value:d.pass_outcomes[pass.bucket][key]
    }))}));
    const groups:Record<string,Branch[]>={
      'Sampling pass':passBranches,
      'Disposition':sources.map(({id,label,color,value})=>({bucket:id,label,color,value})),
      'Final marking':targets
    };
    const root:Branch={bucket:'total',label:'Unique MIDs',value:d.total,color:'#3885ed',
      children:group==='Lifecycle'?completion:[{...sampling[0],children:groups[group]},sampling[1]]};
    function branch(node:Branch,parent?:Branch):React.ReactNode{
      const {bucket,label,value,color,children}=node;
      const base=parent??node;
      const percent=base.value?100*value/base.value:0;
      const share=base.value?percent.toFixed(1)+'%':'—';
      const context=bucket.includes('_pass:')?base.label+' · '+label:label;
      const tip=context+' · '+fmt(value)+' of '+fmt(base.value)+' '+base.label+' · '+share;
      return <div className="driverBranch" key={bucket}>
        <FlowNode className="driverNode" bucket={bucket} label={context} open={setBreakdown}
          style={{'--node-color':color} as React.CSSProperties} title={tip} aria-label={tip}
          disabled={!value} onClick={()=>setSelected({bucket,label:context,value})}>
          <span className="midLabel">{label}</span>
          <span className="driverTrack" aria-hidden="true"><i style={{width:percent+'%'}}/></span>
          <span className="midValues"><strong>{fmt(value)}</strong><span>{share}</span></span>
        </FlowNode>
        {children && <div className="driverChildren">{children.map(child=>branch(child,node))}</div>}
      </div>;
    }
    return <>
      <div className="driverTools">
        <label>Group by <select value={group} onChange={e=>setGroup(e.target.value)}>
          {[...Object.keys(groups),'Lifecycle'].map(name=><option key={name}>{name}</option>)}
        </select></label>
        <small>Each percentage shows the share of the parent count.</small>
      </div>
      <div className={'midFlow driverFlow '+(view==='VDT'?'driverTree':'driverBars')}
        role="region" aria-label={view==='VDT'?'Value driver tree':'Hierarchical bars'}>{branch(root)}</div>
    </>;
  }
  return <section className="executiveWaterfall" aria-label="MR lifecycle reconciliation">
    <div className="midSankey" role="group" aria-label="Material lifecycle">
      <div className="midHeading">
        <h4>Material lifecycle</h4><div className="lifecycleViews" role="group" aria-label="Material lifecycle chart">
          {views.map(({name,title,path})=><button key={name} type="button" title={title} aria-label={title}
            aria-pressed={view===name} onClick={()=>setView(name)}>
            <svg width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="currentColor"
              strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={path}/></svg>
            {name}
          </button>)}
        </div>
      </div>
      <p>{drilldown.period} · {drilldown.scope}</p>
      {view!=='Sankey'?hierarchy(data):<>
      <div className="midChart"  role="region" aria-label="Sampling and disposition flow"><div className="midFlow">
        <FlowNode open={setBreakdown} bucket="total" {...trace('total')} label="Unique MIDs" type="button" className="midSource" disabled={!data.total}
          onClick={()=>setSelected({bucket:'total',label:'Unique MIDs',value:data.total})}>
          <span className="midLabel">Unique MIDs</span>
          <strong>{fmt(data.total)}</strong>
        </FlowNode>
        {[sampling,passes].map((group,level)=>{
          const base=level?received:data.total;
          const denominator=level?'Sampling Done MIDs':'unique MIDs';
          const scale=8;
          return <React.Fragment key={level}>
            <div className={level?'midRibbons passRibbons':'midRibbons samplingRibbons'} aria-hidden="true">
              <svg viewBox={level?'0 0 100 100':'0 0 100 120'} preserveAspectRatio="none">
                <defs>{group.map(({bucket,color})=>
                  <linearGradient key={bucket} id={flowId+bucket} gradientUnits="userSpaceOnUse" x1="0" x2="100">
                    <stop stopColor={level?'#299874':'#488de9'} stopOpacity=".58"/>
                    <stop offset="1" stopColor={color}/>
                  </linearGradient>)}</defs>
                <g>{group.map(({bucket,value,color},i)=>{
                  if(!value || !data.total)return null;
                  const size=scale*value/data.total;
                  const start=50+scale*(i?group[0].value-base/2:-base/2)/data.total;
                  const end=(level?25+50*i:50+60*i)-size/2;
                  return <path key={bucket} {...ribbon(level?'initial_created':'total',bucket,color,.45)} fill={`url(#${flowId+bucket})`}
                    d={`M0 ${start} C46 ${start} 54 ${end} 100 ${end} v${size} C54 ${end+size} 46 ${start+size} 0 ${start+size} Z`}/>;
                })}</g>
              </svg>
            </div>
            {group.map(({bucket,label,definition,value,color},i)=>{
              const share=base?(value/base*100).toFixed(1)+'%':'—';
              const description=definition+'\n'+fmt(value)+' of '+fmt(base)+' '+denominator+' · '+share;
              return <FlowNode open={setBreakdown} bucket={bucket} label={label} key={bucket} type="button" disabled={!value}
                {...trace(bucket)} className={level?(i?'midMulti':'midSingle'):(i?'midBlocked':'midReceived')}
                style={{'--node-color':color} as React.CSSProperties}
                aria-label={label+' · '+description} title={description}
                onClick={()=>setSelected({bucket,label,value})}>
                <span className="midLabel">{label}</span>
                <span className="midValues"><strong>{fmt(value)}</strong><span>{share}</span></span>
              </FlowNode>;
            })}
          </React.Fragment>;
        })}
        {passes.map((pass,index)=>{
          const counts=data.pass_outcomes?.[pass.bucket];
          if(!counts)return null;
          const row=index*5+1;
          const total=pass.value;
          let cursor=50-8*total/Math.max(1,data.total);
          return <React.Fragment key={pass.bucket}>
            <div className="midRibbons outcomeRibbons" style={{gridColumn:6,gridRow:row+' / span 5'}} aria-hidden="true">
              <svg viewBox="0 0 100 100" preserveAspectRatio="none">
                {outcomes.map(([key,,color],i)=>{
                  const size=16*counts[key]/Math.max(1,data.total);
                  const start=cursor;
                  cursor+=size;
                  const end=10+20*i-size/2;
                  return size>0 && <path key={key} fill={color} {...ribbon(pass.bucket,pass.bucket+':'+key,color,.34)}
                    d={`M0 ${start} C46 ${start} 54 ${end} 100 ${end} v${size} C54 ${end+size} 46 ${start+size} 0 ${start+size} Z`}/>;
                })}
              </svg>
            </div>
            {outcomes.map(([key,name,color],i)=>{
              const value=counts[key];
              const share=total?(100*value/total).toFixed(1)+'%':'—';
              const label=pass.label+' · '+name;
              const split=targets.map(t=>t.label+' · '+fmt(data.marking_links?.[pass.bucket][key][t.bucket] ?? 0));
              const tip=label+' · '+fmt(value)+' of '+fmt(total)+' '+pass.label.toLowerCase()+' MIDs · '+share+'\n'+split.join('  /  ');
              return <FlowNode open={setBreakdown} bucket={pass.bucket+':'+key} label={label} type="button" className="midOutcome" {...trace(pass.bucket+':'+key)} key={key} disabled={!value}
                style={{gridColumn:7,gridRow:row+i,'--compact-row':row+i+7,'--node-color':color} as React.CSSProperties}
                title={tip} aria-label={tip}
                onClick={()=>setSelected({bucket:pass.bucket+':'+key,label,value})}>
                <span className="midLabel"><span className="midPassName">{pass.label} · </span>{name}</span>
                <span className="midValues"><strong>{fmt(value)}</strong><span>{share}</span></span>
              </FlowNode>;
            })}
          </React.Fragment>;
        })}
        {data.marking_links && <>
          <div className="midContinuation">Pass dispositions → Combined dispositions → Final marking → Lifecycle</div>
          <div className="midRibbons mergeRibbons" aria-hidden="true">
            <svg viewBox="0 0 100 100" preserveAspectRatio="none">
              {merges.map(({part,source,path})=>part.value>0 &&
                <path key={part.id} d={path} fill={source.color} {...ribbon(part.id,source.id,source.color)}/>)}
            </svg>
          </div>
          {sources.map(({id,label,value,color,parts,counts},i)=>{
            const share=received?(100*value/received).toFixed(1)+'%':'—';
            const title='Combined · '+label;
            const tip=[title+' · '+fmt(value)+' of '+fmt(received)+' Sampling Done MIDs · '+share,
              ...parts.map(p=>p.label+' · '+fmt(p.value)),
              ...targets.filter(t=>counts[t.bucket]).map(t=>t.label+' · '+fmt(counts[t.bucket]))].join('\n');
            return <FlowNode key={id} className="midCombined" bucket={id} label={title} open={setBreakdown}
              style={{gridColumn:9,gridRow:(1+2*i)+' / span 2','--compact-row':8+2*i,'--node-color':color} as React.CSSProperties}
              disabled={!value} {...trace(id)} title={tip} aria-label={tip}
              onClick={()=>setSelected({bucket:id,label:title,value})}>
              <span className="midLabel">{label}</span>
              <span className="midValues"><strong>{fmt(value)}</strong><span>{share}</span></span>
            </FlowNode>;
          })}
          <div className="midRibbons markingRibbons" aria-hidden="true">
            <svg viewBox="0 0 100 100" preserveAspectRatio="none">
              {links.map(({source,target,path})=>{
                return <path key={source.id+target.bucket} d={path} fill={target.color}
                  {...ribbon(source.id,target.bucket,target.color)}/>;
              })}
            </svg>
          </div>
          {targets.map(({bucket,label,value,color,definition},i)=>{
            const share=received?(100*value/received).toFixed(1)+'%':'—';
            const tip=definition+'\n'+fmt(value)+' of '+fmt(received)+' Sampling Done MIDs · '+share;
            return <FlowNode key={bucket} className="midFinal" open={setBreakdown} bucket={bucket} label={label}
              style={{gridColumn:11,'--compact-row':9+3*i,gridRow:(2+3*i)+' / span 2','--node-color':color} as React.CSSProperties}
              disabled={!value} {...trace(bucket)} aria-label={label+' · '+tip} title={tip}
              onClick={()=>setSelected({bucket,label,value})}>
              <span className="midLabel">{label}</span>
              <span className="midValues"><strong>{fmt(value)}</strong><span>{share}</span></span>
            </FlowNode>;
          })}
          {data.no_initial>0 && <div className="midRibbons blockedRoute" aria-hidden="true">
            <svg viewBox="0 0 100 20" preserveAspectRatio="none">
              <rect x="0" y={10-data.no_initial*scaleY/2} width="100" height={data.no_initial*scaleY}
                fill={pending.color} {...ribbon('no_initial',pending.bucket,pending.color)}/>
            </svg>
          </div>}
          {data.no_initial>0 && <FlowNode open={setBreakdown} bucket="no_initial" label="Blocked" className="midBlockedRepeat" type="button"
            {...trace('no_initial')} onClick={()=>setSelected({bucket:'no_initial',label:'Not Done (Blocked)',value:data.no_initial})}>
            <span className="midLabel">Blocked</span><strong>{fmt(data.no_initial)}</strong>
          </FlowNode>}
          <div className="midRibbons completionRibbons" aria-hidden="true">
            <svg viewBox="0 0 100 120" preserveAspectRatio="none">
              {finalLinks.map(({source,target,path})=>
                <path key={source.bucket+target.bucket} d={path} fill={target.color}
                  {...ribbon(source.bucket,target.bucket,target.color)}/>)}
            </svg>
          </div>
          {completion.map(({bucket,label,value,color,definition},i)=>{
            const share=data.total?(100*value/data.total).toFixed(1)+'%':'—';
            const tip=definition+'\n'+fmt(value)+' of '+fmt(data.total)+' unique MIDs · '+share;
            return <FlowNode open={setBreakdown} bucket={bucket} label={label} type="button" key={bucket} className="midFinal" disabled={!value}
              {...trace(bucket)} aria-label={label+' · '+tip} title={tip}
              style={{gridColumn:13,'--compact-row':8+5*i,gridRow:(1+5*i)+' / span 5','--node-color':color} as React.CSSProperties}
              onClick={()=>setSelected({bucket,label,value})}>
              <span className="midLabel">{label}</span>
              <span className="midValues"><strong>{fmt(value)}</strong><span>{share}</span></span>
            </FlowNode>;
          })}
        </>}
      </div></div>
      <small>Each MID counts once. Disposition shares use the corresponding pass total. Combined disposition and final marking shares use Sampling Done. Lifecycle shares use all unique MIDs, including blocked MIDs. WIP means the latest sampled receipt has no matching final disposition.</small>
      </>}
      {excluded>0 && <small> {fmt(excluded)} with inconsistent locations excluded.</small>}
    </div>
    {breakdown && <MarkingBreakdown {...describe(data,breakdown)}
      scope={drilldown.scope} period={drilldown.period}
      close={()=>setBreakdown('')}/>}
    <header><div><h4>MR lifecycle reconciliation</h4><p>One MR counted once · latest sampling sequence determines its current stage</p></div><span>Waterfall</span></header>
    <div className="executiveWaterfallScroll" role="region" aria-label="Lifecycle waterfall">
      <svg viewBox={`0 0 ${width} ${height}`} role="group" aria-label={`${fmt(data.total)} original MRs minus ${fmt(data.no_initial)} without an initial sample, minus ${fmt(data.ready_to_mark)} awaiting final marking, minus ${fmt(incomplete)} unfinished workflows equals ${fmt(data.finalized)} final-marked MRs.`}>
        <line x1="10" x2={width-10} y1={base} y2={base} stroke="#e8ecf2"/>
        {bars.map((b,i)=>{const x=18+i*gap;const color=b.final?'#7ba992':b.total?'#7f9fcb':i===3?'#c6a66a':'#b5bfcd';const words=b.label.split(' ');let lines:string[]=[];for(const word of words){if(!lines.length||lines[lines.length-1].length+word.length>14)lines.push(word);else lines[lines.length-1]+=' '+word}return <g key={i} role="button" tabIndex={0} className="executiveWaterfallBar" aria-label={`${b.label}: ${fmt(b.value)} MRs. Show batch details`} onClick={()=>setSelected({bucket:b.key,label:b.label,value:b.value})} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();setSelected({bucket:b.key,label:b.label,value:b.value})}}}><rect x={x-8} y="4" width={gap-6} height={height-12} fill="transparent"/><title>{b.label}: {fmt(b.value)}{b.total?'':` deducted; ${fmt(b.after)} remaining`}</title>{i>0&&<line x1={18+(i-1)*gap+bar} x2={x} y1={y(bars[i-1].after)} y2={y(bars[i-1].after)} stroke="#cfd7e2" strokeDasharray="3 3"/>}<rect x={x} y={y(b.high)} width={bar} height={Math.max(2,y(b.low)-y(b.high))} rx="3" fill={color}/><text x={x+bar/2} y={y(b.high)-8} textAnchor="middle" fill="#526177" fontSize="calc(11px * var(--user-font-scale,1))" fontWeight="550">{b.total?'':'−'}{fmt(b.value)}</text><text x={x+bar/2} y={base+18} textAnchor="middle" fill="#8994a4" fontSize="calc(9px * var(--user-font-scale,1))">{lines.map((line,j)=><tspan key={j} x={x+bar/2} dy={j?12:0}>{line}</tspan>)}</text></g>})}
      </svg>
    </div>
    <div className="waterfallCompact" role="group" aria-label="Lifecycle reconciliation">
      {steps.map(({key,label,value,total,final})=>
        <button type="button" key={key} onClick={()=>setSelected({bucket:key,label,value})}>
          <span>{label}</span>
          <i aria-hidden="true"><span style={{width:(data.total?100*value/data.total:0)+'%'}}/></i>
          <b>{total||final||!value?'':'−'}{fmt(value)}</b>
        </button>)}
    </div>

    <p className="executiveWaterfallMath"><b>{fmt(data.total)} MRs</b><span>− {fmt(data.no_initial)} no initial sample</span><span>− {fmt(data.ready_to_mark)} awaiting final flag</span><span>− {fmt(incomplete)} workflow incomplete</span><b>= {fmt(data.finalized)} final marked</b></p>
    {selected&&<WaterfallDetails scope={drilldown} bucket={selected.bucket} label={selected.label} expected={selected.value} close={()=>setSelected(null)}/>}
    <small>Click a bar for MR and batch details. “Initial sample created” is an intermediate subtotal. This chart counts MRs, including their resampling history; the final-disposition chart counts sample records.{excluded>0&&` ${fmt(excluded)} location-inconsistent MRs excluded.`}</small>
  </section>;
}

import React,{useEffect,useLayoutEffect,useRef,useState} from 'react';
import PopupBrand from './PopupBrand';
import './lifecycle-focus.css';

export type Stage={bucket:string;label:string;value:number;definition?:string};
type Edge={from:string;to:string;value:number};
const fmt=(n:number)=>n.toLocaleString('en-IN');
const edgeId=(e:Edge)=>e.from+'>'+e.to;

export function useLifecycleFocus(){
  const [pin,setPin]=useState('');
  const [hover,setHover]=useState('');
  const [anchor,setAnchor]=useState<HTMLElement|null>(null);
  const [expanded,setExpanded]=useState(false);
  function clear(){setHover('');setAnchor(null)}
  useEffect(()=>{
    window.addEventListener('scroll',clear,true);
    window.addEventListener('resize',clear);
    return ()=>{window.removeEventListener('scroll',clear,true);window.removeEventListener('resize',clear)};
  },[]);
  return {pin,setPin,hover,setHover,anchor,setAnchor,clear,expanded,setExpanded};
}

export function flowInteractions(state:ReturnType<typeof useLifecycleFocus>,nodes:Stage[],edges:Edge[],paths:string[][]){
  const {pin,setPin,hover,setHover,setAnchor,clear}=state;
  const byId=new Map(nodes.map(n=>[n.bucket,n]));
  const focus=byId.get(pin);
  const active=focus?.bucket||hover;
  const lit=new Set<string>();
  for(const path of paths){
    const route=path.flatMap((id,i)=>i?[id,path[i-1]+'>'+id]:[id]);
    if(route.includes(active))route.forEach(id=>lit.add(id));
  }
  if(active)lit.add(active);
  function trace(id:string){
    const preview=(e:React.SyntheticEvent<HTMLButtonElement>)=>{setHover(id);setAnchor(e.currentTarget)};
    return {
      'data-muted':!!active&&!lit.has(id),
      'aria-pressed':id===pin,
      onMouseEnter:preview,onMouseLeave:clear,
      onFocus:(e:React.FocusEvent<HTMLButtonElement>)=>{if(e.currentTarget.matches(':focus-visible'))preview(e)},
      onBlur:clear,
      onClick:()=>{clear();setPin(id===pin?'':id)}
    };
  }
  function ribbon(from:string,to:string,color:string,rest=.38){
    const id=from+'>'+to;
    const selected=lit.has(id);
    return {
      onMouseEnter:()=>{setHover(id);setAnchor(null)},onMouseLeave:clear,
      opacity:active?(selected ? .82 : .055):rest,
      stroke:color,strokeWidth:selected?1.6:.45,vectorEffect:'non-scaling-stroke'
    };
  }
  const hovered=byId.get(hover);
  const tip=hovered&&state.anchor&&(!pin||hover===pin)?
    <Contribution node={hovered} anchor={state.anchor} edges={edges} nodes={byId}/>:null;
  return {trace,ribbon,focus,tip};
}

function Contribution({node,anchor,edges,nodes}:{node:Stage;anchor:HTMLElement;edges:Edge[];nodes:Map<string,Stage>}){
  const ref=useRef<HTMLDivElement>(null);
  useLayoutEffect(()=>{
    const el=ref.current!,r=anchor.getBoundingClientRect();
    const right=r.right+14;
    el.style.left=Math.max(10,right+el.offsetWidth<innerWidth-10?right:r.left-el.offsetWidth-14)+'px';
    el.style.top=Math.max(10,Math.min(innerHeight-el.offsetHeight-10,r.top+r.height/2-el.offsetHeight/2))+'px';
  },[anchor,node.bucket]);
  const id=node.bucket;
  const basis=nodes.get(id.includes('_pass:')?id.split(':')[0]:
    ['total','initial_created','no_initial','finalized','lifecycle_pending'].includes(id)?'total':'initial_created')!;
  const percent=basis.value?(100*node.value/basis.value).toFixed(1)+'%':'—';
  return <div ref={ref} className="flowContribution" role="tooltip">
    <strong>{node.label}</strong>
    {node.definition&&<p>{node.definition}</p>}
    <p>{fmt(node.value)} of {fmt(basis.value)} · {basis.label} · {percent}</p>
    {['Incoming','Outgoing'].map((label,i)=>{
      const rows=edges.filter(e=>(i?e.from:e.to)===id);
      return rows.length>0&&<div key={label}><small>{label}</small>
        {rows.map(e=><div key={edgeId(e)}><span>{nodes.get(i?e.to:e.from)?.label}</span><b>{fmt(e.value)}</b></div>)}
      </div>
    })}
  </div>
}

export function FlowCanvas({expanded,close,title,children}:{expanded:boolean;close:()=>void;title:string;children:React.ReactNode}){
  const ref=useRef<HTMLDialogElement>(null);
  useLayoutEffect(()=>{
    if(!expanded)return;
    const el=ref.current!;
    el.showModal();
    return ()=>el.close();
  },[expanded]);
  if(!expanded)return <>{children}</>;
  return <dialog ref={ref} className="flowPresentation" aria-label="Material lifecycle" onCancel={close}>
    <div className="midSankey">
      <div className="flowPresentationTitle"><PopupBrand/><h2>Material lifecycle</h2></div>
      <p>{title}</p>{children}
    </div>
  </dialog>;
}

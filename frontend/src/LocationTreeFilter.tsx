import PopupBrand from './PopupBrand';
import React,{useEffect,useRef,useState,useId,useLayoutEffect} from 'react';
export type Location={id:string;plant_id:string;plant_name:string;sms_id:string;sms_name:string;store_name:string};
function BranchCheck({ids,selected,toggle,label}:{ids:string[];selected:Set<string>;toggle:(ids:string[])=>void;label:string}) {
  const ref=useRef<HTMLInputElement>(null),count=ids.filter(id=>selected.has(id)).length;
  useEffect(()=>{if(ref.current)ref.current.indeterminate=count>0&&count<ids.length},[count,ids.length]);
  return <input ref={ref} type="checkbox" aria-label={label} checked={ids.length>0&&count===ids.length} onChange={()=>toggle(ids)}/>;
}
export default function LocationTreeFilter({locations,selected,onChange,disabled}:{locations:Location[];selected:string[]|null;onChange:(ids:string[]|null)=>void;disabled:boolean}) {
  const treeId=useId();
  const [open,setOpen]=useState(false),[position,setPosition]=useState<React.CSSProperties>({});const root=useRef<HTMLDivElement>(null),trigger=useRef<HTMLButtonElement>(null);
  useLayoutEffect(()=>{if(!open)return;const place=()=>{const r=trigger.current?.getBoundingClientRect();if(!r)return;const width=Math.min(360,window.innerWidth-32),height=Math.min(520,window.innerHeight-16),top=Math.max(8,Math.min(r.bottom+9,window.innerHeight-height-8));setPosition({position:'fixed',left:Math.max(16,Math.min(r.left,window.innerWidth-width-16)),right:'auto',top,width,maxHeight:window.innerHeight-top-8});};place();window.addEventListener('resize',place);return()=>window.removeEventListener('resize',place);},[open]);
  const ids=locations.map(x=>x.id),chosen=new Set(selected===null?ids:selected);
  useEffect(()=>{if(!open)return;const outside=(e:PointerEvent)=>{if(!root.current?.contains(e.target as Node))setOpen(false)};document.addEventListener('pointerdown',outside);return()=>document.removeEventListener('pointerdown',outside)},[open]);
  const toggle=(branch:string[])=>{const next=new Set(chosen),all=branch.every(id=>next.has(id));branch.forEach(id=>all?next.delete(id):next.add(id));onChange(ids.every(id=>next.has(id))?null:[...next])};
  const plants=Array.from(new Map(locations.map(x=>[x.plant_id,x.plant_name])));
  const label=selected===null?'All locations':chosen.size===1?locations.find(x=>chosen.has(x.id))?.store_name||'1 location':`${chosen.size} locations selected`;
  return <div className="executiveLocationPicker" ref={root} onKeyDown={e=>{if(e.key==='Escape'){setOpen(false);trigger.current?.focus()}}}>
    <span className="executiveLocationPickerLabel">Location · Plant / SMS / Store</span><button ref={trigger} type="button" className="executiveLocationTrigger" disabled={disabled} aria-expanded={open} aria-controls={treeId} onClick={()=>setOpen(v=>!v)}><svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5"><rect x="9" y="2" width="6" height="5" rx="1"/><rect x="2" y="17" width="6" height="5" rx="1"/><rect x="16" y="17" width="6" height="5" rx="1"/><path d="M12 7v5H5v5m7-5h7v5"/></svg><span className="executiveLocationName">{label}</span><span aria-hidden="true">⌄</span></button>
    {open&&<div id={treeId} className="executiveLocationPopover" style={position} role="region" aria-label="Select plant, SMS and store locations"><header><div><PopupBrand/><strong>Locations</strong><small>Plant → Steel Melting Shop → Store</small></div><button type="button" onClick={()=>setOpen(false)} aria-label="Close location selector">×</button></header>
      <label className="executiveTreeAll"><BranchCheck ids={ids} selected={chosen} toggle={toggle} label="All locations"/><strong>All locations</strong><small>{ids.length}</small></label>
      <div className="executiveTreeBranches">{plants.map(([plantId,name])=>{const plant=locations.filter(x=>x.plant_id===plantId);const shops=Array.from(new Map(plant.map(x=>[x.sms_id,x.sms_name])));return <details key={plantId} open className="executiveTreePlant"><summary><span aria-hidden="true" className="executiveTreeChevron">›</span><BranchCheck ids={plant.map(x=>x.id)} selected={chosen} toggle={toggle} label={`Select plant ${name}`}/><span>{name}</span><small>{plant.length}</small></summary>
        {shops.map(([smsId,smsName])=>{const stores=plant.filter(x=>x.sms_id===smsId);return <details key={smsId} open className="executiveTreeSms"><summary><span aria-hidden="true" className="executiveTreeChevron">›</span><BranchCheck ids={stores.map(x=>x.id)} selected={chosen} toggle={toggle} label={`Select ${name} / ${smsName}`}/><span>{smsName}</span></summary><div>{stores.map(store=><label className="executiveTreeStore" key={store.id}><input type="checkbox" checked={chosen.has(store.id)} onChange={()=>toggle([store.id])} aria-label={`Select ${name} / ${smsName} / ${store.store_name}`}/><span>{store.store_name}</span></label>)}</div></details>})}
      </details>})}</div>
      <footer><span>{chosen.size} of {ids.length} stores selected</span><button type="button" onClick={()=>onChange(null)}>Select all</button><button type="button" onClick={()=>setOpen(false)}>Done</button></footer>
    </div>}
  </div>;
}

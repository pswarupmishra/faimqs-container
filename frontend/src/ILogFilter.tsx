import React,{useEffect,useRef,useState} from 'react';
import './filterable-table.css';
import PopupBrand from './PopupBrand';

export type Filters = Record<string,string[]|string>;
export const labels:Record<string,string> = {
  mr:'MID', receipt:'Receipt ID', sample:'Sample ID', final_sample:'Final sample',
  sequence:'Resample sequence', action:'Event', disposition:'Disposition status',
  sample_status:'Sample status', changed_at:'Status date and time (IST)', user:'User'
};
export type FilterControls = {
  columnLabels?:Record<string,string>;
  optionsUrl?:string;

  api:string; fetcher:typeof fetch; from:string; to:string; storeIds:string|undefined; dateBasis:string; filters:Filters;
  apply:(key:string,value?:string[]|string)=>void;
};

export function filterRequest(filters:Filters,signal:AbortSignal):RequestInit {
  return {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(filters),signal};
}

export function FilterHeader({column,controls}:{column:string;controls?:FilterControls}) {
  const [anchor,setAnchor] = useState<DOMRect|null>(null);
  const label = controls?.columnLabels?.[column] ?? labels[column];
  const active = !!controls?.filters[column];
  if (!controls) return <th>{label}</th>;
  const content = <><span className="gridHeaderContent">{label}
    <button type="button" className={'gridHeaderFilterButton'+(active?' active':'')}
      aria-label={'Filter '+label+(active?' (active)':'')} aria-haspopup="dialog" aria-expanded={!!anchor}
      onClick={e=>setAnchor(e.currentTarget.getBoundingClientRect())}>
      <svg width="14" height="14" viewBox="0 0 24 24" fill={active?'currentColor':'none'} stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
        <path d="M3 5h18l-7 8v6l-4 2v-8Z"/>
      </svg>{active&&<i/>}
    </button>
  </span>
  {anchor && <FilterMenu controls={controls} column={column} anchor={anchor} close={()=>setAnchor(null)}/>}
  </>;
  return controls.columnLabels ? content : <th scope="col">{content}</th>;
}

type Options = {values:string[]; more:boolean};
function FilterMenu({controls,column,anchor,close}:{
  controls:FilterControls; column:string; anchor:DOMRect; close:()=>void;
}) {
  const {api,fetcher,from,to,storeIds,dateBasis,filters,apply} = controls;
  const initial = filters[column];
  const ref = useRef<HTMLDialogElement>(null);
  const [query,setQuery] = useState(typeof initial==='string'?initial:'');
  const [selected,setSelected] = useState<string[]>(Array.isArray(initial)?initial:[]);
  const [options,setOptions] = useState<Options|null>(null);
  const [failed,setFailed] = useState(false);
  const label = controls?.columnLabels?.[column] ?? labels[column];
  useEffect(()=>{
    const dialog = ref.current!;
    dialog.showModal();
    const bounds = dialog.getBoundingClientRect();
    dialog.style.left = Math.max(8,Math.min(anchor.right-bounds.width,window.innerWidth-bounds.width-8))+'px';
    dialog.style.top = Math.max(8,Math.min(anchor.bottom+6,window.innerHeight-bounds.height-60))+'px';
    return ()=>dialog.close();
  },[]);
  useEffect(()=>{
    const controller = new AbortController();
    setOptions(null);
    setFailed(false);
    const timer = window.setTimeout(async()=>{
      const params = new URLSearchParams({options_for:column,search:query,date_basis:dateBasis});
      if(storeIds!==undefined) params.set('store_ids',storeIds);
      if(from) params.set('date_from',from);
      if(to) params.set('date_to',to);
      try {
        const url = controls.optionsUrl
          ? controls.optionsUrl+'&'+new URLSearchParams({options_for:column,option_search:query})
          : api+'/reports/ilog/filter?'+params;
        const response = await fetcher(url,filterRequest(filters,controller.signal));
        if(!response.ok) throw new Error();
        const result = await response.json();
        if(!controller.signal.aborted) setOptions(result);
      } catch {
        if(!controller.signal.aborted) setFailed(true);
      }
    },200);
    return ()=>{window.clearTimeout(timer);controller.abort()};
  },[api,fetcher,filters,column,query,from,to,storeIds,dateBasis,controls.optionsUrl]);

  const values = options?.values || [];
  const all = !!values.length && values.every(v=>selected.includes(v));
  function toggle(items:string[],checked:boolean) {
    setSelected(old=>checked?[...new Set([...old,...items])]:old.filter(v=>!items.includes(v)));
  }
  const submit = (value?:string[]|string)=>{close();apply(column,value)};
  return <dialog ref={ref} aria-label={'Filter '+label} onCancel={close}
    onClick={e=>{if(e.target===ref.current) close()}}
    style={{position:'fixed',margin:0,padding:0,width:320,maxWidth:'95vw',maxHeight:'95vh',border:0,borderRadius:16,
      fontSize:'calc(0.9rem * var(--user-font-scale,1))',fontWeight:400,textTransform:'none',letterSpacing:'normal',textAlign:'left',boxShadow:'0 12px 42px #00163338'}}>
    <div style={{padding:16,display:'grid',gap:10}}>
      <PopupBrand/>
      <strong>{label}</strong>
      <input autoFocus type="search" aria-label={'Search '+label} value={query}
        placeholder={column==='changed_at'?'YYYY-MM-DD HH:MM:SS · IST':'Search values…'}
        onChange={e=>setQuery(e.target.value)} style={{width:'100%'}}/>
      <div style={{height:200,overflow:'auto'}} aria-live="polite">
        {failed ? <p role="alert">Could not load values. Reopen to retry.</p> :
          !options ? 'Loading values…' : !values.length ? 'No matching values' :
          <>
            <label style={{display:'flex',flexDirection:'row',alignItems:'center',gap:8,padding:5}}>
              <input type="checkbox" style={{width:16,height:16}} checked={all}
                ref={el=>{if(el) el.indeterminate=!all && values.some(v=>selected.includes(v))}}
                onChange={e=>toggle(values,e.target.checked)}/>
              {options.more?'Select first 100':query?'Select all matches':'Select all'}
            </label>
            {values.map(value=><label key={value} style={{display:'flex',flexDirection:'row',alignItems:'center',gap:8,padding:5,cursor:'pointer',overflowWrap:'anywhere',whiteSpace:'normal'}}>
              <input type="checkbox" style={{width:16,height:16}} checked={selected.includes(value)}
                onChange={e=>toggle([value],e.target.checked)}/>{value||'(Blanks)'}
            </label>)}
          </>}
      </div>
      {query && <button disabled={!values.length} onClick={()=>submit(query)}>Filter by all search matches</button>}
      <div style={{display:'flex',gap:6,justifyContent:'space-between'}}>
        <button onClick={()=>submit()}>Clear</button><button onClick={close}>Cancel</button>
        <button className="primary" disabled={!selected.length} onClick={()=>submit(selected)}>Apply ({selected.length})</button>
      </div>
    </div>
  </dialog>;
}

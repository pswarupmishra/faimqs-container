import React,{useEffect,useState} from 'react';
import DateBasis,{useDateBasis} from './DateBasis';
import {GridHeaderFilterContext,HeaderFilters} from './FilterableTable';
import './analysis-report.css';

const columns=['Reference ID','Latest receipt','Supplier','Material','Receipt matches','Numeric attributes','Status','Sampling / MID'];
const metrics=[['mids','Unique MIDs'],['receipts','Receipts'],['samples','Samples'],['approved','Approved samples'],['final','Final-marked samples'],['references','Unique references']];
const initialGrid={sort:1,direction:'desc',size:25,page:1,grid_search:'',headers:{} as HeaderFilters};
function dates(period:string){
  if(period==='all')return {date_from:'',date_to:''};
  const today=new Date(Date.now()+330*60000);
  const date_to=today.toISOString().slice(0,10);
  today.setUTCDate(today.getUTCDate()-Number(period)+1);
  return {date_from:today.toISOString().slice(0,10),date_to};
}
const initialScope=()=>({period:'30',...dates('30'),sample_filter:'all',approval:'all'});
type Scope=ReturnType<typeof initialScope>;
type Report={counts:Record<string,number>;page:number;batches:any[]};

export function useAnalysisReport(api:string,fetcher:typeof fetch,fields:string[],locations:string[]|null,
  filters:{supplier_id:string;material_id:string;search:string}){
  const [basis,setBasis]=useDateBasis('analysis');
  const [scope,setScope]=useState(initialScope);
  const [grid,setGrid]=useState(initialGrid);
  const [data,setData]=useState<Report>({counts:{},page:1,batches:[]});
  const [loading,setLoading]=useState(true),[error,setError]=useState(''),[revision,refresh]=useState(0);
  const [exporting,setExporting]=useState(false),[exportError,setExportError]=useState('');
  const params=new URLSearchParams({reference_fields:fields.join(','),date_basis:basis,
    sample_filter:scope.sample_filter,approval:scope.approval,grid_search:grid.grid_search.trim(),
    headers:JSON.stringify(grid.headers),sort:String(grid.sort),direction:grid.direction,size:String(grid.size)});
  if(locations!==null)params.set('store_ids',locations.join(','));
  if(scope.date_from)params.set('date_from',scope.date_from);
  if(scope.date_to)params.set('date_to',scope.date_to);
  for(const [k,v] of Object.entries(filters))if(v.trim())params.set(k,v.trim());
  const url=api+'/analysis/references?'+params;
  const invalid=!!(scope.date_from&&scope.date_to&&scope.date_from>scope.date_to);
  const page=grid.page;
  const change=(patch:Partial<typeof grid>)=>setGrid(prev=>({...prev,page:1,...patch}));
  const update=(patch:Partial<Scope>)=>{setScope(prev=>({...prev,...patch}));change({})};
  const scopeKey=JSON.stringify([locations,fields,filters,basis]);
  useEffect(()=>{change({})},[scopeKey]);
  useEffect(()=>{
    setExportError('');
    if(invalid){setError('From date must be on or before To date.');setLoading(false);return}
    const abort=new AbortController();
    setLoading(true);setError('');
    const timer=setTimeout(async()=>{
      try{
        const res=await fetcher(url+'&page='+page,{signal:abort.signal});
        const body=await res.json();
        if(!res.ok)throw Error(typeof body.detail==='string'?body.detail:'Unable to load batch references.');
        if(!abort.signal.aborted)setData(body);
      }catch(e){if(!abort.signal.aborted)setError(e instanceof Error?e.message:'Unable to load batch references.')}
      finally{if(!abort.signal.aborted)setLoading(false)}
    },240);
    return ()=>{clearTimeout(timer);abort.abort()};
  },[url,page,revision,invalid,fetcher]);
  async function download(){
    setExporting(true);setExportError('');
    try{
      const response=await fetcher(url+'&export=true');
      if(!response.ok)throw Error();
      const link=document.createElement('a');
      link.href=URL.createObjectURL(await response.blob());link.download='batch-references.csv';link.click();
      setTimeout(()=>URL.revokeObjectURL(link.href),30000);
    }catch{setExportError('Could not download the report. Please retry.')}
    finally{setExporting(false)}
  }
  function reload(){
    if(scope.period!=='custom')update(dates(scope.period));
    change({});refresh(n=>n+1);
  }
  const clear=()=>{setScope(initialScope());setBasis('mr');setGrid(initialGrid)};
  return {grid,change,scope,update,basis,setBasis,clear,loading,error,data,download,exporting,exportError,reload};
}

type State=ReturnType<typeof useAnalysisReport>;
export function AnalysisScope({report:r}:{report:State}){
  const {scope,update}=r;
  return <div className="analysisScope">
    <DateBasis mode="receipt" value={r.basis} onChange={r.setBasis}/>
    <label>Period<select value={scope.period} onChange={e=>{const period=e.target.value;update({period,...(period==='custom'?{}:dates(period))})}}>
      <option value="7">Last 7 days</option><option value="30">Last 30 days</option><option value="90">Last 90 days</option>
      <option value="365">Last 365 days</option><option value="all">All dates</option><option value="custom">Custom</option>
    </select></label>
    <label>From<input type="date" value={scope.date_from} onChange={e=>update({period:'custom',date_from:e.target.value})}/></label>
    <label>To<input type="date" value={scope.date_to} onChange={e=>update({period:'custom',date_to:e.target.value})}/></label>
    <label>Samples<select value={scope.sample_filter} onChange={e=>update({sample_filter:e.target.value})}>
      <option value="all">All samples</option><option value="latest">Latest samples only</option><option value="final">Final-marked samples</option>
    </select></label>
    <label>Lab approval<select value={scope.approval} onChange={e=>update({approval:e.target.value})}>
      <option value="all">All</option><option value="approved">Approved</option><option value="unapproved">Unapproved</option>
    </select></label>
  </div>
}

export function ReferenceGrid({report:r,children}:{report:State;children:React.ReactNode}){
  const {grid,change,data,loading,error}=r;
  const total=data.counts.references??0,pages=Math.max(1,Math.ceil(total/grid.size)),page=data.page;
  const busy=loading||!!error;
  return <div className="dataGrid analysisReport" aria-busy={loading}>
    <dl className="analysisCounts">{metrics.map(([key,name])=><div key={key}><dt>{name}</dt><dd>{busy?'—':data.counts[key]?.toLocaleString()}</dd></div>)}</dl>
    <details className="analysisCountNote"><summary>How references are counted</summary>
      <p>Counts cover every page after filtering. Each reference combines receipts with the same selected fields. Missing fields fall back to the receipt number. The latest matching receipt supplies the displayed status, supplier, material, MID and chart context. Numeric attributes count distinct measured attributes across matching samples.</p>
      <p>All samples includes unsampled receipts when approval is unrestricted. Latest uses the highest receipt sequence per MID across all dates. Approved means laboratory results approved. Final marking is independent and can overlap approval. Chart history uses its own baseline.</p>
    </details>
    <div className="dataGridToolbar">
      <label>Filter<input type="search" placeholder="Filter all references…" value={grid.grid_search} onChange={e=>change({grid_search:e.target.value})}/></label>
      <label>Sort by<select value={grid.sort} onChange={e=>change({sort:Number(e.target.value)})}>{columns.map((name,i)=><option key={name} value={i}>{name}</option>)}</select></label>
      <label>Direction<select value={grid.direction} onChange={e=>change({direction:e.target.value})}><option value="desc">Descending</option><option value="asc">Ascending</option></select></label>
      <label>Rows<select value={grid.size} onChange={e=>change({size:Number(e.target.value)})}>{[10,25,50,100].map(n=><option key={n}>{n}</option>)}</select></label>
      <button type="button" className="dataGridExport" disabled={busy||!total||r.exporting} onClick={r.download}>{r.exporting?'Exporting…':'Download CSV'}</button>
      <span role="status" className="dataGridCount">{loading?'Updating…':error?'Unavailable':total.toLocaleString()+' rows'}</span>
    </div>
    {error&&<p role="alert">{error} <button onClick={r.reload}>Retry</button></p>}
    {r.exportError&&<p role="alert">{r.exportError}</p>}
    <GridHeaderFilterContext.Provider value={{filters:grid.headers,change:headers=>change({headers}),server:true}}>{children}</GridHeaderFilterContext.Provider>
    <div className="dataGridPager">
      <button disabled={busy||page===1} onClick={()=>change({page:1})}>First</button>
      <button disabled={busy||page===1} onClick={()=>change({page:page-1})}>Previous</button>
      <span>Page <b>{busy?'—':page}</b> of <b>{busy?'—':pages.toLocaleString()}</b></span>
      <button disabled={busy||page>=pages} onClick={()=>change({page:page+1})}>Next</button>
      <button disabled={busy||page>=pages} onClick={()=>change({page:pages})}>Last</button>
    </div>
  </div>
}

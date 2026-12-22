import DateBasis,{useDateBasis} from './DateBasis';
import React,{useEffect,useState} from 'react';
import LocationTreeFilter,{Location} from './LocationTreeFilter';
import useLocationSelection from './useLocationSelection';
import './report-scope.css';
export function useReportLocations(page:string,userId:string,api:string,fetcher:any){
 const [locations,setLocations]=useState<Location[]>([]),[busy,setBusy]=useState(true),[error,setError]=useState(''),[attempt,setAttempt]=useState(0);
 const [selected,change]=useLocationSelection(page==='report-tat'||page==='report-tat-summary'?'tat':page,userId,api);
 useEffect(()=>{let active=true;const controller=new AbortController();setBusy(true);setError('');fetcher(api+'/reports/tat/locations',{signal:controller.signal}).then(async(r:Response)=>{if(!r.ok)throw Error('Unable to load report locations');return r.json()}).then((rows:Location[])=>{if(active)setLocations(rows)}).catch((e:Error)=>{if(active)setError(e.message)}).finally(()=>{if(active)setBusy(false)});return()=>{active=false;controller.abort()}},[api,fetcher,attempt]);
 return {locations,selected,change,busy,error,setAttempt};
}

export function useReportScope(page:string,userId:string,api:string,fetcher:any){
 const {locations,selected,change,busy,error,setAttempt}=useReportLocations(page,userId,api,fetcher);
 const [dateBasis,setDateBasis]=useDateBasis(page);
 const key=`faiqms.report.samples:${api}:${userId}:${page}`;
 const [samples,setSamples]=useState(()=>{try{const value=localStorage.getItem(key);return value&&['all','final','latest'].includes(value)?value:'all'}catch{return 'all'}});
 const selectSamples=(value:string)=>{setSamples(value);try{localStorage.setItem(key,value)}catch{}};
 const query=new URLSearchParams({sample_filter:samples,date_basis:dateBasis});if(selected!==null)query.set('store_ids',selected.join(','));
 return {query:query.toString(),controls:<section className="panel reportScope" aria-label="Report location and sample filters"><LocationTreeFilter locations={locations} selected={selected} onChange={change} disabled={busy||!!error}/><DateBasis mode={page==='report-tat'||page==='report-tat-summary'?'lifecycle':'receipt'} value={dateBasis} onChange={setDateBasis}/><label className="reportSamplePicker">Samples<select aria-label="Report samples" value={samples} onChange={e=>selectSamples(e.target.value)}><option value="all">All samples</option><option value="final">Marked final samples</option><option value="latest">Latest samples only</option></select></label><button type="button" onClick={()=>{change(null);setDateBasis('mr');selectSamples('all')}}>Reset report scope</button><p>Latest means all samples on the highest sampling sequence per MR, across all dates. Final means explicitly marked final. Receipt-based reports count matching receipts once; TAT retains full lifecycle validation.</p>{error&&<div role="alert">{error} <button type="button" onClick={()=>setAttempt(n=>n+1)}>Retry locations</button></div>}</section>};
}

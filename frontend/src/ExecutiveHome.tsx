import SampleReconciliation from './SampleReconciliation';
import DateBasis,{dateLabels,useDateBasis} from './DateBasis';
import React, {useEffect, useState} from 'react';
import './executive-home.css';
import ExecutiveMrCard from './ExecutiveResampling';
import LocationTreeFilter from './LocationTreeFilter';
import useLocationSelection from './useLocationSelection';

const CRITICALITY_EVIDENCE_VERSION=1;
const EXECUTIVE_KPI_VERSION=5;

type Location = {id:string; plant_id:string; plant_name:string; sms_id:string; sms_name:string; store_name:string};

export default function ExecutiveHome({api,fetcher,openBaseline,openWorkflow,userId}:{userId:string;api:string;fetcher:typeof fetch;openBaseline:()=>void;openWorkflow?:(id:string)=>Promise<void>}) {
  const [exporting,setExporting]=useState(false);
  const [pdfError,setPdfError]=useState('');
  const [dateBasis,setDateBasis]=useDateBasis('home');
  const [locations,setLocations]=useState<Location[]>([]);
  const [busy,setBusy]=useState(true), [error,setError]=useState('');
  const [selectedLocations,setSelectedLocations]=useLocationSelection('home',userId,api);
  const [search,setSearch]=useState(''), [attempt,setAttempt]=useState(0);
  const [period,setPeriod]=useState('30'), [days,setDays]=useState(30), [customDays,setCustomDays]=useState('30');
  const customValid=/^\d+$/.test(customDays)&&Number(customDays)>=1&&Number(customDays)<=3650;
  const [kpis,setKpis]=useState<Record<string,any>>({}), [kpiBusy,setKpiBusy]=useState(true), [kpiError,setKpiError]=useState(''), [kpiAttempt,setKpiAttempt]=useState(0);
  const [criticality,setCriticality]=useState<Record<string,any>>({}),[criticalityBusy,setCriticalityBusy]=useState(true),[criticalityError,setCriticalityError]=useState('');
  const periodLabel=`Last ${days} ${days===1?'day':'days'}`;
  useEffect(()=>{
    let active=true;
    setBusy(true);setError('');
    fetcher(api+'/dashboard/locations').then(async r=>{
      if(!r.ok)throw new Error('Unable to load configured locations.');
      return r.json();
    }).then(rows=>{if(active)setLocations(rows)})
      .catch(e=>{if(active)setError(e.message)})
      .finally(()=>{if(active)setBusy(false)});
    return()=>{active=false};
  },[api,fetcher,attempt]);
  useEffect(()=>{
    let active=true;
    setKpiBusy(true);setKpiError('');
    const end=new Date(), start=new Date(end);start.setDate(start.getDate()-days+1);
    const date=(d:Date)=>`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
    const loadKpis=async()=>{
      for(let attempt=0;attempt<2;attempt++) {
        try {
          const response=await fetcher(`${api}/dashboard/resampling?v=${EXECUTIVE_KPI_VERSION}&date_from=${date(start)}&date_to=${date(end)}&date_basis=${dateBasis}`,{cache:"no-store"});
          if(response.ok){const body=await response.json();if(body.kpi_version===EXECUTIVE_KPI_VERSION)return body;}
          else if(response.status<500&&response.status!==404)throw new Error('Unable to load location KPIs.');
          if(attempt===1)throw new Error('Updated location KPIs are unavailable. Please retry.');
        } catch(error){if(attempt===1||!(error instanceof TypeError))throw error;}
        await new Promise(resolve=>setTimeout(resolve,1000));
        if(!active)return {locations:{}};
      }
      throw new Error('Unable to load location KPIs.');
    };
    loadKpis()
      .then(body=>{if(active)setKpis(Object.fromEntries(Object.entries(body.locations).map(([id,value])=>[id,{...(value as object),date_from:body.date_from,date_to:body.date_to}])))})
      .catch(e=>{if(active)setKpiError(e.message)})
      .finally(()=>{if(active)setKpiBusy(false)});
    setCriticalityBusy(true);setCriticalityError('');
    const loadCriticality = async () => {
      const url=`${api}/dashboard/criticality?date_from=${date(start)}&date_to=${date(end)}&date_basis=${dateBasis}`;
      for(let attempt=0;attempt<2;attempt++) {
        try {
          const response=await fetcher(url);
          if(response.ok) {
            const body=await response.json();
            if(body.evidence_version===CRITICALITY_EVIDENCE_VERSION)return body;
            if(attempt===0){await new Promise(resolve=>setTimeout(resolve,1000));if(!active)return {locations:{}};continue;}
            throw new Error('Criticality evidence is being updated. Please retry shortly.');
          }
          if(attempt===0&&(response.status===404||response.status>=500)) {
            await new Promise(resolve=>setTimeout(resolve,1000));
            if(!active)return {locations:{}};
            continue;
          }
          throw new Error('Criticality unavailable');
        } catch(error) {
          if(attempt===0&&error instanceof TypeError) {
            await new Promise(resolve=>setTimeout(resolve,1000));
            if(!active)return {locations:{}};
            continue;
          }
          throw error;
        }
      }
      throw new Error('Criticality unavailable');
    };
    loadCriticality()
      .then(body=>{if(active)setCriticality(body.locations)}).catch(e=>{if(active)setCriticalityError(e.message)}).finally(()=>{if(active)setCriticalityBusy(false)});
    return()=>{active=false};
  },[api,fetcher,days,dateBasis,kpiAttempt,CRITICALITY_EVIDENCE_VERSION,EXECUTIVE_KPI_VERSION]);
  const shown=locations.filter(x=>(selectedLocations===null||selectedLocations.includes(x.id))&&`${x.plant_name} ${x.sms_name} ${x.store_name}`.toLowerCase().includes(search.toLowerCase().trim()));
  async function download(){
    setExporting(true);
    setPdfError('');
    try {
      const {downloadOverview}=await import('./overviewPdf');
      await downloadOverview(shown.map(x=>({
        name:x.store_name,site:x.plant_name+' / '+x.sms_name,
        data:kpis[x.id],criticality:criticalityError?null:criticality[x.id]??{},
        period:periodLabel+' · '+dateLabels[dateBasis]
      })));
    }catch{
      setPdfError('Could not create the PDF. Please retry.');
    }finally{setExporting(false)}
  }
  return <div className="executiveHome">
    <section className="executiveIntro">
      <div><span className="executiveEyebrow">LOCATION INTELLIGENCE</span><h2>Your operations, at a glance.</h2><p>One KPI workspace for every plant, steel melting shop and store combination.</p></div>
      <div className="overviewActions">
        <span className="executivePhase"><i/>Executive overview</span>
        <button type="button" className="overviewDownload" onClick={download}
          disabled={exporting||!shown.length||busy||!!error||kpiBusy||!!kpiError||criticalityBusy||!customValid}
          title="Download one A4 page per visible location">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M6 21H4V3h10l5 5v3M14 3v5h5M14 12v8m-4-4 4 4 4-4"/>
          </svg>{exporting?'Preparing PDF…':'Download PDF'}
        </button>
        {pdfError&&<small role="alert">{pdfError}</small>}
      </div>
    </section>
    <section className="executiveLocations" aria-labelledby="location-heading">
      <div className="executiveTools">
        <div><h2 id="location-heading">Location workspaces</h2><p>{busy?'Loading locations…':error?'Location data unavailable':`${shown.length} of ${locations.length} location combinations`}</p></div>
        <div className="executiveFilters">
          <DateBasis value={dateBasis} onChange={setDateBasis}/>
          <label><span>Period</span><select value={period} onChange={e=>{setPeriod(e.target.value);if(e.target.value!=='custom'){setDays(Number(e.target.value));setCustomDays(e.target.value)}}}>
            <option value="7">Last 7 days</option><option value="30">Last 30 days</option><option value="90">Last 90 days</option><option value="365">Last 365 days</option><option value="custom">Last X days…</option>
          </select></label>
          {period==='custom'&&<label className="executiveCustomDays"><span>Number of days</span><input type="number" min="1" max="3650" step="1" value={customDays} aria-invalid={!customValid} aria-describedby={!customValid?'executive-period-error':undefined} onChange={e=>{const value=e.target.value;setCustomDays(value);if(/^\d+$/.test(value)&&Number(value)>=1&&Number(value)<=3650)setDays(Number(value))}}/>{!customValid&&<small id="executive-period-error" role="alert">Enter 1–3650 whole days.</small>}</label>}

          <LocationTreeFilter locations={locations} selected={selectedLocations} onChange={setSelectedLocations} disabled={busy||!!error}/>
          <label><span>Find a location</span><input type="search" placeholder="Search plant, SMS or store" value={search} onChange={e=>setSearch(e.target.value)} disabled={busy||!!error}/></label>
        </div>
      </div>
      <p className="executivePeriodContext" role="status">{periodLabel} · including today · shared across all location KPIs</p>
      {error?<div className="executiveEmpty" role="alert"><p>{error}</p><button onClick={()=>setAttempt(n=>n+1)}>Retry loading locations</button></div>
        :busy?<div className="executiveEmpty" role="status">Loading your location workspaces…</div>
        :shown.length?<div className="executiveLocationGrid">{shown.map(x=><article className="executiveLocationCard" key={x.id} aria-label={`${x.plant_name} / ${x.sms_name} / ${x.store_name}`}>
          <header className="executiveLocationHeader">
            <div className="executiveLocationIdentity"><span className="executiveStoreIcon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5"><path d="m3 9 9-5 9 5v11H3Z"/><path d="M8 20v-7h8v7M3 9h18"/></svg></span><div><p className="executivePlant">{x.plant_name} <span aria-hidden="true">/</span> {x.sms_name}</p><h3>{x.store_name}</h3></div></div>
            <span className="executiveConfigured">Location KPIs</span>
          </header>
          <ExecutiveMrCard drilldown={{dateBasis,api,fetcher,openWorkflow,storeId:x.id,dateFrom:kpis[x.id]?.date_from,dateTo:kpis[x.id]?.date_to,scope:`${x.plant_name} / ${x.sms_name} / ${x.store_name}`,period:periodLabel+" · "+dateLabels[dateBasis]}} openBaseline={openBaseline} criticality={criticality[x.id]} criticalityBusy={criticalityBusy} criticalityError={criticalityError} data={kpis[x.id]} busy={kpiBusy} error={kpiError} scope={`${x.plant_name} / ${x.sms_name} / ${x.store_name}`} period={`${periodLabel} · original receipt date · including today`} retry={()=>setKpiAttempt(n=>n+1)}/>
          <footer className="locationFooter"><div><span className="executivePeriodTag">{periodLabel}</span> All KPIs in this panel apply to <strong>{x.plant_name} / {x.sms_name} / {x.store_name}</strong>.</div>
            <SampleReconciliation scope={x.plant_name+' / '+x.sms_name+' / '+x.store_name}
              period={periodLabel+' · '+dateLabels[dateBasis]} disabled={kpiBusy||!!kpiError||!customValid}
              retry={()=>setKpiAttempt(n=>n+1)} dimensions={kpis[x.id]?.dimensions}/>
          </footer>
        </article>)}</div>
        :<div className="executiveEmpty"><h3>{locations.length?'No matching locations':'No active locations configured'}</h3><p>{locations.length?'Try another plant or search term.':'Add plants, SMS locations and stores in Configuration to populate this overview.'}</p>{(search||selectedLocations!==null)&&<button onClick={()=>{setSearch('');setSelectedLocations(null)}}>Clear filters</button>}</div>}
    </section>
    <p className="executiveFootnote">Each panel represents one active Plant + SMS + Store combination. MRs are selected by {dateLabels[dateBasis]} and counted once across all sampling sequences. Open ⓘ for calculation details and examples.</p>
  </div>;
}

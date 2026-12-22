import FilterableTable from './FilterableTable';
import React, {useEffect,useState} from 'react';
import './alerts-dashboard.css';
import AlertsRuleConfiguration from './AlertsRuleConfiguration';
import AlertsRuleLabels from './AlertsRuleLabels';
type Master={id:string;supplier_code?:string;supplier_name?:string;material_code?:string;material_name?:string;material_description?:string;base_uom?:string};
type Fetcher=(input:RequestInfo|URL,init?:RequestInit)=>Promise<Response>;
type Masters={suppliers:Master[];materials:Master[]};
function errorMessage(error:unknown){return error instanceof Error?error.message:String(error)}
async function alertsJson(fetcher:Fetcher,url:string,description:string,init?:RequestInit){
  const response=await fetcher(url,init);
  const body=await response.json().catch(()=>undefined);
  if(!response.ok){
    const detail=typeof body?.detail==='string'?': '+body.detail:'';
    throw new Error(description+' (HTTP '+response.status+')'+detail);
  }
  if(body===undefined)throw new Error(description+': invalid server response');
  return body;
}
function isMasterList(value:unknown):value is Master[]{
  return Array.isArray(value)&&value.every(row=>row&&typeof row.id==='string');
}
function isRelationshipMap(value:unknown):value is Record<string,Master[]>{
  return !!value&&typeof value==='object'&&!Array.isArray(value)&&Object.values(value).every(isMasterList);
}
function validateEvaluation(body:any,allowEmpty:boolean){
  if(body===null&&allowEmpty)return null;
  if(!body||typeof body.generated_at!=='string'||!body.baseline||typeof body.baseline!=='object'||!Array.isArray(body.checks)||!body.checks.every((check:any)=>check&&Array.isArray(check.violations))){
    throw new Error('Invalid saved rule-check result. Run rule checks again to refresh it.');
  }
  return body as Record<string,any>;
}
export default function AlertsDashboard({api,fetcher,canManage,initialBaseline=false,onBaselineOpened}:{initialBaseline?:boolean;onBaselineOpened?:()=>void;api:string;fetcher:Fetcher;canManage:boolean}){
  const [perspective,setPerspective]=useState<'supplier'|'material'|'configuration'>(initialBaseline?'configuration':'supplier');
  const [search,setSearch]=useState('');
  const [severity,setSeverity]=useState(0);
  const [onlyDeviationPanels,setOnlyDeviationPanels]=useState(true),[onlyDeviationRows,setOnlyDeviationRows]=useState(true);
  const [masters,setMasters]=useState<Masters>({suppliers:[],materials:[]});
  const [mastersLoading,setMastersLoading]=useState(true),[mastersError,setMastersError]=useState('');
  const [reload,setReload]=useState(0);
  useEffect(()=>{let active=true;setMastersLoading(true);setMastersError('');alertsJson(fetcher,api+'/alerts/entities','Unable to load predictive-insights master data').then(body=>{
    if(!body||!isMasterList(body.suppliers)||!isMasterList(body.materials))throw new Error('Invalid supplier or material master response');
    if(active)setMasters(body);
  }).catch(error=>{if(active)setMastersError(errorMessage(error))}).finally(()=>{if(active)setMastersLoading(false)});return()=>{active=false}},[api,fetcher,reload]);
  const [supplierMaterials,setSupplierMaterials]=useState<Record<string,Master[]>>({});
  const [materialsLoading,setMaterialsLoading]=useState(true),[materialsError,setMaterialsError]=useState('');
  useEffect(()=>{let active=true;setMaterialsLoading(true);setMaterialsError('');alertsJson(fetcher,api+'/alerts/supplier-materials','Unable to load supplier ferro alloys').then(rows=>{
    if(!isRelationshipMap(rows))throw new Error('Invalid supplier ferro-alloy response');
    if(active)setSupplierMaterials(rows);
  }).catch(error=>{if(active)setMaterialsError(errorMessage(error))}).finally(()=>{if(active)setMaterialsLoading(false)});return()=>{active=false}},[api,fetcher,reload]);
  const [materialSuppliers,setMaterialSuppliers]=useState<Record<string,Master[]>>({});
  const [suppliersLoading,setSuppliersLoading]=useState(true),[suppliersError,setSuppliersError]=useState('');
  useEffect(()=>{let active=true;setSuppliersLoading(true);setSuppliersError('');alertsJson(fetcher,api+'/alerts/material-suppliers','Unable to load material suppliers').then(rows=>{
    if(!isRelationshipMap(rows))throw new Error('Invalid material-supplier response');
    if(active)setMaterialSuppliers(rows);
  }).catch(error=>{if(active)setSuppliersError(errorMessage(error))}).finally(()=>{if(active)setSuppliersLoading(false)});return()=>{active=false}},[api,fetcher,reload]);
  const [evaluation,setEvaluation]=useState<Record<string,any>|null>(null),[evaluating,setEvaluating]=useState(false),[evaluationError,setEvaluationError]=useState('');
  const runChecks=async()=>{setEvaluating(true);setEvaluationError('');try{
    const body=await alertsJson(fetcher,api+'/alerts/evaluate','Rule evaluation failed',{method:'POST'});
    setEvaluation(validateEvaluation(body,false));
  }catch(error){setEvaluationError(errorMessage(error))}finally{setEvaluating(false)}};
  const [loadingSaved,setLoadingSaved]=useState(true);
  useEffect(()=>{let active=true;setLoadingSaved(true);setEvaluationError('');alertsJson(fetcher,api+'/alerts/evaluations/latest','Unable to load latest saved rule-check run').then(body=>{
    const result=validateEvaluation(body,true);if(active)setEvaluation(result);
  }).catch(error=>{if(active)setEvaluationError(errorMessage(error))}).finally(()=>{if(active)setLoadingSaved(false)});return()=>{active=false}},[api,fetcher,reload]);
  const supplierView=perspective==='supplier';
  const entities=[...(supplierView?masters.suppliers:masters.materials)].sort((a,b)=>(a.supplier_code||a.material_code||'').localeCompare(b.supplier_code||b.material_code||'',undefined,{numeric:true}));
  const hasDeviation=(entityId:string,rowId?:string,level=0)=>(evaluation?.checks||[]).some((c:any)=>(supplierView?c.supplier_id===entityId&&(!rowId||c.material_id===rowId):c.material_id===entityId&&(!rowId||c.supplier_id===rowId))&&c.violations?.some((v:any)=>!level||v.severity===level));
  const panelRows=(id:string)=>{const rows=(supplierView?supplierMaterials:materialSuppliers)[id]||[];return onlyDeviationRows?rows.filter(row=>hasDeviation(id,row.id,severity)):rows};
  const searched=entities.filter(item=>`${item.supplier_code||item.material_code} ${item.supplier_name||item.material_name}`.toLowerCase().includes(search.trim().toLowerCase()));
  const eligible=searched.filter(item=>!onlyDeviationPanels||hasDeviation(item.id));
  const visible=eligible.filter(item=>!severity||hasDeviation(item.id,undefined,severity));
  const severityOptions=[{value:0,name:'All severities'},{value:3,name:'Critical'},{value:2,name:'Warning'},{value:1,name:'Watch'}];
  return <div className="alertsDashboard"><section className="panel alertsDashboardHeading"><span className="eyebrow">QUALITY MONITORING</span><h2>Predictive Insights</h2><p>Review suppliers and ferro alloys in individual panels.</p><div className="configTabs" role="tablist" aria-label="Predictive Insights perspective"><button id="alerts-supplier-tab" type="button" role="tab" aria-selected={supplierView} aria-controls="alerts-panels" className={supplierView?'active':''} onClick={()=>{setPerspective('supplier');setSearch('');}}>Supplier perspective</button><button id="alerts-material-tab" type="button" role="tab" aria-selected={perspective==='material'} aria-controls="alerts-panels" className={perspective==='material'?'active':''} onClick={()=>{setPerspective('material');setSearch('');}}>Material perspective</button><button id="alerts-configuration-tab" type="button" role="tab" aria-selected={perspective==='configuration'} aria-controls="alerts-configuration-panel" className={perspective==='configuration'?'active':''} onClick={()=>setPerspective('configuration')}>Configuration</button></div></section>
  {perspective==='configuration' ? <section role="tabpanel" id="alerts-configuration-panel" aria-labelledby="alerts-configuration-tab" className="panel"><AlertsRuleConfiguration initialBaseline={initialBaseline} onBaselineOpened={onBaselineOpened} api={api} fetcher={fetcher} canManage={canManage}/></section> : <section role="tabpanel" id="alerts-panels" aria-labelledby={supplierView?'alerts-supplier-tab':'alerts-material-tab'}><div className="alertsDashboardTools"><div><h2>{supplierView?'Suppliers':'Ferro alloys'}</h2><p>{visible.length} of {entities.length} {supplierView?'suppliers':'materials'}</p></div><label>Find {supplierView?'supplier':'material'}<input type="search" placeholder="Search by code or name" value={search} onChange={e=>setSearch(e.target.value)}/></label></div>
  {(mastersError||materialsError||suppliersError)&&<div className="panel" role="alert">{[mastersError,materialsError,suppliersError].filter(Boolean).map(error=><p key={error}>{error}</p>)}<button type="button" disabled={evaluating||mastersLoading||materialsLoading||suppliersLoading||loadingSaved} onClick={()=>setReload(n=>n+1)}>Retry loading data</button></div>}
  {<div className="panel alertsRunChecks"><button type="button" className="primary" disabled={evaluating||loadingSaved} onClick={runChecks}>{loadingSaved?'Loading saved results…':evaluating?'Checking elements…':'Run rule checks'}</button><div className="alertsDeviationFilters"><label><input type="checkbox" checked={onlyDeviationPanels} onChange={e=>setOnlyDeviationPanels(e.target.checked)}/>Only show panels with deviations</label><label><input type="checkbox" checked={onlyDeviationRows} onChange={e=>setOnlyDeviationRows(e.target.checked)}/>Only show rows with deviations</label></div><p>Checks the latest eligible result for every supplier–material–element using the saved shared baseline and enabled WE/Nelson rules. Rerun after configuration or laboratory results change.</p>{evaluationError&&<div role="alert"><p>{evaluationError}</p><button type="button" disabled={evaluating||loadingSaved} onClick={()=>setReload(n=>n+1)}>Retry loading saved results</button></div>}{evaluation&&<p role="status">Latest saved run: {new Date(evaluation.generated_at+'Z').toLocaleString()} · {evaluation.baseline.window_type==='ALL'?'All eligible history':`${evaluation.baseline.window_n} ${evaluation.baseline.window_type==='LAST_DAYS'?'days':'samples'}`} · {evaluation.baseline.sample_selection} sample policy · minimum {evaluation.baseline.minimum_samples}. Current observations are excluded from fitting. Run by {evaluation.created_by||'—'}.</p>}</div>}
  <div className="alertsSeveritySummary" role="group" aria-label="Filter panels by severity">{severityOptions.map(option=>{const count=option.value?eligible.filter(item=>hasDeviation(item.id,undefined,option.value)).length:eligible.length;return <button type="button" key={option.value} className={`alertsSeverityCard severity${option.value} ${severity===option.value?'selected':''}`} aria-pressed={severity===option.value} onClick={()=>setSeverity(option.value)} disabled={!evaluation}><span>{option.name}<span aria-hidden="true" className="alertsSeverityDot"/></span><strong>{loadingSaved?'—':count}</strong><small>{supplierView?'Supplier':'Material'} panels {severity===option.value?'· Selected':'· View panels'}</small></button>})}</div><p className="alertsSeverityHint">Counts reflect the current search and panel filter. A panel can contain more than one severity.{severity>0&&` Showing panels with ${severityOptions.find(option=>option.value===severity)?.name.toLowerCase()} deviations.`}</p>
  <div className={`alertsEntityGrid alertsSupplierGrid`}>{visible.map(entity=><section className="panel alertsEntityPanel" key={entity.id} aria-label={`${entity.supplier_code||entity.material_code} ${entity.supplier_name||entity.material_name}`}><div className="alertsEntityIdentity"><span className="alertsEntityIcon" aria-hidden="true">{supplierView?'S':'FA'}</span><div><span className="eyebrow">{entity.supplier_code||entity.material_code}</span><h3>{entity.supplier_name||entity.material_name}</h3></div></div>{supplierView&&<div className="alertsSupplierMaterials">{materialsLoading?<p role="status">Loading ferro alloys…</p>:materialsError?<p role="alert">{materialsError}</p>:<><p className="muted">{panelRows(entity.id).length} of {(supplierMaterials[entity.id]||[]).length} ferro alloys</p><div className="tablewrap"><FilterableTable><thead><tr><th>Ferro alloy</th><th>Element rule violations</th></tr></thead><tbody>{panelRows(entity.id).map(material=><tr key={material.id}><td>{material.material_name}</td><td><AlertsRuleLabels api={api} fetcher={fetcher} baseline={evaluation?.baseline||{}} generatedAt={evaluation?.generated_at||''} context={`${entity.supplier_name} · ${material.material_name}`} loaded={!!evaluation} checks={(evaluation?.checks||[]).filter((c:any)=>c.supplier_id===entity.id&&c.material_id===material.id)}/></td></tr>)}</tbody></FilterableTable></div>{onlyDeviationRows&&!!supplierMaterials[entity.id]?.length&&!panelRows(entity.id).length&&<p className="muted">{evaluation?'No rows with deviations.':'Run rule checks to identify deviations.'}</p>}{!supplierMaterials[entity.id]?.length&&<p>No ferro alloy receipts found for this supplier.</p>}</>}</div>}{!supplierView&&<div className="alertsSupplierMaterials">{suppliersLoading?<p role="status">Loading suppliers…</p>:suppliersError?<p role="alert">{suppliersError}</p>:<><p className="muted">{panelRows(entity.id).length} of {(materialSuppliers[entity.id]||[]).length} suppliers</p><div className="tablewrap"><FilterableTable><thead><tr><th>Supplier name</th><th>Element rule violations</th></tr></thead><tbody>{panelRows(entity.id).map(supplier=><tr key={supplier.id}><td>{supplier.supplier_name}</td><td><AlertsRuleLabels api={api} fetcher={fetcher} baseline={evaluation?.baseline||{}} generatedAt={evaluation?.generated_at||''} context={`${supplier.supplier_name} · ${entity.material_name}`} loaded={!!evaluation} checks={(evaluation?.checks||[]).filter((c:any)=>c.material_id===entity.id&&c.supplier_id===supplier.id)}/></td></tr>)}</tbody></FilterableTable></div>{onlyDeviationRows&&!!materialSuppliers[entity.id]?.length&&!panelRows(entity.id).length&&<p className="muted">{evaluation?'No rows with deviations.':'Run rule checks to identify deviations.'}</p>}{!materialSuppliers[entity.id]?.length&&<p>No supplier receipts found for this ferro alloy.</p>}</>}</div>}</section>)}</div>
  {!visible.length&&<div className="panel empty">{mastersLoading?'Loading suppliers and materials…':mastersError?'Master data could not be loaded. Retry above.':evaluating?'Checking for deviations…':loadingSaved?'Loading latest saved results…':evaluationError&&!evaluation?'Rule-check results could not be retrieved. See the error above.':!evaluation?'No saved results yet. Run rule checks to identify deviations.':entities.length?'No panels match the selected filters.':`No ${supplierView?'suppliers':'ferro alloys'} are available.`}{!mastersLoading&&!mastersError&&entities.length>0&&(onlyDeviationPanels||onlyDeviationRows||severity!==0||search)&&<button type="button" onClick={()=>{setOnlyDeviationPanels(false);setOnlyDeviationRows(false);setSeverity(0);setSearch('')}}>Show all panels and rows</button>}</div>}</section>}</div>;
}

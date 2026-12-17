import React,{useState} from 'react';
import AlertsViolationDetail from './AlertsViolationDetail';
type Obj=Record<string,any>;
export default function AlertsRuleLabels({checks,loaded,baseline,context,generatedAt,api,fetcher}:{checks:Obj[];loaded:boolean;baseline:Obj;context:string;generatedAt:string;api:string;fetcher:(input:RequestInfo|URL,init?:RequestInit)=>Promise<Response>}){
 const [selected,setSelected]=useState<{check:Obj;violation:Obj}|null>(null);
 if(!loaded)return <small>Run rule checks to evaluate elements.</small>;
 if(!checks.length)return <small>No eligible numerical results</small>;
 const violations=checks.filter(c=>c.violations.length);
 const incomplete=checks.filter(c=>!['CLEAR','VIOLATION'].includes(c.status));
 return <div className="alertsRuleLabels">{selected&&<AlertsViolationDetail api={api} fetcher={fetcher} check={selected.check} violation={selected.violation} baseline={baseline} context={context} generatedAt={generatedAt} close={()=>setSelected(null)}/>}{violations.map(c=><div key={c.attribute_id}><b>{c.attribute_code} · {c.attribute_name}</b><div>{c.violations.map((v:Obj)=><button type="button" onClick={()=>setSelected({check:c,violation:v})} aria-label={`Explain ${c.attribute_name} ${v.rule} violation`} key={v.rule} className={`alertsRuleLabel alertsRuleSeverity${v.severity}`} title={`${v.description}\n${['','Watch','Warning','Critical'][v.severity]}\nActual: ${c.observed}; baseline n=${c.baseline_n}, mean=${c.mean}, sigma=${c.sigma}\nReceipt: ${c.receipt_no}\nWindow values: ${v.values.join(', ')}\nZ-scores: ${v.z_scores.map((n:number)=>n.toFixed(3)).join(', ')}`}>{v.rule} · {['','Watch','Warning','Critical'][v.severity]}</button>)}</div></div>)}{!violations.length&&!incomplete.length&&<span className="alertsRuleClear">No violations · latest observations</span>}{incomplete.length>0&&<details><summary>{incomplete.length} element{incomplete.length===1?'':'s'} not evaluated</summary>{incomplete.map(c=><p key={c.attribute_id}><b>{c.attribute_code}</b>: {c.reason}</p>)}</details>}{violations.length>0&&<small>Click a label for its chart, calculation and baseline rules.</small>}</div>;
}

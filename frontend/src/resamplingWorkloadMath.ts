export type Basis='mr'|'activity';
export type MetricValue=number|null;
export type Mid={
 mid:string;receipt_no:string;mid_date:string;latest_receipt_no:string;cycles:number;initial_outcome:string;latest_outcome:string;
 pending_stage:string;extra_tat:number|null;resample_tat:number|null;store_id:string;location:string;
 additional_mrs:number;additional_samples:number;additional_tests:number;lab_approved:number;lab_timed:number;lab_hours:number;
 elements:Record<string,{label:string;count:number}>;
};
export type Row={date:string;supplier_id:string;supplier_name:string;material_id:string;material_name:string;mids:Mid[];counts:Record<string,MetricValue>};
const additive=['additional_mrs','additional_samples','additional_tests','lab_approved','lab_timed','lab_hours'] as const;
export const numericKeys=['total','r0','resampled','rate','r1','r2','r3','r4plus','additional_mrs','additional_samples','additional_tests','pending','workload_pct','avg_extra_tat','tat_n','avg_resample_tat','resample_tat_n','lab_approved','lab_timed','lab_hours'] as const;
export const omittedActivity=new Set(['r0','rate','workload_pct']);
export const groupKey=(r:Row)=>[r.date,r.supplier_id,r.material_id];
const round=(n:number)=>Math.round((n+Number.EPSILON)*100)/100;
const countValue=(data:Record<string,MetricValue>,k:string)=>data[k]??0;

export function aggregateRows(rows:readonly Row[],basis:Basis){
 const counts:Record<string,MetricValue>=Object.fromEntries(numericKeys.map(k=>[k,0]));
 const unique=new Map<string,Mid>(),transitions=new Map<string,{initial:string;latest:string;count:number}>(),stages:Record<string,number>={},elements=new Map<string,{label:string;count:number}>(),locations=new Map<string,{label:string;count:number}>();
 for(const row of rows)for(const m of row.mids){
   unique.set(m.mid,m);
   for(const k of additive)counts[k]=countValue(counts,k)+m[k];
   for(const [id,v] of Object.entries(m.elements)){
     const item=elements.get(id)??{label:v.label,count:0};item.count+=v.count;elements.set(id,item);
   }
   const loc=locations.get(m.store_id)??{label:m.location,count:0};loc.count+=m.additional_tests;locations.set(m.store_id,loc);
 }
 let tatSum=0,extraSum=0;
 for(const m of unique.values()){
   counts.total=countValue(counts,'total')+1;
   const band=m.cycles<4?'r'+m.cycles:'r4plus';counts[band]=countValue(counts,band)+1;
   if(!m.cycles)continue;
   counts.resampled=countValue(counts,'resampled')+1;
   if(m.pending_stage!=='completed'){counts.pending=countValue(counts,'pending')+1;stages[m.pending_stage]=(stages[m.pending_stage]??0)+1}
   const key=JSON.stringify([m.initial_outcome,m.latest_outcome]),t=transitions.get(key)??{initial:m.initial_outcome,latest:m.latest_outcome,count:0};
   t.count++;transitions.set(key,t);
   if(m.extra_tat!==null){extraSum+=m.extra_tat;counts.tat_n=countValue(counts,'tat_n')+1}
   if(m.resample_tat!==null){tatSum+=m.resample_tat;counts.resample_tat_n=countValue(counts,'resample_tat_n')+1}
 }
 counts.avg_extra_tat=counts.tat_n?round(extraSum/counts.tat_n):null;
 counts.avg_resample_tat=counts.resample_tat_n?round(tatSum/counts.resample_tat_n):null;
 counts.lab_hours=round(countValue(counts,'lab_hours'));
 counts.rate=basis==='mr'&&counts.total?round(100*countValue(counts,'resampled')/counts.total):null;
 counts.workload_pct=basis==='mr'&&counts.total?round(100*countValue(counts,'additional_mrs')/counts.total):null;
 if(basis==='activity')counts.r0=null;
 return {counts,unique:[...unique.values()],transitions:[...transitions.values()],stages,elements:[...elements.values()],locations:[...locations.values()],extraSum,tatSum};
}
export function contributing(m:Mid,key:string){
 if(key==='resampled')return m.cycles>0;
 if(key==='r0'||key==='r1'||key==='r2'||key==='r3')return m.cycles===Number(key[1]);
 if(key==='r4plus')return m.cycles>=4;
 if(key==='pending')return m.cycles>0&&m.pending_stage!=='completed';
 if(key==='avg_extra_tat'||key==='tat_n')return m.extra_tat!==null;
 if(key==='avg_resample_tat'||key==='resample_tat_n')return m.resample_tat!==null;
 if(additive.includes(key as typeof additive[number]))return m[key as typeof additive[number]]>0;
 return true;
}
export function worked(row:Row,key:string,basis:Basis){
 const c=row.counts,n=(k:string)=>c[k]??0;
 if(key==='date')return basis==='mr'?row.date+' — original MID receipt date':row.date+' — activity event date';
 if(key==='supplier_name'||key==='material_name')return String(row[key])+' from original receipts';
 if(key==='rate')return c.rate===null?'No eligible receipt cohort':`${n('resampled')} ÷ ${n('total')} × 100 = ${c.rate}%`;
 if(key==='workload_pct')return c.workload_pct===null?'No eligible receipt cohort':`${n('additional_mrs')} ÷ ${n('total')} × 100 = ${c.workload_pct}%`;
 if(key==='total')return basis==='mr'?`${n('r0')} single sequence + ${n('resampled')} resampled = ${n('total')} distinct MIDs`:`${n('total')} distinct MIDs with activity on this day`;
 if(key==='resampled')return `${n('r1')} R1 + ${n('r2')} R2 + ${n('r3')} R3 + ${n('r4plus')} R4+ = ${n('resampled')} MIDs`;
 if(key==='avg_extra_tat'||key==='avg_resample_tat'){
   const ns=key==='avg_extra_tat'?'tat_n':'resample_tat_n';
   const sum=row.mids.reduce((s,m)=>s+((key==='avg_extra_tat'?m.extra_tat:m.resample_tat)??0),0);
   return n(ns)?`${sum.toFixed(2)} recorded hours ÷ ${n(ns)} eligible MIDs = ${c[key]} h`:'No eligible timestamp pairs; not zero hours.';
 }
 if(additive.includes(key as typeof additive[number])){
   const members=row.mids.filter(m=>contributing(m,key));const unit=key==='lab_hours'?'hours':'records';
   const values=members.map(m=>m[key as typeof additive[number]]);const ordinary=(v:number)=>key==='lab_hours'?v.toFixed(2):String(v);
   const shown=values.slice(0,5).map(ordinary),rest=values.slice(5).reduce((a,b)=>a+b,0);
   return members.length?`${shown.join(' + ')}${values.length>5?' + '+ordinary(rest)+' (remaining '+(values.length-5)+' MIDs)':''} = ${c[key]} ${unit} across ${members.length} MID(s)`:`No matching contributions = 0 ${unit}`;
 }
 return `${row.mids.filter(m=>contributing(m,key)).length} matching unique MID(s) out of ${n('total')} = ${c[key]??'N/A'}`;
}

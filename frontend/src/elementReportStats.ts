export interface ElementPoint {
 id:string; sample_id:string; sample_no:string; receipt_no:string; mid:string; sequence:number;
 sample_type:string; sample_status:string; is_final:boolean; supplier:string; supplier_id:string; location:string;
 receipt_date:string|null; sample_date:string|null; date:string; value:string; unit:string|null;
 spec_id:string; version:string; lsl:string|null; usl:string|null; result_status:string;
 evaluation_status:string; disposition:string;
}
export type TimeMode='weekly'|'monthly';
export const dayIST=(date:string|number|Date)=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(date));
export const dateTimeIST=(date:string|null)=>date?new Date(date).toLocaleString('en-IN',{timeZone:'Asia/Kolkata',dateStyle:'medium',timeStyle:'short'}):'—';
export const periodStart=(date:string,mode:TimeMode)=>{
 const day=dayIST(date);
 if(mode==='monthly')return day.slice(0,7)+'-01';
 const d=new Date(day+'T00:00:00Z');d.setUTCDate(d.getUTCDate()-(d.getUTCDay()+6)%7);
 return d.toISOString().slice(0,10);
};
export function boxStats(values:number[]){
 const sorted=[...values].sort((a,b)=>a-b);
 const q=(p:number)=>{const i=(sorted.length-1)*p,a=Math.floor(i);return sorted[a]+(sorted[Math.ceil(i)]-sorted[a])*(i-a)};
 const q1=q(.25),median=q(.5),q3=q(.75),iqr=q3-q1,lo=q1-1.5*iqr,hi=q3+1.5*iqr;
 const inside=sorted.filter(v=>v>=lo&&v<=hi);
 const mean=sorted.reduce((a,b)=>a+b,0)/sorted.length;
 return {q1,median,q3,iqr,lower:inside[0],upper:inside[inside.length-1],min:sorted[0],max:sorted[sorted.length-1],mean,
  sd:sorted.length>1?Math.sqrt(sorted.reduce((sum,v)=>sum+(v-mean)**2,0)/(sorted.length-1)):null,
  count:sorted.length,outliers:sorted.filter(v=>v<lo||v>hi)};
}
export function groupedBoxes(points:ElementPoint[],mode:TimeMode){
 const map=new Map<string,{period:string;version:string;spec_id:string;lsl:string|null;usl:string|null;supplier:string;supplier_id:string;points:ElementPoint[]}>();
 for(const p of points){
  const period=periodStart(p.date,mode),key=JSON.stringify([period,p.supplier_id,p.spec_id,p.lsl,p.usl]);
  if(!map.has(key))map.set(key,{period,version:p.version,spec_id:p.spec_id,lsl:p.lsl,usl:p.usl,supplier:p.supplier,supplier_id:p.supplier_id,points:[]});
  map.get(key)!.points.push(p);
 }
 return [...map.values()].sort((a,b)=>a.period.localeCompare(b.period)||a.supplier.localeCompare(b.supplier)||a.version.localeCompare(b.version)).map(g=>({...g,...boxStats(g.points.map(p=>Number(p.value)))}));
}
export const supplierSeries=(points:ElementPoint[])=>{
 const series=new Map<string,ElementPoint[]>();
 for(const p of points){if(!series.has(p.supplier_id))series.set(p.supplier_id,[]);series.get(p.supplier_id)!.push(p);}
 return [...series.entries()].sort((a,b)=>a[1][0].supplier.localeCompare(b[1][0].supplier));
};

export type TimestampMean={
 date:string;value:number;rows:ElementPoint[];
 lsl:string|null;usl:string|null;specs:{spec_id:string;version:string;lsl:string|null;usl:string|null}[];
};
// The API emits canonical UTC timestamps. Group by the original string rather
// than Date.parse, which discards sub-millisecond precision. Every sample has
// equal weight, and the original records remain available for drill-down.
export function timestampMeans(points:ElementPoint[]):TimestampMean[]{
 const grouped=new Map<string,ElementPoint[]>();
 for(const p of points){if(!grouped.has(p.date))grouped.set(p.date,[]);grouped.get(p.date)!.push(p)}
 return [...grouped.entries()].sort(([a],[b])=>Date.parse(a)-Date.parse(b)||a.localeCompare(b)).map(([date,rows])=>{
  const specs=[...new Map(rows.map(p=>[JSON.stringify([p.spec_id,p.lsl,p.usl]),{spec_id:p.spec_id,version:p.version,lsl:p.lsl,usl:p.usl}])).values()];
  // A continuous limit is defensible only when every underlying observation
  // shares it. Conflicting/missing limits are never averaged or filled.
  const common=(key:'lsl'|'usl')=>rows.every(p=>p[key]===rows[0][key])?rows[0][key]:null;
  return {date,value:rows.reduce((sum,p)=>sum+Number(p.value),0)/rows.length,rows,lsl:common('lsl'),usl:common('usl'),specs};
 });
}

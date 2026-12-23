export type CellValue = string | number;
export type ColumnKind = 'date' | 'text' | 'number';
export type Column<Row> = {key:string; label:string; kind:ColumnKind; value:(row:Row)=>CellValue; format:(value:CellValue)=>string};
export type Operator = 'eq'|'ne'|'gt'|'gte'|'lt'|'lte'|'between'|'contains'|'starts'|'ends';
export type ColumnFilter = {type:'values'; values:CellValue[]} | {type:'rule'; operator:Operator; first:string; second?:string};
export type ColumnFilters = Record<string,ColumnFilter>;
export type GridSort = {key:string; direction:'asc'|'desc'} | null;

export function compareCells(a:CellValue,b:CellValue,kind:ColumnKind):number{
  if(kind==='number'){const av=Number(a),bv=Number(b),af=Number.isFinite(av),bf=Number.isFinite(bv);return af&&bf?av-bv:af?-1:bf?1:0;}
  if(kind==='date')return String(a)<String(b)?-1:String(a)>String(b)?1:0;
  return String(a).localeCompare(String(b),'en-IN',{sensitivity:'base',numeric:true});
}
export function uniqueValues<Row>(rows:readonly Row[],column:Column<Row>):CellValue[]{
  return [...new Set(rows.map(column.value))].sort((a,b)=>compareCells(a,b,column.kind));
}
export function validRule(kind:ColumnKind,operator:Operator,first:string,second?:string):boolean{
  if(!first.trim())return false;
  if(kind==='number'&&(!Number.isFinite(Number(first))||(operator==='between'&&(!second?.trim()||!Number.isFinite(Number(second))))))return false;
  if(kind==='date'&&(!/^\d{4}-\d{2}-\d{2}$/.test(first)||(operator==='between'&&!/^\d{4}-\d{2}-\d{2}$/.test(second??''))))return false;
  if(operator==='between')return !!second?.trim()&&compareCells(first,second,kind)<=0;
  return true;
}
export function matchesCell(value:CellValue,kind:ColumnKind,filter:ColumnFilter):boolean{
  if(filter.type==='values')return filter.values.includes(value);
  const {operator,first,second}=filter;
  if(kind==='number'&&!Number.isFinite(Number(value)))return false;
  if(!validRule(kind,operator,first,second))return false;
  const text=String(value).toLocaleLowerCase('en-IN'),needle=first.trim().toLocaleLowerCase('en-IN');
  if(operator==='contains')return text.includes(needle);
  if(operator==='starts')return text.startsWith(needle);
  if(operator==='ends')return text.endsWith(needle);
  if(kind==='text'&&operator==='eq')return text===needle;
  if(kind==='text'&&operator==='ne')return text!==needle;
  const order=compareCells(value,first,kind);
  switch(operator){
    case 'eq':return order===0;
    case 'ne':return order!==0;
    case 'gt':return order>0;
    case 'gte':return order>=0;
    case 'lt':return order<0;
    case 'lte':return order<=0;
    case 'between':return order>=0&&compareCells(value,second!,kind)<=0;
  }
}
export function visibleRows<Row>(rows:readonly Row[],columns:readonly Column<Row>[],filters:ColumnFilters,sort:GridSort):Row[]{
  const byKey=new Map(columns.map(column=>[column.key,column]));
  const active=Object.entries(filters).flatMap(([key,filter])=>{const column=byKey.get(key);return column?[{column,filter}]:[]});
  // Compile value selections to sets once, so a long supplier list stays fast.
  const predicates=active.map(({column,filter})=>{
    if(filter.type==='values'){const selected=new Set(filter.values);return (row:Row)=>selected.has(column.value(row))}
    return (row:Row)=>matchesCell(column.value(row),column.kind,filter);
  });
  const result=rows.filter(row=>predicates.every(predicate=>predicate(row)));
  const column=sort&&byKey.get(sort.key);
  if(sort&&column)result.sort((a,b)=>(sort.direction==='asc'?1:-1)*compareCells(column.value(a),column.value(b),column.kind));
  return result;
}
export function sumNodeCounts(rows:readonly {counts:Record<string,number>}[],keys:readonly string[]):Record<string,number>{
  const totals=Object.fromEntries(keys.map(key=>[key,0]));
  for(const row of rows)for(const key of keys)totals[key]+=row.counts[key]??0;
  return totals;
}

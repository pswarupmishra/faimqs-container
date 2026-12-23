import React,{createContext,useContext,useEffect,useRef,useState} from 'react';
import './filterable-table.css';
export type HeaderFilters=Record<string,string>;
export const GridHeaderFilterContext=createContext<{server?:boolean;filters:HeaderFilters;change:(filters:HeaderFilters)=>void}|null>(null);
const flatten=(nodes:React.ReactNode):React.ReactElement[]=>React.Children.toArray(nodes).flatMap(node=>React.isValidElement(node)?node.type===React.Fragment?flatten((node.props as any).children):[node]:[]);
export function cellText(node:any):string{
 if(node==null||typeof node==='boolean')return '';
 if(typeof node==='string'||typeof node==='number')return String(node);
 if(Array.isArray(node))return node.map(cellText).join(' ');
 if(React.isValidElement(node)){const p=node.props as any;if(p['data-filter-value']!==undefined)return String(p['data-filter-value']);if(p['aria-label'])return String(p['aria-label']);if(['input','select','textarea'].includes(String(node.type)))return String(p.value??p.defaultValue??(p.checked?'Yes':''));return cellText(p.children);}
 return '';
}
function cells(row:React.ReactElement){const values:string[]=[];flatten((row.props as any).children).forEach(cell=>{const p=cell.props as any;for(let n=0;n<(p.colSpan||1);n++)values.push(cellText(cell));});return values;}
export function matchesHeaderFilter(text:string,query:string){
 const value=query.trim().toLowerCase(),candidate=text.trim().toLowerCase();if(!value)return true;
 const comparison=value.match(/^(>=|<=|>|<|=|!=)\s*(.*)$/);
 if(!comparison)return candidate.includes(value);
 const [,op,operand]=comparison;
 if(op==='=')return candidate===operand;
 if(op==='!=')return candidate!==operand;
 const leading=candidate.match(/^[+-]?(?:\d[\d,]*(?:\.\d+)?|\.\d+)/)?.[0];
 const number=leading===undefined?NaN:Number(leading.replace(/,/g,'')),target=Number(operand.replace(/,/g,''));
 if(!candidate||!operand||!Number.isFinite(number)||!Number.isFinite(target))return false;
 return op==='>'?number>target:op==='<'?number<target:op==='>='?number>=target:number<=target;
}
function matching(rows:React.ReactElement[],filters:HeaderFilters){return rows.map((row,index)=>({row,index,values:cells(row)})).filter(({values})=>Object.entries(filters).every(([column,query])=>(()=>{const [start,span=1]=column.split(':').map(Number);return matchesHeaderFilter(values.slice(start,start+span).join(' '),query)})()));}
// DataGrid uses the same cell extraction before sorting/pagination/export.
export function headerFilteredIndices(node:React.ReactNode,filters:HeaderFilters):number[]|null{
 for(const element of flatten(node)){
  if(element.type===FilterableTable||element.type==='table'){
   const body=flatten((element.props as any).children).find(child=>child.type==='tbody');
   return body?matching(flatten((body.props as any).children),filters).map(item=>item.index):null;
  }
  const found=headerFilteredIndices((element.props as any).children,filters);if(found)return found;
 }
 return null;
}
type Props=React.TableHTMLAttributes<HTMLTableElement>&{onVisibleRowIndices?:(indices:number[])=>void};
export default function FilterableTable({children,onVisibleRowIndices,...props}:Props){
 const external=useContext(GridHeaderFilterContext),[local,setLocal]=useState<HeaderFilters>({}),[opened,setOpened]=useState<string|null>(null);
 const filters=external?.filters||local,change=external?.change||setLocal;
 const sections=flatten(children),body=sections.find(section=>section.type==='tbody'),rows=body?flatten((body.props as any).children):[];
 const visible=external||!Object.values(filters).some(Boolean)?rows.map((row,index)=>({row,index})):matching(rows,filters);
 const signature=visible.map(item=>item.index).join(','),notify=useRef(onVisibleRowIndices);notify.current=onVisibleRowIndices;
 useEffect(()=>{notify.current?.(signature?signature.split(',').map(Number):[])},[signature]);
 const occupied:number[]=[];
 const output=sections.map((section,sectionIndex)=>{
  if(section.type==='thead')return React.cloneElement(section as React.ReactElement<any>,{key:section.key??sectionIndex},flatten((section.props as any).children).map((row,rowIndex)=>{
   let cursor=0;const next=occupied.map(n=>Math.max(0,n-1));
   const headers=flatten((row.props as any).children).map((cell,cellIndex)=>{
    while(occupied[cursor]>0)cursor++;const column=cursor,p=cell.props as any,span=p.colSpan||1;cursor+=span;
    for(let j=column;j<cursor;j++)next[j]=Math.max(next[j]||0,(p.rowSpan||1)-1);
    const filterKey=span>1?`${column}:${span}`:String(column);
    const label=cellText(cell).trim()||`Column ${column+1}`,active=!!filters[filterKey];
    return React.cloneElement(cell as React.ReactElement<any>,{key:cell.key??cellIndex},<><span className="gridHeaderContent">{p.children}<button type="button" className={'gridHeaderFilterButton'+(active?' active':'')} aria-label={`Filter ${label}`} title={active?`${label}: ${filters[filterKey]}`:`Filter ${label}`} aria-expanded={opened===filterKey} onClick={e=>{e.stopPropagation();setOpened(opened===filterKey?null:filterKey)}} onKeyDown={e=>e.stopPropagation()}><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><path d="M3 5h18l-7 8v6l-4 2v-8Z"/></svg>{active&&<i/>}</button></span>{opened===filterKey&&<span className="gridHeaderFilterEditor"><input autoFocus aria-label={`${label} column filter`} placeholder="Contains… or >=10" value={filters[filterKey]||''} onClick={e=>e.stopPropagation()} onChange={e=>change({...filters,[filterKey]:e.target.value})} onKeyDown={e=>{e.stopPropagation();if(e.key==='Escape'||e.key==='Enter')setOpened(null)}}/><button type="button" aria-label={`Clear ${label} filter`} onClick={e=>{e.stopPropagation();const updated={...filters};delete updated[filterKey];change(updated)}}>×</button><small>Text contains · = exact · &gt; / &lt; numbers</small></span>}</>);
   });occupied.splice(0,occupied.length,...next);return React.cloneElement(row as React.ReactElement<any>,{key:row.key??rowIndex},headers);
  }));
  if(section.type==='tbody'&&!external)return React.cloneElement(section as React.ReactElement<any>,{key:section.key??sectionIndex},visible.length?visible.map(item=>item.row):rows.length?<tr><td colSpan={Math.max(1,...rows.map(row=>cells(row).length))} className="gridHeaderNoMatches">No rows match the column filters. <button type="button" onClick={()=>change({})}>Clear column filters</button></td></tr>: (section.props as any).children);
  return React.cloneElement(section,{key:section.key??sectionIndex});
 });
 return <><table {...props}>{output}</table>{Object.values(filters).some(Boolean)&&<div className="gridHeaderFilterStatus"><span>{external?.server?'Column filters apply across all pages.':external?'Column filters applied across all loaded rows.':`${visible.length} of ${rows.length} loaded rows match.`}</span><button type="button" onClick={()=>{change({});setOpened(null)}}>Clear header filters</button></div>}</>;
}

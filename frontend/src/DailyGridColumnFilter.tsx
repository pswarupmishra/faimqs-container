import React,{useEffect,useLayoutEffect,useRef,useState,useId} from 'react';
import {createPortal} from 'react-dom';
import {CellValue,ColumnKind,ColumnFilter,Operator,GridSort,validRule} from './dailyGridFilters';
import './daily-grid-filter.css';

const common:[Operator,string][]=[['eq','Equals'],['ne','Does not equal']];
const operators:Record<ColumnKind,[Operator,string][]>= {
  text:[['contains','Contains'],['starts','Begins with'],['ends','Ends with'],...common],
  number:[...common,['gt','Greater than'],['gte','Greater than or equal'],['lt','Less than'],['lte','Less than or equal'],['between','Between (inclusive)']],
  date:[...common,['gt','After'],['gte','On or after'],['lt','Before'],['lte','On or before'],['between','Between (inclusive)']],
};
type Props={columnKey:string;label:string;kind:ColumnKind;values:CellValue[];format:(value:CellValue)=>string;filter?:ColumnFilter;sort:GridSort;open:boolean;disabled?:boolean;onOpen:()=>void;onClose:()=>void;onApply:(filter:ColumnFilter|null)=>void;onSort:(sort:GridSort)=>void;children:React.ReactNode};

export default function DailyGridColumnFilter(props:Props){
  const {columnKey,label,kind,values,format,filter,sort,open,disabled,onOpen,onClose,onApply,onSort,children}=props;
  const id=useId();const trigger=useRef<HTMLButtonElement>(null);
  const active=!!filter,sorted=sort?.key===columnKey?sort.direction:null;
  return <span className="dailyGridHeaderContent"><span>{children}</span><button ref={trigger} type="button" className={'dailyGridHeaderButton'+(active?' isFiltered':'')+(sorted?' isSorted':'')} disabled={disabled} aria-label={`${label} column menu${active?', filtered':''}${sorted?', sorted '+(sorted==='asc'?'ascending':'descending'):''}`} title={`Filter or sort ${label}`} aria-haspopup="dialog" aria-expanded={open} aria-controls={open?id:undefined} onClick={()=>open?onClose():onOpen()}>
    {active?<svg viewBox="0 0 20 20" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><path d="M3 4h14L12 10v5l-4 2v-7z" fill="currentColor" strokeLinejoin="round"/></svg>:<svg viewBox="0 0 20 20" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={sorted==='asc'?'M10 15V5m-4 4 4-4 4 4':sorted==='desc'?'M10 5v10m-4-4 4 4 4-4':'m5 8 5 5 5-5'}/></svg>}
  </button>{open&&<FilterMenu {...props} id={id} anchor={trigger} closeAndFocus={()=>{onClose();trigger.current?.focus()}}/>}</span>;
}

function FilterMenu({columnKey,label,kind,values,format,filter,sort,onClose,onApply,onSort,id,anchor,closeAndFocus}:Props&{id:string;anchor:React.RefObject<HTMLButtonElement|null>;closeAndFocus:()=>void}){
  const menu=useRef<HTMLDivElement>(null),selectAll=useRef<HTMLInputElement>(null);
  const focusInput=useRef<HTMLInputElement>(null);
  const [position,setPosition]=useState<React.CSSProperties>({visibility:'hidden'});
  const [mode,setMode]=useState<'values'|'rule'>(filter?.type==='rule'?'rule':'values');
  const [selected,setSelected]=useState(()=>new Set<CellValue>(filter?.type==='values'?filter.values:values));
  const [query,setQuery]=useState('');
  const [operator,setOperator]=useState<Operator>(filter?.type==='rule'?filter.operator:operators[kind][0][0]);
  const [first,setFirst]=useState(filter?.type==='rule'?filter.first:'');
  const [second,setSecond]=useState(filter?.type==='rule'?filter.second??'':'');
  const shown=values.filter(value=>format(value).toLocaleLowerCase('en-IN').includes(query.trim().toLocaleLowerCase('en-IN'))||String(value).toLocaleLowerCase('en-IN').includes(query.trim().toLocaleLowerCase('en-IN')));
  const selectedShown=shown.filter(value=>selected.has(value)).length, selectedCount=values.filter(value=>selected.has(value)).length;
  const allShown=shown.length>0&&selectedShown===shown.length;
  useEffect(()=>{if(selectAll.current)selectAll.current.indeterminate=selectedShown>0&&!allShown},[selectedShown,allShown]);
  useLayoutEffect(()=>{
    const place=()=>{const rect=anchor.current?.getBoundingClientRect();if(!rect)return;const width=Math.min(310,window.innerWidth-16),maxHeight=Math.min(500,window.innerHeight-16);const below=window.innerHeight-rect.bottom-8,above=rect.top-8;const top=below>=Math.min(maxHeight,360)?rect.bottom+4:above>=Math.min(maxHeight,360)?Math.max(8,rect.top-(menu.current?.offsetHeight??maxHeight)-4):8;setPosition({visibility:'visible',left:Math.min(Math.max(rect.left,8),window.innerWidth-width-8),top:Math.min(top,Math.max(8,window.innerHeight-Math.min(maxHeight,menu.current?.offsetHeight??maxHeight)-8)),width,maxHeight});};
    place();window.addEventListener('resize',place);window.addEventListener('scroll',place,true);
    return()=>{window.removeEventListener('resize',place);window.removeEventListener('scroll',place,true)};
  },[anchor,mode]);
  useEffect(()=>{focusInput.current?.focus()},[mode]);
  useEffect(()=>{const listener=(e:PointerEvent)=>{if(!menu.current?.contains(e.target as Node)&&!anchor.current?.contains(e.target as Node))onClose()};document.addEventListener('pointerdown',listener);return()=>document.removeEventListener('pointerdown',listener)},[anchor,onClose]);
  const toggle=(list:CellValue[])=>setSelected(previous=>{const next=new Set(previous),all=list.every(value=>next.has(value));list.forEach(value=>all?next.delete(value):next.add(value));return next});
  const apply=()=>{if(mode==='values'){onApply(selectedCount===values.length?null:{type:'values',values:values.filter(value=>selected.has(value))})}else if(validRule(kind,operator,first,second)){onApply({type:'rule',operator,first,second:operator==='between'?second:undefined})}closeAndFocus()};
  const directionLabels=kind==='text'?['A → Z','Z → A']:kind==='date'?['Oldest first','Newest first']:['Smallest first','Largest first'];
  const sortBy=(direction:'asc'|'desc')=>{onSort({key:columnKey,direction});closeAndFocus()};
  return createPortal(<div ref={menu} id={id} style={position} className="dailyGridFilterMenu" role="dialog" aria-label={`${label} filter`} onKeyDown={e=>{if(e.key==='Escape'){e.preventDefault();closeAndFocus()}}}>
    <header><strong>{label}</strong><button type="button" className="dailyGridMenuClose" aria-label="Close column filter" onClick={closeAndFocus}>×</button></header>
    <div className="dailyGridSortActions"><button type="button" aria-pressed={sort?.key===columnKey&&sort.direction==='asc'} onClick={()=>sortBy('asc')}>↑ {directionLabels[0]}</button><button type="button" aria-pressed={sort?.key===columnKey&&sort.direction==='desc'} onClick={()=>sortBy('desc')}>↓ {directionLabels[1]}</button></div>
    <div className="dailyGridFilterModes" role="group" aria-label="Filter type"><button type="button" aria-pressed={mode==='values'} onClick={()=>setMode('values')}>Values</button><button type="button" aria-pressed={mode==='rule'} onClick={()=>setMode('rule')}>{kind==='number'?'Number filter':kind==='date'?'Date filter':'Text filter'}</button></div>
    {mode==='values'?<div className="dailyGridValueSection">
      <input ref={focusInput} type="search" aria-label={`Search ${label} values`} placeholder="Search values" value={query} onChange={e=>setQuery(e.target.value)}/>
      <div className="dailyGridValueActions"><label><input ref={selectAll} type="checkbox" checked={allShown} disabled={!shown.length} onChange={()=>toggle(shown)}/><span>{query?'Select shown':'Select all'}</span></label>{!!query&&<button type="button" onClick={()=>setSelected(new Set(shown))} disabled={!shown.length}>Only shown</button>}</div>
      <div className="dailyGridValueList" role="group" aria-label="Available column values">{shown.length?shown.map(value=><label key={String(value)}><input type="checkbox" checked={selected.has(value)} onChange={()=>toggle([value])}/><span>{format(value)}</span></label>):<p>No matching values</p>}</div>
      <small>{selectedCount} of {values.length} selected</small>
    </div>:<div className="dailyGridRuleSection"><label>Condition<select value={operator} onChange={e=>setOperator(e.target.value as Operator)}>{operators[kind].map(([key,text])=><option value={key} key={key}>{text}</option>)}</select></label><label>{operator==='between'?'From':'Value'}<input ref={focusInput} type={kind==='number'?'number':kind==='date'?'date':'text'} value={first} onChange={e=>setFirst(e.target.value)}/></label>{operator==='between'&&<label>To<input type={kind==='date'?'date':'number'} value={second} onChange={e=>setSecond(e.target.value)}/></label>}</div>}
    <footer><button type="button" disabled={!filter} onClick={()=>{onApply(null);closeAndFocus()}}>Clear filter</button><button type="button" className="dailyGridApply" disabled={mode==='rule'&&!validRule(kind,operator,first,second)} onClick={apply}>Apply</button></footer>
  </div>,document.body);
}

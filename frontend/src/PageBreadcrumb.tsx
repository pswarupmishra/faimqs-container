import React from 'react';
import SidebarIcon from './SidebarIcon';
import './page-breadcrumb.css';

export type BreadcrumbItem={label:string;icon:string;go?:()=>void};
export default function PageBreadcrumb({items}:{items:BreadcrumbItem[]}){
 return <nav className="pageBreadcrumb" aria-label="Breadcrumb"><ol>{items.map((item,index)=><li key={`${index}-${item.label}`}>
  {index>0&&<svg className="pageBreadcrumbSeparator" width="10" height="14" viewBox="0 0 10 14" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m3 3 4 4-4 4"/></svg>}
  {index<items.length-1&&item.go?<button type="button" onClick={item.go}><SidebarIcon name={item.icon}/><span>{item.label}</span></button>:<span className="pageBreadcrumbItem" aria-current={index===items.length-1?'page':undefined}><SidebarIcon name={item.icon}/><span>{item.label}</span></span>}
 </li>)}</ol></nav>;
}

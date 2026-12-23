import React from 'react';
import {reportGroups} from './ReportMenu';
import './page-permissions.css';

type Page={key:string;label:string;children?:Page[]};
export function can(pages:string[],parent:string,child:string){
 return pages.includes(parent)||pages.includes(parent+':'+child);
}
export function navigation(pages:string[]){
 const result=new Set<string>();
 for(const grant of pages){
  const [parent,child]=grant.split(':');
  if(parent==='dashboard'){
   if(!child)['home','summary','dashboard','alerts'].forEach(key=>result.add(key));
   else result.add(child==='overview'?'dashboard':child);
  }else result.add(parent);
 }
 return [...result];
}
export function pageName(pages:Page[],key:string){
 const page=pages.find(p=>p.key===key.split(':')[0]);
 const child=page?.children?.find(c=>c.key===key);
 return child?page!.label+' / '+child.label:page?.label||key;
}
export default function PagePermissions({pages,value,onChange}:{pages:Page[];value:string[];onChange:(v:string[])=>void}){
 return <div className="permissionTree">
  <p>Select a page for full access or expand it to grant individual subpages.</p>
  {pages.map(p=>{
   const children=p.children||[];
   const all=value.includes(p.key);
   const selected=children.filter(c=>all||value.includes(c.key));
   const rest=value.filter(k=>k!==p.key&&!k.startsWith(p.key+':'));
   function toggle(keys:string[],checked:boolean){
    const next=new Set(selected.map(c=>c.key));
    keys.forEach(k=>checked?next.add(k):next.delete(k));
    onChange([...rest,...next]);
   }
   function check(label:string,items:Page[]){
    const count=items.filter(c=>selected.includes(c)).length;
    return <label className="permissionCheck"><input type="checkbox" checked={count===items.length}
     ref={el=>{if(el)el.indeterminate=count>0&&count<items.length}}
     onChange={e=>toggle(items.map(i=>i.key),e.target.checked)}/>{label}</label>
   }
   return <div className="permissionNode" key={p.key}>
    <label className="permissionCheck"><input type="checkbox" checked={all||!!children.length&&selected.length===children.length}
     ref={el=>{if(el)el.indeterminate=selected.length>0&&selected.length<children.length}}
     onChange={e=>onChange(e.target.checked?[...rest,p.key]:rest)}/>{p.label}</label>
    {!!children.length&&<details><summary>{selected.length} / {children.length} subpages</summary>
     {p.key==='report'?reportGroups.map(group=>{
      const items=children.filter(c=>group.items.some(([key])=>'report:'+key===c.key));
      return <section key={group.label}>{check(group.label,items)}
       {items.map(c=><div key={c.key}>{check(c.label,[c])}</div>)}
      </section>
     }):children.map(c=><div key={c.key}>{check(c.label,[c])}</div>)}
    </details>}
   </div>
  })}
 </div>
}

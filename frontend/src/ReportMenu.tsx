import React, {useState} from 'react';
import SidebarIcon from './SidebarIcon';
import './report-menu.css';

export const reportGroups = [
  {label:'Operational Reports', icon:'report', items:[
    ['sample','FA Sample Report'],
    ['pending-jobs','Pending Jobs'],
    ['worklist','Worklist'],
    ['resampling-workload','Resampling Workload'],
  ]},
  {label:'Daily Reports', icon:'tat', items:[
    ['daily','Daily Report'],
    ['calendar','MID Calendar'],
  ]},
  {label:'Performance Summary', icon:'summary', items:[
    ['tat-summary','TAT Summary'],
    ['tat','TAT Report'],
    ['supplier','Supplier Performance'],
    ['lab-performance','Lab Performance Report'],
  ]},
  {label:'Logs', icon:'report', items:[
    ['ilog','iLog'],
    ['mid-lifecycle','MID Lifecycle'],
    ['mid-lifecycle-v2','MID Lifecycle v2'],
  ]},
  {label:'Advanced Analytics', icon:'analysis', items:[
    ['day-review','Day in Review'],
    ['elements','Element Reports'],
    ['self-service','Self Service Reporting'],
  ]},
];

export function reportInfo(section:string) {
  const group = reportGroups.find(g=>g.items.some(([key])=>key===section)) ?? reportGroups[0];
  const [,label] = group.items.find(([key])=>key===section) ?? group.items[0];
  return {group,label};
}

export default function ReportMenu({section,onSelect,allowed}:{allowed:(key:string)=>boolean;section:string;onSelect:(key:string)=>void}) {
  const active = reportInfo(section).group;
  const [open,setOpen] = useState<string|null>(active.label);
  return <nav className="sqiSidebarSubmenu reportMenu" aria-label="Report submenu">
    {reportGroups.map(group=>{
      const links=group.items.filter(([key])=>allowed(key));
      if(!links.length)return null;
      const expanded = open===group.label;
      const id = 'reports-'+group.items[0][0];
      return <div key={id}>
        <button type="button" className="reportGroup" aria-expanded={expanded} aria-controls={id}
          data-current={active===group} onClick={()=>setOpen(expanded?null:group.label)}>
          <span>{group.label}</span>
          <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="m4 2 4 4-4 4"/></svg>
        </button>
        <div id={id} hidden={!expanded} className="reportLinks">
          {links.map(([key,label])=><button type="button" key={key}
            className={section===key?'active':''} aria-current={section===key?'page':undefined}
            onClick={()=>onSelect(key)}>
            <SidebarIcon name={group.icon}/><span>{label}</span>
          </button>)}
        </div>
      </div>;
    })}
  </nav>;
}

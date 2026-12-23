import React,{useState} from 'react';
import {createPortal} from 'react-dom';
import ReportDialog from './ReportDialog';

export type UserSite={id:string;plant_id:string;sms_id:string;plant_name:string;sms_name:string;store_name:string};
export default function UserLocationSelect({locations,value,onChange,username,optional}:{
  locations:UserSite[];value:string[];onChange:(ids:string[])=>void;username?:string;optional?:boolean
}){
  const [draft,setDraft]=useState<string[]|null>(null);
  if(optional)return <span>All locations</span>;
  const chosen=locations.filter(l=>value.includes(l.id));
  function check(label:string,sites:UserSite[]){
    const ids=sites.map(l=>l.id);
    const count=ids.filter(id=>draft?.includes(id)).length;
    return <label style={{display:'flex',alignItems:'center',gap:10,padding:7}}>
      <input type="checkbox" ref={el=>{if(el)el.indeterminate=count>0&&count<ids.length}}
        checked={!!count&&count===ids.length} onChange={()=>setDraft(old=>count===ids.length
          ? (old||[]).filter(id=>!ids.includes(id)) : Array.from(new Set([...(old||[]),...ids])))}/>
      {label}
    </label>
  }
  return <div className="userSite">
    <button type="button" aria-haspopup="dialog" title={chosen.map(l=>[l.plant_name,l.sms_name,l.store_name].join(' / ')).join('\n')}
      onClick={()=>setDraft(chosen.map(l=>l.id))}>{chosen.length?chosen.length+' selected':'Assign locations'}</button>
    {username&&chosen.map(l=><small key={l.id}>{l.plant_name} / {l.sms_name} / {l.store_name}</small>)}
    {draft&&createPortal(<ReportDialog label={'Location access · '+(username||'New user')} onClose={()=>setDraft(null)}>
      <div className="worklistDialogBody">
        <p>Plant and SMS selections include their currently active stores. Save the user to apply changes.</p>
        {check('All available stores',locations)}
        {[...new Set(locations.map(l=>l.plant_id))].map(id=>{
          const plant=locations.filter(l=>l.plant_id===id);
          return <div key={id} style={{paddingLeft:22}}>{check(plant[0].plant_name,plant)}
            {[...new Set(plant.map(l=>l.sms_id))].map(sms=>{
              const shops=plant.filter(l=>l.sms_id===sms);
              return <div key={sms} style={{paddingLeft:22}}>{check(shops[0].sms_name,shops)}
                {shops.map(l=><div key={l.id} style={{paddingLeft:22}}>{check(l.store_name,[l])}</div>)}
              </div>
            })}
          </div>
        })}
        <button type="button" disabled={!draft.length} onClick={()=>{onChange(draft);setDraft(null)}}>Apply ({draft.length})</button>
      </div>
    </ReportDialog>,document.body)}
  </div>
}

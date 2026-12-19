import React,{useEffect,useRef,useState} from 'react';
import PopupBrand from './PopupBrand';
type Preference={size:number;contrast:string};
const defaults:Preference={size:100,contrast:'standard'};
function Gear(){return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m10 3-.5 2.1-2 .9-1.9-.7-2 3.4L5 10.2v2.6l-1.4 1.5 2 3.4 1.9-.7 2 .9.5 2.1h4l.5-2.1 2-.9 1.9.7 2-3.4-1.4-1.5v-2.6l1.4-1.5-2-3.4-1.9.7-2-.9L14 3Z"/><circle cx="12" cy="11.5" r="3"/></svg>}
export default function ReadingControls({userId}:{userId:string}){
 const key=`faiqm-reading:${userId}`;
 const [preference,setPreference]=useState<Preference>(()=>{try{const saved=JSON.parse(localStorage.getItem(key)||'null');return saved&&[100,110,120,130].includes(saved.size)&&['standard','dark','darker'].includes(saved.contrast)?saved:defaults}catch{return defaults}});
 const [open,setOpen]=useState(false),dialog=useRef<HTMLDialogElement>(null),trigger=useRef<HTMLButtonElement>(null);
 useEffect(()=>{document.documentElement.style.setProperty('--user-font-scale',String(preference.size/100));document.documentElement.dataset.readingContrast=preference.contrast;try{localStorage.setItem(key,JSON.stringify(preference))}catch{}return()=>{document.documentElement.style.removeProperty('--user-font-scale');delete document.documentElement.dataset.readingContrast}},[preference,key]);
 useEffect(()=>{if(!open)return;dialog.current?.showModal();const previous=document.body.style.overflow;document.body.style.overflow='hidden';return()=>{document.body.style.overflow=previous}},[open]);
 const close=()=>{dialog.current?.close();setOpen(false);trigger.current?.focus()};
 return <><button ref={trigger} type="button" className="appearanceSettingsTrigger" onClick={()=>setOpen(true)} aria-haspopup="dialog" aria-label="Appearance settings" title="Appearance settings"><Gear/></button>
 {open&&<dialog ref={dialog} className="appearanceSettingsDialog" aria-labelledby="appearance-settings-title" onCancel={e=>{e.preventDefault();close()}} onClick={e=>{if(e.target===dialog.current)close()}}>
  <header><div><PopupBrand/><h2 id="appearance-settings-title">Appearance settings</h2><p>Make the workspace comfortable to read.</p></div><button type="button" autoFocus onClick={close} aria-label="Close appearance settings">×</button></header>
  <div className="appearanceSettingsBody"><section><div><h3>Text size / zoom</h3><p>Scale text throughout the application.</p></div><div className="appearanceZoom" role="group" aria-label="Text zoom"><button type="button" disabled={preference.size===100} onClick={()=>setPreference(p=>({...p,size:p.size-10}))} aria-label="Decrease font size">A−</button><output aria-label="Font size">{preference.size}%</output><button type="button" disabled={preference.size===130} onClick={()=>setPreference(p=>({...p,size:p.size+10}))} aria-label="Increase font size">A+</button></div></section>
  <section><div><h3>Text darkness</h3><p>Choose your preferred text contrast.</p></div><select aria-label="Text darkness" value={preference.contrast} onChange={e=>setPreference(p=>({...p,contrast:e.target.value}))}><option value="standard">Standard</option><option value="dark">Dark</option><option value="darker">Darker</option></select></section>
  <small>Changes apply immediately and are saved for your account in this browser.</small></div>
  <footer><button type="button" onClick={()=>setPreference(defaults)}>Reset to default</button><button type="button" className="primary" onClick={close}>Done</button></footer>
 </dialog>}</>;
}

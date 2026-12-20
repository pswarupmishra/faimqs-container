import React,{createContext,useContext,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import PopupBrand from './PopupBrand';
import './date-basis.css';

export const dateLabels:Record<string,string> = {
  mr:'MR receipt date', sample:'Sample creation date', event:'Event date', legacy:'Receipt date'
};
export const DateUser = createContext('');
export function useDateBasis(page:string, fallback='mr') {
  const user = useContext(DateUser);
  const key = 'faiqm.dateBasis:'+user+':'+page;
  const [saved,setSaved]=useState(()=>{
    try {return sessionStorage.getItem(key)} catch {return null}
  });
  const change=(next:string)=>{
    setSaved(next);
    try {sessionStorage.setItem(key,next)} catch { /* Keep the in-memory choice. */ }
  };
  return [saved && ['mr','sample','event'].includes(saved)?saved:fallback,change] as const;
}

export default function DateBasis({value,onChange,disabled=false,resultEvent=false,mode='lifecycle'}:{
  value:string;onChange:(value:string)=>void;disabled?:boolean;resultEvent?:boolean;mode?:string
}) {
  const dialog=useRef<HTMLDialogElement>(null);
  const [choice,setChoice]=useState(value);
  const family=mode==='lifecycle';
  const log=mode==='ilog';
  const descriptions:Record<string,string>={
    mr:'Use the date of the original material receipt (sequence 0). Later resamples stay with that MR, even when they fall outside the period.',
    sample:mode==='receipt'?'Include receipts with samples created in the period. Sample-level results use the matching sample dates.':family?'Select MRs with at least one sample created in the period. Include the full lifecycle of each matching MR.':
      log?'Select samples created in the period. Include their entire event history and receipt-level actions.':
      'Use the time each sample was created. A resample has its own creation date, even if its MR arrived earlier.',
    event:resultEvent?'Use the time the laboratory result was entered. Each result is dated separately from the receipt and sample.':
      log?'Show only workflow actions recorded during the period. Earlier and later steps are omitted, so a lifecycle may appear incomplete.':
      family?'Select MRs with a workflow action recorded in the period. Include their full lifecycle, even when the MR arrived earlier.':
      'Include receipts with a workflow action in the period. The report shows the current outcome for each matching receipt.'
  };
  return <div className="dateBasisControl">
    <span>Date basis</span>
    <button className="dateBasisTrigger" type="button" title="Choose date basis" aria-haspopup="dialog"
      aria-label={'Date basis · '+dateLabels[value]} onClick={()=>{setChoice(value);dialog.current?.showModal()}}>
      <svg width="17" height="17" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="1.7" fill="none" aria-hidden="true">
        <circle cx="12" cy="12" r="3.3"/>
        <path strokeLinejoin="round" d="M10 2h4l.6 2.2 1.6.7 2-1.1 2 2-1.1 2 .7 1.6L22 10v4l-2.2.6-.7 1.6 1.1 2-2 2-2-1.1-1.6.7L14 22h-4l-.6-2.2-1.6-.7-2 1.1-2-2 1.1-2-.7-1.6L2 14v-4l2.2-.6.7-1.6-1.1-2 2-2 2 1.1 1.6-.7Z"/>
      </svg>{dateLabels[value]}
    </button>
    {createPortal(<dialog ref={dialog} className="dateBasisDialog" aria-label="Choose date basis">
      <PopupBrand/><h2>Date basis</h2>
      <p>{mode==='baseline'?'The selected timestamp orders observations and defines the N days before the observation being evaluated. Save the baseline rules to use this setting.':mode==='defaults'?'Save the configuration to set the default for new SQI analyses.':'Choose which date determines what falls inside the selected period.'}</p>
      {['mr','sample','event'].map(key=><button type="button" key={key} disabled={disabled} className="dateBasisOption"
        aria-pressed={choice===key} onClick={()=>setChoice(key)}>
        <span><strong>{dateLabels[key]}</strong><small>{descriptions[key]}</small></span>
        {choice===key && <b aria-hidden="true">✓</b>}
      </button>)}
      <footer><button type="button" onClick={()=>dialog.current?.close()}>{disabled?'Close':'Cancel'}</button>
      {!disabled&&<button type="button" className="primary" onClick={()=>{dialog.current?.close();if(choice!==value)onChange(choice)}}>Apply</button>}</footer>
    </dialog>,document.body)}
  </div>;
}

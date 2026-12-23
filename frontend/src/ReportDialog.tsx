import React,{useEffect,useRef} from 'react';
import PopupBrand from './PopupBrand';
import './worklist-report.css';

export default function Modal({label,onClose,children}:{label:string;onClose:()=>void;children:React.ReactNode}){
 const ref=useRef<HTMLDialogElement>(null);
 useEffect(()=>{const el=ref.current;el?.showModal();return()=>el?.close()},[]);
 return <dialog ref={ref} className="worklistDialog" aria-label={label} onCancel={e=>{e.preventDefault();onClose()}} onClick={e=>{if(e.target===ref.current)onClose()}}>
  <header><div><PopupBrand/><h3>{label}</h3></div><button type="button" autoFocus aria-label="Close dialog" onClick={onClose}>×</button></header>{children}
 </dialog>;
}

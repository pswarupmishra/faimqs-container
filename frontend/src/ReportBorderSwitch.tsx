import React from 'react';
import './report-border-switch.css';

export type BorderMode = 'standard' | 'grid' | 'dividers';

type Props = {
  borderMode: BorderMode;
  setBorderMode: (mode: BorderMode) => void;
  group: string;
};

export default function ReportBorderSwitch({borderMode,setBorderMode,group}:Props) {
  const borderModes = [
    ['standard','Standard table'],
    ['grid',`Full grid with ${group} dividers`],
    ['dividers',`${group} dividers only`],
  ] as const;
  return <div className="reportBorderSwitch" role="group" aria-label="Table borders">
  {borderModes.map(([mode,label])=>
    <button key={label} type="button" aria-label={label} title={label}
      aria-pressed={borderMode===mode} onClick={()=>setBorderMode(mode)}>
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        strokeWidth="1.5" strokeLinejoin="round" aria-hidden="true">
        {mode==='dividers' ? <>
          <path d="M4 5h.1M12 5h.1M20 5h.1M4 12h.1M12 12h.1M20 12h.1" strokeLinecap="round" strokeWidth="2.6" opacity=".5"/>
          <path d="M3 19h18" strokeWidth="3.5" strokeLinecap="round"/>
        </> : <>
        <rect x="2.5" y="3.5" width="19" height="17" rx="2.5"/>
        <path d="M3 9h18M3 14.5h18" opacity={mode==='grid'?1:0.45}/>
        {mode==='grid' && <><path d="M9 4v16M15 4v16"/><path d="M3 14.5h18" strokeWidth="2.5"/></>}
        </>}
      </svg>
    </button>)}
</div>;
}

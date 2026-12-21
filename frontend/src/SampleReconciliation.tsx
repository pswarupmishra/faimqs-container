import React,{useRef} from 'react';
import PopupBrand from './PopupBrand';

type Counts=Record<string,number>;
type Row=[string,number,number];
type Props={retry:()=>void;scope:string;period:string;disabled:boolean;dimensions?:{
  samples?:Counts;sample_mids?:Counts;lifecycle?:Counts
}};
const fmt=(value:number)=>value.toLocaleString('en-IN');

function ReconciliationTable({title,rows,total}:{title:string;rows:Row[];total:Row}){
  const row=([label,samples,mids]:Row)=><tr key={label}>
    <th scope="row">{label}</th><td>{fmt(samples)}</td><td>{fmt(mids)}</td>
  </tr>;
  return <table>
    <caption>{title}</caption>
    <thead><tr><th scope="col">Category</th><th scope="col">Samples</th><th scope="col">Unique MIDs</th></tr></thead>
    <tbody>{rows.map(row)}</tbody><tfoot>{row(total)}</tfoot>
  </table>;
}

export default function SampleReconciliation({retry,scope,period,dimensions,disabled}:Props){
  const dialog=useRef<HTMLDialogElement>(null);
  const {samples:s={},sample_mids:m={},lifecycle:l={}}=dimensions??{};
  const count=(label:string,key:string):Row=>[label,s[key]??0,m[key]??0];
  const total=count('All samples','total');
  const types=[count('Initial','type_INITIAL'),count('Retest','type_RETEST'),count('Confirmatory','type_CONFIRMATORY')];
  if(s.type_OTHER)types.push(count('Other','type_OTHER'));
  const sankey:Row[]=[
    ['Awaiting initial sampling (Blocked)',s.no_initial??0,l.no_initial??0],
    ['Received · Single pass',s.single_pass??0,l.single_pass??0],
    ['Received · Multi pass',s.multi_pass??0,l.multi_pass??0]
  ];
  const samples=sankey.reduce((sum,row)=>sum+row[1],0);
  const identities=sankey.reduce((sum,row)=>sum+row[2],0);
  const valid=samples===(s.total??0) && identities===(l.total??0)
    && Object.entries(s).every(([key,value])=>!value ||
      !/^(type_|approved_|unapproved_|total$)/.test(key) || (m[key]>0 && m[key]<=value));
  const received=sankey[1][2]+sankey[2][2];
  return <>
    <button type="button" className="reconcileLink" aria-haspopup="dialog" disabled={disabled}
      onClick={()=>dialog.current?.showModal()}>View reconciliation <span aria-hidden="true">↗</span></button>
    <dialog className="sampleReconciliation" aria-label="Sample reconciliation"
      ref={dialog} onClick={e=>{if(e.target===dialog.current)dialog.current.close()}}>
      <div className="reconcileBody">
        <div className="reconcileTop"><PopupBrand/><button type="button" aria-label="Close reconciliation"
          onClick={()=>dialog.current?.close()}>×</button></div>
        <h2>Sample reconciliation</h2>
        <p>{scope}<br/>{period}</p>
        {disabled?<p role="status">Reconciliation unavailable while the report refreshes.</p>:!valid?
          <p role="alert">The sample and MID counts are incomplete or inconsistent. <button type="button" onClick={retry}>Refresh counts</button></p>:<>
        <p>Each MID counts once per row. A MID can appear in several rows, so the totals count distinct MIDs across the group.</p>
        <ReconciliationTable title="1. Sample type reconciliation" rows={types} total={total}/>
        <ReconciliationTable title="2. Approval and final marking reconciliation" rows={[
          count('Approved · Final','approved_final'),count('Approved · Not final','approved_not_final'),
          count('Unapproved · Final','unapproved_final'),count('Unapproved · Not final','unapproved_not_final')
        ]} total={total}/>
        <ReconciliationTable title="3. Reconciliation with Sankey" rows={sankey}
          total={['All MIDs in scope',samples,identities]}/>
        <p>Received subtotal: {fmt(received)} unique MIDs across single and multi pass.
          {' '}The sample counts already include {fmt((s.type_RETEST??0)+(s.type_CONFIRMATORY??0))} retest and confirmatory samples
          across {fmt(m.additional??0)} unique MIDs.</p>
        </>}
      </div>
    </dialog>
  </>;
}

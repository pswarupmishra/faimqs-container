import React from 'react';
import './mid-lifecycle-principle.css';

const phases = [
  {name:'Receipt and sampling', start:1, steps:['Receipt created','Submitted for sampling','Sample created','Sample collected','Sent to laboratory']},
  {name:'Laboratory', start:6, steps:['Received at laboratory','Testing started','Results saved','Results submitted','Results approved']},
];

export default function MidLifecyclePrinciple(){
  return <figure className="midPrinciple" aria-labelledby="midPrincipleTitle">
    <figcaption>
      <strong id="midPrincipleTitle">MID lifecycle</strong>
      <p>One material ID (MID) connects the original receipt to every sample, test result and quality decision. Resampling adds a new receipt and sampling sequence under the same MID.</p>
    </figcaption>
    <div className="midPrinciplePath">
      {phases.map(({name,start,steps})=><section key={name}>
        <strong>{name}</strong>
        <ol start={start}>{steps.map((step,i)=><li key={step}>
          <b aria-hidden="true">{start+i}</b>{step}
        </li>)}</ol>
      </section>)}
      <section>
        <strong>Completion</strong>
        <div className="midCheckpoint"><b>11</b>Quality disposition</div>
        <div className="midJoin">AND</div>
        <div className="midCheckpoint"><b>✓</b>Sample marked final</div>
        <div className="midComplete">↓ &nbsp; Lifecycle complete</div>
      </section>
    </div>
    <p>After results approval, the latest sample can be marked final before or after the quality decision. Both are required. Accepted, accepted with deviation, conditionally accepted and rejected are terminal decisions. A hold keeps the MID open.</p>
  </figure>;
}

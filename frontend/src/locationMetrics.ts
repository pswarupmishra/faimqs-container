import {midDisposition} from './midDisposition';
type Data=Record<string,any>;
type Metric={title:string;value:number|null;unit?:string;formula:string;example:string;basis:string;detail?:string};
export function locationMetrics(data?:Data){
  const d=data||{}, dim=d.dimensions||{}, w=dim.workflow||{}, q=dim.quality||{}, r=dim.release||{}, s=dim.samples||{}, t=dim.tests||{}, c=dim.coverage||{}, tat=dim.tat||{};
  const latest='Counts distinct original MRs using their latest sampling sequence at this location. Includes current resampling status; counts each MR once.';
  const qualityBasis='One count per MID using the latest receipt with a sample. An unsampled resample retains the previous decision. The recorded disposition must match the sampled receipt status.';
  const sampleBasis='Counts individual sample records across the full sampling history of MRs received in the selected period. This is workload, not a count of MRs.';
  const testBasis='Counts sample × specification-attribute result records across all sequences in this receipt cohort. Historical evaluations use their locked receipt specification.';
  const resampleBasis='Uses complete chronological receipt-sequence chains for MRs originally received in this period. Each material identity is one batch; initial sampling is not a resample.';
  const coverageBasis='Counts distinct entities represented in this location’s receipt cohort and associated sampling history. This does not count all configuration masters.';
  const timingBasis='Uses only complete lifecycles: every receipt sequence must have approved samples and a matching terminal disposition, with valid timestamps. Includes resampling and waits between sequences. On-hold and unfinished chains are excluded.';
  const metric=(title:string,value:number|null,formula:string,example:string,basis=latest,unit='',detail=''):Metric=>({title,value,formula,example,basis,unit,detail});
  const count=Number(d.mr_count||0);
  const mr=metric('Number of MRs',count,'Count distinct material identities with an original receipt (sequence 0) in this location and receipt-date period.','100 original MRs plus 7 resampling records = 100 MRs.','Counts original ferro-alloy material receipts once, regardless of current quality status. Resampling records are excluded.');
  const initialCreated=metric('Initial samples created',d.initial_samples_created??null,'Count sample records marked INITIAL on the original receipt (sampling sequence 0). Resamples and confirmatory samples are excluded.','10 original MRs: 8 have one initial sample each; 2 await creation. Initial samples created = 8. Later resampling does not change this count.','Original receipts within the selected period and location; count actual initial sample records, regardless of their current test status.');
  const pending=metric('Pending initial samples',d.pending_initial_sampling_count??null,'Count original receipts (sampling sequence 0) with status PENDING_SAMPLING or SAMPLING_IN_PROGRESS. Resampling sequences are excluded.','3 original MRs awaiting sample creation + 2 with initial sampling in progress = 5 pending initial samples. A pending resample is excluded.','Original receipts within the selected period and location. Sampling remains pending until laboratory dispatch; draft receipts are excluded.');
  const groups:Array<{title:string;items:Metric[]}>= [
    {title:'Workflow',items:[
      metric('Draft',w.DRAFT||0,'Count latest status DRAFT.','3 MRs not yet submitted for sampling = 3 drafts.'),
      metric('Awaiting sample',w.PENDING_SAMPLING||0,'Count latest status PENDING_SAMPLING.','5 MRs submitted, but no sample created = 5.'),
      metric('Sampling in progress',w.SAMPLING_IN_PROGRESS||0,'Count latest status SAMPLING_IN_PROGRESS.','4 MRs with samples being created/collected before dispatch = 4.'),
      metric('Lab pending',(w.SAMPLE_SENT_TO_LAB||0)+(w.LAB_IN_PROGRESS||0)+(w.RESULTS_AVAILABLE||0),'Count latest statuses SAMPLE_SENT_TO_LAB, LAB_IN_PROGRESS or RESULTS_AVAILABLE.','2 dispatched + 3 under testing + 1 with submitted results = 6.'),
      metric('Quality review',w.UNDER_REVIEW||0,'Count latest status UNDER_REVIEW.','7 MRs with approved lab results awaiting disposition = 7.'),
      metric('On hold',w.ON_HOLD||0,'Count latest status ON_HOLD.','2 MRs assigned an on-hold disposition = 2.') ]},
    {title:'Quality & release',items:[
      metric('Accepted',q.ACCEPTED||0,'Count the matching disposition ACCEPTED.','8 latest MRs accepted without deviation = 8.',qualityBasis),
      metric('With deviation',q.ACCEPTED_WITH_DEVIATION||0,'Count the matching disposition ACCEPTED_WITH_DEVIATION.','3 latest MRs accepted under a deviation = 3.',qualityBasis),
      metric('Conditional',q.CONDITIONALLY_ACCEPTED||0,'Count the matching disposition CONDITIONALLY_ACCEPTED.','2 latest MRs conditionally accepted = 2.',qualityBasis),
      metric('Rejected',q.REJECTED||0,'Count the matching disposition REJECTED.','4 latest rejected MR decisions = 4.',qualityBasis),
      metric('Released',r.RELEASED||0,'Count latest release_state RELEASED.','8 accepted + 3 with deviation + 2 conditional, all released = 13. Release state is read directly from the database.'),
      metric('Blocked',r.BLOCKED||0,'Count latest release_state BLOCKED.','5 pending workflow MRs and 2 on hold with blocked release state = 7.') ]},
    {title:'Resampling',items:[
      metric('Resampled MRs',d.resampled_batches||0,'Count MRs with at least one additional receipt sequence.','12 original MRs require resampling = 12.',resampleBasis),
      metric('Repeat resampling',d.repeat_batches||0,'Count MRs with two or more additional receipt sequences.','Of 12 resampled MRs, 3 require a second resample = 3.',resampleBasis),
      metric('Resampling rate',d.resampling_rate??null,'Resampled MRs ÷ eligible original MR chains × 100.','12 ÷ 100 × 100 = 12%.',resampleBasis,'%',`${d.resampled_batches||0} ÷ ${d.cohort_batches||0} eligible original chains.`),
      metric('Repeat rate',d.repeat_rate??null,'Repeatedly resampled MRs ÷ resampled MRs × 100.','3 repeatedly resampled ÷ 12 resampled × 100 = 25%.',resampleBasis,'%',`${d.repeat_batches||0} ÷ ${d.resampled_batches||0} resampled MRs.`),
      metric('Resamples / affected MR',d.avg_cycles??null,'Total additional receipt sequences ÷ resampled MRs.','1 + 2 + 3 resamples across 3 MRs = 2 resamples per affected MR.',resampleBasis,'×',`${d.resample_cycles||0} additional sequences ÷ ${d.resampled_batches||0} resampled MRs.`),
      metric('Acceptance after resampling',d.acceptance_rate??null,'Accepted resampled MRs ÷ resolved resampled MRs × 100. Includes deviation and conditional acceptance.','6 accepted + 2 with deviation out of 10 resolved resampled MRs = 80%. Pending outcomes are excluded.',resampleBasis+' Resolved requires approved latest samples and a matching terminal disposition.','%',`${d.accepted_resampled||0} accepted ÷ ${d.resolved_resampled||0} resolved. ${d.outcomes?.pending||0} pending/unverified.`) ]},
    {title:'Samples',items:[
      metric('All samples',s.total||0,'Count all sample records attached to the selected MR cohort.','100 initial samples + 10 resample samples = 110 samples.',sampleBasis),
      metric('Initial samples',s.type_INITIAL||0,'Count sample_type INITIAL.','95 records explicitly marked INITIAL = 95.',sampleBasis),
      metric('Retest samples',s.type_RETEST||0,'Count sample_type RETEST.','12 RETEST records = 12.',sampleBasis),
      metric('Confirmatory samples',s.type_CONFIRMATORY||0,'Count sample_type CONFIRMATORY.','3 CONFIRMATORY records = 3.',sampleBasis),
      metric('Approved samples',s.RESULTS_APPROVED||0,'Count sample_status RESULTS_APPROVED.','98 of 110 sample records have approved results = 98.',sampleBasis),
      metric('Final-flagged samples',s.final||0,'Count sample records with is_final = true.','15 samples explicitly marked final = 15; released samples without that flag are excluded.',sampleBasis) ]},
    {title:'Coverage & testing',items:[
      metric('Suppliers',c.suppliers||0,'Count distinct supplier IDs on original MRs.','100 MRs from 8 unique suppliers = 8.',coverageBasis),
      metric('Materials',c.materials||0,'Count distinct material IDs on original MRs.','MRs containing 5 different ferro alloys = 5.',coverageBasis),
      metric('Specification versions',c.specifications||0,'Count distinct locked specification IDs across all receipt sequences.','Two materials each using V1 and V2 = 4 distinct specification records.',coverageBasis),
      metric('Test attributes',c.attributes||0,'Count distinct quality attribute IDs with recorded results.','Silicon tested on 100 samples plus Carbon on 80 = 2 attributes.',coverageBasis),
      metric('Recorded results',t.total||0,'Count all stored sample × specification-attribute result records.','10 samples with 5 recorded attributes each = 50 results.',testBasis),
      metric('Approved result pass rate',t.pass_rate??null,'Approved PASS results ÷ approved (PASS + FAIL) results × 100.','90 approved PASS + 10 approved FAIL = 90% pass rate. Draft/submitted results excluded.',testBasis,'%',`${t.PASS||0} PASS and ${t.FAIL||0} FAIL approved result records.`) ]},
    {title:'Results & turnaround',items:[
      metric('Approved passes',t.PASS||0,'Count result_status APPROVED with evaluation_status PASS.','80 approved passing element results = 80.',testBasis),
      metric('Approved failures',t.FAIL||0,'Count result_status APPROVED with evaluation_status FAIL.','5 approved failing element results across 2 MRs = 5 results, not 5 MRs.',testBasis),
      metric('Unapproved results',t.unapproved||0,'Count recorded results whose result_status is not APPROVED.','10 draft + 5 submitted result rows = 15 unapproved.',testBasis),
      metric('Completed lifecycles',tat.count||0,'Count complete sampling chains eligible for end-to-end TAT.','8 fully approved and dispositioned chains; 2 still pending = 8 eligible lifecycles.',timingBasis),
      metric('Average TAT',tat.avg_hours??null,'Average (latest terminal disposition time − initial receipt time) in hours.','Completed durations 12, 18 and 30 hours: (12 + 18 + 30) ÷ 3 = 20 hours.',timingBasis,' h',`${tat.count||0} complete lifecycles included.`),
      metric('P90 TAT',tat.p90_hours??null,'90th percentile of completed lifecycle hours, using linear interpolation at (n − 1) × 0.9.','Sorted durations 10, 20, 30 hours: position 1.8 gives 20 + 0.8 × (30 − 20) = 28 hours.',timingBasis,' h',`${tat.count||0} complete lifecycles included.`) ]}
  ];
  const mids=midDisposition(dim.lifecycle?.marking_links);
  const final=dim.final_dispositions||{flagged:0,eligible:0,pending:0,superseded:0,counts:{}};
  const finalSegments=[{key:'ACCEPTED',label:'Accepted',color:'#7ba992'},{key:'ACCEPTED_WITH_DEVIATION',label:'With deviation',color:'#c2a364'},{key:'CONDITIONALLY_ACCEPTED',label:'Conditional',color:'#a79ac3'},{key:'REJECTED',label:'Rejected',color:'#cb8b95'}];
  const finalHelp=metric('Final quality disposition',final.eligible,'Count only explicitly final-flagged, approved samples on the latest receipt sequence with a matching terminal disposition. Segment count ÷ eligible final samples × 100.','Of 10 final-flagged approved samples: 6 accepted, 2 accepted with deviation, 1 conditional and 1 rejected. The chart shows 60%, 20%, 10% and 10%. An accepted sample without the final flag is excluded.','This chart uses sample counts, not MR counts. Only samples with is_final = true qualify. Approval and a matching receipt disposition are required; neither release status nor a final flag alone establishes the decision.', '',`${final.flagged} final-flagged samples in the cohort; ${final.eligible} eligible for this chart; ${final.pending} awaiting a verified terminal disposition or approval; ${final.superseded} on superseded sequences excluded. The denominator contains only the eligible final samples, not all samples or all MRs.`);
  const completedLifecycle=metric('Full lifecycle completed',dim.lifecycle?.finalized??null,'Count each original MR once when its latest receipt sequence has an approved sample marked final and a terminal quality disposition matching the receipt status. An initial sample must exist on the original sequence.','10 original MRs have completed dispositions; 8 also have an approved final-marked sample on their latest sequence. Full lifecycle completed = 8 MRs.','MR count for this location and selected original receipt-date cohort. Includes accepted, accepted with deviation, conditionally accepted and rejected outcomes. This equals the Final marked endpoint of the MR lifecycle waterfall. A final flag alone, release state alone, or a superseded final sample does not qualify.');
  const pendingMarking=metric('Pending final marking',mids?.awaiting??null,
    'Count each MID with a matching quality disposition on its latest sampled receipt and no sample marked final on that receipt.',
    'A rejected MID awaiting a resample remains pending until the new receipt has a sample or the previous sample is marked final.',
    'Matches Pending Marked Final in the Sankey across single and multi pass MIDs. Blocked and WIP MIDs are excluded.');
  return {d,dim,metric,count,mr,initialCreated,pending,groups,mids,final,finalSegments,finalHelp,completedLifecycle,pendingMarking};
}

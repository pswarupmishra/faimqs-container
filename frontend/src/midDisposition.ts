type MarkingLinks = Record<string,Record<string,Record<string,number>>>;

export function midDisposition(links?:MarkingLinks){
  if(!links)return null;
  const counts:Record<string,number>={};
  const pendingCounts:Record<string,number>={};
  let marked=0, awaiting=0, wip=0;
  for(const pass of Object.values(links)){
    for(const [status,flow] of Object.entries(pass)){
      marked+=flow.marked_final;
      awaiting+=flow.pending_final;
      pendingCounts[status]=(pendingCounts[status]??0)+flow.pending_final;
      wip+=flow.marking_wip;
      counts[status]=(counts[status]??0)+flow.marked_final+flow.pending_final;
    }
  }
  return {counts,pendingCounts,eligible:marked+awaiting,marked,awaiting,wip};
}

// A marked sample can still have an open lifecycle, e.g. a newer draft receipt.
export function lifecycleSteps(life:{total:number;no_initial:number;finalized:number;marking_links:MarkingLinks}){
  const mids=midDisposition(life.marking_links);
  const open=(mids?.marked??life.finalized)-life.finalized;
  const steps:{key:string;label:string;value:number;total?:boolean;final?:boolean;pendingGroup?:boolean}[]=[
    {key:'total',label:'Unique MIDs',value:life.total,total:true},
    {key:'no_initial',label:'Blocked',value:life.no_initial},
    {key:'initial_created',label:'Sampling done',value:life.total-life.no_initial,total:true},
    {key:'pending_final',label:'Pending final marking',value:mids?.awaiting??0},
    {key:'marking_wip',label:'WIP',value:mids?.wip??0}
  ];
  if(open>0)steps.push({key:'marked_open',label:'Marked final, still open',value:open});
  steps.push({key:'finalized',label:'Full lifecycle completed',value:life.finalized,total:true,final:true});
  return steps;
}

// The detailed waterfall partitions the same open MIDs by the latest receipt's
// workflow stage. Never deduct a marking subtotal alongside its workflow rows.
export function workflowSteps(life:Parameters<typeof lifecycleSteps>[0] & {
  pending_by_stage?:Record<string,number>;ready_to_mark:number;incomplete:Record<string,number>
}){
  const names:Record<string,string>={
    DRAFT:'Resample draft',PENDING_SAMPLING:'Awaiting sampling',
    SAMPLING_IN_PROGRESS:'Sampling in progress',SAMPLE_SENT_TO_LAB:'Sent to lab',
    LAB_IN_PROGRESS:'Lab in progress',RESULTS_AVAILABLE:'Results available',
    UNDER_REVIEW:'Quality review',ON_HOLD:'On hold'
  };
  const summary=lifecycleSteps(life);
  const statuses=[...new Set([...Object.keys(names),...Object.keys(life.incomplete)])];
  const pending:typeof summary=[], other:typeof summary=[];
  const stages=[
    {key:'ready_to_mark',label:'Awaiting final flag',value:life.ready_to_mark},
    ...statuses.map(key=>({key,label:names[key]??key.replace(/_/g,' ').toLowerCase(),value:life.incomplete[key]??0}))
  ];
  for(const stage of stages){
    const value=life.pending_by_stage?.[stage.key]??0;
    const mixed=value>0 && value<stage.value;
    if(value)pending.push({...stage,value,pendingGroup:true,key:mixed?'pending_stage:'+stage.key:stage.key});
    if(!value)other.push(stage);
    else if(mixed)other.push({key:'other_stage:'+stage.key,label:'Other '+stage.label.toLowerCase(),value:stage.value-value});
  }
  return [...summary.slice(0,3),...pending,...other,summary[summary.length-1]];
}

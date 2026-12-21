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

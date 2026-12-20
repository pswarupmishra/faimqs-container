"""Completed material-chain turnaround reporting; no inferred activity timestamps."""
from collections import defaultdict
from datetime import datetime,timedelta,date
from statistics import mean,median
from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy.orm import Session
from .database import get_db
from .report_scope import parse_scope
from sqlalchemy.orm import aliased
from .date_scope import DateBasis, date_scope
from .models import Receipt,Sample,Disposition,ReceiptWorkflowLog,Material,Supplier
TERMINAL={'ACCEPTED','ACCEPTED_WITH_DEVIATION','CONDITIONALLY_ACCEPTED','REJECTED'}
ACTIVITIES=[('Receipt → submission',1,2),('Submission → sample creation',2,3),('Sample creation → collection',3,4),('Collection → dispatch',4,5),('Dispatch → lab receipt',5,6),('Lab receipt → testing',6,7),('Testing → result save',7,8),('Result save → submission',8,9),('Result submission → approval',9,10),('Approval → disposition',10,11)]
def metrics(values):
    values=sorted(values)
    if not values:return {'count':0,'avg_hours':None,'median_hours':None,'p90_hours':None,'min_hours':None,'max_hours':None}
    index=(len(values)-1)*.9;low=int(index);high=min(low+1,len(values)-1)
    return {'count':len(values),'avg_hours':mean(values),'median_hours':median(values),'p90_hours':values[low]+(values[high]-values[low])*(index-low),'min_hours':values[0],'max_hours':values[-1]}
def summarize(receipts,samples,dispositions,logs,group_by='supplier',resampling='all',supplier_id=None,material_id=None,start=None,end=None,person=None,store_ids=None,sample_filter='all'):
    parse_scope(sample_filter=sample_filter)
    chains=defaultdict(list);samplemap=defaultdict(list);dispmap=defaultdict(list);logmap=defaultdict(list)
    for row in receipts:chains[row.material_identity or row.id].append(row)
    for row in samples:samplemap[row.receipt_id].append(row)
    for row in dispositions:dispmap[row.receipt_id].append(row)
    for row in logs:logmap[row.receipt_id].append(row)
    coverage={'total':0,'disposed':0,'full_cycle':0}
    latest_decisions={rid:max(items,key=lambda d:(d.decided_at,d.id)) for rid,items in dispmap.items()}
    completed=[];excluded=defaultdict(int);activities=defaultdict(list);activity_chains=defaultdict(set)
    for identity,chain in chains.items():
        chain.sort(key=lambda row:(row.resample_sequence,row.receipt_datetime,row.id));initial=chain[0];latest=chain[-1]
        # Scope the original receipt while retaining every subsequent resampling sequence.
        if store_ids is not None and getattr(initial,'store_id',None) not in store_ids:continue
        if supplier_id and initial.supplier_id!=supplier_id:continue
        if material_id and initial.material_id!=material_id:continue
        if start and initial.receipt_datetime<start:continue
        if end and initial.receipt_datetime>=end:continue
        has_resampling=len(chain)>1 or latest.resample_sequence>0
        if resampling=='with' and not has_resampling:continue
        if resampling=='without' and has_resampling:continue
        actor_events=sorted([event for event in logmap[latest.id] if event.stage==11],key=lambda event:(event.changed_at,event.id))
        actor=actor_events[-1] if actor_events else None
        person_id=getattr(actor,'username',None) or 'unattributed'
        person_name=(getattr(actor,'display_name',None) or person_id) if person_id!='unattributed' else 'Unattributed'
        if person and person_id!=person:continue
        selected={sample.id for receipt in (chain[-1:] if sample_filter=='latest' else chain) for sample in samplemap[receipt.id] if sample_filter!='final' or getattr(sample,'is_final',False)}
        if not selected:continue
        # Count individual samples before applying the stricter end-to-end checks.
        coverage['total']+=len(selected)
        for receipt in chain:
            decision=latest_decisions.get(receipt.id)
            if decision and decision.disposition in TERMINAL and decision.disposition==receipt.inspection_status:
                coverage['disposed']+=sum(sample.id in selected for sample in samplemap[receipt.id])
        if initial.resample_sequence!=0 or [row.resample_sequence for row in chain]!=list(range(len(chain))):excluded['Incomplete sampling chain']+=1;continue
        decisions=[];valid=True
        for row in chain:
            decision=latest_decisions.get(row.id)
            if row.inspection_status not in TERMINAL or not decision or decision.disposition!=row.inspection_status:
                excluded['Lifecycle not completed']+=1;valid=False;break
            if not samplemap[row.id] or any(sample.sample_status!='RESULTS_APPROVED' for sample in samplemap[row.id]):
                excluded['Sample approval incomplete']+=1;valid=False;break
            if decision.decided_at<row.receipt_datetime:
                excluded['Invalid timestamp order']+=1;valid=False;break
            decisions.append(decision)
        if not valid:continue
        if any(chain[i+1].receipt_datetime<decisions[i].decided_at for i in range(len(chain)-1)):
            excluded['Invalid resampling chronology']+=1;continue
        if not any(sample.sample_type=='INITIAL' for sample in samplemap[initial.id]):
            excluded['Missing initial sample']+=1;continue
        final_ids={sample.id for sample in samplemap[latest.id] if sample.is_final and sample.id in selected}
        if not final_ids:
            excluded['Awaiting final marking']+=1;continue
        coverage['full_cycle']+=len(final_ids)
        finished=decisions[-1].decided_at
        hours=(finished-initial.receipt_datetime).total_seconds()/3600
        row={'person_id':person_id,'person':person_name,'material_identity':identity,'initial_receipt':initial.receipt_no,'latest_receipt':latest.receipt_no,'latest_receipt_id':latest.id,'supplier_id':initial.supplier_id,'supplier':initial.supplier_name,'material_id':initial.material_id,'material':initial.material_name,'sequences':len(chain),'sample_count':len(selected),'resamples':len(chain)-1,'start':initial.receipt_datetime,'finish':finished,'hours':hours,'disposition':latest.inspection_status}
        completed.append(row)
        for index,receipt in enumerate(chain):
            for sample in samplemap[receipt.id]:
                if sample.id not in final_ids:continue
                # Receipt-level events apply to each sample; all other events must match that sample.
                times={}
                for event in sorted(logmap[receipt.id],key=lambda e:(e.changed_at,e.id)):
                    if event.sample_id==sample.id or event.sample_id is None and event.stage in (1,2,11):
                        # Result-save may repeat: retain final draft save before submission.
                        if event.stage not in times or event.stage==8:times[event.stage]=event.changed_at
                for label,a,b in ACTIVITIES:
                    if a in times and b in times and times[b]>=times[a]:
                        activities[label].append((times[b]-times[a]).total_seconds()/3600);activity_chains[label].add(identity)
            if index:
                label='Disposition → next receipt (resampling)';activities[label].append((receipt.receipt_datetime-decisions[index-1].decided_at).total_seconds()/3600);activity_chains[label].add(identity)
    buckets=defaultdict(list);trend=defaultdict(list)
    for row in completed:
        key=(row['supplier_id'],row['supplier']) if group_by=='supplier' else (row['material_id'],row['material']) if group_by=='material' else (row['person_id'],row['person']+' ('+row['person_id']+')' if row['person_id']!='unattributed' else row['person']) if group_by=='person' else ('with' if row['resamples'] else 'without','With resampling' if row['resamples'] else 'Without resampling')
        buckets[key].append(row);trend[(row['finish']+timedelta(hours=5,minutes=30)).strftime('%Y-%m-%d')].append(row['hours'])
    groups=[{'id':key[0],'name':key[1],**metrics([r['hours'] for r in values]),'resampled_count':sum(r['resamples']>0 for r in values)} for key,values in buckets.items()]
    groups.sort(key=lambda row:row['avg_hours'],reverse=True)
    activity=[{'name':label,**metrics(activities[label]),'chain_count':len(activity_chains[label])} for label,_,_ in ACTIVITIES]+[{'name':'Disposition → next receipt (resampling)',**metrics(activities['Disposition → next receipt (resampling)']),'chain_count':len(activity_chains['Disposition → next receipt (resampling)'])}]
    return {'coverage':coverage,'summary':metrics([r['hours'] for r in completed]),'with_resampling':metrics([r['hours'] for r in completed if r['resamples']]),'without_resampling':metrics([r['hours'] for r in completed if not r['resamples']]),'excluded':dict(excluded),'groups':groups,'activities':activity,'trend':[{'date':day,**metrics(values)} for day,values in sorted(trend.items())],'chains':sorted(completed,key=lambda row:row['finish'],reverse=True)[:200],'detail_limit':200,'generated_at':datetime.utcnow(),'methodology':'One material identity = one lifecycle. Initial receipt timestamp to latest terminal disposition, including every resampling sequence and the wait between sequences. Every sequence must have approved samples and a terminal disposition. An initial sample and a sample marked final on the latest sequence are required. Sample activities use the final samples only. Resampling waits include every sequence. Activity durations use actual recorded audit timestamps only; missing events are not inferred. Activity averages have their own observation counts and must not be added together.'}
router=APIRouter(prefix='/api/v1/reports',tags=['TAT Report'])
@router.get('/tat')
def tat_report(group_by:str='supplier',resampling:str='all',supplier_id:str|None=None,material_id:str|None=None,date_from:date|None=None,date_to:date|None=None,person:str|None=None,store_ids:str|None=None,sample_filter:str='all',db:Session=Depends(get_db),date_basis:DateBasis="mr"):
    if group_by not in {'supplier','material','resampling','person'} or resampling not in {'all','with','without'}:raise HTTPException(400,'Invalid TAT grouping or resampling filter')
    if date_from and date_to and date_from>date_to:raise HTTPException(400,'Start date must precede end date')
    location_ids=parse_scope(store_ids,sample_filter)
    initial = aliased(Receipt)
    family = db.query(initial.material_identity).filter(initial.resample_sequence==0,
        *date_scope(date_from,date_to,date_basis,initial,lifecycle=True))
    scope = [Receipt.material_identity.in_(family)] if date_from or date_to else []
    receipts=(db.query(Receipt.store_id,Receipt.id,Receipt.material_identity,Receipt.resample_sequence,Receipt.receipt_datetime,Receipt.receipt_no,Receipt.inspection_status,Receipt.supplier_id,Receipt.material_id,Supplier.supplier_name,Material.material_name).join(Supplier,Supplier.id==Receipt.supplier_id).join(Material,Material.id==Receipt.material_id).filter(Material.material_category=='FERRO_ALLOY',*scope).all())
    samples=db.query(Sample.id,Sample.receipt_id,Sample.sample_status,Sample.sample_type,Sample.is_final).all()
    dispositions=db.query(Disposition.id,Disposition.receipt_id,Disposition.disposition,Disposition.decided_at).all()
    logs=db.query(ReceiptWorkflowLog.id,ReceiptWorkflowLog.receipt_id,ReceiptWorkflowLog.sample_id,ReceiptWorkflowLog.stage,ReceiptWorkflowLog.changed_at,ReceiptWorkflowLog.username,ReceiptWorkflowLog.display_name).all()
    return summarize(receipts,samples,dispositions,logs,group_by,resampling,supplier_id,material_id,None,None,person,location_ids,sample_filter)

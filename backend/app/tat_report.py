"""Completed material-chain turnaround reporting; no inferred activity timestamps."""
import json
from collections import defaultdict
from datetime import datetime,timedelta,date
from statistics import mean,median
from fastapi import APIRouter,Depends,HTTPException,Request
from pydantic import BaseModel,Field
from sqlalchemy.orm import Session
from .database import get_db
from .report_scope import parse_scope
from sqlalchemy.orm import aliased
from .date_scope import DateBasis, date_scope
from .models import Receipt,Sample,Disposition,ReceiptWorkflowLog,Material,Supplier,TatProcessMapping
TERMINAL={'ACCEPTED','ACCEPTED_WITH_DEVIATION','CONDITIONALLY_ACCEPTED','REJECTED'}
ACTIVITIES=[('Receipt → submission',1,2),('Submission → sample creation',2,3),('Sample creation → collection',3,4),('Collection → dispatch',4,5),('Dispatch → lab receipt',5,6),('Lab receipt → testing',6,7),('Testing → result save',7,8),('Result save → submission',8,9),('Result submission → approval',9,10),('Approval → disposition',10,11)]
def metrics(values):
    values=sorted(values)
    if not values:return {'count':0,'avg_hours':None,'median_hours':None,'p90_hours':None,'min_hours':None,'max_hours':None}
    index=(len(values)-1)*.9;low=int(index);high=min(low+1,len(values)-1)
    return {'count':len(values),'avg_hours':mean(values),'median_hours':median(values),'p90_hours':values[low]+(values[high]-values[low])*(index-low),'min_hours':values[0],'max_hours':values[-1]}
def summarize(receipts,samples,dispositions,logs,group_by='supplier',resampling='all',supplier_id=None,material_id=None,start=None,end=None,person=None,store_ids=None,sample_filter='all',collect=None):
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
        if collect is not None:
            collect.append({'identity':identity,'chain':list(chain),'samples':{r.id:list(samplemap[r.id]) for r in chain},'logs':{r.id:list(logmap[r.id]) for r in chain},'final_ids':set(final_ids),'decisions':list(decisions),'row':row})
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

# ---------------------------------------------------------------------------
# TAT Summary: one row per completed MID, one column per process.
# Process is derived, not stored: process = f(stage, resample_sequence,
# changes_json). The mapping below is configurable from the report's gear
# popup and persisted in tat_process_mapping; columns follow the mapping.
# ---------------------------------------------------------------------------
PROCESS_RULES=[
    ('stage1_initial','Stage 1 · Receipt created (sequence 0)'),
    ('stage1_resample','Stage 1 · Resample receipt created (sequence > 0)'),
    ('stage2','Stage 2 · Submitted for sampling'),
    ('stage3','Stage 3 · Sample created'),
    ('stage4','Stage 4 · Sample collected'),
    ('stage5','Stage 5 · Sample sent to laboratory'),
    ('stage6','Stage 6 · Sample received at laboratory'),
    ('stage7','Stage 7 · Testing started'),
    ('stage8','Stage 8 · Lab results saved'),
    ('stage9','Stage 9 · Lab results submitted'),
    ('stage10','Stage 10 · Lab results approved'),
    ('stage11','Stage 11 · Quality disposition'),
    ('final_marking','Final marking event (Final sample → Yes)'),
]
RULE_KEYS=[key for key,_ in PROCESS_RULES]
DEFAULT_PROCESSES=[
    {'name':'Receipt registration','rules':['stage1_initial']},
    {'name':'Sampling initiation','rules':['stage2']},
    {'name':'Sample creation','rules':['stage3']},
    {'name':'Sample logistics','rules':['stage4','stage5','stage6']},
    {'name':'Lab activity','rules':['stage7','stage8','stage9']},
    {'name':'Quality review','rules':['stage10']},
    {'name':'Quality disposition & release','rules':['stage11']},
    {'name':'Resampling decision','rules':['stage1_resample']},
    {'name':'Final closure','rules':['final_marking']},
]

def validate_process_mapping(processes):
    """Return a normalised mapping or raise ValueError.

    Every rule must be assigned to exactly one process and every process
    must have a non-empty, unique name and at least one rule.
    """
    if not isinstance(processes,list) or not 1<=len(processes)<=len(RULE_KEYS):
        raise ValueError('Provide between 1 and %d processes' % len(RULE_KEYS))
    seen_rules=[];seen_names=set();normalised=[]
    for process in processes:
        if not isinstance(process,dict):raise ValueError('Each process must be an object with name and rules')
        name=str(process.get('name') or '').strip()
        if not name:raise ValueError('Process name cannot be blank')
        if len(name)>80:raise ValueError('Process name is too long (max 80 characters)')
        if name.casefold() in seen_names:raise ValueError('Duplicate process name: %s' % name)
        seen_names.add(name.casefold())
        rules=process.get('rules')
        if not isinstance(rules,list) or not rules:raise ValueError('Process "%s" must contain at least one stage rule' % name)
        for rule in rules:
            if rule not in RULE_KEYS:raise ValueError('Unknown stage rule: %s' % rule)
            seen_rules.append(rule)
        normalised.append({'name':name,'rules':list(rules)})
    if sorted(seen_rules)!=sorted(RULE_KEYS):
        missing=[key for key in RULE_KEYS if key not in seen_rules]
        duplicated=sorted({key for key in seen_rules if seen_rules.count(key)>1})
        detail=[]
        if missing:detail.append('unmapped: '+', '.join(missing))
        if duplicated:detail.append('mapped more than once: '+', '.join(duplicated))
        raise ValueError('Every stage rule must be mapped exactly once ('+'; '.join(detail)+')')
    return normalised

def load_process_mapping(db):
    row=db.get(TatProcessMapping,'global')
    if not row:return {'processes':json.loads(json.dumps(DEFAULT_PROCESSES)),'version':0,'updated_by':None,'updated_at':None}
    try:processes=validate_process_mapping(json.loads(row.mapping_json))
    except (ValueError,TypeError):processes=json.loads(json.dumps(DEFAULT_PROCESSES))
    return {'processes':processes,'version':row.version,'updated_by':row.updated_by,'updated_at':row.updated_at}

def _is_final_marking(event):
    try:changes=json.loads(getattr(event,'changes_json',None) or '[]')
    except (ValueError,TypeError):return False
    if not isinstance(changes,list):return False
    for change in changes:
        if isinstance(change,dict) and change.get('field')=='Final sample' and str(change.get('after')).strip().casefold() in ('true','yes','final'):
            return True
    return False

def classify_event(event,receipt):
    """Map one workflow-log event to its process-mapping rule key."""
    if _is_final_marking(event):return 'final_marking'
    if event.stage==1:return 'stage1_resample' if receipt.resample_sequence>0 else 'stage1_initial'
    return 'stage%d' % event.stage

def _representative_samples(context):
    """One sample per MR: the final sample on the latest MR, its parent
    chain on earlier MRs, else the latest sample on that MR."""
    chain=context['chain'];chosen={}
    final=[s for s in context['samples'][chain[-1].id] if s.id in context['final_ids']]
    current=sorted(final,key=lambda s:(getattr(s,'sample_datetime',None) or datetime.min,s.id))[-1] if final else None
    by_id={s.id:s for samples in context['samples'].values() for s in samples}
    for receipt in reversed(chain):
        samples=context['samples'][receipt.id]
        if current is not None and current.receipt_id==receipt.id:
            chosen[receipt.id]=current
            parent_id=getattr(current,'parent_sample_id',None)
            current=by_id.get(parent_id) if parent_id else None
        elif samples:
            chosen[receipt.id]=sorted(samples,key=lambda s:(getattr(s,'sample_datetime',None) or datetime.min,s.id))[-1]
    return chosen

def process_segments(context,processes):
    """Chronological process segments for one completed MID.

    Events are the representative sample's workflow-log rows across every
    MR sequence (receipt-level stages 1-2 included). Consecutive events in
    the same process on the same MR merge into one segment. A segment runs
    from its first event to the next segment's first event, so waits belong
    to the preceding process; the last segment ends at its own last event.
    """
    rule_to_process={rule:p['name'] for p in processes for rule in p['rules']}
    chosen=_representative_samples(context)
    events=[]
    for receipt in context['chain']:
        sample=chosen.get(receipt.id)
        for event in context['logs'][receipt.id]:
            if event.sample_id is None:
                if event.stage not in (1,2,11):continue
            elif sample is None or event.sample_id!=sample.id:
                continue
            events.append((event.changed_at,event.id,receipt,sample,classify_event(event,receipt)))
    events.sort(key=lambda item:(item[0],item[1]))
    segments=[]
    for changed_at,_id,receipt,sample,rule in events:
        process=rule_to_process[rule]
        if segments and segments[-1]['process']==process and segments[-1]['receipt_id']==receipt.id:
            segments[-1]['stages'].append(rule);segments[-1]['last_at']=changed_at
        else:
            segments.append({'process':process,'receipt_id':receipt.id,'receipt_no':receipt.receipt_no,
                'sequence':receipt.resample_sequence,'sample_no':getattr(sample,'sample_no',None),
                'stages':[rule],'start':changed_at,'last_at':changed_at})
    # The TAT clock ends at the latest disposition, so segment time is
    # capped there: final marking after disposition adds no TAT and the
    # process columns sum to the MID TAT.
    cap=context['decisions'][-1].decided_at if context.get('decisions') else None
    for index,segment in enumerate(segments):
        segment['end']=segments[index+1]['start'] if index+1<len(segments) else segment['last_at']
        if cap is not None:segment['end']=min(segment['end'],max(cap,segment['start']))
        segment['hours']=max(0.0,(segment['end']-segment['start']).total_seconds()/3600)
    return segments

def tat_summary_rows(contexts,processes,limit=500):
    """One row per MID; each process column sums that process's segment
    durations across the whole chain, so Total = MID TAT covered by the
    recorded events."""
    names=[p['name'] for p in processes]
    rows=[];process_values={name:[] for name in names};no_events=0
    ordered=sorted(contexts,key=lambda c:c['row']['finish'],reverse=True)
    for context in ordered:
        segments=process_segments(context,processes)
        if not segments:no_events+=1;continue
        totals={name:0.0 for name in names}
        for segment in segments:totals[segment['process']]+=segment['hours']
        for name in names:process_values[name].append(totals[name])
        row=context['row'];latest=context['chain'][-1]
        final_sample=_representative_samples(context).get(latest.id)
        rows.append({'material_identity':context['identity'],
            'initial_receipt':row['initial_receipt'],'latest_receipt':row['latest_receipt'],
            'latest_receipt_id':row['latest_receipt_id'],'sequences':row['sequences'],'resamples':row['resamples'],
            'sample_id':getattr(final_sample,'sample_no',None),
            'supplier':row['supplier'],'material':row['material'],'person':row['person'],
            'start':row['start'],'finish':row['finish'],'disposition':row['disposition'],
            'process_hours':totals,'total_hours':sum(totals.values()),'mid_tat_hours':row['hours'],
            'segment_count':len(segments),
            'sample_count':sum(len(samples) for samples in context['samples'].values())})
    summary={'mid_count':len(rows),'avg_total_hours':mean([r['total_hours'] for r in rows]) if rows else None,
        'avg_mid_tat_hours':mean([r['mid_tat_hours'] for r in rows]) if rows else None,
        'chains_without_events':no_events,
        'processes':[{'name':name,**metrics(process_values[name])} for name in names]}
    return {'rows':rows[:limit],'row_count':len(rows),'detail_limit':limit,'summary':summary}

def _can_edit_mapping(request):
    try:pages=json.loads(request.state.user.group.page_permissions_json or '[]')
    except (AttributeError,ValueError,TypeError):return False
    return 'config' in pages

@router.get('/tat-summary/process-mapping')
def read_process_mapping(request:Request,db:Session=Depends(get_db)):
    config=load_process_mapping(db)
    return {**config,'defaults':DEFAULT_PROCESSES,
        'rules':[{'key':key,'label':label} for key,label in PROCESS_RULES],
        'can_edit':_can_edit_mapping(request)}

class ProcessMappingInput(BaseModel):
    processes:list[dict]=Field(min_length=1,max_length=len(RULE_KEYS))
    version:int|None=None

@router.put('/tat-summary/process-mapping')
def save_process_mapping(payload:ProcessMappingInput,request:Request,db:Session=Depends(get_db)):
    if not _can_edit_mapping(request):raise HTTPException(403,'Configuration permission required to change process mapping')
    try:processes=validate_process_mapping(payload.processes)
    except ValueError as error:raise HTTPException(400,str(error))
    row=db.query(TatProcessMapping).filter_by(id='global').with_for_update().first()
    current_version=row.version if row else 0
    if payload.version is not None and payload.version!=current_version:
        raise HTTPException(409,'Process mapping changed. Reload before saving.')
    if not row:
        row=TatProcessMapping(id='global',version=0,mapping_json='[]',updated_by=request.state.user.username)
        db.add(row)
    row.mapping_json=json.dumps(processes);row.version=current_version+1
    row.updated_at=datetime.utcnow();row.updated_by=request.state.user.username
    db.commit()
    return {**load_process_mapping(db),'defaults':DEFAULT_PROCESSES,
        'rules':[{'key':key,'label':label} for key,label in PROCESS_RULES],'can_edit':True}

@router.get('/tat-summary')
def tat_summary_report(resampling:str='all',supplier_id:str|None=None,material_id:str|None=None,date_from:date|None=None,date_to:date|None=None,person:str|None=None,store_ids:str|None=None,sample_filter:str='all',db:Session=Depends(get_db),date_basis:DateBasis="mr"):
    if resampling not in {'all','with','without'}:raise HTTPException(400,'Invalid TAT resampling filter')
    if date_from and date_to and date_from>date_to:raise HTTPException(400,'Start date must precede end date')
    location_ids=parse_scope(store_ids,sample_filter)
    initial = aliased(Receipt)
    family = db.query(initial.material_identity).filter(initial.resample_sequence==0,
        *date_scope(date_from,date_to,date_basis,initial,lifecycle=True))
    scope = [Receipt.material_identity.in_(family)] if date_from or date_to else []
    receipts=(db.query(Receipt.store_id,Receipt.id,Receipt.material_identity,Receipt.resample_sequence,Receipt.receipt_datetime,Receipt.receipt_no,Receipt.inspection_status,Receipt.supplier_id,Receipt.material_id,Supplier.supplier_name,Material.material_name).join(Supplier,Supplier.id==Receipt.supplier_id).join(Material,Material.id==Receipt.material_id).filter(Material.material_category=='FERRO_ALLOY',*scope).all())
    samples=db.query(Sample.id,Sample.receipt_id,Sample.sample_no,Sample.parent_sample_id,Sample.sample_datetime,Sample.sample_status,Sample.sample_type,Sample.is_final).all()
    dispositions=db.query(Disposition.id,Disposition.receipt_id,Disposition.disposition,Disposition.decided_at).all()
    logs=db.query(ReceiptWorkflowLog.id,ReceiptWorkflowLog.receipt_id,ReceiptWorkflowLog.sample_id,ReceiptWorkflowLog.sample_no,ReceiptWorkflowLog.stage,ReceiptWorkflowLog.changed_at,ReceiptWorkflowLog.username,ReceiptWorkflowLog.display_name,ReceiptWorkflowLog.changes_json).all()
    contexts=[]
    report=summarize(receipts,samples,dispositions,logs,'supplier',resampling,supplier_id,material_id,None,None,person,location_ids,sample_filter,collect=contexts)
    config=load_process_mapping(db)
    result=tat_summary_rows(contexts,config['processes'])
    return {**result,'coverage':report['coverage'],'excluded':report['excluded'],
        'processes':config['processes'],'mapping_version':config['version'],
        'generated_at':datetime.utcnow(),
        'methodology':'One row per MID whose latest sequence has a sample marked final and whose every sequence has approved samples and a terminal disposition (same completed-lifecycle population as the TAT Report). Each process column sums that process segment durations across all MR sequences of the MID, including resampling repeats. A segment runs from its first recorded workflow event to the next process first event, so waiting time belongs to the preceding process; segment time is capped at the latest disposition (the TAT clock end), so final marking after disposition adds no TAT. Total is the sum of the process columns and equals the MID TAT when the receipt event is recorded. In Avg mode each cell (and the Total column) is divided by the MID sample count, which counts every sample from initial to final across all MR sequences. Only recorded audit timestamps are used; missing events are never inferred.'}

STAGE_LABELS={1:'Receipt created',2:'Submitted for sampling',3:'Sample created',4:'Sample collected',
    5:'Sent to laboratory',6:'Received at laboratory',7:'Testing started',8:'Lab results saved',
    9:'Lab results submitted',10:'Lab results approved',11:'Quality disposition'}

def build_event_log(context,processes):
    """Full chronological event log for one MID, for verifying the grid.

    Each event carries its process (current mapping) and the hours until
    the next event, capped at the latest disposition; summing hours by
    process reproduces the process columns in the grid.
    """
    rule_to_process={rule:p['name'] for p in processes for rule in p['rules']}
    chosen=_representative_samples(context)
    events=[]
    for receipt in context['chain']:
        sample=chosen.get(receipt.id)
        for event in context['logs'][receipt.id]:
            if event.sample_id is None:
                if event.stage not in (1,2,11):continue
            elif sample is None or event.sample_id!=sample.id:
                continue
            rule=classify_event(event,receipt)
            events.append({'process':rule_to_process[rule],'rule':rule,
                'sequence':receipt.resample_sequence,'mr':receipt.receipt_no,
                'sample_id':getattr(sample,'sample_no',None) or getattr(event,'sample_no',None),
                'stage':event.stage,
                'event':'Marked final' if rule=='final_marking' else STAGE_LABELS.get(event.stage,'Stage %s' % event.stage),
                'changed_at':event.changed_at,'actor':getattr(event,'display_name',None) or getattr(event,'username',None),
                '_sort':(event.changed_at,event.id)})
    events.sort(key=lambda row:row['_sort'])
    cap=context['decisions'][-1].decided_at if context.get('decisions') else None
    totals={p['name']:0.0 for p in processes}
    for index,row in enumerate(events):
        end=events[index+1]['changed_at'] if index+1<len(events) else row['changed_at']
        if cap is not None:end=min(end,max(cap,row['changed_at']))
        row['hours']=max(0.0,(end-row['changed_at']).total_seconds()/3600)
        totals[row['process']]+=row['hours']
        del row['_sort']
    latest=context['chain'][-1]
    final_sample=chosen.get(latest.id)
    return {'material_identity':context['identity'],'latest_receipt':latest.receipt_no,
        'sample_id':getattr(final_sample,'sample_no',None),
        'sample_count':sum(len(samples) for samples in context['samples'].values()),
        'supplier':context['row']['supplier'],'material':context['row']['material'],
        'disposition':context['row']['disposition'],'mid_tat_hours':context['row']['hours'],
        'events':events,'process_totals':totals,'total_hours':sum(totals.values()),
        'processes':processes}

@router.get('/tat-summary/{material_identity}/events')
def tat_summary_events(material_identity:str,db:Session=Depends(get_db)):
    receipts=(db.query(Receipt.store_id,Receipt.id,Receipt.material_identity,Receipt.resample_sequence,Receipt.receipt_datetime,Receipt.receipt_no,Receipt.inspection_status,Receipt.supplier_id,Receipt.material_id,Supplier.supplier_name,Material.material_name)
        .join(Supplier,Supplier.id==Receipt.supplier_id).join(Material,Material.id==Receipt.material_id)
        .filter(Receipt.material_identity==material_identity).all())
    if not receipts:raise HTTPException(404,'Material identity not found')
    receipt_ids=[row.id for row in receipts]
    samples=db.query(Sample.id,Sample.receipt_id,Sample.sample_no,Sample.parent_sample_id,Sample.sample_datetime,Sample.sample_status,Sample.sample_type,Sample.is_final).filter(Sample.receipt_id.in_(receipt_ids)).all()
    dispositions=db.query(Disposition.id,Disposition.receipt_id,Disposition.disposition,Disposition.decided_at).filter(Disposition.receipt_id.in_(receipt_ids)).all()
    logs=db.query(ReceiptWorkflowLog.id,ReceiptWorkflowLog.receipt_id,ReceiptWorkflowLog.sample_id,ReceiptWorkflowLog.sample_no,ReceiptWorkflowLog.stage,ReceiptWorkflowLog.changed_at,ReceiptWorkflowLog.username,ReceiptWorkflowLog.display_name,ReceiptWorkflowLog.changes_json).filter(ReceiptWorkflowLog.receipt_id.in_(receipt_ids)).all()
    contexts=[]
    summarize(receipts,samples,dispositions,logs,collect=contexts)
    if not contexts:
        raise HTTPException(404,'No completed final-marked lifecycle for this material identity')
    config=load_process_mapping(db)
    return build_event_log(contexts[0],config['processes'])

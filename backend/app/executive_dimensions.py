"""Compact executive dimensions for original-receipt cohorts; no quantities."""
from collections import defaultdict
from .tat_report import metrics as time_metrics, TERMINAL

def lifecycle_bucket(chain,samplemap,decisions):
    """Shared partition used by the waterfall and its MR drilldown."""
    initial,latest=chain[0],chain[-1]
    if not any(getattr(s,'sample_type',None)=='INITIAL' for s in samplemap[initial.id]):return 'no_initial'
    decision=decisions.get(latest.id)
    completed=[s for s in samplemap[latest.id] if s.sample_status=='RESULTS_APPROVED' and decision and decision.disposition in TERMINAL and decision.disposition==latest.inspection_status]
    if any(getattr(s,'is_final',False) for s in completed):return 'finalized'
    if completed:return 'ready_to_mark'
    return latest.inspection_status

def sampling_pass(chain, samplemap):
    # Only call for MIDs with an initial sample. A draft receipt is not a pass.
    return 'multi_pass' if any(r.resample_sequence > 0 and samplemap[r.id] for r in chain) else 'single_pass'

PASS_OUTCOMES = (*sorted(TERMINAL), 'WIP')

MARKING = ('marked_final','pending_final','marking_wip')

def pass_result(chain, samplemap, decisions):
    receipt = next(r for r in reversed(chain) if samplemap[r.id])
    decision = decisions.get(receipt.id)
    if decision and decision.disposition in TERMINAL and decision.disposition == receipt.inspection_status:
        marked = any(getattr(s,'is_final',False) for s in samplemap[receipt.id])
        return decision.disposition, 'marked_final' if marked else 'pending_final'
    return 'WIP', 'marking_wip'

def summarize_dimensions(receipts,samples,dispositions,results,start,end):
    chains=defaultdict(list);samplemap=defaultdict(list);resultmap=defaultdict(list);decisions={};locations={}
    for r in receipts:chains[r.material_identity or r.id].append(r)
    for s in samples:samplemap[s.receipt_id].append(s)
    for t in results:resultmap[t.receipt_id].append(t)
    for d in sorted(dispositions,key=lambda d:(d.decided_at,d.id)):decisions[d.receipt_id]=d
    for chain in chains.values():
        chain.sort(key=lambda r:(r.resample_sequence,r.receipt_datetime,r.id));initial=chain[0];latest=chain[-1]
        if initial.resample_sequence!=0 or (start is not None and not start<=initial.receipt_datetime<end) or not all((initial.plant_id,initial.sms_id,initial.store_id)):continue
        loc=locations.setdefault(initial.store_id,{'workflow':defaultdict(int),'release':defaultdict(int),'quality':defaultdict(int),'samples':defaultdict(int),'tests':defaultdict(int),'_materials':set(),'_suppliers':set(),'_specs':set(),'_attrs':set(),'_tat':[],'location_mismatches':0,'lifecycle':{'total':0,'single_pass':0,'multi_pass':0,'no_initial':0,'finalized':0,'ready_to_mark':0,'incomplete':defaultdict(int)},'final_dispositions':{'pending_marking':0,'flagged':0,'eligible':0,'pending':0,'superseded':0,'counts':{'ACCEPTED':0,'ACCEPTED_WITH_DEVIATION':0,'CONDITIONALLY_ACCEPTED':0,'REJECTED':0}}})
        if any((r.plant_id,r.sms_id,r.store_id)!=(initial.plant_id,initial.sms_id,initial.store_id) for r in chain):
            loc['location_mismatches']+=1;continue
        latest_counts=loc.setdefault('latest_dispositions',{'eligible':0,'pending':0,'total':0,'counts':{'ACCEPTED':0,'ACCEPTED_WITH_DEVIATION':0,'CONDITIONALLY_ACCEPTED':0,'REJECTED':0}})
        latest_decision=decisions.get(latest.id)
        for latest_sample in samplemap[latest.id]:
            latest_counts['total']+=1
            if latest_sample.sample_status=='RESULTS_APPROVED' and latest_decision and latest_decision.disposition in TERMINAL and latest_decision.disposition==latest.inspection_status:
                latest_counts['eligible']+=1;latest_counts['counts'][latest_decision.disposition]+=1
            else:latest_counts['pending']+=1
        lifecycle=loc['lifecycle'];lifecycle['total']+=1
        bucket=lifecycle_bucket(chain,samplemap,decisions)
        if 'pass_outcomes' not in lifecycle:
            lifecycle['node_details'] = {node: defaultdict(int) for node in
                                         ('no_initial', 'finalized', 'single_pass:WIP', 'multi_pass:WIP')}
            lifecycle['pending_by_stage'] = defaultdict(int)
            lifecycle['pass_outcomes'] = {key:dict.fromkeys(PASS_OUTCOMES,0) for key in ('single_pass','multi_pass')}
            lifecycle['marking_links'] = {
                key:{status:dict.fromkeys(MARKING,0) for status in PASS_OUTCOMES}
                for key in lifecycle['pass_outcomes']
            }
        details = lifecycle['node_details']
        sampling_group = 'no_initial'
        if bucket == 'no_initial':
            details[bucket][initial.inspection_status] += 1
        else:
            key=sampling_pass(chain,samplemap)
            sampling_group = key
            lifecycle[key]+=1
            status, marking = pass_result(chain,samplemap,decisions)
            if marking == 'pending_final':
                lifecycle['pending_by_stage'][bucket] += 1
            if bucket == 'finalized':
                details[bucket][status] += 1
            if status == 'WIP':
                sampled = next(r for r in reversed(chain) if samplemap[r.id])
                details[key + ':WIP'][sampled.inspection_status] += 1
            lifecycle['pass_outcomes'][key][status]+=1
            lifecycle['marking_links'][key][status][marking]+=1
        if bucket in ('no_initial','finalized','ready_to_mark'):lifecycle[bucket]+=1
        else:lifecycle['incomplete'][bucket]+=1
        loc['_materials'].add(initial.material_id)
        supplier=getattr(initial,'supplier_id',None)
        if supplier:loc['_suppliers'].add(supplier)
        loc['workflow'][latest.inspection_status]+=1
        release=getattr(latest,'release_state',None)
        if release:loc['release'][release]+=1
        # A material chain contributes once to each reconciliation row it touches.
        sample_rows = set()
        sample_mids = loc.setdefault('sample_mids', defaultdict(int))
        if latest.inspection_status in TERMINAL:loc['quality'][latest.inspection_status]+=1
        for r in chain:
            spec=getattr(r,'specification_id',None)
            if spec:loc['_specs'].add(spec)
            for s in samplemap[r.id]:
                approval = 'approved' if s.sample_status == 'RESULTS_APPROVED' else 'unapproved'
                flag = 'final' if getattr(s, 'is_final', False) else 'not_final'
                kind = getattr(s, 'sample_type', 'UNKNOWN')
                type_key = 'type_'+kind if kind in ('INITIAL','RETEST','CONFIRMATORY') else 'type_OTHER'
                sample_rows.update(('total', type_key, f'{approval}_{flag}'))
                if kind in ('RETEST','CONFIRMATORY'):
                    sample_rows.add('additional')
                loc['samples'][sampling_group] += 1
                loc['samples'][f'{approval}_{flag}'] += 1
                loc['samples']['total']+=1
                loc['samples'][s.sample_status]+=1
                loc['samples']['final']+=int(bool(getattr(s,'is_final',False)))
                decision=decisions.get(r.id)
                if not getattr(s,'is_final',False) and r.id==latest.id and s.sample_status=='RESULTS_APPROVED' and decision and decision.disposition in TERMINAL and decision.disposition==r.inspection_status:
                    loc['final_dispositions']['pending_marking']+=1
                if getattr(s,'is_final',False):
                    final=loc['final_dispositions'];final['flagged']+=1
                    decision=decisions.get(r.id)
                    if r.id!=latest.id:final['superseded']+=1
                    # Disposition classification is not a duration calculation. Receipt
                    # wall times and UTC audit times may use different naive conventions.
                    elif s.sample_status=='RESULTS_APPROVED' and decision and decision.disposition in TERMINAL and decision.disposition==r.inspection_status:
                        final['eligible']+=1;final['counts'][decision.disposition]+=1
                    else:final['pending']+=1
                loc['samples']['resample']+=int(r.resample_sequence>0)
                loc['samples'][type_key]+=1
            for t in resultmap[r.id]:
                loc['tests']['total']+=1
                loc['_attrs'].add(t.attribute_id)
                if t.result_status=='APPROVED':
                    loc['tests']['approved']+=1
                    loc['tests'][t.evaluation_status]+=1
                else:loc['tests']['unapproved']+=1
        valid=[r.resample_sequence for r in chain]==list(range(len(chain)))
        ds=[]
        for r in chain:
            d=decisions.get(r.id)
            if not d or d.disposition not in TERMINAL or d.disposition!=r.inspection_status or d.decided_at<r.receipt_datetime or not samplemap[r.id] or any(s.sample_status!='RESULTS_APPROVED' for s in samplemap[r.id]):valid=False;break
            ds.append(d)
        completed = valid and all(chain[i+1].receipt_datetime>=ds[i].decided_at for i in range(len(chain)-1))
        for row in sample_rows:
            sample_mids[row] += 1
        if completed:
            loc['_tat'].append((ds[-1].decided_at-initial.receipt_datetime).total_seconds()/3600)
    for loc in locations.values():
        loc['lifecycle']['incomplete']=dict(loc['lifecycle']['incomplete'])
        loc['coverage']={'materials':len(loc.pop('_materials')),'suppliers':len(loc.pop('_suppliers')),'specifications':len(loc.pop('_specs')),'attributes':len(loc.pop('_attrs'))}
        loc['tat']=time_metrics(loc.pop('_tat'))
        tests=loc['tests'];tests['pass_rate']=100*tests['PASS']/(tests['PASS']+tests['FAIL']) if tests['PASS']+tests['FAIL'] else None
        for key in ('workflow','release','quality','samples','tests'):loc[key]=dict(loc[key])
    return locations

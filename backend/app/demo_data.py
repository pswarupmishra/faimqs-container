import json
import random
import uuid
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import insert
from .alerts import AlertEvaluationRun
from .sqi.models import SQCBaseline

from .models import (
    DemoDataLoad, AttentionConfigAudit, AttentionEngineConfig, AttentionEvent, AttentionRunLog,
    AttributeGroup, Disposition, MasterResetArchive, Material, Plant, QualityAttribute,
    Receipt, ReceiptWorkflowLog, Sample, SmsLocation, Specification, SpecificationAttribute,
    SpecificationVersionLog, StoreLocation, Supplier, TestResult,
)


def new_id():
    return str(uuid.uuid4())


def clear_all_data(db, *, commit=True):
    """Delete application data in dependency order."""
    from .sqi.api import invalidate_snapshots
    invalidate_snapshots()
    models = [
        DemoDataLoad, AlertEvaluationRun, SQCBaseline, AttentionEvent, AttentionRunLog, AttentionConfigAudit, AttentionEngineConfig,
        ReceiptWorkflowLog, Disposition, TestResult, Sample, Receipt, SpecificationVersionLog,
        SpecificationAttribute, Specification, QualityAttribute, AttributeGroup,
        StoreLocation, SmsLocation, Plant, Supplier, Material, MasterResetArchive,
    ]
    counts = {}
    for model in models:
        counts[model.__tablename__] = db.query(model).delete(synchronize_session=False)
    if commit: db.commit()
    return counts


def _chunks(rows, size=1500):
    for index in range(0, len(rows), size):
        yield rows[index:index + size]


def load_demo_data(db, sample_count=50_100, *, anchor=None):
    """Replace demo operations atomically. sample_count is the original-MR count.

    All generated times use the same naive UTC convention. Every resample has
    a completed predecessor; only the latest approved sample may be final.
    """
    if not isinstance(sample_count,int) or sample_count<1: raise ValueError('Original MR count must be positive')
    try:
        clear_all_data(db,commit=False)
        summary=_populate_demo_data(db,sample_count,anchor or datetime.utcnow())
        url = db.get_bind().url
        db.add(DemoDataLoad(loaded_at=datetime.utcnow(), database_name=url.database or "",
                            database_host=url.host, database_port=url.port))
        db.commit()
        return summary
    except Exception:
        db.rollback()
        raise


MATERIAL_DEFS = [
    ("FA000123", "Ferro Silicon", {"SI": (70.0, 72.5, 75.0), "C": (0.0, 0.10, 0.20), "P": (0.0, 0.035, 0.05), "S": (0.0, 0.025, 0.04), "AL": (0.0, 1.2, 2.0)}),
    ("FA000124", "High Carbon Ferro Manganese", {"MN": (70.0, 75.0, 80.0), "C": (6.0, 7.0, 8.0), "SI": (0.0, 1.2, 2.0), "P": (0.0, 0.25, 0.35), "S": (0.0, 0.025, 0.05)}),
    ("FA000125", "Silico Manganese", {"MN": (60.0, 65.0, 70.0), "SI": (14.0, 16.5, 19.0), "C": (0.0, 1.5, 2.0), "P": (0.0, 0.20, 0.30), "S": (0.0, 0.025, 0.04)}),
    ("FA000126", "High Carbon Ferro Chrome", {"CR": (60.0, 65.0, 70.0), "C": (6.0, 7.0, 8.0), "SI": (0.0, 2.0, 4.0), "P": (0.0, 0.03, 0.05), "S": (0.0, 0.03, 0.05)}),
    ("FA000127", "Low Carbon Ferro Chrome", {"CR": (60.0, 65.0, 70.0), "C": (0.0, 0.05, 0.10), "SI": (0.0, 1.0, 2.0), "P": (0.0, 0.025, 0.04), "S": (0.0, 0.025, 0.04)}),
    ("FA000128", "Ferro Vanadium", {"V": (75.0, 78.0, 82.0), "C": (0.0, 0.15, 0.25), "SI": (0.0, 1.0, 2.0), "AL": (0.0, 1.0, 2.0), "P": (0.0, 0.05, 0.10)}),
    ("FA000129", "Ferro Molybdenum", {"MO": (60.0, 65.0, 70.0), "C": (0.0, 0.08, 0.15), "SI": (0.0, 0.8, 1.5), "P": (0.0, 0.03, 0.05), "S": (0.0, 0.05, 0.10)}),
    ("FA000130", "Ferro Titanium", {"TI": (65.0, 70.0, 75.0), "AL": (0.0, 4.0, 8.0), "SI": (0.0, 2.5, 5.0), "C": (0.0, 0.15, 0.25), "P": (0.0, 0.05, 0.10)}),
]
SUPPLIER_NAMES = [
    "Bharat Alloy Resources", "Deccan Ferro Minerals", "Eastern Metals & Alloys",
    "Hind Alloy Industries", "Kalinga Mineral Products", "Mahadev Ferro Alloys",
    "Narmada Metallurgical", "Odisha Alloy Corporation", "Raipur Ferro Products",
    "Shakti Minerals & Metals", "Southern Alloy Traders", "Western Ferro Resources",
]

ATTRIBUTE_NAMES = {"SI": "Silicon", "MN": "Manganese", "C": "Carbon", "P": "Phosphorus", "S": "Sulphur", "CR": "Chromium", "V": "Vanadium", "MO": "Molybdenum", "TI": "Titanium", "AL": "Aluminium"}


class DemoMasterConflict(ValueError):
    """An existing master differs from the illustrative catalogue."""


def _ensure_master(db, model, entity_type, key, values):
    row = db.query(model).filter_by(**key).one_or_none()
    if row is None:
        row = model(**key, **values)
        db.add(row)
        db.flush()
    elif any(getattr(row, field) != value for field, value in values.items()):
        raise DemoMasterConflict(f"Existing {entity_type.replace('_', ' ')} conflicts with demo catalogue: {key}. No data was changed.")
    marker = db.query(MasterResetArchive).filter_by(entity_type=entity_type, entity_id=row.id).one_or_none()
    if marker:
        db.delete(marker)
    return row


def _populate_demo_masters(db, now):
    """Create or reuse identical masters; never overwrite existing configuration."""
    plants = [
        _ensure_master(db, Plant, "plant", {"plant_code": code}, {"plant_name": name, "active": True})
        for code, name in [("VJNR", "Vijayanagar Works"), ("DLVI", "Dolvi Works")]
    ]
    locations = []
    location_defs = [(0, "SMS1", "FA_STORE", "Ferro Alloy Store"),
                     (0, "SMS2", "FA_STORE_2", "Ferro Alloy Store 2"),
                     (1, "SMS1", "FA_STORE", "Ferro Alloy Store")]
    for index, (plant_index, sms_code, store_code, store_name) in enumerate(location_defs):
        plant = plants[plant_index]
        sms = _ensure_master(db, SmsLocation, "sms_location",
                             {"plant_id": plant.id, "sms_code": sms_code},
                             {"sms_name": f"Steel Melting Shop {sms_code[-1]}", "active": True})
        store = _ensure_master(db, StoreLocation, "store_location",
                               {"sms_id": sms.id, "store_code": store_code},
                               {"store_name": store_name, "active": True})
        locations.append(dict(plant_id=plant.id, sms_id=sms.id, store_id=store.id,
                              plant_code=plant.plant_code, sms_code=sms_code, store_code=store_code,
                              store_name=store_name, index=index))

    materials = []
    for code, name, _ in MATERIAL_DEFS:
        material = _ensure_master(db, Material, "material", {"material_code": code},
                                  dict(material_name=name, material_description=name, material_category="FERRO_ALLOY",
                                       base_uom="MT", batch_managed=True, active=True))
        materials.append(dict(id=material.id, material_code=code))
    suppliers = []
    for index, name in enumerate(SUPPLIER_NAMES, start=1):
        code = f"SUP{index:03d}"
        supplier = _ensure_master(db, Supplier, "supplier", {"supplier_code": code},
                                  {"supplier_name": name, "active": True})
        suppliers.append(dict(id=supplier.id, supplier_code=code))

    group = _ensure_master(db, AttributeGroup, "attribute_group", {"group_code": "CHEMISTRY"},
                           dict(group_name="Chemical Composition", description="Ferro-alloy chemistry attributes", active=True))
    attributes = {}
    for code, name in ATTRIBUTE_NAMES.items():
        attributes[code] = _ensure_master(db, QualityAttribute, "quality_attribute", {"attribute_code": code},
                                           dict(group_id=group.id, attribute_name=name, data_type="NUMERIC", uom="%", precision_scale=3, active=True))

    spec_map = {}
    for material, (_, _, limits) in zip(materials, MATERIAL_DEFS):
        expected = {
            attributes[code].id: (Decimal(str(lsl)), Decimal(str(aim)), Decimal(str(usl)), True, sequence)
            for sequence, (code, (lsl, aim, usl)) in enumerate(limits.items(), start=1)
        }
        existing = db.query(Specification).filter_by(material_id=material["id"]).all()
        if existing:
            if len(existing) != 1:
                raise DemoMasterConflict(f"Existing specifications for {material['material_code']} differ from the demo catalogue.")
            spec = existing[0]
            actual = {a.attribute_id: (a.lsl, a.aim_value, a.usl, a.mandatory, a.display_sequence) for a in spec.attributes}
            if (spec.version != "V1" or spec.status != "APPROVED" or actual != expected
                    or len(spec.attributes) != len(expected) or any(a.target_value is not None for a in spec.attributes)
                    or spec.effective_from is None or spec.effective_from > now
                    or (spec.effective_to is not None and spec.effective_to < now)):
                raise DemoMasterConflict(f"Existing specification for {material['material_code']} differs from the demo catalogue.")
            marker = db.query(MasterResetArchive).filter_by(entity_type="specification", entity_id=spec.id).one_or_none()
            if marker:
                db.delete(marker)
        else:
            effective_from = now - timedelta(days=900)
            spec = Specification(material_id=material["id"], version="V1", status="APPROVED",
                                 effective_from=effective_from, effective_to=datetime(2099, 12, 31, 23, 59, 59),
                                 created_at=effective_from, approved_at=effective_from)
            db.add(spec)
            db.flush()
            for attribute_id, (lsl, aim, usl, mandatory, sequence) in expected.items():
                spec.attributes.append(SpecificationAttribute(attribute_id=attribute_id, lsl=lsl, aim_value=aim,
                                                             usl=usl, mandatory=mandatory, display_sequence=sequence))
            db.flush()
        spec_map[material["id"]] = {"id": spec.id, "attributes": [
            dict(id=a.id, lsl=a.lsl, aim_value=a.aim_value, usl=a.usl)
            for a in sorted(spec.attributes, key=lambda a: a.display_sequence)
        ]}
    db.flush()
    return materials, suppliers, locations, spec_map


def load_demo_master_data(db, *, anchor=None):
    """Populate the ferro-alloy catalogue atomically, without replacing transactions."""
    try:
        materials, suppliers, locations, specs = _populate_demo_masters(db, anchor or datetime.utcnow())
        summary = dict(plants=len({loc["plant_id"] for loc in locations}),
                       sms_locations=len({loc["sms_id"] for loc in locations}),
                       stores=len(locations), materials=len(materials), suppliers=len(suppliers),
                       quality_attributes=len(ATTRIBUTE_NAMES), specifications=len(specs),
                       specification_attributes=sum(len(spec["attributes"]) for spec in specs.values()))
        db.commit()
        return summary
    except Exception:
        db.rollback()
        raise


def _populate_demo_data(db, sample_count, now):
    from .receipt_identity import identity
    rng = random.Random(20261219)
    materials, suppliers, locations, spec_map = _populate_demo_masters(db, now)
    receipt_rows, sample_rows, result_rows, disposition_rows = [], [], [], []
    audit_rows=[]
    summary={'plants':len({loc['plant_id'] for loc in locations}),'locations':len(locations),'sms_locations':len(locations),'stores':len(locations),'materials':len(materials),'suppliers':len(suppliers),'attribute_groups':1,'quality_attributes':len(ATTRIBUTE_NAMES),'specifications':len(spec_map),'specification_attributes':sum(len(s['attributes']) for s in spec_map.values()),'original_mrs':sample_count,'receipts':0,'samples':0,'test_results':0,'receipts_with_exceptions':0,'resampled_mrs':0,'repeat_resampled_mrs':0,'final_samples':0,'workflow_events':0,'disposition_transitions':0,'scenario_version':2}
    sample_counter=0;receipt_counter=0
    def flush():
        if receipt_rows:db.execute(insert(Receipt),receipt_rows)
        # Explicit parent-first inserts preserve Sample.parent_sample_id FKs.
        for chunk in _chunks(sample_rows):db.execute(insert(Sample),chunk)
        for chunk in _chunks(result_rows):db.execute(insert(TestResult),chunk)
        if disposition_rows:db.execute(insert(Disposition),disposition_rows)
        for chunk in _chunks(audit_rows):db.execute(insert(ReceiptWorkflowLog),chunk)
        receipt_rows.clear();sample_rows.clear();result_rows.clear();disposition_rows.clear();audit_rows.clear()
    def audit(r,s,stage,at,changes,actor):
        audit_rows.append(dict(id=new_id(),receipt_id=r['id'],sample_id=s['id'] if s else None,sample_no=s['sample_no'] if s else None,stage=stage,changed_at=at,username=actor,display_name=actor.replace('_',' ').title(),changes_json=json.dumps([dict(field=k,before=before,after=after) for k,before,after in changes])))
        summary['workflow_events']+=1
    for index in range(sample_count):
        mi=index%len(materials) if index<24 else rng.randrange(len(materials))
        si=index%len(suppliers) if index<24 else rng.randrange(len(suppliers))
        material=materials[mi];supplier=suppliers[si];spec=spec_map[material['id']];loc=locations[index%len(locations)]
        case=index%20
        if case<8:
            outcome=rng.choices(['ACCEPTED','ACCEPTED_WITH_DEVIATION','CONDITIONALLY_ACCEPTED','REJECTED'],[76,12,4,8])[0]
            outcomes=[outcome]
        elif case<11:outcomes=['REJECTED','ACCEPTED']
        elif case<13:outcomes=['REJECTED','ACCEPTED_WITH_DEVIATION']
        elif case==13:outcomes=['REJECTED','REJECTED','ACCEPTED']
        elif case==14:outcomes=['REJECTED','ACCEPTED_WITH_DEVIATION','CONDITIONALLY_ACCEPTED']
        elif case==15:outcomes=['REJECTED','REJECTED','REJECTED','REJECTED']
        elif case==16:outcomes=['ACCEPTED','REJECTED','ACCEPTED']
        else:
            # Visible, recent backlogs across every major work stage.
            pending=['DRAFT','PENDING_SAMPLING','SAMPLING_IN_PROGRESS','SAMPLE_SENT_TO_LAB','LAB_IN_PROGRESS','RESULTS_AVAILABLE','UNDER_REVIEW','ON_HOLD'][(index//20+case)%8]
            outcomes=['REJECTED']*(case-17)+[pending]
        rounds=len(outcomes)
        summary['resampled_mrs']+=int(rounds>1);summary['repeat_resampled_mrs']+=int(rounds>2)
        full_offsets=[];starts=[];cursor=0.0
        last_stage={'DRAFT':1,'PENDING_SAMPLING':2,'SAMPLING_IN_PROGRESS':4,'SAMPLE_SENT_TO_LAB':5,'LAB_IN_PROGRESS':7,'RESULTS_AVAILABLE':9,'UNDER_REVIEW':10}.get(outcomes[-1],11)
        for sequence in range(rounds):
            starts.append(cursor)
            # Supplier queue, material testing complexity, location and retest effort.
            scale=(5+si*1.9+mi*1.6+loc['index']*2.5)*(1+sequence*.16)
            durations=[rng.uniform(.05,.4),rng.uniform(.1,.5),rng.uniform(.15,.7),rng.uniform(.1,.8),rng.uniform(.2,.9),rng.uniform(.2,1.3),rng.uniform(.8,2.8),rng.uniform(.1,.6),rng.uniform(.2,.8),rng.uniform(.2,1.2)]
            offsets=[cursor]
            for weight in durations:offsets.append(offsets[-1]+weight*scale/5)
            full_offsets.append(offsets)
            cursor=offsets[-1]+rng.uniform(2,18)*(1+si/15)
        finish=now-timedelta(hours=rng.uniform(.5,72) if case>=17 else rng.uniform(.5,729*24))
        origin=finish-timedelta(hours=full_offsets[-1][last_stage-1]+.25)
        lot=f'DEMO-{index+1:06d}'
        common={k:v for k,v in loc.items() if k in ('plant_id','sms_id','store_id','plant_code','sms_code','store_code')}
        common.update(material_id=material['id'],supplier_id=supplier['id'],supplier_batch_no=f"{supplier['supplier_code']}-{lot}",internal_batch_no=f'IB-{lot}',po_no=f'PO-{lot}',grn_no=f'GRN-{lot}',vehicle_no=f'DEMO-{index%9999:04d}')
        material_identity=identity(common);chain_quantity=round(rng.uniform(8,42),3);parent_receipt=None;parent_sample=None;previous_outcome=None
        for sequence,outcome in enumerate(outcomes):
            stage_max=last_stage if sequence==rounds-1 else 11
            times=[origin+timedelta(hours=offset) for offset in full_offsets[sequence]]
            received_at=times[0];receipt_counter+=1
            release='RELEASED' if outcome in {'ACCEPTED','ACCEPTED_WITH_DEVIATION','CONDITIONALLY_ACCEPTED'} else 'REJECTED' if outcome=='REJECTED' else 'BLOCKED'
            r=dict(id=new_id(),receipt_no=f'FA-RCV-{received_at:%Y%m%d}-{receipt_counter:06d}',material_identity=material_identity,resample_sequence=sequence,resample_of_id=parent_receipt,specification_id=spec['id'],quantity=chain_quantity,uom='MT',receipt_datetime=received_at,inspection_status=outcome,release_state=release,remarks=f'DEMO v2 | scenario {case:02d} | original MR {index+1} | sequence {sequence}',**common)
            receipt_rows.append(r);summary['receipts']+=1
            s=None
            if stage_max>=3:
                sample_counter+=1
                sample_status={3:'CREATED',4:'COLLECTED',5:'SENT_TO_LAB',6:'RECEIVED_AT_LAB',7:'TESTING',8:'TESTING',9:'RESULTS_SUBMITTED',10:'RESULTS_APPROVED',11:'RESULTS_APPROVED'}[stage_max]
                final=sequence==rounds-1 and outcome in {'ACCEPTED','ACCEPTED_WITH_DEVIATION','CONDITIONALLY_ACCEPTED','REJECTED'} and (index%10!=7)
                s=dict(id=new_id(),sample_no=f'FA-{loc["plant_code"]}-{sample_counter:06d}',receipt_id=r['id'],parent_sample_id=parent_sample,sample_type='INITIAL' if sequence==0 else 'CONFIRMATORY' if sequence>=2 and index%2==0 else 'RETEST',sample_status=sample_status,is_final=final,finalized_at=times[10]+timedelta(minutes=5) if final else None,finalized_by=f'demo_qa_{loc["index"]+1:02d}' if final else None,sample_datetime=times[2],sampling_location=loc['store_name'],sampling_method='Composite',remarks='Synthetic demo sample; limits are illustrative')
                sample_rows.append(s);summary['samples']+=1;summary['final_samples']+=int(final)
                if stage_max>=8:
                    fail=outcome in {'REJECTED','ACCEPTED_WITH_DEVIATION'} or outcome in {'CONDITIONALLY_ACCEPTED','ON_HOLD'} and index%2==0
                    failing_attribute=(index+sequence)%len(spec['attributes'])
                    for ai,attr in enumerate(spec['attributes']):
                        lsl,aim,usl=map(float,(attr['lsl'],attr['aim_value'],attr['usl']))
                        width=usl-lsl
                        val=usl+width*rng.uniform(.03,.25) if fail and ai==failing_attribute else max(lsl+width*.005,min(usl-width*.005,rng.gauss(aim,width/(12+si%3))))
                        val=round(val,6);evaluation='PASS' if lsl<=val<=usl else 'FAIL'
                        result_rows.append(dict(id=new_id(),sample_id=s['id'],specification_attribute_id=attr['id'],numeric_result=val,evaluation_status=evaluation,result_status='APPROVED' if stage_max>=10 else 'SUBMITTED' if stage_max==9 else 'DRAFT',entered_at=times[7]))
                        summary['test_results']+=1
                    summary['receipts_with_exceptions']+=int(fail)
            actor_store=f'demo_store_{loc["index"]+1:02d}';actor_lab=f'demo_lab_{1+si%4:02d}';actor_qa=f'demo_qa_{loc["index"]+1:02d}'
            transitions=[('Inspection status',None,'DRAFT'),('Inspection status','DRAFT','PENDING_SAMPLING'),('Inspection status','PENDING_SAMPLING','SAMPLING_IN_PROGRESS'),('Sample status','CREATED','COLLECTED'),('Sample status','COLLECTED','SENT_TO_LAB'),('Sample status','SENT_TO_LAB','RECEIVED_AT_LAB'),('Sample status','RECEIVED_AT_LAB','TESTING'),('Lab results',None,'Saved demo chemistry'),('Sample status','TESTING','RESULTS_SUBMITTED'),('Sample status','RESULTS_SUBMITTED','RESULTS_APPROVED'),('Inspection status','UNDER_REVIEW',outcome)]
            for stage in range(1,stage_max+1):
                changes=[transitions[stage-1]]
                if stage==1:changes += [('Material ID',None,material_identity),('Sampling sequence',None,str(sequence)),('Resampling source receipt ID',None,parent_receipt)]
                if stage==3:changes += [('Sample number',None,s['sample_no']),('Sample type',None,s['sample_type'])]
                if stage in (5,6,9,10):changes += [('Inspection status',{5:'SAMPLING_IN_PROGRESS',6:'SAMPLE_SENT_TO_LAB',9:'LAB_IN_PROGRESS',10:'RESULTS_AVAILABLE'}[stage],{5:'SAMPLE_SENT_TO_LAB',6:'LAB_IN_PROGRESS',9:'RESULTS_AVAILABLE',10:'UNDER_REVIEW'}[stage])]
                if stage==11:changes += [('Release state','BLOCKED',release)]
                audit(r,s if stage>=3 else None,stage,times[stage-1],changes,actor_store if stage<=5 else actor_lab if stage<=9 else actor_qa)
            if stage_max==11:
                disposition_rows.append(dict(id=new_id(),receipt_id=r['id'],disposition=outcome,reason_text=None if outcome=='ACCEPTED' else f'DEMO v2: {outcome}; reviewed against locked illustrative specification',decided_at=times[10]))
                summary['disposition_transitions']+=int(previous_outcome is not None and previous_outcome!=outcome)
                if s and s['is_final']:audit(r,s,11,s['finalized_at'],[('Final sample','False','True'),('Final designation','Not final','Final')],actor_qa)
            parent_receipt=r['id'];parent_sample=s['id'] if s else None;previous_outcome=outcome
        if len(receipt_rows)>=700:flush()
    flush()
    return summary


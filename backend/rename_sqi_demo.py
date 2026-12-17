"""Normalize the existing synthetic SQI masters without recreating data or baselines."""
from argparse import ArgumentParser
from sqlalchemy.orm import Session
from app.database import get_engine
from app.models import Supplier, Material, QualityAttribute, AttributeGroup, Plant, SmsLocation, StoreLocation, Receipt, Sample

SUPPLIER_NAMES = {
    'A': ('SUP001', 'Bharat Alloy Resources'),
    'B': ('SUP002', 'Deccan Ferro Minerals'),
    'C': ('SUP003', 'Eastern Metals & Alloys'),
}
MATERIAL_NAMES = {
    'FEMN-HC': ('FA000124', 'High Carbon Ferro Manganese'),
    'FEMN-LC': ('FA000131', 'Low Carbon Ferro Manganese'),
    'SIMN': ('FA000125', 'Silico Manganese'),
    'FECR-HC': ('FA000126', 'High Carbon Ferro Chrome'),
}
ELEMENT_NAMES = {'C':'Carbon','MN':'Manganese','SI':'Silicon','P':'Phosphorus','S':'Sulphur','CR':'Chromium'}
OLD_SUPPLIER_NAMES = {'A':'SQI DEMO A - Stable reference','B':'SQI DEMO B - Process drift','C':'SQI DEMO C - Special causes and baseline review'}
OLD_MATERIAL_NAMES = {'FEMN-HC':'FeMn HC','FEMN-LC':'FeMn LC','SIMN':'SiMn','FECR-HC':'FeCr HC'}
DESCRIPTION = 'Synthetic training grade, not a commercial specification'

def normalize_demo_names(db, apply=False):
    """Preflight all mappings and refuse conflicts before any write. Caller commits."""
    plans=[]; missing=[]; collisions=[]; retained=[]
    def plan(model, code, name, old_code, old_name, new_code, new_name, scope=(), identity=None):
        old=db.query(model).filter(*scope,getattr(model,code)==old_code).one_or_none()
        new=db.query(model).filter(*scope,getattr(model,code)==new_code).one_or_none()
        if old is None:
            if new is not None and getattr(new,name)==new_name and (identity is None or identity(new)):
                retained.append(new_code);return new
            missing.append(old_code);return None
        if getattr(old,name)!=old_name or (identity is not None and not identity(old)):
            collisions.append(f'{old_code}: does not match the original demo identity');return None
        if new is not None:
            collisions.append(f'{new_code}: already used by another record; no merge permitted');return None
        plans.append((old,code,name,old_code,new_code,new_name));return old
    # Require either the complete original supplier set or the complete converted set.
    for k,(code,name) in SUPPLIER_NAMES.items():
        plan(Supplier,'supplier_code','supplier_name','SQIDEMO-'+k,OLD_SUPPLIER_NAMES[k],code,name)
    for k,(code,name) in MATERIAL_NAMES.items():
        plan(Material,'material_code','material_name','SQIDEMO-'+k,'SQI DEMO '+OLD_MATERIAL_NAMES[k],code,name,identity=lambda r:r.material_description==DESCRIPTION)
    group=plan(AttributeGroup,'group_code','group_name','SQIDEMO-CHEM','SQI Demo Chemical Composition','CHEMISTRY','Chemical Composition')
    for code,name in ELEMENT_NAMES.items():
        plan(QualityAttribute,'attribute_code','attribute_name','SQIDEMO-'+code,name+' (SQI DEMO)',code,name,identity=lambda r:group is not None and r.group_id==group.id)
    plant=plan(Plant,'plant_code','plant_name','SQIDEMO-PLANT','SQI DEMO Plant','VJNR','Vijayanagar Works')
    sms=plan(SmsLocation,'sms_code','sms_name','SQIDEMO-SMS','SQI DEMO SMS','SMS1','Steel Melting Shop 1',scope=(SmsLocation.plant_id==plant.id,)) if plant else None
    store=plan(StoreLocation,'store_code','store_name','SQIDEMO-STORE','SQI DEMO Store','FA_STORE','Ferro Alloy Store',scope=(StoreLocation.sms_id==sms.id,)) if sms else None
    if missing or collisions:
        raise ValueError('No changes made. '+'; '.join((['Missing or unrecognized demo records: '+', '.join(missing)] if missing else [])+collisions))
    # Do not treat an ordinary master set as a converted dataset: verify synthetic material marker above,
    # and reject mixed states (the original conversion is atomic).
    if plans and retained:
        raise ValueError('Mixed old/new master names; refusing to modify a partially converted or conflicting database.')
    report={'renamed':[f'{old} -> {new} · {name}' for _,_,_,old,new,name in plans], 'already_normalized':len(retained), 'receipt_location_updates':0,'sample_location_updates':0}
    if not apply or not plans:return report
    for row,code,name,old,new,new_name in plans:
        setattr(row,code,new);setattr(row,name,new_name)
    # Synchronize redundant location code columns only for receipts referencing the demo location IDs.
    for idcol,codecol,ident,old,new in [(Receipt.plant_id,Receipt.plant_code,plant.id,'SQIDEMO-PLANT','VJNR'),(Receipt.sms_id,Receipt.sms_code,sms.id,'SQIDEMO-SMS','SMS1'),(Receipt.store_id,Receipt.store_code,store.id,'SQIDEMO-STORE','FA_STORE')]:
        report['receipt_location_updates']+=db.query(Receipt).filter(idcol==ident,codecol==old).update({codecol:new},synchronize_session=False)
    report['sample_location_updates']=db.query(Sample).filter(Sample.receipt_id.in_(db.query(Receipt.id).filter(Receipt.store_id==store.id)),Sample.sampling_location=='SQI DEMO Store').update({Sample.sampling_location:'Ferro Alloy Store'},synchronize_session=False)
    db.flush()
    return report

def main():
    p=ArgumentParser(description=__doc__);p.add_argument('--apply',action='store_true',help='Commit the naming-only update; default is preview');args=p.parse_args()
    engine=get_engine();print('Target:',engine.url.render_as_string(hide_password=True))
    with Session(engine) as db:
        try:
            report=normalize_demo_names(db,apply=args.apply)
            for row in report['renamed']:print(row)
            print('Masters to rename:',len(report['renamed']),'Already normalized:',report['already_normalized'])
            if args.apply:
                db.commit();print('Naming update committed. IDs, test results, specifications and approved baselines retained.')
            else:
                db.rollback();print('Preview only. Run again with --apply to save.')
        except Exception as e:
            db.rollback();raise SystemExit('Naming update refused / rolled back: '+str(e)) from e

if __name__=='__main__':main()

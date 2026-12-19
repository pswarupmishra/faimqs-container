"""Excel specification review and atomic, immutable version creation."""
from io import BytesIO
from zipfile import ZipFile,BadZipFile
from decimal import Decimal,InvalidOperation
from datetime import datetime
import hashlib,json,re
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import joinedload
from openpyxl import Workbook,load_workbook
from openpyxl.styles import Font,PatternFill,Alignment
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.workbook.defined_name import DefinedName
from .models import Material,AttributeGroup,QualityAttribute,Specification,SpecificationAttribute,SpecificationVersionLog,MasterResetArchive

HEADERS=['Material code','Material name','Attribute group','Attribute code','Attribute name','Data type','Unit','Minimum','Aim','Maximum','Target','Mandatory','Display order','Change note']
MAX_BYTES=5*1024*1024
MAX_ROWS=2000

def current(db,model,kind):
    archived=db.query(MasterResetArchive.entity_id).filter(MasterResetArchive.entity_type==kind)
    return db.query(model).filter(~model.id.in_(archived))

def masters(db):
    materials=current(db,Material,'material').filter(Material.active.is_(True)).order_by(Material.material_code).all()
    groups=current(db,AttributeGroup,'attribute_group').filter(AttributeGroup.active.is_(True)).order_by(AttributeGroup.group_code).all()
    group_ids={g.id for g in groups}
    attributes=current(db,QualityAttribute,'quality_attribute').filter(QualityAttribute.active.is_(True)).order_by(QualityAttribute.attribute_code).all()
    attributes=[a for a in attributes if a.group_id in group_ids]
    return materials,groups,attributes

def version_rows(db,material_id):
    return current(db,Specification,'specification').options(joinedload(Specification.attributes)).filter(Specification.material_id==material_id).order_by(Specification.created_at,Specification.id).all()

def next_version(versions):
    nums=[int(m.group(1)) for v in versions if (m:=re.fullmatch(r'V(\d+)',v.version,re.I))]
    return f'V{max(nums,default=0)+1}'

def template(db,material_id=None):
    materials,groups,attrs=masters(db);gm={g.id:g for g in groups};am={a.id:a for a in attrs}
    wb=Workbook();ws=wb.active;ws.title='Specifications';ws.append(HEADERS)
    selected=next((m for m in materials if m.id==material_id),None)
    if material_id and not selected:raise HTTPException(400,'Select an active configured material')
    versions=version_rows(db,material_id) if selected else []
    source=next((v for v in reversed(versions) if v.status in {'APPROVED','APPROVED_HISTORY'}),None)
    if source:
        for item in sorted(source.attributes,key=lambda a:(a.display_sequence,a.id)):
            a=am.get(item.attribute_id)
            if not a:continue
            ws.append([selected.material_code,selected.material_name,gm[a.group_id].group_code,a.attribute_code,a.attribute_name,a.data_type,a.uom,float(item.lsl) if item.lsl is not None else None,float(item.aim_value) if item.aim_value is not None else None,float(item.usl) if item.usl is not None else None,item.target_value,'Yes' if item.mandatory else 'No',item.display_sequence,None])
    instructions=wb.create_sheet('Instructions')
    for row in [ ['FAIQMS specification upload'],['Fill Specifications. One row per material and attribute. Keep headers unchanged.'],['Codes must match active Configuration masters. Reference tabs contain the available dimensions.'],['For a selected material, the template starts from its latest approved specification.'],['Each material is a complete replacement specification. Omitted attributes are removed from its NEW version only.'],['Versions and effective dates are assigned automatically at confirmation. Existing receipt specifications remain unchanged.'],['Numeric attributes require Aim. Minimum <= Aim <= Maximum when limits exist. Up to 6 decimal places.'],['Category / Yes-No attributes require a valid Target and blank numeric limits.'],['Mandatory: Yes or No. Display order: positive integer, unique within material.'],['No formulas, macros or external links. Maximum 2,000 data rows and 5 MB.'],['Upload to review. Red cells must be corrected in Excel and uploaded again. Nothing is saved until confirmation.'],['Change note is optional and must be identical on all rows for a material.'] ]:instructions.append(row)
    ms=wb.create_sheet('Materials');ms.append(['Material code','Material name','Category','Base unit'])
    for m in materials:ms.append([m.material_code,m.material_name,m.material_category,m.base_uom])
    gs=wb.create_sheet('Attribute groups');gs.append(['Group code','Group name'])
    for g in groups:gs.append([g.group_code,g.group_name])
    ats=wb.create_sheet('Attributes');ats.append(['Attribute code','Attribute name','Group code','Data type','Unit','Precision','Test method','Allowed targets'])
    for a in attrs:ats.append([a.attribute_code,a.attribute_name,gm[a.group_id].group_code,a.data_type,a.uom,a.precision_scale,a.test_method,a.category_options])
    for name,sheet,count,col in [('MaterialCodes','Materials',len(materials),'A'),('GroupCodes','Attribute groups',len(groups),'A'),('AttributeCodes','Attributes',len(attrs),'A')]:
        if count:wb.defined_names.add(DefinedName(name,attr_text=f"'{sheet}'!${col}$2:${col}${count+1}"))
    for col,formula in [('A','=MaterialCodes'),('C','=GroupCodes'),('D','=AttributeCodes'),('L','"Yes,No"')]:
        dv=DataValidation(type='list',formula1=formula,allow_blank=True);dv.errorTitle='Choose a configured value';dv.error='Use a value from the reference tabs.';dv.showErrorMessage=True;ws.add_data_validation(dv);dv.add(f'{col}2:{col}{MAX_ROWS+1}')
    for sheet in wb:
        sheet.freeze_panes='A2';sheet.sheet_view.showGridLines=False
        for row in sheet:
            for cell in row:
                if isinstance(cell.value,str):cell.data_type='s'
        for cell in sheet[1]:cell.font=Font(name='Aptos',bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='466B99');cell.alignment=Alignment(wrap_text=True,vertical='center')
        sheet.row_dimensions[1].height=30
        for row in sheet.iter_rows(min_row=2):
            for cell in row:cell.font=Font(name='Aptos',size=11,color='346BB0' if sheet==ws else '53647A');cell.alignment=Alignment(vertical='top',wrap_text=True)
        for col in sheet.columns:sheet.column_dimensions[col[0].column_letter].width=24
        if sheet!=instructions:sheet.auto_filter.ref=sheet.dimensions
    instructions.column_dimensions['A'].width=115
    ws.column_dimensions['B'].width=30;ws.column_dimensions['E'].width=28;ws.column_dimensions['N'].width=40
    for row in ws.iter_rows(min_row=2,max_row=max(20,ws.max_row),min_col=8,max_col=10):
        for cell in row:cell.number_format='0.######'
    out=BytesIO();wb.save(out);return out.getvalue()

def parse(content):
    if len(content)>MAX_BYTES:raise HTTPException(413,'Workbook exceeds 5 MB')
    try:
        with ZipFile(BytesIO(content)) as z:
            if sum(x.file_size for x in z.infolist())>30*1024*1024:raise HTTPException(413,'Expanded workbook exceeds 30 MB')
            if any('vbaproject' in x.filename.lower() or x.filename.startswith('xl/externalLinks/') for x in z.infolist()):raise HTTPException(400,'Macros and external links are not supported')
        wb=load_workbook(BytesIO(content),read_only=True,data_only=False,keep_links=False)
        try:
            if 'Specifications' not in wb.sheetnames:raise HTTPException(400,'Specifications sheet is missing. Download a fresh template.')
            ws=wb['Specifications']
            if ws.max_row>MAX_ROWS+1 or ws.max_column>len(HEADERS):raise HTTPException(400,'Too many rows or unexpected columns')
            header=[c.value for c in next(ws.iter_rows(min_row=1,max_row=1,max_col=len(HEADERS)))]
            if header!=HEADERS:raise HTTPException(400,'Column headers do not match the template')
            rows=[]
            for row_number,cells in enumerate(ws.iter_rows(min_row=2,max_col=len(HEADERS)),start=2):
                if all(c.value is None or str(c.value).strip()=='' for c in cells):continue
                values={h:('' if c.value is None else str(c.value).strip()) for h,c in zip(HEADERS,cells)}
                errors={h:'Formulas are not supported. Enter a value.' for h,c in zip(HEADERS,cells) if c.data_type=='f'}
                rows.append({'row':row_number,'values':values,'errors':errors})
            if not rows:raise HTTPException(400,'No specification rows found')
            return rows
        finally:wb.close()
    except HTTPException:raise
    except Exception as e:raise HTTPException(400,'Unable to read this .xlsx workbook. Download a fresh template.') from e

def review(content,db):
    rows=parse(content);materials,groups,attrs=masters(db)
    mm={m.material_code.upper():m for m in materials};gm={g.group_code.upper():g for g in groups};am={a.attribute_code.upper():a for a in attrs}
    seen={};orders={};normalized={};notes={};summaries=[]
    for row in rows:
        v=row['values'];e=row['errors'];m=mm.get(v['Material code'].upper());g=gm.get(v['Attribute group'].upper());a=am.get(v['Attribute code'].upper())
        if not m:e['Material code']='Unknown or inactive material code'
        elif v['Material name']!=m.material_name:e['Material name']='Must match the configured material name'
        if not g:e['Attribute group']='Unknown or inactive attribute group'
        if not a:e['Attribute code']='Unknown, inactive or ungrouped attribute'
        else:
            if g and a.group_id!=g.id:e['Attribute group']='This attribute belongs to another group'
            for field,expected in [('Attribute name',a.attribute_name),('Data type',a.data_type),('Unit',a.uom or '')]:
                if v[field]!=expected:e[field]=f'Must match Configuration: {expected or "blank"}'
        if v['Mandatory'].lower() not in {'yes','no'}:e['Mandatory']='Enter Yes or No'
        try:
            order=int(v['Display order'])
            if order<1 or order>MAX_ROWS:raise ValueError()
        except ValueError:order=0;e['Display order']='Enter a positive whole number up to 2000'
        nums={}
        for field in ['Minimum','Aim','Maximum']:
            value=v[field]
            try:
                n=Decimal(value) if value else None
                if n is not None and (not n.is_finite() or abs(n)>=Decimal('1e12') or n.as_tuple().exponent < -6):raise InvalidOperation()
                nums[field]=n
            except InvalidOperation:e[field]='Enter a finite number with at most 12 integer and 6 decimal digits';nums[field]=None
        if a and a.data_type=='NUMERIC':
            if nums['Aim'] is None:e.setdefault('Aim','Aim is required for numeric attributes')
            if v['Target']:e['Target']='Leave target blank for numeric attributes'
            lo,aim,hi=nums['Minimum'],nums['Aim'],nums['Maximum']
            if lo is not None and hi is not None and lo>hi:e['Minimum']='Minimum cannot exceed Maximum';e['Maximum']='Maximum cannot be below Minimum'
            if aim is not None and lo is not None and aim<lo:e['Aim']='Aim cannot be below Minimum'
            if aim is not None and hi is not None and aim>hi:e['Aim']='Aim cannot exceed Maximum'
        elif a:
            for field in nums:
                if v[field]:e[field]='Numeric limits must be blank for this data type'
            options=(a.category_options or '').split('|') if a.category_options else ['Yes','No'] if a.data_type=='BOOLEAN' else []
            if not v['Target'] or (options and v['Target'] not in options):e['Target']='Enter a configured target'+(': '+', '.join(options) if options else '')
        for field,value in v.items():
            if len(value)>1000:e[field]='Cell values must not exceed 1000 characters'
        if m and a:
            key=(m.id,a.id)
            if key in seen:e['Attribute code']='Duplicate attribute for material';seen[key]['errors']['Attribute code']='Duplicate attribute for material'
            else:seen[key]=row
            key=(m.id,order)
            if order and key in orders:e['Display order']='Display order must be unique within material';orders[key]['errors']['Display order']='Display order must be unique within material'
            else:orders[key]=row
            notes.setdefault(m.id,set()).add(v['Change note'])
            normalized.setdefault(m.id,[]).append({'attribute_id':a.id,'mandatory':v['Mandatory'].lower()=='yes','lsl':nums['Minimum'],'aim_value':nums['Aim'],'usl':nums['Maximum'],'target_value':v['Target'] or None,'display_sequence':order})
    snapshots=[]
    for mid,items in normalized.items():
        versions=version_rows(db,mid);previous=next((v for v in reversed(versions) if v.status in {'APPROVED','APPROVED_HISTORY'}),None)
        m=next(m for m in materials if m.id==mid)
        if len(notes[mid])>1:
            for row in rows:
                if row['values']['Material code'].upper()==m.material_code.upper():row['errors']['Change note']='Use the same change note for every row of this material'
        removed=len({a.attribute_id for a in previous.attributes}-{i['attribute_id'] for i in items}) if previous else 0
        summaries.append({'material_id':mid,'material':m.material_name,'code':m.material_code,'previous_version':previous.version if previous else None,'next_version':next_version(versions),'attributes':len(items),'removed':removed,'change_note':next(iter(notes[mid]))})
        snapshots.append((mid,[(v.id,v.version,v.status,[(a.attribute_id,a.mandatory,str(a.lsl),str(a.aim_value),str(a.usl),a.target_value,a.display_sequence) for a in sorted(v.attributes,key=lambda a:a.id)]) for v in versions]))
    master_snapshot=([(m.id,m.material_code,m.material_name) for m in materials],[(g.id,g.group_code) for g in groups],[(a.id,a.group_id,a.attribute_code,a.attribute_name,a.data_type,a.uom,a.category_options) for a in attrs])
    fingerprint=hashlib.sha256(json.dumps([hashlib.sha256(content).hexdigest(),master_snapshot,snapshots],sort_keys=True,default=str).encode()).hexdigest()
    return {'rows':rows,'materials':summaries,'error_count':sum(len(r['errors']) for r in rows),'valid':not any(r['errors'] for r in rows),'fingerprint':fingerprint,'headers':HEADERS},normalized

def commit(content,fingerprint,db,actor):
    try:
        if db.get_bind().dialect.name=='postgresql':db.execute(text('LOCK TABLE specifications IN SHARE ROW EXCLUSIVE MODE'))
        checked,normalized=review(content,db)
        if not checked['valid']:raise HTTPException(422,'Upload has validation errors. Review and upload a corrected workbook.')
        if checked['fingerprint']!=fingerprint:raise HTTPException(409,'Workbook or Configuration changed after review. Review the upload again before saving.')
        now=datetime.utcnow();created=[]
        for summary in checked['materials']:
            mid=summary['material_id'];versions=version_rows(db,mid);previous=next((v for v in reversed(versions) if v.status in {'APPROVED','APPROVED_HISTORY'}),None)
            for old in versions:
                if old.status=='APPROVED':old.status='APPROVED_HISTORY'
            spec=Specification(material_id=mid,version=summary['next_version'],status='APPROVED',effective_from=now,effective_to=datetime(2099,12,31,23,59,59),created_at=now,approved_at=now);db.add(spec);db.flush()
            for item in normalized[mid]:db.add(SpecificationAttribute(specification_id=spec.id,**item))
            db.add(SpecificationVersionLog(material_id=mid,previous_specification_id=previous.id if previous else None,new_specification_id=spec.id,previous_version=previous.version if previous else None,new_version=spec.version,change_summary=json.dumps({'source':'EXCEL','total_attributes':len(normalized[mid]),'removed':summary['removed'],'note':summary['change_note']}),changed_by=actor,changed_at=now))
            created.append({'id':spec.id,'material':summary['material'],'version':spec.version})
        db.commit();return {'created':created}
    except Exception:
        db.rollback();raise

"""One bulk numeric-result query, with at most 14 preceding points per cell."""
from sqlalchemy.orm import aliased
from sqlalchemy import select, func, case, and_, or_
from ..models import Receipt as R, Sample as S, TestResult as T, SpecificationAttribute as SA, Specification as SP, QualityAttribute as A, AttributeGroup as G, Material as M, Supplier as V, MasterResetArchive

MAX_OBSERVATIONS=1_000_000

def chemistry():
    return and_(A.data_type=='NUMERIC',or_(func.upper(G.group_code).in_(['CHEMISTRY','CHEMICAL','CHEMICAL_COMPOSITION']),func.lower(G.group_name).like('%chem%')))

def spec_conditions(mode,version):
    if mode=='CURRENT':
        # Match FAiQMS current version semantics: most recent approved creation.
        other=SP.__table__.alias('newer_spec')
        archived=select(MasterResetArchive.entity_id).where(MasterResetArchive.entity_type=='specification')
        return [SP.status=='APPROVED',~SP.id.in_(archived),~select(other.c.id).where(other.c.material_id==SP.material_id,other.c.status=='APPROVED',~other.c.id.in_(archived),or_(other.c.created_at>SP.created_at,and_(other.c.created_at==SP.created_at,other.c.id>SP.id))).exists()]
    if mode=='HISTORICAL': return [SP.version==version]
    return []

def extract(db, suppliers, start, end, population, mode='CROSS', version=None, material=None, attribute=None, context=True, date_basis="mr", *, compact=False):
    if (compact and population == "FIRST" and date_basis == "legacy" and
            mode == "CROSS" and not context and not material and not attribute and
            db.get_bind().dialect.name == "postgresql"):
        return first_points(db, suppliers, start, end)
    original = aliased(R)
    # The unique (material_identity, resample_sequence) key guarantees that
    # joining sequence zero cannot multiply chemistry observations.
    mr_date = original.receipt_datetime
    # Result entry is the event attached to a specific chemistry observation.
    clock = {'mr':func.coalesce(mr_date,R.receipt_datetime), 'sample':S.sample_datetime,
             'event':T.entered_at, 'legacy':R.receipt_datetime}[date_basis]
    rf=[M.material_category=='FERRO_ALLOY']
    if suppliers: rf.append(R.supplier_id.in_(suppliers))
    if material: rf.append(R.material_id==material)

    # Pick samples before result join; never replace an unapproved first sample with a retest.
    sq=select(S.id.label('sid'),S.receipt_id,func.row_number().over(partition_by=func.coalesce(R.material_identity,R.id),order_by=(S.sample_datetime.asc(),S.id.asc()) if population=='FIRST' else (R.resample_sequence.desc(),S.sample_datetime.desc(),S.id.desc())).label('rn')).join(R,R.id==S.receipt_id).join(M,M.id==R.material_id).where(*rf)
    if population=='FIRST': sq=sq.where(S.sample_type=='INITIAL',S.parent_sample_id.is_(None),R.resample_sequence==0)
    elif population=='FINAL': sq=sq.where(S.is_final.is_(True),S.sample_status=='RESULTS_APPROVED')
    elif population=='RESAMPLES': sq=sq.where(or_(S.parent_sample_id.is_not(None),S.sample_type!='INITIAL',R.resample_sequence>0))
    candidates=sq.cte('sqi_samples')
    q=select(R.supplier_id,R.material_id,A.id.label('attribute_id'),R.id.label('receipt_id'),func.coalesce(R.material_identity,R.id).label('material_identity'),R.receipt_no,R.grn_no,clock.label('date'),S.id.label('sample_id'),S.sample_no,S.sample_datetime,S.sample_type,S.is_final,T.id.label('result_id'),T.numeric_result.label('value'),SA.lsl,SA.usl,SP.id.label('specification_id'),SP.version).select_from(candidates).join(S,S.id==candidates.c.sid).join(R,R.id==S.receipt_id).join(T,T.sample_id==S.id).join(SA,and_(SA.id==T.specification_attribute_id,SA.specification_id==R.specification_id)).join(SP,SP.id==R.specification_id).join(A,A.id==SA.attribute_id).join(G,G.id==A.group_id).where(T.result_status=='APPROVED',T.numeric_result.is_not(None),chemistry(),*spec_conditions(mode,version))
    if date_basis == 'mr':
        q=q.outerjoin(original,and_(original.material_identity==R.material_identity,
                                    original.resample_sequence==0))
    q=q.where(clock<end)
    if not context: q=q.where(clock>=start)
    if population in ('FIRST','FINAL'): q=q.where(candidates.c.rn==1)
    if attribute: q=q.where(A.id==attribute)
    observations=q.cte('sqi_observations')
    c=observations.c
    if context:
        ranked=select(*c,func.row_number().over(partition_by=(c.supplier_id,c.material_id,c.attribute_id,case((c.date<start,1),else_=0)),order_by=(c.date.desc(),c.sample_datetime.desc(),c.receipt_id.desc(),c.sample_id.desc(),c.result_id.desc())).label('context_rank')).cte('sqi_ranked')
        q=select(*(ranked.c[k] for k in c.keys())).where(or_(ranked.c.date>=start,ranked.c.context_rank<=14))
    else: q=select(*c)
    q=q.order_by('supplier_id','material_id','attribute_id','date','sample_datetime','receipt_id','sample_id','result_id').limit(MAX_OBSERVATIONS+1)
    rows=db.execute(q).all()
    if len(rows)>MAX_OBSERVATIONS: raise ValueError('Analysis exceeds 1,000,000 observations; narrow supplier or date filters.')
    return rows


def first_points(db, suppliers, start, end):
    """Narrow projection for the rolling first-sample policy on Home.

    There is exactly one sequence-zero receipt per MID. Select its first
    initial sample *before* looking at approvals. A result cannot substitute
    for an earlier sample with missing or unapproved values.
    """
    from collections import namedtuple
    first = (select(S.receipt_id, S.id, S.sample_no, S.sample_datetime)
             .where(S.sample_type == 'INITIAL', S.parent_sample_id.is_(None))
             .distinct(S.receipt_id).order_by(S.receipt_id, S.sample_datetime, S.id)
             .subquery())
    samples = (select(R.id, R.supplier_id, R.material_id, R.material_identity,
                      R.receipt_no, R.receipt_datetime, first.c.id.label('sample_id'), first.c.sample_no,
                      first.c.sample_datetime, R.specification_id)
               .join(first, first.c.receipt_id == R.id).join(M, M.id == R.material_id)
               .where(R.resample_sequence == 0, M.material_category == 'FERRO_ALLOY',
                      R.receipt_datetime >= start, R.receipt_datetime < end))
    if suppliers:
        samples = samples.where(R.supplier_id.in_(suppliers))
    # Return only one set of sample metadata for all attributes. The result
    # ordering below is the same as extract() within each alert series.
    chemistry_values = (select(T.sample_id, SA.specification_id, A.id.label('attribute_id'), T.numeric_result, T.id.label('result_id'))
                        .select_from(T).join(SA, SA.id == T.specification_attribute_id)
                        .join(A, A.id == SA.attribute_id).join(G, G.id == A.group_id)
                        .where(T.result_status == 'APPROVED', T.numeric_result.is_not(None), chemistry()))
    sample = samples.subquery()
    result = chemistry_values.subquery()
    # Group the approved values by sample, reducing repeated metadata over
    # the database connection. Explicit result order keeps all arrays aligned.
    from sqlalchemy.dialects.postgresql import aggregate_order_by
    grouped = (select(result.c.sample_id, result.c.specification_id,
                      func.array_agg(aggregate_order_by(result.c.attribute_id,result.c.result_id)).label('attributes'),
                      func.array_agg(aggregate_order_by(result.c.numeric_result,result.c.result_id)).label('values_array'))
               .group_by(result.c.sample_id, result.c.specification_id).subquery())
    query = (select(sample,grouped.c.attributes, grouped.c.values_array)
             .join(grouped,and_(grouped.c.sample_id==sample.c.sample_id,
                                grouped.c.specification_id==sample.c.specification_id))
             .order_by(sample.c.supplier_id,sample.c.material_id,sample.c.receipt_datetime,
                       sample.c.sample_datetime,sample.c.id,sample.c.sample_id))
    point = namedtuple("FirstPoint", "receipt_id supplier_id material_id material_identity receipt_no date sample_id sample_no attribute_id value")
    count = 0
    for row in db.execute(query):
        count += len(row[10])
        if count > MAX_OBSERVATIONS:
            raise ValueError('Analysis exceeds 1,000,000 observations; narrow supplier or date filters.')
        metadata = row[:8]
        for attribute, value in zip(row.attributes, row.values_array, strict=True):
            yield point(*metadata, attribute, value)

import unittest
from datetime import datetime,timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi import HTTPException
from app.database import Base
from app.demo_data import load_demo_data
from app.models import Receipt,Sample
from app.report_scope import receipt_scope,selected_samples,parse_scope

class ReportScopeTests(unittest.TestCase):
 def setUp(self):
  self.engine=create_engine('sqlite://');Base.metadata.create_all(self.engine);self.db=sessionmaker(bind=self.engine)();load_demo_data(self.db,sample_count=12,anchor=datetime(2026,12,20))
 def tearDown(self):self.db.close();self.engine.dispose()
 def test_final_is_explicit_and_receipts_are_not_multiplied(self):
  samples=self.db.query(Sample).all()
  for sample in samples:sample.is_final=False
  for sample in samples[:2]:sample.is_final=True
  self.db.commit()
  self.assertEqual(set(self.db.execute(selected_samples('final')).scalars()),{s.id for s in samples[:2]})
  self.assertEqual({r.id for r in self.db.query(Receipt).filter(*receipt_scope(None,'final'))},{s.receipt_id for s in samples[:2]})
 def test_latest_uses_global_sequence_including_parallel_samples(self):
  chain=self.db.query(Receipt).filter(Receipt.resample_sequence>0).first()
  if chain is None:self.fail('Demo fixture must contain resampling')
  rows=self.db.query(Receipt).filter_by(material_identity=chain.material_identity).all();latest=max(rows,key=lambda r:(r.resample_sequence,r.receipt_datetime,r.id))
  original=latest.samples[0]
  columns={c.name:getattr(original,c.name) for c in Sample.__table__.columns if c.name!='id'}
  columns['sample_no']='parallel-latest-sample'
  parallel=Sample(**columns);self.db.add(parallel);self.db.commit()
  chosen=set(self.db.execute(selected_samples('latest')).scalars())
  self.assertIn(parallel.id,chosen)
  for row in rows:
   for sample in row.samples:self.assertEqual(sample.id in chosen,row.id==latest.id)
  # Narrowing to an older receipt's date/location must not reclassify it as latest.
  for row in rows:
   if row.id!=latest.id:self.assertEqual(self.db.query(Receipt).filter(Receipt.id==row.id,*receipt_scope(None,'latest')).count(),0)
 def test_locations_empty_and_unknown_are_not_all(self):
  self.assertEqual(self.db.query(Receipt).filter(*receipt_scope('')).count(),0)
  self.assertEqual(self.db.query(Receipt).filter(*receipt_scope('unknown')).count(),0)
  row=self.db.query(Receipt).filter(Receipt.store_id.isnot(None)).first()
  scoped=self.db.query(Receipt).filter(*receipt_scope(row.store_id)).all()
  self.assertTrue(scoped);self.assertTrue(all(r.store_id==row.store_id for r in scoped))
 def test_invalid_scope_rejected(self):
  with self.assertRaises(HTTPException):parse_scope(None,'invalid')
  with self.assertRaises(HTTPException):parse_scope(','.join(str(i) for i in range(501)))

 def test_native_reports_apply_scope_to_counts_and_details(self):
  from app.main import material_quality_register,supplier_performance_report,supplier_sampling_matrix,supplier_performance_attribute_trend
  final_samples=self.db.query(Sample).filter(Sample.is_final.is_(True)).all()
  expected={sample.receipt_id for sample in final_samples}
  rows=material_quality_register(limit=1000,sample_filter='final',db=self.db)
  self.assertEqual({row['id'] for row in rows},expected)
  names={sample.sample_no for sample in final_samples}
  self.assertTrue(all(e['sample_no'] in names for row in rows for e in row['exceptions']))
  performance=supplier_performance_report(sample_filter='final',db=self.db)
  self.assertEqual(performance['summary']['total'],len(expected))
  self.assertEqual(material_quality_register(limit=1000,store_ids='',db=self.db),[])
  self.assertEqual(supplier_performance_report(store_ids='',db=self.db)['summary']['total'],0)
  self.assertEqual(supplier_sampling_matrix(store_ids='',db=self.db)['suppliers'],[])
  self.assertEqual(supplier_performance_attribute_trend('anything',store_ids='',db=self.db)['points'],[])

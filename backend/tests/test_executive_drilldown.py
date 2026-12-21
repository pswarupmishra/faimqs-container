import unittest
from datetime import datetime,date
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi import HTTPException
from app.database import Base
from app.demo_data import load_demo_data
from app.executive_drilldown import lifecycle_details
from app.executive_resampling import resampling_report

class WaterfallDrilldownTests(unittest.TestCase):
 def setUp(self):
  self.engine=create_engine('sqlite:///:memory:');Base.metadata.create_all(self.engine)
  self.db=sessionmaker(bind=self.engine)();load_demo_data(self.db,160,anchor=datetime(2026,12,19,12))
 def tearDown(self):self.db.close();self.engine.dispose()
 def test_every_bar_matches_shared_partition_and_pagination_search(self):
  start=date(2024,12,20);end=date(2026,12,19)
  report=resampling_report(start,end,self.db)
  for store,loc in report['locations'].items():
   lifecycle=loc['dimensions']['lifecycle']
   expected={'total':lifecycle['total'],'initial_created':lifecycle['total']-lifecycle['no_initial'],'no_initial':lifecycle['no_initial'],'finalized':lifecycle['finalized'],'ready_to_mark':lifecycle['ready_to_mark'],**lifecycle['incomplete']}
   self.assertEqual(lifecycle['single_pass']+lifecycle['multi_pass'],expected['initial_created'])
   expected.update({key:lifecycle[key] for key in ('single_pass','multi_pass')})
   for key,outcomes in lifecycle['pass_outcomes'].items():
    self.assertEqual(sum(outcomes.values()),lifecycle[key])
    expected.update({key+':'+status:n for status,n in outcomes.items()})
   for status in lifecycle['pass_outcomes']['single_pass']:
    expected['combined:'+status]=sum(values[status] for values in lifecycle['pass_outcomes'].values())
   for key,links in lifecycle['marking_links'].items():
    for status,counts in links.items():
     self.assertEqual(sum(counts.values()),lifecycle['pass_outcomes'][key][status])
     for target,n in counts.items():
      expected[target]=expected.get(target,0)+n
   self.assertEqual(sum(expected[k] for k in ('marked_final','pending_final','marking_wip')),expected['initial_created'])
   expected['marked_open']=expected['marked_final']-expected['finalized']
   partitions=('no_initial','pending_final','marking_wip','marked_open','finalized')
   seen=set()
   for category in partitions:
    rows=lifecycle_details(start,end,store,category,'',0,100,self.db)['rows']
    ids={r['material_identity'] for r in rows}
    self.assertTrue(seen.isdisjoint(ids))
    seen.update(ids)
   self.assertEqual(len(seen),expected['total'])
   self.assertEqual(sum(lifecycle['pending_by_stage'].values()),expected['pending_final'])
   for stage,n in lifecycle['pending_by_stage'].items():
    expected['pending_stage:'+stage]=n
    expected['other_stage:'+stage]=expected[stage]-n
   expected['lifecycle_pending']=lifecycle['total']-lifecycle['finalized']
   for bucket,count in expected.items():
    data=lifecycle_details(start,end,store,bucket,'',0,1,self.db)
    self.assertEqual(data['total'],count,(store,bucket))
    self.assertLessEqual(len(data['rows']),1)
    if data['rows']:
     row=data['rows'][0]
     found=lifecycle_details(start,end,store,bucket,row['original_mr'],0,25,self.db)
     self.assertEqual(found['total'],1)
     self.assertIn('supplier_batch',row);self.assertIn('latest_mr',row)
  store=next(iter(report['locations']))
  with self.assertRaises(HTTPException):lifecycle_details(start,end,store,'invalid','',0,25,self.db)

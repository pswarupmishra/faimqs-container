import unittest
from datetime import datetime,date,timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi import HTTPException
from app.database import Base
from app.models import Receipt,Sample,Disposition
from app.demo_data import load_demo_data
from app.summary import summary

class SummaryTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine('sqlite:///:memory:');Base.metadata.create_all(self.engine)
        self.db=sessionmaker(bind=self.engine)()
        load_demo_data(self.db,sample_count=12,anchor=datetime(2026,12,20))
    def tearDown(self):self.db.close();self.engine.dispose()
    def record_decision(self,receipt,status):
        self.db.flush()
        kind='INITIAL' if receipt.resample_sequence==0 else 'RETEST'
        if not self.db.query(Sample).filter_by(receipt_id=receipt.id,sample_type=kind).first():
            self.db.add(Sample(receipt_id=receipt.id,sample_no='test-'+receipt.id,sample_type=kind))
        receipt.inspection_status=status
        self.db.query(Disposition).filter_by(receipt_id=receipt.id).delete()
        self.db.add(Disposition(receipt_id=receipt.id,disposition=status))

    def test_unsampled_resample_retains_rejection_until_sampled(self):
        from app.summary import supplier_details
        from app.executive_resampling import resampling_report
        day=date(2020,1,1)
        template=self.db.query(Receipt).first()
        fields={c.name:getattr(template,c.name) for c in Receipt.__table__.columns if c.name!='id'}
        fields.update(receipt_no='initial-mid',material_identity='MID-TEST',resample_sequence=0,
                      receipt_datetime=datetime(2020,1,1),resample_of_id=None)
        original=Receipt(**fields)
        self.db.add(original)
        self.record_decision(original,'REJECTED')
        fields.update(receipt_no='unsampled',resample_sequence=1,inspection_status='DRAFT',
                      receipt_datetime=datetime(2020,1,2),resample_of_id=original.id)
        repeat=Receipt(**fields)
        self.db.add(repeat)
        self.db.commit()
        def check(expected):
            totals=summary(day,day,self.db)['totals']
            home=resampling_report(day,day,self.db)['locations'][original.store_id]['dimensions']
            self.assertEqual(totals['rejected'],expected)
            self.assertEqual(totals['pending'],1-expected)
            self.assertEqual(home['quality'].get('REJECTED',0),expected)
            self.assertEqual(sum(r['REJECTED'] for r in home['lifecycle']['pass_outcomes'].values()),expected)
            detail=supplier_details(original.supplier_id,day,day,'rejected','',0,25,self.db)
            self.assertEqual(detail['total'],expected)
            if expected:
                self.assertEqual(detail['rows'][0]['quality_receipt_id'],original.id)
                self.assertEqual(detail['rows'][0]['latest_receipt_id'],repeat.id)
        check(1)
        self.db.add(Sample(receipt_id=repeat.id,sample_type='RETEST',sample_no='new-retest'))
        repeat.inspection_status='REJECTED'
        self.db.commit()
        check(0)

    def test_both_dimensions_reconcile_to_original_cohort(self):
        result=summary(date(2025,1,1),date(2027,1,1),self.db)
        self.assertEqual(12,result['totals']['total'])
        self.assertEqual(self.db.query(Sample).count(),result['totals']['samples'])
        for dimension in ('suppliers','materials'):
            for key,value in result['totals'].items():self.assertEqual(value,sum(row[key] for row in result[dimension]))
        self.assertLessEqual(result['totals']['final_marked'],result['totals']['released'])
        self.assertEqual(12,sum(result['totals'][key] for key in ('accepted','deviation','conditional','rejected','pending')))
    def test_inclusive_dates_and_latest_resample_outside_window(self):
        initial=self.db.query(Receipt).filter_by(resample_sequence=0).first()
        initial.receipt_datetime=datetime(2026,12,1,23,59)
        chain=self.db.query(Receipt).filter_by(material_identity=initial.material_identity).all()
        latest=max(chain,key=lambda r:r.resample_sequence)
        if latest.id==initial.id:
            columns={c.name:getattr(initial,c.name) for c in Receipt.__table__.columns if c.name!='id'}
            columns.update(receipt_no='summary-resample',resample_sequence=1,receipt_datetime=datetime(2027,1,1),resample_of_id=initial.id)
            latest=Receipt(**columns);self.db.add(latest)
        else:latest.receipt_datetime=datetime(2027,1,1)
        self.record_decision(initial,'REJECTED');self.record_decision(latest,'CONDITIONALLY_ACCEPTED');latest.release_state='RELEASED';self.db.commit()
        result=summary(date(2026,12,1),date(2026,12,1),self.db)
        self.assertEqual(result['totals']['total'],1)
        self.assertEqual(result['totals']['conditional'],1);self.assertEqual(result['totals']['resampled'],1)
        self.assertEqual(result['totals']['released'],1)
        chain_ids=[r.id for r in self.db.query(Receipt).filter_by(material_identity=initial.material_identity)]
        self.assertEqual(self.db.query(Sample).filter(Sample.receipt_id.in_(chain_ids)).count(),result['totals']['samples'])
    def test_reversed_range_rejected_and_empty_population_is_zero(self):
        with self.assertRaises(HTTPException):summary(date(2026,2,1),date(2026,1,1),self.db)
        result=summary(date(2020,1,1),date(2020,1,1),self.db)
        self.assertEqual(result['totals']['total'],0);self.assertEqual(result['suppliers'],[]);self.assertEqual(result['materials'],[])
    def test_supplier_drilldowns_match_each_waterfall_bar_without_duplicate_mrs(self):
        from app.summary import supplier_details
        start,end=date(2025,1,1),date(2027,1,1)
        result=summary(start,end,self.db)
        for supplier in result['suppliers']:
            partitions=[]
            for bucket in ('accepted','deviation','conditional','rejected','pending'):
                details=supplier_details(supplier['id'],start,end,bucket,'',0,100,self.db)
                self.assertEqual(details['total'],supplier[bucket]);self.assertEqual(details['bucket_total'],supplier[bucket])
                partitions.extend(row['original_receipt_id'] for row in details['rows'])
            self.assertEqual(len(partitions),supplier['total']);self.assertEqual(len(partitions),len(set(partitions)))
            all_rows=supplier_details(supplier['id'],start,end,'total','',0,100,self.db)
            self.assertEqual(all_rows['total'],supplier['total'])
            self.assertTrue(all('samples' in row and 'supplier_batch' in row for row in all_rows['rows']))
    def test_supplier_details_search_pagination_and_scope(self):
        from app.summary import supplier_details
        start,end=date(2025,1,1),date(2027,1,1)
        supplier=max(summary(start,end,self.db)['suppliers'],key=lambda s:s['total'])
        first=supplier_details(supplier['id'],start,end,'total','',0,1,self.db)
        second=supplier_details(supplier['id'],start,end,'total','',1,1,self.db)
        self.assertLessEqual(len(first['rows']),1)
        if second['rows']:self.assertNotEqual(first['rows'][0]['original_receipt_id'],second['rows'][0]['original_receipt_id'])
        receipt=first['rows'][0]['original_mr']
        filtered=supplier_details(supplier['id'],start,end,'total',receipt,0,25,self.db)
        self.assertEqual(filtered['total'],1);self.assertEqual(filtered['rows'][0]['original_mr'],receipt)
        escaped=supplier_details(supplier['id'],start,end,'total','%_',0,25,self.db)
        self.assertEqual(escaped['total'],0)
        with self.assertRaises(HTTPException):supplier_details(supplier['id'],start,end,'unknown','',0,25,self.db)
        with self.assertRaises(HTTPException):supplier_details('missing',start,end,'total','',0,25,self.db)

    def test_final_badge_counts_only_released_latest_receipts_once(self):
        self.db.query(Sample).update({Sample.is_final:False})
        initial=self.db.query(Receipt).filter_by(resample_sequence=0).first()
        chain=self.db.query(Receipt).filter_by(material_identity=initial.material_identity).all()
        latest=max(chain,key=lambda r:(r.resample_sequence,r.receipt_datetime,r.id))
        latest.release_state='RELEASED'
        samples=self.db.query(Sample).filter_by(receipt_id=latest.id).all()
        if not samples:
            source=self.db.query(Sample).first()
            columns={c.name:getattr(source,c.name) for c in Sample.__table__.columns if c.name!='id'}
            columns.update(receipt_id=latest.id,sample_no='summary-final-test',is_final=True)
            self.db.add(Sample(**columns))
        else:
            for sample in samples:sample.is_final=True
        self.db.commit()
        self.assertEqual(1,summary(date(2025,1,1),date(2027,1,1),self.db)['totals']['final_marked'])
        latest.release_state='BLOCKED';self.db.commit()
        self.assertEqual(0,summary(date(2025,1,1),date(2027,1,1),self.db)['totals']['final_marked'])

    def test_accepted_pass_badges_partition_latest_sequence(self):
        originals=self.db.query(Receipt).filter_by(resample_sequence=0).all()
        for initial in originals:
            chain=self.db.query(Receipt).filter_by(material_identity=initial.material_identity).all()
            latest=max(chain,key=lambda r:(r.resample_sequence,r.receipt_datetime,r.id))
            self.record_decision(initial,'ACCEPTED')
            self.record_decision(latest,'ACCEPTED')
        self.db.commit()
        result=summary(date(2025,1,1),date(2027,1,1),self.db)
        for row in [result['totals'],*result['suppliers'],*result['materials']]:
            self.assertEqual(row['accepted'],row['accepted_first_pass']+row['accepted_multipass'])
        expected=sum(max(r.resample_sequence for r in self.db.query(Receipt).filter_by(material_identity=i.material_identity))==0 for i in originals)
        self.assertEqual(expected,result['totals']['accepted_first_pass'])

    def test_first_pass_badges_for_each_outcome(self):
        statuses={'ACCEPTED':'accepted','ACCEPTED_WITH_DEVIATION':'deviation','CONDITIONALLY_ACCEPTED':'conditional','REJECTED':'rejected'}
        for status,key in statuses.items():
            for receipt in self.db.query(Receipt):self.record_decision(receipt,status)
            self.db.commit()
            result=summary(date(2025,1,1),date(2027,1,1),self.db)
            expected=0
            for original in self.db.query(Receipt).filter_by(resample_sequence=0):
                latest=max(self.db.query(Receipt).filter_by(material_identity=original.material_identity),key=lambda r:(r.resample_sequence,r.receipt_datetime,r.id))
                expected+=latest.resample_sequence==0
            self.assertEqual(expected,result['totals'][key+'_first_pass'])
            for dimension in ('suppliers','materials'):
                self.assertEqual(expected,sum(row[key+'_first_pass'] for row in result[dimension]))

    def test_sampling_basis_counts_each_sample_on_its_own_receipt(self):
        source=self.db.query(Receipt).first()
        receipt_columns={c.name:getattr(source,c.name) for c in Receipt.__table__.columns if c.name!='id'}
        receipt_columns.update(receipt_no='basis-original',material_identity='basis-identity',resample_sequence=0,
                               resample_of_id=None,receipt_datetime=datetime(2020,1,1),inspection_status='ACCEPTED',release_state='RELEASED')
        original=Receipt(**receipt_columns);self.db.add(original);self.db.flush()
        receipt_columns.update(receipt_no='basis-repeat',resample_sequence=1,resample_of_id=original.id,
                               receipt_datetime=datetime(2021,1,1),inspection_status='REJECTED',release_state='REJECTED')
        repeat=Receipt(**receipt_columns);self.db.add(repeat);self.db.flush()
        template=self.db.query(Sample).first()
        sample_columns={c.name:getattr(template,c.name) for c in Sample.__table__.columns if c.name!='id'}
        for index in range(5):
            sample_columns.update(sample_no=f'basis-sample-{index}',receipt_id=original.id if index<3 else repeat.id,
                                  is_final=index in (0,1,3),sample_datetime=datetime(2021,1,2))
            self.db.add(Sample(**sample_columns))
        self.db.add(Disposition(receipt_id=repeat.id,disposition="REJECTED"))
        self.db.commit()
        mr=summary(date(2020,1,1),date(2020,1,1),self.db)
        sample=summary(date(2020,1,1),date(2020,1,1),self.db,basis='sampling')
        self.assertEqual(1,mr['totals']['rejected']);self.assertEqual(0,mr['totals']['accepted'])
        for row in [sample['totals'],*sample['suppliers'],*sample['materials']]:
            self.assertEqual(1,row['total']);self.assertEqual(5,row['samples'])
            self.assertEqual(3,row['accepted']);self.assertEqual(2,row['rejected'])
            self.assertEqual(2,row['resampling_samples'])
            self.assertEqual(0,row['sample_pending'])
            self.assertEqual(3,row['released']);self.assertEqual(2,row['final_marked'])
            self.assertEqual(3,row['accepted_first_pass']);self.assertEqual(0,row['rejected_first_pass'])
            self.assertEqual(row['samples'],sum(row[k] for k in ('accepted','deviation','conditional','rejected','sample_pending')))
        self.assertEqual('sampling',sample['basis'])
        for status,key in [('ACCEPTED_WITH_DEVIATION','deviation'),('CONDITIONALLY_ACCEPTED','conditional'),('UNDER_REVIEW','sample_pending')]:
            original.inspection_status=status;self.db.commit()
            result=summary(date(2020,1,1),date(2020,1,1),self.db,basis='sampling')['totals']
            self.assertEqual(3,result[key]);self.assertEqual(2,result['rejected'])
            self.assertEqual(2,result['resampling_samples'])
        empty=summary(date(2019,1,1),date(2019,1,1),self.db,basis='sampling')
        self.assertEqual(0,empty['totals']['sample_pending']);self.assertEqual([],empty['suppliers']);self.assertEqual(0,empty['totals']['resampling_samples'])

    def test_sampling_waterfall_details_reconcile_and_search_individual_samples(self):
        from app.summary import supplier_details
        start,end=date(2025,1,1),date(2027,1,1)
        report=summary(start,end,self.db,basis='sampling')
        seen=[]
        for supplier in report['suppliers']:
            partition=[]
            for bucket in ('accepted','deviation','conditional','rejected','pending'):
                detail=supplier_details(supplier['id'],start,end,bucket,'',0,100,self.db,basis='sampling')
                self.assertEqual(supplier['sample_pending' if bucket=='pending' else bucket],detail['bucket_total'])
                partition.extend(row['sample_id'] for row in detail['rows'])
                for row in detail['rows']:
                    sample=self.db.get(Sample,row['sample_id'])
                    self.assertEqual(sample.receipt_id,row['latest_receipt_id'])
                    self.assertEqual(sample.sample_no,row['samples'][0]['sample_no'])
            self.assertEqual(supplier['samples'],len(partition));self.assertEqual(len(partition),len(set(partition)))
            seen.extend(partition)
            detail=supplier_details(supplier['id'],start,end,'total','',0,1,self.db,basis='sampling')
            if detail['rows']:
                number=detail['rows'][0]['sample_no']
                filtered=supplier_details(supplier['id'],start,end,'total',number,0,25,self.db,basis='sampling')
                self.assertEqual(1,filtered['total']);self.assertEqual(number,filtered['rows'][0]['sample_no'])
                second=supplier_details(supplier['id'],start,end,'total','',1,1,self.db,basis='sampling')
                if second['rows']:self.assertNotEqual(detail['rows'][0]['sample_id'],second['rows'][0]['sample_id'])
                escaped=supplier_details(supplier['id'],start,end,'total','%_',0,25,self.db,basis='sampling')
                self.assertEqual(0,escaped['total'])
        self.assertEqual(report['totals']['samples'],len(seen));self.assertEqual(len(seen),len(set(seen)))

    def test_location_scope_filters_both_bases_and_every_drilldown(self):
        from app.summary import supplier_details
        start,end=date(2025,1,1),date(2027,1,1)
        stores=[value for (value,) in self.db.query(Receipt.store_id).filter(Receipt.resample_sequence==0).distinct() if value]
        self.assertGreater(len(stores),1)
        for basis in ('mr','sampling'):
            overall=summary(start,end,self.db,basis=basis)
            scoped=[summary(start,end,self.db,basis=basis,store_ids=store) for store in stores]
            for key,value in overall['totals'].items():self.assertEqual(value,sum(result['totals'][key] for result in scoped))
            for store,result in zip(stores,scoped):
                expected=self.db.query(Receipt).filter_by(resample_sequence=0,store_id=store).count()
                self.assertEqual(expected,result['totals']['total'])
                for dimension in ('suppliers','materials'):
                    for key,value in result['totals'].items():self.assertEqual(value,sum(row[key] for row in result[dimension]))
                for supplier in result['suppliers']:
                    for bucket in ('total','accepted','deviation','conditional','rejected','pending'):
                        detail=supplier_details(supplier['id'],start,end,bucket,'',0,100,self.db,basis=basis,store_ids=store)
                        metric='samples' if basis=='sampling' and bucket=='total' else 'sample_pending' if basis=='sampling' and bucket=='pending' else bucket
                        self.assertEqual(supplier[metric],detail['bucket_total'])
                        for row in detail['rows']:self.assertEqual(store,self.db.get(Receipt,row['original_receipt_id']).store_id)
            self.assertEqual(overall['totals'],summary(start,end,self.db,basis=basis,store_ids=','.join(stores))['totals'])
            self.assertEqual(scoped[0]['totals'],summary(start,end,self.db,basis=basis,store_ids=f'{stores[0]},{stores[0]}')['totals'])
            for selection in ('','missing-store'):
                empty=summary(start,end,self.db,basis=basis,store_ids=selection)
                self.assertTrue(all(value==0 for value in empty['totals'].values()));self.assertEqual([],empty['suppliers'])

    def test_location_scope_is_based_on_original_receipt_not_latest_resample(self):
        start,end=date(2025,1,1),date(2027,1,1)
        repeat=self.db.query(Receipt).filter(Receipt.resample_sequence>0).first()
        self.assertIsNotNone(repeat)
        original=self.db.query(Receipt).filter_by(material_identity=repeat.material_identity,resample_sequence=0).one()
        other=self.db.query(Receipt).filter(Receipt.store_id!=original.store_id).first()
        self.assertIsNotNone(other)
        before={basis:summary(start,end,self.db,basis=basis,store_ids=original.store_id)['totals'] for basis in ('mr','sampling')}
        repeat.store_id=other.store_id;self.db.commit()
        for basis in ('mr','sampling'):
            self.assertEqual(before[basis],summary(start,end,self.db,basis=basis,store_ids=original.store_id)['totals'])

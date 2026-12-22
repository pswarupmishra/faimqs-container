import json
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace as Row

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import TatProcessMapping
from app.tat_report import (
    DEFAULT_PROCESSES,
    build_event_log,
    load_process_mapping,
    save_process_mapping,
    summarize,
    tat_summary_rows,
    validate_process_mapping,
    ProcessMappingInput,
)


class TatSummaryTests(unittest.TestCase):
    def setUp(self):
        self.t = datetime(2026, 12, 1)
        self.receipts = []
        self.samples = []
        self.decisions = []
        self.logs = []

    def receipt(self, rid, identity, sequence, start, finish, status='ACCEPTED', final=True):
        self.receipts.append(Row(
            id=rid, material_identity=identity, resample_sequence=sequence,
            receipt_datetime=self.t + timedelta(hours=start), receipt_no='MR-' + rid,
            inspection_status=status, supplier_id='s', material_id='m',
            supplier_name='Supplier', material_name='Material', store_id='store'))
        self.samples.append(Row(
            id='sample-' + rid, receipt_id=rid, sample_no='FA-' + rid,
            parent_sample_id=None, sample_datetime=self.t + timedelta(hours=start + 2),
            sample_status='RESULTS_APPROVED',
            sample_type='INITIAL' if sequence == 0 else 'RETEST', is_final=final))
        if finish is not None:
            self.decisions.append(Row(
                id='disp-' + rid, receipt_id=rid, disposition=status,
                decided_at=self.t + timedelta(hours=finish)))

    def events(self, rid, stage_hours, final_hour=None):
        for stage, hour in stage_hours.items():
            self.logs.append(Row(
                id='%s-%s' % (rid, stage), receipt_id=rid,
                sample_id=None if stage in (1, 2) else 'sample-' + rid,
                sample_no='FA-' + rid, stage=stage,
                changed_at=self.t + timedelta(hours=hour),
                username='qa', display_name='QA', changes_json='[]'))
        if final_hour is not None:
            self.logs.append(Row(
                id=rid + '-final', receipt_id=rid, sample_id='sample-' + rid,
                sample_no='FA-' + rid, stage=10,
                changed_at=self.t + timedelta(hours=final_hour),
                username='qa', display_name='QA',
                changes_json=json.dumps([{'field': 'Final sample', 'before': False, 'after': True}])))

    def resampled_chain(self):
        self.receipt('a', 'chain', 0, 0, 10, 'REJECTED', final=False)
        self.receipt('b', 'chain', 1, 14, 30, 'ACCEPTED', final=True)
        self.samples[1].parent_sample_id = 'sample-a'
        self.events('a', {1: 0, 2: 1, 3: 2, 4: 3, 5: 4, 6: 5, 7: 6, 8: 7, 9: 8, 10: 9, 11: 10})
        self.events('b', {1: 14, 2: 15, 3: 16, 4: 17, 5: 18, 6: 20, 7: 21, 8: 24, 9: 26, 10: 28, 11: 30},
                    final_hour=32)

    def contexts(self):
        collected = []
        summarize(self.receipts, self.samples, self.decisions, self.logs, collect=collected)
        return collected

    def test_process_columns_sum_across_resample_chain(self):
        self.resampled_chain()
        result = tat_summary_rows(self.contexts(), DEFAULT_PROCESSES)
        self.assertEqual(result['summary']['mid_count'], 1)
        row = result['rows'][0]
        self.assertEqual(row['material_identity'], 'chain')
        self.assertEqual(row['latest_receipt'], 'MR-b')
        self.assertEqual(row['sample_id'], 'FA-b')
        # Initial + final retest: the Avg divisor counts every sample.
        self.assertEqual(row['sample_count'], 2)
        self.assertEqual(row['supplier'], 'Supplier')
        self.assertEqual(row['material'], 'Material')
        hours = row['process_hours']
        self.assertEqual(hours['Receipt registration'], 1)
        self.assertEqual(hours['Sampling initiation'], 2)
        self.assertEqual(hours['Sample creation'], 2)
        self.assertEqual(hours['Sample logistics'], 7)
        self.assertEqual(hours['Lab activity'], 10)
        self.assertEqual(hours['Quality review'], 3)
        # First disposition segment includes the wait for the resample MR;
        # the final disposition segment is capped at disposition time.
        self.assertEqual(hours['Quality disposition & release'], 4)
        self.assertEqual(hours['Resampling decision'], 1)
        # Final marking after disposition adds no TAT.
        self.assertEqual(hours['Final closure'], 0)
        self.assertEqual(row['total_hours'], 30)
        self.assertEqual(row['total_hours'], row['mid_tat_hours'])

    def test_event_log_verifies_process_columns(self):
        self.resampled_chain()
        context = self.contexts()[0]
        log = build_event_log(context, DEFAULT_PROCESSES)
        self.assertEqual(len(log['events']), 23)
        self.assertEqual(log['sample_count'], 2)
        self.assertEqual(log['events'][0]['process'], 'Receipt registration')
        self.assertEqual(log['events'][-1]['event'], 'Marked final')
        self.assertEqual(log['events'][-1]['process'], 'Final closure')
        row = tat_summary_rows([context], DEFAULT_PROCESSES)['rows'][0]
        for name, hours in row['process_hours'].items():
            self.assertAlmostEqual(log['process_totals'][name], hours)
        self.assertAlmostEqual(log['total_hours'], row['total_hours'])

    def test_only_final_marked_mids_are_included(self):
        self.receipt('a', 'unmarked', 0, 0, 10, final=False)
        self.events('a', {1: 0, 2: 1, 3: 2, 11: 10})
        result = tat_summary_rows(self.contexts(), DEFAULT_PROCESSES)
        self.assertEqual(result['summary']['mid_count'], 0)
        self.assertEqual(result['rows'], [])

    def test_mapping_change_is_reflected_in_columns(self):
        self.resampled_chain()
        processes = validate_process_mapping([
            {'name': 'Front end', 'rules': ['stage1_initial', 'stage2', 'stage3']},
            {'name': 'Movement', 'rules': ['stage4', 'stage5', 'stage6']},
            {'name': 'Everything else',
             'rules': ['stage7', 'stage8', 'stage9', 'stage10', 'stage11', 'stage1_resample', 'final_marking']},
        ])
        row = tat_summary_rows(self.contexts(), processes)['rows'][0]
        self.assertEqual(list(row['process_hours']), ['Front end', 'Movement', 'Everything else'])
        self.assertEqual(row['process_hours']['Front end'], 5)
        self.assertEqual(row['process_hours']['Movement'], 7)
        self.assertEqual(row['total_hours'], 30)

    def test_validation_rejects_unmapped_duplicate_and_blank(self):
        with self.assertRaises(ValueError):
            validate_process_mapping([{'name': 'Only', 'rules': ['stage2']}])
        duplicate = json.loads(json.dumps(DEFAULT_PROCESSES))
        duplicate[0]['rules'].append('stage2')
        with self.assertRaises(ValueError):
            validate_process_mapping(duplicate)
        blank = json.loads(json.dumps(DEFAULT_PROCESSES))
        blank[0]['name'] = '  '
        with self.assertRaises(ValueError):
            validate_process_mapping(blank)
        unknown = json.loads(json.dumps(DEFAULT_PROCESSES))
        unknown[0]['rules'] = ['stage99']
        with self.assertRaises(ValueError):
            validate_process_mapping(unknown)

    def test_mapping_persists_and_requires_config_permission(self):
        engine = create_engine('sqlite://')
        Base.metadata.create_all(engine, tables=[TatProcessMapping.__table__])
        db = sessionmaker(bind=engine)()
        self.assertEqual(load_process_mapping(db)['version'], 0)

        def request(pages):
            return Row(state=Row(user=Row(
                username='admin',
                group=Row(page_permissions_json=json.dumps(pages)))))

        payload = ProcessMappingInput(processes=DEFAULT_PROCESSES, version=0)
        with self.assertRaises(HTTPException) as denied:
            save_process_mapping(payload, request(['report']), db)
        self.assertEqual(denied.exception.status_code, 403)

        saved = save_process_mapping(payload, request(['report', 'config']), db)
        self.assertEqual(saved['version'], 1)
        self.assertEqual(load_process_mapping(db)['processes'], DEFAULT_PROCESSES)

        with self.assertRaises(HTTPException) as stale:
            save_process_mapping(payload, request(['config']), db)
        self.assertEqual(stale.exception.status_code, 409)


if __name__ == '__main__':
    unittest.main()

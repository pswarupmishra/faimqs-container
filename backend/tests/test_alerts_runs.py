import unittest
from datetime import datetime
from decimal import Decimal
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.alerts import AlertEvaluationRun, persist_evaluation, latest_evaluation

class SavedAlertRunTests(unittest.TestCase):
    def test_completed_runs_are_preserved_and_latest_snapshot_is_returned(self):
        engine = create_engine('sqlite://')
        AlertEvaluationRun.__table__.create(engine)
        with Session(engine) as db:
            self.assertIsNone(latest_evaluation(db))
            source = {'generated_at': datetime(2026, 12, 17), 'checks': [{'observed': Decimal('1.25')}],
                      'baseline': {'window_n': 30}, 'rules': {'WE1': {'severity': 3}}}
            first = persist_evaluation(db, source, 'admin')
            source['baseline']['window_n'] = 50
            second = persist_evaluation(db, source, 'reviewer')
            self.assertNotEqual(first['run_id'], second['run_id'])
            self.assertEqual(2, db.query(AlertEvaluationRun).count())
            self.assertEqual(30, db.get(AlertEvaluationRun, first['run_id']).result['baseline']['window_n'])
            self.assertEqual(second, latest_evaluation(db))
            self.assertEqual('reviewer', latest_evaluation(db)['created_by'])
        engine.dispose()

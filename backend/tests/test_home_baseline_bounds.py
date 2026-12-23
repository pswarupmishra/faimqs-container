import unittest
from datetime import datetime, timedelta
from unittest.mock import patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database import Base
from app.alerts import AlertBaselineConfig, seed_rules
from app.alerts_evaluation import location_criticality, _home_baseline_bounds
from app.demo_data import load_demo_data
from app.models import Receipt


class HomeBaselineBoundsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine('sqlite://')
        Base.metadata.create_all(cls.engine)
        cls.db = sessionmaker(bind=cls.engine)()
        cls.anchor = datetime.utcnow() - timedelta(days=2)
        load_demo_data(cls.db, sample_count=120, anchor=cls.anchor)
        seed_rules(cls.db)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls.engine.dispose()

    def test_finite_home_baseline_matches_full_history_for_all_clocks_and_populations(self):
        start, end = self.anchor - timedelta(days=14), self.anchor + timedelta(days=1)
        config = self.db.get(AlertBaselineConfig, 'global')
        config.window_type = 'LAST_DAYS'
        config.window_n = 30
        config.minimum_samples = 2
        for basis in ('mr', 'sample', 'event'):
            config.date_basis = basis
            for population in ('FIRST', 'FINAL', 'LAST', 'ALL'):
                with self.subTest(basis=basis, population=population):
                    config.sample_selection = population
                    self.db.commit()
                    actual = location_criticality(self.db, start, end, 'mr')
                    with patch('app.alerts_evaluation._home_baseline_bounds',
                               return_value=(datetime.min, datetime.utcnow())):
                        expected = location_criticality(self.db, start, end, 'mr')
                    if population == 'ALL':
                        self.assertTrue(any(item.get('evaluated') for loc in actual.values()
                                            for item in loc['classification']))
                    for result in (actual, expected):
                        for loc in result.values():
                            loc.pop('evaluated_at')
                    self.assertEqual(expected, actual)

    def test_bounds_include_exact_start_and_timestamp_ties(self):
        r = self.db.query(Receipt).filter(Receipt.resample_sequence == 0).first()
        lo, hi = _home_baseline_bounds(self.db, {r.id}, 'mr', 30, datetime.utcnow())
        self.assertEqual(lo, r.receipt_datetime - timedelta(days=30))
        self.assertEqual(hi, r.receipt_datetime + timedelta(microseconds=1))
        self.assertIsNone(_home_baseline_bounds(self.db, set(), 'mr', 30, datetime.utcnow()))

    def test_home_date_selector_and_baseline_can_use_different_clocks(self):
        config = self.db.get(AlertBaselineConfig, 'global')
        config.window_type = 'LAST_DAYS'
        config.window_n = 30
        config.minimum_samples = 2
        config.date_basis = 'event'
        config.sample_selection = 'ALL'
        self.db.commit()
        start, end = self.anchor - timedelta(days=14), self.anchor + timedelta(days=1)
        for basis in ('sample', 'event'):
            actual = location_criticality(self.db, start, end, basis)
            with patch('app.alerts_evaluation._home_baseline_bounds',
                       return_value=(datetime.min, datetime.utcnow())):
                expected = location_criticality(self.db, start, end, basis)
            for result in (actual, expected):
                for loc in result.values():
                    loc.pop('evaluated_at')
            self.assertEqual(expected, actual)

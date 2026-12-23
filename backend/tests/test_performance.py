"""Check optimized reads against the original semantics, not machine-dependent wall time."""
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import TestCase

import numpy as np
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.alerts_evaluation import evaluate_series
from app.database import Base
from app.demo_data import load_demo_data
from app.main import dashboard, receipt_overview_conditions, specifications, resolve_spec
from app.models import Receipt
from app.sqi.engine import evaluate, RULES


class PerformanceTests(TestCase):
    def test_dashboard_and_specifications_use_single_queries(self):
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            self.assertEqual(0, dashboard(db)["total"])
            load_demo_data(db, sample_count=30)
            expected = {k: db.query(Receipt).filter(expr).count()
                        for k, expr in receipt_overview_conditions().items()}
            expected["total"] = db.query(Receipt).count()
            calls = []
            event.listen(engine, "before_cursor_execute", lambda *args: calls.append(args[2]))
            self.assertEqual(expected, dashboard(db))
            self.assertEqual(1, len(calls))
            calls.clear()
            rows = specifications(db)
            self.assertEqual(1, len(calls))
            self.assertTrue(rows)
            for row in rows:
                winner = resolve_spec(db, row["material_id"])
                self.assertEqual(bool(winner and winner.id == row["id"] and row["status"] == "APPROVED"),
                                 row["is_current"])

    def test_latest_rules_match_full_history(self):
        rules = {code:dict(enabled=True, severity=v[1], description=v[2]) for code,v in RULES.items()}
        rng = np.random.default_rng(25)
        for n in (26, 90, 1000):
            values = rng.normal(size=n)
            values[-1] = 10
            rows = [SimpleNamespace(value=v, date=datetime(2025,1,1)+timedelta(hours=i),
                                    material_identity=str(i), receipt_no=str(i), sample_no=str(i))
                    for i,v in enumerate(values)]
            result = evaluate_series(rows, dict(window_type="ALL", minimum_samples=25), rules)
            hits = evaluate(values, result["mean"], result["sigma"])
            self.assertEqual({k for k,idx in hits.items() if n-1 in idx},
                             {v["rule"] for v in result["violations"]})
            self.assertEqual(15, len(result["evidence"]))

import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from app import data_model_snapshot as snapshots
class DataModelSnapshotTests(unittest.TestCase):
    def test_snapshot_survives_repeated_reads_and_failed_replace(self):
        with tempfile.TemporaryDirectory() as directory,patch.object(snapshots,'snapshot_path',return_value=Path(directory)/'model.json'):
            self.assertIsNone(snapshots.load())
            original={'generated_at':'2026-12-20T00:00:00Z','tables':[{'name':'receipts','row_count':9}]}
            snapshots.save(original)
            self.assertEqual(snapshots.load(),original)
            self.assertEqual(snapshots.load(),original)
            with patch.object(snapshots.os,'replace',side_effect=OSError('disk failure')):
                with self.assertRaises(OSError):snapshots.save({'tables':[]})
            self.assertEqual(snapshots.load(),original)
            self.assertEqual(len(list(Path(directory).iterdir())),1)

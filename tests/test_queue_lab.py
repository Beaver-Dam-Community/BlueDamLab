import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import lab


class ManifestQueueTest(unittest.TestCase):
    def test_event_export_separates_queue_admission_from_worker_receipts(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "settings.json"
            path.write_text(json.dumps({
                "publishers": [{"bucket": "cdl-harbor-manifests", "owner": "111122223333"}],
                "receipt_identity": "object-version",
            }), encoding="utf-8")
            text = io.StringIO()
            with redirect_stdout(text):
                self.assertEqual(lab.main(["preview", "queue-001", "--events", "--settings", str(path)]), 0)
        rows = [json.loads(line) for line in text.getvalue().splitlines()]
        self.assertEqual([(r["queue"], r["worker"]) for r in rows], [
            ("accepted", "receipt created"), ("accepted", "receipt created"), ("accepted", "repeat suppressed"),
            ("blocked", "not delivered"), ("blocked", "not delivered")])
        self.assertEqual([r["version"] for r in rows[:3]], ["rev-3", "rev-4", "rev-3"])
        self.assertNotEqual(rows[0]["delivery"], rows[2]["delivery"])
        self.assertEqual(rows[0]["source_bucket"], rows[-1]["source_bucket"])
        self.assertNotEqual(rows[0]["source_account"], rows[-1]["source_account"])

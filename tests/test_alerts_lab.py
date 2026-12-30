import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import lab


class NotificationReplayTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name) / "alerts-001"
        shutil.copytree(lab.discover()["alerts-001"], self.folder)
        self.source = self.folder / "events.json"
        self.records = json.loads(self.source.read_bytes())["Records"]
        self.settings = self.folder / "settings.json"
        self.settings.write_text(json.dumps({
            "bucket": "cdl-release-desk", "key_prefix": "catalog/",
            "operations": ["DeleteObject", "PutObject"], "result": "access-denied",
        }), encoding="utf-8")

    def replay(self, records):
        self.source.write_text(json.dumps({"Records": records}), encoding="utf-8")
        return lab.evaluate(self.folder, self.settings)

    def test_reordered_and_repeated_records_keep_the_same_notifications(self):
        first = self.replay(self.records)
        repeated = self.replay([*reversed(self.records), self.records[0]])
        self.assertTrue(all(check.passed for check in repeated))
        self.assertEqual({c.name: set(c.evidence.splitlines()) for c in first},
                         {c.name: set(c.evidence.splitlines()) for c in repeated})
        self.assertEqual(sum(c.evidence.count(" | queued") for c in repeated), 3)

    def test_missing_sample_preserves_the_other_measured_results(self):
        for index, missing in ((4, "Other S3 errors"), (1, "Denied catalog uploads")):
            with self.subTest(missing=missing):
                checks = self.replay(self.records[:index] + self.records[index + 1:])
                self.assertEqual([(c.name, c.status) for c in checks if not c.passed], [(missing, "error")])
                self.assertEqual(sum(c.passed for c in checks), 6)

    def test_event_download_matches_each_source_and_the_recorded_delivery(self):
        checks = {check.name: check for check in self.replay([*self.records, self.records[0]])}
        render = lab.event_renderer(self.folder)
        events = [json.loads(line) for line in render(json.loads(self.settings.read_bytes())).splitlines()]
        self.assertEqual([row["eventID"] for row in events], [record["eventID"] for record in self.records])
        for row, source in zip(events, self.records):
            self.assertEqual(row["requestParameters"], source["requestParameters"])
            self.assertEqual(row["eventTime"], source["eventTime"])
            decision, = [line for line in checks[row["review_group"]].evidence.splitlines() if row["eventID"] in line]
            self.assertTrue(decision.endswith(" | " + row["queue"]))

    def test_invalid_records_cannot_count_as_successful_requests(self):
        for change in ({"errorCode": None}, {"requestParameters": {}}, {"eventSource": "unknown"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.replay([dict(self.records[0], **change), *self.records[1:]])
        with self.assertRaisesRegex(ValueError, "Conflicting records"):
            self.replay([*self.records, dict(self.records[0], errorCode="InternalError")])

    def test_report_keeps_each_event_under_its_check(self):
        checks = lab.evaluate(self.folder, self.settings)
        starter = lab.evaluate(self.folder, self.folder / "starter.json")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(lab.report_checks("alerts-001", checks, False, starter), 0)
        lines = [line for line in out.getvalue().splitlines() if "5602ba11-" in line]
        self.assertGreaterEqual(len(lines), len(self.records))
        self.assertTrue(all(line.startswith("  ") for line in lines))

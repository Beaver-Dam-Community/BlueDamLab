import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import lab
from grading import GraderError
from scenario_runtime import event_changes


class EventComparisonTest(unittest.TestCase):
    def test_changes_follow_ids_and_preserve_field_types(self):
        before = [{"id": "c", "result": False}, {"id": "a", "value": {"x": 1, "y": 2}}, {"id": "b"}]
        after = [{"value": {"y": 2, "x": 1}, "id": "a"}, {"id": "d"}, {"id": "c", "result": 0}]
        changes = event_changes(before, after, "id")
        self.assertEqual(changes, [
            {"id": "b", "change": "removed", "before": before[2], "after": None},
            {"id": "c", "change": "changed", "before": before[0], "after": after[2]},
            {"id": "d", "change": "added", "before": None, "after": after[1]},
        ])
        self.assertEqual(event_changes(before, list(reversed(before)), "id"), [])
        for invalid in ([{}], [{"id": 1}], [{"id": "  "}], [{"id": "x"}, {"id": "x"}]):
            with self.subTest(rows=invalid), self.assertRaises(GraderError):
                event_changes(invalid, [], "id")

    def test_empty_collection_compares_in_both_directions_without_changing_settings(self):
        folder = lab.discover()["trail-001"]
        starter = folder / "starter.json"
        with tempfile.TemporaryDirectory() as directory:
            empty = Path(directory) / "no-events.json"
            empty.write_text('{"management_writes":false,"object_activity":[],"object_arn_prefixes":[]}')
            original = empty.read_bytes()
            def differences(current, earlier):
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(lab.preview(folder, current, events=True, compare_to=earlier), 0)
                return [json.loads(line) for line in out.getvalue().splitlines()]
            removed = differences(empty, starter)
            added = differences(starter, empty)
            self.assertTrue(removed)
            self.assertEqual([r["id"] for r in removed], [r["id"] for r in added])
            for old, new in zip(removed, added):
                self.assertEqual((old["change"], old["after"]), ("removed", None))
                self.assertEqual((new["change"], new["before"]), ("added", None))
                self.assertEqual(old["before"], new["after"])
            self.assertEqual(differences(empty, empty), [])
            self.assertEqual(empty.read_bytes(), original)

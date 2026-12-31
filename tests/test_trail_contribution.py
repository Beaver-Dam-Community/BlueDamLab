"""A small contributor exercise. See docs/contributing-a-check.md."""

import unittest

from incident.trail import case_file, event, replay


class NeighboringFolder(unittest.TestCase):
    def setUp(self):
        # Keep the six published events and earlier reports reproducible.
        # These extra receipts exist only in this exercise.
        self.target = case_file(0)["target"]
        neighbor = self.target.rstrip("/") + "-staging/"
        self.receipts = [
            event(901, 40, "GetObject", self.target + "staging/manifest.json", "Reviewer"),
            event(902, 41, "GetObject", neighbor + "manifest.json", "Test desk"),
            event(903, 42, "PutObject", self.target + "intake/new.json", "Intake"),
            event(904, 43, "PutObject", neighbor + "new.json", "Test desk"),
        ]
        # State the approved outcome independently of the selector under test.
        self.expected = {"EV-901", "EV-903"}

    def differences(self, prefix):
        rule = dict(prefix=prefix, management=True, read=True, write=True)
        rows = replay(rule, self.receipts)
        delivered = {row["event"]["eventID"] for row in rows if row["recorded"]}
        return {"missing": self.expected - delivered, "extra": delivered - self.expected}

    def test_folder_boundary_preserves_both_production_operations(self):
        self.assertEqual(self.differences(self.target), {"missing": set(), "extra": set()})

    def test_missing_slash_also_collects_the_neighbor(self):
        self.assertEqual(self.differences(self.target.rstrip("/")),
                         {"missing": set(), "extra": {"EV-902", "EV-904"}})

    def test_narrower_subfolder_silently_loses_the_intake_write(self):
        self.assertEqual(self.differences(self.target + "staging/"),
                         {"missing": {"EV-903"}, "extra": set()})

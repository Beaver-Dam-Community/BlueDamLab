"""Identical bytes can have different operational outcomes. See docs/contributing-a-check.md."""

import unittest

from incident.recovery import evaluate, initial, local_snapshot


class DispatchRead(unittest.TestCase):
    def setUp(self):
        # The recorded demo starts with the approved document in slot zero.
        # Only this in-memory snapshot changes. No file, bucket or role is created.
        self.state = initial(None, demo=True)
        self.state.update(event="EV-004", choice="r01", copies=[0])
        self.snapshot = local_snapshot(self.state)

    def check_repair(self, failed, score):
        result = evaluate(self.state, self.snapshot)
        self.assertEqual({c["name"] for c in result["checks"] if not c["passed"]}, failed)
        self.assertEqual(result["score"], score)

    def test_all_evidence_and_the_reader_survive(self):
        self.check_repair(set(), 100)

    def test_a_correct_file_can_still_be_unavailable_to_dispatch(self):
        self.snapshot["reader"] = None
        self.check_repair({"Dispatch reader"}, 90)

    def test_an_identical_replacement_cannot_preserve_the_original_id(self):
        records = self.snapshot["records"]
        original = self.state["originals"][0]
        self.assertEqual(records[original], records[self.snapshot["current"]])
        del records[original]
        self.check_repair({"Evidence intact"}, 80)

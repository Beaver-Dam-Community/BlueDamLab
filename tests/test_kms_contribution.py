"""A future restore with a new label. See docs/contributing-a-check.md."""

import unittest

from incident import kms


class NextBackup(unittest.TestCase):
    def setUp(self):
        # Extend the training receipts here without changing any published shift.
        self.desk = "Dispatch"
        self.plan = dict(kms.case_file(0)["starter"], kind=True, legacy=False)
        self.labels = {"Desk": self.desk, "Kind": "backup", "Part": "42", "Volume": "blue"}

    def restore(self, requested, **changes):
        receipt = dict(actor="Restore", operation="Decrypt", context=requested, stored=self.labels)
        result = kms.decide(dict(self.plan, **changes), self.desk, receipt)
        return result["grants"], result["outcome"]

    def test_another_pair_can_travel_with_the_copy(self):
        self.assertEqual(self.restore(self.labels), (["recovery"], "Opened"))
        self.assertEqual(self.restore(self.labels, match="equals"), ([], "Denied"))

    def test_omitting_a_stored_label_is_different_from_a_denial(self):
        without_volume = {k: v for k, v in self.labels.items() if k != "Volume"}
        self.assertEqual(self.restore(without_volume), (["recovery"], "Context mismatch"))

    def test_a_second_grant_cannot_supply_a_missing_pair(self):
        # Two authorizations are still insufficient to open a different context.
        different_volume = dict(self.labels, Volume="green")
        self.assertEqual(self.restore(different_volume, bridge=True),
                         (["recovery", "bridge"], "Context mismatch"))

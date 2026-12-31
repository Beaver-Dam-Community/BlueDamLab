"""Two working layouts and one quiet outage. See docs/contributing-a-check.md."""

import unittest

from incident.iam import case_file, grade, initial


class SharedStatus(unittest.TestCase):
    def setUp(self):
        # Use only the fictional first shift. Keep diagnosis fixed while testing access.
        self.case = case_file(0)
        self.answer = dict(initial(self.case), event="EV-004", sources=["shift-handover", "access-desk"],
                           citations=["CM-02", "CM-03"], guardrail="matrix")
        self.policies = self.answer["policy"]["policies"]
        self.policies["shift-handover"] = ["view-status"]
        self.answer["policy"]["assignments"]["release-operator"].remove("access-desk")
        # These are the four required jobs in the desk roster, independent of policy names.
        self.required = {
            ("release-operator", "view-status"),
            ("release-operator", "publish-release"),
            ("access-owner", "view-status"),
            ("access-owner", "update-access"),
        }

    def check_access(self, expected, score):
        report = grade(self.case, self.answer)
        allowed = {(row["role"], row["duty"]) for row in report["checks"] if row["observed"] == "allow"}
        self.assertEqual(allowed, expected)
        self.assertEqual(report["score"], score)

    def test_a_shared_read_keeps_both_desks_working(self):
        self.check_access(self.required, 100)

    def test_separate_reads_also_meet_the_roster(self):
        self.policies["shift-handover"] = []
        self.policies["release-desk"].append("view-status")
        self.policies["access-desk"].append("view-status")
        self.check_access(self.required, 100)

    def test_both_forbidden_writes_stop_but_the_owner_loses_status(self):
        self.policies["shift-handover"] = []
        self.policies["release-desk"].append("view-status")
        self.check_access(self.required - {("access-owner", "view-status")}, 95)

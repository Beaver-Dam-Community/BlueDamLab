import unittest

from grading import Check, build_report


class ReportTest(unittest.TestCase):
    def test_summary_keeps_failed_and_unavailable_checks_separate(self):
        checks = [
            Check("Staff read", "deny", "deny", "Check staff access."),
            Check("Read notices", "allow", "deny", "Keep notices readable."),
            Check("Nightly write", "allow", None, "Check the fixture.", "Output directory missing."),
        ]
        report = build_report("example", checks)
        self.assertEqual(report["summary"], {"total": 3, "passed": 1, "failed": 1, "unavailable": 1})
        self.assertEqual(report["status"], "error")
        self.assertIsNone(report["checks"][2]["observed"])
        self.assertEqual(report["checks"][0]["hint"], "")

    def test_baseline_matches_by_requirement_and_keeps_observed_evidence(self):
        change = Check("Report", "deny", "deny", "Review the staff rules.", "Default deny.")
        previous = Check("Report", "deny", "allow", "Review the staff rules.", "Broad allow.")
        notice = Check("Notice", "allow", "allow", "Keep notices readable.")
        report = build_report("example", [change, notice], [notice, previous])
        self.assertEqual(report["checks"][0]["starter"],
                         {"status": "failed", "observed": "allow", "evidence": "Broad allow."})
        self.assertEqual(report["summary"]["passed"], 2)
        with self.assertRaisesRegex(ValueError, "different requirements"):
            build_report("example", [change, notice], [previous])

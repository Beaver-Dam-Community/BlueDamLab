import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import lab
from diagrams import access_diagram
from grading import Check, Operation, build_report


class AccessDiagramTest(unittest.TestCase):
    def test_saved_s3_solution_and_starter_produce_three_measured_edges(self):
        folder = lab.discover()["s3-001"]
        case = json.loads((folder / "cases.json").read_bytes())["Staff can read only notices"]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "solution.json"
            path.write_text(json.dumps(case["settings"]), encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                code = lab.main(["grade", "s3-001", "--settings", str(path), "--compare", "--diagram"])
            self.assertEqual(code, 0)
            diagram = out.getvalue()
            self.assertTrue(diagram.startswith("```mermaid\n"))
            self.assertEqual(diagram.count("-->"), 3)
            self.assertIn("Read / allow to deny / expected deny", diagram)
            self.assertIn("Write / allow to allow / expected allow", diagram)
            self.assertEqual(diagram.count('["Staff"]'), 1)

    def test_unavailable_result_and_unusual_labels_remain_data(self):
        operation = Operation('Night "shift"', "Read", "notes | controls\n```")
        check = Check("Read notes", "allow", None, "Restore the fixture.", operation=operation)
        report = build_report("sample", [check])
        self.assertEqual(report["checks"][0]["operation"]["actor"], operation.actor)
        diagram = access_diagram(report)
        self.assertIn("Read / unavailable / expected allow", diagram)
        self.assertIn('["Night #34;shift#34;"]', diagram)
        self.assertIn("notes #124; controls #96;#96;#96;", diagram)
        self.assertEqual(diagram.count("```"), 2)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(lab.report_checks("sample", [check], False, diagram=True), 2)
        different = Check("Read notes", "allow", "allow", "", operation=Operation("Other", "Read", "notes"))
        with self.assertRaisesRegex(ValueError, "different requirements"):
            build_report("sample", [different], [check])

    def test_iam_and_unsupported_scenarios_return_the_correct_exit_code(self):
        for scenario, expected in (("iam-001", 1), ("ami-001", 2)):
            with self.subTest(scenario=scenario):
                path = lab.discover()[scenario] / "starter.json"
                out = io.StringIO()
                with redirect_stdout(out), redirect_stderr(out):
                    self.assertEqual(lab.main(["grade", scenario, "--settings", str(path), "--diagram"]), expected)
                if scenario == "iam-001":
                    self.assertEqual(out.getvalue().count("-->"), 6)
                else:
                    self.assertIn("needs an actor", out.getvalue())

    def test_oidc_diagram_keeps_a_failed_claim_review_beside_five_correct_decisions(self):
        folder = lab.discover()["oidc-001"]
        subject = "repo:orchard@4100/shipping@7300:ref:refs/heads/main"
        settings = {"StringEquals": {
            "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
            "token.actions.githubusercontent.com:sub": [subject, "unused-value"],
        }}
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "trust.json"
            file.write_text(json.dumps(settings), encoding="utf-8")
            checks = lab.evaluate(folder, file)
            self.assertEqual([c.passed for c in checks], [True] * 5 + [False])
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(lab.main(["grade", "oidc-001", "--settings", str(file),
                                           "--compare", "--diagram"]), 1)
            diagram = out.getvalue()
            self.assertEqual(diagram.count("-->"), 5)
            self.assertEqual(diagram.count('["Production deployment role"]'), 1)
            self.assertIn("Full set of trusted claim values / failed to failed", diagram)
            self.assertIn("Assume role / allow to deny / expected deny", diagram)

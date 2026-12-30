import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import lab


class AuthoringTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.workspace = self.root / ".lab"
        shutil.copytree(lab.ROOT / "templates", self.root / "templates")
        root_override = patch.object(lab, "ROOT", self.root)
        root_override.start()
        self.addCleanup(root_override.stop)

    def invoke(self, *args):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            code = lab.main(args, workspace=self.workspace)
        return code, output.getvalue()

    def test_created_scenario_is_discoverable_playable_and_editable(self):
        self.assertEqual(self.invoke("new", "billing-001")[0], 0)
        folder = lab.discover()["billing-001"]
        self.assertEqual((folder / "cases.json").read_bytes(), (self.root / "templates/easy/cases.json").read_bytes())
        self.assertIn("Easy | billing-001", self.invoke("list")[1])
        self.assertEqual(self.invoke("start", "billing-001")[0], 0)
        code, starter = self.invoke("grade", "billing-001", "--json")
        self.assertEqual(code, 1)
        self.assertEqual([row["passed"] for row in json.loads(starter)["checks"]], [False, True])
        settings = self.workspace / "billing-001" / "settings.json"
        settings.write_text('{"readers":["finance"]}', encoding="utf-8")
        self.assertEqual(self.invoke("grade", "billing-001")[0], 0)
        self.assertEqual(self.invoke("explain", "billing-001")[0], 0)
        self.assertEqual(self.invoke("new", "billing-001")[0], 2)
        self.assertEqual(json.loads(settings.read_bytes()), {"readers": ["finance"]})

    def test_existing_unpublished_folder_is_preserved(self):
        existing = self.root / "scenarios/easy/billing-001"
        existing.mkdir(parents=True)
        note = existing / "draft.txt"
        note.write_text("unfinished work", encoding="utf-8")
        self.assertEqual(self.invoke("new", "billing-001")[0], 2)
        self.assertEqual(list(existing.iterdir()), [note])

    def test_missing_template_file_leaves_no_half_created_scenario(self):
        (self.root / "templates/easy/starter.json").unlink()
        self.assertEqual(self.invoke("new", "billing-001")[0], 2)
        self.assertFalse((self.root / "scenarios/easy/billing-001").exists())
        self.assertEqual(list(self.root.glob(".scenario-*")), [])

    def test_an_invalid_grader_cannot_record_a_passing_attempt(self):
        self.assertEqual(self.invoke("new", "billing-001")[0], 0)
        self.assertEqual(self.invoke("start", "billing-001")[0], 0)
        grader = self.root / "scenarios/easy/billing-001/grade.py"
        cases = [
            ("[Check('Download', '', '', 'Inspect the policy.')]", "expected"),
            ("[Check('Download', 'allow', False, 'Inspect the policy.')]", "observed"),
            ("[Check('Download', 'allow', 'allow', '')] * 2", "duplicate check names"),
        ]
        for result, expected_message in cases:
            with self.subTest(result=result):
                grader.write_text(f"from grading import Check\ndef grade(settings):\n    return {result}\n",
                                  encoding="utf-8")
                code, output = self.invoke("grade", "billing-001", "--json")
                self.assertEqual(code, 2)
                report = json.loads(output)
                self.assertEqual(report["status"], "error")
                self.assertIn(expected_message, report["message"])

    def test_id_must_be_a_single_valid_name(self):
        for candidate in ("../billing-001", "billing/001", "Billing-001", "billing-1"):
            with self.subTest(candidate=candidate):
                self.assertEqual(self.invoke("new", candidate)[0], 2)
        self.assertFalse((self.root / "scenarios").exists())

    def test_broken_grader_has_its_own_error_and_preserves_neighboring_grades(self):
        for name in ("billing-001", "finance-001"):
            self.invoke("new", name)
            self.invoke("start", name)
        grader = lab.discover()["billing-001"] / "grade.py"
        for source, kind in (("def grade(:", "SyntaxError"), ("def grade(settings): return missing", "NameError"),
                             ("raise SystemExit(3)", "SystemExit")):
            with self.subTest(kind=kind):
                grader.write_text(source, encoding="utf-8")
                code, content = self.invoke("grade", "billing-001", "--json")
                self.assertEqual(code, 2)
                self.assertIn(kind, json.loads(content)["message"])
                self.assertIn("verify billing-001", content)
                code, content = self.invoke("status", "--json")
                self.assertEqual(code, 2)
                rows = json.loads(content)["scenarios"]
                self.assertEqual([row["status"] for row in rows], ["unavailable", "in_progress"])
                self.assertIn(kind, rows[0]["message"])
                self.assertIn("1 of 2 checks passed", self.invoke("grade", "finance-001", "--html")[1])

    def test_author_error_cannot_satisfy_an_expected_input_rejection(self):
        self.invoke("new", "billing-001")
        folder = lab.discover()["billing-001"]
        file = folder / "grade.py"
        file.write_text(file.read_text(encoding="utf-8").replace(
            "    readers = ", "    if settings['readers'] == ['special']:\n        return missing\n    readers = "
        ), encoding="utf-8")
        manifest = folder / "cases.json"
        cases = json.loads(manifest.read_bytes())
        cases["Special input"] = {"settings": {"readers": ["special"]}, "error_contains": "missing"}
        manifest.write_text(json.dumps(cases), encoding="utf-8")
        code, message = self.invoke("verify", "billing-001")
        self.assertEqual(code, 1)
        self.assertIn("Special input", message)
        self.assertIn("NameError", message)

    def test_verify_names_a_mismatched_example_and_continues_with_the_catalog(self):
        for name in ("billing-001", "finance-001"):
            self.invoke("new", name)
        self.assertEqual(self.invoke("verify", "billing-001"), (0, "[PASS] billing-001 | 2 starter checks | 3 declared examples\n"))
        manifest = lab.discover()["billing-001"] / "cases.json"
        cases = json.loads(manifest.read_bytes())
        cases["Finance retains access"]["checks"]["Guest download"] = "failed"
        manifest.write_text(json.dumps(cases), encoding="utf-8")
        code, output = self.invoke("verify")
        self.assertEqual(code, 1)
        self.assertIn("[FAIL] billing-001", output)
        self.assertIn("'Finance retains access': 'Guest download': expected failed, observed passed", output)
        self.assertIn("[PASS] finance-001", output)
        self.assertFalse(self.workspace.exists())

    def test_verify_alternate_inputs_use_the_scenario_grader_and_stay_inside_its_folder(self):
        self.invoke("new", "billing-001")
        folder = lab.discover()["billing-001"]
        manifest = folder / "practice-inputs.json"
        manifest.write_text('{"snapshot.json":"Billing snapshot"}', encoding="utf-8")
        code, output = self.invoke("verify", "billing-001")
        self.assertEqual(code, 1)
        self.assertIn("snapshot.json", output)
        (folder / "snapshot.json").write_text('{"readers":["finance"]}', encoding="utf-16")
        self.assertEqual(self.invoke("verify", "billing-001")[0], 0)
        (folder / "snapshot.json").write_text('{"unknown":true}', encoding="utf-8")
        code, output = self.invoke("verify", "billing-001")
        self.assertEqual(code, 1)
        self.assertIn("practice-inputs.json, snapshot.json", output)
        manifest.write_text('{"../snapshot.json":"Billing snapshot"}', encoding="utf-8")
        code, output = self.invoke("verify", "billing-001")
        self.assertEqual(code, 1)
        self.assertIn("local JSON filename", output)

    def test_verify_checks_event_exports_on_passing_and_failing_examples(self):
        self.invoke("new", "billing-001")
        folder = lab.discover()["billing-001"]
        grader = folder / "grade.py"
        original = grader.read_text(encoding="utf-8")
        grader.write_text(original + '\n\ndef event_log(settings):\n'
                          '    return "[]\\n" if settings["readers"] == ["finance"] else ""\n', encoding="utf-8")
        code, output = self.invoke("verify", "billing-001")
        self.assertEqual(code, 1)
        self.assertIn("Finance retains access", output)
        self.assertIn("Event log line 1 must contain a JSON object", output)
        grader.write_text(original + '\n\nevent_log = 27\n', encoding="utf-8")
        code, output = self.invoke("verify", "billing-001")
        self.assertEqual(code, 1)
        self.assertIn("event_log(settings) as a function", output)
        repeated = '{"id":"ledger"}\n' * 2
        grader.write_text(original + f"\nEVENT_ID_FIELD = 'id'\n\ndef event_log(settings):\n"
                          f"    return {repeated!r}\n", encoding="utf-8")
        code, output = self.invoke("verify", "billing-001")
        self.assertEqual(code, 1)
        self.assertIn("event_log for starter.json", output)
        self.assertIn("More than one event has id='ledger'", output)

    def test_verify_accepts_a_new_choice_form_and_reports_unsupported_published_values(self):
        self.invoke("new", "billing-001")
        folder = lab.discover()["billing-001"]
        form = {"title": "Edit readers", "introduction": "Choose who can read the monthly export.",
                "fields": {"readers": {"label": "Readers", "type": "multiple",
                                       "choices": {"finance": "Finance", "guests": "Guests"}}}}
        source = folder / "settings-form.json"
        source.write_text(json.dumps(form), encoding="utf-8")
        self.assertEqual(self.invoke("verify", "billing-001")[0], 0)
        del form["fields"]["readers"]["choices"]["guests"]
        source.write_text(json.dumps(form), encoding="utf-8")
        code, output = self.invoke("verify", "billing-001")
        self.assertEqual(code, 1)
        self.assertIn("settings-form.json for starter.json", output)
        self.assertIn("supported value for readers", output)

    def test_verify_distinguishes_a_missing_example_file_from_a_bad_example_or_starter(self):
        self.invoke("new", "billing-001")
        folder = lab.discover()["billing-001"]
        case = {"settings": {"readers": ["finance"]}, "error_contains": "unknown group"}
        (folder / "cases.json").write_text(json.dumps({"Expected rejection": case}), encoding="utf-8")
        code, message = self.invoke("verify", "billing-001")
        self.assertEqual(code, 1)
        self.assertIn("settings were accepted", message)
        (folder / "cases.json").unlink()
        self.assertIn("0 declared examples", self.invoke("verify", "billing-001")[1])
        (folder / "starter.json").write_text('{"readers":["finance"]}', encoding="utf-8")
        self.assertEqual(self.invoke("verify", "billing-001")[0], 1)
        self.assertEqual(self.invoke("verify", "missing-001")[0], 2)

    def test_verify_finds_an_incomplete_scenario_even_when_listing_omits_it(self):
        self.invoke("new", "billing-001")
        self.invoke("new", "finance-001")
        (lab.discover()["billing-001"] / "grade.py").unlink()
        self.assertNotIn("billing-001", self.invoke("list")[1])
        for args in [("verify", "billing-001"), ("verify",)]:
            with self.subTest(args=args):
                code, message = self.invoke(*args)
                self.assertEqual(code, 1)
                self.assertIn("[FAIL] billing-001 | ValueError: Missing required scenario file: grade.py", message)
        self.assertIn("[PASS] finance-001", message)

    def test_declared_examples_must_demonstrate_at_least_one_working_defense(self):
        self.invoke("new", "billing-001")
        manifest = lab.discover()["billing-001"] / "cases.json"
        cases = json.loads(manifest.read_bytes())
        cases = {name: case for name, case in cases.items()
                 if not case.get("checks") or "failed" in case["checks"].values()}
        manifest.write_text(json.dumps(cases), encoding="utf-8")
        code, message = self.invoke("verify", "billing-001")
        self.assertEqual(code, 1)
        self.assertIn("pass every requirement", message)

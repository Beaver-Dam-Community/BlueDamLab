import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import lab


class EasyLabTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name)
        self.settings = self.workspace / "s3-001" / "settings.json"
        self.assertEqual(self.command("start", "s3-001")[0], 0)

    def command(self, *args):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            code = lab.main(args, workspace=self.workspace)
        return code, output.getvalue()

    def grade(self):
        code, output = self.command("grade", "s3-001", "--json")
        return code, json.loads(output)

    def policy(self):
        return json.loads(self.settings.read_text(encoding="utf-8"))

    def save(self, policy):
        self.settings.write_text(json.dumps(policy), encoding="utf-8")

    def test_starter(self):
        code, result = self.grade()
        self.assertEqual(code, 1)
        self.assertEqual(result["mode"], "local")
        self.assertEqual([c["passed"] for c in result["checks"]], [False, True, True])

    def test_compare_reports_a_fix_and_a_regression_in_the_same_edit(self):
        policy = self.policy()
        policy["staff"] = []
        self.save(policy)
        before = self.settings.read_bytes()
        code, output = self.command("grade", "s3-001", "--compare", "--json")
        self.assertEqual(code, 1)
        report = json.loads(output)
        self.assertEqual(report["baseline"], "starter")
        outcomes = [(row["starter"]["status"], row["status"]) for row in report["checks"]]
        self.assertEqual(outcomes, [("failed", "passed"), ("passed", "failed"), ("passed", "passed")])
        self.assertIn("#1 allow", report["checks"][0]["starter"]["evidence"])
        self.assertIn("Default deny", report["checks"][0]["evidence"])
        self.assertEqual(self.settings.read_bytes(), before)
        self.assertNotIn("starter", self.grade()[1]["checks"][0])

    def test_passing_comparison_uses_current_result_for_exit_code(self):
        policy = self.policy()
        policy["staff"][0]["folder"] = "notices"
        self.save(policy)
        code, output = self.command("grade", "s3-001", "--compare")
        self.assertEqual(code, 0)
        self.assertIn("Starter: allow [FAIL] -> current: deny [PASS]", output)
        self.assertIn("Starter evidence: restricted/monthly.txt", output)

    def test_scoped_allow_and_explicit_deny_both_pass(self):
        policy = self.policy()
        broad_read = policy["staff"][0]
        deny_restricted = {"effect": "deny", "action": "read", "folder": "restricted"}
        for rules in ([dict(broad_read, folder="notices")],
                      [broad_read, deny_restricted], [deny_restricted, broad_read]):
            with self.subTest(rules=rules):
                policy["staff"] = rules
                self.save(policy)
                code, result = self.grade()
                self.assertEqual((code, result["status"]), (0, "passed"))
                evidence = result["checks"][0]["evidence"]
                if len(rules) == 1:
                    self.assertIn("Default deny", evidence)
                else:
                    self.assertIn("Explicit deny", evidence)
                    for number, rule in enumerate(rules, 1):
                        self.assertIn(f"#{number} {rule['effect']}", evidence)

    def test_block_everything_breaks_both_jobs(self):
        self.save({"staff": [], "batch": []})
        code, result = self.grade()
        self.assertEqual(code, 1)
        self.assertEqual([c["passed"] for c in result["checks"]], [True, False, False])

    def test_windows_editor_encodings_grade_the_same_settings(self):
        text = self.settings.read_text(encoding="utf-8")
        for encoding in ("utf-8", "utf-8-sig", "utf-16"):
            with self.subTest(encoding=encoding):
                self.settings.write_bytes(text.encode(encoding))
                code, result = self.grade()
                self.assertEqual(code, 1)
                self.assertEqual([c["passed"] for c in result["checks"]], [False, True, True])

    def test_invalid_inputs_are_ungradable(self):
        for content in ('{"', '{}', '{"staff":[],"batch":[],"batch":[]}',
                        '{"staff":[{"effect":"deny","action":"reed","folder":"*"}],"batch":[]}'):
            with self.subTest(content=content):
                self.settings.write_text(content, encoding="utf-8")
                code, result = self.grade()
                self.assertEqual((code, result["status"]), (2, "error"))
        self.settings.unlink()
        self.assertEqual(self.grade()[0], 2)

    def test_broken_json_points_to_the_editor_location(self):
        self.settings.write_text('{\n  "staff": ,\n  "batch": []\n}', encoding="utf-8")
        code, result = self.grade()
        self.assertEqual(code, 2)
        self.assertIn("line 2, column 12", result["message"])
        self.assertNotIn("checks", result)

    def test_start_preserves_edits_and_list_discovers_scenario(self):
        policy = {"staff": [], "batch": []}
        self.save(policy)
        self.assertEqual(self.command("start", "s3-001")[0], 0)
        self.assertEqual(self.policy(), policy)
        self.assertIn("Easy | s3-001", self.command("list", "--all")[1])

    def test_new_scenario_uses_same_entry_points(self):
        root = self.workspace / "checkout"
        folder = root / "scenarios" / "easy" / "sample"
        folder.mkdir(parents=True)
        (folder / "README.md").write_text("# Example\n", encoding="utf-8")
        (folder / "starter.json").write_text('{"mode":"test"}', encoding="utf-8")
        (folder / "grade.py").write_text(
            "from grading import Check\n"
            "def grade(settings):\n"
            "    return [Check('mode', 'test', settings['mode'], 'check mode')]\n",
            encoding="utf-8",
        )
        with patch.object(lab, "ROOT", root):
            self.assertIn("Easy | sample | Example", self.command("list", "--all")[1])
            self.assertEqual(self.command("start", "sample")[0], 0)
            code, output = self.command("grade", "sample", "--json")
            self.assertEqual((code, json.loads(output)["status"]), (0, "passed"))

    def test_reset_preserves_previous_attempt_including_invalid_json(self):
        starter = self.settings.read_bytes()
        previous = b'{"staff":'
        self.settings.write_bytes(previous)
        self.assertEqual(self.command("reset", "s3-001")[0], 0)
        self.assertEqual(self.settings.read_bytes(), starter)
        self.assertEqual(self.command("reset", "s3-001")[0], 0)
        backups = list(self.settings.parent.glob("attempt-*.json"))
        self.assertEqual([backup.read_bytes() for backup in backups], [previous])

    def test_failed_reset_restores_the_original_bytes(self):
        previous = b'{"unfinished":'
        self.settings.write_bytes(previous)
        publish = lab.publish_new_file

        def fail_first(staged, destination):
            if staged.name == "starter":
                raise OSError("simulated write error")
            publish(staged, destination)

        with patch.object(lab, "publish_new_file", side_effect=fail_first):
            self.assertEqual(self.command("reset", "s3-001")[0], 2)
        self.assertEqual(self.settings.read_bytes(), previous)

    def test_reset_preserves_a_new_save_and_the_previous_attempt(self):
        self.settings.write_bytes(b"older edit")
        publish = lab.publish_new_file

        def user_saves_during_reset(staged, destination):
            destination.write_bytes(b"newer edit")
            publish(staged, destination)

        with patch.object(lab, "publish_new_file", side_effect=user_saves_during_reset):
            code, message = self.command("reset", "s3-001")
        self.assertEqual(code, 2)
        self.assertIn("newer attempt", message)
        self.assertEqual(self.settings.read_bytes(), b"newer edit")
        self.assertEqual([p.read_bytes() for p in self.settings.parent.glob("attempt-*.json")],
                         [b"older edit"])

    def test_failed_staging_leaves_an_edit_intact(self):
        self.settings.write_bytes(b"work in progress")
        with patch.object(Path, "write_bytes", side_effect=OSError("simulated full disk")):
            self.assertEqual(self.command("reset", "s3-001")[0], 2)
        self.assertEqual(self.settings.read_bytes(), b"work in progress")
        self.assertEqual(list(self.settings.parent.iterdir()), [self.settings])

    def test_image_selection(self):
        self.assertEqual(self.command("start", "ami-001")[0], 0)
        settings = self.workspace / "ami-001" / "settings.json"
        for owners, expected in [
            (["*"], [False, True, False, False, False]),
            ([], [False, False, True, False, True]),
            (["platform-team"], [True, False, True, False, True]),
            (["recovery-team", "platform-team"], [True, True, True, True, True]),
            (["platform-team", "recovery-team", "untested-vendor"], [True, True, True, True, False]),
        ]:
            with self.subTest(owners=owners):
                policy = {"product": "ledger-linux", "allowed_owners": owners}
                settings.write_text(json.dumps(policy), encoding="utf-8")
                code, output = self.command("grade", "ami-001", "--json")
                self.assertEqual(code, 0 if all(expected) else 1)
                self.assertEqual([c["passed"] for c in json.loads(output)["checks"]], expected)
        settings.write_text('{"product":"ledger-linux","allowed_owners":"*"}', encoding="utf-8")
        self.assertEqual(self.command("grade", "ami-001", "--json")[0], 2)

    def test_saved_backup_can_be_graded_independently_after_reset(self):
        policy = self.policy()
        policy["staff"][0]["folder"] = "notices"
        self.save(policy)
        self.assertEqual(self.command("reset", "s3-001")[0], 0)
        backup, = self.settings.parent.glob("attempt-*.json")
        before_reset = backup.read_bytes()
        after_reset = self.settings.read_bytes()
        code, raw = self.command("grade", "s3-001", "--settings", str(backup), "--compare", "--json")
        self.assertEqual(code, 0)
        checks = json.loads(raw)["checks"]
        self.assertEqual([c["status"] for c in checks], ["passed"] * 3)
        self.assertEqual(checks[0]["starter"]["status"], "failed")
        self.assertEqual(backup.read_bytes(), before_reset)
        self.assertEqual(self.settings.read_bytes(), after_reset)
        self.assertEqual(self.grade()[0], 1)

    def test_external_file_needs_no_started_attempt_and_reports_a_missing_file(self):
        source = self.workspace / "saved attempt.json"
        command = ("grade", "share-001", "--settings", str(source), "--json")
        code, raw = self.command(*command)
        self.assertEqual(code, 2)
        self.assertIn("saved attempt.json", json.loads(raw)["message"])
        source.write_text('{"target":"release/catalog.csv","permissions":["read"],"valid_minutes":60}',
                          encoding="utf-8")
        code, raw = self.command(*command)
        self.assertEqual((code, json.loads(raw)["status"]), (0, "passed"))
        self.assertFalse((self.workspace / "share-001").exists())

    def test_saved_publisher_names_do_not_interrupt_serialization(self):
        external = self.workspace / "selected publishers.json"
        names = ["recovery-team", "platform-team", "연구팀", "\ud800"]
        external.write_text(json.dumps({"product": "ledger-linux", "allowed_owners": names}), encoding="utf-8")
        command = [sys.executable, str(lab.ROOT / "lab.py"), "grade", "ami-001", "--settings", str(external)]
        result = subprocess.run(command + ["--json"], capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 1, result.stderr)
        allowlist = json.loads(result.stdout)["checks"][-1]
        self.assertEqual(allowlist["status"], "failed")
        self.assertTrue(all(name in allowlist["evidence"] for name in names))
        plain = subprocess.run(command, capture_output=True, encoding="utf-8")
        self.assertEqual(plain.returncode, 1, plain.stderr)
        self.assertIn("연구팀", plain.stdout)

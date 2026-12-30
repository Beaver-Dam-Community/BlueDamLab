import io
import json
import runpy
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from fnmatch import fnmatchcase
from itertools import product
from pathlib import Path
from unittest.mock import patch

import lab


class PolicyPreviewTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.settings = Path(temp.name) / "settings.json"
        self.folder = lab.discover()["s3-001"]

    def render(self, policy):
        self.settings.write_text(json.dumps(policy), encoding="utf-8")
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(lab.preview(self.folder, self.settings), 0)
        return json.loads(output.getvalue())

    def test_uses_same_validation_before_invoking_terraform(self):
        self.settings.write_text('{"staff":[]}', encoding="utf-8")
        with patch.object(lab.subprocess, "run") as invoked:
            with self.assertRaisesRegex(ValueError, "staff"):
                lab.preview(self.folder, self.settings)
            invoked.assert_not_called()

    @unittest.skipUnless(shutil.which("terraform"), "optional local Terraform")
    def test_rendered_network_groups_preserve_the_four_defensive_outcomes(self):
        self.folder = lab.discover()["network-001"]
        examples = [
            {"inbound": []},
            json.loads((self.folder / "starter.json").read_bytes()),
            {"inbound": [{"port": 443, "source": "0.0.0.0/0"}, {"port": 22, "source": "10.24.8.0/25"},
                         {"port": 22, "source": "10.24.8.128/25"}, {"port": 80, "source": "192.0.2.9/32"}]},
        ]
        for settings in examples:
            with self.subTest(settings=settings):
                snapshot = self.render(settings)
                earlier = lab.evaluate(self.folder, self.settings)
                self.settings.write_text(json.dumps(snapshot), encoding="utf-8")
                current = lab.evaluate(self.folder, self.settings)
                self.assertEqual([c.observed for c in current], [c.observed for c in earlier])
                self.assertEqual(len(snapshot["SecurityGroups"]), 2)
        with patch.object(lab.subprocess, "run") as invoked:
            with self.assertRaisesRegex(ValueError, "compact inbound settings"):
                lab.preview(self.folder, self.settings)
            invoked.assert_not_called()

    def test_access_table_shows_how_two_passing_solutions_differ(self):
        examples = json.loads((self.folder / "cases.json").read_bytes())
        for name, staff_output in [("Staff can read only notices", "deny"),
                                   ("An explicit deny protects the report", "allow")]:
            with self.subTest(example=name):
                self.settings.write_text(json.dumps(examples[name]["settings"]), encoding="utf-8")
                original = self.settings.read_bytes()
                self.assertTrue(all(item.passed for item in lab.evaluate(self.folder, self.settings)))
                out = io.StringIO()
                with redirect_stdout(out), patch.object(lab.shutil, "which") as lookup:
                    code = lab.main(["preview", "s3-001", "--access", "--settings", str(self.settings)],
                                    workspace=self.settings.parent / "unused")
                self.assertEqual(code, 0)
                lookup.assert_not_called()
                rows = [line.split() for line in out.getvalue().splitlines()[2:6]]
                self.assertEqual(rows, [
                    ["staff", "read", "deny*", "allow*", staff_output],
                    ["staff", "write", "deny", "deny", "deny"],
                    ["batch", "read", "deny", "deny", "deny"],
                    ["batch", "write", "deny", "deny", "allow*"],
                ])
                self.assertEqual(self.settings.read_bytes(), original)
                self.assertFalse((self.settings.parent / "unused").exists())

    @unittest.skipUnless(shutil.which("terraform"), "optional local Terraform")
    def test_render_edited_policy_as_valid_json(self):
        documents = self.render({
            "staff": [{"effect": "deny", "action": "read", "folder": "restricted"}],
            "batch": [],
        })
        self.assertEqual(set(documents), {"staff"})
        self.assertEqual(documents["staff"]["Statement"], [{
            "Effect": "Deny",
            "Action": "s3:GetObject",
            "Resource": "arn:aws:s3:::cloud-defense-lab-example/restricted/*",
        }])
        before = lab.evaluate(self.folder, self.settings)
        self.settings.write_text(json.dumps(documents), encoding="utf-8")
        self.assertEqual(lab.evaluate(self.folder, self.settings, iam_policies=True), before)

    def test_access_comparison_reports_extra_grants_even_at_the_same_passing_grade(self):
        cases = json.loads((self.folder / "cases.json").read_bytes())
        earlier = self.settings.with_name("narrow settings.json")
        earlier.write_text(json.dumps(cases["Staff can read only notices"]["settings"]), encoding="utf-8")
        self.settings.write_text(json.dumps(cases["An explicit deny protects the report"]["settings"]), encoding="utf-8")
        output = io.StringIO()
        with redirect_stdout(output), patch.object(lab.shutil, "which") as lookup:
            self.assertEqual(lab.main(["preview", "s3-001", "--access", "--settings", str(self.settings),
                                       "--compare-to", str(earlier)]), 0)
        lookup.assert_not_called()
        changes = output.getvalue().split("Changed permissions compared with narrow settings.json\n")[1]
        self.assertEqual(changes.strip(), "staff read output: deny -> allow (outside the three graded operations)")
        with redirect_stdout(io.StringIO()) as output:
            lab.preview(self.folder, earlier, access=True, compare=True)
        self.assertIn("staff read restricted: allow -> deny (graded operation)", output.getvalue())
        with redirect_stdout(io.StringIO()) as output:
            lab.preview(self.folder, earlier, access=True, compare_to=earlier)
        self.assertIn("No permission changed", output.getvalue())

    def test_access_comparison_reports_bad_inputs_without_partial_output(self):
        self.settings.write_bytes((self.folder / "starter.json").read_bytes())
        earlier = self.settings.with_name("invalid.json")
        earlier.write_text("null", encoding="utf-8")
        with redirect_stdout(io.StringIO()) as output:
            with self.assertRaisesRegex(ValueError, "Cannot compare with invalid.json"):
                lab.preview(self.folder, self.settings, access=True, compare_to=earlier)
            with self.assertRaisesRegex(ValueError, "Use --access"):
                lab.preview(self.folder, self.settings, compare=True)
            iam = lab.discover()["iam-001"]
            with self.assertRaisesRegex(ValueError, "does not provide a folder permission comparison"):
                lab.preview(iam, iam / "starter.json", access=True, compare=True)
        self.assertEqual(output.getvalue(), "")

    @unittest.skipUnless(shutil.which("terraform"), "optional local Terraform")
    def test_rendered_object_permissions_agree_with_the_local_grader(self):
        scenario = runpy.run_path(str(self.folder / "grade.py"))
        evaluate_rules = scenario["evaluate_rules"]
        s3_actions = {"read": "s3:GetObject", "write": "s3:PutObject"}
        prefixes = ("notices", "restricted", "output")
        broad_grants = [{"action": action, "effect": "allow", "folder": "*"} for action in s3_actions]

        for action, prefix in product(s3_actions, (*prefixes, "*")):
            allow = {"action": action, "effect": "allow", "folder": prefix}
            deny = dict(allow, effect="deny")
            # The same scope grants access to one role and removes access from the other.
            policy = {"staff": [allow], "batch": [deny, *broad_grants]}
            documents = self.render(policy)
            self.assertEqual(scenario["grade_iam"](documents), scenario["grade"](policy))
            for role, operation, folder in product(policy, s3_actions, (*prefixes, "new-folder")):
                with self.subTest(allow=allow, role=role, operation=operation, folder=folder):
                    resource = f"arn:aws:s3:::cloud-defense-lab-example/{folder}/example.txt"
                    matching = {statement["Effect"] for statement in documents[role]["Statement"]
                                if statement["Action"] == s3_actions[operation]
                                and fnmatchcase(resource, statement["Resource"])}
                    rendered = "allow" if "Allow" in matching and "Deny" not in matching else "deny"
                    local, _ = evaluate_rules(policy[role], operation, folder)
                    self.assertEqual(rendered, local)
        self.assertEqual(self.render({"staff": [], "batch": []}), {})

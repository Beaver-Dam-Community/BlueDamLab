import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from itertools import product
from pathlib import Path
from shutil import copy2, copytree, ignore_patterns


ROOT = Path(__file__).resolve().parents[1]
grade = runpy.run_path(str(ROOT / "scenarios/easy/share-001/grade.py"))["grade"]


class SharePolicyTest(unittest.TestCase):
    def test_scope_permissions_and_expiry(self):
        catalog = "release/catalog.csv"
        for target, permissions, minutes in product(
            [catalog, "*", "internal/prices.csv"], [[], ["read"], ["write"], ["read", "write"]],
            [0, 59, 60, 61, 1440],
        ):
            with self.subTest(target=target, permissions=permissions, minutes=minutes):
                checks = grade({"target": target, "permissions": permissions, "valid_minutes": minutes})
                meets_requirements = target == catalog and permissions == ["read"] and minutes == 60
                self.assertEqual(all(check.passed for check in checks), meets_requirements)

    def test_denial_evidence_identifies_scope_permission_and_expiry(self):
        checks = grade({"target": "release/catalog.csv", "permissions": ["read"], "valid_minutes": 60})
        self.assertIn("file outside link scope", checks[2].evidence)
        self.assertIn("write permission missing", checks[3].evidence)
        self.assertIn("+3600s", checks[4].evidence)
        self.assertIn("link expired", checks[4].evidence)
        self.assertNotIn("expired", checks[1].evidence)
        expired = grade({"target": "*", "permissions": ["read", "write"], "valid_minutes": 0})
        self.assertIn("link expired", expired[2].evidence)
        self.assertNotIn("outside link scope", expired[2].evidence)

    def test_unsigned_worksheet_uses_the_same_operations_and_instants(self):
        folder = ROOT / "scenarios/easy/share-001"
        worksheet = json.loads((folder / "worksheet.json").read_text(encoding="utf-8"))
        starter = json.loads((folder / "starter.json").read_text(encoding="utf-8"))
        self.assertEqual(grade(worksheet), grade(starter))
        worksheet.update(resource_path="partner-delivery/release/catalog.csv", sr="b", sp="r",
                         st="2026-09-14T23:00:00-10:00", se="2026-09-15T00:00:00-10:00")
        self.assertEqual(grade(worksheet), grade({"target": "release/catalog.csv",
                                                 "permissions": ["read"], "valid_minutes": 60}))
        self.assertIn("link not active yet", grade(worksheet)[5].evidence)
        for path in ("partner-delivery/*", "other-store/release/catalog.csv"):
            with self.subTest(path=path):
                self.assertFalse(grade(dict(worksheet, resource_path=path))[0].passed)

    def test_worksheet_rejects_ambiguous_scope_and_invalid_times(self):
        worksheet = json.loads((ROOT / "scenarios/easy/share-001/worksheet.json").read_text(encoding="utf-8"))
        for changes, field in [
            ({"sr": "b"}, "sr"), ({"resource_path": "https://example.invalid/blob"}, "resource_path"),
            ({"resource_path": "partner-delivery?example"}, "resource_path"), ({"sp": "wr"}, "sp"),
            ({"st": "2026-09-15T09:00:00+24:00"}, "st"), ({"st": "2026-09-15T09:00:00"}, "st"),
            ({"se": "2026-09-31T09:00:00Z"}, "se"), ({"se": worksheet["st"]}, "expiry"),
            ({"sig": "private-example"}, "unsigned worksheet"),
        ]:
            with self.subTest(changes=changes):
                with self.assertRaisesRegex(ValueError, field) as error:
                    grade(dict(worksheet, **changes))
                self.assertNotIn("private-example", str(error.exception))

    def test_cli_in_fresh_checkout(self):
        with tempfile.TemporaryDirectory() as directory:
            checkout = Path(directory) / "새 실습 폴더"
            checkout.mkdir()
            for module in ROOT.glob("*.py"):
                copy2(module, checkout)
            copytree(ROOT / "scenarios", checkout / "scenarios",
                     ignore=ignore_patterns(".terraform", "*.tfstate*", "__pycache__"))

            def run(*args):
                return subprocess.run(
                    [sys.executable, str(checkout / "lab.py"), *args], cwd=directory,
                    capture_output=True, encoding="utf-8", check=False,
                )

            self.assertIn("classic worksheets", run().stdout)
            self.assertIn("iam-001", run("list").stdout)
            self.assertEqual(run("status", "--incidents").returncode, 2)
            self.assertFalse((checkout / ".lab").exists())
            self.assertEqual(run("start", "share-001").returncode, 0)
            initial = run("grade", "share-001", "--json")
            self.assertEqual(initial.returncode, 1, initial.stderr)
            self.assertEqual([c["passed"] for c in json.loads(initial.stdout)["checks"]],
                             [True, True, False, False, False, True])
            settings = checkout / ".lab/share-001/settings.json"
            policy = {"target": "release/catalog.csv", "permissions": ["read"], "valid_minutes": 60}
            settings.write_text(json.dumps(policy), encoding="utf-8")
            self.assertEqual(run("grade", "share-001").returncode, 0)
            policy["valid_minutes"] = True
            settings.write_text(json.dumps(policy), encoding="utf-8")
            invalid = run("grade", "share-001", "--json")
            self.assertEqual(invalid.returncode, 2)
            self.assertIn("valid_minutes", json.loads(invalid.stdout)["message"])

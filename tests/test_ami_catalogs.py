import json
import shutil
import tempfile
import unittest
from itertools import permutations
from pathlib import Path

import lab


class ImageCatalogTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "ami-001"
        shutil.copytree(lab.discover()["ami-001"], self.folder)
        self.settings = Path(temp.name) / "settings.json"
        self.settings.write_text(json.dumps({
            "product": "ledger-linux", "allowed_owners": ["platform-team", "recovery-team"],
        }), encoding="utf-8")

    def grade(self):
        return lab.evaluate(self.folder, self.settings)

    def test_missing_or_incomplete_catalog_does_not_count_as_a_stopped_deployment(self):
        path = self.folder / "catalogs/no-approved-image.json"
        records = json.loads(path.read_bytes())
        path.unlink()
        for contents in (None, [], records[:1], "incomplete"):
            with self.subTest(contents=contents):
                if contents is not None:
                    path.write_text(json.dumps(contents), encoding="utf-8")
                checks = self.grade()
                self.assertEqual([c.status for c in checks], ["passed", "passed", "error", "passed", "passed"])
                self.assertIsNone(checks[2].observed)
                self.assertIn("no-approved-image.json", checks[2].evidence)

    def test_snapshot_must_still_distinguish_the_newer_external_image(self):
        path = self.folder / "catalogs/normal.json"
        records = json.loads(path.read_bytes())
        external = next(row for row in records if row["owner"] == "community")
        external["release"] = 1
        path.write_text(json.dumps(records), encoding="utf-8")
        checks = self.grade()
        self.assertEqual([c.status for c in checks], ["error", "passed", "passed", "passed", "passed"])
        self.assertIn("reference selections", checks[0].evidence)

    def test_tied_release_hold_is_order_independent_and_requires_two_eligible_candidates(self):
        path = self.folder / "catalogs/tied-release.json"
        images = json.loads(path.read_bytes())
        policy = json.loads(self.settings.read_bytes())
        selections = set()
        for order in permutations(images):
            path.write_text(json.dumps(order), encoding="utf-8")
            for action in ("hold", "first-listed"):
                self.settings.write_text(json.dumps(dict(policy, on_tie=action)), encoding="utf-8")
                check = self.grade()[3]
                self.assertEqual(check.passed, action == "hold")
                if action == "hold":
                    self.assertIn("platform-7, recovery-7", check.evidence)
                else:
                    selections.add(check.observed)
        self.assertEqual(selections, {"platform-7", "recovery-7"})
        images[0]["release"] = 6
        path.write_text(json.dumps(images), encoding="utf-8")
        self.assertEqual(self.grade()[3].status, "error")

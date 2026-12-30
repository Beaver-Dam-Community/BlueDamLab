import json
import shutil
import tempfile
import unittest
from pathlib import Path

import lab


class SnapshotSharingTest(unittest.TestCase):
    def test_restore_requires_the_expected_volume_content_and_preserves_other_checks(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "snapshot-001"
            shutil.copytree(lab.discover()[folder.name], folder)
            cases = json.loads((folder / "cases.json").read_bytes())
            settings = folder / "answer.json"
            settings.write_text(json.dumps(next(iter(cases.values()))["settings"]), encoding="utf-8")
            content = folder / "recovery-record.json"
            content.unlink()
            for data, expected in ((None, "error"), ("{}", "error"), ('{"catalog-west": "stale-release"}', "failed"),
                                   ('{"catalog-west": "catalog-release-018"}', "passed")):
                with self.subTest(data=data):
                    if data is not None:
                        content.write_text(data, encoding="utf-8")
                    checks = lab.evaluate(folder, settings)
                    self.assertEqual([c.status for c in checks], ["passed"] * 3 + [expected, "passed", "passed"])

    def test_rehearsal_does_not_change_settings_or_expose_private_grants(self):
        folder = lab.discover()["snapshot-001"]
        grade = lab.load_grader(folder)["grade"]
        cases = json.loads((folder / "cases.json").read_bytes())
        settled = cases["Blocking all public sharing can hide a retained public grant"]["settings"]
        before = json.dumps(settled)
        for _ in range(2):
            checks = grade(settled)
            self.assertEqual([x.passed for x in checks], [True, True, False, True, True, True])
            self.assertEqual(json.dumps(settled), before)

    def test_ambiguous_account_ids_are_rejected_exactly(self):
        folder = lab.discover()["snapshot-001"]
        grade = lab.load_grader(folder)["grade"]
        settings = json.loads((folder / "starter.json").read_bytes())
        for wrong in (222233334444, "2222", "２２２２３３３３４４４４", "*", None, True):
            settings["create_volume_permissions"]["catalog-west"] = [{"UserId": wrong}]
            with self.subTest(wrong=wrong), self.assertRaisesRegex(ValueError, "twelve-digit UserId"):
                grade(settings)

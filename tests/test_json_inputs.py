import json
import shutil
import tempfile
import unittest
from pathlib import Path

import lab
from lab_json import read_json


class JsonInputTest(unittest.TestCase):
    def test_ambiguous_fixture_fields_never_award_a_full_grade(self):
        samples = [
            ("ami-001", "catalogs/normal.json", "owner"),
            ("oidc-001", "requests.json", "sub"),
            ("alerts-001", "events.json", "errorCode"),
            ("s3-001", "objects.json", "notices/service.txt"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for scenario, name, key in samples:
                with self.subTest(scenario=scenario):
                    folder = root / scenario
                    shutil.copytree(lab.discover()[scenario], folder)
                    cases = read_json(folder / "cases.json")
                    passing = next(case for case in cases.values()
                                   if case.get("checks") and all(v == "passed" for v in case["checks"].values()))
                    settings = folder / "solution.json"
                    settings.write_text(json.dumps(passing["settings"]), encoding="utf-8")
                    source = folder / name
                    text = source.read_text(encoding="utf-8")
                    field = json.dumps(key) + ":"
                    self.assertIn(field, text)
                    source.write_text(text.replace(field, f'{field} "conflicting value", {field}', 1), encoding="utf-8")
                    if scenario == "ami-001":
                        checks = lab.evaluate(folder, settings)
                        self.assertEqual([c.status for c in checks], ["error", "passed", "passed", "passed", "passed"])
                        self.assertIn("Duplicate JSON key", checks[0].evidence)
                    else:
                        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
                            lab.evaluate(folder, settings)

    def test_invalid_numbers_are_rejected_and_bom_encodings_are_supported(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "answer.json"
            for token in ("NaN", "Infinity", "-Infinity"):
                path.write_text('{"field": ' + token + '}', encoding="utf-8")
                with self.subTest(token=token), self.assertRaisesRegex(ValueError, "answer.json"):
                    read_json(path)
            for encoding in ("utf-8-sig", "utf-16", "utf-32"):
                path.write_bytes('{"field": 3}'.encode(encoding))
                with self.subTest(encoding=encoding):
                    self.assertEqual(read_json(path), {"field": 3})

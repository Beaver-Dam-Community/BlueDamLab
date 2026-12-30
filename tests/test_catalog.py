import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import lab


class CatalogTest(unittest.TestCase):
    def test_legacy_form_default_must_reproduce_the_graders_recovery_decision(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "recovery-001"
            shutil.copytree(lab.discover()[folder.name], folder)
            path = folder / "settings-form.json"
            form = json.loads(path.read_bytes())
            form["fields"]["marker_recovery"]["default"] = "repeat-delete"
            path.write_text(json.dumps(form), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "default for 'marker_recovery' changes 'Recover the last visible"):
                lab.verify_scenario(folder, lab.evaluate)

    def test_scenario_examples_match_the_declared_results(self):
        folders = {**lab.discover(), "author template": lab.ROOT / "templates/easy"}
        for scenario, folder in folders.items():
            with self.subTest(scenario=scenario):
                requirements, count = lab.verify_scenario(folder, lab.evaluate)
                self.assertGreater(requirements, 0)
                cases = folder / "cases.json"
                self.assertEqual(count, len(json.loads(cases.read_bytes())) if cases.exists() else 0)

    def test_every_bundled_starter_runs_and_can_be_regraded(self):
        """Catch missing learner materials or accidental solutions in new scenarios."""
        with tempfile.TemporaryDirectory() as temporary:
            workspace = Path(temporary)
            catalog = lab.discover()
            self.assertTrue(catalog)
            for scenario, folder in catalog.items():
                with self.subTest(scenario=scenario):
                    def run(*arguments):
                        out = io.StringIO()
                        with redirect_stdout(out):
                            code = lab.main(arguments, workspace=workspace)
                        return code, out.getvalue()

                    for command in ("start", "explain"):
                        code, output = run(command, scenario)
                        self.assertEqual(code, 0)
                        self.assertTrue(output.startswith("# "))
                    settings = workspace / scenario / "settings.json"
                    original = settings.read_bytes()
                    self.assertEqual(original, (folder / "starter.json").read_bytes())
                    code, output = run("grade", scenario, "--json")
                    self.assertEqual(code, 1, "A starter must leave at least one requirement unmet.")
                    self.assertEqual(run("grade", scenario, "--json"), (code, output))
                    self.assertEqual(settings.read_bytes(), original)
                    report = json.loads(output)
                    self.assertEqual(report["scenario"], scenario)
                    self.assertEqual(report["status"], "failed")
                    checks = report["checks"]
                    self.assertTrue(any(not check["passed"] for check in checks))
                    self.assertEqual(len(checks), len({check["name"] for check in checks}))
                    for check in checks:
                        self.assertTrue(check["name"].strip())
                        self.assertEqual(check["passed"], check["expected"] == check["observed"])
                        if not check["passed"]:
                            self.assertTrue(check["hint"].strip())

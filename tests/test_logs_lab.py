import io
import json
import runpy
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import lab


class LogPrivacyTest(unittest.TestCase):
    def test_leaked_fixture_values_are_never_repeated_in_the_grade(self):
        folder = lab.discover()["logs-001"]
        with tempfile.TemporaryDirectory() as temporary:
            settings = Path(temporary) / "copy-all.json"
            settings.write_text(json.dumps({"default": "copy", "fields": {}}), encoding="utf-8")
            for options in ([], ["--json"], ["--compare", "--html"]):
                with self.subTest(options=options):
                    out = io.StringIO()
                    with redirect_stdout(out):
                        code = lab.main(["grade", folder.name, "--settings", str(settings), *options])
                    self.assertEqual(code, 1)
                    text = out.getvalue()
                    self.assertIn("session_token copied", text)
                    for sample in ("DEMO-PASSWORD-A", "DEMO-PASSWORD-B", "DEMO-SESSION", "sample@example.invalid"):
                        self.assertNotIn(sample, text)

    def test_mask_replaces_a_whole_new_object_without_changing_the_source(self):
        scenario = runpy.run_path(str(lab.discover()["logs-001"] / "grade.py"))
        event = {"request_id": "req-example", "client_context": {"contact": "sample@example.invalid"}}
        entry = scenario["project"](event, {"default": "mask", "fields": {"request_id": "copy"}})
        self.assertEqual(entry, {"request_id": "req-example", "client_context": "[REDACTED]"})
        self.assertEqual(event["client_context"], {"contact": "sample@example.invalid"})

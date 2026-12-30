import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import lab


class ReleaseProvenanceTest(unittest.TestCase):
    def setUp(self):
        self.source = lab.discover()["provenance-001"]
        cases = json.loads((self.source / "cases.json").read_bytes())
        self.solution = cases["The publishing workflow can release and roll back"]["settings"]

    def test_decisions_use_local_bytes_and_independent_verified_sources(self):
        events = [json.loads(line) for line in lab.load_grader(self.source)["event_log"](self.solution).splitlines()]
        rows = {e["eventName"]: e for e in events}
        bundle = json.loads((self.source / "bundle-contents.json").read_bytes())["current"].encode("utf-8")
        digest = hashlib.sha256(bundle).hexdigest()
        approved = rows["Current fare release"]
        diagnostic = rows["Matching bytes from the diagnostic workflow"]
        self.assertEqual(approved["candidate_sha256"], digest)
        self.assertEqual(diagnostic["candidate_sha256"], digest)
        self.assertEqual((approved["decision"], diagnostic["decision"]), ("admitted", "held"))
        self.assertNotEqual(approved["workflow"], diagnostic["workflow"])
        altered = rows["Changed bytes under the published filename"]
        self.assertNotEqual(altered["candidate_sha256"], altered["claimed_sha256"])
        self.assertIsNone(rows["Claim without a verifier record"]["receipt"])

    def test_damaged_reference_is_local_to_its_probes_and_stops_a_complete_log_export(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / self.source.name
            shutil.copytree(self.source, folder)
            path = folder / "verified-builds.json"
            records = json.loads(path.read_bytes())
            records["main-104"]["sha256"] = "0" * 64
            records["branch-37"]["ref"] = "refs/heads/main"
            path.write_text(json.dumps(records), encoding="utf-16")
            module = lab.load_grader(folder)
            checks = module["grade"](self.solution)
            self.assertEqual({c.name for c in checks if c.status == "error"}, {
                "Current fare release", "Changed bytes under the published filename", "Release from a trial branch"})
            self.assertTrue(all(c.passed for c in checks if c.status != "error"))
            with self.assertRaisesRegex(ValueError, "Cannot export Current fare release"):
                module["event_log"](self.solution)

import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import lab
import retention_rule_editor as editor
from retention_rules import trace_expiration
from scenario_runtime import load_grader
from rule_form import InvalidRule


class RetentionEditorTests(unittest.TestCase):
    def test_round_trip_preserves_unusual_prefix_and_ignores_an_empty_new_row(self):
        policy = {"rules": {"shift": {"enabled": True, "prefix": "desk\r\nnotes", "days": 14}}}
        draft = json.dumps(policy)
        page = editor.editor_page(draft, "token", None, "")
        self.assertIn("Key prefix (JSON string)", page)
        fields = {"settings": [draft], "0-days": ["14"], "0-prefix": [json.dumps("desk\r\nnotes")],
                  "0-enabled": ["yes"], "new-enabled": ["yes"]}
        self.assertEqual(editor.read_rules(fields), policy)
        fields["0-prefix"] = ["false"]
        with self.assertRaisesRegex(InvalidRule, "JSON string"):
            editor.read_rules(fields)

    def test_replace_rule_and_add_to_empty_schedule(self):
        policy = {"rules": {"cleanup": {"enabled": True, "prefix": "", "days": 14}}}
        fields = {"settings": [json.dumps(policy)], "0-days": [""], "0-prefix": [""], "0-remove": ["yes"],
                  "new-name": ["cleanup"], "new-prefix": ["receipts/"], "new-days": ["30"]}
        self.assertEqual(editor.read_rules(fields), {"rules": {"cleanup": {"enabled": False, "prefix": "receipts/", "days": 30}}})
        fields = {"settings": ['{"rules":{}}'], "new-name": ["desk <two>"], "new-prefix": [""],
                  "new-days": ["7"], "new-enabled": ["yes"]}
        self.assertEqual(editor.read_rules(fields)["rules"]["desk <two>"], {"enabled": True, "prefix": "", "days": 7})
        for days in ("0", "-1", "3.5", "invalid"):
            with self.subTest(days=days), self.assertRaises(InvalidRule):
                editor.read_rules(dict(fields, **{"new-days": [days]}))


class DispatchJournalTests(unittest.TestCase):
    def setUp(self):
        self.folder = lab.discover()["retention-001"]
        self.grader = load_grader(self.folder)


    def test_key_trace_reports_all_enabled_matches_and_the_exact_policy_day(self):
        policy = {"rules": {"bucket": {"enabled": True, "prefix": "", "days": 30},
                            "early": {"enabled": True, "prefix": "notes/", "days": 7},
                            "paused": {"enabled": False, "prefix": "notes/", "days": 1}}}
        before = trace_expiration(policy, "notes/new.txt", "6")
        self.assertEqual(before["decision"], "retained")
        self.assertEqual(before["firstEligibleDay"], 7)
        self.assertEqual([r["name"] for r in before["matchingRules"]], ["early", "bucket"])
        self.assertEqual(trace_expiration(policy, "notes/new.txt", "7")["decision"], "eligible")
        self.assertEqual(trace_expiration(policy, "Notes/new.txt", "7")["firstEligibleDay"], 30)
        self.assertEqual(trace_expiration({"rules": {}}, "notes/new.txt", 0)["matchingRules"], [])
        for day in (-1, True, "1.5", "", "１２"):
            with self.subTest(day=day), self.assertRaises(ValueError):
                trace_expiration(policy, "notes/new.txt", day)

    def test_utc_boundary_and_prefix_coverage_in_the_real_dispatch_journal(self):
        folder = self.folder
        replay = self.grader["event_log"]
        settings = json.loads((folder / "receipt-backlog.json").read_bytes())
        events = {e["eventID"]: e for e in map(json.loads, replay(settings).splitlines())}
        before, after = events["temporary-before"], events["temporary-at-boundary"]
        self.assertEqual(before["key"], after["key"])
        self.assertEqual((before["policyDay"], before["decision"]), (6, "retained"))
        self.assertEqual((after["policyDay"], after["decision"]), (7, "eligible"))
        self.assertEqual(events["receipt-settled"]["decision"], "eligible")
        self.assertEqual(events["receipt-pending"]["decision"], "retained")
        self.assertEqual(events["receipt-pending"]["matchingRules"], [])
        starter = json.loads((folder / "starter.json").read_bytes())
        at_boundary = [e for e in map(json.loads, replay(starter).splitlines()) if e["eventID"] == "temporary-at-boundary"][0]
        self.assertEqual([r["days"] for r in at_boundary["matchingRules"]], [7, 14])
        self.assertEqual(replay(starter), replay(starter))

    def test_invalid_or_missing_observations_do_not_create_evidence(self):
        original = self.folder
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / original.name
            shutil.copytree(original, folder)
            replay = load_grader(folder)["event_log"]
            sweeps = folder / "sweeps.json"
            row = json.loads(sweeps.read_bytes())[0]
            for changed, fragment in [([row, row], "distinct"), ([dict(row, key="")], "nonempty object key"),
                                      ([dict(row, checked="2020-01-01T00:00:00Z")], "precedes"),
                                      ([dict(row, created="2026-05-01T10:30:00")], "offset")]:
                with self.subTest(fragment=fragment):
                    sweeps.write_text(json.dumps(changed), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, fragment):
                        replay({"rules": {}})
            sweeps.unlink()
            with self.assertRaises(FileNotFoundError):
                replay({"rules": {}})
            self.assertEqual(len(lab.evaluate(folder, folder / "starter.json")), 6)

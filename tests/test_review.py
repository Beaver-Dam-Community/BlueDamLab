"""Compare exported grades with a new offline evaluation of the same inputs."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path

import lab
from incident import iam
from incident.review import review_download
from incident.recovery import Recovery
from incident.trail import Trail


class ReviewComparison(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.path = root / "downloaded report.json"
        case = iam.case_file(19)
        draft = iam.initial(case)
        self.iam = dict(scenario="iam-001", seed=19, draft=draft, report=iam.grade(case, draft))
        s3 = Recovery(root, demo=True)
        view = s3.action(dict(action="grade", value="", attempt=1, revision=0))
        self.s3 = dict(view, scenario="s3-003", schema="bluedamlab.s3.v1")
        trail = Trail(root, demo=True)
        view = trail.action(dict(action="grade", attempt=1, revision=0, draft=trail.state()["draft"]))
        self.trail = dict(view, scenario="trail-001", mode="local", schema="bluedamlab.trail.v1")

    def test_single_review_reports_only_recalculated_points_and_observations(self):
        for source, count in ((self.iam, 5), (self.s3, 7), (self.trail, 8)):
            with self.subTest(scenario=source["scenario"]):
                saved = json.loads(json.dumps(source))
                saved["notes"] = "private-notebook"
                result = review_download(saved)
                self.assertTrue(result["comparison"]["matches"])
                self.assertEqual(result["score"], saved["report"]["score"])
                self.assertEqual(len(result["checks"]), count)
                self.assertEqual(sum(row["max"] for row in result["checks"]), 100)
                self.assertEqual(sum(row["points"] for row in result["checks"]), result["score"])
                self.assertTrue(result["observations"])
                self.assertNotIn("private-notebook", json.dumps(result))
                self.assertNotIn("draft", result)
                saved["report"]["score"] = 100
                saved["report"]["checks"] = ["untrusted grade"]
                revised = review_download(saved)
                self.assertEqual(revised["comparison"], {"matches": False, "differences": ["checks", "score"]})
                self.assertEqual(revised["score"], result["score"])
                self.assertEqual(revised["observations"], result["observations"])
                self.assertEqual(revised["checks"], result["checks"])
                self.assertNotIn("untrusted grade", json.dumps(revised))

    def test_single_review_distinguishes_reproducible_legacy_checks_from_reopenable_exports(self):
        case = iam.case_file(0)
        draft = iam.initial(case)
        old = dict(scenario="iam-001", draft=draft, report=iam.grade(case, draft))
        self.assertIn("no shift seed", review_download(old)["restartLimit"])
        with self.assertRaisesRegex(ValueError, "after grading"):
            review_download(dict(self.iam, report=None))
        for record in (self.iam, self.s3):
            self.assertIsNone(review_download(json.loads(json.dumps(record)))["restartLimit"])
        with self.assertRaisesRegex(ValueError, "local practice"):
            review_download(dict(self.s3, mode="aws"))

    def compare_pair(self, older, newer, status, *, text=False):
        baseline = self.path.with_name("first report.json")
        files = {baseline: json.dumps(older).encode(), self.path: json.dumps(newer).encode()}
        for path, data in files.items():
            path.write_bytes(data)
        args = ["review", str(self.path), "--against", str(baseline)]
        with redirect_stdout(io.StringIO()) as output:
            code = lab.main(args if text else args + ["--json"])
        self.assertEqual(code, status, output.getvalue())
        for path, data in files.items():
            self.assertEqual(path.read_bytes(), data)
        return output.getvalue() if text else json.loads(output.getvalue())

    def s3_action(self, action, value=""):
        session = Recovery(self.path.parent, demo=True)
        view = session.view()
        result = session.action(dict(action=action, value=value, attempt=view["attempt"],
                                     revision=view["revision"]))
        return dict(result, scenario="s3-003", schema="bluedamlab.s3.v1")

    def test_comparison_names_incorrect_fields_even_at_equal_s3_scores(self):
        act = self.s3_action
        act("cite", "EV-004")
        act("choose", "r01")
        act("copy", "local-r03")
        first = act("grade")
        act("copy", "local-r02")
        second = act("grade")
        pair = self.compare_pair(first, second, 1)
        self.assertEqual((pair["before"], pair["after"], pair["changes"]), (60, 60, []))
        self.assertEqual(pair["registers"], [
            dict(version="local-copy-1", matches="r03", differences=["dock"]),
            dict(version="local-copy-2", matches="r02", differences=["dock", "seal"]),
        ])
        self.assertIn("Differs from receipt: dock, seal", self.compare_pair(first, second, 1, text=True))

    def test_absent_current_register_is_distinct_from_a_wrong_file(self):
        for row in self.s3["versions"]:
            self.s3_action("remove", row["version"])
        absent = self.s3_action("grade")
        self.assertIsNone(self.compare_pair(self.s3, absent, 1)["registers"][1])
        self.assertIn("Current read | No current register", self.compare_pair(self.s3, absent, 1, text=True))

    def test_two_s3_reports_explain_loss_despite_approved_reads(self):
        act = self.s3_action
        act("cite", "EV-004")
        act("choose", "r01")
        act("copy", "local-r01")
        complete = act("grade")
        act("remove", "local-r03")
        partial = act("grade")
        pair = self.compare_pair(complete, partial, 1)
        self.assertEqual((pair["before"], pair["after"]), (100, 80))
        self.assertEqual(pair["changes"], [{"name": "Evidence intact", "before": 20, "after": 0}])
        self.assertEqual(pair["onlyInBaseline"], ["local-r03"])
        self.assertEqual(pair["dispatch"], [True, True])
        summary = self.compare_pair(complete, partial, 1, text=True)
        self.assertIn("100/100 -> 80/100 (-20)", summary)
        self.assertIn("Current repair | Needs work", summary)
        self.assertIn("Current repair | Passed", self.compare_pair(partial, complete, 0, text=True))
        self.assertIn("approved -> approved", summary)
        self.assertIn("local-r03", summary)
        self.assertEqual(self.compare_pair(partial, complete, 0)["onlyInCurrent"], ["local-r03"])

    def test_s3_selected_source_can_change_without_a_copy_or_any_points(self):
        self.s3_action("choose", "r02")
        first = self.s3_action("grade")
        self.s3_action("choose", "r03")
        second = self.s3_action("grade")
        pair = self.compare_pair(first, second, 1)
        self.assertEqual(pair["changes"], [])
        self.assertEqual(pair["registers"][0], pair["registers"][1])
        self.assertEqual(pair["edits"], [dict(name="Recovery source", before="r02", after="r03")])
        self.assertIn("Recovery source | r02 -> r03", self.compare_pair(first, second, 1, text=True))

    def test_s3_copy_order_and_matching_content_survive_copying_a_copy(self):
        act = self.s3_action
        act("copy", "local-r03")
        first = act("grade")
        act("copy", "local-copy-1")
        act("copy", "local-r02")
        act("remove", "local-copy-1")
        act("cite", "EV-003")
        second = act("grade")
        self.assertEqual(self.compare_pair(first, second, 1)["edits"], [
            dict(name="Incident event", before="Not selected", after="EV-003"),
            dict(name="Copy contents in order", before="r03", after="r03, r03, r02"),
            dict(name="Removed versions", before="None", after="local-copy-1"),
        ])

    def test_s3_removals_use_version_order_even_after_ten_copies(self):
        for _ in range(10):
            self.s3_action("copy", "local-r03")
        first = self.s3_action("grade")
        for version in (10, 2, 1):
            self.s3_action("remove", "local-copy-" + str(version))
        second = self.s3_action("grade")
        self.assertEqual(self.compare_pair(first, second, 1)["edits"], [
            dict(name="Removed versions", before="None", after="local-copy-1, local-copy-2, local-copy-10")])

    def test_iam_compares_the_graded_choices_instead_of_checkbox_order(self):
        case = iam.case_file(0)

        def report(draft):
            return dict(scenario="iam-001", seed=0, draft=draft, report=iam.grade(case, draft))

        first = report(dict(iam.initial(case), citations=["CM-02", "CM-03"],
                            sources=["access-desk", "shift-handover"]))
        draft = deepcopy(first["draft"])
        for key in ("citations", "sources"):
            draft[key].reverse()
        for group in draft["policy"].values():
            for values in group.values():
                values.reverse()
        same = report(draft)
        self.assertEqual(self.compare_pair(first, same, 1)["edits"], [])
        self.assertIn("submitted answers are the same", self.compare_pair(first, same, 1, text=True))
        changed = report(dict(draft, guardrail="replay", citations=["CM-02"]))
        self.assertEqual(self.compare_pair(first, changed, 1)["edits"], [
            dict(name="IAM citations", before="CM-02, CM-03", after="CM-02"),
            dict(name="Next handover", before="Not selected", after=case["guardrails"][0]["label"]),
        ])

    def test_iam_uses_shift_labels_and_accepts_an_older_missing_citation_list(self):
        case = iam.case_file(19)
        first = deepcopy(self.iam)
        del first["draft"]["citations"]
        second = deepcopy(self.iam)
        second["draft"]["policy"]["assignments"]["release-operator"] = []
        second["report"] = iam.grade(case, second["draft"])
        pair = self.compare_pair(first, second, 1)
        self.assertEqual(len(pair["edits"]), 1)
        self.assertEqual(pair["edits"][0]["name"], "Policies for " + case["roles"]["release-operator"])

    def test_audit_distinguishes_an_extra_space_even_if_the_outcomes_match(self):
        from incident.trail import review

        def record(prefix, batch):
            draft = dict(self.trail["draft"], prefix=prefix)
            data = dict(self.trail, batch=batch, schema="bluedamlab.trail.v2", draft=draft)
            return dict(data, report=review(data))

        first, second = record("north/", 1), record("north/ ", 2)
        pair = self.compare_pair(first, second, 1)
        self.assertEqual((pair["changes"], pair["coverage"]), ([], []))
        self.assertEqual(pair["edits"], [
            dict(name="Object ARN starts with", before='"north/"', after='"north/ "'),
        ])
        self.assertEqual(self.compare_pair(second, record("north/ ", 3), 1)["edits"], [])

    def test_pair_checks_grades_before_showing_deltas(self):
        altered = deepcopy(self.s3)
        altered["report"]["checks"][0]["passed"] = True
        for older, newer, label in ((altered, self.s3, "baseline"), (self.s3, altered, "current")):
            result = self.compare_pair(older, newer, 3)
            self.assertEqual(result, {"status": "mismatch", "differences": {label: ["checks"]}})
            self.assertIn("No score comparison", self.compare_pair(older, newer, 3, text=True))
        for invalid in (self.iam, dict(self.s3, mode="aws"), dict(self.s3, report=None)):
            self.assertEqual(self.compare_pair(invalid, self.s3, 2)["status"], "error")

    def test_pair_requires_same_shift_and_explains_iam_access(self):
        case = iam.case_file(0)
        draft = iam.initial(case)
        first = dict(scenario="iam-001", seed=0, draft=draft, report=iam.grade(case, draft))
        self.assertIn("shift", self.compare_pair(first, self.iam, 2)["message"])
        legacy = dict(first)
        del legacy["seed"]
        self.assertIn("shift", self.compare_pair(first, legacy, 2)["message"])
        newer = deepcopy(first)
        for grants in newer["draft"]["policy"]["assignments"].values():
            grants.clear()
        newer["report"] = iam.grade(case, newer["draft"])
        delta = self.compare_pair(first, newer, 1)
        self.assertEqual(len(delta["access"]), 6)
        self.assertEqual({row["after"] for row in delta["access"]}, {"deny"})
        self.assertIn("Service continuity", self.compare_pair(first, newer, 1, text=True))

    def test_iam_grant_changes_distinguish_required_and_forbidden_access_at_80(self):
        case = iam.case_file(0)
        draft = dict(iam.initial(case), event="EV-004", sources=["shift-handover", "access-desk"],
                     citations=["CM-02", "CM-03"], guardrail="matrix")

        def snapshot():
            return dict(scenario="iam-001", seed=0, draft=deepcopy(draft), report=iam.grade(case, draft))

        shared = draft["policy"]["policies"]["shift-handover"]
        shared.remove("publish-release")
        first = snapshot()
        shared.remove("update-access")
        second = snapshot()
        pair = self.compare_pair(first, second, 1)
        self.assertEqual((pair["before"], pair["after"], pair["changes"], pair["access"]), (80, 80, [], []))
        self.assertEqual({c["role"]: c["required"] for c in pair["retained"]},
                         {"release-operator": "deny", "access-owner": "allow"})
        for row in pair["retained"]:
            self.assertEqual(row["before"], ["access-desk", "shift-handover"])
            self.assertEqual(row["after"], ["access-desk"])
        summary = self.compare_pair(first, second, 1, text=True)
        self.assertIn("Still allowed (must be denied)", summary)
        self.assertIn("Still allowed (required for service)", summary)
        self.assertEqual(self.compare_pair(second, second, 1)["retained"], [])

    def test_audit_pair_compares_checks_across_verification_batches(self):
        from incident.trail import review
        a = dict(self.trail, batch=1, schema="bluedamlab.trail.v2")
        b = dict(a, batch=2, draft=dict(a["draft"], read=True, write=True, event="EV-103", cause="read"))
        a["report"], b["report"] = review(a), review(b)
        self.assertEqual(self.compare_pair(a, b, 0)["batches"], [1, 2])
        self.assertIn("Verification batch | 1 -> 2", self.compare_pair(a, b, 0, text=True))
        self.assertIn("No point changes", self.compare_pair(b, b, 0, text=True))

    def test_audit_equal_points_can_hide_different_missing_writes(self):
        from incident.trail import case_file, review
        def narrowed(batch, subfolder):
            draft = dict(self.trail["draft"], read=True, write=True, event="EV-103", cause="read",
                         prefix=case_file(0)["target"] + subfolder)
            record = dict(self.trail, batch=batch, schema="bluedamlab.trail.v2", draft=draft)
            return dict(record, report=review(record))

        first, second = narrowed(1, "north/"), narrowed(2, "east/signed/")
        pair = self.compare_pair(first, second, 1)
        self.assertEqual((pair["before"], pair["after"], pair["changes"]), (50, 50, []))
        self.assertEqual(pair["coverage"], [
            dict(actor="Intake", operation="PutObject", before="recorded", after="missing"),
            dict(actor="Reviewer", operation="PutObject", before="missing", after="recorded"),
        ])
        self.assertIn("Intake / PutObject | recorded -> missing", self.compare_pair(first, second, 1, text=True))

    def test_rotating_verification_records_alone_never_changes_coverage(self):
        from incident.trail import blank, case_file, review
        from incident.review import pair_review
        for seed in range(9):
            case = case_file(seed)
            record = dict(self.trail, seed=seed, draft=blank(case))
            record.pop("batch", None)
            legacy = dict(record, report=review(record))
            for batch in range(1, 13):
                current = dict(record, schema="bluedamlab.trail.v2", batch=batch)
                grade = review(current)
                duties = {(r["event"]["actor"], r["event"]["eventName"]) for r in grade["results"]}
                self.assertEqual(len(duties), 6)
                self.assertEqual(pair_review(legacy, dict(current, report=grade))["coverage"], [])

    def run_review(self, record, status, *, compare=True, text=False):
        self.path.write_text(json.dumps(record), encoding="utf-8")
        return self.review_file(status, compare=compare, text=text)

    def review_file(self, status, *, compare=True, text=False):
        before = self.path.read_bytes()
        args = ["review", str(self.path)]
        if compare:
            args.append("--compare")
        if not text:
            args.append("--json")
        with redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(lab.main(args), status)
        self.assertEqual(before, self.path.read_bytes())
        return stdout.getvalue() if text else json.loads(stdout.getvalue())

    def test_review_waits_for_completed_downloads_even_if_the_bytes_are_valid(self):
        original = self.path
        for suffix in (".tmp", ".CRDOWNLOAD", ".part", ".Partial", ".download"):
            self.path = original.with_suffix(".json" + suffix)
            for compare in (False, True):
                with self.subTest(suffix=suffix, compare=compare):
                    error = self.run_review(self.iam, 2, compare=compare)
                    self.assertIn("download to finish", error["message"])
                    self.assertNotIn("score", error)
        self.path = original.with_suffix(".partial.json")
        self.assertTrue(self.run_review(self.iam, 1)["comparison"]["matches"])
        self.path = original.with_suffix("")
        self.assertTrue(self.run_review(self.s3, 1)["comparison"]["matches"])

    def test_backups_and_live_checks_never_receive_a_local_score(self):
        # Browser backups have no case seed. Treating one as a legacy IAM
        # report could produce a plausible score for the wrong attempt.
        draft = iam.initial(iam.case_file(0))
        for scenario in ("iam-001", "trail-001"):
            backup = dict(scenario=scenario, action="save", attempt=1, revision=2, time=123, draft=draft)
            for compare in (False, True):
                error = self.run_review(backup, 2, compare=compare)
                self.assertIn("backup", error["message"])
                self.assertNotIn("score", error)
        for record in (dict(self.iam, mode="aws"), dict(self.iam, live={"phase": "complete"}),
                       dict(self.iam, console={}), dict(self.iam, report={"console": {}})):
            error = self.run_review(record, 2, compare=False)
            self.assertIn("AWS", error["message"])
            self.assertNotIn("score", error)
        legacy = self.run_review(dict(scenario="iam-001", draft=draft), 1, compare=False)
        self.assertEqual(legacy["score"], iam.grade(iam.case_file(0), draft)["score"])

    def test_wrong_export_identifies_the_right_debrief_control(self):
        draft = dict(scenario="trail-001", seed=0, draft=self.trail["draft"])
        self.assertIn("Download report", self.run_review(draft, 2)["message"])
        self.assertIn("Export and print", self.run_review(self.iam["draft"]["policy"], 2)["message"])
        self.path = self.path.with_suffix(".jsonl")
        for events in ("", '{}\n{}\n'):
            self.path.write_text(events, encoding="utf-8")
            error = self.review_file(2)
            self.assertIn("Download report", error["message"])
            self.assertNotIn("score", error)
        with redirect_stderr(io.StringIO()) as stderr, redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(lab.main(["review", str(self.path)]), 2)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("Download report", stderr.getvalue())

    def test_match_is_separate_from_passing_and_ignores_snapshot_times(self):
        self.s3["report"]["checked"] = self.s3["report"]["inventory"]["observed"] = "2001-01-01T00:00:00Z"
        self.trail["report"]["checked"] = "2002-01-01T00:00:00Z"
        for record in (self.iam, self.s3, self.trail):
            with self.subTest(scenario=record["scenario"]):
                result = self.run_review(record, 1)
                self.assertEqual(result["comparison"], {"matches": True, "differences": []})
                self.assertFalse(result["passed"])
                self.assertEqual(result["score"], record["report"]["score"])
                self.assertNotIn("comparison", self.run_review(record, 1, compare=False))
                self.assertIn("Saved grade matches", self.run_review(record, 1, text=True))

    def test_same_score_can_hide_different_decisions_and_data_types(self):
        for record in (self.iam, self.s3, self.trail):
            with self.subTest(scenario=record["scenario"]):
                altered = deepcopy(record)
                row = altered["report"]["checks"][0]
                row["passed"] = int(row["passed"])
                result = self.run_review(altered, 3)
                self.assertEqual(result["comparison"], {"matches": False, "differences": ["checks"]})
                self.assertEqual(result["score"], record["report"]["score"])
                self.assertIn("checks", self.run_review(altered, 3, text=True))

    def test_replayed_audit_pass_cannot_hide_an_inconsistent_saved_grade(self):
        self.trail["draft"].update(read=True, write=True, event="EV-103", cause="read")
        result = self.run_review(self.trail, 3)
        self.assertTrue(result["passed"])
        self.assertIn("results", result["comparison"]["differences"])
        self.assertIn("score", result["comparison"]["differences"])
        result.pop("comparison")
        self.trail["report"] = result
        self.assertTrue(self.run_review(self.trail, 0)["comparison"]["matches"])

    def test_inconsistent_inventory_and_extra_fields_are_reported(self):
        self.s3["report"]["inventory"]["markers"] = 2
        self.s3["report"]["unexpected"] = True
        comparison = self.run_review(self.s3, 3)["comparison"]
        self.assertEqual(comparison["differences"], ["inventory", "unexpected fields"])

    def test_ambiguous_inputs_and_live_results_are_not_compared(self):
        for invalid in ([], {}, dict(self.iam, report=None), dict(self.iam, console={}),
                        dict(self.iam, live={"phase": "complete"}), dict(self.s3, mode="aws"),
                        dict(self.trail, mode="aws"), dict(self.trail, schema="future")):
            result = self.run_review(invalid, 2)
            self.assertEqual(result["status"], "error")
            self.assertNotIn("score", result)
        self.assertIn("TRAIL-001", self.run_review({}, 2, compare=False)["message"])

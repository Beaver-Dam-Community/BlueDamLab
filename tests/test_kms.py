"""KMS-001 receipt provenance, diagnosis, partial repairs and replay contract."""

from copy import deepcopy
from itertools import product
from unittest import TestCase
from unittest.mock import patch

from incident import kms


def repaired(seed=0, **changes):
    case = kms.case_file(seed)
    event = case["source"][2 + seed % 3]["id"]
    grant = ("legacy", "recovery", "bridge")[seed % 3]
    return dict(dict(event=event, grant=grant, recovery=True, desk=True, kind=True, match="subset",
                     legacy=False, bridge=False, writer=True), **changes)


class BackupReceipts(TestCase):
    def test_each_shift_has_one_first_unauthorized_success_and_a_separate_failed_retry(self):
        for seed in [*range(27), 445, 10203, 2**31 - 1]:
            case = kms.case_file(seed)
            evidence = kms.replay(case, case["starter"])
            finding = kms.incident(case)
            self.assertEqual(len({r["id"] for r in evidence}), 7)
            self.assertEqual(sorted(evidence, key=lambda r: r["time"]), evidence)
            self.assertEqual(finding["id"], repaired(seed)["event"])
            self.assertEqual(finding["grants"], [repaired(seed)["grant"]])
            self.assertEqual(finding["outcome"], "Opened")
            self.assertEqual(finding["duty"], ("export", "neighbor", "manifest")[seed % 3])
            retry = next(r for r in evidence if r["duty"] == "retry")
            self.assertNotEqual(retry["stored"], retry["context"])
            self.assertTrue(retry["grants"])
            self.assertEqual(retry["outcome"], "Context mismatch")
            self.assertLess(retry["time"], finding["time"])
            self.assertEqual(sum(r["outcome"] == "Opened" for r in evidence), 4)
            self.assertFalse(kms.evaluate(seed, kms.blank(case))["passed"])

    def test_only_the_first_success_and_its_own_grant_receive_both_diagnosis_points(self):
        for seed in range(9):
            events = [""] + [r["id"] for r in kms.case_file(seed)["source"]]
            correct = repaired(seed)
            for event, grant in product(events, ["", *kms.GRANTS]):
                grade = kms.evaluate(seed, dict(correct, event=event, grant=grant))
                score = 80 + 10 * (correct["event"] == event) + 10 * (correct["grant"] == grant)
                self.assertEqual(grade["score"], score)
                self.assertEqual(grade["passed"], score == 100)
                self.assertTrue(all(c["detail"] for c in grade["checks"]))

    def test_original_pair_feedback_separates_permission_from_evidence_points(self):
        for seed in range(9):
            case = kms.case_file(seed)
            for event, grant in product([""] + [row["id"] for row in case["source"]], ["", *kms.GRANTS]):
                grade = kms.evaluate(seed, repaired(seed, event=event, grant=grant))
                before = deepcopy(grade)
                note = kms.citation_note(grade)
                self.assertEqual(grade, before)
                if not grant or not event or grade["score"] == 100:
                    self.assertEqual(note, "")
                    continue
                row = next(r for r in kms.replay(case, case["starter"]) if r["id"] == event)
                match = "matched" if grant in row["grants"] else "did not match"
                self.assertIn(f"{kms.GRANTS[grant]} {match} {event} ({row['actor']} · {row['operation']})", note)
                self.assertEqual("10 grant points" in note, grade["checks"][1]["passed"])
                self.assertEqual("Keep this receipt" in note, grade["checks"][0]["passed"])
                self.assertEqual("Review the timeline" in note, grade["score"] == 80)

    def test_high_score_can_hide_two_different_operational_failures(self):
        left = kms.evaluate(0, repaired(kind=False))
        right = kms.evaluate(0, repaired(match="equals"))
        for grade, missed in [(left, "Other record type"), (right, "Incremental restore")]:
            self.assertEqual(grade["score"], 85)
            self.assertFalse(grade["passed"])
            self.assertEqual([c["name"] for c in grade["checks"] if not c["passed"]], [missed])
        self.assertTrue(kms.evaluate(0, repaired())["passed"])

    def test_taking_everything_offline_and_retaining_a_parallel_path_both_fail(self):
        for draft in (repaired(recovery=False, writer=False), repaired(bridge=True)):
            result = kms.evaluate(0, draft)
            self.assertFalse(result["passed"])
            self.assertEqual(result["score"], 70 if draft["writer"] else 60)
        both = kms.evaluate(0, repaired(bridge=True))
        by_duty = {r["duty"]: r for r in both["results"]}
        self.assertEqual(by_duty["full"]["grants"], ["recovery", "bridge"])
        self.assertEqual(by_duty["neighbor"]["grants"], ["bridge"])
        self.assertIn("Continuity", both["checks"][4]["detail"])

    def test_operation_workload_and_literal_context_are_independent(self):
        base = kms.case_file(0)["source"]
        full = next(r for r in base if r["duty"] == "full")
        plan = repaired()
        def outcome(**changes):
            return kms.decide(plan, "Dispatch", dict(full, **changes))["outcome"]
        self.assertEqual(outcome(operation="Encrypt"), "Denied")
        self.assertEqual(outcome(actor="Writer"), "Denied")
        self.assertEqual(outcome(actor="Observer"), "Denied")
        self.assertEqual(outcome(context={"Kind": "backup", "Desk": "Dispatch"}), "Opened")
        self.assertEqual(outcome(context={"Desk": "dispatch", "Kind": "backup"}), "Denied")
        self.assertEqual(outcome(context={"Desk": "Dispatch", "Kind": "backup "}), "Denied")
        self.assertEqual(outcome(context={"Desk": "Dispatch", "Kind": "backup", "Part": "8"}), "Context mismatch")
        extended = {"Desk": "Dispatch", "Kind": "backup", "Batch": "9", "Part": "8"}
        self.assertEqual(outcome(context=extended, stored=extended), "Opened")

    def test_probe_ids_and_details_change_but_the_original_and_score_do_not(self):
        for seed in range(9):
            draft = repaired(seed)
            before = deepcopy(draft)
            source = kms.case_file(seed)["source"]
            ids = {r["id"] for r in source}
            parts = set()
            for batch in [1, 2, 3, 6, 91, 2**31 - 1]:
                case = kms.case_file(seed, batch)
                result = kms.evaluate(seed, draft, batch)
                self.assertEqual(case["source"], source)
                self.assertEqual(draft, before)
                self.assertEqual(result["score"], 100)
                self.assertEqual(result, kms.evaluate(seed, draft, batch))
                self.assertEqual(len(result["results"]), 7)
                self.assertFalse(ids.intersection(r["id"] for r in result["results"]))
                ids.update(r["id"] for r in result["results"])
                parts.add(next(r["context"]["Part"] for r in result["results"] if r["duty"] == "part"))
                self.assertEqual(sum(r["expected"] is not None for r in result["results"]), 6)
            self.assertEqual(len(parts), 6)

    def test_ambiguous_or_missing_receipts_cannot_earn_credit(self):
        for group in ("source", "probes"):
            case = kms.case_file(0)
            with patch.object(kms, "case_file", return_value=case):
                case[group].pop()
                with self.assertRaisesRegex(ValueError, "verification batch"):
                    kms.evaluate(0, repaired())
        case = kms.case_file(2)
        case["starter"]["match"] = "subset"
        case["starter"]["kind"] = False
        with self.assertRaisesRegex(ValueError, "one first grant"):
            kms.incident(case)


class KmsInputs(TestCase):
    def test_strict_draft(self):
        valid = repaired()
        for field in valid:
            copy = valid.copy()
            del copy[field]
            with self.assertRaises(ValueError):
                kms.evaluate(0, copy)
        for field in kms.SWITCHES:
            for value in (None, "", 0, 1, {}, [], "true"):
                with self.assertRaises(ValueError):
                    kms.evaluate(0, dict(valid, **{field: value}))
        for invalid in [None, [], "x", dict(valid, score=100), repaired(event="KR-113"),
                        repaired(event=[]), repaired(grant={}), repaired(grant="Export"),
                        repaired(match=""), repaired(match="Subset"), repaired(match=True)]:
            with self.assertRaises(ValueError):
                kms.evaluate(0, invalid)

    def test_review_requires_local_schema_and_reproducible_input(self):
        record = dict(schema=kms.SCHEMA, mode="local", draft=repaired(), seed=0, batch=1)
        self.assertEqual(kms.review(record), kms.evaluate(0, repaired()))
        for field in record:
            copy = record.copy()
            del copy[field]
            with self.assertRaises(ValueError):
                kms.review(copy)
        for invalid in [dict(record, mode="aws"), dict(record, schema="bluedamlab.kms.v2")]:
            with self.assertRaises(ValueError):
                kms.review(invalid)

    def test_integer_shift_and_positive_batch(self):
        for invalid in (None, True, False, 1.0, "0", -1, 2**31, [], {}):
            with self.assertRaises(ValueError):
                kms.case_file(invalid)
            with self.assertRaises(ValueError):
                kms.case_file(0, invalid)
        with self.assertRaises(ValueError):
            kms.case_file(0, 0)

"""Opt-in KMS-001 scoring checks across all grant plans and evidence selections.

The normal matrix checks operational outcomes independently. This slower run
also checks that the two citations can never change a job's result or each
other's points. Run the command in docs/grading.md from the source root.
"""

from itertools import product
from unittest import TestCase

from incident import kms
from incident.review import compare_grade, recalculate


class CitationMatrix(TestCase):
    def test_all_276480_grant_and_citation_combinations(self):
        total = passes = 0
        grants = ("", "recovery", "bridge", "legacy", "writer")
        for seed, batch in product(range(9), range(1, 7)):
            original = kms.original_evidence(seed)
            rows = original["receipts"]
            receipts = [""] + [row["id"] for row in rows]
            self.assertEqual(len(set(receipts)), 8)
            first = next(row for row in rows if row["outcome"] == "Opened" and (
                row["actor"] != "Restore" or row["context"]["Desk"] != original["desk"]
                or row["context"]["Kind"] != "backup"))
            grant = ("legacy", "recovery", "bridge")[seed % 3]
            previous_passes = passes
            for settings in product((False, True), repeat=7):
                recovery, desk, kind, bridge, legacy, writer, subset = settings
                plan = dict(recovery=recovery, desk=desk, kind=kind, bridge=bridge, legacy=legacy,
                            writer=writer, match="subset" if subset else "equals")
                reference = kms.evaluate(seed, dict(plan, event=first["id"], grant=grant), batch)
                for event, selected in product(receipts, grants):
                    draft = dict(plan, event=event, grant=selected)
                    grade = kms.evaluate(seed, draft, batch)
                    sample = seed, batch, draft
                    credit = [10 if event == first["id"] else 0, 10 if selected == grant else 0]
                    self.assertEqual([r["points"] for r in grade["checks"][:2]], credit, sample)
                    self.assertEqual(grade["checks"][2:], reference["checks"][2:], sample)
                    self.assertEqual(grade["results"], reference["results"], sample)
                    self.assertEqual(grade["score"], reference["score"] - 20 + sum(credit), sample)
                    self.assertIs(grade["passed"], grade["score"] == 100, sample)
                    citation = grade["evidence"]["selected"]
                    self.assertEqual(citation["id"] if citation else "", event, sample)
                    self.assertEqual(grade["evidence"]["grant"], selected, sample)
                    if reference["passed"] or sum(credit) == 20:
                        record = dict(scenario="kms-001", schema=kms.SCHEMA, mode="local",
                                      seed=seed, batch=batch, draft=draft, report=grade)
                        self.assertTrue(compare_grade(record, recalculate(record))["matches"], sample)
                    total += 1
                    passes += grade["passed"]
            self.assertEqual(passes - previous_passes, 1, (seed, batch))
        self.assertEqual((total, passes), (276480, 54))

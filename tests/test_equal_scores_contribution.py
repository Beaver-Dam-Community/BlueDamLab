"""Equal scores can hide a transfer of harm. See docs/contributing-a-check.md."""

import json
import unittest

from incident import iam, kms, recovery, trail
from incident.review import pair_review


def compare(a, b):
    # Round-trip the two in-memory records as the browser would. For example,
    # a tuple in a register event becomes a JSON array.
    earlier, later = json.loads(json.dumps([a, b]))
    return pair_review(earlier, later)


class EqualTotals(unittest.TestCase):
    def test_iam_same_categories_different_outage(self):
        case = iam.case_file(0)

        def report(reader):
            draft = dict(iam.initial(case), event="EV-004", sources=["shift-handover", "access-desk"],
                         citations=["CM-02", "CM-03"], guardrail="matrix")
            policy = draft["policy"]
            policy["assignments"]["release-operator"].remove("access-desk")
            policy["policies"]["shift-handover"] = []
            policy["policies"][reader].append("view-status")
            return dict(scenario="iam-001", mode="local", seed=0, draft=draft, report=iam.grade(case, draft))

        pair = compare(report("release-desk"), report("access-desk"))
        self.assertEqual((pair["before"], pair["after"]), (95, 95))
        self.assertEqual(pair["changes"], [])  # Both are missing one required read.
        self.assertEqual({(c["role"], c["duty"], c["before"], c["after"]) for c in pair["access"]}, {
            ("access-owner", "view-status", "deny", "allow"),
            ("release-operator", "view-status", "allow", "deny"),
        })

    def test_s3_same_reader_different_findings(self):
        def report(event, source):
            # The approved copy is already current. Only the written finding changes.
            state = recovery.initial(None, demo=True)
            state.update(event=event, choice=source, copies=[0])
            view = recovery.public(state, None)
            result = recovery.evaluate(state, recovery.local_snapshot(state))
            return dict(view, scenario="s3-003", schema="bluedamlab.s3.v1", report=result)

        pair = compare(report("EV-002", "r01"), report("EV-004", "r02"))
        self.assertEqual((pair["before"], pair["after"]), (90, 90))
        self.assertEqual(pair["dispatch"], [True, True])
        self.assertEqual(pair["registers"][0], pair["registers"][1])
        self.assertEqual(pair["changes"], [
            dict(name="Incident evidence", before=0, after=10),
            dict(name="Recovery source", before=10, after=0),
        ])

    def test_kms_excluding_a_manifest_can_also_exclude_an_incremental_backup(self):
        def report(batch, kind, match):
            draft = dict(kms.case_file(0)["starter"], event="KR-103", grant="legacy",
                         legacy=False, kind=kind, match=match)
            return dict(scenario="kms-001", mode="local", seed=0, schema=kms.SCHEMA,
                        batch=batch, draft=draft, report=kms.evaluate(0, draft, batch))

        pair = compare(report(1, False, "subset"), report(2, True, "equals"))
        self.assertEqual((pair["before"], pair["after"]), (85, 85))
        self.assertEqual(pair["changes"], [
            dict(name="Incremental restore", before=15, after=0),
            dict(name="Other record type", before=0, after=15),
        ])
        self.assertEqual([(r["label"], r["before"], r["after"], r["expected"]) for r in pair["keyUsage"]], [
            ("Incremental restore", "Opened", "Denied", "Opened"),
            ("Other record type", "Opened", "Denied", "Denied"),
        ])

    def test_trail_correcting_the_diagnosis_can_still_lose_a_record(self):
        def report(batch, cause, management):
            draft = dict(event="EV-103", cause=cause, prefix=trail.case_file(0)["target"],
                         management=management, read=True, write=True)
            return dict(scenario="trail-001", mode="local", seed=0, schema="bluedamlab.trail.v2",
                        batch=batch, draft=draft, report=trail.evaluate(0, draft, batch))

        pair = compare(report(1, "delivery", True), report(2, "read", False))
        self.assertEqual((pair["before"], pair["after"]), (90, 90))
        self.assertEqual(pair["changes"], [
            dict(name="Root cause", before=0, after=10),
            dict(name="Management continuity", before=10, after=0),
        ])
        self.assertEqual(pair["coverage"], [
            dict(actor="Audit lead", operation="UpdateTrail", before="recorded", after="missing"),
        ])

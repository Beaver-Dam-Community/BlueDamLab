"""Verified, read-only comparisons in a single local attempt."""

import json
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from functools import lru_cache
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

from incident.history import review_history
from incident.recovery import Recovery
from incident.review import compare_grade, pair_review, recalculate
from incident.server import make_server
from incident.store import Conflict, Workspace, valid_check_time
from incident.trail import Trail


class LocalChecks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="BlueDamLab # ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.iam = Workspace(self.root)
        self.s3 = Recovery(self.root, demo=True)
        self.trail = Trail(self.root, demo=True)
        self.stores = {"iam-001": self.iam, "s3-003": self.s3, "trail-001": self.trail}

    def review(self, scenario, **options):
        return review_history(self.stores, dict(scenario=scenario, attempt=1, **options))

    def recovery(self, action, value=""):
        state = self.s3.view()
        return self.s3.action(dict(attempt=state["attempt"], revision=state["revision"],
                                   action=action, value=value))

    def audit(self, **changes):
        state = self.trail.state()
        return self.trail.action(dict(action="grade", attempt=1, revision=state["revision"],
                                     draft=dict(state["draft"], **changes)))

    def test_s3_recovers_a_missed_before_download_after_later_edits(self):
        for action, value in (("cite", "EV-004"), ("choose", "r01"), ("copy", "local-r01")):
            self.recovery(action, value)
        self.recovery("grade")
        self.recovery("remove", "local-r03")
        self.recovery("grade")
        self.recovery("choose", "r02")
        self.stores["s3-003"] = Recovery(self.root)
        before = self.s3.db.read_bytes()
        checks = self.review("s3-003")["checks"]
        self.assertEqual([(c["revision"], c["score"]) for c in checks], [(6, 80), (4, 100)])
        result = self.review("s3-003", baseline=4, current=6)
        self.assertEqual(result["onlyInBaseline"], ["local-r03"])
        self.assertEqual(result["dispatch"], [True, True])
        self.assertFalse(result["passed"])
        self.assertEqual(before, self.s3.db.read_bytes())
        self.assertIsNone(self.s3.view()["report"])

    def test_rotated_audit_batches_replay_even_after_restart_of_the_service(self):
        target = self.trail.view(self.trail.state())["target"]
        self.audit(read=True, event="EV-103", cause="read", prefix=target[:-1])
        self.audit(read=True, prefix=target)
        self.stores["trail-001"] = Trail(self.root)
        result = self.review("trail-001", baseline=1, current=2)
        self.assertEqual((result["before"], result["after"]), (70, 100))
        self.assertEqual(result["batches"], [1, 2])
        self.assertEqual(result["coverage"][0]["actor"], "Archivist")
        with closing(sqlite3.connect(self.trail.db)) as db:
            for raw, in db.execute("SELECT data FROM local_reports"):
                self.assertNotIn("history", json.loads(raw))

    def test_list_revision_includes_ungraded_edits_and_equal_scores(self):
        for scenario in ("iam-001", "s3-003", "trail-001"):
            self.assertEqual(self.review(scenario)["readRevision"], 0)
        first = self.iam.update("validate", self.iam.state())
        same = self.iam.update("validate", first)
        self.assertEqual(self.review("iam-001")["readRevision"], 2)
        self.iam.update("save", same)
        summary = self.review("iam-001")
        self.assertEqual(summary["readRevision"], 3)
        self.assertEqual([c["revision"] for c in summary["checks"]], [2, 1])
        self.assertEqual([c["score"] for c in summary["checks"]], [first["report"]["score"]] * 2)

    def test_iam_uses_existing_local_validations_without_copying_them(self):
        first = self.iam.update("validate", self.iam.state())
        first["draft"]["guardrail"] = "matrix"
        self.iam.update("validate", first)
        result = self.review("iam-001", baseline=1, current=2)
        self.assertEqual(result["after"] - result["before"], 10)
        self.assertEqual(result["changes"][0]["name"], "Prevention")
        for check in self.review("iam-001")["checks"]:
            self.assertEqual(set(check), {"revision", "score", "checked"})
        with closing(sqlite3.connect(self.iam.db)) as db:
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='local_reports'").fetchone())

    def test_latest_iam_check_requires_the_submitted_draft_even_if_scores_match(self):
        first = self.iam.update("validate", self.iam.state())
        latest = self.iam.update("validate", first)
        other = dict(latest["draft"], sources=["shift-handover"])
        record = dict(scenario="iam-001", mode="local", seed=0, draft=other, report=latest["report"])
        self.assertTrue(compare_grade(record, recalculate(record))["matches"])
        for raw in (json.dumps(other), "{", "null"):
            with self.subTest(raw=raw):
                with closing(sqlite3.connect(self.iam.db)) as db, db:
                    db.execute("UPDATE validation SET draft=? WHERE revision=2", (raw,))
                before = self.iam.db.read_bytes()
                state = self.iam.state()
                self.assertEqual(state["draft"], latest["draft"])
                self.assertTrue(state["needsReview"])
                self.assertIsNone(state["report"])
                summary = self.review("iam-001")
                self.assertEqual(summary["skipped"], 1)
                self.assertEqual([row["revision"] for row in summary["checks"]], [1])
                with self.assertRaisesRegex(ValueError, "could not be replayed"):
                    self.review("iam-001", revision=2)
                with self.assertRaisesRegex(ValueError, "unavailable"):
                    self.review("iam-001", baseline=1, current=2)
                self.assertEqual(before, self.iam.db.read_bytes())

        # Old drafts may lack an empty citations array and use different JSON formatting.
        older = dict(latest["draft"])
        del older["citations"]
        with closing(sqlite3.connect(self.iam.db)) as db, db:
            db.execute("UPDATE validation SET draft=? WHERE revision=2", (json.dumps(older, sort_keys=True),))
        self.assertEqual(self.iam.state(), latest)
        self.assertEqual(self.review("iam-001", baseline=1, current=2)["status"], "verified")

    def test_iam_answer_cache_does_not_trust_a_changed_score_or_a_live_revision(self):
        state = self.iam.state()
        for _ in range(4):
            state = self.iam.update("validate", state)
        self.iam.replay_grade.cache_clear()
        self.assertEqual(len(self.review("iam-001")["checks"]), 4)
        self.assertEqual(self.iam.replay_grade.cache_info().misses, 1)
        with closing(sqlite3.connect(self.iam.db)) as db, db:
            changed = dict(state["report"], score=100 - state["report"]["score"])
            db.execute("UPDATE validation SET report=? WHERE revision=2", (json.dumps(changed),))
            db.execute("""INSERT INTO aws_check(attempt,revision,phase,stack,region)
                VALUES(1,3,'complete','fixture','fixture')""")
        summary = self.review("iam-001")
        self.assertEqual([c["revision"] for c in summary["checks"]], [4, 1])
        self.assertEqual(summary["skipped"], 1)
        self.assertEqual(self.review("iam-001", baseline=2, current=4)["status"], "mismatch")
        with self.assertRaisesRegex(ValueError, "unavailable"):
            self.review("iam-001", baseline=3, current=4)
        self.assertEqual(self.review("iam-001", baseline=1, current=4)["status"], "verified")

    def test_latest_local_check_requires_the_same_evidence_not_just_a_matching_grade(self):
        # Changing the source of a copy that no longer exists leaves the inventory unchanged.
        self.recovery("copy", "local-r01")
        self.recovery("copy", "local-r03")
        self.recovery("remove", "local-copy-1")
        self.recovery("grade")
        self.audit()
        for name, store, read in (("s3-003", self.s3, self.s3.view), ("trail-001", self.trail, self.trail.state)):
            with self.subTest(name=name):
                original = read()
                with closing(sqlite3.connect(store.db)) as db, db:
                    record = json.loads(db.execute("SELECT data FROM local_reports").fetchone()[0])
                    if name == "s3-003":
                        record["replay"]["copies"][0] = 1
                    else:
                        # Two different incorrect causes receive the same feedback.
                        record["draft"]["cause"] = "write"
                    self.assertTrue(compare_grade(record, recalculate(record))["matches"])
                    db.execute("UPDATE local_reports SET data=?", (json.dumps(record),))
                before = store.db.read_bytes()
                view = read()
                self.assertTrue(view["needsReview"])
                self.assertIsNone(view["report"])
                self.assertEqual(view["history"], [])
                field = "replay" if name == "s3-003" else "draft"
                self.assertEqual(view[field], original[field])
                if name == "trail-001":
                    unchanged = store.action(dict(attempt=1, revision=1, action="save", draft=view["draft"]))
                    self.assertIsNone(unchanged["report"])
                self.assertEqual(self.review(name)["skipped"], 1)
                with self.assertRaisesRegex(ValueError, "could not be replayed"):
                    self.review(name, revision=original["revision"])
                self.assertEqual(before, store.db.read_bytes())
                fresh = self.recovery("grade") if name == "s3-003" else self.audit()
                self.assertEqual(fresh["revision"], view["revision"] + 1)
                self.assertEqual(fresh["report"], read()["report"])
                self.assertIsNotNone(fresh["report"])

    def test_local_check_times_support_sqlite_and_iso_utc_clocks(self):
        for stamp in ("2024-02-29 23:59:59", "2026-08-04T01:02:03Z", "2025-12-31T23:59:59.815003+00:00",
                      "2027-01-01 00:00:00", "2027-01-01T00:00:00.000000Z"):
            self.assertTrue(valid_check_time(stamp), stamp)
        for stamp in ("2026-02-29T01:02:03Z", "2026-01-01T24:00:00", "2026-01-01T10:00:00+09:00",
                      "2026-12-31 24:00:00", "9999-12-31T24:00:00.000000+00:00", "2026-12-31T24:00:00Z",
                      "2026-01-01T23:59:60Z", "2026-01-01T23:60:00Z",
                      "2026-01-01", "2026-05-01T15:07:04Z\n", "unknown", b"unreadable", None, 1):
            self.assertFalse(valid_check_time(stamp), stamp)

    def test_invalid_check_times_stay_out_of_the_page_and_saved_copies(self):
        for _ in range(2):
            self.iam.update("validate", self.iam.state())
            self.recovery("grade")
            self.audit()
        with closing(sqlite3.connect(self.iam.db)) as db, db:
            # SQLite can hold a BLOB in a TEXT column. It must never reach a JSON response.
            db.execute("UPDATE validation SET created=? WHERE revision=2", (b"unreadable",))
        stamp = "2026-02-31T24:99:00+00:00"
        for store, table in ((self.s3, "runs"), (self.trail, "shifts")):
            with closing(sqlite3.connect(store.db)) as db, db:
                state = store._read(db)
                entry = json.loads(db.execute("SELECT data FROM local_reports WHERE revision=2").fetchone()[0])
                state["history"][-1]["checked"] = stamp
                for record in (state, entry):
                    record["report"]["checked"] = stamp
                    if table == "runs":
                        record["report"]["inventory"]["observed"] = stamp
                db.execute(f"UPDATE {table} SET data=?", (json.dumps(state),))
                db.execute("UPDATE local_reports SET data=? WHERE revision=2", (json.dumps(entry),))
        for scenario, read in (("iam-001", self.iam.state), ("s3-003", self.s3.view), ("trail-001", self.trail.state)):
            with self.subTest(scenario=scenario):
                path = self.stores[scenario].db
                before = path.read_bytes()
                view = read()
                self.assertTrue(view["needsReview"])
                self.assertIsNone(view["report"])
                self.assertNotIn(stamp, json.dumps(view))
                summary = self.review(scenario)
                self.assertEqual(summary["skipped"], 1)
                self.assertEqual([row["revision"] for row in summary["checks"]], [1])
                self.assertEqual(self.review(scenario, revision=1)["status"], "verified")
                with self.assertRaisesRegex(ValueError, "could not be replayed"):
                    self.review(scenario, revision=2)
                self.assertEqual(path.read_bytes(), before)

        self.iam.update("validate", self.iam.state())
        self.recovery("grade")
        self.audit()
        for scenario in self.stores:
            self.assertEqual([row["revision"] for row in self.review(scenario)["checks"]], [3, 1])

    def test_earlier_equal_weight_checks_must_match_the_archived_answers(self):
        for _ in range(3):
            self.recovery("grade")
            self.audit()
        for store, table, read, grade, pair in (
            (self.s3, "runs", self.s3.view, lambda: self.recovery("grade"), ("Incident evidence", "Neighboring object")),
            (self.trail, "shifts", self.trail.state, self.audit, (0, 2)),
        ):
            with self.subTest(table=table):
                before = read()
                with closing(sqlite3.connect(store.db)) as db, db:
                    saved = store._read(db)
                    points = saved["history"][1]["points"]
                    a, b = pair
                    self.assertNotEqual(points[a], points[b])
                    points[a], points[b] = points[b], points[a]
                    db.execute(f"UPDATE {table} SET data=?", (json.dumps(saved),))
                snapshot = store.db.read_bytes()
                restored = read()
                self.assertEqual(before["report"], restored["report"])
                self.assertEqual([row.get("number") for row in restored["history"]], [1, 3])
                self.assertTrue(restored["partialHistory"])
                self.assertEqual(snapshot, store.db.read_bytes())
                next_view = grade()
                self.assertEqual([row["number"] for row in next_view["history"]], [1, 3, 4])
                self.assertEqual(next_view["history"], read()["history"])
                with closing(sqlite3.connect(store.db)) as db:
                    self.assertEqual(store._read(db)["history"][1]["points"], points)

    def read_at_second(self, read, second):
        # S3 observes its preview again on each read. Advance that clock and
        # compare every other field, including the saved grade's inventory time.
        now = f"2030-03-14T01:00:{second:02d}+00:00"
        with patch("incident.recovery.timestamp", return_value=now):
            view = read()
        if read == self.s3.view:
            self.assertEqual(view["observation"].pop("observed"), now)
        return view

    def test_long_histories_reuse_recent_checks_and_replay_changed_records(self):
        for scenario, store, read, grade in (
            ("trail-001", self.trail, self.trail.state, self.audit),
            ("s3-003", self.s3, self.s3.view, lambda: self.recovery("grade")),
        ):
            with self.subTest(scenario=scenario):
                # Four prior checks plus the current one, with only two slots.
                prior = store.prior
                prior._cached = lru_cache(maxsize=2)(prior._breakdown)
                for _ in range(5):
                    grade()
                prior._cached.cache_clear()
                expected = self.read_at_second(read, 1)
                self.assertEqual(len(expected["history"]), 5)
                before = store.db.read_bytes()
                self.assertEqual(self.read_at_second(read, 2), expected)
                self.assertEqual(prior._cached.cache_info().hits, 2)
                self.assertEqual(len(self.review(scenario)["checks"]), 5)
                self.assertEqual(prior._cached.cache_info().hits, 4)
                self.assertEqual(store.db.read_bytes(), before)
                # Change one uncached and one cached record. Neither the
                # debrief nor the comparison picker should show them.
                with closing(sqlite3.connect(store.db)) as db, db:
                    for revision in (1, 4):
                        raw, = db.execute("SELECT data FROM local_reports WHERE revision=?", (revision,)).fetchone()
                        saved = json.loads(raw)
                        saved["report"]["score"] += 1
                        db.execute("UPDATE local_reports SET data=? WHERE revision=?", (json.dumps(saved), revision))
                self.assertEqual([c["revision"] for c in self.review(scenario)["checks"]], [5, 3, 2])
                self.assertEqual([c["revision"] for c in read()["history"]], [2, 3, 5])
                self.assertEqual(prior._cached.cache_info().currsize, 2)

    def test_prior_replays_read_changed_archives_and_keep_legacy_history_positions(self):
        self.recovery("grade")
        self.recovery("choose", "r01")
        self.recovery("grade")
        self.recovery("grade")
        self.audit()
        self.audit()
        self.audit()
        for store, table, read, revision in (
            (self.s3, "runs", self.s3.view, 3),
            (self.trail, "shifts", self.trail.state, 2),
        ):
            with self.subTest(table=table):
                # Existing pre-link summaries remain comparable, including
                # cases with ungraded edits between the checks.
                with closing(sqlite3.connect(store.db)) as db, db:
                    state = store._read(db)
                    for row in state["history"][:2]:
                        row.pop("revision")
                    db.execute(f"UPDATE {table} SET data=?", (json.dumps(state),))
                expected = self.read_at_second(read, 1)
                self.assertEqual(len(expected["history"]), 3)
                with patch("incident.history.recalculate", wraps=recalculate) as recheck:
                    self.assertEqual(self.read_at_second(read, 2), expected)
                    recheck.assert_not_called()
                with closing(sqlite3.connect(store.db)) as db, db:
                    raw = db.execute("SELECT data FROM local_reports WHERE revision=?", (revision,)).fetchone()[0]
                    record = json.loads(raw)
                    record["report"]["passed"] = not record["report"]["passed"]
                    db.execute("UPDATE local_reports SET data=? WHERE revision=?", (json.dumps(record), revision))
                changed = self.read_at_second(read, 3)
                self.assertEqual(changed["report"], expected["report"])
                self.assertEqual([row["number"] for row in changed["history"]], [1, 3])
                with closing(sqlite3.connect(store.db)) as db, db:
                    db.execute("UPDATE local_reports SET data=? WHERE revision=?", (raw, revision))
                self.assertEqual(self.read_at_second(read, 4), expected)

    def test_invalid_revision_links_never_pass_as_check_numbers(self):
        self.recovery("grade")
        self.recovery("grade")
        self.audit()
        self.audit()
        for store, table, read in ((self.s3, "runs", self.s3.view), (self.trail, "shifts", self.trail.state)):
            for first, second in ((True, 2), (None, 2), (2, 2), (1, 2.0)):
                with self.subTest(table=table, first=first, second=second):
                    with closing(sqlite3.connect(store.db)) as db, db:
                        state = store._read(db)
                        state["history"][0]["revision"] = first
                        state["history"][1]["revision"] = second
                        db.execute(f"UPDATE {table} SET data=?", (json.dumps(state),))
                    result = read()
                    if type(second) is int:
                        self.assertEqual([row["number"] for row in result["history"]], [2])
                        self.assertIsNotNone(result["report"])
                    else:
                        self.assertTrue(result["needsReview"])
                        self.assertIsNone(result["report"])

    def test_missing_report_keeps_a_recheck_notice_when_no_history_is_visible(self):
        self.recovery("grade")
        self.audit()
        for store, table, read in ((self.s3, "runs", self.s3.view), (self.trail, "shifts", self.trail.state)):
            with self.subTest(table=table):
                with closing(sqlite3.connect(store.db)) as db, db:
                    state = store._read(db)
                    del state["report"]
                    db.execute(f"UPDATE {table} SET data=?", (json.dumps(state),))
                snapshot = store.db.read_bytes()
                result = read()
                self.assertTrue(result["needsReview"])
                self.assertIsNone(result["report"])
                self.assertEqual(result["history"], [])
                self.assertEqual(store.db.read_bytes(), snapshot)

    def test_archived_inventory_and_check_share_one_observation(self):
        self.recovery("grade")
        with closing(sqlite3.connect(self.s3.db)) as db, db:
            entry = json.loads(db.execute("SELECT data FROM local_reports").fetchone()[0])
            entry["report"]["inventory"]["observed"] = "2001-01-01T12:00:00Z"
            db.execute("UPDATE local_reports SET data=?", (json.dumps(entry),))
        self.assertIsNotNone(self.s3.view()["report"])
        self.assertEqual(self.review("s3-003")["skipped"], 1)
        with self.assertRaisesRegex(ValueError, "could not be replayed"):
            self.review("s3-003", revision=1)

    def test_legacy_totals_have_no_invented_answers(self):
        self.recovery("grade")
        with closing(sqlite3.connect(self.s3.db)) as db, db:
            db.execute("DROP TABLE local_reports")
        self.assertEqual(self.review("s3-003")["checks"], [])
        self.recovery("grade")
        self.assertEqual([c["revision"] for c in self.review("s3-003")["checks"]], [2])
        self.assertEqual(len(self.s3.view()["history"]), 2)

    def test_replay_copies_work_after_the_incident_restarts_without_overwriting_answers(self):
        first = self.iam.update("validate", self.iam.state())
        first["draft"]["guardrail"] = "matrix"
        self.iam.update("validate", first)
        self.audit()
        self.audit(read=True)
        self.recovery("grade")
        self.recovery("copy", "local-r01")
        self.recovery("grade")
        for scenario, store in self.stores.items():
            with self.subTest(scenario=scenario):
                before = store.db.read_bytes()
                checks = self.review(scenario)["checks"]
                self.assertEqual(len(checks), 2)
                copies = []
                for check in reversed(checks):
                    reply = self.review(scenario, revision=check["revision"])
                    self.assertEqual(reply["status"], "verified")
                    copy = json.loads(json.dumps(reply["copy"]))
                    self.assertEqual(copy["replayCopy"], dict(source="workspace-history", checked=check["checked"]))
                    self.assertEqual(copy["report"]["score"], check["score"])
                    self.assertEqual(copy["revision"], check["revision"])
                    self.assertFalse({"history", "previous", "live", "console", "env"} & set(copy))
                    copies.append(copy)
                self.assertEqual(before, store.db.read_bytes())
                expected = self.review(scenario, baseline=copies[0]["revision"], current=copies[1]["revision"])
                if scenario == "iam-001":
                    store.update("restart", store.state())
                elif scenario == "trail-001":
                    store.action(dict(action="restart", attempt=1, revision=2, draft=None))
                else:
                    self.recovery("restart", "confirm")
                for copy in copies:
                    self.assertTrue(compare_grade(copy, recalculate(copy))["matches"])
                self.assertEqual(pair_review(*copies), expected)
                with self.assertRaises(Conflict):
                    self.review(scenario, revision=1)

                after = store.db.read_bytes()

                def archive(**options):
                    request = dict(scenario=scenario, attempt=1, activeAttempt=2, **options)
                    return review_history(self.stores, request, allow_earlier=True)

                current = review_history(self.stores, dict(scenario=scenario, attempt=2), allow_earlier=True)
                self.assertEqual(current["earlierAttempts"], [1])
                self.assertEqual(current["checks"], [])
                self.assertEqual(archive()["checks"], checks)
                self.assertEqual(archive(baseline=copies[0]["revision"], current=copies[1]["revision"]), expected)
                for saved in copies:
                    self.assertEqual(archive(revision=saved["revision"])["copy"], saved)
                self.assertEqual(store.db.read_bytes(), after)

    def test_earlier_attempts_require_an_explicit_choice_and_still_current_attempt(self):
        self.recovery("grade")
        self.recovery("restart", "confirm")
        self.recovery("restart", "confirm")
        self.recovery("grade")
        self.recovery("restart", "confirm")
        scenario = "s3-003"

        def read(attempt, **kwargs):
            return review_history(self.stores, dict(scenario=scenario, attempt=attempt, **kwargs), allow_earlier=True)

        # Skip the ungraded second attempt. Revision 1 exists in two different shifts.
        self.assertEqual(read(4)["earlierAttempts"], [3, 1])
        for attempt in (1, 3):
            copy = read(attempt, activeAttempt=4, revision=1)["copy"]
            self.assertEqual(copy["attempt"], attempt)
            with self.assertRaises(Conflict):
                read(attempt, revision=1)
        for active in (False, None, 1, 4.0, 2**53):
            with self.assertRaises(ValueError):
                read(1, activeAttempt=active)
        for attempt in (2, 4, 5, 0, True, -1):
            with self.assertRaises(ValueError):
                read(attempt, activeAttempt=4)
        self.recovery("restart", "confirm")
        with self.assertRaises(Conflict):
            read(1, activeAttempt=4, revision=1)

    def test_archive_rejects_changed_answers_and_excludes_aws_only_attempts(self):
        first = self.iam.update("validate", self.iam.state())
        with closing(sqlite3.connect(self.iam.db)) as db, db:
            db.execute("""INSERT INTO aws_check(attempt,revision,phase,stack,region)
                VALUES(1,1,'complete','fixture','fixture')""")
        second = self.iam.update("restart", first)
        self.iam.update("restart", self.iam.update("validate", second))

        def read(attempt=3, **kwargs):
            request = dict(scenario="iam-001", attempt=attempt, **kwargs)
            return review_history(self.stores, request, allow_earlier=True)

        self.assertEqual(read()["earlierAttempts"], [2])
        with self.assertRaises(ValueError):
            read(1, activeAttempt=3, revision=1)
        with closing(sqlite3.connect(self.iam.db)) as db, db:
            db.execute("UPDATE validation SET draft='{}' WHERE attempt=2")
        self.assertEqual(read(2, activeAttempt=3)["skipped"], 1)
        with self.assertRaises(ValueError):
            read(2, activeAttempt=3, revision=1)

    def test_temporary_servers_cannot_browse_earlier_attempts(self):
        self.audit()
        self.trail.action(dict(action="restart", attempt=1, revision=1, draft=None))
        for demo in (True, False):
            with self.subTest(demo=demo), make_server(self.root, demo=demo) as server:
                thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
                thread.start()
                try:
                    host = f"127.0.0.1:{server.server_port}"
                    with closing(HTTPConnection(host, timeout=5)) as conn:
                        conn.request("GET", "/api/dashboard")
                        page = conn.getresponse()
                        token = page.getheader("X-Lab-Workspace")
                        page.read()

                        def query(status, **selection):
                            body = json.dumps(dict(scenario="trail-001", **selection))
                            conn.request("POST", "/api/history", body,
                                         {"Origin": "http://" + host, "Content-Type": "application/json",
                                          "X-Lab-Workspace": token})
                            response = conn.getresponse()
                            result = json.loads(response.read())
                            self.assertEqual(response.status, status, result)
                            return result

                        self.assertEqual(query(200, attempt=2).get("earlierAttempts"), None if demo else [1])
                        query(409, attempt=1, revision=1)
                        data = query(400 if demo else 200, attempt=1, activeAttempt=2, revision=1)
                        self.assertEqual("copy" in data, not demo)
                finally:
                    server.shutdown()
                    thread.join()

    def test_single_export_rechecks_corruption_and_excludes_live_validations(self):
        self.audit()
        self.assertEqual(self.review("trail-001", revision=1)["copy"]["batch"], 1)
        with closing(sqlite3.connect(self.trail.db)) as db, db:
            record = json.loads(db.execute("SELECT data FROM local_reports").fetchone()[0])
            record["report"]["passed"] = not record["report"]["passed"]
            db.execute("UPDATE local_reports SET data=?", (json.dumps(record),))
        with self.assertRaisesRegex(ValueError, "could not be replayed"):
            self.review("trail-001", revision=1)
        with self.assertRaisesRegex(ValueError, "could not be replayed"):
            self.review("trail-001", explain=1)
        self.iam.update("validate", self.iam.state())
        with closing(sqlite3.connect(self.iam.db)) as db, db:
            db.execute("""INSERT INTO aws_check(attempt,revision,phase,stack,region)
                VALUES(1,1,'complete','fixture','fixture')""")
        with self.assertRaisesRegex(ValueError, "could not be replayed"):
            self.review("iam-001", revision=1)
        with self.assertRaisesRegex(ValueError, "could not be replayed"):
            self.review("iam-001", explain=1)

    def test_compare_only_the_checks_shown_in_the_history_picker(self):
        for _ in range(2):
            self.iam.update("validate", self.iam.state())
            self.recovery("grade")
            self.audit()
        for scenario, store in self.stores.items():
            with self.subTest(scenario=scenario):
                before = store.db.read_bytes()
                pair = dict(baseline=1, current=2)
                first, last = reversed(self.review(scenario)["checks"])
                expected = self.review(scenario, **pair)
                self.assertEqual(self.review(scenario, listed=[first, last], **pair), expected)
                for stale in (None, [first], [last, first], [dict(first, score=False), last],
                              [dict(first, score=first["score"] + 1), last],
                              [first, dict(last, checked="2001-01-01 00:00:00")]):
                    with self.assertRaisesRegex(ValueError, "Refresh the list before comparing"):
                        self.review(scenario, listed=stale, **pair)
                with self.assertRaises(ValueError):
                    self.review(scenario, revision=1, listed=[first])
                self.assertEqual(store.db.read_bytes(), before)

    def test_explain_one_check_without_returning_the_submitted_answers(self):
        self.audit()
        self.recovery("grade")
        self.iam.update("validate", self.iam.state())
        for scenario, store in self.stores.items():
            with self.subTest(scenario=scenario):
                before = store.db.read_bytes()
                listed = self.review(scenario)["checks"][0]
                review = self.review(scenario, explain=1)
                self.assertEqual(review["status"], "reviewed")
                self.assertEqual(review["saved"], dict(attempt=1, revision=1, checked=listed["checked"]))
                self.assertEqual(review["scenario"], scenario)
                self.assertEqual(review["score"], listed["score"])
                self.assertTrue(review["comparison"]["matches"])
                self.assertEqual(sum(c["points"] for c in review["checks"]), listed["score"])
                self.assertTrue(review["observations"])
                for field in ("draft", "replay", "history", "seed", "copy", "report"):
                    self.assertNotIn(field, review)
                self.assertEqual(store.db.read_bytes(), before)

        self.recovery("restart", "confirm")
        with self.assertRaises(Conflict):
            self.review("s3-003", explain=1)
        earlier = dict(attempt=1, activeAttempt=2, scenario="s3-003", explain=1)
        with self.assertRaisesRegex(ValueError, "Earlier attempts"):
            review_history(self.stores, earlier)
        review = review_history(self.stores, earlier, allow_earlier=True)
        self.assertEqual(review["saved"]["attempt"], 1)

    def test_new_attempt_rejects_a_stale_selection(self):
        self.recovery("grade")
        self.recovery("grade")
        self.recovery("restart", "confirm")
        for request in ({}, {"baseline": 1, "current": 2}):
            with self.assertRaises(Conflict):
                self.review("s3-003", **request)
        self.assertEqual(review_history(self.stores, dict(scenario="s3-003", attempt=2))["checks"], [])

    def test_invalid_and_reversed_selections_are_refused(self):
        for data in (None, [], {}, dict(attempt=True, scenario="s3-003"), dict(attempt=1, scenario=[]),
                     dict(attempt=1, scenario="other"), dict(attempt=1, scenario="s3-003", path="unused")):
            with self.assertRaises(ValueError):
                review_history(self.stores, data)
        for revision in (0, -1, True, None, "1", 1.0, 2**63, 10):
            with self.assertRaises(ValueError):
                self.review("trail-001", revision=revision)
            with self.assertRaises(ValueError):
                self.review("trail-001", explain=revision)
        with self.assertRaises(ValueError):
            self.review("s3-003", revision=1, explain=1)
        with self.assertRaises(ValueError):
            self.review("s3-003", revision=1, baseline=1, current=2)
        for pair in ((0, 1), (1, 1), (2, 1), (True, 2), (1, 2.0), (1, 3), (1, 2**63)):
            with self.assertRaises(ValueError):
                self.review("trail-001", baseline=pair[0], current=pair[1])

    def test_corrupt_saved_check_does_not_remove_valid_neighbors(self):
        self.audit()
        self.audit()
        with closing(sqlite3.connect(self.trail.db)) as db, db:
            record = json.loads(db.execute("SELECT data FROM local_reports WHERE revision=1").fetchone()[0])
            record["report"]["score"] = 100
            for text in ("{", "null", json.dumps(dict(record, attempt=2)), json.dumps(record)):
                db.execute("UPDATE local_reports SET data=? WHERE revision=1", (text,))
                db.commit()
                summary = self.review("trail-001")
                self.assertEqual(summary["skipped"], 1)
                self.assertEqual([c["revision"] for c in summary["checks"]], [2])
            mismatch = self.review("trail-001", baseline=1, current=2)
            self.assertEqual(mismatch["status"], "mismatch")
            self.assertNotIn("before", mismatch)

    def test_rewound_state_cannot_overwrite_an_archived_revision(self):
        for store, table, grade in ((self.trail, "shifts", self.audit),
                                    (self.s3, "runs", lambda: self.recovery("grade"))):
            with closing(sqlite3.connect(store.db)) as db:
                original = db.execute(f"SELECT data FROM {table}").fetchone()[0]
                grade()
                saved = db.execute("SELECT data FROM local_reports").fetchone()[0]
                with db:
                    db.execute(f"UPDATE {table} SET data=?", (original,))
                with self.assertRaisesRegex(Conflict, "already uses this revision"):
                    grade()
                self.assertEqual(db.execute("SELECT data FROM local_reports").fetchone()[0], saved)
                self.assertEqual(db.execute(f"SELECT data FROM {table}").fetchone()[0], original)

    def test_report_and_grade_are_atomic(self):
        for module, fn in (("incident.recovery", lambda: self.recovery("grade")), ("incident.batches", self.audit)):
            with patch(module + ".record_grade", side_effect=ValueError("Interrupted")):
                with self.assertRaises(ValueError):
                    fn()
        for state in self.s3.view(), self.trail.state():
            self.assertEqual(state["revision"], 0)
            self.assertIsNone(state["report"])
            self.assertEqual(state["history"], [])

    def test_history_requires_the_active_browser_workspace(self):
        self.audit()
        with make_server(self.root) as server:
            worker = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
            worker.start()
            try:
                host = f"127.0.0.1:{server.server_port}"
                with closing(HTTPConnection(host, timeout=5)) as conn:
                    conn.request("GET", "/api/dashboard")
                    current = conn.getresponse()
                    scope = current.getheader("X-Lab-Workspace")
                    current.read()
                    for token, status in ((None, 403), ("different", 409), (scope, 200)):
                        headers = {"Origin": "http://" + host, "Content-Type": "application/json"}
                        if token:
                            headers["X-Lab-Workspace"] = token
                        conn.request("POST", "/api/history", json.dumps(dict(scenario="trail-001", attempt=1)), headers)
                        response = conn.getresponse()
                        self.assertEqual(response.status, status)
                        self.assertEqual("checks" in json.loads(response.read()), status == 200)
            finally:
                server.shutdown()
                worker.join()

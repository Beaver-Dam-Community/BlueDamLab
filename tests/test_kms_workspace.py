"""KMS-001 keeps local attempts, verified report archives and reopened copies separate."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from incident.demo_reports import demo_reports
from incident.demo_review import review_bundle
from incident.history import recover_checks, review_history
from incident.kms import Kms, SCHEMA, case_file, evaluate, incident
from incident.reopen import open_snapshot
from incident.review import compare_grade, pair_summary, recalculate, review_download
from incident.store import Conflict, UnreadableAttempt
from incident.trail import Trail


def solution(**overrides):
    return dict(dict(event="KR-103", grant="legacy", recovery=True, desk=True, kind=True,
                     match="subset", writer=True, bridge=False, legacy=False), **overrides)


class BackupWorkspace(TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="backup practice # ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = Kms(self.root, demo=True)
        self.stores = {"kms-001": self.store}

    def run_action(self, draft, *, action="grade", same=False):
        state = self.store.state()
        return self.store.action(dict(action=action, draft=draft, attempt=state["attempt"],
                                      revision=state["revision"]), same_shift=same)

    def history(self, **values):
        return review_history(self.stores, dict(scenario="kms-001", attempt=1, **values), allow_earlier=True)

    def test_blank_save_reload_and_recheck_use_separate_local_databases(self):
        trail = Trail(self.root, demo=True)
        untouched = trail.db.read_bytes()
        initial = self.store.view(self.store.state())
        self.assertEqual(initial["baseline"], initial["preview"])
        self.assertEqual(initial["seed"], 0)
        self.assertEqual(initial["attempt"], 1)
        self.assertEqual(len(initial["baseline"]), 7)
        self.assertNotIn("probes", initial)
        self.assertEqual(initial["lastMisses"], [])
        plan = solution(match="equals")
        saved = self.run_action(plan, action="save")
        self.assertEqual(saved["revision"], 1)
        self.assertEqual(saved["baseline"], initial["baseline"])
        self.assertNotEqual(saved["preview"], initial["preview"])
        self.assertEqual(self.run_action(plan, action="save"), saved)
        grade = self.run_action(plan)
        self.assertEqual((grade["revision"], grade["batch"], grade["report"]["score"]), (2, 1, 85))
        self.assertEqual(self.run_action(plan, action="save"), grade)
        edit = self.run_action(solution(), action="save")
        self.assertIsNone(edit["report"])
        self.assertEqual(edit["lastMisses"], ["Incremental restore"])
        self.assertNotIn("lastMisses", grade["report"])
        self.assertNotIn("lastMisses", self.store.state())
        self.assertEqual([r["score"] for r in edit["history"]], [85])
        self.store = Kms(self.root)
        self.assertEqual(self.store.view(self.store.state()), edit)
        done = self.run_action(solution())
        self.assertEqual((done["revision"], done["batch"], done["report"]["score"]), (4, 2, 100))
        self.assertTrue(self.store.state()["report"]["passed"])
        self.assertEqual(untouched, trail.db.read_bytes())

    def test_case_files_have_a_distinct_replay_message(self):
        evidence = dict(scenario="kms-001", mode="local", schema="bluedamlab.kms.evidence.v1")
        with self.assertRaisesRegex(ValueError, "original case file.*Download report"):
            recalculate(evidence)

    def test_explanations_follow_the_actual_batch_and_stay_out_of_replay_files(self):
        self.assertEqual(self.store.view(self.store.state())["explanations"], {})

        def trace(grade, duty):
            rows = grade["report"]["results"]
            self.assertEqual(set(grade["explanations"]), {r["id"] for r in rows})
            for row in rows:
                paths = grade["explanations"][row["id"]]["paths"]
                self.assertEqual([p["grant"] for p in paths if p["matched"]], row["grants"])
            return grade["explanations"][next(r["id"] for r in rows if r["duty"] == duty)]

        exact = self.run_action(solution(match="equals"))
        self.assertIn("Part=2", trace(exact, "part")["paths"][0]["detail"])
        self.assertIn("No grant matched", trace(exact, "part")["result"])
        self.assertIn("omitted the stored Part", trace(exact, "retry")["result"])
        self.assertIn("inactive", trace(exact, "export")["paths"][0]["detail"])
        self.assertNotIn("explanations", self.store.state())
        self.assertNotIn("explanations", exact["report"])
        self.assertEqual(self.run_action(solution(), action="save")["explanations"], {})

        second = self.run_action(solution(bridge=True))
        full = trace(second, "full")["paths"]
        self.assertTrue(all(r["matched"] for r in full))
        self.assertIn("any context", full[1]["detail"])
        cross = trace(second, "neighbor")["paths"]
        self.assertEqual([r["matched"] for r in cross], [False, True])
        self.assertIn("Desk=Dispatch", cross[0]["detail"])
        self.assertIn("Desk=Claims", cross[0]["detail"])
        self.assertIn("Part=3", trace(second, "part")["paths"][0]["detail"])
        self.assertIn("Kind=manifest", trace(second, "manifest")["paths"][0]["detail"])
        self.assertIn("Encrypt only", trace(second, "write")["result"])
        self.assertEqual(self.store.view(self.store.state())["explanations"], second["explanations"])

    def test_reverting_each_change_explains_passes_without_creating_another_check(self):
        expected = (
            {"kind": (85, {"manifest"}), "legacy": (90, {"export"})},
            {"desk": (85, {"neighbor"}), "legacy": (90, {"export"})},
            {"bridge": (70, {"manifest", "neighbor"}), "match": (85, {"part"})},
        )
        for seed in range(9):
            with self.subTest(seed=seed), TemporaryDirectory() as folder:
                store = Kms(Path(folder), demo=True, first_batch=(seed, 41))
                self.assertEqual(store.view(store.state())["effects"], [])
                first = incident(case_file(seed))
                plan = solution(event=first["id"], grant=first["grants"][0])
                partial = store.action(dict(action="grade", attempt=1, revision=0, draft=dict(plan, writer=False)))
                self.assertEqual(partial["effects"], [])
                checked = store.action(dict(action="grade", attempt=1, revision=1, draft=plan))
                self.assertEqual(checked["batch"], 42)
                jobs = {row["id"]: row["duty"] for row in checked["report"]["results"]}
                self.assertEqual(len(checked["effects"]), 2)
                for change in checked["effects"]:
                    name = change["setting"]
                    score, missed = expected[seed % 3][name]
                    self.assertEqual(change["score"], score)
                    self.assertEqual({jobs[r["id"]] for r in change["misses"]}, missed)
                    for row in change["misses"]:
                        if name == "match":
                            self.assertEqual((row["outcome"], row["grants"]), ("Denied", []))
                        else:
                            via = name if name in ("bridge", "legacy") else "recovery"
                            self.assertEqual((row["outcome"], row["grants"]), ("Opened", [via]))
                original = store.db.read_bytes()
                self.assertEqual(store.view(store.state())["effects"], checked["effects"])
                self.assertEqual(original, store.db.read_bytes())
                self.assertNotIn("effects", store.state())
                self.assertNotIn("effects", checked["report"])
                self.assertEqual(len(checked["history"]), 2)
                edit = store.action(dict(action="save", attempt=1, revision=2, draft=dict(plan, event="")))
                self.assertEqual(edit["effects"], [])

    def test_repeated_and_new_shift_preserve_previous_exports(self):
        first = self.run_action(solution())
        repeated = self.run_action(None, action="restart", same=True)
        self.assertEqual(repeated["attempt"], 2)
        self.assertEqual(repeated["baseline"], first["baseline"])
        self.assertEqual(repeated["history"], [])
        self.assertFalse(repeated["draft"]["event"])
        again = self.run_action(solution())
        self.assertEqual(again["report"]["results"], first["report"]["results"])
        fresh = self.run_action(None, action="restart")
        self.assertEqual(fresh["attempt"], 3)
        self.assertNotEqual(fresh["seed"] % 3, first["seed"] % 3)
        self.assertEqual(fresh["revision"], 0)
        record = self.history(activeAttempt=3, revision=1)["copy"]
        self.assertEqual(record["report"], first["report"])
        self.assertEqual(record, recover_checks(self.store, "kms-001", 1, 1))
        saved = recover_checks(self.store, "kms-001")
        self.assertEqual([r["attempt"] for r in saved["checks"]], [2, 1])

    def test_simultaneous_check_and_save_cannot_both_change_one_revision(self):
        start = Barrier(2)

        def submit(task):
            other = Kms(self.root, initialize=False)
            start.wait(timeout=8)
            try:
                return other.action(dict(action=task, attempt=1, revision=0, draft=solution(writer=task == "grade")))
            except Conflict:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            winners = [r for r in pool.map(submit, ("save", "grade")) if r]
        self.assertEqual(len(winners), 1)
        self.assertEqual(winners[0], self.store.view(self.store.state()))
        self.assertEqual(len(self.history()["checks"]), int(winners[0]["report"] is not None))

    def test_interrupted_grade_does_not_advance_revision_or_batch(self):
        before = self.run_action(solution(), action="save")
        with patch("incident.batches.record_grade", side_effect=ValueError("Interrupted")):
            with self.assertRaisesRegex(ValueError, "Interrupted"):
                self.run_action(solution())
        self.assertEqual(self.store.view(self.store.state()), before)
        self.assertEqual(self.history()["checks"], [])
        self.assertEqual(self.run_action(solution())["batch"], 1)

    def test_unconfirmed_restart_unknown_action_and_stale_writes_have_no_effect(self):
        before = self.store.state()
        valid = dict(action="save", attempt=1, revision=0, draft=solution())
        for override in (dict(action="restart"), dict(action="delete"), dict(draft=None), dict(aws=True)):
            with self.assertRaises(ValueError):
                self.store.action(dict(valid, **override))
        for override in (dict(attempt=True), dict(revision=False), dict(revision=1), dict(attempt=2)):
            with self.assertRaises(Conflict):
                self.store.action(dict(valid, **override))
        self.assertEqual(self.store.state(), before)

    def test_equal_scores_explain_an_exchange_of_failures_across_different_batches(self):
        self.run_action(solution(kind=False))
        self.run_action(solution(match="equals"))
        pair = self.history(baseline=1, current=2)
        self.assertEqual((pair["before"], pair["after"]), (85, 85))
        self.assertEqual(pair["batches"], [1, 2])
        self.assertEqual([(c["name"], c["after"] - c["before"]) for c in pair["changes"]],
                         [("Incremental restore", -15), ("Other record type", 15)])
        self.assertEqual([r["label"] for r in pair["keyUsage"]], ["Incremental restore", "Other record type"])
        self.assertEqual([r["name"] for r in pair["edits"]], ["Recovery match", "Require Kind=backup"])
        summary = "\n".join(pair_summary(pair))
        self.assertIn("Opened (Recovery) -> Denied (No grant)", summary)
        self.assertIn("Expected Opened", summary)
        self.assertIn("Expected Denied", summary)
        self.assertNotIn("draft", pair)
        # A different Part number alone must not look like a change in access.
        self.run_action(solution(match="equals"))
        unchanged = self.history(baseline=2, current=3)
        self.assertEqual(unchanged["keyUsage"], [])
        self.assertEqual(unchanged["edits"], [])

    def test_parallel_authorizations_are_visible_even_with_the_same_outcome(self):
        self.run_action(solution(bridge=True))
        self.run_action(solution())
        pair = self.history(baseline=1, current=2)
        full = next(c for c in pair["keyUsage"] if c["label"] == "Full restore")
        self.assertEqual(full["previousGrants"], ["Recovery", "Continuity"])
        self.assertEqual(full["currentGrants"], ["Recovery"])
        self.assertEqual((full["before"], full["after"]), ("Opened", "Opened"))
        self.assertIn("Unscored retry", "\n".join(pair_summary(pair)))
        explain = self.history(explain=2)
        self.assertEqual(explain["score"], 100)
        self.assertIn("KR-103", " ".join(explain["observations"]))
        self.assertNotIn("draft", explain)

    def test_citation_note_uses_original_grants_and_recomputed_evidence_only(self):
        self.assertEqual(self.store.view(self.store.state())["citationNote"], "")
        draft = solution(event="KR-102", grant="recovery", recovery=False)
        self.assertEqual(self.run_action(draft, action="save")["citationNote"], "")
        grade = self.run_action(draft)
        note = grade["citationNote"]
        self.assertIn("Recovery matched KR-102", note)
        self.assertIn("Review the timeline first", note)
        record = self.history(revision=grade["revision"])["copy"]
        self.assertNotIn("citationNote", record)
        self.assertNotIn("citationNote", record["report"])
        record["report"]["evidence"]["selected"]["grants"] = []
        recomputed = review_download(record)
        self.assertFalse(recomputed["comparison"]["matches"])
        self.assertIn(note, recomputed["observations"])
        self.assertEqual(self.run_action(solution(), action="save")["citationNote"], "")

    def test_review_explains_only_the_replayed_labels_and_active_grants(self):
        self.run_action(solution(match="equals"))
        record = self.history(revision=1)["copy"]
        summary = "\n".join(self.history(explain=1)["observations"])
        self.assertIn("Active grants · Recovery + Seal", summary)
        self.assertIn("Recovery · Equals · Desk=Dispatch, Kind=backup", summary)
        self.assertIn("Incremental restore (Part=2) · Denied · No matching grant · Expected Opened", summary)
        self.assertIn("Incorrect context (missing Part=2) · Context mismatch", summary)
        self.assertIn("Other desk (Desk=Returns)", summary)
        self.assertIn("Other record type (Kind=manifest)", summary)
        raw = demo_reports(self.stores, {"kms-001": [1, 1]})
        latest = review_bundle(raw, comparisons=True)["incidents"][0]["latest"]
        self.assertEqual(summary, "\n".join(latest["observations"]))
        for row in record["report"]["results"]:
            row["context"]["Part"] = "edited"
        revised = review_download(record)
        self.assertFalse(revised["comparison"]["matches"])
        self.assertEqual(summary, "\n".join(revised["observations"]))

        self.run_action(solution(recovery=False, writer=False, grant="", event=""))
        stopped = "\n".join(self.history(explain=2)["observations"])
        self.assertIn("No receipt · Selected grant · None", stopped)
        self.assertIn("Active grants · None", stopped)
        self.assertNotIn("Recovery ·", stopped)
        self.assertIn("Incorrect context (missing Part=3) · Denied", stopped)
        self.run_action(solution(desk=False, kind=False, match="equals"))
        self.assertIn("Recovery · Any context", self.history(explain=3)["observations"])

    def test_replay_detects_a_different_wrong_grant_at_the_same_score(self):
        self.run_action(solution(grant="bridge"))
        record = self.history(revision=1)["copy"]
        self.assertEqual(record["schema"], SCHEMA)
        self.assertTrue(review_download(record)["comparison"]["matches"])
        record["draft"]["grant"] = "writer"
        result = recalculate(record)
        self.assertEqual(result["score"], record["report"]["score"])
        self.assertEqual(compare_grade(record, result), dict(matches=False, differences=["evidence"]))
        for change in (dict(mode="aws"), dict(live={}), dict(console={}), dict(action="grade")):
            with self.assertRaises(ValueError):
                recalculate(dict(record, **change))
        with self.assertRaisesRegex(ValueError, "grant plan"):
            recalculate(dict(scenario="kms-001", seed=0, draft=solution()))

    def test_json_and_zip_open_only_the_latest_reproducible_inputs_in_an_empty_demo(self):
        for plan in (solution(kind=False), solution(match="equals"), solution()):
            self.run_action(plan)
        raw = demo_reports(self.stores, {"kms-001": [1, 3]})
        result = review_bundle(raw, comparisons=True)
        self.assertTrue(result["passed"])
        self.assertEqual(result["total"], 3)
        group, = result["incidents"]
        self.assertEqual(group["comparison"]["batches"], [1, 3])
        self.assertEqual(group["lastChange"]["batches"], [2, 3])
        with ZipFile(BytesIO(raw)) as z:
            self.assertEqual(len([n for n in z.namelist() if n.startswith("kms-001-")]), 3)
        record = self.history(revision=3)["copy"]
        for suffix, data in (("json", json.dumps(record).encode()), ("zip", raw)):
            path = self.root / ("backup." + suffix)
            path.write_bytes(data)
            empty = self.root / suffix
            empty.mkdir()
            opened = open_snapshot(empty, path)
            self.assertEqual(opened, ("kms-001",) if suffix == "zip" else "kms-001")
            restored = Kms(empty)
            state = restored.state()
            self.assertEqual(state["draft"], solution())
            self.assertEqual(len(state["history"]), 1)
            self.assertEqual((state["revision"], state["batch"], state["batchOffset"]), (1, 3, 2))
            self.assertEqual(state["report"]["results"], record["report"]["results"])
            check = restored.action(dict(action="grade", draft=solution(), attempt=1, revision=1))
            self.assertEqual(check["batch"], 4)
            self.assertEqual(path.read_bytes(), data)
            with self.assertRaisesRegex(ValueError, "empty"):
                open_snapshot(empty, path)

    def test_demo_orders_batches_independently_of_revision_gaps_and_initial_offset(self):
        self.store = Kms(self.root / "restored", demo=True, first_batch=(0, 17))
        stores = {"kms-001": self.store}
        for _ in range(3):
            self.run_action(solution(kind=False), action="save")
            self.run_action(solution())
        positions = {"kms-001": [1, 6]}
        raw = demo_reports(stores, positions)
        group, = review_bundle(raw, comparisons=True)["incidents"]
        self.assertEqual(group["comparison"]["batches"], [17, 19])
        self.assertEqual(group["lastChange"]["batches"], [18, 19])
        self.assertEqual([c["revision"] for c in group["checks"]], [2, 4, 6])
        with ZipFile(BytesIO(raw)) as archive:
            files = {name: archive.read(name) for name in archive.namelist()}
        middle = next(name for name in files if "-r4-" in name)
        record = json.loads(files[middle])
        # Each individual check replays, but these cannot be a single history.
        for batch in (17, 20, 11):
            with self.subTest(batch=batch):
                record["batch"] = batch
                record["report"] = dict(evaluate(0, solution(), batch), checked=record["report"]["checked"])
                self.assertTrue(review_download(record)["comparison"]["matches"])
                files[middle] = json.dumps(record).encode()
                output = BytesIO()
                with ZipFile(output, "w") as archive:
                    for name, data in files.items():
                        archive.writestr(name, data)
                with self.assertRaisesRegex(ValueError, "consecutive KMS-001"):
                    review_bundle(output.getvalue(), comparisons=True)
                path = self.root / "discontinuous.zip"
                path.write_bytes(output.getvalue())
                empty = self.root / "empty"
                empty.mkdir(exist_ok=True)
                with self.assertRaisesRegex(ValueError, "consecutive KMS-001"):
                    open_snapshot(empty, path)
                self.assertEqual(list(empty.iterdir()), [])
                with closing(sqlite3.connect(self.store.db)) as db, db:
                    db.execute("UPDATE local_reports SET data=? WHERE revision=4", (json.dumps(record),))
                with self.assertRaisesRegex(ValueError, "consecutive KMS-001"):
                    demo_reports(stores, positions)

    def test_equal_scoring_copy_from_another_batch_cannot_replace_a_prior_check(self):
        self.store = Kms(self.root / "offset", demo=True, first_batch=(0, 17))
        self.stores = {"kms-001": self.store}
        for _ in range(3):
            self.run_action(solution())
        self.assertEqual(self.history(baseline=1, current=2)["batches"], [17, 18])
        # Prime the debrief and list caches before replacing a local copy.
        self.assertEqual(len(self.store.state()["history"]), 3)
        self.assertEqual(len(self.history()["checks"]), 3)
        with closing(sqlite3.connect(self.store.db)) as db, db:
            raw, = db.execute("SELECT data FROM local_reports WHERE revision=2").fetchone()
            copy = json.loads(raw)
            copy["batch"] = 17
            copy["report"] = dict(evaluate(0, solution(), 17), checked=copy["report"]["checked"])
            db.execute("UPDATE local_reports SET data=? WHERE revision=2", (json.dumps(copy),))
        before = self.store.db.read_bytes()
        state = self.store.state()
        self.assertTrue(state["partialHistory"])
        self.assertEqual([row["number"] for row in state["history"]], [1, 3])
        self.assertTrue(state["report"]["passed"])
        for result in (self.history(), recover_checks(self.store, "kms-001")):
            self.assertEqual(result["skipped"], 1)
            self.assertEqual([row["revision"] for row in result["checks"]], [3, 1])
        for request in (dict(revision=2), dict(explain=2), dict(baseline=1, current=2)):
            with self.assertRaises(ValueError):
                self.history(**request)
        self.assertEqual(self.history(baseline=1, current=3)["batches"], [17, 19])
        self.assertEqual(self.store.db.read_bytes(), before)
        check = self.run_action(solution())
        self.assertEqual(check["batch"], 20)
        self.assertEqual([row["number"] for row in check["history"]], [1, 3, 4])

    def test_missing_or_edited_archive_never_verifies_a_summary_alone(self):
        self.run_action(solution())
        self.run_action(solution(kind=False))
        with closing(sqlite3.connect(self.store.db)) as db, db:
            db.execute("DELETE FROM local_reports WHERE revision=1")
        before = self.store.db.read_bytes()
        state = self.store.state()
        self.assertTrue(state["partialHistory"])
        self.assertEqual([item["number"] for item in state["history"]], [2])
        self.assertEqual(before, self.store.db.read_bytes())
        with closing(sqlite3.connect(self.store.db)) as db, db:
            data = json.loads(db.execute("SELECT data FROM local_reports").fetchone()[0])
            data["report"]["score"] = 100
            db.execute("UPDATE local_reports SET data=?", (json.dumps(data),))
        state = self.store.state()
        self.assertIsNone(state["report"])
        self.assertTrue(state["needsReview"])
        self.assertEqual(state["draft"], solution(kind=False))
        self.assertEqual(self.store.view(state)["lastMisses"], [])
        self.assertEqual(self.history()["skipped"], 1)
        self.assertEqual(self.run_action(solution())["batch"], 3)
        self.assertEqual([item["number"] for item in self.store.state()["history"]], [3])

    def test_damaged_current_draft_keeps_prior_verified_reports_available(self):
        self.run_action(solution())
        self.run_action(solution(legacy=True))
        with closing(sqlite3.connect(self.store.db)) as db, db:
            state = self.store._read(db)
            state["draft"]["writer"] = "yes"
            db.execute("UPDATE shifts SET data=?", (json.dumps(state),))
        with self.assertRaises(UnreadableAttempt):
            self.store.state()
        result = recover_checks(self.store, "kms-001")
        self.assertEqual([row["revision"] for row in result["checks"]], [1])
        self.assertEqual(result["partial"], [1])
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(recover_checks(self.store, "kms-001", 1, 1)["report"]["score"], 100)

    def test_unsupported_reopening_does_not_reset_batch_numbers(self):
        with self.assertRaises(ValueError):
            Kms(self.root, first_batch=(0, 2))
        for batch in (0, True, -1, 2**31):
            with self.assertRaises(ValueError):
                Kms(self.root / "empty", demo=True, first_batch=(0, batch))

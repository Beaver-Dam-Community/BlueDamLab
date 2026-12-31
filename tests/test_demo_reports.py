"""Demo report collections stay local and contain only verified active checks."""

import json
import sqlite3
import threading
import unittest
from contextlib import closing, contextmanager, redirect_stdout
from http.client import HTTPConnection
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

import lab
from incident.demo_reports import GUIDE, demo_reports
from incident.demo_review import review_bundle
from incident.recovery import Recovery
from incident.reopen import open_snapshot
from incident.review import compare_grade, recalculate
from incident.server import make_server
from incident.store import Conflict, Workspace
from incident.trail import Trail
from incident.worksheet import prepare_worksheet


class DemoReports(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="BlueDamLab demo pack ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        prepare_worksheet(self.root)
        self.iam = Workspace(self.root, demo=True)
        self.s3 = Recovery(self.root, demo=True)
        self.trail = Trail(self.root, demo=True)
        self.stores = {"s3-003": self.s3, "iam-001": self.iam, "trail-001": self.trail}
        self.positions = {"s3-003": [1, 6], "iam-001": [1, 2], "trail-001": [1, 2]}

    def snapshot(self):
        return {file.name: file.read_bytes() for file in self.root.iterdir()}

    def review(self, raw, status, *args, text=False):
        path = self.root / "BlueDamLab demo reports.ZIP"
        path.write_bytes(raw)
        before = self.snapshot()
        with redirect_stdout(StringIO()) as output:
            options = ["--workspace", str(self.root / "unused"), "review", str(path), *args]
            code = lab.main(options if text else options + ["--json"])
        self.assertEqual(status, code, output.getvalue())
        self.assertEqual(self.snapshot(), before)
        return output.getvalue() if text else json.loads(output.getvalue())

    def test_cli_replays_every_check_and_uses_only_the_latest_for_completion(self):
        original = demo_reports(self.stores, self.positions)
        result = self.review(original, 1, "--compare")
        self.assertEqual(result["status"], "verified")
        self.assertFalse(result["passed"])
        self.assertEqual(result["total"], 6)
        self.assertNotIn("draft", str(result))
        self.assertEqual([[c["score"] for c in group["checks"]] for group in result["incidents"]],
                         [[60, 60], [80, 80], [50, 50]])
        self.assertIn("Latest checks in this ZIP | Needs work", self.review(original, 1, text=True))
        self.assertIn("two JSON", self.review(original, 2, "--against", "baseline.json")["message"])

        self.s3.action(dict(attempt=1, revision=6, action="copy", value="local-r01"))
        self.s3.action(dict(attempt=1, revision=7, action="grade", value=""))
        state = self.iam.state()
        state["draft"]["policy"]["assignments"]["release-operator"].remove("access-desk")
        self.iam.update("validate", state)
        audit = self.trail.view(self.trail.state())
        self.trail.action(dict(attempt=1, revision=2, action="grade",
                               draft=dict(audit["draft"], prefix=audit["target"])))
        positions = {"s3-003": [1, 8], "iam-001": [1, 3], "trail-001": [1, 3]}
        repaired = demo_reports(self.stores, positions)
        verified = self.review(repaired, 0)
        self.assertTrue(verified["passed"])
        self.assertEqual(verified["total"], 9)
        self.assertEqual([group["checks"][-1]["score"] for group in verified["incidents"]], [100] * 3)
        self.assertIn("9 saved grades match", self.review(repaired, 0, "--compare", text=True))

    @staticmethod
    def pack(files):
        out = BytesIO()
        with ZipFile(out, "w") as archive:
            for name, data in files.items():
                archive.writestr(name, data)
        return out.getvalue()

    def test_replay_flags_a_changed_earlier_grade_even_if_its_score_did_not_change(self):
        with ZipFile(BytesIO(demo_reports(self.stores, self.positions))) as archive:
            files = {name: archive.read(name) for name in archive.namelist()}
        earlier = "trail-001-local-replay-a1-r1-score50.json"
        record = json.loads(files[earlier])
        record["report"]["checks"][0]["detail"] = "private text"
        files[earlier] = json.dumps(record)
        revised = self.pack(files)
        result = self.review(revised, 3, "--compare")
        self.assertEqual(result, dict(status="mismatch", total=6,
                                      mismatches=[dict(file=earlier, differences=["checks"])]))
        text = self.review(revised, 3, text=True)
        self.assertIn(earlier, text)
        self.assertNotIn("private text", text)
        self.assertNotIn("Latest", text)

    def test_reject_incomplete_or_unrelated_archives_without_extraction(self):
        data = demo_reports(self.stores, self.positions)
        with ZipFile(BytesIO(data)) as archive:
            files = {name: archive.read(name) for name in archive.namelist()}
        first = next(iter(files))
        missing = dict(files)
        del missing[first]
        wrong_id = json.loads(files[first])
        wrong_id["attempt"] = True
        for raw in (b"not a ZIP", data[:-12], self.pack(missing), self.pack({**files, "extra.txt": "x"}),
                    self.pack({**files, first: json.dumps(wrong_id)}), self.pack({**files, first: b"{"}),
                    self.pack({**files, GUIDE: b"unrelated"})):
            with self.subTest(size=len(raw)):
                self.assertEqual(self.review(raw, 2)["status"], "error")
        with patch("incident.demo_review.MAX_BYTES", len(data) - 1):
            self.assertIn("8 MiB", self.review(data, 2)["message"])

    def test_zip_starts_at_each_latest_graded_input_and_preserves_the_original(self):
        # A saved edit following B must not become the new baseline.
        self.trail.action(dict(action="save", draft=dict(self.trail.state()["draft"], prefix="later/"),
                               attempt=1, revision=2))
        self.positions["trail-001"] = [1, 3]
        path = self.root / "my saved grades.ZIP"
        path.write_bytes(demo_reports(self.stores, self.positions))
        original = self.snapshot()
        folders = []

        def visit(server):
            folder = server.store.db.parent
            folders.append(folder)
            s3 = Recovery(folder).view()
            iam = server.store.state()
            audit = Trail(folder).state()
            for state, score in ((s3, 60), (iam, 80), (audit, 50)):
                self.assertEqual((state["attempt"], state["revision"], state["report"]["score"]), (1, 1, score))
                self.assertEqual(len(state["history"]), 1)
            self.assertEqual(s3["replay"], self.s3.view()["replay"])
            self.assertEqual(iam["draft"], self.iam.state()["draft"])
            self.assertTrue(audit["draft"]["prefix"].endswith("east/signed/"))
            self.assertEqual(audit["batch"], 2)
            iam["draft"]["policy"]["assignments"]["release-operator"].remove("access-desk")
            after = server.store.update("validate", iam)
            self.assertEqual(after["report"]["score"], 100)
            self.assertEqual(len(after["history"]), 2)
            raise KeyboardInterrupt

        with patch("incident.server.ThreadingHTTPServer.serve_forever", visit), redirect_stdout(StringIO()) as out:
            self.assertEqual(lab.main(["demo", "--from-report", str(path)], workspace=self.root), 0)
        self.assertRegex(out.getvalue().splitlines()[0], r"^Open http://127\.0\.0\.1:\d+/$")
        self.assertIn("Reopened from ZIP | S3-003, IAM-001, TRAIL-001", out.getvalue())
        self.assertEqual(len(folders), 1)
        self.assertFalse(folders[0].exists())
        self.assertEqual(original, self.snapshot())

    def test_successive_zip_handoffs_preserve_evidence_loss_and_advance_audit_batches(self):
        data = demo_reports(self.stores, self.positions)
        originals = {}
        for turn in (1, 2, 3):
            path = self.root / f"handoff #{turn}.ZIP"
            path.write_bytes(data)
            originals[path] = data
            folder = self.root / f"new demo {turn}"
            folder.mkdir()
            self.assertEqual(open_snapshot(folder, path), tuple(self.stores))
            s3 = Recovery(folder, demo=True)
            iam = Workspace(folder, demo=True)
            trail = Trail(folder, demo=True)
            current, policy, audit = s3.view(), iam.state(), trail.view(trail.state())
            for row in (current, policy, audit):
                self.assertEqual((row["revision"], len(row["history"])), (1, 1))
            self.assertEqual(audit["batch"], turn + 1)

            # The first learner repairs B. The second removes an original.
            # The third checks the same answers without changing anything.
            if turn == 1:
                policy["draft"]["policy"]["assignments"]["release-operator"].remove("access-desk")
                current = s3.action(dict(action="copy", value="local-r01", attempt=1, revision=1))
            elif turn == 2:
                current = s3.action(dict(action="remove", value="local-r03", attempt=1, revision=1))
            current = s3.action(dict(action="grade", value="", attempt=1, revision=current["revision"]))
            iam.update("validate", policy)
            trail.action(dict(action="grade", attempt=1, revision=1, draft=dict(audit["draft"], prefix=audit["target"])))
            stores = {"s3-003": s3, "iam-001": iam, "trail-001": trail}
            positions = {"s3-003": [1, current["revision"]], "iam-001": [1, 2], "trail-001": [1, 2]}
            data = demo_reports(stores, positions)
            replay = review_bundle(data, comparisons=True)
            self.assertEqual((replay["status"], replay["total"], replay["passed"]), ("verified", 6, turn == 1))
            groups = replay["incidents"]
            self.assertEqual([g["checks"][-1]["score"] for g in groups], [100 if turn == 1 else 80, 100, 100])
            self.assertEqual(groups[2]["comparison"]["batches"], [turn + 1, turn + 2])
            if turn == 2:
                self.assertEqual(groups[0]["comparison"]["onlyInBaseline"], ["local-r03"])
            if turn == 3:
                self.assertEqual(groups[0]["comparison"]["changes"], [])
        self.assertEqual({path: path.read_bytes() for path in originals}, originals)

    def test_zip_with_a_single_graded_incident_has_no_other_baselines(self):
        self.s3.action(dict(action="restart", attempt=1, revision=6, value="confirm"))
        self.trail.action(dict(action="restart", attempt=1, revision=2, draft=None))
        positions = {"s3-003": [2, 0], "iam-001": [1, 2], "trail-001": [2, 0]}
        path = self.root / "one.zip"
        path.write_bytes(demo_reports(self.stores, positions))
        with TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertEqual(open_snapshot(root, path), ("iam-001",))
            self.assertEqual(Workspace(root).state()["draft"], self.iam.state()["draft"])
            self.assertIsNone(Recovery(root, demo=True).view()["report"])
            self.assertIsNone(Trail(root, demo=True).state()["report"])

    def test_no_partial_reopen_when_any_check_is_disputed_or_archive_is_incomplete(self):
        with ZipFile(BytesIO(demo_reports(self.stores, self.positions))) as archive:
            files = {name: archive.read(name) for name in archive.namelist()}
        name = "trail-001-local-replay-a1-r1-score50.json"
        record = json.loads(files[name])
        record["report"]["checks"][0]["detail"] = "Changed earlier explanation"
        files[name] = json.dumps(record).encode()
        path = self.root / "stop.zip"
        with TemporaryDirectory() as folder, patch("incident.reopen._restore") as restore:
            for raw in (self.pack(files), self.pack({k: v for k, v in files.items() if k != name}), b"invalid"):
                path.write_bytes(raw)
                with self.assertRaises(ValueError):
                    open_snapshot(Path(folder), path)
                self.assertEqual(list(Path(folder).iterdir()), [])
            restore.assert_not_called()

    def test_bundle_labels_must_be_valid_distinct_incidents_in_a_demo(self):
        for names in ((), ("iam-001", "iam-001"), ("trail-001", "unrelated")):
            with self.assertRaises(ValueError):
                make_server(self.root, demo=True, reopened=names)
        with self.assertRaises(ValueError):
            make_server(self.root, reopened=("iam-001",))

    def test_each_example_replays_and_reopens_in_isolation(self):
        before = self.snapshot()
        data = demo_reports(self.stores, self.positions)
        self.assertEqual(before, self.snapshot())
        with ZipFile(BytesIO(data)) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(len(archive.namelist()), 7)
            guide = archive.read("BlueDamLab-demo-guide.txt").decode()
            self.assertIn("demo --from-report", guide)
            for name in archive.namelist():
                if not name.endswith(".json"):
                    continue
                self.assertIn(name, guide)
                self.assertRegex(name, r"^(s3-003|iam-001|trail-001)-local-replay-a1-r[1246]-score(60|80|50)\.json$")
                raw = archive.read(name)
                copy = json.loads(raw)
                self.assertEqual(copy["replayCopy"]["source"], "workspace-history")
                self.assertNotIn("history", copy)
                self.assertTrue(compare_grade(copy, recalculate(copy))["matches"])
                with TemporaryDirectory() as tmp:
                    path = Path(tmp) / name
                    path.write_bytes(raw)
                    dest = Path(tmp) / "fresh"
                    dest.mkdir()
                    self.assertEqual(open_snapshot(dest, path), copy["scenario"])
                    self.assertEqual(path.read_bytes(), raw)

    def test_new_attempt_and_ungraded_edits_stay_out(self):
        self.s3.action(dict(action="restart", attempt=1, revision=6, value="confirm"))
        self.positions["s3-003"] = [2, 0]
        draft = dict(self.trail.state()["draft"], prefix="new-private-draft/")
        self.trail.action(dict(action="save", draft=draft, attempt=1, revision=2))
        self.positions["trail-001"] = [1, 3]
        before = self.snapshot()
        with ZipFile(BytesIO(demo_reports(self.stores, self.positions))) as archive:
            self.assertEqual(len(archive.namelist()), 5)
            self.assertFalse(any(name.startswith("s3-003") for name in archive.namelist()))
            for name in archive.namelist():
                self.assertNotIn(b"new-private-draft", archive.read(name))
        self.assertEqual(before, self.snapshot())

    def test_stale_and_malformed_requests_never_return_a_partial_zip(self):
        for position in ([1, 0], [2, 6]):
            with self.assertRaises(Conflict):
                demo_reports(self.stores, {**self.positions, "s3-003": position})
        for invalid in ({}, [], None, {"wrong": 1}, {**self.positions, "trail-001": [True, 2]}):
            with self.assertRaises(ValueError):
                demo_reports(self.stores, invalid)
        with patch("incident.demo_reports.MAX_BYTES", 64), self.assertRaisesRegex(ValueError, "individual"):
            demo_reports(self.stores, self.positions)
        with closing(sqlite3.connect(self.trail.db)) as db, db:
            db.execute("UPDATE local_reports SET data='{}' WHERE revision=1")
        with self.assertRaisesRegex(ValueError, "TRAIL-001"):
            demo_reports(self.stores, self.positions)
        with closing(sqlite3.connect(self.trail.db)) as db, db:
            db.execute("DELETE FROM local_reports WHERE revision=1")
        with self.assertRaisesRegex(ValueError, "incomplete"):
            demo_reports(self.stores, self.positions)

    @contextmanager
    def running(self, demo):
        with make_server(self.root, demo=demo) as server:
            worker = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
            worker.start()
            host = f"127.0.0.1:{server.server_port}"
            try:
                with closing(HTTPConnection(host, timeout=5)) as conn:
                    conn.request("GET", "/api/dashboard")
                    response = conn.getresponse()
                    scope = response.getheader("X-Lab-Workspace")
                    response.read()

                def post(token, expected, *, bundle=None):
                    headers = {"Origin": "http://" + host,
                               "Content-Type": "application/zip" if bundle is not None else "application/json"}
                    if token:
                        headers["X-Lab-Workspace"] = token
                    with closing(HTTPConnection(host, timeout=5)) as conn:
                        if bundle is not None:
                            conn.request("POST", "/api/review", bundle, headers)
                        else:
                            conn.request("POST", "/api/demo-reports", json.dumps(self.positions), headers)
                        response = conn.getresponse()
                        self.assertEqual(response.status, expected)
                        if expected == 200:
                            self.assertEqual(response.getheader("X-Lab-Workspace"), token)
                            self.assertEqual(response.getheader("Cache-Control"), "no-store")
                            if bundle is not None:
                                return json.loads(response.read())
                            self.assertEqual(response.getheader("Content-Type"), "application/zip")
                            return response.read()
                        self.assertEqual(set(json.loads(response.read())), {"error"})

                yield scope, post
            finally:
                server.shutdown()
                worker.join()

    def test_one_graded_incident_needs_no_comparison_or_other_attempts(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            iam = Workspace(root, demo=True)
            stores = {"iam-001": iam, "s3-003": Recovery(root, demo=True), "trail-001": Trail(root, demo=True)}
            iam.update("validate", iam.state())
            positions = {"iam-001": [1, 1], "s3-003": [1, 0], "trail-001": [1, 0]}
            raw = demo_reports(stores, positions)
        result = self.review(raw, 1)
        self.assertEqual(result["total"], 1)
        self.assertIn("One saved grade matches", self.review(raw, 1, text=True))
        self.assertEqual([row["scenario"] for row in result["incidents"]], ["iam-001"])
        with self.running(False) as (scope, post):
            response = post(scope, 200, bundle=raw)
            incident = response["incidents"][0]
            details = incident.pop("latest")
            self.assertIsNone(incident.pop("restartLimit"))
            self.assertNotIn("comparison", incident)
            self.assertEqual(response, result)
            self.assertTrue(details["observations"])
            self.assertEqual(sum(c["points"] for c in details["checks"]), incident["checks"][0]["score"])
            self.assertEqual(set(details), {"checks", "observations"})

    def test_dashboard_reviews_a_demo_download_without_changing_practice(self):
        data = demo_reports(self.stores, self.positions)
        with self.running(False) as (scope, post):
            before = self.snapshot()
            post(None, 403, bundle=data)
            post("changed", 409, bundle=data)
            post(scope, 400, bundle=b"not a demo download")
            with patch("incident.server.DEMO_LIMIT", len(data) - 1):
                post(scope, 413, bundle=data)
            result = post(scope, 200, bundle=data)
            self.assertEqual(result["status"], "verified")
            self.assertEqual(result["total"], 6)
            for group in result["incidents"]:
                self.assertIsNone(group["restartLimit"])
                self.assertTrue(group["latest"]["observations"])
                self.assertEqual(sum(row["points"] for row in group["latest"]["checks"]),
                                 group["checks"][-1]["score"])
            self.assertIn("dock, seal", result["incidents"][0]["latest"]["observations"][0])
            self.assertIn("Verification batch · 2", result["incidents"][2]["latest"]["observations"])
            pairs = [group["comparison"] for group in result["incidents"]]
            self.assertEqual([(p["before"], p["after"]) for p in pairs], [(60, 60), (80, 80), (50, 50)])
            self.assertTrue(all(p["status"] == "verified" for p in pairs))
            self.assertNotIn('"draft"', json.dumps(result))
            self.assertEqual(before, self.snapshot())

    def test_zip_separates_long_term_progress_from_the_last_loss_of_evidence(self):
        for rev, (action, value) in enumerate([("copy", "local-r01"), ("grade", ""),
                                               ("remove", "local-r03"), ("grade", "")], 6):
            self.s3.action(dict(attempt=1, revision=rev, action=action, value=value))
        self.positions["s3-003"][1] = 10
        data = demo_reports(self.stores, self.positions)
        result = self.review(data, 1, "--compare")
        self.assertNotIn("lastChange", result["incidents"][0])
        self.assertIn("S3-003 | Latest change | Revisions 8 -> 10 | -20 points", self.review(data, 1, text=True))
        with self.running(False) as (scope, post):
            before = self.snapshot()
            result = post(scope, 200, bundle=data)
            self.assertFalse(result["passed"])
            s3, iam, trail = result["incidents"]
            self.assertEqual([c["score"] for c in s3["checks"]], [60, 60, 100, 80])
            self.assertEqual((s3["comparison"]["before"], s3["comparison"]["after"]), (60, 80))
            last = s3["lastChange"]
            self.assertEqual((last["before"], last["after"]), (100, 80))
            self.assertEqual(last["changes"], [dict(name="Evidence intact", before=20, after=0)])
            self.assertEqual(last["dispatch"], [True, True])
            self.assertEqual(last["onlyInBaseline"], ["local-r03"])
            self.assertNotIn("lastChange", iam)
            self.assertNotIn("lastChange", trail)
            with ZipFile(BytesIO(data)) as archive:
                files = {name: archive.read(name) for name in archive.namelist()}
            name = "s3-003-local-replay-a1-r6-score60.json"
            record = json.loads(files[name])
            record["report"]["passed"] = True
            files[name] = json.dumps(record)
            disputed = post(scope, 200, bundle=self.pack(files))
            self.assertEqual(disputed["status"], "mismatch")
            self.assertNotIn("incidents", disputed)
            self.assertNotIn("passed", disputed)
            self.assertEqual(self.snapshot(), before)

    def test_http_offer_requires_the_open_demo_and_exact_saved_revisions(self):
        # Cover the four-case HTTP offer. Other tests deliberately keep the
        # earlier three-case collections readable, including through /api/review.
        self.positions["kms-001"] = [1, 2]
        with self.running(False) as (scope, post):
            post(scope, 403)
        with self.running(True) as (scope, post):
            before = self.snapshot()
            post(None, 403)
            post("another-workspace", 409)
            with ZipFile(BytesIO(post(scope, 200))) as archive:
                self.assertEqual(len(archive.namelist()), 9)
                self.assertIn("kms-001-local-replay-a1-r2-score85.json", archive.namelist())
            self.positions["iam-001"][1] += 1
            post(scope, 409)
            self.assertEqual(self.snapshot(), before)

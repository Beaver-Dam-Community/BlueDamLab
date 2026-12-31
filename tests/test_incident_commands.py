"""Read-only browser incident discovery alongside the classic command formats."""
import html
import io
import json
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import closing, redirect_stdout
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

import lab
from incident.recovery import Recovery
from incident.catalog import progress_download
from incident.server import dashboard, make_server
from incident.store import Workspace
from incident.trail import Trail
from incident.worksheet import prepare_worksheet


class IncidentCommands(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="BlueDamLab progress # ")
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "private learner"
        self.root = self.folder / ".lab"

    def run_command(self, *args, code=0):
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(lab.main(list(args), workspace=self.root), code, output.getvalue())
        return output.getvalue()

    def rows(self, *, code=0):
        body = json.loads(self.run_command("status", "--incidents", "--json", code=code))
        self.assertEqual(body["scope"], "incidents")
        return {row["scenario"]: row for row in body["scenarios"]}

    def snapshot(self):
        return {file.name: (file.read_bytes(), file.stat().st_mtime_ns) for file in self.root.iterdir()}

    def test_first_commands_work_before_initialization_without_opening_the_browser(self):
        with patch("incident.server.serve", side_effect=AssertionError("Started a server")), \
                patch("scenario_runtime.runpy.run_path", side_effect=AssertionError("Loaded a grader")):
            self.assertIn("python lab.py demo --worksheet", self.run_command())
            listing = self.run_command("list")
            parsed = json.loads(self.run_command("list", "--incidents", "--json"))
            self.assertEqual([row["scenario"] for row in parsed["scenarios"]], ["iam-001", "s3-003", "trail-001", "kms-001"])
            for row in parsed["scenarios"]:
                self.assertIn(row["command"], listing)
                self.assertTrue((lab.ROOT / row["guide"]).is_file())
            self.assertEqual(self.run_command("status").count("Not started"), 4)
            for row in self.rows().values():
                self.assertIsNone(row["attempt"])
                self.assertIsNone(row["score"])
            self.assertFalse(self.folder.exists())

    def test_classic_formats_remain_available(self):
        for command in ("list", "status"):
            self.assertEqual(self.run_command(command, "--json"), self.run_command(command, "--classic", "--json"))
            self.assertNotIn("s3-003", self.run_command(command, "--classic"))
        self.assertEqual(self.run_command("status", "--html"), self.run_command("status", "--classic", "--html"))
        self.assertFalse(self.folder.exists())

    def test_four_replayed_grades_include_the_first_partial_check_without_private_data(self):
        self.root.mkdir(parents=True)
        prepare_worksheet(self.root)
        before = self.snapshot()
        rows = self.rows()
        self.assertEqual([(r["score"], r["review"]["name"]) for r in rows.values()],
                         [(80, "Containment"), (60, "Approved contents"), (50, "Production reads"),
                          (85, "Incremental restore")])
        self.assertEqual(rows["iam-001"]["review"]["points"], 15)
        custom = self.run_command("--workspace", str(self.folder), "status", "--incidents", "--html")
        self.assertIn("--workspace DIR", custom)
        self.assertNotIn("python lab.py web", custom)
        page = self.run_command("status", "--incidents", "--html")
        self.assertEqual(page.count("<article>"), 4)
        self.assertIn("python lab.py web trail-001", page)
        for output in (page, custom, json.dumps(rows), self.run_command("status")):
            for text in ("private learner", "local-copy-", "arn:aws", "EV-004", "access-desk", "<script"):
                self.assertNotIn(text, output)
        self.assertEqual(self.snapshot(), before)

    def test_browser_summary_is_read_only_and_uses_only_the_requested_workspace(self):
        self.root.mkdir(parents=True)
        prepare_worksheet(self.root)
        with make_server(self.root) as server:
            worker = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
            worker.start()

            def get(path, expected, workspace=None):
                with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=5)) as conn:
                    headers = {"X-Lab-Workspace": workspace} if workspace else {}
                    conn.request("GET", path, headers=headers)
                    response = conn.getresponse()
                    self.assertEqual(response.status, expected)
                    return response.getheader("X-Lab-Workspace"), json.loads(response.read())

            try:
                token, _ = get("/api/dashboard", 200)
                before = self.snapshot()
                for bad in (None, "another-workspace"):
                    _, rejected = get("/api/progress", 409, bad)
                    self.assertEqual(set(rejected), {"error"})
                _, snapshot = get("/api/progress", 200, token)
                self.assertEqual(snapshot["positions"], {"s3-003": [1, 6], "iam-001": [1, 2], "trail-001": [1, 2], "kms-001": [1, 2]})
                self.assertEqual(snapshot["grades"], {"s3-003": 60, "iam-001": 80, "trail-001": 50, "kms-001": 85})
                self.assertRegex(snapshot["filename"], r"^bluedamlab-progress-\d{8}T\d{6}Z\.html$")
                page = snapshot["html"]
                self.assertEqual(page.count("<article>"), 4)
                for label in ("Containment", "Production reads", "Approved contents", "Incremental restore", "Browser backups are excluded"):
                    self.assertIn(label, page)
                for private in (token, "private learner", "EV-004", "KR-103", "alias/training", "local-copy-", "arn:aws", "access-desk",
                                "<script", "127.0.0.1", "python lab.py"):
                    self.assertNotIn(private, page)
                self.assertEqual(self.snapshot(), before)
            finally:
                server.shutdown()
                worker.join()

    def test_redirected_html_survives_legacy_windows_console_decoding(self):
        self.root.mkdir(parents=True)
        prepare_worksheet(self.root)
        before = self.snapshot()
        settings = lab.discover()["s3-001"] / "starter.json"
        for args in (("status", "--incidents"), ("status", "--classic"),
                     ("grade", "s3-001", "--settings", str(settings))):
            cmd = [sys.executable, "-E", "-S", "-B", str(Path(lab.__file__).resolve()),
                   "--workspace", str(self.folder), *args, "--html"]
            with self.subTest(args=args):
                result = subprocess.run(cmd, capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 1 if args[0] == "grade" else 0, result.stderr)
                self.assertTrue(result.stdout.isascii())
                page = html.unescape(result.stdout.decode("cp949"))
                self.assertIn(" · BlueDamLab</title>", page)
                if "--incidents" in args:
                    self.assertIn("Attempt 1 · Revision 6", page)
                    self.assertIn("Needs work · 60/100", page)
        self.assertEqual(self.snapshot(), before)

    def test_status_uses_the_current_draft_and_never_creates_other_databases(self):
        store = Recovery(self.root, demo=True)
        self.assertEqual(self.rows()["s3-003"]["attempt"], 1)

        def change(action, value=""):
            state = store.view()
            store.action(dict(action=action, value=value, attempt=1, revision=state["revision"]))

        change("cite", "EV-004")
        self.assertEqual(self.rows()["s3-003"]["status"], "in_progress")
        change("choose", "r01")
        change("copy", "local-r01")
        change("grade")
        passed = self.rows()["s3-003"]
        self.assertEqual((passed["status"], passed["score"]), ("passed", 100))
        self.assertNotIn("review", passed)
        change("choose", "r02")
        before = self.snapshot()
        edited = self.rows()["s3-003"]
        self.assertEqual(edited["status"], "recheck_needed")
        self.assertIsNone(edited["score"])
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(list(self.root.glob("*.sqlite3")), [store.db])

    def test_invalid_drafts_and_disputed_scores_do_not_hide_healthy_progress(self):
        self.root.mkdir(parents=True)
        prepare_worksheet(self.root)
        (self.root / "s3-003.local.sqlite3").write_bytes(b"private damage")
        trail = Trail(self.root, initialize=False)
        with closing(sqlite3.connect(trail.db)) as db, db:
            state = json.loads(db.execute("SELECT data FROM shifts").fetchone()[0])
            state["report"]["score"] = 100
            db.execute("UPDATE shifts SET data=?", (json.dumps(state),))
        before = self.snapshot()
        rows = self.rows(code=2)
        self.assertEqual(rows["iam-001"]["score"], 80)
        self.assertEqual(rows["s3-003"]["status"], "unavailable")
        self.assertEqual(rows["trail-001"]["status"], "recheck_needed")
        self.assertEqual(progress_download(self.root)["grades"],
                         {"s3-003": None, "iam-001": 80, "trail-001": "recheck_needed", "kms-001": 85})
        self.assertNotIn("private damage", json.dumps(rows))
        self.assertNotIn("100/100", self.run_command("status", "--incidents", "--html", code=2))
        self.assertEqual(self.snapshot(), before)

    def test_invalid_saved_counters_and_submission_flags_stay_out_of_exports(self):
        store = Workspace(self.root)
        for revision, submitted in [("private metadata", 0), (-1, 0), (2**53, 0), (0, 2)]:
            with self.subTest(revision=revision, submitted=submitted):
                with closing(sqlite3.connect(store.db)) as db, db:
                    db.execute("UPDATE attempt SET revision=?, submitted=?", (revision, submitted))
                before = self.snapshot()
                row = self.rows(code=2)["iam-001"]
                self.assertEqual(row["status"], "unavailable")
                self.assertIsNone(row["revision"])
                self.assertNotIn("private metadata", self.run_command("status", "--incidents", "--html", code=2))
                self.assertEqual(self.snapshot(), before)

    def test_verification_records_never_become_local_successes(self):
        store = Workspace(self.root)
        recovery = Recovery(self.root, demo=True)
        state = store.update("validate", store.state())
        with closing(sqlite3.connect(store.db)) as db, db:
            db.execute("""INSERT INTO aws_check (attempt,revision,phase,stack,region)
                          VALUES (1,?,'attention','private-stack','private-region')""", (state["revision"],))
        before = self.snapshot()
        row = self.rows()["iam-001"]
        self.assertEqual(row["status"], "aws_check")
        self.assertEqual(progress_download(self.root)["grades"]["iam-001"], "aws_check")
        card = dashboard(store.state, recovery.view)["iam"]
        self.assertEqual(card["phase"], "attention")
        self.assertTrue(card["previousVerification"])
        self.assertIsNone(card["score"])
        self.assertNotIn("private", json.dumps(card))
        self.assertIsNone(row["score"])
        self.assertIn("cleanup", row["message"])
        self.assertNotIn("private", json.dumps(row))
        self.assertEqual(self.snapshot(), before)

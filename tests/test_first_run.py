"""Exercise the learner commands in a disposable workspace without site packages."""

import json
import os
import socket
import sqlite3
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from lab import ROOT
from incident.catalog import INCIDENT_IDS
from incident.server import dashboard, serve


class FirstRun(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="BlueDamLab first run ")
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.workspace = self.folder / "practice folder"
        self.cli = [sys.executable, "-E", "-S", "-B", "lab.py"]
        self.web = [*self.cli, "--workspace", str(self.workspace), "web"]
        # Confine the demo's temporary files even on abrupt process termination.
        self.env = dict(os.environ, TMPDIR=temp.name, TEMP=temp.name, TMP=temp.name, CDL_CASE_SEED="")

    def test_listing_and_progress_help_include_every_dashboard_incident(self):
        for command in ("list", "status"):
            with self.subTest(command=command):
                text = subprocess.check_output([*self.cli, command, "--help"], cwd=ROOT,
                                               env=dict(self.env, COLUMNS="80"), text=True)
                self.assertIn("--incidents", text)
                for scenario in INCIDENT_IDS:
                    self.assertIn(scenario.upper(), text)

    @contextmanager
    def launch(self, *, demo=False):
        command = [*self.cli, "demo"] if demo else self.web
        with subprocess.Popen(command, cwd=ROOT, env=self.env, stdout=subprocess.PIPE,
                              encoding="utf-8") as process, ThreadPoolExecutor(max_workers=1) as worker:
            try:
                line = worker.submit(process.stdout.readline).result(timeout=20).strip()
                self.assertRegex(line, r"^Open http://127\.0\.0\.1:[1-9][0-9]*/$")
                host = line.split("//", 1)[1].rstrip("/")

                def request(path, data=None, *, status=200):
                    with closing(HTTPConnection(host, timeout=10)) as conn:
                        if data is None:
                            conn.request("GET", path)
                        else:
                            headers = {"Content-Type": "application/json", "Origin": "http://" + host}
                            conn.request("POST", path, json.dumps(data), headers)
                        response = conn.getresponse()
                        self.assertEqual(response.status, status, path)
                        body = response.read()
                        if path.startswith("/api/"):
                            demo_id = response.getheader("X-Lab-Demo")
                            self.assertEqual(bool(demo_id), demo)
                            if demo:
                                self.assertIn(f'data-demo="{demo_id}"'.encode(), html)
                            return json.loads(body)
                        return body

                html = request("/")
                self.assertEqual(b"data-demo=" in html, demo)
                for route in ("/iam-001", "/s3-003", "/trail-001", "/kms-001"):
                    self.assertEqual(request(route), html)
                static = ROOT / "incident/static"
                for file in (static / "assets").iterdir():
                    self.assertEqual(request("/assets/" + file.name), file.read_bytes())
                dashboard = request("/api/dashboard")
                self.assertEqual(set(dashboard), {"iam", "s3", "trail", "kms"})
                self.assertTrue(all(item["mode"] == "local" for item in dashboard.values()))
                self.assertIsNone(request("/api/incident")["awsRegion"])
                self.assertEqual(request("/api/recovery")["mode"], "local")
                self.assertEqual(len(request("/api/trail")["baseline"]), 6)
                self.assertEqual(len(request("/api/kms")["baseline"]), 7)
                yield request
            finally:
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=10)

    def test_demo_repeats_the_first_case_only_and_keeps_practice_independent(self):
        self.env["CDL_CASE_SEED"] = "42"
        with self.launch() as fetch:
            original = fetch("/api/incident")
            self.assertEqual(original["state"]["seed"], 42)
        for visit in range(2):
            with self.launch(demo=True) as fetch:
                iam = fetch("/api/incident")
                cases = (iam["case"], fetch("/api/recovery")["versions"], fetch("/api/trail")["baseline"],
                         fetch("/api/kms")["baseline"])
                self.assertEqual(iam["state"]["seed"], 0)
                if visit == 0:
                    first = cases
                else:
                    self.assertEqual(cases, first)
                next_case = fetch("/api/restart", dict(attempt=1, revision=0))
                self.assertEqual(next_case["attempt"], 2)
                self.assertNotEqual(next_case["seed"], 0)
                self.assertIsNone(next_case["report"])
        with self.launch() as fetch:
            self.assertEqual(fetch("/api/incident"), original)

    def test_replay_demo_pair_after_shutdown_without_importing_attempts(self):
        # Rehearse the downloadable evidence in the talk independently of
        # browser storage, a running demo, AWS credentials or third-party tools.
        with self.launch(demo=True) as fetch:
            state = fetch("/api/recovery")

            def act(action, value=""):
                nonlocal state
                state = fetch("/api/recovery", dict(action=action, value=value, attempt=state["attempt"],
                                                     revision=state["revision"]))

            def export(label):
                act("grade")
                fields = ("mode", "attempt", "receipt", "signed", "events", "versions", "report", "history", "replay")
                data = {key: state[key] for key in fields}
                data.update(scenario="s3-003", schema="bluedamlab.s3.v1")
                target = self.folder / f"Register {label}.json"
                target.write_text(json.dumps(data, indent=2), encoding="utf-8")
                return target

            act("cite", "EV-004")
            act("choose", "r01")
            act("copy", "local-r01")
            first = export("restored")
            act("remove", "local-r03")
            last = export("evidence missing")

        self.assertFalse(self.workspace.exists())
        original = dict(baseline=first.read_text(encoding="utf-8"), current=last.read_text(encoding="utf-8"))
        result = subprocess.run([*self.cli, "review", str(last), "--against", str(first), "--json"],
                                cwd=ROOT, env=self.env, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 1, result.stderr)
        pair = json.loads(result.stdout)
        self.assertEqual((pair["before"], pair["after"]), (100, 80))
        self.assertEqual(pair["onlyInBaseline"], ["local-r03"])
        self.assertEqual(pair["dispatch"], [True, True])
        self.assertFalse(self.workspace.exists())

        with self.launch() as fetch:
            dashboard = fetch("/api/dashboard")
            self.assertEqual(fetch("/api/compare", original), pair)
            self.assertEqual(fetch("/api/dashboard"), dashboard)
            self.assertFalse(fetch("/api/recovery")["history"])
        self.assertEqual(first.read_text(encoding="utf-8"), original["baseline"])
        self.assertEqual(last.read_text(encoding="utf-8"), original["current"])

    def test_unreadable_local_draft_leaves_other_incidents_and_original_rows_intact(self):
        records = (
            ("iam", "incident", "iam-001.incident", "attempt", "draft", {"policy": None}),
            ("s3", "recovery", "s3-003.local", "runs", "data", {"copies": [-1]}),
            ("trail", "trail", "trail-001.local", "shifts", "data", {"draft": {}}),
            ("kms", "kms", "kms-001.local", "shifts", "data", {"draft": {}}),
        )
        with self.launch() as fetch:
            original = fetch("/api/dashboard")
            previous = {
                "iam": ("/api/save", fetch("/api/incident")["state"]),
                "s3": ("/api/recovery", dict(action="choose", value="r03", attempt=1, revision=0)),
                "kms": ("/api/kms", dict(action="grade", draft=fetch("/api/kms")["draft"],
                                         attempt=1, revision=0)),
                "trail": ("/api/trail", dict(action="grade", draft=fetch("/api/trail")["draft"],
                                             attempt=1, revision=0)),
            }
            for name, route, file, table, column, edits in records:
                path = self.workspace / ".lab" / (file + ".sqlite3")
                self.assertTrue(path.is_file())
                with self.subTest(incident=name), closing(sqlite3.connect(path)) as db:
                    query = f"SELECT {column} FROM {table} WHERE id=1"
                    update = f"UPDATE {table} SET {column}=? WHERE id=1"
                    saved = db.execute(query).fetchone()[0]
                    examples = ['{"unfinished":', json.dumps({**json.loads(saved), **edits}),
                                saved[:-1] + ', "extra": 1, "extra": 2}']
                    if name != "iam":
                        examples.append(json.dumps({**json.loads(saved), "attempt": 2}))
                    for damaged in examples:
                        with db:
                            db.execute(update, (damaged,))
                        self.assertEqual(fetch("/api/dashboard"), {**original, name: None})
                        self.assertEqual(set(fetch("/api/" + route, status=503)), {"error"})
                        # Edits from an open tab must never replace the damaged row.
                        self.assertIn("Keep the original workspace", fetch(*previous[name], status=503)["error"])
                        for other, endpoint, *_ in records:
                            if name != other:
                                self.assertTrue(fetch("/api/" + endpoint))
                        self.assertEqual(db.execute(query).fetchone()[0], damaged)
                    with db:
                        db.execute(update, (saved,))
                    self.assertEqual(fetch("/api/dashboard"), original)

    def test_status_read_failure_cannot_hide_uncertain_cloud_state(self):
        def unavailable():
            raise sqlite3.OperationalError("locked")

        with self.assertRaises(sqlite3.OperationalError):
            dashboard(unavailable, {}, verification=True)

    def test_web_grades_survive_restart_and_stay_out_of_demo(self):
        grades = {}
        with self.launch() as fetch:
            self.assertTrue(all(not item["edited"] for item in fetch("/api/dashboard").values()))
            for name in ("trail", "kms"):
                route = "/api/" + name
                shift = fetch(route)
                grades[name] = fetch(route, dict(action="grade", attempt=1, revision=0, draft=shift["draft"]))
                report = grades[name]["report"]
                self.assertEqual(len(report["checks"]), 8)
                self.assertEqual(fetch("/api/dashboard")[name]["score"], report["score"])
        with self.launch(demo=True) as fetch:
            self.assertTrue(all(not item["edited"] for item in fetch("/api/dashboard").values()))
            for name in grades:
                fresh = fetch("/api/" + name)
                self.assertEqual(fresh["history"], [])
                self.assertIsNone(fresh["report"])
        with self.launch() as fetch:
            for name, grade in grades.items():
                self.assertEqual(fetch("/api/" + name), grade)

    def test_regrade_intact_work_after_interrupted_grade_records_and_restart(self):
        def grade_all(fetch):
            iam = fetch("/api/incident")["state"]
            s3 = fetch("/api/recovery")
            trail = fetch("/api/trail")
            key = fetch("/api/kms")
            return {
                "kms": fetch("/api/kms", dict(action="grade", draft=key["draft"], attempt=key["attempt"],
                                              revision=key["revision"])),
                "iam": fetch("/api/validate", iam),
                "s3": fetch("/api/recovery", dict(action="grade", value="", attempt=s3["attempt"],
                                                 revision=s3["revision"])),
                "trail": fetch("/api/trail", dict(action="grade", draft=trail["draft"], attempt=trail["attempt"],
                                                  revision=trail["revision"])),
            }

        with self.launch() as fetch:
            iam = fetch("/api/incident")["state"]
            iam["draft"]["guardrail"] = "matrix"
            fetch("/api/save", iam)
            fetch("/api/recovery", dict(action="choose", value="r01", attempt=1, revision=0))
            draft = fetch("/api/trail")["draft"]
            draft["cause"] = "read"
            fetch("/api/trail", dict(action="save", draft=draft, attempt=1, revision=0))
            before = grade_all(fetch)

        # Only the disposable workspace is edited, and only while its server is stopped.
        folder = self.workspace / ".lab"
        with closing(sqlite3.connect(folder / "iam-001.incident.sqlite3")) as db, db:
            db.execute("UPDATE validation SET report='{'")
        for name, table, missing in (("s3-003", "runs", "history"), ("trail-001", "shifts", "report"),
                                     ("kms-001", "shifts", "report")):
            with closing(sqlite3.connect(folder / (name + ".local.sqlite3"))) as db, db:
                state = json.loads(db.execute(f"SELECT data FROM {table}").fetchone()[0])
                del state[missing]
                db.execute(f"UPDATE {table} SET data=?", (json.dumps(state),))

        with self.launch() as fetch:
            for item in fetch("/api/dashboard").values():
                self.assertTrue(item["recheck"])
                self.assertIsNone(item["score"])
            self.assertEqual(fetch("/api/incident")["state"]["draft"], iam["draft"])
            self.assertEqual(fetch("/api/recovery")["choice"], "r01")
            self.assertEqual(fetch("/api/trail")["draft"], draft)
            after = grade_all(fetch)
            for name, result in after.items():
                self.assertEqual(result["report"]["checks"], before[name]["report"]["checks"])
                self.assertEqual(result["revision"], before[name]["revision"] + 1)
        with self.launch() as fetch:
            for name, item in fetch("/api/dashboard").items():
                self.assertFalse(item["recheck"])
                self.assertEqual(item["score"], before[name]["report"]["score"])

    def check_failure(self, message, *args):
        result = subprocess.run([*self.web, *args], cwd=ROOT, env=self.env, capture_output=True,
                                encoding="utf-8", timeout=20)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertIn(message, result.stderr)

    def test_busy_port_identifies_the_setting_to_change(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            self.check_failure("omit --port", "--port", str(listener.getsockname()[1]))

    def test_unreadable_database_has_a_recovery_path_and_is_preserved(self):
        folder = self.workspace / ".lab"
        folder.mkdir(parents=True)
        database = folder / "trail-001.local.sqlite3"
        database.write_bytes(b"unreadable training database" * 15)
        before = database.read_bytes()
        self.check_failure("--workspace")
        self.assertEqual(database.read_bytes(), before)

    def test_workspace_path_is_a_file(self):
        self.workspace.write_text("keep", encoding="utf-8")
        self.check_failure("--workspace")
        self.assertEqual(self.workspace.read_text(encoding="utf-8"), "keep")

    def test_only_local_practice_suggests_switching_workspaces(self):
        with patch("incident.server.make_server", side_effect=sqlite3.OperationalError("unavailable")):
            for options in ({"demo": True}, {"aws": ("lab", "region")}, {"recovery_aws": ("lab", "region")}):
                with self.subTest(options=options), self.assertRaises(ValueError) as error:
                    serve(self.workspace, **options)
                self.assertNotIn("--workspace", str(error.exception))
                if not options.get("demo"):
                    self.assertIn("original folder", str(error.exception))

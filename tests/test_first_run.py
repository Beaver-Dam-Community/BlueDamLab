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
from incident.server import serve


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

    @contextmanager
    def launch(self, *, demo=False):
        command = [*self.cli, "demo"] if demo else self.web
        with subprocess.Popen(command, cwd=ROOT, env=self.env, stdout=subprocess.PIPE,
                              encoding="utf-8") as process, ThreadPoolExecutor(max_workers=1) as worker:
            try:
                line = worker.submit(process.stdout.readline).result(timeout=20).strip()
                self.assertRegex(line, r"^Open http://127\.0\.0\.1:[1-9][0-9]*/$")
                host = line.split("//", 1)[1].rstrip("/")

                def request(path, data=None):
                    with closing(HTTPConnection(host, timeout=10)) as conn:
                        if data is None:
                            conn.request("GET", path)
                        else:
                            headers = {"Content-Type": "application/json", "Origin": "http://" + host}
                            conn.request("POST", path, json.dumps(data), headers)
                        response = conn.getresponse()
                        self.assertEqual(response.status, 200, path)
                        body = response.read()
                        return json.loads(body) if path.startswith("/api/") else body

                html = request("/")
                self.assertEqual(b"data-demo=" in html, demo)
                for route in ("/iam-001", "/s3-003", "/trail-001"):
                    self.assertEqual(request(route), html)
                static = ROOT / "incident/static"
                for file in (static / "assets").iterdir():
                    self.assertEqual(request("/assets/" + file.name), file.read_bytes())
                dashboard = request("/api/dashboard")
                self.assertEqual(set(dashboard), {"iam", "s3", "trail"})
                self.assertTrue(all(item["mode"] == "local" for item in dashboard.values()))
                self.assertIsNone(request("/api/incident")["awsRegion"])
                self.assertEqual(request("/api/recovery")["mode"], "local")
                self.assertEqual(len(request("/api/trail")["baseline"]), 6)
                yield request
            finally:
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=10)

    def test_web_grade_survives_restart_and_stays_out_of_demo(self):
        with self.launch() as fetch:
            self.assertTrue(all(not item["edited"] for item in fetch("/api/dashboard").values()))
            shift = fetch("/api/trail")
            grade = fetch("/api/trail", dict(action="grade", attempt=1, revision=0, draft=shift["draft"]))
            self.assertEqual(len(grade["report"]["checks"]), 8)
            self.assertEqual(fetch("/api/dashboard")["trail"]["score"], grade["report"]["score"])
        with self.launch(demo=True) as fetch:
            self.assertTrue(all(not item["edited"] for item in fetch("/api/dashboard").values()))
            self.assertEqual(fetch("/api/trail")["history"], [])
        with self.launch() as fetch:
            self.assertEqual(fetch("/api/trail"), grade)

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

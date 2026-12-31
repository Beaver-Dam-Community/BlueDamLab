"""The presenter path must use real graders without touching saved practice."""
import io
import json
import socket
import threading
from contextlib import closing, redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import lab
from incident.recovery import Recovery
from incident.server import make_server


class DemoTest(unittest.TestCase):
    def test_demo_uses_a_fresh_folder_and_cleans_up_on_interrupt(self):
        roots = []

        def interrupt(server):
            roots.append(Path(server.store.db).parent)
            self.assertTrue(roots[-1].is_dir())
            self.assertIsNone(server.store.state()["report"])
            raise KeyboardInterrupt

        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()) as output:
            saved = Path(tmp) / ".lab"
            with patch("incident.server.ThreadingHTTPServer.serve_forever", interrupt):
                for _ in range(2):
                    self.assertEqual(lab.main(["demo"], workspace=saved), 0)
                    self.assertFalse(roots[-1].exists())
                    self.assertFalse(saved.exists())
            self.assertNotEqual(*roots)
            self.assertIn("Ctrl+C discards", output.getvalue())

    def test_named_demos_start_in_a_fresh_case_without_importing_or_persisting_answers(self):
        from incident.catalog import INCIDENT_IDS
        from incident.kms import Kms, blank, case_file
        roots = []

        def inspect(server):
            folder = Path(server.store.db).parent
            roots.append(folder)
            state = Kms(folder, initialize=False).state()
            self.assertEqual((state["seed"], state["revision"], state["history"]), (0, 0, []))
            self.assertEqual(state["draft"], blank(case_file(0)))
            raise KeyboardInterrupt

        with TemporaryDirectory() as tmp, patch("incident.server.ThreadingHTTPServer.serve_forever", inspect):
            saved = Path(tmp) / ".lab"
            for case in INCIDENT_IDS:
                with self.subTest(case=case), redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(lab.main(["demo", case, "--port", "0"], workspace=saved), 0)
                    lines = out.getvalue().splitlines()
                    self.assertRegex(lines[0], r"^Open http://127\.0\.0\.1:\d+/" + case + "$")
                    self.assertIn(case.upper() + " | Offline demo", lines[1])
                    self.assertIn("Ctrl+C discards", lines[1])
                    self.assertFalse(saved.exists())
                    self.assertFalse(roots[-1].exists())
        self.assertEqual(len(set(roots)), len(INCIDENT_IDS))

    def test_named_demos_reject_mixed_sources_and_unknown_incidents_before_starting(self):
        from incident.server import serve_demo
        with redirect_stderr(io.StringIO()), patch("incident.server.serve") as serve:
            for options in (["--check"], ["--worksheet"], ["--from-evidence", "a.json"],
                            ["--from-report", "b.zip"], ["--from-draft", "c.json"]):
                for args in (["kms-001", *options], [*options, "kms-001"]):
                    with self.subTest(args=args), self.assertRaises(SystemExit) as error:
                        lab.main(["demo", *args])
                    self.assertEqual(error.exception.code, 2)
            with self.assertRaises(SystemExit):
                lab.main(["demo", "unknown"])
            with self.assertRaisesRegex(ValueError, "one source"):
                serve_demo(incident="kms-001", worksheet=True)
            with self.assertRaisesRegex(ValueError, "local incident"):
                serve_demo(incident="unknown")
            serve.assert_not_called()

    def test_demo_refuses_persistent_and_aws_options(self):
        with TemporaryDirectory() as tmp, redirect_stderr(io.StringIO()):
            root = Path(tmp) / "practice"
            self.assertEqual(lab.main(["--workspace", str(root), "demo"]), 2)
            with self.assertRaises(SystemExit) as exc:
                lab.main(["demo", "--aws-console"])
            self.assertEqual(exc.exception.code, 2)
            for options in ({"aws": ("demo", "region")}, {"recovery_aws": ("demo", "region")}, {"console": True}):
                with self.assertRaisesRegex(ValueError, "offline only"):
                    make_server(root, demo=True, **options)
            self.assertFalse(root.exists())

    def test_worksheet_uses_eight_local_grades_and_cleans_up_on_interrupt(self):
        from incident.rehearsal import request_demo
        roots = []
        serve = ThreadingHTTPServer.serve_forever

        def inspect(server):
            roots.append(server.store.db.parent)
            worker = threading.Thread(target=serve, args=(server, 0.05), daemon=True)
            worker.start()
            try:
                request = request_demo(server.server_port)
                self.assertIn(b'data-worksheet="true"', request("/"))
                self.assertEqual(request("/handout"), request("/"))
                examples = request("/api/handout")
                self.assertEqual(set(examples), {"s3-003", "iam-001", "trail-001", "kms-001"})
                dashboard = request("/api/dashboard")
                for name, scenario, score in (("s3", "s3-003", 60), ("iam", "iam-001", 80),
                                              ("trail", "trail-001", 50), ("kms", "kms-001", 85)):
                    self.assertEqual(dashboard[name]["score"], score)
                    args = dict(scenario=scenario, attempt=1)
                    history = request("/api/history", args)
                    self.assertEqual([c["score"] for c in history["checks"]], [score, score])
                    sheet = history["worksheet"]
                    marker = f'data-worksheet-revision="{sheet["current"]}"'.encode()
                    self.assertIn(marker, request("/" + scenario))
                    self.assertNotIn(marker, request("/"))
                    self.assertEqual(sheet["score"], score)
                    self.assertEqual([sheet["current"], sheet["baseline"]],
                                     [c["revision"] for c in history["checks"]])
                    pair = request("/api/history", dict(args, baseline=sheet["baseline"], current=sheet["current"]))
                    self.assertEqual(pair["status"], "verified")
                    if scenario == "kms-001":
                        self.assertEqual([(r["name"], r["after"] - r["before"]) for r in pair["changes"]],
                                         [("Incremental restore", -15), ("Other record type", 15)])
                    else:
                        self.assertEqual(pair["changes"], [])
                    self.assertNotIn("worksheet", pair)
                    self.assertEqual(examples[scenario], {"card": sheet, "pair": pair})
                self.assertEqual(request("/api/dashboard"), dashboard)
                request("/api/restart", dict(attempt=1, revision=2, sameShift=True))
                history = request("/api/history", dict(scenario="iam-001", attempt=2))
                self.assertNotIn("worksheet", history)
                self.assertEqual(request("/api/handout"), examples)
                self.assertEqual(history["checks"], [])
            finally:
                server.shutdown()
                worker.join()
            raise KeyboardInterrupt

        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()) as output:
            practice = Path(tmp) / ".lab"
            with patch("incident.server.ThreadingHTTPServer.serve_forever", inspect):
                self.assertEqual(lab.main(["demo", "--worksheet"], workspace=practice), 0)
            self.assertFalse(practice.exists())
            self.assertIn("Offline worksheet", output.getvalue())
            self.assertFalse(roots[0].exists())

    def test_check_flags_a_handout_with_different_evidence_even_if_both_scores_match(self):
        from incident.rehearsal import check_worksheet, rehearsal_server

        with TemporaryDirectory() as tmp, rehearsal_server(Path(tmp), 0, worksheet=True) as request:
            def changed(path, body=None):
                result = request(path, body)
                if path == "/api/handout":
                    result["s3-003"]["card"]["rows"][0][-1] = "Unknown dock"
                return result

            with self.assertRaisesRegex(ValueError, "S3-003 handout and worksheet checks disagree"):
                check_worksheet(changed)
            check_worksheet(request)

    def test_rehearsal_refuses_an_incomplete_zip_of_demo_checks(self):
        from incident.rehearsal import check_demo_reports, rehearsal_server

        with TemporaryDirectory() as tmp, rehearsal_server(Path(tmp), 0, worksheet=True) as request:
            handout = request("/api/handout")
            with self.assertRaisesRegex(ValueError, "demo ZIP is incomplete"):
                check_demo_reports(lambda *_: b"PK", handout)
            handout["iam-001"]["pair"]["edits"] = []
            with self.assertRaisesRegex(ValueError, "IAM-001 reports in the demo ZIP disagree"):
                check_demo_reports(request, handout)

    def test_worksheet_accepts_only_a_fresh_offline_demo(self):
        with TemporaryDirectory() as tmp, redirect_stderr(io.StringIO()):
            root = Path(tmp)
            marker = root / "learner notes"
            marker.write_bytes(b"keep")
            for options in ({}, {"demo": True}, {"demo": True, "reopened": "iam-001"},
                            {"demo": True, "aws": ("profile", "region")}):
                with self.assertRaises(ValueError):
                    make_server(root, worksheet=True, **options)
                self.assertEqual(list(root.iterdir()), [marker])
                self.assertEqual(marker.read_bytes(), b"keep")
            self.assertEqual(lab.main(["--workspace", tmp, "demo", "--worksheet"]), 2)
            for option in (["--from-report", "unused.json"], ["--check"]):
                with self.assertRaises(SystemExit) as exc:
                    lab.main(["demo", "--worksheet", *option])
                self.assertEqual(exc.exception.code, 2)

    def test_resume_check_distinguishes_equal_scores_with_different_inputs(self):
        from incident.rehearsal import check_resumed_demo, check_worksheet, rehearsal_server
        from incident.reopen import open_snapshot

        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            first, second = folder / "worksheet", folder / "again"
            first.mkdir()
            second.mkdir()
            file = folder / "reports.zip"
            with rehearsal_server(first, 0, worksheet=True) as request:
                file.write_bytes(check_worksheet(request))
            scenarios = open_snapshot(second, file)
            with rehearsal_server(second, 0, reopened=scenarios) as request:
                def changed(path, body=None):
                    data = request(path, body)
                    if path == "/api/trail":
                        data["draft"]["prefix"] = data["target"] + "north/"
                    return data

                with self.assertRaisesRegex(ValueError, "latest graded answers"):
                    check_resumed_demo(changed)

    def test_check_rehearses_all_cases_then_releases_the_port_and_temporary_data(self):
        from incident.rehearsal import make_server as create
        roots = []

        def open_server(root, port, **options):
            phase = len(roots) % 3
            self.assertEqual(options, {"demo": True, "worksheet": phase == 1,
                                       "reopened": ("s3-003", "iam-001", "trail-001", "kms-001") if phase == 2 else None})
            roots.append(root)
            return create(root, port, **options)

        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()) as output:
            saved = Path(tmp) / ".lab"
            saved.mkdir()
            marker = saved / "s3-003.local.sqlite3"
            marker.write_bytes(b"existing practice")
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                port = str(listener.getsockname()[1])
            with patch("incident.rehearsal.make_server", open_server):
                for _ in range(2):
                    self.assertEqual(lab.main(["demo", "--check", "--port", port], workspace=saved), 0)
                    self.assertTrue(all(not path.exists() for path in roots))
                    self.assertEqual(list(saved.iterdir()), [marker])
                    self.assertEqual(marker.read_bytes(), b"existing practice")
            self.assertEqual(len(roots), 6)
            self.assertEqual(len(set(roots)), 6)
            for message in ("50 -> 60 -> 100 -> 80", "80 -> 100", "70 -> 100", "85 -> 100", "Four comparisons replayed",
                            "All four shifts repeated", "Worksheet pairs replayed", "Handout and interactive worksheet",
                            "All eight reports in the demo ZIP replayed", "Reopened all four latest repairs"):
                self.assertEqual(output.getvalue().count(message), 2)
            self.assertNotIn("Open http", output.getvalue())

    def test_repeat_requires_current_local_attempt_and_explicit_choice(self):
        with TemporaryDirectory() as tmp, make_server(Path(tmp)) as server:
            worker = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
            worker.start()
            host = f"127.0.0.1:{server.server_port}"

            def post(path, body, token, status):
                with closing(HTTPConnection(host, timeout=5)) as conn:
                    headers = {"Origin": "http://" + host, "Content-Type": "application/json"}
                    if token:
                        headers["X-Lab-Workspace"] = token
                    conn.request("POST", path, json.dumps(body), headers)
                    reply = conn.getresponse()
                    data = json.loads(reply.read())
                    self.assertEqual(reply.status, status, data.get("error"))
                    return data

            try:
                with closing(HTTPConnection(host, timeout=5)) as conn:
                    conn.request("GET", "/api/dashboard")
                    reply = conn.getresponse()
                    scope = reply.getheader("X-Lab-Workspace")
                    reply.read()
                for path, options in (("/api/restart", {}),
                                      ("/api/recovery", dict(action="restart", value="confirm")),
                                      ("/api/trail", dict(action="restart", draft=None))):
                    payload = dict(attempt=1, revision=0, sameShift=True, **options)
                    post(path, payload, None, 403)
                    post(path, payload, "other", 409)
                    post(path, dict(payload, revision=2), scope, 409)
                    for invalid in (1, "yes", None, False):
                        post(path, dict(payload, sameShift=invalid), scope, 400)
                    if options:
                        post(path, dict(payload, action="grade"), scope, 400)
                    else:
                        post("/api/validate", payload, scope, 400)
                    new = post(path, payload, scope, 200)
                    self.assertEqual((new["attempt"], new["revision"]), (2, 0))
                    post(path, payload, scope, 409)
            finally:
                server.shutdown()
                worker.join()

    def test_startup_rereads_the_page_if_the_build_changes_mid_snapshot(self):
        from incident.server import ui_snapshot
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            page, script = root / "index.html", root / "new.js"
            page.write_bytes(b'<script src="/old.js"></script>')
            script.write_bytes(b'new script')

            def publishing():
                yield page
                # The previous index has been read. Only the new assets
                # remain by the time the next directory entry is visited.
                page.write_bytes(b'<script src="/new.js"></script>')
                yield script

            with patch("incident.server.STATIC", root), patch.object(
                    Path, "rglob", side_effect=[publishing(), iter([page, script])]) as scan:
                files = ui_snapshot()
                self.assertEqual(scan.call_count, 2)
            self.assertIn(b"new.js", files["/index.html"][0])
            self.assertEqual(files["/new.js"][0], b"new script")

    def test_check_fails_before_grading_if_a_bundled_asset_is_missing(self):
        from incident.server import STATIC
        with TemporaryDirectory() as tmp, redirect_stderr(io.StringIO()) as error:
            folder = Path(tmp)
            (folder / "index.html").write_bytes((STATIC / "index.html").read_bytes())
            (folder / "mark.svg").write_bytes((STATIC / "mark.svg").read_bytes())
            with patch("incident.server.STATIC", folder), patch("incident.rehearsal.check_s3") as grade:
                self.assertEqual(lab.main(["demo", "--check"]), 2)
                grade.assert_not_called()
            self.assertIn("/assets/", error.getvalue())
            self.assertIn("Extract a complete", error.getvalue())

    def test_missing_font_only_blocks_the_strict_presenter_check(self):
        from incident.server import STATIC
        with TemporaryDirectory() as tmp, redirect_stderr(io.StringIO()) as error:
            root = Path(tmp)
            static = root / "static"
            (static / "assets").mkdir(parents=True)
            for source in STATIC.rglob("*"):
                if source.is_file() and source.suffix != ".woff2":
                    (static / source.relative_to(STATIC)).write_bytes(source.read_bytes())
            with patch("incident.server.STATIC", static):
                with make_server(root / "practice") as server:
                    self.assertIsNone(server.store.state()["report"])
                self.assertEqual(lab.main(["demo", "--check"]), 2)
            self.assertIn(".woff2", error.getvalue())
            self.assertIn("HTTP 404", error.getvalue())

    def test_check_stops_on_replay_mismatch_without_printing_success(self):
        with patch("incident.server.compare_downloads", return_value={"status": "mismatch"}), \
                redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as error:
            self.assertEqual(lab.main(["demo", "--check"]), 2)
            self.assertIn("S3-003 replay", error.getvalue())
            self.assertNotIn("Start a fresh walkthrough", output.getvalue())
            self.assertNotIn("[PASS] S3-003", output.getvalue())

    def test_rehearsal_rejects_disagreement_between_history_and_file_replay(self):
        from incident.history import review_history

        def changed(stores, data, **options):
            result = review_history(stores, data, **options)
            if "current" in data:
                result["dispatch"] = [True, False]
            return result

        with patch("incident.server.review_history", side_effect=changed), \
                redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as error:
            self.assertEqual(lab.main(["demo", "--check"]), 2)
            self.assertIn("history and downloaded reports disagree", error.getvalue())
            self.assertNotIn("[PASS] S3-003", output.getvalue())

    def test_check_rejects_persistent_workspaces_and_refuses_busy_ports(self):
        with TemporaryDirectory() as tmp, redirect_stderr(io.StringIO()) as error:
            saved = Path(tmp) / "practice"
            self.assertEqual(lab.main(["--workspace", str(saved), "demo", "--check"]), 2)
            self.assertFalse(saved.exists())
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                listener.listen()
                self.assertEqual(lab.main(["demo", "--check", "--port", str(listener.getsockname()[1])]), 2)
            self.assertIn("omit --port", error.getvalue())

    def test_first_demo_shift_and_standard_grade_progression(self):
        with TemporaryDirectory() as tmp:
            session = Recovery(Path(tmp), demo=True)
            original = session.view()
            self.assertEqual(original["mode"], "local")
            self.assertEqual(original["history"], [])
            self.assertEqual(original["revision"], 0)
            approved, wrong, latest = original["versions"]
            self.assertEqual(approved["content"], original["receipt"])
            self.assertEqual(approved["content"]["dock"], "East")
            self.assertEqual(wrong["content"], dict(original["receipt"], dock="West"))
            self.assertNotEqual(wrong["content"]["seal"], latest["content"]["seal"])
            event = next(e for e in original["events"] if e[-1] == wrong["ref"])
            self.assertGreater(event[1][:5], original["signed"])

            def act(action, value=""):
                view = session.view()
                return session.action(dict(action=action, value=value, attempt=view["attempt"],
                                           revision=view["revision"]))

            act("cite", event[0])
            act("choose", approved["ref"])
            self.assertEqual(act("grade")["report"]["score"], 50)
            act("copy", wrong["version"])
            self.assertEqual(act("grade")["report"]["score"], 60)
            act("copy", approved["version"])
            self.assertTrue(act("grade")["report"]["passed"])
            act("remove", wrong["version"])
            final = act("grade")
            self.assertEqual([h["score"] for h in final["history"]], [50, 60, 100, 80])
            self.assertEqual([c["name"] for c in final["report"]["checks"] if not c["passed"]],
                             ["Evidence intact"])
            self.assertEqual(Recovery(Path(tmp), demo=True).view()["history"], final["history"])

"""Exercise the same local-only KMS entry points that the browser guide uses."""

import json
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import lab
from incident.kms import Kms, blank, case_file, original_evidence
from incident.rehearsal import rehearsal_server


class KeyCommands(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory(prefix="KMS command ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def invoke(self, *args, code=0):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            result = lab.main(list(args), workspace=self.root)
        self.assertEqual(result, code, out.getvalue() + err.getvalue())
        return err.getvalue() if code == 2 else out.getvalue()

    def test_direct_route_refuses_aws_and_worksheet_flags_without_creating_databases(self):
        with patch("incident.server.serve") as serve:
            for option in (["--aws-console"], ["--aws-profile", "fictional"], ["--region", "test"]):
                self.assertIn("local only", self.invoke("web", "kms-001", *option, code=2))
            for flag in ("--all", "--classic", "--predict-first", "--edit-workspace"):
                self.assertIn("web kms-001", self.invoke("web", "kms-001", flag, code=2))
            serve.assert_not_called()
            self.assertFalse(list(self.root.iterdir()))
        with patch("incident.server.ThreadingHTTPServer.serve_forever", side_effect=KeyboardInterrupt):
            text = self.invoke("web", "kms-001")
            self.assertRegex(text, r"Open http://127\.0\.0\.1:\d+/kms-001")
            self.assertIn("Local practice", text)

    def test_downloaded_case_starts_at_the_briefing_without_importing_the_graded_plan(self):
        path = self.root / "case file # 4.json"
        demo_roots = []

        def inspect(server):
            folder = Path(server.store.db).parent
            demo_roots.append(folder)
            store = Kms(folder, initialize=False)
            state = store.state()
            self.assertEqual(state["history"], [])
            self.assertEqual(state["revision"], 0)
            self.assertIsNone(state["report"])
            self.assertEqual(state["draft"], blank(case_file(seed)))
            self.assertEqual(store.view(state)["caseFile"], case)
            raise KeyboardInterrupt

        for seed in (0, 4, 8, 2**31 - 1):
            with self.subTest(seed=seed):
                case = original_evidence(seed)
                content = json.dumps(case, sort_keys=True).encode("utf-8-sig")
                path.write_bytes(content)
                with patch("incident.server.ThreadingHTTPServer.serve_forever", inspect):
                    output = self.invoke("demo", "--from-evidence", str(path))
                self.assertRegex(output, r"Open http://127\.0\.0\.1:\d+/kms-001")
                self.assertIn("No answers or grades imported", output)
                self.assertFalse(demo_roots[-1].exists())
                self.assertEqual(path.read_bytes(), content)
                self.assertEqual(list(self.root.iterdir()), [path])
        self.assertIn("demo --from-evidence", self.invoke("review", str(path), code=2))

    def test_draft_reloads_only_the_ungraded_answers_in_a_separate_demo(self):
        path = self.root / "plan #2.json"
        seed = 8
        case = case_file(seed)
        plan = dict(blank(case), bridge=False, event="KR-105", grant="bridge")
        raw = json.dumps(dict(scenario="kms-001", seed=seed, draft=plan)).encode()
        path.write_bytes(raw)
        first = Kms(self.root, demo=True)
        untouched = first.db.read_bytes()
        temp = []

        def inspect(server):
            work = Path(server.store.db).parent
            temp.append(work)
            store = Kms(work, initialize=False)
            state = store.state()
            self.assertEqual(state["draft"], plan)
            self.assertEqual(state["seed"], seed)
            self.assertIsNone(state["report"])
            self.assertNotIn("batch", state)
            self.assertEqual(state["history"], [])
            self.assertFalse((work / ".lab").exists())
            check = store.action(dict(action="grade", attempt=1, revision=state["revision"], draft=plan))
            self.assertEqual((check["report"]["score"], check["batch"]), (85, 1))
            raise KeyboardInterrupt

        with patch("incident.server.ThreadingHTTPServer.serve_forever", inspect):
            result = self.invoke("demo", "--from-draft", str(path))
        self.assertIn("draft loaded without a grade", result)
        self.assertRegex(result, r"Open http://127\.0\.0\.1:\d+/kms-001")
        self.assertFalse(temp[0].exists())
        self.assertEqual(path.read_bytes(), raw)
        self.assertEqual(first.db.read_bytes(), untouched)
        self.assertIn("demo --from-draft", self.invoke("review", str(path), code=2))

    def test_bad_draft_never_creates_a_workspace_or_runs_a_grade(self):
        from incident.reopen import open_draft
        path = self.root / "draft.json"
        dest = self.root / "empty"
        dest.mkdir()
        plan = blank(case_file(0))
        data = dict(scenario="kms-001", seed=0, draft=plan)
        for record in (None, [], original_evidence(0), dict(data, report={}), dict(data, seed=True),
                       dict(data, scenario="trail-001"), dict(data, draft=dict(plan, bridge=1)),
                       dict(data, draft=dict(plan, event="KR-999")), dict(data, draft=dict(plan, grant="Seal")),
                       dict(data, action="grade"), dict(data, attempt=999), dict(data, draft=None)):
            path.write_text(json.dumps(record), encoding="utf-8")
            with self.assertRaises(ValueError):
                open_draft(dest, path)
            self.assertFalse(list(dest.iterdir()))

    def test_a_new_case_does_not_trust_edited_or_incomplete_files(self):
        from incident.reopen import open_evidence
        from incident.server import serve_demo
        case = original_evidence(4)
        edited = original_evidence(4)
        edited["receipts"][0]["outcome"] = "Denied"
        altered = original_evidence(4)
        altered["originalGrants"][1]["active"] = 0  # Not the JSON boolean false.
        path = self.root / "trial.json"
        for pending in (edited, altered, dict(case, seed=True), dict(case, seed=8),
                        dict(case, draft={}), dict(case, receipts=case["receipts"][1:]),
                        {k: v for k, v in case.items() if k != "seed"}, {}, [], None):
            path.write_text(json.dumps(pending), encoding="utf-8")
            with patch("incident.server.serve") as start:
                self.invoke("demo", "--from-evidence", str(path), code=2)
                start.assert_not_called()
        path.write_bytes(b" " * 65537)
        self.assertIn("64 KiB", self.invoke("demo", "--from-evidence", str(path), code=2))
        path.write_text(json.dumps(case), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "one source"):
            serve_demo(evidence=path, worksheet=True)
        with self.assertRaisesRegex(ValueError, "empty"):
            open_evidence(self.root, path)
        self.assertEqual(list(self.root.iterdir()), [path])

    def test_recover_graded_copies_without_overwriting_and_replay_after_server_close(self):
        with rehearsal_server(self.root, 0, worksheet=True) as request:
            state = request("/api/kms")
            self.assertEqual(state["revision"], 2)
            self.assertEqual(state["report"]["score"], 85)
            saved = request("/api/kms", dict(action="grade", attempt=1, revision=2,
                                             draft=dict(state["draft"], match="subset")))
            self.assertEqual(saved["report"]["score"], 100)
            progress = request("/api/dashboard")["kms"]
            self.assertEqual(progress["score"], 100)
            self.assertNotIn("draft", progress)
            self.assertNotIn("alias", progress)
        original = Kms(self.root, initialize=False).db.read_bytes()
        listing = json.loads(self.invoke("reports", "kms-001", "--json"))
        self.assertEqual([r["score"] for r in listing["checks"]], [100, 85, 85])
        files = []
        for revision in range(1, 4):
            output = self.root / f"Check {revision}.json"
            command = ["reports", "kms-001", "--attempt", "1", "--revision", str(revision),
                       "--output", str(output)]
            self.invoke(*command)
            content = output.read_bytes()
            self.assertIn("already exists", self.invoke(*command, code=2))
            self.assertEqual(content, output.read_bytes())
            self.assertIn("Saved grade matches", self.invoke("review", str(output), "--compare",
                                                             code=int(revision != 3)))
            files.append(str(output))
        explanation = self.invoke("review", files[1], "--compare", code=1)
        self.assertIn("Recovery · Equals · Desk=Dispatch, Kind=backup", explanation)
        self.assertIn("Incremental restore (Part=3) · Denied", explanation)
        self.assertIn("Incorrect context (missing Part=3) · Context mismatch", explanation)
        equal = self.invoke("review", files[1], "--against", files[0], code=1)
        self.assertIn("85/100 -> 85/100", equal)
        self.assertIn("Incremental restore", equal)
        self.assertIn("Other record type", equal)
        fixed = json.loads(self.invoke("review", files[2], "--against", files[1], "--json"))
        self.assertTrue(fixed["passed"])
        self.assertEqual(fixed["keyUsage"][0]["after"], "Opened")
        edited = json.loads(Path(files[2]).read_bytes())
        edited["report"]["results"][0]["outcome"] = "Denied"
        path = self.root / "altered.json"
        path.write_text(json.dumps(edited), encoding="utf-8")
        self.assertIn("results", self.invoke("review", str(path), "--compare", code=3))
        self.assertEqual(original, Kms(self.root, initialize=False).db.read_bytes())

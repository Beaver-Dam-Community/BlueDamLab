import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import lab


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.parent = Path(temporary.name).resolve()  # Windows TEMP may use a short alias such as RUNNER~1.
        self.course = self.parent / "practice space"
        self.default = self.parent / "unused"

    def invoke(self, *arguments):
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            code = lab.main(["--workspace", str(self.course), *arguments], workspace=self.default)
        return code, stream.getvalue()

    def test_history_lists_only_the_selected_exercises_saved_settings_without_grading_them(self):
        code, output = self.invoke("history", "s3-001", "--json")
        self.assertEqual((code, json.loads(output)), (0, {"scenario": "s3-001", "snapshots": []}))
        self.assertFalse(self.course.exists())
        self.invoke("start", "s3-001")
        backup = Path(self.invoke("save", "s3-001")[1].strip())
        older = backup.with_name("attempt-earlier.json")
        older.write_text("{", encoding="utf-16")
        os.utime(older, (1_600_000_000, 1_600_000_000))
        (backup.parent / "private-notes.json").write_text("{}", encoding="utf-8")
        self.invoke("start", "ami-001")
        self.invoke("save", "ami-001")
        rows = json.loads(self.invoke("history", "s3-001", "--json")[1])["snapshots"]
        self.assertEqual([r["file"] for r in rows], [backup.name, older.name])
        self.assertEqual(rows[1]["bytes"], len(older.read_bytes()))
        self.assertEqual(rows[1]["modified_utc"], "2020-09-13T12:26:40+00:00")
        self.assertEqual(Path(rows[1]["path"]), older)
        self.assertIn(str(backup), self.invoke("history", "s3-001")[1])

    def test_history_can_include_separate_archived_attempts_with_the_same_filename(self):
        self.invoke("start", "ami-001")
        self.invoke("archive", "ami-001")
        for _ in range(2):
            self.invoke("start", "s3-001")
            self.invoke("save", "s3-001")
            self.invoke("archive", "s3-001")
        self.assertEqual(json.loads(self.invoke("history", "s3-001", "--json")[1])["snapshots"], [])
        rows = json.loads(self.invoke("history", "s3-001", "--archives", "--json")[1])["snapshots"]
        self.assertEqual(len(rows), 4)
        self.assertEqual(sum(row["file"] == "settings.json" for row in rows), 2)
        self.assertEqual(len({row["archive"] for row in rows}), 2)
        for row in rows:
            self.assertTrue(row["archive"].startswith("s3-001-"))
            self.assertEqual(Path(row["path"]), self.course / ".lab/archives" / row["archive"] / row["file"])
            self.assertTrue(Path(row["path"]).is_file())
        self.assertFalse((self.course / ".lab/s3-001").exists())

    def test_archive_keeps_all_work_and_allows_a_new_attempt(self):
        self.assertEqual(self.invoke("start", "s3-001")[0], 0)
        self.assertEqual(self.invoke("start", "ami-001")[0], 0)
        root = self.course / ".lab"
        active = root / "s3-001"
        neighbor = root / "ami-001/settings.json"
        neighbor_before = neighbor.read_bytes()
        settings = active / "settings.json"
        starter = settings.read_bytes()
        policy = json.loads(starter)
        policy["staff"][0]["folder"] = "notices"
        settings.write_text(json.dumps(policy), encoding="utf-8")
        solution = settings.read_bytes()
        self.assertEqual(self.invoke("reset", "s3-001")[0], 0)
        settings.write_bytes(b"unfinished edit")
        (active / "notes.txt").write_bytes(b"my explanation")

        code, message = self.invoke("archive", "s3-001")
        self.assertEqual(code, 0)
        saved, = (root / "archives").iterdir()
        self.assertIn(str(saved), message)
        self.assertFalse(active.exists())
        self.assertEqual((saved / "settings.json").read_bytes(), b"unfinished edit")
        self.assertEqual((saved / "notes.txt").read_bytes(), b"my explanation")
        backup, = saved.glob("attempt-*.json")
        self.assertEqual(backup.read_bytes(), solution)
        self.assertEqual(self.invoke("grade", "s3-001", "--settings", str(backup))[0], 0)
        self.assertEqual(self.invoke("archive", "s3-001")[0], 0)
        self.assertEqual(list((root / "archives").iterdir()), [saved])
        self.assertIn("s3-001 | not started", self.invoke("status", "--all")[1])
        self.assertEqual(neighbor.read_bytes(), neighbor_before)
        self.assertEqual(self.invoke("start", "s3-001")[0], 0)
        self.assertEqual(settings.read_bytes(), starter)
        self.assertFalse(self.default.exists())

    def test_unused_workspace_and_unrelated_folders_are_preserved(self):
        self.assertEqual(self.invoke("archive", "s3-001")[0], 0)
        self.assertFalse(self.course.exists())
        existing = self.course / ".lab/s3-001"
        existing.mkdir(parents=True)
        (existing / "notes.txt").write_bytes(b"unrelated notes")
        self.assertEqual(self.invoke("archive", "s3-001")[0], 2)
        self.assertEqual((existing / "notes.txt").read_bytes(), b"unrelated notes")
        self.assertFalse((self.course / ".lab/archives").exists())

    def test_progress_lists_only_restorable_archives_and_keeps_active_status(self):
        for _ in range(2):
            self.assertEqual(self.invoke("start", "s3-001")[0], 0)
            self.assertEqual(self.invoke("archive", "s3-001")[0], 0)
        archive_root = self.course / ".lab/archives"
        actual = sorted(path.name for path in archive_root.iterdir())
        (archive_root / ("s3-001-20261001T010000Z-" + "a" * 32)).mkdir()
        unrelated = archive_root / "s3-001-not-an-archive"
        unrelated.mkdir()
        (unrelated / "settings.json").write_bytes(b"{}")
        def row():
            code, body = self.invoke("status", "--all", "--json")
            self.assertEqual(code, 0)
            return next(r for r in json.loads(body)["scenarios"] if r["scenario"] == "s3-001")
        self.assertEqual(row(), {"scenario": "s3-001", "status": "not_started", "archives": actual})
        self.assertIn("2 archived attempts", self.invoke("status", "--all")[1])
        page = self.invoke("status", "--all", "--html")[1]
        self.assertIn("No active attempt · 2 archived attempts", page)
        for name in actual:
            self.assertIn(f"python lab.py restore s3-001 {name}", page)
        self.assertEqual(self.invoke("restore", "s3-001", actual[1])[0], 0)
        self.assertEqual(row()["status"], "in_progress")
        self.assertEqual(row()["archives"], actual[:1])

    def test_start_from_download_preserves_its_bytes_and_existing_work(self):
        source = self.parent / "downloaded settings.json"
        source.write_text('{"staff":[],"batch":[]}', encoding="utf-16")
        code, message = self.invoke("start", "s3-001", "--settings", str(source))
        self.assertEqual(code, 0)
        self.assertIn("Started from downloaded settings.json", message)
        settings = self.course / ".lab/s3-001/settings.json"
        original = source.read_bytes()
        self.assertEqual(settings.read_bytes(), original)
        self.assertEqual(self.invoke("grade", "s3-001")[0], 1)
        source.write_bytes((lab.discover()["s3-001"] / "starter.json").read_bytes())
        self.assertEqual(self.invoke("start", "s3-001", "--settings", str(source))[0], 2)
        self.assertEqual(settings.read_bytes(), original)
        self.invoke("archive", "s3-001")
        self.assertEqual(self.invoke("start", "s3-001", "--settings", str(source))[0], 0)
        self.assertEqual(settings.read_bytes(), source.read_bytes())
        archive, = (self.course / ".lab/archives").iterdir()
        self.assertEqual((archive / "settings.json").read_bytes(), original)

    def test_invalid_download_does_not_create_an_attempt_or_workspace(self):
        source = self.parent / "download.json"
        for data in (None, b"{", b'{"staff":[]}', b'{"staff":[],"staff":[],"batch":[]}'):
            if data is not None:
                source.write_bytes(data)
            with self.subTest(data=data):
                self.assertEqual(self.invoke("start", "s3-001", "--settings", str(source))[0], 2)
                self.assertFalse(self.course.exists())

    def test_restore_resumes_the_only_archive_with_all_its_files(self):
        self.invoke("start", "s3-001")
        self.invoke("start", "ami-001")
        root = self.course / ".lab"
        active = root / "s3-001"
        neighboring = (root / "ami-001/settings.json").read_bytes()
        code, original = self.invoke("save", "s3-001")
        self.assertEqual(code, 0)
        settings = active / "settings.json"
        policy = json.loads(settings.read_bytes())
        policy["staff"][0]["folder"] = "notices"
        settings.write_text(json.dumps(policy), encoding="utf-8")
        (active / "review").mkdir()
        (active / "review/notes.txt").write_bytes(b"next steps")
        contents = {p.relative_to(active): p.read_bytes() for p in active.rglob("*") if p.is_file()}
        self.assertEqual(self.invoke("archive", "s3-001")[0], 0)
        self.assertEqual(self.invoke("restore", "s3-001")[0], 0)
        self.assertEqual({p.relative_to(active): p.read_bytes() for p in active.rglob("*") if p.is_file()}, contents)
        self.assertEqual(self.invoke("grade", "s3-001", "--compare-to", original.strip())[0], 0)
        self.assertIn("s3-001 | passed", self.invoke("status", "--all")[1])
        self.assertFalse(list((root / "archives").iterdir()))
        self.assertEqual((root / "ami-001/settings.json").read_bytes(), neighboring)

    def test_restore_selects_among_archives_and_preserves_an_active_attempt(self):
        root = self.course / ".lab"
        self.assertEqual(self.invoke("restore", "s3-001")[0], 2)
        self.assertFalse(root.exists())
        for content in (b"first unfinished edit", b"second unfinished edit"):
            self.invoke("start", "s3-001")
            (root / "s3-001/settings.json").write_bytes(content)
            self.invoke("archive", "s3-001")
        first, second = sorted((root / "archives").iterdir(), key=lambda p: (p / "settings.json").read_bytes())
        code, choices = self.invoke("restore", "s3-001")
        self.assertEqual(code, 2)
        self.assertIn(first.name, choices)
        self.assertIn(second.name, choices)
        self.assertFalse((root / "s3-001").exists())
        self.assertEqual(self.invoke("restore", "s3-001", str(self.parent))[0], 2)
        self.assertEqual(self.invoke("restore", "ami-001", str(first))[0], 2)
        self.assertEqual(self.invoke("restore", "s3-001", second.name)[0], 0)
        self.assertEqual(self.invoke("restore", "s3-001", str(first))[0], 2)
        self.assertEqual((root / "s3-001/settings.json").read_bytes(), b"second unfinished edit")
        self.assertEqual((first / "settings.json").read_bytes(), b"first unfinished edit")
        self.invoke("archive", "s3-001")
        self.assertEqual(self.invoke("restore", "s3-001", str(first))[0], 0)
        self.assertEqual((root / "s3-001/settings.json").read_bytes(), b"first unfinished edit")

    def test_comparison_with_saved_attempt_identifies_a_regression_at_the_same_score(self):
        self.assertEqual(self.invoke("start", "s3-001")[0], 0)
        settings = self.course / ".lab/s3-001/settings.json"
        old = self.parent / "earlier attempt.json"
        old.write_bytes(settings.read_bytes())
        policy = json.loads(settings.read_bytes())
        policy["staff"] = []
        settings.write_text(json.dumps(policy), encoding="utf-8")
        before = (old.read_bytes(), settings.read_bytes())
        code, text = self.invoke("grade", "s3-001", "--compare-to", str(old), "--json")
        self.assertEqual(code, 1)
        report = json.loads(text)
        self.assertEqual((report["baseline"], report["baseline_file"]), ("saved", old.name))
        self.assertEqual(report["summary"]["passed"], 2)
        self.assertEqual([(c["saved"]["status"], c["status"]) for c in report["checks"]],
                         [("failed", "passed"), ("passed", "failed"), ("passed", "passed")])
        self.assertTrue(all("starter" not in c for c in report["checks"]))
        code, text = self.invoke("grade", "s3-001", "--compare-to", str(old))
        self.assertIn("Compared with: earlier attempt.json", text)
        self.assertIn("Saved: allow [PASS] -> current: deny [FAIL]", text)
        self.assertEqual((old.read_bytes(), settings.read_bytes()), before)
        old.write_text("unfinished", encoding="utf-8")
        code, text = self.invoke("grade", "s3-001", "--compare-to", str(old), "--json")
        self.assertEqual(code, 2)
        self.assertIn("Cannot compare with earlier attempt.json", json.loads(text)["message"])
        self.assertEqual(settings.read_bytes(), before[1])

    def test_save_prints_a_reusable_path_and_preserves_unfinished_edits(self):
        self.assertEqual(self.invoke("save", "s3-001")[0], 2)
        self.assertFalse(self.course.exists())
        self.assertEqual(self.invoke("start", "s3-001")[0], 0)
        settings = self.course / ".lab/s3-001/settings.json"
        first_code, first_path = self.invoke("save", "s3-001")
        self.assertEqual(first_code, 0)
        saved = Path(first_path.strip())
        self.assertEqual(saved.parent, settings.parent)
        original = settings.read_bytes()
        self.assertEqual(saved.read_bytes(), original)
        settings.write_bytes(b'{"unfinished":')
        code, second_path = self.invoke("save", "s3-001")
        self.assertEqual(code, 0)
        self.assertNotEqual(saved, Path(second_path.strip()))
        self.assertEqual(settings.read_bytes(), Path(second_path.strip()).read_bytes())
        self.assertEqual(saved.read_bytes(), original)
        self.assertEqual(self.invoke("grade", "s3-001", "--settings", str(saved))[0], 1)
        self.assertEqual(self.invoke("archive", "s3-001")[0], 0)
        archived, = (self.course / ".lab/archives").iterdir()
        self.assertEqual((archived / saved.name).read_bytes(), original)
        self.assertEqual((archived / Path(second_path.strip()).name).read_bytes(), b'{"unfinished":')

    def test_archive_stays_within_the_selected_workspace(self):
        root = self.course / ".lab"
        root.mkdir(parents=True)
        outside = self.parent / "external folder"
        outside.mkdir()
        (outside / "settings.json").write_bytes(b"external attempt")
        symlink = root / "s3-001"
        try:
            symlink.symlink_to(outside, target_is_directory=True)
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                self.skipTest("Directory symlinks require Windows developer mode or a privileged account.")
            raise
        self.assertEqual(self.invoke("archive", "s3-001")[0], 2)
        self.assertEqual((outside / "settings.json").read_bytes(), b"external attempt")
        symlink.unlink()
        self.assertEqual(self.invoke("start", "s3-001")[0], 0)
        (root / "archives").symlink_to(outside, target_is_directory=True)
        self.assertEqual(self.invoke("archive", "s3-001")[0], 2)
        self.assertTrue((root / "s3-001/settings.json").is_file())
        self.assertEqual(list(outside.iterdir()), [outside / "settings.json"])

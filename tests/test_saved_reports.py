"""Read-only recovery of previously graded offline submissions."""

import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path

import lab
from incident.catalog import local_store
from incident.history import recover_checks
from incident.worksheet import prepare_worksheet


class SavedReports(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="BlueDamLab saved # ")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.root = self.folder / ".lab"
        self.root.mkdir()
        self.pairs = prepare_worksheet(self.root)

    def call(self, *command, code=0):
        output = io.StringIO()
        with redirect_stdout(output):
            status = lab.main(["--workspace", str(self.folder), *map(str, command), "--json"])
        self.assertEqual(status, code, output.getvalue())
        return json.loads(output.getvalue())

    def test_list_and_replay_both_equal_scores_without_changing_saved_progress(self):
        before = {p: p.read_bytes() for p in self.root.iterdir() if p.is_file()}
        for name, result in self.pairs.items():
            with self.subTest(name=name):
                listing = self.call("reports", name)
                card = result["card"]
                self.assertEqual(listing["scenario"], name)
                self.assertEqual(listing["skipped"], 0)
                self.assertEqual([r["revision"] for r in listing["checks"]], [card["current"], card["baseline"]])
                for row in listing["checks"]:
                    self.assertEqual(set(row), {"attempt", "revision", "score", "checked"})
                    self.assertEqual(row["score"], card["score"])
                    path = self.folder / f'{name} {row["revision"]}.json'
                    export = self.call("reports", name, "--attempt", 1, "--revision", row["revision"], "--output", path)
                    self.assertEqual(export["score"], card["score"])
                    record = json.loads(path.read_bytes())
                    self.assertEqual(record["replayCopy"]["checked"], row["checked"])
                    self.assertEqual(record["scenario"], name)
                    self.call("review", path, "--compare", code=1)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.iterdir() if p.is_file()})

    def test_damaged_drafts_do_not_prevent_reading_earlier_checks(self):
        for name, table in [("iam-001", "attempt"), ("s3-003", "runs"), ("trail-001", "shifts"),
                            ("kms-001", "shifts")]:
            store = local_store(self.root, name)
            with self.subTest(name=name), closing(sqlite3.connect(store.db)) as db, db:
                if name == "iam-001":
                    db.execute("UPDATE attempt SET draft='{'")
                else:
                    data = json.loads(db.execute(f"SELECT data FROM {table}").fetchone()[0])
                    data.update({"copies": [77]} if name == "s3-003" else {"draft": None})
                    db.execute(f"UPDATE {table} SET data=?", (json.dumps(data),))
            original = store.db.read_bytes()
            listing = self.call("reports", name)
            self.assertEqual(listing["skipped"], 1)
            card = self.pairs[name]["card"]
            self.assertEqual([r["revision"] for r in listing["checks"]], [card["baseline"]])
            path = self.folder / (name + ".json")
            self.call("reports", name, "--attempt", 1, "--revision", card["current"], "--output", path, code=2)
            self.assertFalse(path.exists())
            self.call("reports", name, "--attempt", 1, "--revision", card["baseline"], "--output", path)
            self.call("review", path, "--compare", code=1)
            self.assertEqual(original, store.db.read_bytes())

    def test_an_unreadable_new_attempt_leaves_earlier_attempts_accessible(self):
        store = local_store(self.root, "s3-003")
        store.action(dict(action="restart", attempt=1, revision=6, value="confirm"))
        with closing(sqlite3.connect(store.db)) as db, db:
            self.assertEqual(db.execute("UPDATE runs SET data='{' WHERE id=2").rowcount, 1)
        all_checks = self.call("reports", "s3-003")
        self.assertEqual(all_checks["unavailable"], [2])
        first = self.call("reports", "s3-003", "--attempt", 1)
        self.assertEqual(first["unavailable"], [])
        self.assertEqual(first["checks"], all_checks["checks"])
        self.assertEqual(len(first["checks"]), 2)
        self.call("reports", "s3-003", "--attempt", 3, code=2)
        self.assertEqual(self.call("reports", "s3-003", "--attempt", 2)["checks"], [])

    def test_exclude_aws_and_changed_details_even_when_the_saved_total_matches(self):
        with closing(sqlite3.connect(local_store(self.root, "iam-001").db)) as db, db:
            db.execute("""INSERT INTO aws_check(attempt,revision,phase,stack,region)
                VALUES(1,2,'complete','fixture','fixture')""")
        self.assertEqual([r["revision"] for r in self.call("reports", "iam-001")["checks"]], [1])
        for name in ("s3-003", "trail-001", "kms-001"):
            number = self.pairs[name]["card"]["baseline"]
            with closing(sqlite3.connect(local_store(self.root, name).db)) as db, db:
                row = db.execute("SELECT data FROM local_reports WHERE revision=?", (number,)).fetchone()
                record = json.loads(row[0])
                record["report"]["checks"][0]["detail"] = "Different explanation"
                db.execute("UPDATE local_reports SET data=? WHERE revision=?", (json.dumps(record), number))
            listing = self.call("reports", name)
            self.assertEqual(listing["skipped"], 1)
            self.assertEqual(len(listing["checks"]), 1)
            self.assertNotEqual(listing["checks"][0]["revision"], number)
            path = self.folder / "not-verified.json"
            self.call("reports", name, "--attempt", 1, "--revision", number, "--output", path, code=2)
            self.assertFalse(path.exists())

    def test_the_list_suggests_an_excluded_filename_and_the_copy_stays_out_of_source_archives(self):
        from tools.package_release import check_source_reports, excluded
        from zipfile import ZipFile

        for name in self.pairs:
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(lab.main(["--workspace", str(self.folder), "reports", name]), 0)
            options = output.getvalue().split("result, add ")[1].splitlines()[0].split()
            path = self.folder / options[-1]
            self.assertTrue(excluded(Path(path.name)))
            self.call("reports", name, *options[:-1], path)
            archive = io.BytesIO()
            with ZipFile(archive, "w") as writer:
                writer.write(path, "notes/renamed.json")
            with ZipFile(archive) as reader, self.assertRaisesRegex(SystemExit, "renamed.json"):
                check_source_reports(reader)

    def test_explicit_position_and_new_json_path_required(self):
        path = self.folder / "new.json"
        for options in [("--attempt", 0), ("--attempt", 2**53), ("--attempt", 1, "--revision", 1),
                        ("--revision", 1, "--output", path), ("--attempt", 1, "--output", path),
                        ("--attempt", 1, "--revision", 0, "--output", path),
                        ("--attempt", 1, "--revision", 2**53, "--output", path),
                        ("--attempt", 1, "--revision", 1, "--output", path.with_suffix(".txt"))]:
            self.call("reports", "iam-001", *options, code=2)
        self.assertFalse(path.exists())
        self.assertFalse(path.with_suffix(".txt").exists())
        with self.assertRaises(ValueError):
            recover_checks(local_store(self.root, "iam-001"), "iam-001", revision=1)
        path.write_bytes(b"Keep")
        self.call("reports", "iam-001", "--attempt", 1, "--revision", 1, "--output", path, code=2)
        self.assertEqual(path.read_bytes(), b"Keep")

    def test_no_initialization_or_repair_for_missing_or_unreadable_database(self):
        self.folder /= "unused"
        self.call("reports", "s3-003", code=2)
        self.assertFalse(self.folder.exists())
        self.folder = self.folder.parent
        path = local_store(self.root, "s3-003").db
        path.write_bytes(b"Unrecognized format")
        failure = self.call("reports", "s3-003", code=2)
        self.assertIn("original workspace", failure["message"])
        self.assertEqual(path.read_bytes(), b"Unrecognized format")

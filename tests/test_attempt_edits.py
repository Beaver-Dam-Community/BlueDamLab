import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import attempt_files
import lab
from attempt_files import AttemptChanged, revision, save_draft


class AttemptEditTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name).resolve()  # Windows TEMP may use a short alias such as RUNNER~1.
        self.folder = lab.discover()["s3-001"]
        self.active = self.workspace / "s3-001/settings.json"
        self.active.parent.mkdir()
        self.original = (self.folder / "starter.json").read_text(encoding="utf-8")
        self.active.write_bytes(self.original.encode("utf-16"))
        self.opened = revision(self.active.read_bytes())
        self.edit = json.dumps({"staff": [], "batch": []})

    def save(self, draft, opened):
        return save_draft(self.folder, self.workspace, draft, opened, lab.evaluate)

    def test_resubmitting_normalized_browser_text_preserves_the_original_encoding(self):
        original = self.active.read_bytes()
        result, _ = self.save(self.original.replace("\n", "\r\n"), self.opened)
        self.assertEqual(result, self.opened)
        self.assertEqual(self.active.read_bytes(), original)
        self.assertEqual(list(self.active.parent.glob("attempt-*.json")), [])

    def test_an_external_save_between_the_initial_read_and_backup_is_recovered(self):
        rename = Path.rename
        external = b"concurrent editor draft"
        def concurrent(path, dest):
            if path == self.active:
                path.write_bytes(external)
            return rename(path, dest)
        with patch.object(Path, "rename", concurrent), self.assertRaises(AttemptChanged):
            self.save(self.edit, self.opened)
        self.assertEqual(self.active.read_bytes(), external)

    def test_an_intervening_new_file_and_previous_attempt_both_survive(self):
        publish = attempt_files.publish_new_file
        original = self.active.read_bytes()
        def concurrent(staged, destination):
            if staged.parent.name.startswith(".edit-"):
                destination.write_bytes(b"new external attempt")
            return publish(staged, destination)
        with patch.object(attempt_files, "publish_new_file", side_effect=concurrent), self.assertRaises(AttemptChanged):
            self.save(self.edit, self.opened)
        self.assertEqual(self.active.read_bytes(), b"new external attempt")
        backup, = self.active.parent.glob("attempt-*.json")
        self.assertEqual(backup.read_bytes(), original)

    def test_failed_publication_restores_the_exact_previous_file(self):
        publish = attempt_files.publish_new_file
        original = self.active.read_bytes()
        def unavailable(staged, destination):
            if staged.parent.name.startswith(".edit-"):
                raise OSError("write unavailable")
            return publish(staged, destination)
        with patch.object(attempt_files, "publish_new_file", side_effect=unavailable), self.assertRaises(OSError):
            self.save(self.edit, self.opened)
        self.assertEqual(self.active.read_bytes(), original)

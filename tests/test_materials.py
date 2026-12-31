"""Offline checks for the original teaching files, independent of user practice."""

import json
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from incident.demo_reports import GUIDE
from tools.check_materials import check_materials, expected_download


def markers(kind, count=3):
    # Only the printed markers inspected by the build check. The browser
    # capture tests generate the real PDFs for each presenter archive.
    title = f"BlueDamLab worksheet - {kind.capitalize()}"
    return (f"%PDF-1.4\n/Title ({title})\n/Type /Pages\n" + "/Type /Page\n" * count + "%%EOF\n").encode()


class TeachingFiles(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="BlueDamLab teaching files ")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.questions = self.folder / "BlueDamLab-questions.pdf"
        self.questions.write_bytes(markers("questions"))
        self.answers = self.folder / "BlueDamLab-answers.pdf"
        self.answers.write_bytes(markers("answers"))
        self.reports = self.folder / "BlueDamLab-demo-reports.zip"
        self.reports.write_bytes(expected_download())

    def test_worksheet_matches_after_the_clock_changes(self):
        before = {path: path.read_bytes() for path in self.folder.iterdir()}
        with patch("incident.recovery.timestamp", return_value="2030-02-12T01:02:03+00:00"):
            check_materials(self.folder)
        self.assertEqual(before, {path: path.read_bytes() for path in self.folder.iterdir()})

    def test_detect_swapped_missing_extra_and_truncated_pages(self):
        for data in [markers("answers"), markers("questions", 2), markers("questions", 4),
                     markers("questions")[:-12]]:
            with self.subTest(size=len(data)), self.assertRaisesRegex(ValueError, "questions.pdf"):
                self.questions.write_bytes(data)
                check_materials(self.folder)

    def test_mismatched_guide_or_added_private_text_is_not_a_presenter_capture(self):
        original = self.reports.read_bytes()
        with ZipFile(BytesIO(original)) as archive:
            files = {name: archive.read(name) for name in archive.namelist()}
        name = next(name for name in files if name.endswith(".json"))
        report = json.loads(files[name])
        for changed in [{GUIDE: files[GUIDE].replace(b"Keep this folder", b"Keep your folder")},
                        {name: json.dumps(dict(report, private_note="unrelated answers")).encode()}]:
            with ZipFile(self.reports, "w") as archive:
                for key, data in {**files, **changed}.items():
                    archive.writestr(key, data)
            with self.assertRaisesRegex(ValueError, "differ") as error:
                check_materials(self.folder)
            self.assertNotIn("unrelated answers", str(error.exception))

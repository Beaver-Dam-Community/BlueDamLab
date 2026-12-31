"""Offline checks for the files that ship in a BlueDamLab source download."""

import json
from io import BytesIO
from pathlib import Path
import re
import subprocess
import sys
import unittest
import zipfile
from tempfile import TemporaryDirectory
from unittest.mock import patch
import xml.etree.ElementTree as ET

from lab import ROOT, VERSION
from tools import package_release


class ReleaseContents(unittest.TestCase):
    def test_local_snapshot_cannot_be_mistaken_for_the_versioned_archive(self):
        commit, tree, staged = "a" * 40, "b" * 40, "c" * 40
        with patch.object(package_release, "git", return_value=f"{commit} {tree}\n".encode()):
            self.assertEqual(package_release.archive_target(tree, VERSION, snapshot=True),
                             ("BlueDamLab-local-aaaaaaaaaaaa", commit))
            self.assertEqual(package_release.archive_target(staged, VERSION, snapshot=True),
                             ("BlueDamLab-local-tree-cccccccccccc", staged))
            self.assertEqual(package_release.archive_target(tree, VERSION, snapshot=False),
                             (f"BlueDamLab-{VERSION}", tree))

    def test_archive_rejects_private_sidecars_and_local_outputs_even_if_force_added(self):
        for name in ("tmp/.LaB/note.txt", "incident/.bluedamlab-ui-abc/assets/temp.js",
                     "traces/Playwright-Report/index.html", ".AWS/other",
                     "data/recovery.SQLITE3", "trail.sqlite3-shm", "attempt.SQLite3-WAL", "file.sqlite3-journal",
                     "iam.sqlite3.bak", "iam-001.incident.lock", "s3-003.local.lock", "local/credentials",
                     "S3003-ROLES.JSON", "IAM001-ACCESS.json", "tls.P12", "client.pfx", "copy.ZIP.sha256",
                     "p/terraform.tfstate.backup", "p/old.TFPLAN", "p/local.auto.tfvars.json", ".ENV.local"):
            with self.subTest(path=name):
                self.assertTrue(package_release.excluded(Path(name)))
        for name in ("incident/store.py", "tests/test_release.py", "LICENSE", "web/package-lock.json",
                     "docs/demo-comparisons.html", "docs/releases/v0.1.0-alpha.md", "config/variables.tf"):
            self.assertFalse(package_release.excluded(Path(name)), name)

    def test_packager_checks_paths_before_starting_any_archive(self):
        names = [b"CHANGELOG.md", b"notes/run.SQLITE3-wal"]
        entries = b"".join(b"100644 blob " + b"0" * 40 + b"\t" + name + b"\0" for name in names)
        with patch.object(sys, "argv", ["package_release.py", "--snapshot"]), \
                patch.object(package_release, "git", side_effect=[b"", b"1" * 40, entries]) as calls:
            with self.assertRaisesRegex(SystemExit, "run.SQLITE3-wal"):
                package_release.main()
        self.assertEqual(calls.call_count, 3)
        self.assertEqual(calls.call_args.args[0], "ls-tree")

    def test_learner_downloads_are_excluded_even_when_staged(self):
        for name in ("BlueDamLab-demo-guide (1).txt", "BlueDamLab-demo-reports-123.zip.part",
                     "bluedamlab-progress-20261230T111111Z (1).html",
                     "iam-001-local-report-a1-r8-score80.json", "iam-001-report (1).json",
                     "iam-001-incident.md", "iam-001-settings.json", "IAM-001-DRAFT.JSON",
                     "iam-001-local-replay-a1-r3-score80 (1).json", "s3-003-local-replay-a1-r6-score80.json",
                     "trail-001-local-replay-a1-r2-score100.json",
                     "s3-003-local-NL-3017-a1-g4-20261230T111111Z-score80.json", "s3-003-aws-test-closed.html",
                     "trail-001-local-report-a1-g1-score70.json", "trail-001-local-journal-a1-g2.jsonl",
                     "trail-001-draft-a2-g0.json", "trail-001-interrupted-a2 (1).json",
                     "kms-001-local-replay-a1-r2-score85.json", "kms-001-local-report-a1-g3-score100.json",
                     "kms-001-local-evidence-dispatch-a1.json", "kms-001-interrupted-a2 (1).json", "kms-001-draft-a2-g0.json"):
            self.assertTrue(package_release.learner_export(Path("examples") / name), name)
        for name in ("docs/iam-001.md", "docs/s3-003.md", "docs/trail-001.md", "docs/kms-001.md", "incident/review.py"):
            self.assertFalse(package_release.learner_export(Path(name)), name)

    def test_archive_review_identifies_renamed_learner_json_without_echoing_answers(self):
        def inspect(data):
            output = BytesIO()
            with zipfile.ZipFile(output, "w") as archive:
                archive.writestr("project/notes/other name.JSON", json.dumps(data).encode("utf-8-sig"))
            with zipfile.ZipFile(output) as archive:
                package_release.check_source_reports(archive)

        for fields in (dict(scenario="s3-003", mode="local", report={}),
                       dict(scenario="s3-003", mode="aws", report=None, cleanup={}),
                       dict(scenario="iam-001", attempt=4, draft={}, report=None),
                       dict(scenario="trail-001", mode="local", report={}),
                       dict(scenario="trail-001", seed=0, draft={}),
                       dict(scenario="kms-001", schema="bluedamlab.kms.evidence.v1"),
                       dict(scenario="kms-001", seed=0, draft={}),
                       dict(scenario="kms-001", mode="local", report={}),
                       dict(scenario="iam-001", seed=0, draft={}),
                       dict(scenario="s3-003", action="copy", attempt=1, revision=0)):
            with self.subTest(fields=fields), self.assertRaises(SystemExit) as error:
                inspect(dict(fields, note="private response"))
            self.assertIn("notes/other name.JSON", str(error.exception))
            self.assertNotIn("private response", str(error.exception))
        for data in (None, [], {}, {"scenario": "s3-003", "title": "Example"}, {"draft": {}}):
            inspect(data)

    def test_presenter_kit_contains_only_source_and_selected_teaching_materials(self):
        with TemporaryDirectory(prefix="BlueDamLab kit ") as tmp:
            root = Path(tmp) / "BlueDamLab-local-aaaaaaaaaaaa"
            guide = root / "dist" / "guide"
            (root / "tools").mkdir(parents=True)
            guide.mkdir(parents=True)
            page = (ROOT / "tools" / "presenter.html").read_text(encoding="utf-8")
            (root / "tools" / "presenter.html").write_text(page, encoding="utf-8")
            source = root.with_suffix(".zip")
            links = re.findall(r'(?:src|href)="([^"]+)"', page)
            self.assertTrue(links)
            archived = {"lab.py"}
            for link in links:
                path = link.split("#")[0]
                if path.startswith("materials/"):
                    self.assertIn(path.removeprefix("materials/"), package_release.HANDOUTS)
                    continue
                self.assertTrue(path.startswith("BlueDamLab/"), link)
                relative = path.removeprefix("BlueDamLab/")
                self.assertTrue((ROOT / relative).is_file(), link)
                archived.add(relative)
            with zipfile.ZipFile(source, "w") as output:
                for name in archived:
                    output.writestr(root.name + "/" + name, "tracked")
            for name in package_release.HANDOUTS:
                (guide / name).write_bytes(b"captured")
            (root / "lab.py").write_text("modified", encoding="utf-8")
            (root / "practice.sqlite3").write_bytes(b"private")
            (guide / "other-notes.txt").write_bytes(b"private")
            kit = package_release.presenter_archive(source, root, guide)
            with zipfile.ZipFile(kit) as bundle:
                first = kit.stem + "/"
                names = set(bundle.namelist())
                self.assertEqual(names, {first + "Start here.html"} |
                                 {first + "materials/" + name for name in package_release.HANDOUTS} |
                                 {first + "BlueDamLab/" + name for name in archived})
                self.assertEqual(bundle.read(first + "BlueDamLab/lab.py"), b"tracked")
                self.assertIn(b"Offline snapshot aaaaaaaaaaaa", bundle.read(first + "Start here.html"))

    def test_presenter_check_requires_a_fresh_card_from_the_archived_start_page(self):
        with TemporaryDirectory(prefix="BlueDamLab print ") as tmp:
            root = Path(tmp) / "source"
            kit = Path(tmp) / "BlueDamLab-presenter-aaaaaaaaaaaa.zip"
            with zipfile.ZipFile(kit, "w") as archive:
                archive.writestr(kit.stem + "/Start here.html", "archived page")
            saved = kit.read_bytes()
            with patch.object(package_release.shutil, "which", return_value="node"), \
                    patch.object(package_release.subprocess, "run") as command:
                with self.assertRaisesRegex(SystemExit, "PDF was not created"):
                    package_release.check_presenter(kit, root)
                args = command.call_args.args[0]
                self.assertEqual(args[:2], ["node", "check-presenter.mjs"])
                self.assertEqual(Path(args[2]).read_text(encoding="utf8"), "archived page")
                self.assertEqual(Path(args[3]), kit.with_suffix(".pdf"))
                self.assertEqual(command.call_args.kwargs["cwd"], root / "web")
                self.assertEqual(saved, kit.read_bytes())

    def test_versions_and_notices(self):
        cli = subprocess.check_output([sys.executable, "-E", "-S", "lab.py", "--version"], cwd=ROOT)
        self.assertEqual(cli.decode().strip(), f"BlueDamLab {VERSION}")
        package = json.loads((ROOT / "web/package.json").read_text(encoding="utf-8"))
        lock = json.loads((ROOT / "web/package-lock.json").read_text(encoding="utf-8"))
        for item in (package, lock, lock["packages"][""]):
            self.assertEqual(item["version"], VERSION)
        self.assertEqual(package["license"], "Apache-2.0")
        self.assertIn("Apache License", (ROOT / "LICENSE").read_text(encoding="utf-8"))
        notices = (ROOT / "web/THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
        for name in [*package["dependencies"], "scheduler"]:
            number = lock["packages"][f"node_modules/{name}"]["version"]
            self.assertIn(f"{name} {number}", notices)
        for file in ("README.md", "CHANGELOG.md", f"docs/releases/v{VERSION}.md"):
            self.assertIn(f"v{VERSION}", (ROOT / file).read_text(encoding="utf-8"))

    def test_document_links_and_artwork(self):
        # Public entry points use repository-relative inline Markdown links.
        pages = [ROOT / name for name in ("README.md", "REFERENCE.md", "CONTRIBUTING.md", "CHANGELOG.md")]
        pages.extend((ROOT / "docs").rglob("*.md"))
        for page in pages:
            content = page.read_text(encoding="utf-8")
            for link in re.findall(r"\]\(([^()\s]+)\)", content):
                if "://" in link or link.startswith("mailto:"):
                    continue
                path, _, anchor = link.partition("#")
                target = (page.parent / path).resolve() if path else page
                with self.subTest(page=page.name, link=link):
                    self.assertTrue(target.is_relative_to(ROOT) and target.exists(), link)
                    if anchor and target.suffix == ".md":
                        text = target.read_text(encoding="utf-8")
                        headings = re.findall(r"^#+ +(.+)$", text, re.M)
                        ids = [re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings]
                        self.assertIn(anchor, ids)
        for art in ("docs/architecture.svg", "docs/brand/bluedamlab.svg", "web/public/mark.svg"):
            self.assertTrue(ET.parse(ROOT / art).getroot().tag.endswith("}svg"))
        for name in ("dashboard", "iam-changes", "s3-debrief", "trail-replay", "kms-grants", "worksheet"):
            image = ROOT / "docs/screenshots" / f"{name}.png"
            body = image.read_bytes()
            with self.subTest(screenshot=name):
                self.assertEqual(body[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(body[12:16], b"IHDR")
                self.assertTrue(body.endswith(b"\0\0\0\0IEND\xaeB\x60\x82"))

    def test_documentation_capture_tools_are_in_the_source_package(self):
        web = ROOT / "web"
        scripts = json.loads((web / "package.json").read_text(encoding="utf-8"))["scripts"]
        for name in ("guide", "check:bundle", "build"):
            sources = re.findall(r"\bnode ([\w.-]+\.mjs)\b", scripts[name])
            self.assertTrue(sources, name)
            for file in sources:
                self.assertTrue((web / file).is_file(), file)
        for name in ("tests/guide.ts", "bundle-files.mjs", "bundle.test.mjs", "check-presenter.mjs"):
            self.assertTrue((web / name).is_file(), name)

    def test_bundled_assets(self):
        folder = ROOT / "incident/static"
        self.assertEqual((folder / "mark.svg").read_bytes(), (ROOT / "web/public/mark.svg").read_bytes())
        html = (folder / "index.html").read_text(encoding="utf-8")
        files = set(re.findall(r'(?:src|href)="/(assets/[^"]+)"', html))
        self.assertEqual({Path(name).suffix for name in files}, {".js", ".css"})
        for name in list(files):
            if name.endswith(".css"):
                css = (folder / name).read_text(encoding="utf-8")
                files.update(re.findall(r'url\(["\x27]?/(assets/[\w.-]+\.woff2)', css))
        bundled = {item.relative_to(folder).as_posix() for item in (folder / "assets").iterdir() if item.is_file()}
        self.assertEqual(bundled, files)

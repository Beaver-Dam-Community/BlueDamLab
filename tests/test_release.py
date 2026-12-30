"""Offline checks for the files that ship in a BlueDamLab source download."""

import json
from pathlib import Path
import re
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

from lab import ROOT, VERSION


class ReleaseContents(unittest.TestCase):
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
        pages = [ROOT / name for name in ("README.md", "CONTRIBUTING.md", "CHANGELOG.md")]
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
        for name in ("dashboard", "iam-changes", "s3-debrief", "trail-replay"):
            image = ROOT / "docs/screenshots" / f"{name}.png"
            self.assertEqual(image.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")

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

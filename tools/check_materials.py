"""Check the handouts and original six reports in a captured BlueDamLab kit."""

import argparse
from io import BytesIO
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from incident.catalog import local_store
from incident.demo_reports import GUIDE, MAX_BYTES, demo_reports
from incident.demo_review import review_bundle
from incident.review import comparable
from incident.worksheet import prepare_worksheet
from lab_json import canonical


def check_pdf(folder, kind):
    # These markers describe Chromium's print output from web/tests/guide.ts.
    # This is a build check, not a general PDF parser or visual review.
    path = folder / f"BlueDamLab-{kind}.pdf"
    data = path.read_bytes()
    title = f"BlueDamLab worksheet - {kind.capitalize()}"
    if not data.startswith(b"%PDF-") or not data.rstrip().endswith(b"%%EOF"):
        raise ValueError(f"Incomplete PDF. Regenerate {path.name}.")
    if not re.search(rb"/Title\s*\(" + re.escape(title.encode("ascii")) + rb"\)", data):
        raise ValueError(f"Unexpected document title. Check the questions and answers in {path.name}.")
    if len(re.findall(rb"/Type\s*/Page\b", data)) != 3:
        raise ValueError(f"Expected three printed pages in {path.name}.")


def expected_download():
    """Rebuild the six unmodified checks with this copy of the local grader."""
    with TemporaryDirectory(prefix="BlueDamLab teaching check ") as temp:
        root = Path(temp)
        examples = prepare_worksheet(root)
        stores = {case: local_store(root, case) for case in examples}
        positions = {case: [1, example["card"]["current"]] for case, example in examples.items()}
        return demo_reports(stores, positions)


def submission(data):
    record = json.loads(data)
    # The capture and this check happen at different times. Keep the original
    # evidence times, every submitted answer and all scoring details.
    record["report"] = comparable(record["scenario"], record["report"])
    record["replayCopy"].pop("checked")
    return canonical(record)


def check_reports(folder):
    with (folder / "BlueDamLab-demo-reports.zip").open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    result = review_bundle(raw)
    if result["status"] != "verified" or result["total"] != 6:
        raise ValueError("Expected six verified reports from a fresh worksheet.")
    with ZipFile(BytesIO(raw)) as saved, ZipFile(BytesIO(expected_download())) as original:
        if set(saved.namelist()) != set(original.namelist()) or saved.read(GUIDE) != original.read(GUIDE):
            raise ValueError("The ZIP and guide differ from a fresh worksheet.")
        for name in original.namelist():
            if name != GUIDE and submission(saved.read(name)) != submission(original.read(name)):
                raise ValueError(f"{name} differs from the original worksheet answers.")


def check_materials(folder):
    for kind in ("questions", "answers"):
        check_pdf(folder, kind)
    check_reports(folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Path to the extracted materials folder")
    args = parser.parse_args()
    try:
        check_materials(args.folder)
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.exit(1, f"Could not verify the teaching files. {exc}\n")
    print("[PASS] Questions and answers have distinct titles and three pages each.")
    print("[PASS] All six saved answers and grades match a fresh worksheet.")
    print("Check the printed layout and keep the answers separate from participant copies.")


if __name__ == "__main__":
    main()

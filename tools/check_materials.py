"""Check the handouts and original reports in a captured BlueDamLab kit."""

import argparse
from io import BytesIO
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from incident.catalog import INCIDENT_IDS, local_store
from incident.demo_reports import GUIDE, MAX_BYTES, demo_reports
from incident.demo_review import review_bundle
from incident.kms import original_evidence
from incident.review import comparable
from incident.worksheet import prepare_worksheet
from lab_json import canonical, decode_json


# Fixed workshop desks exercise three different starting permissions.
KMS_SHIFTS = {"Dispatch": 0, "Claims": 4, "Returns": 8}


def check_pdf(path, title, pages):
    # These markers describe Chromium's print output from web/tests/guide.ts.
    # This is a build check, not a general PDF parser or visual review.
    data = path.read_bytes()
    if not data.startswith(b"%PDF-") or not data.rstrip().endswith(b"%%EOF"):
        raise ValueError(f"Incomplete PDF. Regenerate {path.name}.")
    if not re.search(rb"/Title\s*\(" + re.escape(title.encode("ascii")) + rb"\)", data):
        raise ValueError(f"Unexpected document title. Check {path.name}.")
    if len(re.findall(rb"/Type\s*/Page\b", data)) != pages:
        raise ValueError(f"Expected {pages} printed page(s) in {path.name}.")


def expected_download():
    """Rebuild the unmodified checks with this copy of the local grader."""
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
    if result["status"] != "verified" or result["total"] != 2 * len(INCIDENT_IDS):
        raise ValueError(f"Expected {2 * len(INCIDENT_IDS)} verified reports from a fresh worksheet.")
    with ZipFile(BytesIO(raw)) as saved, ZipFile(BytesIO(expected_download())) as original:
        if set(saved.namelist()) != set(original.namelist()) or saved.read(GUIDE) != original.read(GUIDE):
            raise ValueError("The ZIP and guide differ from a fresh worksheet.")
        for name in original.namelist():
            if name != GUIDE and submission(saved.read(name)) != submission(original.read(name)):
                raise ValueError(f"{name} differs from the original worksheet answers.")


def check_materials(folder):
    for kind in ("questions", "answers"):
        check_pdf(folder / f"BlueDamLab-{kind}.pdf", f"BlueDamLab worksheet - {kind.capitalize()}", len(INCIDENT_IDS))
    check_reports(folder)
    for desk, seed in KMS_SHIFTS.items():
        check_pdf(folder / f"KMS-001-{desk}.pdf", f"BlueDamLab KMS-001 - {desk}", 1)
        path = folder / f"KMS-001-{desk}.json"
        with path.open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536 or canonical(decode_json(raw, path.name)) != canonical(original_evidence(seed)):
            raise ValueError(f"{path.name} differs from the original case. Regenerate the teaching files.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Path to the extracted materials folder")
    args = parser.parse_args()
    try:
        check_materials(args.folder)
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.exit(1, f"Could not verify the teaching files. {exc}\n")
    print(f"[PASS] Questions and answers have distinct titles and {len(INCIDENT_IDS)} pages each.")
    print(f"[PASS] All {2 * len(INCIDENT_IDS)} saved answers and grades match a fresh worksheet.")
    print("[PASS] Three KMS investigation sheets have matching original cases and no submitted answers in JSON.")
    print("Check the printed layout and keep the answers separate from participant copies.")


if __name__ == "__main__":
    main()

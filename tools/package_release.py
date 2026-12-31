"""Build and smoke-test a source ZIP from the reviewed Git index, without publishing."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def archive_target(tree, version, *, snapshot):
    if not snapshot:
        return f"BlueDamLab-{version}", tree
    # Use the commit timestamp for repeatable archives of a clean checkout.
    # Never label staged changes with an unrelated commit ID.
    commit, committed_tree = git("show", "-s", "--format=%H %T", "HEAD").decode().split()
    if tree == committed_tree:
        return f"BlueDamLab-local-{commit[:12]}", commit
    return f"BlueDamLab-local-tree-{tree[:12]}", tree


def learner_export(path):
    """Recognize browser downloads even in subdirectories or with duplicate suffixes."""
    name = path.name.casefold()
    return (name.startswith(("bluedamlab-progress-", "bluedamlab-demo-guide", "bluedamlab-demo-reports-",
                             "s3-003-aws-", "s3-003-local-", "iam-001-report", "iam-001-local-",
                             "iam-001-settings", "iam-001-draft", "iam-001-incident",
                             "trail-001-local-", "trail-001-draft-", "kms-001-local-", "kms-001-draft-"))
            or "-interrupted-a" in name and name.endswith(".json"))


def excluded(path):
    """Account for sidecar files and mixed-case names on a shared Windows checkout."""
    parts = {part.casefold() for part in path.parts}
    name = path.name.casefold()
    return (path.is_absolute() or ".." in parts
            or bool(parts & {".lab", ".aws", ".venv", "venv", "dist", "node_modules", ".terraform",
                             "__pycache__", "playwright-report", "test-results"})
            or any(part.startswith(".bluedamlab-ui-") for part in parts)
            or name.startswith(".env")
            or name in {"credentials", "s3003-roles.json", "iam001-access.json"}
            or name.endswith((".pem", ".key", ".p12", ".pfx", ".sqlite3", ".tfstate", ".tfvars",
                              ".tfvars.json", ".tfplan", ".zip", ".zip.sha256", ".log", ".pyc",
                              ".incident.lock"))
            or name.startswith("s3-003.") and name.endswith(".lock")
            or any(marker in name for marker in (".sqlite3-", ".sqlite3.", ".tfstate."))
            or learner_export(path))


def check_source_reports(archive):
    """Check the actual archived JSON, including custom report filenames."""
    for entry in archive.infolist():
        if not entry.filename.casefold().endswith(".json"):
            continue
        try:
            with archive.open(entry) as stream:
                data = json.load(stream)
        except (ValueError, RecursionError):
            # A malformed fragment cannot be identified by the export schema.
            continue
        if not isinstance(data, dict) or data.get("scenario") not in ("iam-001", "s3-003", "trail-001", "kms-001"):
            continue
        if ("report" in data and ("attempt" in data or "mode" in data)
                or data.get("schema") == "bluedamlab.kms.evidence.v1"
                or "draft" in data and "seed" in data
                or {"action", "attempt", "revision"} <= data.keys()):
            sys.exit(f"Review learner data in source archive: {entry.filename}")


HANDOUTS = ("BlueDamLab-questions.pdf", "BlueDamLab-answers.pdf", "BlueDamLab-demo-reports.zip") + tuple(
    f"KMS-001-{desk}.{suffix}" for desk in ("Dispatch", "Claims", "Returns") for suffix in ("pdf", "json")
)


def capture_guide(root):
    """Run the documented browser journeys inside the freshly extracted source tree."""
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        sys.exit("Install Node.js and npm, then follow the offline presenter setup in docs/releasing.md.")
    env = dict(os.environ, npm_config_offline="true", npm_config_audit="false",
               npm_config_fund="false", npm_config_update_notifier="false")
    web = root / "web"
    for args in (["ci", "--offline", "--ignore-scripts"], ["run", "guide"]):
        try:
            subprocess.run([npm, *args], cwd=web, env=env, check=True, timeout=360)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            sys.exit(f"Presenter capture failed. Check the npm cache and Chromium setup in docs/releasing.md. {exc}")
    guides = list((root / "dist").glob("BlueDamLab-guide-*"))
    if len(guides) != 1:
        sys.exit("Expected exactly one fresh guide folder.")
    return guides[0]


def presenter_archive(source, root, guide):
    """Use only the reviewed source archive and freshly captured teaching files."""
    label = root.name.removeprefix("BlueDamLab-local-")
    kit = source.with_name(f"BlueDamLab-presenter-{label}.zip")
    folder = kit.stem + "/"
    page = (root / "tools" / "presenter.html").read_text(encoding="utf-8")
    with zipfile.ZipFile(kit, "x", compression=zipfile.ZIP_DEFLATED) as target:
        target.writestr(folder + "Start here.html", page.replace("{{build}}", label))
        for name in HANDOUTS:
            path = guide / name
            if not path.is_file() or path.is_symlink() or not path.stat().st_size:
                sys.exit(f"Missing presenter file {name}.")
            target.write(path, folder + "materials/" + name)
        # The extracted project now contains test output and dependencies.
        # Include the original archive entries, never the working directory.
        with zipfile.ZipFile(source) as original:
            for item in original.infolist():
                if not item.is_dir():
                    name = item.filename.removeprefix(root.name + "/")
                    target.writestr(folder + "BlueDamLab/" + name, original.read(item))
    with zipfile.ZipFile(kit) as archive:
        bad = archive.testzip()
        if bad:
            sys.exit(f"Damaged presenter entry {bad}.")
    return kit


def check_presenter(kit, root):
    """Render only the packaged start page, including its links and print styles."""
    node = shutil.which("node")
    if not node:
        sys.exit("Install Node.js to check the offline presenter kit.")
    with zipfile.ZipFile(kit) as archive:
        archive.extractall(kit.parent)
    entry = kit.parent / kit.stem / "Start here.html"
    card = kit.with_suffix(".pdf")
    try:
        subprocess.run([node, "check-presenter.mjs", str(entry), str(card)],
                       cwd=root / "web", check=True, timeout=120)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        sys.exit("Presenter check failed. Review the start page and Chromium setup in docs/releasing.md.")
    if not card.is_file() or card.is_symlink() or not card.stat().st_size:
        sys.exit("The one-page presenter PDF was not created.")
    return card


def publish_local(archive, output):
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksum = archive.with_name(archive.name + ".sha256")
    checksum.write_bytes(f"{digest}  {archive.name}\n".encode("ascii"))
    for artifact in (archive, checksum):
        artifact.replace(output / artifact.name)
        print("Created", artifact.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--snapshot", action="store_true",
                      help="Label a local rehearsal ZIP with the commit or staged tree ID. Keep versioned files intact.")
    mode.add_argument("--presenter", action="store_true",
                      help="Build a local snapshot, offline presenter kit and one-page presenter PDF.")
    args = parser.parse_args()
    if git("diff", "--name-only"):
        sys.exit("Review unstaged changes before packaging. The archive uses the Git index.")
    tree = git("write-tree").decode().strip()
    # Reject private workspaces and local artifacts even when force-added.
    paths = git("ls-tree", "-r", "-z", tree).split(b"\0")
    for entry in filter(None, paths):
        info, raw = entry.split(b"\t", 1)
        path = Path(raw.decode())
        if not info.startswith(b"100") or excluded(path):
            sys.exit(f"Review excluded file in index: {path}")

    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output, prefix="First run ") as tmp:
        temp = Path(tmp)
        version = json.loads(git("show", f"{tree}:web/package.json"))["version"]
        if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?", version):
            sys.exit("Unexpected package version.")
        name, source = archive_target(tree, version, snapshot=args.snapshot or args.presenter)
        archive = temp / f"{name}.zip"
        git("archive", "--format=zip", f"--prefix={name}/", f"--output={archive}", source)
        with zipfile.ZipFile(archive) as package:
            bad = package.testzip()
            if bad:
                sys.exit(f"Damaged entry: {bad}")
            check_source_reports(package)
            package.extractall(temp)
        root = temp / name
        # No virtual environment dependencies or site packages in the learner path.
        python = [sys.executable, "-E", "-S", "-B"]
        for suite in ("test_release.py", "test_first_run.py", "test_incident_commands.py",
                      "test_demo.py", "test_demo_reports.py", "test_audit_incident.py", "test_kms*.py",
                      "test_interrupted.py", "test_local_history.py", "test_reopen.py", "test_review.py",
                      "test_saved_reports.py", "test_materials.py", "test_*_contribution.py"):
            subprocess.run([*python, "-m", "unittest", "discover", "-s", "tests", "-p", suite],
                           cwd=root, check=True)
        subprocess.run([*python, "lab.py", "verify"], cwd=root, check=True)
        if args.presenter:
            kit = presenter_archive(archive, root, capture_guide(root))
            card = check_presenter(kit, root)
            publish_local(kit, output)
            publish_local(card, output)
        publish_local(archive, output)


if __name__ == "__main__":
    main()

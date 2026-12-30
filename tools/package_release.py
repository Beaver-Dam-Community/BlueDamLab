"""Build and smoke-test a source ZIP from the reviewed Git index, without publishing."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def main():
    if git("diff", "--name-only"):
        sys.exit("Review unstaged changes before packaging. The archive uses the Git index.")
    tree = git("write-tree").decode().strip()
    # Reject private workspaces and local artifacts even when force-added.
    paths = git("ls-tree", "-r", "-z", tree).split(b"\0")
    for entry in filter(None, paths):
        info, raw = entry.split(b"\t", 1)
        path = Path(raw.decode())
        if (not info.startswith(b"100") or path.is_absolute() or ".." in path.parts
                or set(path.parts) & {".lab", ".aws", ".venv", "dist", "node_modules", ".terraform", "__pycache__"}
                or path.suffix in {".pem", ".key", ".sqlite3", ".tfstate", ".tfvars", ".zip", ".log", ".pyc"}
                or path.match("*-interrupted-a*.json")
                or path.name.startswith((".env", "s3-003-aws-", "s3-003-local-", "iam-001-report", "iam-001-draft",
                                         "trail-001-local-", "trail-001-draft-"))
                or path.name in {"s3003-roles.json", "iam001-access.json"}):
            sys.exit(f"Review excluded file in index: {path}")

    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output, prefix="First run ") as tmp:
        temp = Path(tmp)
        version = json.loads(git("show", f"{tree}:web/package.json"))["version"]
        if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?", version):
            sys.exit("Unexpected package version.")
        name = f"BlueDamLab-{version}"
        archive = temp / f"{name}.zip"
        git("archive", "--format=zip", f"--prefix={name}/", f"--output={archive}", tree)
        with zipfile.ZipFile(archive) as package:
            bad = package.testzip()
            if bad:
                sys.exit(f"Damaged entry: {bad}")
            package.extractall(temp)
        root = temp / name
        # No virtual environment dependencies or site packages in the learner path.
        python = [sys.executable, "-E", "-S", "-B"]
        for suite in ("test_release.py", "test_first_run.py", "test_demo.py", "test_audit_incident.py",
                      "test_interrupted.py", "test_review.py"):
            subprocess.run([*python, "-m", "unittest", "discover", "-s", "tests", "-p", suite],
                           cwd=root, check=True)
        subprocess.run([*python, "lab.py", "verify"], cwd=root, check=True)
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        checksum = temp / (archive.name + ".sha256")
        checksum.write_bytes(f"{digest}  {archive.name}\n".encode("ascii"))
        for artifact in (archive, checksum):
            artifact.replace(output / artifact.name)
            print("Created", artifact.name)


if __name__ == "__main__":
    main()

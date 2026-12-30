"""Publish local practice files and preserve intervening editor changes."""

import errno
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple


class AttemptChanged(ValueError):
    """The active settings no longer match the version that a learner opened."""


class SavedSettings(NamedTuple):
    path: Path
    modified_ns: int
    size: int
    archive: str = ""

    @property
    def selection(self):
        return f"{self.archive}/{self.path.name}" if self.archive else self.path.name

    @property
    def modified_utc(self):
        return datetime.fromtimestamp(self.modified_ns // 1_000_000_000, timezone.utc).isoformat()


def contains_attempt(folder: Path) -> bool:
    return (folder / "settings.json").is_file() or any(p.is_file() for p in folder.glob("attempt-*.json"))


def archived_attempts(archives: Path, scenarios) -> dict:
    found = {}
    if archives.is_symlink() or not archives.is_dir() or archives.resolve() != archives:
        return found
    pattern = re.compile(r"(.+)-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{32}")
    for path in sorted(archives.glob("*")):
        match = pattern.fullmatch(path.name)
        if (match and match[1] in scenarios and not path.is_symlink() and path.is_dir()
                and path.resolve() == path and contains_attempt(path)):
            found.setdefault(match[1], []).append(path)
    return found


def folder_settings(folder, *, archived=False):
    if folder.resolve() != folder or not folder.is_dir():
        return []
    entries = []
    files = list(folder.glob("attempt-*.json"))
    if archived:
        files.append(folder / "settings.json")
    for path in files:
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISREG(info.st_mode) and path.resolve() == path:
            entries.append(SavedSettings(path, info.st_mtime_ns, info.st_size, folder.name if archived else ""))
    return entries


def saved_settings(workspace, scenario, *, include_archives=False):
    root = workspace.parent.resolve() / workspace.name
    entries = folder_settings(root / scenario)
    if include_archives:
        for folder in archived_attempts(root / "archives", {scenario}).get(scenario, ()):
            entries.extend(folder_settings(folder, archived=True))
    return sorted(entries, key=lambda item: (-item.modified_ns, item.selection))


def revision(data):
    return hashlib.sha256(data).hexdigest() if data is not None else "new"


def publish_new_file(staged: Path, destination: Path) -> None:
    """Publish complete bytes without replacing a concurrently saved attempt."""
    if os.name == "nt":
        os.rename(staged, destination)  # Windows rename refuses an existing file.
    else:
        try:
            os.link(staged, destination)
        except OSError as exc:
            if exc.errno not in (errno.EPERM, errno.ENOSYS, errno.EOPNOTSUPP):
                raise
            # Some removable and network filesystems have no hard-link support.
            with staged.open("rb") as source, destination.open("xb") as output:
                try:
                    shutil.copyfileobj(source, output)
                    output.flush()
                except OSError:
                    destination.unlink(missing_ok=True)
                    raise


def same_text(existing, draft):
    if existing is None:
        return False
    try:
        text = existing.decode(json.detect_encoding(existing))
    except UnicodeDecodeError:
        return False
    return text.replace("\r\n", "\n") == draft.replace("\r\n", "\n")


def restore_after_failed_edit(backup, active):
    try:
        publish_new_file(backup, active)
    except FileExistsError:
        raise AttemptChanged(f"Another edit is active. Earlier settings are saved in {backup.name}.")
    except OSError as exc:
        raise ValueError(f"Save interrupted. Recover your earlier settings from {backup.name}.") from exc
    backup.unlink(missing_ok=True)


def save_draft(folder, workspace, draft, opened_revision, evaluate):
    root = workspace.parent.resolve() / workspace.name
    active = root / folder.name / "settings.json"
    if root.resolve() != root or active.resolve() != active:
        raise ValueError("Select a regular attempt file inside this workspace.")
    data = draft.replace("\r\n", "\n").encode("utf-8")
    with tempfile.TemporaryDirectory(prefix="cloud-defense-draft-") as temporary:
        candidate = Path(temporary) / "settings.json"
        candidate.write_bytes(data)
        evaluate(folder, candidate)
    try:
        existing = active.read_bytes()
    except FileNotFoundError:
        existing = None
    if same_text(existing, draft):
        return revision(existing), "These settings are already saved in this workspace."
    conflict = "The active attempt changed. Download your draft, then reopen this exercise to review the latest settings."
    if revision(existing) != opened_revision:
        raise AttemptChanged(conflict)

    active.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=active.parent, prefix=".edit-") as temporary:
        staged = Path(temporary) / "settings.json"
        staged.write_bytes(data)
        backup = None
        if existing is not None:
            backup = active.with_name(f"attempt-{uuid.uuid4().hex}.json")
            try:
                active.rename(backup)
            except FileNotFoundError as exc:
                raise AttemptChanged(conflict) from exc
        try:
            # Inspect what was moved. Another program may have saved between the read and rename.
            if backup is not None and revision(backup.read_bytes()) != opened_revision:
                raise AttemptChanged(conflict)
            publish_new_file(staged, active)
        except (OSError, AttemptChanged) as exc:
            if backup is not None:
                restore_after_failed_edit(backup, active)
            if isinstance(exc, FileExistsError):
                raise AttemptChanged(conflict) from exc
            raise

    message = "Saved to this workspace."
    if backup is not None:
        message += f" Earlier settings are saved in {backup.name}."
    return revision(data), message

"""Evaluate a local sharing policy at fixed times relative to issuance."""

import re
from datetime import datetime, timezone

from grading import Check


CATALOG = "release/catalog.csv"
INTERNAL = "internal/prices.csv"
CONTAINER = "partner-delivery"
ISSUED = datetime(2026, 9, 15, 9, 0, tzinfo=timezone.utc)


def relative_policy(settings):
    if not isinstance(settings, dict) or set(settings) != {"target", "permissions", "valid_minutes"}:
        raise ValueError("Provide target, permissions and valid_minutes.")
    target = settings["target"]
    permissions = settings["permissions"]
    minutes = settings["valid_minutes"]
    if not isinstance(target, str) or not target.strip():
        raise ValueError("Set target to a file path or *.")
    if not isinstance(permissions, list) or any(p not in ("read", "write") for p in permissions):
        raise ValueError("Set permissions to an array containing read or write values.")
    if type(minutes) is not int or minutes < 0:
        raise ValueError("Set valid_minutes to a nonnegative integer.")
    files = {CATALOG, INTERNAL} if target == "*" else {target}
    return files, permissions, 0, minutes * 60


def offset_seconds(value, field):
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|[+-][0-9]{2}:[0-5][0-9])", value
    ):
        raise ValueError(f"Use a whole-second timestamp with Z or a UTC offset for {field}.")
    try:
        instant = datetime.strptime(value, "%Y-%m-%dT%H:%M:%S%z")
    except ValueError as exc:
        raise ValueError(f"Check the date, time and UTC offset in {field}.") from exc
    difference = instant - ISSUED
    return difference.days * 86400 + difference.seconds


def worksheet_policy(settings):
    if set(settings) != {"resource_path", "sr", "sp", "st", "se"}:
        raise ValueError("The unsigned worksheet accepts only resource_path, sr, sp, st and se.")
    path = settings["resource_path"]
    if not isinstance(path, str) or not path.strip() or path.startswith("/") or any(
        marker in path for marker in ("://", "?", "#")
    ):
        raise ValueError("Set resource_path to a container or container/blob path.")
    container, separator, blob = path.partition("/")
    scope = settings["sr"]
    if scope == "b" and separator and blob:
        files = {blob} if container == CONTAINER else set()
    elif scope == "c" and not separator:
        files = {CATALOG, INTERNAL} if container == CONTAINER else set()
    else:
        raise ValueError("Use sr=b with a blob path or sr=c with a container name.")
    if settings["sp"] not in ("r", "w", "rw"):
        raise ValueError("Use r, w or rw for sp in this exercise.")
    permissions = [action for letter, action in (("r", "read"), ("w", "write")) if letter in settings["sp"]]
    start = offset_seconds(settings["st"], "st")
    expiry = offset_seconds(settings["se"], "se")
    if expiry <= start:
        raise ValueError("The expiry (se) must be later than the start (st).")
    return files, permissions, start, expiry


def grade(settings):
    if isinstance(settings, dict) and {"sr", "sp", "st", "se", "resource_path"}.intersection(settings):
        files, permissions, start, expiry = worksheet_policy(settings)
    else:
        files, permissions, start, expiry = relative_policy(settings)

    def check(name, expected, path, action, elapsed_seconds, hint):
        reasons = []
        if path not in files:
            reasons.append("file outside link scope")
        if action not in permissions:
            reasons.append(f"{action} permission missing")
        if elapsed_seconds < start:
            reasons.append("link not active yet")
        if elapsed_seconds >= expiry:
            reasons.append("link expired")
        outcome = ", ".join(reasons) if reasons else "file and permission matched an active link"
        evidence = f"At {elapsed_seconds:+d}s, {action} {path}: {outcome}."
        return Check(name, expected, "deny" if reasons else "allow", hint, evidence)

    return [
        check("Read the catalog at issuance", "allow", CATALOG, "read", 0,
              "Scope the link to the catalog and allow reads during its lifetime."),
        check("Read the catalog just before expiry", "allow", CATALOG, "read", 3599,
              "Downloads must work through the last second of the agreed hour."),
        check("Read internal prices with a valid link", "deny", INTERNAL, "read", 0,
              "Check whether the link also covers internal files."),
        check("Overwrite the catalog with a valid link", "deny", CATALOG, "write", 0,
              "Review which permission a download requires."),
        check("Read the catalog at the 60-minute mark", "deny", CATALOG, "read", 3600,
              "The link must expire exactly 60 minutes after issuance."),
        check("Read the catalog before the handover", "deny", CATALOG, "read", -1,
              "The partner's agreed access window starts at 09:00 UTC."),
    ]

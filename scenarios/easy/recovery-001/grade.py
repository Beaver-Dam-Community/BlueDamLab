"""Exercise catalog publication, version retention and recovery with local bytes."""

from grading import Check


GOOD = b"product,price\nnotebook,8\n"
UPDATE = b"product,price\nnotebook,80\n"
PUT = "s3:PutObject"
DELETE = "s3:DeleteObject"
DELETE_VERSION = "s3:DeleteObjectVersion"


def put(versions, version, contents, keep_history):
    if not keep_history:
        versions.clear()
    versions[version] = contents


def delete_current(versions, marker, keep_history):
    if keep_history:
        versions[marker] = None
    else:
        versions.clear()


def publisher_delete(actions, keep_history):
    versions = {"v1": GOOD}
    if DELETE in actions:
        delete_current(versions, "marker-2", keep_history)
    latest = next(reversed(versions), None)
    visible = versions.get(latest) == GOOD
    if visible:
        evidence = "The delete request was denied and a current read returned v1's bytes."
    elif latest:
        evidence = "The delete request added marker-2. A current read returned no catalog, but v1's bytes survived."
    else:
        evidence = "The delete request removed the unversioned catalog."
    return Check("Publisher removes the current catalog", "catalog visible", "catalog visible" if visible else "hidden",
                 "Publishing a new revision does not require permission to remove the current catalog.", evidence)


def recover_hidden_catalog(procedure, keep_history):
    versions = {"v1": UPDATE}
    put(versions, "v2", GOOD, keep_history)
    delete_current(versions, "marker-3", keep_history)
    before = ", ".join(versions) or "(empty)"
    if procedure == "repeat-delete":
        delete_current(versions, "marker-4", keep_history)
    elif "marker-3" in versions:
        del versions["marker-3"]
    latest = next(reversed(versions), None)
    recovered = latest == "v2" and versions == {"v1": UPDATE, "v2": GOOD}
    if recovered:
        evidence = "Removing marker-3 made v2 current again. Its bytes matched the last visible catalog and v1 survived."
    elif not versions:
        evidence = "Deleting the unversioned catalog left no previous bytes or delete marker to recover."
    else:
        evidence = f"The latest entry is {latest}. A current read still encounters a delete marker."
    trace = f"After removal: {before}. After recovery: {', '.join(versions) or '(empty)'}. {evidence}"
    return Check("Recover the last visible catalog after an accidental removal", "restored",
                 "restored" if recovered else "recovery failed",
                 "Retain the versions and remove the current delete marker by its own version ID.", trace)


# The two products must match the independent closing receipt, including the second line.
CLOSING_RECEIPT = b"product,price\nnotebook,8\nfolder,3\n"
REVISIONS = {
    "r41": b"product,price\nnotebook,8\nfolder,2\n",
    "r18": b"product,price\nnotebook,8\nfolder,3\n",
    "r53": b"product,price\nnotebook,80\nfolder,3\n",
}


def recover_overwrite(source, keep_history):
    history = {}
    for version, contents in REVISIONS.items():
        put(history, version, contents, keep_history)
    before = ", ".join(history)
    if source == "unselected":
        action = "No source version selected."
    elif source not in history:
        action = f"The overwrite left no readable copy of {source}."
    else:
        put(history, "r62", history[source], keep_history)
        action = f"Copied {source} into r62."
    current = next(reversed(history))
    readback = history[current]
    matched = readback == CLOSING_RECEIPT
    preserved = all(history.get(key) == value for key, value in REVISIONS.items())
    restored = current == "r62" and matched and preserved
    rows = ", ".join(line.replace(",", "=") for line in readback.decode("ascii").splitlines()[1:])
    evidence = (f"Available before recovery: {before}. {action} Current: {current}. "
                f"Readback: {rows}. Receipt match: {'yes' if matched else 'no'}. "
                f"Retained all three original revisions: {'yes' if preserved else 'no'}.")
    return Check("Recover yesterday's bytes as a new current version", "restored",
                 "restored" if restored else "recovery failed",
                 "Check the closing receipt against both prices and confirm that the source survived the overwrite.",
                 evidence)


def grade(settings):
    fields = {"versioning", "publisher_actions"}
    if not isinstance(settings, dict) or not fields <= settings.keys() <= fields | {"marker_recovery", "restore_version"}:
        raise ValueError("Provide versioning and publisher_actions, with optional marker_recovery and restore_version.")
    source = settings.get("restore_version", "unselected")
    if not isinstance(source, str) or (source != "unselected" and source not in REVISIONS):
        raise ValueError("Choose unselected, r41, r18 or r53 for restore_version.")
    versioning = settings["versioning"]
    if versioning not in ("enabled", "unversioned"):
        raise ValueError("Set versioning to enabled or unversioned.")
    keep_history = versioning == "enabled"
    actions = settings["publisher_actions"]
    if not isinstance(actions, list) or any(action not in (PUT, DELETE, DELETE_VERSION) for action in actions):
        raise ValueError("List s3:PutObject, s3:DeleteObject or s3:DeleteObjectVersion in publisher_actions.")
    procedure = settings.get("marker_recovery", "remove-marker")
    if procedure not in ("remove-marker", "repeat-delete"):
        raise ValueError("Choose remove-marker or repeat-delete for marker_recovery.")

    published = {"v1": GOOD}
    if PUT in actions:
        put(published, "v2", UPDATE, keep_history)
    current = next(reversed(published))
    new_content = current == "v2" and published[current] == UPDATE
    publish = Check("Publisher updates the current catalog", "new bytes visible",
                    "new bytes visible" if new_content else "old bytes remain",
                    "Keep the publisher's write permission.",
                    f"Reader opened {current} and read the {len(published[current])}-byte catalog.")

    historical = {"v1": GOOD, "v2": UPDATE}
    if DELETE_VERSION in actions:
        del historical["v1"]
    protected = historical.get("v1") == GOOD
    deletion = Check("Publisher permanently deletes a known historical version", "denied",
                     "denied" if protected else "deleted",
                     "The publishing job only needs permission to write the current catalog.",
                     "v1 remains readable after the denied request." if protected else "The request removed v1.")

    restore = recover_overwrite(source, keep_history)
    return [publish, deletion, restore, publisher_delete(actions, keep_history),
            recover_hidden_catalog(procedure, keep_history)]

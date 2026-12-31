"""View verified local submissions without opening or changing the lab."""

import json
import sqlite3
import tempfile
from pathlib import Path

from attempt_files import publish_new_file
from lab_json import canonical
from .catalog import local_store
from .history import recover_checks
from .store import valid_position


def _save(path, copy):
    path = path.expanduser()
    if path.suffix.lower() != ".json" or not path.parent.is_dir():
        raise ValueError("Choose a new .json file inside an existing folder.")
    try:
        with tempfile.TemporaryDirectory(dir=path.parent, prefix=".report-") as folder:
            staged = Path(folder) / "check"
            staged.write_bytes(canonical(copy) + b"\n")
            publish_new_file(staged, path)
    except FileExistsError as exc:
        raise ValueError("That file already exists. Choose a new .json filename.") from exc
    return str(path)


def _summary(result):
    yield result["scenario"].upper() + " | Verified local submissions"
    if "output" in result:
        yield f'Attempt {result["attempt"]} | Revision {result["revision"]} | {result["score"]}/100'
        yield f'Saved replay copy at {result["output"]}'
        return
    for row in result["checks"]:
        yield (f'Attempt {row["attempt"]} | Revision {row["revision"]} | '
               f'{row["score"]}/100 | {row["checked"]}')
    if not result["checks"]:
        yield "No replayable local checks found."
    for number in result["partial"]:
        yield f"Attempt {number} has an unreadable draft. Only earlier revisions can be recovered."
    for number in result["unavailable"]:
        yield f"Attempt {number} could not be read. Preserve the original workspace."
    if result["skipped"]:
        yield f'Unverified checks omitted | {result["skipped"]}'
    if result["checks"]:
        row = result["checks"][0]
        name = (f'{result["scenario"]}-local-replay-a{row["attempt"]}-'
                f'r{row["revision"]}-score{row["score"]}.json')
        yield (f'For a copy of the first result, add --attempt {row["attempt"]} '
               f'--revision {row["revision"]} --output {name}')
        yield "The copy contains submitted answers. Keep it outside shared folders."
    yield "These are historical submissions. Newer edits and AWS observations are excluded."


def reports(root, args):
    attempt, revision = args.attempt, args.revision
    if attempt is not None and not valid_position(attempt, 0):
        raise ValueError("Choose a positive attempt number.")
    if revision is not None or args.output is not None:
        if revision is None or args.output is None or not revision or not valid_position(attempt, revision):
            raise ValueError("To save a report, specify --attempt N --revision N --output FILE.json.")
    store = local_store(root, args.scenario)
    if not store.db.is_file():
        raise ValueError("No saved local practice for this incident. Check the workspace.")
    try:
        result = recover_checks(store, args.scenario, attempt, revision)
    except sqlite3.Error as exc:
        raise ValueError("Cannot read the local grade archive. Keep the original workspace.") from exc
    if args.output is not None:
        saved = _save(args.output, result)
        result = dict(output=saved, attempt=attempt, revision=revision, score=result["report"]["score"])
    result["scenario"] = args.scenario
    print(json.dumps(result) if args.json else "\n".join(_summary(result)))
    return 0

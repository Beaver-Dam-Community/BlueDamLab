"""Start temporary practice from local grades, original cases or unfinished plans."""

from .review import compare_grade, read_report, recalculate, restart_limit


def _practice_file(root, path, kind):
    from lab_json import decode_json

    if any(root.iterdir()):
        raise ValueError("A practice file needs an empty temporary folder.")
    if path.suffix.lower() != ".json":
        raise ValueError(f"Choose the completed JSON file from Download {kind} in KMS-001.")
    limit = 64 * 1024
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"The {kind} exceeds 64 KiB. Choose the original KMS-001 {kind} file.")
    return decode_json(raw, f"KMS-001 {kind}")


def open_draft(root, path):
    """Load editable answers only. A draft never supplies grades or history."""
    from .kms import Kms, case_file, validate

    record = _practice_file(root, path, "draft")
    if (not isinstance(record, dict) or record.get("scenario") != "kms-001"
            or record.keys() != {"scenario", "seed", "draft"}):
        raise ValueError("Choose a KMS-001 grant plan from Download draft. "
                         "Use demo --from-report for a grade or demo --from-evidence for a blank case.")
    seed = record["seed"]
    validate(case_file(seed), record["draft"])
    store = Kms(root, demo=True, first_batch=(seed, 1))
    store.action(dict(action="save", draft=record["draft"], attempt=1, revision=0))


def open_evidence(root, path):
    """Rebuild a fresh exercise only when the original case reproduces exactly."""
    from lab_json import canonical
    from .kms import EVIDENCE_SCHEMA, Kms, original_evidence

    record = _practice_file(root, path, "evidence")
    if not isinstance(record, dict) or record.get("schema") != EVIDENCE_SCHEMA:
        raise ValueError("Choose Download evidence in KMS-001. To continue a grade use demo --from-report.")
    if "seed" not in record:
        raise ValueError("This file has no shift number. Download evidence again from the original case.")
    seed = record["seed"]
    if canonical(record) != canonical(original_evidence(seed)):
        raise ValueError("The KMS-001 evidence differs from the original case. Use an unchanged download.")
    Kms(root, demo=True, first_batch=(seed, 1))


def open_snapshot(root, path):
    """Seed only a new demo. Imported workspace state and history are never trusted."""
    if any(root.iterdir()):
        raise ValueError("A replay demo needs an empty temporary folder.")
    bundle = path.suffix.lower() == ".zip"
    if bundle:
        from .demo_review import latest_reports
        records = latest_reports(path)
    else:
        record = read_report(path)
        if not compare_grade(record, recalculate(record))["matches"]:
            raise ValueError("The saved grade differs from replay. Check the original download and grader version.")
        records = (record,)
    for record in records:
        limit = restart_limit(record)
        if limit:
            raise ValueError(limit)
    opened = tuple(_restore(root, record) for record in records)
    return opened if bundle else opened[0]


def _restore(root, record):
    from .kms import Kms
    from .recovery import Recovery
    from .store import Workspace
    from .trail import Trail

    scenario = record["scenario"]
    # Only rebuild inputs. Use the ordinary grading path for a new revision,
    # check time and local comparison baseline in the disposable workspace.
    if scenario == "iam-001":
        store = Workspace(root, seed=record["seed"])
        draft = {"citations": [], **record["draft"]}
        state = store.update("validate", dict(attempt=1, revision=0, draft=draft))
    elif scenario == "s3-003":
        store = Recovery(root, demo=True, replay=record["replay"])
        state = store.action(dict(action="grade", attempt=1, revision=0, value=""))
    else:
        engine = {"trail-001": Trail, "kms-001": Kms}[scenario]
        store = engine(root, demo=True, first_batch=(record["seed"], record["batch"]))
        state = store.action(dict(action="grade", attempt=1, revision=0, draft=record["draft"]))
    if not compare_grade(record, state["report"])["matches"]:
        raise ValueError("The new demo could not reproduce the saved checks. No demo was opened.")
    return scenario

"""Start editable offline exercises from reproducible local grades."""

from .review import compare_grade, read_report, recalculate, restart_limit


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
        store = Trail(root, demo=True, first_batch=(record["seed"], record["batch"]))
        state = store.action(dict(action="grade", attempt=1, revision=0, draft=record["draft"]))
    if not compare_grade(record, state["report"])["matches"]:
        raise ValueError("The new demo could not reproduce the saved checks. No demo was opened.")
    return scenario

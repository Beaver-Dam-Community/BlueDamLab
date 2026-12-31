"""Reproduce the comparison worksheet with the local graders."""

from .history import review_history
from .kms import Kms
from .recovery import Recovery
from .store import Workspace
from .trail import Trail


def _dispatch(store):
    view = store.view()
    for action, value in (("cite", "EV-004"), ("choose", "r01"),
                          ("copy", "local-r03"), ("grade", ""),
                          ("copy", "local-r02"), ("grade", "")):
        view = store.action(dict(action=action, value=value, attempt=1, revision=view["revision"]))


def _permissions(store):
    state = store.state()
    draft = dict(state["draft"], event="EV-004", sources=["shift-handover", "access-desk"],
                 citations=["CM-02", "CM-03"], guardrail="matrix")
    for duty in ("publish-release", "update-access"):
        draft["policy"]["policies"]["shift-handover"].remove(duty)
        state = store.update("validate", dict(attempt=1, revision=state["revision"], draft=draft))


def _audit(store):
    state = store.view(store.state())
    for folder in ("north/", "east/signed/"):
        draft = dict(state["draft"], event="EV-103", cause="read", read=True, prefix=state["target"] + folder)
        state = store.action(dict(action="grade", attempt=1, revision=state["revision"], draft=draft))


def _backup(store):
    state = store.state()
    first = dict(state["draft"], event="KR-103", grant="legacy", legacy=False)
    for draft in (first, dict(first, kind=True, match="equals")):
        state = store.action(dict(action="grade", attempt=1, revision=state["revision"], draft=draft))


def _table(scenario, store, pair, copies):
    """Show the observations behind the comparison before explaining them."""
    if scenario == "s3-003":
        by_ref = {version["ref"]: version["content"] for version in copies[0]["versions"]}
        docs = [copies[0]["receipt"], *(by_ref[item["matches"]] for item in pair["registers"])]
        return ["Field", "Receipt", "Copy A", "Copy B"], [
            [field.title(), *(str(doc[field]) for doc in docs)] for field in ("dock", "crates", "seal")]
    if scenario == "iam-001":
        roles = store.case["roles"]
        grants = {row["role"]: row for row in pair["retained"] if row["duty"] == "update-access"}
        return ["Role", "Grants after A", "Grants after B"], [
            [label, " and ".join(grants[role]["before"]), " and ".join(grants[role]["after"])]
            for role, label in roles.items()]

    if scenario == "kms-001":
        checks = [{r["duty"]: r for r in record["report"]["results"]} for record in copies]
        return ["Request", "Required", "Grant plan A", "Grant plan B"], [
            [checks[0][duty]["label"], checks[0][duty]["expected"],
             *(batch[duty]["outcome"] for batch in checks)] for duty in ("full", "part", "manifest")]

    def write_paths(record):
        paths = {}
        for row in record["report"]["results"]:
            event = row["event"]
            if row["expected"] and event["eventName"] == "PutObject":
                folder = event["resourceARN"].split("/", 1)[1].rsplit("/", 1)[0] + "/"
                paths[event["actor"]] = ("Recorded" if row["recorded"] else "Missing") + "\n" + folder
        return paths

    first, last = map(write_paths, copies)
    return ["Actor", "Batch A", "Batch B"], [[actor, first[actor], last[actor]] for actor in ("Intake", "Reviewer")]


def prepare_worksheet(root):
    """Create eight grades through ordinary local actions in a disposable folder."""
    if any(root.iterdir()):
        raise ValueError("The worksheet needs an empty temporary folder.")
    stores = {"s3-003": Recovery(root, demo=True), "iam-001": Workspace(root, demo=True),
              "trail-001": Trail(root, demo=True), "kms-001": Kms(root, demo=True)}
    _dispatch(stores["s3-003"])
    _permissions(stores["iam-001"])
    _audit(stores["trail-001"])
    _backup(stores["kms-001"])
    results = {}
    for scenario, score in (("s3-003", 60), ("iam-001", 80), ("trail-001", 50), ("kms-001", 85)):
        request = dict(scenario=scenario, attempt=1)
        history = review_history(stores, request)
        checks = history["checks"]
        if history["skipped"] or [row["score"] for row in checks] != [score, score]:
            raise ValueError(f"Cannot reproduce both {scenario.upper()} worksheet grades.")
        pair = review_history(stores, dict(request, baseline=checks[1]["revision"], current=checks[0]["revision"]))
        # Only the KMS pair swaps two equal-weight checks. The first three
        # keep their rubric unchanged while the underlying evidence changes.
        expected = ([dict(name="Incremental restore", before=15, after=0),
                     dict(name="Other record type", before=0, after=15)] if scenario == "kms-001" else [])
        if pair["status"] != "verified" or pair["changes"] != expected or not pair["edits"]:
            raise ValueError(f"Cannot reproduce the {scenario.upper()} worksheet comparison.")
        copies = [review_history(stores, dict(request, revision=check["revision"]))["copy"]
                  for check in reversed(checks)]
        columns, rows = _table(scenario, stores[scenario], pair, copies)
        card = dict(columns=columns, rows=rows, baseline=checks[1]["revision"], current=checks[0]["revision"],
                    score=score)
        results[scenario] = dict(pair=pair, card=card)
    return results

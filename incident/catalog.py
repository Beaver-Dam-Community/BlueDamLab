"""Discover the browser incidents and inspect existing local progress without starting a lab."""

import json
from datetime import datetime, timezone
from html import escape


INCIDENTS = (
    ("iam-001", "The Forgotten Permission", "Remove both unexpected writes and keep four duties working."),
    ("s3-003", "The Last Approved Register", "Restore the signed register without losing any original versions."),
    ("trail-001", "The Missing Audit Trail", "Record required activity and keep unrelated events out of the log."),
    ("kms-001", "The Backup Key", "Keep full and incremental restores working while limiting key use."),
)
INCIDENT_IDS = tuple(row[0] for row in INCIDENTS)

QUICK_START = """BlueDamLab | Solo cloud defense practice

  python lab.py web                Start or resume the four local incidents
  python lab.py demo               Open all four repeatable cases in a temporary demo
  python lab.py demo kms-001       Start the backup key case from the beginning
  python lab.py demo --worksheet   Compare two repairs and improve the second
  python lab.py demo --check       Rehearse the graders and exit
  python lab.py list               Find an incident and its launch command
  python lab.py status             Check saved progress without starting a lab

Open the printed address for web or demo. Start with S3-003.
Web saves attempts in the .lab folder. Demo uses temporary files. Download reports before Ctrl+C.
These commands need no AWS credentials. Run python lab.py --help for all commands."""


def local_store(root, scenario):
    from .kms import Kms
    from .recovery import Recovery
    from .store import Workspace
    from .trail import Trail

    model = {"iam-001": Workspace, "s3-003": Recovery, "trail-001": Trail, "kms-001": Kms}[scenario]
    return model(root, initialize=False)


def _progress(root, scenario):
    store = local_store(root, scenario)
    try:
        store.db.stat()
    except FileNotFoundError:
        return dict(status="not_started", score=None, attempt=None, revision=None)
    state = store.view() if scenario == "s3-003" else store.state()
    row = dict(score=None, attempt=state["attempt"], revision=state["revision"])
    # Optional IAM verification has a local record but cannot be checked offline.
    if state.get("live"):
        return dict(row, status="aws_check", message="Review the previous AWS check in IAM-001. Verify cleanup separately.")
    if state.get("needsReview") or (state["history"] and not state["report"]):
        return dict(row, status="recheck_needed")
    if state["report"] is not None:
        report = state["report"]
        checks = report["categories" if scenario == "iam-001" else "checks"]
        first = next((c for c in checks if c["points"] < c["max"]), None)
        if first:
            row["review"] = {field: first[field] for field in ("name", "points", "max")}
        return dict(row, status="passed" if report["passed"] else "needs_work", score=report["score"])
    return dict(row, status="in_progress" if state["revision"] else "not_started")


def describe(root=None):
    from .store import READ_ERRORS

    rows = []
    for scenario, title, task in INCIDENTS:
        row = dict(scenario=scenario, title=title, task=task, guide=f"docs/{scenario}.md",
                   command=f"python lab.py web {scenario}")
        if root is not None:
            try:
                row.update(_progress(root, scenario))
            except READ_ERRORS:
                row.update(status="unavailable", score=None, attempt=None, revision=None,
                           message="Preserve the original workspace and retry. "
                                   f"For saved local checks, run python lab.py reports {scenario} "
                                   "with the same workspace.")
        rows.append(row)
    return rows


def _label(row):
    return "AWS check" if row["status"] == "aws_check" else row["status"].replace("_", " ").capitalize()


def _next_step(row):
    if "review" in row:
        item = row["review"]
        return f"Review {item['name']} ({item['points']}/{item['max']} points)."
    if row["status"] == "recheck_needed":
        return "Run the checks again before relying on an earlier score."
    return row.get("message", row["task"])


def _score(row):
    return f"{row['score']}/100" if row["score"] is not None else "No current grade"


def progress_download(root):
    """Build a browser snapshot and identify the saved revisions it describes."""
    rows = describe(root)
    now = datetime.now(timezone.utc)
    positions = {row["scenario"]: [row["attempt"], row["revision"]] if row["attempt"] else None for row in rows}
    # A restored workspace can have the same counters but different grades.
    # Keep browser comparison data separate from the printable summary.
    grades = {row["scenario"]: row["status"] if row["status"] in ("aws_check", "recheck_needed") else row["score"]
              for row in rows}
    return dict(positions=positions, grades=grades, html=progress_html(rows, captured=now),
                filename=now.strftime("bluedamlab-progress-%Y%m%dT%H%M%SZ.html"))


def progress_html(rows, custom_workspace=False, *, captured=None):
    """Portable overview with no workspace paths, draft content or cloud identifiers."""
    note = ("Keep your original --workspace DIR option before web. The folder path is omitted."
            if custom_workspace else "Run the commands from the original project folder.")
    if captured:
        note = captured.strftime("Saved %Y-%m-%d %H:%M:%S UTC. ") + (
            "Reopen the same local workspace to continue. Browser backups are excluded.")
    sections = []
    for row in rows:
        command = 'web ' + row['scenario'] if custom_workspace else row['command']
        launch = '' if captured else f'<code>{escape(command)}</code>'
        attempt = (f"Attempt {row['attempt']} · Revision {row['revision']}"
                   if row["attempt"] is not None else "No saved details")
        sections.append(f"""<article>
<h2>{escape(row['scenario'].upper())} · {escape(row['title'])}</h2>
<p class="state">{escape(_label(row))} · {escape(_score(row))}</p>
<p>{escape(attempt)}</p>
<p>{escape(_next_step(row))}</p>
{launch}
</article>""")
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Local incident progress · BlueDamLab</title>
<style>
* {box-sizing:border-box}
body {font:1rem/1.45 system-ui,sans-serif;color:#132f33;margin:0 auto;max-width:48rem;padding:1.5rem}
header {border-bottom:3px solid #115d54}
h1,h2,p {margin:0 0 .55rem}
h1 {font-size:1.85rem}
h2 {font-size:1.14rem}
article {padding:1.1rem 0;border-bottom:1px solid #b4c9c5;break-inside:avoid}
.state {font-weight:650}
code {display:inline-block;color:#124f48;background:#eaf5f3;padding:.35rem .5rem;overflow-wrap:anywhere}
footer {margin-top:1rem;font-size:.91rem}
@media (max-width:380px) {body {padding:1rem} code {font-size:.85rem}}
@media print {body {font-size:10pt;padding:10mm}article {padding:.7rem 0}}
</style></head><body>
<header><p>BlueDamLab</p><h1>Local incident progress</h1>
<p>Current saved attempts only. """ + note + """</p></header>
<main>""" + "\n".join(sections) + """</main>
<footer>Local replay checks the saved answers. This page cannot verify authorship, AWS resources or cleanup.
Demo sessions and classic worksheets are separate.</footer>
</body></html>"""


def display(root=None, *, as_json=False, as_html=False, custom_workspace=False):
    rows = describe(root)
    if as_json:
        print(json.dumps(dict(mode="local", scope="incidents", scenarios=rows)))
    elif as_html:
        print(progress_html(rows, custom_workspace))
    else:
        print("Browser incidents" if root is None else "Local browser progress | Saved attempts only")
        for row in rows:
            fields = [row["scenario"], row["title"]]
            if root is None:
                fields.append(row["command"])
            else:
                fields.append(_label(row))
                if row["score"] is not None:
                    fields.append(_score(row))
                if "message" in row or "review" in row or row["status"] == "recheck_needed":
                    fields.append(_next_step(row))
            print(" | ".join(fields))
        if root is None:
            print("Start with S3-003. Run python lab.py demo --worksheet to compare two repairs.")
        else:
            print("Reopen the same workspace with web. This summary does not check live AWS resources.")
    return 2 if any(row.get("status") == "unavailable" for row in rows) else 0

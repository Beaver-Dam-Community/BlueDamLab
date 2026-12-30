"""Render the CLI's measured grade as a self-contained English HTML document."""

import re
from collections import Counter
from html import escape

from practice_hints import hints_for_report


STYLES = """
* { box-sizing: border-box; }
html { color-scheme: light; }
body {
  margin: 0; background: #f7f8f5; color: #192e2c;
  font: 1rem/1.55 "Source Sans 3", "Segoe UI", sans-serif;
  overflow-wrap: anywhere;
}
main { max-width: 54rem; margin: auto; padding: 2rem clamp(1.1rem, 5vw, 3.25rem) 4rem; }
header { border-bottom: 3px solid #204c44; padding-bottom: 1.4rem; }
.mast { display: flex; flex-wrap: wrap; justify-content: space-between; gap: .4rem 1rem; color: #38514d; }
.mast strong { color: #17473d; }
h1, h2, p, dl { margin: 0; }
h1 { font: 600 clamp(2rem, 5vw, 3rem)/1.12 "PT Serif", Georgia, serif; margin: 1.4rem 0 1rem; }
h2 { font-size: 1.18rem; line-height: 1.32; }
.score { display: flex; align-items: baseline; flex-wrap: wrap; gap: .25rem .75rem; }
.score strong { font-size: 1.17rem; }
.meta, dt { color: #4b605b; }
.scope { margin-top: .6rem; }
article { padding: 1.25rem 0 1.4rem; border-bottom: 1px solid #bdcac4; }
.heading { display: flex; align-items: baseline; gap: .3rem 1rem; flex-wrap: wrap; }
.status { font-weight: 700; }
.passed { color: #1b6650; }
.failed { color: #963c24; }
.error { color: #725115; }
.operation { margin-top: .35rem; color: #38514d; }
.operation code { font-size: .92em; }
dl { display: flex; flex-wrap: wrap; gap: .6rem 2.25rem; margin-top: .85rem; }
dl div { min-width: 4.5rem; max-width: 100%; }
dt { font-size: .85rem; }
dd { margin: .05rem 0 0; font-weight: 600; }
.hint { margin-top: .8rem; }
details { margin: .75rem 0 0; }
summary { cursor: pointer; width: fit-content; color: #24594c; font-weight: 600; }
summary:focus-visible { outline: 2px solid #24594c; outline-offset: 3px; }
.access-map { margin: 1.1rem 0; }
.access-map table { width: 100%; border-collapse: collapse; margin-top: .6rem; }
.access-map th, .access-map td { text-align: left; vertical-align: top; padding: .45rem .4rem; border-bottom: 1px solid #bdcac4; }
.access-map th:first-child { padding-left: 0; }
.access-map th[scope="row"] { font-weight: 500; }
.access-map a { color: #24594c; text-underline-offset: .15em; }
.access-map small, .access-map code { display: block; }
.access-map small { color: #4b605b; }
.heading h2:target, .heading h3:target { outline: 2px solid #286c59; outline-offset: 3px; scroll-margin-top: 1rem; }
.evidence { margin: .4rem 0 .2rem; padding-left: .8rem; border-left: 2px solid #b7c9c0; white-space: pre-wrap; }
.attempt { margin: 0; border-bottom: 1px solid #bdcac4; }
.attempt > summary { width: 100%; padding: .9rem 0; color: #192e2c; }
.attempt > summary .meta { display: block; margin: .2rem 0 0 1.1rem; font-weight: 400; }
.attempt > p { margin: 0 0 1rem 1.1rem; }
.attempt article { margin-left: 1.1rem; padding-top: .8rem; }
.attempt article:last-child { border-bottom: 0; }
@media print {
  body { background: white; color: black; }
  main { max-width: none; padding: 0; }
  article { break-inside: avoid; }
  details::details-content { content-visibility: visible; display: block; }
  .attempt > summary { break-after: avoid; }
}
"""


def measurement(label, value):
    return f"<div><dt>{escape(label)}</dt><dd>{escape(value)}</dd></div>"


def check_section(check, baseline, *, nested=False, anchor=None, steps=None):
    status = check["status"]
    label = {"passed": "Passed", "failed": "Failed", "error": "Unavailable"}[status]
    heading = "h3" if nested else "h2"
    target = f' id="{escape(anchor)}" tabindex="-1"' if anchor else ""
    parts = [
        '<article><div class="heading">',
        f'<span class="status {status}">{label}</span><{heading}{target}>{escape(check["name"])}</{heading}></div>',
    ]
    if "operation" in check:
        op = check["operation"]
        parts.append(f'<p class="operation">{escape(op["actor"])} &rarr; {escape(op["action"])} &rarr; '
                     f'<code>{escape(op["resource"])}</code></p>')
    parts.append("<dl>")
    if baseline:
        parts.append(measurement(baseline.title(), check[baseline]["observed"] or "Unavailable"))
    parts.extend([measurement("Observed", check["observed"] or "Unavailable"),
                  measurement("Required", check["expected"]), "</dl>"])
    if steps:
        parts.append(f'<details class="hint"><summary>Show a hint</summary><p>{escape(steps[0])}</p>'
                     f'<details><summary>Show the next hint</summary><p>{escape(steps[1])}</p></details></details>')
    elif check["hint"]:
        parts.append(f'<p class="hint">{escape(check["hint"])}</p>')
    evidence = []
    if check["evidence"]:
        evidence.append(f'<p class="evidence">{escape(check["evidence"])}</p>')
    if baseline:
        prior = check[baseline]["evidence"]
        if prior and prior != check["evidence"]:
            evidence.append(f'<p class="evidence"><strong>{baseline.title()} evidence</strong><br>{escape(prior)}</p>')
    if evidence:
        changed = baseline and check[baseline]["observed"] != check["observed"]
        expanded = " open" if status != "passed" or changed else ""
        parts.extend([f"<details{expanded}><summary>Evidence</summary>", *evidence, "</details>"])
    parts.append("</article>")
    return "\n".join(parts)


def page_header(title, context, *, extra_styles=""):
    title = escape(title)
    return [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{title} · BlueDamLab</title><style>{STYLES}{extra_styles}</style></head><body><main>",
        '<header><div class="mast"><strong>BlueDamLab</strong>',
        f"<span>{escape(context)}</span></div><h1>{title}</h1>",
    ]


def grade_summary(report):
    if "summary" not in report:
        return ['<p class="status error">Unable to grade</p>', f'<p class="hint">{escape(report["message"])}</p>']
    counts = report["summary"]
    parts = [f'<p class="score"><strong>{counts["passed"]} of {counts["total"]} checks passed</strong>'
             f'<span class="meta">{counts["failed"]} failed · {counts["unavailable"]} unavailable</span></p>']
    if report.get("baseline"):
        name = report.get("baseline_file", "starter settings")
        parts.append(f'<p class="meta scope">Compared with {escape(name)}</p>')
    if "bucket_arn" in report:
        parts.append(f'<p class="meta scope">Bucket <code>{escape(report["bucket_arn"])}</code></p>')
    if "plan_file" in report:
        parts.append(f'<p class="meta scope">Graded root output from plan <code>{escape(report["plan_file"])}</code></p>')
    return parts


def grade_details(report, *, nested=False, folder=None):
    checks = report.get("checks", [])
    baseline = report.get("baseline")
    parts = []
    steps = {}
    if folder is not None:
        try:
            steps = hints_for_report(folder, report)
        except (OSError, ValueError) as exc:
            parts.append(f'<p class="hint">Extra hints unavailable. {escape(str(exc))}</p>')
    operations = [(number, row) for number, row in enumerate(checks, 1) if "operation" in row]
    if operations:
        parts.extend(['<details class="access-map"><summary>Access decisions</summary>',
                      '<table><thead><tr><th scope="col">Actor and operation</th><th scope="col">Observed</th>'
                      '<th scope="col">Required</th></tr></thead><tbody>'])
        for number, row in operations:
            operation = row["operation"]
            earlier = ""
            if baseline:
                earlier = f'<small>{baseline.title()}: {escape(row[baseline]["observed"] or "Unavailable")}</small>'
            parts.append(f'<tr><th scope="row"><a href="#check-{number}">{escape(operation["actor"])}'
                         f' · {escape(operation["action"])}<code>{escape(operation["resource"])}</code></a></th>'
                         f'<td>{escape(row["observed"] or "Unavailable")}{earlier}</td><td>{escape(row["expected"])}</td></tr>')
        parts.append("</tbody></table></details>")
    parts.extend(check_section(row, baseline, nested=nested, anchor=f"check-{number}", steps=steps.get(row["name"]))
                 for number, row in enumerate(checks, 1))
    return parts


def grade_page(report, title, *, folder=None):
    """Use the same outcomes and validation errors as the text and JSON views."""
    parts = page_header(title, report["scenario"] + " · Local grade")
    parts.extend(grade_summary(report))
    parts.append("</header>")
    parts.extend(grade_details(report, folder=folder))
    parts.append("</main></body></html>")
    return "\n".join(parts)


def workspace_page(rows, briefs, *, error=None):
    parts = page_header("Workspace progress", "Local workspace")
    if error is not None:
        parts.extend(['<p class="status error">Unable to read progress</p></header>',
                      f'<p class="hint">{escape(error)}</p>', "</main></body></html>"])
        return "\n".join(parts)
    counts = Counter(row["status"] for row in rows)
    parts.extend([
        f'<p class="score"><strong>{counts["passed"]} of {len(rows)} exercises passed</strong></p>',
        f'<p class="meta">{counts["in_progress"]} in progress · {counts["unavailable"]} unavailable'
        f' · {counts["not_started"]} not started</p></header>',
    ])
    order = {"unavailable": 0, "in_progress": 1, "passed": 2, "not_started": 3}
    for row in sorted(rows, key=lambda item: (order[item["status"]], item["scenario"])):
        scenario = row["scenario"]
        title, introduction = briefs[scenario]
        state = row["status"].replace("_", " ").capitalize()
        summary = row.get("summary")
        total = f' · {summary["passed"]}/{summary["total"]} checks passed' if summary else ""
        archives = row.get("archives", [])
        if archives:
            if row["status"] == "not_started":
                state = "No active attempt"
            total += f' · {len(archives)} archived attempt{"s" if len(archives) != 1 else ""}'
        parts.extend(['<details class="attempt"><summary>',
                      f'{escape(title)}<span class="meta">{escape(scenario)} · {state}{total}</span>',
                      "</summary>"])
        if introduction:
            description = re.sub(r"`([^`]+)`", r"<code>\1</code>", escape(introduction))
            parts.append(f"<p>{description}</p>")
        if "checks" in row:
            parts.extend(check_section(check, None) for check in row["checks"])
        elif "message" in row:
            parts.append(f'<p class="error">{escape(row["message"])}</p>')
        elif not archives:
            parts.append(f'<p>Run <code>python lab.py start {escape(scenario)}</code> from the repository. '
                         'For a separate workspace, include its <code>--workspace DIR</code> option before '
                         '<code>start</code>.</p>')
        if archives:
            parts.append('<p>To resume an archive, run its command in the same workspace. '
                         'Archive any active attempt first.</p><ul>')
            for name in archives:
                parts.append(f'<li><code>python lab.py restore {escape(scenario)} {escape(name)}</code></li>')
            parts.append('</ul>')
        parts.append("</details>")
    parts.append("</main></body></html>")
    return "\n".join(parts)

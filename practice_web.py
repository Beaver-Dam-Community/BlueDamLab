"""Serve a local browser editor backed by the same grader as the CLI."""

import json
import re
import secrets
from functools import lru_cache
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, quote, urlencode

import iam_rule_editor
import network_rule_editor
import retention_rule_editor
import s3_rule_editor
from attempt_files import AttemptChanged, revision, save_draft, saved_settings
from catalog_filters import catalog_options, filter_form, progress_matches
from choice_editor import settings_form
from event_review import event_comparison, event_section
from grade_record import make_record, replay_record
from grading import GraderError, build_report
from lab_json import decode_json, read_json
from practice_guide import guide_html, inline, material_links
from prediction_web import open_worksheet_page, prediction_submission, worksheet
from predictions import (compare_draft, continue_report_predictions, draft_answers, missed_predictions,
                         prediction_prompts, worksheet_document)
from record_web import RECORD_FORM_BYTES, replay_page, uploaded_json, uploaded_record
from report_html import grade_details, grade_summary, page_header
from rule_form import STYLES as RULE_STYLES
from s3_permission_view import permission_view
from scenario_inputs import practice_inputs
from rule_form import InvalidRule
from scenario_runtime import call_scenario, event_export, event_renderer, event_rows, load_grader


MAX_FORM_BYTES = 256 * 1024
TRACE_FIELDS = {"network-001": ("client-ipv4", "tcp-port"), "retention-001": ("object-key", "policy-day")}

RULE_EDITORS = {"s3-001": ("Edit as access rules", s3_rule_editor),
                "s3-002": ("Edit as access rules", s3_rule_editor),
                "iam-001": ("Edit IAM policies and assignments", iam_rule_editor),
                "retention-001": ("Edit expiration schedules", retention_rule_editor),
                "network-001": ("Edit inbound rules", network_rule_editor)}
STYLES = """
a { color: #24594c; text-underline-offset: .15em; }
a:hover { color: #122d27; }
a:focus-visible, button:focus-visible, textarea:focus-visible {
  outline: 3px solid #286c59; outline-offset: 3px;
}
label { display: block; font-weight: 700; font-size: 1.2rem; }
input[type=file] { display: block; max-width: 100%; font: inherit; margin: .5rem 0 1rem; }
input[type=file]:focus-visible { outline: 3px solid #286c59; outline-offset: 2px; }
textarea {
  display: block; width: 100%; min-height: 12rem; resize: vertical; margin: .65rem 0;
  border: 1px solid #718982; border-radius: .25rem; background: #fff; color: #172925;
  padding: .75rem; font: .95rem/1.55 "IBM Plex Mono", Consolas, monospace; tab-size: 2;
}
button {
  font: inherit; font-weight: 600; padding: .45rem .95rem; cursor: pointer;
  background: #24594c; color: white; border: 1px solid #24594c; border-radius: .25rem;
}
button:hover { background: #173f35; }
button.secondary { color: #24594c; background: transparent; }
button.secondary:hover { background: #e5eee8; }
form { margin: 1.7rem 0; }
.actions { display: flex; flex-wrap: wrap; gap: .5rem; }
.history-select { display: block; width: 100%; max-width: 40rem; margin: .4rem 0 .65rem; padding: .45rem; font: inherit; }
.history-select:focus-visible { outline: 3px solid #286c59; outline-offset: 2px; }
.catalog { padding: 0; margin: 0; list-style: none; }
.catalog li { border-bottom: 1px solid #bdcac4; }
.catalog li > a { display: block; padding: .9rem 0; }
.catalog p { margin: 0 0 .8rem; }
.catalog .forecast-link { width: fit-content; padding: 0 0 .8rem; }
.catalog span { display: block; font-size: .9rem; color: #4b605b; }
.catalog-filters { display: grid; gap: .7rem; align-items: end; grid-template-columns: minmax(0, 1fr); }
.catalog-filters label { font-size: .95rem; }
.catalog-filters input, .catalog-filters select { display: block; width: 100%; min-height: 2.6rem;
  margin-top: .25rem; padding: .4rem .5rem; font: inherit; color: inherit; background: white; border: 1px solid #798d83; }
.catalog-filters input:focus-visible, .catalog-filters select:focus-visible { outline: 3px solid #286c59; outline-offset: 2px; }
@media (min-width: 42rem) { .catalog-filters { grid-template-columns: minmax(0, 1fr) minmax(10rem, auto) auto; } }
.back { display: inline-block; margin-bottom: .65rem; }
.guide { margin: 1.2rem 0; }
.guide summary h2 { display: inline; font: inherit; }
.guide h3 { margin: 1.4rem 0 .35rem; font-size: 1.03rem; }
.guide h4 { margin: 1rem 0 .25rem; font-size: 1rem; }
.guide p, .guide ul, .guide ol, .guide pre, .guide table { margin: .65rem 0; }
.guide pre { white-space: pre-wrap; overflow-wrap: anywhere; padding: .7rem; background: #eaf0ea; }
.guide table { width: 100%; border-collapse: collapse; font-size: .94rem; }
.guide th, .guide td { text-align: left; vertical-align: top; padding: .35rem .55rem; border-bottom: 1px solid #bdcac4; }
.results { padding-top: 1rem; border-top: 2px solid #204c44; }
.result-heading { display: flex; align-items: baseline; justify-content: space-between; gap: .5rem; margin-bottom: .5rem; }
.result-heading h2 { scroll-margin-top: 1rem; }
.result-heading h2:focus-visible { outline: 2px solid #286c59; outline-offset: 3px; }
.results article h3 { margin: 0; font-size: 1.08rem; line-height: 1.35; }
textarea[hidden] { display: none; }
fieldset { min-width: 0; margin: .8rem 0; border: 1px solid #bdcac4; }
fieldset label { display: inline-block; margin-right: .65rem; padding: .35rem; font-size: 1rem; }
"""


def exercise_brief(folder):
    try:
        brief = (folder / "README.md").read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeError):
        brief = ""
    return brief or (f"# {folder.name}\n\nThe scenario guide is unavailable. "
                     f"Run `python lab.py verify {folder.name}` to check its files.")


def walkthrough(folder):
    try:
        return (folder / "explanation.md").read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeError):
        return ""


def index_page(catalog, progress=(), *, query="", selected="all", prediction_folders=()):
    parts = page_header("Choose an exercise", "Local practice", extra_styles=STYLES)
    states = {row["scenario"]: row for row in progress}
    saved = [row for row in states.values() if row["status"] != "not_started"]
    if saved:
        passed = sum(row["status"] == "passed" for row in saved)
        parts.append(f'<p class="score"><strong>{passed} of {len(catalog)} exercises passed</strong></p>'
                     f'<p class="meta">Saved progress in this workspace · {len(saved)} started</p>')
    elif any(row.get("archives") for row in states.values()):
        parts.append('<p>Archived work is available. Use <code>python lab.py restore SCENARIO</code> '
                     'in the same workspace to resume an attempt.</p>')
    else:
        parts.append('<p>Open a scenario to edit its settings and check the result.</p>')
    parts.append('<p><a href="/replay">Regrade a saved record</a> · '
                 '<a href="/worksheets/open">Open a saved worksheet</a></p></header>')
    if len(catalog) > 3 or query or selected != "all":
        parts.append(filter_form(query, selected))
    items = []
    terms = query.casefold().split()
    labels = {"not_started": "No active attempt", "in_progress": "In progress", "passed": "Passed",
              "unavailable": "Grade unavailable"}
    for scenario, folder in catalog.items():
        brief = exercise_brief(folder)
        title = brief.splitlines()[0].removeprefix("# ")
        row = states.get(scenario)
        if not progress_matches(row, selected):
            continue
        if terms:
            searchable = (scenario + " " + folder.parent.name + " " + brief).casefold()
            if not all(term in searchable for term in terms):
                continue
        state = ""
        if row:
            state = " · " + labels[row["status"]]
            counts = row.get("summary")
            if counts:
                state += f' · {counts["passed"]}/{counts["total"]} checks'
            if row.get("archives"):
                count = len(row["archives"])
                state += f" · {count} archived attempt{'s' if count != 1 else ''}"
        path = practice_url(folder)
        forecast_link = (f'<a class="forecast-link" href="{path}/predict" '
                         f'aria-label="Predict first: {escape(title)}">Predict first</a>'
                         if folder in prediction_folders else "")
        context = ""
        if len(catalog) <= 3:
            opening = brief.partition("\n")[2].strip().partition("\n\n")[0]
            context = f'<p>{inline(opening, material_links(folder, brief))}</p>'
        items.append(f'<li><a href="{path}">{escape(title)}'
                     f'<span>{escape(folder.parent.name.title())} · {escape(scenario)}{escape(state)}</span></a>'
                     f'{context}{forecast_link}</li>')
    if terms or selected != "all":
        count = len(items)
        summary = f'{count} matching exercise{"s" if count != 1 else ""}.' if count else "No exercises match these filters."
        parts.append(f'<p>{summary} <a href="/">Clear filters</a></p>')
    if items:
        parts.extend(['<ul class="catalog">', *items, '</ul>'])
    parts.append("</main></body></html>")
    return "\n".join(parts)


def practice_url(folder, sample=None):
    path = "/practice/" + quote(folder.name, safe="")
    return path + "/samples/" + quote(sample.filename, safe="") if sample else path


def exercise_page(folder, draft, source, token, evaluate, *, opened_revision=None, save_message=None, conflict=False,
                  samples=(), sample=None, samples_error=None, connection=None, events_available=False, log_section=None,
                  snapshots=(), snapshot_name=None, editor_label=None, editor_error=None, next_exercise=None,
                  prediction_available=False, next_prediction=False, expiration_query=None):
    brief = exercise_brief(folder)
    title, _, rest = brief.partition("\n")
    introduction, _, guide = rest.strip().partition("\n\n")
    links = material_links(folder, brief)
    storefront = folder.name == "network-001"
    parts = page_header(title.removeprefix("# "), folder.name + " · Local practice",
                        extra_styles=STYLES + RULE_STYLES if folder.name in TRACE_FIELDS else STYLES)
    parts.extend(['<a class="back" href="/">All exercises</a>',
                  f'<p>{inline(introduction, links)}</p></header>'])
    if guide:
        parts.extend(['<details class="guide"><summary><h2>Exercise guide and settings</h2></summary>',
                      '<p class="meta">Source links and exercise files open in a new tab.</p>',
                      guide_html(guide, links), "</details>"])
    if samples and sample is None:
        parts.append('<section aria-labelledby="samples"><h2 id="samples">Practice samples</h2>'
                     '<p>Open a separate draft in a new tab.</p><ul>')
        for item in samples:
            parts.append(f'<li><a href="{practice_url(folder, item)}" target="_blank" rel="noopener noreferrer">'
                         f'{escape(item.label)}</a></li>')
        parts.append('</ul></section>')
    if samples_error:
        parts.append(f'<p class="hint">Practice samples unavailable. {escape(samples_error)}</p>')
    path = practice_url(folder, sample)
    help_text = ("Save to this workspace to continue here later." if opened_revision is not None
                 else "Download your settings to keep a copy.")
    if sample and opened_revision not in (None, "new"):
        help_text = "Saving replaces the active settings and keeps the previous settings as a backup."
    parts.extend([
        f'<form method="post" action="{path}#results" rel="noopener">',
        f'<input type="hidden" name="token" value="{escape(token)}">',
        '<label for="settings">Settings JSON</label>',
        f'<p class="meta" id="draft-help">{escape(source)} {help_text}</p>',
        f'<textarea id="settings" name="settings" aria-describedby="draft-help" rows="12" spellcheck="false">'
        f'\n{escape(draft)}</textarea>',
        '<div class="actions"><button type="submit" name="action" value="grade">Grade settings</button>',
    ])
    if editor_label is None and folder.name in RULE_EDITORS:
        editor_label = RULE_EDITORS[folder.name][0]
    if editor_label:
        parts.append(f'<button class="secondary" type="submit" name="action" value="edit-rules" '
                     f'formaction="{path}">{escape(editor_label)}</button>')
    if prediction_available:
        parts.append(f'<button class="secondary" type="submit" name="action" value="open-prediction" '
                     f'formaction="{path}/predict">Predict this run</button>')
    if opened_revision is not None:
        parts.extend([f'<input type="hidden" name="revision" value="{escape(opened_revision)}">',
                      '<button class="secondary" type="submit" name="action" value="save">Save to workspace</button>'])
    if events_available:
        parts.extend([f'<button class="secondary" type="submit" name="action" value="events" '
                      f'formaction="{path}#event-log">Review event log</button>',
                      '<button class="secondary" type="submit" name="action" value="download-events">'
                      'Download event log</button>'])
    parts.extend([
        '<button class="secondary" type="submit" name="action" value="download">Download settings</button>',
        '<button class="secondary" type="submit" name="action" value="record">Download grade record</button></div>',
    ])
    if storefront:
        parts.append(network_rule_editor.connection_form(draft, path, connection))
    elif folder.name == "retention-001":
        parts.append(retention_rule_editor.object_form(draft, path, expiration_query))
    if next_exercise:
        parts.append('<details class="guide"><summary>Continue with this policy</summary>'
                     '<p>The next exercise asks the batch to verify its own output. Open a separate draft '
                     'using the settings currently in this editor.</p>'
                     f'<button class="secondary" type="submit" name="action" value="from-reports" '
                     f'formaction="{practice_url(next_exercise)}" formtarget="_blank">'
                     'Try the nightly output exercise (new tab)</button>')
        if next_prediction:
            parts.append(f'<button class="secondary" type="submit" name="action" value="from-reports-prediction" '
                         f'formaction="{practice_url(next_exercise)}/predict" formtarget="_blank">'
                         'Predict the nightly run first (new tab)</button>')
        parts.append('</details>')
    if snapshots:
        expanded = " open" if snapshot_name else ""
        parts.extend([f'<details class="guide"{expanded}><summary>Compare with saved settings</summary>',
                      '<label for="snapshot">Earlier settings file</label>',
                      '<select id="snapshot" class="history-select" name="snapshot">'])
        for item in snapshots:
            selected = " selected" if item.selection == snapshot_name else ""
            source_label = item.path.name
            if item.archive:
                _, stamp, identifier = item.archive.rsplit("-", 2)
                source_label = (f"Archived {stamp[:4]}-{stamp[4:6]}-{stamp[6:8]} · {identifier[:8]} · "
                                f"{source_label}")
            parts.append(f'<option value="{escape(item.selection)}"{selected}>{item.modified_utc} · '
                         f'{escape(source_label)}</option>')
        parts.append('</select><button class="secondary" type="submit" name="action" value="compare-snapshot">'
                     'Compare settings</button></details>')
    parts.append('</form>')
    if editor_error:
        parts.append(f'<p class="hint">Settings form unavailable. {escape(editor_error)}</p>')
    if log_section is not None:
        parts.append(log_section)
    parts.extend([
        '<section class="results" aria-labelledby="results"><div class="result-heading">'
        '<h2 id="results" tabindex="-1">Grading results</h2><a href="#settings">Edit settings</a></div>',
    ])
    if sample:
        parts.append(f'<p class="meta">Practice sample · {escape(sample.label)}</p>')
    if save_message:
        parts.append(f'<p class="hint" role="status">{escape(save_message)}</p>')
    if conflict:
        parts.append(f'<p><a href="{practice_url(folder)}" target="_blank" rel="noopener noreferrer">'
                     'Open the current attempt in a new tab</a></p>')
    with TemporaryDirectory(prefix="cloud-defense-browser-") as directory:
        settings = Path(directory) / "settings.json"
        settings.write_text(draft, encoding="utf-8")
        comparison_issue = None
        saved_events = ""
        try:
            current = evaluate(folder, settings)
        except (OSError, ValueError) as exc:
            report = {"message": str(exc)}
        else:
            try:
                if snapshot_name is not None:
                    baseline_path = next((item.path for item in snapshots if item.selection == snapshot_name), None)
                    if baseline_path is None:
                        raise ValueError("The selected file is no longer in this exercise's saved settings.")
                    baseline_kind = "saved"
                else:
                    baseline_path, baseline_kind = (sample.path, "sample") if sample else (folder / "starter.json", "starter")
                report = build_report(folder.name, current, evaluate(folder, baseline_path), baseline_kind=baseline_kind)
                if baseline_kind != "starter":
                    report["baseline_file"] = snapshot_name if snapshot_name is not None else baseline_path.name
            except (OSError, ValueError) as exc:
                comparison_issue = str(exc)
                report = build_report(folder.name, current)
            else:
                if snapshot_name is not None and events_available:
                    try:
                        renderer, field = event_export(load_grader(folder))
                        if field is not None:
                            journal = call_scenario(folder, renderer, decode_json(draft, "settings.json"))
                            saved_events = event_comparison(folder, renderer, field, event_rows(journal),
                                                            baseline_path, snapshot_name)
                    except (OSError, ValueError) as exc:
                        saved_events = f'<p class="hint">Event comparison unavailable. {escape(str(exc))}</p>'
    parts.extend(grade_summary(report))
    if comparison_issue:
        label = "Saved settings" if snapshot_name is not None else "Sample" if sample else "Starter"
        parts.append(f'<p class="hint">{label} comparison unavailable. {escape(comparison_issue)}</p>')
    parts.extend(grade_details(report, nested=True, folder=folder))
    if folder.name in ("s3-001", "s3-002") and "checks" in report:
        try:
            earlier = read_json(baseline_path) if "baseline" in report else None
            parts.append(permission_view(decode_json(draft, "settings.json"), report, previous=earlier,
                                         earlier_label=report.get("baseline_file", "starter.json")))
        except (ValueError, OSError) as exc:
            parts.append(f'<p class="hint">Folder permissions unavailable. {escape(str(exc))}</p>')
    if saved_events:
        parts.append(saved_events)
    parts.append("</section>")
    notes = walkthrough(folder)
    if notes:
        note_title, _, body = notes.partition("\n")
        parts.extend(['<details class="guide"><summary><h2>Walkthrough</h2></summary>',
                      f'<h3>{escape(note_title.removeprefix("# "))}</h3>',
                      guide_html(body, material_links(folder, notes)), "</details>"])
    parts.append("</main></body></html>")
    return "\n".join(parts)


def open_draft(folder, workspace, sample=None):
    active = workspace / folder.name / "settings.json"
    opened = "new"
    if active.is_file():
        data = active.read_bytes()
        opened = revision(data)
        if sample is None:
            try:
                return data.decode(json.detect_encoding(data)), "Draft copied from your active attempt.", opened
            except UnicodeDecodeError:
                source = "Draft copied from the starter because the active settings have an unreadable text encoding."
    else:
        source = "Draft copied from the starter."
    if sample:
        source = f"Draft copied from {sample.filename}."
    data = (sample.path if sample else folder / "starter.json").read_bytes()
    return data.decode(json.detect_encoding(data)), source, opened


def start_draft(folder, workspace):
    draft, source, _ = open_draft(folder, workspace)
    return draft, source


def form_header(fields, token, edit_workspace):
    headers = ("token", "action", "revision") if edit_workspace else ("token", "action")
    if any(len(fields.get(key, [])) != 1 for key in headers):
        raise ValueError("Submit one draft using the exercise form.")
    if not secrets.compare_digest(fields.pop("token")[0].encode(), token.encode()):
        raise PermissionError("Reopen the exercise and submit the current form.")
    action = fields.pop("action")[0]
    opened = fields.pop("revision")[0] if edit_workspace else None
    if opened is not None and not re.fullmatch(r"new|[0-9a-f]{64}", opened):
        raise ValueError("Reopen the current exercise form to save a draft.")
    return action, opened


def take_trace_fields(fields, names):
    if not any(key in fields for key in names):
        return None
    if any(len(fields.get(key, ())) != 1 for key in names):
        raise ValueError("Submit one value for each trace field.")
    return tuple(fields.pop(key)[0] for key in names)


def submitted_draft(payload, token, edit_workspace, *, rule_editor=False, trace_fields=(), events_available=False,
                    accepts_reports=False):
    fields = parse_qs(payload.decode("ascii"), keep_blank_values=True, strict_parsing=True,
                      encoding="utf-8", errors="strict", max_num_fields=MAX_FORM_BYTES if rule_editor else 5)
    action, opened = form_header(fields, token, edit_workspace)
    if action == "apply-rules" and rule_editor:
        return action, fields, opened
    snapshot = fields.pop("snapshot", [])
    if len(snapshot) > 1:
        raise ValueError("Select one earlier settings file.")
    query = take_trace_fields(fields, trace_fields)
    if set(fields) != {"settings"} or len(fields["settings"]) != 1:
        raise ValueError("Submit one draft using the exercise form.")
    if action == "compare-snapshot" and snapshot:
        return action, (fields["settings"][0], snapshot[0]), opened
    if action == "trace" and query is not None:
        return action, (fields["settings"][0], query), opened
    if (action not in ("grade", "download", "record") and not (action == "save" and edit_workspace)
            and not (action in ("events", "download-events") and events_available)
            and not (action == "from-reports" and accepts_reports)
            and not (action == "edit-rules" and rule_editor)):
        raise ValueError("Choose an action available on the exercise form.")
    return action, fields["settings"][0], opened


def make_server(catalog, workspace, evaluate, port=0, *, progress=None, edit_workspace=False):
    token = secrets.token_urlsafe(32)
    routes = {}
    available = {}
    sample_errors = {}
    materials = {}
    editors = dict(RULE_EDITORS)
    editor_errors = {}
    forecasts = {}
    questions = {}
    for folder in catalog.values():
        routes[practice_url(folder)] = (folder, None)
        try:
            prompts = prediction_prompts(folder)
        except (ValueError, OSError):
            prompts = {}
        if prompts:
            forecasts[practice_url(folder) + "/predict"] = (folder, None)
            questions[folder] = prompts
        try:
            choices = settings_form(folder)
        except (OSError, ValueError) as exc:
            editor_errors[folder] = str(exc)
        else:
            if choices is not None:
                editors[folder.name] = (choices.title, choices)
        try:
            available[folder] = practice_inputs(folder)
        except (OSError, ValueError) as exc:
            available[folder] = []
            sample_errors[folder] = str(exc)
        for sample in available[folder]:
            routes[practice_url(folder, sample)] = (folder, sample)
            if prompts:
                forecasts[practice_url(folder, sample) + "/predict"] = (folder, sample)
        for guide in (exercise_brief(folder), walkthrough(folder)):
            materials.update(material_links(folder, guide).values())

    @lru_cache(maxsize=len(catalog) or 1)
    def has_events(folder):
        try:
            event_renderer(folder)
        except (ValueError, OSError):
            return False
        return True

    def render(folder, sample, draft, source, **options):
        label, _ = editors.get(folder.name, (None, None))
        return exercise_page(folder, draft, source, token, evaluate, sample=sample, samples=available[folder],
                             samples_error=sample_errors.get(folder), events_available=has_events(folder),
                             editor_label=label, editor_error=editor_errors.get(folder),
                             next_exercise=catalog.get("s3-002") if folder.name == "s3-001" else None,
                             prediction_available=folder in questions, next_prediction=catalog.get("s3-002") in questions,
                             snapshots=saved_settings(workspace, folder.name, include_archives=True), **options)

    def render_worksheet(folder, sample, draft, opened, **options):
        alternatives = [(practice_url(folder, item) + "/predict", item.label) for item in available[folder]
                        if item != sample]
        brief = exercise_brief(folder)
        introduction, _, guide = brief.partition("\n")[2].strip().partition("\n\n")
        links = material_links(folder, brief)
        target = catalog.get("s3-002")
        continuation = practice_url(target) if folder.name == "s3-001" and target in questions else None
        return worksheet(folder, practice_url(folder, sample), draft, token, opened, STYLES, questions[folder],
                         continuation_path=continuation,
                         introduction_html=inline(introduction, links), guide=guide_html(guide, links),
                         sample_label=sample.label if sample else None, alternatives=alternatives, **options)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, message, *args):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def respond(self, status, body, mime="text/html", filename=None):
            # A JSON escape can decode to an isolated surrogate in a learner-provided label.
            data = body.encode("utf-8", errors="backslashreplace")
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                             "form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
            if filename:
                self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(filename, safe='')}")
            self.end_headers()
            self.wfile.write(data)

        def local_request(self):
            port = self.server.server_port
            hosts = self.headers.get_all("Host") or []
            origins = self.headers.get_all("Origin")
            authority = hosts[0] if len(hosts) == 1 else ""
            if port == 80 and ":" not in authority:
                authority += ":80"
            valid_origins = {"http://" + authority}
            if port == 80:
                valid_origins.add("http://" + authority.removesuffix(":80"))
            if authority in {f"127.0.0.1:{port}", f"localhost:{port}"} and (
                origins is None or (len(origins) == 1 and origins[0] in valid_origins)
            ):
                return True
            self.respond(403, "Open the local address printed by the runner.", "text/plain")
            return False

        def do_GET(self):
            if not self.local_request():
                return
            try:
                catalog_path, _, filter_query = self.path.partition("?")
                if catalog_path == "/":
                    query, selected = catalog_options(filter_query)
                    rows = progress(catalog, workspace) if progress is not None else ()
                    self.respond(200, index_page(catalog, rows, query=query, selected=selected,
                                                 prediction_folders=questions))
                elif self.path == "/replay":
                    self.respond(200, replay_page(token, STYLES))
                elif self.path == "/worksheets/open":
                    self.respond(200, open_worksheet_page(token, STYLES))
                elif self.path in forecasts:
                    folder, sample = forecasts[self.path]
                    draft, _, opened = open_draft(folder, workspace, sample)
                    self.respond(200, render_worksheet(folder, sample, draft, opened if edit_workspace else None))
                elif self.path in routes:
                    folder, sample = routes[self.path]
                    draft, source, opened = open_draft(folder, workspace, sample)
                    self.respond(200, render(folder, sample, draft, source,
                                             opened_revision=opened if edit_workspace else None))
                elif self.path in materials:
                    self.respond(200, materials[self.path].read_text(encoding="utf-8-sig"), "text/plain")
                else:
                    self.respond(404, "Exercise not found.", "text/plain")
            except (ValueError, OSError) as exc:
                self.respond(400, str(exc), "text/plain")

        def do_POST(self):
            if not self.local_request():
                return
            folder, sample = routes.get(self.path, (None, None))
            replay = self.path == "/replay"
            resume = self.path == "/worksheets/open"
            forecast = forecasts.get(self.path)
            upload = resume or replay
            if folder is None and not upload and forecast is None:
                self.respond(404, "Exercise not found.", "text/plain")
                return
            expected_type = "multipart/form-data" if upload else "application/x-www-form-urlencoded"
            if self.headers.get_content_type() != expected_type:
                self.respond(415, "Select the file on the upload page." if upload else
                             "Submit the settings using the exercise form.", "text/plain")
                return
            try:
                lengths = self.headers.get_all("Content-Length") or []
                if self.headers.get("Transfer-Encoding") or len(lengths) != 1:
                    raise ValueError("The form needs one content length.")
                size = int(lengths[0])
                limit = RECORD_FORM_BYTES if upload else MAX_FORM_BYTES
                if size < 0 or size > limit:
                    message = "The submitted form exceeds the 256 KiB limit."
                    if upload:
                        message = ("The worksheet exceeds 4 MiB. Use the predict command for a larger file." if resume
                                   else "The record upload exceeds 4 MiB. Use python lab.py replay FILE for a larger file.")
                    self.respond(413, message, "text/plain")
                    return
                data = self.rfile.read(size)
                if len(data) != size:
                    raise ValueError("Incomplete form. Submit your settings again.")
                if forecast is not None:
                    self.predict(*forecast, data)
                    return
                if resume:
                    self.resume_worksheet(data)
                    return
                if replay:
                    try:
                        record = uploaded_record(data, self.headers.get_boundary(), token)
                        result = replay_record(record, catalog, evaluate)
                    except PermissionError:
                        raise
                    except (OSError, ValueError) as exc:
                        self.respond(500 if isinstance(exc, GraderError) else 422, replay_page(token, STYLES, error=str(exc)))
                    else:
                        self.respond(200, replay_page(token, STYLES, result=result))
                    return
                _, editor = editors.get(folder.name, (None, None))
                action, draft, opened = submitted_draft(data, token, edit_workspace, rule_editor=editor is not None,
                                                       trace_fields=TRACE_FIELDS.get(folder.name, ()),
                                                       events_available=has_events(folder),
                                                       accepts_reports=folder.name == "s3-002" and sample is None)
                if action == "from-reports":
                    target_revision = open_draft(folder, workspace)[2] if edit_workspace else None
                    source = "Draft copied from the reports exercise."
                    if target_revision not in (None, "new"):
                        source += " Saving this policy will back up and replace the existing nightly output attempt."
                    self.respond(200, render(folder, None, draft, source, opened_revision=target_revision))
                    return
                trace_options = {}
                snapshot_name = None
                if action == "trace":
                    draft, query = draft
                    trace_options["connection" if folder.name == "network-001" else "expiration_query"] = query
                if action == "compare-snapshot":
                    draft, snapshot_name = draft
                if action == "apply-rules":
                    fields = draft
                    try:
                        draft = json.dumps(editor.read_rules(fields), indent=2)
                    except InvalidRule as exc:
                        self.respond(422, editor.editor_page(fields["settings"][0], token, opened, STYLES,
                                                             submitted=fields, error=str(exc), path=self.path))
                        return
                if action == "download":
                    self.respond(200, draft, "application/json", folder.name + "-settings.json")
                    return
                status = 200
                message = None
                log_section = None
                if action in ("events", "download-events"):
                    try:
                        renderer, field = event_export(load_grader(folder))
                        journal = call_scenario(folder, renderer, decode_json(draft, "settings.json"))
                        rows = event_rows(journal)
                    except (OSError, ValueError) as exc:
                        status = 500 if isinstance(exc, GraderError) else 422
                        log_section = event_section([], error=str(exc))
                    else:
                        if action == "download-events":
                            self.respond(200, journal, "application/x-ndjson", folder.name + "-events.jsonl")
                            return
                        log_section = event_section(rows)
                        prior = sample.path if sample else folder / "starter.json"
                        log_section += event_comparison(folder, renderer, field, rows, prior, prior.name)
                if action == "edit-rules":
                    try:
                        page = editor.editor_page(draft, token, opened, STYLES, path=self.path)
                    except ValueError as exc:
                        label = {"s3-001": "access rules", "network-001": "inbound rules"}.get(folder.name, "settings form")
                        status, message = 422, f"Could not open the {label}. {exc}"
                    else:
                        self.respond(200, page)
                        return
                if action == "record":
                    try:
                        record = make_record(folder, decode_json(draft, "settings.json"), evaluate)
                    except (OSError, ValueError) as exc:
                        status = 500 if isinstance(exc, GraderError) else 422
                        message = f"Could not create the grade record. {exc}"
                    else:
                        self.respond(200, json.dumps(record, indent=2), "application/json", folder.name + "-grade.json")
                        return
                if action == "save":
                    try:
                        opened, message = save_draft(folder, workspace, draft, opened, evaluate)
                    except AttemptChanged as exc:
                        status, message = 409, str(exc)
                    except GraderError as exc:
                        status, message = 500, f"Could not save this draft. {exc}"
                    except (OSError, ValueError) as exc:
                        status, message = 422, f"Could not save this draft. {exc}"
                self.respond(status, render(folder, sample, draft, "Showing your submitted draft.",
                                            opened_revision=opened, save_message=message, conflict=status == 409,
                                            log_section=log_section, snapshot_name=snapshot_name, **trace_options))
            except PermissionError as exc:
                self.respond(403, str(exc), "text/plain")
            except (OSError, ValueError) as exc:
                self.respond(400, str(exc), "text/plain")

        def resume_worksheet(self, data):
            try:
                sheet = uploaded_json(data, self.headers.get_boundary(), token, field="worksheet", label="worksheet")
                scenario = sheet.get("scenario") if isinstance(sheet, dict) else None
                folder = catalog.get(scenario) if isinstance(scenario, str) else None
                if folder not in questions:
                    raise ValueError("Choose a worksheet for an installed exercise with prediction questions.")
                answers = draft_answers(questions[folder], sheet.get("answers"))
                sample = next((item for item in available[folder] if item.filename == sheet.get("sample")), None)
                if "sample" in sheet and sample is None:
                    raise ValueError("The saved practice sample is unavailable in this exercise.")
                draft, source, opened = open_draft(folder, workspace, sample)
                if "settings" in sheet:
                    draft = json.dumps(sheet["settings"], indent=2)
                    source = "Using the settings in your worksheet."
                else:
                    source = f"This worksheet has no saved settings. {source}"
                # A resumed page must fit the same URL-encoded limit when all questions are answered.
                fields = {"settings": draft.replace("\n", "\r\n"), "action": "download-predictions", "token": token}
                if edit_workspace:
                    fields["revision"] = opened
                for name, prompt in questions[folder].items():
                    fields["answer-" + name] = max(prompt["choices"], key=lambda c: len(urlencode({"a": c})))
                if len(urlencode(fields)) > MAX_FORM_BYTES:
                    raise ValueError("These settings exceed the browser form limit. Use the CLI to compare this worksheet.")
                filled = sum(value is not None for value in answers.values())
                note = f"Resumed {filled} of {len(answers)} filled answers. {source}"
                if edit_workspace and opened != "new":
                    note += " Saving a different policy in the editor backs up and replaces your active settings."
                page = render_worksheet(folder, sample, draft, opened if edit_workspace else None,
                                        answers=answers, resume_note=note)
            except PermissionError:
                raise
            except (ValueError, OSError) as exc:
                self.respond(422, open_worksheet_page(token, STYLES, str(exc)))
                return
            self.respond(200, page)

        def predict(self, folder, sample, data):
            prompts = questions[folder]
            fields = parse_qs(data.decode("ascii"), keep_blank_values=True, strict_parsing=True,
                              encoding="utf-8", errors="strict", max_num_fields=len(prompts) + 5)
            action, opened = form_header(fields, token, edit_workspace)
            if action == "open-prediction":
                take_trace_fields(fields, TRACE_FIELDS.get(folder.name, ()))
            if action == "carry-report-predictions":
                source_prompts = questions.get(catalog.get("s3-001"))
                if folder.name != "s3-002" or sample is not None or not source_prompts:
                    raise ValueError("Continue to the nightly output worksheet from the first reports exercise.")
                draft, answers = prediction_submission(fields, source_prompts, "check-predictions")
                sheet = {"scenario": "s3-001", "settings": decode_json(draft, "settings.json"), "answers": answers}
                next_sheet = continue_report_predictions(source_prompts, prompts, sheet)
                carried = sum(value is not None for value in next_sheet["answers"].values())
                opened = open_draft(folder, workspace)[2] if edit_workspace else None
                note = f"Carried {carried} of {len(prompts)} predictions from the reports exercise on the same policy."
                if edit_workspace and opened != "new":
                    note += " Saving a different policy in the editor backs up and replaces your active nightly settings."
                self.respond(200, render_worksheet(folder, None, draft, opened, answers=next_sheet["answers"],
                                                   resume_note=note))
                return
            draft, answers = prediction_submission(fields, prompts, action)
            if action == "from-reports-prediction":
                if folder.name != "s3-002" or sample is not None:
                    raise ValueError("Open the nightly exercise from the reports editor.")
                opened = open_draft(folder, workspace)[2] if edit_workspace else None
            result = error = None
            status = 200
            if action in ("download-predictions", "download-draft"):
                try:
                    document = worksheet_document(folder.name, decode_json(draft, "settings.json"), prompts, answers,
                                                  partial=action == "download-draft")
                except ValueError as exc:
                    self.respond(422, render_worksheet(folder, sample, draft, opened, answers=answers,
                                                       error=f"Could not download this worksheet. {exc}"))
                    return
                if sample:
                    document["sample"] = sample.filename
                self.respond(200, json.dumps(document, indent=2), "application/json", folder.name + "-worksheet.json")
                return
            retry_names = None
            retry_unmeasured = 0
            if action in ("check-predictions", "retry-missed"):
                try:
                    result = compare_draft(folder, draft, prompts, answers, evaluate)
                    if action == "retry-missed":
                        retry_names = missed_predictions(result)
                        if retry_names:
                            retry_unmeasured = sum(row["matched"] is None for row in result["predictions"])
                            result = None
                except (ValueError, OSError) as exc:
                    status = 500 if isinstance(exc, GraderError) else 422
                    error = str(exc)
            self.respond(status, render_worksheet(folder, sample, draft, opened, answers=answers, result=result,
                                                 error=error, retry_names=retry_names, retry_unmeasured=retry_unmeasured))

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(catalog, workspace, evaluate, *, scenario=None, port=0, progress=None, edit_workspace=False, predict_first=False):
    if scenario is not None and scenario not in catalog:
        raise ValueError(f"Unknown scenario: {scenario}")
    if not 0 <= port <= 65535:
        raise ValueError("Choose a port between 0 and 65535.")
    if predict_first and (scenario is None or not prediction_prompts(catalog[scenario])):
        raise ValueError("Choose an exercise with a prediction worksheet, such as iam-001.")
    with make_server(catalog, workspace, evaluate, port, progress=progress, edit_workspace=edit_workspace) as server:
        route = "/practice/" + quote(scenario, safe="") if scenario is not None else "/"
        if predict_first:
            route += "/predict"
        print(f"Open http://127.0.0.1:{server.server_port}{route}", flush=True)
        print("Press Ctrl+C to stop local practice.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0

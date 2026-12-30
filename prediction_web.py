"""Present a private, optional prediction worksheet for the policy in the editor."""

from html import escape

from predictions import missed_predictions, prediction_accuracy
from report_html import page_header


def prediction_submission(fields, prompts, action):
    if len(fields.get("settings", [])) != 1:
        raise ValueError("Submit one policy with your predictions.")
    draft = fields.pop("settings")[0]
    if action in ("open-prediction", "from-reports-prediction"):
        if len(fields.pop("snapshot", [])) > 1 or fields:
            raise ValueError("Open the worksheet using the exercise form.")
        return draft, {}
    if action not in ("check-predictions", "retry-missed", "download-predictions", "download-draft"):
        raise ValueError("Use the prediction worksheet to submit your choices.")
    answers = {}
    for name in prompts:
        selections = fields.pop("answer-" + name, [])
        if len(selections) > 1:
            raise ValueError("Choose only one outcome per operation.")
        if selections:
            answers[name] = selections[0]
    if fields:
        raise ValueError("The worksheet contains an unknown field.")
    return draft, answers


def worksheet(folder, path, draft, token, opened, styles, prompts, *, answers=None, result=None, error=None,
              introduction_html="", guide="", sample_label=None, alternatives=(), retry_names=None, resume_note=None,
              retry_unmeasured=0, continuation_path=None):
    answers = answers or {}
    parts = page_header("Predict the policy outcomes", folder.name + " · Local practice", extra_styles=styles)
    parts.append('<a href="/">All exercises</a></header>')
    if introduction_html:
        parts.append(f'<p>{introduction_html}</p>')
    if guide:
        parts.append('<details class="guide"><summary>Read the case and requirements</summary>'
                     f'{guide}</details>')
    if sample_label:
        parts.append(f'<p class="meta">Practice sample · {escape(sample_label)}</p>')
    if resume_note:
        parts.append(f'<p class="hint" id="resume-status" tabindex="-1" role="status">{escape(resume_note)}</p>')
        first_blank = next((i for i, name in enumerate(prompts, 1) if answers.get(name) is None), None)
        if first_blank is not None:
            parts.append(f'<a href="#question-{first_blank}">Go to the first unanswered prediction</a>')
    if result is None:
        parts.append('<p>Read the policy and predict what each operation will do.</p>')
    expanded = " open" if result is None else ""
    parts.extend([f'<details{expanded} class="guide"><summary>Policy for this run</summary>',
                  f'<pre>{escape(draft)}</pre></details>'])
    hidden = (f'<input type="hidden" name="token" value="{escape(token)}">'
              f'<textarea hidden name="settings">\n{escape(draft)}</textarea>')
    if opened is not None:
        hidden += f'<input type="hidden" name="revision" value="{escape(opened)}">'
    if error:
        parts.append(f'<p class="hint" id="prediction-results" tabindex="-1" role="alert">{escape(error)}</p>')
    if result is not None:
        policy = result["policy"]
        parts.append('<section aria-labelledby="prediction-results">'
                     '<h2 id="prediction-results" tabindex="-1">Prediction results</h2>'
                     f'<p><strong>{prediction_accuracy(result)}</strong></p>'
                     f'<p>Policy grade: {policy["passed"]} of {policy["total"]} requirements passed.</p>')
        if policy["unavailable"]:
            parts.append(f'<p>{policy["unavailable"]} policy observations unavailable.</p>')
        for row in result["predictions"]:
            outcome = ("Unmeasured" if row["matched"] is None else "Matched" if row["matched"] else "Missed")
            observed = row["observed"] if row["observed"] is not None else "unavailable"
            parts.append(f'<article><h3>{escape(row["check"])}</h3><p>{outcome} · '
                         f'Your prediction: {escape(row["predicted"])} · Observed: {escape(observed)} · '
                         f'Required: {escape(row["required"])}</p><p>{escape(row["evidence"])}</p></article>')
        parts.append('</section>')
        parts.append(f'<form method="post" action="{path}/predict" rel="noopener">{hidden}')
        for name, value in answers.items():
            parts.append(f'<input type="hidden" name="answer-{escape(name)}" value="{escape(value)}">')
        if missed_predictions(result):
            parts.append(f'<button type="submit" name="action" value="retry-missed" '
                         f'formaction="{path}/predict#prediction-results">Retry missed predictions</button>')
        if continuation_path:
            parts.append(f'<button type="submit" class="secondary" name="action" value="carry-report-predictions" '
                         f'formaction="{escape(continuation_path)}/predict#resume-status" formtarget="_blank">'
                         'Continue predictions in the nightly exercise (new tab)</button>')
        parts.append('<button type="submit" class="secondary" name="action" value="download-predictions">'
                     'Download completed worksheet</button></form>')
    else:
        parts.append(f'<form method="post" action="{path}/predict#prediction-results">{hidden}')
        if retry_names:
            parts.append('<h2 id="prediction-results" tabindex="-1">Retry missed predictions</h2>'
                         f'<p>{len(retry_names)} of {len(prompts)} predictions to revisit. '
                         'Your other answers carry forward.</p>')
            if retry_unmeasured:
                parts.append(f'<p>Predictions with unavailable evidence: {retry_unmeasured}. '
                             'Their answers will be checked again with your next submission.</p>')
        for index, (name, prompt) in enumerate(prompts.items(), 1):
            if retry_names and name not in retry_names:
                parts.append(f'<input type="hidden" name="answer-{escape(name)}" value="{escape(answers[name])}">')
                continue
            parts.append(f'<fieldset><legend id="question-{index}" tabindex="-1">{escape(prompt["question"])}</legend>')
            for choice in prompt["choices"]:
                checked = " checked" if not retry_names and choice == answers.get(name) else ""
                parts.append(f'<label><input type="radio" name="answer-{escape(name)}" '
                             f'value="{escape(choice)}"{checked} required> {escape(choice)}</label>')
            parts.append('</fieldset>')
        parts.append('<button type="submit" name="action" value="check-predictions">Check predictions</button> '
                     '<button type="submit" class="secondary" name="action" value="retry-missed">'
                     'Check and retry without revealing answers</button> '
                     f'<button type="submit" class="secondary" name="action" value="download-draft" '
                     f'formaction="{path}/predict#prediction-results" formnovalidate>Download unfinished worksheet</button></form>')
    parts.append(f'<form method="post" action="{path}">{hidden}<button class="secondary" type="submit" '
                 'name="action" value="grade">Open this policy in the editor</button></form>')
    if alternatives:
        parts.append('<details><summary>Try another policy</summary><ul>')
        for route, label in alternatives:
            parts.append(f'<li><a href="{escape(route)}" target="_blank" rel="noopener noreferrer">'
                         f'{escape(label)} (new tab)</a></li>')
        parts.append('</ul></details>')
    parts.append('<p><a href="/worksheets/open">Open a saved worksheet</a></p></main></body></html>')
    return "\n".join(parts)


def open_worksheet_page(token, styles, error=None):
    parts = page_header("Open a saved worksheet", "Local practice", extra_styles=styles)
    parts.append('<a href="/">All exercises</a></header>')
    if error:
        parts.append(f'<p class="hint" id="resume-status" tabindex="-1" role="alert">{escape(error)}</p>')
    parts.append('<form method="post" action="/worksheets/open#resume-status" enctype="multipart/form-data">'
                 f'<input type="hidden" name="token" value="{escape(token)}">'
                 '<label for="worksheet-file">Worksheet JSON</label>'
                 '<p id="worksheet-help">Choose a worksheet from the browser or CLI to continue with its saved answers.</p>'
                 '<input type="file" id="worksheet-file" name="worksheet" aria-describedby="worksheet-help" '
                 'accept=".json,application/json" required><button type="submit">Open worksheet</button>'
                 '</form></main></body></html>')
    return "\n".join(parts)

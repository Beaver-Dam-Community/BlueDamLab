"""Replay a learner-selected JSON file through the installed grading scripts."""

import re
import secrets
from email import policy
from email.parser import BytesParser
from html import escape
from urllib.parse import quote

from lab_json import decode_json
from report_html import grade_details, grade_summary, page_header


RECORD_FORM_BYTES = 4 * 1024 * 1024


def uploaded_record(data, boundary, token):
    return uploaded_json(data, boundary, token, field="record", label="grade record")


def uploaded_json(data, boundary, token, *, field, label):
    if not isinstance(boundary, str) or not re.fullmatch(r"[A-Za-z0-9'()+_,./:=? -]{1,70}", boundary):
        raise ValueError("Reselect the JSON file and submit the form.")
    header = f'Content-Type: multipart/form-data; boundary="{boundary}"\r\n\r\n'.encode("ascii")
    try:
        message = BytesParser(policy=policy.default).parsebytes(header + data)
    except RecursionError as exc:
        raise ValueError("Submit a single JSON file without nested form parts.") from exc
    if message.defects or not message.is_multipart():
        raise ValueError("The upload is incomplete. Reselect the file.")
    fields = {}
    for part in message.iter_parts():
        key = part.get_param("name", header="content-disposition")
        if (part.is_multipart() or part.defects or part.get_content_disposition() != "form-data"
                or key not in ("token", field) or key in fields):
            raise ValueError("Submit one JSON file using the upload form.")
        value = part.get_payload(decode=True)
        if not isinstance(value, bytes):
            raise ValueError("Select a regular JSON file.")
        fields[key] = value
    if set(fields) != {"token", field} or not fields[field]:
        raise ValueError(f"Select one JSON {label}.")
    if not secrets.compare_digest(fields["token"], token.encode()):
        raise PermissionError("Reopen the upload form and select your file again.")
    return decode_json(fields[field], label)


def replay_page(token, styles, *, result=None, error=None):
    parts = page_header("Regrade a saved record", "Local practice", extra_styles=styles)
    parts.append('<a class="back" href="/">All exercises</a></header>')
    if error:
        parts.append(f'<section><h2 id="record-result" tabindex="-1">Unable to regrade</h2>'
                     f'<p class="error">{escape(error)}</p></section>')
    if result is not None:
        matched = result["settings_match"] and result["grade_matches"]
        title = "Record reproduced" if matched else "Record differs"
        scenario = result["scenario"]
        parts.append(f'<section aria-labelledby="record-result"><h2 id="record-result" tabindex="-1">{title}</h2>'
                     f'<p><a href="/practice/{quote(scenario, safe="")}">Open exercise {escape(scenario)}</a></p>')
        if not result["settings_match"]:
            parts.append('<p>Settings differ from the recorded checksum.</p>')
        if not result["grade_matches"]:
            parts.append('<p>The recorded report differs from the fresh grade.</p>')
        if result["changed_checks"]:
            parts.append('<p>Changed checks</p><ul>')
            parts.extend(f'<li>{escape(name)}</li>' for name in result["changed_checks"])
            parts.append('</ul>')
        parts.extend(grade_summary(result["grade"]))
        parts.extend(grade_details(result["grade"], nested=True))
        parts.append('</section>')
    parts.extend([
        '<form action="/replay#record-result" method="post" enctype="multipart/form-data">',
        f'<input type="hidden" name="token" value="{escape(token)}">',
        '<label for="record">Grade record JSON</label>',
        '<p id="record-help">Choose a downloaded grade record. The local runner grades a temporary copy '
        'with the installed exercise.</p>',
        '<input id="record" name="record" type="file" accept=".json,application/json" required '
        'aria-describedby="record-help"><button type="submit">Regrade file</button>',
        '</form></main></body></html>',
    ])
    return "\n".join(parts)

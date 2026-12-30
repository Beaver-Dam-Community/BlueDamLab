"""Display the JSON Lines evidence produced by a local scenario."""

import json
from html import escape

from lab_json import read_json
from scenario_runtime import call_scenario, event_changes, event_rows


def event_section(rows, *, error=None):
    parts = ['<section class="guide" aria-labelledby="event-log"><h2 id="event-log" tabindex="-1">Event log</h2>']
    if error:
        parts.append(f'<p class="error" role="alert">Could not read the event log. {escape(error)}</p>')
    elif not rows:
        parts.append('<p>No events were recorded for this draft.</p>')
    else:
        count = len(rows)
        parts.append(f'<p>{count} event{"s" if count != 1 else ""} in the local replay.</p>')
        for number, event in enumerate(rows, 1):
            labels = [event.get(field) for field in ("eventName", "eventID", "delivery", "queue", "worker")]
            title = " · ".join(item for item in labels if isinstance(item, str) and item) or f"Event {number}"
            parts.extend([f'<details><summary>{escape(title)}</summary>',
                          f'<pre><code>{escape(json.dumps(event, ensure_ascii=False, indent=2))}</code></pre></details>'])
    return "".join([*parts, '</section>'])


def event_comparison(folder, render, field, rows, prior, label):
    if field is None:
        return ""
    parts = [f'<details class="guide"><summary>Event changes from {escape(label)}</summary>']
    try:
        previous = call_scenario(folder, render, read_json(prior))
        changes = event_changes(event_rows(previous), rows, field)
    except (OSError, ValueError) as exc:
        parts.append(f'<p class="hint">Comparison unavailable. {escape(str(exc))}</p></details>')
        return "".join(parts)
    if not changes:
        parts.append('<p>No events changed.</p>')
    else:
        for change in changes:
            parts.append(f'<details><summary>{escape(change["id"])} · {escape(change["change"])}</summary>')
            for key, title in (("before", "Before"), ("after", "After")):
                row = change[key]
                if row is None:
                    parts.append(f'<p><strong>{title}</strong> · No event recorded.</p>')
                else:
                    payload = escape(json.dumps(row, ensure_ascii=False, indent=2))
                    parts.append(f'<p><strong>{title}</strong></p><pre><code>{payload}</code></pre>')
            parts.append('</details>')
    return "".join([*parts, '</details>'])

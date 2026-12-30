"""Read and render local exercise catalog filters."""

from html import escape
from urllib.parse import parse_qs


PROGRESS = {
    "all": "All progress",
    "not_started": "Never started",
    "in_progress": "In progress",
    "passed": "Passed",
    "unavailable": "Grade unavailable",
    "archived": "Archived only",
}


def catalog_options(query):
    fields = parse_qs(query, keep_blank_values=True, encoding="utf-8", errors="strict", max_num_fields=2)
    if fields.keys() - {"q", "progress"} or any(len(values) != 1 for values in fields.values()):
        raise ValueError("Use one search and one progress filter on the catalog.")
    terms = fields.get("q", [""])[0].strip()
    progress = fields.get("progress", ["all"])[0]
    if progress not in PROGRESS:
        raise ValueError("Select a progress option from the exercise catalog.")
    return terms, progress


def progress_matches(row, selected):
    state = row["status"] if row else "not_started"
    if state == "not_started" and row and row.get("archives"):
        state = "archived"
    return selected == "all" or selected == state


def filter_form(query, selected):
    parts = ['<form action="/" method="get" role="search" aria-label="Filter exercises" class="catalog-filters">',
             '<div><label for="catalog-search">Search exercises</label>'
             f'<input id="catalog-search" type="search" name="q" value="{escape(query)}"></div>',
             '<div><label for="catalog-progress">Progress</label><select id="catalog-progress" name="progress">']
    for key, label in PROGRESS.items():
        chosen = " selected" if key == selected else ""
        parts.append(f'<option value="{key}"{chosen}>{label}</option>')
    parts.append('</select></div><button type="submit">Apply filters</button></form>')
    return "".join(parts)

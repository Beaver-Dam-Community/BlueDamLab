"""Shared page frame for the local rule editors."""

from html import escape

from report_html import page_header


STYLES = """
.rule-row { min-width: 0; border: 1px solid #b7c9c0; border-radius: .35rem; margin: .7rem 0; padding: .6rem .9rem .9rem; }
.rule-row legend { padding: 0 .3rem; font-weight: 600; }
.rule-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(9rem, 100%), 1fr)); gap: .7rem; }
.rule-fields label { font-size: .9rem; }
.rule-fields select, .rule-fields input { display: block; width: 100%; min-height: 2.65rem; margin-top: .25rem; font: inherit; color: inherit; background: white; border: 1px solid #798d83; border-radius: .2rem; }
.rule-fields select:focus-visible, .rule-fields input:focus-visible { outline: 3px solid #286c59; outline-offset: 2px; }
.rule-actions { display: flex; flex-wrap: wrap; align-items: center; gap: .65rem; }
.rule-actions form { margin: 0; }
.choice-check { display: flex; align-items: center; gap: .45rem; min-height: 2.5rem; font-size: 1rem; font-weight: 400; }
.choice-check input { flex: none; }
.choice-check input:focus-visible { outline: 3px solid #286c59; outline-offset: 2px; }
"""


class InvalidRule(ValueError):
    """The learner can correct these entries on the same form."""


def retained_choices(original, selected, choices):
    selected = set(selected)
    kept = [value for value in original if value in selected]
    already_kept = set(kept)
    return kept + [value for value in choices if value in selected and value not in already_kept]


def rule_form(title, scenario, introduction, rows, draft, token, opened, common_styles, *, error=None, path=None):
    path = escape(path or "/practice/" + scenario)
    hidden = f'<input type="hidden" name="token" value="{escape(token)}">'
    if opened is not None:
        hidden += f'<input type="hidden" name="revision" value="{escape(opened)}">'
    parts = page_header(title, scenario + " · Local practice", extra_styles=common_styles + STYLES)
    parts.append(f'<p>{escape(introduction)}</p></header>')
    if error:
        parts.append(f'<p role="alert" id="results" tabindex="-1" class="error">{escape(error)}</p>')
    parts.extend([f'<form id="rules" method="post" action="{path}#results">{hidden}', *rows,
                  '</form><div class="rule-actions">',
                  '<button form="rules" type="submit" name="action" value="apply-rules">Apply and grade</button>',
                  f'<form method="post" action="{path}#settings">{hidden}',
                  f'<input type="hidden" name="settings" value="{escape(draft)}">',
                  '<button class="secondary" type="submit" name="action" value="grade">Return without changes</button>',
                  '</form></div></main></body></html>'])
    return "\n".join(parts)

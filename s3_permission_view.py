"""Show the scope of the compact S3 policy alongside the measured object operations."""

from html import escape

from s3_rules import folder_permissions


def permission_view(policy, report, *, previous=None, earlier_label=None):
    current = folder_permissions(policy)
    earlier = folder_permissions(previous) if previous is not None else {}
    targets = {}
    for number, check in enumerate(report["checks"], 1):
        operation = check.get("operation")
        if operation:
            key = (operation["actor"].lower(), operation["action"].lower(), operation["resource"].split("/")[0])
            targets[key] = number
    changes = sum(earlier[key] != value for key, value in current.items()) if earlier else 0
    extra = sum(earlier[key] != value for key, value in current.items() if key not in targets) if earlier else 0
    parts = ['<details class="access-map"><summary>Inspect all folder permissions</summary>',
             '<p>These permissions apply to each folder. The grade runs the linked operations on individual objects.</p>']
    if earlier:
        parts.append(f'<p>Compared with {escape(earlier_label)}: {changes} of 12 permissions changed. '
                     f'Changes outside the graded operations: {extra}.</p>')
    parts.append('<table><thead><tr><th scope="col">Permission</th>')
    if earlier:
        parts.append('<th scope="col">Earlier</th>')
    parts.append('<th scope="col">This draft</th></tr></thead><tbody>')
    for key, outcome in current.items():
        role, action, folder = key
        number = targets.get(key)
        scope = f'<a href="#check-{number}">See graded operation</a>' if number else 'Outside the graded operations'
        parts.append(f'<tr><th scope="row">{role.capitalize()} {action} <code>{folder}/</code>'
                     f'<small>{scope}</small></th>')
        if earlier:
            parts.append(f'<td>{earlier[key]}</td>')
        value = f'<strong>{outcome}</strong>' if earlier and earlier[key] != outcome else outcome
        parts.append(f'<td>{value}</td></tr>')
    parts.append('</tbody></table></details>')
    return "".join(parts)

"""Render the Markdown elements used in the bundled exercise briefs."""

import re
from html import escape
from urllib.parse import quote


INLINE = re.compile(r"`([^`\n]+)`|\[([^\]\n]+)\]\(([^)\s]+)\)|\*\*([^*\n]+)\*\*")


def linked_material(folder, destination):
    """Only link named text fixtures or guides inside this exercise's source folder."""
    if not re.fullmatch(r"(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.(?:json|csv|md)", destination):
        return None
    path = (folder / destination).resolve()
    if not path.is_relative_to(folder.resolve()) or not path.is_file():
        return None
    return "/materials/" + quote(folder.name, safe="") + "/" + destination, path


def material_links(folder, brief):
    links = {}
    for match in INLINE.finditer(brief):
        destination = match.group(3)
        if destination:
            material = linked_material(folder, destination)
            if material:
                links[destination] = material
    return links


def inline(text, links):
    parts = []
    start = 0
    for match in INLINE.finditer(text):
        parts.append(escape(text[start:match.start()]))
        code, label, destination, strong = match.groups()
        if code is not None:
            parts.append(f"<code>{escape(code)}</code>")
        elif strong is not None:
            parts.append(f"<strong>{escape(strong)}</strong>")
        else:
            url = links[destination][0] if destination in links else ""
            if destination.startswith("https://"):
                url = destination
            if url:
                parts.append(f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">{escape(label)}</a>')
            else:
                parts.append(escape(label))
        start = match.end()
    parts.append(escape(text[start:]))
    return "".join(parts)


def text_block(lines, links):
    if not lines:
        return ""
    if all(line.startswith("|") and line.endswith("|") for line in lines) and len(lines) >= 2:
        rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in lines]
        if all(re.fullmatch(r":?-{3,}:?", cell) for cell in rows[1]):
            header = "".join(f'<th scope="col">{inline(cell, links)}</th>' for cell in rows[0])
            body = "".join("<tr>" + "".join(f"<td>{inline(cell, links)}</td>" for cell in row) + "</tr>"
                           for row in rows[2:])
            return f"<table><thead><tr>{header}</tr></thead><tbody>{body}</tbody></table>"
    if all(line.startswith("- ") for line in lines):
        return "<ul>" + "".join(f"<li>{inline(line[2:], links)}</li>" for line in lines) + "</ul>"
    if all(re.match(r"\d+\. ", line) for line in lines):
        return "<ol>" + "".join(f"<li>{inline(line.split('. ', 1)[1], links)}</li>" for line in lines) + "</ol>"
    return "<p>" + inline(" ".join(lines), links) + "</p>"


def guide_html(body, links):
    parts = []
    lines = []
    fenced = False
    for line in body.splitlines():
        if line.startswith("```"):
            if fenced:
                parts.append("<pre><code>" + escape("\n".join(lines)) + "</code></pre>")
            else:
                parts.append(text_block(lines, links))
            lines = []
            fenced = not fenced
        elif fenced:
            lines.append(line)
        elif line.startswith(("## ", "### ")) or not line.strip():
            parts.append(text_block(lines, links))
            lines = []
            if line.strip():
                marker, _, label = line.partition(" ")
                level = len(marker) + 1
                parts.append(f"<h{level}>" + inline(label, links) + f"</h{level}>")
        else:
            lines.append(line.strip())
    if fenced:
        parts.append("<pre><code>" + escape("\n".join(lines)) + "</code></pre>")
    else:
        parts.append(text_block(lines, links))
    return "\n".join(part for part in parts if part)

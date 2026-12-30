"""Render measured access checks as a Mermaid diagram for Markdown."""


def label(text: str) -> str:
    # Keep labels inside quoted Mermaid strings, including contributor-provided text.
    return "".join(c if c.isalnum() or c in " /._-" else f"#{ord(c)};" for c in " ".join(text.split()))


def access_diagram(report: dict) -> str:
    checks = report["checks"]
    if not any("operation" in check for check in checks):
        raise ValueError("A diagram needs an actor, action and resource for at least one check in this scenario.")
    description = "Arrows link actors to resources. Labels give the action, observation and required result."
    reviews = [check for check in checks if "operation" not in check]
    if reviews:
        description += " Other requirements show their grading status separately."
    if "baseline" in report:
        description += f" Observations run from the {report['baseline']} settings to the current settings."
    lines = ["```mermaid", "flowchart LR", "    accTitle: Local access checks", f"    accDescr: {description}"]
    nodes = {}

    def node(kind, name):
        key = (kind, name)
        if key not in nodes:
            identifier = f"n{len(nodes) + 1}"
            nodes[key] = identifier
            lines.append(f'    {identifier}["{label(name)}"]')
        return nodes[key]

    for check in (row for row in checks if "operation" in row):
        operation = check["operation"]
        actor = node("actor", operation["actor"])
        resource = node("resource", operation["resource"])
        observed = check["observed"] or "unavailable"
        result = f"{operation['action']} / {observed}"
        if "baseline" in report:
            before = check[report["baseline"]]["observed"] or "unavailable"
            result = f"{operation['action']} / {before} to {observed}"
        result += f" / expected {check['expected']}"
        lines.append(f'    {actor} -->|"{label(result)}"| {resource}')
    if reviews:
        lines.append('    subgraph reviews["Other requirements"]')
        for index, check in enumerate(reviews, 1):
            state = "unavailable" if check["status"] == "error" else check["status"]
            if "baseline" in report:
                previous = check[report["baseline"]]["status"]
                state = f"{'unavailable' if previous == 'error' else previous} to {state}"
            lines.append(f'        review{index}["{label(check["name"])} / {state}"]')
        lines.append("    end")
    lines.append("```")
    return "\n".join(lines)

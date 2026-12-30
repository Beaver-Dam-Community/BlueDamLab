"""Select optional practice prompts using the check name and measured outcome."""

from lab_json import read_json


def load_hints(folder, expected):
    path = folder / "hints.json"
    if not path.exists():
        return {}
    prompts = read_json(path)
    if not isinstance(prompts, dict) or not prompts:
        raise ValueError("Map at least one check name to its observed outcomes in hints.json.")
    for name, outcomes in prompts.items():
        if name not in expected:
            raise ValueError(f"Unknown check {name!r} in hints.json.")
        if not isinstance(outcomes, dict) or not outcomes:
            raise ValueError(f"Provide at least one failed outcome for {name!r} in hints.json.")
        for observed, steps in outcomes.items():
            if not observed.strip() or observed == expected[name]:
                raise ValueError(f"Use a failed observation for {name!r} in hints.json.")
            if not isinstance(steps, list) or len(steps) != 2 or not all(isinstance(s, str) and s.strip() for s in steps):
                raise ValueError(f"Provide two nonempty prompts for {name!r}, {observed!r} in hints.json.")
    return prompts


def hints_for_report(folder, report):
    checks = report.get("checks", ())
    if not checks or not any(c["status"] == "failed" for c in checks):
        return {}
    authored = load_hints(folder, {c["name"]: c["expected"] for c in checks})
    return {c["name"]: authored[c["name"]][c["observed"]] for c in checks
            if c["status"] == "failed" and c["observed"] in authored.get(c["name"], {})}


def show_hints(folder, report, step):
    prompts = hints_for_report(folder, report)
    if report["status"] == "passed":
        print("All checks passed. No hints are needed.")
    for check in report["checks"]:
        if check["status"] == "error":
            print(f"[Unavailable] {check['name']}\n  {check['evidence']}")
        elif check["status"] == "failed":
            steps = prompts.get(check["name"])
            if steps:
                message = steps[step - 1]
            elif step == 1:
                message = check["hint"] or "Compare the observed and required results for this check."
            else:
                message = "This check has one hint. Review its evidence or open the walkthrough."
            print(f"{check['name']} · Hint {step}\n  {message}")
    return 2 if report["summary"]["unavailable"] else 0

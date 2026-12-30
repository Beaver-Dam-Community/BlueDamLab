"""Result shared by the CLI and scenario graders."""

from dataclasses import asdict, dataclass
from typing import Optional


class GraderError(ValueError):
    """Bundled scenario code could not run to completion."""


@dataclass(frozen=True)
class Operation:
    actor: str
    action: str
    resource: str

    def __post_init__(self):
        if not all(isinstance(value, str) and value.strip() for value in (self.actor, self.action, self.resource)):
            raise GraderError("An operation needs an actor, an action and a resource.")


@dataclass(frozen=True)
class Check:
    name: str
    expected: str
    observed: Optional[str]
    hint: str
    evidence: str = ""
    operation: Optional[Operation] = None

    def __post_init__(self):
        for field in ("name", "expected"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise GraderError(f"The grader must provide a nonempty {field} for each check.")
        if self.observed is not None and (not isinstance(self.observed, str) or not self.observed.strip()):
            raise GraderError(f"Check '{self.name}' requires an observed result or None when unavailable.")
        if not isinstance(self.hint, str) or not isinstance(self.evidence, str):
            raise GraderError(f"Check '{self.name}' requires text for its hint and evidence.")
        if self.operation is not None and not isinstance(self.operation, Operation):
            raise GraderError(f"Check '{self.name}' needs an Operation to describe an access path.")

    @property
    def passed(self) -> bool:
        return self.observed is not None and self.expected == self.observed

    @property
    def status(self) -> str:
        if self.observed is None:
            return "error"
        return "passed" if self.passed else "failed"


def validate_checks(checks: list[Check]) -> None:
    if not isinstance(checks, list) or not checks or not all(isinstance(item, Check) for item in checks):
        raise ValueError("The grader must return a nonempty list of Check results.")
    if len({item.name for item in checks}) != len(checks):
        raise ValueError("The grader returned duplicate check names. Give each requirement its own name.")


def build_report(scenario: str, checks: list[Check], baseline: Optional[list[Check]] = None,
                 *, baseline_kind: str = "starter") -> dict:
    """Build a JSON-compatible local grade without printing or accessing a workspace."""
    validate_checks(checks)
    previous = {}
    if baseline is not None:
        if baseline_kind not in ("starter", "saved", "sample"):
            raise ValueError("Choose starter or saved as the comparison source.")
        validate_checks(baseline)
        previous = {check.name: check for check in baseline}
        if {c.name: (c.expected, c.operation) for c in baseline} != {c.name: (c.expected, c.operation) for c in checks}:
            raise ValueError("Cannot compare runs with different requirements.")

    passed = sum(check.passed for check in checks)
    unavailable = sum(check.status == "error" for check in checks)
    failed = len(checks) - passed - unavailable
    status = "failed" if failed else "passed"
    rows = []
    for check in checks:
        row = {
            "name": check.name,
            "expected": check.expected,
            "observed": check.observed,
            "passed": check.passed,
            "status": check.status,
            "hint": "" if check.passed else check.hint,
            "evidence": check.evidence,
        }
        if check.operation is not None:
            row["operation"] = asdict(check.operation)
        if previous:
            before = previous[check.name]
            row[baseline_kind] = {"status": before.status, "observed": before.observed, "evidence": before.evidence}
        rows.append(row)

    report = {
        "scenario": scenario,
        "mode": "local",
        "status": "error" if unavailable else status,
        "summary": {"total": len(checks), "passed": passed, "failed": failed, "unavailable": unavailable},
        "checks": rows,
    }
    if previous:
        report["baseline"] = baseline_kind
    return report

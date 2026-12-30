"""A small, runnable example of the scenario grading contract."""

from grading import Check


def grade(settings):
    if not isinstance(settings, dict) or set(settings) != {"readers"}:
        raise ValueError("Provide a readers array.")
    readers = settings["readers"]
    if not isinstance(readers, list) or any(group not in ("finance", "guests") for group in readers):
        raise ValueError("Each entry in readers must be finance or guests.")
    return [
        Check("Guest download", "deny", "allow" if "guests" in readers else "deny",
              "Check whether guests still have read access."),
        Check("Monthly finance download", "allow", "allow" if "finance" in readers else "deny",
              "Finance needs access to the monthly export."),
    ]

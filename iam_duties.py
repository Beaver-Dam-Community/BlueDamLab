"""Role, action and assignment schema used by the local IAM rehearsal."""

# The matrix is also the complete set of operations modeled by this exercise.
ROLES = ("release-operator", "access-owner")
DUTIES = {
    "view-status": ROLES,
    "publish-release": ("release-operator",),
    "update-access": ("access-owner",),
}
RESOURCES = {"view-status": "Release status", "publish-release": "Approved release", "update-access": "Access register"}


def validate(settings):
    if not isinstance(settings, dict) or set(settings) != {"policies", "assignments"}:
        raise ValueError("Provide policies and assignments.")
    policies = settings["policies"]
    if not isinstance(policies, dict):
        raise ValueError("Provide a policies object mapping policy names to action arrays.")
    for name, actions in policies.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Each policy needs a nonempty name.")
        if not isinstance(actions, list) or any(
            not isinstance(action, str) or action not in DUTIES
            for action in actions
        ):
            raise ValueError(f"Policy {name} must list actions from view-status, publish-release and update-access.")

    assignments = settings["assignments"]
    if not isinstance(assignments, dict) or set(assignments) != set(ROLES):
        raise ValueError("Provide assignments for both release-operator and access-owner.")

    for role in ROLES:
        assigned = assignments[role]
        if not isinstance(assigned, list) or any(
            not isinstance(name, str) or name not in policies for name in assigned
        ):
            raise ValueError(f"Each assignment for {role} must name a policy defined in policies.")

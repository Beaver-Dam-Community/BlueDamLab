"""Evaluate simulated authentication decisions for an analyst and an import job."""

from grading import Check


def grade(settings):
    if not isinstance(settings, dict) or set(settings) != {"analyst_requirement", "import_methods"}:
        raise ValueError("Provide analyst_requirement and import_methods.")
    requirement = settings["analyst_requirement"]
    if requirement not in ("password", "enrolled-factor", "any-completed-challenge", "completed-challenge", "disabled"):
        raise ValueError("Set analyst_requirement to password, enrolled-factor, any-completed-challenge, "
                         "completed-challenge or disabled.")
    methods = settings["import_methods"]
    supported_methods = ("verified-workload-identity", "password")
    if not isinstance(methods, list) or any(method not in supported_methods for method in methods):
        raise ValueError("List verified-workload-identity or password in import_methods.")

    def analyst(name, attempt, enrolled, proof_for, expected, hint):
        satisfied = {
            "password": True,
            "enrolled-factor": enrolled,
            "any-completed-challenge": proof_for is not None,
            "completed-challenge": proof_for == attempt,
            "disabled": False,
        }
        proof = f"Challenge completed for {proof_for}." if proof_for else "No completed challenge on record."
        evidence = (f"Sign-in {attempt}. Password verified. Factor {'registered' if enrolled else 'unregistered'}. "
                    f"{proof} Policy: {requirement}.")
        return Check(name, expected, "allow" if satisfied[requirement] else "deny", hint, evidence)

    def job(name, method, expected, hint):
        accepted = method in methods
        evidence = f"The nightly job presented {method}. This method is {'enabled' if accepted else 'disabled'}."
        return Check(name, expected, "allow" if accepted else "deny", hint, evidence)

    return [
        analyst("Analyst completes the challenge", "morning-01", True, "morning-01", "allow",
                "Keep the analyst's completed second-factor sign-in available."),
        analyst("Enrolled analyst presents only a password", "morning-02", True, None, "deny",
                "Registration alone supplies no second-factor proof for this sign-in."),
        analyst("Unenrolled analyst presents only a password", "morning-03", False, None, "deny",
                "A password is insufficient even when no factor has been registered."),
        job("Import uses the verified workload identity", "verified-workload-identity", "allow",
            "Keep the workload identity method available to the scheduled import."),
        job("Import presents only a password", "password", "deny",
            "Remove the password method from the nightly job's accepted methods."),
        analyst("Only a previous sign-in has a completed challenge", "morning-04", True, "morning-01", "deny",
                "Check which sign-in the completed challenge belongs to."),
    ]

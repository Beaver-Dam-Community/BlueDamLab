"""Evaluate the exercise's exact-match OIDC claims against local request records."""

import re
from pathlib import Path

from grading import Check, Operation
from lab_json import read_json


AUD_KEY = "token.actions.githubusercontent.com:aud"
SUB_KEY = "token.actions.githubusercontent.com:sub"
AUDIENCE = "sts.amazonaws.com"
MAIN = "repo:orchard@4100/shipping@7300:ref:refs/heads/main"
PROVIDER = "arn:aws:iam::111122223333:oidc-provider/token.actions.githubusercontent.com"
ACTION = "sts:AssumeRoleWithWebIdentity"
BRANCH_SUBJECT = re.compile(
    r"repo:(?P<owner>[^@/:]+)@(?P<owner_id>[0-9]+)/(?P<repo>[^@/:]+)@(?P<repo_id>[0-9]+)"
    r":ref:refs/heads/(?P<branch>.+)"
)
REQUESTS = (
    ("approved-main", "Deploy from main in the approved repository", set(),
     "Match both the intended audience and the approved main branch subject."),
    ("experiment-branch", "Deploy from the experiment branch", {"branch"},
     "Branches have different subjects even within one repository."),
    ("neighbor-main", "Deploy from main in another repository", {"repo", "repo_id"},
     "Check the repository ID as well as the branch name."),
    ("test-audience", "Request intended for the test service", {"aud"},
     "A matching subject also needs the production audience."),
    ("reused-name", "Deploy under a reused repository name", {"repo_id"},
     "Check the immutable repository ID in the subject of the job."),
)


def exact_values(value):
    values = [value] if isinstance(value, str) else value
    if not isinstance(values, list) or not values or any(
        not isinstance(item, str) or not item.strip() for item in values
    ):
        raise ValueError("Each condition requires a nonempty string or a nonempty array of such strings.")
    return set(values)


def claim_sets(condition):
    if not isinstance(condition, dict) or set(condition) != {"StringEquals"}:
        raise ValueError("Provide a single StringEquals condition.")
    conditions = condition["StringEquals"]
    if not isinstance(conditions, dict) or set(conditions) != {AUD_KEY, SUB_KEY}:
        raise ValueError("StringEquals requires both the audience (aud) and subject (sub) keys.")
    return exact_values(conditions[AUD_KEY]), exact_values(conditions[SUB_KEY])


def trust_rules(settings):
    """Return allow and deny rectangles over the two exact-match claims."""
    if not isinstance(settings, dict) or "Statement" not in settings:
        return [claim_sets(settings)], []
    if set(settings) != {"Version", "Statement"} or settings["Version"] != "2012-10-17":
        raise ValueError("A trust policy requires Version 2012-10-17 and Statement.")
    rows = settings["Statement"]
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list) or not rows:
        raise ValueError("Statement must be a nonempty array or a statement object.")
    allows, denies = [], []
    required = {"Effect", "Principal", "Action", "Condition"}
    sids = set()
    for index, row in enumerate(rows, 1):
        context = f"Statement {index}"
        if not isinstance(row, dict) or set(row) - {"Sid"} != required:
            raise ValueError(f"{context} requires Effect, Principal, Action and Condition. Only Sid is optional.")
        if "Sid" in row:
            sid = row["Sid"]
            if not isinstance(sid, str) or not re.fullmatch(r"[A-Za-z0-9]+", sid) or sid in sids:
                raise ValueError(f"{context} requires a unique alphanumeric Sid.")
            sids.add(sid)
        if row["Effect"] not in ("Allow", "Deny"):
            raise ValueError(f"{context} requires Effect Allow or Deny.")
        if row["Principal"] != {"Federated": PROVIDER}:
            raise ValueError(f"{context} requires the exercise's fictional federated provider.")
        if not isinstance(row["Action"], str) or row["Action"].lower() != ACTION.lower():
            raise ValueError(f"{context} requires the single action {ACTION}.")
        try:
            pair = claim_sets(row["Condition"])
        except ValueError as error:
            raise ValueError(f"{context}: {error}") from error
        (allows if row["Effect"] == "Allow" else denies).append(pair)
    return allows, denies


def matching_rules(rules, audience, subject):
    return sum(audience in audiences and subject in subjects for audiences, subjects in rules)


def extra_trust(allows, denies):
    """Return one effective extra pair without constructing the claim cross product."""
    for audiences, subjects in allows:
        covered = set()
        for audience in sorted(audiences):
            active = tuple(i for i, (values, _) in enumerate(denies) if audience in values)
            group = (audience == AUDIENCE, active)
            if group not in covered:
                excluded = {MAIN} if audience == AUDIENCE else set()
                for i in active:
                    excluded.update(denies[i][1])
                remaining = subjects - excluded
                if remaining:
                    return audience, min(remaining)
                covered.add(group)
    return None


def grade(settings):
    allows, denies = trust_rules(settings)
    native = "Statement" in settings

    records = read_json(Path(__file__).with_name("requests.json"))
    if not isinstance(records, dict):
        raise ValueError("The OIDC request fixture must map request IDs to claims.")
    checks = []
    reference = {**BRANCH_SUBJECT.fullmatch(MAIN).groupdict(), "aud": AUDIENCE}
    for key, name, expected_changes, hint in REQUESTS:
        expected = "deny" if expected_changes else "allow"
        operation = Operation(key, "Assume role", "Production deployment role")
        record = records.get(key)
        if not isinstance(record, dict) or set(record) != {"aud", "sub"} or not all(
            isinstance(value, str) and value.strip() for value in record.values()
        ):
            checks.append(Check(name, expected, None, "Restore the request fixture and grade again.",
                                f"requests.json, {key}: missing or invalid claims.", operation))
            continue
        audience, subject = record["aud"], record["sub"]
        parsed = BRANCH_SUBJECT.fullmatch(subject)
        fields = {**parsed.groupdict(), "aud": audience} if parsed else {}
        if not fields or {k for k in fields if fields[k] != reference[k]} != expected_changes:
            checks.append(Check(name, expected, None, "Restore the request fixture and grade again.",
                                f"requests.json, {key}: the claims do not exercise the stated identity difference.",
                                operation))
            continue
        allow_count = matching_rules(allows, audience, subject)
        deny_count = matching_rules(denies, audience, subject)
        observed = "allow" if allow_count and not deny_count else "deny"
        if native:
            evidence = (f"{key}: aud={audience}, sub={subject}. Matching statements: "
                        f"{allow_count} Allow, {deny_count} Deny.")
        else:
            audiences, subjects = allows[0]
            evidence = (f"{key}: aud={audience} ({'matched' if audience in audiences else 'unmatched'}), "
                        f"sub={subject} ({'matched' if subject in subjects else 'unmatched'}).")
        checks.append(Check(name, expected, observed, hint, evidence, operation))

    scope = "approved values only"
    if native:
        extra = extra_trust(allows, denies)
        if extra:
            scope = f"Extra trusted pair: aud={extra[0]}, sub={extra[1]}"
        scope_evidence = f"Evaluated {len(allows)} Allow and {len(denies)} Deny statement(s)."
    else:
        audiences, subjects = allows[0]
        extras = (audiences - {AUDIENCE}) | (subjects - {MAIN})
        if extras:
            scope = "Additional values: " + ", ".join(sorted(extras))
        scope_evidence = f"Configured exact matches: {len(audiences)} audience value(s), {len(subjects)} subject value(s)."
    checks.append(Check("Full set of trusted claim values", "approved values only", scope,
                        "Extra claim values can authorize requests beyond the examples.",
                        scope_evidence))
    return checks

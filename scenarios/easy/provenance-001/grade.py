"""Decide which inert fare-table bytes a local release gate should promote."""

import hashlib
import json
from pathlib import Path

from grading import Check
from lab_json import read_json


EVENT_ID_FIELD = "eventName"
FILE = "fare-table.csv"
FIELDS = ("repository", "workflow", "ref")
APPROVED = ("metro-labs/farebook", ".github/workflows/publish-fares.yml", "refs/heads/main")
REFERENCE = {"main-104": ("current", None), "main-103": ("rollback", None), "branch-37": ("trial", "ref"),
             "diagnostic-12": ("current", "workflow"), "other-58": ("current", "repository")}
PROBES = (
    ("Current fare release", "current", "main-104", "admitted", "Keep the approved production build available."),
    ("Approved rollback release", "rollback", "main-103", "admitted", "Earlier approved builds must still verify."),
    ("Changed bytes under the published filename", "altered", "main-104", "held",
     "Compare the SHA-256 of the candidate bytes with the verified subject."),
    ("Claim without a verifier record", "altered", None, "held",
     "Require a record from the trusted verifier before using the build claim."),
    ("Release from a trial branch", "trial", "branch-37", "held", "Limit the build ref to the production branch."),
    ("Matching bytes from the diagnostic workflow", "current", "diagnostic-12", "held",
     "Match the publishing workflow as well as the repository and ref."),
    ("Similarly named repository", "current", "other-58", "held",
     "Match the complete repository name, including its owner."),
)
SCOPE = "Other verified build sources"


def validate(settings):
    if not isinstance(settings, dict) or set(settings) != {"evidence", "subject", "allowed_builds"}:
        raise ValueError("Provide evidence, subject and allowed_builds.")
    if settings["evidence"] not in ("attached-claim", "verified-record"):
        raise ValueError("Choose attached-claim or verified-record for evidence.")
    if settings["subject"] not in ("filename", "sha256"):
        raise ValueError("Choose filename or sha256 for subject.")
    if not isinstance(settings["allowed_builds"], list):
        raise ValueError("List the allowed build sources in allowed_builds.")
    for rule in settings["allowed_builds"]:
        if not isinstance(rule, dict) or set(rule) != set(FIELDS) or any(
            not isinstance(rule[k], str) or not rule[k].strip() or not rule[k].isprintable()
            or ("*" in rule[k] and rule[k] != "*") for k in FIELDS
        ):
            raise ValueError("Each build needs a literal repository, workflow and ref. Use * for a whole field.")


def read_mapping(name):
    entries = read_json(Path(__file__).with_name(name))
    if not isinstance(entries, dict):
        raise ValueError(f"{name} must map names to their local evidence.")
    return entries


def bundle_digest(bundles, asset):
    text = bundles.get(asset)
    if not isinstance(text, str) or not text:
        raise ValueError(f"Missing bundle contents for {asset}.")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def gate(settings, actual, claim, verified):
    record = verified if settings["evidence"] == "verified-record" else claim
    if record is None:
        return "held", "The verifier has no record for this request."
    if settings["subject"] == "sha256" and record["sha256"] != actual:
        return "held", "The submitted bytes have a different SHA-256 from the subject."
    if settings["subject"] == "filename" and record["subject_name"] != FILE:
        return "held", "The submitted filename differs from the subject name."
    if not any(all(rule[k] in ("*", record[k]) for k in FIELDS) for rule in settings["allowed_builds"]):
        return "held", "No allowed build entry matches this repository, workflow and ref together."
    return "admitted", "The selected evidence, subject check and source rule accepted this release."


def observation(settings, bundles, records, asset, receipt):
    actual = bundle_digest(bundles, asset)
    verified = None
    if receipt is not None:
        verified = records.get(receipt)
        reference_asset, difference = REFERENCE[receipt]
        if (not isinstance(verified, dict) or set(verified) != {"subject_name", "sha256", *FIELDS}
                or verified["subject_name"] != FILE or verified["sha256"] != bundle_digest(bundles, reference_asset)
                or not all(isinstance(verified[k], str) and verified[k].strip() for k in FIELDS)):
            raise ValueError(f"Restore the verified build record {receipt} and its reference bytes.")
        mismatches = {k for k, expected in zip(FIELDS, APPROVED) if verified[k] != expected}
        if mismatches != ({difference} if difference else set()):
            raise ValueError(f"Record {receipt} no longer represents the expected build source.")
    claim = verified or {"subject_name": FILE, "sha256": actual, **dict(zip(FIELDS, APPROVED))}
    decision, reason = gate(settings, actual, claim, verified)
    return {"decision": decision, "reason": reason, "receipt": receipt, "candidate_sha256": actual,
            "claimed_sha256": claim["sha256"], **{k: claim[k] for k in FIELDS}}


def observations(settings):
    validate(settings)
    try:
        bundles = read_mapping("bundle-contents.json")
        records = read_mapping("verified-builds.json")
    except (OSError, ValueError) as exc:
        return {name: {"decision": None, "reason": str(exc)} for name, *_ in PROBES}
    rows = {}
    for name, asset, receipt, _, _ in PROBES:
        try:
            rows[name] = observation(settings, bundles, records, asset, receipt)
        except ValueError as exc:
            rows[name] = {"decision": None, "reason": str(exc)}
    return rows


def event_log(settings):
    lines = []
    for name, row in observations(settings).items():
        if row["decision"] is None:
            raise ValueError(f"Cannot export {name}: {row['reason']}")
        lines.append(json.dumps({"eventName": name, **row}, separators=(",", ":")) + "\n")
    return "".join(lines)


def grade(settings):
    rows = observations(settings)
    checks = []
    for name, _, _, expected, hint in PROBES:
        row = rows[name]
        evidence = row["reason"]
        if row["decision"] is not None:
            evidence += (f" Record: {row['receipt'] or 'none'}. Candidate SHA-256: {row['candidate_sha256']}. "
                         f"Claimed SHA-256: {row['claimed_sha256']}. "
                         f"Source: {row['repository']} · {row['workflow']} · {row['ref']}.")
        checks.append(Check(name, expected, row["decision"], hint, evidence))

    alternates = ("metro-labs/other-bundle", ".github/workflows/review.yml", "refs/heads/review")
    for rule in settings["allowed_builds"]:
        source = tuple(other if rule[k] == "*" else rule[k] for k, other in zip(FIELDS, alternates))
        if source != APPROVED:
            # A future verified build can have legitimate bytes and an unapproved source.
            digest = hashlib.sha256(b"future fare data\n").hexdigest()
            candidate = {"subject_name": FILE, "sha256": digest, **dict(zip(FIELDS, source))}
            decision, _ = gate(settings, digest, candidate, candidate)
            if decision == "admitted":
                checks.append(Check(SCOPE, "limited", "extra source", "Remove any extra source or wildcard entry.",
                                    "A future verified bundle was admitted from " + " · ".join(source) + "."))
                return checks
    checks.append(Check(SCOPE, "limited", "limited", "", "No rule admits an additional verified build source."))
    return checks

"""Validate live observations against the exercises, without credentials or network access."""

import re
from datetime import datetime, time, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import unquote

from retention_rules import enabled_rules, first_match
from scenario_runtime import load_grader

from .template import EASY, keys, namespaced, schedules


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def controls(observed, versioning):
    public = observed["public_access_block"]
    flags = {"BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets"}
    require(set(public) == flags and all(public[f] is True for f in flags), "Incomplete public access block.")
    require(observed["ownership"] == "BucketOwnerEnforced", "Unexpected bucket ownership.")
    require(observed["encryption"] == "AES256", "Unexpected encryption settings.")
    require(observed["versioning"] == versioning, "Unexpected versioning mode.")


def deadline(created, days):
    moment = datetime.fromisoformat(created)
    require(moment.utcoffset() is not None, "Creation timestamp needs an offset.")
    moment = moment.astimezone(timezone.utc)
    boundary = moment.date() + timedelta(days=days + (moment.time() != time.min))
    return datetime.combine(boundary, time.min, timezone.utc)


def header(value):
    if value is None:
        return None, None
    match = re.fullmatch(r'expiry-date="([^"]+)",\s*rule-id="([^"]+)"', value)
    require(match is not None, "Malformed S3 expiration header.")
    return unquote(match[2]), parsedate_to_datetime(match[1])


def rule_id(case, name):
    return name if case == "corrected" else f"{case}-{name}"


def retention(result):
    controls(result["controls"], "unversioned")
    expected = {}
    cases = {}
    objects = {}
    grade = load_grader(EASY / "retention-001")["grade"]
    for case, schedule in schedules().items():
        settings = {"rules": schedule}
        rules = enabled_rules(settings)
        for rule in rules:
            expected[rule_id(case, rule.name)] = (
                namespaced(case, rule.prefix), rule.days, "Enabled")
        cases[case] = sum(c.passed for c in grade(settings))
        for key in keys():
            physical = namespaced(case, key)
            row = result["objects"][physical]
            require("expiration" in row, "Missing object observation.")
            observed, expires = header(row["expiration"])
            rule = first_match(rules, key)
            label = rule_id(case, rule.name) if rule else None
            due = deadline(row["created"], rule.days) if rule else None
            require((observed, expires) == (label, due), f"Expiration differs for {physical}.")
            objects[physical] = {"created": row["created"], "rule": observed,
                                 "expires": expires.isoformat() if expires else None,
                                 "days": rule.days if rule else None}
    live = {rule["ID"]: (rule["Filter"]["Prefix"], rule["Expiration"]["Days"], rule["Status"])
            for rule in result["rules"]}
    require(live == expected and len(live) == len(result["rules"]), "Deployed lifecycle schedules differ.")
    require(set(result["objects"]) == set(objects), "Unexpected dispatch records.")
    require(cases == {"starter": 3, "partial": 5, "corrected": 6}, "Unexpected local retention grades.")
    return {"controls": result["controls"], "rules_verified": len(live), "local_scores_out_of_six": cases,
            "headers_checked": len(objects), "objects": objects, "physical_expiration_observed": False}


def preflight(result):
    controls(result["controls"], "Enabled")
    require(result["empty"] is True, "The recovery bucket must be empty.")


def recovery(before, published, restored):
    preflight(before)
    require(published["distinct_versions"] == 3, "Expected three versions from the publisher.")
    require(published["deletions"] == {"historical": "AccessDenied", "current": "AccessDenied"},
            "The publisher was not denied both deletions.")
    require(restored["stale_copy_matches"] is False, "The stale catalog should fail reconciliation.")
    require(restored["versions"] == 5 and restored["markers"] == 0, "Unexpected final history.")
    checks = (restored["published"], published["deletions"]["historical"] == "AccessDenied",
              restored["approved_copy_matches"] and restored["originals_preserved"],
              published["deletions"]["current"] == "AccessDenied" and restored["published"],
              restored["marker_read"] == "NoSuchKey" and restored["version_read_behind_marker"]
              and restored["visible_after_removal"])
    require(all(value is True for value in checks), "Recovery checks did not pass.")
    grader = load_grader(EASY / "recovery-001")["grade"]
    settings = {"versioning": "enabled", "publisher_actions": ["s3:PutObject"], "marker_recovery": "remove-marker"}
    grades = {}
    for revision, matches in (("r41", False), ("r18", True)):
        actual = tuple(c.passed for c in grader(dict(settings, restore_version=revision)))
        require(actual == (True, True, matches, True, True), "Local recovery checks differ from AWS.")
        grades[revision] = sum(actual)
    return {"controls": before["controls"], "local_scores_out_of_five": grades,
            "checks_passed": sum(checks), "publisher": published, "readback": restored}

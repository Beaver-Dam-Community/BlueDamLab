"""Read local expiration rules and resolve the first deadline for a key."""

from typing import NamedTuple

class Expiration(NamedTuple):
    days: int
    name: str
    prefix: str


def enabled_rules(settings):
    if not isinstance(settings, dict) or set(settings) != {"rules"} or not isinstance(settings["rules"], dict):
        raise ValueError("Provide a rules object mapping rule names to expiration settings.")
    active = []
    for name, rule in settings["rules"].items():
        if (not isinstance(name, str) or not name.strip() or not isinstance(rule, dict)
                or set(rule) != {"enabled", "prefix", "days"}):
            raise ValueError("Give each named rule an enabled flag, a prefix and a day count.")
        if not isinstance(rule["enabled"], bool) or not isinstance(rule["prefix"], str):
            raise ValueError(f"Use a boolean enabled flag and a text prefix in {name!r}.")
        if type(rule["days"]) is not int or rule["days"] < 1:
            raise ValueError(f"Set a positive whole number of days in {name!r}.")
        if rule["enabled"]:
            active.append(Expiration(rule["days"], name, rule["prefix"]))
    return sorted(active)


def first_match(rules, key):
    return next((rule for rule in rules if key.startswith(rule.prefix)), None)


def trace_expiration(settings, key, day):
    if not isinstance(key, str) or not key:
        raise ValueError("Enter a nonempty object key.")
    if isinstance(day, str) and day.isascii() and day.isdecimal():
        day = int(day)
    if type(day) is not int or day < 0:
        raise ValueError("Enter a nonnegative whole policy day.")
    return decision_for_key(enabled_rules(settings), key, day)


def decision_for_key(rules, key, day):
    matches = [r for r in rules if key.startswith(r.prefix)]
    first_day = matches[0].days if matches else None
    return {"key": key, "policyDay": day, "firstEligibleDay": first_day,
            "decision": "eligible" if first_day is not None and first_day <= day else "retained",
            "matchingRules": [{"name": r.name, "prefix": r.prefix, "days": r.days} for r in matches]}

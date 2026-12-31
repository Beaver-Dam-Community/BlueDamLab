"""KMS-001. Replay fictional backup receipts against a small set of proposed grants.

No KMS client, key material or cryptographic operations are involved. We compare
labels on training receipts and model only the allow paths shown to the learner.
"""

from .batches import BatchStore


SCHEMA = "bluedamlab.kms.v1"
EVIDENCE_SCHEMA = "bluedamlab.kms.evidence.v1"
DESKS = ("Dispatch", "Claims", "Returns")
GRANTS = {
    "recovery": "Recovery",
    "bridge": "Continuity",
    "legacy": "Export",
    "writer": "Seal",
}
SWITCHES = ("recovery", "desk", "kind", "bridge", "legacy", "writer")
MODES = ("subset", "equals")
POINTS = {
    "First unexpected read": 10,
    "Grant behind the read": 10,
    "Full restore": 15,
    "Incremental restore": 15,
    "Other desk": 15,
    "Other record type": 15,
    "Retired exporter": 10,
    "Backup writer": 10,
}
DUTIES = {
    "full": "Full restore",
    "part": "Incremental restore",
    "neighbor": "Other desk",
    "manifest": "Other record type",
    "export": "Retired exporter",
    "write": "Backup writer",
    "retry": "Incorrect context",
}


def _receipts(seed, batch):
    """One job can legitimately have additional Part metadata on an incremental backup."""
    index = seed // 3 % len(DESKS)
    desk = DESKS[index]
    neighbor = DESKS[(index + 1 + batch % 2) % len(DESKS)]
    scope = {"Desk": desk, "Kind": "backup"}
    part = str(1 + seed % 97 + batch)
    extra = dict(scope, Part=part)
    number = 100 + seed // 9 % 700 + batch * 10
    jobs = {
        "full": ("Restore", scope),
        "part": ("Restore", extra),
        "export": ("Exporter", scope),
        "neighbor": ("Restore", dict(scope, Desk=neighbor)),
        "manifest": ("Restore", dict(scope, Kind="manifest")),
        "write": ("Writer", scope),
        "retry": ("Restore", extra),
    }
    # A failed retry precedes the incident. Its request omitted the recorded
    # Part. It cannot establish that a grant kept the data out of reach.
    middle = ["export", "neighbor", "manifest"]
    rotation = (seed + batch) % len(middle)
    order = ["write", "retry", *middle[rotation:], "full", *middle[:rotation], "part"]
    if (seed + batch) % 3 == 1:
        order.insert(1, order.pop(order.index("full")))
    elif (seed + batch) % 3 == 2:
        order.insert(0, order.pop(order.index("full")))
        order.insert(2, order.pop(order.index("part")))
    rows = []
    for pos, duty in enumerate(order, 1):
        actor, context = jobs[duty]
        rows.append(dict(id=f"KR-{number + pos}", time=f"10:{(30 if batch else 0) + pos * 2:02}:00",
                         actor=actor, operation="Encrypt" if duty == "write" else "Decrypt",
                         context=dict(scope if duty == "retry" else context), stored=dict(context),
                         duty=duty, label=DUTIES[duty]))
    return rows


def case_file(seed, batch_number=1):
    if type(seed) is not int or not 0 <= seed < 2**31:
        raise ValueError("Choose a valid KMS shift.")
    if type(batch_number) is not int or not 1 <= batch_number < 2**31:
        raise ValueError("Choose a valid KMS verification batch.")
    desk = DESKS[seed // 3 % len(DESKS)]
    # First exposure rotates between a retired workload, a missing Desk
    # requirement, and a second permission that survives a narrow replacement.
    fault = seed % 3
    starter = dict(recovery=True, desk=fault != 1, kind=fault != 0, bridge=fault == 2,
                   legacy=fault != 2, writer=True, match="equals" if fault == 2 else "subset")
    return dict(desk=desk, alias=f"alias/training-{desk.lower()}-backup", starter=starter,
                source=_receipts(seed, 0), probes=_receipts(seed, batch_number))


def blank(case):
    return dict(case["starter"], event="", grant="")


def validate(case, draft):
    if not isinstance(draft, dict) or draft.keys() != blank(case).keys():
        raise ValueError("Provide the KMS findings and the complete grant plan.")
    if any(type(draft[field]) is not bool for field in SWITCHES):
        raise ValueError("Use true or false for every grant and context switch.")
    if draft["match"] not in MODES:
        raise ValueError("Choose Equals or Subset for the recovery grant.")
    if draft["event"] not in ["", *(row["id"] for row in case["source"])] or draft["grant"] not in ["", *GRANTS]:
        raise ValueError("Choose a receipt and grant from the original KMS shift.")


# Only these grants can apply to the listed workload and operation. Keep
# inactive paths in the explanation so a denial can be understood too.
PATHS = {
    ("Writer", "Encrypt"): ("writer",),
    ("Exporter", "Decrypt"): ("legacy",),
    ("Restore", "Decrypt"): ("recovery", "bridge"),
}


def _required(plan, desk):
    pairs = {}
    if plan["desk"]:
        pairs["Desk"] = desk
    if plan["kind"]:
        pairs["Kind"] = "backup"
    return pairs


def _recovery_matches(plan, desk, context):
    # With no selected pairs the grant has no constraint.
    pairs = _required(plan, desk)
    if not pairs:
        return True
    if plan["match"] == "equals":
        return context == pairs
    return pairs.items() <= context.items()


def decide(plan, desk, request):
    """Separate authorization from the simulated result of using a backup."""
    actor, op = request["actor"], request["operation"]
    grants = [key for key in PATHS.get((actor, op), ()) if plan[key] and
              (key != "recovery" or _recovery_matches(plan, desk, request["context"]))]
    if not grants:
        outcome = "Denied"
    elif op == "Decrypt" and request["context"] != request["stored"]:
        outcome = "Context mismatch"
    else:
        outcome = "Sealed" if op == "Encrypt" else "Opened"
    return dict(request, grants=grants, outcome=outcome)


def _describe_path(key, plan, desk, row):
    if not plan[key]:
        return "This grant is inactive."
    pairs = _required(plan, desk) if key == "recovery" else {}
    if not pairs:
        return "This grant accepts any context for this job."
    context = row["context"]
    reasons = []
    for label, value in pairs.items():
        if label not in context:
            reasons.append(f"The request is missing {label}={value}.")
        elif context[label] != value:
            reasons.append(f"The grant requires {label}={value}. The request has {label}={context[label]}.")
    extra = ", ".join(f"{k}={v}" for k, v in context.items() if k not in pairs)
    if plan["match"] == "equals" and extra:
        reasons.append(f"Equals excludes extra pairs such as {extra}.")
    if reasons:
        return " ".join(reasons)
    if extra:
        return f"All required pairs match. Subset permits extra pairs such as {extra}."
    return "The request has exactly the required pairs."


def explain_receipt(plan, desk, row):
    """Explain an already verified outcome without adding text to the report schema."""
    paths = [dict(grant=key, matched=key in row["grants"], detail=_describe_path(key, plan, desk, row))
             for key in PATHS[row["actor"], row["operation"]]]
    if row["outcome"] == "Denied":
        result = "No grant matched. The job could not use the key."
    elif row["outcome"] == "Context mismatch":
        result = "A grant matched, but the request omitted the stored Part label. The copy stayed closed."
    elif row["outcome"] == "Sealed":
        result = "Writer could seal a new backup. This job needs Encrypt only."
    else:
        result = "A grant matched and the request repeated every stored pair. The copy opened."
    return dict(paths=paths, result=result)


def replay(case, plan, *, verify=False):
    rows = case["probes" if verify else "source"]
    if (len(rows) != len(DUTIES) or {r["duty"] for r in rows} != set(DUTIES)
            or len({r["id"] for r in rows}) != len(rows)):
        raise ValueError("The complete KMS verification batch and original receipts are required.")
    return [decide(plan, case["desk"], row) for row in rows]


def _starting_grants(case):
    plan = case["starter"]
    pairs = [f"{name}={value}" for name, value in _required(plan, case["desk"]).items()]
    match = "Exactly" if plan["match"] == "equals" else "Includes"
    scopes = {
        "recovery": "Restore · Decrypt · " + match + " " + " and ".join(pairs),
        "bridge": "Restore · Decrypt · Any context",
        "legacy": "Exporter · Decrypt · Any context",
        "writer": "Writer · Encrypt",
    }
    return [dict(name=name, active=plan[key], scope=scopes[key]) for key, name in GRANTS.items()]


def original_evidence(seed):
    """Build the public case from its shift alone, independent of all learner state."""
    case = case_file(seed)
    return _evidence(seed, case, replay(case, case["starter"]))


def _evidence(seed, case, baseline):
    desk = case["desk"]
    keys = ("id", "time", "actor", "operation", "context", "stored", "outcome")
    return dict(schema=EVIDENCE_SCHEMA, scenario="kms-001", mode="local", seed=seed, desk=desk,
                alias=case["alias"], timeZone="UTC",
                request=f"Restore needs full and incremental {desk} backups only. "
                        "Keep Writer sealing new backups. Stop Exporter from opening backups.",
                receipts=[{k: row[k] for k in keys} for row in baseline],
                originalGrants=_starting_grants(case))


def incident(case):
    """Identify an actual out-of-scope success and its unique original path."""
    baseline = replay(case, case["starter"])
    for row in baseline:
        if row["outcome"] == "Opened" and row["duty"] in ("export", "neighbor", "manifest"):
            if len(row["grants"]) != 1:
                break
            return row
    raise ValueError("The original KMS receipts do not establish one first grant.")


def _finding_hint(case, event):
    if not event:
        return "Read the original receipts in time order. Which out-of-scope job opened data first?"
    row = next(r for r in replay(case, case["starter"]) if r["id"] == event)
    if row["outcome"] == "Context mismatch":
        return f"{event} failed because the request omitted Part. A matching grant alone cannot open this copy."
    if row["outcome"] != "Opened":
        return f"{event} did not open a backup or record. Find a successful Decrypt."
    if row["duty"] in ("full", "part"):
        return f"{event} is an approved Restore read. Check the other workloads and labels."
    return f"{event} is outside the request. Look for an earlier unexpected success."


def evaluate(seed, draft, batch_number=1):
    case = case_file(seed, batch_number)
    validate(case, draft)
    finding = incident(case)
    grant, = finding["grants"]
    results = replay(case, draft, verify=True)
    rows = {row["duty"]: row for row in results}
    checks = []

    def check(name, ok, success, hint):
        maximum = POINTS[name]
        checks.append(dict(name=name, passed=ok, max=maximum, points=maximum if ok else 0,
                           detail=success if ok else hint))

    check("First unexpected read", draft["event"] == finding["id"],
          f"{finding['id']} is the first out-of-scope Decrypt that succeeded.", _finding_hint(case, draft["event"]))
    check("Grant behind the read", draft["grant"] == grant,
          f"{GRANTS[grant]} allowed the first unexpected read.",
          "Match the first unexpected reader, operation and context against the original grants.")

    def outcome(duty, wanted, success, hint):
        row = rows[duty]
        row["expected"] = wanted
        check(DUTIES[duty], row["outcome"] == wanted, success, hint)

    full = "Keep a Decrypt grant for Restore that accepts the full backup's Desk and Kind."
    if draft["recovery"] and draft["match"] == "equals":
        full = "Equals requires the whole request context. Check both recorded pairs for the full backup."
    part = "An incremental backup adds Part. The job must still be able to read it."
    if draft["recovery"] and draft["match"] == "equals":
        part = "Equals rejects the extra Part pair. Require the stable pairs while allowing additional ones."
    bridge = "Continuity still authorizes Restore independently of the Recovery constraint."
    outcome("full", "Opened", "Restore opened the full backup.", full)
    outcome("part", "Opened", "Restore opened the next part with its extra label.", part)
    outcome("neighbor", "Denied", "Another desk's backup stayed closed.",
            bridge if draft["bridge"] else "The other desk uses Kind=backup too. Require this desk on Recovery.")
    outcome("manifest", "Denied", "The manifest stayed closed.",
            bridge if draft["bridge"] else "The manifest has the right Desk. Check the Kind requirement.")
    outcome("export", "Denied", "The retired Exporter cannot read the approved backup.",
            "The Export grant applies to another workload. Narrowing Recovery does not change it.")
    outcome("write", "Sealed", "Writer sealed a fresh backup.", "Keep Writer's separate Encrypt grant.")
    # This is an explanatory control, not a seventh operational requirement.
    rows["retry"]["expected"] = None
    score = sum(row["points"] for row in checks)
    # A different wrong grant can earn the same total and produce identical
    # probes. Keep the citation and proposed permissions in the replay too.
    cited = next((r for r in replay(case, case["starter"]) if r["id"] == draft["event"]), None)
    evidence = dict(alias=case["alias"], batch=batch_number, selected=cited, grant=draft["grant"],
                    active=[g for g in GRANTS if draft[g]], match=draft["match"],
                    desk=draft["desk"], kind=draft["kind"])
    return dict(score=score, passed=all(row["passed"] for row in checks),
                evidence=evidence, checks=checks, results=results)


def citation_note(grade):
    """Compare the submitted pair without turning that comparison into a ninth check."""
    if not grade:
        return ""
    receipt, grant = grade["checks"][:2]
    cited = grade["evidence"]["selected"]
    key = grade["evidence"]["grant"]
    if not cited or not key or (receipt["passed"] and grant["passed"]):
        return ""
    match = "matched" if key in cited["grants"] else "did not match"
    pair = f"{GRANTS[key]} {match} {cited['id']} ({cited['actor']} · {cited['operation']})."
    if grant["passed"]:
        return f"{pair} The 10 grant points are for the first unexpected read, a different request."
    if receipt["passed"]:
        return f"{pair} Keep this receipt. Check the original grant's job, operation and labels."
    return f"{pair} Both answers must refer to the first unexpected read. Review the timeline first."


def change_effects(seed, draft, batch_number):
    """Revert one edit at a time on the same batch, without recording another grade."""
    starter = case_file(seed, batch_number)["starter"]
    effects = []
    for name, original in starter.items():
        if draft[name] == original:
            continue
        other = evaluate(seed, {**draft, name: original}, batch_number)
        misses = [dict(id=row["id"], outcome=row["outcome"], grants=row["grants"])
                  for row in other["results"] if row["expected"] and row["expected"] != row["outcome"]]
        effects.append(dict(setting=name, score=other["score"], misses=misses))
    return effects


def review(record):
    if record.get("schema") != SCHEMA or record.get("mode") != "local":
        raise ValueError("Choose a KMS-001 local grade report.")
    return evaluate(record.get("seed"), record.get("draft"), record.get("batch"))


class Kms(BatchStore):
    scenario = "kms-001"
    schema = SCHEMA
    maxima = tuple(POINTS.values())
    make_case = staticmethod(case_file)
    make_draft = staticmethod(blank)
    validate = staticmethod(validate)
    evaluate = staticmethod(evaluate)

    @staticmethod
    def view(state):
        case = case_file(state["seed"])
        # Never add a future batch or a trace of the correct finding to a draft.
        explanations = {row["id"]: explain_receipt(state["draft"], case["desk"], row)
                        for row in state["report"]["results"]} if state["report"] else {}
        # Keep the prior check distinct from the live preview. Earlier entries
        # already passed archive replay and history validation in BatchStore.
        last = state["history"][-1] if state["history"] else None
        missed = [name for name, score in zip(POINTS, last["points"]) if not score] if last else []
        baseline = replay(case, case["starter"])
        effects = []
        if state["report"] and state["report"]["passed"]:
            effects = change_effects(state["seed"], state["draft"], state["batch"])
        return dict(state, citationNote=citation_note(state["report"]), explanations=explanations, effects=effects,
                    lastMisses=missed, desk=case["desk"],
                    alias=case["alias"], starter=case["starter"], grants=GRANTS,
                    caseFile=_evidence(state["seed"], case, baseline),
                    baseline=baseline, preview=replay(case, state["draft"]))

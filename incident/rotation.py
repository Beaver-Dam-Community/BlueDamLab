"""Generate a reproducible shift from the authored case. Keep AWS check IDs stable."""

from copy import deepcopy
from datetime import datetime, timedelta
from random import Random
from uuid import UUID

from iam_duties import ROLES


def rotate(case, records, seed):
    if type(seed) is not int or not 0 <= seed < 2**31:
        raise ValueError("Invalid incident seed.")
    case["seed"] = seed
    original = case["original"]
    names = list(original["policies"])
    case["policyIds"] = dict(zip(names, names))
    if not seed:
        return
    rng = Random(seed)
    reverse = bool(seed & 1)
    normal, other = ROLES
    actor, owner = (other, normal) if reverse else ROLES
    desks = rng.sample(["alder", "maple", "cedar", "birch", "elm", "ash"], 2)
    aliases = dict(zip(ROLES, [desk + "-operator" for desk in desks]))
    case["roles"] = aliases
    labels = rng.sample(["route", "relay", "roster", "docket", "dispatch", "ledger"], 3)
    rename = {old: label + "-" + str(rng.randrange(10, 99)) for old, label in zip(names, labels)}
    case["policyIds"] = {value: key for key, value in rename.items()}
    # Two routes to the recorded write. The other desk may also have a redundant attachment.
    owned = {normal: "release-desk", other: "access-desk"}
    assignments = {r: ["shift-handover", owned[r]] for r in ROLES}
    assignments[actor].append(owned[owner])
    if seed & 2:
        assignments[owner].append(owned[actor])
    for i, role in enumerate(ROLES):
        if seed & (4 << i):
            original["policies"][owned[role]].append("view-status")
    original["policies"] = {rename[p]: original["policies"][p] for p in rng.sample(names, len(names))}
    original["assignments"] = {r: [rename[p] for p in rng.sample(ps, len(ps))] for r, ps in assignments.items()}

    delta = timedelta(minutes=rng.randrange(-90, 361))
    def shift(t):
        return (datetime.strptime(t, "%H:%M:%S") + delta).strftime("%H:%M:%S")

    handover = case["handover"]
    handover.update(start=shift(handover["start"]), end=shift(handover["end"]), id=f"CHG-{rng.randrange(100,999)}")
    handover["window"] = f'{handover["start"][:5]} – {handover["end"][:5]} UTC'
    case.update(reported=shift("08:54:00")[:5]+" UTC", deadline=shift("09:00:00")[:5]+" UTC",
                ticket=f"INC-{rng.randrange(1000,9999)}", release=f"REL-{rng.randrange(100,999)}")
    case["brief"] = (f'At {case["reported"]} the operations team flagged a second save. '
                     f'The {case["deadline"]} shipment is on hold. Establish what happened and '
                     'restore the approved service before sign-off.')
    target = "release.json" if reverse else "register.json"
    case["messages"] = [
        dict(time=shift("07:26:00")[:5], by="Maya Chen · Shift lead", ref=handover["id"],
             body="Cover approved for the interval on the ticket. Both desks are short-staffed."),
        dict(time=handover["end"][:5], by="Noah Reed · Operations", ref=handover["id"],
             body="Both desks are staffed again. I closed the ticket. Can someone verify the handback?"),
        dict(time=case["reported"][:5], by="Lena Park · Records", ref=case["ticket"],
             body=f"Our last authorized save to {target} was at {shift('08:42:00' if reverse else '08:48:00')[:5]}. "
                  "The object history shows another revision. I cannot find an approval for it."),
        dict(time=shift("08:56:00")[:5], by="Amir Shah · Release lead", ref=case["release"],
             body="Hold the shipment until we have evidence that all three services match the roster.")
    ]
    by_id = {case["recordIds"][r["eventID"]]: r for r in records}
    change = by_id["CM-03"]["requestParameters"]
    change.update(roleName=actor, policyArn="arn:aws:iam::000000000000:policy/"+owned[owner])
    violation = by_id["EV-004"]
    violation["requestParameters"]["key"] = target
    source = by_id["EV-003" if reverse else "EV-002"]
    for key in ("userIdentity", "sourceIPAddress"):
        violation[key] = deepcopy(source[key])
    violation["eventTime"] = f'{case["date"]}T08:{rng.randrange(50,53)}:{rng.randrange(60):02d}Z'

    def extra(source_id, stamp, **params):
        row = deepcopy(by_id[source_id])
        row["eventTime"] = case["date"] + "T" + stamp + "Z"
        row["requestParameters"].update(params)
        records.append(row)
        return row

    if seed & 2:
        extra("CM-03", "07:32:22", roleName=owner, policyArn="arn:aws:iam::000000000000:policy/"+owned[actor])
    extra("CM-03", "07:34:03", roleName="billing-reader", policyArn="arn:aws:iam::000000000000:policy/cost-view")
    extra("CM-02", "08:08:10", policyArn="arn:aws:iam::000000000000:policy/warehouse-feed")
    for i in range(rng.randrange(4, 9)):
        extra("CT-01", f"08:{10+i*5:02d}:{rng.randrange(60):02d}", bucketName="cdl-fictional-warehouse", key="queue.json")
    case["recordIds"] = {}
    ids = rng.sample(range(100, 999), len(records))
    for row, number in zip(records, ids):
        row["eventID"] = str(UUID(int=rng.getrandbits(128), version=4))
        case["recordIds"][row["eventID"]] = "REC-" + str(number)
        row["eventTime"] = case["date"] + "T" + shift(row["eventTime"][11:19]) + "Z"
        ident = row["userIdentity"]
        issuer = ident["sessionContext"]["sessionIssuer"]
        old = issuer["userName"]
        if old in aliases:
            issuer.update(userName=aliases[old], arn=issuer["arn"].replace(old, aliases[old]))
            ident["arn"] = ident["arn"].split("assumed-role/")[0] + "assumed-role/" + aliases[old] + "/shift"
        params = row["requestParameters"]
        if params.get("roleName") in aliases:
            params["roleName"] = aliases[params["roleName"]]
        if "policyArn" in params:
            prefix, name = params["policyArn"].rsplit("/", 1)
            params["policyArn"] = prefix + "/" + rename.get(name, name)


def records_for_desk(case):
    """Supplement the trail with ticket, revision log and policy change receipts."""
    versions = []
    for row in case["trail"]:
        if row["duty"] and row["action"] == "PutObject" and row["decision"] == "allow":
            key = row["record"]["requestParameters"]["key"]
            version = 1 + sum(v["key"] == key for v in versions)
            versions.append(dict(key=key, version=f"r{version:02d}", time=row["time"], ref=row["id"]))
    shared = next(name for name, key in case["policyIds"].items() if key == "shift-handover")
    return dict(versions=versions, approver="Maya Chen", requestedBy="Operations desk",
                reason="Short staffing during queue recovery", scope="Both desks may cover one another during the approved interval.",
                exit="After handback the duty roster applies. Verify service availability and separation before release.",
                receipts=[dict(ref=r["id"], time=r["time"], policy=r["policy"], target=r["target"],
                               note="v2 → v3 · " + ", ".join(case["operations"][d]["label"] for d in case["original"]["policies"][shared])
                               if r["policy"] == shared else r["action"])
                          for r in case["trail"] if r["action"] in ("CreatePolicyVersion", "AttachRolePolicy")])

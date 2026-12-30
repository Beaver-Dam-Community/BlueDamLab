"""Evaluate regional snapshot sharing controls and rehearse a partner restore."""

import re
from pathlib import Path

from grading import Check, Operation
from lab_json import read_json


RECOVERY_ACCOUNT = "222233334444"
REGIONS = {"catalog-east": "us-east-1", "catalog-west": "us-west-2", "ledger-east": "us-east-1"}
MODES = ("block-all-sharing", "block-new-sharing", "unblocked")
RELEASE_RECORD = "catalog-release-018"


def permissions(settings):
    if not isinstance(settings, dict) or set(settings) != {"region_blocks", "create_volume_permissions"}:
        raise ValueError("Provide region_blocks and create_volume_permissions.")
    modes, grants = settings["region_blocks"], settings["create_volume_permissions"]
    if not isinstance(modes, dict) or set(modes) != set(REGIONS.values()) or any(
        mode not in MODES for mode in modes.values()
    ):
        raise ValueError("Set a supported sharing mode for each of the two exercise regions.")
    if not isinstance(grants, dict) or set(grants) != set(REGIONS):
        raise ValueError("Include all three snapshots, using an empty permission array for restricted snapshots.")
    parsed = {}
    for snapshot, entries in grants.items():
        if not isinstance(entries, list):
            raise ValueError(f"{snapshot}: provide an array of create-volume permissions.")
        allowed = set()
        for entry in entries:
            if entry == {"Group": "all"}:
                allowed.add("all")
            elif (isinstance(entry, dict) and set(entry) == {"UserId"} and isinstance(entry["UserId"], str)
                  and re.fullmatch("[0-9]{12}", entry["UserId"])):
                allowed.add(entry["UserId"])
            else:
                raise ValueError(f"{snapshot}: use Group all or a twelve-digit UserId in each permission.")
        parsed[snapshot] = allowed
    return modes, parsed


def may_restore(snapshot, account, modes, grants):
    public = "all" in grants[snapshot] and modes[REGIONS[snapshot]] != "block-all-sharing"
    return public or account in grants[snapshot]


def public_restore(snapshots, modes, grants):
    # An unaffiliated account has no named grant; only a public grant can admit it.
    return [snapshot for snapshot in snapshots if may_restore(snapshot, None, modes, grants)]


def grade(settings):
    modes, grants = permissions(settings)
    public = public_restore(REGIONS, modes, grants)
    open_regions = sorted(region for region, mode in modes.items() if mode == "unblocked")
    rehearsal = {region: "block-new-sharing" for region in modes}
    retained = public_restore(REGIONS, rehearsal, grants)
    partner_extra = [name for name in ("catalog-east", "ledger-east")
                     if may_restore(name, RECOVERY_ACCOUNT, modes, grants)]
    named_extra = sorted(f"{snapshot} -> {account}" for snapshot, accounts in grants.items() for account in accounts
                         if account != "all" and not (snapshot == "catalog-west" and account == RECOVERY_ACCOUNT))

    restore_check = "denied"
    evidence = "The recovery account could not create a volume from catalog-west."
    if may_restore("catalog-west", RECOVERY_ACCOUNT, modes, grants):
        try:
            data = read_json(Path(__file__).with_name("recovery-record.json"))
            if not isinstance(data, dict) or not isinstance(data.get("catalog-west"), str) or not data["catalog-west"]:
                raise ValueError("The catalog-west volume record is missing.")
        except (OSError, ValueError) as exc:
            restore_check, evidence = None, f"Recovery content unavailable: {exc}"
        else:
            restore_check = data["catalog-west"]
            evidence = f"Recovered the catalog-west volume and read {restore_check!r}."
    return [
        Check("Current public restores", "all denied", ", ".join(public) if public else "all denied",
              "Review existing public grants and the active regional modes.",
              "Public restores permitted: " + (", ".join(public) if public else "none") + ".",
              Operation("Unaffiliated account", "Create volume", "Three retained snapshots")),
        Check("New public grants in both regions", "blocked in both", ", ".join(open_regions) if open_regions else "blocked in both",
              "Choose a mode that blocks new public grants in each region.",
              "New public grant decision: " + ", ".join(
                  f"{region} {'accepted' if region in open_regions else 'blocked'}" for region in sorted(modes)) + "."),
        Check("Public restores after a regional mode change", "all denied", ", ".join(retained) if retained else "all denied",
              "Remove stored public grants from the affected snapshots.",
              "With both regions blocking new sharing, public restores permitted: "
              + (", ".join(retained) if retained else "none") + "."),
        Check("Recovery partner restores the western catalog", RELEASE_RECORD, restore_check,
              "Preserve the partner's private permission on catalog-west and its recovery record.", evidence,
              Operation("Recovery partner", "Restore and read", "Western release catalog")),
        Check("Recovery partner cannot restore other snapshots", "both denied",
              ", ".join(partner_extra) if partner_extra else "both denied",
              "Check both public access and named permissions on the eastern snapshots.",
              "Eastern snapshots accessible to the recovery partner: " + (", ".join(partner_extra) or "none") + ".",
              Operation("Recovery partner", "Create volume", "Eastern catalog and ledger")),
        Check("Named grants match the recovery agreement", "no extra account grants",
              ", ".join(named_extra) if named_extra else "no extra account grants",
              "Review each named grant, including accounts outside the restore rehearsal.",
              "Named grants outside the agreement: " + (", ".join(named_extra) or "none") + "."),
    ]

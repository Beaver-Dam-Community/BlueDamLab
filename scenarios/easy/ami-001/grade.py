"""Select a deployment image from an in-memory catalog."""

from dataclasses import dataclass
from pathlib import Path

from grading import Check
from lab_json import read_json


@dataclass(frozen=True)
class Image:
    label: str
    product: str
    owner: str
    release: int


def select(images, product, owners, on_tie="hold"):
    candidates = [
        image for image in images
        if image.product == product and ("*" in owners or image.owner in owners)
    ]
    if not candidates:
        return "deployment stopped", f"No image among the {len(images)} catalog entries matched the product and owner filters."
    release = max(image.release for image in candidates)
    latest = [image for image in candidates if image.release == release]
    if len(latest) > 1 and on_tie == "hold":
        labels = ", ".join(sorted(image.label for image in latest))
        return "manual review", f"Release {release} has multiple eligible images: {labels}. Deployment was held."
    selected = latest[0]
    evidence = f"Selected {selected.product}, release {selected.release}, published by {selected.owner}."
    if len(latest) > 1:
        evidence += f" Used the first of {len(latest)} equally recent eligible images."
    return selected.label, evidence


def read_catalog(path, expected_size):
    rows = read_json(path)
    if not isinstance(rows, list) or len(rows) != expected_size:
        raise ValueError(f"Expected {expected_size} candidate images in this snapshot.")
    images = []
    labels = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"label", "product", "owner", "release"}:
            raise ValueError("Each candidate needs a label, product, owner and release.")
        if not all(isinstance(row[key], str) and row[key].strip() for key in ("label", "product", "owner")):
            raise ValueError("Each candidate needs nonempty text for its label, product and owner.")
        if type(row["release"]) is not int or row["release"] < 1 or row["label"] in labels:
            raise ValueError("Each candidate needs a positive release number and a unique label.")
        if row["label"] in ("deployment stopped", "manual review"):
            raise ValueError("A candidate label must be distinct from the deployment decisions.")
        labels.add(row["label"])
        images.append(Image(**row))
    return images


def grade(settings):
    fields = {"product", "allowed_owners"}
    if not isinstance(settings, dict) or set(settings) not in (fields, fields | {"on_tie"}):
        raise ValueError("Provide product and allowed_owners, with optional on_tie.")
    product = settings["product"]
    owners = settings["allowed_owners"]
    on_tie = settings.get("on_tie", "hold")
    if on_tie not in ("hold", "first-listed"):
        raise ValueError("Choose hold or first-listed for on_tie.")
    if not isinstance(product, str) or not product.strip():
        raise ValueError("Enter a product name in product.")
    if not isinstance(owners, list) or any(not isinstance(o, str) or not o.strip() for o in owners):
        raise ValueError("Set allowed_owners to an array of publisher names.")

    approved = {"platform-team", "recovery-team"}
    # Each snapshot must distinguish the approved policy from a known overbroad
    # or overly restrictive policy before it can tell us anything about the learner.
    cases = [
        ("New external image alongside an approved image", "normal.json", 4, "ledger-2", ["*"], "community-4",
         "Select the latest release among images that match both product and owner."),
        ("Deploy the recovery team's approved image", "recovery.json", 2, "recovery-3", ["platform-team"], "ledger-2",
         "The recovery team is also an approved publisher."),
        ("No approved image available", "no-approved-image.json", 2, "deployment stopped", ["*"], "community-4",
         "Stop when all remaining images have the wrong publisher or product."),
        ("Hold equally recent approved images for review", "tied-release.json", 3, "manual review", ["*"], "community-8",
         "Keep both approved publishers eligible and hold the deployment when the newest release is ambiguous."),
    ]
    checks = []
    for title, filename, size, expected, comparison_owners, comparison_label, hint in cases:
        try:
            images = read_catalog(Path(__file__).with_name("catalogs") / filename, size)
            trusted, _ = select(images, "ledger-linux", approved)
            comparison, _ = select(images, "ledger-linux", comparison_owners)
            if trusted != expected or comparison != comparison_label:
                raise ValueError("The reference selections no longer match this exercise.")
        except (ValueError, OSError) as exc:
            checks.append(Check(title, expected, None, "Restore the scenario catalog, then grade again.",
                                f"{filename}: {exc}"))
            continue
        observed, evidence = select(images, product, owners, on_tie)
        checks.append(Check(title, expected, observed, hint, f"{filename}: {evidence}"))
    unexpected = sorted(set(owners) - approved)
    checks.append(Check("Publisher allowlist", "approved values only",
                        "Unapproved values: " + ", ".join(unexpected) if unexpected else "approved values only",
                        "A new image may arrive tomorrow. List only approved publishers.",
                        "Configured publishers: " + (", ".join(sorted(set(owners))) or "(none)")))
    return checks

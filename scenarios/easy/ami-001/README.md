# Verify the publisher of a deployment image

Your deployment needs the latest eligible server image (AMI) in the `ledger-linux` product family. Different owners can publish images with the same product name. The approved publishers are `platform-team` and `recovery-team`.

## Requirements

- Select the newest release that matches both the product and an approved publisher.
- Keep the recovery team's approved images eligible for deployment.
- Stop the deployment when there is no approved candidate.
- Hold the deployment for manual review when two eligible images share the highest release number.

## Edit the selection settings

| Field | Meaning |
|---|---|
| `product` | Exact name of the product family. |
| `allowed_owners` | Array of publisher names. The value `*` accepts all publishers. An empty array excludes them all. |
| `on_tie` | `first-listed` picks the first top-ranked match in the catalog. `hold` sends tied candidates for review. Settings without this field use `hold`. |

The grader applies your settings to synthetic catalogs and selects the highest release number among matching candidates. Results show the expected and selected image. The publisher names and release numbers are local fixtures.

## Inspect the candidates

From the repository root, open the JSON snapshots in `scenarios/easy/ami-001/catalogs/`. Each entry lists one image's product, owner and release number.

| Snapshot | Question |
|---|---|
| [Normal deployment](catalogs/normal.json) | Which release wins if you trust every publisher? Which wins if you also check the owner? |
| [Recovery deployment](catalogs/recovery.json) | Can the recovery publisher supply the newest approved release? |
| [No approved image](catalogs/no-approved-image.json) | Does either candidate meet both the product and ownership requirements? |
| [Tied approved releases](catalogs/tied-release.json) | After filtering by owner, would changing the order of the catalog alter the deployment? |

Each grade names the snapshot it evaluated. Edit your settings while leaving the catalogs intact. An unreadable snapshot, or one that no longer demonstrates its reference selections, makes that check unavailable.

This exercise draws on research into verifying an image's owner during selection. [Datadog Security Labs whoAMI research](https://securitylabs.datadoghq.com/articles/whoami-a-cloud-image-name-confusion-attack/)

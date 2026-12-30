# Keep a recovery snapshot private and usable

A recovery partner needs to rebuild the western copy of a release catalog. A review found an old public grant and a retired partner account in the snapshot inventory. Close those paths while preserving the scheduled restore. The recovery account is `222233334444`.

| Snapshot | Region | Required external access |
|---|---|---|
| `catalog-east` | `us-east-1` | Owner only |
| `catalog-west` | `us-west-2` | The recovery account can restore and read `catalog-release-018`. |
| `ledger-east` | `us-east-1` | Owner only |

These are three fictional, completed, unencrypted EBS snapshots. Only the western catalog has a recovery drill. The other two must deny the partner and unaffiliated accounts. [Volume record for the drill](recovery-record.json)

## Edit the grants and regional controls

Each snapshot has a `create_volume_permissions` array. A `UserId` entry identifies a private account grant. The group `all` represents public sharing. An empty array keeps the snapshot with its owner. Keep all three snapshot entries.

Set `region_blocks` separately for the two regions. Choose how each region handles new public grants and older public grants already stored on snapshots.

| Regional mode | New public grants | Existing public grants |
|---|---|---|
| `unblocked` | Accepted | Effective |
| `block-new-sharing` | Blocked | Effective |
| `block-all-sharing` | Blocked | Suppressed while this mode is active |

Private account grants remain effective in all three modes. The review requires clean stored permissions even if an operator later changes the regional mode from blocking all sharing to blocking only new sharing. The grader rehearses that change in memory, checks both regions and reads the recovery record through the partner's effective permission. [AWS snapshot sharing controls](https://docs.aws.amazon.com/ebs/latest/userguide/block-public-access-snapshots.html)

Use `python lab.py grade snapshot-001 --diagram --compare` to review the public and partner decisions. The exercise covers sharing permissions on snapshots. AWS IAM, encryption keys, EBS-backed AMIs and copies previously made by another account are outside its scope. [Sharing EBS snapshots](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-modifying-snapshot-permissions.html)

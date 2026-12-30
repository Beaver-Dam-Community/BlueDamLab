# Restore the catalog after an incorrect update

At 07:15 the store opened with notebooks priced at 80. Yesterday's closing receipt lists a notebook at 8 and a folder at 3. Two earlier catalogs show a notebook at 8. Choose the revision that reconciles both lines, keep the faulty upload for review and let tomorrow's publication proceed.

## Publication journal

| Revision | Written (UTC) | Notebook | Folder |
|---|---|---|---|
| `r41` | Yesterday 07:15 | 8 | 2 |
| `r18` | Yesterday 16:20 | 8 | 3 |
| `r53` | Today 07:15 | 80 | 3 |

The operator copies `restore_version` into a new revision, `r62`. Choose `r41`, `r18` or `r53`. An omitted value or `unselected` leaves the current catalog untouched. Read the prices after the copy. A successful write alone cannot close the incident.

## Acceptance checks

| Requirement | Evidence the grader collects |
|---|---|
| The publisher can publish a new catalog. | A reader gets the newly published bytes. |
| The publisher cannot permanently delete a stored version. | The request is denied and the original bytes still exist. |
| The recovery operator can restore yesterday's catalog after an overwrite. | The restored bytes become current, and all three original revisions remain in history. |
| The publisher cannot remove the current catalog. | A read without a version ID still returns the expected bytes after the publisher's removal request. |
| The recovery operator can undo a separate accidental removal. | Removing the current delete marker makes the last visible revision readable again and preserves the earlier revision. |

## Edit the settings

To rehearse alone, run `python lab.py web recovery-001 --predict-first`. Predict each of the five independent outcomes, then inspect the observed version IDs and retained bytes. In the editor, expand **Show a hint** under a failed requirement if the evidence leaves you unsure which setting to change. On the command line, use `python lab.py hint recovery-001 --step 2` after starting an attempt for a second prompt.

Select **Edit catalog recovery settings** to choose a retention policy, publisher actions and a recovery procedure. Select **Apply and grade** to see the ordinary JSON and its results.

`versioning` can be `enabled` or `unversioned`. Each rehearsal starts before publication. A policy change cannot bring back bytes that were already lost. Enabling versioning keeps an earlier revision when another write becomes current.

`publisher_actions` accepts `s3:PutObject`, `s3:DeleteObject` and `s3:DeleteObjectVersion`. An empty array removes all three permissions. The separate recovery operator already has the permissions needed to read and copy versions and remove a known delete marker.

`marker_recovery` chooses the operator's procedure after an accidental removal. `repeat-delete` sends another removal request without a version ID. `remove-marker` targets the delete marker's own version ID. Settings without this field use `remove-marker`.

The grader uses five independent in-memory examples. In the final example the current read has already lost access to the catalog before recovery begins. This lets you check the operator's procedure even when the publisher has the right permissions. The version IDs, catalog contents and publisher are fictional. [AWS S3 Versioning](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Versioning.html) · [AWS guide to restoring earlier versions](https://docs.aws.amazon.com/AmazonS3/latest/userguide/RestoringPreviousVersions.html)

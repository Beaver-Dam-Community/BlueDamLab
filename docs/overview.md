# BlueDamLab · Cloud Defense Lab

**Practice the fix. Prove the service still works.**

BlueDamLab is a solo AWS defense lab. Investigate synthetic evidence, repair IAM permissions, recover an S3 file, close an audit gap or restrict backup key use. Each check explains what changed and how it affected the score.

## A question for the operator

A shipment is on hold. Three versions of the dispatch register have the same file size. Two were saved after approval. Which save first changed the destination, and which version can dispatch trust?

In one S3-003 run, the signed receipt specified East dock. The first incorrect save changed the destination to West. A later save kept West and changed the seal. The learner traced both edits and made the approved bytes current again while keeping the earlier saves available for review.

## What earns the last 50 points?

In a real AWS walkthrough, the learner identified the incident and source before repairing the register. The first grade was 50/100. A new upload raised the score to 100/100. These values describe that attempt.

| Check | Before | After |
|---|---:|---:|
| Identify the first incorrect save | 10 | 10 |
| Identify the approved source | 10 | 10 |
| Match the signed contents | 0 | 30 |
| Create a new current version | 0 | 10 |
| Preserve the original versions | 20 | 20 |
| Keep the status feed unchanged | 10 | 10 |
| Read the approved file as dispatch | 0 | 10 |
| **Total** | **50** | **100** |

The last check uses a separate reader role in AWS mode. It requests the register without a version ID, just as dispatch would. The grader checks a snapshot of these specific operations. It cannot tell whether identical bytes arrived by copy or re-upload.

## Four incidents in this build

- **IAM-001 · The Forgotten Permission.** Two desks inherited excessive access after a handover. Restore least privilege. Four required operations must still succeed and two cross-desk writes must fail. Multiple policy arrangements can pass.
- **S3-003 · The Last Approved Register.** Compare the incident timeline with the signed receipt, recover a version, preserve evidence and verify the dispatch read. Export the result and cleanup details in JSON or printable HTML.
- **[TRAIL-001 · The Missing Audit Trail](trail-001.md).** Compare six receipts with the logged activity. Correct the selector and check a new batch for both missing and unwanted events. This investigation runs locally.
- **[KMS-001 · The Backup Key](kms-001.md).** Trace an unexpected read to its original grant. Limit the next restore to the right backups and keep the writer working. This investigation runs locally.

The browser presents the case. Python grades it with deterministic checks and SQLite saves progress. The practice records are fictional. AWS mode uses real training resources and dedicated roles. No exercise sends evidence to an LLM.

## Try it locally

Follow the [quick start](../README.md#quick-start), run `python lab.py web` and open the printed address. Use **All incidents** to return to the dashboard. All four cases work offline with Python 3.9+ and SQLite. No cloud credentials are needed for local practice.

For a repeatable demonstration, run `python lab.py demo --check` first. Then use `python lab.py demo` and try the [comparison worksheet](demo.md#compare-two-repairs-with-the-same-score). Two repairs can earn 80/100 while one removes a grant that the other keeps. The comparison shows which policies still allow each role to write.

For an optional live session, use a dedicated training account and follow the [IAM](iam-console.md) or [S3](s3-003.md) setup guide. Budget at least 15 minutes for S3 versioning setup. Charges may apply until cleanup. Keep exported account and resource identifiers private.

[Project README](../README.md) · [Apache-2.0](../LICENSE) · [Third-party notices](../web/THIRD_PARTY_NOTICES.txt)


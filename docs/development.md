# Development plan

BlueDamLab is a personal project for people who operate cloud services. Each exercise starts with a request from someone who depends on the service. The learner edits a configuration and checks whether the unwanted access is blocked and the requested work still succeeds.

## Current milestone

Support three independent investigations in [IAM-001](iam-001.md), [S3-003](s3-003.md) and [TRAIL-001](trail-001.md). The local workspace connects the original duty evaluator to a five-step investigation. See the [architecture and verification commands](architecture.md).

| Acceptance check | Evidence |
|---|---|
| Learners can remediate through the AWS console | On an isolated training stack, load policy links, edit the shared policy in IAM, detach a desk on Entities attached, regrade each change, verify four required operations and two denials, and check cleanup. |
| A first-time learner can work offline | A clean checkout opens the bundled interface with Python. |
| The report explains partial repairs | A shared-policy edit can leave a second grant. A blanket removal interrupts real work. Both receive partial credit. |
| Findings and remediation stay independent | Changing the policy leaves the original event and grant sources intact. |
| A learner can resume safely | Reload, concurrent tabs, restart and export are covered by browser tests. |
| The result is reproducible | The CLI recalculates a browser report using the same Python grader. |

Next, observe a solo learner completing the case without the walkthrough. Check whether they can explain which permission survived the partial repair, why two writes target different objects and why the shift log alone is insufficient. Use that feedback before adding another core incident.

## S3-003 · Register recovery

**The Last Approved Register** continues the release story after IAM-001. A records lead needs the register restored before shipment. Preserve the evidence and keep unrelated records online. Use an isolated versioned training bucket with synthetic records. Give the learner an approved receipt, a version history and a later unapproved save. This case runs independently of the IAM stack.

- Identify the approved revision from the receipt and explain the discrepancy.
- Restore the approved bytes as a new current version through the S3 console.
- Grade the current read, original version IDs and contents, an unrelated object, and the normal reader’s access. Reject a repair that removes evidence.
- Verify the exact original IDs, the latest bytes and the reader response with deterministic checks.

The [recovery workspace](s3-003.md) includes local practice and an optional AWS transport tested with Moto. See [live verification](s3-003.md#live-verification) for the separate SDK and console results.

## Classic exercise support

| Deliverable | How to verify it |
|---|---|
| Independent Easy scenarios | Start any exercise from the catalog. Each folder contains the brief, initial settings, checks and walkthrough. |
| Reproducible grading | Download a grade record. Replay it on another local checkout and compare each check with the saved evidence. |
| Useful failure feedback | Try an overly restrictive fix. The report should name the legitimate operation that broke and show the observed outcome. A missing fixture should be reported as unavailable. |
| Learner workspace | Resume an edited attempt, reset it and inspect the backup. Archive one scenario and start it again. Its previous files and other active scenarios should still be available. |
| Local browser practice | Open a scenario guide, grade edited JSON, inspect the evidence and download the draft. Enable workspace editing to save changes and recover an earlier draft after concurrent edits. |
| Contribution workflow | Generate an exercise from the template and run it through the shared commands without editing the runner. |

Earlier exercises are available with `python lab.py web --all`. Optional Terraform previews render S3 role policies and storefront ingress rules for local grading. [Full reference](../REFERENCE.md) · [Contributor guide](../CONTRIBUTING.md)

## AWS integration checks

[Browser verification](iam-live.md#verify-a-saved-browser-submission) compares a saved submission with the original configuration in one temporary stack. The default application and test suite remain offline.

The [IAM simulator check](iam-simulation.md) compares the core role decisions with AWS on fictional resources. The [live IAM check](iam-live.md) compares the same decisions with actual S3 requests and independent readback. The [S3 integration check](s3-live.md) uses temporary execution roles to test publication, denied deletions, version recovery and lifecycle expiration headers. Actual lifecycle removal after the scheduled deadline and the separate reports-bucket deployment remain outside its scope.

# Development plan

BlueDamLab is a solo practice tool for cloud defenders. Each incident starts with someone who needs a service to keep working. The learner has to explain both the problem and the evidence that a repair preserved normal work.

## Current milestone

A learner should be able to investigate, repair and check all four incidents offline, then explain the result to someone else. Start with [local practice](../README.md#quick-start). For a repeatable review, use [the same-score worksheet](demo.md#compare-two-repairs-with-the-same-score).

| Incident | Question to ask before grading | What to look for after grading |
| --- | --- | --- |
| [S3-003](s3-003.md) | If both copies earn 60, which field still disagrees with the signed receipt in each one? | Match the new current version to the receipt, verify every original ID and confirm the dispatch reader gets the approved file. |
| [IAM-001](iam-001.md) | If both repairs earn 80, which policy still gives the release operator an extra write? | Trace each remaining grant to a desk and check both blocked writes and all four legitimate duties. |
| [TRAIL-001](trail-001.md) | If both selectors earn 50, which writer is missing from each batch? | Match receipts by actor and operation, check the production boundary and account for future keys. |
| [KMS-001](kms-001.md) | If both grant plans earn 85, which one breaks the next restore? | Trace an original read to a grant and distinguish a grant constraint from the context required to open a particular copy. |

### How to review a change

Choose the smallest relevant rehearsal, then run the [full local checks](../CONTRIBUTING.md#run-the-checks) before distributing a build. The examples below use fictional evidence.

| Change | Rehearsal | Expected result |
| --- | --- | --- |
| First launch or packaging | Run `python lab.py demo --check` in a fresh [snapshot](releasing.md#rehearse-locally). | The bundled pages load and all four local graders agree with their saved reports. The rehearsal leaves no practice folder. |
| Grading logic | Run the [contributor examples](contributing-a-check.md) and [scoring matrices](grading.md#check-the-scoring-rules-offline). | A legitimate repair passes, a partial fix loses the appropriate points and a broken service stays visible in the result. |
| Explanation or comparison | Run `python lab.py demo --worksheet`. Predict an outcome, compare A with B and improve B. | The new check can reach 100. **Original A and B** still explains the equal scores. The prediction never changes the grade. |
| Recovery or storage | Use a disposable workspace. [Interrupt a save](../README.md#resume-interrupted-local-practice), then reopen the same address. | Review the pending edit before applying it. A different workspace at that address cannot take over the pending edit. |
| Report format | [Compare two downloads](grading.md#compare-downloaded-files), then [reopen one](demo.md#continue-from-a-saved-report) in a fresh demo. | Current scoring rules reproduce the evidence and totals, or explain a mismatch. The original download remains untouched. |
| Demo save and resume | [Reopen a worksheet ZIP](demo.md#continue-from-a-demo-zip) after closing the original demo. | Each case starts with one check for B. A new repair compares against B. Replaying the original ZIP still gives the original eight grades. |
| Keyboard or mobile navigation | From `web/`, run `npm test -- tests/keyboard.spec.ts` after the [frontend setup](architecture.md#rebuild-and-test). | A learner using the keyboard can finish each case on a narrow screen and download a report that replays successfully. |

### Next learner review

Ask a first-time visitor to work without the walkthrough. Watch where they stop, which piece of evidence they cite and how they verify the service still works. Ask them to explain two equal grades in their own words, then recover a missed download from [workspace history](grading.md#recover-a-missed-download). Record the confusing step and the expected outcome using fictional labels only.

### Candidate incidents

See the [January and February roadmap](../ROADMAP.md) for the proposed schedule and release checks. The current dashboard contains the four incidents above. Before adding another case, [describe a distinct decision](../CONTRIBUTING.md#propose-a-new-incident) and show how an offline check can distinguish a partial repair from a working one.

| Topic | Possible decision | Service outcome to preserve |
| --- | --- | --- |
| VPC | Restrict a service's network access to the intended callers. | Required application traffic and health checks still succeed. |
| GuardDuty | Decide which fictional finding needs follow-up and what evidence would justify closing it. | An unrelated routine job continues and a recurring finding remains visible for review. |
| Backup | Choose a recovery point using the incident timeline and integrity records. | A restored workload completes a normal task and the recovery points survive. |
| EventBridge | Identify why a recorded event failed to alert the response team. | The intended team receives one alert for each relevant event. |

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

# Changelog

## Unreleased

- Compare a saved local grade with an independent replay using `python lab.py review report.json --compare`. Identify changed decisions even when the total stays the same.

- Detect stale local grades across tabs and browser history. Keep the last snapshot labeled during connection loss and check again without resubmitting.

- Label each practice step for assistive technology. Jump from a partial score to the first missed check and navigate the remaining items by keyboard.

- Point the quick start to all three incidents on main. Check the extracted app on loopback and explain how to recover from an unavailable port or workspace.
- Recover interrupted local edits, recheck saved grades and replay new S3 JSON reports offline. Verify completed report downloads in every incident.

- Share keyboard navigation across all three mobile menus. Keep focus inside the open menu, restore it on dismissal and leave the workspace usable after a resize.
- Keep UI files together for each running server. A rebuild on disk takes effect on the next launch.

- Check the bundled UI against a temporary build and exercise all three incidents in Chromium in GitHub Actions. Contributors can run `npm run check:bundle` in `web/` without replacing the running lab.

- Add [TRAIL-001](docs/trail-001.md), an offline audit investigation with rotating shifts, before-and-after replay, eight checks, saved history and exportable verification logs. Recalculate an exported grade with `python lab.py review`. Use `web --classic trail-001` for the original worksheet.

- Keep the IAM workflow on the current step until a restart has finished loading the next shift. Detect concurrent edits during the changeover.

- Run `python lab.py demo` for a repeatable offline S3 investigation with temporary progress. Follow the [five-minute demo](docs/demo.md) through a partial repair, a full recovery and a loss of evidence.
- Keep demo notes and navigation separate from regular local practice, including when reusing a browser address.
- Resolve temporary directory aliases in the Windows workspace and concurrent editing tests.

## v0.1.0-alpha (pre-release)

This is the first BlueDamLab alpha. Start with the [quick start](README.md#quick-start) or read the [release notes and limitations](docs/releases/v0.1.0-alpha.md). Run `python lab.py --version` to identify the checkout.

- Open the incident dashboard with `python lab.py web`. Choose an investigation, resume a saved step or review the last grade. Direct links use `/iam-001` and `/s3-003`. AWS modes display a cost and cleanup reminder.

- Introduce BlueDamLab as the public name for Cloud Defense Lab and license original project material under Apache-2.0. Existing commands, AWS role names and saved workspaces stay compatible.

- Show S3-003 incident events around the signed receipt and compare any two original records or the receipt without changing the selected answers.
- Resume active attempts with separate server and console guidance, a read-only access check and a shortcut to inspect an existing upload.
- Track report requests, verify saved files locally and export a printable offline HTML report alongside the existing JSON option.

- Give S3-003 incidents independent revision labels and optional follow-up saves. Grade the first incorrect write and explain subsequent changes.
- Guide learners through expired console sessions and slow downloads, save a verified copy as `register.json` and offer a single grade and cleanup report after confirmed removal.

- Vary S3-003 evidence, approval times and recovery sources while preserving past attempts. Coordinate setup and role guidance, check duplicate downloads by content, distinguish previews from grades and export run-specific reports with cleanup details.

- Prepare the S3-003 console role during setup, follow English instructions with Korean menu labels and check the downloaded file locally before upload. Separate billing widget warnings from S3 errors. Update the training role for read-only Object Lock configuration access.
- Highlight per-check gains and losses in the S3-003 debrief and make report export and cleanup the next steps after a passing AWS grade.

- Reopen S3-003 versions after upload and refresh the live inventory without recording a grade. Compare register fields and version history, review causes and prevention, and confirm cleanup directly from Debrief.
- Allow the S3-003 restorer to read default encryption and storage class on training buckets. Existing installations need the [role update](docs/s3-003.md#optional-live-setup).

- Start S3-003 setup from Briefing, track the wait during investigation and follow a guided console recovery with session selection, regional links, version ID copying and upload instructions. Existing installations need the restorer role update for bucket ownership reads.
- Add [S3-003 · The Last Approved Register](docs/s3-003.md) with receipt comparison, simulated version recovery, a seven-part Python grader, JSON reports, and an optional dedicated S3 console mode. Verified setup, recovery, grading and cleanup in a real AWS account using the dedicated roles and AWS SDK.

- Complete IAM-001 in the AWS console using scoped policy links, the role switch shortcut and attachment refresh. Preserve timestamped checks within the page and distinguish failed reads from empty assignments.
- Link failed duties to individual S3 decisions. Label draft progress, fictional time, AWS verification time, stack runtime and cleanup separately.

- Start IAM-001 at Briefing and resume browser progress. Add reversible evidence filters, a quick duty roster, case notes, incident updates and a pinned action bar.
- Adjust investigation support across Easy, Medium and Hard. Split the debrief into sections and include optional handoff and retrospective text in Markdown.
- Distinguish the server CLI identity, stack state, grading status and manually confirmed AWS browser role.

- Rotate IAM-001 shifts, preserve existing attempts and support seeded JSON review. Add ticket and version records, event tracing, service impact, check comparisons and fewer upfront solution cues.
- Add console login checks, staged deployment status, illustrative costs, elapsed time, opt-in cleanup deadlines, deletion receipts and same-incident redeployment.

- Expand IAM-001 with shift messages, a synthetic CloudTrail investigation, cited IAM changes, three hints, interactive permission paths, before/after decisions and a Markdown incident report. Older drafts need citations to earn full diagnosis credit.
- Add optional SDK support and measured durations for AWS console checks. Keep CLI support and independent S3 readback.

- Add a [dedicated operator role](docs/iam-operator.md) and reusable desk and auditor permissions boundaries. Reject root sessions for IAM-001 deployment and grading.

- Add [AWS console practice](docs/iam-console.md) to IAM-001. Work on real managed policies, rerun S3 checks, resume across server restarts and end the stack explicitly.

- Verify a saved IAM-001 submission against live S3 requests from the browser. The debrief now records the six original and six submitted decisions, independent readback and stack cleanup. AWS verification is opt-in.

- Focus the default course on IAM-001. The new local incident workspace supports evidence selection, policy edits, JSON previews, five scoring categories, autosave and export. Use `python lab.py review` to recalculate a report. Earlier exercises remain available with `--all`.

- Require a matching Lifecycle notification and a missing object for the [accelerated S3 expiration check](docs/s3-expiration.md).

- Compare 42 desk operations with [actual AWS access decisions](docs/iam-live.md) and read back the object contents after each role finishes.

- Verify catalog recovery and lifecycle deadlines with [temporary AWS resources](docs/s3-live.md). Offline practice remains the default.

- Compare 42 local IAM decisions with the AWS policy simulator using a named CLI profile. [Integration guide](docs/iam-simulation.md)

### Exercises

- Added classic exercises covering IAM duties, catalog recovery and object retention. [Classic tools](REFERENCE.md#classic-tools)
- Check overlapping grants and receipt coverage after a partial repair. Recovery requires an explicit source revision. Replaying an older recovery record can show a changed grade.
- The full collection remains available. The nightly-output exercise follows a batch write with a readback under the same role and a separate confidentiality check. [Scenario catalog](REFERENCE.md#easy-exercises)
- Predict access and recovery outcomes in the nightly-output, catalog-recovery and IAM duty exercises. Retry only missed questions with the answers hidden. Save unfinished worksheets and resume them in another local session. [Solo practice](REFERENCE.md#practice-on-your-own)
- Carry an unsaved reports policy into the nightly exercise or open one of two handovers. Compare all twelve modeled S3 permissions, including changes outside the graded operations. [Nightly output](scenarios/easy/s3-002/README.md)
- Edit version retention, publisher permissions and delete-marker recovery in a browser form. Older settings keep their implicit recovery procedure. [Catalog recovery](scenarios/easy/recovery-001/README.md)
- Inspect the operations behind access decisions. The S3 and IAM exercises show which permissions change after an edit. The IAM exercise also replays a shift's requests against its role policies. [IAM exercise](scenarios/easy/iam-001/README.md)
- Evaluate a file-sharing agreement in either the simple settings format or an unsigned worksheet with Azure storage sharing fields. Both formats check the same files, permissions and handover times. [File-sharing exercise](scenarios/easy/share-001/README.md)
- Select management and object data events for an audit review. Inspect a five-event replay and check whether the chosen prefixes cover future files. [Audit collection exercise](scenarios/easy/trail-001/README.md)
- Rehearse a credential rotation with a working candidate, an unregistered version and a version bound to a neighboring ledger. Check both the new and cached workers. [Credential rotation exercise](scenarios/easy/rotation-001/README.md)
- Test public snapshot sharing across two regions and rehearse a named partner's restore. A mode-change rehearsal detects a public grant that is currently suppressed. [Snapshot exercise](scenarios/easy/snapshot-001/README.md)
- Restrict an intake queue to the manifest bucket and its owner. Replay an update and a late duplicate, then inspect which deliveries became worker receipts. [Manifest queue exercise](scenarios/easy/queue-001/README.md)
- Check a release artifact's bytes and verified build source before promoting it. The release exercise covers an approved rollback, changed content, an unverified claim and builds from other sources. [Release provenance exercise](scenarios/easy/provenance-001/README.md)
- Evaluate exact-match OIDC role trust policies with multiple Allow and Deny statements. Inspect a specific unapproved audience and subject when the recorded release jobs all receive the right decision. [Deployment trust exercise](scenarios/easy/oidc-001/README.md)
- Review IPv4 TCP ingress across two fictional security groups attached to one storefront. The evidence identifies the group that still permits outside SSH and the extra ports its rules open. [Storefront exercise](scenarios/easy/network-001/README.md)

### Grading and saved work

- Search exercise briefs and filter the catalog by workspace progress. A filtered view keeps the overall completion count visible.
- Set analyst sign-in requirements or rehearse a credential handover using labeled options in the browser. Contributors can declare a choice form alongside an exercise's existing JSON settings.
- Compare a draft with an archived attempt. For exercises with event identifiers, inspect which records were added, removed or changed and see their before-and-after values. The command line exports the same differences as JSON Lines.

- Grade the starter, edit the settings and compare outcomes with either the starter or an earlier attempt. The grade includes an observation for each requirement. A check that could not run is reported separately.
- Open a self-contained HTML grade in a browser. Review measured outcomes, earlier evidence and any guidance for failed or unavailable checks. The report works offline.
- Edit a draft and grade it in the local browser interface. Read the English exercise guide, inspect linked fixtures, download your settings and regrade them with the command line. [Browser quick start](REFERENCE.md#practice-in-a-browser)
- Enable workspace editing to save a browser draft directly, reopen it from the catalog and recover the earlier settings from a backup. Concurrent edits are reported in the page.
- Download a grade with its settings and replay it against the installed exercise. The fresh grade identifies changes in observations, feedback and check results.
- Regrade a downloaded JSON record from the browser catalog and inspect the fresh evidence for the selected file.
- Edit S3 folder access with menus. Add, change or remove a rule for either role, then check its effect on the three operations.
- Edit the storefront's TCP ports and IPv4 sources in the browser. Review both groups in a security group snapshot and remove or replace a permission while keeping its group's other rules intact.
- Trace a single IPv4 client and TCP port against the current storefront draft. Both the browser and command line identify the exact rule or rules that allow the connection.
- Review and download event evidence directly from the browser in the audit collection and manifest queue exercises. The draft uses the same local event exporter as the command line.
- List the settings saved in an exercise's active workspace. Compare a browser draft with a selected saved file and inspect the change in each requirement.
- Start a separate draft from a named sample in the storefront, deployment trust or storage sharing exercise. The browser compares changes with the sample, and the contributor verifier checks each declared input.
- Export all exercise briefs and the current workspace results together. Expand a scenario in the workspace report to inspect its evidence or see how to start it.
- Find archived attempts in the catalog and workspace status. The HTML workspace report includes a restore command for each available archive.
- Choose a workspace, save a copy before an edit, reset an attempt with a backup or archive it with its notes. Restore a selected archive to continue working with all its files. Use the catalog, workspace status and grade JSON outputs to read progress from another tool. [Runner commands](REFERENCE.md#review-an-attempt)

### Contributors and local infrastructure

- Generate an independent Easy scenario from the included template. The runner discovers its brief, settings and grader, and the test suite checks its example outcomes. [Contributor guide](CONTRIBUTING.md)
- Render S3 role policies with local Terraform and grade the resulting policy documents. The optional storage fixture has Terraform mock tests for its seed objects, storage settings and role policies. Live AWS validation is a later milestone. [Storage fixture](scenarios/easy/s3-001/environment/README.md)
- Render compact storefront rules into two security groups with local Terraform, then regrade the resulting snapshot. [Ingress preview](scenarios/easy/network-001/README.md#render-your-compact-rules-with-terraform)
- Grade a known, non-sensitive root output from a Terraform plan before deployment. Compare two saved plans or export just the selected output and its grade. [Plan grading](REFERENCE.md#grade-a-terraform-plan-before-deployment)

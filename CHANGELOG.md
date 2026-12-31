# Changelog

## Unreleased

This checkout includes four local incidents. The [published alpha](docs/releases/v0.1.0-alpha.md) includes IAM and S3. Follow the documentation that comes with your copy.

### Project planning

- Add a [roadmap](ROADMAP.md) separating playable investigations from proposed cases and describing how to review each candidate.

### Start a case

- List the available incidents and their direct commands in the quick start. Check the extracted app on loopback and explain how to recover from an unavailable port or workspace.
- Run `python lab.py list` for launch commands and `python lab.py status` for saved scores and the first check to revisit. Use `--incidents --html` for a printable summary. Classic JSON and HTML formats still work.
- Open **Practice guide** for a hint at the current step. Try an IAM grant, an S3 copy, a TRAIL prefix or a KMS context without submitting an answer. After a local pass, practice [explaining the evidence](docs/grading.md#practice-a-handoff).
- Label each practice step for assistive technology. Jump from a partial score to the first missed check and navigate the remaining items by keyboard.
- Share keyboard navigation across all four mobile menus. Keep focus inside the open menu, restore it on dismissal and leave the workspace usable after a resize.
- Bundle fixed weights of Public Sans so headings remain distinct in WebKit offline.
- Fit the dashboard and worksheet controls on short presentation screens. Preserve focus when leaving a guide, restart dialog or S3 action.

### Investigate and repair

- Launch a repeatable briefing directly with `python lab.py demo kms-001` or another incident ID. Use **Choose next shift** after a KMS pass to repeat the case or practice a different starting plan.
- Add [KMS-001 · The Backup Key](docs/kms-001.md). Trace an unexpected read, propose grants and check the next backup and both restore jobs against a fresh batch. All eight checks use fictional records locally.
- Print or save the original KMS investigation sheet. Use `demo --from-evidence` to repeat the case with a blank answer sheet. The printed report separates the original finding from the checked grant plan.
- Compare two 85-point grant plans in the worksheet. The new four-page handouts and eight-check ZIP include KMS. Earlier single reports and three-case ZIPs remain readable.
- Resume an unfinished KMS-001 grant plan in a separate demo with `demo --from-draft`. The new demo has no inherited grades.
- Explain how the cited grant relates to the cited receipt when either answer misses the first unexpected read. Enlarge printed receipt labels while keeping the two-page report.
- Revisit missed KMS checks by revision. After a pass, undo one change at a time on the same batch to see which jobs would fail. These comparisons never change the recorded result.
- Use the suggested filename to reopen each KMS download. The app warns when a draft predates your edits. File selection for report verification now fits phone screens in KMS and TRAIL.
- Hide stale previews when a KMS or TRAIL save fails. Review unsent grant edits and resume a single saved grade or the latest check of each case in a demo ZIP.

- **IAM-001.** Navigate events with arrow keys, Home and End. Trace each duty through the remaining grants in Easy mode. Jump to a policy or role assignment. Print the access decisions and written handoff. Hard mode keeps decision details hidden until a pass.
- Keep the IAM workflow on the current step until a restart has finished loading the next shift. Detect concurrent edits during the changeover.
- **S3-003.** Distinguish selecting a source, serving the wrong copy and losing an original. Compare receipt fields with the actual dispatch read. Print the full version timeline and evidence status.
- Add [TRAIL-001](docs/trail-001.md), an offline audit investigation with rotating shifts, before-and-after replay, eight checks, saved history and exportable verification logs. Recalculate an exported grade with `python lab.py review`. Use `web --classic trail-001` for the original worksheet.
- Explain CloudTrail event types in TRAIL-001, highlight path differences, keep selected evidence visible across filters and let learners isolate changes in the replay. Each check rotates the verification records and explains scope errors. Download the report beside the score and replay both new and earlier reports offline.
- Separate missing activity from extra collection in TRAIL. Handle pasted formatting marks without silently trimming a real space or changing a prefix. Print all six requests, including any hidden by a filter.

### Compare grades and recover reports

- Use **Compare saved reports** to review one download or compare two verified local grades. Check submitted answers alongside points, IAM grants, S3 reads, TRAIL coverage and KMS grant decisions. A pair of equal scores can describe different service outcomes.
- Compare a saved local grade with an independent replay using `python lab.py review report.json --compare`. Identify changed decisions even when the total stays the same.
- Compare two downloaded local grades from the same shift with `python lab.py review after.json --against before.json`. Replay both reports before showing point changes, S3 original version IDs and dispatch reads, IAM access changes or TRAIL verification batches.
- Compare with the preceding check in a local debrief. Use **Explain grade** in **Workspace history** to inspect and print one verified check from a current or earlier attempt. Download a replay copy after editing a draft or restarting a case. Local report filenames identify the attempt and score.
- Use [`python lab.py reports`](docs/grading.md#recover-without-opening-the-lab) to recover verified grades without starting a server. If a draft is damaged, read earlier checks where the attempt and revision can still be established.
- Download a progress summary without answers or workspace paths. The browser rechecks the visible counters and grades before saving. Earlier AWS verification is labeled separately.

### Run a workshop

- Open **Presenter notes and answers** in the local kit for a three-minute walkthrough. Packaging checks all four case links and prints a separate one-page presenter PDF with answers.
- Run `python lab.py demo` for a repeatable offline S3 investigation with temporary progress. Follow the [five-minute demo](docs/demo.md) through a partial repair, a full recovery and a loss of evidence.
- Start every offline demo with the same first IAM, S3, TRAIL and KMS cases. Try the presenter walkthroughs and compare the downloaded grades after switching cases.
- Run `python lab.py demo --check` to rehearse grading, comparisons, downloads, reopening and repeated shifts on disposable local servers. **Repeat this shift** starts a new attempt with the same evidence.
- Use [the offline worksheet](docs/demo-comparisons.html) without a server or scripts. Select a prediction and open its explanation. Print blank questions or presenter notes without the selections.
- Run `python lab.py demo --worksheet` to start with eight graded repairs. Compare each original pair and improve B. After a pass, move to the next unfinished incident or jump to the download button after four passes. Print all four cases with or without explanations, even after making more repairs.
- Save all verified checks from active demo attempts in one ZIP. Review it on the dashboard or with `python lab.py review FILE.zip`. Compare the first and latest grades and the last two repairs. The latest check determines each verdict.
- Continue from a verified JSON report or ZIP with [`demo --from-report`](docs/demo.md#continue-from-a-saved-report). A new temporary demo starts with the latest graded answers for each included incident. The download stays intact.
- Keep demo notes and navigation separate from regular local practice, including when reusing a browser address.

### Resume interrupted practice

- Find browser backups on the incident dashboard. Local practice shows the port to reuse after a disconnect. Temporary demos explain how to recover in the same tab.
- Reopen interrupted work after pressing Escape or choosing Review later. The browser keeps the pending backup until you resolve it or it expires.
- Review changed fields before restoring an IAM, TRAIL or KMS draft. Retry a save from the original tab if browser storage is unavailable. For S3, compare the requested source with the saved version before retrying a copy.
- Preserve unsent edits when a different workspace appears at the same address. Keep separate IAM notes for each workspace and recover individual notebook fields. Disputed drafts remain available for download.
- Handle a tab closing during a response without reporting a false workspace failure. A completed grade remains available when the learner returns.
- Detect stale local grades across tabs and browser history. Keep the last snapshot labeled during connection loss and check again without resubmitting.
- Check saved answers and grading details after a restore, including when the total and revision stay the same. Keep selected history comparisons in view when another tab submits a grade.
- Recover interrupted local edits, recheck saved grades and replay new S3 JSON reports offline. Verify completed report downloads in every incident.
- Prevent offline review from scoring an interrupted browser backup against the default IAM shift. Explain which local report to choose for unfinished downloads, AWS snapshots, policies and audit logs.

### Protect grading history

- Keep local drafts accessible when a grade record is incomplete. Recheck the saved answers without resetting the incident or deleting its history.
- Replay prior submissions before using saved breakdowns. Exclude invalid timestamps, incomplete IAM decisions and inconsistent points while preserving the original records. Cache recent verified results only for the exact saved inputs.
- Preserve known gaps in S3 and TRAIL history. Advance the next audit batch after a lost summary. Use a fresh check when the latest grade is uncertain. Leave the other incident cards available if one attempt cannot be read.

### Test and package a checkout

- Try [sixteen contributor examples](docs/contributing-a-check.md) and [56,928 scoring combinations](docs/grading.md#check-the-scoring-rules-offline) across the four incidents. The guide lists the inputs and limits of each set.
- Keep UI files together for each running server. A rebuild on disk takes effect on the next launch.
- Check the bundled page, scripts and styles before opening practice files. Keep the old page available during a rebuild and retry startup if the bundle changes.
- Check the bundled UI against a temporary build and exercise all four incidents in local Chromium tests. Contributors can run `npm run check:bundle` in `web/` without replacing the running lab.
- Build a separate rehearsal ZIP with `python tools/package_release.py --snapshot`. Its filename identifies the commit or staged tree and keeps versioned release files separate.
- Use [`--presenter`](docs/releasing.md#build-an-offline-presenter-kit) for an offline kit with a start page, source, two worksheet handouts, eight fictional reports and three KMS investigation sheets paired with original case files. Run `npm run guide` in `web/` to capture six screenshots and verify the teaching files.
- Reject local grade files, browser traces, infrastructure backups and SQLite sidecars in source snapshots. Check renamed JSON reports as well as filenames.
- Preserve non-ASCII text when redirecting HTML reports from older Windows PowerShell versions.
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

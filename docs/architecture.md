# BlueDamLab browser architecture

![The browser talks to a loopback Python server. It saves to SQLite, grades local fixtures by default and uses dedicated AWS roles only in live modes.](architecture.svg)

The browser loads the bundled UI and submits a draft or action. Python grades a snapshot and stores the result in SQLite. In local practice the server uses simulated object versions, permissions and audit events. In AWS console practice the learner edits resources through a separate console session. Python checks the resulting state through a named operator profile. [Mode selection and cleanup](aws-practice.md) · [Scoring](grading.md)

[Incident status](../REFERENCE.md#browser-incident-commands) uses the same local attempt readers as the dashboard. It opens existing SQLite files in read-only mode, skips setup and migrations and checks saved grades against the current grader. It never starts a server. A missing database means no recorded attempt. An unreadable one affects only that incident. The summary excludes draft content, evidence, workspace paths and AWS identifiers.

The default web command opens the incident picker at `/`. It reads `GET /api/dashboard` from the loopback server. Each summary includes the mode, environment phase, attempt number, edit and recheck flags, and current grade. In local practice, the dashboard and all four incidents use the same workspace identifier from the response header to look up the last visited step. IAM, TRAIL and KMS also include the shift seed. Changing the workspace while reusing a port keeps the new attempt separate. Old IAM notes without a workspace label remain available for manual review when the attempt and seed match. A demo keeps its own tab and server identity. The client compares the demo ID in the page with the response header before using the first incident or dashboard result. An open dashboard remembers its first workspace across refreshes. A different workspace hides the previous cards until the learner explicitly opens the new lab or reconnects to the original one. Account numbers, resource names, evidence and notes stay out of this response. Opening the picker makes no AWS requests. A saved grade describes the last check and cannot detect later console edits.

In saved practice, `GET /api/progress` returns a printable summary and a separate set of counters and grades for all four incidents. The browser checks both against the current dashboard before saving. If an attempt was restored with a different score or now needs a recheck, the page refreshes the cards first. A previous IAM verification in AWS has a separate label and no local score. This comparison does not establish that two sets of answers with identical scores are the same.

On the offline dashboard, **Compare saved reports** sends the text of one JSON report to `POST /api/review` or two to `POST /api/compare` on the same loopback server. Both ends limit each JSON file to 256 KiB. The server bounds the JSON envelope separately from incident drafts. It uses the CLI decoder to reject duplicate keys and replays the local answers without writing to SQLite or contacting AWS.

A single ZIP from **Download demo reports** uses the same review endpoint with `Content-Type: application/zip` and the current workspace header. The browser and server limit this request to 8 MiB. The reader checks the flat list of uncompressed JSON files against the guide, replays every grade in memory and groups revisions by incident. Within each incident it expects one attempt and one shift. The dashboard shows the latest check's observations and points even for a single submission. It compares the earliest and latest check when both are present. For three or more checks it also compares the last two. Only the first and final two submissions per incident need to stay in memory for those comparisons. A disputed grade anywhere in the ZIP suppresses completion, detailed explanations and all pair comparisons. This check establishes consistency with the supplied evidence. It cannot detect a replacement of both the evidence and grade with another consistent set.

A one-file review shows recalculated points and service observations, even when the recorded grade differs. It names the mismatching fields and omits the original draft. A comparison requires two matching replays before showing any differences between repairs. The separate download check in the debrief still compares bytes in the browser alone.

When one local draft cannot be read, its dashboard entry is `null`. Other entries remain available. The dashboard keeps any selected comparison files during a retry. A server configured for AWS checks instead returns a dashboard error if a status cannot be read, since the missing status could include unfinished cleanup. This recovery path assumes the databases could open at startup.

The four independent workspaces are available at `/iam-001`, `/s3-003`, `/trail-001` and `/kms-001`. See [register recovery](s3-003.md) for S3 storage, grading and cleanup. The classic worksheets use a separate server.

Local debriefs check the workspace, attempt, revision, submitted inputs and full grade when opened, focused or restored from browser history. A restored copy can reuse the same counters and score. The browser compares the draft or version replay record, the shift and batch where present, and the grade including check details. It ignores JSON object key order and transient preview times. Where supported, a browser channel scoped to the workspace sends only the incident route after a successful write. A matching tab reads its own endpoint again. A change hides the outdated result until the learner reloads. The read never submits a grade or replaces a working draft. The server still enforces revision checks on writes when browser messaging is unavailable.

## TRAIL-001

[Audit practice](trail-001.md) uses a separate SQLite database. `GET /api/trail` returns the original receipts, delivered records and latest draft preview. `POST /api/trail` accepts a revision-checked save, grade or restart. The shift seed fixes the original receipts. Each committed grade gets a one-based batch number inside the same transaction. The seed and batch reproduce the verification records in a v2 report. Unnumbered v1 exports retain the original verification records and hint text. Grading compares the simulated JSON Lines delivery against the desk requirement. Editing clears the displayed grade and keeps its history. This route has no AWS transport.

## KMS-001

[Backup key practice](kms-001.md) uses a dedicated SQLite file. `GET /api/kms` returns a frozen set of seven original receipts, the proposed grant plan and a preview against that same set. `POST /api/kms` accepts a save, grade or restart. The client supplies a complete draft, attempt and revision. The server rebuilds the case from the seed, scores the diagnosis against the original grants and checks service outcomes on a separate numbered batch. One failed retry illustrates an incomplete context and earns no points.

KMS and TRAIL share [transactional batch storage](../incident/batches.py) and the [browser workflow](../web/src/BatchLab.tsx). Each incident owns its fixture, validation, scoring and report schema. A save queues behind any earlier write. If it fails, the editor keeps the draft available and hides the stale preview. A grade advances the batch and records the inputs and result together. Replaying a KMS report reconstructs the original evidence and verification batch. Comparisons match receipts by job and show both the result and the grants that matched it. No AWS client is involved.

When both findings are supplied and either loses points, the debrief compares the selected grant with the original receipt. It scores each finding against the first unexpected read. A matching pair from a different request does not earn both checks. After a pass, the server evaluates each undone change on the same batch for comparison, without storing another grade.

The KMS debrief receives a separate explanation for each verified receipt. The server uses the verified grant IDs and simulated outcome to describe the matching paths and the stored context. The client can open these explanations without another request. They disappear on edit and stay out of saved reports, so a wording change here cannot invalidate earlier checks.

## IAM-001

The unit of work is one solo incident attempt. The browser presents evidence, records decisions and requests validation. The Python process owns the original case, scoring and storage. It serves the bundled client on an ephemeral loopback port. The learner can run the checkout without installing a server framework, JavaScript toolchain or AWS CLI.

## Ownership

| Path | Responsibility |
|---|---|
| `scenarios/core.json` | Classic CLI catalog, separate from the dashboard |
| `web/src/Dashboard.tsx` | Display the four incidents and resume saved steps |
| `incident/kms.py` | Generate receipts, match fictional grants and verify both access and backup continuity |
| `web/src/Kms.tsx` | Present the recovery request, original receipts and proposed grant preview |
| `web/src/KmsDebrief.tsx` | Show new batch outcomes, the score, comparison and report controls |
| `incident/trail.py` | Local collector, immutable shift receipts, verification batch and audit scoring |
| `web/src/Trail.tsx` | Investigation, selector editing, before/after comparison and audit exports |
| `incident/recovery.py` | S3-003 version history, local operations, score and durable attempts |
| `incident/recovery_aws.py` | S3 training roles, live inventory, reader check and cleanup |
| `scenarios/easy/iam-001/` | Incident narrative, shift log, starter permissions, original six checks and example cases |
| `iam_duties.py` | Shared duty roster and policy schema |
| `incident/rotation.py` | Generate a repeatable shift and correlated ticket, policy and object records |
| `incident/evidence.py` | Normalize the fictional CloudTrail export, link changes and build the incident report |
| `incident/fast_aws.py` | Optional per-grade SDK clients for scoped reads and fixed exercise invocations |
| `incident/iam.py` | Load evidence and derive the event, sources, six outcomes and five scores |
| `incident/store.py` | SQLite persistence, revision checks and separate attempts |
| `incident/console.py` | Persistent console workspace, lifecycle, recovery and grade snapshots |
| `incident/console_iam.py` | Console stack, constrained policy reader and S3 verification |
| `incident/live.py` | Optional AWS job lifecycle and comparison of actual and predicted duties |
| `verify_iam_live.py` | Shared isolated CloudFormation template and independent S3 readback checks |
| `incident/server.py` | Serve the client and the local JSON API |
| `web/src/` | React and TypeScript workflow, read-only JSON preview and report export |
| `incident/static/` | Checked-in Vite output for offline use |
| `lab.py` | Launch the incident, regrade a report or enter the classic tools |

## Request flow

- `GET /api/incident` returns the case, the latest draft, the current report if still valid and the current attempt's score history.
- `POST /api/save` records an edit. The previous report disappears from the current view and remains in history.
- `POST /api/validate` runs the Python checks and stores the exact draft and report in the same transaction.
- `POST /api/restart` creates a fresh attempt. Prior attempts remain in the workspace database.

- `POST /api/live` accepts only an attempt, revision and explicit confirmation. It requires a server launched with both AWS options. The profile stays on the server. The template uses the stored submission and fixed scenario operations. The browser cannot specify raw policies, AWS resources, functions or identities.
- An `aws_check` row reserves the workspace in a SQLite transaction. The server runs one non-daemon worker for that check. The client polls the normal incident endpoint. Active or uncertain checks prevent additional edits and deployments. A new revision clears the current view of old evidence.

Writes include the attempt ID and revision. The browser queues changes in order. SQLite checks the pair under a write lock. A stale tab receives HTTP 409 and offers a draft download. The service accepts writes only from the printed local origin. This is a single-user desktop tool. Keep it on loopback.

### Reopened demos

`demo --from-report FILE` replays the JSON and compares the grade before seeding an empty temporary folder. Only the selected exercise receives inputs. A new grade there must match again before the server opens. IAM uses the original shift and submitted draft. S3 rebuilds versions from the fixture and the recorded copies and removals. TRAIL and KMS track an offset for the first verification batch, so importing batch 5 creates one history entry and the next check uses batch 6. A fresh attempt drops that offset.

A demo ZIP goes through the same archive reader as `review`. The reader verifies every file in memory before returning one latest record per incident. The inputs stay internal to the CLI and never enter the ZIP review response. All imported cases must also pass the individual reopen checks before the server starts. The normal JSON entry route opens one debrief. A ZIP opens the dashboard with the included incident IDs, even if only one incident has a saved grade.

The server gives the page the reopened scenario IDs for the first visit. The browser opens that debrief, then respects navigation saved in this demo tab. No report path or imported notebook enters the UI. Neither the upload of a report to an existing workspace nor an AWS operation is part of this flow.

### Local IAM history

Each local validation stores its submitted draft and score breakdown. Before using an earlier validation as a comparison, the workspace replays its draft for the original shift. The full result must match, including grant sources, decisions and category points. A damaged entry stays in SQLite and is omitted from the visible history. The next comparison uses the most recent earlier grade that can be reproduced. The current grade is checked independently against the active draft.

The server reuses the IAM grading code and up to 256 replay results for earlier drafts while the workspace is open. Restart the server after changing the rubric. Console observations cannot be reconstructed by this local replay.

### Comparing checks in an active attempt

Local S3, TRAIL and KMS grades insert a replay record into `local_reports` in the same SQLite transaction as the grade. Each record contains the check inputs, the result, the attempt and the revision. It excludes the running history, so later checks do not duplicate the earlier ones. IAM uses the existing validation table. Older S3 and TRAIL totals have no replay record.

If a check summary disappears, the local reader compares the remaining revision links with the archive for that attempt. It can reserve an empty position for a known gap without supplying a score. Edits between checks have their own revisions and never count as grades. The next TRAIL or KMS replay advances from the last numbered batch, including when the first batch came from a downloaded report. When an older format has a usable counter but no reliable way to place the missing check, the reader keeps the original list together and hides its uncertain comparisons. Reading alone leaves both tables unchanged.

The `reports` command opens an existing local database in read-only mode. Each listing or export uses a single read transaction. It checks attempts independently, so a damaged active attempt cannot block a verified older one. If an S3, TRAIL or KMS draft is unreadable, its row ID, attempt, seed and revision must still establish a boundary. Only earlier checks qualify in this case. IAM stores the draft and counters separately. The command uses the same submitted-input, timestamp and grade checks as the web replay copy and publishes a new JSON file only after verification.

The debrief and the history picker share up to 128 prior replay results per S3, TRAIL or KMS store. Each read still loads the saved data. Reuse requires the same attempt, shift, revision and exact record. Older entries outside that window and records over 65,536 characters replay without entering the cache. Each view also checks the current submission separately. Selecting a comparison or downloading a replay copy runs the checks again.

The local dashboard can request a list or a comparison via `POST /api/history`. The server requires the current workspace header, opens the incident database read-only and checks the attempt ID. The normal list contains reproduced scores, revisions and check times. It also returns the current revision from the same read transaction. If the dashboard observes a later revision, the picker lets the learner load a new list while keeping the selected checks visible until then. A pair request selects two revisions in order and replays them in a single database snapshot. The dashboard includes the two rows the learner selected. The server refuses the comparison if the revisions, scores or check times have changed since the list opened. An `explain` request for one revision runs the same checks as a downloaded report. It returns the observations, points, attempt, revision and check time without the submitted draft. The browser checks those identifiers and the score against its selection. A single revision download rechecks the saved grade and returns only the local report inputs, grade, identity and a `replayCopy` marker. A changed attempt, a missing revision, a live verification or an unreproducible score cannot produce a copy. Editing a draft does not change earlier checks. A restart invalidates the open selection. Console and AWS verification servers disable this endpoint.

In saved local practice the default response can also list earlier attempt numbers that have local check records. The server does not load those answers or report scores until an earlier attempt is chosen. An explicit historical request includes both the selected `attempt` and the expected `activeAttempt`. The server checks both in the same read transaction, then replays only checks belonging to the selected attempt. A stale request for the former current attempt still fails. A temporary demo never lists earlier attempts and rejects requests for them. Its records disappear on normal shutdown.

`python lab.py demo --worksheet` creates two checks per incident by submitting ordinary local actions to an empty temporary workspace. [The example builder](../incident/worksheet.py) verifies each pair and derives an evidence table from its replay copies. Only this mode adds a `worksheet` field to the history list, and only while the original checks are available in the first attempt. Each incident page in this mode identifies B by the original revision in `data-worksheet-revision`. A shorter list after a skipped check cannot turn a later repair into B. Optional predictions stay in memory in the browser. Comparing the pair or opening an example does not add a check. The next repair uses the regular grader.

Only worksheet mode serves `/handout` and `/api/handout`. The response comes from the four verified comparisons prepared at startup. It never reads a later attempt. Screen and print use the same evidence tables as the interactive questions and the same comparison component as local reports.

The [worksheet browser test](../web/tests/worksheet.spec.ts) compares each question, choice and table cell with the [offline worksheet](demo-comparisons.html) at two widths and finishes all four repairs. `python lab.py demo --check` requests the handout from an isolated worksheet server, verifies the eight grades and checks the service observations without launching a browser.

## Console mode

The [console lab](iam-console.md) runs in its own SQLite workspace. Only a server launched with `--aws-console`, a profile and a region accepts `POST /api/console`. This endpoint takes an action (create, grade or delete), attempt, revision and confirmation. The server derives all resource identifiers from the stored deployment and CloudFormation. The client can update evidence and prevention answers but cannot submit IAM changes. The normal temporary live endpoint and local grading endpoint are disabled in this mode.

A workspace lock protects the background operation while the main database remains readable. Reopening an interrupted session recovers grading to a retryable state and flags incomplete infrastructure changes for inspection. Session creation uses the current shift’s starter policy. Physical AWS resources retain stable logical IDs. Role labels map to canonical desk IDs and policy aliases map to the three managed policy IDs. Each successful check stores the measured policy and its report together. Both a fresh IAM read and six real S3 decisions must agree before an attempt receives a score. Ending the lab preserves the last report.

## Reproducible shifts

A new web attempt draws a 31-bit positive seed and stores it in SQLite alongside the draft in one transaction. Old rows without a seed use the original case (seed 0). The JSON export carries the seed so `lab.py review` can recreate the shift. Set `CDL_CASE_SEED` to a fixed integer for repeatable browser tests. Leave it unset for normal practice. The seed is a replay aid, not an answer signature.

The generator varies the roster, which desk performed the recorded write, the shift times and IAM overlap. Each variant must have a single post-handover violation, two traceable grants and a passing repair. The UI links policy and object receipts to event references. The permission diagram reflects a snapshot. The ticket establishes the approved interval.

## Evidence and scoring

The grader joins synthetic CloudTrail event IDs to case references and derives each S3 duty from the session issuer, bucket, key and action. It checks the two desks’ events from the end of approved coverage against the original grants. Earlier coverage, unrelated actors and denied operations provide context. Exactly one post-handover request violates the duty roster.

Diagnosis awards 10 points for the request, 5 more for its complete grant set and the final 5 for the exact supporting IAM references. The fixture has one default version change and one role attachment contributing to the request. The correlation logic is specific to this shift. It assumes no intervening rollback. Draft edits leave the evidence unchanged. Only a passing result includes the structured analysis, timeline and changes calculated from the submitted policy. The browser uses these fields to export Markdown. Older submissions without citations are recalculated with an empty selection.

The existing scenario evaluator checks two roles against three duties. The incident awards 20 and 15 points for the two prohibited writes, 5 per required read, 8 for release publication and 7 for register updates. Each policy must separate write duties, even when detached, for 10 hygiene points. A handover check covering all decisions earns 10 more. The report identifies the log entries for each duty and flags unrecorded duties.

The local model combines attached allow grants. It does not evaluate arbitrary IAM documents, resource policies, boundaries, conditions or organization controls. The JSON preview renders the same fictional action and object pairs as the optional simulator fixtures. The offline tests check that mapping. The [web verifier](iam-live.md#verify-a-saved-browser-submission) supplies the original and saved policies to the same live runner used for the seven regression fixtures.

`lab.py review` recalculates a score from the exported draft using the local checkout. It ignores embedded scores. This supports self-review and cannot authenticate a learner or prove a live account's state.

## Rebuild and test

Run from the repository root. The first two commands work offline. For frontend development, use Node.js 22.12+ and npm. Installing dependencies and the Chromium test browser requires network access on first use.

```console
python -m unittest discover -s tests
python lab.py verify
cd web
npm ci
npm run build
npx playwright install chromium
npm test
```

Use `npm run build` to publish the interface locally. A direct Vite build stays in `web/dist/`. The project build prepares the new page in a temporary directory beside `incident/static/` and checks the referenced scripts, styles and fonts. It installs the assets before replacing the HTML entry point. Only then does it retire obsolete generated assets linked from the previous page. Any unexpected files remain in place and appear in the bundle comparison.

Each server keeps a copy of its starting interface in memory. If a new build appears during startup and the first read is incomplete, the server retries once before opening the workspace. Restart the server to see a new build. Run `npm run check:bundle` to test the installation sequence and compare the shipped files with an isolated build without publishing anything.

Commit the source, lockfile and matching generated assets together. Include [dependency notices](../web/THIRD_PARTY_NOTICES.txt) with distributions. Browser tests start independent Python processes in temporary workspaces. To change the primary exercise, update the case, grade tests and browser journey together.

From `web/`, run `npm test -- tests/keyboard.spec.ts` to rehearse the four briefs with a narrow viewport. These tests start at each incident URL and use only keyboard input through report download. Each downloaded file is then regraded by `lab.py review --compare`. The browser suite uses loopback ports 18772 through 18777.

To check focus, dialog scrolling and projector layouts in additional engines, install the matching Playwright browsers once with `npx playwright install firefox webkit` (requires a connection). In `web/`, run the two checks in sequence against the local bundle.

```sh
npm test -- --browser=firefox --workers=2 tests/keyboard.spec.ts tests/menu.spec.ts tests/worksheet.spec.ts
npm test -- --browser=webkit --workers=2 tests/keyboard.spec.ts tests/menu.spec.ts tests/worksheet.spec.ts
```

### Regenerate documentation and handouts

After the frontend setup above, run the following in `web/` with the production build up to date.

```console
npm run guide
```

This checks the bundled files, then runs the browser journeys tagged `@guide`. Each run creates a new `dist/BlueDamLab-guide-…` folder in the repository root. After all journeys pass, `tools.check_materials` checks the page count and title of each handout and compares all eight saved answers and grades with an independent worksheet. Wait for the final folder path before distributing the files.

- Review the six PNG files against the current controls and captions. Only copy the images you intend to update into `docs/screenshots/`. The capture command leaves the tracked copies untouched.
- Open `BlueDamLab-questions.pdf` and `BlueDamLab-answers.pdf`. Each contains four A4 pages. Confirm that the questions have room to write and the explanations identify the observed service outcomes.
- Compare each `KMS-001-<desk>.pdf` with its JSON. Check Dispatch, Claims and Returns for four legible grant rows, seven receipts and writing space. Each desk starts with a different investigation.
- Review `BlueDamLab-demo-reports.zip` on the dashboard. The eight original worksheet examples reproduce their scores and each latest check still needs a repair.
- The sessions use fictional local records. A timestamp or shift can vary between captures. Review the outputs visually instead of expecting byte-identical images.

# BlueDamLab browser architecture

![The browser talks to a loopback Python server. It saves to SQLite, grades local fixtures by default and uses dedicated AWS roles only in live modes.](architecture.svg)

The browser loads the bundled UI and submits a draft or action. Python grades a snapshot and stores the result in SQLite. In local practice the server uses simulated object versions, permissions and audit events. In AWS console practice the learner edits resources through a separate console session. Python checks the resulting state through a named operator profile. [Mode selection and cleanup](aws-practice.md) · [Scoring](grading.md)

The default web command opens the incident picker at `/`. It reads `GET /api/dashboard` from the loopback server. Each summary includes the mode, environment phase, attempt number, edit and recheck flags, and current grade. The IAM and TRAIL shift seeds let the browser find the matching step on this device. Account numbers, resource names, evidence and notes stay out of this response. Opening the picker makes no AWS requests. A saved grade describes the last check and cannot detect later console edits.

The three independent workspaces are available at `/iam-001`, `/s3-003` and `/trail-001`. See [register recovery](s3-003.md) for S3 storage, grading and cleanup. The classic worksheets use a separate server.

Local debriefs check the workspace, attempt, revision and score when opened, focused or restored from browser history. Where supported, a browser channel scoped to the workspace sends only the incident route after a successful write. A matching tab reads its own endpoint again. A change hides the outdated result until the learner reloads. The read never submits a grade or replaces a working draft. The server still enforces revision checks on writes when browser messaging is unavailable.

## TRAIL-001

[Audit practice](trail-001.md) uses a separate SQLite database. `GET /api/trail` returns the original receipts, delivered records and latest draft preview. `POST /api/trail` accepts a revision-checked save, grade or restart. Python derives both batches from the saved seed. Grading compares the simulated JSON Lines delivery against the desk requirement. Editing clears the displayed grade and keeps its history. This route has no AWS transport.

## IAM-001

The unit of work is one solo incident attempt. The browser presents evidence, records decisions and requests validation. The Python process owns the original case, scoring and storage. It serves the bundled client on an ephemeral loopback port. The learner can run the checkout without installing a server framework, JavaScript toolchain or AWS CLI.

## Ownership

| Path | Responsibility |
|---|---|
| `scenarios/core.json` | Classic CLI catalog, separate from the dashboard |
| `web/src/Dashboard.tsx` | Display the three incidents and resume saved steps |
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

The production build replaces `incident/static/`. Commit the source, lockfile and matching generated assets together. Include [dependency notices](../web/THIRD_PARTY_NOTICES.txt) with distributions. Browser tests start an independent Python process and use a temporary workspace. To change the primary exercise, update the case, grade tests and browser journey together.

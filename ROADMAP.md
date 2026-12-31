# BlueDamLab roadmap

## January and February 2027

**Four investigations are playable on [main](README.md#choose-a-case). The goal is eight by the end of February 2027.** Each new case will ship when it passes the [release checks](#when-a-case-is-ready). A case that needs more work will move to a later release.

Every case starts with a question a defender should be able to answer after a repair. What evidence shows that the risk is under control and the people who rely on the service can still do their jobs?

## Play today

Run `python lab.py demo --worksheet` from the [current source tree](README.md#quick-start). Pick two repairs with the same score. Before revealing the checks, predict what each repair left unresolved.

| Investigation | What the learner verifies |
| --- | --- |
| [IAM-001 · The Forgotten Permission](docs/iam-001.md) | Two teams lose unwanted write access and keep four required operations. |
| [S3-003 · The Last Approved Register](docs/s3-003.md) | Dispatch reads the approved file and every original version survives. |
| [TRAIL-001 · The Missing Audit Trail](docs/trail-001.md) | Required activity reaches the audit log while neighboring folders stay out. |
| [KMS-001 · The Backup Key](docs/kms-001.md) | Both restores and the next backup work while the restricted manifest stays closed. |

All four run offline with fictional records. [Optional AWS practice](docs/aws-practice.md) has separate requirements. Check the guide included with your version when using an older release.

## January targets

### VPC-001 · Network access

A service should accept requests from the application tier and still pass its health checks. Which callers actually need a path to it? IAM-001 asks who has permission to act. This exercise asks who can reach the service.

The planned grader will check a table of simulated connections. Closing every path should fail the application and health checks. Leaving unrelated callers connected should fail the exposure check.

### GuardDuty-001 · Triage and containment

Which resource needs containment, and what evidence would justify closing the incident? Learners will compare a fictional finding with an activity timeline before deciding how to respond.

The planned checks will cover the affected resource, containment, preservation of the evidence and continuity of an unrelated job. A recurring finding should remain visible for review.

## February targets

### BACKUP-001 · The Last Clean Backup

The newest recovery point may already contain damaged data. Learners will use an incident timeline and integrity records to select a recovery point and explain how much recent work they expect to lose.

S3-003 checks one approved object. This exercise will check a restored workload in isolation. A successful restore must preserve the recovery points, pass integrity checks and complete a normal application task within the exercise's recovery requirements.

### EVENT-001 · The Silent Alert

An event reached the audit log, but the response team received no notification. Learners will compare simulated EventBridge rules with delivery records to find where the alert stopped.

TRAIL-001 checks what gets recorded. This case will check who gets notified. A fresh event batch should reach the intended recipients without generating duplicate alerts or forwarding unrelated activity.

## When a case is ready

Each candidate will have its own review. The following checks apply to all four.

- **Evidence.** A learner can identify the incident from fictional records, explain the required service behavior and name the evidence that supports a decision.
- **Grading.** Deterministic Python tests cover a complete repair, a partial repair and an overly restrictive change that breaks normal work. Missing evidence earns no unverified credit.
- **Replay.** A saved report reproduces the individual outcomes and score in a fresh workspace. A changed result produces a clear mismatch. Earlier supported reports still open.
- **Usability.** A learner can finish with a keyboard, use a narrow screen, resume interrupted work and download a report. The walkthrough explains at least one plausible wrong answer.
- **Distribution.** An extracted copy runs offline without cloud credentials, an LLM or a frontend build. Any live AWS validation is documented separately with its scope, permissions, costs and cleanup steps.

## First-time learner review

I plan to invite first-time users to try a case without a walkthrough. I will ask them to explain a missed check, compare two equal scores and apply their reasoning to a different set of records. A useful observation is specific, such as a learner finding the correct version but overlooking what dispatch actually read.

I will use these observations to revise hints, add regression tests and repeat the exercise. Please keep personal details, real infrastructure identifiers and private reports out of public feedback.

## Contribute and follow progress

Through February, I plan to document a common structure for incident briefs, fictional evidence, service expectations and grading tests. A good first contribution is a single counterexample that a grader should catch. Start with [a worked example](docs/contributing-a-check.md) or [propose an incident](CONTRIBUTING.md#propose-a-new-incident).

The goal for late February is a tested public release of the cases that pass review. Early March will focus on workshop rehearsals, documentation and fixes from learner feedback. See the [development plan](docs/development.md) for local checks and the [changelog](CHANGELOG.md) for delivered changes.

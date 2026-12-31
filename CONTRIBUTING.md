# Contributing to BlueDamLab

Start with the [quick start](README.md#quick-start). Pick [IAM-001](docs/iam-001.md), [S3-003](docs/s3-003.md), [TRAIL-001](docs/trail-001.md) or [KMS-001](docs/kms-001.md) and try a partial repair. The most useful changes make a failed check easier to understand or show a legitimate repair the grader missed.

## Report an issue

Include the output of `python lab.py --version`, your OS and browser, incident, mode, steps, expected outcome and observed result. For development builds, include the commit ID or [local snapshot filename](docs/releasing.md#rehearse-locally). If the problem depends on a particular shift, describe it with fictional labels. Use a clean local reproduction for screenshots. Keep real account IDs, resource names, profile details, notes, exports and credentials out of issues and pull requests.

## Make a change

1. Work on a branch in your fork. Keep one behavior change per pull request. Use English for the interface, tests and documentation.
2. Read [the architecture](docs/architecture.md) and [the grading rules](docs/grading.md). Keep the base installation offline. Use fictional records and deterministic checks. Keep local grading independent of AWS credentials and LLMs.
3. Write original code and training material. Cite public research in the [research notes](docs/research/README.md). Distinguish published observations from the roles and records you invented. Include licensing information for any new dependencies.
4. For grader changes, test a successful repair, a partial repair and a fix that breaks normal work. Cover missing evidence without awarding unverified credit. For UI changes, check keyboard navigation, a narrow screen, reload and separate attempts.
5. Update the relevant guide and [changelog](CHANGELOG.md). Describe what changed, which checks you ran and any limitations. State whether the results came from local fixtures, a mock or a real account.

## Run the checks

From the repository root, Python 3.9+ with SQLite runs the core tests and catalog verification.

```console
python -m unittest discover -s tests
python lab.py verify
```

The optional SDK transport test uses Moto. See [S3 test dependencies](docs/s3-003.md#tests). There is no need to deploy AWS resources for a pull request.

For frontend changes, use Node.js 22.12+ and npm. Run from the root, then stay in `web/` for the npm commands.

```console
cd web
npm ci
npm run check:bundle
npx playwright install chromium
npm test
```

Run `npm run check:bundle` to type-check the client and compare a temporary build against every file in `incident/static/`. This leaves the served files untouched. If you changed the client, run `npm run build` to replace the bundle, then repeat the checks. Include the matching assets with the source and lockfile. Each server keeps its own copy of the UI in memory so rebuilding does not interrupt another attempt. Restart the local server to test a new bundle. Keep [dependency notices](web/THIRD_PARTY_NOTICES.txt) in sync.

The browser suite uses loopback ports 18772–18777. Run one suite at a time. Each run creates its own temporary folder for practice and demo databases and removes it when the test runner exits normally. Traces for failed tests stay under `dist/browser-tests/`. GitHub Actions checks the shipped bundle and runs the browser investigations in Chromium on Ubuntu. Set `CDL_SCREENSHOTS=1` for the test process to generate examples in `dist/`. Review the captures for private details before copying them to [the documentation](docs/screenshots/).

## Add a regression test

Use the [change review table](docs/development.md#how-to-review-a-change) to find a focused rehearsal. Try [Contribute a check in three minutes](docs/contributing-a-check.md). Extend a fictional TRAIL-001 audit request, compare IAM policies that produce the same permissions or separate an S3 reader failure from a lost original. [Compare two equal totals](docs/contributing-a-check.md#compare-two-equal-totals) to see how the same grade can hide a different service failure. All twelve examples run without a browser or AWS account.

## Propose a new incident

Read the [candidate incidents](docs/development.md#candidate-incidents) and explain which decision the four current cases miss. Describe the evidence, the action that should stop, the operation that must continue, a plausible incomplete fix and how to verify cleanup. A new classic worksheet does not automatically appear on the incident dashboard. See [classic exercise authoring](docs/classic-authoring.md) for the worksheet format and Terraform tests.

[Release checklist](docs/releasing.md) · [Apache-2.0](LICENSE)

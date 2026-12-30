# Classic exercise authoring

Choose one defensive decision to practice. Describe an operation the learner should block and a legitimate task that should still succeed. Use those requirements to define the checks. Write learner-facing text in English, the default language of the project.

## Scenario files

New scenarios appear under `python lab.py list --all`. The ordered IDs in [core.json](../scenarios/core.json) define the default course. Keep the course small. Propose a change only when it teaches a decision the current cases miss. Include an incident record, a legitimate operation that must keep working and a plausible partial repair that the grader catches. Show how evidence explains that failure.

Run `python lab.py new billing-001` using an unused ID. The command creates `scenarios/easy/billing-001/` with a runnable billing-export example. Start it, grade its initial settings, then replace the example with your own task, rules and walkthrough. The [image ownership exercise](../scenarios/easy/ami-001/README.md) shows how a completed scenario uses the same format.

| File | What to include |
|---|---|
| `README.md` | Put the title on the first line. Explain the situation, success criteria, editable fields and sources. |
| `starter.json` | Supply valid initial settings with at least one unmet requirement. |
| `grade.py` | Implement `grade(settings)` and return a nonempty list of `grading.Check` results. |
| `explanation.md` | Explain the defense, how excessive restrictions can break the workflow and what the exercise verifies. |
| `cases.json` | Give examples of settings and the expected result for each check. The test suite discovers this optional file inside the scenario folder. |
| `practice-inputs.json` | Optionally map a JSON filename in the exercise folder to a short label, such as `{"security-groups.json": "Two attached security groups"}`. The browser opens it as a separate draft and compares edits with that file. The verify command grades every declared sample. |

Use public research for facts and defensive principles. Link the original source and distinguish the real finding from the roles and records invented for the exercise. Write your own fixtures, scenario text and code.

## Grading behavior

For progressive hints, include a `hints.json` file. Map a check name to its failed observations, then map each observation to two English prompts. Use the first to direct attention to the evidence and the second to help interpret it. Missing or damaged evidence receives the grader's diagnostic. The prompts are separate from saved grade records. [Batch readback hints](../scenarios/easy/s3-002/hints.json)

For an optional prediction worksheet, map each participating check name to an English question and a list of distinct outcome choices in `prediction-prompts.json`. Include the expected outcome and every measured alternative. Verification exercises the starter, practice samples and published examples. Unavailable observations are excluded from prediction accuracy. [Nightly output worksheet](../scenarios/easy/s3-002/prediction-prompts.json)

An exercise with a fixed set of choices can include `settings-form.json` to offer radio buttons or checkboxes. Supply a title, introduction and one field for each settings key. Each field has a label, a type (`single` for one string or `multiple` for a list) and a mapping from JSON values to English choice labels. Multiple-choice fields represent membership. The editor keeps the order and repeated entries of retained values. Run `verify` to check the form against the published settings. [Sign-in form example](../scenarios/easy/mfa-001/settings-form.json)

If the grader accepts a missing single-choice field, declare its existing default with `"default"` on that field. The editor preselects that value and preserves the original omission when the learner keeps it. Verification compares the observed decisions with and without an explicit default on applicable samples. [Recovery settings form](../scenarios/easy/recovery-001/settings-form.json)

An optional `event_log(settings)` function can return the exercise's local evidence as JSON Lines. Write one JSON object per line, or return an empty string for an empty log. The browser lets the learner inspect or download the same events as the command line. The verifier checks the export for the starter, declared practice inputs and examples with measurable results.

For a before-and-after event comparison, set `EVENT_ID_FIELD` in the grader to a field name such as `"eventID"`. Each exported row must have a unique, nonempty string in that field. Use an identifier that stays the same when settings alter the outcome or reorder the rows.

The runner parses the learner's JSON and passes the value to `grade(settings)`. Raise `ValueError` with a field-specific message for malformed settings. A valid setting that breaks a business requirement should produce a failed check.

An unexpected exception in a scenario's Python code makes its grade unavailable. The runner identifies the exercise and exception, and other attempts still receive their own grades. Use `python lab.py verify <id>` to reproduce the issue. An expected input error in `cases.json` must come from input validation.

Use `lab_json.read_json(path)` to load a scenario's JSON evidence. It rejects duplicate field names and nonstandard numbers, and includes the filename in a parse error. If separate snapshots support independent operations, handle a damaged snapshot at the affected check.

A check contains a name, expected result, observed result, failure hint and optional evidence. Use nonempty strings for the name and the expected and observed outcomes. Evaluate the policy or exercise the operation to obtain the observed value. Matching expected and observed values pass. Keep learner settings intact and use fixed times for time-dependent tests.

For a check that represents access to a resource, you can pass `operation=Operation(actor, action, resource)` from `grading`. Keep those three labels stable across attempts. The JSON report includes them, and `grade --diagram` can draw the scenario when at least one check describes an operation. Other requirements appear in a separate group with their grading status. The diagram uses the same observations and exit code as the text grade.

Give each requirement a unique, stable check name and expected outcome. The `grade --compare` option matches those requirements across the starter and the learner's settings.

If one operation cannot be measured, use `None` for its observed value and explain the cause in `evidence`. The runner reports that check as unavailable, preserves the other results and exits with code 2.

## Read a grade from another tool

`python lab.py list --all --json` returns a `scenarios` array with each exercise's ID (`scenario`), difficulty, English title, and repository-relative paths for its brief and walkthrough. The walkthrough path is null when the file is absent. Listing reads the catalog without running grading code.

`python lab.py status --all --json` returns a `scenarios` array for the selected workspace. Join the two arrays by `scenario`. Status is `not_started`, `in_progress`, `passed` or `unavailable`. A graded row includes check counts in `summary`. An unreadable attempt includes a `message`. The command returns exit code 2 if any row is unavailable and still returns the other rows. Reading the overview leaves the workspace files intact.

`python lab.py grade <id> --json` returns a JSON object on standard output. When grading reaches the checks, `summary` contains `total`, `passed`, `failed` and `unavailable`. Each row in `checks` gives the observed value, expected value and evidence. A failed check has a measured result that misses the requirement. An unavailable check has a null observation and sets the overall status to `error`. If grading stops before the checks, such as on malformed JSON, the report contains an error `message` instead of rows or counts.

Python interfaces can call `lab.evaluate(folder, settings_path)` and pass the resulting checks to `grading.build_report(scenario_id, checks)` to obtain the same dictionary in memory. Pass the starter's checks as the third argument to include the before-and-after comparison used by `--compare`.

`grade --compare-to FILE` grades both inputs with the current scenario and names the comparison file in `baseline_file`. With `--iam-policies`, both files must be IAM policy documents for the same expected bucket. Each check stores the earlier status, observation and evidence under the key named by the report's `baseline` field (`starter` or `saved`).

## Verify a contribution

1. Run `python lab.py list` to confirm the new ID and title.
2. Start the exercise with `python lab.py start <id>` and inspect the initial results with `python lab.py grade <id>`.
3. Adapt the generated `cases.json` for a valid fix, an overly restrictive fix and malformed input. Each named example contains `settings` and either a `checks` map of every check name to its status or an `error_contains` string from the expected validation message. Use Python tests in `tests/` for cases that need special setup, such as a missing fixture. [S3 examples](../scenarios/easy/s3-001/cases.json)
4. Run `python lab.py verify <id>` to check the brief and walkthrough titles, grade the starter, and replay all declared examples. When you supply `cases.json`, at least one example must demonstrate a solution that meets every requirement. A mismatch names the example and the requirement. Omit the ID to check the catalog, including folders that still contain scenario materials after a required file was removed. Verification uses temporary settings and leaves learner attempts intact.
5. Run `python -m unittest discover -s tests -v` from the repository root for the full suite.

If your change affects the S3 policy preview, install Terraform 1.x (1.6 or later) and run `terraform -chdir=scenarios/easy/s3-001/terraform test`. The Python suite also compares the rendered permissions to the local grader when Terraform is installed.

An exercise that accepts the same settings schema can name a sibling scenario in `TERRAFORM_PREVIEW_SCENARIO` to reuse its `terraform/main.tf`. The selected exercise still validates the input and grades the rendered output with its own checks.

For the storefront ingress preview, run `terraform -chdir=scenarios/easy/network-001/terraform test`. The Python suite grades the rendered security groups and checks that all four access decisions agree with the compact input.

Changes to the starting bucket, its seed objects or its role policies have a separate set of mock tests. The first initialization installs the provider package. [Run the storage fixture tests](../scenarios/easy/s3-001/environment/README.md)

On Linux systems that allow unprivileged network namespaces, you can repeat both suites with external networking disabled. Run from the repository root after Python and Terraform are installed.

```sh
unshare --user --map-root-user --net -- python3 -m unittest discover -s tests -v
unshare --user --map-root-user --net -- terraform -chdir=scenarios/easy/s3-001/terraform test
```

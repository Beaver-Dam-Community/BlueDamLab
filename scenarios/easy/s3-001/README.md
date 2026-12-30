# Restrict access to internal reports

An internal store holds staff notices, restricted reports and nightly batch results. Staff need to read the notices while the batch job publishes its results. Review which files each role can reach and adjust the policy to protect the restricted report.

The bucket is private. Staff reach the report through an internal role with a broad read rule. Narrowing that role's permissions changes what signed-in staff can read. [AWS S3 Block Public Access](https://docs.aws.amazon.com/AmazonS3/latest/userguide/access-control-block-public-access.html) · [AWS S3 policy examples](https://docs.aws.amazon.com/AmazonS3/latest/userguide/example-policies-s3.html)

## Requirements

- Deny the `staff` role read access to `restricted`.
- Allow the same role to read `notices`.
- Allow the `batch` role to write to `output`.

## Predict the first shift

Open `python lab.py web s3-001 --predict-first` and choose an outcome for each request. After checking the three answers, **Continue predictions in the nightly exercise** opens a second worksheet on the same policy. Your guesses carry over. The next shift adds two operations for the batch.

## Edit the rules

Edit the `settings.json` file shown by the start command. Each role has an array of rules.

In the browser, select **Edit as access rules** to change a rule using menus. Each role has an optional new row. Choose **Allow** or **Deny** in that row to add it, or choose **Remove rule** on an existing row. Select **Apply and grade** to see which operations changed. **Return without changes** restores the draft you opened.

| Field | Accepted values |
|---|---|
| `effect` | `allow`, `deny` |
| `action` | `read`, `write` |
| `folder` | `restricted`, `notices`, `output`, or `*` for all folders |

A rule matches the role, action and target folder. A matching deny overrides an allow. The default decision is deny.

The grade shows the matching rule numbers in each role's list. If no rule matches, the evidence says `Default deny`. Use `python lab.py grade s3-001 --compare` to see what changed from the starter.

Each run creates fresh synthetic files in a temporary directory. The grader checks that the report exists, verifies what staff can read, and writes and reads back the batch output. These results describe the local model. Live S3 integration is a later project milestone.

An unavailable check means the grader lacks evidence for that operation. For example, if the restricted report cannot be prepared, the grader still checks staff access to the notice and attempts the nightly write. Restore the exercise data and run the grade again to resolve the missing observation.

## Preview the IAM policies

To review the local Terraform plan, run `python lab.py preview s3-001 --plan-json > reports-plan.json`. Then run `python lab.py grade s3-001 --plan reports-plan.json --compare` to grade its `role_policies` output. You can record the selected policies and the resulting evidence with `python lab.py record s3-001 --plan reports-plan.json`.

Run `python lab.py preview s3-001 --access` for the current access table. Its twelve cells show the two roles, two actions and three folders. The three graded cells carry an asterisk. The table uses the same Python policy evaluator as the grader.

Add `--compare` to see which of the twelve permissions changed from the starter. To compare two passing solutions, save the first with `python lab.py save s3-001`, edit the rules, then run `python lab.py preview s3-001 --access --compare-to "path to saved settings.json"`. For example, two policies can meet all three requirements and still differ on whether staff can read batch output.

With Terraform 1.x (1.6 or later) installed, run `python lab.py preview s3-001`. Compare the `Resource` values before and after narrowing a folder rule. A role with an empty rule list has no attachment and is omitted. The preview uses an example bucket ARN, a temporary directory and local Terraform outputs.

Each rule must use the three supported fields. For example, adding `only_on` to describe a time restriction produces a validation error in both the Python runner and the standalone Terraform renderer.

To edit the IAM documents directly, export them to a file, change an `Action` or `Resource`, then grade the file with Python.

```console
python lab.py preview s3-001 > .lab/s3-001/policies.json
python lab.py grade s3-001 --iam-policies .lab/s3-001/policies.json --compare
```

This command grades the exported file. Your active `settings.json` still supplies the progress shown by `python lab.py status`.

The input maps `staff` and `batch` to identity policies with version `2012-10-17`. Each statement accepts `Allow` or `Deny`, the object actions `s3:GetObject` and `s3:PutObject`, and object resources under `arn:aws:s3:::cloud-defense-lab-example`. Use `/*` for all objects or `/notices/*`, `/restricted/*` and `/output/*` for individual prefixes. Actions and resources can be strings or arrays. A statement may have a unique alphanumeric `Sid`. The grader reports unsupported syntax, including conditions, as an input error. The evidence traces matching statements by their original numbers. [AWS IAM action semantics](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_elements_action.html)

When reviewing policies rendered for a particular fixture, pass `--bucket-arn` with the expected bucket ARN. For example, `python lab.py grade s3-001 --iam-policies policies.json --bucket-arn arn:aws:s3:::cdl-mock-reports` checks both documents against the mock fixture bucket. Obtain the bucket ARN independently of the policy being reviewed. A resource in another bucket produces an input error.

Contributors can also run the local Terraform tests for the private storage fixture. They check the bucket controls, starting objects, and the trust and object permissions of the two optional exercise roles. [Storage fixture and mock tests](environment/README.md)

The folder access pattern comes from the S3 documentation. The business roles, file contents and checks were designed for this exercise. [AWS S3 policy examples](https://docs.aws.amazon.com/AmazonS3/latest/userguide/example-policies-s3.html)

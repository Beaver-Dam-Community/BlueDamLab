# Verify IAM duties with live S3 requests

This optional integration check deploys real identity policies for the two desks in [iam-001](../scenarios/easy/iam-001/README.md). Run it in a dedicated training account. It uses billable AWS services. Offline practice and the [policy simulator](iam-simulation.md) remain separate commands.

Use the [dedicated IAM-001 role](iam-operator.md) for deployment and verification. Root sessions are rejected.

## Verify a saved browser submission

Use the training profile and permissions described below. Check the account in your own terminal. Start the local server with the profile and region. Opening the page, editing and local grading are free of AWS calls.

```console
aws sts get-caller-identity --profile YOUR_TRAINING_PROFILE --region ap-northeast-2
python lab.py web --aws-profile YOUR_TRAINING_PROFILE --region ap-northeast-2
```

1. In Remediation, select **Validate changes**. In Debrief, select **Verify on AWS**. Review the region and charges before choosing **Deploy and verify**.
2. The server reserves the exact saved revision. It generates one stack with a private bucket, three functions and three roles. The two desk roles receive separate, object-specific statements for the original policy under `case-0/` and the submission under `case-1/`. Neither assignment changes any existing user or role.
3. The auditor seeds and checks six synthetic objects. The two desks perform 12 operations in total. Independent readback follows each desk. The page compares original behavior, actual draft behavior, expected duties and local predictions.
4. Keep the terminal running through cleanup. The browser can reload during a check. **Resolved on AWS** requires a 100-point local submission, agreement on all 12 predictions, all six required decisions on the draft, successful readbacks and confirmed stack deletion. A partial repair can agree with every prediction and still fail.
5. Download **Report** to retain the measured decisions and cleanup record. `lab.py review` recalculates only the local score. It makes no AWS calls and cannot authenticate a downloaded result.

**Interrupted runs.** If the page reports missing cleanup, inspect the exact printed stack in the correct account and region. Follow [Cleanup](#cleanup) below. If the process was forcibly closed, a saved progress message may be stale. After stopping the old server and independently confirming that the stack and its resources are gone, release the local reservation with `python lab.py acknowledge-cleanup EXACT_STACK_NAME`. Use the same `--workspace` option before the subcommand if you set one. This recovery command only unlocks the local database. It does not remove resources or certify a pass.

## Inspect and run

For the separate seven-fixture regression check, use Python 3.9 or newer from the repository root to print the CloudFormation template offline.

```console
python verify_iam_live.py
```

Review the [policies and checks](../verify_iam_live.py) and [Lambda handlers](../aws_s3_lab/iam_worker.py) before deploying. Use AWS CLI v2 with a temporary deployment role authorized to manage this stack, its S3 bucket, Lambda functions and IAM roles, pass the execution roles to Lambda and invoke the functions. Confirm the identity and region before proceeding. Follow [AWS guidance for root credentials](https://docs.aws.amazon.com/IAM/latest/UserGuide/root-user-best-practices.html).

```console
aws sts get-caller-identity --profile YOUR_TRAINING_PROFILE
python verify_iam_live.py --execute --profile YOUR_TRAINING_PROFILE --region ap-northeast-2
```

The runner prints the stack name and progress to standard error. Redirect standard output to a local file to keep the JSON report. Exit code 0 means all measured decisions matched the grader, 1 means at least one differed and 2 means verification was incomplete.

## What the two desks do

The runner creates a private, encrypted bucket and three [Lambda execution roles](https://docs.aws.amazon.com/lambda/latest/dg/lambda-intro-execution-role.html). Each desk has its own function. The auditor has a separate function for preparation, readback and cleanup. The exercise functions receive no bucket listing or deletion permissions.

Each of the seven policy configurations gets its own prefix in the bucket. A separate inline policy represents each assigned policy in each prefix. All seven configurations coexist, so the test does not need to change a role between requests. Each desk attempts three operations in every prefix.

| Business operation | Request | Success evidence |
|---|---|---|
| View current release status | GetObject on `status.json` | The caller reads the expected fixture bytes. |
| Publish an approved release | PutObject on `release.json` | The auditor reads the publishing desk's record after a successful write. |
| Update the access register | PutObject on `register.json` | The auditor reads the attempted writer's record when the request succeeds. |

The register is synthetic data. No desk can modify real IAM users or policies through this exercise. This test covers the three defined duties and the attached policies in the test account. It does not evaluate unrelated account permissions or IAM policy propagation after a live policy edit.

## Why read back the objects?

The auditor checks all 21 seeded objects before the first desk runs. An absent object can also cause [a 403 response to GetObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html). Each desk must receive both HTTP 403 and `AccessDenied` for a denial to count. Missing responses, incorrect content and other errors stop verification.

After each desk finishes, the auditor reads all 21 objects again using [S3 read-after-write consistency](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Welcome.html#ConsistencyModel). Each successful write must replace the prior bytes with that desk's record. A denied write must leave the earlier record intact. The business grade is separate from agreement with AWS. An overprivileged policy can match the grader perfectly and still fail the assignment.

## Cleanup

Keep the terminal and credential session available until cleanup finishes. The auditor removes only recognized test objects from its own stack. The runner checks the bucket is empty before requesting deletion of the stack and checking all seven resource records. A stopped process, session expiry or unexpected data can interrupt cleanup. In that case inspect only the printed stack in the selected region. Its Auditor function accepts `{"operation":"cleanup"}` to clean its fixtures. Verify the bucket is empty before deleting that stack.

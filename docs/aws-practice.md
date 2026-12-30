# AWS practice guide

Start with [local practice](../README.md#quick-start) if you want to explore the cases without an AWS account. Live practice creates billable resources in a dedicated training account. Keep that account separate from production. Do not put real records into the lab.

## Choose the environment

| Goal | Server profile in these examples | Browser identity | Cleanup |
| --- | --- | --- | --- |
| [Edit IAM policies in the console](iam-console.md) | `cdl-iam001` | `CDL-IAM001-Operator` | End the temporary stack in the app. |
| [Recover a version in S3](s3-003.md) | `cdl-s3003` | `CDL-S3003-Restorer` | End the bucket in the app. Allow 15 minutes for versioning setup before seeding. |
| [Verify a saved IAM draft](iam-live.md#verify-a-saved-browser-submission) | `cdl-iam001` | Local browser only after CLI sign-in | The verifier attempts deletion. Check its result. |

Only the selected incident uses AWS on a given server. The other case opens locally. The incident evidence is fictional in every mode. The lab does not import your account's CloudTrail history.

## Before the first session

1. Have a training administrator review the templates and install only the roles for the selected incident. Follow [IAM operator installation](iam-operator.md#install-once-in-a-training-account) or [S3 role installation](s3-003.md#optional-live-setup). These instructions assume a dedicated non-root IAM login with MFA and temporary sessions. The S3 roles can be installed independently.
2. Install [AWS CLI v2 with console sign-in](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html) (2.32.0 or later for `aws login`). For S3 install the AWS SDK dependencies in the environment running the server. IAM can also use the SDK to speed up checks.
3. Configure the named profiles as described in the installation guides. The examples use `ap-northeast-2`. Use your installation region consistently. Keep generated templates, profile files, reports and terminal output private.

```console
python -m pip install -r requirements-aws.txt
aws login --profile cdl-login
```

If the browser offers an active root session, choose a new session and sign in as the dedicated training user. The CLI profile and the [console role](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_switch-role-console.html) are separate. Never paste credentials into the lab.

## Run one case

### IAM-001

```console
aws sts get-caller-identity --profile cdl-iam001
python lab.py web iam-001 --aws-console --aws-profile cdl-iam001 --region ap-northeast-2
```

Verify the expected training account and `CDL-IAM001-Operator`. In **Remediation**, choose **Check CLI login**. Review costs and start the console lab. Wait for the stack to become active. Load the IAM links and confirm the operator role in the browser before editing. Run **Check AWS environment** to evaluate the saved changes. [Detailed console steps](iam-console.md)

### S3-003

```console
aws sts get-caller-identity --profile cdl-s3003
python lab.py web s3-003 --aws-console --aws-profile cdl-s3003 --region ap-northeast-2
```

Verify the `CDL-S3003-Operator` profile. Choose **Check AWS access**, confirm the account and region, then start the lab. Use the [versioning wait](https://docs.aws.amazon.com/AmazonS3/latest/userguide/manage-versioning-examples.html) to investigate the receipt and switch the console to `CDL-S3003-Restorer`. Choose **Prepare training records** when the timer finishes. Follow the [recovery instructions](s3-003.md) to match the full version ID, download the approved file and upload it as a new current version. Choose **Check recovery** for a separate dispatch read.

## Finish and verify

| Case | Action | Evidence to look for |
| --- | --- | --- |
| IAM-001 | **Manage cleanup → End lab → Delete lab resources** | **Stack deleted** for your temporary stack. |
| S3-003 | **End lab and save report → Delete bucket and download** after a pass, or **End S3 lab** to stop early | Confirmed bucket removal. Verify the combined report if requested. |

If the browser closes or login expires, keep the workspace and reopen the same command with the original account, profile and region. Check the exact stack or bucket before retrying. [S3 recovery after interruption](s3-003.md#resume-an-existing-aws-attempt) · [IAM cleanup guidance](iam-console.md)

A grade, browser close or stopped terminal does not confirm removal. Do not delete a workspace during cleanup. The reusable access stacks, IAM login and CLI profiles have a separate lifetime. Ask the training administrator to retire those when the installation is no longer needed.

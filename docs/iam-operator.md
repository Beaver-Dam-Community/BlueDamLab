# Dedicated IAM-001 operator

Use a non-root training identity to run both AWS modes. Local grading remains offline. The operator has no user access keys. AWS CLI assumes it for temporary sessions using a separate sign-in profile.

## Start with an installed role

1. Sign in to the training console as the dedicated IAM user. If your default browser is signed in as root, choose the training user instead. Complete the AWS CLI authorization.
2. Check that STS reports the expected account and an ARN ending in `assumed-role/CDL-IAM001-Operator/cdl-lab`.
3. Start the server in the same region as the installation.

```console
aws login --profile cdl-login
aws sts get-caller-identity --profile cdl-iam001
python lab.py web --aws-console --aws-profile cdl-iam001 --region ap-northeast-2
```

For [console practice](iam-console.md), use **Switch role** in the training console with the same account ID and role name `CDL-IAM001-Operator` before opening policies from **Load IAM links**. The learner edits grants in the policy editor and removes assignments on **Entities attached**. The lab reads scoped attachments through `iam:ListAttachedRolePolicies`. This flow requires no account-wide `iam:ListPolicies` grant. The CLI session and browser console identity are separate. The operator can edit the lab policies and their attachments. Other IAM console features may show access errors because this role only has scoped permissions. Choose **End lab** before signing out. For [temporary verification](iam-live.md), leave off `--aws-console`.

If the CLI says the source profile must have credentials, finish `aws login --profile cdl-login` with the training IAM user. If a session expires, sign in again with that same user. The dedicated profile rejects unexpected identities. The IAM runners reject root sessions.

## Install once in a training account

An administrator performs these steps. Keep account-specific configuration out of the repository.

- Use an IAM user with a default path and console access. The default name is `CDL-IAM001-Login`. Configure MFA and use temporary [AWS CLI console credentials](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html). The source identity needs [SignInLocalDevelopmentAccess](https://docs.aws.amazon.com/aws-managed-policy/latest/reference/SignInLocalDevelopmentAccess.html). No access key is needed. The [AWS CLI role documentation](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_switch-role-cli.html) describes profile switching and the root restriction.
- Render and review the template below. Substitute the training account ID, region and username. Use a UTF-8 terminal. The generator only prints JSON.

```console
python iam_operator.py --account ACCOUNT_ID --region ap-northeast-2 --user CDL-IAM001-Login > iam001-access.json
aws cloudformation create-stack --stack-name cdl-iam001-access --template-body file://iam001-access.json --capabilities CAPABILITY_NAMED_IAM --profile TRAINING_ADMIN --region ap-northeast-2
```

Wait for CREATE_COMPLETE. Configure the profiles without modifying the default profile.

```console
aws configure set region ap-northeast-2 --profile cdl-login
aws configure set region ap-northeast-2 --profile cdl-iam001
aws configure set role_arn arn:aws:iam::ACCOUNT_ID:role/CDL-IAM001-Operator --profile cdl-iam001
aws configure set source_profile cdl-login --profile cdl-iam001
aws configure set role_session_name cdl-lab --profile cdl-iam001
```

## Permission model

| Identity | Scope |
|---|---|
| Login user | AWS CLI sign-in and access to the one role that trusts this user |
| Operator | Tagged IAM-001 stack creation, inspection and deletion in the chosen region, lab function invocation, inspection and editing of lab managed policies and role assignments |
| Desk execution roles | Status reads and the two defined writes within the exercise buckets, further narrowed by their assigned policies |
| Auditor execution role | Listing, seeding, independent readback and cleanup of synthetic records |

The operator is an infrastructure role for a trusted solo learner in an isolated account. It can manage multiple IAM-001 stacks in its namespace. It grants no direct S3 object access. IAM role creation requires CloudFormation and one of the dedicated [permissions boundaries](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_boundaries.html). Passing a role is limited to the lab roles and Lambda. The operator cannot edit its own policy or those boundaries.

The access stack contains the operator and two reusable managed boundaries. The temporary console stack uses these existing boundaries and has ten resources. Ending the exercise removes that stack only. To retire the installation, end all exercise stacks first, then use the administrator to remove the access stack, revoke console access and remove the dedicated login identity if no longer needed. The user and local CLI profiles are managed separately.

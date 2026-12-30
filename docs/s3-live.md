# Test recovery and retention on AWS

The local course requires Python only. This optional integration test provisions infrastructure in a dedicated AWS training account. It makes billable requests and needs time to clean up. Use an isolated account and a temporary deployment role. Avoid root credentials. See [AWS root user best practices](https://docs.aws.amazon.com/IAM/latest/UserGuide/root-user-best-practices.html).

## Inspect the deployment

Run the following command from the repository root with Python 3.9 or newer. With no arguments it prints the CloudFormation template offline.

```console
python -m aws_s3_lab
```

Review the three [Lambda handlers](../aws_s3_lab/worker.py) and [role permissions](../aws_s3_lab/template.py) before deploying. Only deploy reviewed project code. CloudFormation assigns new physical names to all eight resources. The deployment includes two S3 buckets with all four public access blocks, bucket owner enforced ownership and default SSE-S3 encryption.

| Lambda execution role | Allowed work in the new buckets |
|---|---|
| Publisher | Write the single catalog key. |
| Restorer | Inspect the recovery bucket, list its versions, and read, copy and remove catalog revisions and markers at that key. |
| Inspector | Inspect the retention bucket and its lifecycle rules, then write, read and remove the 18 synthetic dispatch records. |

The roles trust the [Lambda service](https://docs.aws.amazon.com/lambda/latest/dg/lambda-intro-execution-role.html). The runner invokes the functions synchronously. It creates no IAM users or access keys and configures no public function URLs. No learner workspace, AWS configuration or credentials are included in the template.

## Run the checks

Use AWS CLI v2 with a named training profile in the intended account. Confirm the identity and region first. The deployment identity needs CloudFormation stack management, permission to manage the listed resources, permission to pass the execution roles to Lambda and permission to invoke the functions. A role limited to IAM simulations cannot deploy the stack.

```console
aws sts get-caller-identity --profile YOUR_TRAINING_PROFILE
python -m aws_s3_lab --execute --profile YOUR_TRAINING_PROFILE --region ap-northeast-2
```

Keep the terminal open and the deployment session valid through cleanup. The command prints the stack name and progress to standard error. On success it writes the observations and deletion summary as JSON to standard output. Allow at least 15 minutes for [first-time versioning propagation](https://docs.aws.amazon.com/AmazonS3/latest/userguide/manage-versioning-examples.html), plus provisioning and removal time.

## Interpret the evidence

### Recovery

The publisher writes three revisions of the fictional catalog. It must receive an HTTP 403 with `AccessDenied` for both deletion requests. The restorer reads the latest bytes and the original versions independently. It first copies an older catalog with a stale folder price and then copies the revision that matches both lines of the closing receipt. Each copy must become a new current version.

The restorer then adds a delete marker. A current read must return `NoSuchKey`, and a version-specific read must still return the approved bytes. Removing that marker by version ID must restore visibility. The check verifies all three originals and both copies before cleanup. [Copying a previous version](https://docs.aws.amazon.com/AmazonS3/latest/userguide/RestoringPreviousVersions.html) · [Managing delete markers](https://docs.aws.amazon.com/AmazonS3/latest/userguide/ManagingDelMarkers.html)

### Retention

Three sets of six objects model the starter, the partial repair and the corrected schedule in one unversioned bucket. The starter and partial cases use isolated prefixes. The corrected case uses the same keys as the local dispatch journal.

| Object family | Starter | Partial repair | Corrected |
|---|---|---|---|
| Investigation files and signed exports | 14 days | No deadline | No deadline |
| Temporary exports | 7 days | 7 days | 7 days |
| Settled receipts | 14 days | 30 days | 30 days |
| Pending receipts | 14 days | No deadline | 30 days |

The test compares the deployed rules and each object's [HeadObject expiration header](https://docs.aws.amazon.com/AmazonS3/latest/API/API_HeadObject.html) with the local model. The header includes the rule ID and the [UTC expiration boundary](https://docs.aws.amazon.com/AmazonS3/latest/userguide/intro-lifecycle-rules.html). A missing header is expected only for objects without a matching schedule. The local grade also checks family-wide prefix coverage beyond these sample keys.

The test removes its fixtures after observation. Use the [past-date deletion check](s3-expiration.md) to observe automatic removal in a separate bucket. It does not wait for physical deletion by S3 Lifecycle. [Deletion can occur after the eligibility deadline](https://docs.aws.amazon.com/AmazonS3/latest/userguide/lifecycle-expire-general-considerations.html).

## Cleanup and interruptions

The runner checks object metadata, removes its synthetic records, versions and markers, verifies both buckets are empty and deletes its own stack. Success requires a deletion record for every expected resource. If verification fails, the command exits with code 2. A terminated process, expired authentication or unexpected objects can leave resources behind.

Use the exact stack name printed at startup to review CloudFormation in the selected region. Check the project and purpose tags. Review any unexpected data before cleanup. The Inspector and Restorer functions accept `{"operation":"cleanup"}` for their own fixtures. Confirm both return `{"empty":true}` before deleting the stack. Never empty an unrelated bucket to resolve a failed deletion.

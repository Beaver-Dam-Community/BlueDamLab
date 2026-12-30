# Observe S3 Lifecycle deletion

This optional integration test uses a past expiration date for new synthetic objects under two prefixes. It checks whether Lifecycle actually removes the selected objects while leaving protected records readable. Use the [separate deadline check](s3-live.md) for the original 7-day and 30-day schedules.

## Run in an isolated training account

Review the [template](../aws_s3_lab/expiration.py) and [handlers](../aws_s3_lab/expiration_worker.py). With no arguments the runner prints the template locally. AWS CLI v2 and a training profile are needed for deployment. Use temporary credentials and verify the account and region. Creating and leaving resources active may incur charges.

```console
python verify_expiration_aws.py
aws sts get-caller-identity --profile YOUR_TRAINING_PROFILE
python verify_expiration_aws.py --start --profile YOUR_TRAINING_PROFILE --region ap-northeast-2
```

Save the printed stack name. Starting again creates another stack. Repeat the following command with the original stack name to review the same run.

```console
python verify_expiration_aws.py --check STACK_NAME --profile YOUR_TRAINING_PROFILE --region ap-northeast-2
```

One private, unversioned bucket holds six synthetic objects. Two Lambda functions run with separate roles. The notification function can only write receipts under `proof/`. Only `trial/` triggers notifications. The observer checks the data and can clean up the known objects in this stack. The stack does not create IAM users, long-term credentials or a recurring polling job.

## Evidence

A [past date](https://docs.aws.amazon.com/AmazonS3/latest/userguide/intro-lifecycle-rules.html) makes matching files immediately eligible. [S3 controls the deletion time](https://docs.aws.amazon.com/AmazonS3/latest/userguide/lifecycle-expire-general-considerations.html). Notification receipts stay in the bucket between checks, including while the local computer is offline.

| File group | Required evidence |
|---|---|
| One temporary export and two receipts | Successful creation, an [S3 Lifecycle expiration event](https://docs.aws.amazon.com/AmazonS3/latest/userguide/notification-how-to-event-types-and-destinations.html) for the same key and a subsequent GetObject result of HTTP 404 with NoSuchKey |
| Two investigation files and one signed export | Successful creation, original bytes and metadata still readable, no expiration header and no deletion receipt |

A missing object alone cannot pass. A direct deletion does not produce the required Lifecycle event. An access denial or other API error does not count as absence. This check does not measure the time required for 7 or 30 days to elapse.

## Results and cleanup

- Exit 1 means the test is pending. Keep the stack and recheck later. The runner stores evidence under `dist/STACK_NAME/`.
- Exit 0 means all three automatic deletions and all three controls were verified. The runner then removes the remaining fixtures and stack and saves `verified.json` with cleanup evidence.
- Exit 2 means the check could not finish. Check the AWS profile, region, deployed template and stack events. If credentials expire, authenticate again and use the same stack name and project revision.

To abandon the test, first verify the stack name, tags and contents. The stack's Observer function accepts `{"operation":"cleanup"}` to remove its own fixtures. Check that the bucket is empty before removing that stack. Manual cleanup invalidates the trial and cannot demonstrate automatic expiration.

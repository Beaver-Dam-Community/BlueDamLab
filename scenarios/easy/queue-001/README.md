# Keep the harbor's manifest receipts accurate

The harbor receives versioned arrival manifests through a standard Amazon SQS queue. Its intake worker should record each version once, including a correction written to the same key. Narrow the queue's publisher rules and decide how the worker recognizes a repeated delivery.

| Rehearsal | Required outcome |
|---|---|
| Bucket `cdl-harbor-manifests` in account `111122223333` sends revision 3 and revision 4 of the same manifest. | Create one receipt for each version. |
| Another delivery of revision 3 arrives after revision 4. | Accept the authorized delivery and suppress the extra receipt. |
| The sandbox bucket in the approved account sends a notice. | Keep the notice out of the queue. |
| In a separate future rehearsal, a different account owns the original bucket name. | Keep that owner's notice out of the queue. |
| A bucket or account outside the recorded examples requests delivery. | Only the approved bucket and owner pair may publish. |

## Edit the intake settings

Each entry in `publishers` pairs a `bucket` with a 12-digit `owner` account string. A literal value matches exactly. The value `*` matches any value for that field. Both fields in an entry must match, and any matching entry admits the notification. An empty list closes intake.

For `receipt_identity`, choose `delivery-id`, `object-key` or `object-version`. The last two include the bucket and key. The version-based choice also includes the object's version ID.

After starting the exercise, use `python lab.py preview queue-001 --events` to inspect the delivery order. Each line shows what the queue accepted and what the worker recorded. The bucket and owner come from the simulated publishing context. The receipt worker cannot change which senders the queue admits.

## Sources and scope

AWS describes how a destination queue can restrict notifications from the S3 service using the source bucket ARN and its owner's account. The local exercise fixes the destination, service and send operation. You edit a compact representation of the allowed sources. [S3 notification destination permissions](https://docs.aws.amazon.com/AmazonS3/latest/userguide/grant-destinations-permissions-to-s3.html)

The later-owner rehearsal assumes a general purpose bucket in the shared global namespace. After deletion, its name can become available to another account. The two owners appear in separate rehearsals. [S3 bucket naming rules](https://docs.aws.amazon.com/AmazonS3/latest/userguide/bucketnamingrules.html)

S3 describes at-least-once delivery and the possibility of duplicate or out-of-order notifications. The harbor, deliveries, versions and receipt rules are original simulations. They run in memory. [S3 event ordering and duplicate events](https://docs.aws.amazon.com/AmazonS3/latest/userguide/notification-how-to-event-types-and-destinations.html)

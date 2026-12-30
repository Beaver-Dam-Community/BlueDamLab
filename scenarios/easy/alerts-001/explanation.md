# Follow a request from the audit excerpt to the queue

At 08:10 UTC an upload to `catalog/apples.csv` received `AccessDenied`. At 08:13 the same type of request completed successfully. Both appear in the audit excerpt. The on-call responder asked for the first notification. The successful request remains available when reviewing the publication history.

Scope the bucket to `cdl-release-desk` and the key prefix to `catalog/`. The slash matters because `catalog-archive/apples.csv` shares the letters in `catalog`. A nested object such as `catalog/seasonal/pears.csv` still begins with the complete folder prefix.

Include `PutObject` and `DeleteObject`, then choose `access-denied` for the result. A rejected read and an upload with `InternalError` fall outside this queue's remit. An empty operation list keeps routine work quiet but also drops both kinds of required page.

The grader replays the excerpt and groups the resulting decisions by requirement. If only some of a group's records reach the queue, its result is `mixed delivery`. Each row in the evidence includes the event ID so you can find that request in the original file. These records and replay rules were written for the exercise. [CloudTrail event fields](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-event-reference-record-contents.html)

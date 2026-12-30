# Route denied catalog changes to the on-call queue

The release desk already collects S3 audit records. Its on-call queue pages people during routine publication and misses attempts to delete catalog entries. Edit the notification rule so a responder sees each denied change to the catalog. Every original audit record stays in the source file.

## What should page the responder?

| Property | Requirement |
|---|---|
| Bucket | Only `cdl-release-desk`. The quality desk has its own bucket. |
| Object key | Everything under `catalog/`, including nested folders. The separate `catalog-archive/` folder has a different owner. |
| Operation | An upload (`PutObject`) or a deletion (`DeleteObject`). |
| Result | The S3 event carries the error code `AccessDenied`. |

## Edit and replay

1. Run `python lab.py start alerts-001` and open the settings file it prints.
2. Look at the nine original, fictional records in `scenarios/easy/alerts-001/events.json`. Compare the two requests at 08:10 and 08:13 UTC. They refer to the same operation and key. Which one should trigger a page? [Audit excerpt](events.json)
3. Edit the rule and run `python lab.py grade alerts-001 --compare`. Each result includes the source event ID, operation, object, outcome and simulated delivery.

`bucket` accepts an exact name or `*`. `key_prefix` is a literal, case-sensitive string. An empty prefix includes all keys. `operations` accepts any combination of the three operations present in the excerpt. `result` accepts `any`, `success` or `access-denied`. The four conditions must all match for a notification to enter the local queue.

The records use selected CloudTrail fields. The routing settings are a local exercise format. AWS documents S3 object-level data events and their use during incident response. [S3 data events](https://docs.aws.amazon.com/AmazonS3/latest/userguide/cloudtrail-logging-s3-info.html) · [AWS incident response logging guidance](https://aws.amazon.com/blogs/security/logging-strategies-for-security-incident-response/)

Select **Review event log** in the browser or run `python lab.py preview alerts-001 --events` to see what the rule did with each source event. Match the event ID to the audit excerpt and inspect the `queue` field to see whether it paged the responder.

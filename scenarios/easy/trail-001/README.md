# Capture the audit events a claims review needs

The claims desk needs an audit trail for reads and writes under `s3://cdl-claims-desk/claims/`. It also needs a record when the trail configuration changes. Archive traffic and sandbox activity belong outside this review. The starting collector records management writes and misses all object activity.

## What the reviewers need

| Local event | Required result |
|---|---|
| Creation of the review trail | Recorded |
| Read of a production claims file | Recorded |
| Write of a production claims file | Recorded |
| Read from the nearby `claims-archive/` folder | Skipped |
| Write to a similarly named sandbox bucket | Skipped |

Future file names are unknown. Cover the entire production claims folder and keep every configured object prefix within it.

## Edit the collector

- `management_writes` controls capture of the management write in this exercise.
- `object_activity` lists the object operations to collect. Accepted values are `read` and `write`.
- `object_arn_prefixes` lists literal beginnings of S3 object ARNs. An object must match at least one prefix and an enabled activity. An empty list selects no object events.

Inspect the [five synthetic events](events.json). The collector writes selected records to a fresh local audit log. The grader reads it back and compares each event ID and its contents with the sample. A separate scope check examines the configured prefixes, including their effect on keys outside the sample.

Run `python lab.py preview trail-001 --events` to see the collected records as JSON Lines. Each line is one original event. Empty output means a complete replay selected no events. If a source record is missing or inconsistent, export reports an error and the grade marks the affected observation unavailable.

## Source

AWS documents management and data events separately. Its advanced selectors can restrict object data events by resource ARN and read/write activity. The claims desk, events and simplified control names were created for this local exercise. [Management events](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/logging-management-events-with-cloudtrail.html) · [Data events](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/logging-data-events-with-cloudtrail.html) · [Advanced field selectors](https://docs.aws.amazon.com/awscloudtrail/latest/APIReference/API_AdvancedFieldSelector.html)

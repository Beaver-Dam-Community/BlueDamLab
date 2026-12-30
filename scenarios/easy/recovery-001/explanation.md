# Preserve the version needed for recovery

Publishing and retaining history are separate decisions. The publisher's normal write must remain available. Versioning determines whether a later write keeps yesterday's bytes. Removing the publishing permission stops updates and leaves the business requirement unmet.

Keeping versions is only part of the fix. A publisher that can permanently remove an individual historical version can still remove the recovery copy. Keep publication available and reserve version removal for a separately governed role.

Removing the current catalog without naming a version has a different effect. In a versioned store, the newest entry becomes a delete marker and a normal read stops returning bytes. The earlier versions still exist. In the accidental-removal example, removing marker-3 by its ID exposes the previous current revision, v2. Repeating a removal without an ID adds another marker. [AWS guide to managing delete markers](https://docs.aws.amazon.com/AmazonS3/latest/userguide/ManagingDelMarkers.html)

## Verify the restored bytes

With versioning enabled and the starter's `r41` selected, the copy succeeds. A reader sees notebook 8 and folder 2. The notebook complaint has stopped, but the folder price has reverted to an older tariff. Select `r18` and compare the readback with the independent closing receipt. The new revision `r62` must contain both approved prices. The grader also compares each original revision with its initial bytes, including the faulty `r53`.

The other four checks run independently. Their short histories use separate version IDs. Each rehearsal covers one object in a fresh store. S3 lifecycle expiration, suspended versioning, cross-account permissions and Object Lock have separate behavior. [AWS version deletion semantics](https://docs.aws.amazon.com/AmazonS3/latest/userguide/DeletingObjectVersions.html)

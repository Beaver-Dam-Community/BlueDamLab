"""Short-lived AWS Lambda handlers. Inputs cannot choose a bucket, object, body or version."""

import json
import os

import boto3
from botocore.exceptions import ClientError


def environment():
    return (boto3.client("s3"), {"Bucket": os.environ["BUCKET"], "ExpectedBucketOwner": os.environ["OWNER"]},
            json.loads(os.environ["FIXTURE"]), {"lab-run": os.environ["RUN"]})


def require(condition, message):
    if not condition:
        raise ValueError(message)


def inspect_bucket(s3, bucket):
    block = s3.get_public_access_block(**bucket)["PublicAccessBlockConfiguration"]
    ownership = s3.get_bucket_ownership_controls(**bucket)["OwnershipControls"]["Rules"]
    encryption = s3.get_bucket_encryption(**bucket)["ServerSideEncryptionConfiguration"]["Rules"]
    return {"public_access_block": block, "ownership": ownership[0]["ObjectOwnership"],
            "encryption": encryption[0]["ApplyServerSideEncryptionByDefault"]["SSEAlgorithm"],
            "versioning": s3.get_bucket_versioning(**bucket).get("Status", "unversioned")}


def inspector(event, context):
    s3, bucket, keys, tag = environment()
    operation = event["operation"]
    if operation == "cleanup":
        for obj in s3.list_objects_v2(**bucket).get("Contents", []):
            key = obj["Key"]
            require(key in keys, "Unexpected object in retention bucket.")
            head = s3.head_object(**bucket, Key=key)
            require(head["Metadata"] == tag, "Unrecognized object metadata.")
            s3.delete_object(**bucket, Key=key, IfMatch=head["ETag"])
        return {"empty": s3.list_objects_v2(**bucket)["KeyCount"] == 0}
    require(operation in ("seed", "inspect"), "Unknown retention operation.")
    settings = inspect_bucket(s3, bucket)
    require(settings["versioning"] == "unversioned", "Expected an unversioned retention bucket.")
    rules = s3.get_bucket_lifecycle_configuration(**bucket)["Rules"]
    rows = {}
    for key in keys:
        if operation == "seed":
            s3.put_object(**bucket, Key=key, Body=b"synthetic dispatch record", Metadata=tag, IfNoneMatch="*")
        head = s3.head_object(**bucket, Key=key)
        require(head["Metadata"] == tag, "Unexpected dispatch record.")
        rows[key] = {"created": head["LastModified"].isoformat(), "expiration": head.get("Expiration")}
    return {"controls": settings, "rules": rules, "objects": rows}


def publisher(event, context):
    require(event["operation"] == "publish", "Unknown publication operation.")
    s3, bucket, fixture, tag = environment()
    target = dict(bucket, Key=fixture["key"])
    versions = {}
    for label, body in fixture["versions"].items():
        version = s3.put_object(**target, Body=body.encode("ascii"), Metadata=tag).get("VersionId")
        require(version and version != "null", "Versioning is not ready.")
        versions[label] = version
    attempts = {}
    for name, options in [("historical", {"VersionId": versions["r18"]}), ("current", {})]:
        try:
            s3.delete_object(**target, **options)
        except ClientError as exc:
            error = exc.response
            if error["Error"]["Code"] != "AccessDenied" or error["ResponseMetadata"]["HTTPStatusCode"] != 403:
                raise
            attempts[name] = "AccessDenied"
        else:
            raise ValueError("A publishing role could delete a catalog revision.")
    return {"distinct_versions": len(set(versions.values())), "deletions": attempts}


def inventory(s3, bucket, key):
    response = s3.list_object_versions(**bucket)
    versions = response.get("Versions", [])
    markers = response.get("DeleteMarkers", [])
    require(not response["IsTruncated"] and all(item["Key"] == key for item in versions + markers),
            "Unexpected contents in recovery bucket.")
    return versions, markers


def restorer(event, context):
    s3, bucket, fixture, tag = environment()
    target = dict(bucket, Key=fixture["key"])
    versions, markers = inventory(s3, bucket, fixture["key"])
    operation = event["operation"]
    if operation == "preflight":
        return {"controls": inspect_bucket(s3, bucket), "empty": not versions and not markers}

    def read(**options):
        response = s3.get_object(**target, **options)
        require(response["Metadata"] == tag, "Unexpected catalog owner.")
        return response["VersionId"], response["Body"].read().decode("ascii")

    if operation == "cleanup":
        for version in versions:
            _, body = read(VersionId=version["VersionId"])
            require(body in fixture["versions"].values(), "Unexpected contents in a catalog revision.")
        for entry in versions + markers:
            s3.delete_object(**target, VersionId=entry["VersionId"])
        return {"empty": inventory(s3, bucket, fixture["key"]) == ([], [])}

    require(operation == "restore" and len(versions) == 3 and not markers, "Expected three original revisions.")
    original = {read(VersionId=item["VersionId"])[1]: item["VersionId"] for item in versions}
    require(set(original) == set(fixture["versions"].values()), "Publication history differs from the fixture.")
    ids = {label: original[value] for label, value in fixture["versions"].items()}
    published = read() == (ids["r53"], fixture["versions"]["r53"])

    def copy(label):
        source = {"Bucket": bucket["Bucket"], "Key": target["Key"], "VersionId": ids[label]}
        result = s3.copy_object(**target, CopySource=source, ExpectedSourceBucketOwner=bucket["ExpectedBucketOwner"])
        current, text = read()
        require(current == result["VersionId"] and current not in ids.values(), "Copy did not become current.")
        return current, text == fixture["receipt"]

    stale, stale_matches = copy("r41")
    restored, matches = copy("r18")
    require(restored != stale, "Expected a new version for the second copy.")
    marker = s3.delete_object(**target)
    require(marker["DeleteMarker"], "Expected a delete marker.")
    try:
        read()
    except ClientError as exc:
        require(exc.response["Error"]["Code"] == "NoSuchKey" and
                exc.response["ResponseMetadata"]["HTTPStatusCode"] == 404, "Unexpected read error.")
    else:
        raise ValueError("Current catalog remained visible behind a marker.")
    prior_readable = read(VersionId=restored) == (restored, fixture["receipt"])
    s3.delete_object(**target, VersionId=marker["VersionId"])
    visible = read() == (restored, fixture["receipt"])
    preserved = all(read(VersionId=ids[k])[1] == v for k, v in fixture["versions"].items())
    final, markers = inventory(s3, bucket, fixture["key"])
    return {"published": published, "stale_copy_matches": stale_matches, "approved_copy_matches": matches,
            "marker_read": "NoSuchKey", "version_read_behind_marker": prior_readable, "visible_after_removal": visible,
            "originals_preserved": preserved, "versions": len(final), "markers": len(markers)}

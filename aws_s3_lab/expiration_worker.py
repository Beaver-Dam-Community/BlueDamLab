"""Lambda handlers for the time-compressed, isolated S3 lifecycle test."""

import json
import os
from urllib.parse import unquote_plus

import boto3
from botocore.exceptions import ClientError


EVENTS = {"ObjectCreated:Put": "put", "LifecycleExpiration:Delete": "expired"}


def settings():
    return (boto3.client("s3"), {"Bucket": os.environ["BUCKET"], "ExpectedBucketOwner": os.environ["OWNER"]},
            json.loads(os.environ["FIXTURE"]), {"lab-run": os.environ["RUN"]})


def capture(event, context):
    s3, bucket, keys, tag = settings()
    for record in event["Records"]:
        source = record["s3"]
        key = unquote_plus(source["object"]["key"])
        name = record["eventName"]
        if (record["eventSource"] != "aws:s3" or source["bucket"]["name"] != bucket["Bucket"]
                or key not in keys or name not in EVENTS):
            raise ValueError("Unexpected event source or object.")
        receipt = {"event": name, "time": record["eventTime"], "key": key}
        try:
            s3.put_object(**bucket, Key="proof/" + EVENTS[name] + "/" + key,
                          Body=json.dumps(receipt).encode(), Metadata=tag, IfNoneMatch="*")
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "PreconditionFailed":
                raise


def contents(key):
    return ("Cloud Defense Lab synthetic record " + key).encode()


def fetch(s3, bucket, key, tag):
    try:
        response = s3.get_object(**bucket, Key=key)
    except ClientError as exc:
        if (exc.response["Error"]["Code"] == "NoSuchKey"
                and exc.response["ResponseMetadata"]["HTTPStatusCode"] == 404):
            return None
        raise
    if response["Metadata"] != tag:
        raise ValueError("Unexpected metadata.")
    value = response["Body"].read()
    if key.startswith("proof/"):
        receipt = json.loads(value)
        if key != "proof/" + EVENTS[receipt["event"]] + "/" + receipt["key"]:
            raise ValueError("Event receipt does not match its key.")
        return receipt
    if value != contents(key):
        raise ValueError("The object contents changed.")
    return {"created": response["LastModified"].isoformat(), "expiration": response.get("Expiration")}


def observer(event, context):
    s3, bucket, keys, tag = settings()
    action = event["operation"]
    objects = s3.list_objects_v2(**bucket)
    allowed = set(keys) | {"proof/" + kind + "/" + key for key in keys for kind in EVENTS.values()}
    if objects["IsTruncated"] or any(item["Key"] not in allowed for item in objects.get("Contents", [])):
        raise ValueError("Unknown objects in lab bucket.")
    if action == "cleanup":
        for item in objects.get("Contents", []):
            if fetch(s3, bucket, item["Key"], tag) is not None:
                s3.delete_object(**bucket, Key=item["Key"], IfMatch=item["ETag"])
        return {"empty": s3.list_objects_v2(**bucket)["KeyCount"] == 0}
    if action not in ("seed", "inspect"):
        raise ValueError("Unknown operation.")
    flags = s3.get_public_access_block(**bucket)["PublicAccessBlockConfiguration"]
    if len(flags) != 4 or not all(flags.values()) or s3.get_bucket_versioning(**bucket).get("Status"):
        raise ValueError("Expected an unversioned, private bucket.")
    rules = s3.get_bucket_lifecycle_configuration(**bucket)["Rules"]
    schedule = {rule["Filter"]["Prefix"]: rule["Expiration"]["Date"].isoformat()
                for rule in rules if rule["Status"] == "Enabled"}
    if len(rules) != 2 or set(schedule) != {"trial/exports/tmp/", "trial/receipts/"}:
        raise ValueError("Unexpected lifecycle configuration.")
    if action == "seed":
        if objects["KeyCount"]:
            raise ValueError("Expected an empty test bucket.")
        for key in keys:
            s3.put_object(**bucket, Key=key, Body=contents(key), Metadata=tag, IfNoneMatch="*")
    return {"schedule": schedule, "objects": {
        key: {"current": fetch(s3, bucket, key, tag),
              "put": fetch(s3, bucket, "proof/put/" + key, tag),
              "expired": fetch(s3, bucket, "proof/expired/" + key, tag)} for key in keys}}

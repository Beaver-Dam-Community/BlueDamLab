"""Live IAM exercise. The event cannot select keys, request bodies, or identities."""

import json
import os

import boto3
from botocore.exceptions import ClientError


def setup():
    bucket = {"Bucket": os.environ["BUCKET"], "ExpectedBucketOwner": os.environ["OWNER"]}
    return boto3.client("s3"), bucket, json.loads(os.environ["FIXTURE"]), {"lab-run": os.environ["RUN"]}


def content(key, writer):
    return json.dumps({"key": key, "writer": writer}, sort_keys=True).encode("ascii")


def read(s3, target, tag):
    response = s3.get_object(**target)
    if response["Metadata"] != tag:
        raise ValueError("Unexpected object ownership.")
    body = response["Body"].read()
    for writer in ("seed", "release-operator", "access-owner"):
        if body == content(target["Key"], writer):
            return writer
    raise ValueError("Unexpected exercise bytes.")


def desk(event, context):
    if event != {"operation": "exercise"}:
        raise ValueError("Unknown desk operation.")
    s3, bucket, fixture, tag = setup()
    results = {}
    for key in fixture["keys"]:
        target = dict(bucket, Key=key)
        try:
            if key.endswith("/status.json"):
                if read(s3, target, tag) != "seed":
                    raise ValueError("Status did not match the seeded record.")
            else:
                response = s3.put_object(**target, Body=content(key, fixture["actor"]), Metadata=tag)
                if response["ResponseMetadata"]["HTTPStatusCode"] != 200:
                    raise ValueError("Unexpected publication response.")
            results[key] = "OK"
        except ClientError as exc:
            if (exc.response["Error"]["Code"] != "AccessDenied"
                    or exc.response["ResponseMetadata"]["HTTPStatusCode"] != 403):
                raise
            results[key] = "AccessDenied"
    return {"actor": fixture["actor"], "results": results}


def auditor(event, context):
    s3, bucket, fixture, tag = setup()
    operation = event["operation"]
    keys = fixture["keys"]
    if operation == "cleanup":
        objects = s3.list_objects_v2(**bucket)
        if objects["IsTruncated"] or any(o["Key"] not in keys for o in objects.get("Contents", [])):
            raise ValueError("Unexpected objects. Cleanup stopped.")
        for obj in objects.get("Contents", []):
            target = dict(bucket, Key=obj["Key"])
            read(s3, target, tag)
            s3.delete_object(**target, IfMatch=obj["ETag"])
        return {"empty": s3.list_objects_v2(**bucket)["KeyCount"] == 0}
    if operation == "seed":
        flags = s3.get_public_access_block(**bucket)["PublicAccessBlockConfiguration"]
        if len(flags) != 4 or not all(flags.values()) or s3.list_objects_v2(**bucket)["KeyCount"]:
            raise ValueError("Expected an empty, private bucket.")
        for key in keys:
            s3.put_object(**bucket, Key=key, Body=content(key, "seed"), Metadata=tag, IfNoneMatch="*")
    elif operation != "inspect":
        raise ValueError("Unknown auditor operation.")
    return {key: read(s3, dict(bucket, Key=key), tag) for key in keys}

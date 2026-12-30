"""Build an isolated past-date test and check independent deletion evidence."""

from datetime import datetime, timezone

from .evidence import header
from .template import grant, keys, storage, worker


DATE = "2025-01-01T00:00:00Z"
PREFIXES = ("trial/exports/tmp/", "trial/receipts/")


def samples():
    return ["trial/" + k for k in keys()]


def build():
    bucket = storage()["Resources"]["Retention"]
    resources = {"Samples": bucket}
    name = {"Fn::Sub": "${AWS::StackName}-samples"}
    arn = {"Fn::Sub": "arn:${AWS::Partition}:s3:::${AWS::StackName}-samples"}
    bucket["DependsOn"] = "Notify"
    props = bucket["Properties"]
    props["BucketName"] = name
    props["LifecycleConfiguration"] = {"Rules": [
        {"Id": label, "Prefix": prefix, "ExpirationDate": DATE, "Status": "Enabled"}
        for label, prefix in zip(("temporary", "receipts"), PREFIXES)]}
    props["NotificationConfiguration"] = {"LambdaConfigurations": [
        {"Event": event, "Function": {"Fn::GetAtt": ["Capture", "Arn"]},
         "Filter": {"S3Key": {"Rules": [{"Name": "prefix", "Value": "trial/"}]}}}
        for event in ("s3:ObjectCreated:Put", "s3:LifecycleExpiration:Delete")]}
    objects = samples()
    proof = ["proof/" + kind + "/" + k for k in objects for kind in ("put", "expired")]
    # Substitution by stack name avoids a circular dependency during S3 notification setup.
    writes = [{"Fn::Join": ["/", [arn, k]]} for k in proof]
    worker(resources, "Capture", "Samples", [
        {"Action": ["s3:PutObject"], "Effect": "Allow", "Resource": writes}
    ], objects, module="expiration_worker.py")
    resources["Capture"]["Properties"]["Environment"]["Variables"]["BUCKET"] = name
    resources["Notify"] = {"Type": "AWS::Lambda::Permission", "Properties": {
        "Action": "lambda:InvokeFunction", "FunctionName": {"Ref": "Capture"}, "Principal": "s3.amazonaws.com",
        "SourceArn": arn, "SourceAccount": {"Ref": "AWS::AccountId"}}}
    worker(resources, "Observer", "Samples", [
        grant("Samples", ["s3:ListBucket", "s3:GetBucketPublicAccessBlock", "s3:GetBucketVersioning",
                          "s3:GetLifecycleConfiguration"]),
        grant("Samples", ["s3:PutObject"], objects),
        grant("Samples", ["s3:GetObject", "s3:DeleteObject"], objects + proof)
    ], objects, module="expiration_worker.py")
    return {"AWSTemplateFormatVersion": "2010-09-09", "Resources": resources,
            "Description": "Cloud Defense Lab isolated past-date S3 Lifecycle verification"}


def instant(text):
    value = datetime.fromisoformat(text.removesuffix("Z") + ("+00:00" if text.endswith("Z") else ""))
    if value.utcoffset() is None:
        raise ValueError("Timestamp has no offset.")
    return value.astimezone(timezone.utc)


def evaluate(data):
    if set(data["schedule"]) != set(PREFIXES) or any(instant(t) != instant(DATE) for t in data["schedule"].values()):
        raise ValueError("The past-date schedule changed.")
    rows = data["objects"]
    if set(rows) != set(samples()):
        raise ValueError("Incomplete object observations.")
    pending, deleted, controls = [], [], []
    for key, row in rows.items():
        target = key.startswith(PREFIXES)
        put, expired, current = row["put"], row["expired"], row["current"]
        for event, action in ((put, "ObjectCreated:Put"), (expired, "LifecycleExpiration:Delete")):
            if event is not None and (event["key"] != key or event["event"] != action):
                raise ValueError(f"Unexpected notification for {key}.")
        if target and current is not None:
            label = "temporary" if key.startswith(PREFIXES[0]) else "receipts"
            if header(current["expiration"]) != (label, instant(DATE)):
                raise ValueError(f"Unexpected expiration rule for {key}.")
        if not target:
            if current is None or expired is not None or current["expiration"] is not None:
                raise ValueError(f"Protected control missing or scheduled for expiration: {key}.")
            controls.append(key)
        if not put:
            pending.append(key)
            continue
        if expired and instant(expired["time"]) < instant(put["time"]):
            raise ValueError("Deletion predates creation.")
        if target:
            if expired and current is None:
                deleted.append(key)
            else:
                pending.append(key)
    return {"status": "pending" if pending else "passed", "confirmed": deleted,
            "protected": controls, "pending": pending}

"""Build an isolated, short-lived CloudFormation template for the two S3 labs."""

import json
import runpy
from pathlib import Path


HERE = Path(__file__).resolve().parent
EASY = HERE.parent / "scenarios/easy"
CATALOG = "catalog/current.csv"


def schedules():
    starter = json.loads((EASY / "retention-001/starter.json").read_bytes())["rules"]
    partial = {name: rule for name, rule in starter.items() if name != "seasonal-cleanup"}
    corrected = {**partial, "receipts": {**partial["receipts"], "prefix": "receipts/"}}
    return {"starter": starter, "partial": partial, "corrected": corrected}


def namespaced(name, value):
    return value if name == "corrected" else name + "/" + value


def keys():
    sweeps = json.loads((EASY / "retention-001/sweeps.json").read_bytes())
    return sorted({row["key"] for row in sweeps})


def storage():
    template = json.loads((HERE / "storage.json").read_bytes())
    rules = template["Resources"]["Retention"]["Properties"]["LifecycleConfiguration"]["Rules"]
    for name, schedule in schedules().items():
        if name == "corrected":
            continue
        for label, rule in schedule.items():
            rules.append({"Id": name + "-" + label, "Status": "Enabled",
                          "Prefix": namespaced(name, rule["prefix"]), "ExpirationInDays": rule["days"]})
    return template


def grant(bucket, actions, paths=None):
    arn = {"Fn::GetAtt": [bucket, "Arn"]}
    resources = [arn] if paths is None else [{"Fn::Join": ["/", [arn, path]]} for path in paths]
    return {"Effect": "Allow", "Action": actions, "Resource": resources}


def worker(resources, name, bucket, permissions, data, *, module="worker.py", handler=None):
    role = name + "Role"
    trust = {"Effect": "Allow", "Action": "sts:AssumeRole", "Principal": {"Service": "lambda.amazonaws.com"}}
    resources[role] = {
        "Type": "AWS::IAM::Role",
        "Properties": {
            "AssumeRolePolicyDocument": {"Version": "2012-10-17", "Statement": [trust]},
            "Policies": [{"PolicyName": "SyntheticObjects", "PolicyDocument": {
                "Version": "2012-10-17", "Statement": permissions}}],
        },
    }
    source = (HERE / module).read_text(encoding="utf-8")
    resources[name] = {
        "Type": "AWS::Lambda::Function",
        "Properties": {
            "Runtime": "python3.12", "Handler": "index." + (handler or name.lower()),
            "Role": {"Fn::GetAtt": [role, "Arn"]}, "Timeout": 45, "MemorySize": 256,
            "Code": {"ZipFile": source},
            "Environment": {"Variables": {
                "BUCKET": {"Ref": bucket}, "OWNER": {"Ref": "AWS::AccountId"},
                "RUN": {"Ref": "AWS::StackName"}, "FIXTURE": json.dumps(data, separators=(",", ":")),
            }},
        },
    }


def build():
    template = storage()
    resources = template["Resources"]
    source = runpy.run_path(str(EASY / "recovery-001/grade.py"))
    versions = {key: value.decode("ascii") for key, value in source["REVISIONS"].items()}
    catalog = {"key": CATALOG, "versions": versions, "receipt": source["CLOSING_RECEIPT"].decode("ascii")}
    worker(resources, "Publisher", "Recovery", [grant("Recovery", ["s3:PutObject"], [CATALOG])], catalog)
    controls = ["s3:GetBucketPublicAccessBlock", "s3:GetBucketVersioning", "s3:GetEncryptionConfiguration",
                "s3:GetBucketOwnershipControls", "s3:ListBucket"]
    worker(resources, "Restorer", "Recovery", [
        grant("Recovery", controls + ["s3:ListBucketVersions"]),
        grant("Recovery", ["s3:GetObject", "s3:GetObjectVersion", "s3:PutObject",
                           "s3:DeleteObject", "s3:DeleteObjectVersion"], [CATALOG]),
    ], catalog)
    objects = [namespaced(name, key) for name in schedules() for key in keys()]
    worker(resources, "Inspector", "Retention", [
        grant("Retention", controls + ["s3:GetLifecycleConfiguration"]),
        grant("Retention", ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"], objects),
    ], objects)
    return template

"""Opt-in S3-003 transport. Only a dedicated training role may manage a run."""
import json
import re
import secrets
import time
from contextlib import closing

from .recovery import KEY, OTHER, STATUS, fixture, timestamp

OPERATOR = "CDL-S3003-Operator"
LEARNER = "CDL-S3003-Restorer"
READER = "CDL-S3003-Reader"
WAIT = 900


def bootstrap(user):
    """One-time training role stack. Bucket scope is limited to this lab and account."""
    if not re.fullmatch(r"[a-zA-Z0-9_+=,.@-]{1,64}", user):
        raise ValueError("Choose the training IAM user's name.")
    bucket = "arn:aws:s3:::cdl-s3003-${AWS::AccountId}-????????????????"
    role = "arn:aws:iam::${AWS::AccountId}:role/"
    login = "arn:aws:iam::${AWS::AccountId}:user/" + user

    def allow(actions, *names):
        return {"Effect": "Allow", "Action": actions.split(), "Resource": [{"Fn::Sub": n} for n in names]}

    def entry(name, principal, *permissions):
        return {"Type": "AWS::IAM::Role", "Properties": {
            "RoleName": name,
            "AssumeRolePolicyDocument": {"Version": "2012-10-17", "Statement": [
                {"Effect": "Allow", "Action": "sts:AssumeRole", "Principal": {"AWS": principal}}]},
            "Policies": [{"PolicyName": "Recovery", "PolicyDocument": {
                "Version": "2012-10-17", "Statement": list(permissions)}}]}}

    register, status = bucket + "/" + KEY, bucket + "/" + OTHER
    read = "s3:GetObject s3:GetObjectVersion"
    listing = "s3:GetBucketLocation s3:ListBucket s3:ListBucketVersions s3:GetBucketVersioning"
    console_reads = ("s3:GetBucketOwnershipControls s3:GetEncryptionConfiguration "
                     "s3:GetBucketDefaultStorageClass s3:GetBucketObjectLockConfiguration")
    return {"AWSTemplateFormatVersion": "2010-09-09", "Description": "S3-003 version recovery training roles",
            "Resources": {
                "Operator": entry(OPERATOR, {"Fn::Sub": login},
                    allow(listing + " s3:CreateBucket s3:DeleteBucket s3:PutBucketVersioning "
                          "s3:PutBucketTagging s3:GetBucketTagging s3:GetBucketPublicAccessBlock", bucket),
                    allow(read + " s3:PutObject s3:DeleteObjectVersion", register, status),
                    allow("sts:AssumeRole", role + READER)),
                "Reader": entry(READER, {"Fn::GetAtt": ["Operator", "Arn"]}, allow("s3:GetObject", register)),
                "Restorer": entry(LEARNER, {"Fn::Sub": login},
                                  allow(listing + " " + console_reads, bucket),
                                  allow(read, register, status), allow("s3:PutObject", register))}}


def code(error):
    return getattr(error, "response", {}).get("Error", {}).get("Code", "")


class Storage:
    def __init__(self, aws, env):
        import boto3
        from botocore.config import Config
        self.region = aws[1]
        self.env = env
        self.config = Config(connect_timeout=6, read_timeout=15, retries={"total_max_attempts": 2})
        from botocore.exceptions import ProfileNotFound, ClientError, BotoCoreError
        try:
            self.session = boto3.Session(profile_name=aws[0], region_name=self.region)
            self.sts = self.session.client("sts", config=self.config)
            who = self.sts.get_caller_identity()
        except ProfileNotFound:
            raise ValueError("S3-003 profile missing. Configure the operator profile on the lab server.") from None
        except ClientError as error:
            if code(error) == "AccessDenied":
                raise ValueError("Cannot assume CDL-S3003-Operator. Check the role installation and trusted training user.") from None
            raise ValueError("AWS sign-in failed. Renew the training login and check the operator profile.") from None
        except BotoCoreError:
            raise ValueError("Cannot reach AWS with this profile. Check the training login and network.") from None
        self.account = who["Account"]
        if not who["Arn"].startswith(f"arn:aws:sts::{self.account}:assumed-role/{OPERATOR}/"):
            raise ValueError("Use the dedicated S3-003 operator profile.")
        self.s3 = self.session.client("s3", config=self.config)
        if env["phase"] != "idle":
            if env.get("account") != self.account or env.get("region") != self.region:
                raise ValueError("Reopen the original S3-003 account and region.")
            self.verify()

    @property
    def args(self):
        return {"Bucket": self.env["bucket"], "ExpectedBucketOwner": self.account}

    def verify(self):
        name = self.env["bucket"]
        if not re.fullmatch(f"cdl-s3003-{self.account}-[0-9a-f]{{16}}", name):
            raise ValueError("The recorded bucket is outside the training scope.")
        tags = self.s3.get_bucket_tagging(**self.args)["TagSet"]
        if {t["Key"]: t["Value"] for t in tags} != {"Project": "S3-003", "Attempt": self.env["token"]}:
            raise ValueError("Bucket ownership tags changed. Inspect the original run.")

    def deploy(self, checkpoint):
        bucket = f"cdl-s3003-{self.account}-{secrets.token_hex(8)}"
        self.env.update(bucket=bucket, account=self.account, region=self.region,
                        token=secrets.token_hex(16), phase="attention",
                        message="Provisioning interrupted. Inspect the named bucket and verify its tags.")
        checkpoint()
        location = {} if self.region == "us-east-1" else {
            "CreateBucketConfiguration": {"LocationConstraint": self.region}}
        try:
            self.s3.create_bucket(Bucket=bucket, **location)
        except Exception as error:
            if code(error) in {"AccessDenied", "InvalidLocationConstraint", "BucketAlreadyExists",
                               "BucketAlreadyOwnedByYou", "TooManyBuckets"}:
                # A rejected create is safe to retry. Never adopt an existing bucket.
                self.env.clear()
                self.env.update(phase="idle")
                raise ValueError("S3 rejected bucket creation. Check the training role and region.") from None
            raise
        self.s3.put_bucket_tagging(**self.args, Tagging={"TagSet": [
            {"Key": "Project", "Value": "S3-003"}, {"Key": "Attempt", "Value": self.env["token"]}]})
        self.verify()
        flags = self.s3.get_public_access_block(**self.args)["PublicAccessBlockConfiguration"]
        if len(flags) != 4 or not all(flags.values()):
            raise ValueError("All four public access blocks must be enabled.")
        self.s3.put_bucket_versioning(**self.args, VersioningConfiguration={"Status": "Enabled"})
        self.env.update(phase="warming", readyAt=int(time.time()) + WAIT + 1)

    def versions(self):
        result = self.s3.list_object_versions(**self.args, MaxKeys=100)
        rows = result.get("Versions", [])
        markers = result.get("DeleteMarkers", [])
        if result.get("IsTruncated") or any(v["Key"] not in (KEY, OTHER) or v["VersionId"] == "null"
                                             for v in rows + markers):
            raise ValueError("Unexpected objects, null versions or incomplete inventory. Inspect the bucket.")
        return rows, markers

    def enabled(self):
        return self.s3.get_bucket_versioning(**self.args).get("Status") == "Enabled"

    def seed(self, state):
        if not self.enabled() or any(self.versions()):
            raise ValueError("Seeding requires an empty versioned training bucket.")

        def put(key, body):
            version = self.s3.put_object(**self.args, Key=key, Body=body, ContentType="application/json",
                                         ServerSideEncryption="AES256").get("VersionId")
            if not version or version == "null":
                raise ValueError("S3 did not return a version ID. Inspect the new bucket.")
            return version

        state["sibling"] = put(OTHER, STATUS)
        state["originals"] = [put(KEY, body) for body in fixture(state["seed"])[1]]
        snap = self.snapshot()
        if (snap["current"] != state["originals"][-1] or snap["sibling"] != state["sibling"]
                or snap["records"] != dict(zip(state["originals"], fixture(state["seed"])[1]))
                or snap["status"] != STATUS or snap["reader"] != fixture(state["seed"])[1][-1]):
            raise ValueError("The initial readback did not match the seeded records.")
        self.env.update(phase="ready")

    def read(self, client, key, version=None):
        params = {"VersionId": version} if version else {}
        result = client.get_object(**self.args, Key=key, **params)
        with closing(result["Body"]) as stream:
            return stream.read(4097)

    def reader_credentials(self):
        return self.sts.assume_role(RoleArn=f"arn:aws:iam::{self.account}:role/{READER}",
                                    RoleSessionName="dispatch-read", DurationSeconds=900)["Credentials"]

    def preflight(self):
        try:
            self.reader_credentials()
        except Exception:
            raise ValueError("Cannot assume CDL-S3003-Reader. Check the reader trust and operator permissions.") from None
        return self.account

    def snapshot(self, *, check_reader=True):
        rows, markers = self.versions()
        records = {v["VersionId"]: self.read(self.s3, KEY, v["VersionId"])
                   for v in rows if v["Key"] == KEY}
        latest = {v["Key"]: v["VersionId"] for v in rows if v["IsLatest"]}
        status = self.read(self.s3, OTHER, latest[OTHER]) if OTHER in latest else None
        reader = None
        if check_reader and KEY in latest:
            role = self.reader_credentials()
            client = self.session.client("s3", config=self.config, aws_access_key_id=role["AccessKeyId"],
                                         aws_secret_access_key=role["SecretAccessKey"],
                                         aws_session_token=role["SessionToken"])
            try:
                reader = self.read(client, KEY)
            except Exception as error:
                if code(error) != "AccessDenied":
                    raise
        if (rows, markers) != self.versions():
            raise ValueError("S3 changed during readback. Wait for uploads to finish and grade again.")
        # S3 lists revisions newest first. Keep its order for rows with equal timestamps.
        changes = {v["VersionId"]: v["LastModified"].isoformat() for v in reversed(rows)
                   if v["Key"] == KEY}
        return dict(records=records, changes=changes, current=latest.get(KEY, ""), reader=reader, status=status,
                    sibling=latest.get(OTHER, ""), status_count=sum(v["Key"] == OTHER for v in rows),
                    markers=len(markers), versioning=self.enabled())

    def end(self, state):
        rows, markers = self.versions()
        for item in rows:
            known = fixture(state["seed"])[1] if item["Key"] == KEY else [STATUS]
            if self.read(self.s3, item["Key"], item["VersionId"]) not in known:
                raise ValueError("Unrecognized content. Cleanup stopped before deletion. Inspect your bucket.")
        self.verify()
        for item in rows + markers:
            self.s3.delete_object(**self.args, Key=item["Key"], VersionId=item["VersionId"])
        if any(self.versions()):
            raise ValueError("New versions appeared during cleanup. Inspect before retrying.")
        self.s3.delete_bucket(**self.args)
        self.env.update(phase="deleted", ended=timestamp(),
                        cleanup={"versions": len(rows), "markers": len(markers)})


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Print the S3-003 CloudFormation role template offline.")
    parser.add_argument("--user", default="CDL-IAM001-Login")
    print(json.dumps(bootstrap(parser.parse_args().user), indent=2))

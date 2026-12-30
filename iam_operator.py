"""Render the IAM-001 operator bootstrap stack. Running this file never calls AWS."""

import argparse
import json
import re

OPERATOR = "CDL-IAM001-Operator"
LOGIN = "CDL-IAM001-Login"
DESK = "CDL-IAM001-DeskBoundary"
AUDIT = "CDL-IAM001-AuditBoundary"
PREFIXES = ("cdl-iam-console-live-????????????", "cdl-iam-live-????????????")


def allow(actions, resources, **conditions):
    row = {"Effect": "Allow", "Action": actions.split(), "Resource": resources}
    if conditions:
        row["Condition"] = conditions
    return row


def document(*rows):
    return {"Version": "2012-10-17", "Statement": list(rows)}


def buckets():
    return ["arn:aws:s3:::" + prefix + "-records-*" for prefix in PREFIXES]


def boundary(account, auditor=False):
    own = {"StringEquals": {"s3:ResourceAccount": account}}
    status = [b + "/case-?/status.json" for b in buckets()]
    writes = [b + "/case-?/" + file for b in buckets() for file in ("release.json", "register.json")]
    if auditor:
        return document(allow("s3:ListBucket s3:GetBucketPublicAccessBlock", buckets(), **own),
                        allow("s3:GetObject s3:PutObject s3:DeleteObject", status + writes, **own))
    return document(allow("s3:GetObject", status, **own), allow("s3:PutObject", writes, **own))


def permissions(account, region):
    iam = f"arn:aws:iam::{account}:"
    policy = iam + "policy/"
    cfn = f"arn:aws:cloudformation:{region}:{account}:stack/"
    functions = [f"arn:aws:lambda:{region}:{account}:function:{p}-*" for p in PREFIXES]
    stacks = [cfn + p + "/*" for p in PREFIXES]
    roles = [iam + "role/" + p + "-*" for p in PREFIXES]
    desks = [iam + "role/" + p + "-*DeskRole-*" for p in PREFIXES]
    auditors = [iam + "role/" + p + "-AuditorRole-*" for p in PREFIXES]
    policies = [policy + PREFIXES[0] + "-*"]
    via = {"ForAnyValue:StringEquals": {"aws:CalledVia": "cloudformation.amazonaws.com"}}
    return document(
        allow("cloudformation:CreateStack", stacks,
              StringEquals={"aws:RequestTag/Project": "CloudDefenseLab",
                            "aws:RequestTag/Purpose": ["TemporaryIAMTest", "TemporaryIAM-CONSOLETest"]}),
        allow("cloudformation:DescribeStacks cloudformation:DescribeStackEvents "
              "cloudformation:ListStackResources cloudformation:DeleteStack", stacks),
        allow("iam:CreateRole", desks, ArnEquals={"iam:PermissionsBoundary": policy + DESK}, **via),
        allow("iam:CreateRole", auditors, ArnEquals={"iam:PermissionsBoundary": policy + AUDIT}, **via),
        allow("iam:GetRole iam:ListRolePolicies iam:ListAttachedRolePolicies iam:GetRolePolicy "
              "iam:ListRoleTags iam:ListInstanceProfilesForRole", roles),
        allow("iam:TagRole iam:UntagRole iam:DeleteRole iam:DeleteRolePolicy", roles, **via),
        allow("iam:PutRolePolicy", roles, ArnEquals={"iam:PermissionsBoundary": [policy + DESK, policy + AUDIT]},
              **via),
        allow("iam:PassRole", roles, StringEquals={"iam:PassedToService": "lambda.amazonaws.com"}),
        allow("iam:AttachRolePolicy iam:DetachRolePolicy", desks,
              ArnLike={"iam:PolicyARN": policies}, ArnEquals={"iam:PermissionsBoundary": policy + DESK}),
        allow("iam:GetPolicy iam:GetPolicyVersion iam:ListPolicyVersions iam:ListEntitiesForPolicy "
              "iam:ListPolicyTags", policies + [policy + DESK, policy + AUDIT]),
        allow("iam:CreatePolicy iam:DeletePolicy iam:TagPolicy iam:UntagPolicy", policies, **via),
        allow("iam:CreatePolicyVersion iam:DeletePolicyVersion iam:SetDefaultPolicyVersion", policies),
        allow("lambda:InvokeFunction", functions),
        allow("lambda:CreateFunction lambda:GetFunction lambda:GetFunctionConfiguration lambda:DeleteFunction "
              "lambda:TagResource lambda:UntagResource lambda:ListTags lambda:ListVersionsByFunction",
              functions, **via),
        allow("s3:CreateBucket s3:DeleteBucket s3:PutBucketPublicAccessBlock s3:PutBucketOwnershipControls "
              "s3:PutEncryptionConfiguration s3:PutBucketTagging s3:GetBucketLocation s3:GetBucketTagging "
              "s3:GetEncryptionConfiguration s3:GetBucketPublicAccessBlock s3:GetBucketOwnershipControls "
              "s3:ListBucket s3:GetBucketVersioning s3:GetBucketAcl", buckets(), **via),
    )


def bootstrap(account, region, user):
    if not re.fullmatch(r"[0-9]{12}", account) or not re.fullmatch(r"[a-z]{2}-[a-z-]+-[0-9]+", region):
        raise ValueError("Use a 12-digit AWS account and region.")
    if not re.fullmatch(r"[a-zA-Z0-9_+=,.@-]{1,64}", user):
        raise ValueError("Supply an existing IAM username with the default path.")
    trust = {"Effect": "Allow", "Action": "sts:AssumeRole",
             "Principal": {"AWS": f"arn:aws:iam::{account}:user/{user}"}}
    resources = {}
    for logical, name in [("DeskLimit", DESK), ("AuditorLimit", AUDIT)]:
        resources[logical] = {"Type": "AWS::IAM::ManagedPolicy", "Properties": {
            "ManagedPolicyName": name,
            "PolicyDocument": boundary(account, name == AUDIT),
            "Description": "Maximum IAM-001 synthetic S3 access for exercise functions"}}
    resources["Operator"] = {"Type": "AWS::IAM::Role", "DependsOn": ["DeskLimit", "AuditorLimit"],
                             "Properties": {"RoleName": OPERATOR, "MaxSessionDuration": 3600,
                                            "AssumeRolePolicyDocument": document(trust),
                                            "Policies": [{"PolicyName": "IAM001", "PolicyDocument":
                                                          permissions(account, region)}]}}
    return {"AWSTemplateFormatVersion": "2010-09-09", "Description": "IAM-001 operator and workload limits",
            "Resources": resources}


def configure(stack, identity):
    """Apply protected boundaries only when using the dedicated operator profile."""
    account = identity["Account"]
    arn = identity.get("Arn", "")
    if not arn or arn.endswith(":root") or arn == f"arn:aws:iam::{account}:user/{LOGIN}":
        raise ValueError("Use the training role profile, not the login user or account root.")
    if not arn.startswith(f"arn:aws:sts::{account}:assumed-role/{OPERATOR}/"):
        if stack.profile == "cdl-iam001":
            raise ValueError("Expected the IAM-001 operator role.")
        return
    prefix = f"arn:aws:iam::{account}:policy/"
    stack.desk_boundary = prefix + DESK
    original = stack.build

    def scoped():
        result = original()
        resources = result["Resources"]
        resources.pop("ExerciseBoundary", None)
        for role in ("ReleaseDeskRole", "AccessDeskRole", "AuditorRole"):
            boundary_name = AUDIT if role == "AuditorRole" else DESK
            resources[role]["Properties"]["PermissionsBoundary"] = prefix + boundary_name
        return result

    stack.build = scoped


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", required=True)
    parser.add_argument("--region", required=True)
    parser.add_argument("--user", default=LOGIN)
    args = parser.parse_args()
    print(json.dumps(bootstrap(args.account, args.region, args.user), indent=2))

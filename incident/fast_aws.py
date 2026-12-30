"""Optional AWS SDK transport for console grading. No policy or stack mutations."""

import json
from importlib.util import find_spec

from aws_s3_lab.stack import Stack


_READS = {
    "sts": {"get-caller-identity"},
    "cloudformation": {"describe-stacks", "list-stack-resources"},
    "iam": {"get-policy", "get-policy-version", "get-role", "list-role-policies",
            "list-attached-role-policies"},
}
_ARGUMENTS = {"--stack-name": "StackName", "--policy-arn": "PolicyArn",
              "--role-name": "RoleName", "--version-id": "VersionId"}


class GradingStack(Stack):
    """One named-profile session per grade. Create clients before starting reader threads."""

    def request(self, service, operation, *args):
        if operation not in _READS.get(service, ()) or len(args) % 2:
            raise ValueError("Unsupported grading read.")
        params = {_ARGUMENTS[key]: value for key, value in zip(args[::2], args[1::2])}
        response = getattr(self.clients[service], operation.replace("-", "_"))(**params)
        if response.get("IsTruncated") or response.get("NextToken"):
            raise ValueError("Incomplete AWS response. Refusing to grade a partial inventory.")
        return response

    def invoke(self, logical, operation):
        if (logical, operation) not in {("Auditor", "seed"), ("Auditor", "inspect"), ("Auditor", "cleanup"),
                                        ("ReleaseDesk", "exercise"), ("AccessDesk", "exercise")}:
            raise ValueError("Unknown exercise operation.")
        function = self.functions[logical]
        if not function.startswith(self.name + "-"):
            raise ValueError("Unexpected function name.")
        result = self.clients["lambda"].invoke(FunctionName=function, InvocationType="RequestResponse",
                                               Payload=json.dumps({"operation": operation}).encode())
        stream = result["Payload"]
        try:
            if result.get("StatusCode") != 200 or result.get("FunctionError"):
                raise RuntimeError("Exercise invocation failed.")
            return json.loads(stream.read())
        finally:
            stream.close()


def for_grade(stack):
    if not find_spec("boto3") or not find_spec("awscrt"):
        return stack
    import boto3
    if tuple(map(int, boto3.__version__.split(".")[:2])) < (1, 43):
        return stack
    from botocore.config import Config
    result = GradingStack(stack.profile, stack.region, build=stack.build, kind=stack.kind, cleaners=stack.cleaners)
    result.name, result.stack_id = stack.name, stack.stack_id
    session = boto3.Session(profile_name=stack.profile, region_name=stack.region)
    read = Config(connect_timeout=8, read_timeout=55, retries={"mode": "standard", "total_max_attempts": 3})
    single = Config(connect_timeout=8, read_timeout=55, retries={"total_max_attempts": 1})
    result.clients = {name: session.client(name, config=read) for name in _READS}
    result.clients["lambda"] = session.client("lambda", config=single)
    return result

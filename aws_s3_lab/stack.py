"""Provision an isolated exercise stack and invoke its fixed Lambda handlers."""

import json
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

from . import template


def progress(message):
    print(message, file=sys.stderr, flush=True)


class Stack:
    def __init__(self, profile, region, *, build=template.build, kind="s3", cleaners=("Inspector", "Restorer")):
        self.build = build
        self.kind = kind
        self.cleaners = cleaners
        self.profile = profile
        self.region = region
        self.name = f"cdl-{kind}-live-" + uuid.uuid4().hex[:12]
        self.stack_id = None
        self.functions = {}

    def request(self, service, *args):
        command = ["aws", service, *args, "--profile", self.profile, "--region", self.region,
                   "--no-cli-pager", "--output", "json", "--cli-connect-timeout", "8", "--cli-read-timeout", "55"]
        result = subprocess.run(command, capture_output=True, timeout=130)
        if result.returncode:
            if b"your session has expired" in result.stderr.lower() and b"aws login" in result.stderr.lower():
                raise RuntimeError("AWS CLI session expired. Run aws login --profile YOUR_TRAINING_PROFILE "
                                   "with the same profile before retrying.")
            match = re.search(rb"An error occurred \(([a-zA-Z0-9.]+)\)", result.stderr)
            reason = match[1].decode("ascii") if match else "check CLI authentication and permissions"
            raise RuntimeError(f"{service} {args[0]} failed ({reason}).")
        return json.loads(result.stdout or b"{}")

    def create(self):
        progress(f"Creating temporary stack {self.name} in {self.region}.")
        with TemporaryDirectory() as temp:
            path = Path(temp) / "stack.json"
            path.write_text(json.dumps(self.build()), encoding="ascii")
            response = self.request("cloudformation", "create-stack", "--stack-name", self.name,
                                    "--template-body", "file://" + str(path), "--capabilities", "CAPABILITY_IAM",
                                    "--on-failure", "DELETE", "--timeout-in-minutes", "12",
                                    "--tags", "Key=Project,Value=CloudDefenseLab", f"Key=Purpose,Value=Temporary{self.kind.upper()}Test")
        self.stack_id = response["StackId"]
        self.wait("CREATE_COMPLETE")

    def cfn(self, action):
        if not self.stack_id:
            raise ValueError("No stack was created.")
        return self.request("cloudformation", action, "--stack-name", self.stack_id)

    def wait(self, goal):
        end = time.monotonic() + 900
        while time.monotonic() < end:
            state = self.cfn("describe-stacks")["Stacks"][0]["StackStatus"]
            if state == goal:
                return
            if state != goal.replace("_COMPLETE", "_IN_PROGRESS"):
                raise RuntimeError(f"Stack {self.name} reached {state}. Check CloudFormation events.")
            time.sleep(10)
        raise TimeoutError(f"Check the status of {self.name} in CloudFormation.")

    def invoke(self, logical, operation):
        if logical not in self.functions:
            resources = self.cfn("list-stack-resources")["StackResourceSummaries"]
            self.functions = {r["LogicalResourceId"]: r["PhysicalResourceId"] for r in resources
                              if r["ResourceType"] == "AWS::Lambda::Function"}
        function = self.functions[logical]
        if not function.startswith(self.name + "-"):
            raise ValueError("Unexpected function name.")
        with TemporaryDirectory() as temp:
            out = Path(temp) / "result.json"
            info = self.request("lambda", "invoke", "--function-name", function,
                                "--cli-binary-format", "raw-in-base64-out",
                                "--payload", json.dumps({"operation": operation}), str(out))
            data = json.loads(out.read_bytes())
        if "FunctionError" in info:
            raise RuntimeError(f"{logical} {operation} failed ({data.get('errorType', 'function error')}).")
        return data

    def cleanup(self):
        outcomes = {}
        for logical in self.cleaners:
            try:
                outcomes[logical] = self.invoke(logical, "cleanup").get("empty") is True
            except (KeyError, ValueError, RuntimeError, OSError, subprocess.SubprocessError):
                outcomes[logical] = False
        if not all(outcomes.values()):
            raise RuntimeError(f"Could not verify empty buckets in {self.name}: {outcomes}. Stack kept for review.")
        self.cfn("delete-stack")
        self.wait("DELETE_COMPLETE")
        summary = self.cfn("list-stack-resources")["StackResourceSummaries"]
        deleted = {row["LogicalResourceId"] for row in summary if row["ResourceStatus"] == "DELETE_COMPLETE"}
        if deleted != set(self.build()["Resources"]):
            raise RuntimeError(f"Check remaining resources for {self.name}.")
        return {"buckets_emptied": True, "deleted": sorted(deleted), "stack": "DELETE_COMPLETE"}

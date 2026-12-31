"""Persistent, opt-in AWS console sessions. A single workspace owns one stack."""

import json
import sqlite3
import threading
from functools import partial
from time import perf_counter, time
from contextlib import ExitStack, closing, contextmanager
from datetime import datetime, timezone

from aws_s3_lab.stack import Stack, progress
from iam_operator import configure
from .console_iam import DESKS, aliases, InvalidLab, inspect, inventory, template
from .store import Conflict, Workspace
from .fast_aws import GradingStack, for_grade


BUSY = {"creating", "grading", "deleting"}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def operation_lock(path):
    # Separate SQLite file so status polling can read the workspace while AWS is busy.
    # OS locks are released on process exit, even after an unclean shutdown.
    with closing(sqlite3.connect(path, timeout=0, check_same_thread=False)) as lock:
        try:
            lock.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as exc:
            raise Conflict("Another console operation is in progress. Reload to see it.") from exc
        yield


class ConsoleWorkspace(Workspace):
    def __init__(self, root, aws, *, seed=0):
        self.aws = aws
        super().__init__(root / "console", seed=seed)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS environment (id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
            db.execute("INSERT OR IGNORE INTO environment VALUES(1,?)", (json.dumps({"phase": "idle"}),))
            env = self._env(db)
            if env["phase"] not in ("idle", "deleted") and aws and env["region"] != aws[1]:
                raise ValueError("Reopen the console workspace in its original region " + env["region"])

        self.operation = self.db.with_suffix(".lock")
        try:
            with operation_lock(self.operation), closing(sqlite3.connect(self.db)) as db, db:
                env = self._env(db)
                if env["phase"] in BUSY:
                    previous = env["phase"]
                    env["phase"] = "ready" if previous == "grading" else "attention"
                    if previous == "creating" and "account" not in env:
                        env = {"phase": "idle"}
                    env["message"] = ("The previous operation stopped early. Check the stack and retry."
                                      if env["phase"] != "idle" else "Start the lab again.")
                    self._write(db, env)
        except Conflict:
            pass  # Another server is still working. Its progress is shared.

    def acknowledge_cleanup(self, stack):
        with operation_lock(self.operation), closing(sqlite3.connect(self.db)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            env = self._env(db)
            if env.get("stack") != stack or env["phase"] != "attention":
                raise ValueError("The named console lab is not waiting for cleanup.")
            env.update(phase="deleted", ended=now(), message="Manual cleanup acknowledged.")
            self._write(db, env)

    @staticmethod
    def _env(db):
        return json.loads(db.execute("SELECT data FROM environment WHERE id=1").fetchone()[0])

    @staticmethod
    def _write(db, env):
        db.execute("UPDATE environment SET data=? WHERE id=1", (json.dumps(env),))

    def _matches_history(self, seed, raw, report):
        # Console results include observations the offline model cannot replay.
        return True

    def _read(self, db):
        state = super()._read(db)
        env = self._env(db)
        state["console"] = {k: v for k, v in env.items() if k not in ("account", "arn")}
        if env.get("account"):
            state["console"]["accountSuffix"] = env["account"][-4:]
        return state

    def before_update(self, db, action, draft):
        env = self._env(db)
        if env["phase"] in BUSY:
            raise Conflict("An AWS operation is in progress. Reload the workspace.")
        if action == "validate":
            raise ValueError("Use Check AWS environment in console mode.")
        if action == "restart":
            if env["phase"] not in ("deleted", "idle"):
                raise Conflict("End the console lab before restarting.")
            self._write(db, {"phase": "idle"})
        elif draft["policy"] != self._read(db)["draft"]["policy"]:
            raise ValueError("Edit the supplied policies in the AWS console.")

    def preflight(self):
        stack = Stack(*self.aws, build=template, kind="iam-console", cleaners=("Auditor",))
        try:
            identity = stack.request("sts", "get-caller-identity")
            configure(stack, identity)
            account = identity["Account"]
            with closing(sqlite3.connect(self.db)) as db:
                env = self._env(db)
                if env.get("account", account) != account:
                    raise ValueError()
            return {"region": self.aws[1], "accountSuffix": account[-4:], "checked": now(),
                    "identity": "Assumed role" if ":assumed-role/" in identity["Arn"] else "Training identity"}
        except Exception:
            raise ValueError("Check the training account, role and AWS login. Identity verification failed.") from None

    @staticmethod
    def _verified_stack(stack, env, account):
        if not stack.stack_id:
            stack.stack_id = stack.name
        remote = stack.cfn("describe-stacks")["Stacks"][0]
        tags = {t["Key"]: t["Value"] for t in remote["Tags"]}
        if (remote["StackName"] != stack.name or tags.get("Project") != "CloudDefenseLab"
                or tags.get("Purpose") != "TemporaryIAM-CONSOLETest"
                or remote["StackId"].split(":")[4] != account
                or (env.get("arn") and remote["StackId"] != env["arn"])):
            raise InvalidLab("The selected stack does not match the original deployment.")
        env["arn"] = stack.stack_id = remote["StackId"]
        return remote

    def desk_links(self, payload):
        """Read only this deployment's role attachments, without grading or changing IAM."""
        with operation_lock(self.operation), closing(sqlite3.connect(self.db)) as db:
            env = self._env(db)
            if env["phase"] != "ready" or payload != {"stack": env["stack"]}:
                raise Conflict("The active lab changed. Reload the workspace.")
            case = self.case_for(self._read(db)["seed"])
            try:
                stack = Stack(*self.aws, build=partial(template, case), kind="iam-console", cleaners=("Auditor",))
                stack.name, stack.stack_id = env["stack"], env["arn"]
                stack = for_grade(stack)
                identity = stack.request("sts", "get-caller-identity")
                configure(stack, identity)
                account = identity["Account"]
                if account != env["account"]:
                    raise InvalidLab("Sign in to the training account that owns this stack.")
                if self._verified_stack(stack, env, account)["StackStatus"] != "CREATE_COMPLETE":
                    raise InvalidLab("Check the lab status in CloudFormation.")
                ids = inventory(stack, account)
                policies = {ids[key]: name for name, key in aliases(case).items()}
                if {name: arn.split("/")[-1] for arn, name in policies.items()} != env["policies"]:
                    raise InvalidLab("Policy inventory changed. Check the lab stack.")
                roles = {}
                for role, logical in DESKS.items():
                    physical = ids[logical + "Role"]
                    if physical != env["roles"][role]:
                        raise InvalidLab("Role inventory changed. Check the lab stack.")
                    result = stack.request("iam", "list-attached-role-policies", "--role-name", physical)
                    if result.get("IsTruncated") or result.get("Marker"):
                        raise InvalidLab("The IAM attachment list was incomplete. Refresh and retry.")
                    names = [item["PolicyArn"] for item in result["AttachedPolicies"]]
                    if any(name not in policies for name in names):
                        raise InvalidLab("Unexpected policy on a desk role. Check the lab stack.")
                    roles[role] = sorted(policies[name] for name in names)
                return {"account": account, "assignments": roles, "checked": now()}
            except InvalidLab:
                raise
            except Exception:
                raise ValueError("Cannot read IAM attachments. Check the server login and stack, then retry.") from None

    def expire(self):
        state = self.state()
        env = state["console"]
        if env["phase"] == "ready" and env.get("expires") and time() >= env["expires"]:
            self.start(dict(attempt=state["attempt"], revision=state["revision"], action="delete", confirm=True))

    def start(self, payload):
        with ExitStack() as locks:
            locks.enter_context(operation_lock(self.operation))
            initial, stack, env, action = self._reserve(payload)
            if action == "timer":
                return initial
            held = locks.pop_all()

            def work():
                with held:
                    self._work(stack, env, action, initial)

            try:
                threading.Thread(target=work, daemon=False).start()
            except RuntimeError:
                held.close()
                raise ValueError("Could not start the worker. Restart the console server.") from None
            return initial

    def _reserve(self, payload):
        if not isinstance(payload, dict):
            raise ValueError("Invalid console action.")
        fields = {"attempt", "revision", "action", "confirm"}
        if payload.get("action") == "timer":
            fields.add("minutes")
            if type(payload.get("minutes")) is not int or payload["minutes"] not in (0, 30, 60, 120):
                raise ValueError("Choose a supported cleanup interval.")
        if (set(payload) != fields
                or payload["confirm"] is not True or type(payload["attempt"]) is not int
                or type(payload["revision"]) is not int or payload["action"] not in ("create", "grade", "delete", "timer", "restore")):
            raise ValueError("Choose a console action for the saved revision.")
        action = payload["action"]
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state = self._read(db)
            env = self._env(db)
            case = self.case_for(state["seed"])
            stack = Stack(*self.aws, build=partial(template, case), kind="iam-console", cleaners=("Auditor",))
            eligible = {"timer": ("ready",), "restore": ("deleted",), "create": ("idle",), "grade": ("ready",), "delete": ("ready", "attention")}
            if (state["attempt"] != payload["attempt"] or state["revision"] != payload["revision"]
                    or env["phase"] not in eligible[action]):
                raise Conflict("Console state changed. Reload before continuing.")
            if action == "timer":
                minutes = payload["minutes"]
                env["expires"] = int(time()) + 60 * minutes if minutes else None
                self._write(db, env)
                db.execute("UPDATE attempt SET revision=revision+1 WHERE id=?", (state["attempt"],))
                return self._read(db), stack, env, action
            if action == "restore":
                if env.get("cleanup", {}).get("stack") != "DELETE_COMPLETE":
                    raise Conflict("Verify deletion before restoring the exercise.")
                draft = state["draft"]
                draft["policy"] = case["original"]
                db.execute("UPDATE attempt SET submitted=0,draft=? WHERE id=?",
                           (json.dumps(draft), state["attempt"]))
                action = "create"
            if action == "create":
                env = {"stack": stack.name, "region": stack.region, "started": now(), "stage": "Identity check"}
            else:
                stack.name = env["stack"]
                stack.stack_id = env.get("arn")
            env["phase"] = {"create": "creating", "grade": "grading", "delete": "deleting"}[action]
            env.pop("message", None)
            self._write(db, env)
            db.execute("UPDATE attempt SET revision=revision+1,submitted=CASE WHEN ? THEN 0 ELSE submitted END "
                       "WHERE id=?", (action == "grade", state["attempt"]))
            initial = self._read(db)
        return initial, stack, env, action

    def _checkpoint(self, env):
        with closing(sqlite3.connect(self.db)) as db, db:
            self._write(db, env)

    def _work(self, stack, env, action, state):
        graded = None
        started = perf_counter()
        try:
            if action == "grade":
                stack = for_grade(stack)
            identity = stack.request("sts", "get-caller-identity")
            account = identity["Account"]
            configure(stack, identity)
            if action == "create":
                env["account"] = account
                env["stage"] = "Provisioning IAM, S3 and Lambda"
                self._checkpoint(env)
                stack.create()
                env["stage"] = "Verifying stack and resource inventory"
                env["arn"] = stack.stack_id
                self._checkpoint(env)
            if env.get("account") != account:
                raise InvalidLab("Sign in to the account that created this lab and retry.")
            remote = self._verified_stack(stack, env, account)
            if action == "delete" and remote["StackStatus"] == "DELETE_COMPLETE":
                removed = stack.cfn("list-stack-resources")["StackResourceSummaries"]
                deleted = {r["LogicalResourceId"] for r in removed if r["ResourceStatus"] == "DELETE_COMPLETE"}
                if deleted != set(stack.build()["Resources"]):
                    raise InvalidLab("Resource deletion is incomplete. Check CloudFormation.")
                env.update(phase="deleted", ended=now(), cleanup={"stack": "DELETE_COMPLETE",
                           "deleted": sorted(deleted), "buckets_emptied": False})
            else:
                if remote["StackStatus"] != "CREATE_COMPLETE" and not (action == "delete" and remote["StackStatus"] == "DELETE_FAILED"):
                    raise InvalidLab("Check the stack status in CloudFormation before retrying.")
                ids = inventory(stack, account)
                if action == "create":
                    env.update(phase="ready", bucket=ids["Records"],
                               roles={actor: ids[name + "Role"] for actor, name in DESKS.items()},
                               policies={name: ids[key].split("/")[-1] for name, key in aliases(self.case).items()})
                elif action == "grade":
                    graded = inspect(stack, ids, self.case, state["draft"])
                    env.update(phase="ready", checked=now())
                    graded[1]["console"] = {"stack": stack.name, "region": stack.region,
                                            "checked": env["checked"],
                                            "seconds": round(perf_counter() - started, 2),
                                            "transport": "SDK" if isinstance(stack, GradingStack) else "CLI"}
                else:
                    env.update(cleanup=stack.cleanup(), phase="deleted", ended=now())
        except Exception as error:
            progress(f"{stack.name}: {action} failed ({type(error).__name__}).")
            if stack.stack_id and stack.stack_id.startswith("arn:"):
                env["arn"] = stack.stack_id
            if action == "create" and "account" not in env:
                env = {"phase": "idle", "message": "Check your non-root training profile and AWS CLI login."}
            else:
                env["phase"] = "ready" if action == "grade" else "attention"
                env["message"] = str(error) if isinstance(error, InvalidLab) else (
                    "Check your AWS login, IAM permissions and stack status, then retry. No score was issued.")
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if graded:
                draft, report = map(json.dumps, graded)
                db.execute("UPDATE attempt SET submitted=1,draft=? WHERE id=?", (draft, state["attempt"]))
                db.execute("INSERT INTO validation(attempt,revision,draft,report) VALUES(?,?,?,?)",
                           (state["attempt"], state["revision"], draft, report))
            self._write(db, env)
        progress(f"{stack.name}: {env['phase']}.")

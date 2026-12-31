"""Run the bundled BlueDamLab scenarios locally."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from textwrap import indent
from typing import Optional

from attempt_files import archived_attempts, contains_attempt, publish_new_file, saved_settings
from diagrams import access_diagram
from grade_record import make_record, replay_record
from grading import Check, GraderError, build_report, validate_checks
from lab_json import read_json, unique_keys
from plan_input import plan_output
from practice_hints import show_hints
from predictions import continue_report_predictions, prediction_prompts, run_worksheet
from report_html import grade_page, workspace_page
from scenario_runtime import call_scenario, event_changes, event_export, event_renderer, event_rows, load_grader
from scenario_verification import verify_scenario


ROOT = Path(__file__).resolve().parent
VERSION = "0.1.0-alpha"


def discover(*, include_incomplete: bool = False) -> dict[str, Path]:
    catalog = {}
    markers = ("grade.py",)
    if include_incomplete:
        markers += ("starter.json", "cases.json", "README.md", "explanation.md")
    for folder in sorted((ROOT / "scenarios").glob("*/*")):
        if not any((folder / name).is_file() for name in markers):
            continue
        if folder.name in catalog:
            raise ValueError(f"Duplicate scenario ID: {folder.name}")
        catalog[folder.name] = folder
    return catalog


def core_catalog(catalog):
    path = ROOT / "scenarios" / "core.json"
    if not path.exists():
        return catalog
    names = read_json(path)
    if (not isinstance(names, list) or not names
            or any(not isinstance(name, str) or name not in catalog for name in names)
            or len(names) != len(set(names))):
        raise ValueError("List distinct, available exercise IDs in scenarios/core.json.")
    return {name: catalog[name] for name in names}


def scenario_title(brief: Path) -> str:
    with brief.open(encoding="utf-8-sig") as source:
        return source.readline().removeprefix("# ").strip()


def describe_scenarios(catalog: dict[str, Path]) -> list[dict]:
    rows = []
    for scenario, folder in catalog.items():
        brief = folder / "README.md"
        walkthrough = folder / "explanation.md"
        rows.append({
            "scenario": scenario,
            "difficulty": folder.parent.name,
            "title": scenario_title(brief),
            "brief": brief.relative_to(ROOT).as_posix(),
            "walkthrough": walkthrough.relative_to(ROOT).as_posix() if walkthrough.is_file() else None,
        })
    return rows


def new_scenario(scenario_id: str, catalog: dict[str, Path]) -> None:
    if not re.fullmatch(r"[a-z][a-z0-9]*-[0-9]{3}", scenario_id):
        raise ValueError("Use a scenario ID such as billing-001 (lowercase prefix and three digits).")
    destination = ROOT / "scenarios" / "easy" / scenario_id
    if scenario_id in catalog or destination.exists():
        raise ValueError(f"A scenario or folder already exists for {scenario_id}.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".scenario-") as temporary:
        staged = Path(temporary) / scenario_id
        staged.mkdir()
        for name in ("README.md", "starter.json", "explanation.md", "grade.py", "cases.json"):
            shutil.copyfile(ROOT / "templates" / "easy" / name, staged / name)
        staged.rename(destination)
    print(f"Created {destination}")
    print(f"Try python lab.py start {scenario_id}, then adapt the example to your scenario.")


def start(folder: Path, settings: Path, *, custom_workspace: bool = False,
          from_settings: Optional[Path] = None) -> None:
    brief = (folder / "README.md").read_text(encoding="utf-8")
    existing = settings.is_file()
    if from_settings is not None:
        if existing:
            raise ValueError("An active attempt already exists. Archive it first or choose another workspace.")
        if not from_settings.is_file():
            raise ValueError(f"Select an existing settings file: {from_settings}")
        initial = from_settings.read_bytes()
        # Validate the same bytes we publish even if the source is later edited.
        with tempfile.TemporaryDirectory(prefix="cloud-defense-import-") as temporary:
            candidate = Path(temporary) / from_settings.name
            candidate.write_bytes(initial)
            evaluate(folder, candidate)
    else:
        initial = (folder / "starter.json").read_bytes()
    settings.parent.mkdir(parents=True, exist_ok=True)
    if not existing:
        with tempfile.TemporaryDirectory(dir=settings.parent, prefix=".start-") as temporary:
            staged = Path(temporary) / "starter"
            staged.write_bytes(initial)
            try:
                publish_new_file(staged, settings)
            except FileExistsError:
                if not settings.is_file():
                    raise ValueError(f"Expected a settings file at {settings}")
                if from_settings is not None:
                    raise ValueError("Another attempt was started first. Your selected file is still available.")
                existing = True
    if existing:
        print("Resuming your existing attempt.")
    elif from_settings is not None:
        print(f"Started from {from_settings.name}.")
    print(brief.rstrip())
    print(f"\nEdit {settings}")
    if custom_workspace:
        print(f"Use the same --workspace option with grade {folder.name} to check your changes.")
    else:
        print(f"Run python lab.py grade {folder.name} to check your changes.")


def save_attempt(settings: Path) -> None:
    if not settings.is_file():
        raise ValueError(f"No active settings at {settings}. Start {settings.parent.name} in this workspace first.")
    backup = settings.with_name(f"attempt-{uuid.uuid4().hex}.json")
    with tempfile.TemporaryDirectory(dir=settings.parent, prefix=".save-") as temporary:
        staged = Path(temporary) / "snapshot"
        shutil.copyfile(settings, staged)
        publish_new_file(staged, backup)
    print(backup)


def reset(folder: Path, settings: Path) -> None:
    starter = (folder / "starter.json").read_bytes()
    if not settings.is_file():
        raise ValueError(f"Nothing to reset at {settings}. Start {folder.name} in this workspace first.")
    previous = settings.read_bytes()
    if previous == starter:
        print("Your settings already match the starter.")
        return
    backup = settings.parent / f"attempt-{uuid.uuid4().hex}.json"
    with tempfile.TemporaryDirectory(dir=settings.parent, prefix=".reset-") as temporary:
        staged = Path(temporary) / "starter"
        staged.write_bytes(starter)
        # Move the actual attempt. This also preserves an edit made since read_bytes().
        os.replace(settings, backup)
        try:
            publish_new_file(staged, settings)
        except FileExistsError:
            raise ValueError(f"A newer attempt was saved during reset. The earlier attempt is at {backup}.")
        except OSError:
            try:
                publish_new_file(backup, settings)
            except OSError as restore_error:
                raise ValueError(f"Reset interrupted. Your previous attempt is at {backup}.") from restore_error
            raise
    print(f"Previous attempt saved to {backup}")
    print(f"Starter settings restored to {settings}")


def attempt_folders(scenario: str, workspace: Path) -> tuple[Path, Path]:
    root = workspace.resolve()
    active = root / scenario
    archives = root / "archives"
    if active.resolve() != active or archives.resolve() != archives:
        raise ValueError("Use a scenario folder and an archives folder inside this workspace.")
    return active, archives


def archive_attempt(scenario: str, workspace: Path) -> None:
    active, archives = attempt_folders(scenario, workspace)
    if not contains_attempt(active):
        if active.exists():
            raise ValueError(f"No settings or saved attempts found in {active}.")
        print(f"No active attempt for {scenario}.")
        return
    archives.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    destination = archives / f"{scenario}-{stamp}-{uuid.uuid4().hex}"
    try:
        active.rename(destination)
    except FileNotFoundError:
        if active.exists():
            raise
        print(f"No active attempt for {scenario}.")
        return
    print(f"Archived {scenario} to {destination}")


def restore_attempt(scenario: str, workspace: Path, selection: Optional[Path]) -> None:
    active, archives = attempt_folders(scenario, workspace)
    if active.exists():
        raise ValueError(f"The active folder for {scenario} already exists. Archive it before restoring another attempt.")
    candidates = archived_attempts(archives, {scenario}).get(scenario, [])
    if not candidates:
        raise ValueError(f"No archived attempts for {scenario} in this workspace.")
    if selection is not None:
        source = archives / selection if selection == Path(selection.name) else selection.absolute()
        if source not in candidates:
            raise ValueError(f"Select an archived {scenario} folder from {archives}.")
    elif len(candidates) == 1:
        source = candidates[0]
    else:
        choices = "\n".join(f"  {path.name}" for path in candidates)
        raise ValueError(f"Choose an archive with restore {scenario} FOLDER:\n{choices}")
    source.rename(active)
    print(f"Restored {source.name} to {active}")


def load_settings(folder: Path, settings: Path):
    if not settings.exists():
        raise ValueError(f"Settings file missing at {settings}. Start {folder.name} in this workspace first.")
    return read_json(settings)


def preview(folder: Path, settings: Path, *, access: bool = False, events: bool = False,
            compare: bool = False, compare_to: Optional[Path] = None, plan_json: bool = False,
            connection=None, expiration=None) -> int:
    comparing = compare or compare_to is not None
    if comparing and not (access or events):
        raise ValueError("Use --access to compare folder permissions or --events to compare a replay.")
    for values, method, description in ((connection, "trace_connection", "an IPv4 connection trace"),
                                        (expiration, "trace_expiration", "an object expiration trace")):
        if values is not None:
            trace = load_grader(folder).get(method)
            if not callable(trace):
                raise ValueError(f"This exercise does not provide {description}.")
            result = call_scenario(folder, trace, load_settings(folder, settings), *values)
            print(json.dumps(result, indent=2))
            return 0
    if events:
        render, field = event_export(load_grader(folder))
        if render is None:
            raise ValueError("This scenario does not export an audit event log.")
        current = call_scenario(folder, render, load_settings(folder, settings))
        if comparing:
            prior = compare_to if compare_to is not None else folder / "starter.json"
            try:
                earlier = call_scenario(folder, render, read_json(prior))
                changes = event_changes(event_rows(earlier), event_rows(current), field)
            except (OSError, ValueError) as exc:
                raise ValueError(f"Cannot compare with {prior.name}: {exc}") from exc
            for change in changes:
                print(json.dumps(change))
        else:
            print(current, end="")
        return 0
    if access:
        grader = load_grader(folder)
        render = grader.get("access_table")
        if not callable(render):
            raise ValueError("This scenario does not provide an access table.")
        policy = load_settings(folder, settings)
        table = call_scenario(folder, render, policy)
        if comparing:
            difference = grader.get("compare_access")
            if not callable(difference):
                raise ValueError("This scenario does not provide a folder permission comparison.")
            prior = compare_to if compare_to is not None else folder / "starter.json"
            try:
                changes = call_scenario(folder, difference, policy, read_json(prior))
            except (OSError, ValueError) as exc:
                raise ValueError(f"Cannot compare with {prior.name}: {exc}") from exc
            table += f"\n\nChanged permissions compared with {prior.name}\n{changes}"
        print(table)
        return 0
    grader = load_grader(folder)
    module_folder = folder
    if "TERRAFORM_PREVIEW_SCENARIO" in grader:
        renderer = grader["TERRAFORM_PREVIEW_SCENARIO"]
        if not isinstance(renderer, str) or not re.fullmatch(r"[a-z][a-z0-9]*-[0-9]{3}", renderer):
            raise GraderError(f"The Terraform preview for {folder.name} must name a sibling scenario ID.")
        module_folder = folder.parent / renderer
    module = module_folder / "terraform" / "main.tf"
    if not module.is_file():
        if module_folder != folder:
            raise GraderError(f"The shared Terraform preview for {folder.name} is missing from {module_folder.name}.")
        raise ValueError("This scenario does not provide a Terraform policy preview.")
    policy = load_settings(folder, settings)
    # Apply the same scenario input validation as grading before rendering HCL.
    prepare = grader.get("preview_variables")
    if callable(prepare):
        variables = call_scenario(folder, prepare, policy)
    else:
        validate = grader.get("validate")
        if not callable(validate):
            raise ValueError("A Terraform preview requires validate(settings) or preview_variables(settings).")
        call_scenario(folder, validate, policy)
        variables = policy
    output_name = grader.get("TERRAFORM_OUTPUT", "role_policies")
    terraform = shutil.which("terraform")
    if not terraform:
        raise ValueError("Policy preview requires Terraform 1.x, version 1.6 or later.")
    with tempfile.TemporaryDirectory(prefix="cloud-defense-preview-") as temporary:
        working = Path(temporary)
        shutil.copyfile(module, working / "main.tf")
        (working / "settings.tfvars.json").write_text(json.dumps(variables), encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("TF_")}
        env["CHECKPOINT_DISABLE"] = "1"
        def run(*args):
            result = subprocess.run(
                [terraform, *args], cwd=working, env=env,
                capture_output=True, encoding="utf-8", errors="replace",
            )
            if result.returncode != 0:
                raise ValueError(result.stderr.strip() or "Terraform could not render the policy.")
            return result.stdout

        run("plan", "-input=false", "-refresh=false", "-no-color",
            "-out=local.plan", "-var-file=settings.tfvars.json")
        plan = json.loads(run("show", "-json", "local.plan"))
        outputs = plan["planned_values"].get("outputs", {})
        if not isinstance(output_name, str) or output_name not in outputs or "value" not in outputs[output_name]:
            raise GraderError(f"The Terraform preview for {folder.name} must produce a known {output_name!r} output.")
        documents = plan if plan_json else outputs[output_name]["value"]
        print(json.dumps(documents, indent=2, ensure_ascii=False))
    return 0


def read_grading_input(folder, settings, iam_policies, bucket_arn, terraform_plan):
    name = None
    if terraform_plan:
        if iam_policies:
            raise ValueError("Choose either Terraform plan JSON or IAM policy JSON as the input.")
        name = load_grader(folder).get("TERRAFORM_OUTPUT")
        if not isinstance(name, str) or not name:
            raise ValueError(f"{folder.name} does not grade Terraform plan outputs.")
        iam_policies = name == "role_policies"
    if bucket_arn is not None and not iam_policies:
        raise ValueError("--bucket-arn requires --iam-policies or an S3 --plan.")
    if not settings.exists() and settings == folder / "starter.json":
        raise ValueError(f"The starter is missing for {folder.name}.")
    policy = load_settings(folder, settings)
    return (plan_output(policy, name) if name else policy), iam_policies


def evaluate(folder: Path, settings: Path, *, iam_policies: bool = False,
             bucket_arn: Optional[str] = None, terraform_plan: bool = False) -> list[Check]:
    policy, iam_policies = read_grading_input(folder, settings, iam_policies, bucket_arn, terraform_plan)
    # Only the bundled scenario contains executable code. The learner edits JSON.
    grader = load_grader(folder).get("grade_iam" if iam_policies else "grade")
    if not callable(grader):
        if iam_policies:
            raise ValueError("This scenario does not support IAM policy input.")
        raise GraderError(f"The scenario {folder.name} must define grade(settings).")
    options = {} if bucket_arn is None else {"bucket_arn": bucket_arn}
    checks = call_scenario(folder, grader, policy, **options)
    try:
        validate_checks(checks)
    except ValueError as exc:
        raise GraderError(f"The grader for {folder.name} returned invalid results: {exc}") from exc
    return checks


def attempt_statuses(catalog: dict[str, Path], workspace: Path, *, include_checks: bool = False) -> list[dict]:
    rows = []
    for scenario, folder in catalog.items():
        settings = workspace / scenario / "settings.json"
        try:
            if not settings.parent.exists():
                rows.append({"scenario": scenario, "status": "not_started"})
                continue
            report = build_report(scenario, evaluate(folder, settings))
        except (OSError, ValueError) as exc:
            rows.append({"scenario": scenario, "status": "unavailable", "message": str(exc)})
            continue
        state = {"error": "unavailable", "failed": "in_progress", "passed": "passed"}[report["status"]]
        row = {"scenario": scenario, "status": state, "summary": report["summary"]}
        if include_checks:
            row["checks"] = report["checks"]
        rows.append(row)
    try:
        archives = archived_attempts(workspace.resolve() / "archives", catalog)
    except OSError:
        # Progress still describes active attempts when archive metadata is unreadable.
        archives = {}
    for row in rows:
        copies = archives.get(row["scenario"])
        if copies:
            row["archives"] = [path.name for path in copies]
    return rows


def status(catalog: dict[str, Path], workspace: Path, *, as_json: bool = False, as_html: bool = False) -> int:
    rows = attempt_statuses(catalog, workspace, include_checks=as_html)
    if as_json:
        print(json.dumps({"mode": "local", "scenarios": rows}))
    elif as_html:
        briefs = {}
        for scenario, folder in catalog.items():
            try:
                with (folder / "README.md").open(encoding="utf-8-sig") as source:
                    title = source.readline().removeprefix("# ").strip()
                    intro = source.read().strip().split("\n\n", 1)[0]
                briefs[scenario] = (title or scenario, " ".join(intro.splitlines()))
            except (OSError, UnicodeError):
                briefs[scenario] = (scenario, "")
        print(workspace_page(rows, briefs))
    else:
        for row in rows:
            line = f"{row['scenario']} | {row['status'].replace('_', ' ')}"
            if "summary" in row:
                totals = row["summary"]
                line += f" | {totals['passed']}/{totals['total']} checks passed"
            elif "message" in row:
                line += f" | {row['message']}"
            if "archives" in row:
                count = len(row["archives"])
                line += f" | {count} archived attempt{'s' if count != 1 else ''}"
            print(line)
    return 2 if any(row["status"] == "unavailable" for row in rows) else 0


def report_checks(scenario: str, checks: list[Check], as_json: bool,
                  baseline: Optional[list[Check]] = None, *, bucket_arn: Optional[str] = None,
                  comparison_file: Optional[Path] = None, diagram: bool = False,
                  html_title: Optional[str] = None, plan_file: Optional[Path] = None,
                  scenario_folder: Optional[Path] = None) -> int:
    baseline_kind = "saved" if comparison_file is not None else "starter"
    report = build_report(scenario, checks, baseline, baseline_kind=baseline_kind)
    if comparison_file is not None:
        report["baseline_file"] = comparison_file.name
    if bucket_arn is not None:
        report["bucket_arn"] = bucket_arn
    if plan_file is not None:
        report["plan_file"] = plan_file.name
    if as_json:
        print(json.dumps(report))
    elif html_title is not None:
        print(grade_page(report, html_title, folder=scenario_folder))
    elif diagram:
        print(access_diagram(report))
    else:
        totals = report["summary"]
        summary = f"{scenario} | local grade | {totals['passed']}/{totals['total']} passed"
        if totals["unavailable"]:
            summary += f" | {totals['unavailable']} unavailable"
        print(summary)
        if plan_file is not None:
            print(f"  Graded root output from plan: {plan_file.name}")
        if comparison_file is not None:
            print(f"  Compared with: {comparison_file.name}")
        if bucket_arn is not None:
            print(f"  Bucket: {bucket_arn}")
        labels = {"passed": "PASS", "failed": "FAIL", "error": "UNAVAILABLE"}
        for row in report["checks"]:
            observed = row["observed"] if row["observed"] is not None else "unavailable"
            label = labels[row["status"]]
            print(f"[{label}] {row['name']} (expected {row['expected']} / observed {observed})")
            if baseline_kind in row:
                before = row[baseline_kind]
                original = before["observed"] if before["observed"] is not None else "unavailable"
                source = baseline_kind.title()
                print(f"  {source}: {original} [{labels[before['status']]}] -> current: {observed} [{label}]")
                if before["evidence"] and before["evidence"] != row["evidence"]:
                    print(indent(f"{source} evidence: {before['evidence']}", "  "))
            if row["evidence"]:
                print(indent(row["evidence"], "  "))
            if row["hint"]:
                print(f"  {row['hint']}")
    return {"passed": 0, "failed": 1, "error": 2}[report["status"]]


def main(argv=None, *, workspace: Path = ROOT / ".lab") -> int:
    # A classic worksheet export can contain only top-level modules and scenarios.
    has_incidents = (ROOT / "incident" / "catalog.py").is_file()
    if has_incidents:
        from incident.catalog import INCIDENT_IDS as demo_cases, QUICK_START as introduction
    else:
        demo_cases = ()
        introduction = "BlueDamLab | Run python lab.py list to discover classic worksheets."
    if not (sys.argv[1:] if argv is None else argv):
        print(introduction)
        return 0
    parser = argparse.ArgumentParser(description=introduction, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version", version=f"BlueDamLab {VERSION}")
    parser.add_argument("--workspace", type=Path, metavar="DIR",
                        help="Keep active attempts and archives in DIR/.lab")
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="List browser incidents or classic worksheets",
                                  description="List browser incidents. Use --incidents --json for the same list "
                                              "as JSON. Plain --json preserves the classic worksheet format.")
    listing.add_argument("--json", action="store_true", help="Print scenario titles and document paths as JSON")
    demo = commands.add_parser("demo", help="Run an offline demo in a temporary workspace",
                               description="Open the dashboard or start one repeatable incident in a fresh offline workspace. "
                                           "Stop with Ctrl+C to discard demo progress.")
    demo_start = demo.add_mutually_exclusive_group()
    demo_start.add_argument("incident", nargs="?", choices=demo_cases, metavar="INCIDENT",
                            help="Start at the briefing for " + ", ".join(demo_cases) if demo_cases else argparse.SUPPRESS)
    demo_start.add_argument("--check", action="store_true",
                            help="Rehearse all local grading paths in a temporary folder, then exit")
    demo_start.add_argument("--worksheet", action="store_true",
                            help="Compare two equal-scoring repairs per incident and improve the second one")
    demo_start.add_argument("--from-report", type=Path, metavar="FILE",
                            help="Reopen a local JSON grade or the latest graded answers from each incident in a demo ZIP")
    demo_start.add_argument("--from-draft", type=Path, metavar="FILE",
                            help="Continue an ungraded KMS-001 grant plan in a new temporary demo")
    demo_start.add_argument("--from-evidence", type=Path, metavar="FILE",
                            help="Start a fresh KMS-001 challenge from its original evidence JSON")
    demo.add_argument("--port", type=int, default=0, help="Local port (default: choose an available port)")
    browser = commands.add_parser("web", help="Open the BlueDamLab incident dashboard",
                                  description="Choose an incident in the browser or open iam-001, s3-003, trail-001 or kms-001 directly. "
                                              "Practice is offline unless you supply AWS options.")
    browser.add_argument("--aws-console", action="store_true", help="Deploy and grade the selected AWS console lab")
    browser.add_argument("--aws-profile", help="Enable temporary AWS verification using this CLI profile")
    browser.add_argument("--region", help="AWS region for the selected lab")
    classic = browser.add_argument_group("Classic worksheet options")
    classic.add_argument("--classic", action="store_true", help="Use the original settings and worksheet editor")
    acknowledge = commands.add_parser("acknowledge-cleanup", help="Release a stopped check after manual cleanup")
    acknowledge.add_argument("--aws-console", action="store_true", help="Unlock a manually cleaned console lab")
    acknowledge.add_argument("stack", help="Exact stack name after independently confirming deletion")
    if has_incidents:
        reports = commands.add_parser("reports", help="List verified local checks or recover a submitted report")
        from incident.catalog import INCIDENT_IDS
        reports.add_argument("scenario", choices=INCIDENT_IDS)
        reports.add_argument("--attempt", type=int, metavar="N", help="Limit the list to one saved attempt")
        reports.add_argument("--revision", type=int, metavar="N", help="Select a check within that attempt for export")
        reports.add_argument("--output", type=Path, metavar="FILE.json", help="Save the verified check to a new file")
        reports.add_argument("--json", action="store_true", help="Print metadata as JSON without the submitted answers")
    review = commands.add_parser("review", help="Regrade a local incident JSON report or a demo reports ZIP")
    review.add_argument("file", type=Path, help="Local JSON report or original ZIP from Download demo reports")
    checks = review.add_mutually_exclusive_group()
    checks.add_argument("--compare", action="store_true",
                        help="Compare the saved local grade with replay. Exit 3 if the results differ.")
    checks.add_argument("--against", type=Path, metavar="BASELINE",
                        help="Replay two local grades from the same shift and explain point changes.")
    review.add_argument("--json", action="store_true", help="Print the recalculated score and decisions")
    browser.add_argument("scenario", nargs="?", help="Open directly to an exercise")
    browser.add_argument("--port", type=int, default=0, help="Local port (default: choose an available port)")
    classic.add_argument("--edit-workspace", action="store_true", help="Allow the browser to save attempts in the selected workspace")
    classic.add_argument("--predict-first", action="store_true", help="Open the selected exercise at its prediction worksheet")
    progress = commands.add_parser("status", help="Show saved progress without starting a lab",
                                   description="Inspect saved local attempts. Use --incidents with --json or --html "
                                               "for the browser dashboard. Without it, those formats cover classic worksheets.")
    classic.add_argument("--all", action="store_true", help="Include exercises outside the core course")
    incident_help = ("Only dashboard incidents (" + ", ".join(case.upper() for case in demo_cases) + ")"
                     if demo_cases else "Dashboard incidents require the complete BlueDamLab source folder")
    for target in (listing, progress):
        scope = target.add_mutually_exclusive_group()
        scope.add_argument("--incidents", action="store_true", help=incident_help)
        scope.add_argument("--classic", action="store_true", help="Only the core classic worksheets")
        scope.add_argument("--all", action="store_true", help="List all classic worksheets")
    progress_format = progress.add_mutually_exclusive_group()
    progress_format.add_argument("--json", action="store_true", help="Print progress and check counts as JSON")
    progress_format.add_argument("--html", action="store_true", help="Print an offline workspace report with check evidence")
    commands.add_parser("new", help="Create an Easy scenario from the author template").add_argument("scenario")
    verifying = commands.add_parser("verify", help="Check scenario materials, starter settings and declared examples")
    verifying.add_argument("scenario", nargs="?", help="Scenario ID. Omit it to verify the entire catalog.")
    starting = commands.add_parser("start", help="Start or resume a scenario")
    starting.add_argument("scenario")
    starting.add_argument("--settings", type=Path, metavar="FILE", help="Start a new attempt from saved settings")
    commands.add_parser("save", help="Save a copy of your active settings and print its path").add_argument("scenario")
    history = commands.add_parser("history", help="List saved settings for an active exercise")
    history.add_argument("scenario")
    history.add_argument("--archives", action="store_true", help="Also list settings and backups from archived attempts")
    history.add_argument("--json", action="store_true", help="List saved files and modification times as JSON")
    commands.add_parser("reset", help="Back up your attempt and restore the starter").add_argument("scenario")
    commands.add_parser("archive", help="Keep the attempt folder and clear its active status").add_argument("scenario")
    restoring = commands.add_parser("restore", help="Move an archived attempt back to its active folder")
    restoring.add_argument("scenario")
    restoring.add_argument("archive_folder", type=Path, nargs="?", metavar="FOLDER",
                           help="Archive folder name or path when there is more than one attempt")
    commands.add_parser("explain", help="Read the scenario walkthrough").add_argument("scenario")
    hints = commands.add_parser("hint", help="Show a hint for each unmet requirement")
    hints.add_argument("scenario")
    hints.add_argument("--step", type=int, choices=(1, 2), default=1, help="Show the first or second prompt")
    hints.add_argument("--settings", type=Path, metavar="FILE", help="Use a separate settings file")
    predicting = commands.add_parser("predict", help="Print a prediction worksheet or compare your answers")
    predicting.add_argument("scenario")
    worksheet_input = predicting.add_mutually_exclusive_group()
    worksheet_input.add_argument("--from-worksheet", type=Path, metavar="FILE",
                                 help="Carry an s3-001 policy and its answers into an s3-002 worksheet")
    worksheet_input.add_argument("--answers", type=Path, metavar="FILE", help="Compare a completed worksheet")
    predicting.add_argument("--settings", type=Path, metavar="FILE", help="Use this policy to create or compare the worksheet")
    predicting.add_argument("--json", action="store_true", help="Print the comparison as JSON")
    predicting.add_argument("--retry-missed", action="store_true",
                            help="Print a worksheet with only missed predictions cleared")
    previewing = commands.add_parser("preview", help="Inspect access, audit events or IAM policies")
    previewing.add_argument("scenario")
    preview_format = previewing.add_mutually_exclusive_group()
    preview_format.add_argument("--access", action="store_true", help="Show the local access table")
    preview_format.add_argument("--events", action="store_true", help="Export the locally collected audit events as JSON Lines")
    preview_format.add_argument("--connection", nargs=2, metavar=("IPV4", "PORT"),
                                help="Explain whether the local inbound rules permit one IPv4/TCP connection")
    preview_format.add_argument("--expiration", nargs=2, metavar=("KEY", "POLICY_DAY"),
                                help="Trace an object key through enabled expiration schedules")
    preview_format.add_argument("--plan-json", action="store_true", help="Print the complete local Terraform preview plan")
    previewing.add_argument("--settings", type=Path, metavar="FILE", help="Preview a saved settings file")
    preview_comparison = previewing.add_mutually_exclusive_group()
    preview_comparison.add_argument("--compare", action="store_true", help="Compare access or event evidence with the starter")
    preview_comparison.add_argument("--compare-to", type=Path, metavar="FILE", help="Compare access or event evidence with saved settings")
    grading = commands.add_parser("grade", help="Grade your settings")
    recording = commands.add_parser("record", help="Print settings and their script grade together as JSON")
    replaying = commands.add_parser("replay", help="Regrade a saved record using the installed exercise")
    replaying.add_argument("file", type=Path, metavar="FILE")
    replaying.add_argument("--json", action="store_true", help="Print the fresh grade and comparison as JSON")
    for command in (grading, recording):
        command.add_argument("scenario")
        inputs = command.add_mutually_exclusive_group()
        inputs.add_argument("--settings", type=Path, metavar="FILE", help="Grade a saved settings file")
        inputs.add_argument("--iam-policies", type=Path, metavar="FILE", help="Grade edited S3 policy preview JSON")
        inputs.add_argument("--plan", type=Path, metavar="FILE", help="Grade the exercise's known root output in a Terraform plan JSON file")
        command.add_argument("--bucket-arn", metavar="ARN", help="Expected S3 bucket when grading IAM policy JSON")
    output = grading.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="Print results as JSON")
    output.add_argument("--diagram", action="store_true", help="Print access checks as a Mermaid Markdown diagram")
    output.add_argument("--html", action="store_true", help="Print an offline HTML grade report")
    comparison = grading.add_mutually_exclusive_group()
    comparison.add_argument("--compare", action="store_true", help="Compare your results with the starter")
    comparison.add_argument("--compare-to", type=Path, metavar="FILE", help="Compare with a saved file in the same format")
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            if args.workspace is not None:
                raise ValueError("Demo practice always uses a temporary folder. Omit --workspace or use web.")
            if args.check:
                from incident.rehearsal import check_demo
                return check_demo(args.port)
            from incident.server import serve_demo
            return serve_demo(args.port, incident=args.incident, report=args.from_report, worksheet=args.worksheet,
                              evidence=args.from_evidence, draft=args.from_draft)
        if args.workspace is not None:
            workspace = args.workspace.expanduser().resolve() / ".lab"
        catalog = discover(include_incomplete=args.command == "verify")
        if args.command in ("list", "status"):
            # Keep machine output stable for existing classic worksheet scripts.
            html = getattr(args, "html", False)
            # A stand-alone worksheet project can have no browser entry point.
            if args.incidents and not has_incidents:
                raise ValueError("Browser incidents require the complete BlueDamLab source folder.")
            browser_default = has_incidents and "iam-001" in catalog
            if args.incidents or (browser_default and not (args.all or args.classic or args.json or html)):
                from incident.catalog import display
                browser_code = display(workspace if args.command == "status" else None,
                                       as_json=args.json, as_html=html, custom_workspace=args.workspace is not None)
                if not args.incidents:
                    print("Use --classic for the core worksheet or --all for all classic worksheets.")
                return browser_code
        if args.command in ("list", "status", "web") and not args.all:
            core = core_catalog(catalog)
            if args.command != "web" or not args.scenario or args.scenario in core:
                catalog = core
        if args.command == "acknowledge-cleanup":
            from incident.store import Workspace
            if args.aws_console:
                from incident.console import ConsoleWorkspace
                ConsoleWorkspace(workspace, None).acknowledge_cleanup(args.stack)
            else:
                Workspace(workspace).acknowledge_cleanup(args.stack)
            print("Local reservation released. This command made no AWS calls.")
            return 0
        if args.command == "reports":
            from incident.reports import reports as saved_reports
            return saved_reports(workspace, args)
        if args.command == "review":
            from incident.review import compare_grade, read_report, recalculate, summary as review_summary
            if args.file.suffix.lower() == ".zip" or (args.against and args.against.suffix.lower() == ".zip"):
                if args.against is not None:
                    raise ValueError("Use --against with two JSON reports. Review a demo ZIP on its own.")
                from incident.demo_review import bundle_summary, read_bundle
                result = read_bundle(args.file)
                print(json.dumps(result) if args.json else "\n".join(bundle_summary(result)))
                if result["status"] == "mismatch":
                    return 3
                return 0 if result["passed"] else 1
            record = read_report(args.file)
            if args.against is not None:
                from incident.review import pair_review, pair_summary
                pair = pair_review(read_report(args.against), record)
                print(json.dumps(pair) if args.json else "\n".join(pair_summary(pair)))
                if pair["status"] == "mismatch":
                    return 3
                return 0 if pair["passed"] else 1
            result = recalculate(record)
            if args.compare:
                result["comparison"] = compare_grade(record, result)
            if args.json:
                print(json.dumps(result))
            else:
                print("\n".join(review_summary(record["scenario"], result)))
            if args.compare and not result["comparison"]["matches"]:
                return 3
            return 0 if result["passed"] else 1
        if args.command == "web":
            if args.scenario == "kms-001":
                if args.aws_console or args.aws_profile is not None or args.region is not None:
                    raise ValueError("KMS-001 is local only. Omit AWS options.")
                if args.classic or args.all or args.predict_first or args.edit_workspace:
                    raise ValueError("KMS-001 uses the incident workspace. Use web kms-001.")
                from incident.server import serve
                return serve(workspace, args.port, kms=True)
            if args.scenario == "trail-001" and not (args.classic or args.all or args.edit_workspace or args.predict_first):
                if args.aws_console or args.aws_profile is not None or args.region is not None:
                    raise ValueError("TRAIL-001 is local only. Omit AWS options.")
                from incident.server import serve
                return serve(workspace, args.port, audit=True)
            if args.scenario == "s3-003":
                from incident.server import serve
                if args.classic or args.all or args.predict_first or args.edit_workspace:
                    raise ValueError("S3-003 uses the incident workspace. Use web s3-003.")
                if args.aws_console or args.aws_profile is not None or args.region is not None:
                    if not (args.aws_console and args.aws_profile and args.region):
                        raise ValueError("Use web s3-003 --aws-console --aws-profile PROFILE --region REGION.")
                    return serve(workspace, args.port, recovery=True, recovery_aws=(args.aws_profile, args.region))
                return serve(workspace, args.port, recovery=True)
            incident_mode = (args.scenario in (None, "iam-001") and "iam-001" in catalog
                             and not (args.all or args.classic or args.predict_first or args.edit_workspace))
            if args.aws_console or args.aws_profile is not None or args.region is not None:
                if not incident_mode or not args.aws_profile or not args.region:
                    raise ValueError("Use web --aws-profile PROFILE --region REGION with IAM-001 only.")
                from incident.server import serve
                if args.aws_console:
                    return serve(workspace, args.port, aws=(args.aws_profile, args.region), console=True)
                return serve(workspace, args.port, aws=(args.aws_profile, args.region))
            if incident_mode:
                from incident.server import serve
                return serve(workspace, args.port, iam=args.scenario == "iam-001")
            from practice_web import serve
            return serve(catalog, workspace, evaluate, scenario=args.scenario, port=args.port,
                         progress=attempt_statuses, edit_workspace=args.edit_workspace, predict_first=args.predict_first)
        if args.command == "new":
            new_scenario(args.scenario, catalog)
            return 0
        if args.command == "list":
            rows = describe_scenarios(catalog)
            if args.json:
                print(json.dumps({"mode": "local", "scenarios": rows}))
            else:
                for row in rows:
                    print(f"{row['difficulty'].title()} | {row['scenario']} | {row['title']}")
            return 0
        if args.command == "status":
            return status(catalog, workspace, as_json=args.json, as_html=args.html)
        if args.command == "replay":
            result = replay_record(read_json(args.file), catalog, evaluate)
            matched = result["settings_match"] and result["grade_matches"]
            if args.json:
                print(json.dumps(result))
            else:
                summary = result["grade"]["summary"]
                print(f"{result['scenario']} | {'Reproduced' if matched else 'Record differs'} | "
                      f"{summary['passed']}/{summary['total']} passed, {summary['unavailable']} unavailable")
                if not result["settings_match"]:
                    print("Settings differ from the recorded checksum.")
                if not result["grade_matches"]:
                    print("The recorded report differs from the fresh grade.")
                for name in result["changed_checks"]:
                    print(f"  Changed check: {name}")
            return 0 if matched else 1
        if args.command == "verify":
            if args.scenario and args.scenario not in catalog:
                raise ValueError(f"Unknown scenario: {args.scenario}")
            selected = [args.scenario] if args.scenario else catalog
            if not selected:
                raise ValueError("No scenarios found to verify.")
            failed = False
            for scenario in selected:
                try:
                    checks, examples = verify_scenario(catalog[scenario], evaluate)
                    print(f"[PASS] {scenario} | {checks} starter checks | {examples} declared examples")
                except Exception as exc:
                    # Report author-code errors for this scenario and continue checking its neighbors.
                    print(f"[FAIL] {scenario} | {type(exc).__name__}: {exc}")
                    failed = True
            return 1 if failed else 0
        if args.scenario not in catalog:
            raise ValueError(f"Unknown scenario: {args.scenario}")
        folder = catalog[args.scenario]
        if args.command == "explain":
            notes = folder / "explanation.md"
            if not notes.is_file():
                raise ValueError("This scenario has no walkthrough.")
            print(notes.read_text(encoding="utf-8").rstrip())
            return 0
        settings = workspace / folder.name / "settings.json"
        if args.command == "history":
            entries = saved_settings(workspace, folder.name, include_archives=args.archives)
            if args.json:
                print(json.dumps({"scenario": folder.name, "snapshots": [
                    {"file": item.path.name, "path": str(item.path), "modified_utc": item.modified_utc, "bytes": item.size,
                     **({"archive": item.archive} if item.archive else {})}
                    for item in entries]}))
            elif entries:
                print("File modified (UTC) | Bytes | Saved settings")
                for item in entries:
                    print(f"{item.modified_utc} | {item.size} | {item.path}")
            else:
                print("No saved settings for this exercise in the active workspace.")
            return 0
        if args.command == "start":
            start(folder, settings, custom_workspace=args.workspace is not None, from_settings=args.settings)
            return 0
        source = getattr(args, "settings", None) or getattr(args, "iam_policies", None) or getattr(args, "plan", None)
        if source is not None:
            settings = source
            if not settings.is_file():
                raise ValueError(f"Select an existing settings file: {settings}")
        if args.command == "hint":
            checks = evaluate(folder, settings)
            return show_hints(folder, build_report(folder.name, checks), args.step)
        if args.command == "predict":
            if args.from_worksheet:
                if folder.name != "s3-002" or "s3-001" not in catalog or args.settings or args.retry_missed:
                    raise ValueError("Use predict s3-002 --from-worksheet FILE to carry the original policy and answers.")
                sheet = continue_report_predictions(prediction_prompts(catalog["s3-001"]), prediction_prompts(folder),
                                                    read_json(args.from_worksheet))
                print(json.dumps(sheet, indent=2))
                return 0
            return run_worksheet(folder, settings, args.answers, args.json, evaluate,
                                 override=args.settings is not None, retry=args.retry_missed)
        if args.command == "record":
            value, native_iam = read_grading_input(folder, settings, args.iam_policies is not None,
                                                   args.bucket_arn, args.plan is not None)
            record = make_record(folder, value, evaluate, iam_policies=native_iam, bucket_arn=args.bucket_arn)
            print(json.dumps(record, indent=2))
            return 0
        if args.command == "preview":
            return preview(folder, settings, access=args.access, events=args.events,
                           compare=args.compare, compare_to=args.compare_to, plan_json=args.plan_json,
                           connection=args.connection, expiration=args.expiration)
        if args.command == "save":
            save_attempt(settings)
            return 0
        if args.command == "reset":
            reset(folder, settings)
            return 0
        if args.command == "archive":
            archive_attempt(folder.name, workspace)
            return 0
        if args.command == "restore":
            restore_attempt(folder.name, workspace, args.archive_folder)
            return 0
        input_options = {"iam_policies": args.iam_policies is not None, "bucket_arn": args.bucket_arn,
                         "terraform_plan": args.plan is not None}
        checks = evaluate(folder, settings, **input_options)
        baseline = None
        if args.compare:
            baseline = evaluate(folder, folder / "starter.json")
        elif args.compare_to is not None:
            try:
                if not args.compare_to.is_file():
                    raise ValueError("Select an existing comparison file.")
                baseline = evaluate(folder, args.compare_to, **input_options)
            except (OSError, ValueError) as exc:
                raise ValueError(f"Cannot compare with {args.compare_to.name}: {exc}") from exc
        return report_checks(folder.name, checks, args.json, baseline, bucket_arn=args.bucket_arn,
                             comparison_file=args.compare_to, diagram=args.diagram,
                             html_title=scenario_title(folder / "README.md") if args.html else None,
                             plan_file=args.plan, scenario_folder=folder)
    except (OSError, ValueError) as exc:
        if getattr(args, "json", False) or getattr(args, "html", False):
            error = {"mode": "local", "status": "error", "message": str(exc)}
            if args.command == "grade":
                error["scenario"] = args.scenario
            if getattr(args, "html", False):
                page = (grade_page(error, "Grading report") if args.command == "grade"
                        else workspace_page([], {}, error=str(exc)))
                print(page)
            else:
                print(json.dumps(error))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    # Captured output uses UTF-8. Escape characters a terminal cannot display.
    for stream in (sys.stdout, sys.stderr):
        encoding = stream.encoding if stream.isatty() else "utf-8"
        stream.reconfigure(encoding=encoding, errors="backslashreplace")
    # Windows PowerShell can decode redirected UTF-8 bytes using the legacy
    # console code page before writing the file. Let the browser resolve
    # non-ASCII text in HTML instead. JSON and terminal output stay unchanged.
    if "--html" in sys.argv[1:] and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="ascii", errors="xmlcharrefreplace")
    sys.exit(main())

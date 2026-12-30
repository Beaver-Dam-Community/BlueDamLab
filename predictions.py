"""Compare a learner's forecast with measured observations without changing the policy grade."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from grading import GraderError, build_report
from lab_json import read_json


def prediction_prompts(folder):
    path = folder / "prediction-prompts.json"
    if not path.exists():
        return {}
    prompts = read_json(path)
    if not isinstance(prompts, dict) or not prompts:
        raise ValueError("Map check names to questions in prediction-prompts.json.")
    for name, prompt in prompts.items():
        if not name.strip() or not isinstance(prompt, dict) or set(prompt) != {"question", "choices"}:
            raise ValueError("Give each prediction a check name, question and choices.")
        question, choices = prompt["question"], prompt["choices"]
        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"Provide a prediction question for {name!r}.")
        if (not isinstance(choices, list) or len(choices) < 2
                or not all(isinstance(c, str) and c.strip() for c in choices) or len(set(choices)) != len(choices)):
            raise ValueError(f"Give {name!r} at least two distinct text choices.")
    return prompts


def verify_predictions(prompts, checks):
    by_name = {check.name: check for check in checks}
    for name, prompt in prompts.items():
        if name not in by_name:
            raise ValueError(f"Unknown prediction check {name!r}.")
        check = by_name[name]
        for value in (check.expected, check.observed):
            if value is not None and value not in prompt["choices"]:
                raise ValueError(f"Include {value!r} among the prediction choices for {name!r}.")


def validate_answers(prompts, answers):
    if not isinstance(answers, dict) or answers.keys() - prompts.keys():
        raise ValueError("Use the answers for the listed prediction questions.")
    missing = [name for name in prompts if answers.get(name) is None]
    if missing:
        raise ValueError("Choose one outcome for every prediction question. "
                         f"Still unanswered ({len(missing)} of {len(prompts)}): {', '.join(missing)}.")
    for name, value in answers.items():
        if value not in prompts[name]["choices"]:
            raise ValueError(f"Choose one of the listed outcomes for {name!r}.")


def compare_predictions(prompts, answers, report):
    validate_answers(prompts, answers)
    checks = {row["name"]: row for row in report["checks"]}
    rows = []
    for name, prompt in prompts.items():
        check = checks.get(name)
        if check is None:
            raise GraderError(f"The grader no longer produces the prediction check {name!r}.")
        observed = check["observed"]
        if observed is not None and observed not in prompt["choices"]:
            raise GraderError(f"The worksheet needs a choice for the measured outcome {observed!r} of {name!r}.")
        matched = None if observed is None else answers[name] == observed
        rows.append({"check": name, "predicted": answers[name], "observed": observed, "required": check["expected"],
                     "matched": matched, "evidence": check["evidence"]})
    return {"scenario": report["scenario"], "policy": report["summary"],
            "matched": sum(row["matched"] is True for row in rows),
            "measured": sum(row["matched"] is not None for row in rows), "predictions": rows}


def compare_draft(folder, draft, prompts, answers, evaluate):
    validate_answers(prompts, answers)
    with TemporaryDirectory(prefix="cloud-defense-predict-") as directory:
        path = Path(directory) / "settings.json"
        path.write_text(draft, encoding="utf-8")
        return compare_predictions(prompts, answers, build_report(folder.name, evaluate(folder, path)))


def draft_answers(prompts, answers):
    if not isinstance(answers, dict) or answers.keys() - prompts.keys():
        raise ValueError("Use answers belonging to this exercise's prediction questions.")
    for name, value in answers.items():
        if value is not None and value not in prompts[name]["choices"]:
            raise ValueError(f"Choose a listed outcome or leave {name!r} blank.")
    return {name: answers.get(name) for name in prompts}


def worksheet_document(scenario, settings, prompts, answers=None, *, partial=False):
    if answers is None or partial:
        answers = draft_answers(prompts, {} if answers is None else answers)
    else:
        validate_answers(prompts, answers)
    return {"scenario": scenario, "settings": settings, "questions": prompts, "answers": answers}


def continue_report_predictions(source_prompts, target_prompts, sheet):
    if not source_prompts or not target_prompts:
        raise ValueError("Install both reports exercises to continue this worksheet.")
    if not isinstance(sheet, dict) or sheet.get("scenario") != "s3-001" or "settings" not in sheet:
        raise ValueError("Choose an s3-001 worksheet that includes its policy settings.")
    source_answers = draft_answers(source_prompts, sheet.get("answers"))
    carried = {name: value for name, value in source_answers.items()
               if name in target_prompts and value in target_prompts[name]["choices"]}
    return worksheet_document("s3-002", sheet["settings"], target_prompts, carried, partial=True)


def prediction_accuracy(result):
    if result["measured"] == 0:
        return "No measured outcomes were available for comparison."
    return f'{result["matched"]} of {result["measured"]} measured predictions matched.'


def missed_predictions(result):
    return {row["check"] for row in result["predictions"] if row["matched"] is False}


def run_worksheet(folder, settings, answers_file, json_output, evaluate, *, override=False, retry=False):
    prompts = prediction_prompts(folder)
    if not prompts:
        raise ValueError("This exercise has no prediction worksheet.")
    if not override and not settings.parent.exists():
        settings = folder / "starter.json"
    if answers_file is None:
        if retry:
            raise ValueError("Supply a completed worksheet with --answers to retry missed predictions.")
        print(json.dumps(worksheet_document(folder.name, read_json(settings), prompts), indent=2))
        return 0
    sheet = read_json(answers_file)
    if not isinstance(sheet, dict) or sheet.get("scenario") != folder.name:
        raise ValueError(f"Use a prediction worksheet for {folder.name}.")
    answers = sheet.get("answers")
    embedded = not override and "settings" in sheet
    policy = sheet["settings"] if embedded else read_json(settings)
    result = compare_draft(folder, json.dumps(policy), prompts, answers, evaluate)
    result["settings_source"] = "worksheet" if embedded else settings.name
    if retry:
        document = worksheet_document(folder.name, policy, prompts, answers.copy())
        if embedded and "sample" in sheet:
            document["sample"] = sheet["sample"]
        for name in missed_predictions(result):
            document["answers"][name] = None
        print(json.dumps(document, indent=2))
        if result["policy"]["unavailable"]:
            print("Some policy evidence was unavailable. Unmeasured answers were kept. "
                  "Run the comparison again to inspect the diagnostics.", file=sys.stderr)
    elif json_output:
        print(json.dumps(result, indent=2))
    else:
        policy = result["policy"]
        print(f'Settings used: {result["settings_source"]}')
        print(prediction_accuracy(result))
        print(f'Policy grade: {policy["passed"]} of {policy["total"]} requirements passed.')
        for row in result["predictions"]:
            observed = row["observed"] if row["observed"] is not None else "unavailable"
            print(f'{row["check"]}: predicted {row["predicted"]}, observed {observed}, required {row["required"]}')
            print(f'  {row["evidence"]}')
    return 2 if result["policy"]["unavailable"] else 0

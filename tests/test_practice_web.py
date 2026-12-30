import io
import json
import re
import shutil
import socket
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from html import unescape
from http.client import HTTPResponse
from pathlib import Path
from threading import Barrier
from urllib.parse import urlencode
from unittest.mock import patch

import lab
from event_review import event_section
from grading import GraderError
from practice_guide import guide_html, material_links
from practice_web import MAX_FORM_BYTES, exercise_brief, exercise_page, index_page, make_server, start_draft
from record_web import RECORD_FORM_BYTES
from scenario_runtime import event_rows


class BrowserPracticeTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name) / ".lab"
        self.catalog = lab.discover()
        self.server = make_server(self.catalog, self.workspace, lab.evaluate, progress=lab.attempt_statuses)
        self.addCleanup(self.server.server_close)
        self.host = f"127.0.0.1:{self.server.server_port}"

    def request(self, path, *, body=None, method=None, host=None, extra=(), mime="application/x-www-form-urlencoded"):
        method = method or ("POST" if body is not None else "GET")
        headers = [f"{method} {path} HTTP/1.0", f"Host: {host or self.host}", *extra]
        if body is not None:
            headers.extend([f"Content-Type: {mime}", f"Content-Length: {len(body)}"])
        wire = ("\r\n".join(headers) + "\r\n\r\n").encode() + (body or b"")
        # Exercise the real HTTP handler without needing a network connection.
        client, handler = socket.socketpair()
        def handle_request():
            with handler:
                self.server.RequestHandlerClass(handler, ("127.0.0.1", 1), self.server)

        with ThreadPoolExecutor(max_workers=1) as worker, client:
            client.settimeout(10)
            handler.settimeout(10)
            serving = worker.submit(handle_request)
            client.sendall(wire)
            client.shutdown(socket.SHUT_WR)
            response = HTTPResponse(client)
            response.begin()
            body = response.read().decode("utf-8")
            serving.result()
            return response.status, response.headers, body

    def token(self, scenario="s3-001"):
        status, _, page = self.request("/practice/" + scenario)
        self.assertEqual(status, 200)
        return re.search(r'name="token" value="([^"]+)"', page)[1]

    def form(self, token, settings, action="grade"):
        return urlencode({"token": token, "settings": settings, "action": action}).encode()



    def test_trace_uses_the_current_draft_and_preserves_a_worksheet_opened_from_it(self):
        folder = self.catalog["retention-001"]
        route = "/practice/retention-001"
        settings = json.loads((folder / "review-cleanup.json").read_bytes())
        fields = {"token": self.token(folder.name), "action": "trace", "settings": json.dumps(settings),
                  "object-key": "evidence/review/<field>.json", "policy-day": "2"}
        status, _, page = self.request(route, body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertIn("Object eligible", page)
        self.assertIn("evidence/review/&lt;field&gt;.json", page)
        self.assertIn("First eligible on policy day 2", page)
        fields["policy-day"] = "-1"
        self.assertIn("nonnegative whole policy day", self.request(route, body=urlencode(fields).encode())[2])
        fields["action"] = "open-prediction"
        status, _, sheet = self.request(route + "/predict", body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertNotIn("Policy grade:", sheet)
        self.assertIn(json.dumps(settings), unescape(sheet))
        fields["action"] = "download"
        status, _, download = self.request(route, body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(download), settings)
        self.assertFalse(self.workspace.exists())

    def test_expiration_schedule_form_keeps_an_invalid_edit_and_repairs_a_sample(self):
        route = "/practice/retention-001/samples/receipt-backlog.json"
        folder = self.catalog["retention-001"]
        draft = (folder / "receipt-backlog.json").read_text(encoding="utf-8")
        token = self.token(folder.name)
        status, _, page = self.request(route, body=self.form(token, draft, "edit-rules"))
        self.assertEqual(status, 200)
        self.assertIn("Edit expiration schedules", page)
        fields = {"token": token, "action": "apply-rules", "settings": draft,
                  "0-prefix": "exports/tmp/", "0-days": "7", "0-enabled": "yes",
                  "1-prefix": "receipts/", "1-days": "late", "1-enabled": "yes",
                  "new-name": "", "new-prefix": "", "new-days": "", "new-enabled": "yes"}
        status, _, page = self.request(route, body=urlencode(fields).encode())
        self.assertEqual(status, 422)
        self.assertIn("positive whole number", page)
        self.assertIn('role="alert" id="results" tabindex="-1"', page)
        self.assertIn('name="1-prefix" value="receipts/"', page)
        self.assertIn('name="1-days" value="late"', page)
        fields["1-days"] = "30"
        status, _, page = self.request(route, body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertIn("6 of 6 checks passed", page)
        self.assertIn("Compared with receipt-backlog.json", page)
        self.assertFalse(self.workspace.exists())

    def test_editor_can_grade_and_download_without_writing_a_learner_attempt(self):
        path = "/practice/s3-001"
        folder = self.catalog["s3-001"]
        case = json.loads((folder / "cases.json").read_bytes())["Staff can read only notices"]
        draft = json.dumps(case["settings"], indent=2)
        token = self.token()
        status, headers, page = self.request(path, body=self.form(token, draft))
        self.assertEqual(status, 200)
        self.assertIn("3 of 3 checks passed", page)
        self.assertIn("Compared with starter settings", page)
        self.assertIn("Showing your submitted draft", page)
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        status, headers, result = self.request(path, body=self.form(token, draft, "download"))
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Disposition"].endswith("s3-001-settings.json"))
        self.assertEqual(result, draft)
        self.assertFalse(self.workspace.exists())

    def test_reports_handoff_copies_the_unsaved_policy_into_a_separate_draft(self):
        reports = "/practice/s3-001"
        follow_up = "/practice/s3-002"
        token = self.token()
        solved = (self.catalog["s3-002"] / "starter.json").read_text(encoding="utf-8")
        self.assertIn(f'formaction="{follow_up}" formtarget="_blank"', self.request(reports)[2])
        status, _, page = self.request(follow_up, body=self.form(token, solved, "from-reports"))
        self.assertEqual(status, 200)
        self.assertIn("Draft copied from the reports exercise", page)
        self.assertIn("4 of 5 checks passed", page)
        self.assertIn(solved, unescape(page))
        self.assertEqual(self.request(reports, body=self.form(token, solved, "from-reports"))[0], 400)
        self.assertFalse(self.workspace.exists())

    def test_prediction_worksheet_preserves_draft_and_only_reveals_results_after_submission(self):
        folder = self.catalog["s3-002"]
        route = "/practice/s3-002/predict"
        page = self.request(route)[2]
        self.assertIn("Policy for this run", page)
        self.assertIn(f'action="{route}#prediction-results"', page)
        self.assertNotIn("Policy grade:", page)
        token = self.token()
        draft = (folder / "starter.json").read_text(encoding="utf-8") + "\n  "
        fields = {"token": token, "settings": draft, "action": "from-reports-prediction", "snapshot": "old"}
        status, _, page = self.request(route, body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertNotIn("Prediction results", page)
        self.assertIn(draft, unescape(page))
        fields.pop("snapshot")
        fields["action"] = "check-predictions"
        checks = lab.evaluate(folder, folder / "starter.json")
        fields["answer-" + checks[0].name] = checks[0].observed
        status, _, page = self.request(route, body=urlencode(fields).encode())
        self.assertEqual(status, 422)
        self.assertIn('value="deny" checked', page)
        self.assertIn('id="prediction-results" tabindex="-1" role="alert"', page)
        self.assertNotIn("Policy grade:", page)
        fields.update({"answer-" + c.name: c.observed for c in checks})
        status, _, page = self.request(route, body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertIn("5 of 5 measured predictions matched", page)
        self.assertIn("4 of 5 requirements passed", page)
        self.assertIn('<h2 id="prediction-results" tabindex="-1">Prediction results</h2>', page)
        self.assertIn('<details class="guide"><summary>Policy for this run', page)
        self.assertIn(draft, unescape(page))
        self.assertNotIn("Check predictions</button>", page)
        self.assertIn("Download completed worksheet", page)
        fields["action"] = "download-predictions"
        status, headers, document = self.request(route, body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Disposition"].endswith("s3-002-worksheet.json"))
        sheet = json.loads(document)
        self.assertEqual(sheet["settings"], json.loads(draft))
        self.assertEqual(sheet["answers"], {c.name: c.observed for c in checks})
        self.assertNotIn("observed", sheet)
        self.assertFalse(self.workspace.exists())


    def test_weeknight_handoff_keeps_the_learners_guesses_without_revealing_new_results(self):
        first, second = self.catalog["s3-001"], self.catalog["s3-002"]
        draft = (first / "starter.json").read_text(encoding="utf-8")
        token = self.token(first.name)
        guesses = {c.name: "deny" for c in lab.evaluate(first, first / "starter.json")}
        fields = {"token": token, "settings": draft, "action": "check-predictions",
                  **{"answer-" + name: value for name, value in guesses.items()}}
        status, _, result = self.request("/practice/s3-001/predict", body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertIn("Continue predictions in the nightly exercise", result)
        self.assertIn('action="/practice/s3-001/predict" rel="noopener"', result)
        fields["action"] = "carry-report-predictions"
        encoded = urlencode(fields).encode()
        status, _, page = self.request("/practice/s3-002/predict", body=encoded)
        self.assertEqual(status, 200)
        self.assertIn("Carried 3 of 5 predictions", page)
        self.assertIn('href="#question-4"', page)
        self.assertNotIn("Policy grade:", page)
        self.assertEqual(page.count('value="deny" checked'), 3)
        self.assertIn("Batch", page)
        self.assertIn(draft.strip(), unescape(page))
        self.assertEqual(self.request("/practice/s3-001/predict", body=encoded)[0], 400)
        self.assertEqual(self.request("/practice/s3-002/samples/tuesday-handover.json/predict", body=encoded)[0], 400)
        self.assertFalse(self.workspace.exists())

    def test_prediction_form_uses_same_origin_token_and_declared_exercise(self):
        route = "/practice/s3-002/predict"
        data = self.form(self.token(), '{"example":"</textarea><script>test</script>"}', "open-prediction")
        status, _, page = self.request(route, body=data)
        self.assertEqual(status, 200)
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("<script>", page)
        self.assertEqual(self.request(route, body=data, extra=("Origin: https://invalid.example",))[0], 403)
        self.assertEqual(self.request(route, body=self.form("wrong", "{}", "open-prediction"))[0], 403)
        self.assertEqual(self.request("/practice/network-001/predict")[0], 404)
        catalog = self.request("/")[2]
        for sid in ("iam-001", "recovery-001", "retention-001", "s3-001", "s3-002"):
            self.assertIn(f'href="/practice/{sid}/predict"', catalog)
        self.assertNotIn('href="/practice/network-001/predict"', catalog)

    def test_blind_retry_only_shows_missed_questions_and_regrades_the_complete_set(self):
        folder = self.catalog["s3-002"]
        route = "/practice/s3-002/predict"
        draft = (folder / "starter.json").read_text(encoding="utf-8")
        checks = lab.evaluate(folder, folder / "starter.json")
        fields = {"token": self.token(), "action": "retry-missed", "settings": draft,
                  **{"answer-" + c.name: c.observed for c in checks}}
        fields["answer-" + checks[0].name] = "allow"
        status, _, page = self.request(route, body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertEqual(page.count("<fieldset>"), 1)
        self.assertIn("1 of 5 predictions to revisit", page)
        self.assertNotIn("Policy grade:", page)
        self.assertNotIn("Observed:", page)
        self.assertNotIn(" checked", page)
        self.assertIn(f'name="answer-{checks[1].name}" value="allow"', page)
        fields["answer-" + checks[0].name] = checks[0].observed
        status, _, page = self.request(route, body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertIn("5 of 5 measured predictions matched", page)
        self.assertIn("4 of 5 requirements passed", page)
        self.assertNotIn("Retry missed predictions</button>", page)
        self.assertFalse(self.workspace.exists())

    def test_blind_retry_keeps_unmeasured_answers_and_excludes_them_from_accuracy(self):
        folder = self.workspace.parent / "s3-002"
        shutil.copytree(self.catalog[folder.name], folder)
        fixture = folder / "objects.json"
        objects = json.loads(fixture.read_bytes())
        del objects["restricted/monthly.txt"]
        fixture.write_text(json.dumps(objects), encoding="utf-8")
        self.server.server_close()
        self.server = make_server({folder.name: folder}, self.workspace, lab.evaluate)
        self.addCleanup(self.server.server_close)
        self.host = f"127.0.0.1:{self.server.server_port}"
        path = folder / "starter.json"
        checks = lab.evaluate(folder, path)
        fields = {"token": self.token(folder.name), "settings": path.read_text(), "action": "retry-missed",
                  **{"answer-" + c.name: c.observed or "deny" for c in checks}}
        fields["answer-Staff read the notice"] = "deny"
        route = "/practice/s3-002/predict"
        status, _, page = self.request(route, body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertIn("Predictions with unavailable evidence: 2", page)
        self.assertIn("1 of 5 predictions to revisit", page)
        self.assertEqual(page.count("<fieldset>"), 1)
        fields["answer-Staff read the notice"] = "allow"
        status, _, result = self.request(route, body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertIn("3 of 3 measured predictions matched", result)
        self.assertIn("2 policy observations unavailable", result)
        self.assertFalse(self.workspace.exists())

    def test_sample_predictions_keep_the_selected_handover_for_the_next_edit(self):
        main = "/practice/s3-002"
        folder = self.catalog["s3-002"]
        token = self.token()
        for day, score in (("monday", 4), ("tuesday", 3)):
            with self.subTest(day=day):
                sample = folder / f"{day}-handover.json"
                route = f"{main}/samples/{sample.name}"
                draft = sample.read_text(encoding="utf-8") + " "
                self.assertIn(f'href="{route}/predict"', self.request(main + "/predict")[2])
                status, _, sheet = self.request(route + "/predict")
                self.assertEqual(status, 200)
                self.assertIn(f'Practice sample · {day.capitalize()} handover', sheet)
                self.assertNotIn("Policy grade:", sheet)
                self.assertIn(f'action="{route}"', sheet)
                fields = {"token": token, "settings": draft, "action": "check-predictions"}
                fields.update({"answer-" + c.name: c.observed for c in lab.evaluate(folder, sample)})
                status, _, result = self.request(route + "/predict", body=urlencode(fields).encode())
                self.assertEqual(status, 200)
                self.assertIn(f"Policy grade: {score} of 5", result)
                self.assertIn("5 of 5 measured predictions matched", result)
                self.assertIn(f'action="{route}"', result)
                status, _, editor = self.request(route, body=self.form(token, draft))
                self.assertEqual(status, 200)
                self.assertIn(f"Compared with {sample.name}", editor)
                self.assertIn(f'formaction="{route}/predict"', editor)
        self.assertFalse(self.workspace.exists())

    def worksheet_upload(self, doc, token):
        boundary = "LocalWorksheet"
        body = (f'--{boundary}\r\nContent-Disposition: form-data; name="token"\r\n\r\n{token}\r\n'
                f'--{boundary}\r\nContent-Disposition: form-data; name="worksheet"; filename="worksheet.json"\r\n'
                'Content-Type: application/json\r\n\r\n').encode()
        body += json.dumps(doc).encode("utf-16") + f"\r\n--{boundary}--\r\n".encode()
        return self.request("/worksheets/open", body=body, mime=f"multipart/form-data; boundary={boundary}")

    def test_unfinished_worksheet_round_trip_keeps_the_sample_and_only_filled_answers(self):
        folder = self.catalog["s3-002"]
        sample = folder / "tuesday-handover.json"
        route = "/practice/s3-002/samples/tuesday-handover.json/predict"
        checks = lab.evaluate(folder, sample)
        token = self.token()
        fields = {"token": token, "settings": sample.read_text(encoding="utf-8"), "action": "download-draft",
                  "answer-" + checks[0].name: checks[0].observed}
        status, headers, output = self.request(route, body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertIn("attachment", headers["Content-Disposition"])
        doc = json.loads(output)
        self.assertEqual(doc["sample"], sample.name)
        self.assertEqual(sum(v is None for v in doc["answers"].values()), 4)
        doc["questions"] = {"untrusted": {"question": "Untrusted question"}}
        status, _, page = self.worksheet_upload(doc, token)
        self.assertEqual(status, 200)
        self.assertIn("Resumed 1 of 5 filled answers", page)
        self.assertIn('href="#question-2"', page)
        self.assertIn('id="question-2" tabindex="-1"', page)
        self.assertIn('id="resume-status" tabindex="-1"', page)
        self.assertIn("Practice sample · Tuesday handover", page)
        self.assertIn(route + "#prediction-results", page)
        self.assertEqual(page.count(" checked"), 1)
        self.assertNotIn("Untrusted question", page)
        self.assertNotIn("Policy grade:", page)
        self.assertFalse(self.workspace.exists())

    def test_resumed_worksheet_validates_scenario_choices_size_and_legacy_settings(self):
        token = self.token()
        doc = {"scenario": "s3-002", "answers": {}}
        status, _, page = self.worksheet_upload(doc, token)
        self.assertEqual(status, 200)
        self.assertIn("This worksheet has no saved settings", page)
        self.assertEqual(self.worksheet_upload(doc, "bad-token")[0], 403)
        for malformed in (dict(doc, scenario=[]), dict(doc, sample="../starter.json"),
                          dict(doc, answers={"unknown": "deny"}), dict(doc, settings="x" * MAX_FORM_BYTES)):
            self.assertEqual(self.worksheet_upload(malformed, token)[0], 422)
        self.assertFalse(self.workspace.exists())

    def test_folder_review_highlights_extra_permissions_even_on_a_passing_policy(self):
        folder = self.catalog["s3-002"]
        cases = json.loads((folder / "cases.json").read_bytes())
        policy = cases["Read back only the output"]["settings"]
        policy["staff"].append({"effect": "allow", "action": "write", "folder": "output"})
        status, _, page = self.request("/practice/s3-002", body=self.form(self.token(), json.dumps(policy)))
        self.assertEqual(status, 200)
        self.assertIn("5 of 5 checks passed", page)
        view = page.split("Inspect all folder permissions</summary>", 1)[1].split("</details>", 1)[0]
        self.assertIn("2 of 12 permissions changed", view)
        self.assertIn("Changes outside the graded operations: 1", view)
        self.assertEqual(view.count("See graded operation</a>"), 5)
        self.assertEqual(view.count("Outside the graded operations</small>"), 7)
        self.assertRegex(view, r'Staff write <code>output/</code>.*?</th><td>deny</td><td><strong>allow')
        self.assertFalse(self.workspace.exists())

    def test_handoff_uses_the_targets_revision_when_saving_is_enabled(self):
        self.server.server_close()
        self.server = make_server(self.catalog, self.workspace, lab.evaluate, edit_workspace=True)
        self.addCleanup(self.server.server_close)
        self.host = f"127.0.0.1:{self.server.server_port}"
        active = self.workspace / "s3-002/settings.json"
        active.parent.mkdir(parents=True)
        active.write_text('{"staff": [], "batch": []}', encoding="utf-8")
        target = "/practice/s3-002"
        original = active.read_bytes()
        revision = re.search(r'name="revision" value="([0-9a-f]+)"', self.request(target)[2])[1]
        source = (self.catalog["s3-002"] / "starter.json").read_text(encoding="utf-8")
        fields = {"token": self.token(), "action": "from-reports", "revision": "new", "settings": source}
        status, _, page = self.request(target, body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertIn(f'name="revision" value="{revision}"', page)
        self.assertIn("back up and replace", page)
        self.assertEqual(active.read_bytes(), original)
        active.write_text(source + " ", encoding="utf-8")
        fields.update(action="save", revision=revision)
        self.assertEqual(self.request(target, body=urlencode(fields).encode())[0], 409)
        self.assertFalse((self.workspace / "s3-001").exists())

    def test_workspace_editing_saves_valid_drafts_and_preserves_stale_tabs(self):
        self.server.server_close()
        self.server = make_server(self.catalog, self.workspace, lab.evaluate, progress=lab.attempt_statuses, edit_workspace=True)
        self.addCleanup(self.server.server_close)
        self.host = f"127.0.0.1:{self.server.server_port}"
        path = "/practice/s3-001"
        page = self.request(path)[2]
        token = re.search(r'name="token" value="([^"]+)"', page)[1]
        def submit(draft, revision, action="save"):
            data = urlencode({"token": token, "settings": draft, "action": action, "revision": revision}).encode()
            return self.request(path, body=data)

        self.assertIn("Save to workspace", page)
        self.assertIn('name="revision" value="new"', page)
        bad, _, page = submit("{", "new")
        self.assertEqual(bad, 422)
        self.assertIn("Could not save this draft", page)
        self.assertFalse(self.workspace.exists())
        starter = (self.catalog["s3-001"] / "starter.json").read_text(encoding="utf-8")
        active = self.workspace / "s3-001/settings.json"
        status, _, first = submit(starter, "new")
        self.assertEqual(status, 200)
        self.assertIn("Saved to this workspace", first)
        opened = re.search(r'name="revision" value="([0-9a-f]{64})"', first)[1]
        self.assertEqual(active.read_bytes(), starter.encode())
        cases = json.loads((self.catalog["s3-001"] / "cases.json").read_bytes())
        fixed = json.dumps(cases["Staff can read only notices"]["settings"])
        self.assertEqual(submit(fixed, opened, action="grade")[0], 200)
        self.assertEqual(active.read_bytes(), starter.encode())
        self.assertEqual(submit(fixed, opened)[0], 200)
        self.assertEqual(submit(fixed, opened)[0], 200)
        backup, = active.parent.glob("attempt-*.json")
        self.assertEqual(backup.read_bytes(), starter.encode())
        stale, _, page = submit(starter, opened)
        self.assertEqual(stale, 409)
        self.assertIn("The active attempt changed", page)
        self.assertEqual(active.read_bytes(), fixed.encode())
        self.assertIn("s3-001 · Passed · 3/3 checks", self.request("/")[2])

    def test_default_browser_rejects_workspace_writes(self):
        token = self.token()
        self.assertNotIn("Save to workspace", self.request("/practice/s3-001")[2])
        self.assertEqual(self.request("/practice/s3-001", body=self.form(token, "{}", action="save"))[0], 400)
        self.assertFalse(self.workspace.exists())

    def test_archived_attempt_is_visible_without_counting_it_as_active(self):
        folder = self.workspace / "archives" / ("s3-001-20261001T010000Z-" + "a" * 32)
        folder.mkdir(parents=True)
        (folder / "settings.json").write_bytes(b"unfinished edit")
        status, _, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("s3-001 · No active attempt · 1 archived attempt", page)
        self.assertIn("python lab.py restore SCENARIO", page)
        self.assertNotIn("1 started", page)
        self.assertFalse((self.workspace / "s3-001").exists())

    def test_download_grade_record_replays_the_submitted_draft(self):
        scenario = "oidc-001"
        path = "/practice/" + scenario
        token = self.token(scenario)
        draft = (self.catalog[scenario] / "trust-policy.json").read_text(encoding="utf-8")
        status, headers, body = self.request(path, body=self.form(token, "\ufeff" + draft, action="record"))
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Disposition"].endswith("oidc-001-grade.json"))
        record = json.loads(body)
        self.assertEqual(record["settings"], json.loads(draft))
        result = lab.replay_record(record, self.catalog, lab.evaluate)
        self.assertTrue(result["grade_matches"])
        self.assertEqual(result["grade"]["summary"]["passed"], 5)
        status, _, page = self.request(path, body=self.form(token, "{", action="record"))
        self.assertEqual(status, 422)
        self.assertIn("Could not create the grade record", page)
        self.assertIn("Download settings", page)
        self.assertFalse(self.workspace.exists())

    def test_upload_regrades_actual_file_bytes_and_does_not_save_them(self):
        self.assertIn('href="/replay"', self.request("/")[2])
        code, _, form = self.request("/replay")
        self.assertEqual(code, 200)
        token = re.search(r'name="token" value="([^"]+)"', form)[1]
        folder = self.catalog["s3-001"]
        record = lab.make_record(folder, json.loads((folder / "starter.json").read_bytes()), lab.evaluate)
        boundary = "LocalPracticeRecord"

        def upload(data, ticket=token):
            body = (f'--{boundary}\r\nContent-Disposition: form-data; name="token"\r\n\r\n{ticket}\r\n'
                    f'--{boundary}\r\nContent-Disposition: form-data; name="record"; filename="my grade.json"\r\n'
                    'Content-Type: application/json\r\n\r\n').encode() + data + f"\r\n--{boundary}--\r\n".encode()
            return self.request("/replay", body=body, mime=f'multipart/form-data; boundary="{boundary}"')

        status, _, page = upload(json.dumps(record, indent=2).encode("utf-16"))
        self.assertEqual(status, 200)
        self.assertIn("Record reproduced", page)
        self.assertIn("2 of 3 checks passed", page)
        record["grade"]["checks"][0]["observed"] = "different saved feedback"
        status, _, page = upload(json.dumps(record).encode())
        self.assertEqual(status, 200)
        self.assertIn("Record differs", page)
        self.assertIn("Changed checks", page)
        self.assertNotIn("different saved feedback", page)
        self.assertEqual(upload(b"{}", ticket="other")[0], 403)
        self.assertEqual(upload(b"{")[0], 422)
        self.assertEqual(upload(b"")[0], 422)
        self.assertEqual(self.request("/replay", body=b"test")[0], 415)
        self.assertEqual(self.request("/replay", method="POST", extra=[
            "Content-Type: multipart/form-data; boundary=test", f"Content-Length: {RECORD_FORM_BYTES + 1}"])[0], 413)
        self.assertFalse(self.workspace.exists())

    def test_network_rule_form_retains_invalid_input_then_grades_a_corrected_cidr(self):
        path = "/practice/network-001"
        draft = (self.catalog["network-001"] / "starter.json").read_text(encoding="utf-8")
        token = self.token("network-001")
        status, _, form = self.request(path, body=self.form(token, draft, "edit-rules"))
        self.assertEqual(status, 200)
        self.assertIn("Edit inbound rules", form)
        values = {"token": token, "action": "apply-rules", "settings": draft,
                  "rule-1": "keep", "rule-1-port": "443", "rule-1-source": "0.0.0.0/0",
                  "rule-2": "remove", "rule-2-port": "22", "rule-2-source": "0.0.0.0/0",
                  "new-port": "22", "new-source": "10.24.8.1/24"}
        status, _, retry = self.request(path, body=urlencode(values).encode())
        self.assertEqual(status, 422)
        self.assertIn('role="alert"', retry)
        self.assertIn('name="new-source" value="10.24.8.1/24"', retry)
        self.assertIn('<option value="remove" selected>', retry)
        values["new-source"] = "10.24.8.0/24"
        status, _, result = self.request(path, body=urlencode(values).encode())
        self.assertEqual(status, 200)
        self.assertIn("4 of 4 checks passed", result)
        self.assertFalse(self.workspace.exists())

    def test_network_rule_form_keeps_both_groups_and_retained_permission_metadata(self):
        path = "/practice/network-001"
        settings = json.loads((self.catalog["network-001"] / "security-groups.json").read_bytes())
        first, second = settings["SecurityGroups"]
        first["IpPermissions"][0]["IpRanges"][0]["Description"] = "Web <desk>"
        first["IpPermissions"][0]["Ipv6Ranges"] = []
        first["IpPermissions"][1]["IpProtocol"] = "6"
        draft = json.dumps(settings)
        token = self.token("network-001")
        status, _, editor = self.request(path, body=self.form(token, draft, "edit-rules"))
        self.assertEqual(status, 200)
        self.assertIn("Web &lt;desk&gt;", editor)
        fields = {"settings": draft, "token": token, "action": "apply-rules"}
        for group in (first, second):
            key = group["GroupId"]
            for i, _ in enumerate(group["IpPermissions"], 1):
                fields[f"{key}-{i}"] = "keep" if group is first else "remove"
            for suffix in ("port", "last", "source"):
                fields[f"{key}-new-{suffix}"] = ""
        status, _, result = self.request(path, body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertIn("4 of 4 checks passed", result)
        submitted = json.loads(unescape(re.search(r'<textarea[^>]*>(.*?)</textarea>', result, re.S)[1]))
        self.assertEqual(submitted, {"SecurityGroups": [first, {"GroupId": second["GroupId"], "IpPermissions": []}]})
        fields.update({second["GroupId"] + "-new-port": "22", second["GroupId"] + "-new-last": "24",
                       second["GroupId"] + "-new-source": "192.0.2.0/28"})
        status, _, result = self.request(path, body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertIn("2 of 4 checks passed", result)
        self.assertIn(second["GroupId"] + " rule 1", result)

    def test_separate_sample_tab_compares_with_its_source_and_keeps_the_active_attempt(self):
        path = "/practice/network-001"
        sample = path + "/samples/security-groups.json"
        self.assertIn(f'href="{sample}" target="_blank"', self.request(path)[2])
        source = self.catalog["network-001"] / "security-groups.json"
        current = self.workspace / "network-001" / "settings.json"
        current.parent.mkdir(parents=True)
        current.write_text('{"inbound":[]}', encoding="utf-8")
        code, _, page = self.request(sample)
        self.assertEqual(code, 200)
        self.assertIn("Compared with security-groups.json", page)
        self.assertIn("2 of 4 checks passed", page)
        token = re.search(r'name="token" value="([^"]+)"', page)[1]
        groups = json.loads(source.read_bytes())
        code, _, editor = self.request(sample, body=self.form(token, json.dumps(groups), "edit-rules"))
        self.assertEqual(code, 200)
        self.assertIn(f'action="{sample}#results"', editor)
        groups["SecurityGroups"][1]["IpPermissions"] = []
        code, _, graded = self.request(sample, body=self.form(token, json.dumps(groups)))
        self.assertEqual(code, 200)
        self.assertIn("4 of 4 checks passed", graded)
        self.assertIn("Sample evidence", graded)
        self.assertIn("Compared with security-groups.json", graded)
        self.assertEqual(json.loads(current.read_bytes()), {"inbound": []})
        self.assertEqual(self.request(path + "/samples/cases.json")[0], 404)

    def test_connection_trace_uses_the_submitted_draft_and_preserves_invalid_client_input(self):
        path = "/practice/network-001"
        self.assertIn("<h4>Trace one connection</h4>", self.request(path)[2])
        draft = '{"inbound":[{"port":22,"source":"10.24.8.0/25"}]}'
        fields = {"token": self.token("network-001"), "action": "trace", "settings": draft, "tcp-port": "22"}
        for address, expected in (("10.24.8.127", "Connection allowed"), ("10.24.8.128", "Connection blocked"),
                                  ("an incomplete address", "Enter one client IPv4 address")):
            fields["client-ipv4"] = address
            code, _, page = self.request(path, body=urlencode(fields).encode())
            self.assertEqual(code, 200)
            self.assertIn(expected, page)
            self.assertIn(f'name="client-ipv4" value="{address}"', page)
            self.assertEqual(unescape(re.search(r'<textarea[^>]*>\n(.*?)</textarea>', page, re.S)[1]), draft)
        fields["action"] = "download"
        self.assertEqual(self.request(path, body=urlencode(fields).encode())[2], draft)
        self.assertFalse(self.workspace.exists())

    def test_event_review_and_download_show_the_same_rows_as_the_command_line(self):
        for sid, label in (("queue-001", "dock-715"), ("trail-001", "CreateTrail")):
            path = "/practice/" + sid
            token = self.token(sid)
            source = self.catalog[sid] / "starter.json"
            draft = source.read_text(encoding="utf-8")
            self.assertIn("Review event log", self.request(path)[2])
            code, _, page = self.request(path, body=self.form(token, draft, "events"))
            self.assertEqual(code, 200)
            self.assertIn('<h2 id="event-log"', page)
            self.assertIn(label, page)
            self.assertIn("Event changes from starter.json", page)
            self.assertIn("No events changed", page)
            code, headers, journal = self.request(path, body=self.form(token, draft, "download-events"))
            self.assertEqual(code, 200)
            self.assertIn("application/x-ndjson", headers["Content-Type"])
            self.assertTrue(headers["Content-Disposition"].endswith(sid + "-events.jsonl"))
            cli = io.StringIO()
            with redirect_stdout(cli):
                self.assertEqual(lab.main(["preview", sid, "--events", "--settings", str(source)]), 0)
            self.assertEqual(cli.getvalue(), journal)
        path = "/practice/trail-001"
        empty = '{"management_writes":false,"object_activity":[],"object_arn_prefixes":[]}'
        page = self.request(path, body=self.form(token, empty, "events"))[2]
        self.assertIn("No events were recorded", page)
        self.assertIn(" · removed</summary>", page)
        self.assertIn("<strong>After</strong> · No event recorded", page)
        code, _, page = self.request(path, body=self.form(token, "{", "download-events"))
        self.assertEqual(code, 422)
        self.assertIn("Could not read the event log", page)
        self.assertIn("Download settings", page)
        self.assertNotIn("Review event log", self.request("/practice/s3-001")[2])
        self.assertFalse(self.workspace.exists())

    def test_event_labels_and_json_lines_preserve_text_boundaries(self):
        rows = event_rows('{"eventName":"<review>","note":"a\u2028b"}\r\n')
        self.assertEqual(rows, [{"eventName": "<review>", "note": "a\u2028b"}])
        self.assertIn("<summary>&lt;review&gt;</summary>", event_section(rows))
        for malformed in ("[]\n", '{"a":1,"a":2}\n', " \n"):
            with self.subTest(malformed=malformed), self.assertRaises(GraderError):
                event_rows(malformed)

    def test_sign_in_choices_preserve_existing_method_order_and_grade_empty_selections(self):
        path = "/practice/mfa-001"
        token = self.token("mfa-001")
        current = {"analyst_requirement": "enrolled-factor",
                   "import_methods": ["password", "verified-workload-identity", "password"]}
        draft = json.dumps(current)
        self.assertIn("Edit sign-in requirements", self.request(path)[2])
        status, _, page = self.request(path, body=self.form(token, draft, "edit-rules"))
        self.assertEqual(status, 200)
        self.assertIn('value="password" checked', page)
        fields = {"token": token, "settings": draft, "action": "apply-rules",
                  "choice-analyst_requirement": "completed-challenge",
                  "choice-import_methods": ["verified-workload-identity", "password"]}
        def apply():
            code, _, result = self.request(path, body=urlencode(fields, doseq=True).encode())
            self.assertEqual(code, 200)
            text = unescape(re.search(r'<textarea[^>]*>(.*?)</textarea>', result, re.S)[1])
            return json.loads(text), result
        settings, _ = apply()
        self.assertEqual(settings["import_methods"], current["import_methods"])
        fields["choice-import_methods"] = ["verified-workload-identity"]
        self.assertIn("6 of 6 checks passed", apply()[1])
        del fields["choice-import_methods"]
        settings, page = apply()
        self.assertEqual(settings["import_methods"], [])
        self.assertIn("5 of 6 checks passed", page)
        self.assertFalse(self.workspace.exists())

    def test_handover_form_keeps_an_invalid_draft_available_in_the_json_editor(self):
        path = "/practice/rotation-001"
        token = self.token("rotation-001")
        draft = '{"worker_refresh":"my original choice"}'
        status, _, page = self.request(path, body=self.form(token, draft, "edit-rules"))
        self.assertEqual(status, 422)
        self.assertIn("Could not open the settings form", page)
        self.assertIn(draft, unescape(page))
        self.assertFalse(self.workspace.exists())

    def test_iam_form_preserves_custom_names_repetitions_and_only_applies_the_requested_edit(self):
        route = "/practice/iam-001"
        name = 'Duty <board> "야간"'
        policy = {"policies": {name: ["view-status", "view-status"], "desk": ["publish-release"]},
                  "assignments": {"release-operator": ["desk", name, name], "access-owner": [name]}}
        draft = json.dumps(policy, ensure_ascii=False)
        token = self.token("iam-001")
        status, _, page = self.request(route, body=self.form(token, draft, "edit-rules"))
        self.assertEqual(status, 200)
        self.assertIn("Actions in Duty &lt;board&gt;", page)
        self.assertNotIn("<board>", page)
        fields = {"token": token, "action": "apply-rules", "settings": draft,
                  "actions-0": "view-status", "actions-1": "publish-release",
                  "release-operator": ["0", "1"], "access-owner": ["0"]}
        status, _, page = self.request(route, body=urlencode(fields, doseq=True).encode())
        result = json.loads(unescape(re.search(r'<textarea[^>]*>(.*?)</textarea>', page, re.S)[1]))
        self.assertEqual((status, result), (200, policy))
        fields["actions-1"] = ["update-access", "publish-release"]
        fields["access-owner"] = ["1", "0"]
        status, _, page = self.request(route, body=urlencode(fields, doseq=True).encode())
        result = json.loads(unescape(re.search(r'<textarea[^>]*>(.*?)</textarea>', page, re.S)[1]))
        self.assertEqual(status, 200)
        self.assertEqual(result["policies"]["desk"], ["publish-release", "update-access"])
        self.assertEqual(result["assignments"]["access-owner"], [name, "desk"])
        self.assertFalse(self.workspace.exists())

    def test_recovery_form_preserves_implicit_defaults_and_grades_an_explicit_change(self):
        path = "/practice/recovery-001"
        token = self.token("recovery-001")
        original = {"versioning": "enabled", "publisher_actions": ["s3:PutObject"], "restore_version": "r18"}
        fields = {"token": token, "settings": json.dumps(original), "action": "apply-rules",
                  "choice-versioning": "enabled", "choice-publisher_actions": "s3:PutObject",
                  "choice-restore_version": "r18", "choice-marker_recovery": "remove-marker"}
        status, _, page = self.request(path, body=self.form(token, fields["settings"], "edit-rules"))
        self.assertEqual(status, 200)
        self.assertIn('value="remove-marker" checked', page)
        for selected, score in (("remove-marker", 5), ("repeat-delete", 4)):
            fields["choice-marker_recovery"] = selected
            status, _, page = self.request(path, body=urlencode(fields).encode())
            self.assertEqual(status, 200)
            data = json.loads(unescape(re.search(r'<textarea[^>]*>(.*?)</textarea>', page, re.S)[1]))
            self.assertEqual(data, original if score == 5 else {**original, "marker_recovery": selected})
            self.assertIn(f"{score} of 5 checks passed", page)
        self.assertFalse(self.workspace.exists())

    def test_compare_draft_with_saved_settings_and_recover_when_comparison_disappears(self):
        path = "/practice/s3-001"
        backup = self.workspace / "s3-001" / "attempt-before.json"
        backup.parent.mkdir(parents=True)
        backup.write_text('{"staff":[],"batch":[]}', encoding="utf-16")
        draft = (self.catalog["s3-001"] / "starter.json").read_text(encoding="utf-8")
        self.assertIn("Compare with saved settings", self.request(path)[2])
        fields = {"token": self.token(), "action": "compare-snapshot", "snapshot": backup.name, "settings": draft}
        status, _, page = self.request(path, body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertIn("Compared with attempt-before.json", page)
        self.assertIn("Saved evidence", page)
        original = backup.read_bytes()
        fields["snapshot"] = "../another-scenario/attempt-before.json"
        status, _, page = self.request(path, body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertIn("Saved settings comparison unavailable", page)
        self.assertNotIn("Compared with starter settings", page)
        self.assertEqual(backup.read_bytes(), original)
        backup.unlink()
        fields["snapshot"] = backup.name
        status, _, page = self.request(path, body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertIn("2 of 3 checks passed", page)
        self.assertIn("no longer in this exercise", page)
        self.assertFalse((backup.parent / "settings.json").exists())

    def test_archived_comparison_reads_the_chosen_attempt_with_no_restore(self):
        path = "/practice/s3-001"
        draft = (self.catalog["s3-001"] / "starter.json").read_text(encoding="utf-8")
        archive = self.workspace / "archives" / ("s3-001-20261202T030000Z-" + "a" * 32)
        archive.mkdir(parents=True)
        earlier = archive / "settings.json"
        earlier.write_text('{"staff":[],"batch":[]}', encoding="utf-16")
        original = earlier.read_bytes()
        key = archive.name + "/settings.json"
        self.assertIn(f'value="{key}"', self.request(path)[2])
        fields = {"token": self.token(), "action": "compare-snapshot", "snapshot": key, "settings": draft}
        status, _, page = self.request(path, body=urlencode(fields).encode())
        self.assertEqual(status, 200)
        self.assertIn("Compared with " + key, page)
        self.assertIn("Saved evidence", page)
        self.assertEqual(earlier.read_bytes(), original)
        self.assertFalse((self.workspace / "s3-001").exists())

    def test_catalog_search_combines_words_and_filters_without_losing_workspace_totals(self):
        code, _, fresh = self.request("/?q=SqS+manifest&progress=not_started")
        self.assertEqual(code, 200)
        self.assertIn("1 matching exercise.", fresh)
        self.assertIn('href="/practice/queue-001"', fresh)
        self.assertNotIn('href="/practice/s3-001"', fresh)
        self.assertFalse(self.workspace.exists())
        active = self.workspace / "s3-001"
        active.mkdir(parents=True)
        cases = json.loads((self.catalog["s3-001"] / "cases.json").read_bytes())
        (active / "settings.json").write_text(json.dumps(cases["Staff can read only notices"]["settings"]), encoding="utf-8")
        with redirect_stdout(io.StringIO()):
            lab.main(["start", "queue-001"], workspace=self.workspace)
            lab.main(["archive", "queue-001"], workspace=self.workspace)
        for state, included, excluded in (("passed", "s3-001", "queue-001"), ("archived", "queue-001", "s3-001"),
                                          ("not_started", "network-001", "queue-001")):
            code, _, page = self.request("/?progress=" + state)
            self.assertEqual(code, 200)
            self.assertIn(f'1 of {len(self.catalog)} exercises passed', page)
            self.assertIn(f'href="/practice/{included}"', page)
            self.assertNotIn(f'href="/practice/{excluded}"', page)
        code, _, none = self.request("/?q=nonexistent-phrase&progress=passed")
        self.assertEqual(code, 200)
        self.assertIn("No exercises match these filters", none)
        self.assertIn('href="/">Clear filters', none)

    def test_edit_s3_rules_without_typing_json_or_writing_an_attempt(self):
        path = "/practice/s3-001"
        token = self.token()
        draft = (self.catalog["s3-001"] / "starter.json").read_text(encoding="utf-8")
        status, _, page = self.request(path, body=self.form(token, draft, "edit-rules"))
        self.assertEqual(status, 200)
        self.assertIn('<h1>Edit access rules</h1>', page)
        self.assertNotIn("<textarea", page)
        self.assertIn('value="*" selected>All folders', page)
        self.assertIn("Return without changes", page)
        fields = {"token": token, "action": "apply-rules",
                  "staff-count": "1", "staff-effect": ["allow", "deny"], "staff-action": ["read", "read"],
                  "staff-folder": ["*", "restricted"], "batch-count": "1", "batch-effect": ["allow", ""],
                  "batch-action": ["write", "read"], "batch-folder": ["output", "restricted"]}
        status, _, graded = self.request(path, body=urlencode(fields, doseq=True).encode())
        self.assertEqual(status, 200)
        self.assertIn("3 of 3 checks passed", graded)
        self.assertIn("Explicit deny", graded)
        fields["staff-effect"] = ["remove", ""]
        status, _, graded = self.request(path, body=urlencode(fields, doseq=True).encode())
        self.assertEqual(status, 200)
        self.assertIn("2 of 3 checks passed", graded)
        self.assertFalse(self.workspace.exists())
        for bad in ({"staff-count": "2"}, {"batch-action": ["write"]}, {"staff-effect": ["invalid", ""]}):
            status, _, _ = self.request(path, body=urlencode({**fields, **bad}, doseq=True).encode())
            self.assertEqual(status, 400)
        status, _, page = self.request(path, body=self.form(token, "{", "edit-rules"))
        self.assertEqual(status, 422)
        self.assertIn("Could not open the access rules", page)
        self.assertIn("Download settings", page)
        self.assertEqual(self.request("/practice/oidc-001", body=self.form(token, "{}", "edit-rules"))[0], 400)

    def test_grader_failure_keeps_browser_draft_available_for_download(self):
        folder = self.workspace.parent / "billing-001"
        shutil.copytree(lab.ROOT / "templates/easy", folder)
        (folder / "grade.py").write_text("def grade(settings): return missing", encoding="utf-8")
        self.server.server_close()
        self.server = make_server({folder.name: folder}, self.workspace, lab.evaluate, edit_workspace=True)
        self.addCleanup(self.server.server_close)
        self.host = f"127.0.0.1:{self.server.server_port}"
        token = self.token(folder.name)
        draft = '{"readers": ["finance"]}'
        form = {"token": token, "settings": draft, "action": "save", "revision": "new"}
        path = "/practice/" + folder.name
        status, _, page = self.request(path, body=urlencode(form).encode())
        self.assertEqual(status, 500)
        self.assertIn("NameError", page)
        self.assertIn("verify billing-001", page)
        self.assertFalse(self.workspace.exists())
        status, _, data = self.request(path, body=urlencode({**form, "action": "download"}).encode())
        self.assertEqual((status, data), (200, draft))

    def test_every_exercise_opens_with_its_real_grade_and_linked_fixtures(self):
        status, _, index = self.request("/")
        self.assertEqual(status, 200)
        for name, folder in self.catalog.items():
            with self.subTest(name=name):
                route = "/practice/" + name
                self.assertIn(f'href="{route}"', index)
                checks = lab.evaluate(folder, folder / "starter.json")
                status, _, page = self.request(route)
                self.assertEqual(status, 200)
                self.assertIn(f"{sum(c.passed for c in checks)} of {len(checks)} checks passed", page)
                self.assertIn('lang="en"', page)
                self.assertIn("<h2>Walkthrough</h2>", page)
                title = (folder / "explanation.md").read_text("utf-8-sig").splitlines()[0][2:]
                self.assertIn(title, page)
                for route, source in material_links(folder, (folder / "README.md").read_text("utf-8")).values():
                    self.assertIn(f'href="{route}"', page)
                    status, headers, material = self.request(route)
                    self.assertEqual(status, 200)
                    self.assertEqual(headers.get_content_type(), "text/plain")
                    self.assertEqual(material, source.read_text("utf-8-sig"))

    def test_reports_malformed_drafts_in_place_and_preserves_existing_bytes(self):
        folder = self.catalog["s3-001"]
        active = self.workspace / folder.name / "settings.json"
        active.parent.mkdir(parents=True)
        original = (folder / "starter.json").read_text("utf-8").encode("utf-16")
        active.write_bytes(original)
        self.assertIn("active attempt", start_draft(folder, self.workspace)[1])
        token = self.token()
        for draft, message in [("{", "line 1, column 2"), ('{"staff":[],"staff":[]}', "Duplicate JSON key"),
                               ("</textarea><script>test</script>", "Invalid JSON")]:
            with self.subTest(draft=draft):
                code, _, page = self.request("/practice/s3-001", body=self.form(token, draft))
                self.assertEqual(code, 200)
                self.assertIn(message, page)
                self.assertNotIn("<script>test</script>", page)
                self.assertIn("Unable to grade", page)
        self.assertEqual(active.read_bytes(), original)
        active.write_bytes(b"\xffdraft\x80")
        code, _, page = self.request("/practice/s3-001")
        self.assertEqual(code, 200)
        self.assertIn("unreadable text encoding", page)
        self.assertIn("2 of 3 checks passed", page)
        self.assertEqual(active.read_bytes(), b"\xffdraft\x80")

    def test_accepts_only_local_requests_and_known_form_fields(self):
        path = "/practice/s3-001"
        token = self.token()
        data = self.form(token, "{}")
        self.assertEqual(self.request("/", host="example.test")[0], 403)
        self.assertEqual(self.request(path, body=data, extra=["Origin: https://example.test"])[0], 403)
        self.assertEqual(self.request(path, body=self.form("stale", "{}"))[0], 403)
        self.assertEqual(self.request(path, body=data + b"&settings=more")[0], 400)
        self.assertEqual(self.request(path, body=self.form(token, "{}", "other"))[0], 400)
        self.assertEqual(self.request(path, method="POST", extra=["Content-Type: text/plain"])[0], 415)
        self.assertEqual(self.request(path, method="POST", extra=["Content-Type: application/x-www-form-urlencoded",
                                                                  f"Content-Length: {MAX_FORM_BYTES + 1}"])[0], 413)
        self.assertEqual(self.request("/materials/s3-001/../../lab.py")[0], 404)
        self.assertEqual(self.request("/materials/s3-001/cases.json")[0], 404)
        self.assertFalse(self.workspace.exists())

    def test_loopback_hostnames_and_conventional_port_forms(self):
        localhost = f"localhost:{self.server.server_port}"
        self.assertEqual(self.request("/", host=localhost, extra=["Origin: http://" + localhost])[0], 200)
        self.assertEqual(self.request("/", host=localhost, extra=["Origin: http://" + self.host])[0], 403)
        with patch.object(self.server, "server_port", 80):
            for host, origin in [("127.0.0.1", "http://127.0.0.1"), ("localhost:80", "http://localhost")]:
                self.assertEqual(self.request("/", host=host, extra=["Origin: " + origin])[0], 200)
            self.assertEqual(self.request("/", host="localhost:81")[0], 403)

    def test_guide_renders_tables_code_and_lists_as_safe_text(self):
        text = "## Modes\n\n| Name | Value |\n|---|---|\n| Test | `<item>` |\n\n1. Choose\n2. Check\n\n```\n<script>\n```"
        rendered = guide_html(text, {})
        for value in ('<h3>Modes</h3>', '<th scope="col">Name</th>', '<code>&lt;item&gt;</code>',
                      "<ol><li>Choose</li><li>Check</li></ol>", "<pre><code>&lt;script&gt;</code></pre>"):
            self.assertIn(value, rendered)
        with redirect_stderr(io.StringIO()):
            self.assertEqual(lab.main(["web", "missing-001"]), 2)
            self.assertEqual(lab.main(["web", "--port", "90000"]), 2)

    def test_a_missing_brief_leaves_other_browser_exercises_available(self):
        folder = self.workspace.parent / "draft-001"
        folder.mkdir()
        self.assertIn("python lab.py verify draft-001", exercise_brief(folder))
        catalog = {**self.catalog, folder.name: folder}
        self.assertIn("/practice/s3-001", index_page(catalog))
        with make_server(catalog, self.workspace, lab.evaluate) as server:
            self.assertEqual(server.server_address[0], "127.0.0.1")

    def test_current_measurements_survive_a_damaged_comparison_starter(self):
        folder = self.workspace.parent / "s3-001"
        shutil.copytree(self.catalog["s3-001"], folder)
        starter = folder / "starter.json"
        draft = starter.read_text(encoding="utf-8")
        starter.write_bytes(b"{")
        page = exercise_page(folder, draft, "Draft.", "token", lab.evaluate)
        self.assertIn("2 of 3 checks passed", page)
        self.assertIn("Starter comparison unavailable.", page)
        self.assertNotIn("Compared with starter settings", page)

    def test_catalog_follows_saved_workspace_progress_after_an_external_edit(self):
        code, _, page = self.request("/")
        self.assertEqual(code, 200)
        self.assertIn("s3-001 · No active attempt", page)
        active = self.workspace / "s3-001/settings.json"
        active.parent.mkdir(parents=True)
        folder = self.catalog["s3-001"]
        active.write_bytes((folder / "starter.json").read_bytes())
        self.assertIn("s3-001 · In progress · 2/3 checks", self.request("/")[2])
        case = json.loads((folder / "cases.json").read_bytes())["Staff can read only notices"]
        active.write_text(json.dumps(case["settings"]), encoding="utf-8")
        page = self.request("/")[2]
        self.assertIn("s3-001 · Passed · 3/3 checks", page)
        self.assertIn(f"1 of {len(self.catalog)} exercises passed", page)
        active.write_bytes(b"{")
        page = self.request("/")[2]
        self.assertIn("s3-001 · Grade unavailable", page)
        self.assertIn("ami-001 · No active attempt", page)

    def test_json_unicode_escape_remains_readable_in_browser_evidence(self):
        folder = self.catalog["oidc-001"]
        policy = json.loads((folder / "starter.json").read_bytes())
        policy["StringEquals"]["token.actions.githubusercontent.com:aud"] = [chr(0xD800)]
        code, _, page = self.request("/practice/oidc-001", body=self.form(self.token("oidc-001"), json.dumps(policy)))
        self.assertEqual(code, 200)
        self.assertIn("Additional values: ", page)
        self.assertIn(r"\ud800", page)

    def test_simultaneous_grades_restore_the_process_module_and_runner_name(self):
        folder = self.workspace.parent / "parallel-001"
        folder.mkdir()
        (folder / "grade.py").write_text(
            "import time\nfrom grading import Check\ntime.sleep(0.03)\n"
            "def grade(settings):\n    return [Check('Own draft', settings, settings, '')]\n", encoding="utf-8")
        gate = Barrier(4)
        def submit(number):
            path = folder / f"{number}.json"
            path.write_text(json.dumps(str(number)), encoding="utf-8")
            gate.wait(timeout=5)
            return lab.evaluate(folder, path)[0].observed

        original_arg = sys.argv[0]
        original_module = sys.modules.get("<run_path>")
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(list(pool.map(submit, range(4))), ["0", "1", "2", "3"])
        self.assertEqual(sys.argv[0], original_arg)
        self.assertIs(sys.modules.get("<run_path>"), original_module)

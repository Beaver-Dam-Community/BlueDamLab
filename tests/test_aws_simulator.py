import json
import subprocess
import unittest
from unittest.mock import patch

import verify_iam_aws as aws


def response(documents):
    grants = {(statement["Action"], statement["Resource"])
              for text in documents for statement in json.loads(text)["Statement"]}
    rows = []
    for action in aws.ACTIONS:
        resources = [{"EvalResourceName": arn,
                      "EvalResourceDecision": "allowed" if (action, arn) in grants else "implicitDeny"}
                     for arn in aws.RESOURCES]
        rows.append({"EvalActionName": action, "EvalDecision": "implicitDeny",
                     "ResourceSpecificResults": resources})
    return {"EvaluationResults": rows}


class SimulationTest(unittest.TestCase):
    def test_replays_all_cases_and_distinguishes_grade_from_agreement(self):
        report = aws.compare(response)
        self.assertEqual((report["matched"], report["total"]), (42, 42))
        self.assertLess(report["simulations"], 14)
        self.assertEqual([row["requirements_passed"] for row in report["cases"]], [4, 5, 5, 5, 6, 4, 5])
        starter = report["cases"][0]["decisions"]
        self.assertTrue(all(row["aws"] == "allow" for row in starter))
        narrowed = report["cases"][3]["decisions"]
        self.assertEqual([row["duty"] for row in narrowed if row["aws"] == "deny"], ["publish-release"])

    def test_missing_data_and_unexpected_grants_do_not_turn_into_denials(self):
        for change in ("missing", "duplicate", "context", "truncated", "extra", "unknown"):
            doc = response([])
            decisions = doc["EvaluationResults"][0]["ResourceSpecificResults"]
            if change == "missing":
                decisions.pop()
            elif change == "duplicate":
                decisions.append(decisions[0])
            elif change == "context":
                decisions[0]["MissingContextValues"] = ["missing"]
            elif change == "truncated":
                doc["IsTruncated"] = True
            elif change == "extra":
                decisions[1]["EvalResourceDecision"] = "allowed"
            else:
                decisions[0]["EvalResourceDecision"] = "unknown"
            with self.subTest(change=change), self.assertRaises(ValueError):
                aws.decisions(doc)

    def test_a_real_difference_is_reported(self):
        def mismatch(documents):
            reply = response(documents)
            reply["EvaluationResults"][0]["ResourceSpecificResults"][0]["EvalResourceDecision"] = "implicitDeny"
            return reply

        report = aws.compare(mismatch)
        self.assertLess(report["matched"], report["total"])
        self.assertFalse(report["cases"][0]["decisions"][0]["match"])

    def test_only_fictional_objects_are_sent_and_cli_errors_are_redacted(self):
        settings = next(aws.fixtures())[1]
        docs = aws.policy_documents(settings, "release-operator")
        self.assertEqual(len(docs), 3)
        for doc in docs:
            for statement in json.loads(doc)["Statement"]:
                self.assertIn(statement["Action"], ["s3:GetObject", "s3:PutObject"])
                self.assertIn(statement["Resource"], aws.RESOURCES)
                self.assertNotIn("*", statement["Resource"])
        result = subprocess.CompletedProcess([], 1, stderr=b"An error occurred (AccessDenied) internal details")
        with patch("verify_iam_aws.subprocess.run", return_value=result) as run:
            with self.assertRaisesRegex(ValueError, "AccessDenied") as error:
                aws.simulate("training", docs)
            self.assertNotIn("internal details", str(error.exception))
            cmd = run.call_args.args[0]
            self.assertEqual(cmd[:5], ["aws", "iam", "simulate-custom-policy", "--profile", "training"])
            self.assertNotIn("release-operator", str(cmd))

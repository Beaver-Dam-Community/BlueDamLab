import copy
import itertools
import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path

import lab


class TrustConditionsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = lab.discover()["oidc-001"]
        module = runpy.run_path(str(folder / "grade.py"))
        cls.evaluate = staticmethod(module["grade"])
        cls.extra_trust = staticmethod(module["extra_trust"])
        cls.starter = json.loads((folder / "starter.json").read_text(encoding="utf-8"))
        cls.native = json.loads((folder / "trust-policy.json").read_text(encoding="utf-8"))

    def setUp(self):
        self.policy = copy.deepcopy(self.starter)
        self.conditions = self.policy["StringEquals"]
        self.aud = "token.actions.githubusercontent.com:aud"
        self.sub = "token.actions.githubusercontent.com:sub"
        self.trusted = self.conditions[self.sub][0]

    def results(self):
        return [item.passed for item in self.evaluate(self.policy)]

    def test_starter_accepts_more_than_intended(self):
        self.assertEqual(self.results(), [True, False, False, False, True, False])

    def test_equivalent_scalar_and_list_values(self):
        for audience in ("sts.amazonaws.com", ["sts.amazonaws.com"]):
            for subject in (self.trusted, [self.trusted]):
                with self.subTest(audience=audience, subject=subject):
                    self.conditions.update({self.aud: audience, self.sub: subject})
                    self.assertEqual(self.results(), [True] * 6)

    def test_non_sample_values_are_also_out_of_scope(self):
        self.conditions[self.aud] = "sts.amazonaws.com"
        self.conditions[self.sub] = [self.trusted, "repo:orchard@4100/retired@18:ref:refs/heads/main"]
        self.assertEqual(self.results(), [True, True, True, True, True, False])

    def test_missing_or_mislabeled_request_cannot_earn_a_denial(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "oidc-001"
            shutil.copytree(lab.discover()["oidc-001"], folder)
            source = folder / "requests.json"
            records = json.loads(source.read_bytes())
            original = records.pop("reused-name")
            self.assertEqual(original["aud"], records["approved-main"]["aud"])
            self.assertEqual(original["sub"].replace("@8306", "@7300"), self.trusted)
            for wrong in (None, records["approved-main"], records["neighbor-main"], records["test-audience"],
                          {"aud": "sts.amazonaws.com", "sub": ""}):
                with self.subTest(wrong=wrong):
                    records["reused-name"] = wrong
                    source.write_text(json.dumps(records), encoding="utf-8")
                    checks = lab.evaluate(folder, folder / "starter.json")
                    self.assertEqual([c.name for c in checks if c.status == "error"],
                                     ["Deploy under a reused repository name"])

    def test_wildcard_is_literal_and_cannot_allow_main(self):
        self.conditions[self.sub] = "*"
        self.assertFalse(self.results()[0])

    def test_statement_pairs_stay_together_and_deny_precedes_allow(self):
        statement = copy.deepcopy(self.native["Statement"])
        self.policy = {"Version": self.native["Version"], "Statement": [statement]}
        self.assertEqual(self.results(), [True] * 5 + [False])
        preview = copy.deepcopy(statement)
        preview["Sid"] = "Preview"
        preview["Condition"]["StringEquals"] = {self.aud: "review-service", self.sub: "preview-job"}
        self.policy["Statement"].append(preview)
        deny = copy.deepcopy(statement)
        deny["Sid"] = "Retired"
        deny["Effect"] = "Deny"
        deny["Condition"]["StringEquals"] = {self.aud: "review-service", self.sub: [self.trusted, "preview-job"]}
        self.policy["Statement"].append(deny)
        for order in itertools.permutations((statement, preview, deny)):
            self.policy["Statement"] = list(order)
            self.assertEqual(self.results(), [True] * 6)
        deny["Condition"]["StringEquals"][self.sub] = self.trusted
        check = self.evaluate(self.policy)[-1]
        self.assertIn("aud=review-service, sub=preview-job", check.observed)
        self.policy["Statement"] = deny
        self.assertEqual(self.results(), [False] + [True] * 5)

    def test_claim_pairs_match_brute_force_for_small_policies(self):
        target = ("sts.amazonaws.com", self.trusted)
        audiences, subjects = (target[0], "review"), (target[1], "preview")
        possible = [(set(a), set(s)) for values in (1, 2) for a in itertools.combinations(audiences, values)
                    for count in (1, 2) for s in itertools.combinations(subjects, count)]
        groups = [()] + [(item,) for item in possible] + list(itertools.combinations(possible, 2))
        for allows, denies in itertools.product(groups, repeat=2):
            granted = {pair for a, s in allows for pair in itertools.product(a, s)}
            blocked = {pair for a, s in denies for pair in itertools.product(a, s)}
            extras = granted - blocked - {target}
            witness = self.extra_trust(allows, denies)
            if extras:
                self.assertIn(witness, extras)
            else:
                self.assertIsNone(witness)

    def test_unsupported_documents_report_input_errors(self):
        sample = self.native["Statement"]
        for row in (None, {}, {**sample, "Resource": "*"}, {**sample, "Principal": "*"},
                    {**sample, "Action": ["sts:AssumeRoleWithWebIdentity"]}, {**sample, "Sid": {}},
                    {**sample, "Effect": "deny"}, {**sample, "Condition": {"StringLike": {}}},
                    [sample, sample], []):
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.evaluate({**self.native, "Statement": row})

    def test_malformed_and_unsupported_conditions(self):
        for value in (None, [], ["ok", 123], {"unexpected": "value"}):
            with self.subTest(value=value):
                self.conditions[self.sub] = value
                with self.assertRaises(ValueError):
                    self.results()
        with self.assertRaises(ValueError):
            self.evaluate({"StringLike": self.starter["StringEquals"]})

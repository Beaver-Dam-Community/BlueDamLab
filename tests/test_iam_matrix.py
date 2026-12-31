"""Independent scoring oracle for every permission matrix in the first IAM shift."""

from itertools import product
import unittest

from incident import iam


class PermissionMatrix(unittest.TestCase):
    def test_all_assignments_and_actions(self):
        # Hold the findings and prevention choice fixed. Only the fifteen
        # checkboxes in the permission editor vary across these submissions.
        case = iam.case_file(0)
        grader = iam.load_grader(iam.FOLDER)
        draft = dict(iam.initial(case), event="EV-004", citations=["CM-02", "CM-03"],
                     sources=["access-desk", "shift-handover"], guardrail="matrix")
        policies = ["shift-handover", "release-desk", "access-desk"]
        roles = ["release-operator", "access-owner"]
        duties = ["view-status", "publish-release", "update-access"]
        read, publish, register = 1, 2, 4
        roster = (read | publish, read | register)

        def names(mask, labels):
            return [label for bit, label in enumerate(labels) if mask & (1 << bit)]

        def effective(grants, assigned):
            result = 0
            for index, policy in enumerate(grants):
                if assigned & (1 << index):
                    result |= policy
            return result

        passed = total = 0
        for settings in product(range(8), repeat=5):
            grants = settings[:3]
            attachments = settings[3:]
            draft["policy"] = {
                "policies": {name: names(mask, duties) for name, mask in zip(policies, grants)},
                "assignments": {role: names(mask, policies) for role, mask in zip(roles, attachments)},
            }
            rights = tuple(effective(grants, mask) for mask in attachments)
            release, access = rights
            clean = not any(mask & publish and mask & register for mask in grants)
            expected = {
                "Diagnosis": 20,
                "Containment": (0 if release & register else 20) + (0 if access & publish else 15),
                "Service continuity": (5 * bool(release & read) + 5 * bool(access & read)
                                       + 8 * bool(release & publish) + 7 * bool(access & register)),
                "Policy hygiene": 10 if clean else 0,
                "Prevention": 10,
            }
            result = iam.grade(case, draft, grader=grader)
            self.assertEqual({row["name"]: row["points"] for row in result["categories"]}, expected, settings)
            self.assertEqual(result["score"], sum(expected.values()), settings)
            self.assertIs(result["passed"], clean and rights == roster, settings)
            self.assertEqual(len(result["checks"]), 6)
            for row in result["checks"]:
                role = roles.index(row["role"])
                bit = 1 << duties.index(row["duty"])
                observed = "allow" if rights[role] & bit else "deny"
                self.assertEqual(row["observed"], observed, settings)
                self.assertIs(row["passed"], bool(rights[role] & bit) == bool(roster[role] & bit), settings)
            total += 1
            passed += result["passed"]

        self.assertEqual(total, 32768)
        self.assertEqual(passed, 120)

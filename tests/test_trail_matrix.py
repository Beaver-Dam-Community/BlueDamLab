"""Check TRAIL delivery and partial credit against a fixed roster of six duties."""

from itertools import product
import unittest

from incident import trail


class AuditMatrix(unittest.TestCase):
    def test_every_switch_setting_across_desk_fault_and_batch_rotations(self):
        # Each duty has a known owner. Do not classify the required reads and
        # writes with the same prefix matcher that is being tested.
        required = {
            ("Audit lead", "UpdateTrail"): True,
            ("Archivist", "GetObject"): False,
            ("Intake", "PutObject"): True,
            ("Reviewer", "GetObject"): True,
            ("Test desk", "PutObject"): False,
            ("Reviewer", "PutObject"): True,
        }
        total = passes = 0
        for seed, batch in product(range(9), range(1, 13)):
            case = trail.case_file(seed, batch)
            folder = case["target"]
            bucket = folder.split("/")[0]
            paths = [
                "", "arn:aws:s3:::", bucket, bucket + "/", folder[:-1], folder, folder.upper(),
                folder + "north/", folder + "*", folder + " ", case["sandbox"], case["archive"],
            ]
            # Use the authored diagnosis for this shift and vary only the selector.
            cause = ("read", "write", "path")[seed % 3]
            missing = case["source"][2 if cause == "write" else 3]["eventID"]
            for admin, reads, writes, prefix in product([False, True], [False, True], [False, True], paths):
                draft = dict(event=missing, cause=cause, management=admin, read=reads, write=writes, prefix=prefix)
                result = trail.evaluate(seed, draft, batch)
                delivered = {}
                example = (seed, batch, draft)
                for row in result["results"]:
                    event = row["event"]
                    key = event["actor"], event["eventName"]
                    selected = reads if key[1] == "GetObject" else writes
                    matched = bool(prefix) and event["resourceARN"][:len(prefix)] == prefix
                    recorded = admin if key[1] == "UpdateTrail" else selected and matched
                    self.assertIs(row["expected"], required[key], example)
                    self.assertIs(row["recorded"], recorded, example)
                    delivered[key] = recorded
                self.assertEqual(delivered.keys(), required.keys(), example)
                both_writes = delivered["Intake", "PutObject"] and delivered["Reviewer", "PutObject"]
                points = {
                    "First missing record": 10,
                    "Root cause": 10,
                    "Management continuity": 10 if admin else 0,
                    "Production reads": 15 if delivered["Reviewer", "GetObject"] else 0,
                    "Production writes": 15 if both_writes else 0,
                    "Archive boundary": 0 if delivered["Archivist", "GetObject"] else 10,
                    "Sandbox boundary": 0 if delivered["Test desk", "PutObject"] else 10,
                    "Future keys": 20 if prefix == folder else 0,
                }
                self.assertEqual({c["name"]: c["points"] for c in result["checks"]}, points, example)
                self.assertEqual(result["score"], sum(points.values()), example)
                self.assertIs(result["passed"], delivered == required and prefix == folder, example)
                total += 1
                passes += result["passed"]
        self.assertEqual((total, passes), (10368, 108))

"""Exercise the S3 demo with up to two copies and any final set of removals."""

from itertools import product
import unittest

from incident import recovery


class RecoveryMatrix(unittest.TestCase):
    def test_every_source_and_removal_with_up_to_two_copies(self):
        state = recovery.initial(None, demo=True)
        original = state["originals"]
        # The signed copy in this shift is r01. The first bad save is EV-004.
        # Model a stack of version IDs with a boolean for receipt equality.
        approved = original.index("local-r01")
        events = ["", "CT-02", "EV-002", "EV-003", "EV-004"]
        sources = ["", "r01", "r02", "r03"]
        total = passes = 0
        for copies in range(3):
            names = original + [f"local-copy-{i + 1}" for i in range(copies)]
            for refs in product(range(3), repeat=copies):
                matches = [name == "local-r01" for name in original] + [ref == approved for ref in refs]
                for kept in product([False, True], repeat=len(names)):
                    last = max((i for i, keep in enumerate(kept) if keep), default=-1)
                    correct = last >= 0 and matches[last]
                    remaining = sum(kept)
                    intact = all(kept[:3])
                    new = last >= 3
                    removed = [name for name, keep in zip(names, kept) if not keep]
                    versions = dict(state, copies=list(refs), removed=removed)
                    snapshot = recovery.local_snapshot(versions)
                    self.assertEqual(snapshot["current"], names[last] if last >= 0 else "")
                    for event, source in product(events, sources):
                        draft = dict(versions, event=event, choice=source)
                        result = recovery.evaluate(draft, snapshot)
                        expected = {
                            "Incident evidence": 10 if event == "EV-004" else 0,
                            "Recovery source": 10 if source == "r01" else 0,
                            "Approved contents": 30 if correct else 0,
                            "New current version": 10 if new else 0,
                            "Evidence intact": 20 if intact else 0,
                            "Neighboring object": 10,
                            "Dispatch reader": 10 if correct else 0,
                        }
                        case = (refs, removed, event, source)
                        self.assertEqual({c["name"]: c["points"] for c in result["checks"]}, expected, case)
                        self.assertEqual(result["versions"], remaining, case)
                        self.assertEqual(result["score"], sum(expected.values()), case)
                        self.assertIs(result["passed"], event == "EV-004" and source == "r01"
                                      and correct and intact and new, case)
                        total += 1
                        passes += result["passed"]
        self.assertEqual((total, passes), (6880, 10))

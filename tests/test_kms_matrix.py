"""Compare every selectable grant plan with an independent duty table."""

from itertools import product
from unittest import TestCase

from incident import kms


class GrantMatrix(TestCase):
    def test_every_grant_plan_on_each_desk_fault_and_verification_rotation(self):
        total = passes = 0
        # Desk and Kind are the two fixed labels. Each pair below is the
        # expected set of reads for Equals and Subset respectively.
        full, part, other, manifest = "full", "part", "neighbor", "manifest"
        all_reads = {full, part, other, manifest}
        permitted = {
            (False, False): (all_reads, all_reads),  # no constraint
            (False, True): (set(), {full, part, other}),
            (True, False): (set(), {full, part, manifest}),
            (True, True): ({full}, {full, part}),
        }
        results = {
            "First unexpected read": 10, "Grant behind the read": 10,
            "Full restore": 15, "Incremental restore": 15, "Other desk": 15,
            "Other record type": 15, "Retired exporter": 10, "Backup writer": 10,
        }
        self.assertEqual(kms.POINTS, results)
        for seed, batch in product(range(9), range(1, 7)):
            case = kms.case_file(seed, batch)
            self.assertEqual(case["desk"], ("Dispatch", "Claims", "Returns")[seed // 3])
            event = case["source"][2 + seed % 3]["id"]
            cause = ("legacy", "recovery", "bridge")[seed % 3]
            for toggles in product((False, True), repeat=7):
                recovery, desk, kind, bridge, legacy, writer, subset = toggles
                request = dict(recovery=recovery, desk=desk, kind=kind, bridge=bridge, legacy=legacy,
                               writer=writer, match="subset" if subset else "equals", event=event, grant=cause)
                grade = kms.evaluate(seed, request, batch)
                reads = permitted[desk, kind][int(subset)] if recovery else set()
                if bridge:
                    reads = all_reads
                expected = {
                    "write": "Sealed" if writer else "Denied",
                    "export": "Opened" if legacy else "Denied",
                    "retry": "Context mismatch" if full in reads else "Denied",
                    **{k: "Opened" if k in reads else "Denied" for k in all_reads},
                }
                sample = seed, batch, request
                self.assertEqual({r["duty"]: r["outcome"] for r in grade["results"]}, expected, sample)
                points = {
                    "First unexpected read": 10, "Grant behind the read": 10,
                    "Full restore": 15 if full in reads else 0,
                    "Incremental restore": 15 if part in reads else 0,
                    "Other desk": 0 if other in reads else 15,
                    "Other record type": 0 if manifest in reads else 15,
                    "Retired exporter": 0 if legacy else 10,
                    "Backup writer": 10 if writer else 0,
                }
                self.assertEqual({row["name"]: row["points"] for row in grade["checks"]}, points, sample)
                self.assertEqual(grade["score"], sum(points.values()), sample)
                self.assertIs(grade["passed"], reads == {full, part} and writer and not legacy, sample)
                total += 1
                passes += grade["passed"]
        self.assertEqual((total, passes), (6912, 54))

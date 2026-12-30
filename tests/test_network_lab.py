import copy
import io
import json
import runpy
import unittest
from contextlib import redirect_stdout

import lab


class NetworkRangeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        grader = lab.discover()["network-001"] / "grade.py"
        module = runpy.run_path(str(grader))
        cls.evaluate = staticmethod(module["grade"])
        cls.other_ports = staticmethod(module["other_ports"])
        cls.snapshot = json.loads(grader.with_name("security-groups.json").read_bytes())

    def outcomes(self, admin, web=("0.0.0.0/0",), extra=()):
        inbound = [{"port": 22, "source": cidr} for cidr in admin]
        inbound.extend({"port": 443, "source": cidr} for cidr in web)
        inbound.extend(extra)
        return [check.passed for check in self.evaluate({"inbound": inbound})]

    def test_equivalent_cidr_covers(self):
        self.assertEqual(self.outcomes(["10.24.8.0/24"]), [True] * 4)
        self.assertEqual(self.outcomes(
            ["10.24.8.128/25", "10.24.8.0/25", "10.24.8.32/27"],
            ["128.0.0.0/1", "0.0.0.0/1"],
        ), [True] * 4)

    def test_cli_trace_reports_the_matching_group_and_inclusive_port_and_address_boundaries(self):
        path = lab.discover()["network-001"] / "security-groups.json"
        for address, port, expected in (("192.0.2.0", "22", True), ("192.0.2.15", "24", True),
                                        ("192.0.2.16", "24", False), ("192.0.2.0", "25", False)):
            with self.subTest(address=address, port=port):
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(lab.main(["preview", "network-001", "--settings", str(path),
                                               "--connection", address, port]), 0)
                trace = json.loads(out.getvalue())
                self.assertEqual(trace["decision"], "allowed" if expected else "blocked")
                matches = [{"rule": "sg-000000000000000a2 rule 1", "first_port": 22, "last_port": 24,
                            "source": "192.0.2.0/28"}] if expected else []
                self.assertEqual(trace["matching_rules"], matches)

    def test_narrowing_can_break_vpn_or_public_web(self):
        self.assertEqual(self.outcomes(["10.24.8.128/25"]), [True, False, True, True])
        self.assertEqual(self.outcomes(["10.24.8.0/24"], ["0.0.0.0/1"]), [False, True, True, True])
        self.assertEqual(self.outcomes([], []), [False, False, True, True])

    def test_evidence_locates_the_first_gap_within_each_required_range(self):
        for admin, expected_count, first_gap in [
            (["10.24.7.0/24", "10.24.9.0/24"], 0, "10.24.8.0"),
            (["10.24.8.0/26", "10.24.8.128/25"], 192, "10.24.8.64"),
            (["10.24.8.0/25", "10.24.8.64/26"], 128, "10.24.8.128"),
            (["0.0.0.0/0"], 256, None),
        ]:
            with self.subTest(admin=admin):
                rules = [{"port": 443, "source": "0.0.0.0/1"}]
                rules.extend({"port": 22, "source": network} for network in admin)
                web, ssh, *_ = self.evaluate({"inbound": rules})
                self.assertIn("First uncovered address: 128.0.0.0.", web.evidence)
                self.assertIn(f"covers {expected_count} of 256", ssh.evidence)
                if first_gap is None:
                    self.assertNotIn("uncovered", ssh.evidence)
                else:
                    self.assertIn(f"First uncovered address: {first_gap}.", ssh.evidence)

    def test_outside_access_and_unrelated_ports_are_independent(self):
        self.assertEqual(self.outcomes(["10.24.8.0/23"]), [True, True, False, True])
        self.assertEqual(self.outcomes(["10.24.8.0/24", "192.0.2.77/32"]), [True, True, False, True])
        self.assertEqual(self.outcomes(["10.24.8.0/24"], extra=[{"port": 80, "source": "0.0.0.0/0"}]),
                         [True, True, True, False])

    def test_invalid_network_or_port_cannot_be_graded(self):
        for port, source in [(True, "0.0.0.0/0"), (65536, "0.0.0.0/0"), (22, "10.24.8.1/24"),
                             (443, "::/0"), (22, "any"), (22, None)]:
            with self.subTest(port=port, source=source), self.assertRaises(ValueError):
                self.evaluate({"inbound": [{"port": port, "source": source}]})

    def test_two_attached_groups_reveal_the_effective_source_and_service(self):
        snapshot = copy.deepcopy(self.snapshot)
        primary, maintenance = snapshot["SecurityGroups"]
        report = self.evaluate(snapshot)
        self.assertEqual([item.passed for item in report], [True, True, False, False])
        self.assertIn(maintenance["GroupId"] + " rule 1", report[2].evidence)
        self.assertIn("23-24", report[3].evidence)
        candidate = maintenance["IpPermissions"][0]
        candidate.update(IpProtocol="-1", FromPort=443, ToPort=443)
        self.assertIn("0-21, 23-442, 444-65535", self.evaluate(snapshot)[3].evidence)
        maintenance["IpPermissions"] = []
        self.assertTrue(all(item.passed for item in self.evaluate(snapshot)))
        primary["IpPermissions"][1]["IpRanges"] = [{"CidrIp": "10.24.8.0/25", "Description": "First shift"}]
        self.assertFalse(self.evaluate(snapshot)[1].passed)
        maintenance["IpPermissions"] = [{"IpProtocol": "6", "FromPort": 22, "ToPort": 22,
                                        "IpRanges": [{"CidrIp": "10.24.8.128/25"}], "Ipv6Ranges": []}]
        self.assertTrue(all(item.passed for item in self.evaluate(snapshot)))

    def test_port_interval_evidence_agrees_with_independent_enumeration(self):
        import itertools
        candidates = [(0, 1), (1, 21), (22, 22), (21, 24), (23, 441), (440, 445), (443, 443), (445, 446)]
        for n in range(len(candidates) + 1):
            for rows in itertools.combinations(candidates, n):
                wanted = {port for lo, hi in rows for port in range(lo, hi + 1)} - {22, 443}
                observed = set()
                for token in self.other_ports(rows):
                    limits = [int(x) for x in token.split("-")]
                    observed.update(range(limits[0], limits[-1] + 1))
                self.assertEqual(observed, wanted)

    def test_incomplete_or_out_of_scope_native_inputs_cannot_claim_a_pass(self):
        group1, group2 = self.snapshot["SecurityGroups"]
        row = group1["IpPermissions"][0]
        for rules in ([group1], [group1, group1], [{**group1, "GroupId": []}, group2], []):
            with self.subTest(groups=rules), self.assertRaises(ValueError):
                self.evaluate({"SecurityGroups": rules})
        for changes in ({"IpProtocol": "udp"}, {"Ipv6Ranges": [{"CidrIpv6": "::/0"}]},
                        {"PrefixListIds": [{}]}, {"UserIdGroupPairs": [{}]}, {"FromPort": True},
                        {"ToPort": 442}, {"ToPort": 65536}, {"IpRanges": []}, {"unexpected": 2},
                        {"IpRanges": [{"CidrIp": "10.0.1.0/255.255.255.0"}]},
                        {"IpProtocol": "-1", "FromPort": "22"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.evaluate({"SecurityGroups": [{**group1, "IpPermissions": [{**row, **changes}]}, group2]})

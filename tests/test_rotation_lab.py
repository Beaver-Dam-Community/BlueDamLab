import json
import unittest

import lab


class CredentialHandoverTest(unittest.TestCase):
    def test_worker_history_distinguishes_a_refresh_from_retaining_the_cached_binding(self):
        render = lab.event_renderer(lab.discover()["rotation-001"])
        settings = {"promote_when": "expected-read", "retire_previous": "after-promotion",
                    "worker_refresh": "on-denial"}
        ready, missing, neighbor = [json.loads(line) for line in render(settings).splitlines()]
        self.assertEqual(ready["cached_worker"], {
            "initial_version": "v1", "initial_read": "no record", "refreshed": True,
            "final_version": "v2", "final_read": "orders-verified-17",
        })
        self.assertEqual(missing["candidate_probe"], "no record")
        self.assertEqual(neighbor["candidate_probe"], "training-record-42")
        for held in (missing, neighbor):
            self.assertFalse(held["cached_worker"]["refreshed"])
            self.assertEqual(held["cached_worker"]["initial_read"], "orders-verified-17")
            self.assertEqual(held["fresh_worker"]["version"], "v1")

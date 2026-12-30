"""Offline tests for the versioned register investigation."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from incident.recovery import Recovery, initial, evaluate, local_snapshot, public, fixture, ROTATING, KEY
from incident.recovery_aws import Storage, bootstrap
from incident.store import Conflict


class RecoveryFlow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.ws = Recovery(self.root)

    def run_action(self, name, value=""):
        s = self.ws.view()
        return self.ws.action(dict(attempt=s["attempt"], revision=s["revision"], action=name, value=value))

    def assert_resumes(self, saved):
        # A fresh inventory has its own clock. The stored grade and its timestamps must survive.
        later = "2099-01-01T00:00:00+00:00"
        with patch("incident.recovery.timestamp", return_value=later):
            reopened = Recovery(self.root).view()
        expected = dict(saved, observation=dict(saved["observation"], observed=later))
        self.assertEqual(reopened, expected)

    def investigate(self):
        view = self.ws.view()
        incident = next(row for row in view["events"] if row[3] == KEY and row[1][:5] > view["signed"])
        source, = [v for v in view["versions"] if v["content"] == view["receipt"]]
        self.run_action("cite", incident[0])
        self.run_action("choose", source["ref"])
        return source["version"]

    def test_grade_repair_resume_and_restart(self):
        source = self.investigate()
        self.assertEqual(self.run_action("grade")["report"]["score"], 50)
        self.run_action("copy", self.ws.view()["versions"][-1]["version"])
        self.assertEqual(self.run_action("grade")["report"]["score"], 60)
        self.run_action("copy", source)
        view = self.run_action("grade")
        self.assertEqual(view["report"]["score"], 100)
        self.assertEqual(len(view["history"]), 3)
        self.assertEqual([h["points"]["Approved contents"] for h in view["history"]], [0, 0, 30])
        self.assertEqual([sum(h["points"].values()) for h in view["history"]], [50, 60, 100])
        self.assert_resumes(view)
        self.assertIsNone(self.run_action("choose", "r01")["report"])
        new = self.run_action("restart", "confirm")
        self.assertEqual(new["history"], [])
        self.assertEqual(new["attempt"], 2)

    def test_older_scores_only_gain_breakdowns_when_the_report_survives(self):
        import sqlite3
        from contextlib import closing
        first = self.run_action("grade")
        second = self.run_action("grade")
        with closing(sqlite3.connect(self.ws.db)) as db, db:
            state = self.ws._read(db)
            for entry in state["history"]:
                entry.pop("points")
            db.execute("UPDATE runs SET data=?", (json.dumps(state),))
        edited = self.run_action("choose", "r02")
        self.assertIsNone(edited["report"])
        self.assertNotIn("points", edited["history"][0])
        self.assertEqual(edited["history"][0]["score"], first["report"]["score"])
        self.assertEqual(edited["history"][1]["points"], second["history"][1]["points"])
        self.assert_resumes(edited)

    def test_deleting_latest_or_original_cannot_pass(self):
        source = self.investigate()
        versions = self.ws.view()["versions"]
        self.run_action("remove", versions[-1]["version"])
        self.assertEqual(self.run_action("grade")["report"]["score"], 70 if source == versions[1]["version"] else 30)
        self.run_action("copy", source)
        self.assertEqual(self.run_action("grade")["report"]["score"], 80)
        self.run_action("remove", source)
        with self.assertRaises(ValueError):
            self.run_action("copy", source)

    def test_rotations_have_one_solution_and_reject_wrong_evidence(self):
        sources, fields, ids, times = set(), set(), set(), set()
        for i in range(120):
            state = initial(None)
            state["seed"] = ROTATING + i * 79199
            state["originals"] = ["local-r01", "local-r02", "local-r03"]
            view = public(state, None)
            receipt = view["receipt"]
            versions = [v["content"] for v in view["versions"]]
            self.assertEqual(versions.count(receipt), 1)
            self.assertNotEqual(versions[-1], receipt)
            self.assertEqual(len(set(fixture(state["seed"])[1])), 3)
            source = versions.index(receipt)
            field, = [k for k in receipt if versions[-1][k] != receipt[k]]
            event, = [row for row in view["events"] if row[1][:5] > view["signed"] and row[3] == KEY]
            self.assertEqual(event[4], "r03")
            self.assertEqual(sorted(view["events"], key=lambda e: e[1]), view["events"])
            sources.add(source)
            fields.add(field)
            ids.add(event[0])
            times.add(view["signed"])
            state.update(event=event[0], choice=view["versions"][source]["ref"], copies=[source])
            snap = local_snapshot(state)
            self.assertEqual(evaluate(state, snap)["score"], 100)
            self.assertEqual(evaluate(dict(state, choice="r03"), snap)["score"], 90)
            self.assertEqual(evaluate(dict(state, event=view["events"][0][0]), snap)["score"], 90)
            self.assertEqual(evaluate(state, local_snapshot(dict(state, copies=[1-source])))["score"], 60)
        self.assertEqual(sources, {0, 1})
        self.assertEqual(fields, {"dock", "crates", "seal"})
        self.assertEqual(len(ids), 4)
        self.assertGreater(len(times), 10)

    def test_first_incorrect_save_can_precede_another_bad_save(self):
        cases, incidents, approved = set(), set(), set()
        for i in range(120):
            with patch("incident.recovery.secrets.randbelow", return_value=i * 79199):
                state = initial(None)
            view = public(state, None)
            versions = view["versions"]
            saves = [e for e in view["events"] if e[3] == KEY]
            self.assertEqual([v["ref"] for v in versions], [e[4] for e in saves])
            self.assertEqual([v["version"] for v in versions], ["local-" + e[4] for e in saves])
            source, = [j for j, v in enumerate(versions) if v["content"] == view["receipt"]]
            post = [e for e in saves if e[1][:5] > view["signed"]]
            cases.add(len(post))
            incidents.add(post[0][4])
            approved.add(versions[source]["ref"])
            state.update(event=post[0][0], choice=versions[source]["ref"], copies=[source])
            snap = local_snapshot(state)
            report = evaluate(state, snap)
            self.assertTrue(report["passed"])
            self.assertEqual(report["inventory"]["timeline"][-1]["matches"], state["choice"])
            for row in view["events"]:
                if row != post[0]:
                    self.assertEqual(evaluate(dict(state, event=row[0]), snap)["score"], 90)
            self.assertEqual(evaluate(state, local_snapshot(dict(state, copies=[2])))["score"], 60)
            if len(post) == 2:
                a, b = [v["content"] for v in versions[1:]]
                field, = [k for k in a if a[k] != view["receipt"][k]]
                self.assertEqual(a[field], b[field])
                self.assertNotEqual(a, b)
        self.assertEqual(cases, {1, 2})
        self.assertEqual(incidents, {"r01", "r02", "r03"})
        self.assertEqual(approved, incidents)

    def test_stale_invalid_or_cross_mode_requests(self):
        self.run_action("cite", "EV-003")
        with self.assertRaises(Conflict):
            self.ws.action(dict(attempt=1, revision=0, action="copy", value="local-r02"))
        for op, value in [("deploy", "confirm"), ("remove", "local-status"), ("grade", "100"),
                          ("choose", "r04"), ("end", "confirm"), ("restart", "")]:
            with self.assertRaises(ValueError):
                self.run_action(op, value)
        self.ws = Recovery(self.root, ("demo", "ap-northeast-2"))
        self.assertEqual(self.ws.view()["event"], "")
        for op, value in [("copy", "local-r02"), ("grade", ""), ("seed", "confirm"), ("deploy", "")]:
            with self.assertRaises(ValueError):
                self.run_action(op, value)

    def test_evidence_and_independent_service_failures(self):
        s = initial(None)
        s.update(seed=999999, event="EV-004", choice="r02", copies=[1])
        self.assertEqual(public(s, None)["signed"], "08:49")
        self.assertEqual(fixture(s["seed"])[1][1],
                         b'{\n  "release": "REL-204",\n  "dock": "East",\n  "crates": 21,\n  "seal": "NL-1999"\n}\n')
        snap = local_snapshot(s)
        self.assertTrue(evaluate(s, snap)["passed"])
        for name, value in [("reader", None), ("sibling", "other"), ("status", b"changed"),
                            ("status_count", 2), ("versioning", False), ("markers", 1)]:
            with self.subTest(name=name):
                self.assertFalse(evaluate(s, dict(snap, **{name: value}))["passed"])
        snap["records"]["local-r01"] = b"tampered"
        self.assertEqual(evaluate(s, snap)["score"], 80)

    def test_rejected_creation_never_adopts_an_existing_bucket(self):
        self.ws = Recovery(self.root, ("training", "ap-northeast-2"))
        storage = object.__new__(Storage)
        storage.region = "ap-northeast-2"
        storage.account = "123456789012"
        storage.s3 = MagicMock()
        storage.sts = MagicMock()
        failure = RuntimeError()
        failure.response = {"Error": {"Code": "BucketAlreadyExists"}}
        storage.s3.create_bucket.side_effect = failure

        def factory(aws, env):
            storage.env = env
            return storage
        with patch("incident.recovery_aws.Storage", side_effect=factory):
            result = self.run_action("deploy", "confirm:123456789012")
        self.assertEqual(result["env"]["phase"], "idle")
        self.assertNotIn("bucket", result["env"])
        storage.s3.put_bucket_tagging.assert_not_called()

    def test_preflight_checks_reader_without_disclosing_credentials_or_creating_resources(self):
        self.ws = Recovery(self.root, ("training", "ap-northeast-2"))
        before = self.ws.view()
        storage = object.__new__(Storage)
        storage.account = "123456789012"
        storage.s3 = MagicMock()
        storage.sts = MagicMock()
        storage.sts.assume_role.return_value = {"Credentials": {"SessionToken": "mock-secret"}}
        with patch("incident.recovery_aws.Storage", return_value=storage):
            self.assertEqual(self.run_action("preflight"), dict(before, verifiedAccount=storage.account))
            self.assertEqual(self.ws.view(), before)
            storage.sts.assume_role.side_effect = RuntimeError("untrusted error")
            with self.assertRaisesRegex(ValueError, "CDL-S3003-Reader"):
                self.run_action("preflight")
            with self.assertRaisesRegex(ValueError, "CDL-S3003-Reader"):
                self.run_action("deploy", "confirm:123456789012")
        storage.s3.create_bucket.assert_not_called()
        self.assertEqual(self.ws.view(), before)

    def test_refresh_is_read_only_and_does_not_expose_unknown_bytes(self):
        import sqlite3
        from contextlib import closing
        for value in ("", "confirm"):
            with self.assertRaises(ValueError):
                self.run_action("refresh", value)
        self.ws = Recovery(self.root, ("training", "ap-northeast-2"))
        for phase in ("idle", "warming", "attention", "deleted", "ready"):
            state = initial(None)
            state["env"] = {"phase": phase, "account": "123456789012"}
            with closing(sqlite3.connect(self.ws.db)) as db, db:
                db.execute("UPDATE runs SET data = ?", (json.dumps(state),))
            before = self.ws.view()
            with patch("incident.recovery_aws.Storage") as storage:
                if phase != "ready":
                    with self.assertRaises(ValueError):
                        self.run_action("refresh")
                    storage.assert_not_called()
                    continue
                snap = local_snapshot(state)
                del snap["records"]["local-r01"]
                snap["records"]["other"] = b"private file bytes"
                snap.update(current="other", markers=1, versioning=False)
                storage.return_value.snapshot.return_value = snap
                preview = self.run_action("refresh")
                storage.return_value.snapshot.assert_called_once_with(check_reader=False)
                self.assertNotIn("private file bytes", json.dumps(preview))
                inv = preview["observation"]
                self.assertIsNone(inv["timeline"][-1]["matches"])
                self.assertCountEqual(inv["intact"], ["r02", "r03"])
                self.assertFalse(inv["versioning"])
                self.assertEqual(inv["markers"], 1)
                self.assertEqual(self.ws.view(), before)
                storage.return_value.snapshot.side_effect = RuntimeError("private error")
                with self.assertRaisesRegex(ValueError, "No score"):
                    self.run_action("refresh")
                self.assertEqual(self.ws.view(), before)

    def test_role_limits(self):
        resources = bootstrap("training")["Resources"]
        restorer = json.dumps(resources["Restorer"])
        self.assertNotIn("Delete", restorer)
        self.assertNotIn("PutBucket", restorer)
        self.assertNotIn("PutObject", json.dumps(resources["Reader"]))
        self.assertIn("s3:GetObjectVersion", restorer)
        ownership = "s3:GetBucketOwnershipControls"
        self.assertEqual(json.dumps(resources).count(ownership), 1)
        statements = resources["Restorer"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"]
        grant, = [rule for rule in statements if ownership in rule["Action"]]
        self.assertEqual(grant["Effect"], "Allow")
        for action in ("s3:GetEncryptionConfiguration", "s3:GetBucketDefaultStorageClass",
                       "s3:GetBucketObjectLockConfiguration"):
            self.assertIn(action, grant["Action"])
            self.assertEqual(json.dumps(resources).count(action), 1)
        self.assertNotIn("s3:PutBucketObjectLockConfiguration", json.dumps(resources))
        self.assertTrue(all(a.startswith(("s3:List", "s3:Get")) for a in grant["Action"]))
        self.assertEqual(grant["Resource"], [{"Fn::Sub": "arn:aws:s3:::cdl-s3003-${AWS::AccountId}-????????????????"}])
        self.assertEqual([r["Resource"] for r in statements if "s3:PutObject" in r["Action"]],
                         [[{"Fn::Sub": "arn:aws:s3:::cdl-s3003-${AWS::AccountId}-????????????????/register.json"}]])
        with self.assertRaises(ValueError):
            bootstrap("bad/path")

    def test_cleanup_stops_on_foreign_versions(self):
        client = object.__new__(Storage)
        client.env = {"bucket": "test"}
        client.s3 = MagicMock()
        client.account = "123456789012"
        client.s3.list_object_versions.return_value = {"Versions": [{"Key": "private", "VersionId": "id"}]}
        s = initial(None)
        with self.assertRaises(ValueError):
            client.end(s)
        client.s3.list_object_versions.return_value = {"Versions": [{"Key": KEY, "VersionId": "id"}]}
        with patch.object(client, "read", return_value=b"unexpected"), self.assertRaises(ValueError):
            client.end(s)
        client.s3.delete_object.assert_not_called()
        client.s3.delete_bucket.assert_not_called()

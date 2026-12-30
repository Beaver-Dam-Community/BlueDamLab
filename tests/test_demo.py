"""The presenter path must use real graders without touching saved practice."""
import io
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import lab
from incident.recovery import Recovery
from incident.server import make_server


class DemoTest(unittest.TestCase):
    def test_demo_uses_a_fresh_folder_and_cleans_up_on_interrupt(self):
        roots = []

        def interrupt(server):
            roots.append(Path(server.store.db).parent)
            self.assertTrue(roots[-1].is_dir())
            self.assertIsNone(server.store.state()["report"])
            raise KeyboardInterrupt

        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()) as output:
            saved = Path(tmp) / ".lab"
            with patch("incident.server.ThreadingHTTPServer.serve_forever", interrupt):
                for _ in range(2):
                    self.assertEqual(lab.main(["demo"], workspace=saved), 0)
                    self.assertFalse(roots[-1].exists())
                    self.assertFalse(saved.exists())
            self.assertNotEqual(*roots)
            self.assertIn("Ctrl+C discards", output.getvalue())

    def test_demo_refuses_persistent_and_aws_options(self):
        with TemporaryDirectory() as tmp, redirect_stderr(io.StringIO()):
            root = Path(tmp) / "practice"
            self.assertEqual(lab.main(["--workspace", str(root), "demo"]), 2)
            with self.assertRaises(SystemExit) as exc:
                lab.main(["demo", "--aws-console"])
            self.assertEqual(exc.exception.code, 2)
            for options in ({"aws": ("demo", "region")}, {"recovery_aws": ("demo", "region")}, {"console": True}):
                with self.assertRaisesRegex(ValueError, "offline only"):
                    make_server(root, demo=True, **options)
            self.assertFalse(root.exists())

    def test_first_demo_shift_and_standard_grade_progression(self):
        with TemporaryDirectory() as tmp:
            session = Recovery(Path(tmp), demo=True)
            original = session.view()
            self.assertEqual(original["mode"], "local")
            self.assertEqual(original["history"], [])
            self.assertEqual(original["revision"], 0)
            approved, wrong, latest = original["versions"]
            self.assertEqual(approved["content"], original["receipt"])
            self.assertEqual(approved["content"]["dock"], "East")
            self.assertEqual(wrong["content"], dict(original["receipt"], dock="West"))
            self.assertNotEqual(wrong["content"]["seal"], latest["content"]["seal"])
            event = next(e for e in original["events"] if e[-1] == wrong["ref"])
            self.assertGreater(event[1][:5], original["signed"])

            def act(action, value=""):
                view = session.view()
                return session.action(dict(action=action, value=value, attempt=view["attempt"],
                                           revision=view["revision"]))

            act("cite", event[0])
            act("choose", approved["ref"])
            self.assertEqual(act("grade")["report"]["score"], 50)
            act("copy", wrong["version"])
            self.assertEqual(act("grade")["report"]["score"], 60)
            act("copy", approved["version"])
            self.assertTrue(act("grade")["report"]["passed"])
            act("remove", wrong["version"])
            final = act("grade")
            self.assertEqual([h["score"] for h in final["history"]], [50, 60, 100, 80])
            self.assertEqual([c["name"] for c in final["report"]["checks"] if not c["passed"]],
                             ["Evidence intact"])
            self.assertEqual(Recovery(Path(tmp), demo=True).view()["history"], final["history"])

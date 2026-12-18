import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from activity import assess, proposal_diff
from economics import ARMS, evaluate, per_thousand, required_hosts
from runner import CFG, Runner, persist


class LabTests(unittest.TestCase):
    def setUp(self):
        self.cfg = json.loads(CFG.read_text())
        self.rows = [
            dict(
                arm=a,
                rep=1,
                profile=k,
                requests=100,
                success=100,
                errors=0,
                cpu_ms=1000 if a != "launch" else 1500,
                p99_ms=80,
                discovery=100,
                hedges=20,
                checksum="same" if a != "current" else "old",
                worker_s=3,
            )
            for k, p in self.cfg["profiles"].items()
            if p["hours"]
            for a in ARMS
        ]

    def test_price(self):
        self.assertEqual(per_thousand(self.rows[0]), 10)
        self.assertEqual(required_hosts(1, 1000, self.cfg), 24)
        self.assertEqual(required_hosts(10, 14800, self.cfg), 29)
        report = evaluate(self.rows, self.cfg)
        self.assertEqual(report["decision"], "Canary eligible")
        self.assertEqual(report["avoided"], (43 - 29) * 144 + (28 - 24) * 96)
        self.assertAlmostEqual(report["net_at_cap"], report["avoided"] - 2000 - 0.012)

    def test_early_stop(self):
        self.assertEqual(evaluate(self.rows[:-1], self.cfg)["decision"], "Incomplete")
        self.assertEqual(evaluate(self.rows[:3], self.cfg)["decision"], "Incomplete")
        for field, val in [
            ("checksum", "diff"),
            ("discovery", 90),
            ("errors", 1),
            ("p99_ms", 101),
            ("cpu_ms", 3000),
        ]:
            with self.subTest(field=field):
                rows = self.rows[:-1] + [{**self.rows[-1], field: val}]
                self.assertEqual(evaluate(rows, self.cfg)["decision"], "Hold")

    def test_team(self):
        self.assertIn("defaultDepth = 60", proposal_diff())
        self.assertEqual(len(assess(["grocery/./search.go"])["overlap"]), 1)
        self.assertFalse(assess(["grocery/search.go"], False)["overlap"])
        with self.assertRaises(ValueError):
            assess(["../file"])

    def test_recover(self):
        with TemporaryDirectory() as tmp:
            w = Path(tmp)
            a = Runner(w)
            a.action("reserve")
            self.assertTrue(Runner(w).capacity()["priority"])
            with self.assertRaisesRegex(ValueError, "reservation"):
                a.start()
            a.action("release")
            key = "run-example"
            (w / key).mkdir()
            persist(
                w / key / "state.json",
                dict(
                    id=key,
                    started="then",
                    engine=a.engine,
                    signature="old",
                    n=100,
                    reps=1,
                    events=[],
                    rows=self.rows[:3],
                    status="running",
                ),
            )
            b = Runner(w)
            self.assertEqual(b.current["status"], "paused")
            self.assertEqual(b.current["rows"], self.rows[:3])
            with patch("runner.identify", return_value=("new", {})):
                with self.assertRaisesRegex(ValueError, "Inputs changed"):
                    b.start(resume=True)
            with self.assertRaisesRegex(ValueError, "Invalid run ID"):
                b.get("run-../../escape")


if __name__ == "__main__":
    unittest.main()

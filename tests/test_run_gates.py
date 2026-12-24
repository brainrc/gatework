"""run_gates.py: a run's stages and gates from its size and `brainrc risk` (brainrc #420)."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills/brainrc-gatework/scripts/run_gates.py"


def mask(*args: str) -> dict:
    out = subprocess.run([sys.executable, str(SCRIPT), "mask", *args], capture_output=True, text=True,
                         check=True)
    return json.loads(out.stdout)


class RunGatesTest(unittest.TestCase):
    def test_a_trivial_docs_run_asks_once_at_deliver(self):
        for risk in ("low", "medium", "unknown"):
            with self.subTest(risk=risk):
                self.assertEqual(mask("trivial", "--risk", risk)["gates"], ["deliver"])

    def test_a_one_line_hook_change_goes_through_spec_plan_and_deliver(self):
        for size in ("trivial", "small"):
            with self.subTest(size=size):
                got = mask(size, "--risk", "high")
                self.assertEqual(got["gates"], ["spec", "plan", "deliver"])
                self.assertIn("plan", got["stages"])
                self.assertEqual(got["skipped"], {})

    def test_low_risk_skips_a_standard_runs_plan_gate_but_keeps_its_plan(self):
        got = mask("standard", "--risk", "low")
        self.assertEqual(got["gates"], ["spec", "deliver"])
        self.assertIn("plan", got["stages"])
        self.assertEqual(got["skipped"], {"plan": "low risk"})

    def test_medium_or_unknown_risk_keeps_the_size_mask(self):
        for size, gates in (("small", ["spec", "deliver"]), ("standard", ["spec", "plan", "deliver"])):
            for risk in ("medium", "unknown"):
                with self.subTest(size=size, risk=risk):
                    self.assertEqual(mask(size, "--risk", risk)["gates"], gates)
        self.assertEqual(mask("small")["risk"], "unknown")

    def test_a_large_run_stops_after_spec_whatever_the_risk(self):
        for risk in ("low", "high"):
            with self.subTest(risk=risk):
                got = mask("large", "--risk", risk)
                self.assertEqual((got["stages"], got["gates"]), (["intake", "spec"], ["spec"]))

    def test_a_bad_argument_exits_2(self):
        for args in (["huge"], ["small", "--risk", "extreme"]):
            with self.subTest(args=args):
                done = subprocess.run([sys.executable, str(SCRIPT), "mask", *args], capture_output=True,
                                      text=True, check=False)
                self.assertEqual(done.returncode, 2)


if __name__ == "__main__":
    unittest.main()

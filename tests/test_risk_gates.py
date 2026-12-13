"""risk_gates.py (brainrc/brainrc#420, #421): gates from size and risk, and the low-risk watch push.
A trivial docs run asks once (Deliver); a one-line hook change goes through Spec, Plan and Deliver;
a low-risk in-scope fix pushes without the Push gate, and one that raises the risk asks."""
import contextlib
import importlib.util
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import CORE, ROOT

SCRIPT = ROOT / "skills/brainrc-gatework/scripts/risk_gates.py"
_spec = importlib.util.spec_from_file_location("risk_gates", SCRIPT)
risk_gates = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(risk_gates)
HAS_RISK = (CORE / "brainrc" / "risk.py").is_file()


class MaskTest(unittest.TestCase):
    def test_trivial_low_asks_once(self):
        self.assertEqual(risk_gates.mask("trivial", "low")["gates"], ["deliver"])

    def test_high_risk_keeps_every_gate_however_small(self):
        for size in ("trivial", "small", "standard"):
            with self.subTest(size=size):
                m = risk_gates.mask(size, "high")
                self.assertEqual(m["gates"], ["spec", "plan", "deliver"])
                self.assertIn("plan", m["stages"])
        self.assertEqual(risk_gates.mask("large", "high")["gates"], ["spec"])

    def test_low_medium_and_unknown_follow_the_size(self):
        for risk in ("low", "medium", "unknown"):
            for size, gates in risk_gates.GATES.items():
                with self.subTest(risk=risk, size=size):
                    self.assertEqual(risk_gates.mask(size, risk)["gates"], gates)

    def test_sizing_md_mask_matches_the_script(self):
        text = (ROOT / "skills/brainrc-gatework/references/sizing.md").read_text(encoding="utf-8")
        table = text.split("## Stage mask", 1)[1]
        for size, gates in risk_gates.GATES.items():
            row = next(ln for ln in table.splitlines() if ln.startswith(f"| {size} |"))
            named = [g.strip().split(" ")[0].lower() for g in row.split("|")[3].split(",") if "stop" not in g]
            self.assertEqual(named, gates, row)

    def test_unreadable_risk_file_is_unknown(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        (tmp / "bad.json").write_text("{", encoding="utf-8")
        (tmp / "odd.json").write_text('{"level": "extreme"}', encoding="utf-8")
        for path in (None, "-", str(tmp / "missing.json"), str(tmp / "bad.json"), str(tmp / "odd.json")):
            self.assertEqual(risk_gates.level(path), "unknown")


class PushTest(unittest.TestCase):
    def test_low_in_scope_fix_on_draft_skips_the_gate(self):
        self.assertEqual(risk_gates.push("low", "low", True, ["docs/a.md"], ["docs/a.md", "docs/b.md"]), "skip")

    def test_everything_else_asks(self):
        cases = {
            "sized medium": ("medium", "low", True, ["a"], ["a"]),
            "sized unknown": ("unknown", "low", True, ["a"], ["a"]),
            "fix raises risk": ("low", "high", True, ["a"], ["a"]),
            "fix unknown": ("low", "unknown", True, ["a"], ["a"]),
            "not a draft": ("low", "low", False, ["a"], ["a"]),
            "out of scope": ("low", "low", True, ["a", "b"], ["a"]),
            "nothing to push": ("low", "low", True, [], ["a"]),
            "tests only": ("low", "low", True, ["tests/test_a.py"], ["tests/test_a.py"], {"tests/test_a.py"}),
        }
        for name, args in cases.items():
            with self.subTest(case=name):
                self.assertTrue(risk_gates.push(*args).startswith("gate: "))

    def test_a_fix_that_also_changes_a_test_asks(self):
        self.assertEqual(risk_gates.push("low", "low", True, ["docs/a.md", "tests/test_a.py"],
                                         ["docs/a.md", "tests/test_a.py"], {"tests/test_a.py"}),
                         "gate: the fix changes tests: tests/test_a.py")
        self.assertEqual(risk_gates.push("low", "low", True, ["docs/a.md"], ["docs/a.md", "tests/test_a.py"],
                                         {"tests/test_a.py"}), "skip")

    def test_test_paths_come_from_brainrcs_tests_class(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        after = tmp / "after.json"
        after.write_text(json.dumps({"level": "low", "reasons": [
            {"class": "docs", "paths": ["docs/a.md"]}, {"class": "tests", "paths": ["tests/test_a.py"]}]}))
        self.assertEqual(risk_gates.test_paths(str(after)), {"tests/test_a.py"})
        self.assertEqual(risk_gates.test_paths(str(tmp / "missing.json")), set())
        code, out = CliTest.run_script(self, "push", "--before", str(after), "--after", str(after), "--draft",
                                       "--fix", "tests/test_a.py", "--scope", "tests/test_a.py")
        self.assertEqual((code, out), (0, "gate: the fix changes tests: tests/test_a.py\n"))


class CliTest(unittest.TestCase):
    def run_script(self, *args: str) -> tuple[int, str]:
        p = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)
        return p.returncode, p.stdout

    def test_mask_prints_json(self):
        code, out = self.run_script("mask", "small")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"size": "small", "risk": "unknown", "mask": "small",
                                           "stages": risk_gates.STAGES["small"], "gates": ["spec", "deliver"]})

    def test_usage_error_is_2(self):
        self.assertEqual(self.run_script("mask", "huge")[0], 2)

    @unittest.skipUnless(HAS_RISK, "this brainrc core has no `brainrc risk` yet")
    def test_with_brainrc_risk(self):
        """The issue's two runs, graded by core's own brainrc risk on planned paths."""
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        for name, paths, size, gates in (("docs", ["docs/usage.md"], "trivial", ["deliver"]),
                                         ("hook", ["overrides/claude/hooks/guard_outward.py"], "trivial",
                                          ["spec", "plan", "deliver"])):
            with self.subTest(run=name):
                out = subprocess.run([sys.executable, str(CORE / "scripts" / "brainrc.py"), "risk", "--json", *paths],
                                     capture_output=True, text=True, check=True).stdout
                (tmp / f"{name}.json").write_text(out, encoding="utf-8")
                code, mask = self.run_script("mask", size, "--risk", str(tmp / f"{name}.json"))
                self.assertEqual(json.loads(mask)["gates"], gates)
        code, out = self.run_script("push", "--before", str(tmp / "docs.json"), "--after", str(tmp / "hook.json"),
                                    "--draft", "--fix", "overrides/claude/hooks/guard_outward.py",
                                    "--scope", "overrides/claude/hooks/guard_outward.py")
        self.assertEqual((code, out), (0, "gate: with this fix the diff is high risk\n"))


if __name__ == "__main__":
    unittest.main()

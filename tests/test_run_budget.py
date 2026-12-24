"""run_budget.py: parse a --budget value and check a run's or a campaign's spend against it (#20)."""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills/brainrc-gatework/scripts/run_budget.py"
NOW = "2026-12-01T12:00:00Z"


class RunBudgetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.specs = self.tmp / "specs"
        self.run = self.specs / "001-demo"
        self.run.mkdir(parents=True)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.env = {**os.environ, "PATH": str(self.bin)}

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def call(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                              env=self.env, check=False)

    def state(self, budget, started="2026-12-01T10:00:00Z", gates=None, ref="local:tickets/001.md", run=None):
        (run or self.run).mkdir(parents=True, exist_ok=True)
        (run or self.run).joinpath("state.json").write_text(json.dumps(
            {"ticket": {"ref": ref}, "budget": budget, "metrics": {"started_at": started, "gates": gates or {}}}))

    def test_parse(self):
        p = self.call("parse", "tokens=2e6, usd=20.5,minutes=120")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), {"minutes": 120, "tokens": 2000000, "usd": 20.5})

    def test_parse_refuses_bad_values(self):
        for value in ("", "hours=2", "minutes", "minutes=0", "minutes=-5", "usd=x", "minutes=1,minutes=2",
                      "minutes=0.4", "usd=nan", "tokens=inf"):
            with self.subTest(value=value):
                p = self.call("parse", value)
                self.assertEqual(p.returncode, 2, p.stdout)
                self.assertIn("run_budget:", p.stderr)

    def test_minutes_within_and_over(self):
        self.state({"minutes": 180})
        p = self.call("check", str(self.run), "--now", NOW)
        self.assertEqual((p.returncode, p.stdout), (0, "ok minutes 120/180\n"))
        self.state({"minutes": 60})
        p = self.call("check", str(self.run), "--now", NOW)
        self.assertEqual((p.returncode, p.stdout), (3, "exceeded minutes 120/60\n"))

    def test_gate_waits_dont_count(self):
        self.state({"minutes": 60}, gates={"spec": {"presented_at": "2026-12-01T10:30:00Z",
                                                    "approved_at": "2026-12-01T11:30:00Z"},
                                           "plan": {"presented_at": "2026-12-01T11:45:00Z"}})
        p = self.call("check", str(self.run), "--now", NOW)  # 120 less the spec wait and the open plan gate
        self.assertEqual((p.returncode, p.stdout), (0, "ok minutes 45/60\n"))

    def test_the_clock_stops_at_the_deliver_gate(self):
        # Review of gatework #30: a watch resumed the next day read "exceeded minutes 1415/240".
        self.state({"minutes": 240}, gates={"deliver": {"presented_at": "2026-12-01T11:00:00Z",
                                                        "approved_at": "2026-12-01T11:05:00Z"}})
        p = self.call("check", str(self.run), "--now", "2026-12-02T09:35:00Z")
        self.assertEqual((p.returncode, p.stdout), (0, "ok minutes 60/240\n"))

    def test_reported_tokens_and_usd(self):
        self.state({"tokens": 1000, "usd": 2})
        p = self.call("check", str(self.run), "--tokens", "500", "--usd", "2.5", "--now", NOW)
        self.assertEqual((p.returncode, p.stdout), (3, "ok tokens 500/1000\nexceeded usd 2.50/2.00\n"))

    def test_without_a_figure_a_limit_is_unchecked(self):
        self.state({"tokens": 1000})
        p = self.call("check", str(self.run), "--now", NOW)
        self.assertEqual((p.returncode, p.stdout), (0, "unchecked tokens limit 1000: no figure\n"))

    def test_ccusage_gives_an_upper_bound(self):
        script = self.bin / "ccusage.py"
        script.write_text("import json\nprint(json.dumps({'totals': {'totalTokens': 5000, 'totalCost': 1.25}}))\n")
        if os.name == "nt":  # Windows runs a .bat found on PATH, not a #! script
            (self.bin / "ccusage.bat").write_text(f'@"{sys.executable}" "{script}" %*\n')
        else:
            fake = self.bin / "ccusage"
            fake.write_text(f"#!{sys.executable}\n" + script.read_text())
            fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        self.state({"tokens": 4000})
        p = self.call("check", str(self.run), "--now", NOW)
        self.assertEqual(p.returncode, 3, p.stdout)
        self.assertEqual(p.stdout, "exceeded tokens 5000/4000 (ccusage, whole days: an upper bound)\n")

    def test_no_budget(self):
        self.state({})
        p = self.call("check", str(self.run), "--now", NOW)
        self.assertEqual((p.returncode, p.stdout), (0, "no budget set\n"))

    def test_a_campaign_budget_covers_its_members(self):
        camp = self.specs / "campaign-epic"
        camp.mkdir()
        (camp / "campaign.json").write_text(json.dumps({
            "ref": "local:tickets/epic.md", "started_at": "2026-12-01T09:00:00Z", "budget": {"minutes": 160},
            "members": [{"ref": "local:tickets/a.md"}, {"ref": "local:tickets/b.md"}]}))
        wait = {"spec": {"presented_at": "2026-12-01T09:10:00Z", "approved_at": "2026-12-01T09:40:00Z"}}
        start = "2026-12-01T09:00:00Z"
        self.state({}, start, gates=wait, ref="local:tickets/a.md", run=self.specs / "a")
        self.state({}, start, gates=wait, ref="local:tickets/b.md", run=self.specs / "b")
        self.state({}, start, gates=wait, ref="local:tickets/other.md", run=self.specs / "other")
        p = self.call("check", str(camp), "--now", NOW)  # 180, less one 30-minute wait both members shared
        self.assertEqual((p.returncode, p.stdout), (0, "ok minutes 150/160\n"))
        p = self.call("check", str(camp), "--tokens", "5", "--now", NOW)
        self.assertEqual(p.returncode, 2)
        self.assertIn("leave --tokens and --usd off", p.stderr)

    def test_a_campaign_waiting_for_merges_doesnt_run_its_clock(self):
        # Review of gatework #30, round 2: two days after a member delivered, the clock read 2875/600.
        camp = self.specs / "campaign-epic"
        camp.mkdir()
        (camp / "campaign.json").write_text(json.dumps({
            "started_at": "2026-12-01T09:00:00Z", "budget": {"minutes": 600},
            "members": [{"ref": "local:tickets/a.md"}, {"ref": "local:tickets/b.md"}]}))
        delivered = {"deliver": {"presented_at": "2026-12-01T11:30:00Z", "approved_at": "2026-12-01T11:40:00Z"}}
        self.state({}, "2026-12-01T09:30:00Z", gates=delivered, ref="local:tickets/a.md", run=self.specs / "a")
        self.state({}, "2026-12-03T09:00:00Z", ref="local:tickets/b.md", run=self.specs / "b")
        p = self.call("check", str(camp), "--now", "2026-12-03T09:20:00Z")  # 30 before a, 120 in a, 20 in b
        self.assertEqual((p.returncode, p.stdout), (0, "ok minutes 170/600\n"))

    def test_unreadable_state_is_an_error(self):
        (self.run / "state.json").write_text("{")
        p = self.call("check", str(self.run))
        self.assertEqual(p.returncode, 2)


if __name__ == "__main__":
    unittest.main()

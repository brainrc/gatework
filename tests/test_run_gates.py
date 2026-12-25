"""run_gates.py: a run's stages and gates from its size and `brainrc risk` (brainrc #420)."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills/brainrc-gatework/scripts/run_gates.py"
_spec = importlib.util.spec_from_file_location("run_gates", SCRIPT)
run_gates = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run_gates)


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


class GradeAndPushFixTest(unittest.TestCase):
    """grade never calls an empty change low, and check-fix passes only a low, in-scope fix (#35 review)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.stub = self.tmp / "fake_brainrc.py"
        self.stub.write_text("import os, sys\nprint(os.environ['FAKE_RISK'])\nsys.exit(int(os.environ.get('FAKE_RC', '0')))\n")
        self.brainrc = (sys.executable, str(self.stub))

    def risk(self, level: str, files: int = 1, rc: int = 0) -> None:
        os.environ["FAKE_RISK"] = json.dumps({"level": level, "reasons": [], "size": {"files": files}})
        os.environ["FAKE_RC"] = str(rc)
        self.addCleanup(os.environ.pop, "FAKE_RISK", None)
        self.addCleanup(os.environ.pop, "FAKE_RC", None)

    def git(self, *args: str, cwd: Path | None = None) -> str:
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
        return subprocess.run(["git", *args], cwd=cwd or self.work, env=env, check=True, capture_output=True,
                              text=True).stdout

    def repo(self) -> None:
        """A remote with main and a pushed PR branch feat that changes app.py."""
        root = Path(tempfile.mkdtemp(dir=self.tmp))  # a fresh one per subtest: Windows can't delete git's read-only objects
        remote = root / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
        self.work = root / "work"
        subprocess.run(["git", "clone", "-q", str(remote), str(self.work)], check=True, capture_output=True)
        self.git("checkout", "-q", "-b", "main")
        (self.work / "README.md").write_text("x\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.git("push", "-q", "origin", "main")
        self.git("checkout", "-q", "-b", "feat")
        (self.work / "app.py").write_text("a = 1\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "feat")
        self.git("push", "-q", "origin", "feat")

    def commit(self, name: str, text: str) -> None:
        (self.work / name).write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", f"fix {name}")

    def state(self, **extra) -> None:
        """The run's state, with the Push gate showing HEAD unless extra says otherwise."""
        head = self.git("rev-parse", "HEAD").strip()
        self.state_path = self.tmp / "state.json"
        self.state_path.write_text(json.dumps({"branch": "feat", "base": "main", "gates": {"push_sha": head},
                                               **extra}))

    def check_fix(self, branch: str = "feat", base: str = "origin/main", state: dict | None = None) -> tuple[bool, str]:
        self.state(**(state or {}))
        return run_gates.check_fix(branch, base, str(self.state_path), cwd=str(self.work), brainrc=self.brainrc)

    def test_nothing_to_grade_or_no_files_is_unknown(self):
        self.assertEqual(run_gates.grade([])["level"], "unknown")
        self.risk("low", files=0)
        self.assertEqual(run_gates.grade([], base="main", brainrc=self.brainrc)["level"], "unknown")
        self.risk("low", rc=1)
        self.assertEqual(run_gates.grade(["a.py"], brainrc=self.brainrc)["level"], "unknown")
        self.assertEqual(run_gates.grade(["a.py"], brainrc=("no-such-brainrc-command",))["level"], "unknown")
        self.risk("high", files=2)
        self.assertEqual(run_gates.grade([], base="main", brainrc=self.brainrc)["level"], "high")

    def test_a_low_in_scope_fix_passes_and_prints_its_push(self):
        self.repo()
        self.risk("low")
        self.commit("app.py", "a = 2\n")
        before = self.git("rev-parse", "origin/feat")
        ok, push = self.check_fix()
        self.assertTrue(ok, push)
        head = self.git("rev-parse", "HEAD").strip()
        self.assertEqual(push, f"git push origin {head}:refs/heads/feat")
        self.assertEqual(self.git("rev-parse", "origin/feat"), before)  # it only checks
        self.git(*push.split()[1:])
        self.git("fetch", "-q", "origin")
        self.assertEqual(self.git("rev-parse", "origin/feat").strip(), head)

    def test_each_refusal_says_why(self):
        cases = [("grades medium", "medium", 1, "app.py"), ("grades unknown", "low", 0, "app.py"),
                 ("files the PR doesn't change", "low", 1, "other.py"),
                 ("a dependency file", "low", 1, "requirements.txt")]
        for name, level, files, path in cases:
            with self.subTest(name):
                self.repo()
                if path == "requirements.txt":  # the PR already changes it, so only the manifest rule refuses
                    self.commit(path, "x==1\n")
                    self.git("push", "-q", "origin", "feat")
                self.risk(level, files=files)
                self.commit(path, "changed\n")
                before = self.git("rev-parse", "origin/feat")
                ok, why = self.check_fix()
                self.assertFalse(ok)
                self.assertIn(name, why)
                self.assertEqual(self.git("rev-parse", "origin/feat"), before, why)

    def test_nothing_unpushed_fails(self):
        self.repo()
        self.risk("low")
        self.assertEqual(self.check_fix(), (False, "nothing to push"))

    def test_only_the_runs_own_branch_and_base_and_sha(self):
        self.repo()
        self.risk("low")
        self.commit("app.py", "a = 4\n")
        head = self.git("rev-parse", "HEAD").strip()
        for name, kwargs, state in (("isn't this run's branch", {"branch": "main"}, {}),
                                    ("is a base branch", {"branch": "main"}, {"branch": "main"}),
                                    ("isn't the PR's base", {"base": "origin/feat~1"}, {}),
                                    ("isn't the sha the Push gate showed", {}, {"gates": {"push_sha": "0" * 40}}),
                                    ("no gates.push_sha", {}, {"gates": {}})):
            with self.subTest(name):
                if state.get("branch") == "main":
                    self.git("checkout", "-q", "main")
                before = {b: self.git("ls-remote", "origin", b) for b in ("main", "feat")}
                ok, why = self.check_fix(**kwargs, state=state)
                self.assertFalse(ok)
                self.assertIn(name, why)
                self.assertEqual({b: self.git("ls-remote", "origin", b) for b in ("main", "feat")}, before)
                self.git("checkout", "-q", "feat")
        self.assertEqual(self.check_fix(state={"gates": {"push_sha": head}}),
                         (True, f"git push origin {head}:refs/heads/feat"))

    def test_a_commit_made_while_grading_isnt_in_the_push(self):
        self.repo()
        self.risk("low")
        self.commit("app.py", "a = 5\n")
        graded = self.git("rev-parse", "HEAD").strip()
        self.stub.write_text(self.stub.read_text().replace(
            "print(", "import subprocess, pathlib\npathlib.Path('app.py').write_text('a = 6\\n')\n"
            "subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', 'commit', '-qam', 'late'], check=True)\nprint(", 1))
        ok, push = self.check_fix()
        self.assertTrue(ok, push)
        self.assertNotEqual(self.git("rev-parse", "HEAD").strip(), graded)
        self.assertEqual(push, f"git push origin {graded}:refs/heads/feat")

    def test_a_sizing_floor_keeps_the_plan_gate(self):
        self.assertIn("plan", run_gates.mask("standard", "low", floor=True)["gates"])
        self.assertEqual(run_gates.higher("unknown", "low"), "low")
        self.assertEqual(run_gates.higher("high", "low"), "high")


if __name__ == "__main__":
    unittest.main()

"""run_records.py: settle run-record conflicts after merging main, and carry a merged run's records (#21)."""
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills/brainrc-gatework/scripts/run_records.py"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "maintenance.auto=false"]


def clean_env() -> dict:
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def rmtree(root: Path) -> None:
    """shutil.rmtree that also removes git's read-only object files, which Windows refuses."""
    def again(func, path, _exc):
        os.chmod(path, stat.S_IWRITE)
        func(path)
    shutil.rmtree(root, **({"onexc": again} if sys.version_info >= (3, 12) else {"onerror": again}))


class RunRecordsTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.repo = self.root / "proj"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.write({"app.py": "a = 1\n", "specs/001-a/state.json": '{"stage": "watch"}\n',
                    "specs/campaign-e/campaign.json": '{"members": 1}\n'})
        self.commit("init")
        self.git("checkout", "-q", "-b", "002-b")
        self.write({"specs/002-b/state.json": '{"stage": "verify"}\n',
                    "specs/001-a/state.json": '{"stage": "watch", "stale": true}\n',
                    "specs/campaign-e/campaign.json": '{"members": 2}\n'})
        self.commit("child 2")
        self.git("checkout", "-q", "main")
        self.write({"specs/001-a/state.json": '{"stage": "done"}\n',
                    "specs/campaign-e/campaign.json": '{"members": 1, "merged": true}\n'})
        self.commit("child 1 merged")
        self.git("checkout", "-q", "002-b")

    def tearDown(self):
        rmtree(self.root)

    def git(self, *args: str, ok: bool = True) -> subprocess.CompletedProcess:
        out = subprocess.run([*GIT, "-C", str(self.repo), *args], capture_output=True, text=True, env=clean_env())
        if ok:
            self.assertEqual(out.returncode, 0, out.stderr)
        return out

    def write(self, files: dict[str, str]) -> None:
        for name, text in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

    def commit(self, msg: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-qm", msg)

    def call(self, *args: str) -> subprocess.CompletedProcess:
        env = {**clean_env(), "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env)

    def test_records_take_mains_copy_and_the_stacks_own_and_the_merge_commits(self):
        self.assertNotEqual(self.git("merge", "main", ok=False).returncode, 0)
        r = self.call("resolve", str(self.repo), "--slug", "002-b")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("specs/001-a/state.json (main)", r.stdout)
        self.assertIn("specs/campaign-e/campaign.json (branch)", r.stdout)
        self.assertEqual((self.repo / "specs/001-a/state.json").read_text(), '{"stage": "done"}\n')
        self.assertEqual((self.repo / "specs/campaign-e/campaign.json").read_text(), '{"members": 2}\n')
        self.assertEqual(self.git("status", "--porcelain").stdout, "")
        self.assertEqual(len(self.git("log", "-1", "--format=%P").stdout.split()), 2)

    def test_a_conflict_in_code_stops_and_is_left_alone(self):
        self.git("checkout", "-q", "main")
        self.write({"app.py": "a = 2\n"})
        self.commit("main code")
        self.git("checkout", "-q", "002-b")
        self.write({"app.py": "a = 3\n"})
        self.commit("branch code")
        self.git("merge", "main", ok=False)
        r = self.call("resolve", str(self.repo), "--slug", "002-b")
        self.assertEqual(r.returncode, 1)
        self.assertIn("conflicts outside run records, resolve them by hand: app.py", r.stderr)
        self.assertIn("UU app.py", self.git("status", "--porcelain").stdout)
        self.assertTrue(self.git("rev-parse", "-q", "--verify", "MERGE_HEAD", ok=False).stdout.strip())

    def test_living_specs_are_not_records(self):
        self.git("checkout", "-q", "main")
        self.write({"specs/living/cli.md": "main\n"})
        self.commit("living main")
        self.git("checkout", "-q", "002-b")
        self.write({"specs/living/cli.md": "branch\n"})
        self.commit("living branch")
        self.git("merge", "main", ok=False)
        r = self.call("resolve", str(self.repo), "--slug", "002-b")
        self.assertEqual(r.returncode, 1)
        self.assertIn("specs/living/cli.md", r.stderr)

    def test_nothing_to_resolve(self):
        r = self.call("resolve", str(self.repo), "--slug", "002-b")
        self.assertEqual(r.returncode, 1)

    def test_carry_stages_only_the_runs_folder(self):
        self.git("checkout", "-q", "-b", "003-c", "main")
        r = self.call("carry", str(self.repo), "--from", "002-b", "--slug", "002-b")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.split(), ["specs/002-b/state.json"])
        self.assertEqual(self.call("carry", str(self.repo), "--from", "nope", "--slug", "002-b").returncode, 1)
        self.assertEqual(self.call("carry", str(self.repo), "--from", "main", "--slug", "002-b").returncode, 1)
        self.assertEqual(self.call("carry", str(self.repo), "--from", "002-b", "--slug", "../x").returncode, 2)


if __name__ == "__main__":
    unittest.main()

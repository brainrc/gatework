"""Tests for skills/brainrc-gatework/scripts/run_worktree.py: open the per-run git worktree outside the
main checkout (create, reuse, recreate, refuse)."""
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills/brainrc-gatework/scripts/run_worktree.py"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "maintenance.auto=false"]



def clean_env(**extra: str) -> dict:
    """The environment without GIT_* variables, so no subprocess can be redirected to another repo."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return {**env, **extra}


def rmtree(root: Path) -> None:
    """shutil.rmtree that also removes git's read-only object files, which Windows refuses."""
    def again(func, path, _exc):
        os.chmod(path, stat.S_IWRITE)
        func(path)
    shutil.rmtree(root, **({"onexc": again} if sys.version_info >= (3, 12) else {"onerror": again}))


class RunWorktreeTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.main = self.root / "proj"
        self.main.mkdir()
        self.git(self.main, "init", "-q", "-b", "trunk")
        (self.main / "tests").mkdir()
        (self.main / "tests/test_a.py").write_text(
            "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n")
        self.git(self.main, "add", "-A")
        self.git(self.main, "commit", "-q", "-m", "init")
        self.wt_root = self.root / ".brainrc-worktrees" / "proj"

    def tearDown(self):
        rmtree(self.root)

    def git(self, cwd: Path, *args: str, ok: bool = True) -> str:
        # A bad path (e.g. Path("") from empty script output) must never reach the real checkout.
        assert str(cwd) and Path(cwd).resolve().is_relative_to(self.root), \
            f"git outside the test root: {cwd!r}"
        out = subprocess.run([*GIT, "-C", str(cwd), *args], capture_output=True, text=True,
                             env=clean_env())
        if ok:
            assert out.returncode == 0, out.stderr
        return out.stdout.strip()

    def opened(self) -> Path:
        """Open the default worktree; its path must lie inside this test's temp root."""
        r = self.open()
        self.assertEqual(r.returncode, 0, r.stderr)
        wt = Path(r.stdout.strip())
        self.assertTrue(r.stdout.strip() and wt.resolve().is_relative_to(self.root), repr(r.stdout))
        return wt

    def open(self, slug="s1", branch="feat/s1", base="trunk", cwd=None, env=None, extra=()):
        cmd = [sys.executable, str(SCRIPT), "open", slug, "--branch", branch]
        if base:
            cmd += [f"--base={base}"]
        return subprocess.run([*cmd, *extra], cwd=cwd or self.main, capture_output=True, text=True,
                              env=env or clean_env())

    def call(self, *args: str):
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.main, capture_output=True,
                              text=True, env=clean_env())

    def test_list_names_each_run_worktree_and_its_state(self):
        wt = self.opened()
        self.assertEqual(self.open(slug="s2", branch="feat/s2").returncode, 0)
        (wt / "wip.txt").write_text("x\n")
        r = self.call("list")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.splitlines(), [f"s1\tfeat/s1\tdirty\t{wt}",
                                                 f"s2\tfeat/s2\tclean\t{self.wt_root / 's2'}"])

    def test_remove_takes_a_clean_worktree_and_keeps_its_branch(self):
        wt = self.opened()
        (wt / "f.txt").write_text("x\n")
        self.git(wt, "add", "-A")
        self.git(wt, "commit", "-q", "-m", "work")
        r = self.call("remove", "s1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(wt.exists())
        self.assertIn("work", self.git(self.main, "log", "--oneline", "feat/s1"))

    def test_remove_refuses_uncommitted_or_untracked_work(self):
        wt = self.opened()
        (wt / "new.txt").write_text("x\n")
        r = self.call("remove", "s1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("isn't committed (new.txt)", r.stderr)
        self.assertTrue((wt / "new.txt").is_file())

    def test_ignored_files_go_only_with_discard_ignored(self):
        # Review of gatework #30, round 2: __pycache__ refused every clean-up and a yes couldn't be acted on.
        wt = self.opened()
        (wt / ".gitignore").write_text("__pycache__/\nnode_modules/\n")
        self.git(wt, "add", "-A")
        self.git(wt, "commit", "-q", "-m", "ignore")
        for name in ("__pycache__/a.pyc", "node_modules/x/y/z.js"):
            (wt / name).parent.mkdir(parents=True, exist_ok=True)
            (wt / name).write_text("x\n")
        r = self.call("remove", "s1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("ignored files (__pycache__/, node_modules/)", r.stderr)
        self.assertIn("--discard-ignored", r.stderr)
        (wt / "new.txt").write_text("x\n")
        r = self.call("remove", "s1", "--discard-ignored")  # work that isn't committed never goes
        self.assertEqual(r.returncode, 1)
        self.assertIn("isn't committed (new.txt)", r.stderr)
        (wt / "new.txt").unlink()
        self.assertIn("ignored files", self.call("list").stdout)
        r = self.call("remove", "s1", "--discard-ignored")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(wt.exists())

    def test_the_scratch_folder_follows_specs_dir_and_nested_entries_go_too(self):
        wt = self.opened()
        runs = wt / "dev/specs/s1/.runs"
        runs.mkdir(parents=True)
        (runs / ".gitignore").write_text("*\n")  # the engine's .runs ignores itself (state.md)
        (runs / "task.log").write_text("scratch\n")
        self.assertEqual(self.call("remove", "s1").returncode, 1)  # outside specs/: not the scratch folder
        (runs / "x.pyc").write_text("x\n")
        (wt / ".gitignore").write_text("*.pyc\n.gitignore\n")
        r = self.call("remove", "s1", "--specs-dir", "dev/specs")
        self.assertIn("remove s1 --specs-dir dev/specs --discard-ignored", r.stderr)
        (wt / ".gitignore").unlink()
        self.git(wt, "worktree", "add", "-q", str(runs / "post-merge"), "-b", "pm")
        r = self.call("remove", "s1", "--specs-dir", "dev/specs")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("post-merge", self.git(self.main, "worktree", "list"))

    def test_open_leaves_other_missing_worktrees_alone(self):
        other = self.root / "elsewhere"
        self.git(self.main, "worktree", "add", "-q", str(other), "-b", "elsewhere")
        shutil.rmtree(other)
        self.opened()
        self.assertIn(other.as_posix(), self.git(self.main, "worktree", "list"))

    def test_remove_of_a_locked_worktree_exits_2(self):
        wt = self.opened()
        self.git(self.main, "worktree", "lock", str(wt))
        self.assertEqual(self.call("remove", "s1").returncode, 2)
        self.assertTrue(wt.is_dir())

    def test_remove_sees_hidden_untracked_ignored_and_nested_work(self):
        # Review of gatework #30: status.showUntrackedFiles=no and .gitignore used to hide these.
        wt = self.opened()
        (wt / ".gitignore").write_text(".env\nbuild/\n")
        self.git(wt, "add", "-A")
        self.git(wt, "commit", "-q", "-m", "ignore")
        self.git(wt, "config", "status.showUntrackedFiles", "no")
        for name in ("new.txt", ".env", "build/out.bin"):
            with self.subTest(name=name):
                (wt / name).parent.mkdir(parents=True, exist_ok=True)
                (wt / name).write_text("x\n")
                r = self.call("remove", "s1")
                self.assertEqual(r.returncode, 1)
                self.assertIn(name.split("/")[0], r.stderr)
                self.assertTrue((wt / name).is_file())
                (wt / name).unlink()
        shutil.rmtree(wt / "build")
        runs = wt / "specs/s1/.runs"
        runs.mkdir(parents=True)
        (runs / "task.log").write_text("scratch\n")  # the run's own scratch may go
        self.git(wt, "worktree", "add", "-q", str(runs / "post-merge"), "-b", "pm")
        (runs / "post-merge" / "edit.txt").write_text("x\n")
        r = self.call("remove", "s1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("specs/s1/.runs/post-merge/edit.txt", r.stderr)
        (runs / "post-merge" / "edit.txt").unlink()
        self.git(wt, "worktree", "remove", str(runs / "post-merge"))
        r = self.call("remove", "s1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(wt.exists())

    def test_remove_prunes_a_missing_one_and_refuses_others(self):
        wt = self.opened()
        shutil.rmtree(wt)
        other = self.root / "elsewhere"
        self.git(self.main, "worktree", "add", "-q", str(other), "-b", "elsewhere")
        shutil.rmtree(other)  # someone else's missing worktree: not ours to prune
        r = self.call("remove", "s1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("already gone", r.stdout)
        listed = self.git(self.main, "worktree", "list")  # git prints forward slashes on Windows too
        self.assertNotIn(wt.as_posix(), listed)
        self.assertIn(other.as_posix(), listed)
        self.assertEqual(self.call("remove", "nope").returncode, 1)
        self.assertEqual(self.call("remove", "../proj").returncode, 2)

    def test_creates_at_default_path_and_prints_only_path(self):
        r = self.open()
        self.assertEqual(r.returncode, 0, r.stderr)
        want = self.wt_root / "s1"
        self.assertEqual(r.stdout, f"{want}\n")
        self.assertEqual(self.git(want, "branch", "--show-current"), "feat/s1")

    def test_path_outside_main_and_not_under_tmpdir(self):
        other_tmp = self.root / "othertmp"
        other_tmp.mkdir()
        r = self.open(env=clean_env(TMPDIR=str(other_tmp)))
        self.assertEqual(r.returncode, 0, r.stderr)
        path = Path(r.stdout.strip())
        self.assertEqual(path, self.wt_root / "s1")
        self.assertNotIn(self.main, path.parents)
        self.assertNotIn(other_tmp, path.parents)

    def test_unittest_discover_in_main_ignores_worktree(self):
        wt = self.opened()
        self.assertTrue((wt / "tests/test_a.py").is_file())
        out = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                             cwd=self.main, capture_output=True, text=True, env=clean_env())
        self.assertIn("Ran 1 test", out.stderr)

    def test_works_from_inside_a_worktree(self):
        first = self.opened()
        r = self.open(slug="s2", branch="feat/s2", cwd=first)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), str(self.wt_root / "s2"))

    def test_existing_worktree_is_reused(self):
        first = self.open().stdout
        r = self.open(base=None)
        self.assertEqual((r.returncode, r.stdout), (0, first))

    def test_commit_in_worktree_leaves_main_untouched(self):
        wt = self.opened()
        head, status = self.git(self.main, "rev-parse", "HEAD"), self.git(self.main, "status", "--porcelain")
        (wt / "new.txt").write_text("x")
        self.git(wt, "add", "-A")
        self.git(wt, "commit", "-q", "-m", "work")
        self.assertEqual(self.git(self.main, "rev-parse", "HEAD"), head)
        self.assertEqual(self.git(self.main, "status", "--porcelain"), status)
        self.assertEqual(self.git(self.main, "log", "-1", "--format=%s", "feat/s1"), "work")

    def test_recreates_missing_worktree_from_branch(self):
        wt = self.opened()
        (wt / "new.txt").write_text("x")
        self.git(wt, "add", "-A")
        self.git(wt, "commit", "-q", "-m", "work")
        shutil.rmtree(wt)
        r = self.open(base=None)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), str(wt))
        self.assertTrue((wt / "new.txt").exists())

    def test_missing_branch_without_base_exits_1_and_creates_nothing(self):
        r = self.open(branch="feat/nope", base=None)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "")
        self.assertFalse((self.wt_root / "s1").exists())
        self.assertEqual(self.git(self.main, "branch", "--list", "feat/nope"), "")
        self.assertEqual(len(self.git(self.main, "worktree", "list").splitlines()), 1)

    def test_main_on_branch_is_refused_and_changes_nothing(self):
        self.git(self.main, "switch", "-q", "-c", "feat/s1")
        before = self.git(self.main, "worktree", "list", "--porcelain")
        status = self.git(self.main, "status", "--porcelain")
        r = self.open()
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "")
        self.assertIn("feat/s1", r.stderr)
        self.assertIn(f"git -C {self.main} switch", r.stderr)
        self.assertEqual(self.git(self.main, "worktree", "list", "--porcelain"), before)
        self.assertEqual(self.git(self.main, "status", "--porcelain"), status)
        self.assertFalse(self.wt_root.exists())

    def test_rejects_unsafe_slug_and_branch(self):
        for slug in ("../x", "a/b", "..", ""):
            r = self.open(slug=slug)
            self.assertNotEqual(r.returncode, 0, slug)
            self.assertEqual(r.stdout, "")
        r = self.open(branch="-evil")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(self.wt_root.exists())

    def test_git_failure_exits_2(self):
        r = self.open(branch="feat/new", base="no-such-base")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, "")

    def test_unsafe_base_exits_2_and_creates_nothing(self):
        r = self.open(branch="feat/new", base="--detach")
        self.assertEqual((r.returncode, r.stdout), (2, ""))
        self.assertFalse(self.wt_root.exists())
        self.assertEqual(self.git(self.main, "branch", "--list", "feat/new"), "")

    def test_plain_directory_at_path_exits_1_and_creates_no_branch(self):
        (self.wt_root / "s1").mkdir(parents=True)
        r = self.open()
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        self.assertEqual(self.git(self.main, "branch", "--list", "feat/s1"), "")

    def test_worktree_on_other_branch_at_path_exits_1_and_creates_no_branch(self):
        self.git(self.main, "worktree", "add", "-q", "-b", "other", str(self.wt_root / "s1"), "trunk")
        r = self.open()
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        self.assertEqual(self.git(self.main, "branch", "--list", "feat/s1"), "")

    def test_branch_checked_out_in_other_worktree_exits_2_and_adds_none(self):
        elsewhere = self.root / "elsewhere"
        self.git(self.main, "worktree", "add", "-q", "-b", "feat/s1", str(elsewhere), "trunk")
        r = self.open()
        self.assertEqual((r.returncode, r.stdout), (2, ""))
        self.assertFalse((self.wt_root / "s1").exists())
        self.assertEqual(len(self.git(self.main, "worktree", "list").splitlines()), 2)

    def test_symlinked_worktrees_dir_reuses_existing_worktree(self):
        real = self.root / "real"
        real.mkdir()
        (self.root / ".brainrc-worktrees").symlink_to(real)
        first = self.open()
        self.assertEqual(first.returncode, 0, first.stderr)
        r = self.open(base=None)
        self.assertEqual((r.returncode, r.stdout), (0, first.stdout), r.stderr)

    def test_not_a_repo_exits_2(self):
        r = self.open(cwd=self.root)
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()

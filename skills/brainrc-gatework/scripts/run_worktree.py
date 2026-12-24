#!/usr/bin/env python3
"""Open, list and remove the git worktrees Gatework runs work in, outside the main checkout.

Usage:
  run_worktree.py open <slug> --branch <branch> [--base <base>]
  run_worktree.py list
  run_worktree.py remove <slug>

The path is `<main parent>/.brainrc-worktrees/<main name>/<slug>`; the main checkout is the first
entry of `git worktree list`, so this works from inside any worktree. A worktree already on
<branch> at that path is reused; a missing one is pruned and recreated from <branch>. If <branch>
does not exist it is created from --base (intake); without --base (resume) that is an error.
Prints only the absolute path. Exit 0 ok, 1 refused (main has <branch> checked out, branch missing
without --base, path taken by something else), 2 if git fails or the arguments are invalid.
`list` prints one line per run worktree: slug, branch, `clean`/`dirty`/`missing`, path.
`remove` removes a clean run worktree (`git worktree remove`, never `--force`; its branch and every
commit on it stay), or the entry of a missing one. Exit 1, naming the files, when anything there
isn't committed: changes, untracked or ignored files, submodule changes, or work in a nested
worktree; only `specs/<slug>/.runs/` may go. Ask the user, never force it. A locked worktree is
exit 2 (git refuses it). Stdlib only, Python 3.11+.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


class Refused(Exception):
    pass


def git(*args: str, cwd: str | Path = ".", check: bool = True) -> subprocess.CompletedProcess:
    out = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    if check and out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {out.stderr.strip()}")
    return out


def worktrees() -> list[tuple[Path, str]]:
    """(path, branch ref or '') for each worktree, main checkout first."""
    entries = []
    for block in git("worktree", "list", "--porcelain").stdout.split("\n\n"):
        fields = dict(line.partition(" ")[::2] for line in block.splitlines())
        if "worktree" in fields:
            entries.append((Path(fields["worktree"]).resolve(), fields.get("branch", "")))
    return entries


def open_worktree(slug: str, branch: str, base: str | None) -> Path:
    entries = worktrees()
    main, main_branch = entries[0]
    ref = f"refs/heads/{branch}"
    if main_branch == ref:
        raise Refused(f"the main checkout has '{branch}' checked out; switch it away first: "
                      f"git -C {main} switch <other branch>")
    path = (main.parent / ".brainrc-worktrees" / main.name).resolve() / slug
    for wt, wt_branch in entries[1:]:
        if wt == path and wt_branch == ref and path.is_dir():
            return path
    if path.exists():
        raise Refused(f"{path} exists but is not a worktree on '{branch}'")
    git("worktree", "prune")
    if git("rev-parse", "--verify", "--quiet", ref, check=False).returncode == 0:
        git("worktree", "add", str(path), branch)
    elif base is None:
        raise Refused(f"branch '{branch}' does not exist and no --base was given")
    else:
        git("worktree", "add", "-b", branch, str(path), base)
    return path


def run_home() -> tuple[Path, list[tuple[Path, str]]]:
    entries = worktrees()
    main = entries[0][0]
    return (main.parent / ".brainrc-worktrees" / main.name).resolve(), entries


def list_worktrees() -> list[str]:
    home, entries = run_home()
    lines = []
    for wt, ref in entries[1:]:
        if wt.parent != home:
            continue
        if not wt.is_dir():
            state = "missing"
        else:
            state = "dirty" if _left_behind(wt, wt.name) else "clean"
        lines.append(f"{wt.name}\t{ref.removeprefix('refs/heads/') or '-'}\t{state}\t{wt}")
    return lines


def _left_behind(path: Path, slug: str) -> list[str]:
    """Everything in the worktree that isn't committed and that removing it would delete: changes,
    untracked files whatever status.showUntrackedFiles says, ignored files (.env, build output) and
    submodule changes. The run's own scratch folder, specs/<slug>/.runs/, is the one exception;
    a nested worktree in it (.runs/post-merge) counts when it has work of its own."""
    out = git("status", "--porcelain", "--untracked-files=all", "--ignore-submodules=none", "--ignored",
              cwd=path).stdout.splitlines()
    scratch = f"specs/{slug}/.runs/"
    names = [line[3:].strip('"') for line in out if line[3:]]
    left = [n for n in names if not n.startswith(scratch)]
    runs = path / scratch
    if runs.is_dir():
        for nested in sorted(p.parent for p in runs.glob("*/.git")):
            inner = git("status", "--porcelain", "--untracked-files=all", "--ignored", cwd=nested,
                        check=False).stdout.splitlines()
            left += [f"{nested.relative_to(path).as_posix()}/{line[3:]}" for line in inner if line[3:]]
    return left


def remove_worktree(slug: str) -> str:
    home, entries = run_home()
    path = home / slug
    if not any(wt == path for wt, _ in entries[1:]):
        raise Refused(f"{path} is not a run worktree")
    if not path.is_dir():
        git("worktree", "remove", str(path))  # only this entry, not a repo-wide prune
        return f"removed {path} (its folder was already gone)"
    left = _left_behind(path, slug)
    if left:
        names = ", ".join(left[:10]) + (" ..." if len(left) > 10 else "")
        raise Refused(f"{path} has work that isn't committed ({names}); ask the user before removing it")
    git("worktree", "remove", str(path))
    return f"removed {path}"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("open", help="create or reuse the run's worktree and print its path")
    o.add_argument("slug")
    o.add_argument("--branch", required=True)
    o.add_argument("--base", help="create the branch from this ref if it does not exist")
    sub.add_parser("list", help="list the run worktrees with branch and state")
    r = sub.add_parser("remove", help="remove a clean run worktree; its branch stays")
    r.add_argument("slug")
    args = parser.parse_args(argv)
    if args.cmd in ("list", "remove"):
        if args.cmd == "remove" and (not SLUG.fullmatch(args.slug) or ".." in args.slug):
            parser.error(f"invalid slug {args.slug!r}")
        try:
            print("\n".join(list_worktrees() if args.cmd == "list" else [remove_worktree(args.slug)]))
        except Refused as e:
            print(f"ERROR {e}", file=sys.stderr)
            return 1
        except (RuntimeError, OSError) as e:
            print(f"ERROR {e}", file=sys.stderr)
            return 2
        return 0
    if not SLUG.fullmatch(args.slug) or ".." in args.slug:
        parser.error(f"invalid slug {args.slug!r}")
    if args.base is not None and args.base.startswith("-"):
        parser.error(f"invalid base {args.base!r}")
    try:
        if args.branch.startswith("-") or git("check-ref-format", f"refs/heads/{args.branch}",
                                              check=False).returncode != 0:
            parser.error(f"invalid branch {args.branch!r}")
        path = open_worktree(args.slug, args.branch, args.base)
    except Refused as e:
        print(f"ERROR {e}", file=sys.stderr)
        return 1
    except (RuntimeError, OSError) as e:
        print(f"ERROR {e}", file=sys.stderr)
        return 2
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
"""Get run records to main: settle record conflicts after merging main, and carry a merged run's
post-merge records on the next PR.

Usage:
  run_records.py resolve <worktree> --slug <slug>
  run_records.py carry <worktree> --from <branch> --slug <slug>

`resolve` runs after `git -C <worktree> merge <main>` stopped with conflicts. Each conflicted path in
another run's folder (`specs/<other>/`) takes main's copy, since main holds that run's latest records;
in this run's own folder (`specs/<slug>/`) or a campaign folder (`specs/campaign-*/`) it keeps the
branch's copy, which the stack wrote last. Then it stages them and, when nothing else conflicts,
commits the merge. Any other conflicted path is left as it is and named: exit 1, a stop (never guess
code). `carry` copies `specs/<slug>/` from a merged run's branch into the worktree and stages it,
only that folder, so its post-merge records ride the next PR. Exit 0 ok, 1 refused, 2 git or argument
error. Stdlib only, Python 3.11+.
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


def git(wt: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    out = subprocess.run(["git", "-C", str(wt), *args], capture_output=True, text=True, check=False)
    if check and out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {out.stderr.strip()}")
    return out


def side(path: str, slug: str) -> str | None:
    """Which copy a conflicted record takes: `theirs` (main), `ours` (the branch), or None (not a record)."""
    parts = path.split("/")
    if len(parts) < 3 or parts[0] != "specs" or not parts[1] or parts[1] == "living":
        return None
    if parts[1] == slug or parts[1].startswith("campaign-"):
        return "ours"
    return "theirs"


def resolve(wt: Path, slug: str) -> list[str]:
    conflicted = [p for p in git(wt, "diff", "--name-only", "--diff-filter=U", "-z").stdout.split("\0") if p]
    if not conflicted:
        raise Refused("no merge conflicts to resolve")
    done, other = [], []
    for path in conflicted:
        which = side(path, slug)
        if which is None:
            other.append(path)
            continue
        # A side that deleted the file has no copy: take the deletion.
        if git(wt, "checkout", f"--{which}", "--", path, check=False).returncode != 0:
            git(wt, "rm", "-q", "--", path)
        else:
            git(wt, "add", "--", path)
        done.append(f"{path} ({'main' if which == 'theirs' else 'branch'})")
    if other:
        raise Refused("conflicts outside run records, resolve them by hand: " + ", ".join(other)
                      + (f" (records settled: {', '.join(done)})" if done else ""))
    git(wt, "commit", "--no-edit", "-q")
    return done


def carry(wt: Path, branch: str, slug: str) -> str:
    folder = f"specs/{slug}"
    if git(wt, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False).returncode != 0:
        raise Refused(f"no local branch '{branch}'")
    if not git(wt, "ls-tree", "-d", f"refs/heads/{branch}", folder).stdout.strip():
        raise Refused(f"'{branch}' has no {folder}/")
    git(wt, "checkout", f"refs/heads/{branch}", "--", folder)
    return f"staged {folder}/ from {branch}"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("resolve")
    r.add_argument("worktree", type=Path)
    r.add_argument("--slug", required=True)
    c = sub.add_parser("carry")
    c.add_argument("worktree", type=Path)
    c.add_argument("--from", dest="branch", required=True)
    c.add_argument("--slug", required=True)
    args = ap.parse_args(argv)
    if not SLUG.fullmatch(args.slug) or ".." in args.slug:
        ap.error(f"invalid slug {args.slug!r}")
    if args.cmd == "carry" and args.branch.startswith("-"):
        ap.error(f"invalid branch {args.branch!r}")
    try:
        if args.cmd == "resolve":
            print("\n".join(["merged; records settled:", *resolve(args.worktree, args.slug)]))
        else:
            print(carry(args.worktree, args.branch, args.slug))
    except Refused as e:
        print(f"ERROR {e}", file=sys.stderr)
        return 1
    except (RuntimeError, OSError) as e:
        print(f"ERROR {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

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
`remove [--specs-dir specs] [--discard-ignored]` removes a clean run worktree (`git worktree remove`, never `--force`; its branch and every
commit on it stay), or the entry of a missing one. Exit 1, naming the files, when anything there
isn't committed: changes, untracked files, submodule changes, or work in a nested worktree; only
`<specs-dir>/<slug>/.runs/` may go. Ignored files (by top folder) refuse too, until the user says yes
and it runs again with `--discard-ignored`. Ask the user, never force it. `list` names a worktree
`clean`, `ignored files`, `dirty` or `missing`. A locked worktree is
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
    for wt, wt_branch in entries[1:]:  # only this run's stale entries, never a repo-wide prune
        if (wt == path or wt_branch == ref) and not wt.is_dir():
            git("worktree", "remove", str(wt))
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


def _porcelain(path: Path, *flags: str) -> list[str]:
    lines = git("status", "--porcelain", *flags, cwd=path, check=False).stdout.splitlines()
    return [line[3:].strip('"') for line in lines if line[3:]]


def _nested(path: Path, scratch: str) -> list[Path]:
    """Worktrees inside the run's scratch folder (`.runs/post-merge`)."""
    runs = path / scratch
    return sorted(p.parent for p in runs.glob("*/.git")) if runs.is_dir() else []


def _left_behind(path: Path, slug: str, specs: str = "specs") -> tuple[list[str], list[str]]:
    """(work, ignored) that removing the worktree would delete. Work is changes, untracked files
    whatever status.showUntrackedFiles says, submodule changes and a nested worktree's changes: it
    always refuses. Ignored files (`.env`, build output, `__pycache__/`) are listed by top folder and
    go only with --discard-ignored. The run's own scratch folder, <specs>/<slug>/.runs/, may go."""
    scratch = f"{specs.strip('/')}/{slug}/.runs/"
    work = [n for n in _porcelain(path, "--untracked-files=all", "--ignore-submodules=none")
            if not n.startswith(scratch)]
    for nested in _nested(path, scratch):
        rel = nested.relative_to(path).as_posix()
        work += [f"{rel}/{n}" for n in _porcelain(nested, "--untracked-files=all", "--ignored")]
    lines = git("status", "--porcelain", "--ignored=matching", "--untracked-files=normal", cwd=path,
                check=False).stdout.splitlines()
    ignored = sorted({line[3:].strip('"').split("/")[0] + ("/" if "/" in line[3:] else "")
                      for line in lines if line.startswith("!! ") and not line[3:].strip('"').startswith(scratch)})
    return work, ignored


def list_worktrees(specs: str = "specs") -> list[str]:
    home, entries = run_home()
    lines = []
    for wt, ref in entries[1:]:
        if wt.parent != home:
            continue
        if not wt.is_dir():
            state = "missing"
        else:
            work, ignored = _left_behind(wt, wt.name, specs)
            state = "dirty" if work else "ignored files" if ignored else "clean"
        lines.append(f"{wt.name}\t{ref.removeprefix('refs/heads/') or '-'}\t{state}\t{wt}")
    return lines


def remove_worktree(slug: str, specs: str = "specs", discard_ignored: bool = False) -> str:
    home, entries = run_home()
    path = home / slug
    if not any(wt == path for wt, _ in entries[1:]):
        raise Refused(f"{path} is not a run worktree")
    if not path.is_dir():
        git("worktree", "remove", str(path))  # only this entry, not a repo-wide prune
        return f"removed {path} (its folder was already gone)"
    work, ignored = _left_behind(path, slug, specs)
    if work:
        names = ", ".join(work[:10]) + (" ..." if len(work) > 10 else "")
        raise Refused(f"{path} has work that isn't committed ({names}); ask the user before removing it")
    if ignored and not discard_ignored:
        raise Refused(f"{path} still holds ignored files ({', '.join(ignored[:10])}); with the user's yes, "
                      f"run `remove {slug} --discard-ignored`")
    for nested in _nested(path, f"{specs.strip('/')}/{slug}/.runs/"):
        git("worktree", "remove", str(nested))  # clean, checked above; else its entry stays prunable
    git("worktree", "remove", str(path))
    return f"removed {path}" + (f" and its ignored files ({', '.join(ignored)})" if ignored else "")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("open", help="create or reuse the run's worktree and print its path")
    o.add_argument("slug")
    o.add_argument("--branch", required=True)
    o.add_argument("--base", help="create the branch from this ref if it does not exist")
    ls = sub.add_parser("list", help="list the run worktrees with branch and state")
    ls.add_argument("--specs-dir", default="specs")
    r = sub.add_parser("remove", help="remove a clean run worktree; its branch stays")
    r.add_argument("slug")
    r.add_argument("--specs-dir", default="specs")
    r.add_argument("--discard-ignored", action="store_true",
                   help="also delete ignored files, after the user said yes; never work that isn't committed")
    args = parser.parse_args(argv)
    if args.cmd in ("list", "remove"):
        if args.cmd == "remove" and (not SLUG.fullmatch(args.slug) or ".." in args.slug):
            parser.error(f"invalid slug {args.slug!r}")
        try:
            if args.specs_dir.startswith("-") or ".." in args.specs_dir.split("/"):
                parser.error(f"invalid specs dir {args.specs_dir!r}")
            print("\n".join(list_worktrees(args.specs_dir) if args.cmd == "list" else
                             [remove_worktree(args.slug, args.specs_dir, args.discard_ignored)]))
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

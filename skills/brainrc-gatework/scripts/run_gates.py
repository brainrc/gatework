#!/usr/bin/env python3
"""A run's stages and gates from its size and its risk (`references/sizing.md` § Risk).

Usage:
  run_gates.py grade [--base <base> [--head HEAD]] [<path> ...]
  run_gates.py mask <trivial|small|standard|large> [--risk low|medium|high|unknown] [--floor]
  run_gates.py push-fix <branch> --base <base> --state <state.json> [--remote origin]

grade runs `brainrc risk --json` and prints {level, reasons, files}. Nothing to grade (no paths and
no --base), a diff of no files, no `brainrc risk`, or a failed one is `unknown`: an empty change is
never low.

mask prints JSON: `stages` to run, `gates` to stop at, and `skipped` (gate: why) for `state.gates`.
`unknown` and `medium` leave the size's mask as it is. High risk runs every gate at any size up to
standard, so a one-line hook change goes through Spec, Plan and Deliver. Low risk drops the Plan
gate of a standard run (the plan is still written), unless --floor says a sizing floor applies
(security, IAM, prod config, migrations: `sizing.md`), which keeps it medium. A large run stops
after its Spec gate whatever the risk.

push-fix is the command a low-risk run's approved Push gate runs for an in-scope fix (`watch.md`
§ Low-risk fixes). It reads HEAD once and pushes that sha only when <branch> is the run's branch,
checked out and no base branch, <base> is the PR's base, the sha is the one the Push gate showed
(`gates.push_sha`), the diff still grades low with at least one file, every unpushed file is one the
PR already changes, and none is a dependency manifest or lockfile; otherwise it says why, pushes
nothing and exits 3. It never forces. The guard doesn't see the push it makes, so it runs only
behind an approved Push gate.

Exit 2 on a bad argument: treat the risk as `unknown`. Stdlib only.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import subprocess
import sys
from pathlib import Path

ALL = ["intake", "spec", "plan", "implement", "verify", "document", "deliver", "done"]
STAGES = {
    "trivial": ["intake", "implement", "verify", "deliver", "done"],
    "small": ["intake", "spec", "implement", "verify", "document", "deliver", "done"],
    "standard": ALL,
    "large": ["intake", "spec"],
}
GATES = {"trivial": ["deliver"], "small": ["spec", "deliver"], "standard": ["spec", "plan", "deliver"],
         "large": ["spec"]}
RISKS = ("low", "medium", "high", "unknown")
ORDER = {"unknown": -1, "low": 0, "medium": 1, "high": 2}
# A fix that touches one of these may add a dependency, so it waits for a Push gate.
MANIFESTS = ("pyproject.toml", "setup.py", "setup.cfg", "requirements*.txt", "Pipfile*", "poetry.lock",
             "uv.lock", "package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "go.mod",
             "go.sum", "Cargo.toml", "Cargo.lock", "Gemfile*", "*.gemspec", "composer.json", "composer.lock",
             "pom.xml", "build.gradle*", "*.csproj", "packages.config", ".terraform.lock.hcl")


def higher(a: str, b: str) -> str:
    """The higher of two grades; a known grade beats unknown."""
    return a if ORDER.get(a, -1) >= ORDER.get(b, -1) else b


def grade(paths: list[str], base: str | None = None, head: str = "HEAD", cwd: str | None = None,
          brainrc: tuple[str, ...] = ("brainrc",)) -> dict:
    """`brainrc risk --json` for these paths, or for the diff base...head, as {level, reasons, files}."""
    def unknown(why: str) -> dict:
        return {"level": "unknown", "reasons": [], "files": 0, "why": why}
    if not paths and not base:
        return unknown("nothing to grade")
    argv = [*brainrc, "risk", "--json", *(["--base", base, "--head", head] if base else paths)]
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=120, cwd=cwd)
        verdict = json.loads(done.stdout) if done.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        verdict = None
    if not isinstance(verdict, dict) or verdict.get("level") not in RISKS:
        return unknown("brainrc risk did not run")
    files = (verdict.get("size") or {}).get("files", len(paths))
    if not files:
        return unknown("no changed files")
    return {"level": verdict["level"], "reasons": verdict.get("reasons", []), "files": files}


def _git(cwd: str | None, *args: str) -> list[str]:
    done = subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd)
    if done.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {done.stderr.strip() or 'failed'}")
    return [line for line in done.stdout.splitlines() if line]


def push_fix(branch: str, base: str, state_path: str, remote: str = "origin", cwd: str | None = None,
             brainrc: tuple[str, ...] = ("brainrc",)) -> tuple[bool, str]:
    """Push one fix sha to remote/branch when it is still low risk and inside the PR; else (False, why).

    Run behind an approved Push gate (`watch.md` § Low-risk fixes): the guard doesn't see the push
    this makes, so the gate, not this command, is the approval."""
    try:
        state = json.loads(Path(state_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return False, f"can't read {state_path}: {e}"
    try:
        sha = _git(cwd, "rev-parse", "HEAD")[0]  # one sha: graded, diffed and pushed, so a later commit can't ride along
        current = _git(cwd, "rev-parse", "--abbrev-ref", "HEAD")[0]
    except RuntimeError as e:
        return False, str(e)
    head_ref = subprocess.run(["git", "symbolic-ref", "--quiet", "--short", f"refs/remotes/{remote}/HEAD"],
                              capture_output=True, text=True, cwd=cwd).stdout.strip()  # unset in some clones
    default = head_ref.split("/", 1)[-1] if head_ref else ""
    if branch != state.get("branch") or branch != current:
        return False, f"{branch} isn't this run's branch ({state.get('branch')}) and the one checked out ({current})"
    if branch in {default, state.get("base"), "main", "master"}:
        return False, f"{branch} is a base branch"
    if base not in {state.get("base"), f"{remote}/{state.get('base')}"}:
        return False, f"--base {base} isn't the PR's base ({state.get('base')})"
    if (want := (state.get("gates") or {}).get("push_sha")) and want != sha:
        return False, f"HEAD {sha[:12]} isn't the sha the Push gate showed ({str(want)[:12]})"
    verdict = grade([], base=base, head=sha, cwd=cwd, brainrc=brainrc)
    if verdict["level"] != "low":
        return False, f"the diff grades {verdict['level']}" + (f" ({verdict['why']})" if "why" in verdict else "")
    try:
        _git(cwd, "fetch", "--quiet", remote, branch)
        pushed = f"{remote}/{branch}"
        unpushed = set(_git(cwd, "diff", "--no-renames", "--name-only", f"{pushed}..{sha}"))
        in_pr = set(_git(cwd, "diff", "--no-renames", "--name-only", f"{base}...{pushed}"))
    except RuntimeError as e:
        return False, str(e)
    if not unpushed:
        return False, "nothing to push"
    if outside := sorted(unpushed - in_pr):
        return False, "touches files the PR doesn't change: " + ", ".join(outside)
    if manifests := sorted(f for f in unpushed if any(fnmatch.fnmatch(f.rsplit("/", 1)[-1], m) for m in MANIFESTS)):
        return False, "changes a dependency file: " + ", ".join(manifests)
    done = subprocess.run(["git", "push", remote, f"{sha}:refs/heads/{branch}"], capture_output=True, text=True,
                          cwd=cwd)
    if done.returncode:
        return False, f"git push failed: {done.stderr.strip()}"
    return True, f"pushed {sha[:12]} ({len(unpushed)} file(s)) to {remote}/{branch}"


def mask(size: str, risk: str = "unknown", floor: bool = False) -> dict:
    stages, gates, skipped = list(STAGES[size]), list(GATES[size]), {}
    if floor and risk == "low":
        risk = "medium"  # a sizing floor (security, IAM, prod config, migrations) is never low
    if risk == "high" and size in ("trivial", "small"):
        stages, gates = list(ALL), list(GATES["standard"])
    elif risk == "low" and size == "standard":
        gates.remove("plan")
        skipped["plan"] = "low risk"
    for gate in ("spec", "plan", "deliver"):
        if gate not in gates and gate not in skipped and size != "large":
            skipped[gate] = f"{size} size"
    return {"size": size, "risk": risk, "stages": stages, "gates": gates, "skipped": skipped}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("grade")
    g.add_argument("paths", nargs="*")
    g.add_argument("--base")
    g.add_argument("--head", default="HEAD")
    m = sub.add_parser("mask")
    m.add_argument("size", choices=list(STAGES))
    m.add_argument("--risk", choices=RISKS, default="unknown")
    m.add_argument("--floor", action="store_true")
    f = sub.add_parser("push-fix")
    f.add_argument("branch")
    f.add_argument("--base", required=True)
    f.add_argument("--state", required=True)
    f.add_argument("--remote", default="origin")
    args = ap.parse_args(argv)
    if args.cmd == "grade":
        if args.paths and args.base:
            ap.error("give paths or --base, not both")
        print(json.dumps(grade(args.paths, args.base, args.head)))
        return 0
    if args.cmd == "push-fix":
        ok, why = push_fix(args.branch, args.base, args.state, args.remote)
        print(f"run_gates push-fix: {why}" + ("" if ok else "; nothing pushed, present the Push gate"))
        return 0 if ok else 3
    print(json.dumps(mask(args.size, args.risk, args.floor)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

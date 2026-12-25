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

push-fix is the one command the Deliver gate approves for in-scope fixes on a low-risk run
(`watch.md` § Low-risk fixes). It pushes the branch only when the diff against <base> still grades
low with at least one file, every unpushed commit touches only files the PR already changes, and
none of them is a dependency manifest or lockfile, and the run's Deliver gate was approved under 24
hours ago with fewer than three of these pushes used (`watch.low_risk_pushes` in state.json, which
it counts); otherwise it says why, pushes nothing and exits 3. It never forces. The guard can't see
the push it makes, so these checks, not the guard, are what hold it to the gate's word.

Exit 2 on a bad argument: treat the risk as `unknown`. Stdlib only.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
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


EXTRA_PUSHES = 3
EXTRA_HOURS = 24


def _budget(state: dict, now: datetime) -> str | None:
    """Why the Deliver gate's extra pushes can't be used now, or None when one is left."""
    if (state.get("gates") or {}).get("deliver") != "approved":
        return "the Deliver gate isn't approved"
    at = (((state.get("metrics") or {}).get("gates") or {}).get("deliver") or {}).get("approved_at")
    try:
        approved = datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    except ValueError:
        return "the Deliver gate has no approved_at"
    if approved.tzinfo is None:
        approved = approved.replace(tzinfo=timezone.utc)
    if now - approved > timedelta(hours=EXTRA_HOURS):
        return f"the Deliver gate was approved over {EXTRA_HOURS} hours ago"
    if int((state.get("watch") or {}).get("low_risk_pushes", 0)) >= EXTRA_PUSHES:
        return f"all {EXTRA_PUSHES} extra pushes are used"
    return None


def push_fix(branch: str, base: str, state_path: str, remote: str = "origin", cwd: str | None = None,
             brainrc: tuple[str, ...] = ("brainrc",), now: datetime | None = None) -> tuple[bool, str]:
    """Push HEAD to remote/branch when the fix is still low risk and inside the PR; else (False, why)."""
    try:
        state = json.loads(Path(state_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return False, f"can't read {state_path}: {e}"
    if why := _budget(state, now or datetime.now(timezone.utc)):
        return False, why
    verdict = grade([], base=base, cwd=cwd, brainrc=brainrc)
    if verdict["level"] != "low":
        return False, f"the diff grades {verdict['level']}" + (f" ({verdict['why']})" if "why" in verdict else "")
    try:
        _git(cwd, "fetch", "--quiet", remote, branch)
        pushed = f"{remote}/{branch}"
        unpushed = set(_git(cwd, "diff", "--name-only", f"{pushed}..HEAD"))
        in_pr = set(_git(cwd, "diff", "--name-only", f"{base}...{pushed}"))
    except RuntimeError as e:
        return False, str(e)
    if not unpushed:
        return False, "nothing to push"
    if outside := sorted(unpushed - in_pr):
        return False, "touches files the PR doesn't change: " + ", ".join(outside)
    if manifests := sorted(f for f in unpushed if any(fnmatch.fnmatch(f.rsplit("/", 1)[-1], m) for m in MANIFESTS)):
        return False, "changes a dependency file: " + ", ".join(manifests)
    done = subprocess.run(["git", "push", remote, f"HEAD:{branch}"], capture_output=True, text=True, cwd=cwd)
    if done.returncode:
        return False, f"git push failed: {done.stderr.strip()}"
    state.setdefault("watch", {})["low_risk_pushes"] = int(state["watch"].get("low_risk_pushes", 0)) + 1
    Path(state_path).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    return True, f"pushed {len(unpushed)} file(s) to {remote}/{branch} ({state['watch']['low_risk_pushes']} of {EXTRA_PUSHES})"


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

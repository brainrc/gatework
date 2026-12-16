#!/usr/bin/env python3
"""Which gates a run gets from its size and its risk (brainrc/brainrc#420), and whether a watch fix
may push without the Push gate (#421).

Usage:
  risk_gates.py mask <trivial|small|standard|large> [--risk FILE]
  risk_gates.py push --before FILE --after FILE [--draft] --fix PATH... --scope PATH...

FILE is what `brainrc risk --json` printed (for planned paths or for the branch's diff). A missing,
unreadable or empty FILE, or "-", is risk `unknown`, which counts as medium: the size alone picks
the gates and every push asks. brainrc's table decides the risk; this script only maps it.

`mask` prints JSON: size, risk, the size the stage mask uses, its stages and its gates. A high risk
runs at least the standard mask (Spec, Plan, Deliver) however small the change; low and medium
follow sizing.md's mask for the size.

`push` prints `skip` or `gate: <reason>`. A fix skips the Push gate only when the run was low risk
when sized and is still low with the fix (`--after`, the branch's whole diff), the PR is the run's
own draft (`--draft`), every path the fix touches (`--fix`) is already in the PR's diff or the
task's files (`--scope`), and the fix touches no test (a test change can hide a failing check;
brainrc's `tests` class in `--after` says which paths are tests). Replies to review threads always
go through the gate. Exit 0, or 2 on a
usage error. Stdlib only, Python 3.11+.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

LEVELS = ("low", "medium", "high")
STAGES = {
    "trivial": ["intake", "implement", "verify", "deliver", "done"],
    "small": ["intake", "spec", "implement", "verify", "document", "deliver", "done"],
    "standard": ["intake", "spec", "plan", "implement", "verify", "document", "deliver", "done"],
    "large": ["intake", "spec"],
}
GATES = {"trivial": ["deliver"], "small": ["spec", "deliver"], "standard": ["spec", "plan", "deliver"],
         "large": ["spec"]}
ORDER = ("trivial", "small", "standard", "large")


def verdict(path: str | None) -> dict:
    """A `brainrc risk --json` file, or {} when there is none or it can't be read."""
    if not path or path == "-":
        return {}
    try:
        found = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def level(path: str | None) -> str:
    """The `level` in a `brainrc risk --json` file, or "unknown"."""
    found = verdict(path).get("level")
    return found if found in LEVELS else "unknown"


def test_paths(path: str | None) -> set[str]:
    """The paths brainrc's table puts in its `tests` class, from a `brainrc risk --json` file."""
    paths = set()
    for reason in verdict(path).get("reasons") or []:
        if isinstance(reason, dict) and reason.get("class") == "tests":
            paths.update(p for p in reason.get("paths") or [] if isinstance(p, str))
    return paths


def mask(size: str, risk: str) -> dict:
    used = "standard" if risk == "high" and ORDER.index(size) < ORDER.index("standard") else size
    return {"size": size, "risk": risk, "mask": used, "stages": STAGES[used], "gates": GATES[used]}


def push(before: str, after: str, draft: bool, fix: list[str], scope: list[str],
         tests: set[str] = frozenset()) -> str:
    if before != "low":
        return f"gate: the run was sized at {before} risk"
    if after != "low":
        return f"gate: with this fix the diff is {after} risk"
    if not draft:
        return "gate: the PR isn't the run's draft"
    outside = sorted(set(fix) - set(scope))
    if not fix:
        return "gate: no fix commit to push"
    if outside:
        return "gate: the fix touches paths outside the run's diff: " + ", ".join(outside)
    touched = sorted(set(fix) & tests)
    if touched:
        return "gate: the fix changes tests: " + ", ".join(touched)
    return "skip"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="risk_gates.py", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("mask")
    m.add_argument("size", choices=ORDER)
    m.add_argument("--risk")
    p = sub.add_parser("push")
    p.add_argument("--before", required=True)
    p.add_argument("--after", required=True)
    p.add_argument("--draft", action="store_true")
    p.add_argument("--fix", nargs="+", default=[])
    p.add_argument("--scope", nargs="*", default=[])
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if args.cmd == "mask":
        print(json.dumps(mask(args.size, level(args.risk))))
    else:
        print(push(level(args.before), level(args.after), args.draft, args.fix, args.scope,
                   test_paths(args.after)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

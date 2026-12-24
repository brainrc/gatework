#!/usr/bin/env python3
"""A run's stages and gates from its size and its risk (`references/sizing.md` § Risk).

Usage:
  run_gates.py mask <trivial|small|standard|large> [--risk low|medium|high|unknown]

Prints JSON: `stages` to run, `gates` to stop at, and `skipped` (gate: why) for `state.gates`.
The risk is `level` from `brainrc risk --json`; `unknown` (no `brainrc risk`, or it failed) and
`medium` leave the size's mask as it is. High risk runs every gate at any size up to standard, so a
one-line hook change goes through Spec, Plan and Deliver. Low risk drops the Plan gate of a
standard run: the plan is still written, and the run goes on without stopping there. A large run
stops after its Spec gate whatever the risk. Exit 2 on a bad argument. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import sys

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


def mask(size: str, risk: str = "unknown") -> dict:
    stages, gates, skipped = list(STAGES[size]), list(GATES[size]), {}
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
    m = sub.add_parser("mask")
    m.add_argument("size", choices=list(STAGES))
    m.add_argument("--risk", choices=RISKS, default="unknown")
    args = ap.parse_args(argv)
    print(json.dumps(mask(args.size, args.risk)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Run and campaign budgets: parse a `--budget` value, and check what a run has spent against it.

Usage:
  run_budget.py parse "tokens=2000000,usd=20,minutes=120"
  run_budget.py check <specs/<slug> | specs/campaign-<slug>> [--tokens N] [--usd X] [--now ISO]

`parse` prints the budget as JSON for `state.json` → `budget` (or `campaign.json` → `budget`);
exit 2 on a bad value. `check` reads `budget` and `started_at` (`metrics.started_at` in a run) and
prints one line per limit. Minutes are wall minutes since the start, less the time gates waited for
the user (`metrics.gates.*`: presented_at to approved_at). For a campaign, the gate waits of every
member run found under the same `specs/` count too. Tokens and USD are the harness's figures given
with `--tokens`/`--usd`; without them, `ccusage daily` totals from the start date to today, an upper
bound (they include other work on those days); with neither, the limit is `unchecked`.
Exit 3 when any limit is reached, naming it (`exceeded minutes 245/240`); else 0. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

LIMITS = ("tokens", "usd", "minutes")
DEFAULT = {"minutes": 240}  # references/guardrails.md § Budgets


def parse(text: str) -> dict:
    budget = {}
    for part in filter(None, (p.strip() for p in text.split(","))):
        key, sep, value = part.partition("=")
        key = key.strip()
        if not sep or key not in LIMITS:
            raise ValueError(f"`{part}`: use tokens=N, usd=X or minutes=N")
        if key in budget:
            raise ValueError(f"`{key}` given twice")
        try:
            number = float(value)
        except ValueError:
            raise ValueError(f"`{part}`: not a number") from None
        if not 0 < number < float("inf"):  # false for nan too
            raise ValueError(f"`{part}`: must be more than 0")
        budget[key] = number if key == "usd" else int(number)
        if budget[key] <= 0:
            raise ValueError(f"`{part}`: must be at least 1")
    if not budget:
        raise ValueError("empty budget: give at least one of tokens, usd, minutes")
    return budget


def _time(value) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        when = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def gate_wait_minutes(state: dict) -> float:
    total = 0.0
    gates = (state.get("metrics") or {}).get("gates") or {}
    for gate in gates.values() if isinstance(gates, dict) else ():
        if not isinstance(gate, dict):
            continue
        presented, approved = _time(gate.get("presented_at")), _time(gate.get("approved_at"))
        if presented and approved and approved > presented:
            total += (approved - presented).total_seconds() / 60
    return total


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: {exc}") from None
    if not isinstance(data, dict):
        raise ValueError(f"{path}: not a JSON object")  # noqa: TRY004 (main reports every bad input as ValueError)
    return data


def load(run: Path) -> tuple[dict, datetime | None, float]:
    """The budget, the start time and the gate-wait minutes of a run or a campaign folder."""
    if (run / "campaign.json").is_file():
        data = _read(run / "campaign.json")
        refs = {m.get("ref") for m in data.get("members", []) if isinstance(m, dict)}
        waits = gate_wait_minutes(data)
        for path in sorted(run.parent.glob("*/state.json")):
            try:
                state = _read(path)
            except ValueError:
                continue
            if (state.get("ticket") or {}).get("ref") in refs:
                waits += gate_wait_minutes(state)
        return data.get("budget") or {}, _time(data.get("started_at")), waits
    data = _read(run / "state.json")
    return data.get("budget") or {}, _time((data.get("metrics") or {}).get("started_at")), gate_wait_minutes(data)


def ccusage(since: datetime, until: datetime, timeout: float = 30) -> tuple[float, float] | None:
    exe = shutil.which("ccusage")
    if not exe:
        return None
    cmd = [exe, "daily", "--json", "--since", since.strftime("%Y%m%d"), "--until", until.strftime("%Y%m%d")]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        totals = json.loads(proc.stdout).get("totals") if proc.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError, AttributeError):
        return None
    if not isinstance(totals, dict):
        return None
    tokens, cost = totals.get("totalTokens"), totals.get("totalCost")
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (tokens, cost)):
        return None
    return float(tokens), float(cost)


def check(run: Path, tokens: float | None, usd: float | None, now: datetime) -> tuple[int, list[str]]:
    budget, started, waits = load(run)
    if not isinstance(budget, dict) or not budget:
        return 0, ["no budget set"]
    spent: dict[str, tuple[float, str]] = {}
    if started:
        spent["minutes"] = (max(0.0, (now - started).total_seconds() / 60 - waits), "")
    if tokens is not None:
        spent["tokens"] = (tokens, "")
    if usd is not None:
        spent["usd"] = (usd, "")
    if started and ({"tokens", "usd"} & set(budget)) - set(spent):
        totals = ccusage(started, now)
        if totals:
            spent.setdefault("tokens", (totals[0], " (ccusage, whole days: an upper bound)"))
            spent.setdefault("usd", (totals[1], " (ccusage, whole days: an upper bound)"))
    lines, exceeded = [], False
    for key in LIMITS:
        if key not in budget:
            continue
        limit = budget[key]
        if key not in spent:
            lines.append(f"unchecked {key} limit {_fmt(key, limit)}: no figure")
            continue
        value, note = spent[key]
        over = value >= limit
        exceeded |= over
        lines.append(f"{'exceeded' if over else 'ok'} {key} {_fmt(key, value)}/{_fmt(key, limit)}{note}")
    return (3 if exceeded else 0), lines


def _fmt(key: str, value: float) -> str:
    return f"{value:.2f}" if key == "usd" else str(int(value))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("parse")
    p.add_argument("value")
    c = sub.add_parser("check")
    c.add_argument("run", type=Path)
    c.add_argument("--tokens", type=float)
    c.add_argument("--usd", type=float)
    c.add_argument("--now", help="ISO time to check at (tests)")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "parse":
            print(json.dumps(parse(args.value), sort_keys=True))
            return 0
        now = _time(args.now) if args.now else datetime.now(UTC)
        if now is None:
            raise ValueError(f"--now {args.now!r}: not an ISO time")
        code, lines = check(args.run, args.tokens, args.usd, now)
    except ValueError as exc:
        print(f"run_budget: {exc}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Run and campaign budgets: parse a `--budget` value, and check what a run has spent against it.

Usage:
  run_budget.py parse "tokens=2000000,usd=20,minutes=120"
  run_budget.py check <specs/<slug> | specs/campaign-<slug>> [--tokens N] [--usd X] [--now ISO]

`parse` prints the budget as JSON for `state.json` → `budget` (or `campaign.json` → `budget`);
exit 2 on a bad value. `check` reads `budget` and `started_at` (`metrics.started_at` in a run) and
prints one line per limit. A run's minutes run from its start to its Deliver gate (or now), less the
time gates waited for the user (`metrics.gates.*`: presented_at to approved_at, or to now for one
still waiting), so watch and measure never count. A campaign's are the time any of its member runs
under the same `specs/` was working, overlaps counted once, plus its own time before the first
member started, so waiting for earlier PRs to merge never counts. Tokens and USD
are the harness's figures given with `--tokens`/`--usd` (not for a campaign, whose spend is every
member's); without them, `ccusage daily` totals from the start date to today, an upper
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


Interval = tuple[datetime, datetime]


def gate_waits(state: dict, end: datetime) -> list[Interval]:
    """When the run waited at a gate for the user: presented_at to approved_at, or to `end` for a
    gate still waiting."""
    waits = []
    gates = (state.get("metrics") or {}).get("gates") or {}
    for gate in gates.values() if isinstance(gates, dict) else ():
        if not isinstance(gate, dict):
            continue
        presented, approved = _time(gate.get("presented_at")), _time(gate.get("approved_at"))
        if presented and (approved or end) > presented:
            waits.append((presented, min(approved or end, end)))
    return waits


def _merged_minutes(intervals: list[Interval], start: datetime, end: datetime) -> float:
    """Minutes covered by the intervals inside start..end, overlaps counted once."""
    total, reach = 0.0, start
    for a, b in sorted((max(a, start), min(b, end)) for a, b in intervals):
        if b <= reach:
            continue
        total += (b - max(a, reach)).total_seconds() / 60
        reach = b
    return total


def _deliver_at(state: dict) -> datetime | None:
    """When the run reached its Deliver gate: the clock stops there, so watch, records, clean-up
    and measure never count against the budget."""
    gate = ((state.get("metrics") or {}).get("gates") or {}).get("deliver")
    return _time(gate.get("presented_at")) if isinstance(gate, dict) else None


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: {exc}") from None
    if not isinstance(data, dict):
        raise ValueError(f"{path}: not a JSON object")  # noqa: TRY004 (main reports every bad input as ValueError)
    return data


def _working(start: datetime, end: datetime, waits: list[Interval]) -> list[Interval]:
    """start..end with the gate waits cut out."""
    out, at = [], start
    for a, b in sorted((max(a, start), min(b, end)) for a, b in waits):
        if a > at:
            out.append((at, a))
        at = max(at, b)
    if end > at:
        out.append((at, end))
    return out


def _run_working(state: dict, now: datetime) -> list[Interval]:
    """A run's working time: its start to its Deliver gate (or now), less its gate waits."""
    started = _time((state.get("metrics") or {}).get("started_at"))
    end = min(_deliver_at(state) or now, now)
    return _working(started, end, gate_waits(state, end)) if started and end > started else []


def load(run: Path, now: datetime) -> tuple[dict, datetime | None, float, bool]:
    """(budget, start, working minutes, is a campaign) of a run or a campaign folder. A run works
    from its start to its Deliver gate (or now), less the time gates waited for the user. A
    campaign works whenever one of its member runs does, overlaps counted once, plus its own time
    before its first member starts (less the campaign's own gate waits), so waiting for earlier PRs
    to merge never counts."""
    if (run / "campaign.json").is_file():
        data = _read(run / "campaign.json")
        started = _time(data.get("started_at"))
        refs = {m.get("ref") for m in data.get("members", []) if isinstance(m, dict)}
        spans: list[Interval] = []
        for path in sorted(run.parent.glob("*/state.json")):
            try:
                state = _read(path)
            except ValueError:
                continue
            if (state.get("ticket") or {}).get("ref") in refs:
                spans += _run_working(state, now)
        if started:
            first = min((a for a, _ in spans), default=now)
            spans += _working(started, min(first, now), gate_waits(data, now))
        return data.get("budget") or {}, started, _merged_minutes(spans, started or now, now), True
    data = _read(run / "state.json")
    started = _time((data.get("metrics") or {}).get("started_at"))
    return data.get("budget") or {}, started, _merged_minutes(_run_working(data, now), started or now, now), False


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
    budget, started, minutes, campaign = load(run, now)
    if campaign and (tokens is not None or usd is not None):
        raise ValueError("a campaign's spend is every member's: leave --tokens and --usd off, "
                         "and ccusage's totals are used")
    if not isinstance(budget, dict) or not budget:
        return 0, ["no budget set"]
    spent: dict[str, tuple[float, str]] = {}
    if started:
        spent["minutes"] = (max(0.0, minutes), "")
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

#!/usr/bin/env python3
"""
alert_fatigue_scorer.py

Rank alerts by how likely they are to wear out whoever is on call.

An alert rule can't tell you how noisy it is -- only its history can. This
script takes the alert inventory plus an export of past firings and gives each
alert a score from 0 to 100:

    Firing rate            up to 40   full points at 2+ firings a day
    Cleared within 5 min   up to 30   share of firings that were gone before
                                      anyone could act on them
    No runbook                   15
    No owner                     15

The weights are a judgement call, not an industry standard. Change the
constants below if your team sees it differently.

Alerts that never fired score 0. Alerts with fewer than 3 firings get no points
for clearing quickly, because that is too few to call a pattern. Alerts that
fired but aren't in the inventory are scored as having no owner and no runbook.

Usage
-----
    python3 alert_fatigue_scorer.py alerts.json history.json --days 28
    python3 alert_fatigue_scorer.py alerts.json history.json --team data-platform
    python3 alert_fatigue_scorer.py alerts.json history.json --threshold 70 --json

Inventory (same format as runbook-coverage-checker)
---------------------------------------------------
[{"name": "KafkaConsumerLagHigh", "severity": "critical",
  "team": "data-platform", "runbook_url": "https://wiki.internal/runbooks/lag"}]

History (ended_at is null while the alert is still firing)
----------------------------------------------------------
[{"alert": "KafkaConsumerLagHigh",
  "started_at": "2026-12-03T02:14:00Z", "ended_at": "2026-12-03T02:17:00Z"}]

Exit codes
  0   No alert is at or above the threshold
  1   At least one alert is at or above the threshold
  2   Input error
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RATE_POINTS = 40
QUICK_CLEAR_POINTS = 30
NO_RUNBOOK_POINTS = 15
NO_OWNER_POINTS = 15

FULL_RATE_PER_DAY = 2
QUICK_CLEAR = timedelta(minutes=5)
MIN_FIRINGS_FOR_PATTERN = 3

UNOWNED = "unassigned"


class InputError(Exception):
    pass


def load_list(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise InputError(f"could not read {path}: {exc}")
    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        raise InputError(f"{path} must be a JSON array of objects")
    return data


def parse_time(value: str) -> datetime:
    # Python 3.9 and 3.10 don't accept a trailing Z
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def load_inventory(path: Path) -> dict[str, dict]:
    alerts = {}
    for i, item in enumerate(load_list(path)):
        name = item.get("name")
        if not name:
            raise InputError(f"{path}: entry {i} has no 'name'")
        if name in alerts:
            raise InputError(f"{path}: '{name}' is listed twice")
        alerts[name] = item
    return alerts


def load_history(path: Path, days: int) -> dict[str, list[tuple]]:
    """Return {alert name: [(started, ended or None), ...]}."""
    history: dict[str, list[tuple]] = {}
    starts = []
    for i, item in enumerate(load_list(path)):
        try:
            name = item["alert"]
            start = parse_time(item["started_at"])
            end = parse_time(item["ended_at"]) if item.get("ended_at") else None
        except (KeyError, ValueError, AttributeError) as exc:
            raise InputError(f"{path}: entry {i} is invalid: {exc!r}")
        if end and end < start:
            raise InputError(f"{path}: entry {i} ends before it starts")
        history.setdefault(name, []).append((start, end))
        starts.append(start)

    if starts and max(starts) - min(starts) > timedelta(days=days):
        raise InputError(f"{path} covers more than {days} days -- set --days to match the export")
    return history


def score_alert(name: str, meta: dict, firings: list[tuple], days: int) -> dict:
    team = meta.get("team") or UNOWNED
    per_day = len(firings) / days
    quick = sum(1 for start, end in firings if end and end - start <= QUICK_CLEAR)

    score = 0.0
    reasons = []
    if firings:
        score += RATE_POINTS * min(per_day / FULL_RATE_PER_DAY, 1)
        reasons.append(f"fired {len(firings)}x")
        if len(firings) >= MIN_FIRINGS_FOR_PATTERN and quick:
            share = quick / len(firings)
            score += QUICK_CLEAR_POINTS * share
            reasons.append(f"{share:.0%} cleared in 5 min")
        if not meta.get("runbook_url"):
            score += NO_RUNBOOK_POINTS
            reasons.append("no runbook")
        if team == UNOWNED:
            score += NO_OWNER_POINTS
            reasons.append("no owner")

    return {
        "name": name,
        "team": team,
        "severity": meta.get("severity", "unknown"),
        "score": round(score),
        "firings": len(firings),
        "firings_per_day": round(per_day, 2),
        "cleared_within_5m": quick,
        "reasons": reasons,
    }


def render_text(results: list[dict], days: int, threshold: int) -> str:
    fired = [r for r in results if r["firings"]]
    lines = [
        "ALERT FATIGUE REPORT",
        "=" * 78,
        f"History      : {days} days, {sum(r['firings'] for r in fired)} firings",
        f"Alerts       : {len(results)} ({len(results) - len(fired)} never fired)",
        f"Score >= {threshold:<4}: {sum(1 for r in results if r['score'] >= threshold)}",
        "",
        f"{'SCORE':>5}  {'ALERT':<30} {'TEAM':<22} WHY",
        "-" * 78,
    ]
    for r in fired:
        lines.append(f"{r['score']:>5}  {r['name']:<30} {r['team']:<22} {', '.join(r['reasons'])}")

    teams: dict[str, list[dict]] = {}
    for r in results:
        teams.setdefault(r["team"], []).append(r)
    lines += ["", f"{'TEAM':<22} {'ALERTS':>6} {'FIRINGS':>8} {'OVER THRESHOLD':>15}", "-" * 78]
    for team, rows in sorted(teams.items(), key=lambda t: (-sum(r["firings"] for r in t[1]), t[0])):
        over = sum(1 for r in rows if r["score"] >= threshold)
        lines.append(f"{team:<22} {len(rows):>6} {sum(r['firings'] for r in rows):>8} {over:>15}")
    return "\n".join(lines)


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def main() -> int:
    parser = argparse.ArgumentParser(description="Rank alerts by on-call fatigue risk.")
    parser.add_argument("inventory", type=Path, help="JSON file listing alert rules")
    parser.add_argument("history", type=Path, help="JSON file listing past firings")
    parser.add_argument("--days", type=positive_int, default=28,
                        help="Days the history export covers (default: 28)")
    parser.add_argument("--threshold", type=positive_int, default=50,
                        help="Exit 1 if any alert scores this or higher (default: 50)")
    parser.add_argument("--team", help="Only report on one team")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of a table")
    args = parser.parse_args()

    try:
        inventory = load_inventory(args.inventory)
        history = load_history(args.history, args.days)
        results = [
            score_alert(name, inventory.get(name, {}), history.get(name, []), args.days)
            for name in {**inventory, **history}
        ]
        if args.team:
            results = [r for r in results if r["team"].lower() == args.team.lower()]
            if not results:
                raise InputError(f"no alerts found for team '{args.team}'")
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    results.sort(key=lambda r: (-r["score"], -r["firings"], r["name"]))
    if args.json:
        print(json.dumps({"days": args.days, "threshold": args.threshold, "alerts": results}, indent=2))
    else:
        print(render_text(results, args.days, args.threshold))
    return 1 if any(r["score"] >= args.threshold for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())

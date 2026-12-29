# Alert Fatigue Scorer

Rank alerts by how likely they are to wear out whoever is on call, so you know
which ones to fix or delete first.

## Why

An alert rule doesn't tell you how noisy it is. Only its history does. This
script takes your alert inventory plus an export of past firings, scores each
alert from 0 to 100, and says why it got that score.

The signal it cares about most after volume is how often an alert clears before
anyone could have acted on it. If that is most of the time, the page isn't
asking anyone to do anything.

## Usage

Python 3.9+, no dependencies.

```
python3 alert_fatigue_scorer.py specs/mobility-platform-alerts.json specs/alert-history.json
```

```
ALERT FATIGUE REPORT
==============================================================================
History      : 28 days, 195 firings
Alerts       : 11 (1 never fired)
Score >= 50  : 4

SCORE  ALERT                          TEAM                   WHY
------------------------------------------------------------------------------
   81  NodeMemoryPressure             platform-engineering   fired 61x, 85% cleared in 5 min, no runbook
   75  LegacyFareCacheMissRatio       unassigned             fired 33x, 73% cleared in 5 min, no runbook, no owner
   54  DriverMatchingQueueDepthHigh   mobility-platform      fired 23x, 74% cleared in 5 min, no runbook
   53  KafkaConsumerLagHigh           data-platform          fired 44x, 70% cleared in 5 min
   29  RedisEvictionRateHigh          data-platform          fired 12x, 17% cleared in 5 min, no runbook
   18  DriverOnboardingJobFailed      driver-experience      fired 4x, no runbook
   13  RidesDispatchLatencyHigh       mobility-platform      fired 9x, 22% cleared in 5 min
    9  PaymentGatewayErrorRateHigh    payments-platform      fired 6x, 17% cleared in 5 min
    1  SLOBurnRateHigh                platform-engineering   fired 2x
    1  IngressCertExpirySoon          platform-engineering   fired 1x

TEAM                   ALERTS  FIRINGS  OVER THRESHOLD
------------------------------------------------------------------------------
platform-engineering        4       64               1
data-platform               2       56               1
unassigned                  1       33               1
mobility-platform           2       32               1
payments-platform           1        6               0
driver-experience           1        4               0
```

`LegacyFareCacheMissRatio` fired but isn't in the inventory, so it is scored as
having no owner and no runbook.

| Option | Default | What it does |
|---|---|---|
| `--days` | 28 | Days the history export covers. Set this to match your export, or the firing rate will be wrong |
| `--threshold` | 50 | Exit 1 if any alert scores this or higher |
| `--team` | all | Only report on one team |
| `--json` | off | Emit JSON instead of a table |

Exit codes: `0` nothing at or above the threshold, `1` at least one alert is,
`2` input error.

## How the score works

| Signal | Points |
|---|---|
| Firing rate | up to 40, reached at 2 or more firings a day |
| Cleared within 5 minutes | up to 30, by share of firings |
| No runbook | 15 |
| No owner | 15 |

**These weights are a judgement call, not an industry standard.** They are
constants at the top of the script, so change them if your team disagrees.

- An alert that never fired scores 0.
- An alert with fewer than 3 firings gets no points for clearing quickly. That
  is too few to call a pattern.
- An alert that is still firing doesn't count as cleared.

## Input

**Inventory:** the same JSON format as the
[Runbook Coverage Checker](../runbook-coverage-checker/). `name` is required.
A missing `team` counts as no owner and a missing `runbook_url` as no runbook.

**History:** one entry per firing. `ended_at` is `null` while it is still firing.

```json
[
  {
    "alert": "KafkaConsumerLagHigh",
    "started_at": "2026-12-03T02:14:00Z",
    "ended_at": "2026-12-03T02:17:00Z"
  }
]
```

The files in [`specs/`](./specs/) are made-up sample data.

## Limitations

- It doesn't connect to Prometheus, Alertmanager or PagerDuty. You export the
  history and convert it to the format above.
- It can't tell whether an alert cleared by itself or someone fixed it within 5
  minutes. Check before deleting anything.
- Night-time pages count the same as daytime ones.
- Only `runbook_url` counts as a runbook. It doesn't look in a runbooks directory
  the way the coverage checker does.
- A high score means "look at this", not "silence this". Severity is not part of
  the score, so a noisy critical alert may need a better threshold, not removal.

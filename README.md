# Agent Calendar Orchestration PoC

This CLI takes a scheduling goal string plus policy settings (work hours, lunch, notice, duration, timezone) and a mock calendar of busy blocks, then returns the earliest open slot, a dry-run event preview, and a JSON trace of rejected times. It exists so a reviewer can inspect why a slot was chosen before any calendar write.

## Run It Locally

```bash
git clone https://github.com/arni1596/agent-calendar-orchestration-poc.git
cd agent-calendar-orchestration-poc && python -m pip install -e ".[dev]"
python -m pytest
```

## How It Works & Trade-offs

- Settings load from environment variables or `.env` (`src/config.py`). Candidate starts are generated on `SLOT_STEP_MIN` inside a day window, then kept only when the full meeting sits on a weekday, inside work hours, outside lunch, and after `MIN_NOTICE_HOURS`.
- Busy intervals use half-open overlap (`max(start) < min(end)`), so a meeting that ends exactly when another starts is free. The engine picks the earliest remaining start and writes `runs/sim_*.json`.
- `MockCalendarClient` inserts the same 10:00–10:30 and 15:00–15:45 blocks on every day in the window. There is no live Google Calendar client; `simulate` never needs OAuth credentials.
- The `--goal` string is copied into the event description. Duration and preferred dates are not parsed from that text; they come from policy defaults.
- Conflict filtering is O(candidates × busy blocks). A 5-minute step over a long window, or a dense calendar, makes the scan slower. Traces keep only the first 10 rejection strings.
- Calendar payloads may use offset `dateTime` values, date-only all-day bounds, null timestamps, or repeated event IDs. Missing bounds are skipped; a repeated ID keeps the first interval.
- The mock adapter stamps busy blocks with the window's clock, not a second timezone conversion. Multi-user calendars, recurring-event expansion, and a real free/busy API are out of scope.

## Verification

```text
$ python -m pytest -q
........                                                                 [100%]
8 passed in 0.15s
```

Dry-run CLI (no credentials):

```text
$ python -m src.app simulate --dry-run --goal "Schedule a 30-minute interview preparation block this week."
Simulation complete
Status: dry_run
Simulation trace saved to runs/<request_id>.json
```

Live demo: https://arni1596.github.io/projects/calendar/

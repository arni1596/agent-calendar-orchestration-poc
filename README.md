# Calendar scheduling dry run

## What it does

Finds the earliest available meeting slot given notice, duration and work-hour rules. Writes a JSON explanation and event preview against a mock calendar.

## Quickstart

```sh
python -m pip install -e '.[dev]'
python -m src.app simulate --dry-run --goal 'Schedule a 30-minute interview preparation block this week.'
python -m pytest
```

## Architecture & trade-offs

Policy configuration feeds candidate generation and conflict filtering; the first eligible slot is returned. JSON traces under `runs/` retain rejected candidates and policy decisions. No live calendar or general natural-language parser is implemented; the demo never creates real events.

## Live demo / proof

[Browser dry run](https://arni1596.github.io/projects/calendar/) · [Rules](src/orchestration/rules.py) · [Regression tests](tests/test_regression.py). A 45-minute meeting with five hours of notice selects 2:30 PM Chicago time in the documented sample.

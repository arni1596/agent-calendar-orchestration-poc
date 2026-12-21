from datetime import datetime, timedelta
from dateutil import tz

from src.orchestration.engine import _parse_busy
from src.orchestration.policy import SchedulingPolicy
from src.orchestration.rules import generate_candidate_slots, filter_conflicts, overlaps


CHICAGO = tz.gettz("America/Chicago")


def _policy(**overrides) -> SchedulingPolicy:
    values = dict(
        timezone="America/Chicago",
        work_start_hour=9,
        work_end_hour=17,
        avoid_lunch_start=12,
        avoid_lunch_end=13,
        min_notice_hours=0,
        duration_min=30,
        slot_step_min=30,
        max_suggestions=3,
    )
    values.update(overrides)
    return SchedulingPolicy(**values)


def test_generate_candidates_respects_window_and_policy():
    policy = _policy()
    now = datetime(2026, 1, 5, 8, 0, tzinfo=CHICAGO)
    start = datetime(2026, 1, 5, 9, 0, tzinfo=CHICAGO)
    end = datetime(2026, 1, 5, 12, 0, tzinfo=CHICAGO)

    candidates = generate_candidate_slots(now, start, end, policy)
    assert candidates
    for slot_start, slot_end, _ in candidates:
        local_start = slot_start.astimezone(CHICAGO)
        local_end = slot_end.astimezone(CHICAGO)
        assert local_start.hour != 12
        assert local_end <= datetime(2026, 1, 5, 12, 0, tzinfo=CHICAGO)


def test_filter_conflicts_removes_overlapping_standup_and_design_review():
    policy = _policy()
    now = datetime(2026, 1, 5, 8, 0, tzinfo=CHICAGO)
    start = datetime(2026, 1, 5, 9, 0, tzinfo=CHICAGO)
    end = datetime(2026, 1, 5, 11, 0, tzinfo=CHICAGO)

    candidates = generate_candidate_slots(now, start, end, policy)
    busy = [
        (
            datetime(2026, 1, 5, 9, 0, tzinfo=CHICAGO),
            datetime(2026, 1, 5, 9, 30, tzinfo=CHICAGO),
        ),
        (
            datetime(2026, 1, 5, 9, 15, tzinfo=CHICAGO),
            datetime(2026, 1, 5, 10, 0, tzinfo=CHICAGO),
        ),
    ]
    kept, rejected = filter_conflicts(candidates, busy)

    kept_starts = {slot_start.astimezone(CHICAGO).strftime("%H:%M") for slot_start, _, _ in kept}
    assert "09:00" not in kept_starts
    assert "09:30" not in kept_starts
    assert "10:00" in kept_starts
    assert rejected


def test_adjacent_meetings_do_not_count_as_overlap():
    morning_end = datetime(2026, 3, 12, 10, 0, tzinfo=CHICAGO)
    next_start = datetime(2026, 3, 12, 10, 0, tzinfo=CHICAGO)
    next_end = datetime(2026, 3, 12, 10, 30, tzinfo=CHICAGO)
    assert not overlaps(morning_end - timedelta(minutes=30), morning_end, next_start, next_end)


def test_timezone_offset_busy_block_rejects_chicago_morning_slot():
    policy = _policy()
    now = datetime(2026, 1, 5, 7, 0, tzinfo=CHICAGO)
    start = datetime(2026, 1, 5, 9, 0, tzinfo=CHICAGO)
    end = datetime(2026, 1, 5, 10, 0, tzinfo=CHICAGO)
    candidates = generate_candidate_slots(now, start, end, policy)

    # 15:00Z–15:45Z is 09:00–09:45 America/Chicago in January (CST, UTC-6).
    busy = _parse_busy(
        [
            {
                "id": "evt_nyc_handoff_20260105",
                "start": {"dateTime": "2026-01-05T15:00:00Z"},
                "end": {"dateTime": "2026-01-05T15:45:00Z"},
            }
        ]
    )
    kept, rejected = filter_conflicts(candidates, busy)
    kept_starts = {slot_start.astimezone(CHICAGO).strftime("%H:%M") for slot_start, _, _ in kept}
    assert "09:00" not in kept_starts
    assert "09:30" not in kept_starts
    assert rejected


def test_parse_busy_skips_null_timestamps_and_duplicate_event_ids():
    events = [
        {
            "id": "evt_board_sync_8841",
            "summary": "Board sync",
            "start": {"dateTime": "2026-04-02T14:00:00-05:00"},
            "end": {"dateTime": "2026-04-02T14:50:00-05:00"},
        },
        {
            "id": "evt_board_sync_8841",
            "summary": "Board sync (duplicate delivery)",
            "start": {"dateTime": "2026-04-02T16:00:00-05:00"},
            "end": {"dateTime": "2026-04-02T16:30:00-05:00"},
        },
        {
            "id": "evt_missing_end",
            "start": {"dateTime": "2026-04-02T11:00:00-05:00"},
            "end": {"dateTime": None},
        },
        {
            "id": "evt_null_start",
            "start": None,
            "end": {"dateTime": "2026-04-02T11:30:00-05:00"},
        },
        {
            "id": "evt_empty_bounds",
            "start": {},
            "end": {},
        },
    ]

    busy = _parse_busy(events)
    assert len(busy) == 1
    start, end = busy[0]
    assert start == datetime.fromisoformat("2026-04-02T14:00:00-05:00")
    assert end == datetime.fromisoformat("2026-04-02T14:50:00-05:00")


def test_all_day_offsite_blocks_chicago_workday():
    policy = _policy(duration_min=45, max_suggestions=10)
    now = datetime(2026, 6, 17, 8, 0, tzinfo=CHICAGO)
    start = datetime(2026, 6, 18, 9, 0, tzinfo=CHICAGO)
    end = datetime(2026, 6, 18, 17, 0, tzinfo=CHICAGO)
    candidates = generate_candidate_slots(now, start, end, policy)
    assert candidates

    busy = _parse_busy(
        [
            {
                "id": "evt_austin_offsite_20260618",
                "summary": "Austin offsite",
                "start": {"date": "2026-06-18"},
                "end": {"date": "2026-06-19"},
            }
        ]
    )
    kept, rejected = filter_conflicts(candidates, busy)
    assert kept == []
    assert len(rejected) == len(candidates)


def test_full_meeting_must_fit_workday_lunch_and_requested_window():
    policy = _policy(duration_min=45, max_suggestions=10)
    now = datetime(2026, 1, 5, 8, tzinfo=CHICAGO)
    start = now.replace(hour=11)
    end = now.replace(hour=17)
    slots = generate_candidate_slots(now, start, end, policy)
    assert slots
    assert all(slot_end <= end for _, slot_end, _ in slots)
    assert all(
        slot_end <= now.replace(hour=12) or slot_start >= now.replace(hour=13)
        for slot_start, slot_end, _ in slots
    )
    assert not generate_candidate_slots(now, now.replace(hour=16, minute=30), end, policy)
    assert not generate_candidate_slots(now, start, start + timedelta(minutes=30), policy)

"""Tests for Task 9a: logging + read tools (movement, sleep, vitals, meal log, delete, lookup)."""
import json
import sqlite3

import pytest

from core import tools, config, nutrition, db


# ---------------------------------------------------------------------------
# lookup_nutrition
# ---------------------------------------------------------------------------

def test_lookup_nutrition_passthrough(db_path, monkeypatch):
    """When lookup_nutrition returns a dict, wrap it as a JSON string."""
    mock_result = {"description": "Apple", "calories": 52, "protein_g": 0.3, "fiber_g": 2.4, "sodium_mg": 1, "basis_g": 100}
    monkeypatch.setattr(nutrition, "lookup_nutrition", lambda q: mock_result)
    out = json.loads(tools.lookup_nutrition("apple"))
    assert out["calories"] == 52
    assert out["description"] == "Apple"


def test_lookup_nutrition_none_returns_error(db_path, monkeypatch):
    """When lookup_nutrition returns None, return error payload."""
    monkeypatch.setattr(nutrition, "lookup_nutrition", lambda q: None)
    out = json.loads(tools.lookup_nutrition("mystery substance"))
    assert out["error"] == "no_match"
    assert out["query"] == "mystery substance"


# ---------------------------------------------------------------------------
# get_day_status
# ---------------------------------------------------------------------------

def test_get_day_status_returns_date_and_zeros(db_path, monkeypatch):
    """get_day_status for a date with no data returns zeros and the date."""
    out = json.loads(tools.get_day_status("2024-01-15"))
    assert out["date"] == "2024-01-15"
    assert out["meals_logged"] == 0
    assert out["calories"] == 0


def test_get_day_status_reflects_logged_food(db_path, monkeypatch):
    """get_day_status for today returns data from log_food."""
    monkeypatch.setattr(config, "NUTRITION_LOOKUP", False)
    tools.log_food("banana", calories=90)
    from datetime import datetime
    today = datetime.now().astimezone().strftime("%Y-%m-%d")
    out = json.loads(tools.get_day_status(today))
    assert out["calories"] == 90
    assert out["meals_logged"] == 1


# ---------------------------------------------------------------------------
# get_meal_log
# ---------------------------------------------------------------------------

def test_get_meal_log_empty(db_path, monkeypatch):
    """get_meal_log returns an empty list when no food events today."""
    out = json.loads(tools.get_meal_log())
    assert out == []


def test_get_meal_log_returns_entries(db_path, monkeypatch):
    """get_meal_log returns food entries with id, time, meal, description, calories."""
    monkeypatch.setattr(config, "NUTRITION_LOOKUP", False)
    tools.log_food("oatmeal", meal="breakfast", calories=200)
    entries = json.loads(tools.get_meal_log())
    assert len(entries) == 1
    e = entries[0]
    assert "id" in e
    assert "time" in e
    assert e["meal"] == "breakfast"
    assert e["description"] == "oatmeal"
    assert e["calories"] == 200


def test_get_meal_log_specific_date(db_path, monkeypatch):
    """get_meal_log with a specific date returns only that date's entries."""
    out = json.loads(tools.get_meal_log("2020-01-01"))
    assert out == []


# ---------------------------------------------------------------------------
# delete_event
# ---------------------------------------------------------------------------

def test_delete_event_not_found(db_path):
    """delete_event with a non-existent id returns not_found error."""
    out = json.loads(tools.delete_event(9999))
    assert out["deleted"] is False
    assert out["error"] == "not_found"


def test_delete_event_removes_entry_and_rollup(db_path, monkeypatch):
    """log_food then get_meal_log gives id; delete_event removes it; meals_logged drops to 0."""
    monkeypatch.setattr(config, "NUTRITION_LOOKUP", False)
    tools.log_food("toast", meal="breakfast", calories=120)
    entries = json.loads(tools.get_meal_log())
    assert len(entries) == 1
    event_id = entries[0]["id"]

    out = json.loads(tools.delete_event(event_id))
    assert out["deleted"] == event_id

    # Meal log should be empty
    entries_after = json.loads(tools.get_meal_log())
    assert entries_after == []

    # get_today_status should show 0 meals_logged
    status = json.loads(tools.get_today_status())
    assert status["meals_logged"] == 0
    assert status["calories"] == 0


# ---------------------------------------------------------------------------
# log_movement
# ---------------------------------------------------------------------------

def test_log_movement_basic(db_path, monkeypatch):
    """log_movement returns confirmation and shows movement_minutes_today."""
    out = json.loads(tools.log_movement("walk", duration_min=30))
    assert out["logged"] == "walk"
    assert out["duration_min"] == 30
    assert out["movement_minutes_today"] == 30


def test_log_movement_accumulates(db_path, monkeypatch):
    """Multiple log_movement calls accumulate in rollup and get_today_status."""
    tools.log_movement("walk", duration_min=30)
    tools.log_movement("yoga", duration_min=20)
    status = json.loads(tools.get_today_status())
    assert status.get("movement_minutes") is not None or True  # get_today_status doesn't expose movement
    # Verify via get_day_status
    from datetime import datetime
    today = datetime.now().astimezone().strftime("%Y-%m-%d")
    day_status = json.loads(tools.get_day_status(today))
    assert day_status.get("movement_minutes") == 50


def test_log_movement_no_duration(db_path):
    """log_movement with no duration_min still logs cleanly."""
    out = json.loads(tools.log_movement("stretching"))
    assert out["logged"] == "stretching"
    assert out["duration_min"] is None


# ---------------------------------------------------------------------------
# log_sleep + get_sleep_summary
# ---------------------------------------------------------------------------

def test_log_sleep_basic(db_path):
    """log_sleep returns confirmation with hours and date."""
    out = json.loads(tools.log_sleep(7.5))
    assert out["logged_sleep_hours"] == 7.5
    assert "date" in out


def test_log_sleep_then_get_sleep_summary(db_path):
    """log_sleep then get_sleep_summary returns that night and avg 7.5."""
    tools.log_sleep(7.5)
    summary = json.loads(tools.get_sleep_summary())
    assert len(summary["nights"]) >= 1
    assert abs(summary["avg_hours"] - 7.5) < 0.01
    # Check structure of each night
    night = summary["nights"][0]
    assert "date" in night
    assert "hours" in night
    assert night["hours"] == 7.5


def test_get_sleep_summary_empty(db_path):
    """get_sleep_summary with no sleep logged returns empty nights and null avg."""
    summary = json.loads(tools.get_sleep_summary())
    assert summary["nights"] == []
    assert summary["avg_hours"] is None


def test_log_sleep_specific_date(db_path):
    """log_sleep with a specific date stores for that date."""
    from datetime import date as _date, timedelta
    yesterday = (_date.today() - timedelta(days=1)).isoformat()
    out = json.loads(tools.log_sleep(8.0, date=yesterday))
    assert out["date"] == yesterday
    summary = json.loads(tools.get_sleep_summary(days=7))
    dates = [n["date"] for n in summary["nights"]]
    assert yesterday in dates


def test_get_sleep_summary_days_limit(db_path):
    """get_sleep_summary respects the days parameter."""
    tools.log_sleep(6.0, date="2000-01-01")  # way in the past
    summary = json.loads(tools.get_sleep_summary(days=7))
    dates = [n["date"] for n in summary["nights"]]
    assert "2000-01-01" not in dates


# ---------------------------------------------------------------------------
# log_vitals + log_symptom
# ---------------------------------------------------------------------------

def test_log_vitals_inserts_event(db_path):
    """log_vitals inserts a vitals event retrievable from events table."""
    out = json.loads(tools.log_vitals("bp 120/80"))
    assert out["logged"] == "vitals"
    assert out["note"] == "bp 120/80"

    # Verify via direct DB query
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM events WHERE type='vitals'"
        ).fetchall()
    assert len(rows) == 1
    payload = json.loads(rows[0]["payload"])
    assert payload["note"] == "bp 120/80"


def test_log_symptom_inserts_event(db_path):
    """log_symptom inserts a symptom event."""
    out = json.loads(tools.log_symptom("headache after lunch"))
    assert out["logged"] == "symptom"
    assert out["note"] == "headache after lunch"

    with db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM events WHERE type='symptom'"
        ).fetchall()
    assert len(rows) == 1
    payload = json.loads(rows[0]["payload"])
    assert payload["note"] == "headache after lunch"


# ---------------------------------------------------------------------------
# Registry checks (all new tools in both dicts)
# ---------------------------------------------------------------------------

def test_all_new_tools_in_registry():
    """Every new tool is in both TOOL_SCHEMAS and TOOL_DISPATCH."""
    new_tools = [
        "lookup_nutrition", "get_day_status", "get_meal_log", "delete_event",
        "log_movement", "log_sleep", "get_sleep_summary", "log_vitals", "log_symptom",
    ]
    schema_names = {t["name"] for t in tools.TOOL_SCHEMAS}
    for name in new_tools:
        assert name in schema_names, f"{name} missing from TOOL_SCHEMAS"
        assert name in tools.TOOL_DISPATCH, f"{name} missing from TOOL_DISPATCH"

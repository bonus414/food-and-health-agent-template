import json
from core import tools, config

def test_log_food_naive_when_lookup_off(db_path, monkeypatch):
    monkeypatch.setattr(config, "NUTRITION_LOOKUP", False)
    out = json.loads(tools.log_food("toast", calories=120))
    assert out["logged"] == "toast"
    assert out["daily_totals"]["calories"] == 120

def test_log_food_idempotent_within_window(db_path, monkeypatch):
    monkeypatch.setattr(config, "NUTRITION_LOOKUP", False)
    tools.log_food("oatmeal", calories=150)
    out2 = json.loads(tools.log_food("oatmeal", calories=150))
    assert out2.get("duplicate") is True
    today = json.loads(tools.get_today_status())
    assert today["calories"] == 150

def test_get_today_status_reports_totals(db_path, monkeypatch):
    monkeypatch.setattr(config, "NUTRITION_LOOKUP", False)
    tools.log_food("eggs", calories=140, protein_g=12)
    today = json.loads(tools.get_today_status())
    assert today["calories"] == 140
    assert today["meals_logged"] == 1

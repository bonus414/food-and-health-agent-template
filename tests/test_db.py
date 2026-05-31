from core import db

def test_init_creates_events_and_daily_log(db_path):
    with db.connect() as c:
        names = {r["name"] for r in c.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"events", "daily_log", "recipes", "pantry", "preferences"} <= names

def test_normalize_name_is_case_and_space_insensitive():
    assert db.normalize_name("  Grilled  Chicken ") == db.normalize_name("grilled chicken")

def test_rollup_sums_food_events(db_path):
    with db.connect() as c:
        for cal in (100, 250):
            c.execute("INSERT INTO events (ts, date, type, payload) VALUES "
                      "(?, '2026-01-01', 'food', ?)",
                      ("2026-01-01T08:00:00", f'{{"calories": {cal}, "protein_g": 5}}'))
        db.rollup_daily_log(c, "2026-01-01")
        day = db.get_or_create_daily_log(c, "2026-01-01")
    assert day["calories_consumed"] == 350
    assert day["meals_logged"] == 2

"""Tool functions + registry. The portable agent surface every transport uses."""
from __future__ import annotations
import json
from datetime import datetime, timedelta

from core import config, db, nutrition

_FOOD_DEDUP_WINDOW_MIN = 20


def _today() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d")


def _now_ts() -> str:
    return datetime.now().astimezone().isoformat()


def log_food(
    description: str,
    meal: str = "snack",
    calories: int | None = None,
    protein_g: float | None = None,
    fiber_g: float | None = None,
    sodium_mg: int | None = None,
    fluid_oz: float | None = None,
    serving_g: float | None = None,
    servings_vegetables: float | None = None,
    servings_fruit: float | None = None,
    source: str = "estimate",
    skip_lookup: bool = False,
) -> str:
    """Log a food item. Returns confirmation with daily totals so far.

    When NUTRITION_LOOKUP is on and macros aren't supplied, auto-queries USDA so
    a meal is never stored with null nutrition. Idempotent within 20 min on
    normalized description + macro signature.
    """
    conn = db.get_connection()
    date = _today()
    try:
        auto_lookup = (
            config.NUTRITION_LOOKUP
            and not skip_lookup
            and source not in ("label", "recipe")
            and calories is None
        )
        if auto_lookup:
            matched = nutrition.lookup_nutrition(description)
            if matched and matched.get("basis_g"):
                scale = (serving_g or matched["basis_g"]) / matched["basis_g"]
                if matched.get("calories") is not None:
                    calories = int(matched["calories"] * scale)
                if matched.get("protein_g") is not None:
                    protein_g = round(matched["protein_g"] * scale, 2)
                if matched.get("fiber_g") is not None:
                    fiber_g = round(matched["fiber_g"] * scale, 2)
                if matched.get("sodium_mg") is not None:
                    sodium_mg = int(matched["sodium_mg"] * scale)
                source = "usda"

        # If USDA was attempted and still no macros, refuse rather than store a
        # null-nutrition row that looks tracked but isn't. (Only when lookup is on.)
        if auto_lookup and calories is None:
            return json.dumps({
                "logged": False,
                "error": "no_nutrition_match",
                "description": description,
                "note": (
                    f"Could not find nutrition for '{description}'. This looks like a "
                    "compound meal. Re-call log_food ONCE PER ITEM, or re-call this "
                    "same description with calories/protein_g/fiber_g/sodium_mg you "
                    "estimate yourself. Do NOT tell the user it was tracked — it was not."
                ),
            })

        # Idempotency: same normalized description + identical macro signature on the
        # same day within the window → a repeat call. Don't double-count.
        # Signature uses primary macros (description + calories + protein_g +
        # sodium_mg + fluid_oz) — intentionally excludes fiber_g/serving_g/
        # servings_* to mirror the proven donor agent's dedup key.
        norm = db.normalize_name(description)
        candidate_ts = datetime.now().astimezone()
        for row in conn.execute(
            "SELECT ts, payload FROM events WHERE date = ? AND type = 'food'",
            (date,),
        ).fetchall():
            try:
                if datetime.fromisoformat(row["ts"]) < candidate_ts - timedelta(
                    minutes=_FOOD_DEDUP_WINDOW_MIN
                ):
                    continue
            except (ValueError, TypeError):
                continue
            prev = json.loads(row["payload"])
            if (
                db.normalize_name(prev.get("description", "")) == norm
                and int(prev.get("calories") or 0) == int(calories or 0)
                and float(prev.get("protein_g") or 0) == float(protein_g or 0)
                and int(prev.get("sodium_mg") or 0) == int(sodium_mg or 0)
                and float(prev.get("fluid_oz") or 0) == float(fluid_oz or 0)
            ):
                day = db.get_or_create_daily_log(conn, date)
                return json.dumps({
                    "logged": description,
                    "meal": meal,
                    "duplicate": True,
                    "note": (
                        f"'{description}' with these exact values was already logged "
                        f"in the last {_FOOD_DEDUP_WINDOW_MIN} min — NOT double-counted. "
                        "It IS in today's totals. Tell the user it's already logged."
                    ),
                    "daily_totals": {
                        "calories": day["calories_consumed"],
                        "protein_g": day["protein_g"],
                        "meals_logged": day["meals_logged"],
                    },
                })

        payload = {
            "meal": meal,
            "description": description,
            "calories": calories,
            "protein_g": protein_g,
            "fiber_g": fiber_g,
            "sodium_mg": sodium_mg,
            "fluid_oz": fluid_oz,
            "serving_g": serving_g,
            "servings_vegetables": servings_vegetables,
            "servings_fruit": servings_fruit,
            "source": source,
        }
        conn.execute(
            "INSERT INTO events (ts, date, type, payload) VALUES (?, ?, 'food', ?)",
            (_now_ts(), date, json.dumps(payload)),
        )
        conn.commit()
        db.rollup_daily_log(conn, date)
        day = db.get_or_create_daily_log(conn, date)
        return json.dumps({
            "logged": description,
            "meal": meal,
            "daily_totals": {
                "calories": day["calories_consumed"],
                "protein_g": day["protein_g"],
                "fiber_g": day["fiber_g"],
                "sodium_mg": day["sodium_mg"],
                "fluid_oz": day["fluid_oz"],
                "meals_logged": day["meals_logged"],
            },
        })
    finally:
        conn.close()


def get_today_status() -> str:
    """Today's nutrition totals and meals logged. Call at the start of every turn."""
    conn = db.get_connection()
    date = _today()
    try:
        day = db.get_or_create_daily_log(conn, date)
        return json.dumps({
            "date": date,
            "calories": day["calories_consumed"],
            "protein_g": day["protein_g"],
            "fiber_g": day["fiber_g"],
            "sodium_mg": day["sodium_mg"],
            "fluid_oz": day["fluid_oz"],
            "meals_logged": day["meals_logged"],
            "coaching_mode": config.COACHING_MODE,
        })
    finally:
        conn.close()


def lookup_nutrition(query: str) -> str:
    """Look up calories/protein/fiber/sodium for a food from USDA.

    Call BEFORE log_food to get accurate macros, then scale to the portion.
    """
    result = nutrition.lookup_nutrition(query)
    if result is None:
        return json.dumps({"error": "no_match", "query": query})
    return json.dumps(result)


def get_day_status(date: str) -> str:
    """Return the daily_log rollup for any YYYY-MM-DD date."""
    with db.connect() as conn:
        day = db.get_or_create_daily_log(conn, date)
        return json.dumps({
            "date": date,
            "calories": day["calories_consumed"],
            "protein_g": day["protein_g"],
            "fiber_g": day["fiber_g"],
            "sodium_mg": day["sodium_mg"],
            "fluid_oz": day["fluid_oz"],
            "meals_logged": day["meals_logged"],
            "movement_minutes": day["movement_minutes"],
            "sleep_hours": day["sleep_hours"],
        })


def get_meal_log(date: str | None = None) -> str:
    """Return a JSON list of food events for a date (default today).

    Each item: {id, time (HH:MM), meal, description, calories}.
    """
    date = date or _today()
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT id, ts, payload FROM events WHERE date=? AND type='food' ORDER BY id",
            (date,),
        ).fetchall()
    entries = []
    for row in rows:
        p = json.loads(row["payload"])
        try:
            time_str = datetime.fromisoformat(row["ts"]).strftime("%H:%M")
        except (ValueError, TypeError):
            time_str = ""
        entries.append({
            "id": row["id"],
            "time": time_str,
            "meal": p.get("meal"),
            "description": p.get("description"),
            "calories": p.get("calories"),
        })
    return json.dumps(entries)


def delete_event(event_id: int) -> str:
    """Delete an event by id and re-rollup that date's daily_log."""
    with db.connect() as conn:
        row = conn.execute(
            "SELECT date FROM events WHERE id=?", (event_id,)
        ).fetchone()
        if row is None:
            return json.dumps({"deleted": False, "error": "not_found"})
        date = row["date"]
        conn.execute("DELETE FROM events WHERE id=?", (event_id,))
        conn.commit()
        db.rollup_daily_log(conn, date)
    return json.dumps({"deleted": event_id, "date": date})


def log_movement(
    activity: str,
    duration_min: int | None = None,
    notes: str | None = None,
) -> str:
    """Log a movement/exercise event and update today's movement_minutes."""
    date = _today()
    payload = {"activity": activity, "duration_min": duration_min, "notes": notes}
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO events (ts, date, type, payload) VALUES (?, ?, 'movement', ?)",
            (_now_ts(), date, json.dumps(payload)),
        )
        conn.commit()
        db.rollup_daily_log(conn, date)
        day = db.get_or_create_daily_log(conn, date)
        movement_minutes_today = day["movement_minutes"]
    return json.dumps({
        "logged": activity,
        "duration_min": duration_min,
        "movement_minutes_today": movement_minutes_today,
    })


def log_sleep(
    hours: float,
    date: str | None = None,
    notes: str | None = None,
) -> str:
    """Log sleep hours for a date (default today) and update daily_log."""
    date = date or _today()
    payload = {"hours": hours, "notes": notes}
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO events (ts, date, type, payload) VALUES (?, ?, 'sleep', ?)",
            (_now_ts(), date, json.dumps(payload)),
        )
        db.get_or_create_daily_log(conn, date)
        conn.execute(
            "UPDATE daily_log SET sleep_hours=? WHERE date=?",
            (hours, date),
        )
    return json.dumps({"logged_sleep_hours": hours, "date": date})


def get_sleep_summary(days: int = 7) -> str:
    """Return the last N calendar days of sleep from daily_log with average."""
    from datetime import date as _date, timedelta
    cutoff = (_date.today() - timedelta(days=days - 1)).isoformat()
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT date, sleep_hours FROM daily_log "
            "WHERE sleep_hours IS NOT NULL AND date >= ? ORDER BY date DESC LIMIT ?",
            (cutoff, days),
        ).fetchall()
    nights = [{"date": r["date"], "hours": r["sleep_hours"]} for r in rows]
    if nights:
        avg = round(sum(n["hours"] for n in nights) / len(nights), 2)
    else:
        avg = None
    return json.dumps({"nights": nights, "avg_hours": avg})


def log_vitals(note: str) -> str:
    """Log a freeform vitals note (e.g. 'bp 120/80', 'weight 165')."""
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO events (ts, date, type, payload) VALUES (?, ?, 'vitals', ?)",
            (_now_ts(), _today(), json.dumps({"note": note})),
        )
    return json.dumps({"logged": "vitals", "note": note})


def log_symptom(note: str) -> str:
    """Log a freeform symptom note (e.g. 'headache after lunch')."""
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO events (ts, date, type, payload) VALUES (?, ?, 'symptom', ?)",
            (_now_ts(), _today(), json.dumps({"note": note})),
        )
    return json.dumps({"logged": "symptom", "note": note})


TOOL_SCHEMAS = [
    {"name": "log_food",
     "description": "Log a food/meal. Pass calories/protein_g/etc. if known; "
                    "otherwise they're looked up. Decompose multi-item meals "
                    "into one call per item.",
     "input_schema": {"type": "object", "properties": {
         "description": {"type": "string"},
         "meal": {"type": "string"},
         "calories": {"type": "integer"},
         "protein_g": {"type": "number"},
         "fiber_g": {"type": "number"},
         "sodium_mg": {"type": "integer"},
         "fluid_oz": {"type": "number"},
         "serving_g": {"type": "number"},
     }, "required": ["description"]}},
    {"name": "get_today_status",
     "description": "Today's nutrition totals and meals logged. Call at the "
                    "start of every turn.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "lookup_nutrition",
     "description": "Look up calories/protein/fiber/sodium for a food from USDA. "
                    "Call BEFORE log_food to get accurate macros, then scale to the portion.",
     "input_schema": {"type": "object", "properties": {
         "query": {"type": "string"},
     }, "required": ["query"]}},
    {"name": "get_day_status",
     "description": "Return daily_log rollup (calories, protein_g, fiber_g, sodium_mg, "
                    "fluid_oz, meals_logged, movement_minutes, sleep_hours) for any "
                    "YYYY-MM-DD date.",
     "input_schema": {"type": "object", "properties": {
         "date": {"type": "string", "description": "YYYY-MM-DD"},
     }, "required": ["date"]}},
    {"name": "get_meal_log",
     "description": "Return a list of food events for a date (default today). "
                    "Each item: {id, time, meal, description, calories}. "
                    "Use the id to delete a specific entry.",
     "input_schema": {"type": "object", "properties": {
         "date": {"type": "string", "description": "YYYY-MM-DD (optional, default today)"},
     }}},
    {"name": "delete_event",
     "description": "Delete an event by its id and re-rollup that date's daily totals.",
     "input_schema": {"type": "object", "properties": {
         "event_id": {"type": "integer"},
     }, "required": ["event_id"]}},
    {"name": "log_movement",
     "description": "Log a movement/exercise event. duration_min updates today's "
                    "movement_minutes rollup.",
     "input_schema": {"type": "object", "properties": {
         "activity": {"type": "string"},
         "duration_min": {"type": "integer"},
         "notes": {"type": "string"},
     }, "required": ["activity"]}},
    {"name": "log_sleep",
     "description": "Log sleep hours for a date (default today).",
     "input_schema": {"type": "object", "properties": {
         "hours": {"type": "number"},
         "date": {"type": "string", "description": "YYYY-MM-DD (optional, default today)"},
         "notes": {"type": "string"},
     }, "required": ["hours"]}},
    {"name": "get_sleep_summary",
     "description": "Return the last N days of sleep (date + hours) and average. "
                    "Default 7 days.",
     "input_schema": {"type": "object", "properties": {
         "days": {"type": "integer", "description": "Number of days to look back (default 7)"},
     }}},
    {"name": "log_vitals",
     "description": "Log a freeform vitals note (e.g. 'bp 120/80', 'weight 165 lbs').",
     "input_schema": {"type": "object", "properties": {
         "note": {"type": "string"},
     }, "required": ["note"]}},
    {"name": "log_symptom",
     "description": "Log a freeform symptom note (e.g. 'headache after lunch', 'fatigue').",
     "input_schema": {"type": "object", "properties": {
         "note": {"type": "string"},
     }, "required": ["note"]}},
]

TOOL_DISPATCH = {
    "log_food": log_food,
    "get_today_status": get_today_status,
    "lookup_nutrition": lookup_nutrition,
    "get_day_status": get_day_status,
    "get_meal_log": get_meal_log,
    "delete_event": delete_event,
    "log_movement": log_movement,
    "log_sleep": log_sleep,
    "get_sleep_summary": get_sleep_summary,
    "log_vitals": log_vitals,
    "log_symptom": log_symptom,
}

LEVEL1_TOOLS = ["log_food", "get_today_status"]


def dispatch(name: str, args: dict) -> dict:
    fn = TOOL_DISPATCH.get(name)
    if not fn:
        return {"error": f"unknown tool {name}"}
    out = fn(**args)
    return json.loads(out) if isinstance(out, str) else out


def system_prompt() -> str:
    from core.persona import system_prompt as _sp
    return _sp()

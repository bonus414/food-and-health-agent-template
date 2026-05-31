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


# ---------------------------------------------------------------------------
# Pantry tools
# ---------------------------------------------------------------------------

def get_pantry(category: str | None = None) -> str:
    """Return active pantry items (finished=0), optionally filtered by category.

    Each item: {id, item, category, quantity, expires_on}.
    """
    with db.connect() as conn:
        if category is not None:
            rows = conn.execute(
                "SELECT id, item, category, quantity, expires_on "
                "FROM pantry WHERE finished=0 AND category=? ORDER BY item",
                (category,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, item, category, quantity, expires_on "
                "FROM pantry WHERE finished=0 ORDER BY item",
            ).fetchall()
    return json.dumps([dict(r) for r in rows])


def update_pantry(items: list[dict], action: str = "add") -> str:
    """Add, update, or finish pantry items.

    action: 'add' | 'update' — UPSERT each {item, category?, quantity?, expires_on?}.
            'finish' — mark each {item} as finished=1.
    Returns {action, count}.
    """
    count = 0
    with db.connect() as conn:
        for item_dict in items:
            raw_name = item_dict.get("item", "")
            item_lc = db.normalize_name(raw_name)
            if action in ("add", "update"):
                category = item_dict.get("category")
                quantity = item_dict.get("quantity")
                expires_on = item_dict.get("expires_on")
                # Build the ON CONFLICT update clause dynamically based on provided fields
                set_parts = ["updated_at=CURRENT_TIMESTAMP", "finished=0"]
                if category is not None:
                    set_parts.append("category=excluded.category")
                if quantity is not None:
                    set_parts.append("quantity=excluded.quantity")
                if expires_on is not None:
                    set_parts.append("expires_on=excluded.expires_on")
                conn.execute(
                    f"INSERT INTO pantry (item, item_lc, category, quantity, expires_on) "
                    f"VALUES (?, ?, ?, ?, ?) "
                    f"ON CONFLICT(item_lc) DO UPDATE SET {', '.join(set_parts)}",
                    (raw_name, item_lc, category, quantity, expires_on),
                )
                count += conn.execute(
                    "SELECT changes() AS n"
                ).fetchone()["n"]
            elif action == "finish":
                conn.execute(
                    "UPDATE pantry SET finished=1, updated_at=CURRENT_TIMESTAMP "
                    "WHERE item_lc=?",
                    (item_lc,),
                )
                count += conn.execute("SELECT changes() AS n").fetchone()["n"]
    return json.dumps({"action": action, "count": count})


# ---------------------------------------------------------------------------
# Recipe tools
# ---------------------------------------------------------------------------

def save_recipe(
    name: str,
    ingredients,
    instructions: str,
    servings: float | None = None,
    calories: int | None = None,
    protein_g: float | None = None,
    fiber_g: float | None = None,
    sodium_mg: int | None = None,
    tags=None,
    notes: str | None = None,
) -> str:
    """Save or update a recipe. UPSERT on name (case-insensitive).

    ingredients: list[str] or str. tags: list[str] or str.
    Returns {saved: name, recipe_id: int}.
    """
    # Coerce list → string
    if isinstance(ingredients, list):
        ingredients = "\n".join(ingredients)
    if isinstance(tags, list):
        tags = ",".join(tags)
    name_lc = db.normalize_name(name)

    with db.connect() as conn:
        conn.execute(
            """INSERT INTO recipes
               (name, name_lc, servings, ingredients, instructions,
                calories, protein_g, fiber_g, sodium_mg, tags, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(name_lc) DO UPDATE SET
                   name=excluded.name,
                   servings=COALESCE(excluded.servings, servings),
                   ingredients=excluded.ingredients,
                   instructions=excluded.instructions,
                   calories=COALESCE(excluded.calories, calories),
                   protein_g=COALESCE(excluded.protein_g, protein_g),
                   fiber_g=COALESCE(excluded.fiber_g, fiber_g),
                   sodium_mg=COALESCE(excluded.sodium_mg, sodium_mg),
                   tags=COALESCE(excluded.tags, tags),
                   notes=COALESCE(excluded.notes, notes),
                   updated_at=CURRENT_TIMESTAMP
            """,
            (name, name_lc, servings, ingredients, instructions,
             calories, protein_g, fiber_g, sodium_mg, tags, notes),
        )
        row = conn.execute(
            "SELECT id FROM recipes WHERE name_lc=?", (name_lc,)
        ).fetchone()
        recipe_id = row["id"]
    return json.dumps({"saved": name, "recipe_id": recipe_id})


def list_recipes(limit: int = 25) -> str:
    """Return saved recipes {id, name, servings, calories, tags} ordered by times_made DESC, name."""
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT id, name, servings, calories, tags "
            "FROM recipes ORDER BY times_made DESC, name LIMIT ?",
            (limit,),
        ).fetchall()
    return json.dumps([dict(r) for r in rows])


def get_recipe(recipe_id: int) -> str:
    """Return the full recipe row as a dict, or {error: not_found}."""
    with db.connect() as conn:
        row = conn.execute(
            "SELECT * FROM recipes WHERE id=?", (recipe_id,)
        ).fetchone()
    if row is None:
        return json.dumps({"error": "not_found"})
    return json.dumps(dict(row))


# ---------------------------------------------------------------------------
# Meal suggestion context tool
# ---------------------------------------------------------------------------

def suggest_meal(meal_type: str | None = None) -> str:
    """Return pantry + saved recipes + coaching goal so the model can suggest a meal.

    This is a CONTEXT tool — it returns the data; YOU (the model) compose the
    suggestion, honoring coaching_mode (if not 'none').
    Returns {meal_type, coaching_mode, pantry: [{item, category, quantity}],
             saved_recipes: [{id, name, tags}]}.
    """
    with db.connect() as conn:
        pantry_rows = conn.execute(
            "SELECT item, category, quantity FROM pantry WHERE finished=0 ORDER BY item"
        ).fetchall()
        recipe_rows = conn.execute(
            "SELECT id, name, tags FROM recipes ORDER BY times_made DESC LIMIT 15"
        ).fetchall()
    return json.dumps({
        "meal_type": meal_type,
        "coaching_mode": config.COACHING_MODE,
        "pantry": [dict(r) for r in pantry_rows],
        "saved_recipes": [dict(r) for r in recipe_rows],
    })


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
    {"name": "get_pantry",
     "description": "Return active pantry items (finished=0), optionally filtered by category. "
                    "Each item: {id, item, category, quantity, expires_on}.",
     "input_schema": {"type": "object", "properties": {
         "category": {"type": "string", "description": "Optional category filter (e.g. 'protein', 'dairy')"},
     }}},
    {"name": "update_pantry",
     "description": "Add, update, or finish pantry items. "
                    "action='add'/'update': UPSERT each {item, category?, quantity?, expires_on?}. "
                    "action='finish': mark each {item} as used up. "
                    "Returns {action, count}.",
     "input_schema": {"type": "object", "properties": {
         "items": {
             "type": "array",
             "items": {"type": "object", "properties": {
                 "item": {"type": "string"},
                 "category": {"type": "string"},
                 "quantity": {"type": "string"},
                 "expires_on": {"type": "string", "description": "YYYY-MM-DD"},
             }, "required": ["item"]},
         },
         "action": {"type": "string", "enum": ["add", "update", "finish"], "description": "Default: add"},
     }, "required": ["items"]}},
    {"name": "save_recipe",
     "description": "Save or update a recipe (UPSERT by name). "
                    "ingredients may be a list or newline-separated string. "
                    "tags may be a list or comma-separated string. "
                    "Returns {saved: name, recipe_id}.",
     "input_schema": {"type": "object", "properties": {
         "name": {"type": "string"},
         "ingredients": {"description": "list of strings or newline-separated string"},
         "instructions": {"type": "string"},
         "servings": {"type": "number"},
         "calories": {"type": "integer"},
         "protein_g": {"type": "number"},
         "fiber_g": {"type": "number"},
         "sodium_mg": {"type": "integer"},
         "tags": {"description": "list of strings or comma-separated string"},
         "notes": {"type": "string"},
     }, "required": ["name", "ingredients", "instructions"]}},
    {"name": "list_recipes",
     "description": "Return saved recipes {id, name, servings, calories, tags} ordered by most-made. "
                    "Default limit 25.",
     "input_schema": {"type": "object", "properties": {
         "limit": {"type": "integer", "description": "Max results (default 25)"},
     }}},
    {"name": "get_recipe",
     "description": "Return the full recipe row (including ingredients and instructions) by id. "
                    "Returns {error: not_found} if id doesn't exist.",
     "input_schema": {"type": "object", "properties": {
         "recipe_id": {"type": "integer"},
     }, "required": ["recipe_id"]}},
    {"name": "suggest_meal",
     "description": "Returns pantry + saved recipes + the active coaching goal; "
                    "YOU suggest a meal from this, honoring coaching_mode (if not 'none'). "
                    "This is a context tool — you compose the actual suggestion.",
     "input_schema": {"type": "object", "properties": {
         "meal_type": {"type": "string", "description": "Optional meal type hint (e.g. 'breakfast', 'lunch', 'dinner', 'snack')"},
     }}},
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
    "get_pantry": get_pantry,
    "update_pantry": update_pantry,
    "save_recipe": save_recipe,
    "list_recipes": list_recipes,
    "get_recipe": get_recipe,
    "suggest_meal": suggest_meal,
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

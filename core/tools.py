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
]

TOOL_DISPATCH = {
    "log_food": log_food,
    "get_today_status": get_today_status,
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

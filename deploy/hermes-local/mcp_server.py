"""
food-health-agent — MCP Server (stdio transport, Level 3 / Hermes).

Exposes every core.tools function as an MCP tool so Hermes can discover and
call them over stdio.  No logic lives here — each wrapper delegates straight to
the corresponding core function.  The core/ directory is identical across all
three transport levels; only the wiring changes.

To add a tool: implement in core/tools.py, add to TOOL_DISPATCH, then add a
matching @mcp.tool() wrapper below.

Run standalone (for testing):
    python deploy/hermes-local/mcp_server.py
"""
from __future__ import annotations

import sys
import os

# Make `core` importable when Hermes launches this file directly from any cwd.
# This file lives at deploy/hermes-local/mcp_server.py; repo root is two levels up.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from mcp.server.fastmcp import FastMCP

from core import db
from core import tools as ct

mcp = FastMCP("food-health-agent")

# Initialize the SQLite database on startup (idempotent).
db.init_db()


# ---------------------------------------------------------------------------
# Tool registrations — one thin wrapper per core tool.
# Signatures mirror core/tools.py exactly so FastMCP builds an accurate schema.
# ---------------------------------------------------------------------------

@mcp.tool()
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
    """Log a food item. Returns confirmation with daily totals so far."""
    return ct.log_food(
        description=description,
        meal=meal,
        calories=calories,
        protein_g=protein_g,
        fiber_g=fiber_g,
        sodium_mg=sodium_mg,
        fluid_oz=fluid_oz,
        serving_g=serving_g,
        servings_vegetables=servings_vegetables,
        servings_fruit=servings_fruit,
        source=source,
        skip_lookup=skip_lookup,
    )


@mcp.tool()
def get_today_status() -> str:
    """Today's nutrition totals and meals logged. Call at the start of every turn."""
    return ct.get_today_status()


@mcp.tool()
def lookup_nutrition(query: str) -> str:
    """Look up calories/protein/fiber/sodium for a food from USDA."""
    return ct.lookup_nutrition(query=query)


@mcp.tool()
def get_day_status(date: str) -> str:
    """Return the daily_log rollup for any YYYY-MM-DD date."""
    return ct.get_day_status(date=date)


@mcp.tool()
def get_meal_log(date: str | None = None) -> str:
    """Return a JSON list of food events for a date (default today)."""
    return ct.get_meal_log(date=date)


@mcp.tool()
def delete_event(event_id: int) -> str:
    """Delete an event by id and re-rollup that date's daily_log."""
    return ct.delete_event(event_id=event_id)


@mcp.tool()
def log_movement(
    activity: str,
    duration_min: int | None = None,
    notes: str | None = None,
) -> str:
    """Log a movement/exercise event and update today's movement_minutes."""
    return ct.log_movement(activity=activity, duration_min=duration_min, notes=notes)


@mcp.tool()
def log_sleep(
    hours: float,
    date: str | None = None,
    notes: str | None = None,
) -> str:
    """Log sleep hours for a date (default today) and update daily_log."""
    return ct.log_sleep(hours=hours, date=date, notes=notes)


@mcp.tool()
def get_sleep_summary(days: int = 7) -> str:
    """Return the last N calendar days of sleep from daily_log with average."""
    return ct.get_sleep_summary(days=days)


@mcp.tool()
def log_vitals(note: str) -> str:
    """Log a freeform vitals note (e.g. 'bp 120/80', 'weight 165')."""
    return ct.log_vitals(note=note)


@mcp.tool()
def log_symptom(note: str) -> str:
    """Log a freeform symptom note (e.g. 'headache after lunch')."""
    return ct.log_symptom(note=note)


@mcp.tool()
def get_pantry(category: str | None = None) -> str:
    """Return active pantry items (finished=0), optionally filtered by category."""
    return ct.get_pantry(category=category)


@mcp.tool()
def update_pantry(items: list[dict], action: str = "add") -> str:
    """Add, update, or finish pantry items. action: 'add' | 'update' | 'finish'."""
    return ct.update_pantry(items=items, action=action)


@mcp.tool()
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
    """Save or update a recipe. UPSERT on name (case-insensitive)."""
    return ct.save_recipe(
        name=name,
        ingredients=ingredients,
        instructions=instructions,
        servings=servings,
        calories=calories,
        protein_g=protein_g,
        fiber_g=fiber_g,
        sodium_mg=sodium_mg,
        tags=tags,
        notes=notes,
    )


@mcp.tool()
def list_recipes(limit: int = 25) -> str:
    """Return saved recipes {id, name, servings, calories, tags} ordered by times_made DESC, name."""
    return ct.list_recipes(limit=limit)


@mcp.tool()
def get_recipe(recipe_id: int) -> str:
    """Return the full recipe row as a dict, or {error: not_found}."""
    return ct.get_recipe(recipe_id=recipe_id)


@mcp.tool()
def suggest_meal(meal_type: str | None = None) -> str:
    """Return pantry + saved recipes + coaching goal so the model can suggest a meal."""
    return ct.suggest_meal(meal_type=meal_type)


if __name__ == "__main__":
    mcp.run(transport="stdio")

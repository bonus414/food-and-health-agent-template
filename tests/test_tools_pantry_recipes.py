"""Tests for Task 9b: pantry, recipe, and meal-suggestion tools.

TDD: write tests first (they will fail), then implement.
"""
from __future__ import annotations
import json

import pytest

from core import tools, config, db


# ---------------------------------------------------------------------------
# get_pantry
# ---------------------------------------------------------------------------

def test_get_pantry_empty(db_path):
    """get_pantry returns empty list when nothing in pantry."""
    out = json.loads(tools.get_pantry())
    assert out == []


def test_get_pantry_returns_active_items(db_path):
    """update_pantry add → get_pantry returns eggs with correct fields."""
    tools.update_pantry([{"item": "eggs", "category": "protein", "quantity": "12"}])
    items = json.loads(tools.get_pantry())
    assert len(items) == 1
    item = items[0]
    assert item["item"] == "eggs"
    assert item["category"] == "protein"
    assert item["quantity"] == "12"
    assert "id" in item
    assert "expires_on" in item


def test_get_pantry_category_filter(db_path):
    """get_pantry with category filter returns only matching items."""
    tools.update_pantry([
        {"item": "eggs", "category": "protein", "quantity": "12"},
        {"item": "milk", "category": "dairy", "quantity": "1 gallon"},
    ])
    protein_items = json.loads(tools.get_pantry(category="protein"))
    assert len(protein_items) == 1
    assert protein_items[0]["item"] == "eggs"


def test_get_pantry_excludes_finished(db_path):
    """Finished items do not appear in get_pantry."""
    tools.update_pantry([{"item": "eggs", "category": "protein", "quantity": "12"}])
    tools.update_pantry([{"item": "eggs"}], action="finish")
    items = json.loads(tools.get_pantry())
    assert items == []


# ---------------------------------------------------------------------------
# update_pantry — add / update / finish
# ---------------------------------------------------------------------------

def test_update_pantry_add_returns_count(db_path):
    """update_pantry add returns action + count."""
    out = json.loads(tools.update_pantry([{"item": "eggs", "category": "protein"}]))
    assert out["action"] == "add"
    assert out["count"] == 1


def test_update_pantry_upsert_no_duplicate(db_path):
    """Adding same item twice does not create a duplicate row."""
    tools.update_pantry([{"item": "eggs", "category": "protein", "quantity": "12"}])
    tools.update_pantry([{"item": "eggs", "category": "protein", "quantity": "6"}])
    items = json.loads(tools.get_pantry())
    assert len(items) == 1
    assert items[0]["quantity"] == "6"


def test_update_pantry_finish_hides_item(db_path):
    """Finish action marks item finished; get_pantry returns empty."""
    tools.update_pantry([{"item": "eggs", "category": "protein", "quantity": "12"}])
    out = json.loads(tools.update_pantry([{"item": "eggs"}], action="finish"))
    assert out["action"] == "finish"
    assert out["count"] == 1
    items = json.loads(tools.get_pantry())
    assert items == []


def test_update_pantry_readd_after_finish(db_path):
    """Re-adding a finished item restores it (finished=0)."""
    tools.update_pantry([{"item": "eggs", "category": "protein", "quantity": "12"}])
    tools.update_pantry([{"item": "eggs"}], action="finish")
    # Re-add: should resurface
    tools.update_pantry([{"item": "eggs", "category": "protein", "quantity": "6"}])
    items = json.loads(tools.get_pantry())
    assert len(items) == 1
    assert items[0]["quantity"] == "6"


def test_update_pantry_case_insensitive(db_path):
    """'Eggs' and 'eggs' normalize to the same row — no duplicate."""
    tools.update_pantry([{"item": "Eggs", "category": "protein"}])
    tools.update_pantry([{"item": "eggs", "quantity": "6"}])
    items = json.loads(tools.get_pantry())
    assert len(items) == 1


# ---------------------------------------------------------------------------
# save_recipe / list_recipes / get_recipe
# ---------------------------------------------------------------------------

def test_save_recipe_returns_saved_and_id(db_path):
    """save_recipe returns {saved: name, recipe_id: int}."""
    out = json.loads(tools.save_recipe(
        "Overnight Oats",
        ingredients=["oats", "milk"],
        instructions="mix",
    ))
    assert out["saved"] == "Overnight Oats"
    assert isinstance(out["recipe_id"], int)


def test_save_recipe_list_includes_it(db_path):
    """list_recipes includes a saved recipe."""
    tools.save_recipe("Overnight Oats", ingredients=["oats", "milk"], instructions="mix")
    recipes = json.loads(tools.list_recipes())
    names = [r["name"] for r in recipes]
    assert "Overnight Oats" in names


def test_save_recipe_get_recipe_full_row(db_path):
    """get_recipe returns full recipe including both ingredients."""
    out = json.loads(tools.save_recipe(
        "Overnight Oats",
        ingredients=["oats", "milk"],
        instructions="mix",
    ))
    recipe_id = out["recipe_id"]
    recipe = json.loads(tools.get_recipe(recipe_id))
    # Ingredients should contain both items
    assert "oats" in recipe["ingredients"]
    assert "milk" in recipe["ingredients"]
    assert recipe["name"] == "Overnight Oats"


def test_save_recipe_upsert_no_duplicate(db_path):
    """Saving the same recipe name twice results in exactly 1 row."""
    tools.save_recipe("Overnight Oats", ingredients=["oats", "milk"], instructions="mix")
    tools.save_recipe("Overnight Oats", ingredients=["oats", "milk", "honey"], instructions="mix well")
    recipes = json.loads(tools.list_recipes())
    matching = [r for r in recipes if r["name"] == "Overnight Oats"]
    assert len(matching) == 1


def test_save_recipe_upsert_updates_ingredients(db_path):
    """Second save of same name updates ingredients."""
    first = json.loads(tools.save_recipe(
        "Overnight Oats", ingredients=["oats", "milk"], instructions="mix"
    ))
    tools.save_recipe(
        "Overnight Oats", ingredients=["oats", "milk", "honey"], instructions="mix well"
    )
    recipe = json.loads(tools.get_recipe(first["recipe_id"]))
    assert "honey" in recipe["ingredients"]


def test_save_recipe_ingredients_string(db_path):
    """save_recipe accepts ingredients as a plain string."""
    out = json.loads(tools.save_recipe(
        "Scrambled Eggs",
        ingredients="eggs\nbutter\nsalt",
        instructions="whisk and cook",
    ))
    recipe = json.loads(tools.get_recipe(out["recipe_id"]))
    assert "eggs" in recipe["ingredients"]


def test_save_recipe_tags_list(db_path):
    """Tags passed as a list are stored (comma-joined) and retrievable."""
    out = json.loads(tools.save_recipe(
        "Tacos",
        ingredients="tortilla\nbeef",
        instructions="cook and assemble",
        tags=["dinner", "quick"],
    ))
    recipe = json.loads(tools.get_recipe(out["recipe_id"]))
    assert "dinner" in recipe["tags"]
    assert "quick" in recipe["tags"]


def test_get_recipe_not_found(db_path):
    """get_recipe with invalid id returns {error: not_found}."""
    out = json.loads(tools.get_recipe(99999))
    assert out["error"] == "not_found"


def test_list_recipes_limit(db_path):
    """list_recipes respects the limit parameter."""
    for i in range(5):
        tools.save_recipe(f"Recipe {i}", ingredients=f"ing{i}", instructions="do it")
    result = json.loads(tools.list_recipes(limit=3))
    assert len(result) <= 3


def test_list_recipes_fields(db_path):
    """list_recipes items include id, name, servings, calories, tags."""
    tools.save_recipe(
        "Eggs Benedict",
        ingredients="eggs\nhollondaise",
        instructions="poach and assemble",
        servings=2,
        calories=450,
        tags="breakfast",
    )
    recipes = json.loads(tools.list_recipes())
    r = next(r for r in recipes if r["name"] == "Eggs Benedict")
    assert "id" in r
    assert "name" in r
    assert "servings" in r
    assert "calories" in r
    assert "tags" in r


# ---------------------------------------------------------------------------
# suggest_meal
# ---------------------------------------------------------------------------

def test_suggest_meal_has_required_keys(db_path):
    """suggest_meal returns dict with pantry, saved_recipes, and coaching_mode."""
    out = json.loads(tools.suggest_meal())
    assert "pantry" in out
    assert "saved_recipes" in out
    assert "coaching_mode" in out


def test_suggest_meal_meal_type_passthrough(db_path):
    """suggest_meal returns the provided meal_type."""
    out = json.loads(tools.suggest_meal(meal_type="breakfast"))
    assert out["meal_type"] == "breakfast"


def test_suggest_meal_includes_pantry_items(db_path):
    """suggest_meal pantry list reflects active pantry."""
    tools.update_pantry([{"item": "oats", "category": "grain", "quantity": "2 cups"}])
    out = json.loads(tools.suggest_meal())
    pantry_items = [p["item"] for p in out["pantry"]]
    assert "oats" in pantry_items


def test_suggest_meal_includes_saved_recipes(db_path):
    """suggest_meal saved_recipes list reflects saved recipes."""
    tools.save_recipe("Oatmeal", ingredients="oats\nwater", instructions="boil")
    out = json.loads(tools.suggest_meal())
    recipe_names = [r["name"] for r in out["saved_recipes"]]
    assert "Oatmeal" in recipe_names


def test_suggest_meal_coaching_mode(db_path, monkeypatch):
    """suggest_meal coaching_mode reflects config.COACHING_MODE."""
    monkeypatch.setattr(config, "COACHING_MODE", "high-protein")
    out = json.loads(tools.suggest_meal())
    assert out["coaching_mode"] == "high-protein"


def test_suggest_meal_excludes_finished_pantry(db_path):
    """Finished pantry items are NOT included in suggest_meal."""
    tools.update_pantry([{"item": "eggs", "category": "protein", "quantity": "12"}])
    tools.update_pantry([{"item": "eggs"}], action="finish")
    out = json.loads(tools.suggest_meal())
    pantry_items = [p["item"] for p in out["pantry"]]
    assert "eggs" not in pantry_items


# ---------------------------------------------------------------------------
# Registry: new tools in both dicts
# ---------------------------------------------------------------------------

def test_pantry_recipe_tools_in_registry():
    """All new pantry/recipe tools are in TOOL_SCHEMAS and TOOL_DISPATCH."""
    new_tools = [
        "get_pantry", "update_pantry",
        "save_recipe", "list_recipes", "get_recipe",
        "suggest_meal",
    ]
    schema_names = {t["name"] for t in tools.TOOL_SCHEMAS}
    for name in new_tools:
        assert name in schema_names, f"{name} missing from TOOL_SCHEMAS"
        assert name in tools.TOOL_DISPATCH, f"{name} missing from TOOL_DISPATCH"

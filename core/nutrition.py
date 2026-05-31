"""USDA FoodData Central nutrition lookup.

Free API at https://fdc.nal.usda.gov/api-guide.html. DEMO_KEY is rate-limited
(30 req/IP/hr) — fine for personal use; swap USDA_API_KEY env var for higher
limits via api.data.gov/signup.

Returns per-100g values for whole foods (Foundation/SR Legacy datasets) or
per-serving for Branded foods. Caller handles scaling via serving_g.

Search strategy: prefer whole-food datasets (Foundation, SR Legacy, FNDDS)
first because they give clean per-100g values for raw ingredients. Only fall
back to Branded if no whole-food match — Branded results are noisy and can
fuzzy-match "banana" to "Banana chips" or "Banana bread."
"""
from __future__ import annotations

import logging
import re

import httpx

from core import config

log = logging.getLogger(__name__)

USDA_API_KEY = config.USDA_API_KEY
BASE_URL = "https://api.nal.usda.gov/fdc/v1"

WHOLE_FOOD_DATASETS = "Foundation,SR Legacy"
BRANDED_DATASET = "Branded"

# Words that aren't useful for matching food head-nouns to queries.
_STOP = {
    "a", "an", "the", "of", "and", "or", "with", "in", "on",
    "fresh", "raw", "plain", "mixed", "whole", "large", "medium", "small",
    "cooked", "dry", "unsweetened", "low", "high", "fat", "free",
}


def lookup_nutrition(query: str) -> dict | None:
    """Search USDA, prefer whole-food datasets, fall back to Branded.

    Returns dict with: description, dataType, fdcId, basis_g, sodium_mg,
    protein_g, calories, match_warning — or None if no plausible match.

    Match selection uses the USDA description's *head noun* (text before the
    first comma), not the full description. "Muffins, blueberry, dry mix"
    has head "Muffins" — so a query for "blueberries" won't match it, even
    though "blueberry" appears later in the string. This catches the common
    USDA fuzzy-match failure where fruit queries land on baked goods or
    sauces that happen to contain the fruit's name.
    """
    return _search(query, WHOLE_FOOD_DATASETS) or _search(query, BRANDED_DATASET)


def _tokens(s: str) -> set[str]:
    """Significant lowercased word stems from a string. Drops stop-words and
    short tokens. Crude singular/plural normalization (trailing 's')."""
    out = set()
    for w in re.findall(r"[a-zA-Z]+", s or ""):
        wl = w.lower()
        if len(wl) <= 2 or wl in _STOP:
            continue
        out.add(wl[:-1] if wl.endswith("s") and len(wl) > 3 else wl)
    return out


def _head_noun(description: str) -> str:
    """USDA descriptions are '<head>, <modifier>, <modifier>'. Return head."""
    return (description or "").split(",", 1)[0].strip()


def _score(query_tokens: set[str], food: dict) -> tuple[int, int, int] | None:
    """Match score for a candidate. None = exclude (no token overlap at all).

    Tuple sorts descending: (is_pure, overlap, -extraneous).
    - is_pure: 1 if every head token appears in the query — meaning the head
      is a canonical food name with no extra modifiers (e.g. "Chicken" for
      query "grilled chicken breast"). Pure heads beat impure regardless of
      raw overlap, which prevents "Chicken breast tenders, breaded" (overlap
      2 but introduces 'tender') from beating "Chicken" (overlap 1, no
      extras) for chicken queries.
    - overlap: how many query tokens the head contains (ties within pure).
    - -extraneous: among impure candidates, prefer fewer extra modifiers.
    """
    head_tokens = _tokens(_head_noun(food.get("description", "")))
    overlap = len(query_tokens & head_tokens)
    if overlap == 0:
        return None
    extraneous = len(head_tokens - query_tokens)
    return (1 if extraneous == 0 else 0, overlap, -extraneous)


def _search(query: str, datasets: str) -> dict | None:
    params = {
        "api_key": USDA_API_KEY,
        "query": query,
        "pageSize": 5,
        "dataType": datasets,
    }
    try:
        r = httpx.get(f"{BASE_URL}/foods/search", params=params, timeout=10)
        r.raise_for_status()
    except httpx.HTTPError as e:
        log.warning("USDA lookup failed for %r in %s: %s", query, datasets, e)
        return None

    foods = r.json().get("foods", [])
    if not foods:
        return None

    query_tokens = _tokens(query)
    # Pick the best candidate by head-noun match. Empty query falls back to
    # USDA's own ranking.
    if query_tokens:
        scored = []
        for i, f in enumerate(foods):
            s = _score(query_tokens, f)
            if s is not None:
                scored.append((s, -i, f))
        if not scored:
            log.warning(
                "USDA: no head-noun overlap for %r; top candidate %r rejected",
                query, foods[0].get("description"),
            )
            return None
        scored.sort(reverse=True)
        best = scored[0][2]
    else:
        best = foods[0]

    nutrients = {n["nutrientName"]: n for n in best.get("foodNutrients", [])}

    is_branded = best.get("dataType") == "Branded"
    basis_g = best.get("servingSize") if (is_branded and best.get("servingSizeUnit") == "g") else 100

    return {
        "description": best.get("description"),
        "dataType": best.get("dataType"),
        "fdcId": best.get("fdcId"),
        "basis_g": basis_g,
        "sodium_mg": _val(nutrients.get("Sodium, Na"), "MG"),
        "protein_g": _val(nutrients.get("Protein"), "G"),
        "calories": _val(nutrients.get("Energy"), "KCAL"),
        "fiber_g": _val(nutrients.get("Fiber, total dietary"), "G"),
    }


def _val(n: dict | None, expected_unit: str) -> float | None:
    if not n or n.get("unitName") != expected_unit:
        return None
    return n.get("value")

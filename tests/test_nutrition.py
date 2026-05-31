import core.nutrition as nut


def test_head_noun_match_rejects_baked_good(monkeypatch):
    fake = {"foods": [
        {"description": "Muffins, blueberry", "dataType": "SR Legacy",
         "fdcId": 1, "foodNutrients": []},
        {"description": "Blueberries, raw", "dataType": "Foundation",
         "fdcId": 2, "foodNutrients": [
            {"nutrientName": "Energy", "unitName": "KCAL", "value": 57}]},
    ]}
    class R:
        def raise_for_status(self): pass
        def json(self): return fake
    monkeypatch.setattr(nut.httpx, "get", lambda *a, **k: R())
    out = nut.lookup_nutrition("blueberries")
    assert out["description"] == "Blueberries, raw"
    assert out["calories"] == 57
    assert out["basis_g"] == 100

from core import persona

def test_default_persona_is_diet_neutral(monkeypatch):
    monkeypatch.setattr(persona.config, "COACHING_MODE", "none")
    p = persona.system_prompt()
    assert "log" in p.lower()
    assert "mind diet" not in p.lower()   # no diet agenda by default

def test_coaching_mode_injects_goal(monkeypatch):
    monkeypatch.setattr(persona.config, "COACHING_MODE", "high-protein")
    p = persona.system_prompt()
    assert "high-protein" in p.lower()

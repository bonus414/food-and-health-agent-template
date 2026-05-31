from core import tools, memory, config

def test_recent_actions_lists_todays_food(db_path, monkeypatch):
    monkeypatch.setattr(config, "NUTRITION_LOOKUP", False)
    tools.log_food("banana", calories=100)
    tools.log_food("toast", calories=120)
    text = memory.recent_actions_text()
    assert "banana" in text
    assert "toast" in text

def test_recent_actions_empty_when_nothing_logged(db_path):
    assert memory.recent_actions_text() == ""

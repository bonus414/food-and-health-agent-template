import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "deploy", "railway-claude"))
import runner
from core import config, tools, db

def test_chat_injects_ledger_uses_full_tools_and_persists(db_path, monkeypatch):
    monkeypatch.setattr(config, "NUTRITION_LOOKUP", False)
    tools.log_food("oatmeal", calories=150)  # so the ledger is non-empty

    captured = {}
    class FakeBlock:
        def __init__(self, **k): self.__dict__.update(k)
    class FakeResp:
        def __init__(self, content, stop): self.content, self.stop_reason = content, stop
    def fake_create(**kw):
        captured["system"] = kw["system"]
        captured["tools"] = kw["tools"]
        return FakeResp([FakeBlock(type="text", text="You've had oatmeal today.")], "end_turn")
    monkeypatch.setattr(runner._client.messages, "create", fake_create)

    reply = runner.chat("what have I eaten?")
    assert "oatmeal" in reply.lower()
    sys_text = " ".join(b["text"] for b in captured["system"])
    assert "oatmeal" in sys_text.lower()          # ledger injected
    assert len(captured["tools"]) >= 15           # full tool set, not just Level-1 two
    with db.connect() as c:
        n = c.execute("SELECT COUNT(*) n FROM chat_history").fetchone()["n"]
    assert n >= 2                                  # user + assistant persisted

def test_chat_runs_tool_loop(db_path, monkeypatch):
    monkeypatch.setattr(config, "NUTRITION_LOOKUP", False)
    state = {"n": 0}
    class FakeBlock:
        def __init__(self, **k): self.__dict__.update(k)
    class FakeResp:
        def __init__(self, content, stop): self.content, self.stop_reason = content, stop
    def fake_create(**kw):
        if state["n"] == 0:
            state["n"] += 1
            return FakeResp([FakeBlock(type="tool_use", id="t1", name="log_food",
                             input={"description": "eggs", "calories": 140})], "tool_use")
        return FakeResp([FakeBlock(type="text", text="Logged your eggs!")], "end_turn")
    monkeypatch.setattr(runner._client.messages, "create", fake_create)
    reply = runner.chat("I ate eggs")
    assert "egg" in reply.lower()
    today = json.loads(tools.get_today_status())
    assert today["meals_logged"] == 1

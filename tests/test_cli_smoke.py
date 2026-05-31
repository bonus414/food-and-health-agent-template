import cli

def test_run_turn_logs_via_tool(db_path, monkeypatch):
    calls = {"n": 0}
    class FakeBlock:
        def __init__(self, **k): self.__dict__.update(k)
    class FakeResp:
        def __init__(self, content, stop): self.content, self.stop_reason = content, stop
    def fake_create(**kw):
        if calls["n"] == 0:
            calls["n"] += 1
            return FakeResp([FakeBlock(type="tool_use", id="t1", name="log_food",
                             input={"description": "apple", "calories": 95})], "tool_use")
        return FakeResp([FakeBlock(type="text", text="Logged your apple!")], "end_turn")
    monkeypatch.setattr(cli._client.messages, "create", fake_create)
    reply = cli.run_turn("I ate an apple", [])
    assert "apple" in reply.lower()

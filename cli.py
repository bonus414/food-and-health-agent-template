"""Level 1: the simplest food/health agent that works. Run: python cli.py"""
from __future__ import annotations
import json
from anthropic import Anthropic
from core import config, db, tools
from core.memory import recent_actions_text

# Real use requires a real ANTHROPIC_API_KEY; placeholder allows safe `import cli` in tests.
_client = Anthropic(api_key=config.ANTHROPIC_API_KEY or "placeholder")
_SCHEMAS = [t for t in tools.TOOL_SCHEMAS if t["name"] in tools.LEVEL1_TOOLS]


def run_turn(user_text: str, history: list[dict]) -> str:
    messages = history + [{"role": "user", "content": user_text}]
    system = tools.system_prompt()
    ledger = recent_actions_text()
    if ledger:
        system += "\n\nALREADY LOGGED TODAY (source of truth):\n" + ledger
    while True:
        resp = _client.messages.create(
            model=config.CLAUDE_MODEL, max_tokens=1024,
            system=system, tools=_SCHEMAS, messages=messages)
        if resp.stop_reason == "tool_use":
            messages.append({
                "role": "assistant",
                "content": [b.model_dump() if hasattr(b, "model_dump") else b.__dict__
                            for b in resp.content],
            })
            results = []
            for b in resp.content:
                if getattr(b, "type", None) != "tool_use":
                    continue
                out = tools.dispatch(b.name, b.input)
                results.append({"type": "tool_result", "tool_use_id": b.id,
                                "content": json.dumps(out)})
            messages.append({"role": "user", "content": results})
            continue
        return "".join(b.text for b in resp.content if getattr(b, "type", None) == "text")


def main() -> None:
    # Level 1 stays naive: no USDA lookups, just log what you tell it.
    config.NUTRITION_LOOKUP = False
    db.init_db()
    print("food/health agent (Level 1). Ctrl-C to quit.")
    history: list[dict] = []
    while True:
        try:
            user = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not user:
            continue
        reply = run_turn(user, history)
        history += [{"role": "user", "content": user},
                    {"role": "assistant", "content": reply}]
        print("bot>", reply)


if __name__ == "__main__":
    main()

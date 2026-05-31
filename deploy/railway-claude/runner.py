"""Level 2: Claude tool-use loop over the portable core. Persists chat history.

Ported from the dads-coach agent loop; Langfuse + Peloton-forcing removed. The
agent's logic lives in core/; this file is only the Claude runtime + history.
"""
from __future__ import annotations
import json
from datetime import datetime, timezone
from anthropic import Anthropic
from core import config, db, tools
from core.memory import recent_actions_text

MODEL = config.CLAUDE_MODEL
MAX_TOKENS = 1024
# Prior chat turns loaded into context. Long windows (150+) caused the model to
# drift from system-prompt instructions; 50 keeps same-day continuity sharp.
HISTORY_TURNS = 50

_client = Anthropic(api_key=config.ANTHROPIC_API_KEY or "placeholder")


def _load_history(limit: int = HISTORY_TURNS) -> list[dict]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT role, content FROM chat_history ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


def _persist(role: str, content) -> None:
    payload = content if isinstance(content, str) else json.dumps(content)
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO chat_history (ts, role, content) VALUES (?, ?, ?)",
            (datetime.now(timezone.utc).isoformat(), role, payload),
        )


def chat(user_message: str | list) -> str:
    """One user turn -> agent reply. Runs the tool-use loop until final text.

    user_message is a string OR a list of Anthropic content blocks (text+image).
    Images are flattened to a past-tense note in history so a later turn never
    claims the photo 'failed to arrive'.
    """
    if isinstance(user_message, str):
        history_text = user_message
    else:
        text_parts = [b["text"] for b in user_message if b.get("type") == "text"]
        photo_count = sum(1 for b in user_message if b.get("type") == "image")
        note = (
            f"(user sent {photo_count} photo(s) this turn; you saw and processed "
            "them then — not re-shown in history, do NOT say they failed to "
            "arrive or ask to resend.)" if photo_count else ""
        )
        history_text = " ".join([*text_parts, note]).strip()
    _persist("user", history_text)

    # _load_history includes the just-persisted user turn; drop it and re-append
    # the real (possibly image-bearing) message.
    messages = _load_history()[:-1]
    messages.append({"role": "user", "content": user_message})

    # Cache breakpoints: persona + last tool. Static prefix caches (5-min TTL).
    cached_system = [{"type": "text", "text": tools.system_prompt(),
                      "cache_control": {"type": "ephemeral"}}]
    cached_tools = [dict(t) for t in tools.TOOL_SCHEMAS]
    cached_tools[-1] = {**cached_tools[-1], "cache_control": {"type": "ephemeral"}}

    # Action ledger appended AFTER the cached breakpoint, WITHOUT cache_control:
    # it changes every mutating turn, so caching it would thrash the prefix.
    ledger = recent_actions_text()
    if ledger:
        cached_system = cached_system + [{
            "type": "text",
            "text": ("ACTIONS ALREADY TAKEN TODAY — database system of record. "
                     "If something is listed here it IS saved/logged: tell the "
                     "user it's done, do NOT re-do it or ask them to resend.\n"
                     + ledger),
        }]

    while True:
        resp = _client.messages.create(
            model=MODEL, max_tokens=MAX_TOKENS,
            system=cached_system, tools=cached_tools, messages=messages)
        if resp.stop_reason == "tool_use":
            messages.append({
                "role": "assistant",
                "content": [b.model_dump() if hasattr(b, "model_dump") else b.__dict__
                            for b in resp.content],
            })
            tool_results = []
            for block in resp.content:
                if getattr(block, "type", None) != "tool_use":
                    continue
                result = tools.dispatch(block.name, block.input)
                tool_results.append({"type": "tool_result",
                                     "tool_use_id": block.id,
                                     "content": json.dumps(result)})
            messages.append({"role": "user", "content": tool_results})
            continue
        text = "".join(b.text for b in resp.content if getattr(b, "type", None) == "text")
        _persist("assistant", text)
        return text

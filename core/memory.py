"""Action ledger: render today's events for system-prompt injection so the
agent never re-asks or double-logs. Empty string when nothing logged today."""
from __future__ import annotations
import json
from datetime import datetime
from core import db


def _today() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d")


def recent_actions_text(limit: int = 25) -> str:
    today = _today()
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT ts, type, payload FROM events WHERE date = ? "
            "ORDER BY id DESC LIMIT ?",
            (today, limit),
        ).fetchall()
    if not rows:
        return ""
    lines: list[str] = []
    for r in reversed(rows):  # chronological
        try:
            hm = datetime.fromisoformat(r["ts"]).strftime("%H:%M")
        except (ValueError, TypeError):
            hm = "??:??"
        p = json.loads(r["payload"])
        t = r["type"]
        if t == "food":
            cal = p.get("calories")
            lines.append(f"{hm} logged food: {p.get('description', 'food')}"
                         + (f" ({cal} cal)" if cal else ""))
        elif t == "movement":
            lines.append(f"{hm} logged movement: {p.get('activity', 'activity')}"
                         + (f" ({p['duration_min']} min)" if p.get("duration_min") else ""))
        elif t == "sleep":
            lines.append(f"{hm} logged sleep: {p.get('hours', '?')} h")
        elif t in ("vitals", "symptom"):
            lines.append(f"{hm} logged {t}: {p.get('note', '')}".rstrip())
        else:
            lines.append(f"{hm} {t}")
    return "\n".join(lines)

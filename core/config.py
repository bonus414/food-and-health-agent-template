"""Environment-driven config. The only place os.environ is read."""
from __future__ import annotations
import os

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-6")
SQLITE_PATH = os.environ.get("SQLITE_PATH", "data/agent.sqlite")
USDA_API_KEY = os.environ.get("USDA_API_KEY", "DEMO_KEY")
# none = just log & answer; or a goal/diet string ("mind", "high-protein", ...)
COACHING_MODE = os.environ.get("COACHING_MODE", "none").strip()
# Level 1 turns this off for naive logging; Level 2+ leaves it on.
NUTRITION_LOOKUP = os.environ.get("NUTRITION_LOOKUP", "on").lower() != "off"
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_ALLOWED_CHAT_ID = os.environ.get("TELEGRAM_ALLOWED_CHAT_ID", "")

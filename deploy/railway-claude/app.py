"""Level 2 entrypoint: init DB, then long-poll Telegram.

Run from the repo root: python deploy/railway-claude/app.py
(or via the Dockerfile, where `core` is pip-installed).
"""
import logging
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)   # so `core` imports when not pip-installed
sys.path.insert(0, HERE)   # so `runner` / `telegram` import

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))

from core import db          # noqa: E402
import telegram              # noqa: E402


def main() -> None:
    db.init_db()
    telegram.poll_forever()


if __name__ == "__main__":
    main()

"""SQLite schema, connection, and daily rollups. Single-user, WAL."""
from __future__ import annotations
import json, re, sqlite3
from contextlib import contextmanager
from pathlib import Path
from core import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TIMESTAMP NOT NULL,
    date TEXT NOT NULL,
    type TEXT NOT NULL,                 -- food | movement | sleep | vitals | symptom
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_date ON events(date);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(type);

CREATE TABLE IF NOT EXISTS daily_log (
    date TEXT PRIMARY KEY,
    calories_consumed INTEGER DEFAULT 0,
    protein_g REAL DEFAULT 0,
    fiber_g REAL DEFAULT 0,
    sodium_mg INTEGER DEFAULT 0,
    fluid_oz REAL DEFAULT 0,
    servings_vegetables REAL DEFAULT 0,
    servings_fruit REAL DEFAULT 0,
    meals_logged INTEGER DEFAULT 0,
    movement_minutes INTEGER DEFAULT 0,
    sleep_hours REAL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS recipes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    name_lc TEXT NOT NULL UNIQUE,
    servings REAL,
    ingredients TEXT,
    instructions TEXT,
    calories INTEGER, protein_g REAL, fiber_g REAL, sodium_mg INTEGER,
    tags TEXT, notes TEXT,
    times_made INTEGER DEFAULT 0,
    last_made TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS pantry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item TEXT NOT NULL, item_lc TEXT NOT NULL UNIQUE,
    category TEXT, quantity TEXT, expires_on TEXT,
    finished INTEGER DEFAULT 0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS preferences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item TEXT NOT NULL, category TEXT, sentiment TEXT, context TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS chat_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TIMESTAMP NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    tool_use_id TEXT
);
"""

def init_db(path: str | None = None) -> None:
    path = path or config.SQLITE_PATH
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()

@contextmanager
def connect(path: str | None = None):
    conn = sqlite3.connect(path or config.SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def get_connection():
    """Non-context handle for callers that close() explicitly."""
    conn = sqlite3.connect(config.SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def normalize_name(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())

def get_or_create_daily_log(conn, date: str) -> sqlite3.Row:
    conn.execute("INSERT OR IGNORE INTO daily_log (date) VALUES (?)", (date,))
    return conn.execute("SELECT * FROM daily_log WHERE date = ?", (date,)).fetchone()

def rollup_daily_log(conn, date: str) -> None:
    rows = conn.execute(
        "SELECT payload FROM events WHERE date = ? AND type = 'food'", (date,)
    ).fetchall()
    agg = {"calories_consumed": 0, "protein_g": 0.0, "fiber_g": 0.0,
           "sodium_mg": 0, "fluid_oz": 0.0, "servings_vegetables": 0.0,
           "servings_fruit": 0.0, "meals_logged": 0}
    for r in rows:
        p = json.loads(r["payload"])
        agg["calories_consumed"] += int(p.get("calories") or 0)
        agg["protein_g"] += float(p.get("protein_g") or 0)
        agg["fiber_g"] += float(p.get("fiber_g") or 0)
        agg["sodium_mg"] += int(p.get("sodium_mg") or 0)
        agg["fluid_oz"] += float(p.get("fluid_oz") or 0)
        agg["servings_vegetables"] += float(p.get("servings_vegetables") or 0)
        agg["servings_fruit"] += float(p.get("servings_fruit") or 0)
        agg["meals_logged"] += 1
    mv = conn.execute("SELECT COALESCE(SUM(json_extract(payload,'$.duration_min')),0) m "
                      "FROM events WHERE date=? AND type='movement'", (date,)).fetchone()["m"]
    conn.execute("INSERT OR IGNORE INTO daily_log (date) VALUES (?)", (date,))
    conn.execute(
        "UPDATE daily_log SET calories_consumed=?, protein_g=?, fiber_g=?, "
        "sodium_mg=?, fluid_oz=?, servings_vegetables=?, servings_fruit=?, "
        "meals_logged=?, movement_minutes=? WHERE date=?",
        (agg["calories_consumed"], round(agg["protein_g"], 2), round(agg["fiber_g"], 2),
         agg["sodium_mg"], round(agg["fluid_oz"], 2), round(agg["servings_vegetables"], 2),
         round(agg["servings_fruit"], 2), agg["meals_logged"], int(mv or 0), date),
    )
    conn.commit()

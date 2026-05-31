# Design notes

This is a contributor-facing doc. It explains the structure, the contract between
`core/` and the transports, and how to extend the agent.

---

## The staircase

The template is three levels. Each level adds exactly one idea on top of the
previous one. The same `core/` package runs under all three.

| Level | What it adds | Entry point |
|-------|-------------|-------------|
| **Level 1** — terminal | A REPL loop that feeds user input to the Claude API and calls tools. Proves the core works with no external dependencies beyond an API key. | `cli.py` |
| **Level 2** — Railway + Telegram | Wraps the same loop in a Telegram long-poll process. Telegram delivers messages; Railway hosts the container. Adds USDA nutrition lookup. | `deploy/railway-claude/` |
| **Level 3** — Hermes + local models | Exposes every `core/` tool as an MCP server. Hermes (or any MCP host) handles the model loop; Telegram is provided by the host natively. Nothing leaves the machine. | `deploy/hermes-local/` |

The idea: prove `core/` in a terminal first. Promote it to a phone-accessible bot.
Then make it fully private. You never rewrite the food/health logic — you only
change what's outside it.

---

## The core/runtime contract

Every transport imports from a single surface. Nothing else.

### What transports import

```python
from core.tools import TOOL_SCHEMAS, TOOL_DISPATCH, dispatch, LEVEL1_TOOLS
from core.tools import system_prompt   # delegates to core.persona
from core.memory import recent_actions_text
```

### The six exports

| Name | Type | Purpose |
|------|------|---------|
| `TOOL_SCHEMAS` | `list[dict]` | Tool definitions in Anthropic tool-use format. Pass directly to the `tools=` parameter of `client.messages.create()`. |
| `TOOL_DISPATCH` | `dict[str, callable]` | Maps tool name → Python function. The runtime calls `dispatch()` rather than using this directly. |
| `dispatch(name, args) -> dict` | function | Safe entry point: looks up the function, calls it with `**args`, parses the JSON return value, returns a dict. Returns `{"error": "unknown tool <name>"}` for unknown names — never raises. |
| `system_prompt() -> str` | function | Returns the full system prompt as a string: the base persona from `core/persona.py` plus the active `COACHING_MODE` overlay. |
| `core.memory.recent_actions_text() -> str` | function | Returns a chronological plain-text summary of today's events (food, movement, sleep, vitals, symptoms). Empty string if nothing has been logged today. Inject this into the system prompt each turn so the model never double-logs. |
| `LEVEL1_TOOLS` | `list[str]` | The two tool names used by the terminal CLI (`log_food`, `get_today_status`). Level 1 filters `TOOL_SCHEMAS` to only these names so the CLI has a minimal surface. |

### The rule

> Transports contain only model-loop code and transport-specific wiring.
> All food/health logic lives in `core/`.

Telegram is a transport concern, not a `core/` concern:
- Level 2 (`telegram.py`) implements the Telegram webhook and forwards messages to the runner loop.
- Level 3 (Hermes) provides Telegram natively — `core/` knows nothing about it.
- Level 1 proves `core/` works with no transport at all.

If you find yourself writing food or health logic outside `core/`, move it in.

---

## The data model

### `events` — the ledger

The `events` table is the append-only system of record. Every logged food item,
movement session, sleep entry, vital, and symptom is a row here.

```
id | ts (ISO 8601) | date (YYYY-MM-DD) | type ('food'|'movement'|'sleep'|'vitals'|'symptom') | payload (JSON)
```

Nothing is ever updated or deleted from `events` except via the explicit
`delete_event` tool (which re-rolls the daily summary after deletion).

### `daily_log` — the rollup

`daily_log` holds one row per calendar date: calorie total, macro totals,
`meals_logged` count, `movement_minutes`, and `sleep_hours`. It is computed from
`events` by `db.rollup_daily_log()` after every write. Treat it as a cache —
it is always reconstructible from `events`.

### The action ledger (`recent_actions_text`)

`core.memory.recent_actions_text()` queries `events` for today's rows and returns
a short plain-text list. This is injected into the system prompt at the start of
each turn:

```
08:12 logged food: oatmeal (310 cal)
08:13 logged food: banana (89 cal)
12:45 logged movement: walk (30 min)
```

The model reads this before deciding what to do. If the item is already there, it
tells the user — it does not re-log. This is the double-log guard.

---

## How to add a tool

This is the most common extension. Three steps.

### Step 1 — write the function in `core/tools.py`

Return a JSON string. Use `db.connect()` (context manager) or `db.get_connection()`
(manual close) for database access.

```python
def log_water(oz: float) -> str:
    """Log a water intake event."""
    date = _today()
    payload = {"oz": oz}
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO events (ts, date, type, payload) VALUES (?, ?, 'water', ?)",
            (_now_ts(), date, json.dumps(payload)),
        )
    return json.dumps({"logged_water_oz": oz, "date": date})
```

### Step 2 — register in `TOOL_SCHEMAS` and `TOOL_DISPATCH`

Add an entry to each registry. `test_registry.py` enforces that the two sets
are identical — if they drift, the test fails.

```python
# In TOOL_SCHEMAS:
{"name": "log_water",
 "description": "Log a water intake event in fluid ounces.",
 "input_schema": {"type": "object", "properties": {
     "oz": {"type": "number"},
 }, "required": ["oz"]}},

# In TOOL_DISPATCH:
"log_water": log_water,
```

### Step 3 — add a thin wrapper in `deploy/hermes-local/mcp_server.py`

The MCP server for Level 3 needs a matching `@mcp.tool()` wrapper. No logic —
just delegation. `test_mcp_smoke.py` (the MCP parity test) will catch any tool
in `TOOL_DISPATCH` that is missing from the MCP server.

```python
@mcp.tool()
def log_water(oz: float) -> str:
    """Log a water intake event in fluid ounces."""
    return ct.log_water(oz=oz)
```

That's it. Level 1 and Level 2 pick up the tool automatically because they drive
dispatch through `TOOL_SCHEMAS` / `dispatch()`. Level 3 needs the explicit wrapper
because FastMCP builds its schema from the Python signature, not from
`TOOL_SCHEMAS`.

---

## Testing

Run the suite:

```bash
pip install -e ".[dev]"
pytest
```

### Test layout

| File | What it tests |
|------|--------------|
| `tests/conftest.py` | `db_path` fixture — creates a temp SQLite file, patches `SQLITE_PATH`, reloads `core.config` and `core.db`, calls `db.init_db()`. Every test that touches the database uses this. |
| `test_registry.py` | `TOOL_SCHEMAS` names == `TOOL_DISPATCH` keys; `dispatch()` handles unknown names safely; `LEVEL1_TOOLS` is a subset of `TOOL_DISPATCH`. |
| `test_mcp_smoke.py` | Every name in `TOOL_DISPATCH` is registered as an MCP tool in `mcp_server.py`. Guards against Level 3 drift. |
| `test_tools_log_food.py` | `log_food` — basic logging, dedup window, USDA-off path. |
| `test_tools_logging.py` | `log_movement`, `log_sleep`, `log_vitals`, `log_symptom`. |
| `test_tools_pantry_recipes.py` | Pantry UPSERT/finish, recipe save/list/get, meal suggestion context. |
| `test_runner.py` | Level 2 runner loop (mocked Anthropic client). |
| `test_telegram.py` | Telegram handler (mocked). |
| `test_cli_smoke.py` | Level 1 CLI smoke (mocked). |
| `test_memory.py` | `recent_actions_text` output. |
| `test_persona.py` | System prompt includes coaching overlay when `COACHING_MODE` is set. |
| `test_nutrition.py` | USDA lookup (mocked HTTP). |
| `test_config.py` | Config values load from environment. |
| `test_db.py` | Schema init, rollup, normalize. |

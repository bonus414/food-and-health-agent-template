# food-and-health-agent-template

build your own food and health agent — start tiny, then make it real, then make it yours.

---

## the staircase

| level | what you get | status |
|-------|-------------|--------|
| **Level 1** | terminal CLI — log meals, ask questions, local SQLite | **runnable now** |
| **Level 2** | Railway + Claude + Telegram — talk to it from your phone | **runnable now** |
| **Level 3** | Hermes + local models — fully private, no cloud | **runnable now** |

`core/` is identical across all three levels. Only the transport changes.

For the Level 2 deploy walkthrough (Telegram bot, Railway, USDA nutrition), see [`deploy/railway-claude/README.md`](deploy/railway-claude/README.md).

For the Level 3 walkthrough (Hermes, local models, fully private), see [`deploy/hermes-local/README.md`](deploy/hermes-local/README.md).

---

## the idea

an agent = a persona + tools + a loop. `core/` holds all of that: the persona (who the agent is and how it talks), the tools (log food, check pantry, recall recipes), and the db layer. a transport — terminal today, Telegram tomorrow — just hands messages to the loop and reads back the reply. swap the transport, keep the brain.

---

## level 1 quickstart

```bash
git clone https://github.com/bonus414/food-and-health-agent-template.git
cd food-and-health-agent-template
python -m venv venv && source venv/bin/activate
pip install -e .
```

get an Anthropic API key at https://console.anthropic.com/, then:

```bash
cp .env.example .env
# open .env and set ANTHROPIC_API_KEY=sk-ant-...
```

or just export it inline:

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

then run it:

```bash
python cli.py
```

try things like:
- `I had oatmeal and a banana for breakfast`
- `what have I eaten today?`
- `add eggs to my pantry`
- `do I have anything for a quick lunch?`

> **note:** Level 1 logs to a local SQLite file (`data/agent.sqlite`) and does **not** call USDA for nutrition lookups — it records what you tell it. Nutrition lookups arrive at Level 2.

---

## load the seed data (optional)

run the agent once first so the database and schema exist, then:

```bash
sqlite3 data/agent.sqlite < examples/seed-data.sql
```

this adds a few pantry items (rolled oats, eggs, spinach) and one recipe (overnight oats) so you have something to explore right away.

---

## running the tests

```bash
pip install -e ".[dev]"
pytest
```

---

## make it yours

**change the persona** — edit `core/persona.py`. the system prompt is just a string; rewrite it to match whoever you're building for.

**set a coaching focus** — add `COACHING_MODE` to your `.env`:

```
COACHING_MODE=high-protein   # surfaces protein totals, suggests protein-rich options
COACHING_MODE=mind            # nudges toward MIND-diet foods
COACHING_MODE=none            # default — logs without pushing any particular diet
```

you can also type a free-text goal: `COACHING_MODE=low sodium for heart health`. the agent will try to support it.

**add a tool** — implement it in `core/tools.py`, register it in `TOOL_SCHEMAS` and `TOOL_DISPATCH`, then add a thin wrapper in `deploy/hermes-local/mcp_server.py` for Level 3. see [`docs/DESIGN.md`](docs/DESIGN.md) for the full walkthrough.

---

## for contributors

[`docs/DESIGN.md`](docs/DESIGN.md) covers the staircase, the core/runtime contract, the data model, and how to add a tool end to end.

---

## license

MIT — see [LICENSE](LICENSE).

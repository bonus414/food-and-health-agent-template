# Level 3 — Hermes + local models

Run your agent fully locally. Your meals, health notes, and pantry data never leave your machine, and there's no per-message token bill. The trade: you need a machine that can serve a capable model, and setup is more involved than `railway up`. 

---

## the key point

`core/` is byte-identical to Levels 1 and 2. You are not rebuilding the agent — you are swapping the runtime. The MCP server at `deploy/hermes-local/mcp_server.py` exposes the exact same 17 tools. same brain, different body.

---

## what you need

- a machine that can run a local model (Apple Silicon works well; a GPU helps on Linux)
- [Hermes](https://github.com/fiegoschris/hermes) installed
- a Telegram bot token and your chat ID (same as Level 2 — see [`deploy/railway-claude/README.md`](../railway-claude/README.md) for the BotFather setup steps)
- this repo cloned and the Python env set up (`pip install -e ".[mcp]"`)

---

## step 1 — serve a local model

You need an OpenAI-compatible server. Pick the one that fits your setup:

- **Apple Silicon (M-series):** [mlx-lm](https://github.com/ml-explore/mlx-lm) — `mlx_lm.server --model <hf-repo> --port 8080`
- **Ollama (any platform):** [Ollama](https://ollama.com/) — `ollama serve` then `ollama pull <model>`
- **llama.cpp:** [llama.cpp server](https://github.com/ggerganov/llama.cpp/tree/master/examples/server)

Don't re-derive the server setup from here — each project's own docs are more accurate and stay current.

**Model choice matters.** A small model (≤3B) will call tools poorly and frustrate you quickly. Aim for a capable instruction model — 7B+ with strong instruction-following is a reasonable floor. if you're on Apple Silicon, Qwen3-14B or a similar mid-size model is a good starting point.

---

## step 2 — install Hermes and create a profile

Install Hermes and familiarize yourself with how it uses profiles (check the [Hermes docs](https://github.com/fiegoschris/hermes) — the exact CLI commands depend on your version).

Create a profile directory and copy in the two files from this repo:

```bash
mkdir -p ~/.hermes/profiles/food-health-agent
cp deploy/hermes-local/profile/config.yaml ~/.hermes/profiles/food-health-agent/
cp deploy/hermes-local/SOUL.md ~/.hermes/profiles/food-health-agent/
```

The exact profile directory location depends on your Hermes version — check its docs.

---

## step 3 — adapt `config.yaml` to your setup

`config.yaml` is a starting template with placeholders, not a drop-in config. Exact YAML key names can differ across Hermes versions. Open it alongside a working profile you already have (or Hermes' own example) and adapt it.

the things you must set:

**`model.base_url`** — point at your local server. defaults:
- mlx_lm: `http://localhost:8080/v1`
- Ollama: `http://localhost:11434/v1`

**`model.model`** — the model ID your server expects (e.g. `llama3.2`, or the HF repo slug for mlx).

**`context_length: 65536`** — keep this. Hermes won't start unless it thinks the model can handle at least 64K of context (how much text it can hold in its head at once). A lot of local models lowball that number, claiming 4K or 8K even when they can do more, and Hermes takes them at their word and quits. This line tells it the real number. Deleting it is the single most common reason a local Hermes setup won't start.

**Telegram credentials** — set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_ALLOWED_CHAT_ID` in a `.env` file (copy `.env.example` to start). the config reads them as environment variables.

---

## step 4 — start the gateway

Copy `.env.example` to `.env` and fill in your values:

```bash
cp deploy/hermes-local/.env.example deploy/hermes-local/.env
# edit .env: add your Telegram token and chat ID
```

Then load the env and start Hermes pointing at your profile:

```bash
set -a && source deploy/hermes-local/.env && set +a
# exact Hermes start command depends on your version — check Hermes docs
hermes start --profile food-health-agent
```

Open Telegram and send your bot a message. It should respond the same way it does in Level 2.

---

## what you give up vs. Level 2

- **Claude's reasoning quality.** Local models call tools less reliably and handle ambiguity less gracefully, especially at smaller sizes. The agent works; the experience depends heavily on the model you choose.
- **zero-setup deploy.** no `railway up`, no managed infra — you're running a server.

## what you gain

- **privacy.** Meals, health notes, and your entire interaction history stay on your machine.
- **no token bill.** run it as often as you want.

---

## the same `core/`, different body

The persona in `SOUL.md` is copied verbatim from `core/persona.py`. The 17 tools in `mcp_server.py` are identical to what Level 2 uses. The SQLite schema is the same. If you build a custom tool in `core/tools.py`, it works at all three levels — you don't fork anything.

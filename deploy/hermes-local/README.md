# Level 3 — Hermes + local models

run your agent fully locally. your meals, health notes, and pantry data never leave your machine, and there's no per-message token bill. the trade: you need a machine that can serve a capable model, and setup is more involved than `railway up`. this is the deep end, not the on-ramp.

---

## the key point

`core/` is byte-identical to Levels 1 and 2. you are not rebuilding the agent — you are swapping the runtime. the MCP server at `deploy/hermes-local/mcp_server.py` exposes the exact same 17 tools. same brain, different body.

---

## what you need

- a machine that can run a local model (Apple Silicon works well; a GPU helps on Linux)
- [Hermes](https://github.com/fiegoschris/hermes) installed
- a Telegram bot token and your chat ID (same as Level 2 — see [`deploy/railway-claude/README.md`](../railway-claude/README.md) for the BotFather setup steps)
- this repo cloned and the Python env set up (`pip install -e ".[mcp]"`)

---

## step 1 — serve a local model

you need any OpenAI-compatible server. pick the one that fits your setup:

- **Apple Silicon (M-series):** [mlx-lm](https://github.com/ml-explore/mlx-lm) — `mlx_lm.server --model <hf-repo> --port 8080`
- **Ollama (any platform):** [Ollama](https://ollama.com/) — `ollama serve` then `ollama pull <model>`
- **llama.cpp:** [llama.cpp server](https://github.com/ggerganov/llama.cpp/tree/master/examples/server)

don't re-derive the server setup from here — each project's own docs are more accurate and stay current.

**model choice matters.** a small model (≤3B) will call tools poorly and frustrate you quickly. aim for a capable instruction model — 7B+ with strong instruction-following is a reasonable floor. if you're on Apple Silicon, Qwen3-14B or a similar mid-size model is a good starting point.

---

## step 2 — install Hermes and create a profile

install Hermes and familiarise yourself with how it uses profiles (check the [Hermes docs](https://github.com/fiegoschris/hermes) — the exact CLI commands depend on your version).

create a profile directory and copy in the two files from this repo:

```bash
mkdir -p ~/.hermes/profiles/food-health-agent
cp deploy/hermes-local/profile/config.yaml ~/.hermes/profiles/food-health-agent/
cp deploy/hermes-local/SOUL.md ~/.hermes/profiles/food-health-agent/
```

the exact profile directory location depends on your Hermes version — check its docs.

---

## step 3 — adapt `config.yaml` to your setup

`config.yaml` is a starting template with placeholders, not a drop-in config. exact YAML key names can differ across Hermes versions. open it alongside a working profile you already have (or Hermes' own example) and adapt it.

the things you must set:

**`model.base_url`** — point at your local server. defaults:
- mlx_lm: `http://localhost:8080/v1`
- Ollama: `http://localhost:11434/v1`

**`model.model`** — the model ID your server expects (e.g. `llama3.2`, or the HF repo slug for mlx).

**`context_length: 65536`** — keep this. Hermes enforces a 64K context floor and will refuse to start if it thinks the model's context window is smaller. many local models report 4K or 8K even when they support more. this override sidesteps that. removing it is the most common footgun with local Hermes setups.

**Telegram credentials** — set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_ALLOWED_CHAT_ID` in a `.env` file (copy `.env.example` to start). the config reads them as environment variables.

---

## step 4 — start the gateway

copy `.env.example` to `.env` and fill in your values:

```bash
cp deploy/hermes-local/.env.example deploy/hermes-local/.env
# edit .env: add your Telegram token and chat ID
```

then load the env and start Hermes pointing at your profile:

```bash
set -a && source deploy/hermes-local/.env && set +a
# exact Hermes start command depends on your version — check Hermes docs
hermes start --profile food-health-agent
```

open Telegram and send your bot a message. it should respond the same way it does in Level 2.

---

## what you give up vs. Level 2

- **Claude's reasoning quality.** local models call tools less reliably and handle ambiguity less gracefully, especially at smaller sizes. the agent works; the experience depends heavily on the model you choose.
- **zero-setup deploy.** no `railway up`, no managed infra — you're running a server.

## what you gain

- **privacy.** meals, health notes, and your entire interaction history stay on your machine.
- **no token bill.** run it as often as you want.

---

## the same `core/`, different body

the persona in `SOUL.md` is copied verbatim from `core/persona.py`. the 17 tools in `mcp_server.py` are identical to what Level 2 uses. the SQLite schema is the same. if you build a custom tool in `core/tools.py`, it works at all three levels — you don't fork anything.

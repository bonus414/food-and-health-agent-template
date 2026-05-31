# Level 2: Railway + Claude + Telegram

Talk to your food and health agent from your phone. Always on. No terminal required.

---

## what Level 2 adds

Level 1 runs in your terminal. Level 2 keeps everything from Level 1 — same `core/` package, same tools, same persona — and adds:

- **USDA nutrition lookups** — the agent can pull actual calorie and macro data when you log food
- **the full tool set** — recipes, pantry tracking, movement logging, sleep logging, all wired up
- **a Telegram bot** — you message it like a person; it replies like a person
- **an always-on deployed service** — runs on Railway, survives reboots, picks up your messages whenever you send them

Only the transport changed. `core/` is identical.

---

## before you start

You need four things: a Telegram bot token, your Telegram chat id, an Anthropic API key, and optionally a USDA key. Steps 1–3 walk you through each.

---

## 1. create a Telegram bot

1. Open Telegram and search for **@BotFather**.
2. Send `/newbot` and follow the prompts — pick a name and a username (username must end in `bot`).
3. BotFather will give you a token that looks like `123456:ABCdef...`. Copy it — this is your `TELEGRAM_BOT_TOKEN`.
4. Now get your own chat id. Search for **@userinfobot**, start it, and it will reply with your numeric id. Copy it — this is your `TELEGRAM_ALLOWED_CHAT_ID`.

Setting `TELEGRAM_ALLOWED_CHAT_ID` locks the bot to your account only. Anyone else who messages your bot will get no response.

---

## 2. get an Anthropic API key

Go to https://console.anthropic.com/, sign in, and create an API key. This is your `ANTHROPIC_API_KEY`.

---

## 3. get a USDA key (optional but recommended)

The USDA Food Data Central API is free. Sign up at https://fdc.nal.usda.gov/api-key-signup.html and you'll get a key by email. Set it as `USDA_API_KEY`.

If you leave `USDA_API_KEY` blank, the agent falls back to the public `DEMO_KEY`, which is rate-limited. Fine to start, but you may hit limits if you log food frequently.

**The repo never ships a USDA key.** You create your own — it takes about a minute.

---

## 4. deploy to Railway

**Install the Railway CLI:**

```bash
npm install -g @railway/cli
```

**Log in and initialize:**

```bash
railway login
cd food-and-health-agent-template
railway init
```

`railway init` will ask you to create a new project or link an existing one. Create a new one.

**Set your environment variables.** You can use the CLI:

```bash
railway variables --set ANTHROPIC_API_KEY=sk-ant-...
railway variables --set TELEGRAM_BOT_TOKEN=123456:ABCdef...
railway variables --set TELEGRAM_ALLOWED_CHAT_ID=123456789
railway variables --set USDA_API_KEY=your-usda-key   # optional
railway variables --set COACHING_MODE=none
railway variables --set CLAUDE_MODEL=claude-sonnet-4-6
```

Or set them in the Railway dashboard under your project's Variables tab — same effect.

**Deploy:**

```bash
railway up
```

The config lives at `deploy/railway-claude/railway.json`. Point Railway at it by passing `--config deploy/railway-claude/railway.json` to `railway up`, or set the config path in the Railway service settings. The build uses `deploy/railway-claude/Dockerfile`, which copies the whole repo and runs `pip install -e .`.

Watch the build logs in the Railway dashboard. Once it shows "Deploy successful", your bot is live.

---

## 5. talk to it

Open Telegram and find the bot you created in Step 1. Send it a message:

- `I had a turkey sandwich and an apple for lunch`
- `what have I eaten today?`
- `how much protein did I get this week?`
- `add chicken thighs to my pantry`
- send a photo of a nutrition label — it will read it

The agent keeps a running log in SQLite (persisted in Railway's volume or filesystem depending on your plan). It remembers what you've told it within a session and across sessions via the database.

---

## cost

Railway has a Hobby tier that costs a few dollars a month. Claude API charges per token — for personal use (a handful of messages a day), expect a few dollars a month there too. Total ballpark: under $10/month for typical personal use.

Neither Railway nor Anthropic has fixed pricing, so check their current plans before deploying.

---

## run locally instead (no Railway)

You don't need Railway to run Level 2. Set your env vars in the shell and run the app directly:

```bash
git clone https://github.com/bonus414/food-and-health-agent-template.git
cd food-and-health-agent-template
python -m venv venv && source venv/bin/activate
pip install -e .

export ANTHROPIC_API_KEY=sk-ant-...
export TELEGRAM_BOT_TOKEN=123456:ABCdef...
export TELEGRAM_ALLOWED_CHAT_ID=123456789
export USDA_API_KEY=your-usda-key  # optional

python deploy/railway-claude/app.py
```

Your bot will be live as long as your machine is running. Railway just keeps it running when your laptop is closed.

---

## files in this directory

| file | what it does |
|------|-------------|
| `app.py` | entry point — sets up the Telegram bot and starts polling |
| `telegram.py` | Telegram handler — receives messages, calls the agent loop, sends replies |
| `runner.py` | the agent loop — same pattern as Level 1's CLI, just without the terminal |
| `Dockerfile` | build instructions for Railway |
| `railway.json` | Railway config — points to this Dockerfile, sets restart policy |
| `.env.example` | template for your environment variables — copy, fill in, and set via Railway |

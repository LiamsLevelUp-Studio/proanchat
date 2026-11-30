# Proanchat Python Bot API & 24/7 Free Hosting Guide

## 1. Setup Supabase Once
Run `bots-system.sql` once in **Supabase Dashboard -> SQL Editor**.

## 2. Create Your Bot & Get a Token
1. Open **User Settings -> Developer -> Bot Developer Portal** inside Proanchat.
2. Click **Create Bot**, copy its **Bot Token** (`pcb_...`), and mark it **Public** if you want other servers to add it from **App Directory**.
3. Click **Add to Server** (or share your bot's `/?addbot=<id>` link).

## 3. Write a Bot in Python
```python
from proanchat_bot import Bot

bot = Bot(token="pcb_your_token_here")

@bot.slash("hello", description="Greet someone")
def hello(ctx):
    ctx.reply(f"Hello @{ctx.author_name}!")

@bot.command("ping")
def ping(ctx):
    ctx.reply("Pong! 🏓")

@bot.event
def on_message(ctx):
    if "fire" in ctx.content.lower():
        ctx.react("🔥")

bot.run()
```

Install dependency and run locally:
```bash
pip install -r bots/requirements.txt
python bots/funbox_bot.py
```

## 4. Run Your Python Bots 24/7 for Free
- **Option A — Koyeb (Free Nano Web Service, always-on 24/7, no sleep):**
  1. Push this repo (including `/bots`) to GitHub.
  2. Sign up on **koyeb.com** (no credit card required for Free tier) -> **Create Service -> GitHub**.
  3. Set Root/Work directory to `bots`, Build command `pip install -r requirements.txt`, Run command `python run_all_bots.py` (or `python funbox_bot.py`).
  4. Add environment variables (`FUNBOX_TOKEN`, `LEVELUP_TOKEN`, etc.) and deploy!
- **Option B — Render Free Web Service + UptimeRobot (100% Free):**
  1. Create a **Free Web Service** on **render.com** pointing to your GitHub repo (`Root Directory: bots`, `Build: pip install -r requirements.txt`, `Start: python run_all_bots.py`).
  2. Copy your Render `https://your-bots.onrender.com` URL and add a free 5-minute HTTP monitor on **uptimerobot.com** — the built-in `/health` endpoint keeps it awake 24/7!
- **Option C — Hugging Face Spaces (Docker/Python Free 24/7) or Oracle Cloud Always-Free VM.**

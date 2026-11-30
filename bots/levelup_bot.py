"""
LevelUp & Economy Bot for Proanchat (levelup_bot.py)
Tracks chat XP, level-ups, daily coin rewards, and server leaderboards in Supabase KV.
"""

import os
import time
from proanchat_bot import Bot

bot = Bot(token=os.environ.get("LEVELUP_TOKEN") or os.environ.get("PROANCHAT_BOT_TOKEN"))


def _get_stats(server_id: str) -> dict:
    return bot.kv_get(server_id, "xp_stats", {}) or {}


def _save_stats(server_id: str, stats: dict) -> None:
    bot.kv_set(server_id, "xp_stats", stats)


def _xp_for_level(lvl: int) -> int:
    return 100 * (lvl + 1)


@bot.event
def on_message(ctx):
    stats = _get_stats(ctx.server_id)
    entry = stats.get(ctx.author_id) or {"name": ctx.author_name, "xp": 0, "level": 0, "coins": 0, "last_xp": 0, "last_daily": 0}
    now = int(time.time())
    if now - int(entry.get("last_xp", 0)) < 15:
        return
    entry["name"] = ctx.author_name
    entry["xp"] = int(entry.get("xp", 0)) + 15
    entry["coins"] = int(entry.get("coins", 0)) + 5
    entry["last_xp"] = now

    lvl = int(entry.get("level", 0))
    need = _xp_for_level(lvl)
    leveled_up = False
    while entry["xp"] >= need:
        entry["xp"] -= need
        lvl += 1
        entry["level"] = lvl
        need = _xp_for_level(lvl)
        leveled_up = True

    stats[ctx.author_id] = entry
    _save_stats(ctx.server_id, stats)

    if leveled_up:
        ctx.send(f"🎉 Congrats **@{ctx.author_name}**! You reached **Level {lvl}**!")


@bot.slash("rank", description="Check your server XP level and coin balance")
@bot.command("rank")
def rank(ctx):
    stats = _get_stats(ctx.server_id)
    e = stats.get(ctx.author_id) or {"xp": 0, "level": 0, "coins": 0}
    need = _xp_for_level(int(e.get("level", 0)))
    ctx.reply(f"⭐ **@{ctx.author_name}** · Level **{e.get('level', 0)}** ({e.get('xp', 0)}/{need} XP) · 🪙 **{e.get('coins', 0)} coins**")


@bot.slash("daily", description="Claim your daily 150 bonus coins")
@bot.command("daily")
def daily(ctx):
    stats = _get_stats(ctx.server_id)
    e = stats.get(ctx.author_id) or {"name": ctx.author_name, "xp": 0, "level": 0, "coins": 0, "last_xp": 0, "last_daily": 0}
    now = int(time.time())
    wait = 86400 - (now - int(e.get("last_daily", 0)))
    if wait > 0:
        hrs = max(1, wait // 3600)
        ctx.reply(f"⏳ You already claimed today's reward! Come back in ~**{hrs}h**.")
        return
    e["name"] = ctx.author_name
    e["coins"] = int(e.get("coins", 0)) + 150
    e["last_daily"] = now
    stats[ctx.author_id] = e
    _save_stats(ctx.server_id, stats)
    ctx.reply(f"🪙 **+150 coins!** Your new balance is **{e['coins']} coins**.")


@bot.slash("leaderboard", description="Show top chatters in this server")
@bot.command("top")
def leaderboard(ctx):
    stats = _get_stats(ctx.server_id)
    ranked = sorted(
        stats.values(),
        key=lambda u: (int(u.get("level", 0)), int(u.get("xp", 0))),
        reverse=True,
    )[:5]
    if not ranked:
        ctx.reply("🏆 No XP recorded yet — start chatting to earn XP!")
        return
    lines = [
        f"{i+1}. **{u.get('name', 'User')}** — Lvl {u.get('level', 0)} ({u.get('xp', 0)} XP · {u.get('coins', 0)} coins)"
        for i, u in enumerate(ranked)
    ]
    ctx.reply("🏆 **Server Leaderboard**\n" + "\n".join(lines))


if __name__ == "__main__":
    bot.run()

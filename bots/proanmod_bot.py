"""
ProanMod Bot for Proanchat (proanmod_bot.py)
Moderation & Server Info bot: warnings stored in Supabase KV, purge, userinfo, serverinfo.
"""

import os
import time
from proanchat_bot import Bot

bot = Bot(token=os.environ.get("PROANMOD_TOKEN") or os.environ.get("PROANCHAT_BOT_TOKEN"))


def _is_mod(ctx) -> bool:
    members = bot.get_members(ctx.server_id)
    for m in members:
        if m.get("id") == ctx.author_id:
            roles = [str(r).lower() for r in (m.get("roles") or [])]
            if any(k in r for r in roles for k in ("owner", "admin", "manager", "mod", "staff")):
                return True
    return False


@bot.slash("warn", description="Warn a user (/warn @username reason)")
@bot.command("warn")
def warn_cmd(ctx):
    if not _is_mod(ctx):
        ctx.reply("🛡️ Only moderators or admins can issue warnings.")
        return
    parts = ctx.args.split(None, 1)
    if not parts:
        ctx.reply("Usage: `/warn username reason`")
        return
    target = parts[0].lstrip("@")
    reason = parts[1] if len(parts) > 1 else "No reason provided"
    warns = bot.kv_get(ctx.server_id, "warnings", {}) or {}
    user_warns = warns.get(target.lower(), [])
    user_warns.append({"by": ctx.author_name, "reason": reason, "ts": int(time.time())})
    warns[target.lower()] = user_warns
    bot.kv_set(ctx.server_id, "warnings", warns)
    ctx.reply(f"⚠️ Warned **@{target}** ({len(user_warns)} total) — *{reason}*")


@bot.slash("warnings", description="View warnings for a user (/warnings username)")
@bot.command("warnings")
def warnings_cmd(ctx):
    target = (ctx.args or ctx.author_name).split()[0].lstrip("@")
    warns = bot.kv_get(ctx.server_id, "warnings", {}) or {}
    items = warns.get(target.lower(), [])
    if not items:
        ctx.reply(f"✅ **@{target}** has 0 warnings.")
        return
    lines = [f"{i+1}. {w['reason']} *(by {w['by']})*" for i, w in enumerate(items[-5:])]
    ctx.reply(f"⚠️ **Warnings for @{target} ({len(items)}):**\n" + "\n".join(lines))


@bot.slash("serverinfo", description="Show stats for this server")
@bot.command("serverinfo")
def serverinfo(ctx):
    members = bot.get_members(ctx.server_id)
    srv = next((s for s in bot.servers if s["id"] == ctx.server_id), {})
    ch_count = len(srv.get("channels") or [])
    ctx.reply(
        f"🏠 **{ctx.server_name}**\n"
        f"• Members: **{len(members)}**\n"
        f"• Channels: **{ch_count}**\n"
        f"• Server ID: `{ctx.server_id}`"
    )


@bot.slash("userinfo", description="Show roles for a member (/userinfo username)")
@bot.command("userinfo")
def userinfo(ctx):
    target = (ctx.args or ctx.author_name).split()[0].lstrip("@").lower()
    members = bot.get_members(ctx.server_id)
    m = next((x for x in members if str(x.get("username", "")).lower() == target), None)
    if not m:
        ctx.reply(f"User `{target}` not found in this server.")
        return
    roles = ", ".join(m.get("roles") or []) or "Member"
    ctx.reply(f"👤 **{m['username']}**\n• Roles: {roles}\n• ID: `{m['id']}`")


if __name__ == "__main__":
    bot.run()

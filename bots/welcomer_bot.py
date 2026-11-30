"""
Welcomer & Utility Bot for Proanchat (welcomer_bot.py)
Helpful utility commands: /choose, /calc, /avatar, /coinflip, plus auto-greetings.
"""

import ast
import operator
import os
import random
from proanchat_bot import Bot

bot = Bot(token=os.environ.get("WELCOMER_TOKEN") or os.environ.get("PROANCHAT_BOT_TOKEN"))

OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
}


def _safe_eval(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_safe_eval(node.operand))
    raise ValueError("Unsupported math expression")


@bot.slash("choose", description="Pick randomly between choices (/choose pizza | tacos | sushi)")
@bot.command("choose")
def choose(ctx):
    opts = [o.strip() for o in ctx.args.split("|") if o.strip()]
    if len(opts) < 2:
        opts = [o.strip() for o in ctx.args.split() if o.strip()]
    if len(opts) < 2:
        ctx.reply("Give me at least 2 options separated by `|`, e.g. `/choose Pizza | Burgers`")
        return
    ctx.reply(f"🎯 I choose: **{random.choice(opts)}**!")


@bot.slash("calc", description="Calculate a math expression (/calc 25 * 4 + 10)")
@bot.command("calc")
def calc(ctx):
    try:
        tree = ast.parse(ctx.args.strip(), mode="eval")
        val = _safe_eval(tree.body)
        ctx.reply(f"🧮 `{ctx.args.strip()}` = **{val}**")
    except Exception:
        ctx.reply("Try a simple math expression like `/calc (12 + 8) * 3`")


@bot.slash("coinflip", description="Flip a coin")
@bot.command("coinflip")
def coinflip(ctx):
    ctx.reply(f"🪙 **{random.choice(['Heads', 'Tails'])}**!")


@bot.event
def on_message(ctx):
    low = ctx.content.lower()
    if any(low.startswith(g) for g in ("hello bot", "hi bot", "hey bot")):
        ctx.react("👋")


if __name__ == "__main__":
    bot.run()

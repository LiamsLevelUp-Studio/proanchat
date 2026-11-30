"""
FunBox Bot for Proanchat (funbox_bot.py)
Games, 8-ball, jokes, facts, rock-paper-scissors, dice, and quotes.
"""

import os
import random
from proanchat_bot import Bot

bot = Bot(token=os.environ.get("FUNBOX_TOKEN") or os.environ.get("PROANCHAT_BOT_TOKEN"))

EIGHT_BALL = [
    "It is certain.", "Without a doubt.", "Yes, definitely!",
    "Ask again later.", "Better not tell you now.", "Cannot predict now.",
    "Don't count on it.", "My reply is no.", "Very doubtful.",
]

JOKES = [
    "Why do programmers prefer dark mode? Because light attracts bugs!",
    "Why did the Python developer wear glasses? Because they couldn't C#!",
    "There are 10 types of people: those who understand binary, and those who don't.",
    "A SQL query walks into a bar, approaches two tables, and asks: 'Can I join you?'",
]

FACTS = [
    "Honey never spoils—archaeologists found 3,000-year-old edible honey in Egyptian tombs.",
    "Octopuses have three hearts and blue blood.",
    "Bananas are berries, while strawberries technically aren't.",
    "A day on Venus is longer than a year on Venus.",
]

QUOTES = [
    "Small daily progress adds up to massive results.",
    "Ship it, learn from real users, then polish it.",
    "Stay curious, keep building.",
]


@bot.slash("8ball", description="Ask the Magic 8-Ball a question")
@bot.command("8ball", description="Ask the Magic 8-Ball")
def eight_ball(ctx):
    q = ctx.args or "your question"
    ctx.reply(f"🎱 **Question:** {q}\n**Answer:** {random.choice(EIGHT_BALL)}")


@bot.slash("joke", description="Get a random developer joke")
@bot.command("joke")
def joke(ctx):
    ctx.reply(f"😂 {random.choice(JOKES)}")


@bot.slash("fact", description="Learn a random fun fact")
@bot.command("fact")
def fact(ctx):
    ctx.reply(f"🧠 **Did you know?** {random.choice(FACTS)}")


@bot.slash("quote", description="Get an inspirational quote")
@bot.command("quote")
def quote(ctx):
    ctx.reply(f"✨ \"{random.choice(QUOTES)}\"")


@bot.slash("rps", description="Play Rock Paper Scissors (/rps rock)")
@bot.command("rps")
def rps(ctx):
    pick = (ctx.args or "").strip().lower()
    choices = ["rock", "paper", "scissors"]
    if pick not in choices:
        ctx.reply("Pick one: `/rps rock`, `/rps paper`, or `/rps scissors`")
        return
    bot_pick = random.choice(choices)
    if pick == bot_pick:
        outcome = "It's a tie!"
    elif (pick, bot_pick) in [("rock", "scissors"), ("paper", "rock"), ("scissors", "paper")]:
        outcome = "You win! 🎉"
    else:
        outcome = "I win! 😎"
    ctx.reply(f"You chose **{pick}**, I chose **{bot_pick}** — **{outcome}**")


@bot.slash("dice", description="Roll custom dice (/dice 20)")
@bot.command("dice")
def dice(ctx):
    try:
        sides = max(2, min(10000, int(ctx.args or 6)))
    except ValueError:
        sides = 6
    ctx.reply(f"🎲 Rolled **{random.randint(1, sides)}** (1–{sides})")


if __name__ == "__main__":
    bot.run()

"""
Run ALL Proanchat Python bots together inside one free 24/7 worker process!
Set any of these environment variables before starting:
  FUNBOX_TOKEN
  LEVELUP_TOKEN
  PROANMOD_TOKEN
  WELCOMER_TOKEN
"""

import os
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import funbox_bot
import levelup_bot
import proanmod_bot
import welcomer_bot

RUNNERS = [
    ("FunBox Bot", "FUNBOX_TOKEN", funbox_bot.bot),
    ("LevelUp Bot", "LEVELUP_TOKEN", levelup_bot.bot),
    ("ProanMod", "PROANMOD_TOKEN", proanmod_bot.bot),
    ("Welcomer Bot", "WELCOMER_TOKEN", welcomer_bot.bot),
]


def start_health_server() -> None:
    port = int(os.environ.get("PORT", "8080"))

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"Proanchat Bots Online")

        def log_message(self, format: str, *args) -> None:
            return

    HTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    threading.Thread(target=start_health_server, daemon=True).start()
    active = []
    for label, env_key, bot_inst in RUNNERS:
        tok = os.environ.get(env_key, "").strip()
        if tok:
            bot_inst.token = tok
            t = threading.Thread(
                target=lambda b=bot_inst: b.run(keep_alive=False),
                name=label,
                daemon=True,
            )
            t.start()
            active.append(label)
            print(f"Started {label}", flush=True)
    if not active:
        print("No bot tokens set in env vars (FUNBOX_TOKEN, LEVELUP_TOKEN, PROANMOD_TOKEN, WELCOMER_TOKEN).")
    while True:
        time.sleep(60)

"""
Proanchat Python Bot SDK (proanchat_bot.py)
Easy Discord-style Python API for building and running Proanchat bots 24/7.

Quick example:
    from proanchat_bot import Bot

    bot = Bot(token="YOUR_BOT_TOKEN")

    @bot.command("ping", description="Check if bot is alive")
    def ping(ctx):
        ctx.reply("Pong!")

    @bot.slash("hello", description="Say hello")
    def hello(ctx):
        ctx.reply(f"Hey @{ctx.author_name}!")

    bot.run()
"""

from __future__ import annotations

import inspect
import os
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Callable, Dict, List, Optional

import requests

DEFAULT_SUPABASE_URL = os.environ.get(
    "PROANCHAT_SUPABASE_URL", "https://tfxnizwovbqamlzqeigm.supabase.co"
).rstrip("/")
DEFAULT_SUPABASE_KEY = os.environ.get(
    "PROANCHAT_SUPABASE_KEY", "sb_publishable_bUpHpK1CFRKxOXWYnPcirg_kqq0YZCr"
)


class ProanchatAPIError(RuntimeError):
    pass


@dataclass
class MessageContext:
    bot: "Bot"
    id: int
    channel_id: str
    channel_name: str
    server_id: str
    server_name: str
    author_id: str
    author_name: str
    author_is_bot: bool
    content: str
    reply_to_id: Optional[int] = None
    meta: Dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    args: str = ""
    argv: List[str] = field(default_factory=list)

    def send(self, content: str, *, meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.bot.send_message(self.channel_id, content, meta=meta)

    def reply(self, content: str, *, meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.bot.send_message(
            self.channel_id, content, meta=meta, reply_to_id=self.id
        )

    def react(self, emoji: str) -> bool:
        return self.bot.add_reaction(self.id, emoji)

    def delete(self) -> bool:
        return self.bot.delete_message(self.id)

    def edit(self, message_id: int, new_content: str) -> bool:
        return self.bot.edit_message(message_id, new_content)


class Bot:
    def __init__(
        self,
        token: Optional[str] = None,
        *,
        prefix: str = "!",
        poll_interval: float = 1.5,
        supabase_url: str = DEFAULT_SUPABASE_URL,
        supabase_key: str = DEFAULT_SUPABASE_KEY,
    ) -> None:
        self.token = (token or os.environ.get("PROANCHAT_BOT_TOKEN", "")).strip()
        self.prefix = prefix
        self.poll_interval = max(0.6, float(poll_interval))
        self.supabase_url = supabase_url.rstrip("/")
        self.supabase_key = supabase_key

        self.id: str = ""
        self.name: str = "Proanchat Bot"
        self.servers: List[Dict[str, Any]] = []
        self._commands: Dict[str, Dict[str, Any]] = {}
        self._slash_commands: Dict[str, Dict[str, Any]] = {}
        self._events: Dict[str, Callable[..., Any]] = {}
        self._session = requests.Session()
        self._session.headers.update(
            {
                "apikey": self.supabase_key,
                "Authorization": f"Bearer {self.supabase_key}",
                "Content-Type": "application/json",
            }
        )
        self._stop = False

    # ---------- Custom Proanchat RPC Client ----------
    def rpc(self, fn: str, payload: Optional[Dict[str, Any]] = None) -> Any:
        if not self.token:
            raise ValueError(
                "Missing bot token. Pass Bot(token='pcb_...') or set PROANCHAT_BOT_TOKEN."
            )
        url = f"{self.supabase_url}/rest/v1/rpc/{fn}"
        res = self._session.post(url, json=payload or {}, timeout=15)
        if not res.ok:
            try:
                err = res.json().get("message") or res.text
            except Exception:
                err = res.text
            raise ProanchatAPIError(f"RPC {fn} failed ({res.status_code}): {err}")
        if not res.text:
            return None
        return res.json()

    def send_message(
        self,
        channel_id: str,
        content: str,
        *,
        meta: Optional[Dict[str, Any]] = None,
        reply_to_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        return self.rpc(
            "bot_send_message",
            {
                "bot_token": self.token,
                "target_channel_id": channel_id,
                "msg_content": str(content)[:4000],
                "msg_meta": meta or {},
                "reply_id": reply_to_id,
            },
        )

    def edit_message(self, message_id: int, new_content: str) -> bool:
        return bool(
            self.rpc(
                "bot_edit_message",
                {
                    "bot_token": self.token,
                    "target_message_id": int(message_id),
                    "new_content": str(new_content)[:4000],
                },
            )
        )

    def delete_message(self, message_id: int) -> bool:
        return bool(
            self.rpc(
                "bot_delete_message",
                {
                    "bot_token": self.token,
                    "target_message_id": int(message_id),
                },
            )
        )

    def add_reaction(self, message_id: int, emoji: str) -> bool:
        return bool(
            self.rpc(
                "bot_add_reaction",
                {
                    "bot_token": self.token,
                    "target_message_id": int(message_id),
                    "rx_emoji": emoji,
                },
            )
        )

    def get_members(self, server_id: str) -> List[Dict[str, Any]]:
        return self.rpc(
            "bot_get_members",
            {"bot_token": self.token, "target_server_id": server_id},
        ) or []

    def kv_get(self, scope_id: str, key: str, default: Any = None) -> Any:
        val = self.rpc(
            "bot_kv_get",
            {"bot_token": self.token, "kv_scope": str(scope_id), "kv_key": key},
        )
        return default if val is None else val

    def kv_set(self, scope_id: str, key: str, value: Any) -> bool:
        return bool(
            self.rpc(
                "bot_kv_set",
                {
                    "bot_token": self.token,
                    "kv_scope": str(scope_id),
                    "kv_key": key,
                    "kv_val": value,
                },
            )
        )

    # ---------- Decorators ----------
    def event(self, fn: Callable[..., Any]) -> Callable[..., Any]:
        self._events[fn.__name__] = fn
        return fn

    def command(
        self, name: str, *, description: str = ""
    ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        clean = name.lower().lstrip("!/")

        def deco(fn: Callable[..., Any]) -> Callable[..., Any]:
            self._commands[clean] = {"fn": fn, "description": description}
            return fn

        return deco

    def slash(
        self, name: str, *, description: str = ""
    ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        clean = name.lower().lstrip("/")

        def deco(fn: Callable[..., Any]) -> Callable[..., Any]:
            self._slash_commands[clean] = {"fn": fn, "description": description or f"/{clean}"}
            return fn

        return deco

    # ---------- Internal Event Loop ----------
    def _invoke(self, fn: Callable[..., Any], ctx: MessageContext) -> None:
        try:
            sig = inspect.signature(fn)
            params = list(sig.parameters.values())
            if len(params) <= 1:
                fn(ctx)
            else:
                fn(ctx, *ctx.argv[: len(params) - 1])
        except Exception as exc:
            print(f"[{self.name}] Command error: {exc}", flush=True)

    def _sync_slash_commands(self) -> None:
        if not self._slash_commands:
            return
        payload = [
            {"name": k, "description": v["description"]}
            for k, v in self._slash_commands.items()
        ]
        try:
            self.rpc("bot_register_commands", {"bot_token": self.token, "cmds": payload})
        except Exception as exc:
            print(f"[{self.name}] Could not register slash commands: {exc}", flush=True)

    def _handle_event(self, ev: Dict[str, Any]) -> None:
        ctx = MessageContext(
            bot=self,
            id=int(ev["id"]),
            channel_id=str(ev["channel_id"]),
            channel_name=str(ev.get("channel_name") or ""),
            server_id=str(ev["server_id"]),
            server_name=str(ev.get("server_name") or ""),
            author_id=str(ev.get("user_id") or ""),
            author_name=str(ev.get("author_name") or "User"),
            author_is_bot=bool(ev.get("author_is_bot")),
            content=str(ev.get("content") or ""),
            reply_to_id=ev.get("reply_to_id"),
            meta=ev.get("meta") or {},
            created_at=str(ev.get("created_at") or ""),
        )
        if ctx.author_is_bot:
            return

        txt = ctx.content.strip()

        # Check slash command invocation (either "/cmd ..." or bot-prefixed)
        if txt.startswith("/") and not txt.startswith("//"):
            parts = txt[1:].split(None, 1)
            cmd_name = parts[0].lower() if parts else ""
            if cmd_name in self._slash_commands:
                ctx.args = parts[1].strip() if len(parts) > 1 else ""
                ctx.argv = ctx.args.split() if ctx.args else []
                self._invoke(self._slash_commands[cmd_name]["fn"], ctx)
                return

        # Check prefix command (e.g. "!ping")
        if self.prefix and txt.startswith(self.prefix):
            body = txt[len(self.prefix) :].strip()
            parts = body.split(None, 1)
            cmd_name = parts[0].lower() if parts else ""
            if cmd_name in self._commands:
                ctx.args = parts[1].strip() if len(parts) > 1 else ""
                ctx.argv = ctx.args.split() if ctx.args else []
                self._invoke(self._commands[cmd_name]["fn"], ctx)
                return

        if "on_message" in self._events:
            try:
                self._events["on_message"](ctx)
            except Exception as exc:
                print(f"[{self.name}] on_message error: {exc}", flush=True)

    def start_keepalive(self, port: Optional[int] = None) -> None:
        listen_port = int(port or os.environ.get("PORT", "8080"))
        bot_ref = self

        class HealthHandler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(f"OK - {bot_ref.name} running".encode("utf-8"))

            def log_message(self, format: str, *args: Any) -> None:
                return

        def serve() -> None:
            srv = HTTPServer(("0.0.0.0", listen_port), HealthHandler)
            srv.serve_forever()

        t = threading.Thread(target=serve, daemon=True)
        t.start()
        print(f"[{self.name}] Health check server listening on :{listen_port}", flush=True)

    def run(self, *, keep_alive: bool = True, refresh_every: float = 30.0) -> None:
        if keep_alive:
            self.start_keepalive()

        info = self.rpc("bot_gateway_info", {"bot_token": self.token})
        binfo = info["bot"]
        self.id = str(binfo["id"])
        self.name = str(binfo["name"])
        if binfo.get("prefix"):
            self.prefix = str(binfo["prefix"])
        self.servers = info.get("servers") or []
        last_id = int(info.get("latest_message_id") or 0)

        self._sync_slash_commands()

        if "on_ready" in self._events:
            try:
                self._events["on_ready"]()
            except Exception as exc:
                print(f"[{self.name}] on_ready error: {exc}", flush=True)
        else:
            print(
                f"[{self.name}] Ready! Connected to {len(self.servers)} server(s), prefix='{self.prefix}'.",
                flush=True,
            )

        last_refresh = time.monotonic()
        while not self._stop:
            try:
                res = self.rpc(
                    "bot_poll_events",
                    {"bot_token": self.token, "after_id": last_id, "limit_n": 50},
                )
                events = res.get("events") or []
                if res.get("last_id") is not None:
                    last_id = max(last_id, int(res["last_id"]))
                for ev in events:
                    self._handle_event(ev)

                if time.monotonic() - last_refresh >= refresh_every:
                    gw = self.rpc("bot_gateway_info", {"bot_token": self.token})
                    self.servers = gw.get("servers") or []
                    last_refresh = time.monotonic()
            except Exception as exc:
                print(f"[{self.name}] Poll warning: {exc}", flush=True)
                time.sleep(3.0)
            time.sleep(self.poll_interval)

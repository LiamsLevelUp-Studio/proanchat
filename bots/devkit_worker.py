"""
Proanchat DevKit 24/7 Cloud Worker (devkit_worker.py)
Deploy once on Koyeb, Render, Railway, or any VPS with Python 3.9+ and requests:
  pip install -r requirements.txt
  python devkit_worker.py

Set DEVKIT_BOT_TOKENS="pcb_token1,pcb_token2" (or PROANCHAT_BOT_TOKEN).
Once running, edit & deploy Python scripts directly from Proanchat Settings -> DevKit Cloud
and view live stdout + Python error tracebacks directly in-app!
"""

from __future__ import annotations

import io
import os
import socket
import sys
import threading
import time
import traceback
from collections import deque
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Dict, List, Optional

import proanchat_bot

MAX_LOG_LINES = 100
POLL_CONTROL_SEC = 3.0


def collect_tokens() -> List[str]:
    raw = os.environ.get("DEVKIT_BOT_TOKENS", "")
    tokens: List[str] = []
    for part in raw.split(","):
        t = part.strip()
        if t and t not in tokens:
            tokens.append(t)
    for env_key in (
        "PROANCHAT_BOT_TOKEN",
        "FUNBOX_TOKEN",
        "LEVELUP_TOKEN",
        "PROANMOD_TOKEN",
        "WELCOMER_TOKEN",
    ):
        t = os.environ.get(env_key, "").strip()
        if t and t not in tokens:
            tokens.append(t)
    return tokens


def start_health_server() -> None:
    port = int(os.environ.get("PORT", "8080"))

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"Proanchat DevKit 24/7 Worker Online")

        def log_message(self, format: str, *args: Any) -> None:
            return

    HTTPServer(("0.0.0.0", port), Handler).serve_forever()


class BotLogBuffer:
    def __init__(self, token: str) -> None:
        self.token = token
        self.helper = proanchat_bot.Bot(token=token)
        self.lock = threading.Lock()
        self.entries: deque[Dict[str, Any]] = deque(maxlen=MAX_LOG_LINES)
        self.dirty = False
        self.error_count = 0
        self.last_flush = 0.0

    def push(self, level: str, text: str) -> None:
        msg = str(text or "").rstrip("\n")
        if not msg:
            return
        with self.lock:
            if level == "error":
                self.error_count += 1
            self.entries.append(
                {
                    "ts": int(time.time() * 1000),
                    "level": level,
                    "source": "cloud",
                    "text": msg[:2000],
                }
            )
            self.dirty = True

    def clear(self) -> None:
        with self.lock:
            self.entries.clear()
            self.error_count = 0
            self.dirty = True
        self.flush(force=True)

    def flush(self, force: bool = False) -> None:
        now = time.monotonic()
        with self.lock:
            if not self.dirty or (not force and now - self.last_flush < 2.0):
                return
            payload = {"entries": list(self.entries), "updated_at": int(time.time() * 1000)}
            self.dirty = False
            self.last_flush = now
        try:
            self.helper.kv_set("devkit", "logs", payload)
        except Exception as exc:
            print(f"[DevKit Worker] Failed to flush logs: {exc}", flush=True)


class CapturedStream(io.TextIOBase):
    def __init__(self, buf: BotLogBuffer, level: str, mirror: Any) -> None:
        self.buf = buf
        self.level = level
        self.mirror = mirror
        self._line = ""

    def write(self, s: str) -> int:
        if not s:
            return 0
        try:
            self.mirror.write(s)
            self.mirror.flush()
        except Exception:
            pass
        self._line += s
        while "\n" in self._line:
            line, self._line = self._line.split("\n", 1)
            if line.strip():
                lvl = "error" if self.level == "error" or "Traceback" in line or "Error:" in line else self.level
                self.buf.push(lvl, line)
        return len(s)

    def flush(self) -> None:
        if self._line.strip():
            self.buf.push(self.level, self._line)
            self._line = ""


class ManagedBotWorker:
    def __init__(self, token: str) -> None:
        self.token = token
        self.client = proanchat_bot.Bot(token=token)
        self.logs = BotLogBuffer(token)
        self.host = socket.gethostname()
        self.current_version: Optional[str] = None
        self.current_restart_ts: int = 0
        self.active_bots: List[proanchat_bot.Bot] = []
        self.runner_thread: Optional[threading.Thread] = None
        self.state = "idle"
        self.last_status_push = 0.0

    def push_status(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self.last_status_push < 10.0:
            return
        self.last_status_push = now
        try:
            self.client.kv_set(
                "devkit",
                "worker_status",
                {
                    "online": True,
                    "mode": "cloud",
                    "state": self.state,
                    "version": self.current_version,
                    "error_count": self.logs.error_count,
                    "host": self.host,
                    "updated_at": int(time.time() * 1000),
                },
            )
        except Exception:
            pass

    def stop_active(self) -> None:
        for b in self.active_bots:
            b._stop = True
        self.active_bots.clear()
        if self.runner_thread and self.runner_thread.is_alive():
            self.runner_thread.join(timeout=4.0)
        self.runner_thread = None

    def start_script(self, code: str, version: str) -> None:
        self.stop_active()
        self.current_version = version
        self.state = "running"
        self.logs.push("info", f"Starting DevKit 24/7 Cloud script (version {version})...")
        self.push_status(force=True)

        worker = self

        class TrackedBot(proanchat_bot.Bot):
            def __init__(self, *args: Any, **kwargs: Any) -> None:
                if not args and "token" not in kwargs:
                    kwargs["token"] = worker.token
                super().__init__(*args, **kwargs)
                if not self.token:
                    self.token = worker.token
                worker.active_bots.append(self)

            def _invoke(self, fn: Any, ctx: proanchat_bot.MessageContext) -> None:
                try:
                    super()._invoke(fn, ctx)
                except Exception:
                    worker.logs.push("error", traceback.format_exc())
                    worker.logs.flush(force=True)

            def run(self, *, keep_alive: bool = False, refresh_every: float = 30.0) -> None:
                super().run(keep_alive=False, refresh_every=refresh_every)

        def target() -> None:
            old_out, old_err = sys.stdout, sys.stderr
            sys.stdout = CapturedStream(worker.logs, "out", old_out)
            sys.stderr = CapturedStream(worker.logs, "error", old_err)
            try:
                ns: Dict[str, Any] = {
                    "__name__": "__main__",
                    "__file__": "bot.py",
                    "Bot": TrackedBot,
                    "proanchat_bot": proanchat_bot,
                }
                compiled = compile(code, "bot.py", "exec")
                exec(compiled, ns, ns)
            except Exception:
                worker.state = "error"
                worker.logs.push("error", traceback.format_exc())
                worker.logs.flush(force=True)
                worker.push_status(force=True)
            finally:
                sys.stdout.flush()
                sys.stderr.flush()
                sys.stdout, sys.stderr = old_out, old_err
                if worker.state == "running":
                    worker.state = "stopped"
                    worker.push_status(force=True)

        self.runner_thread = threading.Thread(target=target, daemon=True)
        self.runner_thread.start()

    def loop(self) -> None:
        try:
            existing = self.client.kv_get("devkit", "logs")
            if isinstance(existing, dict) and isinstance(existing.get("entries"), list):
                for e in existing["entries"][-MAX_LOG_LINES:]:
                    self.logs.entries.append(e)
        except Exception:
            pass

        self.logs.push("info", f"24/7 Cloud Worker connected ({self.host}). Checking deployed script...")
        self.logs.flush(force=True)
        self.push_status(force=True)

        while True:
            try:
                ctrl = self.client.kv_get("devkit", "control") or {}
                script = self.client.kv_get("devkit", "script") or {}
                action = ctrl.get("action") if isinstance(ctrl, dict) else None
                restart_ts = int(ctrl.get("ts") or 0) if isinstance(ctrl, dict) else 0
                if action == "clear_logs":
                    self.logs.clear()
                    try:
                        self.client.kv_set("devkit", "control", {"action": "run", "ts": restart_ts})
                    except Exception:
                        pass

                code = script.get("code", "") if isinstance(script, dict) else ""
                version = str(script.get("version") or "initial") if isinstance(script, dict) else "initial"

                if action == "stop":
                    if self.state == "running":
                        self.logs.push("info", "Stop requested from DevKit Studio.")
                        self.stop_active()
                        self.state = "stopped"
                        self.push_status(force=True)
                elif code.strip():
                    needs_reload = (
                        version != self.current_version
                        or (restart_ts and restart_ts > self.current_restart_ts)
                    )
                    if needs_reload:
                        self.current_restart_ts = max(self.current_restart_ts, restart_ts)
                        self.start_script(code, version)

                self.logs.flush()
                self.push_status()
            except Exception as exc:
                self.logs.push("error", f"[DevKit Worker] Supervisor error: {exc}")
                self.logs.flush(force=True)
            time.sleep(POLL_CONTROL_SEC)


if __name__ == "__main__":
    threading.Thread(target=start_health_server, daemon=True).start()
    toks = collect_tokens()
    if not toks:
        print(
            "No bot tokens found. Set DEVKIT_BOT_TOKENS or PROANCHAT_BOT_TOKEN in environment variables.",
            flush=True,
        )
    for tok in toks:
        w = ManagedBotWorker(tok)
        threading.Thread(target=w.loop, daemon=True).start()
    while True:
        time.sleep(60)

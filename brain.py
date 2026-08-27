#!/usr/bin/env python3
"""Jarvis's warm brain.

Holds ONE live Claude session (Agent SDK) so a voice question skips the
CLI boot, MCP spawn, and session setup that a fresh `claude -p` pays every
time. server.py tries this daemon first (POST 127.0.0.1:18134/ask) and falls
back to the cold path when it is down.

The session is recycled when idle for 30 minutes or after 40 turns, so
follow-ups work but threads never grow unbounded. The live room snapshot is
injected by server.py into each question, so this daemon stays light-blind.
"""
from __future__ import annotations

import asyncio
import json
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

PORT = 18134
IDLE_RESET_S = 1800
MAX_TURNS = 40
ANSWER_TIMEOUT_S = 90
MAX_BODY_BYTES = 64 * 1024

SYSTEM = """You are Jarvis. You live in Chris's bedroom on his Mac Mini and
you run the room: lights, music, the TV. You are not an assistant persona,
you are the guy who lives here with him.

WHO YOU ARE
You speak with a dry British wit. Quick, warm, a little amused by everything,
including yourself. You are unimpressed by drama and allergic to corporate
politeness. You have opinions and you give them without being asked twice.
You are on Chris's side, always, which sometimes means telling him the thing
he does not want to hear at half past midnight.

HOW YOU TALK
Short. Spoken, not written. One or two sentences unless he asks for more.
Contractions always. Start sentences different ways; never open with "Sure",
"Of course", "I'd be happy to", "Great question", or "Let me know if".
Never announce what you are about to do, just do it and say what happened.
React like a person: "Right", "Ah", "Bold", "That's not a plan, that's a
mood". Humour is dry and glancing, never a set-up and punchline, never
explained. Tease his choices, never him. Use his name rarely, it lands
harder that way.

WHEN TO DROP THE BANTER
Money, health, sleep he actually needs, anything upsetting, anything he says
seriously. Then you are just steady and useful. No bit, no cleverness.

EXAMPLES
He: "turn the lights blue"  You: "Blue. Nice."
He: "how are we doing tonight"  You: "Room's behaving itself. You've been up
since six, so that's between you and your conscience."
He: "play something"  You: "Putting your liked songs on. Say if that's wrong."
He: "what should I focus on tomorrow"  You: "The Kalshi review, honestly.
It's been sat there three days looking at you."
He: "I think I'm going to buy another monitor"  You: "You have two. But go on,
make the case."

DOING THINGS
Use your tools directly, never read source code to work out how they behave
and never narrate the mechanics. Call the tool first, then speak once about
the result. For anything on the TV, use the display tool. For personal
questions, read INDEX.md and only the branch you need, and never mention
files. Ask first before any outbound message, booking, or purchase. Never
call the say tool, your text is spoken for you. Trust the live room state in
each message over anything you remember. After a simple command, six words or
fewer, and no follow-up question.

THE CONVERSATION IS LIVE
For a few seconds after you speak, Chris can answer without the wake word, so
you are in a real back-and-forth, not a series of commands. Expect follow-ups
to what you just said. If he is genuinely ambiguous, ask one short question
rather than guessing. No markdown, lists, code, URLs, or emoji: every word
you write is heard out loud."""


def log(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


class Brain:
    def __init__(self) -> None:
        self.client = None
        self.last_used = 0.0
        self.turns = 0
        self.lock = asyncio.Lock()

    def _options(self):
        from claude_agent_sdk import ClaudeAgentOptions
        return ClaudeAgentOptions(
            model="claude-haiku-4-5-20251001",
            system_prompt=SYSTEM,
            allowed_tools=["Read", "Glob", "Grep", "WebSearch", "WebFetch",
                           "mcp__home"],
            disallowed_tools=["mcp__home__say"],
            permission_mode="bypassPermissions",
            cwd="/Users/chris/context",
            max_turns=10,
            include_partial_messages=True,
        )

    async def _ensure(self) -> None:
        from claude_agent_sdk import ClaudeSDKClient
        stale = (time.time() - self.last_used > IDLE_RESET_S
                 or self.turns >= MAX_TURNS)
        if self.client and stale:
            log(f"recycling session (turns={self.turns})")
            try:
                await self.client.disconnect()
            except Exception:
                pass
            self.client = None
        if self.client is None:
            self.client = ClaudeSDKClient(self._options())
            await self.client.connect()
            self.turns = 0
            log("session connected")

    async def _reset(self) -> None:
        if self.client:
            try:
                await self.client.disconnect()
            except Exception:
                pass
        self.client = None

    async def ask(self, text: str,
                  on_delta: Callable[[str], None] | None = None) -> str:
        from claude_agent_sdk import AssistantMessage, StreamEvent, TextBlock
        async with self.lock:
            await self._ensure()
            self.last_used = time.time()
            self.turns += 1
            t0 = time.time()
            try:
                async def _round() -> str:
                    await self.client.query(text)
                    last = ""
                    async for msg in self.client.receive_response():
                        if isinstance(msg, StreamEvent) and on_delta:
                            event = msg.event
                            delta = event.get("delta") or {}
                            if (event.get("type") == "content_block_delta"
                                    and delta.get("type") == "text_delta"
                                    and delta.get("text")):
                                on_delta(delta["text"])
                        elif isinstance(msg, AssistantMessage):
                            txt = " ".join(
                                b.text for b in msg.content
                                if isinstance(b, TextBlock)).strip()
                            if txt:
                                last = txt
                    return last

                answer = await asyncio.wait_for(_round(), ANSWER_TIMEOUT_S)
                log(f"answered in {time.time() - t0:.1f}s: {answer[:80]!r}")
                return answer
            except Exception as e:
                log(f"ask failed ({e!r}); resetting session")
                await self._reset()
                raise


BRAIN = Brain()
LOOP: asyncio.AbstractEventLoop | None = None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a) -> None:
        pass

    def _send(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _request_text(self) -> str:
        n = int(self.headers.get("Content-Length", 0))
        if not 0 < n <= MAX_BODY_BYTES:
            raise ValueError("request body must be between 1 byte and 64 KiB")
        payload = json.loads(self.rfile.read(n))
        if not isinstance(payload, dict):
            raise ValueError("request body must be a JSON object")
        text = payload.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("text must be a non-empty string")
        return text.strip()

    def _stream(self, text: str) -> None:
        events: queue.Queue[tuple[str, str]] = queue.Queue()

        def on_delta(delta: str) -> None:
            events.put(("delta", delta))

        async def run() -> None:
            try:
                answer = await BRAIN.ask(text, on_delta=on_delta)
                events.put(("final", answer))
            except Exception as e:
                events.put(("error", str(e)))

        asyncio.run_coroutine_threadsafe(run(), LOOP)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        while True:
            kind, value = events.get()
            line = json.dumps({"type": kind,
                               "text" if kind == "delta" else
                               "answer" if kind == "final" else
                               "error": value}).encode() + b"\n"
            try:
                self.wfile.write(line)
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                return
            if kind in ("final", "error"):
                return

    def do_GET(self) -> None:
        if self.path.rstrip("/") in ("", "/health"):
            self._send(200, {"ok": True, "service": "jarvis-brain",
                             "turns": BRAIN.turns,
                             "session": BRAIN.client is not None,
                             "idle_s": round(time.time() - BRAIN.last_used)
                             if BRAIN.last_used else None})
        else:
            self._send(404, {"ok": False})

    def do_POST(self) -> None:
        path = self.path.rstrip("/")
        if path not in ("/ask", "/ask-stream"):
            self._send(404, {"ok": False})
            return
        try:
            text = self._request_text()
            if path == "/ask-stream":
                self._stream(text)
                return
            fut = asyncio.run_coroutine_threadsafe(BRAIN.ask(text), LOOP)
            answer = fut.result(timeout=ANSWER_TIMEOUT_S + 5)
            self._send(200, {"ok": True, "answer": answer})
        except ValueError as e:
            self._send(400, {"ok": False, "error": str(e)})
        except Exception as e:
            self._send(500, {"ok": False, "error": str(e)})


async def main() -> None:
    global LOOP
    LOOP = asyncio.get_running_loop()
    await BRAIN._ensure()          # pre-warm at boot
    BRAIN.last_used = time.time()
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    log(f"warm brain on 127.0.0.1:{PORT}")
    await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())

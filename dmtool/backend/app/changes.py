"""Telling open pages that the data changed, instead of them asking every second or two.

Every connection that wrote something reports it when it closes (db.get_conn, also for the tracker's
connections); the battlemap has its own WebSockets (battlemap/live.py) and reports nothing here. Pages
connect to /ws/changes (on both ports, run.py) and load again what they show when a message comes:
shared_static/live-changes.js. The message carries no data, only that something changed; changes
within DELAY seconds go out as one.
"""
import asyncio
import json

from fastapi import WebSocket, WebSocketDisconnect

from . import internal

DELAY = 0.05
SEND_TIMEOUT = 2

sockets: set[WebSocket] = set()
rev = 0
# The event loop a message is already planned in (None: none planned).
_pending = None


def mark() -> None:
    """Something was written (in the event loop, internal.py hands it over from worker threads)."""
    global _pending
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:  # no server running: nobody to tell
        return
    if _pending is loop:
        return
    _pending = loop
    loop.call_later(DELAY, lambda: loop.create_task(_flush()))


async def _flush() -> None:
    global _pending, rev
    _pending = None
    rev += 1
    await _send_all(json.dumps({"type": "changed", "rev": rev}))


async def _send_all(text: str) -> None:
    async def send(ws: WebSocket) -> None:
        try:
            await asyncio.wait_for(ws.send_text(text), SEND_TIMEOUT)
        except Exception:  # gone, or too slow: it reconnects and loads everything again
            sockets.discard(ws)
    await asyncio.gather(*(send(ws) for ws in list(sockets)))


async def socket(ws: WebSocket) -> None:
    await ws.accept()
    sockets.add(ws)
    try:
        # Right away once: a page that reconnects loads what it missed meanwhile.
        await ws.send_text(json.dumps({"type": "changed", "rev": rev}))
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        sockets.discard(ws)


internal.on_data(mark)

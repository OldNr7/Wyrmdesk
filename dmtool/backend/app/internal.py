"""Kampagnenbuch, Combat Tracker and Battlemap in one process: what follows a change.

The parts call each other's functions directly (tracker.py, combat/kb.py, battlemap/kb.py and
battlemap/tracker.py). This module only passes on that something changed, to listeners run.py wires up.

Routes written as plain `def` run in a worker thread, the listeners (an asyncio.Event, a task that
writes to WebSockets) belong to the event loop: a change reported from a thread is handed to the loop
(bind() tells which one), never run in the thread itself.
"""
import asyncio

_loop: asyncio.AbstractEventLoop | None = None


def bind(loop: asyncio.AbstractEventLoop) -> None:
    """The event loop the servers run in (run.py, at the start of the Kampagnenbuch's app)."""
    global _loop
    _loop = loop


def loop() -> asyncio.AbstractEventLoop | None:
    """The servers' event loop while they run, for a caller in a worker thread."""
    return _loop if _loop is not None and _loop.is_running() else None


def _dispatch(listeners: list, *args) -> None:
    loop = _loop
    try:
        running = asyncio.get_running_loop()
    except RuntimeError:
        running = None
    if loop is None or running is loop or not loop.is_running():
        for fn in listeners:
            fn(*args)
    else:
        for fn in listeners:
            loop.call_soon_threadsafe(fn, *args)


# Called when something in a fight changed (tracker writes, a character's HP): the battlemap's
# watcher looks again right away instead of at its next round (run.py registers it).
_listeners: list = []


def on_change(fn) -> None:
    _listeners.append(fn)


def changed() -> None:
    _dispatch(_listeners)


# Called when the campaign changes (Kampagnenbuch, tracker or battlemap): the battlemap lists its scenes.
_campaign_listeners: list = []


def on_campaign(fn) -> None:
    _campaign_listeners.append(fn)


def campaign_changed() -> None:
    _dispatch(_campaign_listeners)


# Called when a database connection wrote something (db.get_conn): changes.py tells the open pages.
_data_listeners: list = []


def on_data(fn) -> None:
    _data_listeners.append(fn)


def data_changed() -> None:
    _dispatch(_data_listeners)


# Called when a character's synced sheet or play state changed (characters.py): char_sync_flow.py
# schedules a sync of that character's campaign soon after (run.py registers it).
_character_listeners: list = []


def on_character_changed(fn) -> None:
    _character_listeners.append(fn)


def character_changed(campaign_id: int) -> None:
    _dispatch(_character_listeners, campaign_id)

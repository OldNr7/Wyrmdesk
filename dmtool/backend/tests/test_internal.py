"""Changes reported from worker threads reach the listeners in the event loop, never in the thread."""
import asyncio
import threading

from app import internal


def test_change_from_thread_runs_in_loop(monkeypatch):
    seen = []
    monkeypatch.setattr(internal, "_listeners", [lambda: seen.append(threading.current_thread())])

    async def main():
        internal.bind(asyncio.get_running_loop())
        try:
            await asyncio.to_thread(internal.changed)  # like a plain `def` route
            await asyncio.sleep(0)  # the loop runs what the thread handed over
        finally:
            internal.bind(None)

    asyncio.run(main())
    assert seen == [threading.main_thread()]


def test_change_without_loop_runs_at_once(monkeypatch):
    seen = []
    monkeypatch.setattr(internal, "_listeners", [lambda: seen.append(1)])
    internal.changed()
    assert seen == [1]


def test_loop_stays_free_during_slow_work(client):
    """Slow work in a worker thread (restore, import) blocks that thread, not the server."""
    import httpx
    from starlette.concurrency import run_in_threadpool
    from app import run

    started, release = threading.Event(), threading.Event()

    def slow():
        started.set()
        release.wait(5)

    async def main():
        transport = httpx.ASGITransport(app=run.main_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
            work = asyncio.create_task(run_in_threadpool(slow))
            await asyncio.to_thread(started.wait, 5)
            r = await ac.get("/api/campaigns")  # answered while the slow work still runs
            assert r.status_code == 200 and not work.done()
            release.set()
            await work

    asyncio.run(main())

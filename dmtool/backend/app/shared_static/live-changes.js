// Load again when the server says the data changed (WebSocket /ws/changes, see changes.py), instead of
// asking every second or two. onServerChange(load): load runs on every change, after each (re)connect
// (to catch up on what was missed), when the page becomes visible again, and every fallbackMs as a
// safety net. Runs never overlap: changes during a run lead to one more run afterwards.
function onServerChange(load, fallbackMs = 30000) {
  let busy = false;
  let again = false;
  async function run() {
    if (busy) { again = true; return; }
    busy = true;
    try {
      do {
        again = false;
        await load();
      } while (again);
    } catch { /* the next change or the safety net tries again */ }
    busy = false;
  }

  let delay = 1000;
  function connect() {
    const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/changes`);
    ws.onopen = () => { delay = 1000; };
    ws.onmessage = run;
    ws.onclose = () => {
      setTimeout(connect, delay);
      delay = Math.min(delay * 2, 15000);
    };
  }
  connect();
  setInterval(run, fallbackMs);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) run(); });
}

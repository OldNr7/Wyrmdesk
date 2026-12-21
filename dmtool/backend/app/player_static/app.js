import { createRenderer } from "/shared/markdown.js";
import { relayout as relayoutBoard, setRenderer as setBoardRenderer, showBoard } from "./board.js";
import { fitRiddle, setRenderer as setRiddleRenderer, showRiddle } from "./riddle.js";

// Players see link labels only, never which entries exist.
const render = createRenderer(null);
setBoardRenderer(render);
setRiddleRenderer(render);
const $ = (id) => document.getElementById(id);

// ?overlay=1: embedded in the battlemap beamer view. Transparent page, turned like the
// map, and the battlemap is told when a handout is up so it can blur the map.
const overlay = new URLSearchParams(location.search).has("overlay");
document.documentElement.classList.toggle("overlay", overlay);
let lastState = null;
let overlayRotation = 0;

if (overlay) {
  window.addEventListener("message", (ev) => {
    if (ev.source !== window.parent || ev.data?.type !== "rotation") return;
    overlayRotation = ev.data.rotation || 0;
    if (lastState) apply(lastState);
  });
}

function apply(state) {
  lastState = state;
  if (overlay) window.parent.postMessage({ type: "handout", shown: !!state.handout }, "*");
  const rotation = overlay ? overlayRotation : state.rotation || 0;
  document.body.classList.toggle("sideways", rotation % 180 !== 0);
  $("stage").style.transform = `translate(-50%, -50%) rotate(${rotation}deg)`;

  // The quest board and a riddle take the whole stage instead of the handout frame.
  const board = state.handout?.board || null;
  showBoard(board);
  const riddle = state.handout?.riddle || null;
  showRiddle(riddle);
  const h = board || riddle ? null : state.handout;
  $("handout").hidden = !h;
  if (!h) return;
  $("title").textContent = h.title || "";
  const img = $("image");
  img.hidden = !h.image;
  if (h.image && img.getAttribute("src") !== h.image) img.src = h.image;
  const text = $("text");
  text.hidden = !h.text;
  text.innerHTML = h.text ? render(h.text) : "";
  // The sheet comes from the DM's Kampagnenbuch (charsheet.js), as HTML.
  $("sheet-room").hidden = !h.sheet;
  if ($("sheet").dataset.html !== (h.sheet || "")) {
    $("sheet").innerHTML = h.sheet || "";
    $("sheet").dataset.html = h.sheet || "";
  }
  $("frame").classList.toggle("both", !!h.image && !!(h.text || h.sheet));
  if (h.sheet) requestAnimationFrame(fitSheet);
}

// As large as the room allows, at most twice its own size, never cut off.
function fitSheet() {
  const room = $("sheet-room");
  const sheet = $("sheet");
  sheet.style.transform = "none";
  const s = Math.min(2, room.clientWidth / sheet.offsetWidth, room.clientHeight / sheet.offsetHeight);
  sheet.style.transform = `scale(${s > 0 ? s : 1})`;
}
window.addEventListener("resize", () => {
  if (!$("sheet-room").hidden) fitSheet();
  relayoutBoard();
  fitRiddle();
});

function connect() {
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  ws.addEventListener("message", (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === "state") apply(msg.state);
  });
  ws.addEventListener("close", () => setTimeout(connect, 2000));
}

$("fs-hint").addEventListener("click", () => document.documentElement.requestFullscreen?.());
document.addEventListener("fullscreenchange", () => document.body.classList.toggle("fullscreen", !!document.fullscreenElement));
connect();

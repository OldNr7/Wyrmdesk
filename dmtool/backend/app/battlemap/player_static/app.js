import { AudioOutput } from "./audio.js";
import { embers } from "./embers.js";
import { FogMask, SightDim, SoftEdge, TiledMap, connectSocket, drawGrid, drawTemplate, drawToken, keystoneMatrix, loadImage } from "./shared/scene.js";
import { Lighting, animated } from "./shared/light.js";
import { Weather } from "./shared/weather.js";
import { compassPlace, compassSize, drawCompass } from "./shared/compass.js";

const stage = document.getElementById("stage");
const canvas = document.getElementById("view");
const ctx = canvas.getContext("2d");
const handlesEl = document.getElementById("handles");

const fog = new FogMask(() => (dirty = true));
const sightDim = new SightDim();
// On the table the fog has soft edges and a colour of its own (Tisch einrichten → Nebel), by default a dark
// grey: gentler than black with hard edges.
const FOG_COLOR = "#34363a";
const FOG_FADE = 0.3; // width of the soft edge, in grid cells
const fogSoft = new SoftEdge();
const sightSoft = new SoftEdge();
const mapTiles = new TiledMap(() => (dirty = true));
// Dynamic light of maps from Wyrmforge (scene.light), shared with the DM view's preview.
const lighting = new Lighting();
const weather = new Weather();
// Lightning (from the DM view or the Stream Deck): when the last flash started.
let flashAt = -1;
let state = null;
// Displayed view eases towards the target, so Stream Deck pans don't jump.
let view = null;
let dirty = true;

// Sound (audio.js): every beamer plays it, unless its address says ?audio=0 (a second window, a preview).
const audioHint = document.getElementById("audio-hint");
const sound = new AudioOutput({
  muted: new URLSearchParams(location.search).get("audio") === "0",
  onBlocked: (blocked) => { audioHint.hidden = !blocked; },
});

// The server's page fingerprint from the first connection. When a later connection (after an update and
// restart of the server) brings another one, this page is old code: reload it, sound and view follow the state.
let pageBuild = null;

const socket = connectSocket(
  (msg) => {
    if (msg.type === "build") {
      if (pageBuild && msg.build !== pageBuild) location.reload();
      pageBuild = msg.build;
      return;
    }
    if (msg.type === "flash") {
      flashAt = performance.now();
      return;
    }
    if (msg.type === "audio") {
      sound.apply(msg.audio);
      return;
    }
    if (msg.type === "audio-effect") {
      sound.effect(msg.effect, msg.now);
      return;
    }
    if (msg.type !== "state") return;
    state = msg.state;
    sound.apply(state.audio);
    if (state.scene) {
      fog.update(state.scene);
      if (state.scene.sight.length) sightDim.update(state.scene, state.scene.sight);
      if (state.scene.map_url) mapTiles.use(state.scene.map_url, state.scene.map_w, state.scene.map_h, mapFactor(state.scene));
      const target = { x: state.scene.view_x, y: state.scene.view_y, zoom: state.scene.view_zoom, id: state.scene.id };
      if (!view || view.id !== target.id) view = { ...target };
    } else {
      view = null;
    }
    applyKeystone();
    applyBeamerImage();
    applyTitle();
    applyTrackerStrip();
    applyHandout();
    applyLookup();
    renderHandles();
    dirty = true;
  },
  () => reportScreen(),
);

// Map resolution the beamer needs: beamer pixels per map pixel with some room to zoom in,
// rounded up to a power of two so zooming doesn't rebuild the tiles at every step.
function mapFactor(scene) {
  const need = (state.ppi / scene.grid_size) * Math.max(1, scene.view_zoom) * 1.25;
  return Math.min(1, 2 ** Math.ceil(Math.log2(need)));
}

function reportScreen() {
  socket.send({ type: "screen", w: window.innerWidth, h: window.innerHeight });
}

function resize() {
  canvas.width = window.innerWidth;
  canvas.height = window.innerHeight;
  applyKeystone();
  applyBeamerImage();
  applyTitle();
  applyTrackerStrip();
  applyHandout();
  applyLookup();
  renderHandles();
  reportScreen();
  dirty = true;
}
window.addEventListener("resize", resize);

// ---------- DM-chosen image instead of the battlemap ----------

const beamerImage = document.getElementById("beamer-image");

function applyBeamerImage() {
  const url = state && !state.blackout && !state.calibrate ? state.image_url : null;
  beamerImage.hidden = !url;
  document.body.classList.toggle("image-mode", !!url);
  if (!url) return;
  if (beamerImage.dataset.url !== url) {
    beamerImage.src = url;
    beamerImage.dataset.url = url;
  }
  beamerImage.style.width = `${window.innerWidth}px`;
  beamerImage.style.height = `${window.innerHeight}px`;
}

// ---------- Wyrmdesk title screen ----------

// From the start until a scene or beamer image is put up, and whenever the DM turns it on (button,
// Stream Deck /title). Covers map and beamer image; tracker strip and handout stay on top of it.
const titleScreen = document.getElementById("title-screen");
// The medallion's glow breathes with the embers' pictures (style.css: no CSS animation on the title screen).
const medallion = titleScreen.querySelector(".title-medallion");
const titleEmbers = embers(document.getElementById("title-embers"), (now) => {
  medallion?.style.setProperty("--glow", (0.5 - 0.5 * Math.cos((now / 4500) * 2 * Math.PI)).toFixed(3));
});

function applyTitle() {
  const on = !!(state && state.title && !state.blackout && !state.calibrate);
  titleScreen.hidden = !on;
  document.body.classList.toggle("title-mode", on);
  if (on) {
    titleScreen.style.width = `${window.innerWidth}px`;
    titleScreen.style.height = `${window.innerHeight}px`;
  }
  applyMotion();
}

// Something lies over everything (a handout, a riddle, a rules card) and blurs what is below. Moving things
// under the blur would cost the graphics card the whole blur again on every frame, and nobody sees the
// movement anyway: embers, flickering torches and weather stand still meanwhile (the CSS pauses the rest).
function covered() {
  return document.body.classList.contains("handout-shown") || document.body.classList.contains("lookup-shown");
}

function applyMotion() {
  if (titleScreen.hidden || covered()) titleEmbers.stop();
  else titleEmbers.start();
}

// ---------- tracker strip ----------

const strip = document.getElementById("tracker-strip");

// The tracker display is laid out for a landscape screen; give it the beamer height as its
// width and turn it -90°, so its top edge sits on the left beamer edge.
function applyTrackerStrip() {
  const url = state && !state.blackout && !state.calibrate ? state.tracker_strip_url : null;
  strip.hidden = !url;
  if (!url) return;
  // Only set src when it changes; reassigning would reload the frame on every state push.
  if (strip.dataset.url !== url) {
    strip.src = url;
    strip.dataset.url = url;
  }
  const h = window.innerHeight;
  strip.style.width = `${h}px`;
  strip.style.height = `${state.tracker_strip_px}px`;
  strip.style.transform = `translate(0px, ${h}px) rotate(-90deg)`;
}

// ---------- Kampagnenbuch handout ----------

// The Kampagnenbuch's handout display in overlay mode: transparent page, turned like the
// tracker strip so its top edge faces the left beamer edge. It reports whether a handout
// is up, and the map and strip blur behind it.
const HANDOUT_ROTATION = -90;
const handout = document.getElementById("handout");
let handoutUp = false;

function applyHandout() {
  const url = state && !state.blackout && !state.calibrate ? state.handout_url : null;
  handout.hidden = !url;
  document.body.classList.toggle("handout-shown", !!url && handoutUp);
  applyMotion();
  if (!url) return;
  if (handout.dataset.url !== url) {
    handout.src = url;
    handout.dataset.url = url;
  }
  handout.style.width = `${window.innerWidth}px`;
  handout.style.height = `${window.innerHeight}px`;
}

// The rotation goes out once per page load of the overlay, never in reply to its messages:
// the overlay answers every rotation with a "handout" report, so replying would ping-pong
// forever and keep the beamer browser busy and its memory churning.
handout.addEventListener("load", () => {
  handout.contentWindow?.postMessage({ type: "rotation", rotation: HANDOUT_ROTATION }, "*");
  applyHandout();
});
window.addEventListener("message", (ev) => {
  if (ev.source !== handout.contentWindow || ev.data?.type !== "handout") return;
  if (handoutUp === !!ev.data.shown) return;
  handoutUp = !!ev.data.shown;
  applyHandout();
});

// ---------- Schnellzugriff: eine Regelwerk-Karte, die der DM auf den Beamer geschickt hat ----------

const lookupOverlay = document.getElementById("lookup-overlay");
const lookupBody = document.getElementById("lookup-overlay-body");
let lookupRef = null; // {kind, id} zuletzt gerendert, um unnötige Re-Fetches zu vermeiden

function applyLookup() {
  const ref = state && !state.blackout && !state.calibrate ? state.lookup : null;
  lookupOverlay.hidden = !ref;
  document.body.classList.toggle("lookup-shown", !!ref);
  applyMotion();
  if (!ref) { lookupRef = null; return; }
  lookupOverlay.style.width = `${window.innerWidth}px`;
  lookupOverlay.style.height = `${window.innerHeight}px`;
  if (lookupRef && lookupRef.kind === ref.kind && lookupRef.id === ref.id && lookupRef.feature === ref.feature) {
    fitLookup(); // ppi, A−/A+ or the screen size may have changed
    return;
  }
  lookupRef = ref;
  lookupBody.innerHTML = "";
  const query = ref.feature ? `?feature=${encodeURIComponent(ref.feature)}` : "";
  fetch(`api/lookup/${ref.kind}/${ref.id}${query}`)
    .then((r) => { if (!r.ok) throw new Error(); return r.json(); })
    .then((entity) => {
      lookupBody.innerHTML = renderLookupEntity(ref.kind, entity);
      fitLookup();
      document.fonts.ready.then(fitLookup); // webfonts change the line breaks
    })
    .catch(() => { lookupBody.innerHTML = ""; });
}

// Size of the card on the table: 1rem of its text is LOOKUP_REM_INCH inches on the table (via the
// beamer calibration, ppi), times the DM's A−/A+ factor. The players can't scroll, so a card too
// long for the picture shrinks until it fits, but not below LOOKUP_MIN_FIT of that size; past that
// it is cut at the end. CSS zoom (not transform: scale) so the text wraps at the smaller width.
const LOOKUP_REM_INCH = 0.5;
const LOOKUP_WIDTH_REM = 46;
const LOOKUP_MIN_FIT = 0.5;
const LOOKUP_MARGIN = 0.92;

function fitLookup() {
  if (lookupOverlay.hidden || !lookupBody.firstChild || !state) return;
  const target = ((state.ppi * LOOKUP_REM_INCH) / 16) * (state.lookup_scale || 1);
  const minZoom = target * LOOKUP_MIN_FIT;
  // Turned by -90°: the card's width runs along the screen height, its height along the width.
  const across = window.innerHeight * LOOKUP_MARGIN;
  const along = window.innerWidth * LOOKUP_MARGIN;
  lookupBody.style.maxHeight = "";
  const fits = (zoom) => {
    lookupBody.style.zoom = zoom;
    lookupBody.style.width = `${Math.min(LOOKUP_WIDTH_REM * 16, across / zoom)}px`;
    return lookupBody.getBoundingClientRect().width <= along; // the card's height, after the turn
  };
  // The largest zoom that fits, by halving: a narrower card wraps into fewer columns and grows
  // taller, so shrinking by the overshoot alone can land far below what would fit.
  let zoom = target;
  if (!fits(zoom)) {
    let lo = minZoom, hi = target;
    if (fits(lo)) {
      for (let i = 0; i < 10; i++) {
        const mid = (lo + hi) / 2;
        if (fits(mid)) lo = mid; else hi = mid;
      }
    }
    zoom = lo;
    fits(zoom);
  }
  const tall = lookupBody.getBoundingClientRect().width;
  if (tall > along) lookupBody.style.maxHeight = `${along / zoom}px`;
}

// ---------- keystone ----------

const DEFAULT_CORNERS = [[0, 0], [1, 0], [1, 1], [0, 1]];

function corners() {
  return (state && state.keystone) || DEFAULT_CORNERS;
}

function applyKeystone() {
  const w = window.innerWidth;
  const h = window.innerHeight;
  const c = corners();
  const isDefault = c.every((p, i) => p[0] === DEFAULT_CORNERS[i][0] && p[1] === DEFAULT_CORNERS[i][1]);
  stage.style.transform = isDefault ? "none" : keystoneMatrix(w, h, c.map(([x, y]) => [x * w, y * h]));
}

// Corner handles only while calibrating; dragged on the beamer screen itself.
function renderHandles() {
  handlesEl.innerHTML = "";
  if (!state || !state.calibrate) return;
  const w = window.innerWidth;
  const h = window.innerHeight;
  corners().forEach((p, i) => {
    const el = document.createElement("div");
    el.className = "handle";
    el.style.left = `${p[0] * w}px`;
    el.style.top = `${p[1] * h}px`;
    el.addEventListener("pointerdown", (ev) => {
      el.setPointerCapture(ev.pointerId);
      const move = (e) => {
        const next = corners().map((q) => [...q]);
        next[i] = [Math.min(1.2, Math.max(-0.2, e.clientX / w)), Math.min(1.2, Math.max(-0.2, e.clientY / h))];
        state.keystone = next;
        el.style.left = `${next[i][0] * w}px`;
        el.style.top = `${next[i][1] * h}px`;
        applyKeystone();
      };
      const up = () => {
        el.removeEventListener("pointermove", move);
        el.removeEventListener("pointerup", up);
        socket.send({ type: "keystone", corners: corners() });
      };
      el.addEventListener("pointermove", move);
      el.addEventListener("pointerup", up);
    });
    handlesEl.appendChild(el);
  });
}

// ---------- rendering ----------

function render() {
  const w = canvas.width;
  const h = canvas.height;
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.fillStyle = "#000";
  ctx.fillRect(0, 0, w, h);
  if (!state || state.blackout) return;
  if (state.calibrate) {
    renderCalibration(w, h);
    return;
  }
  const scene = state.scene;
  if (!scene || !scene.map_url || !view) return;

  const scale = (state.ppi / scene.grid_size) * view.zoom;
  const rot = (state.rotation * Math.PI) / 180;
  ctx.translate(w / 2, h / 2);
  ctx.rotate(rot);
  ctx.scale(scale, scale);
  ctx.translate(-view.x, -view.y);

  // Part of the map on screen, so only the tiles there are drawn.
  const ex = (Math.abs(Math.cos(rot)) * w + Math.abs(Math.sin(rot)) * h) / 2 / scale;
  const ey = (Math.abs(Math.sin(rot)) * w + Math.abs(Math.cos(rot)) * h) / 2 / scale;
  mapTiles.draw(ctx, [view.x - ex, view.y - ey, view.x + ex, view.y + ey]);
  if (scene.show_grid) drawGrid(ctx, scene, 1.5 / scale, "rgba(255,255,255,0.35)");
  // Objects from Wyrmforge the DM revealed (traps): part of the ground, so under weather, light and fog.
  for (const o of scene.revealed || []) {
    const img = loadImage(o.url, () => (dirty = true));
    if (img) ctx.drawImage(img, o.x - o.w / 2, o.y - o.h / 2, o.w, o.h);
  }
  // Weather and light over the map, under the tokens: the minis stay readable. Weather under the light,
  // so at night rain and fog show where a torch shines.
  if (scene.weather) {
    weather.draw(ctx, { width: scene.map_w, height: scene.map_h, cell: scene.grid_size, weather: scene.weather,
      time: performance.now() / 1000, shelter: scene.weather.shelter });
  }
  if (scene.light) drawLight(ctx, scene, scale);
  for (const t of scene.tokens) {
    drawToken(ctx, t, scene.grid_size, { current: t.current, dead: t.dead, boss: t.boss, pxPerUnit: scale, onLoad: () => (dirty = true) });
  }
  for (const t of scene.templates || []) drawTemplate(ctx, t, scene.grid_size, 1 / scale);
  // Explored but currently unseen ground stays visible, only darker.
  const fade = scene.grid_size * FOG_FADE;
  if (scene.sight.length) sightSoft.draw(ctx, scene, sightDim, { fade, alpha: 0.55 });
  if (scene.fog_enabled) fogSoft.draw(ctx, scene, fog, { fade, color: state.fog_color || FOG_COLOR });
  if (scene.compass) renderCompass(w, h, scene);
  if (!mapTiles.tiles.length) renderMapStatus(w, h, rot);
  drawFlash(w, h);
}

// The compass in its corner of the screen, beside the tracker strip; N turns with the table rotation.
function renderCompass(w, h, scene) {
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  const { r, margin } = compassSize(state.ppi, w, h);
  const left = state.tracker_strip_url ? state.tracker_strip_px * (w / window.innerWidth) : 0;
  const [x, y] = compassPlace(state.compass_corner, w, h, r, margin, left);
  drawCompass(ctx, x, y, r, state.rotation + scene.north, COMPASS_LABELS());
}

const COMPASS_LABELS = () => [tc("Himmelsrichtung", "N"), tc("Himmelsrichtung", "O"), tc("Himmelsrichtung", "S"), tc("Himmelsrichtung", "W")];

// Lightning: two quick flashes, then fading out, over the whole picture.
const FLASH_MS = 900;
function drawFlash(w, h) {
  if (flashAt < 0) return;
  const t = (performance.now() - flashAt) / FLASH_MS;
  if (t >= 1) { flashAt = -1; return; }
  const a = t < 0.08 ? 0.85 : t < 0.16 ? 0.15 : t < 0.26 ? 0.7 : 0.7 * (1 - (t - 0.26) / 0.74);
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.fillStyle = `rgba(235,242,255,${Math.max(0, a)})`;
  ctx.fillRect(0, 0, w, h);
}

function drawLight(c, scene, scale) {
  const l = scene.light;
  lighting.draw(c, {
    width: scene.map_w, height: scene.map_h, walls: l.walls, lights: l.lights, feetPx: scene.grid_size / 5,
    darkness: l.darkness, indoorDarkness: l.indoorDarkness, tint: l.tint, areas: l.areas, viewers: l.viewers,
      casters: l.casters, castersKey: l.castersKey,
    time: performance.now() / 1000, blurPx: scene.grid_size * 0.08 * scale,
  });
}

// Instead of a black screen while a big map loads, or when it failed.
function renderMapStatus(w, h, rot) {
  const text = {
    loading: t("Karte lädt … {n} %", { n: Math.round(mapTiles.progress * 100) }),
    decoding: t("Karte wird aufbereitet …"),
    error: t("Karte konnte nicht geladen werden, neuer Versuch folgt …"),
  }[mapTiles.status];
  if (!text) return;
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.translate(w / 2, h / 2);
  ctx.rotate(rot);
  ctx.font = "20px 'Segoe UI', system-ui, sans-serif";
  ctx.textAlign = "center";
  ctx.fillStyle = mapTiles.status === "error" ? "#c0392b" : "#777";
  ctx.fillText(text, 0, 0);
}

// One-inch grid plus a 10 cm square: measure it on the table and adjust ppi in the DM view.
function renderCalibration(w, h) {
  const ppi = state.ppi;
  ctx.strokeStyle = "rgba(255,255,255,0.35)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  for (let x = (w / 2) % ppi; x < w; x += ppi) { ctx.moveTo(x, 0); ctx.lineTo(x, h); }
  for (let y = (h / 2) % ppi; y < h; y += ppi) { ctx.moveTo(0, y); ctx.lineTo(w, y); }
  ctx.stroke();

  const s = (ppi * 10) / 2.54;
  ctx.strokeStyle = "#e8c15a";
  ctx.lineWidth = 3;
  ctx.strokeRect(w / 2 - s / 2, h / 2 - s / 2, s, s);
  ctx.fillStyle = "#e8c15a";
  ctx.font = "bold 22px 'Segoe UI', system-ui, sans-serif";
  ctx.textAlign = "center";
  ctx.fillText("10 × 10 cm", w / 2, h / 2 + 8);
  ctx.font = "16px 'Segoe UI', system-ui, sans-serif";
  ctx.fillText("Rasterfelder = 1 Zoll (2,54 cm)", w / 2, h / 2 + s / 2 + 28);
  ctx.fillText(t("Ecken ziehen für Trapezkorrektur"), w / 2, h / 2 + s / 2 + 52);

  // Arrow pointing to the top of the map as it will be rotated on the table.
  ctx.save();
  ctx.translate(w / 2, h / 2 - s / 2 - 50);
  ctx.rotate((state.rotation * Math.PI) / 180);
  ctx.beginPath();
  ctx.moveTo(0, -24);
  ctx.lineTo(16, 8);
  ctx.lineTo(-16, 8);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}

const ANIMATED_MS = 1000 / 30 - 2; // a little under, so a 60 Hz screen reliably gets every second frame
let lastAnimated = 0;

function frame() {
  if (view && state && state.scene) {
    const s = state.scene;
    const k = 0.18;
    const dx = s.view_x - view.x;
    const dy = s.view_y - view.y;
    const dz = s.view_zoom - view.zoom;
    if (Math.abs(dx) > 0.5 || Math.abs(dy) > 0.5 || Math.abs(dz) > 0.001) {
      view.x += dx * k;
      view.y += dy * k;
      view.zoom += dz * k;
      dirty = true;
    } else if (dx || dy || dz) {
      view.x = s.view_x;
      view.y = s.view_y;
      view.zoom = s.view_zoom;
      dirty = true;
    }
  }
  // Flickering torches and weather need a new picture all the time, but 30 a second are plenty for them (half
  // the work of the screen's 60); a pan or zoom still glides at full rate. Under a blur they stand still, and
  // under the title screen, which hides the map.
  const sc = state && state.scene;
  if (sc && !document.hidden && !covered() && titleScreen.hidden && ((sc.light && animated(sc.light.lights)) || sc.weather || flashAt >= 0)) {
    const now = performance.now();
    if (now - lastAnimated >= ANIMATED_MS) {
      lastAnimated = now;
      dirty = true;
    }
  }
  if (dirty) {
    dirty = false;
    render();
  }
  lastFrame = performance.now();
  requestAnimationFrame(frame);
}

// Safety nets for an unattended display: redraw now and then (a browser can drop the canvas
// contents under memory pressure), and render without animation frames when the browser
// pauses them because it thinks the window is covered.
let lastFrame = 0;
canvas.addEventListener("contextrestored", () => (dirty = true));
document.addEventListener("visibilitychange", () => (dirty = true));
setInterval(() => {
  if (performance.now() - lastFrame > 1000) render();
  else dirty = true;
}, 5000);

// ---------- fullscreen and cursor ----------

// The browser plays sound only after a click on the page; the click for fullscreen is enough.
document.body.addEventListener("click", () => sound.unlock());
document.body.addEventListener("click", (ev) => {
  if (ev.target.classList.contains("handle")) return;
  if (!document.fullscreenElement) document.documentElement.requestFullscreen().catch(() => {});
});
document.addEventListener("fullscreenchange", () => {
  document.body.classList.toggle("fullscreen", !!document.fullscreenElement);
});

let idleTimer;
document.addEventListener("pointermove", () => {
  document.body.classList.remove("idle");
  clearTimeout(idleTimer);
  idleTimer = setTimeout(() => document.body.classList.add("idle"), 2500);
});

resize();
requestAnimationFrame(frame);

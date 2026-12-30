import { FogMask, SightDim, connectSocket, drawGrid, drawMap, drawTemplate, drawToken, feetToPx, loadImage, templatePath } from "./shared/scene.js";
import { Lighting, animated } from "./shared/light.js";
import { Weather } from "./shared/weather.js";
import { MAX_VOLUME } from "./shared/sound.js";
import { compassPlace, compassSize, drawCompass } from "./shared/compass.js";

const $ = (id) => document.getElementById(id);
window.escapeHtml ??= (s) => String(s ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
const canvas = $("map");
const ctx = canvas.getContext("2d");

// ---------- state ----------

let settings = null;
let scenes = [];
let beamerImages = [];
let scene = null; // scene being edited (not necessarily the one on the beamer)
let trackerState = { configured: false, ok: false, combatants: [] };
let selectedTokenId = null;
let tool = "select";

// DM camera: map point at screen centre and screen px per map px.
const cam = { x: 0, y: 0, scale: 1 };
const fog = new FogMask(() => (dirty = true));
// Fog ops pile up (every step of a vision token adds one) and travel with every scene update.
// Past FOG_COMPACT_AT this view flattens all but the newest FOG_KEEP into an image on the server;
// those few stay undoable.
const FOG_COMPACT_AT = 120;
const FOG_KEEP = 20;
let fogCompacting = false;
const sightDim = new SightDim();
let dirty = true;
let showWalls = false;
try { showWalls = localStorage.getItem("battlemap.showWalls") === "1"; } catch {}
// Light of maps from Wyrmforge: preview as on the beamer (per browser).
const lighting = new Lighting();
let lightPreview = false;
try { lightPreview = localStorage.getItem("battlemap.lightPreview") === "1"; } catch {}
const weather = new Weather();
let weatherPreview = false;
try { weatherPreview = localStorage.getItem("battlemap.weatherPreview") === "1"; } catch {}

// In-progress gesture (drag, brush stroke, polygon).
let gesture = null;
let poly = null; // { points, mode: "reveal" | "area" }
let hover = null;

const DEFAULT_SCREEN = { w: 1920, h: 1080 };

// ---------- api ----------

async function api(method, url, body, raw = false) {
  // Guards against the swapped argument order used by library.js/combat's api(path, method, body):
  // a call copied from there would otherwise send a request with the URL as its HTTP method.
  if (!/^(GET|POST|PUT|PATCH|DELETE)$/.test(method)) {
    throw new Error(`api(): "${method}" ist keine HTTP-Methode – Reihenfolge ist api(method, url, body, raw)`);
  }
  const opts = { method, headers: {} };
  if (body !== undefined) {
    if (raw) {
      opts.body = body;
    } else {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
  }
  const resp = await fetch(url, opts);
  if (!resp.ok) {
    const text = await resp.text();
    let detail = text;
    try { detail = JSON.parse(text).detail; } catch {}
    alert(`Fehler: ${detail}`);
    throw new Error(detail);
  }
  return resp.json();
}

// ---------- live updates ----------

connectSocket((msg) => {
  if (msg.type === "settings") {
    settings = msg.settings;
    renderSettings();
    renderAudioScene();
  } else if (msg.type === "scenes") {
    scenes = msg.scenes;
    renderSceneList();
    loadCampaigns();  // another campaign may have been chosen elsewhere (Kampagnenbuch, tracker)
    if (!scene) {
      // Start on the scene this window was on when it left the map (per session, see nav.js),
      // otherwise on the one the beamer shows, so the DM sees what the table sees.
      const last = lastView && scenes.some((x) => x.id === lastView.scene) ? lastView.scene : null;
      const id = last || (settings && settings.active_scene_id) || (scenes[0] && scenes[0].id);
      if (id) openScene(id);
    }
  } else if (msg.type === "scene") {
    if (scene && msg.scene.id === scene.id) setScene(msg.scene, false);
  } else if (msg.type === "beamer-images") {
    beamerImages = msg.images;
    renderBeamerImages();
  } else if (msg.type === "audio-files") {
    audioFiles = msg.files;
    renderAudio();
    renderAreas();
  } else if (msg.type === "audio") {
    audioState = msg.audio;
    renderAudio();
  } else if (msg.type === "audio-effect") {
    flashAudio(msg.effect.audio_id);
  } else if (msg.type === "tracker") {
    if (msg.tracker.encounter_id !== trackerState.encounter_id || !fightMood) setTimeout(loadFightAudio);
    trackerState = msg.tracker;
    renderTracker();
    renderTokens();
    renderSettings();
  }
  dirty = true;
});

async function compactFog() {
  if (fogCompacting || !scene || scene.fog_ops.length <= FOG_COMPACT_AT || fog.waiting) return;
  fogCompacting = true;
  const s = scene;
  const count = s.fog_ops.length - FOG_KEEP;
  try {
    const png = await fog.flatten(count);
    const base = s.fog_base_url ? s.fog_base_url.split("/").pop() : "";
    // A 409 means the fog changed meanwhile (or another DM view was faster): the next update retries.
    await fetch(`api/scenes/${s.id}/fog/compact?count=${count}&base=${encodeURIComponent(base)}`,
      { method: "POST", body: png });
  } catch (err) {
    console.error("Fog konnte nicht zusammengefasst werden:", err);
  } finally {
    fogCompacting = false;
  }
}

// Scene and view of the map when this window last left it, restored once on the way back.
const VIEW_KEY = "map.view";
let lastView = null;
try { lastView = JSON.parse(sessionStorage.getItem(VIEW_KEY) || "null"); } catch { /* private mode */ }
window.addEventListener("pagehide", () => {
  if (!scene || !(cam.scale > 0)) return;
  try {
    sessionStorage.setItem(VIEW_KEY, JSON.stringify({ scene: scene.id, cam: { x: cam.x, y: cam.y, scale: cam.scale } }));
  } catch { /* private mode */ }
});

async function openScene(id) {
  const s = await api("GET", `api/scenes/${id}`);
  setScene(s, true);
}

function setScene(s, fit) {
  const previous = scene;
  scene = s;
  fog.update(scene);
  compactFog();
  if (sightActive()) sightDim.update(scene, scene.vision_polys.map((p) => p.points));
  // A view kept while the window had no size (hidden, minimised) has zoom 0: fit the map instead.
  const kept = lastView && lastView.scene === s.id && !previous && lastView.cam.scale > 0 ? lastView.cam : null;
  if (kept) Object.assign(cam, kept);
  else if (fit || !previous || previous.id !== s.id || previous.map_url !== s.map_url) fitCamera();
  lastView = null;
  if (selectedTokenId && !scene.tokens.some((t) => t.id === selectedTokenId)) selectedTokenId = null;
  if (selectedTemplateId && !scene.templates.some((t) => t.id === selectedTemplateId)) selectedTemplateId = null;
  document.body.classList.toggle("no-scene", !scene);
  renderSceneList();
  renderSceneFields();
  renderAreas();
  syncNotes();
  renderTokens();
  renderTemplateEditor();
  renderSettings();
  renderAudioScene();
  dirty = true;
}

// ---------- coordinates ----------

function resize() {
  const rect = canvas.getBoundingClientRect();
  canvas.width = Math.round(rect.width * devicePixelRatio);
  canvas.height = Math.round(rect.height * devicePixelRatio);
  // Resizing clears the canvas; redraw right away so opening a panel doesn't flash an empty map.
  render();
}
new ResizeObserver(resize).observe(canvas);

function fitCamera() {
  if (!scene || !scene.map_w) return;
  const rect = canvas.getBoundingClientRect();
  cam.scale = Math.min(rect.width / scene.map_w, rect.height / scene.map_h) * 0.95;
  cam.x = scene.map_w / 2;
  cam.y = scene.map_h / 2;
}

function toMap(ev) {
  const rect = canvas.getBoundingClientRect();
  return [
    cam.x + (ev.clientX - rect.left - rect.width / 2) / cam.scale,
    cam.y + (ev.clientY - rect.top - rect.height / 2) / cam.scale,
  ];
}

function snapToGrid(x, y, size) {
  const g = scene.grid_size;
  // Odd-sized creatures sit in a cell centre, even-sized ones on a grid intersection.
  const off = size % 2 === 1 || size < 1 ? 0.5 : 0;
  const sx = scene.grid_ox + (Math.round((x - scene.grid_ox) / g - off) + off) * g;
  const sy = scene.grid_oy + (Math.round((y - scene.grid_oy) / g - off) + off) * g;
  return [sx, sy];
}

// Beamer footprint on the map: the player screen, scaled to 1 inch per cell, rotated for the table.
function beamerFrame() {
  if (!scene || !settings) return null;
  const screen = settings.player_screen || DEFAULT_SCREEN;
  const scale = (settings.ppi / scene.grid_size) * scene.view_zoom;
  const rot = (-settings.rotation * Math.PI) / 180;
  const cos = Math.cos(rot);
  const sin = Math.sin(rot);
  const hw = screen.w / 2 / scale;
  const hh = screen.h / 2 / scale;
  const toMapPt = ([x, y]) => [scene.view_x + x * cos - y * sin, scene.view_y + x * sin + y * cos];
  const pts = [[-hw, -hh], [hw, -hh], [hw, hh], [-hw, hh]].map(toMapPt);
  // Part of the beamer image covered by the tracker strip along its left edge.
  let strip = null;
  if (settings.tracker_strip && trackerState.display_url) {
    const sw = Math.min(settings.tracker_strip_px / scale, hw * 2);
    strip = [[-hw, -hh], [-hw + sw, -hh], [-hw + sw, hh], [-hw, hh]].map(toMapPt);
  }
  return { pts, strip, hw, hh, cos, sin, scale, screen, toMapPt };
}

// The compass as the beamer shows it, in the same corner of the beamer frame (map coordinates).
function drawFrameCompass() {
  const f = beamerFrame();
  if (!f) return;
  const { w, h } = f.screen;
  const { r, margin } = compassSize(settings.ppi, w, h);
  const left = settings.tracker_strip && trackerState.display_url ? settings.tracker_strip_px : 0;
  const [x, y] = compassPlace(settings.compass_corner, w, h, r, margin, left);
  const [mx, my] = f.toMapPt([(x - w / 2) / f.scale, (y - h / 2) / f.scale]);
  const labels = [tc("Himmelsrichtung", "N"), tc("Himmelsrichtung", "O"), tc("Himmelsrichtung", "S"), tc("Himmelsrichtung", "W")];
  drawCompass(ctx, mx, my, r / f.scale, scene.north, labels);
}

function insideFrame(p) {
  const f = beamerFrame();
  if (!f) return false;
  const dx = p[0] - scene.view_x;
  const dy = p[1] - scene.view_y;
  // Undo the frame rotation.
  const x = dx * f.cos + dy * f.sin;
  const y = -dx * f.sin + dy * f.cos;
  return Math.abs(x) <= f.hw && Math.abs(y) <= f.hh;
}

function tokenAt(p) {
  if (!scene) return null;
  for (let i = scene.tokens.length - 1; i >= 0; i--) {
    const t = scene.tokens[i];
    if (Math.hypot(p[0] - t.x, p[1] - t.y) <= (t.size * scene.grid_size) / 2) return t;
  }
  return null;
}

// ---------- rendering ----------

// A monster of another encounter than the tracker's: set up for later, off the beamer (links.py).
const isPrepared = (t) => t.encounter_id != null && t.encounter_id !== trackerState.encounter_id;

function encounterName(id) {
  for (const camp of trackerEncounters || []) {
    const e = camp.encounters.find((e) => e.id === id);
    if (e) return e.name;
  }
  return `Encounter ${id}`;
}

function trackerStatus(t) {
  if (isPrepared(t)) return { prepared: true };
  if (t.combatant_id == null) return {};
  const c = trackerState.combatants.find((c) => c.id === t.combatant_id);
  if (!c) return {};
  return { current: c.id === trackerState.current_combatant_id, dead: c.current_hp <= 0, hidden: !!c.is_hidden, boss: !!c.is_boss, c };
}

function render() {
  const w = canvas.width;
  const h = canvas.height;
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, w, h);
  if (!scene || !scene.map_url) return;

  const s = cam.scale * devicePixelRatio;
  ctx.translate(w / 2, h / 2);
  ctx.scale(s, s);
  ctx.translate(-cam.x, -cam.y);
  const px = 1 / s; // one screen pixel in map units

  drawMap(ctx, scene, () => (dirty = true));
  drawGrid(ctx, scene, px, scene.show_grid ? "rgba(255,255,255,0.45)" : "rgba(255,255,255,0.18)");
  // Hidden objects' pictures: faint while hidden (only you see them), full once revealed.
  for (const o of scene.hidden_objects || []) {
    const img = o.image ? loadImage(`/maps/${o.image}`, () => (dirty = true)) : null;
    if (!img) continue;
    ctx.save();
    ctx.globalAlpha = o.revealed ? 1 : 0.4;
    ctx.drawImage(img, o.x - o.iw / 2, o.y - o.ih / 2, o.iw, o.ih);
    ctx.restore();
  }
  if (scene.weather_live && weatherPreview) {
    weather.draw(ctx, { width: scene.map_w, height: scene.map_h, cell: scene.grid_size, weather: scene.weather_live,
      time: performance.now() / 1000, shelter: scene.weather_live.shelter });
  }
  if (scene.light && lightPreview) {
    const l = scene.light;
    lighting.draw(ctx, {
      width: scene.map_w, height: scene.map_h, walls: l.walls, lights: l.lights, feetPx: scene.grid_size / 5,
      darkness: l.darkness, indoorDarkness: l.indoorDarkness, tint: l.tint, areas: l.areas, viewers: l.viewers,
      casters: l.casters, castersKey: l.castersKey,
      time: performance.now() / 1000, blurPx: scene.grid_size * 0.08 * s,
    });
  }

  for (const t of scene.tokens) {
    const st = trackerStatus(t);
    drawToken(ctx, t, scene.grid_size, {
      current: st.current, dead: st.dead, boss: st.boss, selected: t.id === selectedTokenId,
      ghost: !t.on_player || st.hidden || st.prepared, prepared: st.prepared,
      label: t.name, pxPerUnit: s, onLoad: () => (dirty = true),
    });
  }

  if (sightActive()) sightDim.draw(ctx, scene, 0.25);
  if (scene.fog_enabled) fog.draw(ctx, scene, 0.5);
  if (scene.compass) drawFrameCompass();
  if (wallsVisible()) drawWalls(px);
  if (lightsVisible()) drawLightMarks(px);
  // Spell areas above the fog, so the DM can always grab them; faint when kept off the beamer.
  for (const t of scene.templates) {
    ctx.save();
    if (t.on_player === false) ctx.globalAlpha = 0.45;
    drawTemplate(ctx, t, scene.grid_size, px);
    ctx.restore();
  }
  // Spell names, so lasting effects (Fog Cloud, Spike Growth) stay identifiable.
  for (const t of scene.templates) {
    if (t.label && t.id !== selectedTemplateId) label(t.label, ...templateLabelPoint(t), px, "#ff6b6b");
  }
  drawTurnNumbers();
  drawSightBadges();
  drawHiddenObjects(px);
  drawLinks(px);

  // Areas with their Stream Deck numbers.
  scene.areas.forEach((a, i) => {
    ctx.beginPath();
    a.points.forEach(([x, y], j) => (j ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
    ctx.closePath();
    ctx.lineWidth = 2 * px;
    ctx.setLineDash([6 * px, 4 * px]);
    ctx.strokeStyle = "#8e44ad";
    ctx.stroke();
    ctx.setLineDash([]);
    const cx = a.points.reduce((sum, p) => sum + p[0], 0) / a.points.length;
    const cy = a.points.reduce((sum, p) => sum + p[1], 0) / a.points.length;
    label(`${i + 1}`, cx, cy, px, "#8e44ad");
  });

  // Beamer frame with an arrow towards the top of the beamer image.
  const f = beamerFrame();
  if (f && f.strip) {
    ctx.beginPath();
    f.strip.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
    ctx.closePath();
    ctx.fillStyle = "rgba(18,14,10,0.6)";
    ctx.fill();
    const cx = f.strip.reduce((sum, p) => sum + p[0], 0) / 4;
    const cy = f.strip.reduce((sum, p) => sum + p[1], 0) / 4;
    label("Tracker", cx, cy, px, "#a8977a");
  }
  if (f) {
    ctx.beginPath();
    f.pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
    ctx.closePath();
    ctx.lineWidth = 3 * px;
    ctx.strokeStyle = settings.active_scene_id === scene.id ? "#e8c15a" : "rgba(232,193,90,0.35)";
    ctx.stroke();
    const mx = (f.pts[0][0] + f.pts[1][0]) / 2;
    const my = (f.pts[0][1] + f.pts[1][1]) / 2;
    label("Beamer ▲", mx, my, px, ctx.strokeStyle);
  }

  drawGesturePreview(px);
}

// ---------- walls and sight ----------

const WALL_TOOLS = ["wall", "door", "wall-erase"];

function sightActive() {
  return !!(scene && scene.vision_enabled && scene.vision_polys.length);
}

function wallsVisible() {
  return showWalls || WALL_TOOLS.includes(tool);
}

function drawWalls(px) {
  ctx.save();
  ctx.lineCap = "round";
  ctx.lineWidth = 3 * px;
  ctx.strokeStyle = "#e67e22";
  ctx.beginPath();
  for (const w of scene.walls) {
    if (w.kind !== "wall") continue;
    ctx.moveTo(w.a[0], w.a[1]);
    ctx.lineTo(w.b[0], w.b[1]);
  }
  ctx.stroke();
  // Windows (from Wyrmforge): sight and light pass, only walking is stopped.
  ctx.beginPath();
  for (const w of scene.walls) {
    if (w.kind !== "window") continue;
    ctx.moveTo(w.a[0], w.a[1]);
    ctx.lineTo(w.b[0], w.b[1]);
  }
  ctx.setLineDash([4 * px, 4 * px]);
  ctx.strokeStyle = "#a5f3fc";
  ctx.stroke();
  ctx.setLineDash([]);
  // One-sided walls (cliff edges): short ticks on the side they block from.
  ctx.lineWidth = 2 * px;
  ctx.strokeStyle = "#e67e22";
  ctx.beginPath();
  for (const w of scene.walls) {
    if (!w.side) continue;
    const dx = w.b[0] - w.a[0], dy = w.b[1] - w.a[1];
    const len = Math.hypot(dx, dy) || 1;
    // Side 1 blocks from where cross(b - a, p - a) > 0, i.e. towards (-dy, dx), as in Wyrmforge.
    const nx = (-dy / len) * w.side * 8 * px, ny = (dx / len) * w.side * 8 * px;
    const n = Math.max(1, Math.floor(len / (24 * px)));
    for (let i = 0; i < n; i++) {
      const f = (i + 0.5) / n;
      const x = w.a[0] + dx * f, y = w.a[1] + dy * f;
      ctx.moveTo(x, y);
      ctx.lineTo(x + nx, y + ny);
    }
  }
  ctx.stroke();
  for (const w of scene.walls) {
    if (w.kind !== "door" && w.kind !== "secret") continue;
    // Secret doors look like wall to the players; here purple, to find them.
    const closed = w.kind === "secret" ? "#8e44ad" : "#3498db";
    ctx.beginPath();
    ctx.moveTo(w.a[0], w.a[1]);
    ctx.lineTo(w.b[0], w.b[1]);
    ctx.lineWidth = 5 * px;
    ctx.setLineDash(w.open ? [6 * px, 6 * px] : []);
    ctx.strokeStyle = w.open ? "#27ae60" : closed;
    ctx.stroke();
    ctx.setLineDash([]);
    // Handle in the middle: click it with the select tool to open or close.
    const [mx, my] = doorCenter(w);
    ctx.fillStyle = w.open ? "#27ae60" : closed;
    ctx.fillRect(mx - 6 * px, my - 6 * px, 12 * px, 12 * px);
    ctx.strokeStyle = "#fff";
    ctx.lineWidth = 1.5 * px;
    ctx.strokeRect(mx - 6 * px, my - 6 * px, 12 * px, 12 * px);
  }
  ctx.restore();
}

// DM view only: a small eye at the lower left of each player token that has sight switched on,
// across from the turn number, so it is clear where the line of sight comes from.
function drawSightBadges() {
  const br = (TURN_BADGE_CELLS * scene.grid_size) / 2;
  for (const t of scene.tokens) {
    if (!t.vision) continue;
    const r = (t.size * scene.grid_size) / 2;
    const x = t.x - r * 0.71;
    const y = t.y + r * 0.71;
    ctx.save();
    ctx.beginPath();
    ctx.arc(x, y, br, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(142,68,173,0.95)";
    ctx.fill();
    ctx.lineWidth = br * 0.15;
    ctx.strokeStyle = "#fff";
    ctx.stroke();
    ctx.font = `${br * 1.2}px "Segoe UI Emoji", system-ui, sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("👁", x, y + br * 0.05);
    ctx.restore();
  }
}

// ---------- lights (maps from Wyrmforge) ----------

// Only with dynamic light: a map with the light baked into its picture has nothing to switch.
function lightsVisible() {
  return !!(scene && scene.light && scene.lights.length && (lightPreview || wallsVisible()));
}

// A dot per light: its colour when burning, grey when out; click it with "Auswahl" to switch.
function drawLightMarks(px) {
  ctx.save();
  for (const l of scene.lights) {
    ctx.beginPath();
    ctx.arc(l.x, l.y, 7 * px, 0, Math.PI * 2);
    ctx.fillStyle = l.on === false ? "#555" : l.color || "#ffb35c";
    ctx.fill();
    ctx.lineWidth = 2 * px;
    ctx.strokeStyle = "#000";
    ctx.stroke();
    if (l.on === false) {
      ctx.beginPath();
      ctx.moveTo(l.x - 5 * px, l.y - 5 * px);
      ctx.lineTo(l.x + 5 * px, l.y + 5 * px);
      ctx.strokeStyle = "#ddd";
      ctx.stroke();
    }
  }
  ctx.restore();
}

function lightAt(p) {
  if (!lightsVisible()) return null;
  const tol = 10 / cam.scale;
  return scene.lights.find((l) => Math.hypot(p[0] - l.x, p[1] - l.y) <= tol) || null;
}

// ---------- hidden objects (maps from Wyrmforge) ----------

// Traps and the like, left out of the map picture: for the DM a dashed outline with a crossed-out eye
// and the name, above the fog; green with an open eye once revealed. Click the eye with "Auswahl" to
// reveal or hide it. The beamer only gets the revealed ones' pictures (live.player_payload).
// Where the eye sits: at the object's top left corner (turned with it), never right on its centre,
// where a lantern's light dot is.
function hiddenEye(o) {
  const rad = ((o.rotation || 0) * Math.PI) / 180;
  let dx = (-o.w / 2) * Math.cos(rad) + (o.h / 2) * Math.sin(rad);
  let dy = (-o.w / 2) * Math.sin(rad) - (o.h / 2) * Math.cos(rad);
  const d = Math.hypot(dx, dy) || 1;
  const min = 26 / cam.scale;
  if (d < min) { dx = (dx / d) * min; dy = (dy / d) * min; }
  return [o.x + dx, o.y + dy];
}

function drawHiddenObjects(px) {
  if (!scene.hidden_objects || !scene.hidden_objects.length) return;
  ctx.save();
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  for (const o of scene.hidden_objects) {
    ctx.save();
    ctx.translate(o.x, o.y);
    ctx.rotate(((o.rotation || 0) * Math.PI) / 180);
    const color = o.revealed ? "39,174,96" : "224,112,95";
    ctx.setLineDash([6 * px, 4 * px]);
    ctx.lineWidth = 2 * px;
    ctx.strokeStyle = `rgba(${color},0.9)`;
    ctx.fillStyle = `rgba(${color},${o.revealed ? 0 : 0.12})`;
    ctx.fillRect(-o.w / 2, -o.h / 2, o.w, o.h);
    ctx.strokeRect(-o.w / 2, -o.h / 2, o.w, o.h);
    ctx.restore();
    // Crossed-out eye in a dark disc.
    const [x, y] = hiddenEye(o);
    const r = 10 * px, ex = 6.5 * px, ey = 3.5 * px;
    ctx.setLineDash([]);
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(13,10,8,0.85)";
    ctx.fill();
    ctx.lineWidth = 1.5 * px;
    ctx.strokeStyle = o.revealed ? "#27ae60" : "#e0705f";
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(x - ex, y);
    ctx.quadraticCurveTo(x, y - ey * 2, x + ex, y);
    ctx.quadraticCurveTo(x, y + ey * 2, x - ex, y);
    ctx.moveTo(x + 2 * px, y);
    ctx.arc(x, y, 2 * px, 0, Math.PI * 2);
    if (!o.revealed) {
      ctx.moveTo(x - ex, y + ex);
      ctx.lineTo(x + ex, y - ex);
    }
    ctx.strokeStyle = "#f5efe4";
    ctx.stroke();
    if (o.name) {
      ctx.font = `600 ${11 * px}px system-ui, sans-serif`;
      const tw = ctx.measureText(o.name).width + 8 * px;
      ctx.fillStyle = "rgba(13,10,8,0.75)";
      ctx.fillRect(x - tw / 2, y + r + 2 * px, tw, 15 * px);
      ctx.fillStyle = o.revealed ? "#9be0b4" : "#f3a39a";
      ctx.fillText(o.name, x, y + r + 10 * px);
    }
  }
  ctx.restore();
}

function hiddenAt(p) {
  if (!scene || !scene.hidden_objects || tool !== "select") return null;
  const tol = 12 / cam.scale;
  return scene.hidden_objects.find((o) => { const [x, y] = hiddenEye(o); return Math.hypot(p[0] - x, p[1] - y) <= tol; }) || null;
}

async function toggleHidden(o) {
  if (!o.image) {
    alert(t("Für dieses Objekt fehlt das Bild. Die Karte in Wyrmforge neu exportieren und importieren."));
    return;
  }
  const q = o.revealed ? t("„{name}“ wieder vor den Spielern verbergen?", { name: o.name || "?" })
    : t("„{name}“ für die Spieler aufdecken?", { name: o.name || "?" });
  if (confirm(q)) await api("POST", `api/scenes/${scene.id}/hidden/${o.id}/toggle`);
}

// ---------- stairs between floors (maps from Wyrmforge) ----------

const LINK_KINDS = { stairs: t("Treppe"), ladder: t("Leiter"), trapdoor: t("Falltür"), other: t("Durchgang") };

function floorIndexOf(id) {
  const s = scenes.find((x) => x.id === id);
  return s ? s.floor_index ?? 0 : 0;
}

// A badge per stair: arrow up or down and where it leads; click it with "Auswahl" to go there.
function drawLinks(px) {
  if (!scene.links || !scene.links.length || tool !== "select") return;
  const here = scene.floor_index ?? 0;
  ctx.save();
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  for (const l of scene.links) {
    const up = floorIndexOf(l.to_scene) > here;
    const r = 11 * px;
    ctx.beginPath();
    ctx.arc(l.x, l.y, r, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(13,10,8,0.85)";
    ctx.fill();
    ctx.lineWidth = 2 * px;
    ctx.strokeStyle = l.to_scene == null ? "#777" : "#8fd6ff";
    ctx.stroke();
    ctx.font = `700 ${15 * px}px system-ui, sans-serif`;
    ctx.fillStyle = "#8fd6ff";
    ctx.fillText(up ? "↑" : "↓", l.x, l.y + px);
    const text = `${LINK_KINDS[l.kind] || LINK_KINDS.other} → ${l.to_name || "?"}`;
    ctx.font = `600 ${12 * px}px system-ui, sans-serif`;
    const tw = ctx.measureText(text).width + 8 * px;
    ctx.fillStyle = "rgba(13,10,8,0.75)";
    ctx.fillRect(l.x - tw / 2, l.y + r + 2 * px, tw, 17 * px);
    ctx.fillStyle = "#cfeaff";
    ctx.fillText(text, l.x, l.y + r + 11 * px);
  }
  ctx.restore();
}

function linkAt(p) {
  if (!scene || !scene.links || tool !== "select") return null;
  const tol = 12 / cam.scale;
  return scene.links.find((l) => Math.hypot(p[0] - l.x, p[1] - l.y) <= tol) || null;
}

// Tokens at the stair go to the other floor; the DM view (and the beamer, if it shows this floor) follow.
async function goLink(l) {
  if (l.to_scene == null) { alert(t("Das Stockwerk, zu dem dieser Übergang führt, gibt es nicht mehr.")); return; }
  const reach = 1.5 * scene.grid_size;
  const n = scene.tokens.filter((tk) => Math.hypot(tk.x - l.x, tk.y - l.y) <= reach).length;
  const what = `${LINK_KINDS[l.kind] || LINK_KINDS.other} → ${l.to_name || "?"}`;
  const ask = n
    ? tn(n, "{what}: {n} Token an der Treppe geht mit, der Beamer folgt, wenn er dieses Stockwerk zeigt. Weiter?",
      "{what}: {n} Tokens an der Treppe gehen mit, der Beamer folgt, wenn er dieses Stockwerk zeigt. Weiter?", { what })
    : t("{what}: das andere Stockwerk öffnen? (Keine Tokens an der Treppe.)", { what });
  if (!confirm(ask)) return;
  const res = await api("POST", `api/scenes/${scene.id}/links/${l.id}/go`);
  await openScene(res.scene_id);
}

const doorCenter = (w) => [(w.a[0] + w.b[0]) / 2, (w.a[1] + w.b[1]) / 2];

function doorAt(p) {
  const tol = 10 / cam.scale;
  return scene.walls.find((w) => (w.kind === "door" || w.kind === "secret") && Math.hypot(p[0] - doorCenter(w)[0], p[1] - doorCenter(w)[1]) <= tol);
}

function wallAt(p) {
  const tol = 8 / cam.scale;
  let best = null;
  let bestDist = tol;
  for (const w of scene.walls) {
    const [ax, ay] = w.a;
    const dx = w.b[0] - ax;
    const dy = w.b[1] - ay;
    const len2 = dx * dx + dy * dy || 1;
    const t = Math.max(0, Math.min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / len2));
    const d = Math.hypot(p[0] - (ax + t * dx), p[1] - (ay + t * dy));
    if (d < bestDist) { best = w; bestDist = d; }
  }
  return best;
}

// Snap to an existing wall end (or the start of the line being drawn) so rooms close cleanly.
function snapWallPoint(p) {
  const tol = 10 / cam.scale;
  const candidates = scene.walls.flatMap((w) => [w.a, w.b]);
  if (poly && poly.points.length) candidates.push(poly.points[0]);
  let best = p;
  let bestDist = tol;
  for (const c of candidates) {
    const d = Math.hypot(p[0] - c[0], p[1] - c[1]);
    if (d < bestDist) { best = [c[0], c[1]]; bestDist = d; }
  }
  return best;
}

function label(text, x, y, px, color) {
  ctx.save();
  ctx.font = `bold ${13 * px}px "Segoe UI", system-ui, sans-serif`;
  const w = ctx.measureText(text).width + 10 * px;
  ctx.fillStyle = "rgba(0,0,0,0.7)";
  ctx.fillRect(x - w / 2, y - 10 * px, w, 20 * px);
  ctx.fillStyle = color;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, x, y);
  ctx.restore();
}

// DM view only: each linked token's place in the tracker's turn order, as listed in the
// Tracker panel. Drawn above the fog and sized to the map grid, so it zooms with the tokens.
const TURN_BADGE_CELLS = 0.22; // badge diameter, a bit under a quarter of a grid cell

function drawTurnNumbers() {
  const order = new Map(trackerState.combatants.map((c, i) => [c.id, i + 1]));
  const br = (TURN_BADGE_CELLS * scene.grid_size) / 2;
  for (const t of scene.tokens) {
    const n = order.get(t.combatant_id);
    if (n === undefined) continue;
    const r = (t.size * scene.grid_size) / 2;
    const x = t.x + r * 0.71;
    const y = t.y - r * 0.71;
    const current = t.combatant_id === trackerState.current_combatant_id;
    ctx.save();
    ctx.beginPath();
    ctx.arc(x, y, br, 0, Math.PI * 2);
    ctx.fillStyle = current ? "#e8c15a" : "rgba(28,23,18,0.9)";
    ctx.fill();
    ctx.lineWidth = br * 0.15;
    ctx.strokeStyle = current ? "#1c1712" : "#e8c15a";
    ctx.stroke();
    ctx.fillStyle = current ? "#1c1712" : "#fff";
    ctx.font = `bold ${br * (n > 9 ? 1.0 : 1.2)}px "Segoe UI", system-ui, sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(String(n), x, y + br * 0.05);
    ctx.restore();
  }
}

function drawGesturePreview(px) {
  ctx.save();
  ctx.lineWidth = 2 * px;
  if (gesture && (gesture.kind === "rect" || gesture.kind === "measure")) {
    const [a, b] = [gesture.start, gesture.end];
    ctx.strokeStyle = gesture.kind === "measure" ? "#5dade2" : gesture.mode === "reveal" ? "#27ae60" : "#c0392b";
    ctx.setLineDash([6 * px, 4 * px]);
    ctx.strokeRect(Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.abs(b[0] - a[0]), Math.abs(b[1] - a[1]));
  }
  if (gesture && gesture.kind === "brush") {
    ctx.strokeStyle = gesture.mode === "reveal" ? "rgba(39,174,96,0.5)" : "rgba(192,57,43,0.5)";
    ctx.lineWidth = gesture.radius * 2;
    ctx.lineCap = ctx.lineJoin = "round";
    ctx.beginPath();
    gesture.points.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
    ctx.stroke();
  }
  if (poly && poly.points.length) {
    ctx.strokeStyle = { area: "#8e44ad", wall: "#e67e22", door: "#3498db" }[poly.mode] || "#27ae60";
    ctx.beginPath();
    poly.points.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
    if (hover) ctx.lineTo(hover[0], hover[1]);
    ctx.stroke();
    ctx.fillStyle = ctx.strokeStyle;
    for (const [x, y] of poly.points) ctx.fillRect(x - 3 * px, y - 3 * px, 6 * px, 6 * px);
  }
  if (hover && tool.endsWith("brush") && !gesture) {
    ctx.strokeStyle = "rgba(255,255,255,0.6)";
    ctx.beginPath();
    ctx.arc(hover[0], hover[1], brushRadius(), 0, Math.PI * 2);
    ctx.stroke();
  }
  ctx.restore();
  if (gesture && gesture.kind === "tpl-new") {
    drawTemplate(ctx, gesture.tpl, scene.grid_size, px);
    drawTemplateSelection(gesture.tpl, px);
  } else if (selectedTemplate()) {
    drawTemplateSelection(selectedTemplate(), px);
  }
}

// Dashed outline, size label and, for cones and lines, the turning handle at the far end.
function drawTemplateSelection(t, px) {
  ctx.save();
  ctx.lineWidth = 1.5 * px;
  ctx.setLineDash([6 * px, 4 * px]);
  ctx.strokeStyle = "#fff";
  ctx.stroke(templatePath(t, scene.grid_size));
  const h = templateHandle(t);
  if (h) {
    ctx.beginPath();
    ctx.moveTo(t.x, t.y);
    ctx.lineTo(h[0], h[1]);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.beginPath();
    ctx.arc(h[0], h[1], 8 * px, 0, Math.PI * 2);
    ctx.fillStyle = "#ff2d2d";
    ctx.fill();
    ctx.lineWidth = 2 * px;
    ctx.stroke();
  }
  ctx.restore();
  label(`${t.label ? `${t.label} · ` : ""}${t.size} ft · ${feetToMeters(t.size)} m`, ...templateLabelPoint(t), px, "#ff6b6b");
}

// Halfway along a cone or line, the centre of anything else.
function templateLabelPoint(t) {
  if (!turns(t)) return [t.x, t.y];
  const len = feetToPx(t.size, scene.grid_size) / 2;
  return [t.x + Math.cos(t.angle) * len, t.y + Math.sin(t.angle) * len];
}

// Flickering torches and weather in the preview: 30 pictures a second are plenty (half the work of 60).
const ANIMATED_MS = 1000 / 30 - 2;
let lastAnimated = 0;

function frame() {
  if (scene && !document.hidden && ((scene.light && lightPreview && animated(scene.light.lights))
    || (scene.weather_live && weatherPreview))) {
    const now = performance.now();
    if (now - lastAnimated >= ANIMATED_MS) {
      lastAnimated = now;
      dirty = true;
    }
  }
  if (dirty) {
    dirty = false;
    render();
    placeNotes();
  }
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);

// ---------- tools ----------

const TOOL_HINTS = {
  select: t("Ziehen: Token bewegen · im gelben Rahmen: Beamer-Ausschnitt verschieben · sonst: Karte verschieben · Mausrad: Zoom"),
  token: t("Klicken: Token setzen"),
  "reveal-rect": t("Rechteck ziehen zum Aufdecken"),
  "hide-rect": t("Rechteck ziehen zum Verdecken"),
  "reveal-brush": t("Malen zum Aufdecken"),
  "hide-brush": t("Malen zum Verdecken"),
  "reveal-poly": t("Punkte klicken, Doppelklick oder Enter schliesst, Esc bricht ab"),
  area: t("Raum umranden: Punkte klicken, Doppelklick oder Enter schliesst"),
  measure: t("Rechteck über die eingestellte Anzahl Felder ziehen, möglichst genau an den Linien. Danach geht es zurück zur Auswahl."),
  wall: t("Wand: Punkte klicken, Doppelklick oder Enter beendet, Esc bricht ab · rastet an Wandenden ein"),
  door: t("Tür: Anfang und Ende der Türöffnung klicken"),
  "wall-erase": t("Wand oder Tür anklicken zum Löschen"),
  "tpl-cone": t("Klicken setzt die Spitze, ziehen richtet aus · roter Griff: drehen · Shift: 15°-Schritte"),
  "tpl-circle": t("Klicken setzt den Mittelpunkt · Bereich ziehen zum Verschieben"),
  "tpl-square": t("Klicken setzt den Mittelpunkt · Bereich ziehen zum Verschieben"),
  "tpl-line": t("Klicken setzt den Anfang, ziehen richtet aus · roter Griff: drehen · Shift: 15°-Schritte"),
  note: t("Klicken setzt eine Notiz, nur für dich · 📝 anklicken öffnet und schliesst, ziehen verschiebt"),
  "enc-pin": t("Klicken setzt einen Encounter-Marker, nur für dich · ⚔ anklicken zeigt den Encounter im Tracker, ziehen verschiebt, Rechtsklick löscht"),
};

function setTool(name) {
  tool = name;
  spellLabel = null;
  poly = null;
  gesture = null;
  document.querySelectorAll("[data-tool]").forEach((b) => b.classList.toggle("active", b.dataset.tool === name));
  $("tool-hint").textContent = TOOL_HINTS[name] || "";
  renderTemplateEditor();
  dirty = true;
}
document.querySelectorAll("[data-tool]").forEach((b) => b.addEventListener("click", () => setTool(b.dataset.tool)));

function brushRadius() {
  return (Number($("brush-size").value) * (scene ? scene.grid_size : 70)) / 2;
}
$("brush-size").addEventListener("input", () => {
  const v = Number($("brush-size").value);
  $("brush-size-label").textContent = `${v} ${v === 1 ? t("Feld") : t("Felder")}`;
});

canvas.addEventListener("pointerdown", (ev) => {
  if (!scene || !scene.map_url) return;
  canvas.setPointerCapture(ev.pointerId);
  const p = toMap(ev);
  const panButton = ev.button === 1 || ev.button === 2;

  if (panButton) {
    gesture = { kind: "pan", last: [ev.clientX, ev.clientY] };
    return;
  }
  if (ev.button !== 0) return;

  // The turning handle of the selected spell area wins over whatever lies below it.
  const handle = (tool === "select" || TPL_SHAPES[tool]) && handleAt(p);
  if (handle) {
    gesture = { kind: "tpl-rotate", tpl: handle };
  } else if (tool === "select") {
    const door = wallsVisible() || scene.walls.length ? doorAt(p) : null;
    const t = tokenAt(p);
    const tpl = t ? null : templateAt(p);
    const light = t ? null : lightAt(p);
    const link = linkAt(p);
    const hidden = link ? null : hiddenAt(p);
    if (link) {
      goLink(link);
    } else if (hidden) {
      toggleHidden(hidden);
    } else if (light) {
      api("POST", `api/scenes/${scene.id}/lights/${light.id}/toggle`);
    } else if (door && (showWalls || !t)) {
      api("POST", `api/scenes/${scene.id}/walls/${door.id}/toggle`);
    } else if (t) {
      selectToken(t.id);
      gesture = { kind: "token", token: t, offset: [t.x - p[0], t.y - p[1]] };
    } else if (tpl) {
      startTemplateMove(tpl, p);
    } else if (insideFrame(p)) {
      selectTemplate(null);
      gesture = { kind: "view", offset: [scene.view_x - p[0], scene.view_y - p[1]] };
    } else {
      selectToken(null);
      selectTemplate(null);
      gesture = { kind: "pan", last: [ev.clientX, ev.clientY] };
    }
  } else if (TPL_SHAPES[tool]) {
    const tpl = templateAt(p);
    if (tpl) {
      startTemplateMove(tpl, p);
    } else {
      const shape = TPL_SHAPES[tool];
      const t = { shape, x: p[0], y: p[1], angle: tplAngle, width: 5, on_player: true, label: spellLabel, ...tplDefaults[shape] };
      if (!ev.shiftKey) snapTemplate(t);
      selectTemplate(null);
      gesture = { kind: "tpl-new", tpl: t };
    }
  } else if (tool === "note") {
    createNote(p);
  } else if (tool === "enc-pin") {
    createEncounterPin(p);
  } else if (tool === "token") {
    createToken(p);
  } else if (tool === "wall" || tool === "door") {
    if (!poly) poly = { mode: tool, points: [] };
    poly.points.push(snapWallPoint(p));
    if (tool === "door" && poly.points.length === 2) closePoly();
  } else if (tool === "wall-erase") {
    const w = wallAt(p);
    if (w) api("DELETE", `api/scenes/${scene.id}/walls/${w.id}`);
  } else if (tool === "reveal-rect" || tool === "hide-rect") {
    gesture = { kind: "rect", mode: tool.startsWith("reveal") ? "reveal" : "hide", start: p, end: p };
  } else if (tool === "measure") {
    gesture = { kind: "measure", start: p, end: p };
  } else if (tool === "reveal-brush" || tool === "hide-brush") {
    gesture = { kind: "brush", mode: tool.startsWith("reveal") ? "reveal" : "hide", radius: brushRadius(), points: [p] };
  } else if (tool === "reveal-poly" || tool === "area") {
    if (!poly) poly = { mode: tool === "area" ? "area" : "reveal", points: [] };
    poly.points.push(p);
  }
  dirty = true;
});

canvas.addEventListener("pointermove", (ev) => {
  const p = toMap(ev);
  hover = p;
  if (tool.endsWith("brush") || poly) dirty = true;
  if (!gesture) return;
  if (gesture.kind === "pan") {
    cam.x -= (ev.clientX - gesture.last[0]) / cam.scale;
    cam.y -= (ev.clientY - gesture.last[1]) / cam.scale;
    gesture.last = [ev.clientX, ev.clientY];
  } else if (gesture.kind === "token") {
    gesture.token.x = p[0] + gesture.offset[0];
    gesture.token.y = p[1] + gesture.offset[1];
    gesture.moved = true;
  } else if (gesture.kind === "view") {
    scene.view_x = Math.min(Math.max(p[0] + gesture.offset[0], 0), scene.map_w);
    scene.view_y = Math.min(Math.max(p[1] + gesture.offset[1], 0), scene.map_h);
    gesture.moved = true;
  } else if (gesture.kind === "rect" || gesture.kind === "measure") {
    gesture.end = p;
  } else if (gesture.kind === "tpl-new") {
    const t = gesture.tpl;
    // Cones and lines are aimed from where they were set; circles and squares follow the pointer.
    if (turns(t)) {
      if (Math.hypot(p[0] - t.x, p[1] - t.y) > 4 / cam.scale) aimTemplate(t, p, ev.shiftKey);
    } else {
      [t.x, t.y] = p;
      if (!ev.shiftKey) snapTemplate(t);
    }
  } else if (gesture.kind === "tpl-move") {
    const t = gesture.tpl;
    t.x = p[0] + gesture.offset[0];
    t.y = p[1] + gesture.offset[1];
    if (!ev.shiftKey) snapTemplate(t);
    gesture.moved = true;
  } else if (gesture.kind === "tpl-rotate") {
    aimTemplate(gesture.tpl, p, ev.shiftKey);
    gesture.moved = true;
  } else if (gesture.kind === "brush") {
    const last = gesture.points[gesture.points.length - 1];
    // Thin out points; a quarter brush radius is plenty for a smooth stroke.
    if (Math.hypot(p[0] - last[0], p[1] - last[1]) > gesture.radius / 4) gesture.points.push(p);
  }
  dirty = true;
});

canvas.addEventListener("pointerup", async (ev) => {
  const g = gesture;
  gesture = null;
  dirty = true;
  if (!g || !scene) return;
  if (g.kind === "token" && g.moved) {
    const t = g.token;
    if (!ev.shiftKey) [t.x, t.y] = snapToGrid(t.x, t.y, t.size);
    await api("PATCH", `api/tokens/${t.id}`, { x: t.x, y: t.y });
  } else if (g.kind === "view" && g.moved) {
    await api("PATCH", `api/scenes/${scene.id}`, { view_x: scene.view_x, view_y: scene.view_y });
  } else if (g.kind === "rect") {
    if (Math.abs(g.end[0] - g.start[0]) < 2 || Math.abs(g.end[1] - g.start[1]) < 2) return;
    await addFog({ mode: g.mode, shape: "rect", points: [g.start, g.end] });
  } else if (g.kind === "brush") {
    await addFog({ mode: g.mode, shape: "brush", points: g.points.map(roundPt), radius: g.radius });
  } else if (g.kind === "measure") {
    // One rectangle per pick: back to "Auswahl", so the next drag moves the beamer frame instead of measuring again.
    if (await applyMeasure(g.start, g.end)) setTool("select");
  } else if (g.kind === "tpl-new") {
    const t = roundTemplate(g.tpl);
    if (turns(t)) tplAngle = t.angle;
    // Keep it on screen until the server's scene update arrives.
    scene.templates.push(t);
    const created = await api("POST", `api/scenes/${scene.id}/templates`, t);
    // One area per click: back to "Auswahl", so a second click doesn't set another one by mistake.
    // The new area stays selected, to move, turn or resize it.
    setTool("select");
    selectTemplate(created.id);
  } else if ((g.kind === "tpl-move" || g.kind === "tpl-rotate") && g.moved) {
    const t = roundTemplate(g.tpl);
    await api("PATCH", `api/scenes/${scene.id}/templates/${t.id}`, { x: t.x, y: t.y, angle: t.angle });
  }
});

canvas.addEventListener("dblclick", () => closePoly());
canvas.addEventListener("contextmenu", (ev) => ev.preventDefault());
canvas.addEventListener("pointerleave", () => { hover = null; dirty = true; });

canvas.addEventListener("wheel", (ev) => {
  ev.preventDefault();
  if (!scene) return;
  const before = toMap(ev);
  cam.scale *= Math.exp(-ev.deltaY * 0.0015);
  cam.scale = Math.min(Math.max(cam.scale, 0.02), 20);
  const after = toMap(ev);
  // Keep the point under the cursor fixed.
  cam.x += before[0] - after[0];
  cam.y += before[1] - after[1];
  dirty = true;
}, { passive: false });

const roundPt = ([x, y]) => [Math.round(x * 10) / 10, Math.round(y * 10) / 10];

async function addFog(op) {
  await api("POST", `api/scenes/${scene.id}/fog`, { radius: 0, ...op });
}

async function closePoly() {
  if (!poly) return;
  // The double click also landed two clicks on the same spot; drop the duplicates.
  const pts = poly.points.filter((p, i, arr) => i === 0 || Math.hypot(p[0] - arr[i - 1][0], p[1] - arr[i - 1][1]) > 1);
  const mode = poly.mode;
  poly = null;
  dirty = true;
  if (mode === "wall" || mode === "door") {
    if (pts.length < 2) return;
    const segments = pts.slice(1).map((b, i) => ({ a: roundPt(pts[i]), b: roundPt(b), kind: mode }));
    await api("POST", `api/scenes/${scene.id}/walls`, { segments });
    return;
  }
  if (pts.length < 3) return;
  if (mode === "area") {
    const name = prompt(t("Name des Bereichs:"), `Bereich ${scene.areas.length + 1}`);
    if (name === null) return;
    await api("POST", `api/scenes/${scene.id}/areas`, { name: name || `Bereich ${scene.areas.length + 1}`, points: pts.map(roundPt) });
  } else {
    await addFog({ mode: "reveal", shape: "poly", points: pts.map(roundPt) });
  }
}

async function applyMeasure(a, b) {
  const n = Math.max(1, Number($("measure-cells").value) || 1);
  const w = Math.abs(b[0] - a[0]);
  const h = Math.abs(b[1] - a[1]);
  if (w < 5 || h < 5) return false;
  const size = (w + h) / 2 / n;
  const x0 = Math.min(a[0], b[0]);
  const y0 = Math.min(a[1], b[1]);
  await api("PATCH", `api/scenes/${scene.id}`, {
    grid_size: Math.round(size * 100) / 100,
    grid_ox: Math.round((x0 % size) * 100) / 100,
    grid_oy: Math.round((y0 % size) * 100) / 100,
  });
  return true;
}

async function createToken(p) {
  const [x, y] = snapToGrid(p[0], p[1], 1);
  const n = scene.tokens.length + 1;
  const t = await api("POST", `api/scenes/${scene.id}/tokens`, { name: `Token ${n}`, x, y });
  selectToken(t.id);
}

document.addEventListener("keydown", (ev) => {
  if (ev.target.matches("input, select, textarea")) return;
  // Esc drops what is being drawn; with nothing being drawn it leaves the tool for "Auswahl".
  if (ev.key === "Escape") {
    if (!poly && !gesture && tool !== "select" && $("setup").hidden) setTool("select");
    poly = null; gesture = null; dirty = true;
  }
  else if (ev.key === "Enter") closePoly();
  else if ((ev.key === "Delete" || ev.key === "Backspace") && selectedTemplateId) $("tpl-delete").click();
  else if ((ev.key === "Delete" || ev.key === "Backspace") && selectedTokenId) $("tok-delete").click();
  else if (ev.key === "z" && (ev.ctrlKey || ev.metaKey)) $("btn-fog-undo").click();
  else if (ev.key.toLowerCase() === "b") $("btn-blackout").click();
  else if (ev.key.toLowerCase() === "n" && trackerState.encounter) $(ev.shiftKey ? "btn-turn-prev" : "btn-turn-next").click();
  else if (ev.key.toLowerCase() === "l") toggleLookup($("lookup").hidden);
  else {
    if (ev.key.toLowerCase() === "k" && ev.shiftKey) return toggleNotesVisible();
    const map = { v: "select", t: "token", r: "reveal-rect", p: "reveal-brush", o: "reveal-poly", a: "area", m: "measure",
      w: "wall", d: "door", x: "wall-erase", k: "note", e: "enc-pin" };
    const name = map[ev.key.toLowerCase()];
    if (name === "measure" && scene && scene.grid_locked) return;
    if (name && scene) setTool(ev.shiftKey && (name === "reveal-rect" || name === "reveal-brush") ? name.replace("reveal", "hide") : name);
  }
});

// ---------- campaign: the Kampagnenbuch's choice, the same in all three parts ----------

let currentCampaignId = null;

async function loadCampaigns() {
  let res;
  try {
    res = await api("GET", "api/campaigns");
  } catch {
    return;
  }
  currentCampaignId = res.current;
  const sel = $("campaign-select");
  sel.innerHTML = "";
  for (const c of res.campaigns) {
    const o = document.createElement("option");
    o.value = c.id;
    o.textContent = c.name || `Kampagne ${c.id}`;
    sel.append(o);
  }
  sel.value = res.current ?? "";
}

$("campaign-select").addEventListener("change", async (ev) => {
  // The scene list follows over the WebSocket; the open scene stays until another one is chosen.
  await api("PUT", "api/campaign", { campaign_id: Number(ev.target.value) });
  currentCampaignId = Number(ev.target.value);
});

// ---------- scenes panel ----------

function renderSceneList() {
  const ul = $("scene-list");
  ul.innerHTML = "";
  let unassignedHead = false;
  // The floors of a building stay together, top floor first, where the first of them comes in the list.
  const buildings = new Map();
  for (const s of scenes) {
    if (!s.building) continue;
    if (!buildings.has(s.building)) buildings.set(s.building, []);
    buildings.get(s.building).push(s);
  }
  const listed = [];
  for (const s of scenes) {
    if (!s.building) { listed.push(s); continue; }
    const floors = buildings.get(s.building);
    if (!floors) continue;
    buildings.delete(s.building);
    listed.push({ head: true, s, name: s.name.includes(" – ") ? s.name.slice(0, s.name.lastIndexOf(" – ")) : s.name });
    listed.push(...[...floors].sort((a, b) => (b.floor_index ?? 0) - (a.floor_index ?? 0)));
  }
  for (const s of listed) {
    if (s.head) {
      if (s.s.campaign_id == null && !unassignedHead) {
        unassignedHead = true;
        const un = document.createElement("li");
        un.className = "scene-group-head";
        un.textContent = t("Ohne Kampagne");
        un.title = t("Aus der Zeit vor der Zuordnung; erscheinen in jeder Kampagne, bis du sie einer zuordnest.");
        ul.appendChild(un);
      }
      const head = document.createElement("li");
      head.className = "building-head";
      head.textContent = `🏰 ${s.name}`;
      ul.appendChild(head);
      continue;
    }
    if (s.campaign_id == null && !unassignedHead) {
      unassignedHead = true;
      const head = document.createElement("li");
      head.className = "scene-group-head";
      head.textContent = t("Ohne Kampagne");
      head.title = t("Aus der Zeit vor der Zuordnung; erscheinen in jeder Kampagne, bis du sie einer zuordnest.");
      ul.appendChild(head);
    }
    const li = document.createElement("li");
    li.classList.toggle("selected", scene && scene.id === s.id);
    li.classList.toggle("floor", !!s.building);
    const live = settings && settings.active_scene_id === s.id;
    li.innerHTML = `<span class="name"></span>${live ? `<span class="live">${t("● Beamer")}</span>` : `<button title="${t("Auf Beamer zeigen")}">▶</button>`}<button title="${t("Umbenennen")}">✎</button><button class="danger" title="${t("Löschen")}">✕</button>`;
    li.querySelector(".name").textContent = s.building && s.floor_name ? s.floor_name : s.name;
    li.title = s.name;
    li.addEventListener("click", () => openScene(s.id));
    if (s.campaign_id == null && currentCampaignId != null) {
      const assign = document.createElement("button");
      assign.textContent = "→";
      assign.title = t("Der Kampagne „{name}“ zuordnen", { name: $("campaign-select").selectedOptions[0]?.textContent || "" });
      assign.addEventListener("click", (ev) => {
        ev.stopPropagation();
        api("PATCH", `api/scenes/${s.id}`, { campaign_id: currentCampaignId });
      });
      li.querySelector(".name").after(assign);
    }
    const buttons = [...li.querySelectorAll("button")].filter((b) => b.textContent !== "→");
    if (!live) {
      const show = buttons.shift();
      show.addEventListener("click", (ev) => {
        ev.stopPropagation();
        patchSettings({ active_scene_id: s.id });
      });
    }
    const [rename, del] = buttons;
    rename.addEventListener("click", async (ev) => {
      ev.stopPropagation();
      const name = prompt(t("Neuer Name:"), s.name);
      if (name) await api("PATCH", `api/scenes/${s.id}`, { name });
    });
    del.addEventListener("click", async (ev) => {
      ev.stopPropagation();
      if (!confirm(t("Szene „{name}\" mit Karte, Fog und Tokens löschen?", { name: s.name }))) return;
      await api("DELETE", `api/scenes/${s.id}`);
      if (scene && scene.id === s.id) {
        scene = null;
        document.body.classList.add("no-scene");
        dirty = true;
      }
    });
    ul.appendChild(li);
  }
  $("scene-title").textContent = scene ? scene.name : t("Keine Szene gewählt");
}

function imageSize(file) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => { resolve([img.naturalWidth, img.naturalHeight]); URL.revokeObjectURL(img.src); };
    img.onerror = reject;
    img.src = URL.createObjectURL(file);
  });
}

$("new-scene-file").addEventListener("change", async (ev) => {
  const file = ev.target.files[0];
  ev.target.value = "";
  if (!file) return;
  const name = prompt(t("Name der Szene:"), file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " "));
  if (name === null) return;
  const [w, h] = await imageSize(file);
  const s = await api("POST", "api/scenes", { name: name || file.name });
  await api("POST", `api/scenes/${s.id}/map?filename=${encodeURIComponent(file.name)}&width=${w}&height=${h}`, file, true);
  await openScene(s.id);
  setTool("measure");
});

$("new-scene-uvtt").addEventListener("change", async (ev) => {
  const file = ev.target.files[0];
  ev.target.value = "";
  if (!file) return;
  const hint = $("tool-hint");
  hint.textContent = `Importiere ${file.name} …`;
  try {
    const res = await api("POST", `api/scenes/import-uvtt?filename=${encodeURIComponent(file.name)}`, file, true);
    await openScene(res.id);
    const extra = [
      res.floors > 1 ? tn(res.floors, "{n} Stockwerk", "{n} Stockwerke") : "",
      res.areas ? tn(res.areas, "{n} Bereich", "{n} Bereiche") : "",
      res.lights ? tn(res.lights, "{n} Licht", "{n} Lichter") : "",
      res.links ? tn(res.links, "{n} Übergang", "{n} Übergänge") : "",
    ].filter(Boolean).join(", ");
    alert(t("Importiert: {walls} Wandstücke, {doors} Türen.\nUnter „Tokens\" bei Spieler-Tokens die Sicht einschalten.", { walls: res.walls, doors: res.doors })
      + (extra ? `\n${t("Dazu: {list}.", { list: extra })}` : ""));
  } finally {
    setTool(tool);
  }
});

// ---------- scene fields ----------

function renderSceneFields() {
  if (!scene) return;
  for (const [id, key] of [["grid-size", "grid_size"], ["grid-ox", "grid_ox"], ["grid-oy", "grid_oy"]]) {
    if (document.activeElement !== $(id)) $(id).value = scene[key];
    $(id).disabled = !!scene.grid_locked;
  }
  $("grid-locked").checked = !!scene.grid_locked;
  $("btn-grid-reset").hidden = !scene.grid_import;
  const g = scene.grid_import;
  $("btn-grid-reset").disabled = !!g && !!scene.grid_locked && g.size === scene.grid_size && (g.ox || 0) === scene.grid_ox && (g.oy || 0) === scene.grid_oy;
  document.querySelector('#setup [data-tool="measure"]').disabled = !!scene.grid_locked;
  if (scene.grid_locked && tool === "measure") setTool("select");
  $("show-grid").checked = !!scene.show_grid;
  $("compass-on").checked = !!scene.compass;
  // A direction off the eight (set elsewhere) shows as the nearest one.
  $("compass-north").value = String((Math.round((scene.north || 0) / 45) * 45) % 360);
  $("fog-enabled").checked = !!scene.fog_enabled;
  $("vision-enabled").checked = !!scene.vision_enabled;
  $("show-walls").checked = showWalls;
  const doors = scene.walls.filter((w) => w.kind === "door" || w.kind === "secret").length;
  $("wall-info").textContent = `${tn(scene.walls.length - doors, "{n} Wandstück", "{n} Wandstücke")} · ${tn(doors, "{n} Tür", "{n} Türen")}`;
  const viewers = scene.tokens.filter((t) => t.vision).length;
  $("vision-info").textContent = !scene.vision_enabled ? ""
    : viewers ? tn(viewers, "{n} Token sieht", "{n} Tokens sehen")
    : t("Bei einem Spieler-Token „Sicht\" einschalten, damit die Sicht wirkt.");
  $("zoom-label").textContent = `${Math.round(scene.view_zoom * 100)}%`;
  renderLightBox();
  renderWeatherBox();
}

// Weather on the beamer, for any scene (from Wyrmforge it brings its own settings).
const WIND_DIRS = [[0, t("Norden")], [45, t("Nordosten")], [90, t("Osten")], [135, t("Südosten")],
  [180, t("Süden")], [225, t("Südwesten")], [270, t("Westen")], [315, t("Nordwesten")]];
$("weather-wind-from").innerHTML = WIND_DIRS.map(([v, n]) => `<option value="${v}">${n}</option>`).join("");
const WEATHER_DEFAULT = { fog: 0, fogColor: "#c9ced4", rain: 0, snow: 0, windFrom: 315, wind: 0.3 };

function renderWeatherBox() {
  const w = { ...WEATHER_DEFAULT, ...(scene.weather || {}) };
  $("weather-preview").checked = weatherPreview;
  for (const k of ["fog", "rain", "snow", "wind"]) {
    if (document.activeElement !== $(`weather-${k}`)) $(`weather-${k}`).value = Math.round(w[k] * 100);
  }
  $("weather-fog-color").value = w.fogColor;
  $("weather-wind-from").value = String((Math.round(w.windFrom / 45) * 45) % 360);
}

function patchWeather(fields) {
  return api("PATCH", `api/scenes/${scene.id}/weather`, fields);
}
for (const k of ["fog", "rain", "snow", "wind"]) {
  $(`weather-${k}`).addEventListener("change", () => patchWeather({ [k]: Number($(`weather-${k}`).value) / 100 }));
}
$("weather-fog-color").addEventListener("change", () => patchWeather({ fogColor: $("weather-fog-color").value }));
$("weather-wind-from").addEventListener("change", () => patchWeather({ windFrom: Number($("weather-wind-from").value) }));
$("weather-preview").addEventListener("change", () => {
  weatherPreview = $("weather-preview").checked;
  try { localStorage.setItem("battlemap.weatherPreview", weatherPreview ? "1" : "0"); } catch {}
  dirty = true;
});
$("btn-lightning").addEventListener("click", () => api("POST", "api/lightning"));

// Time of day on the table: darkness outdoors and indoors (maps from Wyrmforge with light).
const DARKNESS_PRESETS = [[0, t("Tag")], [0.45, t("Dämmerung")], [0.75, t("Nacht")], [0.92, t("Höhle")]];
$("light-outdoor-preset").innerHTML = `<option value="">–</option>`
  + DARKNESS_PRESETS.map(([v, n]) => `<option value="${v}">${n}</option>`).join("");

function renderLightBox() {
  const l = scene.light;
  const baked = !!(scene.lighting && scene.lighting.baked);
  $("light-box").hidden = !l && !baked;
  $("light-baked").hidden = !baked;
  $("light-controls").hidden = !l;
  if (!l) return;
  $("light-preview").checked = lightPreview;
  if (document.activeElement !== $("light-outdoor")) $("light-outdoor").value = Math.round(l.darkness * 100);
  if (document.activeElement !== $("light-indoor")) $("light-indoor").value = Math.round(l.indoorDarkness * 100);
  $("light-indoor-value").textContent = `${Math.round(l.indoorDarkness * 100)} %`;
  const p = DARKNESS_PRESETS.find(([v]) => Math.abs(v - l.darkness) < 0.005);
  $("light-outdoor-preset").value = p ? String(p[0]) : "";
  const on = scene.lights.filter((x) => x.on !== false).length;
  $("light-info").textContent = `${tn(scene.lights.length, "{n} Licht", "{n} Lichter")}, ${t("{n} brennen", { n: on })}`;
}

function patchLighting(fields) {
  return api("PATCH", `api/scenes/${scene.id}/lighting`, fields);
}
$("light-preview").addEventListener("change", () => {
  lightPreview = $("light-preview").checked;
  try { localStorage.setItem("battlemap.lightPreview", lightPreview ? "1" : "0"); } catch {}
  dirty = true;
});
$("light-outdoor").addEventListener("change", () => patchLighting({ darkness: Number($("light-outdoor").value) / 100 }));
$("light-indoor").addEventListener("change", () => patchLighting({ indoorDarkness: Number($("light-indoor").value) / 100 }));
$("light-outdoor-preset").addEventListener("change", () => {
  if ($("light-outdoor-preset").value !== "") patchLighting({ darkness: Number($("light-outdoor-preset").value) });
});

for (const [id, key] of [["grid-size", "grid_size"], ["grid-ox", "grid_ox"], ["grid-oy", "grid_oy"]]) {
  $(id).addEventListener("change", () => {
    const v = Number($(id).value);
    if (Number.isFinite(v)) api("PATCH", `api/scenes/${scene.id}`, { [key]: v });
  });
}
$("compass-on").addEventListener("change", () => api("PATCH", `api/scenes/${scene.id}`, { compass: $("compass-on").checked }));
$("compass-north").addEventListener("change", () => api("PATCH", `api/scenes/${scene.id}`, { north: Number($("compass-north").value) }));
$("compass-corner").addEventListener("change", () => patchSettings({ compass_corner: $("compass-corner").value }));
$("show-grid").addEventListener("change", () => api("PATCH", `api/scenes/${scene.id}`, { show_grid: $("show-grid").checked }));
$("grid-locked").addEventListener("change", () => api("PATCH", `api/scenes/${scene.id}`, { grid_locked: $("grid-locked").checked }));
$("btn-grid-reset").addEventListener("click", () => api("POST", `api/scenes/${scene.id}/grid-reset`));
$("vision-enabled").addEventListener("change", () => api("PATCH", `api/scenes/${scene.id}`, { vision_enabled: $("vision-enabled").checked }));
$("show-walls").addEventListener("change", () => {
  showWalls = $("show-walls").checked;
  try { localStorage.setItem("battlemap.showWalls", showWalls ? "1" : "0"); } catch {}
  dirty = true;
});
$("btn-clear-walls").addEventListener("click", () => {
  if (confirm(t("Alle Wände und Türen dieser Szene löschen?"))) api("DELETE", `api/scenes/${scene.id}/walls`);
});
$("fog-enabled").addEventListener("change", () => api("PATCH", `api/scenes/${scene.id}`, { fog_enabled: $("fog-enabled").checked }));

$("btn-fog-undo").addEventListener("click", () => scene && api("POST", `api/scenes/${scene.id}/fog/undo`));
$("btn-reveal-all").addEventListener("click", () => addFog({ mode: "reveal", shape: "all", points: [] }));
$("btn-hide-all").addEventListener("click", () => {
  if (confirm(t("Ganze Karte wieder verdecken?"))) addFog({ mode: "hide", shape: "all", points: [] });
});

// ---------- areas ----------

function renderAreas() {
  const ul = $("area-list");
  ul.innerHTML = "";
  if (!scene) return;
  $("area-empty").hidden = scene.areas.length > 0;
  scene.areas.forEach((a, i) => {
    const li = document.createElement("li");
    li.innerHTML = `<span class="num">${i + 1}</span><span class="name"></span><select class="area-sound" title="${t("Sound beim Aufdecken")}" aria-label="${t("Sound beim Aufdecken")}"></select><button>${t("Aufdecken")}</button><button class="danger" title="${t("Bereich löschen")}">✕</button>`;
    li.querySelector(".name").textContent = a.name;
    const sound = li.querySelector(".area-sound");
    audioOptions(sound, ["effect", "ambience", "music"], a.sound, "🔇");
    for (const o of sound.options) if (o.value) o.text = `🔊 ${o.text}`;
    sound.classList.toggle("set", !!a.sound);
    sound.addEventListener("change", () =>
      api("PATCH", `api/scenes/${scene.id}/areas/${a.id}`, { sound: sound.value ? Number(sound.value) : null }));
    const [reveal, del] = li.querySelectorAll("button");
    reveal.addEventListener("click", () => api("POST", `api/scenes/${scene.id}/areas/${a.id}/reveal`));
    del.addEventListener("click", () => {
      if (confirm(t("Bereich „{name}\" löschen? Bereits aufgedeckter Fog bleibt.", { name: a.name }))) api("DELETE", `api/scenes/${scene.id}/areas/${a.id}`);
    });
    li.addEventListener("click", (ev) => {
      if (ev.target.tagName === "BUTTON" || ev.target.tagName === "SELECT") return;
      const xs = a.points.map((p) => p[0]);
      const ys = a.points.map((p) => p[1]);
      cam.x = (Math.min(...xs) + Math.max(...xs)) / 2;
      cam.y = (Math.min(...ys) + Math.max(...ys)) / 2;
      dirty = true;
    });
    ul.appendChild(li);
  });
}

// ---------- spell areas ----------

const TPL_SHAPES = { "tpl-cone": "cone", "tpl-circle": "circle", "tpl-square": "square", "tpl-line": "line" };
const TPL_NAMES = { cone: t("Viertelkreis"), circle: t("Kreis"), square: t("Quadrat"), line: t("Linie") };
const TPL_SIZE_LABELS = { cone: t("Länge"), circle: t("Radius"), square: t("Seite"), line: t("Länge") };
// Sizes in feet for the next new area of each shape; edited in the panel while nothing is selected.
const tplDefaults = { cone: { size: 15 }, circle: { size: 20 }, square: { size: 10 }, line: { size: 30, width: 5 } };
// New cones and lines point where the last one was aimed.
let tplAngle = 0;
// Name of the spell picked in the search; new areas carry it until another tool is chosen.
let spellLabel = null;
let selectedTemplateId = null;
const hitCtx = document.createElement("canvas").getContext("2d");

// German rule books count 1.5 m per 5 ft square.
const feetToMeters = (feet) => String(Math.round(feet * 3) / 10).replace(".", ",");
const turns = (t) => t.shape === "cone" || t.shape === "line";

function selectedTemplate() {
  return scene && scene.templates.find((t) => t.id === selectedTemplateId);
}

function selectTemplate(id) {
  selectedTemplateId = id;
  if (id && selectedTokenId) {
    selectedTokenId = null;
    renderTokens();
  }
  renderTemplateEditor();
  dirty = true;
}

// Far end of a cone or line, where it is grabbed to turn around its tip or start.
function templateHandle(t) {
  if (!turns(t)) return null;
  const len = feetToPx(t.size, scene.grid_size);
  return [t.x + Math.cos(t.angle) * len, t.y + Math.sin(t.angle) * len];
}

function handleAt(p) {
  const t = selectedTemplate();
  const h = t && templateHandle(t);
  return h && Math.hypot(p[0] - h[0], p[1] - h[1]) <= 12 / cam.scale ? t : null;
}

function templateAt(p) {
  for (let i = scene.templates.length - 1; i >= 0; i--) {
    const t = scene.templates[i];
    if (hitCtx.isPointInPath(templatePath(t, scene.grid_size), p[0], p[1])) return t;
  }
  return null;
}

function startTemplateMove(t, p) {
  selectTemplate(t.id);
  gesture = { kind: "tpl-move", tpl: t, offset: [t.x - p[0], t.y - p[1]] };
}

// Spell areas snap to a half-cell lattice: cell corners, edge midpoints and cell centres.
function snapTemplate(t) {
  const h = scene.grid_size / 2;
  t.x = scene.grid_ox + Math.round((t.x - scene.grid_ox) / h) * h;
  t.y = scene.grid_oy + Math.round((t.y - scene.grid_oy) / h) * h;
}

function aimTemplate(t, p, steps) {
  let a = Math.atan2(p[1] - t.y, p[0] - t.x);
  if (steps) a = Math.round(a / (Math.PI / 12)) * (Math.PI / 12);
  t.angle = a;
}

function roundTemplate(t) {
  const [x, y] = roundPt([t.x, t.y]);
  return { ...t, x, y, angle: Math.round(t.angle * 10000) / 10000 };
}

function renderTemplateEditor() {
  const tpl = selectedTemplate();
  const shape = tpl ? tpl.shape : TPL_SHAPES[tool] || "cone";
  const values = tpl || tplDefaults[shape];
  $("tpl-size-label").textContent = TPL_SIZE_LABELS[shape];
  if (document.activeElement !== $("tpl-size")) $("tpl-size").value = values.size;
  if (document.activeElement !== $("tpl-width")) $("tpl-width").value = values.width || 5;
  // A label in a .row is display:flex, which would override the hidden attribute.
  $("tpl-width-wrap").style.display = shape === "line" ? "" : "none";
  const cells = Math.round((values.size / 5) * 10) / 10;
  const name = tpl ? tpl.label : spellLabel;
  $("tpl-info").textContent = `${tpl ? t("Ausgewählt") : spellLabel ? t("Bereit, auf die Karte klicken") : t("Neu")}: `
    + `${name ? `${name}, ` : ""}${TPL_NAMES[shape]}, ${TPL_SIZE_LABELS[shape]} `
    + `${feetToMeters(values.size)} m = ${String(cells).replace(".", ",")} ${cells === 1 ? t("Feld") : t("Felder")}`;
  $("tpl-editor").hidden = !tpl;
  if (tpl) $("tpl-on-player").checked = tpl.on_player !== false;
  // A selected area on the map: its editor must be visible, also if the section was folded.
  if (tpl) $("spell-details").open = true;
}

function changeTemplateSize(key) {
  const v = Number($(`tpl-${key}`).value);
  const t = selectedTemplate();
  if (v > 0 && v <= 1000) {
    if (t) {
      api("PATCH", `api/scenes/${scene.id}/templates/${t.id}`, { [key]: v });
    } else {
      tplDefaults[TPL_SHAPES[tool] || "cone"][key] = v;
    }
  }
  renderTemplateEditor();
}
$("tpl-size").addEventListener("change", () => changeTemplateSize("size"));
$("tpl-width").addEventListener("change", () => changeTemplateSize("width"));
$("tpl-on-player").addEventListener("change", () => {
  const t = selectedTemplate();
  if (t) api("PATCH", `api/scenes/${scene.id}/templates/${t.id}`, { on_player: $("tpl-on-player").checked });
});
$("tpl-delete").addEventListener("click", () => {
  const t = selectedTemplate();
  if (!t) return;
  selectTemplate(null);
  api("DELETE", `api/scenes/${scene.id}/templates/${t.id}`);
});
// Spell search in the combat tracker's library; picking a spell readies its area for placing.
let spellQuery = 0;
let spellTimer;

async function searchSpells() {
  const q = $("spell-search").value.trim();
  const ul = $("spell-results");
  const query = ++spellQuery;
  if (q.length < 2) {
    ul.innerHTML = "";
    return;
  }
  let results;
  try {
    const resp = await fetch(`api/spells?q=${encodeURIComponent(q)}`);
    const body = await resp.json();
    if (!resp.ok) throw new Error(body.detail);
    results = body;
  } catch (err) {
    if (query === spellQuery) ul.innerHTML = `<li class="no-area muted small">${t("Zauber-Bibliothek nicht erreichbar: {error}", { error: err.message })}</li>`;
    return;
  }
  // An older, slower search must not overwrite the answer to what is typed now.
  if (query !== spellQuery) return;
  ul.innerHTML = results.length ? "" : `<li class="no-area muted small">${t("Kein Zauber gefunden.")}</li>`;
  for (const s of results) {
    const li = document.createElement("li");
    li.innerHTML = '<span class="name"></span><span class="muted small"></span>';
    li.querySelector(".name").textContent = s.name;
    const a = s.area;
    const level = s.level === 0 ? t("Zaubertrick") : s.level != null ? `Grad ${s.level}` : "";
    const area = a
      ? `${TPL_NAMES[a.shape]}, ${TPL_SIZE_LABELS[a.shape]} ${a.size} ft${a.shape === "line" ? ` × ${a.width} ft` : ""} · ${feetToMeters(a.size)} m`
      : t("keine Fläche im Text");
    li.querySelector(".small").textContent = [level, area].filter(Boolean).join(" · ");
    li.title = a ? t("Aus dem Text: „{text}\"", { text: a.text }) : t("Die Beschreibung nennt keine Fläche.");
    li.classList.toggle("no-area", !a);
    if (a) li.addEventListener("click", () => pickSpell(s));
    ul.appendChild(li);
  }
}

function pickSpell(s) {
  const a = s.area;
  tplDefaults[a.shape] = a.shape === "line" ? { size: a.size, width: a.width } : { size: a.size };
  selectTemplate(null);
  setTool(`tpl-${a.shape}`);
  spellLabel = s.name;
  renderTemplateEditor();
  $("spell-results").querySelectorAll("li").forEach((li) => li.classList.toggle("selected", li.querySelector(".name")?.textContent === s.name));
}

$("spell-search").addEventListener("input", () => {
  clearTimeout(spellTimer);
  spellTimer = setTimeout(searchSpells, 250);
});
$("spell-search").addEventListener("keydown", (ev) => {
  // Enter takes the first spell with an area.
  if (ev.key === "Enter") $("spell-results").querySelector("li:not(.no-area)")?.click();
});

$("btn-tpl-clear").addEventListener("click", () => {
  if (scene && scene.templates.length && confirm(t("Alle Zauberbereiche dieser Szene entfernen?"))) {
    selectTemplate(null);
    api("DELETE", `api/scenes/${scene.id}/templates`);
  }
});

// ---------- tokens ----------

function selectToken(id) {
  selectedTokenId = id;
  if (id && selectedTemplateId) {
    selectedTemplateId = null;
    renderTemplateEditor();
  }
  renderTokens();
  dirty = true;
}

function renderTokens() {
  const ul = $("token-list");
  ul.innerHTML = "";
  // .wide sets display, which would override the hidden attribute.
  $("btn-tokens-clear-encounter").style.display =
    scene && scene.tokens.some((tok) => tok.encounter_id != null && tok.encounter_id === trackerState.encounter_id) ? "" : "none";
  if (!scene) return;
  for (const tok of scene.tokens) {
    const st = trackerStatus(tok);
    const li = document.createElement("li");
    li.classList.toggle("selected", tok.id === selectedTokenId);
    li.classList.toggle("current", !!st.current);
    li.classList.toggle("dead", !!st.dead);
    li.innerHTML = `<span class="dot"></span><span class="name"></span><span class="muted small"></span>`;
    li.querySelector(".dot").style.background = tok.color;
    li.querySelector(".name").textContent = tok.name;
    li.querySelector(".small").textContent = st.prepared
      ? `⏳ ${encounterName(tok.encounter_id)}`
      : [tok.vision ? "👁" : "", !tok.on_player ? t("Miniatur") : st.hidden ? t("versteckt") : ""].filter(Boolean).join(" ");
    if (st.prepared) li.querySelector(".small").title = t("Vorbereitet für diesen Encounter, auf dem Beamer erst, wenn er läuft");
    else if (tok.vision) li.querySelector(".small").title = t("Sicht an");
    li.classList.toggle("prepared", !!st.prepared);
    li.addEventListener("click", () => {
      selectToken(tok.id);
      cam.x = tok.x;
      cam.y = tok.y;
    });
    ul.appendChild(li);
  }
  renderTokenEditor();
}

function selectedToken() {
  return scene && scene.tokens.find((t) => t.id === selectedTokenId);
}

function renderTokenEditor() {
  const tok = selectedToken();
  $("token-editor").hidden = !tok;
  if (!tok) return;
  if (document.activeElement !== $("tok-name")) $("tok-name").value = tok.name;
  $("tok-size").value = String(tok.size);
  $("tok-color").value = tok.color;
  $("tok-on-player").checked = !!tok.on_player;
  // Sight only for player characters; a token that still has it (e.g. after an encounter change) can switch it off.
  const player = trackerState.combatants.some((c) => c.id === tok.combatant_id && c.kind === "pc");
  // .row sets display:flex, which would override the hidden attribute.
  $("tok-vision-row").style.display = player || tok.vision ? "" : "none";
  $("tok-vision").checked = !!tok.vision;
  // Darkvision matters for tokens that see; empty field: from the character sheet.
  $("tok-darkvision-row").style.display = tok.vision ? "" : "none";
  if (document.activeElement !== $("tok-darkvision")) $("tok-darkvision").value = tok.darkvision ?? "";
  const auto = scene.light ? scene.light.viewers.find((v) => v.id === tok.id) : null;
  $("tok-darkvision-auto").textContent = tok.darkvision == null && auto ? t("(Charakterblatt: {n} ft)", { n: auto.range }) : "";
  const sel = $("tok-combatant");
  sel.innerHTML = `<option value="">${t("– nicht verknüpft –")}</option>`;
  const options = [...trackerState.combatants];
  // Keep a stale link visible even when that encounter is no longer on the tracker display.
  if (tok.combatant_id != null && !options.some((c) => c.id === tok.combatant_id)) {
    options.push({ id: tok.combatant_id, name: `#${tok.combatant_id} ${t("(anderer Encounter)")}` });
  }
  for (const c of options) {
    const opt = document.createElement("option");
    opt.value = c.id;
    opt.textContent = c.name;
    sel.appendChild(opt);
  }
  sel.value = tok.combatant_id == null ? "" : String(tok.combatant_id);
}

function patchToken(fields) {
  const t = selectedToken();
  return t ? api("PATCH", `api/tokens/${t.id}`, fields) : Promise.resolve();
}

$("tok-name").addEventListener("change", () => patchToken({ name: $("tok-name").value }));
$("tok-size").addEventListener("change", () => {
  const t = selectedToken();
  const size = Number($("tok-size").value);
  const [x, y] = snapToGrid(t.x, t.y, size);
  patchToken({ size, x, y });
});
$("tok-color").addEventListener("change", () => patchToken({ color: $("tok-color").value }));
$("tok-on-player").addEventListener("change", () => patchToken({ on_player: $("tok-on-player").checked }));
$("tok-darkvision").addEventListener("change", () => {
  const v = $("tok-darkvision").value.trim();
  patchToken({ darkvision: v === "" ? null : Math.max(0, Math.round(Number(v) || 0)) });
});
$("tok-vision").addEventListener("change", async () => {
  try {
    await patchToken({ vision: $("tok-vision").checked });
  } catch {
    renderTokenEditor();
  }
});
$("tok-combatant").addEventListener("change", () => {
  const id = $("tok-combatant").value;
  const c = trackerState.combatants.find((c) => String(c.id) === id);
  const fields = { combatant_id: id ? Number(id) : null };
  const t = selectedToken();
  // Take over name and portrait from the tracker if the token has none of its own yet.
  if (c && /^Token \d+$/.test(t.name)) fields.name = c.name;
  if (c && c.avatar && !t.image) fields.image = c.avatar;
  patchToken(fields);
});
$("tok-image").addEventListener("change", async (ev) => {
  const file = ev.target.files[0];
  ev.target.value = "";
  if (!file) return;
  const res = await api("POST", `api/token-images?filename=${encodeURIComponent(file.name)}`, file, true);
  patchToken({ image: res.url });
});
$("tok-image-clear").addEventListener("click", () => patchToken({ image: null }));
$("tok-delete").addEventListener("click", async () => {
  const t = selectedToken();
  if (!t) return;
  selectedTokenId = null;
  await api("DELETE", `api/tokens/${t.id}`);
});
$("btn-tokens-from-tracker").addEventListener("click", async () => {
  const res = await api("POST", `api/scenes/${scene.id}/tokens/from-tracker`);
  if (res.added === 0) alert(t("Alle Kämpfer des Tracker-Encounters haben schon einen Token."));
});
$("btn-tokens-clear-encounter").addEventListener("click", async () => {
  if (!scene || trackerState.encounter_id == null) return;
  if (!confirm(t("Die Monster-Tokens von „{name}“ entfernen? Die Gruppe und vorbereitete Kämpfe bleiben.",
    { name: trackerState.encounter }))) return;
  selectedTokenId = null;
  await api("DELETE", `api/scenes/${scene.id}/tokens/encounter`);
});
$("btn-tokens-clear").addEventListener("click", async () => {
  if (!scene || !confirm(t("Alle Tokens dieser Szene entfernen?"))) return;
  selectedTokenId = null;
  await api("DELETE", `api/scenes/${scene.id}/tokens`);
});

// ---------- beamer and table setup ----------

function renderSettings() {
  if (!settings) return;
  const live = scene && settings.active_scene_id === scene.id;
  $("btn-show-scene").textContent = live ? t("✓ Läuft auf dem Beamer") : t("Diese Szene auf Beamer zeigen");
  $("btn-show-scene").classList.toggle("primary", !live);
  const active = scenes.find((s) => s.id === settings.active_scene_id);
  $("beamer-scene").textContent = live ? "" : t("Auf dem Beamer: {name}", { name: active ? active.name : t("nichts") });
  $("btn-blackout").classList.toggle("on", settings.blackout);
  $("btn-title").classList.toggle("on", settings.title_screen);
  $("btn-calibrate").classList.toggle("on", settings.calibrate);
  $("rot-label").textContent = `${settings.rotation}°`;
  if (document.activeElement !== $("ppi")) $("ppi").value = settings.ppi;
  if (document.activeElement !== $("fog-color")) $("fog-color").value = settings.fog_color;
  $("strip-enabled").checked = settings.tracker_strip;
  if (document.activeElement !== $("strip-px")) $("strip-px").value = settings.tracker_strip_px;
  $("strip-info").textContent = trackerState.display_url
    ? `Quelle: ${trackerState.display_url}`
    : t("TRACKER_DISPLAY_URL ist nicht gesetzt.");
  $("handout-enabled").checked = settings.handout_overlay;
  $("compass-corner").value = settings.compass_corner;
  renderSceneList();
  renderBeamerImages();
  dirty = true;
}

const patchSettings = (fields) => api("PATCH", "api/settings", fields);

// ---------- beamer image instead of battlemap ----------

function renderBeamerImages() {
  if (!settings) return;
  $("btn-show-battlemap").hidden = settings.active_beamer_image_id == null;
  const ul = $("beamer-image-list");
  ul.innerHTML = "";
  for (const img of beamerImages) {
    const active = settings.active_beamer_image_id === img.id;
    const li = document.createElement("li");
    li.classList.toggle("selected", active);
    li.innerHTML = `<img class="thumb" src="${img.url}" alt="" />` +
      `<span class="name"></span>${active ? `<span class="live">${t("● Beamer")}</span>` : `<button title="${t("Auf Beamer zeigen")}">▶</button>`}` +
      `<button title="${t("Umbenennen")}">✎</button><button class="danger" title="${t("Löschen")}">✕</button>`;
    li.querySelector(".name").textContent = img.name;
    const buttons = [...li.querySelectorAll("button")];
    if (!active) {
      const show = buttons.shift();
      show.addEventListener("click", () => patchSettings({ active_beamer_image_id: img.id }));
    }
    const [rename, del] = buttons;
    rename.addEventListener("click", async () => {
      const name = prompt(t("Neuer Name:"), img.name);
      if (name) await api("PATCH", `api/beamer-images/${img.id}`, { name });
    });
    del.addEventListener("click", async () => {
      if (!confirm(t("Bild „{name}\" löschen?", { name: img.name }))) return;
      await api("DELETE", `api/beamer-images/${img.id}`);
    });
    ul.appendChild(li);
  }
}

$("btn-show-battlemap").addEventListener("click", () => patchSettings({ active_beamer_image_id: null }));

$("new-beamer-images").addEventListener("change", async (ev) => {
  const files = [...ev.target.files];
  ev.target.value = "";
  for (const file of files) {
    const name = file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ");
    await api("POST", `api/beamer-images?filename=${encodeURIComponent(file.name)}&name=${encodeURIComponent(name)}`,
      file, true);
  }
});

$("btn-show-scene").addEventListener("click", () => scene && patchSettings({ active_scene_id: scene.id }));
$("btn-blackout").addEventListener("click", () => patchSettings({ blackout: !settings.blackout }));
$("btn-title").addEventListener("click", () => patchSettings({ title_screen: !settings.title_screen }));
$("btn-calibrate").addEventListener("click", () => patchSettings({ calibrate: !settings.calibrate }));
$("btn-reset-keystone").addEventListener("click", () => patchSettings({ reset_keystone: true }));
$("rot-left").addEventListener("click", () => patchSettings({ rotation: settings.rotation - 90 }));
$("rot-right").addEventListener("click", () => patchSettings({ rotation: settings.rotation + 90 }));
$("ppi").addEventListener("change", () => {
  const v = Number($("ppi").value);
  if (v >= 5) patchSettings({ ppi: v });
});
$("strip-enabled").addEventListener("change", () => patchSettings({ tracker_strip: $("strip-enabled").checked }));
$("handout-enabled").addEventListener("change", () => patchSettings({ handout_overlay: $("handout-enabled").checked }));
$("strip-px").addEventListener("change", () => {
  const v = Math.round(Number($("strip-px").value));
  if (v >= 60 && v <= 600) patchSettings({ tracker_strip_px: v });
});
// The beamer follows while the colour is being picked; a short pause between the saves.
let fogColorTimer = 0;
$("fog-color").addEventListener("input", () => {
  clearTimeout(fogColorTimer);
  fogColorTimer = setTimeout(() => patchSettings({ fog_color: $("fog-color").value }), 150);
});
$("fog-color-reset").addEventListener("click", () => patchSettings({ fog_color: "#34363a" }));
$("ppi-down").addEventListener("click", () => patchSettings({ ppi: Math.round((settings.ppi - 0.5) * 10) / 10 }));
$("ppi-up").addEventListener("click", () => patchSettings({ ppi: Math.round((settings.ppi + 0.5) * 10) / 10 }));

const setZoom = (z) => api("PATCH", `api/scenes/${scene.id}`, { view_zoom: Math.round(z * 1000) / 1000 });
$("zoom-in").addEventListener("click", () => setZoom(scene.view_zoom * 1.25));
$("zoom-out").addEventListener("click", () => setZoom(scene.view_zoom * 0.8));
$("zoom-reset").addEventListener("click", () => setZoom(1));
$("btn-center-view").addEventListener("click", () => api("PATCH", `api/scenes/${scene.id}`, { view_x: cam.x, view_y: cam.y }));

// ---------- tracker ----------

function renderTracker() {
  const badge = $("tracker-badge");
  const tr = trackerState;
  badge.className = `badge ${tr.configured ? (tr.ok ? "ok" : "err") : ""}`;
  badge.textContent = !tr.configured ? t("Tracker: aus") : !tr.ok ? t("Tracker: nicht erreichbar") : tr.encounter ? `⚔ ${tr.encounter} · ${t("Runde {n}", { n: tr.round })}` : t("Tracker: kein Encounter");
  $("tracker-info").textContent = !tr.configured
    ? t("TRACKER_URL ist nicht gesetzt.")
    : !tr.ok ? t("Der Combat Tracker antwortet nicht.") : tr.encounter ? tr.encounter : t("Im Tracker einen Encounter in die Anzeige übernehmen.");
  // Running encounter: its name is in the select above already, the line is only for problems.
  $("tracker-info").hidden = !!(tr.configured && tr.ok && tr.encounter);
  $("tracker-round").textContent = tr.encounter ? t("Runde {n}", { n: tr.round }) : "";
  $("tracker-controls").hidden = !tr.encounter;
  // .row sets display:flex, which would override the hidden attribute.
  $("tracker-encounter-row").style.display = tr.configured && tr.ok ? "" : "none";
  // A switch made in the tracker itself, or an encounter created there, needs a fresh list.
  if (tr.ok && (trackerEncounters === null || tr.encounter_id !== listedEncounterId)) loadTrackerEncounters();
  renderEncounterSelect();
  renderCombatants();
  syncNotes();
}

// Campaigns with their encounters, as the tracker lists them; null until loaded.
let trackerEncounters = null;
let listedEncounterId = null;
let encountersLoading = false;

async function loadTrackerEncounters() {
  if (encountersLoading) return;
  encountersLoading = true;
  listedEncounterId = trackerState.encounter_id;
  try {
    const resp = await fetch("api/tracker/encounters", { cache: "no-store" });
    if (resp.ok) trackerEncounters = await resp.json();
  } catch {
    // Keep the old list; the badge already says when the tracker is unreachable.
  } finally {
    encountersLoading = false;
  }
  renderEncounterSelect();
  renderTokens();  // prepared tokens are listed with their encounter's name
  syncNotes();
}

function renderEncounterSelect() {
  const sel = $("tracker-encounter");
  if (document.activeElement === sel) return;
  const current = trackerState.encounter_id;
  sel.innerHTML = "";
  if (current == null) sel.appendChild(new Option(t("– Encounter wählen –"), ""));
  const campaigns = (trackerEncounters || []).filter((c) => c.encounters.length);
  for (const camp of campaigns) {
    // Only group by campaign when there is more than one.
    const parent = campaigns.length > 1 ? sel.appendChild(Object.assign(document.createElement("optgroup"), { label: camp.name })) : sel;
    for (const e of camp.encounters) parent.appendChild(new Option(e.name, e.id));
  }
  if (current != null && ![...sel.options].some((o) => Number(o.value) === current)) {
    sel.prepend(new Option(trackerState.encounter || `Encounter ${current}`, current));
  }
  sel.value = current == null ? "" : String(current);
}

$("tracker-encounter").addEventListener("change", async () => {
  const sel = $("tracker-encounter");
  const id = Number(sel.value);
  sel.blur();
  if (!id || id === trackerState.encounter_id) return;
  try {
    await api("PUT", "api/tracker/encounter", { encounter_id: id });
  } catch {
    renderEncounterSelect();
  }
});
$("btn-encounters-reload").addEventListener("click", loadTrackerEncounters);
document.querySelector('button[data-panel="tracker"]').addEventListener("click", loadTrackerEncounters);

// Combatant whose editor (HP, temp HP, conditions) is unfolded.
let openCombatantId = null;
// Re-rendering would wipe what is being typed into the HP field; catch up on blur instead.
let combatantRenderPending = false;
// Turn the list last scrolled to.
let shownTurnId = null;

const conditions = () => (typeof CONDITIONS !== "undefined" ? CONDITIONS : []);
const conditionKey = (tag) => (typeof conditionFor === "function" ? conditionFor(tag)?.key : null) || tag;
const conditionName = (tag) => (typeof conditionLabel === "function" ? conditionLabel(tag) : tag);
function conditionIcon(tag) {
  if (typeof conditionIconSvg === "function") return conditionIconSvg(tag);
  const span = document.createElement("span");
  span.textContent = String(tag).charAt(0).toUpperCase();
  return span.outerHTML;
}

function patchCombatant(id, body) {
  return api("PATCH", `api/tracker/combatants/${id}`, body);
}

function renderCombatants() {
  const ul = $("tracker-list");
  if (ul.contains(document.activeElement) && document.activeElement.matches("input")) {
    combatantRenderPending = true;
    return;
  }
  combatantRenderPending = false;
  const tr = trackerState;
  ul.innerHTML = "";
  for (const c of tr.combatants) {
    const li = document.createElement("li");
    const open = c.id === openCombatantId;
    li.className = "combatant";
    li.classList.toggle("current", c.id === tr.current_combatant_id);
    li.classList.toggle("dead", c.current_hp <= 0);
    li.classList.toggle("hidden-monster", !!c.is_hidden);
    li.classList.toggle("open", open);
    const token = scene && scene.tokens.find((tok) => tok.combatant_id === c.id);
    const hpPct = c.max_hp > 0 ? Math.max(0, Math.min(100, (c.current_hp / c.max_hp) * 100)) : 0;
    li.innerHTML = `
      <div class="c-head">
        <input type="number" class="c-init" title="${t("Initiative")}" placeholder="–" />
        <span class="c-name"></span>
        ${c.kind === "monster" ? `<button class="c-stats" title="${t("Werte in eigenem Fenster")}">📖</button>` : ""}
        <span class="c-hp"></span>
      </div>
      <div class="c-bar ${hpPct <= 25 ? "critical" : hpPct <= 50 ? "low" : ""}"><div style="width:${hpPct}%"></div></div>
      <div class="c-tags"></div>`;
    const init = li.querySelector(".c-init");
    init.value = c.initiative ?? "";
    init.addEventListener("click", (ev) => ev.stopPropagation());
    init.addEventListener("change", () => {
      const v = parseInt(init.value, 10);
      if (Number.isNaN(v)) init.value = c.initiative ?? "";
      else patchCombatant(c.id, { initiative: v });
    });
    init.addEventListener("blur", () => combatantRenderPending && setTimeout(renderCombatants));
    const noToken = scene && !token;
    const nameEl = li.querySelector(".c-name");
    nameEl.textContent = `${c.is_boss ? "👑 " : ""}${c.is_hidden ? "👁‍🗨 " : ""}${c.name}`;
    // Player characters at a glance: a small figure right after the name.
    if (c.kind === "pc") {
      const pc = document.createElement("span");
      pc.className = "c-pc";
      pc.title = t("Spieler");
      pc.innerHTML = `<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="4.6" r="3"/><path d="M2.2 15c0-3.4 2.6-5.6 5.8-5.6s5.8 2.2 5.8 5.6z"/></svg>`;
      nameEl.appendChild(pc);
    }
    if (noToken) nameEl.append(" ·");
    nameEl.title = noToken ? t("Kein Token auf dieser Karte") : "";
    li.querySelector(".c-stats")?.addEventListener("click", (ev) => { ev.stopPropagation(); openStats(c.id); });
    li.querySelector(".c-hp").textContent = `${c.current_hp}/${c.max_hp}${c.temp_hp > 0 ? ` +${c.temp_hp}` : ""}${c.ac != null ? ` · ${t("RK")} ${c.ac}` : ""}`;

    // Active conditions as icons; click removes, like in the tracker.
    const tags = li.querySelector(".c-tags");
    for (const tag of c.status_effects) {
      const s = document.createElement("span");
      s.className = "c-tag";
      s.innerHTML = conditionIcon(tag);
      s.title = t("{name}, klicken zum Entfernen", { name: conditionName(tag) });
      s.addEventListener("click", (ev) => {
        ev.stopPropagation();
        patchCombatant(c.id, { status_effects: c.status_effects.filter((x) => x !== tag) });
      });
      tags.appendChild(s);
    }

    li.querySelector(".c-head").addEventListener("click", () => {
      openCombatantId = open ? null : c.id;
      if (!open && token) {
        selectToken(token.id);
        cam.x = token.x;
        cam.y = token.y;
        dirty = true;
      }
      renderCombatants();
    });
    if (open) li.appendChild(combatantEditor(c));
    ul.appendChild(li);
  }
  // Follow the turn, so whoever acts is always in view.
  if (tr.current_combatant_id !== shownTurnId) {
    shownTurnId = tr.current_combatant_id;
    ul.querySelector(".combatant.current")?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }
}

function combatantEditor(c) {
  const box = document.createElement("div");
  box.className = "c-editor";
  box.innerHTML = `
    <div class="c-row">
      <span class="c-label">${t("TP")}</span>
      <button data-hp="-5">−5</button><button data-hp="-1">−1</button>
      <input type="number" class="c-amount" min="0" placeholder="${t("Wert")}" title="${t("Enter = Schaden")}" />
      <button data-hp="1">+1</button><button data-hp="5">+5</button>
    </div>
    <div class="c-row">
      <span class="c-label"></span>
      <button class="c-damage danger">${t("Schaden")}</button>
      <button class="c-heal">${t("Heilen")}</button>
    </div>
    <div class="c-row">
      <span class="c-label">${t("Temp")}</span>
      <button data-temp="-5">−5</button><button data-temp="-1">−1</button>
      <span class="c-temp"></span>
      <button data-temp="1">+1</button><button data-temp="5">+5</button>
    </div>
    <div class="c-row c-flags">
      <label><input type="checkbox" data-flag="is_hidden" /> ${t("Für Spieler verborgen")}</label>
      <label><input type="checkbox" data-flag="is_boss" /> ${t("Boss")}</label>
    </div>
    ${c.kind === "monster" ? `<div class="c-row c-sound">
      <span class="c-label" title="${t("Spielt auf dem Beamer, wenn ein Monster dieses Namens am Zug ist (nicht, solange es verborgen ist).")}">🔊</span>
      <select aria-label="${t("Sound am Zug")}"></select>
    </div>` : ""}
    <div class="c-conditions"></div>`;
  if (c.kind === "monster") {
    // For every monster of this name, whatever its number (audio.monster_key).
    const key = monsterKey(c.name);
    const sel = box.querySelector(".c-sound select");
    audioOptions(sel, ["effect", "ambience", "music"], ((settings && settings.audio_monsters) || {})[key], t("— kein Sound am Zug —"));
    sel.addEventListener("change", () =>
      api("PATCH", "api/audio-monsters", { name: c.name, audio_id: sel.value ? Number(sel.value) : null }));
  }
  box.querySelector(".c-temp").textContent = c.temp_hp || 0;
  box.querySelectorAll("[data-hp]").forEach((b) => b.addEventListener("click", () => patchCombatant(c.id, { hp_delta: Number(b.dataset.hp) })));
  box.querySelectorAll("[data-temp]").forEach((b) => b.addEventListener("click", () => patchCombatant(c.id, { temp_hp_delta: Number(b.dataset.temp) })));

  const amount = box.querySelector(".c-amount");
  const applyAmount = (sign) => {
    const v = parseInt(amount.value, 10);
    if (!(v > 0)) return;
    amount.value = "";
    amount.blur();
    patchCombatant(c.id, { hp_delta: sign * v });
  };
  box.querySelector(".c-damage").addEventListener("click", () => applyAmount(-1));
  box.querySelector(".c-heal").addEventListener("click", () => applyAmount(1));
  amount.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") applyAmount(ev.shiftKey ? 1 : -1);
  });
  amount.addEventListener("blur", () => combatantRenderPending && setTimeout(renderCombatants));

  box.querySelectorAll("[data-flag]").forEach((cb) => {
    cb.checked = !!c[cb.dataset.flag];
    cb.addEventListener("change", () => patchCombatant(c.id, { [cb.dataset.flag]: cb.checked }));
  });

  const active = new Set(c.status_effects.map(conditionKey));
  const grid = box.querySelector(".c-conditions");
  for (const cond of conditions()) {
    const b = document.createElement("button");
    b.className = "c-cond";
    b.classList.toggle("on", active.has(cond.key));
    b.innerHTML = conditionIcon(cond.key);
    b.title = cond.label;
    b.addEventListener("click", () => {
      // Drop every tag for this condition (also old free-text spellings), keep the rest in order.
      const others = c.status_effects.filter((x) => conditionKey(x) !== cond.key);
      patchCombatant(c.id, { status_effects: active.has(cond.key) ? others : [...others, cond.key] });
    });
    grid.appendChild(b);
  }
  if (!grid.children.length) grid.innerHTML = `<span class="muted small">${t("Zustände nicht geladen (Tracker nicht erreichbar).")}</span>`;
  return box;
}

$("btn-turn-next").addEventListener("click", () => api("POST", "api/tracker/turn/next"));
$("btn-turn-prev").addEventListener("click", () => api("POST", "api/tracker/turn/prev"));
$("btn-roll-init").addEventListener("click", () => api("POST", "api/tracker/turn/roll-initiative"));
$("btn-tracker-start").addEventListener("click", () => {
  if (confirm(t("Encounter starten? Monster bekommen volle Trefferpunkte, ihre Zustände fallen weg, Runde 1 beginnt beim Ersten in der Reihenfolge. Die Initiative bleibt."))) {
    api("POST", "api/tracker/start");
  }
});

// ---------- stats windows ----------
// A monster's sheet in a window of its own over the map, until it is closed; several at once, dragged
// by their title bar. A second click on 📖 brings the open one to the front.

const statWindows = new Map();
let statZ = 900;
let statCascade = 0;

async function openStats(id) {
  const open = statWindows.get(id);
  if (open) { open.style.zIndex = ++statZ; return; }
  let c;
  try {
    c = await api("GET", `api/tracker/combatants/${id}`);
  } catch (err) {
    alert(err.message);
    return;
  }
  const win = document.createElement("div");
  win.className = "stat-win";
  win.innerHTML = `<div class="stat-win-head"><b></b><button class="ghost small" title="${t("Schliessen")}">✕</button></div>
    <div class="stat-win-body">${typeof renderCharSheet === "function" ? renderCharSheet(c, c.kind) : ""}</div>`;
  win.querySelector("b").textContent = c.name;
  markSpells(win.querySelector(".stat-win-body"), c.spells || []);
  const off = (statCascade++ % 6) * 28;
  win.style.left = `${Math.max(10, window.innerWidth - 520 - off)}px`;
  win.style.top = `${80 + off}px`;
  win.style.zIndex = ++statZ;
  const close = () => {
    win.remove();
    statWindows.delete(id);
    if (spellTip && !document.body.contains(spellTip.ref)) spellTip.hidden = true;
  };
  win.querySelector(".stat-win-head button").addEventListener("click", close);
  win.addEventListener("pointerdown", () => { win.style.zIndex = ++statZ; });
  // Scrolling the sheet must not zoom the map below.
  win.addEventListener("wheel", (ev) => ev.stopPropagation());
  const head = win.querySelector(".stat-win-head");
  head.addEventListener("pointerdown", (ev) => {
    if (ev.button !== 0 || ev.target.closest("button")) return;
    head.setPointerCapture(ev.pointerId);
    const start = [ev.clientX - win.offsetLeft, ev.clientY - win.offsetTop];
    const move = (e) => {
      win.style.left = `${Math.min(Math.max(0, e.clientX - start[0]), window.innerWidth - 60)}px`;
      win.style.top = `${Math.min(Math.max(0, e.clientY - start[1]), window.innerHeight - 40)}px`;
    };
    const up = () => { head.removeEventListener("pointermove", move); head.removeEventListener("pointerup", up); };
    head.addEventListener("pointermove", move);
    head.addEventListener("pointerup", up);
  });
  document.body.append(win);
  statWindows.set(id, win);
}
// The spells in a monster's spell lists (the server found them in the library): underlined, hovering one
// shows what it does. Only in the Spellcasting entries, so "Schild" in the armour stays plain.
function markSpells(body, spells) {
  if (!spells.length) return;
  const byText = new Map(spells.map((s) => [s.text.toLowerCase(), s.spell]));
  const names = [...byText.keys()].sort((a, b) => b.length - a.length)
    .map((n) => n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const re = new RegExp(`(?<!\\p{L})(${names.join("|")})(?!\\p{L})`, "giu");
  for (const feat of body.querySelectorAll(".cs-feature")) {
    if (!/spell|zauber/i.test(feat.querySelector("b")?.textContent || "")) continue;
    const walker = document.createTreeWalker(feat, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) if (!walker.currentNode.parentElement.closest("b")) nodes.push(walker.currentNode);
    for (const node of nodes) {
      const text = node.nodeValue;
      const matches = [...text.matchAll(re)];
      if (!matches.length) continue;
      const frag = document.createDocumentFragment();
      let last = 0;
      for (const m of matches) {
        frag.append(text.slice(last, m.index));
        const span = document.createElement("span");
        span.className = "spell-ref";
        span.textContent = m[0];
        span.spell = byText.get(m[0].toLowerCase());
        frag.append(span);
        last = m.index + m[0].length;
      }
      frag.append(text.slice(last));
      node.replaceWith(frag);
    }
  }
  body.addEventListener("mouseover", (ev) => {
    const ref = ev.target.closest?.(".spell-ref");
    if (ref) showSpellTip(ref);
  });
  body.addEventListener("mouseout", (ev) => {
    if (ev.target.closest?.(".spell-ref")) hideSpellTip();
  });
  // Touch screens have no hover: a tap shows it, another one hides it.
  body.addEventListener("click", (ev) => {
    const ref = ev.target.closest?.(".spell-ref");
    if (!ref) return;
    if (spellTip?.ref === ref && !spellTip.hidden) { spellTip.hidden = true; return; }
    showSpellTip(ref);
  });
}

// One tip for all windows. Moving the mouse onto it keeps it open, to scroll a long description.
let spellTip = null;
let spellTipTimer = 0;
function showSpellTip(ref) {
  clearTimeout(spellTipTimer);
  if (!spellTip) {
    spellTip = document.createElement("div");
    spellTip.className = "spell-tip";
    spellTip.addEventListener("mouseenter", () => clearTimeout(spellTipTimer));
    spellTip.addEventListener("mouseleave", hideSpellTip);
    spellTip.addEventListener("wheel", (ev) => ev.stopPropagation());
    document.body.append(spellTip);
  }
  if (spellTip.ref !== ref) {
    spellTip.ref = ref;
    spellTip.innerHTML = spellPrintHtml(ref.spell);
    spellTip.scrollTop = 0;
  }
  spellTip.hidden = false;
  const r = ref.getBoundingClientRect();
  const w = spellTip.offsetWidth;
  const h = spellTip.offsetHeight;
  // Beside the window if there is room (the sheet stays readable), else below the name.
  const win = ref.closest(".stat-win").getBoundingClientRect();
  let left = win.left - w - 8 >= 0 ? win.left - w - 8 : win.right + 8 + w <= innerWidth ? win.right + 8 : r.left;
  let top = win.left - w - 8 >= 0 || win.right + 8 + w <= innerWidth ? r.top - 20 : r.bottom + 6;
  left = Math.max(6, Math.min(left, innerWidth - w - 6));
  top = Math.max(6, Math.min(top, innerHeight - h - 6));
  spellTip.style.left = `${left}px`;
  spellTip.style.top = `${top}px`;
}
function hideSpellTip() {
  clearTimeout(spellTipTimer);
  spellTipTimer = setTimeout(() => { if (spellTip) spellTip.hidden = true; }, 250);
}

$("btn-tracker-reset").addEventListener("click", () => {
  if (confirm(t("Runde und Zugreihenfolge zurücksetzen?"))) api("POST", "api/tracker/reset");
});

// ---------- notes on the map (DM only, never on the beamer) ----------

// A pin per note over the map; a click opens or closes its card, dragging moves it. The text is
// saved while typing. All of them can be hidden (per browser, Shift+K).
const notesLayer = $("notes-layer");
const NOTES_VISIBLE_KEY = "battlemap.notesVisible";
let notesVisible = true;
try { notesVisible = localStorage.getItem(NOTES_VISIBLE_KEY) !== "0"; } catch {}

function toggleNotesVisible() {
  notesVisible = !notesVisible;
  try { localStorage.setItem(NOTES_VISIBLE_KEY, notesVisible ? "1" : "0"); } catch {}
  syncNotes();
}
$("btn-notes-visible").addEventListener("click", toggleNotesVisible);

async function createNote(p) {
  const note = await api("POST", `api/scenes/${scene.id}/notes`, { x: Math.round(p[0]), y: Math.round(p[1]), text: "", open: true });
  // One note per click, as with spell areas; the new one is open to type into.
  setTool("select");
  if (!notesVisible) toggleNotesVisible();
  scene.notes = [...(scene.notes || []).filter((n) => n.id !== note.id), note];
  syncNotes();
  notesLayer.querySelector(`[data-id="${note.id}"] textarea`)?.focus();
}

// Encounter marker: which encounter, picked from the tracker's list.
function pickEncounter() {
  return new Promise((resolve) => {
    const campaigns = (trackerEncounters || []).filter((c) => c.encounters.length);
    if (!campaigns.length) {
      alert(t("Im Tracker gibt es noch keine Encounter."));
      resolve(null);
      return;
    }
    const d = document.createElement("dialog");
    d.className = "enc-pick";
    const groups = campaigns.map((c) => {
      const opts = c.encounters.map((e) => `<option value="${e.id}">${escapeHtml(e.name)}</option>`).join("");
      return campaigns.length > 1 ? `<optgroup label="${escapeHtml(c.name)}">${opts}</optgroup>` : opts;
    }).join("");
    d.innerHTML = `<form method="dialog"><h3>${t("Encounter-Marker")}</h3>
      <select name="enc" style="width:100%">${groups}</select>
      <div class="row" style="justify-content:flex-end;gap:6px;margin-top:10px">
        <button value="cancel" formnovalidate>${t("Abbrechen")}</button><button value="ok" class="primary">${t("Setzen")}</button></div></form>`;
    document.body.append(d);
    d.addEventListener("close", () => {
      const sel = d.querySelector("select");
      const id = Number(sel.value);
      const name = sel.selectedOptions[0]?.textContent || "";
      d.remove();
      resolve(d.returnValue === "ok" && id ? { id, name } : null);
    });
    d.showModal();
  });
}

async function createEncounterPin(p) {
  setTool("select");
  if (trackerEncounters === null) await loadTrackerEncounters();
  const enc = await pickEncounter();
  if (!enc) return;
  const note = await api("POST", `api/scenes/${scene.id}/notes`,
    { x: Math.round(p[0]), y: Math.round(p[1]), text: "", open: false, encounter_id: enc.id, encounter: enc.name });
  if (!notesVisible) toggleNotesVisible();
  scene.notes = [...(scene.notes || []).filter((n) => n.id !== note.id), note];
  syncNotes();
}

// The encounter's current name, as the tracker lists it (renamed since the marker was set).
function pinName(note) {
  const known = (trackerEncounters || []).some((c) => c.encounters.some((e) => e.id === note.encounter_id));
  return known || !note.encounter ? encounterName(note.encounter_id) : note.encounter;
}

async function showEncounter(note) {
  if (note.encounter_id !== trackerState.encounter_id) {
    try {
      await api("PUT", "api/tracker/encounter", { encounter_id: note.encounter_id });
    } catch (err) {
      alert(err.message);
      return;
    }
  }
  if (!document.querySelector('#rail [data-panel="tracker"]').classList.contains("open")) openPanel("tracker");
}

function noteElement(note) {
  const el = document.createElement("div");
  const isEnc = note.encounter_id != null;
  el.className = isEnc ? "note enc" : "note";
  el.dataset.id = note.id;
  el.innerHTML = isEnc
    ? `<button class="note-pin" title="${t("Encounter im Tracker zeigen · ziehen verschiebt · Rechtsklick löscht")}">⚔</button><span class="note-label"></span>`
    : `<button class="note-pin" title="${t("Notiz öffnen oder schliessen, ziehen zum Verschieben")}">📝</button>
    <div class="note-card">
      <textarea rows="4" placeholder="${t("Notiz (nur für dich)")}"></textarea>
      <div class="note-actions">
        <button class="note-close ghost">▾ ${t("Einklappen")}</button>
        <button class="note-delete ghost danger" title="${t("Notiz löschen")}">🗑</button>
      </div>
    </div>`;
  const pin = el.querySelector(".note-pin");
  const area = el.querySelector("textarea");
  const url = () => `api/scenes/${scene.id}/notes/${note.id}`;
  const current = () => (scene.notes || []).find((x) => x.id === note.id);

  pin.addEventListener("pointerdown", (ev) => {
    if (ev.button !== 0) return;
    ev.preventDefault();
    const n = current();
    if (!n) return;
    pin.setPointerCapture(ev.pointerId);
    const start = [ev.clientX, ev.clientY];
    const from = [n.x, n.y];
    let moved = false;
    const move = (e) => {
      const dx = e.clientX - start[0];
      const dy = e.clientY - start[1];
      if (!moved && Math.hypot(dx, dy) < 4) return;
      moved = true;
      n.x = from[0] + dx / cam.scale;
      n.y = from[1] + dy / cam.scale;
      placeNotes();
    };
    const up = () => {
      pin.removeEventListener("pointermove", move);
      pin.removeEventListener("pointerup", up);
      if (moved) {
        api("PATCH", url(), { x: Math.round(n.x), y: Math.round(n.y) });
      } else if (isEnc) {
        showEncounter(n);
      } else {
        n.open = !n.open;
        syncNotes();
        api("PATCH", url(), { open: n.open });
        if (n.open) area.focus();
      }
    };
    pin.addEventListener("pointermove", move);
    pin.addEventListener("pointerup", up);
  });
  if (isEnc) {
    pin.addEventListener("contextmenu", (ev) => {
      ev.preventDefault();
      if (confirm(t("Encounter-Marker „{name}“ entfernen? Der Encounter selbst bleibt.", { name: pinName(note) }))) api("DELETE", url());
    });
    return el;
  }

  let saveTimer = null;
  const save = () => {
    clearTimeout(saveTimer);
    const n = current();
    if (n && n.saved !== area.value) {
      n.saved = area.value;
      api("PATCH", url(), { text: area.value });
    }
  };
  area.addEventListener("input", () => {
    const n = current();
    if (n) n.text = area.value;
    clearTimeout(saveTimer);
    saveTimer = setTimeout(save, 500);
  });
  area.addEventListener("blur", save);
  area.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") el.querySelector(".note-close").click();
  });
  el.querySelector(".note-close").addEventListener("click", () => {
    save();
    const n = current();
    if (!n) return;
    n.open = false;
    syncNotes();
    api("PATCH", url(), { open: false });
  });
  el.querySelector(".note-delete").addEventListener("click", () => {
    if (!area.value.trim() || confirm(t("Diese Notiz löschen?"))) api("DELETE", url());
  });
  // Scrolling inside the card scrolls the text, not the map.
  el.addEventListener("wheel", (ev) => ev.stopPropagation());
  return el;
}

// Brings the pins in line with scene.notes without rebuilding them, so a card being typed in keeps
// its focus and caret when the server's update arrives.
function syncNotes() {
  const notes = scene && scene.map_url ? scene.notes || [] : [];
  notesLayer.hidden = !notesVisible;
  $("btn-notes-visible").classList.toggle("on", notesVisible);
  const ids = new Set(notes.map((n) => n.id));
  for (const el of [...notesLayer.children]) if (!ids.has(el.dataset.id)) el.remove();
  for (const note of notes) {
    let el = notesLayer.querySelector(`[data-id="${note.id}"]`);
    if (!el) notesLayer.append(el = noteElement(note));
    if (note.encounter_id != null) {
      el.classList.toggle("active", note.encounter_id === trackerState.encounter_id);
      el.querySelector(".note-label").textContent = pinName(note);
      continue;
    }
    el.classList.toggle("open", !!note.open);
    const area = el.querySelector("textarea");
    if (document.activeElement !== area && area.value !== note.text) area.value = note.text;
  }
  placeNotes();
}

function placeNotes() {
  if (!scene || notesLayer.hidden || !notesLayer.children.length) return;
  const rect = canvas.getBoundingClientRect();
  for (const el of notesLayer.children) {
    const n = (scene.notes || []).find((x) => x.id === el.dataset.id);
    if (!n) continue;
    el.style.left = `${(n.x - cam.x) * cam.scale + rect.width / 2}px`;
    el.style.top = `${(n.y - cam.y) * cam.scale + rect.height / 2}px`;
  }
}

// ---------- stream deck ----------

function renderRemoteList() {
  const base = new URL("api/remote", location.href).href;
  const entries = [
    [t("Blackout an/aus"), "/blackout"],
    [t("Titelbild an/aus"), "/title"],
    [t("Nächste Szene"), "/scene/next"],
    [t("Vorherige Szene"), "/scene/prev"],
    [t("Bereich 1 aufdecken (Nummer anpassen)"), "/area/1"],
    [t("Fog rückgängig"), "/fog/undo"],
    [t("Fog an/aus"), "/fog/toggle"],
    [t("Sichtlinien an/aus"), "/vision/toggle"],
    [t("Raster an/aus"), "/grid/toggle"],
    [t("Ausschnitt hoch / runter / links / rechts"), "/move/up?cells=5"],
    [t("Zoom rein / raus / 1:1"), "/zoom/in"],
    [t("Aktiven Kämpfer zentrieren"), "/center-current"],
    [t("Tracker: nächster Zug"), "/turn/next"],
    [t("Tracker: vorheriger Zug"), "/turn/prev"],
    [t("Tracker-Anzeige an/aus"), "/tracker-strip"],
    [t("Kalibrieren an/aus"), "/calibrate"],
    [t("Audio: alles stoppen"), "/audio/stop-all"],
    [t("Audio: Stimmung der Szene auf dem Beamer"), "/audio/mood/scene"],
    [t("Audio: Kampfmusik des Encounters in der Anzeige"), "/audio/combat/start"],
    [t("Audio: Kampfmusik beenden, vorherige Stimmung zurück"), "/audio/combat/end"],
    [t("Audio: Musik lauter / leiser (music, ambience, effect; up, down)"), "/audio/volume/music/up"],
    [t("Audio: Sound 1 starten/stoppen (Nummer anpassen, steht unter 🔊 Audio am Sound)"), "/audio/toggle/1"],
  ];
  const ul = $("remote-list");
  for (const [label, path] of entries) {
    const li = document.createElement("li");
    li.innerHTML = `<div></div><code title="${t("Klicken zum Kopieren")}"></code>`;
    li.querySelector("div").textContent = label;
    li.querySelector("code").textContent = base + path;
    li.querySelector("code").addEventListener("click", () => navigator.clipboard && navigator.clipboard.writeText(base + path));
    ul.appendChild(li);
  }
}

// ---------- sound on the beamer (audio.py) ----------

let audioFiles = [];
let audioState = null;
// The sound whose settings are open in the list.
let audioOpen = null;
let audioRenderLater = null;
const AUDIO_KINDS = [["music", "🎵", "Musik"], ["ambience", "🌲", "Atmosphäre"], ["effect", "💥", "Effekte"]];

function audioPlaying(id) {
  return !!audioState && audioState.playing.some((p) => p.audio_id === id);
}

function audioRemoteUrl(path) {
  return new URL(`api/remote/audio/${path}`, location.href).href;
}

function renderAudio() {
  // Not while the DM types a sound's name (a Stream Deck press would wipe it); drawn once the field is left.
  clearTimeout(audioRenderLater);
  if (document.activeElement && document.activeElement.classList.contains("a-name")) {
    audioRenderLater = setTimeout(renderAudio, 500);
    return;
  }
  const levels = (audioState && audioState.levels) || (settings && settings.audio_levels) || {};
  for (const input of document.querySelectorAll(".audio-level input")) {
    // Not while the DM is moving it.
    if (document.activeElement !== input && levels[input.dataset.kind] != null) {
      input.value = Math.round(levels[input.dataset.kind] * 100);
    }
  }
  $("btn-audio-stop-all").disabled = !audioState || !audioState.playing.length;
  const duck = (audioState && audioState.duck) ?? (settings && settings.audio_duck) ?? 1;
  if (document.activeElement !== $("audio-duck")) {
    // The nearest of the choices (a value set elsewhere still shows sensibly).
    const opts = [...$("audio-duck").options].map((o) => Number(o.value));
    $("audio-duck").value = String(opts.reduce((a, b) => Math.abs(b - duck) < Math.abs(a - duck) ? b : a));
  }
  renderAudioScene();
  const box = $("audio-lists");
  box.innerHTML = "";
  if (!audioFiles.length) {
    box.innerHTML = `<div class="muted small">${t("Noch keine Sounds. Unten importieren.")}</div>`;
    return;
  }
  for (const [kind, icon, label] of AUDIO_KINDS) {
    const items = audioFiles.filter((f) => f.kind === kind);
    if (!items.length) continue;
    const head = document.createElement("div");
    head.className = "audio-kind muted small";
    head.textContent = `${icon} ${t(label)}`;
    box.appendChild(head);
    const ul = document.createElement("ul");
    ul.className = "list audio-list";
    for (const f of items) ul.append(...audioRows(f));
    box.appendChild(ul);
  }
}

function audioRows(f) {
  const playing = audioPlaying(f.id);
  const li = document.createElement("li");
  li.dataset.audio = f.id;
  li.classList.toggle("playing", playing);
  li.innerHTML = `<button class="audio-play"></button><span class="name"></span>` +
    (f.loop ? `<span class="muted small" title="${t("Schleife")}">⟳</span>` : "") +
    `<button class="audio-preview" title="${t("Vorhören: nur hier, nicht auf dem Beamer")}">🎧</button>` +
    `<button class="audio-more" title="${t("Einstellungen, Stream-Deck-Adresse, Löschen")}">✎</button>`;
  const pre = li.querySelector(".audio-preview");
  pre.classList.toggle("on", !!preview && preview.id === f.id);
  pre.addEventListener("click", (ev) => {
    ev.stopPropagation();
    togglePreview(f);
  });
  const play = li.querySelector(".audio-play");
  play.textContent = playing ? "■" : "▶";
  play.title = playing ? t("Stoppen") : t("Auf dem Beamer abspielen");
  play.addEventListener("click", (ev) => {
    ev.stopPropagation();
    api("POST", `api/audio/${f.id}/${playing ? "stop" : "play"}`);
  });
  li.querySelector(".name").textContent = f.name;
  li.querySelector(".audio-more").addEventListener("click", (ev) => {
    ev.stopPropagation();
    audioOpen = audioOpen === f.id ? null : f.id;
    renderAudio();
  });
  if (audioOpen !== f.id) return [li];
  li.classList.add("selected");
  return [li, audioEditor(f)];
}

function audioEditor(f) {
  const li = document.createElement("li");
  li.className = "audio-edit";
  li.innerHTML = `
    <label class="row">${t("Name")} <input type="text" class="a-name" /></label>
    <label class="row">${t("Art")} <select class="a-kind">
      ${AUDIO_KINDS.map(([k, icon, label]) => `<option value="${k}">${icon} ${t(label)}</option>`).join("")}
    </select></label>
    <label class="row"><input type="checkbox" class="a-loop" /> ${t("In Schleife")}</label>
    <label class="row">${t("Lautstärke")} <input type="range" class="a-volume" min="0" max="100" step="1" /></label>
    <div class="muted small">${t("Stream Deck (klicken kopiert):")}</div>
    <ul class="remote-list a-remote"></ul>
    <button class="danger wide a-delete">${t("Sound löschen")}</button>`;
  const name = li.querySelector(".a-name");
  name.value = f.name;
  name.addEventListener("change", () => name.value.trim() && api("PATCH", `api/audio/${f.id}`, { name: name.value.trim() }));
  const kind = li.querySelector(".a-kind");
  kind.value = f.kind;
  kind.addEventListener("change", () => api("PATCH", `api/audio/${f.id}`, { kind: kind.value }));
  const loop = li.querySelector(".a-loop");
  loop.checked = f.loop;
  loop.addEventListener("change", () => api("PATCH", `api/audio/${f.id}`, { loop: loop.checked }));
  const volume = li.querySelector(".a-volume");
  volume.value = Math.round(f.volume * 100);
  volume.addEventListener("change", () => api("PATCH", `api/audio/${f.id}`, { volume: volume.value / 100 }));
  const remote = li.querySelector(".a-remote");
  for (const [label, path] of [[t("Starten/Stoppen"), `toggle/${f.id}`], [t("Starten"), `play/${f.id}`], [t("Stoppen"), `stop/${f.id}`]]) {
    const item = document.createElement("li");
    item.innerHTML = `<div></div><code title="${t("Klicken zum Kopieren")}"></code>`;
    item.querySelector("div").textContent = label;
    item.querySelector("code").textContent = audioRemoteUrl(path);
    item.querySelector("code").addEventListener("click", () => navigator.clipboard && navigator.clipboard.writeText(audioRemoteUrl(path)));
    remote.appendChild(item);
  }
  li.querySelector(".a-delete").addEventListener("click", async () => {
    if (!confirm(t("Sound „{name}\" löschen?", { name: f.name }))) return;
    audioOpen = null;
    await api("DELETE", `api/audio/${f.id}`);
  });
  return li;
}

// The open scene's mood and the weather sounds: choices from the library.
function audioOptions(select, kinds, chosen, empty) {
  const files = audioFiles.filter((f) => kinds.includes(f.kind));
  select.innerHTML = "";
  select.append(new Option(empty, ""));
  for (const f of files) select.append(new Option(f.name, f.id));
  select.value = chosen == null ? "" : String(chosen);
}

function renderAudioScene() {
  const has = !!scene;
  $("audio-mood-none").hidden = has;
  $("audio-mood-edit").hidden = !has;
  $("audio-mood-scene").textContent = has ? `· ${scene.name}` : "";
  // Not while the DM is choosing in it.
  if (has && !(document.activeElement && document.activeElement.closest("#audio-mood"))) {
    const mood = { music: null, ambience: [], auto: false, ...(scene.audio || {}) };
    $("audio-mood-fields").replaceChildren(moodFields(mood, patchMood));
    $("audio-mood-auto").checked = !!mood.auto;
    $("btn-audio-mood").disabled = !mood.music && !mood.ambience.length;
  }
  renderFightAudio();
  const chosen = (settings && settings.audio_weather) || {};
  for (const select of document.querySelectorAll("#audio-weather select")) {
    if (document.activeElement === select) continue;
    const key = select.dataset.key;
    audioOptions(select, key === "thunder" ? ["effect", "ambience"] : ["ambience"], chosen[key], t("— kein Klang —"));
  }
}

function patchMood(fields) {
  if (!scene) return;
  // Right away here; the server's answer comes back with the scene.
  scene.audio = { music: null, ambience: [], auto: false, ...(scene.audio || {}), ...fields };
  document.activeElement && document.activeElement.blur();
  renderAudioScene();
  return api("PATCH", `api/scenes/${scene.id}/audio`, fields);
}

// As audio.monster_key: "Goblin 2" and "goblin" share a sound.
const monsterKey = (name) => (name || "").trim().replace(/\s*#?\d+$/, "").trim().toLowerCase();

// Vorhören: a sound in this window only (the DM's headphones), not on the beamer.
let preview = null;  // {id, el}
function togglePreview(f) {
  const same = preview && preview.id === f.id;
  if (preview) {
    preview.el.pause();
    preview.el.removeAttribute("src");
    preview = null;
  }
  if (!same) {
    const el = new Audio(f.url);
    el.volume = Math.min(MAX_VOLUME, f.volume);
    el.addEventListener("ended", () => { if (preview && preview.el === el) { preview = null; renderAudio(); } });
    el.play().catch(() => {});
    preview = { id: f.id, el };
  }
  renderAudio();
}

// Music and ambience of a mood (scene, fight, place): changes go to save(fields) at once.
function moodFields(mood, save) {
  const box = document.createElement("div");
  box.className = "mood-fields";
  const music = document.createElement("select");
  music.setAttribute("aria-label", t("Musik"));
  audioOptions(music, ["music"], mood.music, t("— keine Musik —"));
  music.addEventListener("change", () => save({ music: music.value ? Number(music.value) : null }));
  const row = document.createElement("label");
  row.className = "row";
  row.append("🎵 ", music);
  const chips = document.createElement("ul");
  chips.className = "list audio-chips";
  for (const id of mood.ambience || []) {
    const f = audioFiles.find((x) => x.id === id);
    if (!f) continue;
    const li = document.createElement("li");
    li.innerHTML = `<span class="name"></span><button title="${t("Aus der Stimmung nehmen")}">×</button>`;
    li.querySelector(".name").textContent = `🌲 ${f.name}`;
    li.querySelector("button").addEventListener("click", () => save({ ambience: mood.ambience.filter((x) => x !== id) }));
    chips.appendChild(li);
  }
  const add = document.createElement("select");
  add.setAttribute("aria-label", t("Atmosphäre hinzufügen"));
  audioOptions(add, ["ambience"], null, t("+ Atmosphäre dazu …"));
  for (const o of add.options) if ((mood.ambience || []).includes(Number(o.value))) o.disabled = true;
  add.addEventListener("change", () => add.value && save({ ambience: [...(mood.ambience || []), Number(add.value)] }));
  const row2 = document.createElement("label");
  row2.className = "row";
  row2.append("🌲 ", add);
  box.append(row, chips, row2);
  return box;
}

// The fight music of the encounter on the display (GET/PATCH api/tracker/audio).
let fightMood = null;  // {encounter_id, audio}
async function loadFightAudio() {
  fightMood = trackerState.encounter_id != null ? await api("GET", "api/tracker/audio").catch(() => null) : null;
  renderFightAudio();
}

function renderFightAudio() {
  const box = $("fight-audio");
  const id = trackerState.encounter_id;
  box.hidden = id == null;
  if (id == null) return;
  if (!fightMood || fightMood.encounter_id !== id) return;
  if (!(document.activeElement && document.activeElement.closest("#fight-audio"))) {
    $("fight-audio-fields").replaceChildren(moodFields(fightMood.audio, async (fields) => {
      fightMood.audio = { ...fightMood.audio, ...fields };
      document.activeElement && document.activeElement.blur();
      renderFightAudio();
      fightMood = await api("PATCH", "api/tracker/audio", fields);
      renderFightAudio();
    }));
  }
  const on = audioState && audioState.combat === id;
  const btn = $("btn-fight-music");
  btn.textContent = on ? `■ ${t("Kampfmusik beenden")}` : `▶ ${t("Kampfmusik jetzt")}`;
  btn.title = on ? t("Was vorher lief, kommt zurück.") : t("Ohne den Encounter zu starten.");
  btn.disabled = !on && !fightMood.audio.music && !(fightMood.audio.ambience || []).length;
}

$("btn-fight-music").addEventListener("click", () =>
  api("POST", audioState && audioState.combat === trackerState.encounter_id ? "api/tracker/audio/end" : "api/tracker/audio/start"));

// A place's mood in the look-up window (lookup.js, Story): edit, play, Stream Deck address.
window.placeMoodBox = (entry, onChanged) => {
  const box = document.createElement("div");
  box.className = "audio-box lookup-mood";
  const draw = () => {
    box.innerHTML = `<h4>🔊 ${t("Stimmung auf dem Beamer")}</h4>`;
    box.appendChild(moodFields(entry.audio, async (fields) => {
      entry.audio = { ...entry.audio, ...fields };
      draw();
      const r = await api("PATCH", `api/lookup-story/${entry.id}/audio`, fields);
      Object.assign(entry, { audio: r.audio, audio_from: r.audio_from });
      draw();
      onChanged && onChanged();
    }));
    const own = entry.audio.music || (entry.audio.ambience || []).length;
    if (!own && entry.audio_from) {
      const note = document.createElement("div");
      note.className = "muted small";
      note.textContent = t("Ohne eigene: die von „{name}“.", { name: entry.audio_from.name });
      box.appendChild(note);
    }
    const play = document.createElement("button");
    play.className = "wide";
    play.textContent = `▶ ${t("Stimmung abspielen")}`;
    play.disabled = !own && !entry.audio_from;
    play.addEventListener("click", () => api("POST", `api/lookup-story/${entry.id}/mood`));
    const url = document.createElement("code");
    url.className = "small";
    url.title = t("Stream Deck, klicken kopiert");
    url.textContent = audioRemoteUrl(`mood/place/${entry.id}`);
    url.addEventListener("click", () => navigator.clipboard && navigator.clipboard.writeText(url.textContent));
    box.append(play, url);
  };
  draw();
  return box;
};
$("audio-mood-auto").addEventListener("change", () => patchMood({ auto: $("audio-mood-auto").checked }));
$("btn-audio-mood").addEventListener("click", () => scene && api("POST", `api/scenes/${scene.id}/mood`));
for (const select of document.querySelectorAll("#audio-weather select")) {
  select.addEventListener("change", () => {
    api("PATCH", "api/audio-weather", { [select.dataset.key]: select.value ? Number(select.value) : null });
    select.blur();
  });
}

// An effect has no "playing" state: its row lights up briefly instead.
function flashAudio(id) {
  const li = document.querySelector(`#audio-lists li[data-audio="${id}"]`);
  if (!li) return;
  li.classList.remove("flash");
  void li.offsetWidth;
  li.classList.add("flash");
}

$("btn-audio-stop-all").addEventListener("click", () => api("POST", "api/audio-stop-all"));
$("audio-duck").addEventListener("change", () => api("PATCH", "api/audio-duck", { duck: Number($("audio-duck").value) }));

let audioLevelTimer = null;
for (const input of document.querySelectorAll(".audio-level input")) {
  input.addEventListener("input", () => {
    clearTimeout(audioLevelTimer);
    audioLevelTimer = setTimeout(() => api("PATCH", "api/audio-levels", { [input.dataset.kind]: input.value / 100 }), 150);
  });
}

// The length, as the browser reads it; the server can't (it never decodes sound). 0 if unknown.
function audioDuration(file) {
  return new Promise((resolve) => {
    const url = URL.createObjectURL(file);
    const el = new Audio();
    const done = (d) => { URL.revokeObjectURL(url); resolve(Number.isFinite(d) && d > 0 ? d : 0); };
    el.addEventListener("loadedmetadata", () => done(el.duration), { once: true });
    el.addEventListener("error", () => done(0), { once: true });
    setTimeout(() => done(0), 5000);
    el.preload = "metadata";
    el.src = url;
  });
}

$("new-audio").addEventListener("change", async (ev) => {
  const files = [...ev.target.files];
  ev.target.value = "";
  const kind = $("audio-import-kind").value;
  for (const file of files) {
    const name = file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ");
    const duration = await audioDuration(file);
    const params = new URLSearchParams({ filename: file.name, name, kind });
    if (duration) params.set("duration", duration.toFixed(2));
    await api("POST", `api/audio?${params}`, file, true);
  }
});

// ---------- menus ----------

const PANEL_KEY = "battlemap.panel";

// Only one topic panel is open at a time; clicking the open topic again closes it.
function openPanel(name) {
  const panel = $("panel");
  panel.hidden = !name;
  document.querySelectorAll("#rail [data-panel]").forEach((b) => b.classList.toggle("open", b.dataset.panel === name));
  panel.querySelectorAll("section[data-panel]").forEach((s) => s.classList.toggle("shown", s.dataset.panel === name));
  try { localStorage.setItem(PANEL_KEY, name || ""); } catch {}
}

document.querySelectorAll("#rail [data-panel]").forEach((b) => {
  b.addEventListener("click", () => openPanel(b.classList.contains("open") ? null : b.dataset.panel));
});

// The spell areas under the tracker stay open or folded as last left.
const SPELLS_KEY = "battlemap.spells-open";
try { $("spell-details").open = localStorage.getItem(SPELLS_KEY) === "1"; } catch {}
$("spell-details").addEventListener("toggle", () => {
  try { localStorage.setItem(SPELLS_KEY, $("spell-details").open ? "1" : ""); } catch {}
});

function toggleSetup(open) {
  $("setup").hidden = !open;
  $("btn-setup").classList.toggle("on", open);
}
$("btn-setup").addEventListener("click", () => toggleSetup($("setup").hidden));
$("btn-setup-close").addEventListener("click", () => toggleSetup(false));
document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape" && !$("setup").hidden) toggleSetup(false);
});
// Measuring happens on the map, which the drawer partly covers.
document.querySelector('#setup [data-tool="measure"]').addEventListener("click", () => toggleSetup(false));

// ---------- init ----------

// Inside the Kampagnenbuch (/map/) the beamer is on its public port under /beamer/.
$("player-link").href = location.pathname.startsWith("/map/")
  ? `${location.protocol}//${location.hostname}:8441/beamer/`
  : `${location.protocol}//${location.hostname}:${Number(location.port || 80) + 1}/`;
document.body.classList.add("no-scene");
renderRemoteList();
renderTracker();
setTool("select");
let savedPanel = "scenes";
try { savedPanel = localStorage.getItem(PANEL_KEY) ?? "scenes"; } catch {}
openPanel(savedPanel || null);

loadCampaigns();

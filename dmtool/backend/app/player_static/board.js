// The quest board on the beamer (board.py in the Kampagnenbuch): a wooden notice board with the quests nailed
// to it as notes. Drawn in HTML/CSS only, so it stays sharp on any projector. Each note's tilt, paper and torn
// edge come from its quest's id: the board looks the same every time it is shown.
import { escapeHtml } from "/shared/markdown.js";
import { paintWood, rng } from "./wood.js";

const $ = (id) => document.getElementById(id);
const SEEN_KEY = "board.seen";
let render = (s) => escapeHtml(s);
let lastKey = "";
let woodKey = "";
let woodSeed = 7;
// Painting is per pixel: at most this wide, the browser scales it up (wood grain needs no more).
const WOOD_MAX_W = 1280;

export function setRenderer(fn) {
  render = fn;
}

// A torn paper edge: a polygon with small random dents along all four sides.
export function tornEdge(rand, depth) {
  const pts = [];
  const side = (from, to, fixed, horizontal, inward) => {
    const steps = 9;
    for (let i = 0; i < steps; i++) {
      const p = from + ((to - from) * i) / steps;
      const d = rand() * depth;
      const q = inward > 0 ? fixed + d : fixed - d;
      pts.push(horizontal ? `${p.toFixed(1)}% ${q.toFixed(2)}%` : `${q.toFixed(2)}% ${p.toFixed(1)}%`);
    }
  };
  side(0, 100, 0, true, 1);
  side(0, 100, 100, false, -1);
  side(100, 0, 100, true, -1);
  side(100, 0, 0, false, 1);
  return `polygon(${pts.join(",")})`;
}

const PAPERS = ["#efe0bc", "#e9d6a8", "#f1e6c8", "#e6d2a2", "#ecdcb4"];

// The Wyrmdesk logo (shared_static/brand/favicon.svg) as outlines to press into wax: wings, horns, open book.
const LOGO_WING = "M51 64 Q54 36 68 24 Q82 14 96 9 Q85 24 93 39 Q82 34 80 49 Q70 43 61 57 Q55 58 51 64 Z";
const LOGO_HORN = "M67 25 L64 16 L71 22 Z";
const LOGO_PAGE = "M50 61 Q32 53 11 57 L11 85 Q32 80 50 87 Z";
const LOGO_COVER = "M50 63 Q30 55 6 60 L6 90 Q30 84 50 92 Z";
let sealCount = 0;

function logoShapes(fill) {
  const m = 'transform="translate(100 0) scale(-1 1)"';
  return `<g fill="${fill}">
    <path d="${LOGO_WING}"/><path d="${LOGO_WING}" ${m}/><path d="${LOGO_HORN}"/><path d="${LOGO_HORN}" ${m}/>
    <path d="${LOGO_COVER}"/><path d="${LOGO_COVER}" ${m}/></g>`;
}

// A red wax seal: an irregular blob with a few runs of wax down the paper, the round pressed disk in the
// middle and the logo sunk into it (shadow on its upper left edges, light on the lower right).
function sealSvg(rand) {
  const id = `seal${++sealCount}`;
  const cx = 60, cy = 56, R = 41;
  const drips = [];
  const nd = 1 + Math.floor(rand() * 3);
  for (let i = 0; i < nd; i++) drips.push({ a: Math.PI * (0.3 + rand() * 0.4), len: 8 + rand() * 18, w: 0.09 + rand() * 0.07 });
  const n = 48;
  const pts = [];
  for (let i = 0; i < n; i++) {
    const a = (i / n) * Math.PI * 2;
    let r = R * (1 + (rand() - 0.5) * 0.1);
    for (const d of drips) {
      let da = Math.abs(a - d.a);
      if (da > Math.PI) da = Math.PI * 2 - da;
      r += d.len * Math.exp(-((da / d.w) ** 2));
    }
    pts.push([cx + Math.cos(a) * r, cy + Math.sin(a) * r]);
  }
  // Smooth outline: quadratic curves through the midpoints.
  const mid = (p, q) => [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2];
  let d = `M${mid(pts[n - 1], pts[0]).map((v) => v.toFixed(1)).join(" ")}`;
  for (let i = 0; i < n; i++) {
    const p = pts[i], m = mid(p, pts[(i + 1) % n]);
    d += ` Q${p[0].toFixed(1)} ${p[1].toFixed(1)} ${m[0].toFixed(1)} ${m[1].toFixed(1)}`;
  }
  // A round drop at the end of each run.
  const drops = drips.map((dr) => {
    const r = R + dr.len - 2;
    return `<circle cx="${(cx + Math.cos(dr.a) * r).toFixed(1)}" cy="${(cy + Math.sin(dr.a) * r).toFixed(1)}" r="${(3 + rand() * 2.5).toFixed(1)}"/>`;
  }).join("");
  const tilt = ((rand() - 0.5) * 30).toFixed(1);
  const s = 0.5;
  const logo = (dx, dy) => `translate(${(cx - 51 * s + dx).toFixed(2)} ${(cy - 50 * s + dy).toFixed(2)}) scale(${s})`;
  return `<svg class="n-seal" viewBox="0 0 120 130" aria-hidden="true">
    <defs>
      <radialGradient id="${id}w" cx="40%" cy="35%" r="70%"><stop offset="0" stop-color="#c8443a"/><stop offset="0.55" stop-color="#951f19"/><stop offset="1" stop-color="#5a0f0b"/></radialGradient>
      <radialGradient id="${id}d" cx="58%" cy="62%" r="65%"><stop offset="0" stop-color="#a0261f"/><stop offset="0.8" stop-color="#7d1914"/><stop offset="1" stop-color="#5f100c"/></radialGradient>
    </defs>
    <g fill="url(#${id}w)"><path d="${d} Z"/>${drops}</g>
    <path d="${d} Z" fill="none" stroke="#ff9a8a" stroke-opacity="0.18" stroke-width="1.2" transform="translate(-0.8 -0.8)"/>
    <circle cx="${cx}" cy="${cy}" r="30" fill="url(#${id}d)"/>
    <circle cx="${cx}" cy="${cy}" r="30" fill="none" stroke="#3e0806" stroke-opacity="0.55" stroke-width="2" transform="translate(-0.6 -0.6)"/>
    <circle cx="${cx}" cy="${cy}" r="30" fill="none" stroke="#e8786a" stroke-opacity="0.35" stroke-width="1.4" transform="translate(0.7 0.7)"/>
    <circle cx="${cx}" cy="${cy}" r="26.5" fill="none" stroke="#4a0b08" stroke-opacity="0.35" stroke-width="0.8"/>
    <g transform="rotate(${tilt} ${cx} ${cy})">
      <g transform="${logo(-1, -1)}" opacity="0.95">${logoShapes("#330504")}</g>
      <g transform="${logo(0.9, 0.9)}" opacity="0.7">${logoShapes("#f39080")}</g>
      <g transform="${logo(0, 0)}">${logoShapes("#86201a")}</g>
      <path d="M${cx} ${cy + 6.5} L${cx} ${cy + 21}" transform="rotate(0)" stroke="#3a0705" stroke-opacity="0.6" stroke-width="1"/>
    </g>
  </svg>`;
}

function nail(cls = "") {
  return `<span class="nail ${cls}"></span>`;
}

function noteHtml(n, rand) {
  const text = n.text ? `<div class="n-text">${render(n.text)}</div>` : "";
  const sign = n.signature ? `<div class="n-sign">— ${escapeHtml(n.signature)}</div>` : "";
  const stamp = n.stamp ? `<div class="n-stamp" style="--r:${(-14 - rand() * 12).toFixed(1)}deg">${escapeHtml(n.stamp)}</div>` : "";
  const reward = (label) => (n.reward ? `<div class="n-reward">${label ? `${escapeHtml(label)} ` : ""}${escapeHtml(n.reward)}</div>` : "");
  const title = `<div class="n-title">${escapeHtml(n.title)}</div>`;
  if (n.style === "gesucht") {
    const img = n.image ? `<div class="n-portrait"><img src="${escapeHtml(n.image)}" alt="" /></div>` : "";
    return `${nail("l")}${nail("r")}<div class="n-head">${escapeHtml(t("Gesucht"))}</div>${img}${title}${text}${reward(t("Belohnung:"))}${sign}${stamp}`;
  }
  if (n.style === "bekanntmachung") {
    return `${nail()}<div class="n-kicker">${escapeHtml(t("Bekanntmachung"))}</div>${title}${text}${reward(t("Lohn:"))}${sign}${sealSvg(rand)}${stamp}`;
  }
  if (n.style === "notiz") {
    return `${nail()}${title}${text}${reward("")}${sign}${stamp}`;
  }
  return `${nail()}${title}${text}${reward(t("Lohn:"))}${sign}${stamp}`;
}

function buildNote(n) {
  const rand = rng(n.id);
  const el = document.createElement("div");
  el.className = `note style-${n.style}`;
  el.dataset.id = n.id;
  el.style.setProperty("--paper", PAPERS[Math.floor(rand() * PAPERS.length)]);
  el.style.setProperty("--tilt", `${((rand() - 0.5) * (n.style === "notiz" ? 12 : 7)).toFixed(2)}deg`);
  el.style.setProperty("--dx", (rand() - 0.5).toFixed(3));
  el.style.setProperty("--dy", (rand() - 0.5).toFixed(3));
  const paper = document.createElement("div");
  paper.className = "paper";
  paper.style.clipPath = tornEdge(rand, n.style === "bekanntmachung" ? 0.6 : 1.6);
  paper.innerHTML = noteHtml(n, rand);
  el.append(paper);
  // The nails sit on the wood, outside the clipped paper.
  for (const nl of paper.querySelectorAll(".nail")) el.append(nl);
  return el;
}

function seen() {
  try { return new Set(JSON.parse(localStorage.getItem(SEEN_KEY) || "[]")); } catch { return new Set(); }
}
function remember(ids) {
  try { localStorage.setItem(SEEN_KEY, JSON.stringify([...ids].slice(-500))); } catch {}
}

// Notes in a loose grid filling the board, each scaled to its cell.
function layout() {
  const area = $("board-notes");
  const notes = [...area.children];
  if (!notes.length) return;
  const W = area.clientWidth;
  const H = area.clientHeight;
  const cols = Math.max(1, Math.min(notes.length, Math.round(Math.sqrt((notes.length * W) / H / 0.8))));
  const rows = Math.ceil(notes.length / cols);
  const cw = W / cols;
  const ch = H / rows;
  notes.forEach((el, i) => {
    const r = Math.floor(i / cols);
    // The last row centred when it isn't full.
    const inRow = r === rows - 1 ? notes.length - r * cols : cols;
    const c = i - r * cols + (cols - inRow) / 2;
    el.style.transform = "none";
    // Tall notes (a wanted poster) may reach a little into the next row; they overlap like on a real board.
    const s = Math.min(1.8, (cw * 0.86) / el.offsetWidth, (ch * 1.05) / el.offsetHeight);
    const x = c * cw + cw / 2 + Number(el.style.getPropertyValue("--dx")) * cw * 0.1;
    const y = r * ch + ch / 2 + Number(el.style.getPropertyValue("--dy")) * ch * 0.08;
    el.style.left = `${x}px`;
    el.style.top = `${y}px`;
    el.style.transform = `translate(-50%, -50%) rotate(var(--tilt)) scale(${s})`;
  });
}

function layoutFocus() {
  const box = $("board-focus");
  const el = box.firstElementChild;
  if (!el) return;
  el.style.transform = "none";
  const s = Math.min(3, (box.clientWidth * 0.8) / el.offsetWidth, (box.clientHeight * 0.86) / el.offsetHeight);
  el.style.transform = `translate(-50%, -50%) rotate(-1deg) scale(${s})`;
}

export function showBoard(board) {
  $("board").hidden = !board;
  if (!board) {
    lastKey = "";
    return;
  }
  const key = JSON.stringify(board);
  if (key === lastKey) return;
  lastKey = key;
  $("board-heading").textContent = board.heading || "";
  woodSeed = 7 + (board.campaign_id || 0);
  const area = $("board-notes");
  area.innerHTML = "";
  const known = seen();
  for (const n of board.notes) {
    const el = buildNote(n);
    if (!known.has(n.id)) el.classList.add("new");
    known.add(n.id);
    area.append(el);
  }
  remember(known);
  $("board-empty").hidden = board.notes.length > 0;
  const focusBox = $("board-focus");
  focusBox.innerHTML = "";
  const focused = board.notes.find((n) => n.id === board.focus);
  focusBox.hidden = !focused;
  $("board").classList.toggle("focused", !!focused);
  if (focused) focusBox.append(buildNote(focused));
  // Pictures change the notes' size once loaded.
  for (const img of $("board").querySelectorAll("img")) img.addEventListener("load", relayout, { once: true });
  requestAnimationFrame(relayout);
}

// The weathered planks, painted anew only when the board's size (or campaign) changed.
function paintBoard() {
  const wood = $("board-wood");
  const canvas = $("board-canvas");
  const cw = wood.clientWidth, ch = wood.clientHeight;
  if (!cw || !ch) return;
  const scale = Math.min(WOOD_MAX_W, cw * (window.devicePixelRatio || 1)) / cw;
  const w = Math.round(cw * scale), h = Math.round(ch * scale);
  const key = `${w}x${h}:${woodSeed}`;
  if (key === woodKey) return;
  woodKey = key;
  canvas.width = w;
  canvas.height = h;
  paintWood(canvas, woodSeed);
}

// While the window is being resized the painted wood is stretched; it is painted anew once it stays put.
let paintTimer = 0;
export function relayout() {
  if ($("board").hidden) return;
  clearTimeout(paintTimer);
  if (!woodKey || !woodKey.endsWith(`:${woodSeed}`)) paintBoard();
  else paintTimer = setTimeout(paintBoard, 300);
  layout();
  layoutFocus();
}

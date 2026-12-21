// A riddle on the beamer (riddles.py in the Kampagnenbuch): the riddle itself on its tablet in the material the DM
// chose (parchment, stone, magic, a wooden door, a wall of mist), laid down once and left where it lies. Below it
// (beside it on a wide screen) the same for every material, in Wyrmdesk's gold: the hints the DM gives, straight,
// one under the other, each appearing as if conjured; once solved, the hints dissolve like mist and the solution
// takes their place, letter by letter. Only what the players may see ever reaches this page.
// With the answer box (Lösungsfeld) on, the solution waits above the hints as golden lines, one per letter, or as
// glowing rings with a digit each when it is digits only; it stays where it is when hints come. What the players
// answer is written onto the lines (the rings roll to it): a wrong answer flashes red and shakes, then stays, a fine
// glowing red line burning behind it (one through the rings, one through each word), until the next answer; a right
// one shines gold.
import { escapeHtml } from "/shared/markdown.js";
import { tornEdge } from "./board.js";
import { rng } from "./wood.js";

const $ = (id) => document.getElementById(id);
// Characters of the symbol fonts (shared_static/wyrmdesk.css), plus digits and simple marks between them.
const SYMBOL_LINE = /^[\u16A0-\u16F8\u{1F700}-\u{1F773}\u2648-\u2653\u26CE\u2609\u263D-\u2647\u25CB\u25CF\u25D0-\u25D3\u25D6\u25D7\d·•|=+?–—-]+$/u;
let render = (s) => escapeHtml(s);
let last = null; // {id, hints, solved, guess, material} of the riddle shown, to tell what changed
let lastKey = "";
let current = null;

export function setRenderer(fn) {
  render = fn;
}

function solutionHtml(text) {
  // Letter by letter, each with its own delay; spaces stay spaces.
  return [...text].map((c, i) => c === " " ? " "
    : `<span class="rl-letter" style="--i:${i}">${escapeHtml(c)}</span>`).join("");
}

function hintHtml(text) {
  return `<span class="rl-mark">✦</span><div class="rl-text">${render(text)}</div>`;
}

// The outline of a piece in the riddle's material: parchment torn, a stone slab with its corners knocked off and
// its sides only a little uneven; the magic tablet, the wooden door and the wall of mist whole (their shape comes
// from the CSS: rounded, an arched door, edges that fade into the mist).
function chippedEdge(rand, depth) {
  const pts = [];
  const side = (from, to, fixed, horizontal, inward) => {
    const steps = 2 + Math.floor(rand() * 3);
    for (let i = 0; i < steps; i++) {
      const p = from + ((to - from) * (i + (i ? (rand() - 0.5) * 0.6 : 0))) / steps;
      const d = i === 0 ? depth * (0.8 + rand() * 0.9) : rand() * depth * 0.22;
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

// The riddle's own tablet: its edge in % stays shallow, it is large.
function edge(rand) {
  const material = current?.material || "pergament";
  if (["magisch", "holz", "nebel"].includes(material)) return "none";
  if (material === "stein") return chippedEdge(rand, 2);
  return tornEdge(rand, 0.8);
}

// The answer box: a golden line per letter, words kept together; a glowing ring per digit. Behind them the line that
// burns while a wrong answer stands there.
const BURN = `<span class="rl-burn"><span class="rl-burn-glow"></span><span class="rl-burn-core"></span></span>`;
function answerHtml(box) {
  if (box.kind === "digits") {
    const rings = box.cells.map((c, i) => "c" in c
      ? `<span class="rl-ring" data-i="${i}"><span class="rl-strip"><span></span>${[..."0123456789"].map((d) => `<span>${d}</span>`).join("")}</span></span>`
      : `<span class="rl-fixed">${escapeHtml(c.fixed || "")}</span>`).join("");
    return `<div class="rl-lock">${BURN}${rings}</div>`;
  }
  const words = [[]];
  box.cells.forEach((c, i) => {
    if (c.gap) words.push([]);
    else words[words.length - 1].push("c" in c
      ? `<span class="rl-cell" data-i="${i}"><span class="rl-ch"></span></span>`
      : `<span class="rl-fixed">${escapeHtml(c.fixed)}</span>`);
  });
  return `<div class="rl-cells">${words.map((w) => `<span class="rl-w">${BURN}${w.join("")}</span>`).join("")}</div>`;
}

// Fills the box: uncovered letters (or all of them once solved), and the players' answer when one was just given.
// A wrong answer stays written there, also after a reload (the last answer comes with the riddle), with the line
// burning behind it; the box is empty before the first answer and once the riddle is started anew.
let burnTimer = 0;
function fillAnswer(el, box, solved, guess) {
  const cells = [...el.querySelectorAll("[data-i]")];
  const lock = box.kind === "digits";
  const standing = !solved && box.guess && !box.guess.ok ? box.guess : null;
  el.classList.toggle("solved", solved);
  el.classList.remove("wrong", "typing");
  clearTimeout(burnTimer);
  cells.forEach((cell, k) => {
    const known = box.cells[Number(cell.dataset.i)].c;
    const typed = !known && (guess || standing) ? (guess || standing).chars[k] || "" : "";
    const ch = known || typed;
    cell.classList.toggle("known", !!known);
    cell.classList.toggle("filled", !!typed);
    cell.style.setProperty("--k", k);
    if (lock) {
      // A ring rolls to its digit; an empty place on the strip when there is none.
      const d = /\d/.test(ch) ? Number(ch) : -1;
      cell.dataset.d = d;
      cell.firstElementChild.style.setProperty("--d", d);
    } else {
      cell.firstElementChild.textContent = ch;
    }
  });
  // A wrong answer standing there (shown anew, reloaded): the line burns already. One given just now is written on
  // first, flashes red and shakes, and then the line grows behind it.
  el.classList.toggle("struck", !!standing && !guess);
  if (!guess) return;
  el.classList.remove("struck");
  void el.offsetWidth;
  el.classList.add("typing");
  if (!guess.ok) {
    const after = 600 + cells.length * 90;
    burnTimer = setTimeout(() => {
      el.classList.add("wrong");
      burnTimer = setTimeout(() => {
        el.classList.remove("wrong");
        el.classList.add("struck");
      }, 1300);
    }, after);
  }
}

const solvedLabel = (riddle) => `<div class="rl-label">${escapeHtml(riddle.solved_label || "")}</div>`;
// How long the hints take to dissolve once the riddle is solved (style.css .rl-hint.out, one after another).
const VANISH_MS = 2600;

export function showRiddle(riddle) {
  const box = $("riddle");
  box.hidden = !riddle;
  current = riddle;
  if (!riddle) {
    last = null;
    lastKey = "";
    delete $("riddle-sheet").dataset.rid;
    return;
  }
  const key = JSON.stringify(riddle);
  if (key === lastKey) return;
  lastKey = key;
  // Another material is another riddle to look at: everything is laid anew.
  const same = last && last.id === riddle.id && last.material === riddle.material;
  box.className = `material-${riddle.material || "pergament"}`;
  const justSolved = same && riddle.solved && !last.solved;
  const guess = riddle.box?.guess;
  // Only an answer given just now is written onto the lines; after a reload they show what is known.
  const newGuess = same && guess && guess.n !== last.guess ? guess : null;
  last = { id: riddle.id, hints: riddle.hints.length, solved: riddle.solved, guess: guess?.n, material: riddle.material };

  // The riddle's own tablet: drawn anew only for another riddle, so it stays exactly as it lies.
  const sheet = $("riddle-sheet");
  if (!same) {
    const rand = rng(riddle.id * 13 + 1);
    sheet.className = "riddle-sheet";
    sheet.querySelector(".riddle-paper").style.clipPath = edge(rand);
    sheet.style.setProperty("--tilt", `${((rand() - 0.5) * 1.6).toFixed(2)}deg`);
    sheet.classList.remove("laid");
    void sheet.offsetWidth;
    sheet.classList.add("laid");
  }
  $("riddle-title").textContent = riddle.title || "";
  const img = $("riddle-image");
  img.hidden = !riddle.image;
  if (riddle.image && img.getAttribute("src") !== riddle.image) img.src = riddle.image;
  $("riddle-task").innerHTML = riddle.task ? render(riddle.task) : "";
  // A line of nothing but symbols (runes, alchemy, zodiac, moon) is the riddle itself: large, with room between them.
  for (const p of $("riddle-task").querySelectorAll("p")) {
    const text = p.textContent.replace(/[\s︎]/g, "");
    if (text && SYMBOL_LINE.test(text)) p.classList.add("riddle-symbols");
  }
  sheet.classList.toggle("just-solved", justSolved);

  // Below the tablet: the answer box on top (it stays put when hints come), the hints, and the solution in the
  // hints' place (a grid cell they share, so the solution appears where they dissolve).
  const lines = $("riddle-lines");
  if (!same) lines.innerHTML = `<div class="rl-box"></div><div class="rl-hints"></div><div class="rl-sol"></div>`;
  const [boxPlace, list, solPlace] = lines.children;

  if (riddle.box) {
    const shape = riddle.box.cells.map((c) => (c.gap ? "_" : "c" in c ? "x" : c.fixed)).join("");
    const k = `${riddle.box.kind}:${shape}`;
    if (boxPlace.dataset.key !== k) {
      boxPlace.dataset.key = k;
      boxPlace.innerHTML = `<div class="rl-answer${same ? " in" : ""}">${answerHtml(riddle.box)}</div>`;
    }
    const answer = boxPlace.firstElementChild;
    const label = answer.querySelector(".rl-label");
    if (riddle.solved && !label) answer.insertAdjacentHTML("afterbegin", solvedLabel(riddle));
    if (!riddle.solved && label) label.remove();
    fillAnswer(answer, riddle.box, riddle.solved, newGuess);
    answer.classList.toggle("reveal", justSolved);
  } else {
    boxPlace.innerHTML = "";
    delete boxPlace.dataset.key;
  }

  if (riddle.solved) {
    // Solved just now: the hints dissolve like mist, one after another, then they are gone. Later pushes while
    // they are still dissolving leave them be; a riddle shown already solved has none.
    if (justSolved) {
      [...list.children].forEach((el, i) => {
        el.classList.remove("in");
        el.style.setProperty("--n", i);
        el.classList.add("out");
      });
      const id = riddle.id;
      setTimeout(() => {
        if (current?.id !== id || !current.solved) return;
        list.innerHTML = "";
        fitRiddle();
      }, VANISH_MS + list.children.length * 180);
    } else if (!list.querySelector(".out")) {
      list.innerHTML = "";
    }
  } else {
    // The hints given, in order: those already there stay as they are, new ones are conjured up.
    const want = riddle.hints.map((h, i) => `${i}:${h}`);
    for (const el of [...list.children]) if (el.classList.contains("out") || !want.includes(el.dataset.key)) el.remove();
    want.forEach((k, i) => {
      let el = [...list.children].find((x) => x.dataset.key === k);
      if (!el) {
        el = document.createElement("div");
        el.className = `rl-hint${same ? " in" : ""}`;
        el.dataset.key = k;
        el.innerHTML = hintHtml(riddle.hints[i]);
        setTimeout(() => el.classList.remove("in"), 3000);
      }
      if (list.children[i] !== el) list.insertBefore(el, list.children[i] || null);
    });
  }

  // The solution in words, where the hints were (with the answer box, the box itself is the solution).
  const solKey = !riddle.box && riddle.solved ? `sol:${riddle.solution}` : "";
  if (solPlace.dataset.key !== solKey) {
    solPlace.dataset.key = solKey;
    solPlace.innerHTML = solKey ? `<div class="rl-solution${justSolved ? " reveal" : ""}">${solvedLabel(riddle)}`
      + `<div class="rl-word">${riddle.solution ? solutionHtml(riddle.solution) : ""}</div></div>` : "";
  }

  for (const el of box.querySelectorAll("img")) el.addEventListener("load", fitRiddle, { once: true });
  requestAnimationFrame(fitRiddle);
}

// Largest value in [lo, hi] for which ok(value) holds (ok is true for small values).
function largest(lo, hi, ok) {
  if (!ok(lo)) return lo;
  for (let i = 0; i < 12; i++) {
    const mid = (lo + hi) / 2;
    if (ok(mid)) lo = mid; else hi = mid;
  }
  return lo;
}

// Something in the lines wider than its room: a word of a hint, a word of lines, the solution, the rings.
function overflows(lines) {
  return [...lines.querySelectorAll(".rl-text, .rl-cells, .rl-word")].some((el) => el.scrollWidth > el.clientWidth + 1)
    || [...lines.querySelectorAll(".rl-lock")].some((el) => el.offsetWidth > lines.clientWidth + 1);
}

// The riddle's tablet as large as its part of the table allows, the same with or without hints; the lines below
// it (beside it on a wide screen), their writing getting smaller only when much has to fit.
export function fitRiddle() {
  const box = $("riddle");
  if (box.hidden || !current) return;
  const W = box.clientWidth, H = box.clientHeight;
  const tall = H >= W * 0.85;
  const sheet = $("riddle-sheet");
  const room = tall ? { w: W * 0.9, h: H * 0.56 } : { w: W * 0.56, h: H * 0.9 };
  const vmin = Math.min(W, H) / 100;
  const fs = largest(1.4 * vmin, 4.2 * vmin, (v) => {
    sheet.style.setProperty("--fs", `${v}px`);
    return sheet.offsetHeight <= room.h && sheet.offsetWidth <= room.w;
  });
  sheet.style.setProperty("--fs", `${fs}px`);
  const sw = sheet.offsetWidth, sh = sheet.offsetHeight;

  // Laid out from the edge first (tablet, then the lines below or beside it); then the whole group is moved to
  // the middle of the screen, close to the players. Below the tablet the lines start at its edge, beside it at its
  // top: either way the answer box above the hints stays where it is when a hint comes.
  const sx = tall ? (W - sw) / 2 : W * 0.03;
  const sy = tall ? H * 0.025 : (H - sh) / 2;
  const gap = fs * 1.1;
  const lines = $("riddle-lines");
  const region = tall
    ? { w: Math.min(W * 0.88, Math.max(sw * 1.15, W * 0.6)), h: H - (sy + sh + gap) - H * 0.03 }
    : { w: W - (sx + sw + gap) - W * 0.04, h: H * 0.9 };
  lines.style.width = `${region.w}px`;
  const empty = !lines.querySelector(".rl-hint, .rl-answer, .rl-solution");
  const lf = largest(0.5 * fs, 1.05 * fs, (v) => {
    lines.style.setProperty("--fs", `${v}px`);
    return lines.offsetHeight <= region.h && !overflows(lines);
  });
  lines.style.setProperty("--fs", `${lf}px`);
  const lx = tall ? (W - region.w) / 2 : sx + sw + gap;
  const ly = tall ? sy + sh + gap : sy;
  const group = { left: sx, top: sy, right: sx + sw, bottom: sy + sh };
  if (!empty) {
    group.left = Math.min(group.left, lx);
    group.right = Math.max(group.right, lx + region.w);
    group.bottom = Math.max(group.bottom, ly + lines.offsetHeight);
  }
  const dx = (W - group.right - group.left) / 2;
  const dy = (H - group.bottom - group.top) / 2;
  // A riddle shown anew is put down in place; afterwards tablet and lines slide when room is made.
  const fresh = sheet.dataset.rid !== String(current.id);
  if (fresh) {
    sheet.style.transition = "none";
    lines.style.transition = "none";
  }
  sheet.style.left = `${sx + dx}px`;
  sheet.style.top = `${sy + dy}px`;
  lines.style.left = `${lx + dx}px`;
  lines.style.top = `${ly + dy}px`;
  if (fresh) {
    sheet.dataset.rid = String(current.id);
    void sheet.offsetWidth;
    sheet.style.transition = "";
    lines.style.transition = "";
  }
}

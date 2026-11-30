// Dynamic light with shadows, on a Canvas 2D. Meant to be shared: Wyrmforge's editor uses it for the
// preview, Wyrmdesk's battlemap shall use the same file for the table, so both look alike.
// Everything here works in map pixels; nothing depends on the editor.
//
//   light = { id, x, y, bright, dim, color: "#rrggbb", intensity: 0…1, effect: none|fire|candle|pulse, on }
//   bright / dim in feet as in 5e (a torch: 20 bright, 20 dim beyond), feetPx = map pixels per foot.
//   walls = [{a: [x, y], b: [x, y], kind: wall|door|secret|window, open, side}] — walls and closed
//   (secret) doors cast shadows, windows don't; side ±1: one-sided, blocks only light coming from
//   the left (1) or right (-1) of a → b.
//
//   const lighting = new Lighting();
//   lighting.draw(ctx, { width, height, walls, wallsKey, lights, feetPx, darkness, tint, time, blurPx,
//                        areas, indoorDarkness });
//   darkness 0…1 outdoors; areas = [{points: [[x, y], …], indoor, darkness}] the rooms: indoors it is
//   indoorDarkness (or the room's own darkness), but never brighter than outdoors; outdoor areas
//   take the outdoor darkness unless they have their own. An area inside another wins (the smaller).
//   viewers = [{id, x, y, range}] creatures with darkvision (range in feet): within range and sight they
//   see darkness as dim light (grey), as in 5e. Wyrmdesk's beamer uses this; the editor leaves it out.
//
// Shared file: Wyrmforge (backend/app/static/light.js) is where it is changed; Wyrmdesk keeps a copy in
// dmtool/backend/app/battlemap/shared_static/light.js.
// draws the light over whatever ctx shows (multiply), ctx being set up in map pixels.

const CORNER_EPS = 1e-4;

export const EFFECTS = ["none", "fire", "candle", "pulse"];

// [x1, y1, x2, y2, side] of everything that can block (one-sided walls are sorted out per origin).
export function blockingSegments(walls) {
  const out = [];
  for (const w of walls || []) {
    if (w.kind === "window") continue;
    if ((w.kind === "door" || w.kind === "secret") && w.open) continue;
    out.push([w.a[0], w.a[1], w.b[0], w.b[1], w.side || 0]);
  }
  return out;
}

function blocksFrom(s, ox, oy) {
  if (!s[4]) return true;
  const c = (s[2] - s[0]) * (oy - s[1]) - (s[3] - s[1]) * (ox - s[0]);
  return Math.sign(c) === Math.sign(s[4]);
}

// What can be seen from origin within radius: the classic visibility polygon by ray casting, one ray
// to every wall end (and two just beside it, to slip past corners), each stopped at the nearest wall.
// The same method as Wyrmdesk's vision.py.
export function visibilityPolygon(origin, segments, radius) {
  const [ox, oy] = origin;
  const r = radius;
  const segs = [];
  for (const s of segments) {
    // Only walls that can matter: their box touches the light's square.
    if (Math.max(s[0], s[2]) < ox - r || Math.min(s[0], s[2]) > ox + r
      || Math.max(s[1], s[3]) < oy - r || Math.min(s[1], s[3]) > oy + r) continue;
    if (!blocksFrom(s, ox, oy)) continue;
    segs.push(s);
  }
  // A square around the light closes the polygon, so every ray hits something.
  const x0 = ox - r, y0 = oy - r, x1 = ox + r, y1 = oy + r;
  segs.push([x0, y0, x1, y0], [x1, y0, x1, y1], [x1, y1, x0, y1], [x0, y1, x0, y0]);

  const angles = [];
  for (const s of segs) {
    for (const [px, py] of [[s[0], s[1]], [s[2], s[3]]]) {
      const a = Math.atan2(py - oy, px - ox);
      angles.push(a - CORNER_EPS, a, a + CORNER_EPS);
    }
  }
  angles.sort((p, q) => p - q);

  const pts = [];
  let last = null;
  for (const a of angles) {
    if (last !== null && a - last < 1e-7) continue;
    last = a;
    const dx = Math.cos(a), dy = Math.sin(a);
    let best = Infinity;
    for (const s of segs) {
      const sx = s[2] - s[0], sy = s[3] - s[1];
      const denom = dx * sy - dy * sx;
      if (Math.abs(denom) < 1e-12) continue;
      const qx = s[0] - ox, qy = s[1] - oy;
      const t = (qx * sy - qy * sx) / denom;
      const u = (qx * dy - qy * dx) / denom;
      if (t > 1e-9 && u >= -1e-9 && u <= 1 + 1e-9 && t < best) best = t;
    }
    if (best < Infinity) pts.push([ox + dx * best, oy + dy * best]);
  }
  return pts;
}

// Smooth noise from a few sines with fixed phases per light: no jumps from frame to frame.
function wave(seed, time, speeds) {
  let v = 0;
  speeds.forEach((sp, i) => { v += Math.sin(time * sp + seed * (i + 1) * 12.9898); });
  return v / speeds.length;
}

function seedOf(id) {
  let h = 0;
  for (const c of String(id)) h = (h * 31 + c.charCodeAt(0)) | 0;
  return (h % 1000) / 1000;
}

// Brightness and radius factors of a light at time (seconds).
export function flicker(light, time) {
  const s = seedOf(light.id);
  switch (light.effect) {
    case "fire": return { i: 1 - 0.18 * (0.5 + 0.5 * wave(s, time, [5.1, 8.7, 13.3])), r: 1 + 0.035 * wave(s, time, [3.3, 6.1]) };
    case "candle": return { i: 1 - 0.12 * (0.5 + 0.5 * wave(s, time, [7.3, 11.9, 17.1])), r: 1 + 0.02 * wave(s, time, [4.7, 9.2]) };
    case "pulse": return { i: 0.85 + 0.15 * Math.sin(time * 1.6 + s * 6.28), r: 1 + 0.03 * Math.sin(time * 1.6 + s * 6.28) };
    default: return { i: 1, r: 1 };
  }
}

export function animated(lights) {
  return (lights || []).some((l) => l.on !== false && l.effect && l.effect !== "none");
}

function polyArea(p) {
  let s = 0;
  for (let i = 0, j = p.length - 1; i < p.length; j = i++) s += p[j][0] * p[i][1] - p[i][0] * p[j][1];
  return Math.abs(s) / 2;
}

const clamp01 = (v) => Math.max(0, Math.min(1, v));

// The darkness of an area (a room), as the comment at the top says.
export function areaDarkness(area, darkness, indoorDarkness = 0.7) {
  const own = area.darkness == null ? null : clamp01(area.darkness);
  if (!area.indoor) return own ?? darkness;
  return Math.max(darkness, own ?? indoorDarkness);
}

function rgb(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex || "");
  const n = m ? parseInt(m[1], 16) : 0xffffff;
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

export class Lighting {
  constructor() {
    this.canvas = document.createElement("canvas");
    this.polys = new Map();   // light id → {key, poly}
    this.wallsKey = null;
    this.segments = [];
  }

  // The light polygons only change with the walls or the light's place and size.
  // wallsKey: anything that changes whenever a wall or door changes (default: the array itself).
  polygon(light, radius, walls, wallsKey = walls) {
    const wk = wallsKey;
    if (wk !== this.wallsRef) {
      this.wallsRef = wk;
      this.segments = blockingSegments(walls);
      this.polys.clear();
    }
    const key = `${light.x.toFixed(1)},${light.y.toFixed(1)},${radius.toFixed(1)}`;
    const hit = this.polys.get(light.id);
    if (hit && hit.key === key) return hit.poly;
    const poly = visibilityPolygon([light.x, light.y], this.segments, radius);
    this.polys.set(light.id, { key, poly });
    return poly;
  }

  // The light map: ambient light plus every light, at a reduced resolution (light is soft anyway).
  render(o) {
    const { width, height, lights, feetPx } = o;
    const q = Math.min(0.25, 2048 / Math.max(width, height, 1));
    const cw = Math.max(1, Math.ceil(width * q)), ch = Math.max(1, Math.ceil(height * q));
    if (this.canvas.width !== cw || this.canvas.height !== ch) {
      this.canvas.width = cw;
      this.canvas.height = ch;
    }
    const c = this.canvas.getContext("2d");
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.globalCompositeOperation = "source-over";
    const d = clamp01(o.darkness ?? 0.8);
    const [tr, tg, tb] = rgb(o.tint || "#141a2e");
    const ambient = (dk) => {
      const m = (t) => Math.round(255 * (1 - dk) + t * dk);
      return `rgb(${m(tr)},${m(tg)},${m(tb)})`;
    };
    c.fillStyle = ambient(d);
    c.fillRect(0, 0, cw, ch);
    c.setTransform(q, 0, 0, q, 0, 0);
    // Rooms with a darkness of their own, the big ones first so the ones inside them win.
    const areas = (o.areas || []).filter((a) => a.points && a.points.length >= 3)
      .map((a) => ({ points: a.points, size: polyArea(a.points), dk: areaDarkness(a, d, o.indoorDarkness ?? 0.7) }))
      .sort((a, b) => b.size - a.size);
    for (const a of areas) {
      c.fillStyle = ambient(a.dk);
      c.beginPath();
      a.points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
      c.closePath();
      c.fill();
    }
    // Darkvision: at least dim light within range and sight, fading out at the edge.
    c.globalCompositeOperation = "lighten";
    for (const v of o.viewers || []) {
      const radius = Math.max(0, v.range || 0) * feetPx;
      if (radius < 1) continue;
      const poly = this.polygon({ id: `dv:${v.id}`, x: v.x, y: v.y }, radius, o.walls, o.wallsKey);
      if (poly.length < 3) continue;
      const grad = c.createRadialGradient(v.x, v.y, 0, v.x, v.y, radius);
      grad.addColorStop(0, "rgba(150,150,150,1)");
      grad.addColorStop(0.85, "rgba(150,150,150,1)");
      grad.addColorStop(1, "rgba(150,150,150,0)");
      c.fillStyle = grad;
      c.beginPath();
      poly.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
      c.closePath();
      c.fill();
    }
    c.globalCompositeOperation = "lighter";
    for (const l of lights || []) {
      if (l.on === false) continue;
      const f = flicker(l, o.time || 0);
      const bright = Math.max(0, l.bright || 0) * feetPx * f.r;
      const total = bright + Math.max(0, l.dim || 0) * feetPx * f.r;
      if (total < 1) continue;
      const poly = this.polygon(l, total, o.walls, o.wallsKey);
      if (poly.length < 3) continue;
      const [r, g, b] = rgb(l.color);
      const I = Math.max(0, Math.min(1, l.intensity ?? 1)) * f.i;
      const col = (a) => `rgba(${r},${g},${b},${Math.max(0, Math.min(1, a))})`;
      const grad = c.createRadialGradient(l.x, l.y, 0, l.x, l.y, total);
      // 5e: bright light, then dim light (half), soft towards the edge.
      const bb = bright / total;
      if (bb > 0) {
        grad.addColorStop(0, col(I));
        grad.addColorStop(bb * 0.92, col(I * 0.95));
        grad.addColorStop(Math.min(1, bb + 0.06), col(I * 0.55));
      } else {
        grad.addColorStop(0, col(I * 0.6));
      }
      grad.addColorStop(Math.min(1, bb + (1 - bb) * 0.75), col(I * 0.35));
      grad.addColorStop(1, col(0));
      c.fillStyle = grad;
      c.beginPath();
      poly.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
      c.closePath();
      c.fill();
    }
    c.globalCompositeOperation = "source-over";
    return q;
  }

  // Light over the picture in ctx (set up in map pixels). Soft shadow edges from a slight blur;
  // blurPx is in ctx's device pixels (canvas filters ignore the transform).
  draw(ctx, o) {
    this.render(o);
    ctx.save();
    ctx.globalCompositeOperation = "multiply";
    const blur = Math.max(0, Math.round(o.blurPx ?? 4));
    if (blur && "filter" in ctx) ctx.filter = `blur(${blur}px)`;
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(this.canvas, 0, 0, o.width, o.height);
    ctx.restore();
  }
}

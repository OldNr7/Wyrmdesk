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
//   casters = [{id, points, height}] objects that block light (see "objects that block light" below),
//   castersKey: anything that changes whenever a caster changes (missing: shadows computed every time).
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

// ---------- objects that block light ----------
// casters = [{id, points: [[x, y], …], height}]: the object's outline (convex, in map pixels) and its
// height in feet or as a name of CASTER_HEIGHTS (low, mid, high; from a file, where Infinity can't go). The shadow ends where the line from the light over the object's top meets the ground,
// so a crate casts a short shadow and a pillar (height ≥ the light's) one like a wall. A light belonging
// to the object (light.obj = caster.id, a lantern asset) casts no shadow of it. A light standing on an
// object (inside its outline, a candle on a crate) lights its top; the object gets only a narrow, softened
// shadow all around (ON_TOP_RING), not the long one a light that low would really give, so the candle
// still lights the room. The other objects cast their shadows as from any light. Inside a high object (up
// to the ceiling) it casts none.

export const LIGHT_HEIGHT = 8;   // feet: a torch in a sconce, a lantern held up
const ON_TOP_RING = { low: 1.25, mid: 5 / 3 };   // feet of shadow around the object a light stands on
const ON_TOP_SHADE = 0.7;        // how much of the light that narrow shadow takes away
export const CASTER_HEIGHTS = { low: 3, mid: 5, high: Infinity };
const heightOf = (cs) => (typeof cs.height === "number" ? cs.height : CASTER_HEIGHTS[cs.height] ?? CASTER_HEIGHTS.mid);
// The flicker never makes a light more than this much larger (see flicker()).
const FLICKER_MAX = 1.05;

// Convex hull (monotone chain), counter-clockwise, without collinear points.
export function convexHull(points) {
  const p = points.map(([x, y]) => [x, y]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  if (p.length < 3) return p;
  const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const lower = [], upper = [];
  for (const q of p) {
    while (lower.length >= 2 && cross(lower[lower.length - 2], lower[lower.length - 1], q) <= 0) lower.pop();
    lower.push(q);
  }
  for (let i = p.length - 1; i >= 0; i--) {
    const q = p[i];
    while (upper.length >= 2 && cross(upper[upper.length - 2], upper[upper.length - 1], q) <= 0) upper.pop();
    upper.push(q);
  }
  lower.pop();
  upper.pop();
  return lower.concat(upper);
}

function insidePoly(poly, x, y) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

// The ground a caster hides from a light at (lx, ly): its outline plus the outline pushed away from the
// light, as far as the height allows, at most reach (the light's radius) beyond the object.
export function shadowPolygon(caster, lx, ly, reach, lightHeight = LIGHT_HEIGHT) {
  const h = heightOf(caster);
  const pts = [];
  for (const [x, y] of caster.points) {
    const dx = x - lx, dy = y - ly;
    const d = Math.hypot(dx, dy) || 1e-6;
    const far = (d + reach) / d;
    const f = h >= lightHeight ? far : Math.min(far, lightHeight / (lightHeight - h));
    pts.push([x, y], [lx + dx * f, ly + dy * f]);
  }
  return convexHull(pts);
}

// The casters that throw a shadow from this light: within its reach, not its own object, not a high
// object it stands in; inside: the light stands on it.
function castersFor(light, casters, reach) {
  const out = [];
  for (const cs of casters || []) {
    if (!cs.points || cs.points.length < 3 || (light.obj && cs.id === light.obj)) continue;
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const [x, y] of cs.points) {
      if (x < x0) x0 = x; if (x > x1) x1 = x;
      if (y < y0) y0 = y; if (y > y1) y1 = y;
    }
    if (x1 < light.x - reach || x0 > light.x + reach || y1 < light.y - reach || y0 > light.y + reach) continue;
    const inside = insidePoly(cs.points, light.x, light.y);
    if (inside && heightOf(cs) === Infinity) continue;
    out.push({ caster: cs, inside });
  }
  return out;
}

// The polygon pulled in by d towards its middle, pushed out for a negative d (for convex outlines).
function inset(poly, d) {
  const cx = poly.reduce((a, p) => a + p[0], 0) / poly.length, cy = poly.reduce((a, p) => a + p[1], 0) / poly.length;
  return poly.map(([x, y]) => {
    const r = Math.hypot(x - cx, y - cy) || 1;
    const k = Math.max(0, 1 - d / r);
    return [cx + (x - cx) * k, cy + (y - cy) * k];
  });
}

function tracePoly(c, poly) {
  c.beginPath();
  poly.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
  c.closePath();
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
    this.scratch = document.createElement("canvas");   // one light at a time, for its object shadows
    this.shadows = new Map(); // light id → {key, list: [{caster, poly}]}
  }

  // The shadow polygons of a light; they change with the light's place and size or with the casters.
  shadowsOf(light, reach, casters, castersKey, feetPx) {
    const key = `${light.x.toFixed(1)},${light.y.toFixed(1)},${reach.toFixed(1)},${feetPx},${castersKey ?? ""}`;
    const hit = this.shadows.get(light.id);
    if (castersKey != null && hit && hit.key === key) return hit.list;
    const found = castersFor(light, casters, reach);
    const list = found.map(({ caster, inside }) => {
      if (!inside) return { caster, poly: shadowPolygon(caster, light.x, light.y, reach, light.height ?? LIGHT_HEIGHT) };
      // The object the light stands on: a narrow ring around it, only darkened.
      const h = heightOf(caster);
      const ring = (h <= CASTER_HEIGHTS.low ? ON_TOP_RING.low : ON_TOP_RING.mid) * feetPx;
      return { caster, poly: inset(caster.points, -ring), shade: ON_TOP_SHADE };
    });
    this.shadows.set(light.id, { key, list });
    return list;
  }

  // One light with object shadows: drawn on the scratch canvas, the shadows cut out, the objects' own
  // tops lit again, then added to the light map c (set up for map pixels at scale q).
  shadowedLight(c, l, poly, fill, total, shadows, q, feetPx) {
    const x0 = Math.floor((l.x - total) * q), y0 = Math.floor((l.y - total) * q);
    const sw = Math.ceil((l.x + total) * q) - x0 + 1, sh = Math.ceil((l.y + total) * q) - y0 + 1;
    const s = this.scratch;
    if (s.width < sw || s.height < sh) {
      s.width = Math.max(s.width, sw);
      s.height = Math.max(s.height, sh);
    }
    const sc = s.getContext("2d");
    sc.setTransform(1, 0, 0, 1, 0, 0);
    sc.globalCompositeOperation = "source-over";
    sc.clearRect(0, 0, sw, sh);
    sc.setTransform(q, 0, 0, q, -x0, -y0);
    sc.fillStyle = fill;
    tracePoly(sc, poly);
    sc.fill();
    sc.globalCompositeOperation = "destination-out";
    sc.fillStyle = "#000";
    for (const sh2 of shadows) {
      sc.globalAlpha = sh2.shade ?? 1;
      tracePoly(sc, sh2.poly);
      sc.fill();
    }
    sc.globalAlpha = 1;
    sc.globalCompositeOperation = "source-over";
    sc.fillStyle = fill;
    for (const sh2 of shadows) {
      sc.save();
      tracePoly(sc, poly);
      sc.clip();
      // A little inside the outline: the soft edges of the light map would otherwise carry the lit
      // top into the start of the shadow.
      tracePoly(sc, inset(sh2.caster.points, 0.4 * feetPx));
      sc.fill();
      sc.restore();
    }
    c.save();
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.globalCompositeOperation = "lighter";
    c.drawImage(s, 0, 0, sw, sh, x0, y0, sw, sh);
    c.restore();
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
      const bright0 = Math.max(0, l.bright || 0) * feetPx;
      const total0 = bright0 + Math.max(0, l.dim || 0) * feetPx;
      if (total0 < 1) continue;
      // Polygon and shadows for the largest the flicker gets: computed once, not in every frame.
      const reach = total0 * FLICKER_MAX;
      const poly = this.polygon(l, reach, o.walls, o.wallsKey);
      if (poly.length < 3) continue;
      const bright = bright0 * f.r, total = total0 * f.r;
      const [r, g, b] = rgb(l.color);
      const I = Math.max(0, Math.min(1, l.intensity ?? 1)) * f.i;
      const col = (a) => `rgba(${r},${g},${b},${Math.max(0, Math.min(1, a))})`;
      const gradient = (ctx) => {
        const grad = ctx.createRadialGradient(l.x, l.y, 0, l.x, l.y, total);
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
        return grad;
      };
      const shadows = o.casters && o.casters.length ? this.shadowsOf(l, reach, o.casters, o.castersKey, feetPx) : [];
      if (shadows.length) {
        this.shadowedLight(c, l, poly, gradient(this.scratch.getContext("2d")), reach, shadows, q, feetPx);
        continue;
      }
      c.fillStyle = gradient(c);
      tracePoly(c, poly);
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

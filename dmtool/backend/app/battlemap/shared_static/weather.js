// Weather over a battlemap, on a Canvas 2D: drifting fog, rain, snow, all pushed by the wind.
// Meant to be shared like light.js: Wyrmforge's editor shows it as preview, Wyrmdesk's battlemap
// shall use the same file on the table. Everything works in map pixels; nothing depends on the editor.
// Nothing is kept per frame: every drop and flake follows from its number and the time, so the
// picture at a given time is always the same (a baked export uses time 0).
//
//   weather = { fog: 0…1, fogColor: "#rrggbb", rain: 0…1, snow: 0…1,
//               windFrom: compass degrees the wind comes from (0 north, 90 east), wind: 0…1 }
//
//   const w = new Weather();
//   w.draw(ctx, { width, height, cell, weather, time, shelter });
// draws over whatever ctx shows, ctx being set up in map pixels; cell = map pixels per grid cell,
// shelter = polygons [[x, y], …] that stay dry and clear (rooms indoors).
//
// Shared file: Wyrmforge (backend/app/static/weather.js) is where it is changed; Wyrmdesk keeps a copy in
// dmtool/backend/app/battlemap/shared_static/weather.js.

export const DEFAULT_WEATHER = { fog: 0, fogColor: "#c9ced4", rain: 0, snow: 0, windFrom: 315, wind: 0.3 };

export function weatherActive(w) {
  return !!w && (w.fog > 0 || w.rain > 0 || w.snow > 0);
}

const MAX_PARTICLES = 8000;
const TILE = 256;            // fog noise tile in pixels
const TILE_CELLS = 9;        // … spread over this many grid cells

// A repeatable random number in [0, 1) for drop i, cycle k.
function rnd(i, k = 0) {
  const x = Math.sin(i * 12.9898 + k * 78.233 + 0.5) * 43758.5453;
  return x - Math.floor(x);
}

const mod = (a, m) => ((a % m) + m) % m;

// Seamless value noise, a few octaves: soft clouds that tile without seams.
function noiseTile(color) {
  const c = document.createElement("canvas");
  c.width = c.height = TILE;
  const cx = c.getContext("2d");
  const img = cx.createImageData(TILE, TILE);
  const n = parseInt((color || "#c9ced4").slice(1), 16);
  const r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
  const octaves = [[4, 0.5], [8, 0.27], [16, 0.15], [32, 0.08]];
  const lattices = octaves.map(([p], o) => {
    const v = new Float32Array(p * p);
    for (let i = 0; i < v.length; i++) v[i] = rnd(i + 1, o + 1);
    return v;
  });
  const smooth = (t) => t * t * (3 - 2 * t);
  for (let y = 0; y < TILE; y++) {
    for (let x = 0; x < TILE; x++) {
      let s = 0;
      octaves.forEach(([p, amp], o) => {
        const fx = (x / TILE) * p, fy = (y / TILE) * p;
        const x0 = Math.floor(fx), y0 = Math.floor(fy);
        const tx = smooth(fx - x0), ty = smooth(fy - y0);
        const L = lattices[o];
        const at = (i, j) => L[mod(j, p) * p + mod(i, p)];
        const top = at(x0, y0) * (1 - tx) + at(x0 + 1, y0) * tx;
        const bottom = at(x0, y0 + 1) * (1 - tx) + at(x0 + 1, y0 + 1) * tx;
        s += amp * (top * (1 - ty) + bottom * ty);
      });
      const a = Math.max(0, Math.min(1, (s - 0.38) * 2.6));
      const k = (y * TILE + x) * 4;
      img.data[k] = r; img.data[k + 1] = g; img.data[k + 2] = b;
      img.data[k + 3] = Math.round(a * 255);
    }
  }
  cx.putImageData(img, 0, 0);
  return c;
}

export class Weather {
  constructor() {
    this.tiles = new Map();   // fog colour → noise canvas
  }

  draw(ctx, o) {
    const w = { ...DEFAULT_WEATHER, ...(o.weather || {}) };
    if (!weatherActive(w)) return;
    const { width, height, cell } = o;
    const time = o.time || 0;
    // Where the wind blows to, in map pixels (y down).
    const rad = (w.windFrom * Math.PI) / 180;
    const dir = [-Math.sin(rad), Math.cos(rad)];
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, width, height);
    for (const poly of o.shelter || []) {
      poly.forEach((p, i) => (i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1])));
      ctx.closePath();
    }
    ctx.clip("evenodd");
    const area = (width / cell) * (height / cell);
    if (w.rain > 0) this.rain(ctx, w, dir, width, height, cell, time, area);
    if (w.snow > 0) this.snow(ctx, w, dir, width, height, cell, time, area);
    if (w.fog > 0) this.fog(ctx, w, dir, width, height, cell, time);
    ctx.restore();
  }

  // Seen from above: short streaks that come and go in the wind's direction, a splash at the end.
  rain(ctx, w, dir, width, height, cell, time, area) {
    ctx.fillStyle = `rgba(12, 22, 36, ${0.18 * w.rain})`;
    ctx.fillRect(0, 0, width, height);
    const n = Math.min(MAX_PARTICLES, Math.round(area * 4 * w.rain));
    const life = 0.45;
    const speed = cell * (2.5 + 9 * w.wind);
    const streak = cell * (0.18 + 0.4 * w.wind);
    const streaks = new Path2D(), splashes = new Path2D();
    const sr = cell * 0.05;
    for (let i = 0; i < n; i++) {
      const t = time / life + rnd(i, 7);
      const k = Math.floor(t), f = t - k;
      const x = rnd(i, k * 2 + 1) * width + dir[0] * speed * f * life;
      const y = rnd(i, k * 2 + 2) * height + dir[1] * speed * f * life;
      if (f < 0.8) {
        streaks.moveTo(x, y);
        streaks.lineTo(x - dir[0] * streak, y - dir[1] * streak);
      } else {
        const r = sr * (0.4 + (f - 0.8) * 5);
        splashes.moveTo(x + r, y);
        splashes.arc(x, y, r, 0, Math.PI * 2);
      }
    }
    ctx.lineCap = "round";
    ctx.strokeStyle = `rgba(200, 215, 235, ${0.35 + 0.3 * w.rain})`;
    ctx.lineWidth = Math.max(1, cell * 0.018);
    ctx.stroke(streaks);
    ctx.strokeStyle = "rgba(200, 215, 235, 0.35)";
    ctx.lineWidth = Math.max(0.75, cell * 0.01);
    ctx.stroke(splashes);
  }

  // Flakes drifting with the wind and swaying a little; the ground gets a pale touch.
  snow(ctx, w, dir, width, height, cell, time, area) {
    ctx.fillStyle = `rgba(236, 241, 250, ${0.14 * w.snow})`;
    ctx.fillRect(0, 0, width, height);
    const n = Math.min(MAX_PARTICLES, Math.round(area * 3 * w.snow));
    const speed = cell * (0.12 + 1.1 * w.wind);
    const flakes = new Path2D();
    for (let i = 0; i < n; i++) {
      const s = 0.6 + rnd(i, 3) * 0.8;   // nearer flakes: bigger and faster
      const sway = Math.sin(time * (0.8 + rnd(i, 4)) + rnd(i, 5) * 6.28) * cell * 0.18;
      const x = mod(rnd(i, 1) * width + dir[0] * speed * s * time - dir[1] * sway, width);
      const y = mod(rnd(i, 2) * height + dir[1] * speed * s * time + dir[0] * sway, height);
      const r = cell * (0.018 + 0.022 * s);
      flakes.moveTo(x + r, y);
      flakes.arc(x, y, r, 0, Math.PI * 2);
    }
    ctx.fillStyle = "rgba(250, 252, 255, 0.85)";
    ctx.fill(flakes);
  }

  // A thin veil over everything plus two layers of cloud drifting at different speeds.
  fog(ctx, w, dir, width, height, cell, time) {
    let tile = this.tiles.get(w.fogColor);
    if (!tile) {
      tile = noiseTile(w.fogColor);
      this.tiles.set(w.fogColor, tile);
    }
    const n = parseInt((w.fogColor || "#c9ced4").slice(1), 16);
    ctx.fillStyle = `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${0.3 * w.fog})`;
    ctx.fillRect(0, 0, width, height);
    const pat = ctx.createPattern(tile, "repeat");
    if (!pat) return;
    const drift = cell * (0.06 + 0.5 * w.wind) * time;
    for (const [cells, speed, alpha, turn] of [[TILE_CELLS, 1, 0.85, 0], [TILE_CELLS * 1.7, 0.6, 0.6, 0.9]]) {
      const s = (cells * cell) / TILE;
      pat.setTransform(new DOMMatrix()
        .translate(dir[0] * drift * speed, dir[1] * drift * speed)
        .rotate((turn * 180) / Math.PI)
        .scale(s));
      ctx.globalAlpha = Math.min(1, alpha * w.fog * 1.2);
      ctx.fillStyle = pat;
      ctx.fillRect(0, 0, width, height);
    }
    ctx.globalAlpha = 1;
  }
}

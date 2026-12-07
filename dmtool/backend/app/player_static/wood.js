// Old, weathered planks for the quest board, painted on a canvas: uneven boards with gaps and joints, grain,
// knots, cracks, grey sun-bleached patches, damp stains, nail holes and scraps of torn-down notices. All from a
// fixed seed, so the board looks the same every evening; painted once per size (a few hundred milliseconds).

// Small, fast, repeatable random numbers from a seed (mulberry32).
export function rng(seed) {
  let a = seed * 2654435761 >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Smooth value noise in two dimensions, 0..1, and a few octaves of it.
function makeNoise(rand) {
  const perm = new Uint8Array(512);
  const val = new Float32Array(256);
  for (let i = 0; i < 256; i++) { perm[i] = i; val[i] = rand(); }
  for (let i = 255; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1));
    [perm[i], perm[j]] = [perm[j], perm[i]];
  }
  for (let i = 0; i < 256; i++) perm[i + 256] = perm[i];
  const noise = (x, y) => {
    const xf = Math.floor(x), yf = Math.floor(y);
    const xi = xf & 255, yi = yf & 255;
    let u = x - xf, v = y - yf;
    u = u * u * (3 - 2 * u);
    v = v * v * (3 - 2 * v);
    const a = val[perm[xi + perm[yi]]], b = val[perm[xi + 1 + perm[yi]]];
    const c = val[perm[xi + perm[yi + 1]]], d = val[perm[xi + 1 + perm[yi + 1]]];
    return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
  };
  const fbm = (x, y, octaves = 4) => {
    let sum = 0, amp = 0.5, norm = 0;
    for (let o = 0; o < octaves; o++) {
      sum += noise(x, y) * amp;
      norm += amp;
      x *= 2.03; y *= 2.03; amp *= 0.5;
    }
    return sum / norm;
  };
  return { noise, fbm };
}

// Weathered colours: brown, grey-brown, silvery grey (sun and rain).
const PLANK_COLORS = [[108, 80, 52], [92, 70, 50], [118, 96, 72], [84, 64, 46], [128, 112, 92], [100, 84, 66], [138, 124, 104], [76, 58, 42]];
const SILVER = [156, 148, 134];
const POST = [62, 45, 30];

const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);

export function paintWood(canvas, seed = 7) {
  const W = canvas.width, H = canvas.height;
  const ctx = canvas.getContext("2d");
  const rand = rng(seed);
  const { noise, fbm } = makeNoise(rand);
  const S = Math.min(W, H) / 800; // scale of details: sizes below are for an 800 px high board
  const postW = Math.round(W * 0.045);

  // Planks of uneven height, each with wavy edges, one to three boards with butt joints, a colour of its own.
  const planks = [];
  let y = 0;
  while (y < H) {
    const ph = H * (0.085 + rand() * 0.06);
    const joints = [];
    const nj = rand() < 0.25 ? 0 : rand() < 0.7 ? 1 : 2;
    for (let j = 0; j < nj; j++) joints.push(postW + (W - 2 * postW) * (0.18 + rand() * 0.64));
    joints.sort((a, b) => a - b);
    planks.push({
      top: y, h: ph, color: PLANK_COLORS[Math.floor(rand() * PLANK_COLORS.length)],
      bright: 0.82 + rand() * 0.38, weather: 0.2 + rand() * 0.9, off: rand() * 100, joints,
      wave: rand() * 50,
    });
    y += ph;
  }
  // Edge of plank k at column x (its top), wavy and a little crooked.
  const edge = (k, x) => {
    const p = planks[k];
    if (!p) return H + 10;
    if (k === 0) return -10;
    return p.top + (noise(x * 0.004 / S, p.wave) - 0.5) * 9 * S + (x / W - 0.5) * (p.wave % 7 - 3.5) * S;
  };

  const img = ctx.createImageData(W, H);
  const data = img.data;
  const tops = new Float32Array(planks.length + 1);
  for (let x = 0; x < W; x++) {
    for (let k = 0; k <= planks.length; k++) tops[k] = edge(k, x);
    const post = x < postW || x >= W - postW;
    let k = 0;
    for (let yy = 0; yy < H; yy++) {
      let r, g, b;
      if (post) {
        // The two upright posts: darker, grain running up.
        const px = x < postW ? x : x - (W - postW);
        const t = fbm(yy / (300 * S), px / (10 * S) + (x < postW ? 0 : 40), 4);
        const lines = 0.5 + 0.5 * Math.sin(t * 46);
        const side = Math.min(px, postW - px) / postW;
        const shade = (0.7 + 0.18 * lines + 0.25 * (fbm(px / (60 * S) + 9, yy / (90 * S), 3) - 0.5)) * (0.65 + 0.7 * Math.min(side * 2.4, 0.5));
        r = POST[0] * shade; g = POST[1] * shade; b = POST[2] * shade;
      } else {
        while (k < planks.length - 1 && yy >= tops[k + 1]) k++;
        const p = planks[k];
        const top = tops[k], bottom = tops[k + 1];
        const dEdge = Math.min(yy - top, bottom - yy);
        // Gap between planks: dark, a little wider in places.
        const gap = (1.4 + 2.6 * noise(x * 0.01 / S, k * 3.1)) * S;
        let jointD = 1e9;
        for (const jx of p.joints) jointD = Math.min(jointD, Math.abs(x - jx - (noise(yy * 0.05 / S, jx) - 0.5) * 3 * S));
        if (dEdge < gap || jointD < 1.6 * S) {
          const d = Math.min(dEdge / gap, jointD / (1.6 * S));
          const v = 14 + 18 * d;
          r = v; g = v * 0.8; b = v * 0.6;
        } else {
          const t = fbm(x / (420 * S) + p.off, (yy - top) / (11 * S) + p.off, 4);
          const lines = 0.5 + 0.5 * Math.sin(t * 38 + (yy - top) / (7 * S));
          const mottled = fbm(x / (130 * S) + p.off * 2, yy / (45 * S), 3);
          let shade = p.bright * (0.78 + 0.16 * lines + 0.22 * (mottled - 0.5));
          // Rounded, worn edges of each board; joints too.
          shade *= 0.62 + 0.38 * clamp(Math.min(dEdge, jointD) / (9 * S), 0, 1);
          // Sun and rain: silvery grey patches.
          const wz = clamp((fbm(x / (280 * S) + 31, yy / (170 * S) + p.off, 4) - 0.38) * 2.8, 0, 1) * p.weather * 0.9;
          // Damp stains, darker towards the ground.
          const damp = clamp((fbm(x / (110 * S) + 77, yy / (85 * S), 3) - 0.58) * 3, 0, 1) * 0.35 + clamp((yy / H - 0.7) * 1.2, 0, 0.3);
          // Fine scratches and dirt.
          const grit = (noise(x / (2.2 * S), yy / (2.2 * S)) - 0.5) * 0.09;
          const base = p.color;
          r = (base[0] * (1 - wz) + SILVER[0] * wz) * shade;
          g = (base[1] * (1 - wz) + SILVER[1] * wz) * shade;
          b = (base[2] * (1 - wz) + SILVER[2] * wz) * shade;
          const dk = 1 - damp + grit;
          r *= dk; g *= dk * 0.98; b *= dk * 0.95;
        }
      }
      const i = (yy * W + x) * 4;
      data[i] = clamp(r, 0, 255);
      data[i + 1] = clamp(g, 0, 255);
      data[i + 2] = clamp(b, 0, 255);
      data[i + 3] = 255;
    }
  }
  ctx.putImageData(img, 0, 0);

  const inner = (x) => x > postW + 10 * S && x < W - postW - 10 * S;
  // Knots: a dark eye with rings of bent grain.
  for (const p of planks) {
    const n = rand() < 0.35 ? 0 : rand() < 0.7 ? 1 : 2;
    for (let i = 0; i < n; i++) {
      const kx = postW + (W - 2 * postW) * (0.05 + rand() * 0.9);
      const ky = p.top + p.h * (0.3 + rand() * 0.4);
      const rx = (8 + rand() * 14) * S, ry = rx * (0.45 + rand() * 0.25);
      for (let ring = 4; ring >= 1; ring--) {
        ctx.beginPath();
        ctx.ellipse(kx, ky, rx * (1 + ring * 0.55), ry * (1 + ring * 0.35), 0, 0, Math.PI * 2);
        ctx.strokeStyle = `rgba(40,25,12,${0.1 + 0.05 * (4 - ring)})`;
        ctx.lineWidth = 1.4 * S;
        ctx.stroke();
      }
      const grad = ctx.createRadialGradient(kx, ky, 0, kx, ky, rx);
      grad.addColorStop(0, "rgba(22,12,5,0.95)");
      grad.addColorStop(0.6, "rgba(45,28,14,0.8)");
      grad.addColorStop(1, "rgba(60,40,22,0)");
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.ellipse(kx, ky, rx, ry, 0, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // Cracks along the grain, from board ends and joints, with a light lip below.
  const crack = (x0, y0, dir, len) => {
    const pts = [[x0, y0]];
    let cx = x0, cy = y0;
    const steps = Math.max(4, Math.round(len / (8 * S)));
    for (let i = 0; i < steps; i++) {
      cx += dir * (len / steps);
      cy += (rand() - 0.5) * 3 * S;
      pts.push([cx, cy]);
    }
    for (const [color, dy, w] of [["rgba(200,180,150,0.18)", 1.2 * S, 1.2 * S], ["rgba(15,8,3,0.85)", 0, 1.6 * S]]) {
      ctx.beginPath();
      pts.forEach(([px, py], i) => (i ? ctx.lineTo(px, py + dy) : ctx.moveTo(px, py + dy)));
      ctx.strokeStyle = color;
      ctx.lineWidth = w;
      ctx.lineCap = "round";
      ctx.stroke();
    }
  };
  for (const p of planks) {
    const ends = [postW, W - postW, ...p.joints];
    for (const ex of ends) {
      if (rand() < 0.45) continue;
      const dir = ex === W - postW ? -1 : ex === postW ? 1 : rand() < 0.5 ? 1 : -1;
      crack(ex + dir * 2 * S, p.top + p.h * (0.25 + rand() * 0.5), dir, (30 + rand() * 160) * S);
    }
  }

  // Remains of older notices: torn scraps of paper under a nail, and empty nail holes.
  for (let i = 0; i < 9; i++) {
    const x = postW + (W - 2 * postW) * (0.04 + rand() * 0.92);
    const y0 = H * (0.08 + rand() * 0.86);
    if (!inner(x)) continue;
    if (rand() < 0.55) {
      const w = (14 + rand() * 30) * S, h = (10 + rand() * 26) * S;
      ctx.save();
      ctx.translate(x, y0);
      ctx.rotate((rand() - 0.5) * 0.8);
      ctx.beginPath();
      const n = 9;
      for (let j = 0; j < n; j++) {
        const a = (j / n) * Math.PI * 2;
        const rr = 0.55 + rand() * 0.6;
        const px = Math.cos(a) * w * rr, py = Math.sin(a) * h * rr + h * 0.4;
        j ? ctx.lineTo(px, py) : ctx.moveTo(px, py);
      }
      ctx.closePath();
      ctx.fillStyle = `rgba(${200 + rand() * 25},${182 + rand() * 20},${128 + rand() * 20},0.92)`;
      ctx.shadowColor = "rgba(0,0,0,0.45)";
      ctx.shadowBlur = 3 * S;
      ctx.shadowOffsetY = 1.5 * S;
      ctx.fill();
      ctx.restore();
      nailHead(ctx, x, y0, 4.5 * S, rand);
    } else {
      ctx.beginPath();
      ctx.arc(x, y0, 2.2 * S, 0, Math.PI * 2);
      ctx.fillStyle = "rgba(10,5,2,0.85)";
      ctx.fill();
      ctx.beginPath();
      ctx.arc(x + 1.3 * S, y0 + 2.2 * S, 3.5 * S, 0, Math.PI * 2);
      ctx.fillStyle = "rgba(110,50,20,0.25)"; // rust run-off
      ctx.fill();
    }
  }

  // Each board nailed to the posts: rusty heads near both ends.
  for (const p of planks) {
    for (const nx of [postW * 0.5, W - postW * 0.5]) {
      for (const f of [0.3, 0.7]) {
        if (rand() < 0.2) continue;
        nailHead(ctx, nx + (rand() - 0.5) * 6 * S, p.top + p.h * f + (rand() - 0.5) * 4 * S, (3.5 + rand() * 1.5) * S, rand);
      }
    }
  }

  // Darker towards the edges, as if lit by the tavern's lamps.
  const vig = ctx.createRadialGradient(W / 2, H * 0.45, Math.min(W, H) * 0.3, W / 2, H * 0.5, Math.max(W, H) * 0.75);
  vig.addColorStop(0, "rgba(0,0,0,0)");
  vig.addColorStop(1, "rgba(0,0,0,0.55)");
  ctx.fillStyle = vig;
  ctx.fillRect(0, 0, W, H);
}

function nailHead(ctx, x, y, r, rand) {
  const grad = ctx.createRadialGradient(x - r * 0.35, y - r * 0.35, 0, x, y, r);
  const rust = rand() < 0.6;
  grad.addColorStop(0, rust ? "#9a6a44" : "#8d877d");
  grad.addColorStop(0.55, rust ? "#5e3218" : "#4b4741");
  grad.addColorStop(1, "#1d140d");
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fillStyle = grad;
  ctx.shadowColor = "rgba(0,0,0,0.55)";
  ctx.shadowBlur = r * 0.8;
  ctx.shadowOffsetY = r * 0.4;
  ctx.fill();
  ctx.shadowColor = "transparent";
}

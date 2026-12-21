// Compass rose for the battlemap: on the beamer in a corner of the screen (settings.compass_corner), in the
// DM's view in the same corner of the beamer frame. The map's north (scene.north, degrees clockwise from
// the top of the map) plus the beamer's rotation give where its N points.

const GOLD = "#e8c15a", GOLD_DARK = "#8a6d2a", RED = "#d9534f", RED_DARK = "#9e3430";

// Size and margin in beamer pixels: about 4 cm across on the table at ppi pixels per inch.
export function compassSize(ppi, w, h) {
  const r = Math.min(ppi * 0.8, Math.min(w, h) * 0.12);
  return { r, margin: Math.max(ppi * 0.3, r * 0.3) };
}

// Centre of the compass on a w × h screen (origin top left); left: pixels covered along the left edge
// (the tracker strip).
export function compassPlace(corner, w, h, r, margin, left = 0) {
  const x = corner === "tl" || corner === "bl" ? left + margin + r : w - margin - r;
  const y = corner === "tl" || corner === "tr" ? margin + r : h - margin - r;
  return [x, y];
}

// One point of the rose, along -y: a light and a dark half, like a raised edge.
function point(ctx, len, width, light, dark) {
  ctx.fillStyle = light;
  ctx.beginPath();
  ctx.moveTo(0, -len);
  ctx.lineTo(width, 0);
  ctx.lineTo(0, 0);
  ctx.closePath();
  ctx.fill();
  ctx.fillStyle = dark;
  ctx.beginPath();
  ctx.moveTo(0, -len);
  ctx.lineTo(-width, 0);
  ctx.lineTo(0, 0);
  ctx.closePath();
  ctx.fill();
}

// The rose at (x, y), radius r, its N towards angle (degrees clockwise from up). labels: [N, E, S, W]
// in the user's language.
export function drawCompass(ctx, x, y, r, angle, labels) {
  ctx.save();
  ctx.translate(x, y);
  ctx.fillStyle = "rgba(16, 14, 11, 0.6)";
  ctx.beginPath();
  ctx.arc(0, 0, r, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = GOLD;
  ctx.globalAlpha = 0.85;
  ctx.lineWidth = r * 0.035;
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(0, 0, r * 0.62, 0, Math.PI * 2);
  ctx.lineWidth = r * 0.015;
  ctx.stroke();
  ctx.globalAlpha = 1;
  ctx.rotate((angle * Math.PI) / 180);
  for (let i = 0; i < 4; i++) {
    ctx.save();
    ctx.rotate(Math.PI / 4 + (i * Math.PI) / 2);
    point(ctx, r * 0.42, r * 0.09, GOLD, GOLD_DARK);
    ctx.restore();
  }
  for (let i = 0; i < 4; i++) {
    ctx.save();
    ctx.rotate((i * Math.PI) / 2);
    if (i === 0) point(ctx, r * 0.66, r * 0.13, RED, RED_DARK);
    else point(ctx, r * 0.62, r * 0.12, GOLD, GOLD_DARK);
    ctx.restore();
  }
  ctx.fillStyle = GOLD;
  ctx.beginPath();
  ctx.arc(0, 0, r * 0.05, 0, Math.PI * 2);
  ctx.fill();
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  labels.forEach((label, i) => {
    const a = (i * Math.PI) / 2;
    ctx.font = `bold ${r * (i === 0 ? 0.26 : 0.21)}px 'Cinzel', 'Segoe UI', serif`;
    ctx.fillStyle = i === 0 ? "#f3dfa0" : GOLD;
    ctx.fillText(label, Math.sin(a) * r * 0.8, -Math.cos(a) * r * 0.8);
  });
  ctx.restore();
}

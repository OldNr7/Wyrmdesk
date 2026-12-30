// Embers slowly rising, as on wyrmdesk.ch (charcreator/backend/app/player_static/embers.js), here for
// the beamer's title screen: runs only while it is shown. Not tied to "reduce motion" as there: that is a
// setting of the DM's computer (Windows reports it when its animation effects are off, often just for speed),
// the beamer is for the table, and torches and weather on the map don't follow it either.
// onFrame(now) runs with every picture drawn, for other slow movements to go along at the same rate.
export function embers(canvas, onFrame = () => {}) {
  const ctx = canvas.getContext && canvas.getContext("2d");
  let w = 0, h = 0, sparks = [], running = false;

  function spark(anywhere) {
    return {
      x: Math.random() * w,
      y: anywhere ? Math.random() * h : h + 10,
      r: 0.8 + Math.random() * 2.4,
      vy: 0.3 + Math.random() * 0.9,
      drift: Math.random() * Math.PI * 2,
      life: 0.4 + Math.random() * 0.6,
    };
  }

  function resize() {
    // At the page's own resolution, never more: the embers are soft blobs, and on a sharp screen double resolution
    // would be four times the pixels to draw and hand to the graphics card, 30 times a second.
    const dpr = 1;
    w = canvas.clientWidth; h = canvas.clientHeight;
    canvas.width = w * dpr; canvas.height = h * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const count = Math.round(Math.min(90, (w * h) / 20000));
    sparks = Array.from({ length: count }, () => spark(true));
  }

  // 30 pictures a second: the embers rise slowly, the eye sees no difference, the graphics card half the work.
  let last = 0;
  function frame(now) {
    if (!running) return;
    if (now - last < 1000 / 30 - 2) { requestAnimationFrame(frame); return; }
    const steps = last ? Math.min(3, Math.round((now - last) / (1000 / 60))) : 2;
    last = now;
    ctx.clearRect(0, 0, w, h);
    for (const s of sparks) {
      // As far as they would have risen at 60 pictures a second.
      for (let i = 0; i < steps; i++) {
        s.y -= s.vy;
        s.drift += 0.012;
        s.x += Math.sin(s.drift) * 0.35;
      }
      const fade = Math.max(0, Math.min(1, s.y / h)) * s.life;
      if (s.y < -10) Object.assign(s, spark(false));
      const g = ctx.createRadialGradient(s.x, s.y, 0, s.x, s.y, s.r * 4);
      g.addColorStop(0, `rgba(255, 200, 140, ${0.9 * fade})`);
      g.addColorStop(0.4, `rgba(224, 112, 95, ${0.45 * fade})`);
      g.addColorStop(1, "rgba(224, 112, 95, 0)");
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(s.x, s.y, s.r * 4, 0, Math.PI * 2);
      ctx.fill();
    }
    onFrame(now);
    requestAnimationFrame(frame);
  }

  return {
    start() {
      if (!ctx) return;
      if (canvas.clientWidth !== w || canvas.clientHeight !== h) resize();
      if (!running) { running = true; last = 0; requestAnimationFrame(frame); }
    },
    stop() { running = false; },
  };
}

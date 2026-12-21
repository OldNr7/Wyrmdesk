// Glut, die langsam aufsteigt, wie auf wyrmdesk.ch. Nur Dekoration: hinter allem, ohne Klicks,
// aus bei "weniger Bewegung" und während das Blatt gedruckt wird.
(() => {
  const canvas = document.getElementById("embers");
  if (!canvas || !canvas.getContext || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const ctx = canvas.getContext("2d");
  let w = 0, h = 0, sparks = [];

  function resize() {
    // In der Auflösung der Seite, nie feiner: Die Funken sind weich, doppelt so fein wären es viermal so viele Pixel.
    w = innerWidth; h = innerHeight;
    canvas.width = w; canvas.height = h;
    const count = Math.round(Math.min(60, (w * h) / 26000));
    sparks = Array.from({ length: count }, () => spark(true));
  }

  function spark(anywhere) {
    return {
      x: Math.random() * w,
      y: anywhere ? Math.random() * h : h + 10,
      r: 0.6 + Math.random() * 1.8,
      vy: 0.25 + Math.random() * 0.7,
      drift: Math.random() * Math.PI * 2,
      life: 0.4 + Math.random() * 0.6,
    };
  }

  // Höchstens 30 Bilder pro Sekunde (etwas darunter, damit ein 60-Hz-Bildschirm sicher jedes zweite nimmt): Die
  // Kopfzeile zeichnet den Hintergrund weich, und das kostet die Grafikkarte jedes Bild von Neuem. Im
  // Hintergrund-Tab hält der Browser requestAnimationFrame selbst an.
  let last = 0;
  function frame(now) {
    requestAnimationFrame(frame);
    if (now - last < 1000 / 30 - 2) return;
    const steps = last ? Math.min(3, Math.round((now - last) / (1000 / 60))) : 2;
    last = now;
    ctx.clearRect(0, 0, w, h);
    for (const s of sparks) {
      // So weit, wie sie bei 60 Bildern pro Sekunde gestiegen wären, auf jedem Bildschirm gleich schnell.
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
  }

  resize();
  addEventListener("resize", resize);
  requestAnimationFrame(frame);
})();

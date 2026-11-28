// Switch between the three parts of the Kampagnenbuch from their headers:
// "Kampagnenbuch | Kampf | Karte", the current one marked. Loaded as a plain script by the
// Kampagnenbuch (/shared/nav.js), the tracker and the battlemap (kb/shared/nav.js). At the old
// addresses (ports 8420/8430) the links go to the Kampagnenbuch's port.
(() => {
  const PARTS = [
    ["", "📖", t("Kampagnenbuch")],
    ["tracker/", "⚔", t("Kampf")],
    ["map/", "🗺", t("Karte")],
  ];
  const onKb = location.port === "8440" || !["8420", "8421", "8430", "8431"].includes(location.port);
  const base = onKb ? "/" : `${location.protocol}//${location.hostname}:8440/`;
  const path = location.pathname;
  const current = !onKb
    ? (location.port === "8430" ? "map/" : "tracker/")
    : path.startsWith("/tracker/") ? "tracker/" : path.startsWith("/map/") ? "map/" : "";

  const style = document.createElement("style");
  style.textContent = `
    .kb-nav { display: inline-flex; gap: 2px; margin: 0 6px; padding: 2px; border-radius: 7px;
      background: rgba(0, 0, 0, 0.18); flex-shrink: 0; }
    .kb-logo { display: block; width: 28px; height: 28px; margin-right: -4px; }
    .kb-nav a { padding: 3px 10px; border-radius: 5px; font-size: 13px; line-height: 1.5; white-space: nowrap;
      color: var(--leather-text, #f3dca0); text-decoration: none; opacity: 0.8; }
    .kb-nav a:hover { opacity: 1; background: rgba(255, 255, 255, 0.08); text-decoration: none; }
    .kb-nav a.on { opacity: 1; background: var(--panel, #fffdf8); color: var(--heading, #5c2e1a); font-weight: 600; }
    /* Keep the switcher in place when moving between the parts: the titles in front of it get one
       width, and each link reserves room for its bold (current) label so marking it shifts nothing. */
    header h1 { width: 172px; overflow: hidden; text-overflow: ellipsis; }
    .kb-nav a { text-align: center; }
    .kb-nav a span { display: inline-flex; flex-direction: column; }
    .kb-nav a span::after { content: attr(data-label); font-weight: 600; height: 0; overflow: hidden; visibility: hidden; }
    /* The campaign dropdown, same size in all three parts. */
    header #campaign, header #campaign-select { width: 220px; max-width: 220px; font-size: 14px; }
    /* The handbook, right after the switcher. */
    .kb-help { display: inline-flex; align-items: center; justify-content: center; width: 26px; height: 26px;
      margin-left: -2px; border-radius: 50%; flex-shrink: 0; font-weight: 700; font-size: 14px; line-height: 1;
      color: var(--leather-text, #f3dca0); background: rgba(0, 0, 0, 0.18); text-decoration: none; opacity: 0.8; }
    .kb-help:hover { opacity: 1; background: rgba(255, 255, 255, 0.12); text-decoration: none; }
    /* Too little room (fitHeader below): step by step the title goes, labels give way to their
       symbol (data-icon, full text as tooltip), the fields get narrower. */
    header.fit-1 h1 { display: none; }
    header.fit-3 .kb-nav a:not(.on) span, header.fit-5 .kb-nav a span { display: none; }
    header[class*="fit-"] .kb-nav a span::after { display: none; }
    header .fit-icon { font-size: 0 !important; letter-spacing: 0; }
    header .fit-icon::before { content: attr(data-icon); font-size: 15px; line-height: 1; }
    header.fit-4 #scene-title { max-width: 140px; overflow: hidden; text-overflow: ellipsis; }
    header.fit-5 #campaign, header.fit-5 #campaign-select { width: 150px; max-width: 150px; }
    header.fit-5 #search-wrap { min-width: 90px; }`;
  document.head.append(style);

  // Back to where each part was left: its last address (the Kampagnenbuch's entry in the #hash and
  // so on), kept per window for this session. The parts restore the rest (scroll, encounter, scene).
  const LAST_KEY = "wyrmdesk.last.";
  const lastOf = (href) => {
    try {
      const last = sessionStorage.getItem(LAST_KEY + href);
      return last && last.startsWith("/" + href) ? last : null;
    } catch { return null; }
  };
  const remember = () => {
    if (!onKb) return;
    try { sessionStorage.setItem(LAST_KEY + current, location.pathname + location.search + location.hash); } catch { /* private mode */ }
  };
  remember();
  window.addEventListener("hashchange", remember);
  window.addEventListener("pagehide", remember);

  const nav = document.createElement("nav");
  nav.className = "kb-nav";
  nav.setAttribute("aria-label", t("Bereiche"));
  for (const [href, icon, label] of PARTS) {
    const a = document.createElement("a");
    const last = onKb && href !== current ? lastOf(href) : null;
    a.href = last || base + href;
    a.innerHTML = `${icon} <span data-label="${label}">${label}</span>`;
    a.title = label;
    if (href === current) {
      a.className = "on";
      a.setAttribute("aria-current", "page");
    }
    nav.append(a);
  }
  // The handbook in the UI language, at the chapter of the current part; a new tab, so a running
  // fight or scene stays open. "zurueck" lets the handbook offer the way back to this part.
  const de = window.UI_DE !== false;
  const chapter = { "": de ? "kampagnenbuch" : "campaign-book", "tracker/": "tracker", "map/": de ? "karte" : "map" }[current];
  const help = document.createElement("a");
  help.className = "kb-help";
  help.href = `${base}handbuch/${de ? "de" : "en"}/?zurueck=${encodeURIComponent(current || "start")}#${chapter}`;
  help.target = "_blank";
  help.rel = "noopener";
  help.textContent = "?";
  help.title = t("Handbuch");
  help.setAttribute("aria-label", t("Handbuch"));

  // The Wyrmdesk logo in front of the title (decorative, the title names the part).
  const logo = document.createElement("img");
  logo.className = "kb-logo";
  logo.src = base + "shared/brand/wyrmdesk-logo-dunkel.svg";
  logo.alt = "";
  logo.width = logo.height = 28;
  const place = () => {
    const h1 = document.querySelector("header h1");
    if (h1) {
      h1.before(logo);
      h1.after(nav);
      nav.after(help);
    }
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", place);
  else place();

  // ---------- header fitting ----------

  // Wide enough: everything as it is. Otherwise the levels fit-1 … fit-5 one after the other until
  // nothing sticks out; [data-icon][data-fit="n"] shows only its symbol from level n on. Measured
  // again when the window changes and when a text in the header does (date, scene, tracker).
  const MAX_FIT = 5;
  const baseTitles = new WeakMap();
  let header = null;
  let busy = false;

  function setLevel(level) {
    for (let i = 1; i <= MAX_FIT; i++) header.classList.toggle(`fit-${i}`, i <= level);
    for (const el of header.querySelectorAll("[data-icon][data-fit]")) {
      if (!baseTitles.has(el)) baseTitles.set(el, el.getAttribute("title") || "");
      const compact = level >= Number(el.dataset.fit);
      el.classList.toggle("fit-icon", compact);
      const base = baseTitles.get(el);
      const text = el.textContent.replace(el.dataset.icon, "").trim();
      // A shown value (date, encounter) goes into the tooltip, in front of what the button does.
      const full = el.hasAttribute("data-fit-text") ? [text, base].filter(Boolean).join(" · ") : base || text;
      if (compact) el.setAttribute("title", full);
      else if (base) el.setAttribute("title", base);
      else el.removeAttribute("title");
    }
  }

  function fitHeader() {
    if (!header || busy) return;
    busy = true;
    let level = 0;
    setLevel(0);
    while (level < MAX_FIT && header.scrollWidth > header.clientWidth + 1) setLevel(++level);
    busy = false;
  }

  let queued = false;
  const queueFit = () => {
    if (queued) return;
    queued = true;
    // A timeout, not requestAnimationFrame: that one waits while the window is in the background.
    setTimeout(() => { queued = false; fitHeader(); }, 30);
  };

  function startFitting() {
    header = document.querySelector("header");
    if (!header) return;
    new ResizeObserver(queueFit).observe(header);
    window.addEventListener("resize", queueFit);
    new MutationObserver(() => { if (!busy) queueFit(); }).observe(header,
      { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ["hidden"] });
    window.addEventListener("load", queueFit);  // web fonts change the widths
    if (document.fonts) document.fonts.ready.then(queueFit);
    queueFit();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", startFitting);
  else startFitting();
})();

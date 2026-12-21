// Monster sheet and the helpers around it, shared by the Kampagnenbuch (bestiary) and the combat tracker
// (encounters). Player characters use the full sheet from charsheet.js, which must be loaded first.
// Expects the page to define escapeHtml().

const TYPE_ICONS = {
  aberration: "🐙",
  beast: "🐺",
  celestial: "👼",
  construct: "🤖",
  dragon: "🐉",
  elemental: "🔥",
  fey: "🧚",
  fiend: "😈",
  giant: "🧌",
  humanoid: "👤",
  monstrosity: "🦖",
  ooze: "🟢",
  plant: "🌿",
  undead: "💀",
};

// The line an import leaves in the notes ("Importiert von Open5e (…)") is stored in German: it is how the
// app tells an import's note from the DM's own. Shown in the page's language.
const ORIGIN_TEXTS = [
  ["Importiert aus den Wyrmdesk-Inhalten", t("Importiert aus den Wyrmdesk-Inhalten")],
  ["Importiert aus eingefügtem Text", t("Importiert aus eingefügtem Text")],
  ["Importiert von", t("Importiert von")],
  ["Importiert aus", t("Importiert aus")],
  ["SRD-Ausrüstung", t("SRD-Ausrüstung")],
  ["2024-Regeln", t("2024-Regeln")],
  ["eigener Inhalt", t("eigener Inhalt")],
  ["noch nicht verifiziert", t("noch nicht verifiziert")],
];
function originText(notes) {
  const text = String(notes ?? "");
  if (UI_DE || !text.startsWith("Importiert")) return text;
  const [first, ...rest] = text.split("\n");
  return [ORIGIN_TEXTS.reduce((line, [de, shown]) => line.replace(de, () => shown), first), ...rest].join("\n");
}

function iconFor(kind, creatureType) {
  if (kind === "pc") return "🧑";
  const key = (creatureType || "").toLowerCase();
  for (const [type, icon] of Object.entries(TYPE_ICONS)) {
    if (key.includes(type)) return icon;
  }
  return "👹";
}

function typeOptionsHtml(selected) {
  const sel = (selected || "").toLowerCase();
  let html = `<option value="" ${sel ? "" : "selected"}>${t("-- kein Typ --")}</option>`;
  for (const type of Object.keys(TYPE_ICONS)) {
    const label = type.charAt(0).toUpperCase() + type.slice(1);
    html += `<option value="${type}" ${sel === type ? "selected" : ""}>${TYPE_ICONS[type]} ${label}</option>`;
  }
  // Open5e types like "swarm of Tiny beasts" aren't in the list; keep them selectable so saving doesn't wipe them.
  if (sel && !(sel in TYPE_ICONS)) {
    html += `<option value="${escapeHtml(selected)}" selected>${iconFor("monster", selected)} ${escapeHtml(selected)}</option>`;
  }
  return html;
}

// ---------- monster sheet ----------
// Read-only, styled after the classic D&D character sheet; the form for a monster is in the Kampagnenbuch's
// entryform.js. Player characters get the class-aware sheet from charsheet.js (also used by /spieler/).

// Monster fields the shared sheet (charsheet.js) has no place for: rows of their own here.
const MONSTER_PROFICIENCIES = [["saving_throws", t("Rettungswürfe")], ["skills", t("Fertigkeiten")]];
const MONSTER_EXTRA_KEYS = ["saving_throws", "skills", "alignment"];
// stat_block.size as the rules write it (Open5e, D&D Beyond), shown in German.
const MONSTER_SIZES = [["Tiny", t("Winzig")], ["Small", t("Klein")], ["Medium", t("Mittelgross")], ["Large", t("Gross")],
  ["Huge", t("Riesig")], ["Gargantuan", t("Gigantisch")]];
const sizeLabel = (s) => (MONSTER_SIZES.find(([k]) => k.toLowerCase() === String(s || "").toLowerCase()) || [s, s])[1];

// Markdown where the page has the renderer (the Kampagnenbuch loads marked), else plain lines.
// The text may come from someone else's library file: HTML in it is shown as text, and a link leads to a
// web page or nowhere.
let monsterRenderer = null;
function monsterMarkdown(text) {
  if (window.marked?.Marked) {
    monsterRenderer ||= new window.marked.Marked({
      gfm: true,
      breaks: true,
      renderer: { html: (token) => escapeHtml(token.text) },
      walkTokens: (token) => {
        if ((token.type === "link" || token.type === "image") && !/^(https?:\/\/|\/|#)/i.test(token.href)) token.href = "#";
      },
    });
    return monsterRenderer.parse(String(text));
  }
  return escapeHtml(text).replace(/\n/g, "<br>");
}

function monsterSheetHtml(entity) {
  const f = sheetFields(entity, "monster");
  const sb = (entity && entity.stat_block) || {};
  for (const key of MONSTER_EXTRA_KEYS) f[key] = sb[key] || null;
  f.size = sb.size || null;
  const show = (v, fmt) => (valOrEmpty(v) === "" ? "–" : escapeHtml(String(fmt ? fmt(v) : v)));
  const field = (key, cls, fmt) => `<div class="${cls} ${String(valOrEmpty(f[key])).length > 10 ? "long" : ""}">${show(f[key], fmt)}</div>`;
  const info = (html, label) => `
      <div class="cs-info">
        ${html}
        <div class="cs-small-label">${label}</div>
      </div>`;
  const headerInfo = info(`<div class="cs-info-val">${show(f.size, sizeLabel)}</div>`, t("Grösse"))
    + info(`<div class="cs-info-val">${show(f.creature_type, capitalize)}</div>`, t("Typ"))
    + info(field("challenge_rating", "cs-info-val"), t("Herausforderungsgrad"))
    + (f.alignment ? info(field("alignment", "cs-info-val"), t("Gesinnung")) : "");

  const abilities = ABILITIES.map(([key, short, long]) => {
    const score = f.abilities[key];
    return `
      <div class="cs-ability" title="${long}">
        <div class="cs-ability-label">${short}</div>
        <div class="cs-ability-mod" data-mod="${key}">${abilityMod(score)}</div>
        <div class="cs-ability-score">${show(score)}</div>
      </div>`;
  }).join("");

  const defRows = (list) => list.filter(([key]) => f[key])
    .map(([key, label]) => `
        <div class="cs-def-row">
          <div class="cs-def-label">${label}</div>
          ${field(key, "cs-def-val")}
        </div>`)
    .join("");
  const panel = (title, rows) => (rows ? `
        <div class="cs-panel">
          <div class="cs-panel-title">${title}</div>
          ${rows}
        </div>` : "");
  const defenses = panel(t("Rettungswürfe &amp; Fertigkeiten"), defRows(MONSTER_PROFICIENCIES))
    + panel(t("Resistenzen &amp; Immunitäten"), defRows(DEFENSES));

  // The book's text (D&D Beyond import: description, variants, lair, madness), closed by default.
  const description = sb.description
    ? `<details class="cs-panel cs-description">
        <summary class="cs-panel-title">${t("Beschreibung aus dem Buch")}</summary>
        <div class="prose">${monsterMarkdown(sb.description)}</div>
      </details>`
    : "";

  const features = FEATURE_SECTIONS.map(([key, title]) => {
    const items = sb[key] || [];
    const intro = key === "legendary_actions" && sb.legendary_desc ? sb.legendary_desc : "";
    if (items.length === 0 && !intro) return "";
    const entries = items
      // Spell lists are lines of their own ("At will: …").
      .map((i) => `<div class="cs-feature">${i.name ? `<b>${escapeHtml(i.name)}.</b> ` : ""}${escapeHtml(i.desc || "").replace(/\n/g, "<br>")}</div>`)
      .join("");
    return `
      <div class="cs-panel">
        <div class="cs-panel-title">${title}</div>
        ${intro ? `<div class="cs-feature">${escapeHtml(intro)}</div>` : ""}
        ${entries}
      </div>`;
  }).join("");

  const notes = f.notes
    ? `<div class="cs-notes">
        ${field("notes", "cs-notes-val", originText)}
        <div class="cs-small-label">${t("Notizen")}</div>
      </div>`
    : "";

  return `
    <div class="char-sheet monster">
      <div class="cs-header">
        <div class="cs-name">
          ${field("name", "cs-name-val")}
          <div class="cs-small-label">${t("Monster")}</div>
        </div>
        <div class="cs-header-info">${headerInfo}</div>
      </div>

      <div class="cs-combat">
        <div class="cs-ac" title="${t("Rüstungsklasse")}">
          <svg viewBox="0 0 24 28" aria-hidden="true"><path d="${SHEET_SHIELD_PATH}" /></svg>
          ${field("ac", "cs-ac-val")}
          <div class="cs-ac-label">RK</div>
        </div>
        <div class="cs-box">
          ${field("initiative_bonus", "cs-box-val", signed)}
          <div class="cs-small-label">${t("Initiative")}</div>
        </div>
        <div class="cs-box">
          ${field("speed", "cs-box-val")}
          <div class="cs-small-label">${t("Bewegungsrate")}</div>
        </div>
        <div class="cs-box cs-hp">
          ${field("max_hp", "cs-box-val")}
          <div class="cs-small-label">${t("Trefferpunkte-Max.")}</div>
        </div>
      </div>

      <div class="cs-abilities">${abilities}</div>

      <div class="cs-extras">
        <div class="cs-passive">
          ${field("passive_perception", "cs-passive-val")}
          <div class="cs-passive-label">${t("Passive Wahrnehmung")}</div>
        </div>
        <div class="cs-languages">
          ${field("senses", "cs-languages-val")}
          <div class="cs-small-label">${t("Sinne")}</div>
        </div>
        <div class="cs-languages">
          ${field("languages", "cs-languages-val")}
          <div class="cs-small-label">${t("Sprachen")}</div>
        </div>
      </div>

      ${defenses}
      ${features}
      ${description}
      ${notes}
    </div>
  `;
}

function renderCharSheet(entity, kind = "pc") {
  return kind === "monster" ? monsterSheetHtml(entity) : pcSheetHtml(entity, false);
}

function charSubtitle(pc) {
  const sb = pc.stat_block || {};
  const cls = [sb.char_class, sb.subclass && `(${sb.subclass})`].filter(Boolean).join(" ");
  return [sb.race, cls, sb.class_key && t("Stufe {n}", { n: sb.level ?? 1 })].filter(Boolean).join(" · ");
}


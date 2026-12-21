// Rendert einen Schnellzugriff-Treffer (Monster/Item/Zauber/Klassen-Art) als Lesekarte. Von der
// Battlemap (lookup.js) und vom Beamer (player_static/app.js) gleichermassen genutzt, damit beide
// exakt dieselbe Karte zeigen. Klassischer Script-Tag, erwartet renderCharSheet/itemSheetHtml/
// spellSheetHtml aus monstersheet.js/charsheet.js, falls die Seite sie geladen hat.
window.escapeHtml ??= (s) => String(s ?? "").replace(/[&<>"']/g, (c) => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function optionDetailHtml(o) {
  const d = o.data || {};
  const facts = [];
  if (d.hit_die) facts.push(["Trefferwürfel", d.hit_die]);
  if (d.caster_type) facts.push(["Zauberwirker", d.caster_type]);
  if (d.asi) facts.push(["Attributswerte", d.asi]);
  if (d.speed) facts.push(["Geschwindigkeit", d.speed]);
  if (d.feat_type) facts.push(["Art", d.feat_type]);
  if (d.prerequisite) facts.push(["Voraussetzung", d.prerequisite]);
  const factsHtml = facts.length
    ? `<dl>${facts.map(([k, v]) => `<dt>${escapeHtml(k)}</dt><dd>${escapeHtml(v)}</dd>`).join("")}</dl>` : "";
  // Deutsche Texte, wo die Bibliothek eine Übersetzung hat (translate.py, desc_de/name_de), wie in der
  // Bibliothek des Kampagnenbuchs; sonst und in der englischen Oberfläche das Original.
  const text = (en, de) => (typeof deTextHtml === "function" ? deTextHtml(en, de) : `<p>${escapeHtml(en || de || "")}</p>`);
  const name = (en, de) => {
    const shown = typeof localized === "function" ? localized(en, de) : en;
    if (!shown || shown === en) return escapeHtml(en || "");
    // "Odemwaffe (Gem Dragonborn)" und "Breath Weapon (Gem Dragonborn)": die Klammer nur einmal.
    const tail = / \([^()]*\)$/.exec(shown)?.[0];
    const orig = tail && en.endsWith(tail) ? en.slice(0, -tail.length) : en;
    return `${escapeHtml(shown)} <span class="lookup-orig">(${escapeHtml(orig)})</span>`;
  };
  const list = d.features || d.traits || d.benefits || [];
  const listHtml = list.length
    ? list.map((f) => `<div class="lookup-feature"><b>${name(f.name, f.name_de)}</b>${f.desc || f.desc_de ? text(f.desc, f.desc_de) : ""}</div>`).join("")
    : "";
  return `<div class="lookup-option">
    <h3>${name(o.name, o.name_de)}</h3>
    ${factsHtml}
    ${o.desc || o.desc_de ? text(o.desc, o.desc_de) : ""}
    ${listHtml}
  </div>`;
}

function renderLookupEntity(kind, entity) {
  if (kind === "monster" && typeof renderCharSheet === "function") return renderCharSheet(entity, "monster");
  if (kind === "item" && typeof itemSheetHtml === "function") return itemSheetHtml(entity);
  if (kind === "spell" && typeof spellSheetHtml === "function") return spellSheetHtml(entity);
  return optionDetailHtml(entity);
}

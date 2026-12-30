// Bestiary, items and spells: the library the combat tracker used to keep, moved here with its pages.
// Classic script, so charsheet.js and monstersheet.js (which read the global state) see the same data;
// app.js shows the pages (#library) when their topic is picked in the rail.

const state = {
  customMonsters: [],
  items: [],
  spells: [],
};

const expandedMonsterStats = new Set();

// A spell or an item on the beamer: its name as the title, the sheet below. Hidden again with the
// "📽 ✕" badge in the header, like a handout.
async function showSheetOnBeamer(name, sheet) {
  try {
    await api("/api/display", "POST", { title: name, sheet });
  } catch (err) {
    alert(err.message);
  }
}

async function api(path, method = "GET", body) {
  // Guards against the swapped argument order used by static/app.js/battlemap's api(method, url, body):
  // a call copied from there would otherwise send a request with the method as its path.
  if (!/^(GET|POST|PUT|PATCH|DELETE)$/.test(method)) {
    throw new Error(`api(): "${method}" ist keine HTTP-Methode – Reihenfolge ist api(path, method, body)`);
  }
  const resp = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!resp.ok) {
    const text = await resp.text();
    throw Object.assign(new Error(`${method} ${path} -> ${resp.status}: ${text}`), { status: resp.status });
  }
  if (resp.status === 204) return null;
  return resp.json();
}

async function uploadAvatar(avatarPath, file) {
  const resp = await fetch(`${avatarPath}?filename=${encodeURIComponent(file.name)}`, {
    method: "POST",
    body: file,
  });
  if (!resp.ok) throw new Error(await resp.text());
  return resp.json();
}

function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

// Where a monster or item came from (its source column): made here, Open5e or an .odt/.docx file,
// or the D&D Beyond book import (book_import.py).
const librarySourceLabel = (s) => ({ import: t("Importiert (Open5e, Datei)"), ddb: t("D&D Beyond") })[s] || t("Eigene Erstellung");

// The list shows only the start of the notes; all of it is on the sheet (📖 Stats).
const firstLine = (s) => {
  const lines = String(s || "").split("\n").filter((l) => l.trim());
  return lines.length > 1 ? `${lines[0]} …` : lines[0] || "";
};

const noEntriesHtml = (all) =>
  `<p class="muted">${all.length ? t("Keine Treffer für die aktuellen Filter.") : t("Noch leer. „⇩ Importieren“ holt zum Beispiel die Grundregeln.")}</p>`;

// ---------- bestiary: custom monsters ----------

async function loadCustomMonsters() {
  state.customMonsters = await api("/api/monsters/custom");
  rebuildBestiaryFilterOptions();
  renderCustomMonsters();
}

// ---- bestiary filters ----

const bestiaryFilters = { search: "", types: new Set(), crs: new Set(), sources: new Set(), needsReview: false };
let openBestiaryFilter = null;

function crToNumber(cr) {
  if (!cr) return -1;
  if (cr.includes("/")) {
    const [n, d] = cr.split("/").map(Number);
    return n / d;
  }
  return parseFloat(cr);
}

function renderBestiaryFilterMenu(key, values, selectedSet, labelFn) {
  const el = document.getElementById(`bestiary-filter-${key}`);
  if (values.length === 0) {
    el.innerHTML = `<p class="muted" style="margin:4px;">${t("Keine Werte vorhanden.")}</p>`;
    return;
  }
  el.innerHTML = values
    .map(
      (v) => `
    <label class="status-option">
      <input type="checkbox" data-value="${escapeHtml(v)}" ${selectedSet.has(v) ? "checked" : ""} />
      <span>${labelFn(v)}</span>
    </label>`
    )
    .join("");
  el.querySelectorAll("input[type=checkbox]").forEach((cb) => {
    cb.addEventListener("change", (e) => {
      const val = e.target.dataset.value;
      if (e.target.checked) selectedSet.add(val);
      else selectedSet.delete(val);
      updateBestiaryFilterToggleLabels();
      renderCustomMonsters();
    });
  });
}

function updateBestiaryFilterToggleLabels() {
  const specs = { type: [t("Typ"), bestiaryFilters.types], cr: ["CR", bestiaryFilters.crs], source: [t("Quelle"), bestiaryFilters.sources] };
  // Scope to buttons with no data-scope (or an explicit "bestiary" one) so this
  // doesn't also sweep up the item/spell filter toggles, which share the CSS class
  // but use different filter keys.
  document.querySelectorAll(".bestiary-filter-toggle").forEach((btn) => {
    const scope = btn.dataset.scope || "bestiary";
    if (scope !== "bestiary") return;
    const [base, set] = specs[btn.dataset.filter];
    btn.textContent = set.size > 0 ? `${base} (${set.size}) ▾` : `${base} ▾`;
    btn.classList.toggle("active-filter", set.size > 0);
  });
}

function rebuildBestiaryFilterOptions() {
  const types = new Set(state.customMonsters.map((m) => m.creature_type || ""));
  const crs = new Set(state.customMonsters.map((m) => m.challenge_rating || ""));
  for (const t of [...bestiaryFilters.types]) if (!types.has(t)) bestiaryFilters.types.delete(t);
  for (const c of [...bestiaryFilters.crs]) if (!crs.has(c)) bestiaryFilters.crs.delete(c);

  renderBestiaryFilterMenu(
    "type",
    [...types].sort(),
    bestiaryFilters.types,
    (type) => (type ? `${iconFor("monster", type)} ${type.charAt(0).toUpperCase() + type.slice(1)}` : t("Kein Typ"))
  );
  renderBestiaryFilterMenu("cr", [...crs].sort((a, b) => crToNumber(a) - crToNumber(b)), bestiaryFilters.crs, (c) =>
    c ? `CR ${escapeHtml(c)}` : t("Kein CR")
  );
  renderBestiaryFilterMenu("source", ["custom", "import", "ddb"], bestiaryFilters.sources, librarySourceLabel);
  updateBestiaryFilterToggleLabels();
}

// Shared by bestiary/item/spell filter sidebars: scope defaults to "bestiary"
// for the original monster filters, which predate the data-scope attribute
// but already follow the same "<scope>-filter-<key>" id convention.
document.querySelectorAll(".bestiary-filter-toggle").forEach((btn) => {
  btn.addEventListener("click", (e) => {
    e.stopPropagation();
    const scope = btn.dataset.scope || "bestiary";
    const menuId = `${scope}-filter-${btn.dataset.filter}`;
    openBestiaryFilter = openBestiaryFilter === menuId ? null : menuId;
    document.querySelectorAll(".bestiary-filter-menu").forEach((m) => m.classList.add("hidden"));
    if (openBestiaryFilter) document.getElementById(openBestiaryFilter).classList.remove("hidden");
  });
});

document.addEventListener("click", (e) => {
  if (openBestiaryFilter !== null && !e.target.closest(".bestiary-filter-group")) {
    openBestiaryFilter = null;
    document.querySelectorAll(".bestiary-filter-menu").forEach((m) => m.classList.add("hidden"));
  }
});

document.getElementById("bestiary-search").addEventListener("input", (e) => {
  bestiaryFilters.search = e.target.value.trim().toLowerCase();
  renderCustomMonsters();
});

document.getElementById("bestiary-filter-reset").addEventListener("click", () => {
  bestiaryFilters.search = "";
  bestiaryFilters.types.clear();
  bestiaryFilters.crs.clear();
  bestiaryFilters.sources.clear();
  bestiaryFilters.needsReview = false;
  document.getElementById("bestiary-search").value = "";
  document.getElementById("bestiary-filter-unverified").classList.remove("active-filter");
  rebuildBestiaryFilterOptions();
  renderCustomMonsters();
});

document.getElementById("bestiary-filter-unverified").addEventListener("click", (e) => {
  bestiaryFilters.needsReview = !bestiaryFilters.needsReview;
  e.target.classList.toggle("active-filter", bestiaryFilters.needsReview);
  renderCustomMonsters();
});

function getFilteredCustomMonsters() {
  return state.customMonsters.filter((m) => {
    if (bestiaryFilters.search && !m.name.toLowerCase().includes(bestiaryFilters.search)) return false;
    if (bestiaryFilters.types.size > 0 && !bestiaryFilters.types.has(m.creature_type || "")) return false;
    if (bestiaryFilters.crs.size > 0 && !bestiaryFilters.crs.has(m.challenge_rating || "")) return false;
    if (bestiaryFilters.sources.size > 0 && !bestiaryFilters.sources.has(m.source)) return false;
    if (bestiaryFilters.needsReview && m.verified) return false;
    return true;
  });
}

function renderCustomMonsters() {
  const el = document.getElementById("custom-monster-list");
  el.innerHTML = "";
  const filtered = getFilteredCustomMonsters();
  if (filtered.length === 0) {
    el.innerHTML = noEntriesHtml(state.customMonsters);
    return;
  }
  for (const m of filtered) {
    const wrap = document.createElement("div");

    const row = document.createElement("div");
    row.className = "list-item";

    if (isEditing("monsters", m.id)) {
      row.classList.add("editing");
      row.append(editorNode("monsters", m, {
        render: renderCustomMonsters,
        reload: loadCustomMonsters,
        // Reviewing and re-saving an import is how the DM confirms it's correct.
        change: (body) => ({ ...body, verified: true }),
      }));
    } else {
      // With a picture a click shows it in full size, the small button uploads another; without one
      // the placeholder itself uploads.
      const avatarEl = m.avatar_path
        ? `<span class="avatar-wrap"><img class="avatar" src="${m.avatar_path}" data-full-image title="${t("In voller Grösse zeigen")}" />
            <label class="avatar-upload" title="${t("Anderes Bild hochladen")}">📷<input type="file" accept="image/*" class="avatar-input" hidden /></label></span>`
        : `<label class="avatar-placeholder avatar-add" title="${t("Bild hochladen")}">${iconFor("monster", m.creature_type)}<input type="file" accept="image/*" class="avatar-input" hidden /></label>`;
      row.innerHTML = `
        ${avatarEl}
        <div class="row-text"><strong>${escapeHtml(m.name)}</strong>
        ${!m.verified ? `<span class="warn-text">${t("⚠ Zu kontrollieren")}</span>` : ""}
        <span class="muted">HP ${m.max_hp} · AC ${m.ac} · Init ${signed(m.initiative_bonus)} · CR ${escapeHtml(m.challenge_rating || "-")}</span>
        <span class="muted">${escapeHtml(firstLine(originText(m.notes)))}</span></div>
        <button class="ghost sb-toggle">${t("📖 Stats")}</button>
        ${!m.verified ? `<button class="ghost verify-btn">${t("✓ Verifizieren")}</button>` : ""}
        <button class="ghost copy-btn" title="${t("Neues Monster mit denselben Werten anlegen")}">${t("Kopieren")}</button>
        <button class="ghost edit-btn">${t("Bearbeiten")}</button>
        <button class="danger del-btn">${t("Löschen")}</button>
      `;
      row.querySelector(".avatar-input").addEventListener("change", async (e) => {
        const file = e.target.files[0];
        if (!file) return;
        await uploadAvatar(`/api/monsters/custom/${m.id}/avatar`, file);
        await loadCustomMonsters();
      });
      if (!m.verified) {
        row.querySelector(".verify-btn").addEventListener("click", async () => {
          await api(`/api/monsters/custom/${m.id}/verify`, "POST");
          await loadCustomMonsters();
        });
      }
      row.querySelector(".sb-toggle").addEventListener("click", () => {
        if (expandedMonsterStats.has(m.id)) expandedMonsterStats.delete(m.id);
        else expandedMonsterStats.add(m.id);
        renderCustomMonsters();
      });
      // A custom version of a monster: the copy opens for editing right away.
      row.querySelector(".copy-btn").addEventListener("click", async () => {
        const copy = await api("/api/monsters/custom", "POST", {
          name: `${m.name} (${t("Kopie")})`,
          max_hp: m.max_hp,
          ac: m.ac,
          initiative_bonus: m.initiative_bonus || 0,
          challenge_rating: m.challenge_rating,
          // Import notes ("Importiert aus …") belong to the original only.
          notes: /^Importiert/i.test(m.notes || "") ? null : m.notes,
          stat_block: m.stat_block,
          creature_type: m.creature_type,
        });
        startEditing("monsters", copy.id);
        await loadCustomMonsters();
        focusEditor("monsters", copy.id);
      });
      row.querySelector(".edit-btn").addEventListener("click", () => {
        startEditing("monsters", m.id);
        renderCustomMonsters();
      });
      row.querySelector(".del-btn").addEventListener("click", async () => {
        await api(`/api/monsters/custom/${m.id}`, "DELETE");
        await loadCustomMonsters();
      });
    }
    wrap.appendChild(row);

    if (expandedMonsterStats.has(m.id) && !isEditing("monsters", m.id)) {
      const sb = document.createElement("div");
      sb.innerHTML = renderCharSheet(m, "monster");
      wrap.appendChild(sb);
    }

    el.appendChild(wrap);
  }
}

// ---------- items & spells: shared generic filter helper ----------

function renderFilterMenu(elId, values, selectedSet, labelFn, onChange) {
  const el = document.getElementById(elId);
  if (!el) return;
  if (values.length === 0) {
    el.innerHTML = `<p class="muted" style="margin:4px;">${t("Keine Werte vorhanden.")}</p>`;
    return;
  }
  el.innerHTML = values
    .map(
      (v) => `
    <label class="status-option">
      <input type="checkbox" data-value="${escapeHtml(v)}" ${selectedSet.has(v) ? "checked" : ""} />
      <span>${labelFn(v)}</span>
    </label>`
    )
    .join("");
  el.querySelectorAll("input[type=checkbox]").forEach((cb) => {
    cb.addEventListener("change", (e) => {
      const val = e.target.dataset.value;
      if (e.target.checked) selectedSet.add(val);
      else selectedSet.delete(val);
      onChange();
    });
  });
}

function updateScopedFilterToggleLabels(scope, specs) {
  document.querySelectorAll(`.bestiary-filter-toggle[data-scope="${scope}"]`).forEach((btn) => {
    const [base, set] = specs[btn.dataset.filter];
    btn.textContent = set.size > 0 ? `${base} (${set.size}) ▾` : `${base} ▾`;
    btn.classList.toggle("active-filter", set.size > 0);
  });
}

// ---------- items (magic items) ----------

const itemFilters = { search: "", item_type: new Set(), rarity: new Set(), source: new Set() };
const RARITY_ORDER = ["common", "uncommon", "rare", "very rare", "legendary", "artifact", ""];

async function loadCustomItems() {
  state.items = await api("/api/items/custom");
  rebuildItemFilterOptions();
  renderCustomItems();
}

function rebuildItemFilterOptions() {
  const types = new Set(state.items.map((i) => i.item_type || ""));
  const rarities = new Set(state.items.map((i) => i.rarity || ""));
  for (const t of [...itemFilters.item_type]) if (!types.has(t)) itemFilters.item_type.delete(t);
  for (const r of [...itemFilters.rarity]) if (!rarities.has(r)) itemFilters.rarity.delete(r);

  const onChange = () => {
    updateItemFilterToggleLabels();
    renderCustomItems();
  };
  renderFilterMenu("item-filter-item_type", [...types].sort(), itemFilters.item_type, (type) => type || t("Kein Typ"), onChange);
  renderFilterMenu(
    "item-filter-rarity",
    [...rarities].sort((a, b) => RARITY_ORDER.indexOf(a) - RARITY_ORDER.indexOf(b)),
    itemFilters.rarity,
    (r) => (r ? r.charAt(0).toUpperCase() + r.slice(1) : t("Unbekannt")),
    onChange
  );
  renderFilterMenu(
    "item-filter-source",
    ["custom", "import", "ddb"],
    itemFilters.source,
    librarySourceLabel,
    onChange
  );
  updateItemFilterToggleLabels();
}

function updateItemFilterToggleLabels() {
  updateScopedFilterToggleLabels("item", {
    item_type: [t("Typ"), itemFilters.item_type],
    rarity: [t("Seltenheit"), itemFilters.rarity],
    source: [t("Quelle"), itemFilters.source],
  });
}

function getFilteredItems() {
  return state.items.filter((i) => {
    if (itemFilters.search && !i.name.toLowerCase().includes(itemFilters.search)) return false;
    if (itemFilters.item_type.size > 0 && !itemFilters.item_type.has(i.item_type || "")) return false;
    if (itemFilters.rarity.size > 0 && !itemFilters.rarity.has(i.rarity || "")) return false;
    if (itemFilters.source.size > 0 && !itemFilters.source.has(i.source)) return false;
    return true;
  });
}

const expandedItemStats = new Set();

// Placeholder for items without a picture, picked from the item type.
const ITEM_TYPE_ICONS = [
  ["potion", "🧪"],
  ["ring", "💍"],
  ["scroll", "📜"],
  ["wand", "🪄"],
  ["staff", "🦯"],
  ["rod", "🦯"],
  ["armor", "🛡️"],
  ["shield", "🛡️"],
  ["weapon", "⚔️"],
];

function itemIcon(itemType) {
  const t = (itemType || "").toLowerCase();
  const hit = ITEM_TYPE_ICONS.find(([key]) => t.includes(key));
  return hit ? hit[1] : "🎒";
}

function itemSummary(it) {
  const sb = it.stat_block || {};
  const w = itemWeightValue(it);
  const wp = sb.weapon && itemWeapon(it);
  const parts = [
    sb.armor
      ? `RK ${armorFormula(itemArmorFull(it))}`
      : wp
        ? `${diceDe(wp.damage_dice) || "–"} ${DAMAGE_TYPE_DE[wp.damage_type] || wp.damage_type || ""}${wp.bonus ? ` · ${t("Magie")} ${signed(wp.bonus)}` : ""}`.trim()
        : "",
    w ? `${w} ${weightUnit()}` : "",
  ];
  return parts.filter(Boolean).join(" · ");
}

function renderCustomItems() {
  const el = document.getElementById("custom-item-list");
  el.innerHTML = "";
  const filtered = getFilteredItems();
  if (filtered.length === 0) {
    el.innerHTML = noEntriesHtml(state.items);
    return;
  }
  for (const it of filtered) {
    const wrap = document.createElement("div");
    const row = document.createElement("div");
    row.className = "list-item";
    if (isEditing("items", it.id)) {
      row.classList.add("editing");
      row.append(editorNode("items", it, { render: renderCustomItems, reload: loadCustomItems }));
    } else {
      // With a picture a click shows it in full size, the small button uploads another; without one
      // the placeholder itself uploads.
      const avatarEl = it.avatar_path
        ? `<span class="avatar-wrap"><img class="avatar" src="${it.avatar_path}" data-full-image title="${t("In voller Grösse zeigen")}" />
            <label class="avatar-upload" title="${t("Anderes Bild hochladen")}">📷<input type="file" accept="image/*" class="avatar-input" hidden /></label></span>`
        : `<label class="avatar-placeholder avatar-add" title="${t("Bild hochladen")}">${itemIcon(it.item_type)}<input type="file" accept="image/*" class="avatar-input" hidden /></label>`;
      row.innerHTML = `
        ${avatarEl}
        <strong>${escapeHtml(it.name)}</strong>
        <span class="muted">${escapeHtml(it.item_type || "-")} · ${escapeHtml(it.rarity || "-")}${it.requires_attunement ? t(" · Attunement") : ""}${itemSummary(it) ? ` · <b>${escapeHtml(itemSummary(it))}</b>` : ""}</span>
        <span class="spacer"></span>
        ${it.avatar_path ? `<button class="ghost avatar-del-btn" title="${t("Bild entfernen")}">${t("✕ Bild")}</button>` : ""}
        <button class="ghost sb-toggle">${t("📖 Stats")}</button>
        <button class="ghost beamer-btn" title="${t("Name und Werte auf dem Beamer zeigen")}">${t("📽 Beamer")}</button>
        <button class="ghost copy-btn" title="${t("Neuen Gegenstand mit denselben Werten anlegen")}">${t("Kopieren")}</button>
        <button class="ghost edit-btn">${t("Bearbeiten")}</button>
        <button class="danger del-btn">${t("Löschen")}</button>
      `;
      row.querySelector(".beamer-btn").addEventListener("click", () => showSheetOnBeamer(it.name, itemSheetHtml(it)));
      row.querySelector(".avatar-input").addEventListener("change", async (e) => {
        const file = e.target.files[0];
        if (!file) return;
        await uploadAvatar(`/api/items/custom/${it.id}/avatar`, file);
        await loadCustomItems();
      });
      row.querySelector(".avatar-del-btn")?.addEventListener("click", async () => {
        await api(`/api/items/custom/${it.id}/avatar`, "DELETE");
        await loadCustomItems();
      });
      row.querySelector(".sb-toggle").addEventListener("click", () => {
        if (expandedItemStats.has(it.id)) expandedItemStats.delete(it.id);
        else expandedItemStats.add(it.id);
        renderCustomItems();
      });
      // The copy opens for editing right away, e.g. to make a "+1 Langschwert" of the longsword.
      row.querySelector(".copy-btn").addEventListener("click", async () => {
        const copy = await api("/api/items/custom", "POST", {
          name: `${it.name} (${t("Kopie")})`,
          item_type: it.item_type,
          rarity: it.rarity,
          requires_attunement: !!it.requires_attunement,
          desc: it.desc,
          stat_block: it.stat_block,
        });
        startEditing("items", copy.id);
        await loadCustomItems();
        focusEditor("items", copy.id);
      });
      row.querySelector(".edit-btn").addEventListener("click", () => {
        startEditing("items", it.id);
        renderCustomItems();
      });
      row.querySelector(".del-btn").addEventListener("click", async () => {
        await api(`/api/items/custom/${it.id}`, "DELETE");
        await loadCustomItems();
      });
    }
    wrap.appendChild(row);

    if (expandedItemStats.has(it.id) && !isEditing("items", it.id)) {
      const sb = document.createElement("div");
      sb.innerHTML = itemSheetHtml(it) + trFieldsHtml([[t("Beschreibung"), it.desc, it.desc_de]]);
      wrap.appendChild(sb);
    }

    el.appendChild(wrap);
  }
}

document.getElementById("item-search").addEventListener("input", (e) => {
  itemFilters.search = e.target.value.trim().toLowerCase();
  renderCustomItems();
});

document.getElementById("item-filter-reset").addEventListener("click", () => {
  itemFilters.search = "";
  itemFilters.item_type.clear();
  itemFilters.rarity.clear();
  itemFilters.source.clear();
  document.getElementById("item-search").value = "";
  rebuildItemFilterOptions();
  renderCustomItems();
});

// ---------- spells ----------

const spellFilters = { search: "", school: new Set(), level_int: new Set(), dnd_class: new Set(), source: new Set() };
const expandedSpellDesc = new Set();

function spellClassList(spell) {
  return (spell.dnd_class || "")
    .split(",")
    .map((c) => c.trim())
    .filter(Boolean);
}

function spellLevelLabel(lvl) {
  if (lvl === "" || lvl === null || lvl === undefined) return t("Unbekannt");
  return lvl === "0" ? t("Zaubertrick") : `Grad ${lvl}`;
}

async function loadCustomSpells() {
  state.spells = await api("/api/spells/custom");
  rebuildSpellFilterOptions();
  renderCustomSpells();
}

function rebuildSpellFilterOptions() {
  const schools = new Set(state.spells.map((s) => s.school || ""));
  const levels = new Set(state.spells.map((s) => String(s.level_int ?? "")));
  const classes = new Set(state.spells.flatMap((s) => spellClassList(s)));
  for (const v of [...spellFilters.school]) if (!schools.has(v)) spellFilters.school.delete(v);
  for (const v of [...spellFilters.level_int]) if (!levels.has(v)) spellFilters.level_int.delete(v);
  for (const v of [...spellFilters.dnd_class]) if (!classes.has(v)) spellFilters.dnd_class.delete(v);

  const onChange = () => {
    updateSpellFilterToggleLabels();
    renderCustomSpells();
  };
  renderFilterMenu("spell-filter-school", [...schools].sort(), spellFilters.school, (s) => s || t("Keine Schule"), onChange);
  renderFilterMenu(
    "spell-filter-level_int",
    [...levels].sort((a, b) => Number(a) - Number(b)),
    spellFilters.level_int,
    spellLevelLabel,
    onChange
  );
  renderFilterMenu("spell-filter-dnd_class", [...classes].sort(), spellFilters.dnd_class, (c) => c, onChange);
  renderFilterMenu(
    "spell-filter-source",
    ["custom", "import"],
    spellFilters.source,
    (s) => (s === "import" ? t("Importiert (Open5e)") : t("Eigene Erstellung")),
    onChange
  );
  updateSpellFilterToggleLabels();
}

function updateSpellFilterToggleLabels() {
  updateScopedFilterToggleLabels("spell", {
    school: [t("Schule"), spellFilters.school],
    level_int: [t("Grad"), spellFilters.level_int],
    dnd_class: [t("Klasse"), spellFilters.dnd_class],
    source: [t("Quelle"), spellFilters.source],
  });
}

function getFilteredSpells() {
  return state.spells.filter((s) => {
    if (spellFilters.search && !s.name.toLowerCase().includes(spellFilters.search)) return false;
    if (spellFilters.school.size > 0 && !spellFilters.school.has(s.school || "")) return false;
    if (spellFilters.level_int.size > 0 && !spellFilters.level_int.has(String(s.level_int ?? ""))) return false;
    if (spellFilters.dnd_class.size > 0) {
      const classes = spellClassList(s);
      if (!classes.some((c) => spellFilters.dnd_class.has(c))) return false;
    }
    if (spellFilters.source.size > 0 && !spellFilters.source.has(s.source)) return false;
    return true;
  });
}

function renderCustomSpells() {
  const el = document.getElementById("custom-spell-list");
  el.innerHTML = "";
  const filtered = getFilteredSpells();
  if (filtered.length === 0) {
    el.innerHTML = noEntriesHtml(state.spells);
    return;
  }
  for (const sp of filtered) {
    const wrap = document.createElement("div");
    const row = document.createElement("div");
    row.className = "list-item";
    if (isEditing("spells", sp.id)) {
      row.classList.add("editing");
      row.append(editorNode("spells", sp, { render: renderCustomSpells, reload: loadCustomSpells }));
    } else {
      const levelLabel = sp.level_int === 0 ? t("Zaubertrick") : sp.level_int != null ? `Grad ${sp.level_int}` : "";
      const school = spellSchoolIcon(sp.school);
      row.innerHTML = `
        <div class="avatar-placeholder school-icon" title="${escapeHtml(school.title)}">${school.icon}</div>
        <strong>${escapeHtml(sp.name)}</strong>
        <span class="muted">${escapeHtml(sp.school || "-")} · ${levelLabel} ${sp.concentration ? t("· Konzentration") : ""} ${sp.ritual ? t("· Ritual") : ""}</span>
        <span class="muted">${escapeHtml(sp.dnd_class || "")}</span>
        <span class="spacer"></span>
        <button class="ghost sb-toggle">${t("📖 Stats")}</button>
        <button class="ghost beamer-btn" title="${t("Name und Werte auf dem Beamer zeigen")}">${t("📽 Beamer")}</button>
        <button class="ghost edit-btn">${t("Bearbeiten")}</button>
        <button class="danger del-btn">${t("Löschen")}</button>
      `;
      row.querySelector(".beamer-btn").addEventListener("click", () => showSheetOnBeamer(sp.name, spellSheetHtml(sp)));
      row.querySelector(".sb-toggle").addEventListener("click", () => {
        if (expandedSpellDesc.has(sp.id)) expandedSpellDesc.delete(sp.id);
        else expandedSpellDesc.add(sp.id);
        renderCustomSpells();
      });
      row.querySelector(".edit-btn").addEventListener("click", () => {
        startEditing("spells", sp.id);
        renderCustomSpells();
      });
      row.querySelector(".del-btn").addEventListener("click", async () => {
        await api(`/api/spells/custom/${sp.id}`, "DELETE");
        await loadCustomSpells();
      });
    }
    wrap.appendChild(row);

    if (expandedSpellDesc.has(sp.id) && !isEditing("spells", sp.id)) {
      const details = document.createElement("div");
      details.innerHTML = spellSheetHtml(sp) + trFieldsHtml([
        [t("Beschreibung"), sp.desc, sp.desc_de], [t("Bei höherem Grad"), sp.higher_level, sp.higher_level_de], [t("Material"), sp.material, sp.material_de],
      ]);
      wrap.appendChild(details);
    }

    el.appendChild(wrap);
  }
}

document.getElementById("spell-search").addEventListener("input", (e) => {
  spellFilters.search = e.target.value.trim().toLowerCase();
  renderCustomSpells();
});

document.getElementById("spell-filter-reset").addEventListener("click", () => {
  spellFilters.search = "";
  spellFilters.school.clear();
  spellFilters.level_int.clear();
  spellFilters.dnd_class.clear();
  spellFilters.source.clear();
  document.getElementById("spell-search").value = "";
  rebuildSpellFilterOptions();
  renderCustomSpells();
});

// ---------- the head of every library page ----------

// Title, "＋ Neu" (the entry form below it), "⇩ Importieren" (importer.js) and "⇧ Exportieren" (exporter.js),
// the same on all pages.
function bindLibraryHead(head, title, reload) {
  const { kind } = head.dataset;
  head.innerHTML = `
    <div class="lib-title"><h2>${title}</h2><span class="spacer"></span>
      <button class="lib-new" aria-expanded="false" title="${NEW_ENTRY_TITLES[kind]}">${t("＋ Neu")}</button>
      <button class="ghost lib-import-btn">${t("⇩ Importieren")}</button>
      <button class="ghost lib-export-btn">${t("⇧ Exportieren")}</button></div>
    <div class="panel new-entry" hidden></div>`;
  bindNewEntry(head.querySelector(".lib-new"), head.querySelector(".new-entry"), kind, reload);
  head.querySelector(".lib-import-btn").addEventListener("click", () => openImporter(kind));
  head.querySelector(".lib-export-btn").addEventListener("click", () => openExporter(kind));
}

bindLibraryHead(document.querySelector("#lib-bestiary .lib-head"), t("Bestiarium"), () => loadCustomMonsters());
bindLibraryHead(document.querySelector("#lib-items .lib-head"), t("Items"), () => loadCustomItems());
bindLibraryHead(document.querySelector("#lib-spells .lib-head"), t("Zauber"), () => loadCustomSpells());

// Loaded once at start; the character sheets need items and spells as well.
window.libraryReady = Promise.all([loadCustomMonsters(), loadCustomItems(), loadCustomSpells()]);

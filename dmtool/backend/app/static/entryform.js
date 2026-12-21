// The form for a library entry, the same for every kind (monsters, items, spells and the character
// options of options.js), for new entries, changes and imported candidates: basics, values,
// description, then the lists of features. Classic script before library.js and options.js, whose
// escapeHtml(), state and parentClassNames() it uses when a form is built.
//
//   entryFormNode(kind, entry, {submitLabel, onSubmit, onCancel})   a ready form
//   readEntryForm(form, kind, entry)                                its {body} for POST/PUT, or {error, field}
//
// A field keeps what it can't show: values the form doesn't know stay in the entry, and a value whose
// text wasn't touched is stored as it was (Open5e's speed is an object, the field a text).

// ---------- building blocks ----------

const efOption = (value, label, current) =>
  `<option value="${escapeHtml(value)}" ${String(current ?? "") === String(value) ? "selected" : ""}>${escapeHtml(label)}</option>`;

// A labelled field; cls: "wide" (two columns) or "full" (the whole row).
const efField = (label, control, cls = "") => `<label class="ef-field ${cls}"><span>${label}</span>${control}</label>`;

const efInput = (key, label, value, { cls = "", type = "text", placeholder = "", attrs = "" } = {}) =>
  efField(label, `<input data-f="${key}" type="${type}" value="${escapeHtml(valOrEmpty(value))}" placeholder="${escapeHtml(placeholder)}" ${attrs} />`, cls);

const efArea = (key, label, value, { rows = 4, placeholder = "" } = {}) =>
  efField(label, `<textarea data-f="${key}" rows="${rows}" placeholder="${escapeHtml(placeholder)}">${escapeHtml(valOrEmpty(value))}</textarea>`, "full");

const efCheck = (attrs, label, checked, title = "") =>
  `<label class="ef-check" ${title ? `title="${escapeHtml(title)}"` : ""}><input type="checkbox" ${attrs} ${checked ? "checked" : ""} /> ${escapeHtml(label)}</label>`;

// A row of check boxes or small fields under one label.
const efGroup = (label, html, cls = "") => `<div class="ef-field full ${cls}"><span>${label}</span><div class="ef-row">${html}</div></div>`;

const efSection = (title, html, cls = "") => `<fieldset class="ef-section ${cls}"><legend>${title}</legend><div class="ef-grid">${html}</div></fieldset>`;

// A select of fixed values; one the list doesn't know (third-party books, typed by hand) stays selectable.
function efSelect(key, label, options, current, cls = "") {
  const cur = String(current ?? "");
  const hit = options.find(([v]) => String(v).toLowerCase() === cur.toLowerCase());
  const all = hit || !cur ? options : [...options, [cur, cur]];
  return efField(label, `<select data-f="${key}">${all.map(([v, l]) => efOption(v, l, hit ? hit[0] : cur)).join("")}</select>`, cls);
}

const efText = (form, key) => form.querySelector(`[data-f="${key}"]`).value.trim();
const efInt = (form, key) => {
  const n = parseInt(efText(form, key), 10);
  return isNaN(n) ? null : n;
};
// The text of a field for storing; untouched, it is the stored one to the letter (a text area turns
// \r\n into \n, which would part the text from its translation).
function efStored(form, key, stored) {
  const text = efText(form, key);
  return text === efPlain(stored) && text ? stored : text || null;
}
const efPlain = (s) => String(s ?? "").replace(/\r\n?/g, "\n").trim();
const efChecked = (form, key) => form.querySelector(`[data-f="${key}"]`).checked;

// ---------- lists of features (traits, actions, class features …) ----------

// key: where the list lives in the entry; levels: each one has the level(s) it is gained at.
const CLASS_FEATURES = [{ key: "features", title: t("Merkmale nach Stufe"), one: t("Merkmal"), levels: true }];
const FORM_LISTS = {
  monsters: [
    { key: "special_abilities", title: t("Merkmale"), one: t("Merkmal") },
    { key: "actions", title: t("Aktionen"), one: t("Aktion") },
    { key: "reactions", title: t("Reaktionen"), one: t("Reaktion") },
    { key: "legendary_actions", title: t("Legendäre Aktionen"), one: t("Legendäre Aktion") },
  ],
  classes: CLASS_FEATURES,
  subclasses: CLASS_FEATURES,
  races: [{ key: "traits", title: t("Merkmale"), one: t("Merkmal") }],
  backgrounds: [{ key: "benefits", title: t("Vorteile"), one: t("Vorteil") }],
};

const featureSource = (kind, entry) => (entry && (kind === "monsters" ? entry.stat_block : entry.data)) || {};

// index: the row's place in the stored list, whose other fields it keeps.
function featureRowHtml(levels, f = {}, index = "") {
  return `<div class="ef-feature" data-index="${index}">
      <div class="ef-feature-head">
        <input class="ef-f-name" value="${escapeHtml(f.name || "")}" placeholder="${t("Name")}" aria-label="${t("Name")}" />
        ${levels ? `<input class="ef-f-levels" value="${escapeHtml((f.levels || []).join(", "))}" placeholder="${t("Stufe, z.B. 3 oder 3, 10")}" title="${t("Ab welcher Stufe (mehrere mit Komma)")}" />` : ""}
        <button type="button" class="ghost ef-f-up" title="${t("Nach oben")}">↑</button>
        <button type="button" class="ghost ef-f-del" title="${t("Entfernen")}">✕</button>
      </div>
      <textarea class="ef-f-desc" rows="${Math.min(14, Math.max(3, efPlain(f.desc).split("\n").reduce((n, l) => n + Math.ceil((l.length + 1) / 90), 0)))}" placeholder="${t("Beschreibung (Markdown: **fett**, *kursiv*)")}" aria-label="${t("Beschreibung")}">${escapeHtml(f.desc || "")}</textarea>
    </div>`;
}

// Closed when there are already entries, so long imported lists don't swamp the form.
function featureListsHtml(kind, entry) {
  const source = featureSource(kind, entry);
  return (FORM_LISTS[kind] || []).map((l) => {
    const list = source[l.key] || [];
    const intro = l.key === "legendary_actions"
      ? `<div class="ef-grid">${efArea("legendary_desc", t("Einleitung"), source.legendary_desc, { rows: 2, placeholder: t("z.B. Kann 3 legendäre Aktionen ausführen …") })}</div>` : "";
    return `<details class="ef-section ef-list" data-list="${l.key}">
        <summary>${l.title} (<span class="ef-count">${list.length}</span>)</summary>
        ${intro}
        <div class="ef-features">${list.map((f, i) => featureRowHtml(l.levels, f, i)).join("")}</div>
        <button type="button" class="ghost ef-f-add">＋ ${l.one}</button>
      </details>`;
  }).join("");
}

function readFeatureList(form, kind, l, entry) {
  const stored = featureSource(kind, entry)[l.key] || [];
  const list = [];
  for (const row of form.querySelectorAll(`[data-list="${l.key}"] .ef-feature`)) {
    const old = row.dataset.index === "" ? null : stored[Number(row.dataset.index)];
    const name = row.querySelector(".ef-f-name").value.trim();
    const desc = row.querySelector(".ef-f-desc").value.trim();
    if (!name && !desc) continue;
    // What the form doesn't show stays (type, grants, the class table's column), except the German texts:
    // those are only attached to what the server sends (translate.py).
    const f = Object.fromEntries(Object.entries(old || {}).filter(([k]) => !k.endsWith("_de")));
    f.name = old && name === efPlain(old.name) ? old.name : name;
    f.desc = old && desc === efPlain(old.desc) ? old.desc : desc || null;
    if (l.levels) {
      f.levels = [...new Set(row.querySelector(".ef-f-levels").value.split(/[,;\s]+/).map((n) => parseInt(n, 10))
        .filter((n) => n >= 1 && n <= 20))].sort((a, b) => a - b);
    }
    list.push(f);
  }
  if (l.levels) list.sort((a, b) => (a.levels[0] || 0) - (b.levels[0] || 0));
  return list;
}

function bindFeatureLists(form, kind) {
  const count = (box) => (box.querySelector(".ef-count").textContent = box.querySelectorAll(".ef-feature").length);
  form.addEventListener("click", (e) => {
    const box = e.target.closest(".ef-list");
    if (!box) return;
    const row = e.target.closest(".ef-feature");
    if (e.target.closest(".ef-f-add")) {
      const rows = box.querySelector(".ef-features");
      rows.insertAdjacentHTML("beforeend", featureRowHtml(FORM_LISTS[kind].find((l) => l.key === box.dataset.list).levels));
      rows.lastElementChild.querySelector(".ef-f-name").focus();
    } else if (e.target.closest(".ef-f-del")) row.remove();
    else if (e.target.closest(".ef-f-up")) row.previousElementSibling?.before(row);
    count(box);
  });
}

// ---------- monsters ----------

function monsterFormHtml(m) {
  const f = sheetFields(m, "monster");
  const sb = (m && m.stat_block) || {};
  return efSection(t("Grundangaben"), [
    efInput("name", t("Name"), f.name, { cls: "wide" }),
    efSelect("size", t("Grösse"), [["", "–"], ...MONSTER_SIZES], sb.size),
    efField(t("Typ"), `<select data-f="creature_type">${typeOptionsHtml(f.creature_type)}</select>`),
    efInput("alignment", t("Gesinnung"), sb.alignment, { placeholder: t("z.B. chaotic evil") }),
    efInput("challenge_rating", t("Herausforderungsgrad"), f.challenge_rating, { placeholder: t("z.B. 1/4") }),
  ].join("")) + efSection(t("Werte"), [
    efInput("ac", t("Rüstungsklasse"), f.ac, { type: "number", placeholder: "10" }),
    efInput("max_hp", t("Trefferpunkte-Max."), f.max_hp, { type: "number" }),
    efInput("initiative_bonus", t("Initiative-Bonus"), m ? f.initiative_bonus : "", { type: "number", placeholder: "0" }),
    efInput("speed", t("Bewegungsrate"), f.speed, { placeholder: "9 m" }),
    efGroup(t("Attribute"), ABILITIES.map(([k, short, long]) => `<label class="ef-ability" title="${long}"><span>${short}</span>
      <input type="number" min="1" max="30" data-ability="${k}" value="${valOrEmpty(f.abilities[k])}" placeholder="10" />
      <b data-mod="${k}">${abilityMod(f.abilities[k])}</b></label>`).join("")),
    ...MONSTER_PROFICIENCIES.map(([k, label]) => efInput(k, label, sb[k], { cls: "wide" })),
    efInput("senses", t("Sinne"), f.senses, { cls: "wide", placeholder: t("z.B. Dunkelsicht 18 m") }),
    efInput("passive_perception", t("Passive Wahrnehmung"), f.passive_perception, { type: "number", placeholder: "10" }),
    efInput("languages", t("Sprachen"), f.languages, { cls: "wide", placeholder: t("z.B. Gemeinsprache, Elfisch") }),
    ...DEFENSES.map(([k, label]) => efInput(k, label, sb[k])),
  ].join("")) + efSection(t("Text"), [
    efArea("description", t("Beschreibung"), sb.description),
    efArea("notes", t("Notizen"), f.notes, { rows: 3, placeholder: t("Taktik, Beute, Hinweise …") }),
  ].join(""));
}

function readMonsterForm(form, m) {
  const sb = { ...((m && m.stat_block) || {}) };
  const shown = sheetFields(m, "monster");
  // Untouched text keeps the stored value: a speed that is an object, passive Perception inside the senses.
  const keep = (key, value) => {
    if (!m || String(valOrEmpty(value)) !== String(valOrEmpty(shown[key])).trim()) sb[key] = value;
  };
  keep("speed", efText(form, "speed") || null);
  const senses = efText(form, "senses") || null;
  const passive = efInt(form, "passive_perception");
  if (!m || senses !== shown.senses || passive !== (shown.passive_perception ?? null)) Object.assign(sb, { senses, passive_perception: passive });
  keep("languages", efText(form, "languages") || null);
  const abilities = {};
  for (const input of form.querySelectorAll("[data-ability]")) abilities[input.dataset.ability] = input.value === "" ? null : parseInt(input.value, 10);
  sb.abilities = abilities;
  const texts = ["size", "alignment", "description", "legendary_desc", ...MONSTER_PROFICIENCIES.map(([k]) => k), ...DEFENSES.map(([k]) => k)];
  for (const key of texts) {
    const value = efStored(form, key, sb[key]);
    if (value !== (sb[key] ?? null)) sb[key] = value;
  }
  for (const l of FORM_LISTS.monsters) sb[l.key] = readFeatureList(form, "monsters", l, m);
  const body = {
    name: efText(form, "name"),
    max_hp: efInt(form, "max_hp"),
    ac: efInt(form, "ac"),
    initiative_bonus: efInt(form, "initiative_bonus") ?? 0,
    challenge_rating: efText(form, "challenge_rating") || null,
    creature_type: efText(form, "creature_type") || null,
    notes: efStored(form, "notes", m && m.notes),
    stat_block: sb,
  };
  if ("challenge_rating" in sb) sb.challenge_rating = body.challenge_rating;  // the imports keep it there as well
  if (body.ac === null) return { error: t("Die Rüstungsklasse fehlt."), field: "ac" };
  if (body.max_hp === null) return { error: t("Die Trefferpunkte fehlen."), field: "max_hp" };
  return { body };
}

function bindMonsterForm(form) {
  for (const input of form.querySelectorAll("[data-ability]")) {
    input.addEventListener("input", () => {
      form.querySelector(`[data-mod="${input.dataset.ability}"]`).textContent = abilityMod(input.value === "" ? null : parseInt(input.value, 10));
    });
  }
}

// ---------- items ----------
// Values (stat_block) of a weapon: {category, damage_dice, damage_type, properties, bonus}; of armor: see
// ARMOR_CATEGORIES; besides cost and weight. Stored the way Open5e delivers them (English, pounds, "1d8").

const ITEM_RARITIES = [["", "–"], ["common", t("gewöhnlich")], ["uncommon", t("ungewöhnlich")], ["rare", t("selten")],
  ["very rare", t("sehr selten")], ["legendary", t("legendär")], ["artifact", t("Artefakt")]];
const DAMAGE_TYPES = ["slashing", "piercing", "bludgeoning", "fire", "cold", "lightning", "thunder", "acid", "poison", "necrotic", "radiant", "force", "psychic"];
// Properties with a value: the range in feet or the two-handed damage.
const PROP_ARGS = { ammunition: t("z.B. 80/320"), thrown: t("z.B. 20/60"), versatile: t("z.B. 1W10") };
const diceEn = (s) => String(s || "").trim().replace(/(\d*)\s*[wW]\s*(\d+)/g, "$1d$2");
const NAME_BONUS_RE = /(^|[\s(])\+([1-3])(?=[\s)]|$)/;

// Weight of one piece: stored in pounds like the Open5e import ("55 lb."), shown in kg on a German UI.
const itemWeightValue = (it) => {
  const lb = parseWeightLb(it && it.stat_block && it.stat_block.weight);
  return lb == null ? "" : weightNumber(lb);
};

const propKey = (p) => (/^([a-z-]+)/i.exec(String(p).trim()) || [, String(p)])[1].toLowerCase();
// A property's value as its field shows it.
const propArgText = (key, arg) => (key === "versatile" ? diceDe(arg || "") : String(arg || "").replace(/^range\s*/i, ""));

function itemFormHtml(it) {
  const sb = (it && it.stat_block) || {};
  const a = sb.armor || null;
  const w = sb.weapon || null;
  const kind = a ? "armor" : w ? "weapon" : "";
  const bonus = a ? itemArmorFull(it).bonus : w ? itemWeapon(it).bonus : 0;
  const props = new Map(weaponProps(w || {}).map((p) => [p.key, p.arg]));
  const dex = a && a.max_dex != null ? String(a.max_dex) : "";
  const dexOptions = [["", t("voll")], ["2", t("höchstens +2")], ["0", t("keiner")]];
  if (!dexOptions.some(([v]) => v === dex)) dexOptions.push([dex, t("höchstens +{n}", { n: dex })]);
  const unit = weightUnit();
  return efSection(t("Grundangaben"), [
    efInput("name", t("Name"), it && it.name, { cls: "wide" }),
    efInput("item_type", t("Typ"), it && it.item_type, { cls: "wide", placeholder: t("z.B. Wondrous Item, Ring") }),
    efSelect("rarity", t("Seltenheit"), ITEM_RARITIES, it && it.rarity),
    efInput("cost", t("Preis"), sb.cost, { placeholder: t("z.B. 15 gp") }),
    efInput("weight", t("Gewicht ({unit})", { unit }), itemWeightValue(it), { attrs: 'inputmode="decimal"' }),
    efGroup("", efCheck('data-f="requires_attunement"', t("Einstimmung nötig"), it && it.requires_attunement)),
  ].join("")) + efSection(t("Werte"), [
    efSelect("kind", t("Art"), [["", t("keine (Gegenstand)")], ["weapon", t("Waffe")], ["armor", t("Rüstung oder Schild")]], kind),
    `<div class="ef-sub ef-for-stats">${efSelect("bonus", t("Magischer Bonus"), [[0, "–"], [1, "+1"], [2, "+2"], [3, "+3"]], bonus)}</div>`,
    `<div class="ef-sub ef-for-weapon">${[
      efSelect("w_category", t("Kategorie"), WEAPON_CATEGORIES, w ? w.category || "Simple Melee" : "Simple Melee"),
      efInput("w_dice", t("Schaden"), diceDe(w ? w.damage_dice : ""), { placeholder: t("z.B. 1W8") }),
      efSelect("w_type", t("Schadensart"), [["", "–"], ...DAMAGE_TYPES.map((k) => [k, DAMAGE_TYPE_DE[k] || k])], w ? w.damage_type : "slashing"),
      efGroup(t("Eigenschaften"), Object.entries(WEAPON_PROPERTIES).map(([key, [label, info]]) => `<span class="ef-prop">${efCheck(`data-prop="${key}"`, label, props.has(key), info)}${
        PROP_ARGS[key] ? `<input class="ef-prop-arg" data-prop-arg="${key}" size="7" value="${escapeHtml(propArgText(key, props.get(key)))}" placeholder="${PROP_ARGS[key]}" aria-label="${escapeHtml(label)}" />` : ""}</span>`).join("")),
    ].join("")}</div>`,
    `<div class="ef-sub ef-for-armor">${[
      efSelect("a_category", t("Kategorie"), ARMOR_CATEGORIES, a ? a.category : "light"),
      efInput("a_base", t("Basis-RK"), a && a.base_ac, { type: "number", attrs: 'min="0"' }),
      efSelect("a_dex", t("GES-Bonus"), dexOptions, dex),
      efInput("a_str", t("Mindest-STÄ"), (a && a.str_req) || "", { type: "number", attrs: 'min="0"' }),
      efGroup("", efCheck('data-f="a_stealth"', t("Nachteil auf Heimlichkeit"), a && a.stealth_disadvantage)),
    ].join("")}</div>`,
  ].join("")) + efSection(t("Text"), efArea("desc", t("Beschreibung"), it && it.desc));
}

// Shows the fields that fit the chosen kind; the armor category sets its usual DEX cap, and
// "+1" typed into the name sets the magic bonus.
function bindItemForm(form) {
  const q = (key) => form.querySelector(`[data-f="${key}"]`);
  const show = () => {
    const kind = q("kind").value;
    form.querySelector(".ef-for-weapon").classList.toggle("hidden", kind !== "weapon");
    form.querySelector(".ef-for-armor").classList.toggle("hidden", kind !== "armor");
    form.querySelector(".ef-for-stats").classList.toggle("hidden", !kind);
  };
  q("kind").addEventListener("change", show);
  q("a_category").addEventListener("change", () => {
    const cap = ARMOR_DEX_CAP[q("a_category").value];
    q("a_dex").value = cap == null ? "" : String(cap);
    if (q("a_category").value === "shield" && !q("a_base").value) q("a_base").value = 2;
  });
  q("name").addEventListener("input", () => {
    const m = NAME_BONUS_RE.exec(q("name").value);
    if (m) q("bonus").value = m[2];
  });
  show();
}

// Item type for weapons and armor left without one, the way the SRD import names them.
function defaultItemType(sb) {
  if (sb && sb.weapon) return `Weapon (${String(sb.weapon.category || "").toLowerCase()})`;
  if (sb && sb.armor) return sb.armor.category === "shield" ? "Shield" : `Armor (${sb.armor.category})`;
  return null;
}

function readItemForm(form, it) {
  const prev = (it && it.stat_block) || {};
  const sb = { ...prev };
  delete sb.armor;
  delete sb.weapon;
  const cost = efText(form, "cost");
  if (cost) sb.cost = cost;
  else delete sb.cost;
  // Unchanged weight text keeps the stored value (e.g. "1/4 lb."), empty removes it.
  const weight = efText(form, "weight");
  if (weight !== itemWeightValue(it)) {
    const lb = readWeightInput(weight);
    if (lb === undefined) return { error: t("Das Gewicht ist keine Zahl."), field: "weight" };
    if (lb == null) delete sb.weight;
    else sb.weight = `${Math.round(lb * 1000) / 1000} lb.`;
  }
  const kind = efText(form, "kind");
  const bonus = Number(efText(form, "bonus")) || 0;
  if (kind === "weapon") {
    const dice = diceEn(efText(form, "w_dice"));
    if (dice && !/^(\d*d\d+(\s*[+-]\s*\d+)?|\d+)$/i.test(dice)) return { error: t("Der Schaden ist kein Würfel wie 1W8."), field: "w_dice" };
    // Properties the form doesn't know (third-party books) stay, untouched ones as they were stored.
    const stored = (prev.weapon && prev.weapon.properties) || [];
    const storedArg = new Map(weaponProps(prev.weapon || {}).map((p) => [p.key, p.arg]));
    const on = new Map([...form.querySelectorAll("[data-prop]:checked")].map((box) => {
      const arg = form.querySelector(`[data-prop-arg="${box.dataset.prop}"]`);
      return [box.dataset.prop, arg ? arg.value.trim() : ""];
    }));
    const properties = [];
    for (const p of stored) {
      const key = propKey(p);
      if (!(key in WEAPON_PROPERTIES)) properties.push(p);
      else if (on.has(key) && on.get(key) === propArgText(key, PROP_ARGS[key] ? storedArg.get(key) : "")) {
        properties.push(p);
        on.delete(key);
      }
    }
    for (const [key, arg] of on) {
      if (!arg) properties.push(key);
      else if (key === "versatile") properties.push(`versatile (${diceEn(arg)})`);
      else properties.push(`${key} (range ${arg.replace(/\s+/g, "")})`);
    }
    sb.weapon = { ...(prev.weapon || {}), category: efText(form, "w_category"), damage_dice: dice || null,
      damage_type: efText(form, "w_type"), properties, bonus };
  } else if (kind === "armor") {
    const category = efText(form, "a_category");
    const dex = efText(form, "a_dex");
    sb.armor = {
      ...(prev.armor || {}),
      category,
      base_ac: efInt(form, "a_base") ?? (category === "shield" ? 2 : 10),
      max_dex: dex === "" ? null : Number(dex),
      bonus,
      str_req: efInt(form, "a_str") || null,
      stealth_disadvantage: efChecked(form, "a_stealth"),
    };
  }
  return {
    body: {
      name: efText(form, "name"),
      item_type: efText(form, "item_type") || defaultItemType(sb),
      rarity: efText(form, "rarity") || null,
      requires_attunement: efChecked(form, "requires_attunement"),
      desc: efStored(form, "desc", it && it.desc),
      stat_block: Object.keys(sb).length ? sb : null,
    },
  };
}

// ---------- spells ----------

// Stored in English like the import; the label is the name in front of the icon's explanation.
const SPELL_SCHOOLS = ["Abjuration", "Conjuration", "Divination", "Enchantment", "Evocation", "Illusion", "Necromancy", "Transmutation"]
  .map((s) => [s, spellSchoolIcon(s).title.split(":")[0]]);

function spellFormHtml(sp) {
  sp = sp || {};
  const levels = [["", "–"], [0, t("Zaubertrick")], ...[1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => [n, n])];
  return efSection(t("Grundangaben"), [
    efInput("name", t("Name"), sp.name, { cls: "wide" }),
    efSelect("school", t("Schule"), [["", "–"], ...SPELL_SCHOOLS], sp.school),
    efSelect("level_int", t("Grad"), levels, sp.level_int),
    efInput("dnd_class", t("Klassen"), sp.dnd_class, { cls: "wide", placeholder: t("z.B. Wizard, Sorcerer") }),
  ].join("")) + efSection(t("Werte"), [
    efInput("casting_time", t("Zauberdauer"), sp.casting_time, { placeholder: t("z.B. 1 action") }),
    efInput("range", tc("Zauber", "Reichweite"), sp.range, { placeholder: t("z.B. 60 feet") }),
    efInput("duration", t("Wirkungsdauer"), sp.duration, { placeholder: t("z.B. 1 minute") }),
    efInput("components", t("Komponenten"), sp.components, { placeholder: "V, S, M" }),
    efInput("material", t("Material"), sp.material, { cls: "wide" }),
    efGroup("", efCheck('data-f="concentration"', t("Konzentration"), sp.concentration) + efCheck('data-f="ritual"', t("Ritual"), sp.ritual)),
  ].join("")) + efSection(t("Text"), [
    efArea("desc", t("Beschreibung"), sp.desc),
    efArea("higher_level", t("Bei höherem Grad"), sp.higher_level, { rows: 2 }),
  ].join(""));
}

function readSpellForm(form, sp) {
  const body = { name: efText(form, "name"), level_int: efInt(form, "level_int"),
    concentration: efChecked(form, "concentration"), ritual: efChecked(form, "ritual") };
  for (const key of ["school", "dnd_class", "casting_time", "range", "components", "material", "duration", "higher_level", "desc"]) {
    body[key] = efStored(form, key, sp && sp[key]);
  }
  return { body };
}

// ---------- character options: classes, subclasses, peoples, backgrounds, feats ----------

function asiFieldsHtml(asi) {
  const fixed = (asi && asi.fixed) || {};
  const choices = (asi && asi.choices) || [];
  const from = new Set(choices.flatMap((c) => c.from));
  const points = choices.reduce((s, c) => s + c.points, 0);
  const max = choices.length ? Math.max(...choices.map((c) => c.max)) : 1;
  return efGroup(t("Feste Boni"), ABILITIES.map(([k, short, long]) => `<label class="ef-ability" title="${long}"><span>${short}</span>
      <input type="number" class="o-fixed" data-ab="${k}" min="-2" max="4" value="${fixed[k] || ""}" placeholder="0" /></label>`).join(""))
    + efInput("asi_points", t("Frei verteilbare Punkte"), points || "", { type: "number", placeholder: "0", attrs: 'min="0" max="6"' })
    + efInput("asi_max", t("Höchstens pro Attribut"), max, { type: "number", attrs: 'min="1" max="2"' })
    + efGroup(t("Verteilbar auf"), ABILITIES.map(([k, short]) => efCheck(`class="o-from" data-ab="${k}"`, short, from.has(k) || !choices.length)).join(""));
}

function readAsiFields(form, previous) {
  const fixed = {};
  for (const el of form.querySelectorAll(".o-fixed")) if (parseInt(el.value, 10)) fixed[el.dataset.ab] = parseInt(el.value, 10);
  const points = efInt(form, "asi_points") || 0;
  const max = efInt(form, "asi_max") || 1;
  const from = [...form.querySelectorAll(".o-from:checked")].map((c) => c.dataset.ab);
  // Unchanged choices keep their original split (e.g. a people with two separate choices).
  const old = (previous && previous.choices) || [];
  const same = old.length && old.reduce((s, c) => s + c.points, 0) === points && Math.max(...old.map((c) => c.max)) === max
    && [...new Set(old.flatMap((c) => c.from))].sort().join() === [...from].sort().join();
  const choices = same ? old : points && from.length ? [{ points, max, from }] : [];
  return Object.keys(fixed).length || choices.length ? { fixed, choices } : null;
}

const ASI_KINDS = ["races", "backgrounds", "feats"];

function optionFormHtml(kind, o) {
  o = o || {};
  const d = o.data || {};
  const basics = [
    efInput("name", t("Name"), o.name, { cls: "wide" }),
    efInput("name_en", t("Englischer Name"), o.name_en, { cls: "wide",
      attrs: kind === "classes" ? `title="${t("Klassen: so heisst die Klasse in den Zauberlisten")}"` : "" }),
  ];
  const values = [];
  if (kind === "subclasses") basics.push(efSelect("parent", t("Klasse"), [["", "–"], ...parentClassNames().map((n) => [n, n])], o.parent));
  if (kind === "feats") {
    basics.push(efSelect("feat_type", t("Art"), [["", "–"], ...Object.entries(FEAT_TYPE_ONE)], d.feat_type));
    basics.push(efInput("prerequisite", t("Voraussetzung"), d.prerequisite, { cls: "wide", placeholder: t("z.B. Level 4+") }));
  }
  basics.push(efGroup("", efCheck('data-f="is_2024"', t("2024-Regeln"), o.is_2024)
    + (kind === "feats" ? efCheck('data-f="repeatable"', t("mehrfach wählbar"), d.repeatable) : "")));
  if (kind === "classes") {
    values.push(efSelect("hit_die", t("Trefferwürfel"), [6, 8, 10, 12].map((n) => [n, t("W{n}", { n })]), d.hit_die || 8));
    values.push(efGroup(t("Rettungswürfe"), ABILITIES.map(([k, short]) => efCheck(`class="o-save" data-ab="${k}"`, short, (d.saves || []).includes(k))).join("")));
    values.push(efArea("profs", t("Übungen (Rüstungen, Waffen, Werkzeuge)"), d.profs, { rows: 2 }));
  }
  if (kind === "races") values.push(efInput("speed", t("Bewegungsrate (ft)"), d.speed && d.speed.walk, { type: "number", placeholder: "30", attrs: 'min="0" step="5"' }));
  if (kind === "backgrounds") values.push(efGroup(t("Fertigkeiten"), SKILLS.map(([k, label]) => efCheck(`class="o-skill" data-skill="${k}"`, label, (d.skills || []).includes(k))).join(""), "ef-columns"));
  if (ASI_KINDS.includes(kind)) values.push(asiFieldsHtml(d.asi));
  return efSection(t("Grundangaben"), basics.join(""))
    + (values.length ? efSection(t("Werte"), values.join("")) : "")
    + efSection(t("Text"), efArea("desc", t("Beschreibung"), o.desc));
}

function readOptionForm(form, kind, o) {
  o = o || {};
  const data = { ...(o.data || {}) };
  if (kind === "classes") {
    data.hit_die = efInt(form, "hit_die");
    data.saves = [...form.querySelectorAll(".o-save:checked")].map((c) => c.dataset.ab);
    data.profs = efStored(form, "profs", data.profs);
  }
  if (kind === "feats") {
    data.feat_type = efText(form, "feat_type") || null;
    data.prerequisite = efText(form, "prerequisite") || null;
    data.repeatable = efChecked(form, "repeatable");
  }
  if (ASI_KINDS.includes(kind)) data.asi = readAsiFields(form, data.asi);
  if (kind === "races") {
    const walk = efInt(form, "speed");
    data.speed = walk ? { ...(data.speed || {}), walk } : data.speed || null;
  }
  if (kind === "backgrounds") data.skills = [...form.querySelectorAll(".o-skill:checked")].map((c) => c.dataset.skill);
  for (const l of FORM_LISTS[kind] || []) data[l.key] = readFeatureList(form, kind, l, o);
  const parent = kind === "subclasses" ? efText(form, "parent") || null : o.parent || null;
  if (kind === "subclasses" && !parent) return { error: t("Die Klasse fehlt."), field: "parent" };
  return {
    body: { name: efText(form, "name"), name_en: efText(form, "name_en") || null, parent, is_2024: efChecked(form, "is_2024"),
      data, desc: efStored(form, "desc", o.desc), notes: o.notes || null },
  };
}

// ---------- the form ----------

const ENTRY_FORMS = {
  monsters: { html: monsterFormHtml, read: readMonsterForm, bind: bindMonsterForm },
  items: { html: itemFormHtml, read: readItemForm, bind: bindItemForm },
  spells: { html: spellFormHtml, read: readSpellForm },
};

function readEntryForm(form, kind, entry) {
  if (!efText(form, "name")) return { error: t("Der Name fehlt."), field: "name" };
  const own = ENTRY_FORMS[kind];
  return own ? own.read(form, entry) : readOptionForm(form, kind, entry);
}

// onSubmit(body) stores the entry; what it throws is shown in the form, which then stays open.
function entryFormNode(kind, entry, { submitLabel, onSubmit, onCancel, cancelLabel }) {
  const own = ENTRY_FORMS[kind];
  const form = document.createElement("form");
  form.className = "entry-form";
  form.noValidate = true;
  form.innerHTML = `${own ? own.html(entry) : optionFormHtml(kind, entry)}${featureListsHtml(kind, entry)}
    <div class="ef-actions">
      <button type="submit">${submitLabel}</button>
      ${onCancel ? `<button type="button" class="ghost ef-cancel">${cancelLabel || t("Abbrechen")}</button>` : ""}
      <span class="ef-error" role="alert"></span>
    </div>`;
  own?.bind?.(form);
  bindFeatureLists(form, kind);
  const error = form.querySelector(".ef-error");
  form.addEventListener("input", (e) => e.target.classList.remove("ef-invalid"));
  // Enter in a field would store a half-filled entry; only the button does.
  form.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.target.matches("input")) e.preventDefault();
  });
  form.querySelector(".ef-cancel")?.addEventListener("click", onCancel);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    error.textContent = "";
    const result = readEntryForm(form, kind, entry);
    if (result.error) {
      error.textContent = result.error;
      const field = form.querySelector(`[data-f="${result.field}"]`);
      field.classList.add("ef-invalid");
      field.focus();
      return;
    }
    const btn = form.querySelector("[type=submit]");
    btn.disabled = true;
    try {
      await onSubmit(result.body);
    } catch (err) {
      error.textContent = t("Speichern fehlgeschlagen: {error}", { error: err.message });
    } finally {
      btn.disabled = false;
    }
  });
  return form;
}

// ---------- new entries and the ones being edited, on every library page ----------

const ENTRY_URLS = { monsters: "/api/monsters/custom", items: "/api/items/custom", spells: "/api/spells/custom" };
const entryUrl = (kind) => ENTRY_URLS[kind] || `/api/options/${kind}`;

const NEW_ENTRY_TITLES = {
  monsters: t("Neues Monster anlegen"), items: t("Neuen Gegenstand anlegen"), spells: t("Neuen Zauber anlegen"),
  classes: t("Neue Klasse anlegen"), subclasses: t("Neue Unterklasse anlegen"), races: t("Neues Volk anlegen"),
  backgrounds: t("Neuen Hintergrund anlegen"), feats: t("Neues Talent anlegen"),
};

// "＋ Neu" of a page: opens and closes the form below it, which is empty again after saving.
function bindNewEntry(btn, box, kind, reload) {
  box.innerHTML = `<h3>${NEW_ENTRY_TITLES[kind]}</h3><p class="ef-done" role="status"></p><div class="new-entry-form"></div>`;
  const holder = box.querySelector(".new-entry-form");
  const done = box.querySelector(".ef-done");
  const show = (open) => {
    box.hidden = !open;
    btn.setAttribute("aria-expanded", open);
    done.textContent = "";
  };
  const fill = () => holder.replaceChildren(entryFormNode(kind, null, {
    submitLabel: t("Anlegen"),
    onSubmit: async (body) => {
      await api(entryUrl(kind), "POST", body);
      await reload();
      fill();
      done.textContent = `✓ ${t("„{name}“ ist angelegt.", { name: body.name })}`;
      box.scrollIntoView({ block: "center" });
    },
    onCancel: () => {
      fill();
      show(false);
    },
  }));
  btn.addEventListener("click", () => {
    if (!holder.firstChild) fill();
    show(box.hidden);
    if (!box.hidden) holder.querySelector("[data-f=name]").focus();
  });
}

// The entries being edited, "kind:id" -> its form. The lists are rebuilt on every change and filter;
// the open forms are put back in, with what was typed so far.
const openEditors = new Map();
const isEditing = (kind, id) => openEditors.has(`${kind}:${id}`);
const startEditing = (kind, id) => openEditors.set(`${kind}:${id}`, null);

// render: rebuilds the list (after cancelling), reload: fetches it again (after saving).
function editorNode(kind, entry, { render, reload, change = (body) => body }) {
  const key = `${kind}:${entry.id}`;
  if (!openEditors.get(key)) {
    openEditors.set(key, entryFormNode(kind, entry, {
      submitLabel: t("Speichern"),
      onSubmit: async (body) => {
        await api(`${entryUrl(kind)}/${entry.id}`, "PUT", change(body));
        openEditors.delete(key);
        await reload();
      },
      onCancel: () => {
        openEditors.delete(key);
        render();
      },
    }));
  }
  return openEditors.get(key);
}

// After "Kopieren": to the copy's form, with its name selected.
function focusEditor(kind, id) {
  const input = openEditors.get(`${kind}:${id}`)?.querySelector('[data-f="name"]');
  if (!input || !input.isConnected) return;
  input.scrollIntoView({ block: "center" });
  input.select();
}

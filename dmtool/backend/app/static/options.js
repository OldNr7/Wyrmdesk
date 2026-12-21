// Classes, subclasses, peoples and backgrounds: the library pages (#library/classes …) and the
// entries the character sheets offer in their dropdowns (state.options, see charsheet.js).
// Classic script after library.js, whose api(), escapeHtml() and state it uses.

const OPTION_KINDS = {
  classes: { title: t("Klassen") },
  subclasses: { title: t("Unterklassen") },
  races: { title: t("Völker") },
  backgrounds: { title: t("Hintergründe") },
  feats: { title: t("Talente") },
};

state.options = [];
state.optionsUrl = "/api/options/entry";
const optionFilters = Object.fromEntries(Object.keys(OPTION_KINDS).map((k) => [k, { search: "", rules: "", parent: "" }]));
const expandedOptions = new Set();

// Full entries (with descriptions): the DM page shows them, and the sheets need no second request.
async function loadCharOptions() {
  state.options = await api("/api/options?lean=false");
  for (const kind of Object.keys(OPTION_KINDS)) renderOptionList(kind);
}

const abilityName = (k) => ABILITY_SHORT[k] || k;
const skillName = (k) => (SKILLS.find((s) => s[0] === k) || [k, k])[1];

// The English names of all classes, which subclasses name as their parent.
function parentClassNames() {
  const names = new Set(Object.values(CLASSES).map((c) => c.en.charAt(0).toUpperCase() + c.en.slice(1)));
  for (const o of charOptions("classes")) if (o.name_en) names.add(o.name_en);
  return [...names].sort();
}

function optionSummary(o) {
  const d = o.data || {};
  const parts = [];
  if (o.kind === "classes") {
    if (d.hit_die) parts.push(`W${d.hit_die}`);
    if (d.saves && d.saves.length) parts.push(`RW ${d.saves.map(abilityName).join(", ")}`);
    if (d.features) parts.push(`${d.features.length} Merkmale`);
    if (classKeyFor(o)) parts.push(t("Regeln des Charakterblatts"));
  }
  if (o.kind === "subclasses") {
    parts.push(`von ${o.parent || "?"}`);
    if (d.features) parts.push(`${d.features.length} Merkmale`);
  }
  if (o.kind === "races" || o.kind === "backgrounds") parts.push(asiText(d.asi) || t("keine Attributsboni"));
  if (o.kind === "races" && d.speed && d.speed.walk) parts.push(`${d.speed.walk} ft`);
  if (o.kind === "races" && o.parent) parts.push(t("Unterart von {name}", { name: o.parent }));
  if (o.kind === "backgrounds" && d.skills && d.skills.length) parts.push(d.skills.map(skillName).join(", "));
  if (o.kind === "feats") {
    if (d.feat_type) parts.push(FEAT_TYPE_ONE[d.feat_type] || d.feat_type);
    if (d.prerequisite) parts.push(`Voraussetzung: ${d.prerequisite}`);
    if (d.asi) parts.push(asiText(d.asi));
  }
  return parts.join(" · ");
}

function optionDetailsHtml(o) {
  const d = o.data || {};
  const list = d.features || d.traits || d.benefits || [];
  const items = list
    .map((f) => {
      const lvl = f.levels && f.levels.length ? ` <span class="muted">(Stufe ${f.levels.join(", ")})</span>` : "";
      const name = f.name_de ? `${escapeHtml(f.name_de)} <span class="muted">(${escapeHtml(f.name)})</span>` : escapeHtml(f.name);
      return `<details class="opt-feature"><summary><b>${name}</b>${lvl}</summary>${trBlockHtml(f.desc, f.desc_de)}</details>`;
    })
    .join("");
  const profs = d.profs ? `<h4>${t("Übungen")}</h4>${trBlockHtml(d.profs, d.profs_de)}` : "";
  return `<div class="opt-details">${trBlockHtml(o.desc, o.desc_de)}${profs}${items ? `<h4>${o.kind === "races" ? t("Merkmale") : o.kind === "backgrounds" ? t("Vorteile") : t("Merkmale nach Stufe")}</h4>${items}` : ""}${
    o.notes ? `<p class="muted">${escapeHtml(originText(o.notes))}</p>` : ""}</div>`;
}

// ---------- list ----------

function filteredOptions(kind) {
  const f = optionFilters[kind];
  return charOptions(kind).filter((o) => {
    if (f.search && !`${o.name} ${o.name_en || ""}`.toLowerCase().includes(f.search)) return false;
    if (f.rules && (f.rules === "2024") !== !!o.is_2024) return false;
    if (f.parent && o.parent !== f.parent) return false;
    return true;
  });
}

function renderOptionList(kind) {
  const el = document.getElementById(`opt-list-${kind}`);
  if (!el) return;
  const parentSel = document.querySelector(`#lib-${kind} .opt-parent-filter`);
  if (parentSel) {
    const parents = [...new Set(charOptions(kind).map((o) => o.parent).filter(Boolean))].sort();
    parentSel.innerHTML = `<option value="">${t("Alle Klassen")}</option>${parents.map((p) => `<option ${p === optionFilters[kind].parent ? "selected" : ""}>${escapeHtml(p)}</option>`).join("")}`;
  }
  const list = filteredOptions(kind);
  el.innerHTML = list.length ? "" : `<p class="muted">${charOptions(kind).length ? t("Keine Treffer für die aktuellen Filter.") : t("Noch leer. „⇩ Importieren“ holt zum Beispiel die Grundregeln.")}</p>`;
  for (const o of list) {
    const wrap = document.createElement("div");
    const row = document.createElement("div");
    row.className = "list-item";
    if (isEditing(kind, o.id)) {
      row.classList.add("editing");
      row.append(editorNode(kind, o, { render: () => renderOptionList(kind), reload: loadCharOptions }));
    } else {
      const en = o.name_en && o.name_en !== o.name ? `<span class="muted">${escapeHtml(o.name_en)}</span>` : "";
      row.innerHTML = `
        <strong>${escapeHtml(o.name)}</strong>${en}
        ${o.is_2024 ? '<span class="warn-text">2024-Regeln</span>' : ""}
        <span class="muted">${escapeHtml(optionSummary(o))}</span>
        <span class="spacer"></span>
        <button class="ghost sb-toggle">${t("📖 Details")}</button>
        <button class="ghost edit-btn">${t("Bearbeiten")}</button>
        <button class="danger del-btn">${t("Löschen")}</button>`;
      row.querySelector(".sb-toggle").addEventListener("click", () => {
        if (expandedOptions.has(o.id)) expandedOptions.delete(o.id);
        else expandedOptions.add(o.id);
        renderOptionList(kind);
      });
      row.querySelector(".edit-btn").addEventListener("click", () => {
        startEditing(kind, o.id);
        renderOptionList(kind);
      });
      row.querySelector(".del-btn").addEventListener("click", async () => {
        if (!confirm(t("{name} löschen? Charakterblätter behalten den Namen und die Boni.", { name: o.name }))) return;
        await api(`/api/options/${kind}/${o.id}`, "DELETE");
        await loadCharOptions();
      });
    }
    wrap.appendChild(row);
    if (expandedOptions.has(o.id) && !isEditing(kind, o.id)) {
      const details = document.createElement("div");
      details.innerHTML = optionDetailsHtml(o);
      wrap.appendChild(details);
    }
    el.appendChild(wrap);
  }
}

// ---------- pages ----------

function optionSectionHtml(kind) {
  const parentFilter = kind === "subclasses" ? '<select class="opt-parent-filter"></select>' : "";
  return `
    <div class="lib-head" data-kind="${kind}"></div>
    <div class="panel">
      <div class="form-row">
        <input class="opt-filter" placeholder="${t("Name suchen...")}" />
        <select class="opt-rules-filter"><option value="">${t("Alle Regelwerke")}</option><option value="2014">2014</option><option value="2024">2024</option></select>
        ${parentFilter}
      </div>
      <div id="opt-list-${kind}" class="list"></div>
    </div>`;
}

for (const [kind, k] of Object.entries(OPTION_KINDS)) {
  const sec = document.createElement("section");
  sec.id = `lib-${kind}`;
  sec.className = "lib-tab";
  sec.hidden = true;
  sec.innerHTML = optionSectionHtml(kind);
  document.getElementById("library").appendChild(sec);
  const $ = (sel) => sec.querySelector(sel);
  bindLibraryHead($(".lib-head"), k.title, loadCharOptions);

  $(".opt-filter").addEventListener("input", (e) => {
    optionFilters[kind].search = e.target.value.trim().toLowerCase();
    renderOptionList(kind);
  });
  $(".opt-rules-filter").addEventListener("change", (e) => {
    optionFilters[kind].rules = e.target.value;
    renderOptionList(kind);
  });
  $(".opt-parent-filter")?.addEventListener("change", (e) => {
    optionFilters[kind].parent = e.target.value;
    renderOptionList(kind);
  });
}

window.libraryReady = Promise.all([window.libraryReady, loadCharOptions()]);

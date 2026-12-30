// Schnellzugriff: eine frei schwebende, rein lesende Suche übers ganze Regelwerk (Bestiarium, Items,
// Zauber, Klassen/Unterklassen/Völker/Hintergründe/Talente), damit man während des Spiels nicht ins
// Kampagnenbuch wechseln muss. Klassischer Script-Tag (kein Modul), vor app.js geladen, damit app.js
// die hier definierte toggleLookup() als globale Funktion aufrufen kann (wie renderCharSheet()).
(() => {
  const POS_KEY = "battlemap.lookupPos";
  const KIND_LABEL = {
    monster: "Monster", item: "Gegenstand", spell: "Zauber",
    classes: "Klasse", subclasses: "Unterklasse", races: "Volk", backgrounds: "Hintergrund", feats: "Talent",
  };
  const KIND_ICON = {
    monster: "🐉", item: "⚔", spell: "✨",
    classes: "🎓", subclasses: "🔱", races: "🧝", backgrounds: "📯", feats: "🏅",
  };

  const $lu = (id) => document.getElementById(id);

  // Reiter „Story“: NPCs, Orte, Kapitel, Fraktionen der gewählten Kampagne. Nur für den DM (mit
  // Geheimnissen), darum ohne Beamer-Knopf. Beschriftungen wie im Kampagnenbuch.
  const TAB_KEY = "battlemap.lookupTab";
  const STORY = { npc: { icon: "👤" }, place: { icon: "🏰" }, location: { icon: "📑" }, faction: { icon: "⚑" } };
  const STORY_ORDER = ["npc", "place", "location", "faction"];
  const storyGroupLabel = (type) => ({ npc: "NPCs", place: t("Orte"), location: t("Kapitel"), faction: t("Fraktionen") })[type];
  const CLOSED_KEY = "battlemap.lookupStoryClosed";
  let storyClosed = new Set();
  try { storyClosed = new Set(JSON.parse(localStorage.getItem(CLOSED_KEY)) || []); } catch { /* private mode etc. */ }
  const storyLabel = (type) => ({ npc: "NPC", place: t("Ort"), location: t("Kapitel"), faction: t("Fraktion") })[type] || type;
  const storyText = (type, key) => ({
    body: { npc: t("Hintergrund") }[type] || t("Beschreibung"),
    secrets: { npc: t("Notizen (nur DM)") }[type] || t("Geheimnisse (nur DM)"),
    parent: { npc: t("Aufenthaltsort"), faction: t("Sitz") }[type] || t("Liegt in"),
  })[key];

  // Reiter „Quests“: die Quests der gewählten Kampagne, mit Fokus (🎯, mehrere möglich), Status und
  // Spielnotizen des DM (quests.py). Auch nur für den DM, ohne Beamer-Knopf.
  const QUEST_STATUSES = ["offen", "erledigt", "gescheitert", "aufgegeben"];
  const QUEST_ICON = { offen: "❗", erledigt: "✔", gescheitert: "✘", aufgegeben: "⊘" };
  const QUEST_CLOSED_KEY = "battlemap.lookupQuestClosed";
  // Erledigte, gescheiterte und aufgegebene sind anfangs zugeklappt.
  let questClosed = new Set(["erledigt", "gescheitert", "aufgegeben"]);
  try {
    const saved = JSON.parse(localStorage.getItem(QUEST_CLOSED_KEY));
    if (Array.isArray(saved)) questClosed = new Set(saved);
  } catch { /* private mode etc. */ }

  const TABS = ["rules", "story", "quests", "riddles"];
  const RIDDLE_CLOSED_KEY = "battlemap.lookupRiddleClosed";
  let riddleClosed = new Set(["gelöst"]);
  try {
    const saved = JSON.parse(localStorage.getItem(RIDDLE_CLOSED_KEY));
    if (Array.isArray(saved)) riddleClosed = new Set(saved);
  } catch { /* private mode etc. */ }
  let riddleIndex = null; // [{id, name, status, parent, shown}] der gewählten Kampagne
  let tab = "rules";
  try { tab = TABS.includes(localStorage.getItem(TAB_KEY)) ? localStorage.getItem(TAB_KEY) : "rules"; } catch { /* private mode etc. */ }
  let storyIndex = null; // [{id, type, name, kind}] der gewählten Kampagne, bei jedem Öffnen neu
  let storyByName = new Map();
  let questIndex = null; // [{id, name, status, focus, giver}], ebenso
  // Offene Story- oder Quest-Seite {kind: "story"|"quest", id} und die zuvor geöffneten, für „Zurück“.
  let openPage = null;
  let trail = [];
  let mdRender = null;

  async function loadStory() {
    storyIndex = await fetch("api/lookup-story").then((r) => {
      if (!r.ok) throw new Error(t("Story nicht erreichbar."));
      return r.json();
    });
    storyByName = new Map(storyIndex.map((e) => [e.name.trim().toLowerCase(), e]));
    return storyIndex;
  }

  async function loadQuests() {
    questIndex = await fetch("api/lookup-quests").then((r) => {
      if (!r.ok) throw new Error(t("Quests nicht erreichbar."));
      return r.json();
    });
    // Für die [[Links]] im Quest-Text: die Story muss bekannt sein.
    if (!storyIndex) await loadStory().catch(() => {});
    return questIndex;
  }

  async function loadRiddles() {
    riddleIndex = await fetch("api/lookup-riddles").then((r) => {
      if (!r.ok) throw new Error(t("Rätsel nicht erreichbar."));
      return r.json();
    });
    if (!storyIndex) await loadStory().catch(() => {});
    return riddleIndex;
  }

  async function markdown() {
    if (!mdRender) {
      const { createRenderer } = await import("./kb/shared/markdown.js");
      mdRender = createRenderer((name) => storyByName.has(name.trim().toLowerCase()));
    }
    return mdRender;
  }

  let index = null; // [{kind, id, name}], once fetched
  let indexLoading = null;

  async function loadIndex() {
    if (index) return index;
    if (!indexLoading) {
      indexLoading = fetch("api/lookup").then((r) => {
        if (!r.ok) throw new Error("Nachschlagen nicht erreichbar.");
        return r.json();
      });
    }
    index = await indexLoading;
    return index;
  }

  function renderResults(query) {
    if (tab === "story") { renderStoryResults(query); return; }
    if (tab === "quests") { renderQuestResults(query); return; }
    if (tab === "riddles") { renderRiddleResults(query); return; }
    const ul = $lu("lookup-results");
    ul.innerHTML = "";
    if (!index) return;
    const q = query.trim().toLowerCase();
    // Gesucht wird im englischen und im deutschen Namen (Fähigkeiten mit Übersetzung, lookup.py).
    const matches = (r) => r.name.toLowerCase().includes(q) || (r.name_de || "").toLowerCase().includes(q);
    const hits = (q ? index.filter(matches) : index).slice(0, 60);
    for (const r of hits) {
      const li = document.createElement("li");
      const shown = localized(r.name, r.name_de);
      // Der deutsche Name vorne, der englische daneben, damit man ihn im Regelbuch wiederfindet.
      const original = shown !== r.name && r.feature ? ` <span class="lookup-kind">${escapeHtml(r.feature)}</span>` : "";
      li.innerHTML = `${KIND_ICON[r.kind] || ""} ${escapeHtml(shown)}${original} <span class="lookup-kind">${KIND_LABEL[r.kind] || r.kind}</span>`;
      li.addEventListener("click", () => openDetail(r.kind, r.id, r.feature));
      ul.appendChild(li);
    }
  }

  function renderStoryResults(query) {
    const ul = $lu("lookup-results");
    ul.innerHTML = "";
    if (!storyIndex) return;
    if (!storyIndex.length) {
      ul.innerHTML = `<li class="muted">${escapeHtml(t("Keine NPCs, Orte, Kapitel oder Fraktionen in dieser Kampagne."))}</li>`;
      return;
    }
    const q = query.trim().toLowerCase();
    const hits = q ? storyIndex.filter((e) => e.name.toLowerCase().includes(q)) : storyIndex;
    if (!hits.length) {
      ul.innerHTML = `<li class="muted">${escapeHtml(t("Nichts gefunden."))}</li>`;
      return;
    }
    // Nach Art gruppiert, in dieser Reihenfolge; eine Gruppe klappt per Klick auf ihren Titel zu (pro
    // Browser gemerkt). Beim Suchen sind alle Gruppen mit Treffern offen, sonst wären Treffer versteckt.
    for (const type of STORY_ORDER) {
      const group = hits.filter((e) => e.type === type);
      if (!group.length) continue;
      const open = q || !storyClosed.has(type);
      const head = document.createElement("li");
      head.className = "lookup-group";
      head.innerHTML = `<span class="lookup-caret">${open ? "▾" : "▸"}</span> ${STORY[type].icon} ${escapeHtml(storyGroupLabel(type))} <span class="lookup-kind">${group.length}</span>`;
      head.addEventListener("click", () => {
        if (storyClosed.has(type)) storyClosed.delete(type); else storyClosed.add(type);
        try { localStorage.setItem(CLOSED_KEY, JSON.stringify([...storyClosed])); } catch { /* private mode etc. */ }
        renderStoryResults($lu("lookup-search").value);
      });
      ul.appendChild(head);
      if (!open) continue;
      for (const e of group) {
        const li = document.createElement("li");
        li.className = "lookup-in-group";
        const kind = e.kind ? ` <span class="lookup-kind">${escapeHtml(t(e.kind))}</span>` : "";
        li.innerHTML = `${escapeHtml(e.name)}${kind}`;
        li.addEventListener("click", () => { trail = []; openStory(e.id); });
        ul.appendChild(li);
      }
    }
  }

  function groupHead(ul, open, label, count, onToggle) {
    const head = document.createElement("li");
    head.className = "lookup-group";
    head.innerHTML = `<span class="lookup-caret">${open ? "▾" : "▸"}</span> ${label} <span class="lookup-kind">${count}</span>`;
    head.addEventListener("click", onToggle);
    ul.appendChild(head);
  }

  function renderQuestResults(query) {
    const ul = $lu("lookup-results");
    ul.innerHTML = "";
    if (!questIndex) return;
    if (!questIndex.length) {
      ul.innerHTML = `<li class="muted">${escapeHtml(t("Keine Quests in dieser Kampagne."))}</li>`;
      return;
    }
    const q = query.trim().toLowerCase();
    const hits = q ? questIndex.filter((e) => e.name.toLowerCase().includes(q)) : questIndex;
    if (!hits.length) {
      ul.innerHTML = `<li class="muted">${escapeHtml(t("Nichts gefunden."))}</li>`;
      return;
    }
    // Im Fokus zuoberst (immer offen), dann nach Status; zuklappbar wie bei der Story.
    const groups = [["focus", `🎯 ${escapeHtml(t("Im Fokus"))}`, hits.filter((e) => e.focus)]];
    for (const st of QUEST_STATUSES) {
      groups.push([st, `${QUEST_ICON[st]} ${escapeHtml(questStatusLabel(st))}`, hits.filter((e) => !e.focus && e.status === st)]);
    }
    for (const [key, label, group] of groups) {
      if (!group.length) continue;
      const open = q || key === "focus" || !questClosed.has(key);
      if (key === "focus") groupHead(ul, true, label, group.length, () => {});
      else {
        groupHead(ul, open, label, group.length, () => {
          if (questClosed.has(key)) questClosed.delete(key); else questClosed.add(key);
          try { localStorage.setItem(QUEST_CLOSED_KEY, JSON.stringify([...questClosed])); } catch { /* private mode etc. */ }
          renderQuestResults($lu("lookup-search").value);
        });
      }
      if (!open) continue;
      for (const e of group) {
        const li = document.createElement("li");
        li.className = "lookup-in-group lookup-quest-row";
        const giver = e.giver ? ` <span class="lookup-kind">${escapeHtml(e.giver)}</span>` : "";
        const status = key === "focus" && e.status !== "offen" ? ` <span class="lookup-kind">${QUEST_ICON[e.status] || ""}</span>` : "";
        li.innerHTML = `<span class="lookup-quest-name">${escapeHtml(e.name)}${status}${giver}</span>`;
        const pin = document.createElement("button");
        pin.className = "lookup-pin" + (e.focus ? " on" : "");
        pin.textContent = "🎯";
        pin.title = e.focus ? t("Aus dem Fokus nehmen") : t("In den Fokus nehmen");
        pin.addEventListener("click", async (ev) => {
          ev.stopPropagation();
          await patchQuest(e.id, { focus: !e.focus });
          await loadQuests();
          renderQuestResults($lu("lookup-search").value);
        });
        li.appendChild(pin);
        li.addEventListener("click", () => { trail = []; openQuest(e.id); });
        ul.appendChild(li);
      }
    }
  }

  // Rätsel: offene oben, gelöste darunter (anfangs zugeklappt); 📽 zeigt, welches auf dem Beamer steht.
  function renderRiddleResults(query) {
    const ul = $lu("lookup-results");
    ul.innerHTML = "";
    if (!riddleIndex) return;
    if (!riddleIndex.length) {
      ul.innerHTML = `<li class="muted">${escapeHtml(t("Keine Rätsel in dieser Kampagne. Du legst sie im Kampagnenbuch unter 🧩 Rätsel an."))}</li>`;
      return;
    }
    const q = query.trim().toLowerCase();
    const hits = q ? riddleIndex.filter((e) => e.name.toLowerCase().includes(q)) : riddleIndex;
    if (!hits.length) {
      ul.innerHTML = `<li class="muted">${escapeHtml(t("Nichts gefunden."))}</li>`;
      return;
    }
    for (const st of ["offen", "gelöst"]) {
      const group = hits.filter((e) => e.status === st);
      if (!group.length) continue;
      const open = q || !riddleClosed.has(st);
      groupHead(ul, open, `${RIDDLE_ICON[st]} ${escapeHtml(riddleStatusLabel(st))}`, group.length, () => {
        if (riddleClosed.has(st)) riddleClosed.delete(st); else riddleClosed.add(st);
        try { localStorage.setItem(RIDDLE_CLOSED_KEY, JSON.stringify([...riddleClosed])); } catch { /* private mode etc. */ }
        renderRiddleResults($lu("lookup-search").value);
      });
      if (!open) continue;
      for (const e of group) {
        const li = document.createElement("li");
        li.className = "lookup-in-group";
        const parent = e.parent ? ` <span class="lookup-kind">${escapeHtml(e.parent)}</span>` : "";
        const shown = e.shown ? ` <span class="lookup-kind" title="${escapeHtml(t("Auf dem Beamer"))}">📽</span>` : "";
        li.innerHTML = `${escapeHtml(e.name)}${shown}${parent}`;
        li.addEventListener("click", () => { trail = []; openPageOf({ kind: "riddle", id: e.id }); });
        ul.appendChild(li);
      }
    }
  }

  const RIDDLE_ICON = { offen: "🧩", gelöst: "✔" };
  const riddleStatusLabel = (st) => ({ offen: t("Offen"), gelöst: t("Gelöst") })[st] || st;

  async function patchRiddle(id, body) {
    const r = await fetch(`api/lookup-riddles/${id}`, {
      method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    if (!r.ok) throw new Error(t("Speichern fehlgeschlagen."));
    return r.json();
  }

  function notesHtml(e) {
    let html = `<h4>${escapeHtml(t("Spielnotizen (nur DM)"))}</h4><ul class="lookup-notes">`;
    html += e.dm_log.length
      ? e.dm_log.map((n) => `<li><span class="lookup-note-time">${escapeHtml(noteDate(n))}</span> <span class="lookup-note-text">${escapeHtml(n.text)}</span>`
        + ` <button class="lookup-note-del" data-note-del="${n.id}" title="${escapeHtml(t("Notiz löschen"))}">✕</button></li>`).join("")
      : `<li class="muted">${escapeHtml(t("Noch keine."))}</li>`;
    html += `</ul><div class="lookup-note-add"><textarea id="lookup-note-input" rows="2" placeholder="${escapeHtml(t("Notiz… (Enter speichert, Shift+Enter neue Zeile)"))}"></textarea>`;
    return html + `<button id="lookup-note-save">${escapeHtml(t("Notiz speichern"))}</button></div>`;
  }

  // Ein Rätsel während des Spiels: auf den Beamer, Hinweise der Reihe nach freigeben, gelöst setzen.
  async function riddleHtml(e) {
    const render = await markdown();
    const solved = e.status === "gelöst";
    let html = `<div class="lookup-story lookup-riddle"><h3>${RIDDLE_ICON[e.status] || "🧩"} ${escapeHtml(e.name)}</h3>`;
    html += `<div class="lookup-quest-bar">`;
    html += `<button data-riddle-show class="${e.shown ? "on" : ""}">${escapeHtml(e.shown ? t("📽 Ausblenden") : t("📽 Auf Beamer zeigen"))}</button>`;
    html += `<button data-riddle-solve class="${solved ? "on" : ""}">${escapeHtml(solved ? t("✔ Gelöst") : t("Als gelöst markieren"))}</button>`;
    html += `<button data-riddle-reset title="${escapeHtml(t("Hinweise, aufgedeckte Buchstaben und Antworten löschen, das Rätsel ist wieder offen"))}">${escapeHtml(t("↺ Zurücksetzen"))}</button>`;
    html += `</div>`;
    if (e.parent) {
      const story = storyIndex?.find((s) => s.id === e.parent.id);
      const link = story ? storyLink(story) : e.parent.type === "quest"
        ? `<a class="wl" href="#" data-quest-id="${e.parent.id}">❗ ${escapeHtml(e.parent.name)}</a>` : escapeHtml(e.parent.name);
      html += `<div><span class="muted">${escapeHtml(t("Gehört zu"))}:</span> ${link}</div>`;
    }
    if (e.image) html += `<img class="lookup-pic" src="${escapeHtml(e.image)}" alt="" />`;
    html += `<h4>${escapeHtml(t("Aufgabe für die Spieler"))}</h4>`;
    html += e.body ? `<div class="lookup-md">${render(e.body)}</div>` : `<p class="muted">${escapeHtml(t("Noch leer."))}</p>`;
    html += `<h4>${escapeHtml(t("Lösung"))}</h4><div class="lookup-secret lookup-solution">${escapeHtml(e.solution || "–")}</div>`;
    html += answerBoxHtml(e);
    html += `<h4>${escapeHtml(t("Hinweise"))} <span class="lookup-kind">${escapeHtml(t("{n} von {total} freigegeben", { n: e.given, total: e.hints.length }))}</span></h4>`;
    if (e.hints.length) {
      html += `<ol class="lookup-hints">${e.hints.map((text, i) => {
        const given = i < e.given;
        const button = i === e.given
          ? ` <button data-riddle-hints="${i + 1}">${escapeHtml(t("Freigeben"))}</button>`
          : i === e.given - 1 ? ` <button data-riddle-hints="${i}" class="small">${escapeHtml(t("Zurücknehmen"))}</button>` : "";
        return `<li class="${given ? "given" : ""}">${escapeHtml(text)}${button}</li>`;
      }).join("")}</ol>`;
    } else {
      html += `<p class="muted">${escapeHtml(t("Keine Hinweise vorbereitet."))}</p>`;
    }
    if (e.secrets) html += `<h4>${escapeHtml(t("Folgen und Notizen (nur DM)"))}</h4><div class="lookup-md lookup-secret">${render(e.secrets)}</div>`;
    return html + notesHtml(e) + "</div>";
  }

  // Das Lösungsfeld: auf den Beamer, Buchstaben aufdecken, Antworten der Spieler prüfen.
  function answerBoxHtml(e) {
    if (e.answer !== "feld") return "";
    if (!e.solution) return `<p class="muted small">${escapeHtml(t("Für das Lösungsfeld braucht das Rätsel eine Lösung (im Kampagnenbuch)."))}</p>`;
    const kind = e.box_kind === "digits" ? t("Zahlenschloss") : t("Buchstaben");
    let html = `<h4>${escapeHtml(t("Lösungsfeld"))} <span class="lookup-kind">${escapeHtml(kind)}</span></h4>`;
    const revealed = new Set(e.revealed);
    html += `<div class="lookup-cells">${e.cells.map((c, i) => c.gap ? `<span class="lookup-cell-gap"></span>`
      : c.fixed ? `<span class="lookup-cell-fixed">${escapeHtml(c.fixed)}</span>`
      : `<button data-riddle-reveal="${i}" class="lookup-cell${revealed.has(i) ? " on" : ""}" title="${escapeHtml(revealed.has(i) ? t("Wieder verdecken") : t("Auf dem Beamer aufdecken"))}">${escapeHtml(c.c)}</button>`).join("")}</div>`;
    html += `<p class="muted small">${escapeHtml(t("Ein Klick auf einen Buchstaben deckt ihn auf dem Beamer auf, ein zweiter verdeckt ihn wieder."))}</p>`;
    html += `<div class="lookup-note-add"><input id="lookup-guess-input" type="text" autocomplete="off" placeholder="${escapeHtml(t("Antwort der Spieler… (Enter prüft)"))}" />`;
    html += `<button id="lookup-guess-save">${escapeHtml(t("Prüfen"))}</button></div>`;
    if (e.guesses.length) {
      html += `<ul class="lookup-guesses">${e.guesses.slice(-6).reverse().map((g) =>
        `<li class="${g.ok ? "ok" : "wrong"}"><span class="lookup-note-time">${escapeHtml(g.t)}</span> ${g.ok ? "✔" : "✘"} ${escapeHtml(g.text)}</li>`).join("")}</ul>`;
    }
    return html;
  }

  async function saveGuess() {
    const input = $lu("lookup-guess-input");
    const text = input?.value.trim();
    if (!text || openPage?.kind !== "riddle") return;
    const page = openPage;
    await patchRiddle(page.id, { guess: text });
    riddleIndex = null;
    await openPageOf(page, false, true);
    $lu("lookup-guess-input")?.focus();
  }

  // Klicks in einer Rätsel-Karte.
  async function riddleClick(ev) {
    if (openPage?.kind !== "riddle") return false;
    const page = openPage;
    const quest = ev.target.closest("[data-quest-id]");
    if (quest) {
      ev.preventDefault();
      await openPageOf({ kind: "quest", id: Number(quest.dataset.questId) }, true);
      return true;
    }
    const show = ev.target.closest("[data-riddle-show]");
    const solve = ev.target.closest("[data-riddle-solve]");
    const hints = ev.target.closest("[data-riddle-hints]");
    const reveal = ev.target.closest("[data-riddle-reveal]");
    if (ev.target.closest("#lookup-guess-save")) { await saveGuess(); return true; }
    if (ev.target.closest("[data-riddle-reset]")) {
      if (!confirm(t("Rätsel zurücksetzen? Freigegebene Hinweise, aufgedeckte Buchstaben und die Antworten der Spieler werden gelöscht, das Rätsel ist wieder offen."))) return true;
      await patchRiddle(page.id, { reset: true });
      riddleIndex = null;
      await openPageOf(page, false, true);
      return true;
    }
    if (!show && !solve && !hints && !reveal) return false;
    if (reveal) await patchRiddle(page.id, { reveal: Number(reveal.dataset.riddleReveal) });
    if (show) await patchRiddle(page.id, { shown: !show.classList.contains("on") });
    if (solve) await patchRiddle(page.id, { status: solve.classList.contains("on") ? "offen" : "gelöst" });
    if (hints) await patchRiddle(page.id, { hints: Number(hints.dataset.riddleHints) });
    riddleIndex = null; // Liste beim Zurückgehen neu laden
    await openPageOf(page, false, true);
    return true;
  }

  const questStatusLabel = (st) => ({ offen: t("Offen"), erledigt: t("Erledigt"), gescheitert: t("Gescheitert"), aufgegeben: t("Aufgegeben") })[st] || st;

  async function patchQuest(id, body) {
    const r = await fetch(`api/lookup-quests/${id}`, {
      method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    if (!r.ok) throw new Error(t("Speichern fehlgeschlagen."));
    return r.json();
  }

  function noteDate(n) {
    const [y, m, d] = (n.d || "").split("-");
    if (!y) return n.t || "";
    const year = y === String(new Date().getFullYear()) ? "" : y;
    return `${Number(d)}.${Number(m)}.${year} ${n.t || ""}`.trim();
  }

  async function questHtml(e) {
    const render = await markdown();
    let html = `<div class="lookup-story lookup-quest"><h3>${QUEST_ICON[e.status] || "❗"} ${escapeHtml(e.name)}</h3>`;
    html += `<div class="lookup-quest-bar">`;
    html += `<div class="lookup-status" role="group">${QUEST_STATUSES.map((st) =>
      `<button data-quest-status="${st}" class="${st === e.status ? "on" : ""}">${QUEST_ICON[st]} ${escapeHtml(questStatusLabel(st))}</button>`).join("")}</div>`;
    html += `<button data-quest-focus class="lookup-pin${e.focus ? " on" : ""}">🎯 ${escapeHtml(e.focus ? t("Im Fokus") : t("Fokus"))}</button></div>`;
    if (e.giver) {
      const giver = storyIndex?.find((s) => s.id === e.giver.id);
      html += `<div><span class="muted">${escapeHtml(t("Auftraggeber"))}:</span> ${giver ? storyLink(giver) : escapeHtml(e.giver.name)}</div>`;
    }
    if (e.image) html += `<img class="lookup-pic" src="${escapeHtml(e.image)}" alt="" />`;
    if (e.summary) html += `<p class="lookup-summary">${escapeHtml(e.summary)}</p>`;
    if (e.fields?.reward) html += `<div><span class="muted">${escapeHtml(t("Lohn"))}:</span> ${escapeHtml(e.fields.reward)}</div>`;
    if (e.body) html += `<h4>${escapeHtml(t("Worum geht es?"))}</h4><div class="lookup-md">${render(e.body)}</div>`;
    if (e.secrets) html += `<h4>${escapeHtml(t("Hintergrund (nur DM)"))}</h4><div class="lookup-md lookup-secret">${render(e.secrets)}</div>`;
    return html + notesHtml(e) + "</div>";
  }

  async function openQuest(id, remember = false) {
    await openPageOf({ kind: "quest", id }, remember);
  }

  function storyLink(e) {
    return `<a class="wl" href="#" data-story-id="${e.id}">${STORY[e.type]?.icon || ""} ${escapeHtml(e.name)}</a>`;
  }

  async function storyHtml(e) {
    const render = await markdown();
    const f = e.fields || {};
    const meta = [storyLabel(e.type)];
    if (f.kind) meta.push(t(f.kind));
    if (f.role) meta.push(f.role);
    if (f.attitude) meta.push(t(f.attitude));
    if (f.standing) meta.push(`${t("Ansehen der Gruppe")}: ${t(f.standing)}`);
    const known = e.known ? ` <span class="lookup-known">${escapeHtml(t("den Spielern bekannt"))}</span>` : "";
    let html = `<div class="lookup-story"><h3>${STORY[e.type]?.icon || ""} ${escapeHtml(e.name)}</h3>`;
    html += `<div class="lookup-meta">${meta.map(escapeHtml).join(" · ")}${known}</div>`;
    if (e.image) html += `<img class="lookup-pic" src="${escapeHtml(e.image)}" alt="" />`;
    if (e.summary) html += `<p class="lookup-summary">${escapeHtml(e.summary)}</p>`;
    if (e.parent) html += `<div><span class="muted">${escapeHtml(storyText(e.type, "parent"))}:</span> ${storyLink(e.parent)}</div>`;
    if (e.body) html += `<h4>${escapeHtml(storyText(e.type, "body"))}</h4><div class="lookup-md">${render(e.body)}</div>`;
    if (e.secrets) html += `<h4>${escapeHtml(storyText(e.type, "secrets"))}</h4><div class="lookup-md lookup-secret">${render(e.secrets)}</div>`;
    if (e.children?.length) {
      html += `<h4>${escapeHtml(t("Hier zu finden"))}</h4><ul class="lookup-children">${e.children.map((c) => `<li>${storyLink(c)}</li>`).join("")}</ul>`;
    }
    return html + "</div>";
  }

  async function openStory(id, remember = false) {
    await openPageOf({ kind: "story", id }, remember);
  }

  // Story- und Quest-Seiten: nur für den DM, darum nie der Beamer-Knopf. keepScroll: dieselbe Seite neu
  // gezeichnet (nach Status, Fokus, Notiz), ohne nach oben zu springen.
  async function openPageOf(page, remember = false, keepScroll = false) {
    if (remember && openPage) trail.push(openPage);
    const body = $lu("lookup-detail");
    body.hidden = false;
    $lu("lookup-results").hidden = true;
    $lu("lookup-back").hidden = false;
    $lu("lookup-back").textContent = trail.length ? `⬅ ${t("Zurück")}` : `⬅ ${t("Zurück zur Suche")}`;
    $lu("lookup-beamer").hidden = true;
    openKind = null; openId = null; openFeature = null;
    openPage = page;
    const scroll = body.scrollTop;
    if (!keepScroll) body.innerHTML = `<p class="muted">${escapeHtml(t("Lädt…"))}</p>`;
    try {
      const url = { quest: "api/lookup-quests", riddle: "api/lookup-riddles" }[page.kind] || "api/lookup-story";
      const entry = await fetch(`${url}/${page.id}`).then((r) => {
        if (!r.ok) throw new Error(t("Eintrag nicht gefunden."));
        return r.json();
      });
      if (openPage !== page) return; // meanwhile something else was opened
      body.innerHTML = page.kind === "quest" ? await questHtml(entry)
        : page.kind === "riddle" ? await riddleHtml(entry) : await storyHtml(entry);
      // Places and chapters: their sound on the beamer (app.js, placeMoodBox).
      if (page.kind === "story" && entry.audio && window.placeMoodBox) {
        body.querySelector(".lookup-story")?.appendChild(window.placeMoodBox(entry));
      }
      body.scrollTop = keepScroll ? scroll : 0;
    } catch (err) {
      body.innerHTML = `<p class="muted">${escapeHtml(err.message)}</p>`;
    }
  }

  // Seiten mit Spielnotizen und wohin ihre Notizen gehen.
  const NOTED = { quest: "api/lookup-quests", riddle: "api/lookup-riddles" };

  async function saveNote() {
    const input = $lu("lookup-note-input");
    const text = input?.value.trim();
    if (!text || !NOTED[openPage?.kind]) return;
    const page = openPage;
    const r = await fetch(`${NOTED[page.kind]}/${page.id}/notes`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }),
    });
    if (!r.ok) return;
    await openPageOf(page, false, true);
    const body = $lu("lookup-detail");
    body.scrollTop = body.scrollHeight;
    $lu("lookup-note-input")?.focus();
  }

  // Klicks in einer Quest-Karte: Status, Fokus, Notiz löschen und speichern.
  async function questClick(ev) {
    if (!NOTED[openPage?.kind]) return false;
    const page = openPage;
    const del = ev.target.closest("[data-note-del]");
    if (ev.target.closest("#lookup-note-save")) { await saveNote(); return true; }
    if (del) {
      await fetch(`${NOTED[page.kind]}/${page.id}/notes/${del.dataset.noteDel}`, { method: "DELETE" });
      await openPageOf(page, false, true);
      return true;
    }
    if (page.kind === "riddle") return riddleClick(ev);
    const st = ev.target.closest("[data-quest-status]");
    const focus = ev.target.closest("[data-quest-focus]");
    if (!st && !focus) return false;
    if (st) await patchQuest(page.id, { status: st.dataset.questStatus });
    if (focus) await patchQuest(page.id, { focus: !focus.classList.contains("on") });
    questIndex = null; // Liste beim Zurückgehen neu laden
    await openPageOf(page, false, true);
    return true;
  }

  async function detailClick(ev) {
    if (await questClick(ev)) return;
    storyLinkClick(ev);
  }

  function storyLinkClick(ev) {
    const a = ev.target.closest("a.wl");
    if (!a) return;
    ev.preventDefault();
    if (a.classList.contains("missing")) return;
    const target = a.dataset.storyId
      ? Number(a.dataset.storyId)
      : storyByName.get((a.dataset.name || "").trim().toLowerCase())?.id;
    if (target != null) openStory(target, true);
  }

  function goBack() {
    if (openPage && trail.length) { openPageOf(trail.pop()); return; }
    closeDetail();
    // Nach Änderungen an einer Quest (Status, Fokus) die Liste neu laden.
    if (tab === "quests" && !questIndex) {
      loadQuests().then(() => renderResults($lu("lookup-search").value)).catch(() => {});
    }
    if (tab === "riddles" && !riddleIndex) {
      loadRiddles().then(() => renderResults($lu("lookup-search").value)).catch(() => {});
    }
  }

  function setTab(next) {
    tab = next;
    try { localStorage.setItem(TAB_KEY, tab); } catch { /* private mode etc. */ }
    for (const b of document.querySelectorAll("#lookup .lookup-tabs button")) {
      b.classList.toggle("on", b.dataset.tab === tab);
      b.setAttribute("aria-selected", b.dataset.tab === tab ? "true" : "false");
    }
    closeDetail();
    const query = $lu("lookup-search").value;
    const load = tab === "story" ? loadStory() : tab === "quests" ? loadQuests() : tab === "riddles" ? loadRiddles() : loadIndex();
    load.then(() => renderResults(query)).catch((err) => {
      $lu("lookup-results").innerHTML = `<li class="muted">${escapeHtml(err.message)}</li>`;
    });
    $lu("lookup-search").focus();
  }

  // Was gerade in der Detailansicht offen ist (für den Beamer-Button) und ob es auf dem Beamer steht.
  let openKind = null, openId = null, openFeature = null, onBeamer = false;

  function lookupUrl(kind, id, feature) {
    return `api/lookup/${kind}/${id}${feature ? `?feature=${encodeURIComponent(feature)}` : ""}`;
  }

  async function openDetail(kind, id, feature = null) {
    const body = $lu("lookup-detail");
    body.hidden = false;
    $lu("lookup-results").hidden = true;
    $lu("lookup-back").hidden = false;
    $lu("lookup-beamer").hidden = false;
    openKind = kind; openId = id; openFeature = feature;
    body.innerHTML = `<p class="muted">Lädt…</p>`;
    let entity;
    try {
      entity = await fetch(lookupUrl(kind, id, feature)).then((r) => {
        if (!r.ok) throw new Error("Eintrag nicht gefunden.");
        return r.json();
      });
    } catch (err) {
      body.innerHTML = `<p class="muted">${escapeHtml(err.message)}</p>`;
      return;
    }
    // Eine einzelne Fähigkeit kommt vom Server schon als eigenständige Mini-Karte; renderLookupEntity
    // zeigt sie wie eine char_options-Karte, weil ihr "kind" (classes/subclasses/…) ohnehin nie
    // "monster"/"item"/"spell" ist.
    body.innerHTML = renderLookupEntity(kind, entity);
  }

  function closeDetail() {
    $lu("lookup-detail").hidden = true;
    $lu("lookup-back").hidden = true;
    $lu("lookup-beamer").hidden = true;
    $lu("lookup-results").hidden = false;
    $lu("lookup-back").textContent = `⬅ ${t("Zurück zur Suche")}`;
    openKind = null; openId = null; openFeature = null;
    openPage = null; trail = [];
    hideFromBeamer();
  }

  async function patchSettings(body) {
    await fetch("api/settings", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  }

  function setBeamerButton(on) {
    onBeamer = on;
    $lu("lookup-beamer").classList.toggle("on", on);
    $lu("lookup-size").hidden = !on;
    if (on) loadScale();
  }

  // Schriftgrösse der Karte auf dem Beamer (A−/A+), als Faktor auf die Grösse aus der Kalibrierung.
  // Gilt für alle Karten und bleibt gespeichert (Setting lookup_scale).
  const SCALE_MIN = 0.4, SCALE_MAX = 3, SCALE_STEP = 1.2;
  let scale = 1;

  function showScale() {
    $lu("lookup-scale").textContent = `${Math.round(scale * 100)} %`;
    $lu("lookup-smaller").disabled = scale <= SCALE_MIN + 1e-6;
    $lu("lookup-bigger").disabled = scale >= SCALE_MAX - 1e-6;
  }

  async function loadScale() {
    try {
      const settings = await fetch("api/settings").then((r) => r.json());
      scale = settings.lookup_scale || 1;
    } catch { /* keep the last value */ }
    showScale();
  }

  async function changeScale(factor) {
    scale = Math.min(SCALE_MAX, Math.max(SCALE_MIN, Math.round(scale * factor * 100) / 100));
    showScale();
    await patchSettings({ lookup_scale: scale });
  }

  async function hideFromBeamer() {
    if (!onBeamer) return;
    setBeamerButton(false);
    await patchSettings({ lookup: null });
  }

  async function toggleBeamer() {
    if (onBeamer) { await hideFromBeamer(); return; }
    setBeamerButton(true);
    await patchSettings({ lookup: { kind: openKind, id: openId, feature: openFeature } });
  }

  function clampPosition(panel, left, top) {
    const main = panel.parentElement;
    const maxLeft = Math.max(0, main.clientWidth - panel.offsetWidth);
    const maxTop = Math.max(0, main.clientHeight - panel.offsetHeight);
    return [Math.min(Math.max(0, left), maxLeft), Math.min(Math.max(0, top), maxTop)];
  }

  function restorePosition(panel) {
    let pos = null;
    try { pos = JSON.parse(localStorage.getItem(POS_KEY)); } catch { /* private mode etc. */ }
    const main = panel.parentElement;
    const [left, top] = pos
      ? clampPosition(panel, pos.left, pos.top)
      // Direkt unter dem Button, mit dem das Panel geöffnet wird (oben rechts im Header).
      : clampPosition(panel, main.clientWidth - panel.offsetWidth - 12, 12);
    panel.style.left = `${left}px`;
    panel.style.top = `${top}px`;
  }

  function savePosition(panel) {
    try { localStorage.setItem(POS_KEY, JSON.stringify({ left: panel.offsetLeft, top: panel.offsetTop })); } catch { /* private mode etc. */ }
  }

  function setupDrag(panel) {
    const head = panel.querySelector(".lookup-head");
    head.addEventListener("pointerdown", (ev) => {
      if (ev.button !== 0 || ev.target.closest("button")) return;
      head.setPointerCapture(ev.pointerId);
      const start = [ev.clientX - panel.offsetLeft, ev.clientY - panel.offsetTop];
      const move = (e) => {
        const [left, top] = clampPosition(panel, e.clientX - start[0], e.clientY - start[1]);
        panel.style.left = `${left}px`;
        panel.style.top = `${top}px`;
      };
      const up = () => {
        head.removeEventListener("pointermove", move);
        head.removeEventListener("pointerup", up);
        savePosition(panel);
      };
      head.addEventListener("pointermove", move);
      head.addEventListener("pointerup", up);
    });
  }

  function toggleLookup(open) {
    const panel = $lu("lookup");
    panel.hidden = !open;
    if (!open) { hideFromBeamer(); return; }
    restorePosition(panel);
    closeDetail();
    $lu("lookup-search").value = "";
    // Deferred: focusing synchronously would let the very keypress that opened the panel
    // (toggled via the "l" hotkey) land in this now-focused field as typed text.
    setTimeout(() => setTab(tab), 0);
  }
  window.toggleLookup = toggleLookup;

  document.addEventListener("DOMContentLoaded", () => {
    const panel = $lu("lookup");
    setupDrag(panel);
    $lu("btn-lookup-close").addEventListener("click", () => toggleLookup(false));
    $lu("btn-lookup").addEventListener("click", () => toggleLookup(panel.hidden));
    $lu("lookup-back").addEventListener("click", goBack);
    $lu("lookup-detail").addEventListener("click", detailClick);
    // Enter speichert eine Notiz, Shift+Enter macht eine neue Zeile.
    $lu("lookup-detail").addEventListener("keydown", (ev) => {
      if (ev.target.id === "lookup-note-input" && ev.key === "Enter" && !ev.shiftKey) {
        ev.preventDefault();
        saveNote();
      }
      if (ev.target.id === "lookup-guess-input" && ev.key === "Enter") {
        ev.preventDefault();
        saveGuess();
      }
    });
    for (const b of panel.querySelectorAll(".lookup-tabs button")) {
      b.addEventListener("click", () => setTab(b.dataset.tab));
    }
    $lu("lookup-beamer").addEventListener("click", toggleBeamer);
    $lu("lookup-smaller").addEventListener("click", () => changeScale(1 / SCALE_STEP));
    $lu("lookup-bigger").addEventListener("click", () => changeScale(SCALE_STEP));
    $lu("lookup-search").addEventListener("input", (ev) => renderResults(ev.target.value));
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && !panel.hidden) toggleLookup(false);
    });
  });
})();

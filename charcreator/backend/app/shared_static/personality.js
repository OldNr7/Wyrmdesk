// Suggestions for personality traits, ideals, bonds and flaws in the creation wizard (creation.js), written
// for Wyrmdesk (not taken from any rulebook), German here, English in lang/en.json. Grouped by theme; a
// background's English name picks its theme (PERSONALITY_THEMES), "general" is offered with all.
// Ideals carry a leaning ([text, tendency], tendency stored German like the alignments).
// A background from the library with its own tables ("Suggested Characteristics") is offered first.
const PERSONALITY_THEMES = {
  acolyte: "religious", hermit: "religious", criminal: "underworld", charlatan: "underworld", urchin: "underworld",
  spy: "underworld", smuggler: "underworld", sage: "scholar", scribe: "scholar", soldier: "military", guard: "military",
  "mercenary veteran": "military", "city watch": "military", noble: "noble", knight: "noble", courtier: "noble",
  "folk hero": "folk", farmer: "folk", outlander: "wild", sailor: "wild", pirate: "wild", wayfarer: "wild",
  guide: "wild", "far traveler": "wild", "guild artisan": "trade", artisan: "trade", merchant: "trade",
  "guild merchant": "trade", entertainer: "artist", gladiator: "artist",
};
const PERSONALITY = {
  general: {
    traits: [
      t("Ich höre lieber zu, als selbst zu reden."),
      t("Ich mache aus jeder Lage einen Witz, ob er passt oder nicht."),
      t("Ich bin misstrauisch, bis man mir das Gegenteil beweist."),
      t("Ich behalte von jedem Ort, an dem ich war, ein kleines Andenken."),
      t("Ich plane alles dreimal und improvisiere dann doch."),
      t("Ich kann an keinem Tier vorbeigehen, ohne es zu streicheln."),
      t("Wenn ich aufgeregt bin, rede ich zu laut."),
      t("Ich halte meine Versprechen, auch die, die ich bereue."),
      t("Ich erzähle gern Geschichten aus meiner Heimat."),
      t("Je gefährlicher es wird, desto ruhiger werde ich."),
    ],
    ideals: [
      [t("Freiheit. Niemand soll über das Leben eines anderen bestimmen."), tk("Chaotisch")],
      [t("Ordnung. Ohne Regeln zerfällt alles."), tk("Rechtschaffen")],
      [t("Mitgefühl. Wer leidet, verdient Hilfe, egal wer er ist."), tk("Gut")],
      [t("Macht. Wer stark ist, schreibt die Regeln."), tk("Böse")],
      [t("Gleichgewicht. Jedes Extrem richtet Schaden an."), tk("Neutral")],
      [t("Ehrlichkeit. Eine bittere Wahrheit ist besser als eine süsse Lüge."), tk("Beliebig")],
      [t("Neugier. Die Welt ist zu gross, um zu Hause zu bleiben."), tk("Beliebig")],
      [t("Gemeinschaft. Zusammen sind wir mehr als die Summe."), tk("Rechtschaffen")],
      [t("Ruhm. Man soll noch lange von mir erzählen."), tk("Beliebig")],
      [t("Wandel. Nichts soll bleiben, wie es ist."), tk("Chaotisch")],
    ],
    bonds: [
      t("Ich schulde einer fremden Person mein Leben und kenne nicht einmal ihren Namen."),
      t("Meine jüngere Schwester wartet zu Hause auf Nachricht von mir."),
      t("Ich trage ein Erbstück, das meine Familie seit Generationen hütet."),
      t("Mein Heimatdorf wurde zerstört. Ich will wissen, von wem."),
      t("Ein alter Freund hat mich verraten, und ich will verstehen, warum."),
      t("Ich habe jemandem auf dem Sterbebett ein Versprechen gegeben."),
      t("Meine Gefährten sind die Familie, die ich mir selbst gewählt habe."),
      t("Ich suche einen Ort, den ich nur aus einem Traum kenne."),
      t("Wer mich ausgebildet hat, soll stolz auf mich sein."),
      t("Ich habe Schulden bei den falschen Leuten."),
    ],
    flaws: [
      t("Ich kann kein Geheimnis für mich behalten."),
      t("Ich vertraue niemandem, nicht einmal meinen Freunden."),
      t("Bei Gold werde ich schwach."),
      t("Ich gebe nie zu, dass ich mich geirrt habe."),
      t("Wenn es ernst wird, laufe ich weg und schäme mich danach."),
      t("Ich trinke mehr, als mir guttut."),
      t("Eine Beleidigung vergesse ich nie."),
      t("Ich halte mich für klüger als alle anderen."),
      t("Ich handle, bevor ich denke."),
      t("Ich lüge, auch wenn es keinen Grund dafür gibt."),
    ],
  },
  religious: {
    traits: [
      t("Ich beginne jeden Tag mit einem Gebet, egal wo ich bin."),
      t("In jedem Unglück sehe ich eine Prüfung."),
      t("Ich teile mein Essen mit allen, die hungrig sind."),
      t("Ich spreche leise und wähle meine Worte mit Bedacht."),
      t("Prunk und Verschwendung sind mir zuwider."),
      t("Wenn ich nervös bin, berühre ich mein heiliges Symbol."),
    ],
    ideals: [
      [t("Glaube. Die Götter haben einen Plan, auch wenn ich ihn nicht verstehe."), tk("Rechtschaffen")],
      [t("Nächstenliebe. Ich diene den Göttern, indem ich den Menschen diene."), tk("Gut")],
      [t("Demut. Niemand steht über einem anderen."), tk("Gut")],
      [t("Eifer. Wer die Götter beleidigt, muss bestraft werden."), tk("Böse")],
      [t("Erkenntnis. Der Glaube soll Fragen nicht fürchten."), tk("Neutral")],
      [t("Hoffnung. Auch die dunkelste Nacht endet."), tk("Beliebig")],
    ],
    bonds: [
      t("Der Tempel, in dem ich aufwuchs, ist mein einziges Zuhause."),
      t("Ich suche eine verschollene Reliquie meines Ordens."),
      t("Eine Vision hat mir eine Aufgabe gegeben, die ich noch nicht verstehe."),
      t("Ich beschütze die Gläubigen eines kleinen Schreins in den Bergen."),
      t("Meine Mentorin wurde der Ketzerei beschuldigt. Ich will ihre Unschuld beweisen."),
      t("Ich habe einen Eid geleistet, den ich niemals brechen werde."),
    ],
    flaws: [
      t("Wer meinen Glauben verspottet, bekommt meinen Zorn zu spüren."),
      t("Ich habe ein Gelübde gebrochen und verberge es."),
      t("Ich predige auch, wenn niemand zuhören will."),
      t("Ich behalte Opfergaben für mich."),
      t("Insgeheim zweifle ich an meinem Glauben."),
      t("Untote fürchte ich mehr als den Tod."),
    ],
  },
  underworld: {
    traits: [
      t("Ich setze mich immer so, dass ich die Tür im Blick habe."),
      t("Ich rede mich aus allem heraus, oder versuche es zumindest."),
      t("Meinen echten Namen nenne ich nie."),
      t("Was nicht festgenagelt ist, prüfe ich auf seinen Wert."),
      t("Ich lächle viel, aber meine Augen lächeln nicht mit."),
      t("In jeder Stadt kenne ich jemanden, der jemanden kennt."),
    ],
    ideals: [
      [t("Loyalität. Wer zur Bande gehört, wird nicht verraten."), tk("Rechtschaffen")],
      [t("Freiheit. Gesetze schützen nur die Reichen."), tk("Chaotisch")],
      [t("Gerechtigkeit. Ich nehme nur von denen, die genug haben."), tk("Gut")],
      [t("Gier. Am Ende zählt nur, was in meiner Tasche ist."), tk("Böse")],
      [t("Überleben. Moral muss man sich leisten können."), tk("Neutral")],
      [t("Ehre unter Dieben. Ein Handel ist ein Handel."), tk("Beliebig")],
    ],
    bonds: [
      t("Mein alter Bandenchef sitzt im Kerker, weil er mich gedeckt hat."),
      t("Ich schulde der Diebesgilde einen Gefallen, und sie wird ihn einfordern."),
      t("Ein Strassenkind, das ich aufgenommen habe, ist meine Familie."),
      t("Ich will die Wache finden, die meinen Bruder erschlagen hat."),
      t("Irgendwo wartet eine Beute, die ich vor Jahren versteckt habe."),
      t("Ich will ein ehrliches Leben, für jemanden, der an mich glaubt."),
    ],
    flaws: [
      t("Wenn ich ein Schloss sehe, muss ich es öffnen."),
      t("Ich verrate jeden, wenn der Preis stimmt."),
      t("Auf meinen Kopf ist ein Preis ausgesetzt, und ich sage es niemandem."),
      t("Ich kann keiner Wette widerstehen."),
      t("Vor der Stadtwache gerate ich in Panik."),
      t("Ich nehme mir immer etwas mehr, als mir zusteht."),
    ],
  },
  scholar: {
    traits: [
      t("Über Büchern vergesse ich zu essen."),
      t("Ich korrigiere andere, auch wenn sie nicht gefragt haben."),
      t("Ich mache mir zu allem Notizen."),
      t("Ich erkläre gern, auch wenn es niemand wissen will."),
      t("Fremde Sprachen faszinieren mich. Jedes neue Wort lerne ich sofort."),
      t("Mit Menschen bin ich unbeholfen, mit Rätseln nicht."),
    ],
    ideals: [
      [t("Wissen. Wissen gehört allen und muss geteilt werden."), tk("Gut")],
      [t("Wahrheit. Ich folge den Tatsachen, wohin sie auch führen."), tk("Neutral")],
      [t("Tradition. Die Alten wussten mehr, als wir glauben."), tk("Rechtschaffen")],
      [t("Ehrgeiz. Wer genug weiss, kann alles beherrschen."), tk("Böse")],
      [t("Fortschritt. Jede Regel lässt sich verbessern."), tk("Chaotisch")],
      [t("Verantwortung. Gefährliches Wissen muss man hüten."), tk("Beliebig")],
    ],
    bonds: [
      t("Ich will ein Buch schreiben, das man in hundert Jahren noch liest."),
      t("Meine Bibliothek ist abgebrannt. Ich will herausfinden, wer es war."),
      t("Ich suche die fehlenden Seiten eines uralten Folianten."),
      t("Meine Akademie hat mich ausgeschlossen, und ich will zurück."),
      t("Eine Schülerin von mir ist auf einer Forschungsreise verschwunden."),
      t("Ich habe ein Rätsel gefunden, das mich nicht mehr loslässt."),
    ],
    flaws: [
      t("Für ein seltenes Buch würde ich fast alles tun."),
      t("Gefahren, die man nicht berechnen kann, unterschätze ich."),
      t("Menschen ohne Bildung halte ich für weniger wert."),
      t("Ich kann eine Frage nicht ruhen lassen, auch eine gefährliche."),
      t("Fremdes Wissen gebe ich gern als mein eigenes aus."),
      t("In echten Kämpfen erstarre ich."),
    ],
  },
  military: {
    traits: [
      t("Ich stehe vor allen anderen auf und halte meine Ausrüstung in Ordnung."),
      t("Ich rede in Befehlen, auch mit Freunden."),
      t("Ich schlafe überall, sofort und mit einer Hand an der Waffe."),
      t("Ich teile meine Rationen genau ein, auch wenn genug da ist."),
      t("Ich vertraue nur Leuten, mit denen ich gekämpft habe."),
      t("Über den Tod mache ich harte Witze."),
    ],
    ideals: [
      [t("Pflicht. Ein Befehl ist ein Befehl."), tk("Rechtschaffen")],
      [t("Kameradschaft. Niemand wird zurückgelassen."), tk("Gut")],
      [t("Stärke. Die Schwachen sind dazu da, zu dienen."), tk("Böse")],
      [t("Frieden. Ich kämpfe, damit andere es nicht müssen."), tk("Gut")],
      [t("Ehre. Ich kämpfe fair, auch gegen unfaire Gegner."), tk("Rechtschaffen")],
      [t("Unabhängigkeit. Ich kämpfe für mich, nicht für Fahnen."), tk("Chaotisch")],
    ],
    bonds: [
      t("Ich trage das Abzeichen eines gefallenen Kameraden."),
      t("Mein alter Trupp ist in alle Winde zerstreut. Ich will alle wiederfinden."),
      t("Ich habe einen Befehl verweigert und wurde dafür verstossen."),
      t("Ich beschütze das Dorf, in dem mein Regiment überwintert hat."),
      t("Der Feind, gegen den ich kämpfte, lebt noch, und ich weiss, wo."),
      t("Meine Waffe ist ein Geschenk meiner Familie, und ich halte sie in Ehren."),
    ],
    flaws: [
      t("Ich gehorche Vorgesetzten, auch wenn sie falsch liegen."),
      t("Laute Geräusche bringen mich zurück aufs Schlachtfeld."),
      t("Ich löse Probleme lieber mit Gewalt als mit Worten."),
      t("Einem Gegner kann ich nicht verzeihen, auch wenn der Krieg vorbei ist."),
      t("Ich habe Kameraden im Stich gelassen und kann nicht darüber reden."),
      t("Wer nie gekämpft hat, verdient meinen Respekt nicht."),
    ],
  },
  noble: {
    traits: [
      t("Ich achte sehr auf mein Äusseres, auch unterwegs."),
      t("Diener behandle ich höflicher als meinesgleichen."),
      t("Ich bin es gewohnt, dass man mir zuhört."),
      t("Ich kenne die Stammbäume aller wichtigen Familien."),
      t("Ich verberge meine Herkunft und spiele den einfachen Reisenden."),
      t("Gutes Essen ist für mich keine Nebensache."),
    ],
    ideals: [
      [t("Verpflichtung. Wer viel hat, schuldet viel."), tk("Gut")],
      [t("Herrschaft. Ich bin zum Herrschen geboren."), tk("Böse")],
      [t("Familie. Der Name meines Hauses muss rein bleiben."), tk("Rechtschaffen")],
      [t("Wandel. Der Adel hat ausgedient."), tk("Chaotisch")],
      [t("Diplomatie. Jeder Streit lässt sich am Tisch lösen."), tk("Neutral")],
      [t("Grosszügigkeit. Ich teile, was ich habe, mit offenen Händen."), tk("Gut")],
    ],
    bonds: [
      t("Ich bin die letzte Hoffnung eines gefallenen Hauses."),
      t("Eine arrangierte Ehe wartet auf mich, und ich bin davor geflohen."),
      t("Ich will das Land zurückgewinnen, das man meiner Familie gestohlen hat."),
      t("Mein Kindermädchen hat mich grossgezogen. Für sie würde ich alles tun."),
      t("Am Hof habe ich einen Rivalen, den ich übertreffen will."),
      t("Die Bauern auf unserem Land vertrauen mir."),
    ],
    flaws: [
      t("Ohne Diener weiss ich nicht, wie man zurechtkommt."),
      t("Eine Kränkung meiner Familie kann ich nicht hinnehmen."),
      t("Ich gebe Geld aus, das ich nicht habe."),
      t("Ich verspreche Dinge, die nur mein Name halten kann."),
      t("Harte Arbeit ist unter meiner Würde."),
      t("Ich verliebe mich zu schnell und zu oft."),
    ],
  },
  folk: {
    traits: [
      t("Wo Hilfe gebraucht wird, packe ich mit an."),
      t("Für jedes Problem habe ich ein Sprichwort meiner Grossmutter."),
      t("Grosse Städte machen mich nervös."),
      t("Ich sage geradeheraus, was ich denke."),
      t("Ich arbeite hart und erwarte dasselbe von anderen."),
      t("Ich esse alles, was man mir vorsetzt, und bedanke mich."),
    ],
    ideals: [
      [t("Fairness. Alle sollen gleich behandelt werden."), tk("Rechtschaffen")],
      [t("Hilfsbereitschaft. Wer helfen kann, soll helfen."), tk("Gut")],
      [t("Heimat. Ich kämpfe für mein Dorf, nicht für Könige."), tk("Neutral")],
      [t("Aufstieg. Ich will nie wieder arm sein."), tk("Beliebig")],
      [t("Widerstand. Tyrannen muss man die Stirn bieten."), tk("Chaotisch")],
      [t("Bescheidenheit. Ein voller Teller und ein Dach genügen."), tk("Beliebig")],
    ],
    bonds: [
      t("Meine Familie bestellt noch immer unser Feld und wartet auf mich."),
      t("Ich habe mein Dorf vor einem Ungeheuer gerettet, und es erwartet Grosses von mir."),
      t("Der Grundherr hat uns Unrecht getan. Das vergesse ich nicht."),
      t("Mein bester Freund aus Kindertagen ist Soldat geworden, und ich mache mir Sorgen."),
      t("Ich trage einen Kiesel vom Fluss meiner Heimat bei mir."),
      t("Ich will genug verdienen, um meiner Mutter ein Haus zu kaufen."),
    ],
    flaws: [
      t("Gebildeten und Reichen traue ich nicht."),
      t("Ich bin stur wie ein Maulesel."),
      t("Ich glaube jeden Aberglauben."),
      t("Ich prahle mit Taten, die gar nicht so gross waren."),
      t("Ich lasse mich leicht beeindrucken."),
      t("Wenn jemand Schwächere quält, werde ich jähzornig."),
    ],
  },
  wild: {
    traits: [
      t("Unter freiem Himmel fühle ich mich wohler als unter einem Dach."),
      t("Ich rede mit Tieren, als würden sie antworten."),
      t("Ich bewege mich so leise, dass ich andere oft erschrecke."),
      t("Ich lese das Wetter wie andere ein Buch."),
      t("Ich komme mit wenig aus und werfe nichts weg."),
      t("Bleibe ich zu lange am selben Ort, werde ich unruhig."),
    ],
    ideals: [
      [t("Natur. Die Wildnis ist wichtiger als jede Stadt."), tk("Neutral")],
      [t("Freiheit. Kein Zaun soll mich halten."), tk("Chaotisch")],
      [t("Schutz. Ich wache über die, die sich in der Wildnis verirren."), tk("Gut")],
      [t("Härte. Nur die Zähen überleben, und so soll es sein."), tk("Böse")],
      [t("Gastfreundschaft. Am Feuer ist jeder willkommen."), tk("Gut")],
      [t("Mass. Man nimmt nur, was man braucht."), tk("Beliebig")],
    ],
    bonds: [
      t("Ich hüte einen Pfad, den nur wenige kennen."),
      t("Ein Tier hat mir einst das Leben gerettet."),
      t("Mein Stamm hat mich ausgesandt, und ich darf nicht mit leeren Händen zurückkehren."),
      t("Ich suche den Ort, an dem meine Karte endet."),
      t("Ein Wald, den ich liebe, wird abgeholzt."),
      t("Ich schulde einer Schiffsmannschaft mein Leben."),
    ],
    flaws: [
      t("Für Tischmanieren und Höflichkeiten habe ich keine Geduld."),
      t("Ich verschwinde ohne ein Wort, wenn mir danach ist."),
      t("Leute aus der Stadt halte ich für schwach."),
      t("Warnungen anderer nehme ich nicht ernst."),
      t("Enge Räume machen mir Angst."),
      t("Meinem Instinkt vertraue ich mehr als jedem Plan."),
    ],
  },
  trade: {
    traits: [
      t("Ich sehe auf den ersten Blick, was etwas wert ist."),
      t("Ich feilsche aus Prinzip, auch um Kleinigkeiten."),
      t("Wenn ich nervös bin, brauche ich etwas zu tun für meine Hände."),
      t("Ich habe für jeden ein freundliches Wort und ein Angebot."),
      t("Schlechte Arbeit kann ich nicht ansehen, ohne sie zu verbessern."),
      t("Ich führe Buch über jede Münze."),
    ],
    ideals: [
      [t("Qualität. Gute Arbeit spricht für sich."), tk("Rechtschaffen")],
      [t("Fairer Handel. Beide Seiten sollen zufrieden sein."), tk("Gut")],
      [t("Wohlstand. Gold öffnet jede Tür."), tk("Böse")],
      [t("Zusammenhalt. Die Gilde ist stärker als jeder Einzelne."), tk("Rechtschaffen")],
      [t("Erfindergeist. Neues wagen, auch gegen die Regeln."), tk("Chaotisch")],
      [t("Unabhängigkeit. Ich will niemandem etwas schulden."), tk("Neutral")],
    ],
    bonds: [
      t("Meine Werkstatt ist mein ganzer Stolz."),
      t("Meine Lehrmeisterin hat mir ihr Werkzeug vererbt."),
      t("Ein Konkurrent hat mein Geschäft ruiniert."),
      t("Ich will das schönste Stück meines Handwerks erschaffen."),
      t("Ich habe jemandem etwas versprochen, das ich noch liefern muss."),
      t("Eine Handelskarawane, mit der ich reiste, wurde überfallen."),
    ],
    flaws: [
      t("Ein gutes Geschäft kann ich nicht ausschlagen, auch kein zwielichtiges."),
      t("Ich bin geizig, auch gegenüber Freunden."),
      t("Ich verkaufe Dinge, die ich nicht besitze."),
      t("Kritik an meiner Arbeit kann ich nicht ertragen."),
      t("Ich messe Menschen daran, was sie besitzen."),
      t("Über der Arbeit vergesse ich alles andere."),
    ],
  },
  artist: {
    traits: [
      t("Ich summe ständig vor mich hin."),
      t("Ich liebe grosse Auftritte, auch beim Betreten einer Taverne."),
      t("Jedes Abenteuer wird bei mir sofort zu einer Geschichte."),
      t("Ich mache die Stimmen und Gesten anderer Leute nach."),
      t("Ich bin launisch wie das Wetter."),
      t("Ich brauche Applaus, wie andere Brot brauchen."),
    ],
    ideals: [
      [t("Schönheit. Die Welt braucht mehr Schönes."), tk("Gut")],
      [t("Ausdruck. Kunst kennt keine Regeln."), tk("Chaotisch")],
      [t("Bewunderung. Ich will geliebt werden, koste es, was es wolle."), tk("Böse")],
      [t("Wahrhaftigkeit. Meine Kunst zeigt die Welt, wie sie ist."), tk("Neutral")],
      [t("Überlieferung. Die alten Lieder müssen weitergegeben werden."), tk("Rechtschaffen")],
      [t("Freude. Ein Lachen ist mehr wert als Gold."), tk("Gut")],
    ],
    bonds: [
      t("Mein erstes Instrument ist mein wertvollster Besitz."),
      t("Eine Rivalin hat mein bestes Lied gestohlen."),
      t("Ich will einmal an einem Königshof auftreten."),
      t("Meine alte Truppe zieht noch immer durchs Land."),
      t("Ich schreibe ein Lied über jemanden, den ich nie vergessen kann."),
      t("Ein Gönner hat an mich geglaubt, als es sonst niemand tat."),
    ],
    flaws: [
      t("Das Rampenlicht kann ich nicht teilen."),
      t("Ich übertreibe jede Geschichte, bis sie kaum noch wahr ist."),
      t("Für einen Auftritt vergesse ich jede Vorsicht."),
      t("Schlechte Kritik bricht mir das Herz."),
      t("Ich habe Schulden in drei Städten."),
      t("Ich mache mich über Leute lustig, die es nicht verdient haben."),
    ],
  },
};
// The four fields: key in the stat_block, list key above, title, guiding question (icons: PERSONALITY_ICONS).
const PERSONALITY_FIELDS = [
  ["personality", "traits", t("Persönlichkeitsmerkmale"), t("Wie verhält sich der Charakter?")],
  ["ideals", "ideals", t("Ideale"), t("Woran glaubt er?")],
  ["bonds", "bonds", t("Bindungen"), t("Wem oder was fühlt er sich verbunden?")],
  ["flaws", "flaws", t("Makel"), t("Schwächen, Laster, Ängste")],
];

// The tables of a background from the library (Markdown in a benefit "Suggested Characteristics"), in
// the UI language where the entry has it: { traits: [...], ideals: [...], bonds: [...], flaws: [...] } or null.
function backgroundPersonality(bg) {
  const b = ((bg && bg.data && bg.data.benefits) || []).find((x) => x.type === "suggested_characteristics" || /suggested characteristics/i.test(x.name || ""));
  if (!b) return null;
  const out = { traits: [], ideals: [], bonds: [], flaws: [] };
  let list = null;
  for (const line of String(localized(b.desc, b.desc_de) || "").split("\n")) {
    const head = line.match(/^\|\s*[dw]\d+\s*\|\s*(.+?)\s*\|\s*$/i);
    if (head) {
      const h = head[1];
      // By name, else by the usual order (machine translations call bonds and flaws "Anleihe", "Mangel").
      const key = /personality|persönlich/i.test(h) ? "traits" : /ideal/i.test(h) ? "ideals" : /bond|bindung/i.test(h) ? "bonds"
        : /flaw|makel/i.test(h) ? "flaws" : Object.keys(out).find((k) => !out[k].length);
      list = key ? out[key] : null;
      continue;
    }
    const row = line.match(/^\|\s*\d+\s*\|\s*(.+?)\s*\|\s*$/);
    if (row && list) list.push(row[1].replace(/\*\*/g, ""));
  }
  return Object.values(out).some((l) => l.length) ? out : null;
}

// The suggestions for a background (library entry or null): { source, theme: {traits, ...}, general }.
// Ideals come as text with the leaning in brackets, ready to go into the field.
function personalitySuggestions(bg) {
  const ideal = (e) => (Array.isArray(e) ? `${e[0]} (${t(e[1])})` : e);
  const fix = (set) => set && { traits: set.traits, ideals: set.ideals.map(ideal), bonds: set.bonds, flaws: set.flaws };
  const own = backgroundPersonality(bg);
  const key = PERSONALITY_THEMES[String((bg && (bg.name_en || bg.name)) || "").trim().toLowerCase()];
  return { source: own ? "background" : key ? "theme" : "", theme: own || fix(PERSONALITY[key]), general: fix(PERSONALITY.general) };
}

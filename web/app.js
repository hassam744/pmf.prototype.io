/* Ancient Word Research – prototype UI (no build step). */
(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const LANG = { en: "English", hbo: "Hebrew", grc: "Greek" };
  const SRC = { strongs: "Strong's", tbesh: "BDB (abridged)", tbesg: "Abbott-Smith (abridged)", tflsj: "LSJ", tflsj_extra: "LSJ",
    vines: "Vine's", critical_lexicon: "Critical Lexicon", bullinger_nis: "Number in Scripture", alphabets: "Alphabet table" };
  let lang = "auto";
  const sigCache = new Map();

  // ---------- helpers ----------
  const API_BASE = String(window.API_BASE || "").replace(/\/$/, "");
  async function api(path) {
    let r;
    try { r = await fetch(API_BASE + path); }
    catch (_) { throw new Error(API_BASE ? `Cannot reach the API at ${API_BASE} (it may be waking up – try again in a minute).` : "Cannot reach the API."); }
    if (!r.ok) {
      let msg = r.statusText;
      try { const j = await r.json(); msg = j.detail || j.error || msg; } catch (_) {}
      throw new Error(msg);
    }
    return r.json();
  }
  function toast(msg) { const t = $("#toast"); t.textContent = msg; t.hidden = false; setTimeout(() => (t.hidden = true), 4500); }
  const loading = (txt) => `<div class="panel"><span class="spinner"></span>${esc(txt)}</div>`;
  const dir = (l) => (l === "hbo" ? ' dir="rtl" lang="he"' : l === "grc" ? ' lang="grc"' : "");
  const pageRef = (p, pdf) => (p ? `p. ${esc(p)}` : "") + (pdf ? ` <span class="muted">(PDF p. ${esc(pdf)})</span>` : "");
  function statusPill(s) {
    if (!s) return "";
    if (s === "verified" || s === "source_stated" || s === "approved") return `<span class="pill ok">${esc(s.replace("_", " "))}</span>`;
    return `<span class="pill warn">${esc(s.replace("_", " "))}</span>`;
  }
  function sourceCite(src) {
    if (!src) return "";
    const parts = [`<b>${esc(src.name || SRC[src.key] || src.key)}</b>`];
    if (src.page) parts.push(pageRef(src.page, src.pdf_page));
    if (src.entry_label) parts.push(`entry ${esc(src.entry_label)}`);
    if (src.url) parts.push(`<a class="link" href="${esc(src.url)}" target="_blank" rel="noopener">source</a>`);
    if (src.license) parts.push(`<span class="muted">${esc(src.license)}</span>`);
    return parts.join(" · ");
  }

  // ---------- history (per-browser, optional) ----------
  function getHistory() { try { return JSON.parse(localStorage.getItem("awr_history") || "[]"); } catch (_) { return []; } }
  function pushHistory(q) {
    try { const h = [q, ...getHistory().filter((x) => x !== q)].slice(0, 12); localStorage.setItem("awr_history", JSON.stringify(h)); } catch (_) {}
    renderHistory();
  }
  function renderHistory() {
    const h = getHistory();
    $("#history").innerHTML = h.length ? `<span class="small muted">Recent:</span> ` + h.map((x) => `<button type="button" data-q="${esc(x)}">${esc(x)}</button>`).join("") : "";
  }
  $("#history").addEventListener("click", (e) => { const b = e.target.closest("button[data-q]"); if (b) { $("#q").value = b.dataset.q; runSearch(); } });

  // ---------- tabs ----------
  document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((x) => x.classList.toggle("active", x === t));
    document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === "view-" + t.dataset.view));
    if (t.dataset.view === "sources") loadSources();
  }));
  $("#lang-seg").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-lang]"); if (!b) return;
    lang = b.dataset.lang; document.querySelectorAll("#lang-seg button").forEach((x) => x.classList.toggle("on", x === b));
  });

  // ---------- search ----------
  $("#search-form").addEventListener("submit", (e) => { e.preventDefault(); runSearch(); });
  async function runSearch() {
    const q = $("#q").value.trim(); if (!q) return;
    const out = $("#results"); out.innerHTML = loading("Searching the knowledge base…");
    try {
      const sys = $("#hsys").value;
      const data = await api(`/api/search?q=${encodeURIComponent(q)}&lang=${lang}&system=${encodeURIComponent(sys)}`);
      pushHistory(q);
      history.replaceState(null, "", `?q=${encodeURIComponent(q)}&lang=${lang}`);
      out.innerHTML = `<div id="analysis">${loading("Working out meaning, value, matching words and significance…")}</div>
        <h2 class="section" style="margin-top:34px">All dictionary entries <span class="count">every Hebrew and Greek equivalent, each shown separately</span></h2>`
        + renderResults(data);
      runAnalysis(q, lang, null);
    } catch (err) { out.innerHTML = ""; toast("Search failed: " + err.message); }
  }

  // ---------- one-search analysis (meaning → value → matches → tests → significance → explanation) ----------
  const KIND = { documented: "Documented", calculated: "Calculated", textual: "Textual", interpretive: "Interpretive" };
  async function runAnalysis(q, lg, strongs) {
    const box = $("#analysis"); if (!box) return;
    box.innerHTML = loading("Working out meaning, value, matching words and significance…");
    try {
      const qs = strongs ? `strongs=${encodeURIComponent(strongs)}&q=${encodeURIComponent(q || "")}` : `q=${encodeURIComponent(q)}&lang=${lg}`;
      const a = await api(`/api/analyze?${qs}`);
      box.innerHTML = renderAnalysis(a);
    } catch (err) { box.innerHTML = `<div class="notice">Analysis unavailable: ${esc(err.message)}</div>`; }
  }

  // Hebrew inside English sentences: isolate each Hebrew run so the browser does not reorder the sentence
  const HEB_RUN = /([\u0590-\u05FF\uFB1D-\uFB4F]+(?:[\s\u05BE]+[\u0590-\u05FF\uFB1D-\uFB4F]+)*)/g;
  const bidi = (html) => html.replace(HEB_RUN, '<bdi dir="rtl" lang="he" class="hebi">$1</bdi>');

  function kindPill(k) { return `<span class="kind k-${esc(k)}" title="${esc(KIND[k] || k)}">${esc(KIND[k] || k)}</span>`; }

  function renderAnalysis(a) {
    let h = `<div class="panel analysis"><div class="an-head"><h2 class="section" style="margin:0">Research explanation</h2>
      <div class="legend2">${Object.entries(a.evidence_kinds || {}).map(([k, v]) => `${kindPill(k)} <span class="small muted">${esc(v)}</span>`).join(" ")}</div></div>`;
    if (a.alternatives?.length > 1) {
      h += `<div class="small muted" style="margin:8px 0">Analysing ${a.words.map((w) => `<b${dir(w.language)}>${esc(w.lemma)}</b> (${esc(w.strongs)})`).join(" and ")}. Analyse another equivalent instead:
        ${a.alternatives.filter((x) => !a.words.some((w) => w.strongs === x.strongs)).slice(0, 14).map((x) => `<button class="chip" data-analyze="${esc(x.strongs)}" data-q="${esc(a.query)}"><span${dir(x.language)}>${esc((x.lemma || "").split("=")[0])}</span> ${esc(x.strongs)}${x.value != null ? " = " + esc(x.value) : ""}</button>`).join(" ")}</div>`;
    }
    h += `<div class="narrative">${(a.narrative || []).map((p) => `<div class="npara"><h3>${bidi(esc(p.title))}</h3>${p.sentences.map((s) => `<p>${kindPill(s.kind)} ${bidi(esc(s.text))}${s.cite?.length ? ` <span class="cite2">[${esc(s.cite.join("; "))}]</span>` : ""}</p>`).join("")}</div>`).join("")}</div>`;
    h += `<div class="small muted">Computed in ${esc(a.seconds)} s from the stored sources. No text is generated by AI.</div></div>`;
    h += renderTopDown(a.top_down, a.dispensation_table);
    for (const w of a.words || []) h += renderWordEvidence(w);
    return h;
  }

  function renderWordEvidence(w) {
    const g = w.gematria;
    let h = `<div class="panel"><h2 class="section" style="margin-top:0"><span class="lemma ${w.language}"${dir(w.language)} style="font-size:30px">${esc(w.lemma)}</span>
      <span class="translit">${esc(w.transliteration || "")}</span> <span class="pill src">Strong's ${esc(w.strongs)}</span> <span class="pill lang">${esc(w.language_name)}</span></h2>`;
    h += `<div class="grid-ev">
      <div><h4>Meaning <span class="pill src">Source text</span></h4><p class="def" style="font:15px/1.6 var(--grc)">${esc(w.meaning || "")}</p>
        ${w.brief_gloss ? `<p class="small"><b>${esc(w.brief_source || "Brief lexicon")}:</b> ${esc(w.brief_gloss)}</p><p class="small muted" style="white-space:pre-line;max-height:160px;overflow:auto">${esc(w.brief_meaning || "")}</p>` : ""}
        ${w.kjv_renderings ? `<p class="small"><b>KJV renderings:</b> ${esc(w.kjv_renderings)}</p>` : ""}</div>
      <div><h4>Value <span class="pill app">Calculated</span></h4>${renderCalc(g.systems[0], { calculation_alternatives: g.systems.slice(1) })}
        <div class="small" style="margin-top:6px">${(w.value_properties || []).map(esc).join(" · ")}</div></div></div>`;
    // three tests
    const t = w.tests;
    const things = [...(t.things_mentioned.bullinger || []).map((x) => ({ ...x, src: "Bullinger" })), ...(t.things_mentioned.palmoni || []).map((x) => ({ ...x, src: "Mahan" }))];
    h += `<h4>Bullinger's three tests</h4><div class="tests">
      <div class="test"><div class="tn">Test 1 · Number of things mentioned (${esc(g.value)})</div>
        ${things.length ? things.slice(0, 10).map((x) => `<div class="small"><b>${esc(x.phrase)}</b> <span class="muted">${esc(x.src)}, p. ${esc(x.pages.join(", "))}</span></div>`).join("") : `<div class="small muted">Neither book lists a group of ${esc(g.value)} things.</div>`}</div>
      <div class="test"><div class="tn">Test 2 · Number of occurrences</div>
        <div class="big2">${esc(t.occurrences.words)}</div><div class="small">times in ${esc(t.occurrences.verses)} verses</div>
        ${t.occurrences.count_factors ? `<div class="small muted">= ${esc(t.occurrences.count_factors)}</div>` : ""}
        ${t.occurrences.count_chapter ? `<div class="small">Bullinger has a chapter on ${esc(t.occurrences.words)}</div>` : ""}</div>
      <div class="test"><div class="tn">Test 3 · Words used for “${esc(t.words_for_thing.term || "")}”</div>
        <div class="big2">${esc(t.words_for_thing.count)}</div>
        ${(t.words_for_thing.words || []).slice(0, 8).map((x) => `<div class="small"><span${dir(w.language)}>${esc(x.lemma)}</span> ${esc(x.strongs)} = ${esc(x.value)}</div>`).join("")}</div></div>`;
    h += renderDisp(w.dispensational, w.language);
    // matches
    h += `<h4>Words sharing the value <span class="pill app">Calculated</span></h4>`;
    for (const m of w.matches || []) {
      h += `<details ${m.tier === "exact" ? "open" : ""}><summary><b>${esc(m.label)}</b> · ${esc(m.candidates)} word(s) · <span class="muted">${esc(m.note)}</span></summary>
        <table class="calc mt"><thead><tr><th>Word</th><th>Meaning</th><th style="text-align:right">Value</th><th>Relation to ${esc(w.lemma)}</th><th>Evidence</th></tr></thead><tbody>
        ${m.top.map((r) => `<tr><td><span class="${w.language}"${dir(w.language)} style="font-size:19px">${esc(r.lemma)}</span><br><span class="small muted">${esc(r.transliteration || "")} · ${esc(r.strongs)}</span></td>
          <td class="small">${esc((r.english || []).slice(0, 3).join(", "))}<br><span class="muted">${esc(r.meaning)}</span></td>
          <td class="v">${esc(r.value)}</td>
          <td>${r.named_by_source ? `<span class="kind k-documented">Named by Bullinger</span><br>` : ""}<span class="rel-${esc(r.relation)}">${esc(r.relation)}</span><div class="small muted">score ${esc(r.score)}</div></td>
          <td class="small">${r.named_by_source ? `“${esc(r.named_by_source.quote)}” p. ${esc(r.named_by_source.printed_page)}<br>` : ""}
            ${r.evidence.shared_renderings.length ? `Shared renderings: ${esc(r.evidence.shared_renderings.join(", "))}<br>` : ""}
            ${r.evidence.shared_definition_words.length ? `Definition overlap: ${esc(r.evidence.shared_definition_words.join(", "))}<br>` : ""}
            ${r.evidence.shared_verses ? `Same verse ${esc(r.evidence.shared_verses)}×: ${r.evidence.shared_verse_refs.map((v) => `<a class="link" href="${esc(v.links.sefaria || v.links.stepbible)}" target="_blank" rel="noopener">${esc(v.label)}</a>`).join(", ")}` : ""}</td></tr>`).join("")}
        </tbody></table></details>`;
    }
    // significance
    const sig = w.significance || {};
    h += `<h4>Numerical significance of ${esc(g.value)}</h4><div class="sig" style="border:1px solid var(--line);border-radius:8px">${renderSignificance(sig)}
      ${sig.palmoni ? `<h4>Mahan, Palmoni (1863)</h4>${(sig.palmoni.statements || []).map((st) => `<div class="rel"><div class="quote small">“${esc(st.text)}”</div><div class="small muted">${esc(st.section)} · p. ${esc(st.printed_page)}</div></div>`).join("")}
        ${(sig.palmoni.passages || []).length ? `<details><summary>${sig.palmoni.passages.length} passage(s) discussing ${esc(g.value)}</summary>${sig.palmoni.passages.map((p) => `<div class="rel"><div class="small muted">p. ${esc(p.printed_page)}</div><div class="quote small">${esc(p.text)}</div></div>`).join("")}</details>` : ""}` : ""}</div>`;
    // occurrences
    const o = w.occurrences;
    h += `<h4>In the text <span class="pill src">Source text</span></h4>
      <div class="small">Most frequent books: ${o.books.map((b) => `${esc(b[0])} ${esc(b[1])}`).join(" · ")}</div>
      <div class="small">Forms: ${o.forms.map((f) => `<span${dir(w.language)} style="font-size:17px">${esc(f.form)}</span> = ${esc(f.total)} (${esc(f.count)}×)`).join(" · ")}</div>
      ${o.samples.map((v) => `<div class="rel"><div class="head"><span>${esc(v.label)}</span><span class="small">${v.links.sefaria ? `<a class="link" href="${esc(v.links.sefaria)}" target="_blank" rel="noopener">Sefaria</a> · ` : ""}<a class="link" href="${esc(v.links.stepbible)}" target="_blank" rel="noopener">STEPBible</a></span></div>
        <div class="quote" style="font-size:18px"${dir(w.language)}>${esc(v.text)}</div><div class="small muted">${esc(v.gloss)}</div></div>`).join("")}`;
    if (w.strongs) h += `<div class="sig" id="occ-${esc(w.strongs)}"><button class="link" data-occ="${esc(w.strongs)}" data-target="occ-${esc(w.strongs)}" data-skip="0">All ${esc(o.words)} occurrences with their values</button></div>`;
    return h + "</div>";
  }

  // ---------- top-down (dispensational) counts: dispensation → book → chapter → word ----------
  function sigBadge(s) {
    if (!s) return "";
    const pg = Array.isArray(s.chapter?.pages) ? (s.chapter.pages[0] === s.chapter.pages[1] ? `p. ${s.chapter.pages[0]}` : `pp. ${s.chapter.pages.join("–")}`) : (s.chapter?.pages ? `p. ${s.chapter.pages}` : "");
    if (s.chapter) return `<span class="kind k-documented" title="${esc(s.chapter.summary || s.chapter.theme || "")}">Bullinger ch. ${esc(s.number)}: ${esc(s.chapter.title || "")}${pg ? `, ${esc(pg)}` : ""}</span>`;
    const fac = s.factors && s.factors.includes("×") ? s.factors : (s.number > 1 ? "prime" : "");
    return `<span class="small muted">no chapter${fac ? ` · ${esc(fac)}` : ""}</span>${s.reading ? `<div class="small"><span class="kind k-interpretive">By factor rule</span> ${esc(s.reading)}</div>` : ""}`;
  }

  function dispCountCells(r, eds) {
    return eds.map((e) => `<td class="v">${esc(r.counts[e.key] ?? 0)}<div class="small muted">${esc(r.verses[e.key] ?? 0)} v.</div></td>`).join("");
  }

  function dispSigCell(r, eds) {
    const vals = [...new Set(eds.map((e) => r.counts[e.key]).filter((n) => n))];
    return `<td>${vals.map((n) => `${vals.length > 1 ? `<b>${esc(n)}</b> ` : ""}${sigBadge(r.sig[String(n)])}`).join("<br>")}</td>`;
  }

  function firstCell(r, eds, lang) {
    const f = r.first || {};
    const keys = eds.map((e) => e.key).filter((k) => f[k]);
    if (!keys.length) return "<td></td>";
    const same = keys.every((k) => f[k].ref === f[keys[0]].ref);
    const show = same ? [keys[0]] : keys;
    return `<td class="small">${show.map((k) => `${same ? "" : `<b>${esc(k.toUpperCase())}</b> `}<a class="link" href="https://www.stepbible.org/?q=reference=${esc(f[k].ref)}" target="_blank" rel="noopener">${esc(f[k].label)}</a>
      ${f[k].text ? `<div class="${lang}"${dir(lang)} style="font-size:16px">${esc(f[k].text)}</div><div class="muted">${esc(f[k].gloss || "")}</div>` : ""}`).join("<br>")}</td>`;
  }

  function renderDisp(p, lang) {
    if (!p) return "";
    const eds = p.editions;
    const head = `<tr><th>Grouping</th>${eds.map((e) => `<th style="text-align:right" title="${esc(e.name)}">${esc(e.key === "all" ? "Count" : e.key.toUpperCase())}</th>`).join("")}<th>Number in Scripture</th>`;
    const rows = (list, withFirst) => list.map((r) => `<tr><td>${esc(r.name)}${r.glosses?.length ? `<div class="small muted">${r.glosses.slice(0, 4).map((g) => `${esc(g[0])} ${esc(g[1])}×`).join(" · ")}</div>` : ""}</td>${dispCountCells(r, eds)}${dispSigCell(r, eds)}${withFirst ? firstCell(r, eds, lang) : ""}</tr>`).join("");
    const b = p.baseline;
    let h = `<h4>Top-down counts: by dispensation, book and chapter <span class="pill src">Source text</span> <span class="pill app">Calculated</span></h4>
      <div class="small muted">${esc(eds.map((e) => e.name).join(" · "))}. Letter value of <span${dir(lang)}>${esc(p.lemma)}</span> = ${esc(p.value)}: ${sigBadge(p.value_sig)}</div>
      <table class="calc mt"><thead>${head}<th>First occurrence</th></tr></thead><tbody>
        ${rows([p.whole], true)}${p.testaments.length > 1 ? rows(p.testaments, false) : ""}${rows(p.dispensations, true)}</tbody></table>`;
    if (p.sections?.length) h += `<details><summary>Sections inside “Under law” and “Grace” (Companion Bible App. 198 letters)</summary><table class="calc mt"><thead>${head}</tr></thead><tbody>${rows(p.sections, false)}</tbody></table></details>`;
    h += `<details><summary>By book (${esc(p.books.length)} books), with the first occurrence in each</summary><table class="calc mt"><thead>${head}<th>First occurrence</th></tr></thead><tbody>${rows(p.books, true)}</tbody></table></details>`;
    if (p.chapters?.length) h += `<details><summary>Chapters where it occurs more than once (top ${esc(p.chapters.length)})</summary><table class="calc mt"><thead>${head}</tr></thead><tbody>${rows(p.chapters, false)}</tbody></table></details>`;
    h += `<div class="notice small" style="margin-top:8px"><b>Chance check.</b> Of the ${esc(b.groupings)} distinct counts above (whole Bible, testaments, dispensations, books; ${esc(b.edition.toUpperCase())}), ${esc(b.hits)} land on a number Bullinger has a chapter for; about ${esc(b.expected_by_chance)} would by chance.
      Above 15: ${esc(b.hits_above_15)} of ${esc(b.groupings_above_15)} land on a chapter number, against about ${esc(b.expected_above_15)} expected by chance. ${esc(b.explanation)}</div>
      <ul class="small muted">${(p.notes || []).map((n) => `<li>${esc(n)}</li>`).join("")}</ul>`;
    return h;
  }

  function renderTopDown(td, table) {
    if (!td || !td.dispensations?.length) return "";
    let h = `<div class="panel"><h2 class="section" style="margin-top:0">“${esc(td.term)}” from the top down: one result per dispensation</h2>
      <div class="small muted" style="margin-bottom:8px">Which Hebrew or Greek word stands behind the English word in each dispensation, how often, and what Bullinger says about each count and each word's value.</div>
      <table class="calc"><thead><tr><th>Dispensation</th><th>Words rendered “${esc(td.term)}”</th><th style="text-align:right">Times</th><th>Number in Scripture</th></tr></thead><tbody>`;
    for (const d of td.dispensations) {
      d.words.forEach((w, i) => {
        h += `<tr>${i === 0 ? `<td rowspan="${d.words.length}"><b>${esc(d.name)}</b><div class="small muted">${esc(d.text)}</div>
            <div class="small">${esc(d.distinct_words)} word(s), ${esc(d.total_glossed)} time(s) in all</div><div>${sigBadge(d.total_sig)}</div></td>` : ""}
          <td><button class="chip" data-analyze="${esc(w.strongs)}" data-q="${esc(td.term)}"><span${dir(w.language)}>${esc(w.lemma || "")}</span> ${esc(w.strongs)}</button>
            <div class="small muted">${esc(w.transliteration || "")} · value ${esc(w.value)} ${w.value_chapter ? `<span class="kind k-documented">ch. ${esc(w.value)}: ${esc(w.value_chapter.title)}</span>` : ""}</div></td>
          <td class="v">${esc(w.glossed_term)}<div class="small muted">of ${esc(w.all_in_disp)}</div></td><td>${sigBadge(w.glossed_sig)}</td></tr>`;
      });
    }
    h += `</tbody></table><div class="small muted" style="margin-top:6px">${esc(td.note)}</div>`;
    if (table?.length) h += `<details><summary>Dispensation boundaries used (Bullinger, Companion Bible App. 195 and 198)</summary><table class="calc mt"><thead><tr><th>#</th><th>Dispensation</th><th>Text placed in it</th><th>Ends with</th><th>Basis</th></tr></thead><tbody>
      ${table.map((d) => `<tr><td>${esc(d.n)}</td><td>${esc(d.name)}</td><td class="small">${esc(d.text)}</td><td class="small">${esc(d.ends)}</td><td class="small muted">${esc(d.basis)}</td></tr>`).join("")}</tbody></table></details>`;
    return h + "</div>";
  }

  function renderResults(d) {
    let h = "";
    const groups = d.groups || [];
    const heb = groups.filter((g) => g.language === "hbo"), grc = groups.filter((g) => g.language === "grc");
    h += `<div class="panel overview">
      <div><div class="kv">Searched word</div><div class="big"${dir(d.language)}>${esc(d.query)}</div>
        <div class="meta"><span class="pill lang">${esc(LANG[d.detected_language] || "Unknown")} detected</span>
        ${d.language !== d.detected_language ? `<span class="pill lang">searched as ${esc(LANG[d.language])}</span>` : ""}</div></div>
      <div><div class="kv">English meaning(s) used for mapping <span class="pill app">App</span></div><div style="font:16px var(--grc)">${(d.english_terms || []).map((t) => `<button class="link" data-search="${esc(t)}" data-lang="en">${esc(t)}</button>`).join(", ") || "—"}</div>
        ${d.other_english_renderings?.length ? `<div class="small muted" style="margin-top:4px">Other KJV renderings (click to search): ${d.other_english_renderings.map((t) => `<button class="link" data-search="${esc(t)}" data-lang="en">${esc(t)}</button>`).join(", ")}</div>` : ""}</div>
      <div><div class="kv">Equivalents found</div>
        <div class="kv"><b>${d.counts?.hebrew ?? 0}</b> Hebrew · <b>${d.counts?.greek ?? 0}</b> Greek</div>
        <div class="kv"><b>${d.counts?.direct ?? 0}</b> direct · <b>${d.counts?.linked ?? 0}</b> linked via English</div></div>
    </div>`;
    (d.notices || []).forEach((n) => (h += `<div class="notice">${esc(n)}</div>`));
    if (d.suggestion) h += `<div class="notice info">${esc(d.suggestion.message)} <button class="link" data-search="${esc(d.suggestion.lemma || "")}" data-lang="${esc(d.suggestion.language)}">Search it</button></div>`;
    if (d.did_you_mean?.length) h += `<div class="notice info">Similar entries: ${d.did_you_mean.map((t) => `<button class="link" data-search="${esc(t)}" data-lang="en">${esc(t)}</button>`).join(", ")}</div>`;
    const section = (title, list, l) => {
      if (!list.length) return `<h2 class="section">${title} <span class="count">none found</span></h2>`;
      const direct = list.filter((g) => g.match !== "linked_via_english"), linked = list.filter((g) => g.match === "linked_via_english");
      let s = `<h2 class="section">${title} <span class="count">${list.length} word${list.length > 1 ? "s" : ""}, each shown separately</span></h2>`;
      s += `<div class="cards">${direct.map(renderCard).join("")}</div>`;
      if (linked.length) s += `<details class="linked-wrap" ${direct.length ? "" : "open"}><summary>${linked.length} ${LANG[l]} word(s) linked through a shared English rendering</summary>
        <p class="small muted">These are not translations of your word. They share an English rendering (shown on each card) in the source dictionaries.</p>
        <div class="cards">${linked.map(renderCard).join("")}</div></details>`;
      return s;
    };
    h += section("Hebrew analysis", heb, "hbo");
    h += section("Greek analysis", grc, "grc");
    return h;
  }

  function renderCard(g, idx) {
    const id = "c" + Math.random().toString(36).slice(2, 9);
    const c = g.calculation;
    const matchPill = g.match === "linked_via_english"
      ? `<span class="pill app">linked via English “${esc(g.via_english)}”</span>`
      : `<span class="pill ok">direct match</span>`;
    let head = `<div class="card-head"><div>
        <div class="lemma ${g.language}"${dir(g.language)}>${esc(g.lemma || "(spelling not verified)")}</div>
        <div class="translit">${esc(g.transliteration || "")}</div>
        <div class="meta"><span class="pill lang">${esc(g.language_name)}</span>
          ${g.strongs ? `<span class="pill src">Strong's ${esc(g.strongs)}</span>` : ""} ${matchPill}
          <span class="small muted">${esc((g.english_terms || []).slice(0, 8).join(", "))}</span></div></div>
        ${c ? `<div class="total-badge"><div class="n">${esc(c.total)}</div><div class="lbl">${c.complete ? "total value" : "incomplete total"}</div></div>` : ""}
      </div>`;
    // sources
    const tabs = g.entries.map((e, i) => `<button type="button" class="${i === 0 ? "on" : ""}" data-tab="${id}-${i}">${esc(SRC[e.source.key] || e.source.key)}${e.source.page ? " p." + esc(e.source.page) : ""}${e.entry_label && e.source.key === "vines" ? " " + esc(e.entry_label.split(",")[0]) : ""}</button>`).join("");
    const panes = g.entries.map((e, i) => {
      const sense = e.senses?.[0] || {};
      return `<div class="entry" data-pane="${id}-${i}" ${i ? "hidden" : ""}>
        ${e.headword ? `<div class="small muted">Headword: <b>${esc(e.headword)}</b>${e.part_of_speech ? " · " + esc(e.part_of_speech) : ""}</div>` : ""}
        <div class="def">${esc(sense.definition || "")}</div>
        ${sense.explanation ? `<div class="small" style="margin-top:6px"><b>Derivation / note:</b> ${esc(sense.explanation)}</div>` : ""}
        ${sense.kjv_renderings ? `<div class="small" style="margin-top:4px"><b>KJV renderings:</b> ${esc(sense.kjv_renderings)}</div>` : ""}
        ${sense.references?.length ? `<div class="refs">${esc(sense.references.slice(0, 30).join("; "))}${sense.references.length > 30 ? " …" : ""}</div>` : ""}
        ${e.greek_as_printed_ocr ? `<div class="small muted">Greek as printed (OCR): <span lang="grc">${esc(e.greek_as_printed_ocr)}</span></div>` : ""}
        ${e.lemma_provenance ? `<div class="small muted">Spelling: ${esc(e.lemma_provenance.note || "")}</div>` : ""}
        <div class="cite"><span class="pill src">Source text</span> ${sourceCite(e.source)} ${statusPill(e.status)}</div>
      </div>`;
    }).join("");
    let body = `<div class="card-body"><div><div class="srctabs">${tabs}</div>${panes}</div><div>${c ? renderCalc(c, g) : `<div class="notice">${esc(g.calculation_note || "No calculation.")}</div>`}</div></div>`;
    const sig = c && c.complete ? `<div class="sig" id="${id}-sig"><button class="link" data-sig="${esc(c.total)}" data-target="${id}-sig">Show numerical significance of ${esc(c.total)} (Bullinger)</button></div>` : "";
    const occ = g.strongs && g.bible_occurrences ? `<div class="sig" id="${id}-occ"><button class="link" data-occ="${esc(g.strongs)}" data-target="${id}-occ" data-skip="0">Bible occurrences of ${esc(g.strongs)} (${esc(g.bible_occurrences.toLocaleString())}) with each form's value</button></div>` : "";
    return `<article class="card" data-card="${id}">${head}${body}${sig}${occ}</article>`;
  }

  function renderCalc(c, g) {
    const rows = c.letters.map((l) => `<tr><td class="ch ${c.language}"${dir(c.language)}>${esc(l.char)}</td><td>${esc(l.name)}</td><td class="v">${esc(l.value)}</td></tr>`).join("");
    const others = (c.other_characters || []);
    const alts = (g?.calculation_alternatives || []).map((a) => `${esc(a.system_label)}: <b>${esc(a.total)}</b>`).join(" · ");
    return `<div class="small muted">Letter-by-letter calculation <span class="pill app">App</span></div>
      <table class="calc"><thead><tr><th>Letter</th><th>Name</th><th style="text-align:right">Value</th></tr></thead>
      <tbody>${rows}<tr class="total"><td></td><td>Total</td><td class="v">${esc(c.total)}</td></tr></tbody></table>
      <div class="sysline">System: ${esc(c.system_label)} · values from the stored alphabet table</div>
      ${c.flags?.length ? `<div class="flags">${c.flags.map((f) => `<span class="pill warn">${esc(f.replaceAll("_", " "))}</span>`).join("")}</div>` : ""}
      ${others.length ? `<details><summary>${others.length} non-counted character(s)</summary><div class="small">${others.map((o) => `${esc(o.kind)}: “${esc(o.char)}” ${esc(o.name || "")} – ${esc(o.note || "")}`).join("<br>")}</div></details>` : ""}
      ${alts ? `<div class="alts">Other systems: ${alts}</div>` : ""}`;
  }

  // tab switching + significance + inline search links (event delegation)
  document.addEventListener("click", async (e) => {
    const t = e.target.closest("button[data-tab]");
    if (t) {
      const card = t.closest(".card, .panel"); const [cid] = t.dataset.tab.split(/-(?=\d+$)/);
      card.querySelectorAll(".srctabs button").forEach((b) => b.classList.toggle("on", b === t));
      card.querySelectorAll(".entry").forEach((p) => (p.hidden = p.dataset.pane !== t.dataset.tab));
      return;
    }
    const an = e.target.closest("button[data-analyze]");
    if (an) { runAnalysis(an.dataset.q, "auto", an.dataset.analyze); $("#analysis").scrollIntoView({ behavior: "smooth" }); return; }
    const o = e.target.closest("button[data-occ]");
    if (o) { loadOccurrences(o.dataset.occ, $("#" + o.dataset.target), +o.dataset.skip || 0); return; }
    const vr = e.target.closest("button[data-verse]");
    if (vr) { loadVerse(vr.dataset.verse, vr.closest(".occ-row")); return; }
    const s = e.target.closest("button[data-sig]");
    if (s) { loadSignificance(+s.dataset.sig, $("#" + s.dataset.target)); return; }
    const q = e.target.closest("[data-search]");
    if (q) {
      $("#q").value = q.dataset.search; lang = q.dataset.lang || "auto";
      document.querySelectorAll("#lang-seg button").forEach((x) => x.classList.toggle("on", x.dataset.lang === lang));
      document.querySelector('.tab[data-view="search"]').click(); runSearch(); return;
    }
    const n = e.target.closest("[data-number]");
    if (n) { $("#num-q").value = n.dataset.number; document.querySelector('.tab[data-view="number"]').click(); runNumber(); return; }
    const full = e.target.closest("button[data-full]");
    if (full) {
      const box = $("#" + full.dataset.box); box.innerHTML = loading("Loading chapter text…");
      try {
        const d = await api(`/api/number/${full.dataset.full}?full=true`);
        box.innerHTML = `<div class="blocks">${(d.exact?.explanation_blocks || []).map((b) => `<div class="blk"><div class="pg">Printed p. ${esc(b.printed_page)} · PDF p. ${esc(b.pdf_page)}</div><div class="txt">${esc(b.text)}</div></div>`).join("")}</div>`;
      } catch (err) { box.innerHTML = ""; toast(err.message); }
    }
  });

  async function loadOccurrences(strongs, el, skip) {
    const listId = el.id + "-list";
    if (!skip) el.innerHTML = loading(`Loading occurrences of ${strongs}…`);
    try {
      const d = await api(`/api/occurrences/${encodeURIComponent(strongs)}?skip=${skip}&limit=50`);
      const rows = d.rows.map((r) => `<div class="occ-row rel"><div class="head"><span><button class="link" data-verse="${esc(r.ref)}">${esc(r.ref)}</button>${r.alt_ref ? ` <span class="muted small">(Heb. ${esc(r.alt_ref)})</span>` : ""}
          <span class="w"${dir(r.language)} style="font-size:20px;margin:0 8px">${esc(r.text)}</span> <span class="muted">${esc(r.transliteration || "")}</span> · ${esc(r.english || "")}</span>
          <span>${esc(r.calc?.total ?? "")}</span></div><div class="small muted">${esc(r.grammar || "")}${r.editions ? " · editions: " + esc(r.editions) : ""}</div><div class="verse-box"></div></div>`).join("");
      const more = d.skip + d.rows.length < d.total ? `<button class="link" data-occ="${esc(strongs)}" data-target="${el.id}" data-skip="${d.skip + d.rows.length}">Load more (${(d.total - d.skip - d.rows.length).toLocaleString()} left)</button>` : "";
      if (!skip) {
        el.innerHTML = `<h4>Occurrences of ${esc(strongs)} in the Hebrew OT / Greek NT · ${esc(d.total.toLocaleString())} <span class="pill src">Source text</span></h4>
          <div class="small"><b>Forms as written, with their values</b> <span class="pill app">App</span>: ${d.forms.map((f) => `<span${dir(d.rows[0]?.language)} style="font-size:17px">${esc(f.text)}</span> = ${esc(f.total)} <span class="muted">(${esc(f.count)}×)</span>`).join(" · ")}</div>
          <div id="${listId}">${rows}</div><div class="more">${more}</div>
          <div class="small muted">${esc(d.source.name)} · ${esc(d.source.license)} · <a class="link" href="${esc(d.source.url)}" target="_blank" rel="noopener">source</a></div>`;
      } else {
        $("#" + listId).insertAdjacentHTML("beforeend", rows);
        el.querySelector(".more").innerHTML = more;
      }
    } catch (err) { toast(err.message); }
  }

  async function loadVerse(ref, row) {
    const box = row.querySelector(".verse-box");
    if (box.innerHTML) { box.innerHTML = ""; return; }
    box.innerHTML = '<span class="spinner"></span>';
    try {
      const v = await api(`/api/verse/${encodeURIComponent(ref)}`);
      box.innerHTML = `<div class="quote" style="margin-top:6px;font-size:18px"${dir(v.language)}>${esc(v.text)}</div><div class="small muted">${esc(v.english_gloss)} <span class="pill src">word-by-word gloss</span></div>`;
    } catch (err) { box.innerHTML = ""; toast(err.message); }
  }

  async function loadSignificance(n, el) {
    el.innerHTML = loading(`Looking up ${n} in Number in Scripture…`);
    try {
      const d = sigCache.get(n) || await api(`/api/number/${n}`);
      sigCache.set(n, d);
      el.innerHTML = renderSignificance(d);
    } catch (err) { el.innerHTML = ""; toast(err.message); }
  }

  function renderSignificance(d) {
    const n = d.number; const boxId = "full" + Math.random().toString(36).slice(2, 8);
    let h = `<h4>A · Exact match for ${esc(n)}</h4>`;
    if (d.exact) {
      const x = d.exact;
      h += `<div class="exact"><div class="title">${esc(x.title)} <span class="pill src">Source text</span></div>
        ${x.summary ? `<div class="summary">“${esc(x.summary.text)}” <span class="small muted">${pageRef(x.summary.printed_page, x.summary.pdf_page)}${x.summary.ocr_corrected ? " · OCR typo corrected (printed scan reads “" + esc(x.summary.ocr_text) + "”)" : ""}</span></div>` : ""}
        <div class="quote">“${esc(x.excerpt)}”</div>
        <div class="small muted">Chapter opening, Number in Scripture, pp. ${esc(x.page_range?.printed?.[0])}–${esc(x.page_range?.printed?.[1])} (PDF ${esc(x.page_range?.pdf?.[0])}–${esc(x.page_range?.pdf?.[1])}) · <a class="link" href="${esc(d.source?.url)}" target="_blank" rel="noopener">source</a></div>
        ${x.themes?.length ? `<div class="small" style="margin-top:6px"><b>Section topics (running headers):</b> ${esc(x.themes.join(" · "))}</div>` : ""}
        <button class="link small" data-full="${esc(n)}" data-box="${boxId}">Read the full chapter text (${esc(x.block_count)} page${x.block_count === 1 ? "" : "s"})</button>
        <div id="${boxId}"></div></div>`;
    } else {
      h += `<div class="notice info">Bullinger has no chapter on ${esc(n)} (his book has chapters on 40 numbers only), so it is read below by his own factor rule.</div>`;
    }
    const fr = d.factor_reading;
    if (fr) {
      h += `<h4>Reading by Bullinger's factor rule <span class="kind k-interpretive">Interpretive</span></h4>
        <div class="exact"><div class="title">${esc(fr.headline)}</div>
        <div class="small muted" style="margin:4px 0">${esc(n)} = ${esc(fr.factors)}</div>
        ${fr.divisors.length ? `<table class="calc mt"><thead><tr><th>Factor</th><th>× </th><th>Bullinger's meaning of the factor</th><th>Page</th></tr></thead><tbody>
          ${fr.divisors.map((x) => `<tr><td class="v"><button class="link" data-number="${esc(x.number)}">${esc(x.number)}</button></td><td>${esc(x.quotient)}</td><td>${esc(x.meaning)}</td><td class="small">p. ${esc(x.page)}</td></tr>`).join("")}</tbody></table>` : ""}
        ${fr.neighbours.length ? `<div class="small" style="margin-top:6px">${fr.neighbours.map((x) => `${esc(n)} is ${esc(x.relation)} <button class="link" data-number="${esc(x.number)}">${esc(x.number)}</button> (${esc(x.meaning)}, p. ${esc(x.page)})`).join("<br>")}</div>` : ""}
        <div class="quote small" style="margin-top:8px">${esc(fr.rule)}</div>
        <div class="small muted">${esc(fr.caution)}</div></div>`;
    }
    const stated = d.related.filter((r) => r.status !== "candidate"), cand = d.related.filter((r) => r.status === "candidate");
    const relHtml = (r) => `<div class="rel ${r.status === "candidate" ? "cand" : ""}">
        <div class="head"><span>${esc(r.relation_text)}${r.formula ? ` <span class="muted">(${esc(r.formula)})</span>` : ""}</span>${statusPill(r.status)}</div>
        ${r.evidence_quote ? `<div class="quote small">“${esc(r.evidence_quote)}”</div>` : ""}
        <div class="small muted">${esc(r.basis || "")} · ${pageRef(r.printed_page, r.pdf_page)}</div>
        ${r.related_has_chapter ? `<div class="small" style="margin-top:4px">→ <button class="link" data-number="${esc(r.number)}">${esc(r.related_title || r.number)}</button>${r.related_summary ? ": “" + esc(r.related_summary) + "”" : r.related_excerpt ? ": “" + esc(r.related_excerpt) + "…”" : ""}</div>` : ""}
      </div>`;
    h += `<h4>B · Related numbers documented in the book</h4>`;
    h += stated.length ? stated.map(relHtml).join("") : `<div class="small muted">No relation to another number is stated for ${esc(n)} in the extracted text.</div>`;
    if (cand.length) h += `<details><summary>${cand.length} unreviewed candidate relation(s) found in the text</summary><p class="small muted">Arithmetic statements found inside the chapter. They have not been reviewed by a person yet.</p>${cand.map(relHtml).join("")}</details>`;
    if (d.gematria_examples?.length) h += `<h4>Words Bullinger gives this value</h4>` + d.gematria_examples.map((g) => `<div class="rel"><div class="head"><span>“${esc(g.word_as_printed)}” = ${esc(g.value)}</span><span class="pill warn">OCR text</span></div><div class="quote small">…${esc(g.context)}…</div><div class="small muted">${pageRef(g.printed_page, g.pdf_page)}</div></div>`).join("");
    if (d.mentions?.length) h += `<details><summary>${d.mentions.length} other mention(s) of ${esc(n)} in the book</summary>${d.mentions.map((m) => `<div class="rel"><div class="small"><b>${esc(n)} (${esc(m.formula)})</b> · ${pageRef(m.printed_page, m.pdf_page)}</div><div class="quote small">…${esc(m.context)}…</div></div>`).join("")}</details>`;
    if (d.addenda?.length) h += `<details><summary>Addenda (additional illustrations)</summary>${d.addenda.map((a) => `<div class="rel"><div class="small muted">${pageRef(a.printed_page, a.pdf_page)}</div><div class="quote small">${esc(a.text)}</div></div>`).join("")}</details>`;
    if (d.same_value_words?.length) h += `<details><summary>Other words with the value ${esc(n)} <span class="pill app">App</span></summary><div class="grid2 same">${d.same_value_words.map((w) => `<div><span class="w"${dir(w.language)}>${esc(w.lemma)}</span> <span class="muted">${esc(w.transliteration || "")} · ${esc(w.strongs)}</span><br><span class="small">${esc((w.english_terms || []).slice(0, 4).join(", "))}</span></div>`).join("")}</div></details>`;
    if (d.ocr_note) h += `<p class="small muted">${esc(d.ocr_note)}</p>`;
    return h;
  }

  // ---------- calculator ----------
  $("#calc-form").addEventListener("submit", async (e) => {
    e.preventDefault(); const w = $("#calc-q").value.trim(); if (!w) return;
    const out = $("#calc-out"); out.innerHTML = loading("Calculating…");
    try {
      const d = await api(`/api/calculate?word=${encodeURIComponent(w)}`);
      const sigId = "csig" + Date.now();
      out.innerHTML = `<div class="panel" style="margin-top:16px"><div class="lemma ${d.result.language}"${dir(d.result.language)}>${esc(w)}</div>
        <div class="card-body" style="grid-template-columns:1fr 1fr">${d.all_systems.map((r) => `<div>${renderCalc(r)}</div>`).join("")}</div>
        ${d.result.complete ? `<div class="sig" id="${sigId}"><button class="link" data-sig="${esc(d.result.total)}" data-target="${sigId}">Show numerical significance of ${esc(d.result.total)}</button></div>` : ""}</div>`;
    } catch (err) { out.innerHTML = ""; toast(err.message); }
  });

  // ---------- number lookup ----------
  $("#num-form").addEventListener("submit", (e) => { e.preventDefault(); runNumber(); });
  async function runNumber() {
    const n = parseInt($("#num-q").value, 10); if (!n) return;
    const out = $("#num-out"); out.innerHTML = loading("Looking up…");
    try { const d = await api(`/api/number/${n}`); out.innerHTML = `<div class="panel sig" style="margin-top:16px">${renderSignificance(d)}</div>`; }
    catch (err) { out.innerHTML = ""; toast(err.message); }
  }

  // ---------- sources ----------
  async function loadSources() {
    const out = $("#sources-out"); out.innerHTML = loading("Loading sources…");
    try {
      const list = await api("/api/sources");
      out.innerHTML = list.map((s) => `<div class="panel"><h2 class="section" style="margin-top:0">${esc(s.info.name)}</h2>
        <div class="kv">Type: <b>${esc(s.info.type)}</b> · Version: <b>${esc(s.version)}</b></div>
        <div class="kv">Extracted: <b>${esc(s.extracted_at)}</b> · Records: <b>${esc(JSON.stringify(s.counts))}</b> · Extraction warnings: <b>${esc(s.warnings)}</b></div>
        ${s.info.url ? `<div class="kv"><a class="link" href="${esc(s.info.url)}" target="_blank" rel="noopener">${esc(s.info.url)}</a></div>` : ""}
        ${s.info.license ? `<div class="kv">Licence: ${esc(s.info.license)}</div>` : ""}
        ${s.last_load ? `<div class="kv">Last load: <b>${esc(s.last_load.status)}</b> at ${esc(s.last_load.started_at)} · ${esc(JSON.stringify(s.last_load.counts))}</div>` : `<div class="kv">Not loaded into the database yet.</div>`}
      </div>`).join("");
    } catch (err) { out.innerHTML = ""; toast(err.message); }
  }

  // ---------- init ----------
  renderHistory();
  const params = new URLSearchParams(location.search);
  if (params.get("q")) {
    $("#q").value = params.get("q"); lang = params.get("lang") || "auto";
    document.querySelectorAll("#lang-seg button").forEach((x) => x.classList.toggle("on", x.dataset.lang === lang));
    runSearch();
  }
})();

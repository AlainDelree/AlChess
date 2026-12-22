/**
 * AlChess — écran Opening Explorer (exploration d'ouvertures assistée par
 * chat LLM + synthèse vocale, flèches SVG, échiquier en lecture seule)
 *
 * Extrait de app.js (issue #465, étape 4 du découpage #457/#459/#462/#463).
 * Chargé après app_outils.js dans index.html. `socket` est déclaré dans
 * app.js, connecté à DOMContentLoaded.
 */

// ── Opening Explorer ─────────────────────────────────────────────────────────

let _explAtStart     = true;
let _explEndOfLine   = false;
let _explFlipped     = false;  // true = noirs en bas
let _explFlippedBuilt = null;
let _explHasApiKey   = false;
let _explTtsEnabled  = false;

function explUpdateChatAvailability() {
  const input   = document.getElementById("explorer-chat-input");
  const sendBtn = document.getElementById("explorer-chat-send-btn");
  if (input) {
    input.disabled = !_explHasApiKey;
    input.dataset.i18nPlaceholder = _explHasApiKey
      ? "opening_explorer.chat.placeholder"
      : "opening_explorer.chat.no_api";
    input.placeholder = t(input.dataset.i18nPlaceholder);
  }
  if (sendBtn) sendBtn.disabled = !_explHasApiKey;
}

function explUpdateTtsToggle() {
  const btn = document.getElementById("expl-tts-toggle");
  if (!btn) return;
  btn.textContent = _explTtsEnabled ? "🔊" : "🔇";
  btn.title = t(_explTtsEnabled ? "opening_explorer.tts.on" : "opening_explorer.tts.off");
}

function explToggleTts() {
  _explTtsEnabled = !_explTtsEnabled;
  explUpdateTtsToggle();
  socket.emit("config_save", { tts_enabled: _explTtsEnabled });
  if (!_explTtsEnabled) socket.emit("explorer_tts_stop", {});
}

function explSetVolume(value) {
  socket.emit("config_save", { tts_volume: parseInt(value, 10) });
}

socket.on("app_state", (data) => {
  const selEl  = document.getElementById("screen-opening-explorer-select");
  const playEl = document.getElementById("screen-opening-explorer-play");
  if (selEl)  selEl.style.display  = "none";
  if (playEl) playEl.style.display = "none";
  if (data.state === "opening_explorer") {
    explShowSelect();
    socket.emit("config_get", {});
  }
});

function explShowSelect() {
  const selEl  = document.getElementById("screen-opening-explorer-select");
  const playEl = document.getElementById("screen-opening-explorer-play");
  if (playEl) playEl.style.display = "none";
  if (selEl)  selEl.style.display  = "flex";
  socket.emit("explorer_get_list", {});
}

function explBackToSelect() {
  socket.emit("explorer_back", {});
  explShowSelect();
}

socket.on("explorer_list", (data) => {
  explRenderCatalogue((data && data.catalogue) || []);
  explRenderMesLignes((data && data.mes_lignes) || []);
});

function explRenderCatalogue(catalogue) {
  const list = document.getElementById("expl-catalogue-list");
  const vide = document.getElementById("expl-catalogue-vide");
  if (!list) return;
  list.innerHTML = "";
  if (vide) vide.style.display = catalogue.length ? "none" : "block";
  for (const o of catalogue) {
    const row = document.createElement("div");
    row.style.cssText = "padding:8px 12px; background:#f4f7fb; border:1px solid #a0b8d0; border-radius:6px; cursor:pointer; font-size:0.88rem; color:#1a2a3a;";
    row.textContent = o.eco ? `${o.nom}  (${o.eco})` : o.nom;
    row.onclick = () => explLoad("polyglot", o.id);
    list.appendChild(row);
  }
}

function explRenderMesLignes(groupes) {
  const list = document.getElementById("expl-mes-lignes-list");
  const vide = document.getElementById("expl-mes-lignes-vide");
  if (!list) return;
  list.innerHTML = "";
  if (vide) vide.style.display = groupes.length ? "none" : "block";
  for (const g of groupes) {
    const section = document.createElement("div");
    section.style.cssText = "border-left:3px solid #e94560; padding-left:10px;";
    const title = document.createElement("div");
    title.style.cssText = "font-weight:700; color:#1a2a3a; font-size:0.88rem; margin-bottom:4px;";
    title.textContent = g.groupe;
    section.appendChild(title);
    const variantesWrap = document.createElement("div");
    variantesWrap.style.cssText = "display:flex; flex-wrap:wrap; gap:6px;";
    for (const v of (g.variantes || [])) {
      const item = document.createElement("div");
      item.style.cssText = "padding:6px 10px; background:#f4f7fb; border:1px solid #a0b8d0; border-radius:6px; cursor:pointer; font-size:0.82rem; color:#1a2a3a;";
      item.textContent = v.nom;
      item.onclick = () => explLoad("pgn", v.id);
      variantesWrap.appendChild(item);
    }
    section.appendChild(variantesWrap);
    list.appendChild(section);
  }
}

function explLoad(sourceType, openingId) {
  window.speechSynthesis.cancel();
  const history = document.getElementById("explorer-chat-history");
  if (history) history.innerHTML = "";
  const movesTable = document.getElementById("explorer-moves-table");
  if (movesTable) movesTable.innerHTML = "";
  explClearArrows();
  socket.emit("explorer_load", { source_type: sourceType, opening_id: openingId });
}

function explChatSend() {
  const input = document.getElementById("explorer-chat-input");
  if (!input || !input.value.trim()) return;
  const question = input.value.trim();
  input.value = "";
  const history = document.getElementById("explorer-chat-history");
  if (history) {
    const q = document.createElement("div");
    q.style.cssText = "background:#e8f0f8; border-radius:6px; padding:4px 8px; align-self:flex-end; max-width:85%;";
    q.textContent = question;
    history.appendChild(q);
    history.scrollTop = history.scrollHeight;
  }
  socket.emit("explorer_chat", { question, language: i18n.locale() });
}

document.addEventListener("DOMContentLoaded", () => {
  const inp = document.getElementById("explorer-chat-input");
  if (inp) inp.addEventListener("keydown", e => { if (e.key === "Enter") explChatSend(); });
});

function explNext() {
  if (_explEndOfLine) return;
  socket.emit("explorer_next", { language: i18n.locale() });
}

function explPrev() {
  if (_explAtStart) return;
  socket.emit("explorer_prev", { language: i18n.locale() });
}

// Flèches SVG illustrant les coups mentionnés par le LLM (issue #148).
function explClearArrows() {
  const svg = document.getElementById("expl-arrows");
  if (!svg) return;
  const defs = svg.querySelector("defs");
  svg.innerHTML = "";
  if (defs) svg.appendChild(defs);
}

function explSquareCenter(square, size) {
  const file = square.charCodeAt(0) - 97; // 'a' → 0
  const rank = parseInt(square[1], 10) - 1; // '1' → 0
  const col = _explFlipped ? (7 - file) : file;
  const row = _explFlipped ? rank : (7 - rank);
  return { x: (col + 0.5) * size, y: (row + 0.5) * size };
}

function explDrawArrows(arrows) {
  explClearArrows();
  const svg = document.getElementById("expl-arrows");
  const board = document.getElementById("expl-board");
  if (!svg || !board || !arrows || !arrows.length) return;
  const size = board.getBoundingClientRect().width / 8;
  if (!size) return;
  const strokeWidth = size * 0.08;
  for (const pair of arrows) {
    if (!pair || pair.length < 2) continue;
    const [from, to] = pair;
    if (!from || !to || from === to) continue;
    const p1 = explSquareCenter(from, size);
    const p2 = explSquareCenter(to, size);
    const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
    line.setAttribute("x1", p1.x);
    line.setAttribute("y1", p1.y);
    line.setAttribute("x2", p2.x);
    line.setAttribute("y2", p2.y);
    line.setAttribute("stroke", "rgba(232,69,96,0.75)");
    line.setAttribute("stroke-width", strokeWidth);
    line.setAttribute("stroke-linecap", "round");
    line.setAttribute("marker-end", "url(#expl-arrowhead)");
    svg.appendChild(line);
  }
}

function stripMarkdownForTts(text) {
  if (!text) return "";
  return text
    .replace(/#{1,6}\s*/g, "")       // titres #
    .replace(/\*\*(.+?)\*\*/g, "$1") // gras **
    .replace(/__(.+?)__/g, "$1")     // gras __
    .replace(/\*(.+?)\*/g, "$1")     // italique *
    .replace(/_(.+?)_/g, "$1")       // italique _
    .replace(/\n+/g, " ")            // sauts de ligne → espace
    .trim();
}

function explSpeak(text) {
  if (!_explTtsEnabled) return;
  const clean = stripMarkdownForTts(text);
  if (!clean) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(clean);
  utterance.lang = i18n.locale() === "fr" ? "fr-FR"
                 : i18n.locale() === "de" ? "de-DE" : "en-GB";
  utterance.rate = 1.0;
  window.speechSynthesis.speak(utterance);
}

function markdownToHtml(text) {
  if (!text) return "";
  let h = esc(text)
    .replace(/^### (.+)$/gm, "<h4>$1</h4>")
    .replace(/^## (.+)$/gm, "<h3>$1</h3>")
    .replace(/^# (.+)$/gm, "<h3>$1</h3>")
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/__(.+?)__/g, "<strong>$1</strong>")
    .replace(/\*(.+?)\*/g, "<em>$1</em>")
    .replace(/\n\n+/g, "</p><p>")
    .replace(/\n/g, "<br>");
  return "<p>" + h + "</p>";
}

socket.on("explorer_explanation", (data) => {
  const el = document.getElementById("explorer-explanation");
  if (el) el.innerHTML = markdownToHtml(data && data.text);
  explClearArrows();
  if (data && data.arrows) explDrawArrows(data.arrows);
});

socket.on("explorer_chat_response", (data) => {
  const history = document.getElementById("explorer-chat-history");
  if (!history || !data || !data.text) return;
  const r = document.createElement("div");
  r.style.cssText = "background:#f4f7fb; border-radius:6px; padding:4px 8px; align-self:flex-start; max-width:85%;";
  r.innerHTML = markdownToHtml(data.text);
  history.appendChild(r);
  history.scrollTop = history.scrollHeight;
  explClearArrows();
  if (data.arrows) explDrawArrows(data.arrows);
});

socket.on("explorer_tts_fallback", (data) => {
  if (data && data.text) explSpeak(data.text);
});

function explSetNavDisabled(disabled) {
  const prev = document.getElementById("expl-btn-prev");
  const next = document.getElementById("expl-btn-next");
  if (prev) { prev.disabled = disabled; prev.style.opacity = disabled ? "0.4" : "1"; }
  if (next) { next.disabled = disabled; next.style.opacity = disabled ? "0.4" : "1"; }
}

socket.on("explorer_tts_start",   () => { explSetNavDisabled(true); });
socket.on("explorer_tts_playing", () => { explSetNavDisabled(false); });
socket.on("explorer_tts_end",     () => { explSetNavDisabled(false); });

function explRenderMovesTable(data) {
  const wrap = document.getElementById("explorer-moves-table");
  if (!wrap) return;
  wrap.innerHTML = "";
  const alternatives = (data && data.alternatives) || [];
  if (!alternatives.length) return;

  const title = document.createElement("h2");
  title.textContent = t("opening_explorer.moves.titre");
  wrap.appendChild(title);

  const total = alternatives.reduce((sum, a) => sum + (a.weight || 0), 0) || 1;
  const sorted = [...alternatives].sort((a, b) => (b.weight || 0) - (a.weight || 0));

  const table = document.createElement("div");
  table.style.cssText = "display:flex; flex-direction:column; gap:6px; margin-top:8px;";
  for (const alt of sorted.slice(0, 6)) {
    const pct = Math.round(((alt.weight || 0) / total) * 100);

    const row = document.createElement("div");
    row.className = "expl-move-row";
    row.style.cssText = "display:flex; align-items:center; gap:8px; font-size:0.82rem;";
    row.title = alt.san || alt.uci;
    row.addEventListener("click", () => {
      socket.emit("explorer_choose_move", { uci: alt.uci, language: i18n.locale() });
    });

    const sanEl = document.createElement("div");
    sanEl.style.cssText = "width:52px; flex-shrink:0; color:#1a2a3a;";
    sanEl.textContent = alt.san || alt.uci;
    row.appendChild(sanEl);

    const barWrap = document.createElement("div");
    barWrap.style.cssText = "flex:1; background:#e8f0f8; border-radius:3px; height:6px; overflow:hidden;";
    const bar = document.createElement("div");
    bar.style.cssText = `background:#e94560; height:6px; border-radius:3px; width:${pct}%;`;
    barWrap.appendChild(bar);
    row.appendChild(barWrap);

    const pctEl = document.createElement("div");
    pctEl.style.cssText = "width:34px; flex-shrink:0; text-align:right; color:#3a5a7a;";
    pctEl.textContent = `${pct}%`;
    row.appendChild(pctEl);

    table.appendChild(row);
  }
  wrap.appendChild(table);
}

socket.on("explorer_state", (data) => {
  if (!data) return;
  window.speechSynthesis.cancel();
  explSetNavDisabled(false);
  if (data.error) {
    afficherToast(t("opening_explorer.erreur_chargement"), "warning");
    return;
  }

  const selEl  = document.getElementById("screen-opening-explorer-select");
  const playEl = document.getElementById("screen-opening-explorer-play");
  if (selEl)  selEl.style.display  = "none";
  if (playEl) playEl.style.display = "grid";

  const nomEl = document.getElementById("expl-nom");
  if (nomEl) nomEl.textContent = data.opening_name || "";

  const coupEl = document.getElementById("expl-coup-courant");
  if (coupEl) {
    coupEl.textContent = data.move_index > 0
      ? t("opening_explorer.coup_n", { n: data.move_index, san: data.move_san || "" })
      : t("opening_explorer.position_initiale");
  }

  _explFlipped = data.camp === "black";
  const topEl    = document.getElementById("expl-player-top");
  const bottomEl = document.getElementById("expl-player-bottom");
  if (topEl)    topEl.textContent    = _explFlipped ? t("config.blancs") : t("config.noirs");
  if (bottomEl) bottomEl.textContent = _explFlipped ? t("config.noirs")  : t("config.blancs");

  const [from, to] = uciToCoords(data.last_move_uci);
  explRenderBoard(data.fen, from, to);
  explRenderMovesTable(data);
  explClearArrows();

  _explAtStart   = !!data.at_start;
  _explEndOfLine = !!data.end_of_line;
  const prevBtn = document.getElementById("expl-btn-prev");
  const nextBtn = document.getElementById("expl-btn-next");
  if (prevBtn) prevBtn.disabled = _explAtStart;
  if (nextBtn) nextBtn.disabled = _explEndOfLine;

  explUpdateChatAvailability();
});

// Échiquier Opening Explorer — lecture seule, coups joués par les deux sources.
// Orientation selon _explFlipped (camp_suggere === "black" → Noirs en bas).
function explBuildBoard() {
  const board = document.getElementById("expl-board");
  if (!board) return;
  if (board.children.length && _explFlippedBuilt === _explFlipped) return;
  _explFlippedBuilt = _explFlipped;
  board.innerHTML = "";
  const rankCoord = document.getElementById("expl-coord-rank");
  if (rankCoord) {
    rankCoord.innerHTML = "";
    const ranks = _explFlipped ? [0,1,2,3,4,5,6,7] : [7,6,5,4,3,2,1,0];
    ranks.forEach(r => { const s = document.createElement("span"); s.textContent = r + 1; rankCoord.appendChild(s); });
  }
  const fileCoord = document.getElementById("expl-coord-file");
  if (fileCoord) {
    fileCoord.innerHTML = "";
    const files = _explFlipped ? "hgfedcba".split("") : "abcdefgh".split("");
    files.forEach(f => { const s = document.createElement("span"); s.textContent = f; fileCoord.appendChild(s); });
  }
  const rankOrder = _explFlipped ? [0,1,2,3,4,5,6,7] : [7,6,5,4,3,2,1,0];
  const fileOrder = _explFlipped ? [7,6,5,4,3,2,1,0] : [0,1,2,3,4,5,6,7];
  for (const rank of rankOrder) {
    for (const file of fileOrder) {
      const sq = document.createElement("div");
      sq.className = `square ${(rank + file) % 2 === 1 ? "light" : "dark"}`;
      sq.id = `expl-sq-${file}-${rank}`;
      board.appendChild(sq);
    }
  }
}

function explRenderBoard(fen, from, to) {
  explBuildBoard();
  const grid = fenToBoard(fen);
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const id = `${file}-${rank}`;
      const sq = document.getElementById(`expl-sq-${id}`);
      if (!sq) continue;
      const piece = grid[id];
      sq.innerHTML = piece ? (PIECES[piece] || esc(piece)) : "";
      sq.className = `square ${(rank + file) % 2 === 1 ? "light" : "dark"}`;
      if (from && id === from) sq.classList.add("last-move-from");
      if (to   && id === to)   sq.classList.add("last-move-to");
    }
  }
}

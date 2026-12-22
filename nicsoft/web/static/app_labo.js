/**
 * AlChess — écran Laboratoire (position libre, analyse Stockfish/Maia/Rodent,
 * journal d'événements, export PGN)
 *
 * Extrait de app.js (issue #472, étape 7 du découpage #457/#459/#462/#463/
 * #465/#468/#469). Chargé après app_parametres.js dans index.html (déclare
 * const socket = io()). Les gestionnaires socket partagés qui touchent aussi
 * le Labo ("app_state", "move", "position_ok", "position_error",
 * "stockfish_status", "maia_status", "rodent_status", "game_folders"),
 * _refreshDynamicLabels, rodentCardClick, basketLoadToLabo, le dispatcher
 * data-action, renderBoardWithErrors, _populateGameFolders, le code de pause
 * Péda/HH, playBeep, l'échiquier cliquable du mode virtuel (_virt…) et
 * _lichessHasToken restent dans app.js : partagés par toute l'application
 * (voir docs/contexte/architecture.md).
 */

function laboRenderBoardWithErrors(expectedFen, physicalFen) {
  laboRenderBoard(expectedFen, null, null);
  if (!physicalFen || physicalFen === expectedFen) return;
  const expected = fenToBoard(expectedFen);
  const physical = fenToBoard(physicalFen);
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const id = `${file}-${rank}`;
      const sq = document.getElementById(`labo-sq-${id}`);
      if (!sq) continue;
      if ((expected[id] || null) !== (physical[id] || null)) {
        sq.classList.add("sq-error");
        if (!expected[id]) sq.innerHTML = "";
      }
    }
  }
}

let _laboCopyMode = false; // true pendant la copie source virtuelle → plateau

// ── Labo config ───────────────────────────────────────────────────────────────

let _laboEngine  = "stockfish";
let _laboColor   = "white";
let _laboPgnFens  = [];
let _laboPgnMoves = [];
let _laboPgnIdx   = 0;
let _laboPgnInfoData   = null;  // {white, black, n} — pour re-rendre au changement de langue
let _lastLaboTurnState = null;  // {type:"key",key,vars,color} | {type:"msg",data,color}
let _lastLaboLastMove  = null;  // {data, color} — dernier labo_info pour labo-last-move
let _laboVirtualFen = ""; // FEN de la position virtuelle courante
let _laboVirtSyncTimer = null; // debounce sync backend PGN→virtuel

// Délai maximum de l'écran « Connexion à l'échiquier… » du laboratoire
// (issue #402) — au-delà, remplace le chargement sans fin par un message
// d'erreur avec moyen de réessayer ou de revenir au menu. Valeur choisie
// large par rapport au temps de connexion USB réel (quelques centaines de
// ms à 1-2s), pour ne jamais se déclencher en fonctionnement normal.
const LABO_CONNECTING_TIMEOUT_MS = 10000;
let _laboLoadingTimer = null;

function _laboLoadingShow() {
  _laboLoadingHideError();
  const loadingEl = document.getElementById("labo-loading");
  if (loadingEl) loadingEl.style.display = "flex";
  if (_laboLoadingTimer) clearTimeout(_laboLoadingTimer);
  _laboLoadingTimer = setTimeout(_laboLoadingTimeout, LABO_CONNECTING_TIMEOUT_MS);
}

function _laboLoadingClear() {
  if (_laboLoadingTimer) {
    clearTimeout(_laboLoadingTimer);
    _laboLoadingTimer = null;
  }
  const loadingEl = document.getElementById("labo-loading");
  if (loadingEl) loadingEl.style.display = "none";
}

function _laboLoadingHideError() {
  const errEl = document.getElementById("labo-loading-error");
  const spinEl = document.getElementById("labo-loading-spinner-wrap");
  if (errEl) errEl.style.display = "none";
  if (spinEl) spinEl.style.display = "flex";
}

function _laboLoadingTimeout() {
  _laboLoadingTimer = null;
  const screen = document.getElementById("screen-labo");
  if (!screen || screen.style.display === "none") return; // écran déjà quitté — rien à faire
  const loadingEl = document.getElementById("labo-loading");
  if (!loadingEl || loadingEl.style.display === "none") return; // déjà connecté
  const errEl = document.getElementById("labo-loading-error");
  const spinEl = document.getElementById("labo-loading-spinner-wrap");
  if (spinEl) spinEl.style.display = "none";
  if (errEl) errEl.style.display = "flex";
}

function laboSelectEngine(e) {
  if (e === "stockfish" && !_stockfishAvailable) {
    afficherToast(t("engine.stockfish.unavailable"), "warning");
    return;
  }
  if (e === "maia" && !_maiaAvailable) {
    afficherToast(t("engine.maia.unavailable"), "warning");
    return;
  }
  if (e === "rodent" && !_rodentAvailable) {
    afficherToast(t("engine.rodent.unavailable"), "warning");
    return;
  }
  _laboEngine = e;
  ["sf","maia","rodent"].forEach(x => {
    document.getElementById(`labo-eng-${x}`)?.classList.toggle("selected", x === (e==="stockfish"?"sf":e));
  });
  document.getElementById("labo-cfg-sf").style.display     = e === "stockfish" ? "" : "none";
  document.getElementById("labo-cfg-maia").style.display   = e === "maia"      ? "" : "none";
  document.getElementById("labo-cfg-rodent").style.display = e === "rodent"    ? "" : "none";
  laboPushConfig();
}



function laboAdjElo(delta) {
  const input = document.getElementById("labo-elo");
  let val = Math.max(1320, Math.min(3190, parseInt(input.value) + delta));
  input.value = val;
  document.getElementById("labo-elo-label").textContent = `~${val} Elo`;
  laboPushConfig();
}
function laboClampElo() {
  const input = document.getElementById("labo-elo");
  let val = parseInt(input.value);
  if (!isNaN(val)) { val = Math.max(1320, Math.min(3190, val)); input.value = val; laboPushConfig(); }
}
function laboAdjRodentElo(delta) {
  const input = document.getElementById("labo-rodent-elo");
  let val = Math.max(800, Math.min(2800, parseInt(input.value) + delta));
  input.value = val;
  document.getElementById("labo-rodent-elo-label").textContent = `${val} Elo`;
  laboPushConfig();
}
function laboClampRodentElo() {
  const input = document.getElementById("labo-rodent-elo");
  let val = parseInt(input.value);
  if (!isNaN(val)) { val = Math.max(800, Math.min(2800, val)); input.value = val; laboPushConfig(); }
}

function laboPushConfig() {
  sendAction({
    type:        "labo_set_config",
    engine_type: _laboEngine,
    human_color: _laboCamp,
    engine_elo:  parseInt(document.getElementById("labo-elo")?.value) || 1500,
    maia_elo:    parseInt(document.getElementById("labo-maia-elo")?.value) || 1500,
    rodent_elo:  parseInt(document.getElementById("labo-rodent-elo")?.value) || 1200,
    rodent_personality: document.getElementById("labo-rodent-personality")?.value || "Tal",
    analyse:     document.getElementById("labo-analyse-chk")?.checked !== false,
  });
  // Mettre à jour le label moteur
  const label = _laboEngine === "maia" ? `Maia ${document.getElementById("labo-maia-elo")?.value||1500}`
              : _laboEngine === "rodent" ? `Rodent ${document.getElementById("labo-rodent-elo")?.value||1200}`
              : `Stockfish ~${document.getElementById("labo-elo")?.value||1500}elo`;
  const el = document.getElementById("labo-engine-label");
  if (el) el.textContent = label;
}

// PGN import et navigation
function laboLoadPgn(event) {
  const file = event.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = (e) => laboLoadPgnText(e.target.result, file.name);
  reader.readAsText(file);
}

function laboLoadPgnText(pgnText, label) {
  try {
    const chess = new Chess();
    if (!chess.load_pgn(pgnText)) { afficherToast(t("error.pgn_invalide"), "warning"); return; }
    const history = chess.history({ verbose: true });
    const white   = _localPlayerName(chess.header().White, "config.blancs");
    const black   = _localPlayerName(chess.header().Black, "config.noirs");
    const chess2  = new Chess();
    _laboPgnFens  = [chess2.fen()];
    _laboPgnMoves = [];
    for (const m of history) {
      chess2.move(m);
      _laboPgnFens.push(chess2.fen());
      _laboPgnMoves.push(m.san);
    }
    _laboPgnIdx = _laboPgnFens.length - 1;
    _laboVirtualFen = _laboPgnFens[_laboPgnIdx];
    laboShowVirtualFen();
    const nav = document.getElementById("labo-pgn-nav");
    if (nav) nav.style.display = "flex";
    _laboPgnInfoData = {white, black, n: history.length};
    const info = document.getElementById("labo-pgn-info");
    if (info) info.textContent = t("labo.pgn_info", {white, black, n: history.length});
    const copyBtn = document.getElementById("labo-btn-copy");
    if (copyBtn) {
      copyBtn.style.display = "block";
      copyBtn.textContent = _virtualMode ? t("labo.btn.jouer_position") : t("labo.btn.copier_virtuel");
    }
    _laboRenderPgnHistory();
    laboJournalAdd("config", `📂 PGN : ${label || (white + " vs " + black)} (${t("common.n_coups", {n: history.length})})`);
    afficherToast(t("toast.pgn_charge"), "success");
  } catch(err) { afficherToast(t("toast.erreur_pgn", {msg: err.message}), "warning"); }
}

function _laboRenderPgnHistory() {
  const hist = document.getElementById("labo-historique");
  if (!hist || !_laboPgnMoves.length) return;
  const whites = _laboPgnMoves.filter((_, i) => i % 2 === 0);
  const blacks = _laboPgnMoves.filter((_, i) => i % 2 === 1);
  const total  = Math.max(whites.length, blacks.length);
  let html = '<table style="width:100%;border-collapse:collapse;font-size:0.8rem;">';
  html += '<tr><th style="color:#556;width:20px;text-align:right;padding-right:4px;"></th>';
  html += `<th style="color:#aaa;text-align:left;padding:2px 3px;">${t("config.blancs")}</th>`;
  html += `<th style="color:#aaa;text-align:left;padding:2px 3px;">${t("config.noirs")}</th></tr>`;
  for (let i = 0; i < total; i++) {
    const wIdx = i * 2;
    const bIdx = i * 2 + 1;
    const active = _laboPgnIdx - 1;
    const cwW = active === wIdx ? "color:#e94560;font-weight:bold;" : "color:#ccc;";
    const cwB = active === bIdx ? "color:#e94560;font-weight:bold;" : "color:#888;";
    html += `<tr><td style="color:#444;text-align:right;padding-right:4px;font-size:0.72rem;">${i+1}.</td>`;
    html += whites[i] ? `<td style="padding:1px 3px;cursor:pointer;${cwW}" onclick="laboPgnGoTo(${wIdx+1})">${esc(whites[i])}</td>` : "<td></td>";
    html += blacks[i] ? `<td style="padding:1px 3px;cursor:pointer;${cwB}" onclick="laboPgnGoTo(${bIdx+1})">${esc(blacks[i])}</td>` : "<td></td>";
    html += "</tr>";
  }
  html += "</table>";
  hist.innerHTML = html;
  hist.scrollTop = hist.scrollHeight;
}

function laboPgnGoTo(idx) {
  if (idx < 0 || idx >= _laboPgnFens.length) return;
  _laboPgnIdx = idx;
  _laboVirtualFen = _laboPgnFens[_laboPgnIdx];
  laboShowVirtualFen();
  _laboRenderPgnHistory();
  _laboRenderPgnLeft();
}

function laboPgnPrev() {
  if (_laboPgnIdx > 0) {
    _laboPgnIdx--;
    _laboVirtualFen = _laboPgnFens[_laboPgnIdx];
    laboShowVirtualFen();
    _laboRenderPgnHistory();
  }
}
function laboPgnNext() {
  if (_laboPgnIdx < _laboPgnFens.length - 1) {
    _laboPgnIdx++;
    _laboVirtualFen = _laboPgnFens[_laboPgnIdx];
    laboShowVirtualFen();
    _laboRenderPgnHistory();
  }
}

function laboShowVirtualFen() {
  // Afficher la position virtuelle sur l'échiquier labo (strip le tour/roque si FEN complet)
  laboRenderBoard(_laboVirtualFen.split(" ")[0], null, null);
  if (_virtualMode && _laboVirtualFen) {
    _virtSyncChess(_laboVirtualFen);
    // Sync le backend avec debounce (navigation rapide PGN)
    if (_laboVirtSyncTimer) clearTimeout(_laboVirtSyncTimer);
    const fenToSync = _laboVirtualFen;
    _laboVirtSyncTimer = setTimeout(() => {
      sendAction({ type: "labo_copy_to_board", fen: fenToSync });
    }, 300);
  }
  const sanEl = document.getElementById("labo-pgn-san");
  if (sanEl) {
    sanEl.textContent = _laboPgnIdx > 0 ? (_laboPgnMoves[_laboPgnIdx - 1] || "") : t("common.position_initiale");
  }
}

function laboCopyToBoard() {
  if (!_laboVirtualFen) return;
  if (!_virtualMode) _laboCopyMode = true;
  sendAction({ type: "labo_copy_to_board", fen: _laboVirtualFen });
  laboJournalAdd("config", _virtualMode ? t("labo.btn.jouer_position") : t("labo.btn.copier_virtuel"));
}

function laboReset() {
  sendAction({ type: "labo_copy_to_board", fen: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1" });
  laboJournalAdd("config", t("labo.btn.reinit"));
}

function laboSyncPhysique() {
  sendAction({ type: "source_physique", turn: _laboTurn });
  laboJournalAdd("config", t("labo.btn.source_physique"));
}

// Mise à jour de l'échiquier labo depuis le plateau physique
socket.on("board_fen_update", (data) => {
  const screen = document.getElementById("screen-labo");
  if (!screen || screen.style.display === "none") return;
  _laboLoadingClear();
  if (_laboEnginePlacing) return; // plateau pas encore à jour — ignorer
  if (!_laboVirtualFen) {
    laboRenderBoard(data.fen, null, null);
  }
});

// ── Labo ─────────────────────────────────────────────────────────────────────

let _laboAutoOn  = false;

// ── Journal d'événements ─────────────────────────────────────────────────────

const _JOURNAL_MAX = 50;
const _COLORS = {
  coups:   "#1a2a3a",
  alertes: "#c65100",
  analyse: "#2e7d32",
  config:  "#2a5a8a",
};
let _journalFiltres = new Set(["coups", "alertes", "analyse", "config"]);

function laboJournalAdd(cat, msg) {
  const journal = document.getElementById("labo-journal");
  if (!journal) return;
  const now = new Date();
  const hms = now.toTimeString().slice(0, 8);
  const entry = document.createElement("div");
  entry.className = "jlog-entry";
  entry.dataset.cat = cat;
  entry.style.display = _journalFiltres.has(cat) ? "flex" : "none";
  entry.innerHTML = `<span class="jlog-time">${hms}</span><span class="jlog-msg" style="color:${_COLORS[cat] || "#aaa"};">${esc(msg)}</span>`;
  journal.insertBefore(entry, journal.firstChild);
  // Limiter à _JOURNAL_MAX entrées
  while (journal.children.length > _JOURNAL_MAX) {
    journal.removeChild(journal.lastChild);
  }
}

function laboJournalVider() {
  const j = document.getElementById("labo-journal");
  if (j) j.innerHTML = "";
}


function laboJournalToggleFilt(cat) {
  const btn = document.getElementById(`jfilt-${cat}`);
  if (_journalFiltres.has(cat)) {
    _journalFiltres.delete(cat);
    if (btn) btn.classList.remove("active");
  } else {
    _journalFiltres.add(cat);
    if (btn) btn.classList.add("active");
  }
  // Mettre à jour la visibilité
  const journal = document.getElementById("labo-journal");
  if (!journal) return;
  for (const entry of journal.children) {
    entry.style.display = _journalFiltres.has(entry.dataset.cat) ? "flex" : "none";
  }
}
let _laboCamp    = "white"; // camp humain courant

function laboToggleSection(id) {
  const sec   = document.getElementById(id);
  const arrow = document.getElementById(id + "-arrow");
  if (!sec) return;
  const open = sec.style.display !== "none";
  sec.style.display   = open ? "none" : "flex";
  if (arrow) arrow.textContent = open ? "▼" : "▲";
}

function laboUpdateEvalBar(cp, mate) {
  const barBlack = document.getElementById("labo-eval-black");
  const barWhite = document.getElementById("labo-eval-white");
  const scoreEl  = document.getElementById("labo-eval-score");
  if (!barBlack || !barWhite) return;

  let pctWhite = 50; // % pour les blancs
  let scoreText = "0.0";

  if (mate !== null && mate !== undefined) {
    pctWhite = mate > 0 ? 100 : 0;
    scoreText = mate > 0 ? `M${mate}` : `M${Math.abs(mate)}`;
  } else if (cp !== null && cp !== undefined) {
    // Convertir cp en pourcentage (sigmoid)
    const clamped = Math.max(-1000, Math.min(1000, cp));
    pctWhite = 50 + 50 * (2 / (1 + Math.exp(-0.004 * clamped)) - 1);
    const abs = Math.abs(cp / 100).toFixed(2);
    scoreText = cp >= 0 ? `+${abs}` : `-${abs}`;
  }

  const pctBlack = 100 - pctWhite;
  barBlack.style.height = `${pctBlack}%`;
  barWhite.style.height = `${pctWhite}%`;
  if (scoreEl) {
    scoreEl.textContent = scoreText;
    scoreEl.style.color = cp >= 0 ? "#e0e0e0" : "#aaa";
  }
}

let _laboTurn = "white"; // tour actuel pour sync_from_physical
let _laboTurnForced = false; // true si l'utilisateur a forcé manuellement

function _setLaboTurnEl(key, vars, color) {
  _lastLaboTurnState = {type: "key", key, vars: vars || {}, color};
  const el = document.getElementById("labo-turn-info");
  if (el) { el.textContent = t(key, vars || {}); el.style.color = color; }
}

function laboSetCamp(camp) {
  if (_laboCamp === camp) return;
  _laboCamp = camp;
  _laboUpdateCampBtn();
  sendAction({ type: "labo_set_config", human_color: camp });
  laboJournalAdd("config", `${t("labo.label.je_joue")} ${camp === "white" ? t("config.color.blancs") : t("config.color.noirs")}`);
}

function laboSetTurn(turn) {
  if (_laboTurn === turn && _laboTurnForced) return;
  _laboTurn = turn;
  _laboTurnForced = true;
  _laboUpdateTurnBtn();
  sendAction({ type: "labo_set_turn", turn: turn });
  laboJournalAdd("config", `${t("labo.label.tour")} : ${turn === "white" ? t("config.color.blancs") : t("config.color.noirs")}`);
}

function _laboUpdateTurnBtn() {
  const btnW = document.getElementById("labo-turn-white");
  const btnB = document.getElementById("labo-turn-black");
  if (!btnW || !btnB) return;
  if (_laboTurn === "white") {
    btnW.style.background = "#e94560"; btnW.style.color = "#fff";
    btnB.style.background = "#16213e"; btnB.style.color = "#1a2a3a";
  } else {
    btnW.style.background = "#16213e"; btnW.style.color = "#1a2a3a";
    btnB.style.background = "#4caf50"; btnB.style.color = "#fff";
  }
}

function _laboUpdateCampBtn() {
  const btnW = document.getElementById("labo-camp-white");
  const btnB = document.getElementById("labo-camp-black");
  if (!btnW || !btnB) return;
  if (_laboCamp === "white") {
    btnW.style.background = "#e94560"; btnW.style.color = "#fff";
    btnB.style.background = "#16213e"; btnB.style.color = "#1a2a3a";
  } else {
    btnW.style.background = "#16213e"; btnW.style.color = "#1a2a3a";
    btnB.style.background = "#4caf50"; btnB.style.color = "#fff";
  }
}

// Retournement manuel de l'échiquier du laboratoire (issue #400) — même
// mécanisme que retransFlip()/_rtFlipped (bascule + jeton de reconstruction
// _laboBoardFlippedBuilt) : pas de retournement automatique (camp libre,
// cf. docs/contexte/interface.md #399), l'orientation choisie est
// conservée pendant l'analyse et réinitialisée à chaque labo_init (nouvelle
// ouverture du laboratoire).
let _laboBoardFlipped = false;
let _laboBoardFlippedBuilt = null;

function laboBuildBoard() {
  const board = document.getElementById("labo-board");
  if (!board) return;
  if (board.children.length && _laboBoardFlippedBuilt === _laboBoardFlipped) return;
  _laboBoardFlippedBuilt = _laboBoardFlipped;
  const rankCoord = document.getElementById("labo-coord-rank");
  if (rankCoord) {
    rankCoord.innerHTML = "";
    const ranks = _laboBoardFlipped ? [0,1,2,3,4,5,6,7] : [7,6,5,4,3,2,1,0];
    ranks.forEach(r => {
      const s = document.createElement("span"); s.textContent = r + 1; rankCoord.appendChild(s);
    });
  }
  const fileCoord = document.getElementById("labo-coord-file");
  if (fileCoord) {
    fileCoord.innerHTML = "";
    const files = _laboBoardFlipped ? "hgfedcba".split("") : "abcdefgh".split("");
    files.forEach(f => {
      const s = document.createElement("span"); s.textContent = f; fileCoord.appendChild(s);
    });
  }
  board.innerHTML = "";
  const rankOrder = _laboBoardFlipped ? [0,1,2,3,4,5,6,7] : [7,6,5,4,3,2,1,0];
  const fileOrder = _laboBoardFlipped ? [7,6,5,4,3,2,1,0] : [0,1,2,3,4,5,6,7];
  for (const rank of rankOrder) {
    for (const file of fileOrder) {
      const sq = document.createElement("div");
      const isLight = (rank + file) % 2 === 1;
      sq.className = `square ${isLight ? "light" : "dark"}`;
      sq.id = `labo-sq-${file}-${rank}`;
      board.appendChild(sq);
    }
  }
}

function _laboUpdateFlipBtnTitle() {
  const btn = document.getElementById("labo-btn-flip");
  if (btn) btn.title = t(_laboBoardFlipped ? "game.flip_blancs" : "game.flip_noirs");
}

// Retourne juste l'échiquier affiché à l'écran (dessin) : les cases sont
// identifiées par coordonnée (labo-sq-{file}-{rank}), pas par position
// visuelle, donc les surbrillances déjà posées (dernier coup, meilleur
// coup) restent sur la bonne case une fois le plateau reconstruit — il
// suffit de capturer leur contenu avant reconstruction et de le replacer.
function laboFlipBoard() {
  const snapshot = {};
  for (let rank = 0; rank <= 7; rank++) {
    for (let file = 0; file <= 7; file++) {
      const id = `${file}-${rank}`;
      const sq = document.getElementById(`labo-sq-${id}`);
      if (sq) {
        snapshot[id] = {
          html: sq.innerHTML,
          lastFrom: sq.classList.contains("last-move-from"),
          lastTo: sq.classList.contains("last-move-to"),
          bestFrom: sq.classList.contains("highlight-best-from"),
          bestTo: sq.classList.contains("highlight-best-to"),
        };
      }
    }
  }
  _laboBoardFlipped = !_laboBoardFlipped;
  _laboBoardFlippedBuilt = null; // forcer la reconstruction
  laboBuildBoard();
  for (const id in snapshot) {
    const sq = document.getElementById(`labo-sq-${id}`);
    if (!sq) continue;
    const s = snapshot[id];
    sq.innerHTML = s.html;
    if (s.lastFrom) sq.classList.add("last-move-from");
    if (s.lastTo)   sq.classList.add("last-move-to");
    if (s.bestFrom) sq.classList.add("highlight-best-from");
    if (s.bestTo)   sq.classList.add("highlight-best-to");
  }
  const track = document.getElementById("labo-eval-bar-track");
  if (track) track.classList.toggle("labo-eval-bar-flipped", _laboBoardFlipped);
  _laboUpdateFlipBtnTitle();
}

function laboRenderBoard(fen, from, to) {
  laboBuildBoard();
  const grid = fenToBoard(fen);
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const id = `${file}-${rank}`;
      const sq = document.getElementById(`labo-sq-${id}`);
      if (!sq) continue;
      const piece = grid[id];
      sq.innerHTML = piece ? (PIECES[piece] || esc(piece)) : "";
      const isLight = (rank + file) % 2 === 1;
      sq.className = `square ${isLight ? "light" : "dark"}`;
      if (from && id === from) sq.classList.add("last-move-from");
      if (to   && id === to)   sq.classList.add("last-move-to");
    }
  }
}

function laboSetAuto(val) {
  if (_laboAutoOn === val) return;
  _laboAutoOn = val;
  // Mode virtuel : si une position PGN est affichée, la copier dans la session avant d'activer l'auto
  if (_virtualMode && val && _laboVirtualFen) {
    sendAction({ type: "labo_copy_to_board", fen: _laboVirtualFen });
    _laboVirtualFen = "";
    const copyBtn = document.getElementById("labo-btn-copy");
    if (copyBtn) copyBtn.style.display = "none";
    const nav = document.getElementById("labo-pgn-nav");
    if (nav) nav.style.display = "none";
  }
  sendAction({type: "engine_auto", value: _laboAutoOn});
  laboJournalAdd("config", val ? t("labo.auto.on") : t("labo.auto.off"));
}
function laboToggleAuto() { laboSetAuto(!_laboAutoOn); }

function _laboUpdateAutoBtn(auto) {
  _laboAutoOn = auto;
  const play = document.getElementById("labo-btn-auto-play");
  const stop = document.getElementById("labo-btn-auto-stop");
  if (!play || !stop) return;
  if (auto) {
    play.style.background = "#2e7d32"; play.style.color = "#fff";   // vert actif
    stop.style.background = "#2a2a2a"; stop.style.color = "#555";   // gris inactif
  } else {
    play.style.background = "#2a2a2a"; play.style.color = "#555";   // gris inactif
    stop.style.background = "#7b1a1a"; stop.style.color = "#fff";   // rouge actif
  }
}

socket.on("labo_init", (data) => {
  // L'échiquier (physique ou virtuel) est réellement prêt côté serveur —
  // annule le délai maximum de l'écran « Connexion à l'échiquier… »
  // (issue #402), même si aucun board_fen_update n'est encore arrivé.
  _laboLoadingClear();
  // Nouvelle ouverture du laboratoire : repartir de l'orientation normale
  // (pas de mémorisation du retournement manuel entre deux sessions, #400).
  _laboBoardFlipped = false;
  _laboBoardFlippedBuilt = null;
  const track = document.getElementById("labo-eval-bar-track");
  if (track) track.classList.remove("labo-eval-bar-flipped");
  laboBuildBoard();
  _laboUpdateFlipBtnTitle();
  _laboCamp = data.human_color || "white";
  _laboUpdateCampBtn();
  const sub   = document.getElementById("labo-game-subtitle");
  const engEl = document.getElementById("labo-engine-label");
  if (sub)   sub.textContent = t("labo.subtitle", {engine: data.engine_label});
  if (engEl) engEl.textContent = data.engine_label || "";
  const engInfoEl = document.getElementById("labo-engine-info");
  if (engInfoEl) engInfoEl.textContent = data.engine_label || "";
  _laboUpdateAutoBtn(false);
  const fb = document.getElementById("labo-feedback");
  if (fb) fb.style.display = "none";
  const evalEl = document.getElementById("labo-eval");
  if (evalEl) evalEl.textContent = "";
  // Journal
  laboJournalAdd("config", `⚙ ${data.engine_label} — ${t("labo.label.je_joue")} ${data.human_color === "white" ? t("config.color.blancs") : t("config.color.noirs")}`);
});

socket.on("labo_position", (data) => {
  laboRenderBoard(data.fen, data.from, data.to);
  const turnEl = document.getElementById("labo-turn-info");
  const turnIsWhite = data.turn === "white";
  // Effacer le message d'échec si plus en échec
  const lastEl0 = document.getElementById("labo-last-move");
  if (lastEl0 && !data.in_check && _lastLaboLastMove?.data?.type === "check") {
    lastEl0.textContent = "";
    _lastLaboLastMove = null;
  }
  if (data.in_check) {
    _setLaboTurnEl("labo.echec", {}, "#ff9800");
  } else if (data.engine_turn && data.auto) {
    _setLaboTurnEl("labo.tour_moteur", {}, "#2a3a4a");
  } else if (data.engine_turn && !data.auto) {
    _setLaboTurnEl("labo.tour_moteur_auto_off", {}, "#556");
  } else {
    _setLaboTurnEl("common.a_votre_tour", {}, "#1a2a3a");
  }
  // Mettre à jour le toggle Tour pour refléter le tour courant
  // Un coup joué (from+to présents) prime sur le forçage manuel
  if (data.from !== null && data.to !== null) {
    _laboTurnForced = false;
  }
  if (!_laboTurnForced) {
    _laboTurn = data.turn;
    _laboUpdateTurnBtn();
  }
  const btnUndo = document.getElementById("labo-btn-undo");
  if (btnUndo) {
    btnUndo.disabled = !data.can_undo;
    btnUndo.style.opacity = data.can_undo ? "1" : "0.4";
  }
  const btnExport = document.getElementById("labo-btn-export-pgn");
  if (btnExport) {
    btnExport.disabled = !data.can_export;
    btnExport.style.opacity = data.can_export ? "1" : "0.4";
  }
  _laboUpdateAutoBtn(data.auto);
  // Source physique toujours disponible
  const btnSrcPhys = document.getElementById("labo-btn-source-physique");
  if (btnSrcPhys) btnSrcPhys.style.display = _virtualMode ? "none" : "block";
  // Mode virtuel : synchroniser chess.js et activer les clics
  if (_virtualMode) {
    const fullFen = data.full_fen || (data.fen + " " + (data.turn === "white" ? "w" : "b") + " - - 0 1");
    try { _chessInstance = new Chess(); _chessInstance.load(fullFen); } catch(e) { _chessInstance = null; }
    if (!data.engine_turn || !data.auto) { _virtActivateLaboBoard(); } else { _virtDeactivateLaboBoard(); }
  }
});

socket.on("labo_best_move", (data) => {
  laboUpdateEvalBar(data.cp, data.mate);
  const lastEl = document.getElementById("labo-last-move");
  let txt = `💡 ${data.san}`;
  if (lastEl) {
    if (data.cp !== null && data.cp !== undefined) {
      const sign = data.cp > 0 ? "+" : "";
      txt += ` (${sign}${(data.cp/100).toFixed(2)})`;
    } else if (data.mate) {
      txt += ` (M${Math.abs(data.mate)})`;
    }
    lastEl.textContent = txt;
    lastEl.style.color = "#4caf50";
  }
  laboJournalAdd("analyse", txt);
  // Flèches sur échiquier
  if (data.uci && data.uci.length >= 4) {
    const [bFrom, bTo] = uciToCoords(data.uci);
    const sqF = document.getElementById(`labo-sq-${bFrom}`);
    const sqT = document.getElementById(`labo-sq-${bTo}`);
    if (sqF) sqF.classList.add("highlight-best-from");
    if (sqT) sqT.classList.add("highlight-best-to");
    setTimeout(() => {
      if (sqF) sqF.classList.remove("highlight-best-from");
      if (sqT) sqT.classList.remove("highlight-best-to");
    }, 5000);
  }
});

let _laboEnginePlacing = false; // true pendant l'attente de placement de la pièce moteur

socket.on("labo_engine_played", (data) => {
  _laboEnginePlacing = true; // bloquer board_fen_update jusqu'à placement confirmé
  const lastEl = document.getElementById("labo-last-move");
  if (lastEl) {
    lastEl.textContent = `♟ ${data.engine} : ${data.san}`;
    lastEl.style.color = "#3a5a7a";
  }
  _setLaboTurnEl("labo.placer_coup", {engine: data.engine}, "#ff9800");
  laboJournalAdd("coups", `♟ ${data.engine} : ${data.san}`);
  if (_virtualMode) _virtDeactivateLaboBoard();
});

socket.on("labo_free_position", (data) => {
  laboRenderBoard(data.fen, null, null);
});


socket.on("labo_placement_cancelled", () => {
  _laboEnginePlacing = false; // placement annulé → réactiver board_fen_update
  const lastEl = document.getElementById("labo-last-move");
  if (lastEl) { lastEl.textContent = ""; }
  _lastLaboLastMove = null;
  _setLaboTurnEl("labo.auto_desactive", {}, "#556");
});

socket.on("labo_auto", (data) => {
  _laboUpdateAutoBtn(data.auto);
});

socket.on("labo_feedback", (data) => {
  const msg = `${data.label} — ${data.san} (${data.delta_cp}cp)`;
  laboJournalAdd("alertes", msg);
  // Aussi dans last-move brièvement
  const lastEl = document.getElementById("labo-last-move");
  if (lastEl) {
    const colors = { imprecision: "#e65100", erreur: "#b71c1c", blunder: "#e94560" };
    lastEl.textContent = msg;
    lastEl.style.color = colors[data.qualite] || "#e94560";
    setTimeout(() => { if (lastEl.textContent === msg) lastEl.textContent = ""; }, 5000);
  }
});

socket.on("labo_analyse", (data) => {
  laboUpdateEvalBar(data.cp, data.mate);
  const lastEl = document.getElementById("labo-last-move");
  if (data.best_san && lastEl) {
    lastEl.textContent = `🔍 ${data.best_san}`;
    lastEl.style.color = "#4caf50";
  }
  if (data.best_move && data.best_move.length >= 4) {
    const [bFrom, bTo] = uciToCoords(data.best_move);
    const sqFrom = document.getElementById(`labo-sq-${bFrom}`);
    const sqTo   = document.getElementById(`labo-sq-${bTo}`);
    if (sqFrom) sqFrom.classList.add("highlight-best-from");
    if (sqTo)   sqTo.classList.add("highlight-best-to");
    setTimeout(() => {
      if (sqFrom) sqFrom.classList.remove("highlight-best-from");
      if (sqTo)   sqTo.classList.remove("highlight-best-to");
    }, 5000);
  }
});

socket.on("labo_info", (data) => {
  const lastEl = document.getElementById("labo-last-move");
  const color = data.type === "sync" ? "#4caf50" : "#e94560";
  const laboMsg = _i18nMsg(data);
  _lastLaboLastMove = {data, color};
  if (lastEl) { lastEl.textContent = laboMsg; lastEl.style.color = color; }
  if (data.type !== "sync") {
    _lastLaboTurnState = {type: "msg", data, color: "#e94560"};
    const turnEl = document.getElementById("labo-turn-info");
    if (turnEl) { turnEl.textContent = laboMsg; turnEl.style.color = "#e94560"; }
  }
  const cat = ["sync","config"].includes(data.type) ? "config" : "alertes";
  laboJournalAdd(cat, laboMsg);
  afficherToast(laboMsg, data.type === "sync" ? "success" : "info");
});

socket.on("labo_copy_start", (data) => {
  if (data.target_fen) {
    laboRenderBoard(data.target_fen, null, null);
    _setLaboTurnEl("labo.reproduire_position", {}, "#ff9800");
    // Effacer le message précédent (ex: "Synchronisé")
    const lastEl = document.getElementById("labo-last-move");
    if (lastEl) { lastEl.textContent = ""; }
    _lastLaboLastMove = null;
  }
});



// Aussi gérer les moves du labo via socket.on("move") existant
// → déjà géré car labo_position met à jour l'échiquier

// ── Export PGN du laboratoire (issue #401, point 3) ──────────────────────────
// Le serveur construit le PGN (SetUp/FEN + numérotation gérés par
// chess.pgn.Game.setup(), voir LaboSession.export_pgn/pgn_manager.py) ;
// ce module ne fait qu'afficher l'aperçu et proposer copier/classeur/
// télécharger — même mécanisme "Ajouter au classeur" que basketAdd().

let _laboExportPgn = "";

function laboOpenExport() {
  const titleEl = document.getElementById("labo-export-title");
  if (titleEl) titleEl.value = `${t("labo.export.titre_defaut")} ${new Date().toISOString().slice(0, 10)}`;
  const resultEl = document.getElementById("labo-export-result");
  if (resultEl) resultEl.value = "*";
  const preview = document.getElementById("labo-export-preview");
  if (preview) preview.value = "";
  document.getElementById("labo-export-overlay")?.classList.add("open");
  _laboRequestExportPreview();
}

function _laboRequestExportPreview() {
  const title  = document.getElementById("labo-export-title")?.value || "";
  const result = document.getElementById("labo-export-result")?.value || "*";
  sendAction({ type: "labo_export_pgn", title, result });
}

function laboExportCopy() {
  if (!_laboExportPgn) return;
  const onOk   = () => afficherToast(t("toast.copie"), "success");
  const onFail = () => afficherToast(t("position_editor.err_copie"), "warning");
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(_laboExportPgn).then(onOk, () => _copyFenFallback(_laboExportPgn, onOk, onFail));
  } else {
    _copyFenFallback(_laboExportPgn, onOk, onFail);
  }
}

function laboExportBasket() {
  if (!_laboExportPgn) return;
  _basketSource = "Labo";
  socket.emit("basket_add", { label: _basketLabel(), pgn: _laboExportPgn });
}

function laboExportDownload() {
  if (!_laboExportPgn) return;
  const blob = new Blob([_laboExportPgn], { type: "text/plain" });
  const url  = URL.createObjectURL(blob);
  const a    = document.createElement("a");
  a.href     = url;
  a.download = "labo_export.pgn";
  a.click();
  URL.revokeObjectURL(url);
}

socket.on("labo_export_pgn_result", (data) => {
  if (!data || !data.ok) return;
  _laboExportPgn = data.pgn || "";
  const preview = document.getElementById("labo-export-preview");
  if (preview) preview.value = _laboExportPgn;
});

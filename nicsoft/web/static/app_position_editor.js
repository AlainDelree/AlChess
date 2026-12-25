/**
 * AlChess — éditeur de position (échiquier virtuel, composant partagé)
 *
 * Extrait de app.js (issue #468, étape 5 du découpage #457/#459/#462/#463/#465).
 * Ouvert par peOpen(onApply) depuis le laboratoire (dispatcher data-action,
 * app.js) et depuis la retranscription (app_retranscription.js) — ces appels
 * ne se font qu'à l'exécution, jamais au chargement.
 * Chargé après app_opening_explorer.js dans index.html. `socket` est déclaré
 * dans app.js, connecté à DOMContentLoaded.
 */

// ── Éditeur de position (échiquier virtuel, issue #401) ─────────────────────
// Composant partagé, ouvert via peOpen(onApply) depuis le laboratoire
// (panneau "Position virtuelle") et depuis la retranscription (choix de la
// position de départ). onApply(fen) n'est appelé qu'après validation serveur
// réussie (nicsoft/engine/position_editor.py::validate_position, même
// source de vérité que la route socket "validate_position") — jamais
// d'application d'une position invalide.

// Dupliqué de nicsoft/engine/position_editor.py::FINALE_PRESETS — tenu
// synchronisé par nicsoft/tests/test_issue401_position_editor.py (compare
// les deux côtés caractère pour caractère).
const PE_PRESETS = {
  dame_roi_vs_dame: "4k3/8/8/3q4/8/8/3Q4/4K3 w - - 0 1",
  roi_tour_vs_roi:  "4k3/8/8/8/8/8/8/3RK3 w - - 0 1",
  roi_pion_vs_roi:  "4k3/8/8/8/4P3/8/8/4K3 w - - 0 1",
};

let _peOnApply = null;
let _peGrid     = {};   // "file-rank" (0-indexé) -> lettre de pièce FEN
let _peTool     = null; // lettre de pièce sélectionnée, "" = effacer, null = aucun outil
let _peTurn     = "w";
let _peCastling = "-";
let _peEp       = "-";
let _peHalfmove = "0";
let _peFullmove = "1";

function _peBuildPalette() {
  const palette = document.getElementById("pe-palette");
  if (!palette || palette.children.length) return;
  "KQRBNPkqrbnp".split("").forEach(p => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.dataset.piece = p;
    btn.innerHTML = PIECES[p] || p;
    btn.onclick = () => peSetTool(p);
    palette.appendChild(btn);
  });
}

function _peBuildBoard() {
  const board = document.getElementById("pe-board");
  if (!board || board.children.length) return;
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const sq = document.createElement("div");
      sq.id = `pe-sq-${file}-${rank}`;
      sq.className = `square ${(rank + file) % 2 === 1 ? "light" : "dark"}`;
      sq.onclick = () => peClickSquare(file, rank);
      board.appendChild(sq);
    }
  }
}

function _peFenPlacement() {
  const rows = [];
  for (let rank = 7; rank >= 0; rank--) {
    let row = "", empty = 0;
    for (let file = 0; file < 8; file++) {
      const p = _peGrid[`${file}-${rank}`];
      if (p) { if (empty) { row += empty; empty = 0; } row += p; }
      else empty++;
    }
    if (empty) row += empty;
    rows.push(row);
  }
  return rows.join("/");
}

function _peFullFen() {
  return `${_peFenPlacement()} ${_peTurn} ${_peCastling} ${_peEp} ${_peHalfmove} ${_peFullmove}`;
}

function _peShowError(msg) {
  const el = document.getElementById("pe-error");
  if (el) { el.textContent = msg; el.style.display = "block"; }
}
function _peHideError() {
  const el = document.getElementById("pe-error");
  if (el) el.style.display = "none";
}

function _peUpdateTurnBtns() {
  document.getElementById("pe-turn-white")?.classList.toggle("selected", _peTurn === "w");
  document.getElementById("pe-turn-black")?.classList.toggle("selected", _peTurn === "b");
}

function peUpdateFenDisplay() {
  const el = document.getElementById("pe-fen-display");
  if (el) el.value = _peFullFen();
}

function _peRenderBoard() {
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const key = `${file}-${rank}`;
      const sq = document.getElementById(`pe-sq-${key}`);
      if (!sq) continue;
      const piece = _peGrid[key];
      sq.innerHTML = piece ? (PIECES[piece] || "") : "";
    }
  }
  document.querySelectorAll("#pe-palette button").forEach(b => b.classList.toggle("selected", b.dataset.piece === _peTool));
  document.getElementById("pe-tool-erase")?.classList.toggle("selected", _peTool === "");
  _peUpdateTurnBtns();
  peUpdateFenDisplay();
}

function peClickSquare(file, rank) {
  if (_peTool === null) return;
  const key = `${file}-${rank}`;
  if (_peTool === "") {
    delete _peGrid[key];
  } else {
    // Issue #512, point 14 : un seul roi par camp — en placer un second le
    // déplace au lieu de le dupliquer (la validation finale, absence de
    // roi, reste côté serveur, inchangée).
    if (_peTool === "K" || _peTool === "k") {
      for (const k in _peGrid) {
        if (_peGrid[k] === _peTool) delete _peGrid[k];
      }
    }
    _peGrid[key] = _peTool;
  }
  _peRenderBoard();
}

function peSetTool(piece) {
  _peTool = piece;
  _peRenderBoard();
}

function peSetTurn(turn) {
  _peTurn = turn === "b" ? "b" : "w";
  _peRenderBoard();
}

function peClear() {
  _peGrid = {};
  _peCastling = "-"; _peEp = "-"; _peHalfmove = "0"; _peFullmove = "1";
  _peHideError();
  _peRenderBoard();
}

function peReset() {
  _peGrid = fenToBoard("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR");
  _peTurn = "w"; _peCastling = "KQkq"; _peEp = "-"; _peHalfmove = "0"; _peFullmove = "1";
  _peHideError();
  _peRenderBoard();
}

// Droits de roque compatibles avec la position (roi + tour non déplacés) —
// filtrés depuis un FEN collé ; l'éditeur lui-même ne pose jamais de droit
// de roque par clic (défaut "aucun", issue #401).
function _peLegalCastling(placement, requested) {
  if (!requested || requested === "-") return "-";
  const grid = fenToBoard(placement);
  let out = "";
  const wk = grid["4-0"] === "K", bk = grid["4-7"] === "k";
  if (requested.includes("K") && wk && grid["7-0"] === "R") out += "K";
  if (requested.includes("Q") && wk && grid["0-0"] === "R") out += "Q";
  if (requested.includes("k") && bk && grid["7-7"] === "r") out += "k";
  if (requested.includes("q") && bk && grid["0-7"] === "r") out += "q";
  return out || "-";
}

function _peLoadFullFen(fen) {
  const parts = fen.trim().split(/\s+/);
  _peGrid     = fenToBoard(parts[0]);
  _peTurn     = parts[1] === "b" ? "b" : "w";
  _peCastling = _peLegalCastling(parts[0], parts[2] || "-");
  _peEp       = parts[3] || "-";
  _peHalfmove = parts[4] || "0";
  _peFullmove = parts[5] || "1";
  _peHideError();
  _peRenderBoard();
}

function peLoadPreset(key) {
  const fen = PE_PRESETS[key];
  if (fen) _peLoadFullFen(fen);
}

function peApplyPastedFen(raw) {
  const fen = (raw || "").trim();
  if (!fen) return;
  const check = new Chess();
  if (!check.load(fen)) {
    _peShowError(t("position_editor.err_fen_invalide"));
    return;
  }
  _peLoadFullFen(fen);
}

function peCopyFen() {
  const el = document.getElementById("pe-fen-display");
  if (!el || !el.value) return;
  const fen = el.value;
  const onOk   = () => afficherToast(t("toast.copie"), "success");
  const onFail = () => afficherToast(t("position_editor.err_copie"), "warning");
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(fen).then(onOk, () => _copyFenFallback(fen, onOk, onFail));
  } else {
    _copyFenFallback(fen, onOk, onFail);
  }
}

// `initialFen` (issue #505, point 3) : position de départ de l'éditeur à
// l'ouverture — absent/null (TOUS les appels d'avant cette issue : labo,
// retranscription) : comportement inchangé, position initiale classique
// (peReset()). Fourni (écran « Nouvelle position », « Modifier la
// position ») : l'éditeur repart de cette position exacte plutôt que de la
// position initiale — fen déjà validée par l'appelant (aucune nouvelle
// validation ici, _peLoadFullFen ne valide jamais elle-même).
function peOpen(onApply, initialFen) {
  _peOnApply = onApply;
  _peBuildPalette();
  _peBuildBoard();
  _peTool = null;
  if (initialFen) {
    _peLoadFullFen(initialFen);
  } else {
    peReset();
  }
  const overlay = document.getElementById("pe-overlay");
  overlay?.classList.add("open");
  // Issue #512, point 15 : toujours rouvrir en haut — sans ce reset,
  // .pe-box (overflow-y:auto, voir main.css) restait défilée là où un
  // précédent "Annuler" tout en bas l'avait laissée.
  overlay?.querySelector(".pe-box")?.scrollTo(0, 0);
}

function peClose() {
  document.getElementById("pe-overlay")?.classList.remove("open");
  _peOnApply = null;
}

function peValidateAndApply() {
  const fen = _peFullFen();
  _peHideError();
  socket.emit("validate_position", { fen });
  socket.once("position_editor_validation", (data) => {
    if (!data || !data.ok) {
      _peShowError(t((data && data.message_key) || "position_editor.err_fen_invalide", (data && data.vars) || {}));
      return;
    }
    const cb = _peOnApply;
    peClose();
    if (cb) cb(fen);
  });
}

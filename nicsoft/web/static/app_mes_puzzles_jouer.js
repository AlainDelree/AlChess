/**
 * AlChess — séance de jeu « Mes puzzles » (issue #552)
 *
 * Joue, sur l'écran uniquement (aucun échiquier physique, aucun réseau,
 * aucun moteur), les puzzles personnels d'Alain retenus par filtre. Backend
 * synchrone : nicsoft/core/game_manager_modes/mes_puzzles_jouer.py — chaque
 * action (coup, indice, voir la solution, recommencer, suivant, retour)
 * redonne tout de suite l'état à jour, jamais de thread/boucle d'attente.
 *
 * Disposition et composants repris TELS QUELS de l'écran Problèmes Lichess
 * (#screen-lichess-puzzle, voir app_lichess_puzzles.js) : classes
 * .pos-init-board-col/.pos-init-panel/.lichess-puzzle-solution-nav-xxx/
 * .lichess-puzzle-series-strip/.lichess-puzzle-pill-xxx réutilisées, jamais
 * dupliquées ni modifiées (.mpj-col-left/.mpj-solution-nav-controls : seules
 * exceptions, un nom propre à cet écran pour ne jamais faire résoudre un
 * sélecteur e2e non scopé de l'écran Lichess à 2 éléments — mêmes règles
 * CSS que leurs équivalents .lichess-puzzle-*, voir main.css). Échiquier cliquable :
 * _VIRT_BOARDS.mp_play (app.js) — Alain ne joue que son propre camp, les
 * réponses de l'autre camp sont appliquées par le serveur et simplement
 * affichées ici.
 *
 * `socket`/`_chessInstance`/`esc`/`t`/`afficherToast`/`orientationIsFlipped`/
 * `fenToBoard`/`PIECES`/`_setCoordLabels`/`uciToCoords`/`_copyFenFallback`
 * sont déclarés dans app.js.
 */

let _mpjData        = null;   // dernier état reçu (app_state, state === "mes_puzzles_jouer")
let _mpjCampAlain    = "w";   // couleur chess.js ("w"/"b") qu'Alain est autorisé à jouer (_VIRT_BOARDS.mp_play)
let _mpjFlipped      = false;
let _mpjBoardBuilt   = null;

function mesPuzzlesJouerRender(data) {
  _mpjData = data || {};
  _mpjCampAlain = (_mpjData.camp_alain === "noirs") ? "b" : "w";
  _mpjFlipped = orientationIsFlipped(_mpjData.camp_alain === "noirs" ? "black" : "white");

  _chessInstance = new Chess();
  _chessInstance.load(_mpjData.fen);

  // Chaque réponse du serveur redonne la FEN qui fait foi — toute
  // sélection restée affichée (ex. second clic jamais arrivé) n'a plus de
  // sens, jamais réutilisable d'un rendu à l'autre.
  _virtClearBoardHighlights("mpj-board");
  _virtSelected = null;
  _virtLegalDests = [];

  _mpjBuildBoard();
  // Issue #556 : tant qu'aucun coup n'a encore été joué cette fois-ci
  // (last_move_uci vide — juste après le lancement, ou après "Recommencer"),
  // c'est le dernier coup qui a mené à la position de DÉPART qui est
  // surligné, et SEULEMENT sa case d'arrivée (onlyTo) ; dès qu'un coup est
  // joué, le surlignage habituel (deux cases) reprend.
  const uciSurligne = _mpjData.last_move_uci || _mpjData.dernier_coup_avant_uci;
  _mpjRenderBoard(undefined, uciSurligne, !_mpjData.last_move_uci);

  const termine = !!_mpjData.termine;
  // Une fois terminé, plus aucun coup n'a de sens (la navigation dans la
  // solution, plus bas, réutilise ce même échiquier pour afficher une
  // position passée/future SANS mettre à jour _chessInstance — cliquer
  // dessus serait trompeur) : échiquier désactivé plutôt que de risquer un
  // coup envoyé depuis une position qui n'est plus la position réelle.
  if (termine) {
    const cfg = _VIRT_BOARDS.mp_play;
    const boardEl = document.getElementById(cfg.containerId);
    if (boardEl) boardEl.removeEventListener("click", cfg.handler);
  } else {
    _virtActivateVirtBoard("mp_play");
  }

  // Camp joué par Alain (issue #556), en grand, juste sous le titre "Mes
  // puzzles" du panneau.
  document.getElementById("mpj-camp-alain").textContent = t("mes_puzzles.jouer.camp_alain", {
    camp: t(_mpjData.camp_alain === "noirs" ? "config.color.noirs" : "config.color.blancs"),
  });

  document.getElementById("mpj-counter").textContent = t("mes_puzzles.jouer.compteur", {
    index: _mpjData.puzzle_index, total: _mpjData.puzzle_total,
  });
  document.getElementById("mpj-nom").textContent = _mpjData.nom || "";
  document.getElementById("mpj-adversaire").textContent = t("mes_puzzles.jouer.adversaire", { nom: _mpjData.adversaire || "" });
  document.getElementById("mpj-type").textContent = t(_mpjData.type === "craintes" ? "mes_puzzles.type.craintes" : "mes_puzzles.type.fautes");

  const contexteEl = document.getElementById("mpj-contexte");
  if (_mpjData.contexte) {
    contexteEl.textContent = _mpjData.contexte;
    contexteEl.style.display = "block";
  } else {
    contexteEl.style.display = "none";
  }

  const instructionsEl = document.getElementById("mpj-instructions");
  if (instructionsEl) instructionsEl.style.display = termine ? "none" : "block";

  const indiceRow = document.getElementById("mpj-indice-row");
  const indiceBtn = document.getElementById("mpj-btn-indice");
  const indiceTexte = document.getElementById("mpj-indice-texte");
  if (indiceRow) indiceRow.style.display = (_mpjData.has_indice && !termine) ? "block" : "none";
  if (indiceBtn) indiceBtn.style.display = _mpjData.indice ? "none" : "";
  if (indiceTexte) {
    if (_mpjData.indice) { indiceTexte.textContent = _mpjData.indice; indiceTexte.style.display = "block"; }
    else { indiceTexte.textContent = ""; indiceTexte.style.display = "none"; }
  }

  _mpjRenderResult();
  _mpjRenderSeriesStrip(document.getElementById("mpj-series-strip"));

  const voirSolutionBtn = document.getElementById("mpj-btn-voir-solution");
  if (voirSolutionBtn) voirSolutionBtn.style.display = termine ? "none" : "";
  const suivantBtn = document.getElementById("mpj-btn-suivant");
  if (suivantBtn) {
    suivantBtn.style.display = termine ? "" : "none";
    suivantBtn.textContent = _mpjData.dernier ? t("mes_puzzles.jouer.btn.voir_bilan") : t("mes_puzzles.jouer.btn.suivant");
  }

  if (termine) _mpjRenderSolutionNav(); else _mpjResetSolutionNav();
}

function _mpjBuildBoard() {
  const board = document.getElementById("mpj-board");
  if (!board) return;
  if (board.children.length && _mpjBoardBuilt === _mpjFlipped) return;
  _mpjBoardBuilt = _mpjFlipped;
  board.innerHTML = "";
  _setCoordLabels(
    document.getElementById("mpj-coord-rank"),
    document.getElementById("mpj-coord-file"),
    _mpjFlipped,
  );
  const rankOrder = _mpjFlipped ? [0, 1, 2, 3, 4, 5, 6, 7] : [7, 6, 5, 4, 3, 2, 1, 0];
  const fileOrder = _mpjFlipped ? [7, 6, 5, 4, 3, 2, 1, 0] : [0, 1, 2, 3, 4, 5, 6, 7];
  for (const rank of rankOrder) {
    for (const file of fileOrder) {
      const sq = document.createElement("div");
      sq.className = `square ${(rank + file) % 2 === 1 ? "light" : "dark"}`;
      sq.id = `mpj-sq-${file}-${rank}`;
      board.appendChild(sq);
    }
  }
}

// `uciOverride` (issue #554) : dernier coup appliqué (celui d'Alain s'il
// termine le puzzle, sinon la réponse jouée automatiquement — voir
// mes_puzzles_jouer.py::etat_ecran, champ "last_move_uci") — surligné
// comme sur l'écran des puzzles Lichess (classes "last-move-from"/
// "last-move-to", jamais ".finale-dernier-coup", propre aux Finales).
// `onlyTo` (issue #556) : la case de DÉPART n'est jamais surlignée pour le
// coup qui a mené à la position de départ du puzzle, seulement son
// arrivée (voir docs/contexte/mes_puzzles.md) — faux pour tout autre appel
// (coup appliqué pendant la résolution, navigation dans la solution).
function _mpjRenderBoard(fenOverride, uciOverride, onlyTo) {
  _mpjBuildBoard();
  const fen = fenOverride || _chessInstance.fen();
  const grid = fenToBoard(fen);
  const [from, to] = uciToCoords(uciOverride || "");
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const id = `${file}-${rank}`;
      const sq = document.getElementById(`mpj-sq-${id}`);
      if (!sq) continue;
      const piece = grid[id];
      sq.innerHTML = piece ? (PIECES[piece] || esc(piece)) : "";
      sq.className = `square ${(rank + file) % 2 === 1 ? "light" : "dark"}`;
      if (!onlyTo && from && id === from) sq.classList.add("last-move-from");
      if (to && id === to) sq.classList.add("last-move-to");
    }
  }
}

// Appelée par _VIRT_BOARDS.mp_play.onMove (app.js) — le coup est envoyé au
// serveur pour validation (jamais de confiance dans chess.js seul, même
// convention que mes_puzzles_edit_solution_valider) ; _chessInstance n'est
// jamais modifiée ici directement, le prochain app_state (mes_puzzles_jouer_coup)
// redonne la FEN qui fait foi.
function mesPuzzlesJouerHandleMove(uci) {
  sendAction({ type: "mes_puzzles_jouer_coup", uci });
}

// Coup faux — évènement dédié (jamais déduit de l'état, qui ne change pas :
// « le coup est repris », position inchangée) pour un bref retour visuel
// SANS révéler quoi que ce soit (ni la solution, ni si c'était le tout
// premier coup faux déjà compté ou une nouvelle tentative pendant qu'Alain
// continue à chercher — aucune différence visible dans les deux cas).
socket.on("mes_puzzles_jouer_coup_rate", (data) => {
  afficherToast(t("mes_puzzles.jouer.coup_rate", { coup: (data && data.coup) || "" }), "warning");
});

function mesPuzzlesJouerIndice() {
  sendAction({ type: "mes_puzzles_jouer_indice" });
}

function mesPuzzlesJouerVoirSolution() {
  sendAction({ type: "mes_puzzles_jouer_voir_solution" });
}

function mesPuzzlesJouerRecommencer() {
  sendAction({ type: "mes_puzzles_jouer_recommencer" });
}

function mesPuzzlesJouerSuivant() {
  sendAction({ type: "mes_puzzles_jouer_suivant" });
}

function mesPuzzlesJouerRetour() {
  sendAction({ type: "mes_puzzles_jouer_retour" });
}

// ── Fin du puzzle — explication/lien/« Copier pour Claude » ───────────────
// Rien de tout ceci n'est jamais affiché avant que data.termine ne soit vrai
// (voir mes_puzzles_jouer.py::etat_ecran — un premier coup faux seul ne
// suffit pas, Alain peut continuer à chercher sans spoiler) : pas de double
// garde côté client nécessaire, le serveur ne transmet ces champs qu'à ce
// moment-là.
function _mpjRenderResult() {
  const resultEl = document.getElementById("mpj-result");
  const termine = !!_mpjData.termine;
  if (!resultEl) return;
  resultEl.style.display = termine ? "block" : "none";
  if (!termine) return;

  const titleEl = document.getElementById("mpj-result-title");
  if (titleEl) {
    titleEl.textContent = _mpjData.reussi
      ? t("mes_puzzles.jouer.resultat_reussi")
      : (_mpjData.fail_coup
        ? t("mes_puzzles.jouer.resultat_rate_coup", { coup: _mpjData.fail_coup })
        : t("mes_puzzles.jouer.resultat_rate"));
  }

  const explicationEl = document.getElementById("mpj-explication");
  if (explicationEl) {
    if (_mpjData.explication) { explicationEl.textContent = _mpjData.explication; explicationEl.style.display = "block"; }
    else { explicationEl.textContent = ""; explicationEl.style.display = "none"; }
  }

  const lienRow = document.getElementById("mpj-lien-row");
  const lienA = document.getElementById("mpj-lien");
  if (lienRow && lienA) {
    if (_mpjData.lien) { lienA.href = _mpjData.lien; lienRow.style.display = "block"; }
    else { lienA.href = "#"; lienRow.style.display = "none"; }
  }
}

// « Copier pour Claude » (issue #552) : nom, adversaire, type, contexte,
// position (FEN), solution, coup fautif s'il y en a un — texte construit
// côté client depuis les données déjà reçues (aucune nouvelle demande au
// serveur), même principe que « Copier le bilan » des puzzles Lichess (#520).
function _mpjBuildCopieText(data) {
  const lines = [];
  lines.push(t("mes_puzzles.jouer.copie_nom", { nom: data.nom || "" }));
  lines.push(t("mes_puzzles.jouer.copie_adversaire", { nom: data.adversaire || "" }));
  lines.push(t(data.type === "craintes" ? "mes_puzzles.type.craintes" : "mes_puzzles.type.fautes"));
  if (data.contexte) lines.push(t("mes_puzzles.jouer.copie_contexte", { contexte: data.contexte }));
  if (data.fen_depart) lines.push(t("mes_puzzles.jouer.copie_position", { fen: data.fen_depart }));
  if (Array.isArray(data.solution_sans) && data.solution_sans.length) {
    lines.push(t("mes_puzzles.jouer.copie_solution", { solution: data.solution_sans.join(" ") }));
  }
  if (data.fail_coup) lines.push(t("mes_puzzles.jouer.copie_coup_fautif", { coup: data.fail_coup }));
  return lines.join("\n");
}

function mesPuzzlesJouerCopierPourClaude() {
  if (!_mpjData || !_mpjData.termine) return;
  const text = _mpjBuildCopieText(_mpjData);
  const onOk = () => afficherToast(t("mes_puzzles.jouer.copie_ok"), "success");
  const onFail = () => afficherToast(t("mes_puzzles.jouer.copie_echec"), "warning");
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(onOk, () => _copyFenFallback(text, onOk, onFail));
  } else {
    _copyFenFallback(text, onOk, onFail);
  }
}

// ── Résultats de la séance (bande de pastilles, réutilise .lichess-puzzle-
// pill*/.lichess-puzzle-series-strip TELS QUELS) ───────────────────────────
function _mpjRenderSeriesStrip(el) {
  if (!el) return;
  el.textContent = "";
  (_mpjData.resultats_session || []).forEach((r) => {
    const pill = document.createElement("span");
    pill.className = "lichess-puzzle-pill " + (r.reussi ? "lichess-puzzle-pill-solved" : "lichess-puzzle-pill-failed");
    pill.textContent = r.reussi ? "✓" : "✗";
    const label = t(r.reussi ? "lichess.puzzle.pastille_reussi" : "lichess.puzzle.pastille_rate");
    pill.title = label;
    pill.setAttribute("aria-label", label);
    el.appendChild(pill);
  });
}

// ── Navigation dans la solution complète (une fois le résultat connu) ─────
// Même principe que la navigation des problèmes Lichess (#546/#547/#549,
// app_lichess_puzzles.js) : position de départ pour un raté, dernier coup
// pour un réussi — reconstruite ICI depuis fen_depart + solution_uci (chess.js,
// jamais redemandée au serveur), le texte affiché reprend solution_sans
// (même SAN anglais que partout ailleurs dans AlChess).
let _mpjSolutionMoves = [];
let _mpjSolutionFenBefore = "";
let _mpjSolutionNavIdx = -1;
let _mpjSolutionMoveCells = [];
let _mpjSolutionBuiltForOutcome = null; // évite de reconstruire à chaque re-render du même résultat

function _mpjResetSolutionNav() {
  _mpjSolutionMoves = [];
  _mpjSolutionFenBefore = "";
  _mpjSolutionNavIdx = -1;
  _mpjSolutionMoveCells = [];
  _mpjSolutionBuiltForOutcome = null;
  const nav = document.getElementById("mpj-solution-nav");
  if (nav) nav.style.display = "none";
}

function _mpjRenderSolutionNav() {
  const data = _mpjData;
  const sans = Array.isArray(data.solution_sans) ? data.solution_sans : [];
  const ucis = Array.isArray(data.solution_uci) ? data.solution_uci : [];
  const cle = `${data.fen_depart}|${ucis.join(",")}`;
  if (_mpjSolutionBuiltForOutcome !== cle) {
    _mpjSolutionBuiltForOutcome = cle;
    _mpjSolutionFenBefore = data.fen_depart || "";
    _mpjSolutionMoves = [];
    const replay = new Chess();
    if (data.fen_depart) replay.load(data.fen_depart);
    for (let i = 0; i < ucis.length; i++) {
      const uci = ucis[i];
      const color = replay.turn() === "w" ? "white" : "black";
      const resultat = replay.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci.length > 4 ? uci.slice(4) : undefined });
      if (!resultat) break;
      _mpjSolutionMoves.push({ uci, san: sans[i] || resultat.san, color, fen: replay.fen() });
    }
    _mpjSolutionNavIdx = data.reussi ? _mpjSolutionMoves.length - 1 : -1;
  }
  const nav = document.getElementById("mpj-solution-nav");
  if (nav) nav.style.display = _mpjSolutionMoves.length ? "" : "none";
  _mpjBuildSolutionNavList();
  _mpjRenderSolutionNavPosition();
}

function _mpjBuildSolutionNavList() {
  const list = document.getElementById("mpj-solution-nav-list");
  if (!list) return;
  list.textContent = "";
  _mpjSolutionMoveCells = [];

  const addNumCell = (n) => {
    const cell = document.createElement("div");
    cell.className = "lichess-puzzle-solution-num";
    cell.textContent = `${n}.`;
    list.appendChild(cell);
  };
  const addMoveCell = (idx) => {
    const cell = document.createElement("div");
    cell.className = "lichess-puzzle-solution-move";
    cell.textContent = _mpjSolutionMoves[idx].san;
    cell.addEventListener("click", () => mesPuzzlesJouerSolutionNavGoto(idx));
    list.appendChild(cell);
    _mpjSolutionMoveCells[idx] = cell;
  };
  const addBlankCell = (text) => {
    const cell = document.createElement("div");
    cell.className = "lichess-puzzle-solution-blank";
    cell.textContent = text || "";
    list.appendChild(cell);
  };

  const startsWithBlack = _mpjSolutionMoves.length > 0 && _mpjSolutionMoves[0].color === "black";
  let i = 0;
  let n = 1;
  if (startsWithBlack) {
    addNumCell(n);
    addBlankCell("…");
    addMoveCell(0);
    i = 1;
    n += 1;
  }
  for (; i < _mpjSolutionMoves.length; i += 2, n += 1) {
    addNumCell(n);
    addMoveCell(i);
    if (i + 1 < _mpjSolutionMoves.length) addMoveCell(i + 1);
    else addBlankCell("");
  }
}

function _mpjRenderSolutionNavPosition() {
  const atStart = _mpjSolutionNavIdx < 0;
  const fen = atStart ? _mpjSolutionFenBefore : _mpjSolutionMoves[_mpjSolutionNavIdx].fen;
  const uci = atStart ? "" : _mpjSolutionMoves[_mpjSolutionNavIdx].uci;
  if (fen) _mpjRenderBoard(fen, uci);
  const list = document.getElementById("mpj-solution-nav-list");
  if (list) {
    _mpjSolutionMoveCells.forEach((cell, i) => {
      if (!cell) return;
      const selected = i === _mpjSolutionNavIdx;
      cell.classList.toggle("selected", selected);
      if (selected) cell.scrollIntoView({ block: "nearest" });
    });
    if (atStart) list.scrollTop = 0;
  }
  const atEnd = _mpjSolutionNavIdx >= _mpjSolutionMoves.length - 1;
  const startBtn = document.getElementById("mpj-nav-start");
  const prevBtn  = document.getElementById("mpj-nav-prev");
  const nextBtn  = document.getElementById("mpj-nav-next");
  const endBtn   = document.getElementById("mpj-nav-end");
  if (startBtn) startBtn.disabled = atStart;
  if (prevBtn)  prevBtn.disabled  = atStart;
  if (nextBtn)  nextBtn.disabled  = atEnd;
  if (endBtn)   endBtn.disabled   = atEnd;
}

function mesPuzzlesJouerSolutionNavGoto(idx) {
  if (!_mpjSolutionMoves.length) return;
  _mpjSolutionNavIdx = Math.max(-1, Math.min(_mpjSolutionMoves.length - 1, idx));
  _mpjRenderSolutionNavPosition();
}

function mesPuzzlesJouerSolutionNavStep(delta) {
  mesPuzzlesJouerSolutionNavGoto(_mpjSolutionNavIdx + delta);
}

// Flèches du clavier — seulement quand le panneau de navigation est visible
// (même garde offsetParent que la navigation des problèmes Lichess).
document.addEventListener("keydown", (e) => {
  const nav = document.getElementById("mpj-solution-nav");
  if (!nav || nav.offsetParent === null) return;
  const active = document.activeElement;
  if (active && (active.tagName === "INPUT" || active.tagName === "TEXTAREA")) return;
  if (e.key === "ArrowLeft") { e.preventDefault(); mesPuzzlesJouerSolutionNavStep(-1); }
  else if (e.key === "ArrowRight") { e.preventDefault(); mesPuzzlesJouerSolutionNavStep(1); }
});

// ── Bilan de séance ─────────────────────────────────────────────────────
let _mpjBilanData = null;

function mesPuzzlesJouerRenderBilan(data) {
  _mpjBilanData = data || {};
  document.getElementById("mpj-bilan-solved").textContent = String(_mpjBilanData.solved || 0);
  document.getElementById("mpj-bilan-failed").textContent = String(_mpjBilanData.failed || 0);
  _mpjRenderSeriesStrip(document.getElementById("mpj-bilan-strip"));

  const failedTitle = document.getElementById("mpj-bilan-failed-title");
  const failedList  = document.getElementById("mpj-bilan-failed-list");
  if (failedList) {
    failedList.textContent = "";
    const rates = Array.isArray(_mpjBilanData.rates) ? _mpjBilanData.rates : [];
    if (failedTitle) failedTitle.style.display = rates.length ? "" : "none";
    rates.forEach((r) => {
      const li = document.createElement("li");
      li.textContent = _mpjBuildBilanRateItemTexte(r);
      failedList.appendChild(li);
    });
  }
}

// Issue #557 : "1er coup", jamais "1e coup" — seule la clé du premier coup
// change de forme, les autres ("2e", "3e"...) restent inchangées.
function _mpjQuelCoupTexte(numero, total) {
  return numero === 1
    ? t("mes_puzzles.jouer.quel_coup_premier", { total: total })
    : t("mes_puzzles.jouer.quel_coup", { numero: numero, total: total });
}

// Issue #556 : auquel des coups d'Alain l'erreur a eu lieu (ou, pour "Voir
// la solution" sans coup faux, celui où il s'est arrêté), sur combien — et
// le coup fautif s'il y en a un (mes_puzzles_jouer.py::_numero_coup_alain).
function _mpjBuildBilanRateItemTexte(r) {
  let texte = t("mes_puzzles.jouer.bilan_rate_item", { nom: r.nom || "", adversaire: r.adversaire || "" });
  if (r.numero_coup && r.total_coups) {
    texte += " — " + _mpjQuelCoupTexte(r.numero_coup, r.total_coups);
    if (r.coup) texte += ` (${r.coup})`;
  }
  return texte;
}

function mesPuzzlesJouerBilanRetour() {
  sendAction({ type: "mes_puzzles_jouer_bilan_retour" });
}

// « Copier le bilan » (issue #552) : réussis/ratés + détail de chaque raté
// sous la même forme que « Copier pour Claude » — même principe que le
// bilan des puzzles Lichess (#520).
function _mpjBuildBilanText(data) {
  const lines = [];
  lines.push(t("mes_puzzles.jouer.bilan_copie_titre"));
  lines.push("");
  lines.push(t("lichess.puzzle.bilan_reussis", { count: data.solved || 0 }));
  lines.push(t("lichess.puzzle.bilan_rates", { count: data.failed || 0 }));
  lines.push("");

  const rates = Array.isArray(data.rates) ? data.rates : [];
  if (rates.length === 0) {
    lines.push(t("lichess.puzzle.bilan_copie_aucun_rate"));
  } else {
    lines.push(t("lichess.puzzle.bilan_rates_titre"));
    rates.forEach((r, i) => {
      lines.push("");
      lines.push(t("mes_puzzles.jouer.bilan_copie_probleme_entete", { n: i + 1, nom: r.nom || "" }));
      lines.push(t("mes_puzzles.jouer.copie_adversaire", { nom: r.adversaire || "" }));
      lines.push(t(r.type === "craintes" ? "mes_puzzles.type.craintes" : "mes_puzzles.type.fautes"));
      if (r.contexte) lines.push(t("mes_puzzles.jouer.copie_contexte", { contexte: r.contexte }));
      if (r.fen) lines.push(t("mes_puzzles.jouer.copie_position", { fen: r.fen }));
      if (Array.isArray(r.solution_sans) && r.solution_sans.length) {
        lines.push(t("mes_puzzles.jouer.copie_solution", { solution: r.solution_sans.join(" ") }));
      }
      if (r.numero_coup && r.total_coups) {
        lines.push(_mpjQuelCoupTexte(r.numero_coup, r.total_coups));
      }
      if (r.coup) lines.push(t("mes_puzzles.jouer.copie_coup_fautif", { coup: r.coup }));
    });
  }
  return lines.join("\n");
}

function mesPuzzlesJouerCopierBilan() {
  if (!_mpjBilanData) return;
  const text = _mpjBuildBilanText(_mpjBilanData);
  const onOk = () => afficherToast(t("lichess.puzzle.bilan_copie_ok"), "success");
  const onFail = () => afficherToast(t("lichess.puzzle.bilan_copie_echec"), "warning");
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(onOk, () => _copyFenFallback(text, onOk, onFail));
  } else {
    _copyFenFallback(text, onOk, onFail);
  }
}

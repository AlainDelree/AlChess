// app_review.js — écran « Analyse de partie » (panel-gameover) : panneau IA,
// import PGN et bibliothèque PGN personnelle (découpage d'app.js, issue #473).
// Pur déplacement depuis app.js — voir CHANGELOG-473.md.

// ── Bibliothèque PGN personnelle (écran Analyse de partie, issue #194) ──────
let _pgnLibActiveTab          = "alchess"; // onglet actif : "alchess" | "library"
let _pgnLibCollections        = [];
let _pgnLibCollectionsLoaded  = false;
let _pgnLibActiveCollectionId = ""; // conservée pour retrouver la dernière sélection au retour sur l'écran
let _pgnLibGames              = [];
let _pgnLibCreating           = false;
let _pgnLibPrevIds            = new Set();
// ── Analyse complète automatique de l'écran d'analyse (issue #342) ─────────
// Remplace l'ancien bouton « Analyser la partie » : dès qu'une partie non
// encore analysée est affichée (PGN collé/importé, bibliothèque, « Mes
// parties AlChess », ou partie qui vient de se terminer), l'analyse
// démarre d'elle-même, avec les mêmes paramètres qu'avant (profondeur du
// moteur inchangée, longueur de séquence punitive lue dans le sélecteur
// "Séquence"). Jamais pour une partie déjà analysée, jamais deux fois pour
// la même partie, jamais pendant une partie Lichess en cours (garantie
// architecturale : cet écran n'est atteint que depuis l'état "game_over",
// jamais pendant une partie en ligne) — voir aussi le garde-fou serveur
// explicite dans server.py::on_analyser_pgn.
let _analyseGen            = 0;     // jeton envoyé/reçu — ignore les résultats tardifs d'une autre partie (#338)
let _analyseActive         = false;
let _analyseInProgressKey  = null;  // signature de la partie en cours d'analyse (anti-relance)

function _reviewGameKey(moves) {
  return moves.map(m => m.uci || "").join(",");
}

function _reviewAnnulerAnalyseEnCours() {
  if (_analyseActive) socket.emit("annuler_analyse_pgn", { gen: _analyseGen });
  _analyseActive        = false;
  _analyseInProgressKey = null;
  _reviewSetProgress(null);
}

// `skip` : true pour ne jamais lancer d'analyse pour la partie qui vient
// d'être chargée — l'analyse déjà en cours pour une AUTRE partie est quand
// même arrêtée. Plus aucun appelant ne passe `true` depuis #345 (l'ancien
// appel le faisait pour toute partie de source Lichess, y compris une fois
// terminée — régression corrigée) ; le paramètre reste disponible pour un
// futur appelant qui aurait un vrai besoin de sauter l'analyse automatique.
function _reviewMaybeAutoAnalyse(skip) {
  const movesUci = reviewMoves.map(m => m.uci).filter(Boolean);
  const key = movesUci.length ? _reviewGameKey(reviewMoves) : null;
  if (_analyseActive && _analyseInProgressKey !== key) {
    _reviewAnnulerAnalyseEnCours();
  }
  if (skip || !key || _isAnalysed) return;
  if (_analyseActive && _analyseInProgressKey === key) return;  // déjà en cours pour cette partie
  const sel = document.getElementById("rv-seq-moves");
  const seqMoves = sel ? parseInt(sel.value) : 3;
  _analyseGen += 1;
  _analyseActive        = true;
  _analyseInProgressKey = key;
  _reviewSetProgress(0);
  socket.emit("analyser_pgn", { moves: movesUci, niveau: 20, seq_moves: seqMoves, gen: _analyseGen });
}

// pct : null (masquer/réinitialiser), nombre 0..100 (en cours) ou "done".
function _reviewSetProgress(pct) {
  const bar  = document.getElementById("review-analyse-progress-bar");
  const text = document.getElementById("review-analyse-progress-text");
  if (!bar || !text) return;
  if (pct === null) {
    bar.style.width  = "0%";
    text.textContent = "";
  } else if (pct === "done") {
    bar.style.width  = "100%";
    text.textContent = t("labo.btn.analyse_ok");
  } else {
    bar.style.width  = `${pct}%`;
    text.textContent = t("labo.btn.analyse_pct", { pct });
  }
}

// Issue #423, passe 2 : approfondissement (profondeur 22) des seuls coups
// qui perdent au moins un pion à l'issue de la passe 1 — réutilise la même
// barre que _reviewSetProgress (jamais une seconde barre, jamais de
// déplacement de la mise en page) mais avec un texte distinct, pour que
// l'utilisateur comprenne qu'il s'agit d'un second calcul plus profond sur
// une partie déjà entièrement analysée (le bouton "Voir le meilleur coup"
// etc. restent actifs pendant ce temps, voir analyse_terminee). pct :
// null (approfondissement terminé ou rien à approfondir : revient à l'état
// "done" de la passe 1) ou nombre 0..100 (en cours).
function _reviewSetDeepenProgress(pct) {
  const bar  = document.getElementById("review-analyse-progress-bar");
  const text = document.getElementById("review-analyse-progress-text");
  if (!bar || !text) return;
  if (pct === null) {
    bar.style.width  = "100%";
    text.textContent = t("labo.btn.analyse_ok");
  } else {
    bar.style.width  = `${pct}%`;
    text.textContent = t("game.review.approfondissement_pct", { pct });
  }
}
// ── Flèches d'analyse post-partie : 3 meilleures lignes + coup joué
// (issue #335) — overlay SVG sur #board, sur le modèle de
// explDrawArrows/explSquareCenter (Opening Explorer, issue #148), mais
// piloté par _boardFlipped (orientation de l'échiquier de jeu/review, pas
// celle, indépendante, de l'Opening Explorer).

const REVIEW_ARROW_COLORS = ["#2ecc71", "#3498db", "#95a5a6"]; // vert / bleu / gris
const REVIEW_ARROW_PLAYED_COLOR = "#e67e22"; // orange

function boardSquareCenter(square, size) {
  const file = square.charCodeAt(0) - 97; // 'a' → 0
  const rank = parseInt(square[1], 10) - 1; // '1' → 0
  const col = _boardFlipped ? (7 - file) : file;
  const row = _boardFlipped ? rank : (7 - rank);
  return { x: (col + 0.5) * size, y: (row + 0.5) * size };
}

function clearReviewArrows() {
  const svg = document.getElementById("board-arrows");
  if (!svg) return;
  const defs = svg.querySelector("defs");
  svg.innerHTML = "";
  if (defs) svg.appendChild(defs);
}

function _drawOneReviewArrow(svg, size, from, to, color, label, widthRatio, coincidence) {
  const p1 = boardSquareCenter(from, size);
  const p2 = boardSquareCenter(to, size);
  if (p1.x === p2.x && p1.y === p2.y) return;
  const strokeWidth = size * widthRatio;
  if (coincidence) {
    // Coup joué = aussi l'une des 3 meilleures lignes (issue #339) : un
    // halo orange plus large, dessiné SOUS la flèche colorée (même tracé,
    // même pointe via le marqueur agrandi d'autant que le trait), entoure
    // tout son corps et sa pointe sans en changer la couleur ni le numéro.
    const outline = document.createElementNS("http://www.w3.org/2000/svg", "line");
    outline.setAttribute("x1", p1.x);
    outline.setAttribute("y1", p1.y);
    outline.setAttribute("x2", p2.x);
    outline.setAttribute("y2", p2.y);
    outline.setAttribute("stroke", REVIEW_ARROW_PLAYED_COLOR);
    outline.setAttribute("stroke-width", strokeWidth + size * 0.07);
    outline.setAttribute("stroke-linecap", "round");
    outline.setAttribute("marker-end", "url(#board-arrowhead-outline)");
    outline.classList.add("review-arrow-line-outline");
    svg.appendChild(outline);
  }
  const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
  line.setAttribute("x1", p1.x);
  line.setAttribute("y1", p1.y);
  line.setAttribute("x2", p2.x);
  line.setAttribute("y2", p2.y);
  line.setAttribute("stroke", color);
  line.setAttribute("stroke-opacity", "0.85");
  line.setAttribute("stroke-width", strokeWidth);
  line.setAttribute("stroke-linecap", "round");
  line.setAttribute("marker-end", `url(#board-arrowhead-${typeof label === "number" ? label : "played"})`);
  line.classList.add("review-arrow-line");
  svg.appendChild(line);

  // Badge au milieu de la flèche : numéro (1/2/3) pour les lignes moteur,
  // point pour le coup joué quand il diffère des trois — jamais à
  // l'arrivée, pour ne pas masquer la case de destination.
  const mx = (p1.x + p2.x) / 2;
  const my = (p1.y + p2.y) / 2;
  const r  = size * 0.11;
  if (coincidence) {
    // Coup joué = aussi l'une des 3 meilleures lignes : contour orange
    // autour du numéro plutôt qu'une flèche séparée superposée.
    const ring = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    ring.setAttribute("cx", mx);
    ring.setAttribute("cy", my);
    ring.setAttribute("r", r + size * 0.035);
    ring.setAttribute("class", "board-arrow-badge-played");
    svg.appendChild(ring);
  }
  const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
  circle.setAttribute("cx", mx);
  circle.setAttribute("cy", my);
  circle.setAttribute("r", r);
  circle.setAttribute("fill", color);
  circle.setAttribute("stroke", "#1a1a1a");
  circle.setAttribute("stroke-width", size * 0.012);
  svg.appendChild(circle);
  const text = document.createElementNS("http://www.w3.org/2000/svg", "text");
  text.setAttribute("x", mx);
  text.setAttribute("y", my);
  text.setAttribute("class", "board-arrow-number");
  text.setAttribute("font-size", r * 1.3);
  text.textContent = String(label);
  svg.appendChild(text);
}

// Issue #352, point 5 : la flèche 1 (meilleur coup) est toujours affichée ;
// les flèches 2 et 3 ne sont des recommandations que si elles restent dans
// le même écart que les marques ?!/?/?? de l'écran d'analyse par rapport à
// la meilleure ligne (`within_gap`, calculé côté serveur dans
// review_multipv.py — jamais recalculé ici). Champ absent (ex. ancien
// format injecté par un test) → affichée par défaut, pour ne pas casser un
// résultat qui ne porte pas encore ce champ.
function _reviewLineWithinGap(line, index) {
  return index === 0 || line.within_gap !== false;
}

// Dessine jusqu'à 3 flèches pour les meilleures lignes moteur (vert/bleu/
// gris, numérotées 1/2/3, la première plus marquée) + une flèche orange
// pour le coup réellement joué depuis cette position, sauf s'il coïncide
// déjà avec une des trois (alors contour orange sur le numéro concerné,
// jamais deux flèches superposées).
function drawReviewArrows(lines, playedUci) {
  clearReviewArrows();
  const svg   = document.getElementById("board-arrows");
  const board = document.getElementById("board");
  if (!svg || !board) return;
  const size = board.getBoundingClientRect().width / 8;
  if (!size) return;

  const safeLines = (lines || []).slice(0, 3);
  const shownLines = safeLines.filter(_reviewLineWithinGap);
  const playedIsTop = playedUci && shownLines.some(l => l.move === playedUci);

  // L'indice i (couleur, numéro 1/2/3) reste celui de la ligne dans
  // safeLines, pas sa position après filtrage — une ligne 3 filtrée ne
  // doit jamais faire porter son numéro/sa couleur à une autre ligne.
  safeLines.forEach((line, i) => {
    if (!_reviewLineWithinGap(line, i)) return;
    const [from, to] = uciToAlgebraic(line.move);
    if (!from || !to) return;
    const isPlayed = playedUci && line.move === playedUci;
    _drawOneReviewArrow(svg, size, from, to, REVIEW_ARROW_COLORS[i], i + 1,
                         i === 0 ? 0.11 : 0.07, isPlayed);
  });

  if (playedUci && !playedIsTop) {
    const [from, to] = uciToAlgebraic(playedUci);
    if (from && to) {
      _drawOneReviewArrow(svg, size, from, to, REVIEW_ARROW_PLAYED_COLOR, "•", 0.07, false);
    }
  }
}
function _updateActionButtons() {
  const btnD     = document.getElementById("btn-telecharger");
  const btnV     = document.getElementById("btn-vider-analyse");
  const seqRow   = document.getElementById("rv-seq-row");
  const saveBlock = document.getElementById("card-save-block");
  const hasGame  = reviewFens.length > 1;
  // Toujours visible tant qu'une partie est chargée (même déjà analysée) —
  // permet de choisir la longueur de séquence AVANT de charger la partie
  // suivante, l'analyse démarrant désormais d'office dès le chargement.
  if (seqRow) seqRow.style.display = hasGame ? "flex" : "none";
  if (btnD)   btnD.style.display   = _isAnalysed ? "inline-block" : "none";
  if (btnV)   btnV.style.display   = hasGame ? "inline-block" : "none";
  if (saveBlock) saveBlock.style.display = hasGame ? "" : "none";
}

function _viderAnalyse() {
  // Arrêter proprement une analyse automatique en cours pour la partie
  // qu'on enlève (issue #342, point 5) — jamais relancée en boucle : rien
  // ci-dessous ne recharge de partie, donc aucun nouvel appel à
  // _reviewMaybeAutoAnalyse() ne suit ce nettoyage.
  _reviewAnnulerAnalyseEnCours();
  reviewFens = []; reviewMoves = []; reviewIdx = 0;
  _isAnalysed = false;
  _reviewPgnHeaders = {};
  _stopAutoPlay();
  _setNavControls(false);
  toggleVirtualMode(_virtualMode);  // préserver le mode courant
  const top = document.getElementById("player-top-name");
  const bot = document.getElementById("player-bottom-name");
  if (top) top.textContent = "";
  if (bot) bot.textContent = "";
  const titre  = document.getElementById("gameover-title");
  const result = document.getElementById("gameover-result");
  const info   = document.getElementById("rv-game-info");
  _analyseEmpty = true;
  if (titre)  titre.textContent  = t("analyse.titre");
  if (result) result.textContent = "";
  if (info)   info.textContent   = t("analyse.importer_pgn");
  const btnD      = document.getElementById("btn-telecharger");
  const btnV      = document.getElementById("btn-vider-analyse");
  const saveBlock = document.getElementById("card-save-block");
  if (btnD) btnD.style.display = "none";
  if (btnV) btnV.style.display = "none";
  if (saveBlock) saveBlock.style.display = "none";
  renderBoard("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR", null, null, null, null, null, null);
  const hist = document.getElementById("historique");
  if (hist) hist.innerHTML = "";
  const mi = document.getElementById("review-move-info");
  if (mi) mi.innerHTML = "";
  const ms = document.getElementById("review-move-san");
  if (ms) ms.textContent = "";
  const fi = document.getElementById("pgn-file-input");
  if (fi) fi.value = "";
}
// Miroir de nicsoft/engine/move_quality.py::REVIEW_PASS2_SEUIL_CP (issue
// #431, garde anti-dérive : test_issue431_annotations_coherentes.py) —
// seuil déjà utilisé partout dans l'app pour qualifier une perte de
// "notable" (~1 pion). Sert uniquement ici à détecter la "position déjà
// décidée" ci-dessous, jamais à reclasser un coup.
const _REVIEW_PASS2_SEUIL_CP = 100;

// Issue #431 : le symbole (✓/?!/?/??) et le nombre "Ncp" ne doivent jamais
// se contredire dans le texte de qualité du PGN d'analyse.
//   - mate_lost (le coup fait perdre un mat forcé que la position avait
//     avant lui, ou ne trouve pas un mat qui existait) : jamais de "0cp"
//     trompeur — texte explicite "mat perdu", avec le nombre conventionnel
//     borné déjà choisi côté serveur (_MATE_CP_AFFICHAGE, voir
//     engine_analysis.py) plutôt qu'un calcul par soustraction de deux
//     équivalents de mat (jamais démesuré même pour un mat très lointain).
//   - "bon" avec un delta_cp déjà notable (>= _REVIEW_PASS2_SEUIL_CP) : ne
//     peut arriver que lorsque les deux évaluations comparées sont déjà
//     dans la zone plate de la courbe de chances de gain (position déjà
//     décidée, voir move_quality.classifier_coup_winrate) — rendu explicite
//     plutôt que de laisser un "✓ 2700cp" se contredire silencieusement.
function qualiteAnnotation(qualite, delta_cp, mate_lost) {
  const sym = { "bon": "✓", "imprecision": "?!", "erreur": "?", "blunder": "??" };
  const s = sym[qualite] || "✓";
  const cp = delta_cp !== undefined ? ` ${delta_cp}cp` : "";
  // Jamais de parenthèses ici : _stripPgnRavVariations() (issue #430) retire
  // tout texte entre parenthèses de la partie PRINCIPALE du PGN rechargé
  // (elle ne distingue pas un "(" de variante RAV d'un "(" à l'intérieur
  // d'un commentaire) — des parenthèses dans ce texte disparaîtraient
  // silencieusement au rechargement.
  if (mate_lost) return `${s}${cp}, mat perdu`;
  if (qualite === "bon" && delta_cp !== undefined && delta_cp >= _REVIEW_PASS2_SEUIL_CP) {
    return `${s}${cp}, position déjà décidée`;
  }
  return `${s}${cp}`;
}

// Issue #421, point 3 : "[%eval x.xx]" (deux décimales, point de vue des
// Blancs) ou "[%eval #n]" pour un mat (convention Lichess) — null si ce
// coup n'a pas d'évaluation connue (jamais devinée).
function _formatEvalTag(eval_cp, eval_mate) {
  if (eval_mate !== null && eval_mate !== undefined) return `#${eval_mate}`;
  if (eval_cp === null || eval_cp === undefined) return null;
  return (eval_cp / 100).toFixed(2);
}

// Issue #421, points 1/2/3 : extrait la valeur brute d'une étiquette PGN
// « [%tag ...] » (clk/eval) d'un commentaire existant — null si absente.
function _extractPgnTag(comment, tag) {
  const m = comment.match(new RegExp(`\\[%${tag}\\s+([^\\]]+)\\]`));
  return m ? m[1].trim() : null;
}

// Issue #430 : inverse de _formatEvalTag() — relit "[%eval x.xx]"/"[%eval #n]"
// en {eval_cp, eval_mate}, jamais une estimation (absent du commentaire ->
// les deux restent null).
function _parseEvalTagValue(text) {
  if (text === null) return { eval_cp: null, eval_mate: null };
  if (text.startsWith("#")) {
    const mate = parseInt(text.slice(1), 10);
    return { eval_cp: null, eval_mate: Number.isNaN(mate) ? null : mate };
  }
  const pawns = parseFloat(text);
  return { eval_cp: Number.isNaN(pawns) ? null : Math.round(pawns * 100), eval_mate: null };
}

// Issue #430 : relit qualite/delta_cp depuis le texte de qualité déjà écrit
// par qualiteAnnotation()/_build_move_comment() ("?! 120cp", "✓ 0cp"...) —
// seuls les symboles RÉELLEMENT utilisés par l'application ("?!"/"?"/"??"),
// jamais "!"/"!!" (convention d'échecs classique, sans rapport avec les
// symboles d'AlChess) ; l'ordre d'essai (plus spécifique d'abord) évite que
// "??" ou "?!" soit pris pour un simple "?". Retourne {qualite, delta_cp}
// (tous deux null si rien reconnu — jamais "bon" deviné par défaut, pour
// que l'appelant puisse distinguer "coup bon confirmé" de "format non
// reconnu", voir dejaAnalyse dans parsePgn()).
const _QUALITE_SYMBOLES = [["??", "blunder"], ["?!", "imprecision"], ["?", "erreur"], ["✓", "bon"]];
function _qualiteDeltaFromCommentText(comment) {
  for (const [sym, qualite] of _QUALITE_SYMBOLES) {
    const escaped = sym.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const m = comment.match(new RegExp(`${escaped}\\s*(-?\\d+)cp`));
    if (m) return { qualite, delta_cp: parseInt(m[1], 10) };
  }
  // Repli : texte libre (PGN importé d'ailleurs, sans le format AlChess).
  const low = comment.toLowerCase();
  if (low.includes("blunder")) return { qualite: "blunder", delta_cp: null };
  if (low.includes("erreur") || low.includes("mistake")) return { qualite: "erreur", delta_cp: null };
  if (low.includes("imprecision") || low.includes("inaccuracy")) return { qualite: "imprecision", delta_cp: null };
  return { qualite: null, delta_cp: null };
}

// Issue #434, point 2 : minutes ajoutées par un arbitre, notées dans le
// commentaire du coup concerné (voir format_arbiter_note(), nicsoft/modes/
// retranscription/retranscription.py — texte fixe, jamais traduit via t(),
// pour rester reconnu quelle que soit la langue de l'interface). Jamais de
// parenthèses dans ce texte (_stripPgnRavVariations() les prendrait pour
// une variante RAV). Cohabite sans conflit avec _qualiteDeltaFromCommentText
// ci-dessus : ni chiffre suivi de "cp" ni les mots-clés de son repli.
const _ARBITER_NOTE_RE = /Arbitre \+\d+ min (?:Blancs|Noirs)/;
function _extractArbiterNoteText(comment) {
  const m = comment.match(_ARBITER_NOTE_RE);
  return m ? m[0] : null;
}

// Issue #430 : retire tout texte entre parenthèses (variantes PGN/RAV —
// jusqu'à 3 par coup fautif, chacune avec son propre commentaire "[%eval]",
// voir nicsoft/engine/pgn_manager.py::_add_fautif_variations) avant
// d'extraire les commentaires de la ligne principale. Sans ce nettoyage,
// les commentaires des variantes s'intercalaient dans allComments et
// décalaient tous les commentaires suivants par rapport à history() dès le
// premier coup fautif de la partie — cause du désaccord entre les marques
// affichées et le PGN d'analyse téléchargé (issue #430). Gère les
// parenthèses imbriquées (compteur de profondeur), jamais une regex non
// gloutonne qui échouerait sur une variante dans une variante.
function _stripPgnRavVariations(pgn) {
  let depth = 0;
  let out = "";
  for (const ch of pgn) {
    if (ch === "(") { depth++; continue; }
    if (ch === ")") { if (depth > 0) depth--; continue; }
    if (depth === 0) out += ch;
  }
  return out;
}

// Issue #421, point 3 : un seul commentaire entre accolades par coup,
// dans l'ordre [%eval ...] puis [%clk ...] puis le texte de qualité
// existant ("?! 120cp") puis, en dernier, la note arbitre éventuelle
// (issue #434, point 2) — chaque étiquette absente est omise, jamais
// devinée. Retourne "" si rien à écrire (aucun commentaire pour ce coup).
function _buildMoveComment(m) {
  const parts = [];
  const evalText = _formatEvalTag(m.eval_cp, m.eval_mate);
  if (evalText !== null) parts.push(`[%eval ${evalText}]`);
  if (m.clk) parts.push(`[%clk ${m.clk}]`);
  if (m.qualite) parts.push(qualiteAnnotation(m.qualite, m.delta_cp, m.mate_lost));
  if (m.arbiter_text) parts.push(m.arbiter_text);
  if (parts.length === 0) return "";
  return `{ ${parts.join(" ")} }`;
}

// Issue #424 : le PGN d'analyse téléchargé est construit côté serveur avec
// python-chess (nicsoft.engine.pgn_manager.build_review_pgn) — jamais un
// texte assemblé à la main ici : seule cette bibliothèque garantit une
// relecture sans erreur (node.eval()/node.clock()/node.variations) pour
// les variantes des coups fautifs, bien plus délicates à sérialiser à la
// main (numérotation des coups interrompue par un commentaire/une RAV).
// Retourne une Promise (résolue une fois le téléchargement déclenché) —
// seulement utile aux tests, le clic du bouton ignore la valeur retournée.
function telechargerPgn() {
  // Issue #345 : Blancs/Noirs lus selon l'orientation réelle de
  // l'échiquier (haut/bas ne correspond pas toujours à Noir/Blanc).
  // Issue #426 : le nom affiché à l'écran inclut la cote entre
  // parenthèses — ni l'en-tête White/Black ni le nom de fichier ne
  // doivent la contenir (seuls WhiteElo/BlackElo, dans _reviewPgnHeaders,
  // la portent).
  const raw = _reviewWhiteBlackFromTopBottom();
  const white = _stripRatingSuffix(raw.white);
  const black = _stripRatingSuffix(raw.black);
  const result = document.getElementById("gameover-result").textContent.trim() || "*";
  const payload = {
    white, black, result,
    headers: { ..._reviewPgnHeaders },
    start_fen: (reviewFens && reviewFens[0]) || null,
    moves: reviewMoves.map(m => ({
      uci:           m.uci,
      eval_cp:       m.eval_cp   ?? null,
      eval_mate:     m.eval_mate ?? null,
      clk:           m.clk || null,
      quality_text:  m.qualite ? qualiteAnnotation(m.qualite, m.delta_cp, m.mate_lost) : null,
      delta_cp:      m.delta_cp ?? null,
      fen_avant_coup: m.fen_avant_coup || null,
      lines:         m.lines || null,
      arbiter_text:  m.arbiter_text || null,
    })),
  };
  return new Promise((resolve) => {
    socket.emit("telecharger_pgn_analyse", payload);
    socket.once("pgn_analyse_construit", (data) => {
      if (!data.pgn) {
        alert(t("error.pgn_analyse_echec"));
        resolve(null);
        return;
      }
      const blob = new Blob([data.pgn], { type: "text/plain" });
      const url  = URL.createObjectURL(blob);
      const a    = document.createElement("a");
      a.href     = url;
      a.download = `${white}_vs_${black}_analyse.pgn`;
      a.click();
      URL.revokeObjectURL(url);
      resolve(blob);
    });
  });
}
function sauvegarderNicLink() {
  // Issue #345 : Blancs/Noirs lus selon l'orientation réelle de l'échiquier.
  // Issue #426 : même défaut que telechargerPgn() — le nom affiché inclut
  // la cote entre parenthèses, à retirer avant de l'utiliser comme
  // en-tête White/Black et nom de fichier de la bibliothèque NicLink.
  const raw = _reviewWhiteBlackFromTopBottom();
  const white = _stripRatingSuffix(raw.white);
  const black = _stripRatingSuffix(raw.black);
  const result = document.getElementById("gameover-result").textContent.trim() || "*";
  // Reconstruire le PGN enrichi
  let moves_pgn = "";
  for (let i = 0; i < reviewMoves.length; i++) {
    const m = reviewMoves[i];
    if (m.color === "white") moves_pgn += `${Math.floor(i/2)+1}. `;
    moves_pgn += m.san;
    const comment = _buildMoveComment(m);
    if (comment) moves_pgn += ` ${comment}`;
    moves_pgn += " ";
  }
  moves_pgn += result;
  // La valeur du select = "Stockfish-Pedagogique" ou "Humain-Club" etc.
  const saveType = document.getElementById("save-type")?.value || "Stockfish-Pedagogique";
  socket.emit("save_pgn_externe", {
    white, black, result, moves_pgn,
    save_type: saveType,
  });
}
// ── Flèches d'analyse post-partie : 3 meilleures lignes + coup joué
// (issue #335). "Coup joué" = le coup réellement joué DEPUIS la position
// affichée (reviewMoves[reviewIdx]), pas celui qui y a mené — comme sur
// lichess.org, les flèches représentent les options pour LE TRAIT en
// cours sur la position visible, plus ce qui a été choisi.
let _reviewArrowsEnabled = true;   // mémorisé en config (show_review_arrows), défaut coché
let _reviewLinesCache    = {};     // fen -> {lines, error} — mémoire côté client en plus du cache serveur
let _reviewLinesPending  = {};     // fen -> true si une requête est en vol

function reviewToggleArrows(checked) {
  _reviewArrowsEnabled = !!checked;
  socket.emit("config_save", { show_review_arrows: _reviewArrowsEnabled });
  _reviewUpdateArrows();
}

function _reviewClearArrowsUI() {
  clearReviewArrows();
  const status = document.getElementById("review-arrows-status");
  const legend = document.getElementById("review-arrows-legend");
  const list   = document.getElementById("review-arrows-list");
  if (status) { status.style.display = "none"; status.textContent = ""; }
  if (legend) legend.style.display = "none";
  if (list)   list.innerHTML = "";
}

// Issue #341 : évaluation toujours du point de vue des Blancs — "#N" pour
// un mat des Blancs, "-#N" pour un mat des Noirs (jamais converti en
// centipions), sinon les pions signés à deux décimales. `line.score_text`
// est déjà formaté ainsi côté serveur (review_multipv.py,
// format_eval_blancs()) — utilisé en priorité ; secours local si absent
// (ex. données injectées par un test e2e sans passer par le serveur).
function _reviewFormatScore(line) {
  if (line.score_text != null) return line.score_text;
  if (line.mate != null) return (line.mate > 0 ? "#" : "-#") + Math.abs(line.mate);
  if (line.cp   != null) {
    const v = (line.cp / 100).toFixed(2);
    return (line.cp > 0 ? "+" : "") + v;
  }
  return "?";
}

function _reviewRenderLinesList(lines, playedUci, playedSan) {
  const list   = document.getElementById("review-arrows-list");
  const legend = document.getElementById("review-arrows-legend");
  if (!list) return;
  list.innerHTML = "";
  if (!lines || !lines.length) {
    if (legend) legend.style.display = "none";
    return;
  }
  if (legend) legend.style.display = "flex";
  // Issue #352, point 5 : même règle que les flèches sur l'échiquier —
  // une ligne 2/3 hors de l'écart commun n'est pas listée non plus (elle
  // n'est pas une recommandation si elle est nettement inférieure à la
  // meilleure).
  lines.slice(0, 3).forEach((line, i) => {
    if (!_reviewLineWithinGap(line, i)) return;
    const li = document.createElement("li");
    li.style.color = REVIEW_ARROW_COLORS[i];
    li.textContent = `${i + 1}. ${line.san || line.move} (${_reviewFormatScore(line)})`;
    if (playedUci && line.move === playedUci) {
      const tag = document.createElement("span");
      tag.className = "review-arrow-played-tag";
      tag.textContent = " — " + t("game.legende.fleche_jouee");
      li.appendChild(tag);
    }
    list.appendChild(li);
  });
  if (playedUci) {
    const li = document.createElement("li");
    li.style.color = REVIEW_ARROW_PLAYED_COLOR;
    li.textContent = `${t("game.legende.fleche_jouee")} : ${playedSan || playedUci}`;
    list.appendChild(li);
  }
}

function _reviewApplyLinesResult(result, playedUci, playedSan) {
  const status = document.getElementById("review-arrows-status");
  if (!result || result.error || !result.lines || !result.lines.length) {
    clearReviewArrows();
    const legend = document.getElementById("review-arrows-legend");
    const list   = document.getElementById("review-arrows-list");
    if (legend) legend.style.display = "none";
    if (list)   list.innerHTML = "";
    if (status) {
      // Issue #351, point 0c : une position terminale (mat/pat) n'a tout
      // simplement aucun coup à calculer — ce n'est pas un problème moteur,
      // le message générique ne reste donc que pour un vrai échec du moteur
      // (result.terminal absent/null).
      const terminalKey = result && result.terminal === "checkmate" ? "game.label.fleches_mat"
        : result && result.terminal === "stalemate" ? "game.label.fleches_pat"
        : "game.label.fleches_indisponibles";
      status.textContent = t(terminalKey);
      status.style.display = "block";
    }
    return;
  }
  if (status) status.style.display = "none";
  drawReviewArrows(result.lines, playedUci);
  _reviewRenderLinesList(result.lines, playedUci, playedSan);
}

// Issue #341 : met à jour la barre d'évaluation verticale de l'écran
// d'analyse à partir du même résultat déjà calculé que les flèches/légende
// (jamais un second calcul moteur) — `result` peut être null (calcul en
// cours ou pas encore demandé) ou le résultat en cache pour `fen`
// ({lines, error, terminal, bar_fraction, bar_text}). Indépendante de la
// case « Afficher les flèches » (_reviewArrowsEnabled) : appelée à chaque
// fois, que la case soit cochée ou non.
// Issue #345 : plus de garde sur `_gameSource === "lichess"` ici — cette
// fonction n'est de toute façon jamais atteinte pendant une partie Lichess
// EN COURS (écran d'analyse accessible uniquement depuis l'état serveur
// `game_over`, voir socket.on("app_state")) ; la garde #341/#333 d'origine
// visait cette seule règle de fair-play, pas l'écran d'analyse une fois la
// partie terminée — où la barre doit au contraire toujours être présente,
// comme pour toute autre source (#342 lance désormais l'analyse d'office
// pour une partie Lichess terminée aussi).
function _reviewUpdateEvalBar(result, fen) {
  const bar = document.getElementById("review-eval-bar");
  if (!bar) return;
  if (!fen) {
    bar.style.display = "none";
    return;
  }
  bar.style.display = "flex";
  bar.classList.toggle("review-eval-bar-flipped", _boardFlipped);
  const whiteSeg   = document.getElementById("review-eval-bar-white");
  const blackSeg   = document.getElementById("review-eval-bar-black");
  const labelWhite = document.getElementById("review-eval-bar-label-white");
  const labelBlack = document.getElementById("review-eval-bar-label-black");

  if (!result || result.bar_fraction === null || result.bar_fraction === undefined) {
    bar.classList.add("review-eval-bar-neutral");
    if (whiteSeg)   whiteSeg.style.flexGrow   = "1";
    if (blackSeg)   blackSeg.style.flexGrow   = "1";
    if (labelWhite) labelWhite.textContent    = "";
    if (labelBlack) labelBlack.textContent    = "";
    const attente = t("game.label.calcul_en_cours");
    bar.title = attente;
    bar.setAttribute("aria-label", attente);
    return;
  }

  bar.classList.remove("review-eval-bar-neutral");
  const frac = Math.max(0, Math.min(1, result.bar_fraction));
  if (whiteSeg) whiteSeg.style.flexGrow = String(Math.max(0.0001, frac));
  if (blackSeg) blackSeg.style.flexGrow = String(Math.max(0.0001, 1 - frac));
  const texte = result.bar_text || "";
  // Le chiffre figure seulement côté du camp qui gagne (issue #341 point 3).
  if (labelWhite) labelWhite.textContent = frac >= 0.5 ? texte : "";
  if (labelBlack) labelBlack.textContent = frac <  0.5 ? texte : "";
  const titre = t("game.eval_bar.titre", { score: texte || "0.00" });
  bar.title = titre;
  bar.setAttribute("aria-label", titre);
}

// Demande/affiche les flèches, la légende ET la barre d'évaluation pour la
// position actuellement affichée — appelé depuis renderReview() à chaque
// changement de coup. Calcul à la demande avec mémoire des résultats déjà
// calculés (fen déjà en cache = aucune requête réseau) ; sinon indicateur
// "calcul…" immédiat puis demande serveur avec préchargement des positions
// voisines. Issue #341 : la récupération/la barre ne dépendent PAS de la
// case « Afficher les flèches » (_reviewArrowsEnabled) — seules les
// flèches et la légende en dépendent, pour que la barre reste utile même
// quand on les masque (ex. défilement rapide des coups).
function _reviewUpdateArrows() {
  const fen = reviewFens[reviewIdx];
  if (!fen) { _reviewClearArrowsUI(); _reviewUpdateEvalBar(null, fen); return; }
  const playedMove = reviewMoves[reviewIdx]; // coup joué DEPUIS cette position
  const playedUci  = playedMove ? playedMove.uci : null;
  const playedSan  = playedMove ? playedMove.san : null;

  const cached = _reviewLinesCache[fen];
  if (cached) {
    if (_reviewArrowsEnabled) _reviewApplyLinesResult(cached, playedUci, playedSan);
    else _reviewClearArrowsUI();
    _reviewUpdateEvalBar(cached, fen);
    return;
  }

  if (_reviewArrowsEnabled) {
    clearReviewArrows();
    const status = document.getElementById("review-arrows-status");
    const legend = document.getElementById("review-arrows-legend");
    const list   = document.getElementById("review-arrows-list");
    if (legend) legend.style.display = "none";
    if (list)   list.innerHTML = "";
    if (status) { status.textContent = t("game.label.calcul_en_cours"); status.style.display = "block"; }
  } else {
    _reviewClearArrowsUI();
  }
  _reviewUpdateEvalBar(null, fen); // état neutre pendant le calcul

  if (!_reviewLinesPending[fen]) {
    _reviewLinesPending[fen] = true;
    socket.emit("review_request_lines", {
      fen,
      prev_fen: reviewFens[reviewIdx - 1] || null,
      next_fen: reviewFens[reviewIdx + 1] || null,
    });
  }
}

socket.on("review_lines_result", (data) => {
  if (!data || !data.fen) return;
  const fen = data.fen;
  const result = {
    lines: data.lines || [], error: data.error || null,
    terminal: data.terminal || null,
    bar_fraction: (data.bar_fraction === undefined) ? null : data.bar_fraction,
    bar_text: data.bar_text || null,
  };
  _reviewLinesCache[fen] = result;
  delete _reviewLinesPending[fen];
  // Ignoré si la position affichée a changé depuis la demande (issue #335/
  // #338 — "un résultat arrivé tard pour une autre position n'est jamais
  // affiché") : le résultat reste en cache pour une prochaine visite de
  // cette position (flèches, légende ET barre).
  if (reviewFens[reviewIdx] !== fen) return;
  const playedMove = reviewMoves[reviewIdx];
  if (_reviewArrowsEnabled) {
    _reviewApplyLinesResult(result, playedMove ? playedMove.uci : null, playedMove ? playedMove.san : null);
  } else {
    _reviewClearArrowsUI();
  }
  _reviewUpdateEvalBar(result, fen);
});

function reviewPrev() {
  if (reviewIdx > 0) { reviewIdx--; renderReview(); }
}
function reviewNext() {
  if (reviewIdx < reviewFens.length - 1) { reviewIdx++; renderReview(); }
}
// ── Autoplay ─────────────────────────────────────────────────────────────

function _setAutoPlayIcon(playing) {
  const icon = document.getElementById("btn-autoplay-icon");
  if (!icon) return;
  if (playing) {
    // Icône pause : deux rectangles
    icon.innerHTML = '<rect x="5" y="4" width="4" height="16"/><rect x="15" y="4" width="4" height="16"/>';
  } else {
    // Icône play : triangle
    icon.innerHTML = '<polygon points="6,4 20,12 6,20"/>';
  }
}
function _stopAutoPlay() {
  if (_autoPlayTimer) { clearInterval(_autoPlayTimer); _autoPlayTimer = null; }
  _setAutoPlayIcon(false);
}
function toggleAutoPlay() {
  if (_autoPlayTimer) {
    _stopAutoPlay();
    return;
  }
  const btn    = document.getElementById("btn-autoplay");
  const slider = document.getElementById("autoplay-speed");
  const delay  = slider ? parseFloat(slider.value) * 1000 : 2000; // gauche=0.2s rapide, droite=5s lent
  _setAutoPlayIcon(true);
  _autoPlayTimer = setInterval(() => {
    if (reviewIdx < reviewFens.length - 1) {
      reviewIdx++;
      renderReview();
    } else {
      _stopAutoPlay();
    }
  }, delay);
}
// ── Symbole qualité sur l'échiquier (style Lichess) ──────────────────────

const QUALITE_GLYPH = {
  "bon":         { sym: "✓",  bg: "#5d8f3f", fg: "#fff" },
  "imprecision": { sym: "?!", bg: "#e6a117", fg: "#fff" },
  "erreur":      { sym: "?",  bg: "#d44b1a", fg: "#fff" },
  "blunder":     { sym: "??", bg: "#8b0086", fg: "#fff" },
};

function showQualiteGlyph(squareId, qualite) {
  const sq = document.getElementById("sq-" + squareId);
  if (!sq) return;
  removeQualiteGlyph();
  const g = QUALITE_GLYPH[qualite];
  if (!g) return;
  const badge = document.createElement("div");
  badge.id = "qualite-glyph";
  badge.style.position     = "absolute";
  badge.style.top          = "2px";
  badge.style.right        = "2px";
  badge.style.width        = "38%";
  badge.style.height       = "38%";
  badge.style.borderRadius = "50%";
  badge.style.background   = g.bg;
  badge.style.color        = g.fg;
  badge.style.display      = "flex";
  badge.style.alignItems   = "center";
  badge.style.justifyContent = "center";
  badge.style.fontSize     = "clamp(7px, 1.8cqw, 13px)";
  badge.style.fontWeight   = "bold";
  badge.style.lineHeight   = "1";
  badge.style.pointerEvents = "none";
  badge.style.zIndex       = "10";
  badge.style.boxShadow    = "0 1px 4px rgba(0,0,0,0.6)";
  badge.style.letterSpacing = "-0.5px";
  badge.textContent = g.sym;
  sq.appendChild(badge);
}

function removeQualiteGlyph() {
  const old = document.getElementById("qualite-glyph");
  if (old) old.remove();
}

function showReviewBestMove() {
  if (reviewIdx === 0 || !_isAnalysed) return;
  const m = reviewMoves[reviewIdx - 1];
  if (!m || !m.best_move) return;
  // Afficher la flèche meilleur coup sur l'échiquier
  const [lFrom, lTo] = uciToCoords(m.uci || "");
  const [bFrom, bTo] = uciToCoords(m.best_move);
  renderBoard(reviewFens[reviewIdx], lFrom, lTo, bFrom, bTo, null, null);
  // Afficher le SAN du meilleur coup si disponible
  const sanEl = document.getElementById("review-best-move-san");
  if (sanEl) {
    sanEl.textContent = m.best_move;
    sanEl.style.display = "block";
  }
}

function _updateReviewBestMoveBtn() {
  // La ligne reste toujours affichée (place réservée) pour que la navigation
  // (boutons Précédent/Suivant) ne se déplace jamais quand ce bouton
  // apparaît ou disparaît d'un coup à l'autre (issue #332) — seul l'état
  // actif/grisé du bouton change.
  const row = document.getElementById("review-best-move-row");
  const sanEl = document.getElementById("review-best-move-san");
  const btn = document.getElementById("btn-review-best");
  if (!row) return;
  if (sanEl) { sanEl.style.display = "none"; sanEl.textContent = ""; }
  const m = (_isAnalysed && reviewIdx > 0) ? reviewMoves[reviewIdx - 1] : null;
  const hasBest = m && m.best_move && m.best_move !== (m.uci || "");
  const hasSeqRv = m && m.punishment_line && m.punishment_line.length > 0;
  const btnSeqRv = document.getElementById("btn-rv-sequence");
  if (btnSeqRv) {
    btnSeqRv.style.display = hasSeqRv ? "block" : "none";
    btnSeqRv.disabled = !hasSeqRv;
  }
  if (btn) {
    btn.disabled = !hasBest;
    btn.style.opacity = hasBest ? "1" : "0.4";
    btn.style.pointerEvents = hasBest ? "auto" : "none";
  }
}
function renderReview() {
  const fen = reviewFens[reviewIdx];
  let from = null, to = null, toSquare = null;
  if (reviewIdx > 0) {
    const m = reviewMoves[reviewIdx - 1];
    if (m && m.uci) {
      [from, to] = uciToCoords(m.uci);
      toSquare = to;
    }
  }
  renderBoard(fen, from, to, null, null, null, null);

  // Afficher le symbole qualité sur la case de destination si partie analysée
  removeQualiteGlyph();
  if (_isAnalysed && reviewIdx > 0 && toSquare) {
    const m = reviewMoves[reviewIdx - 1];
    if (m && m.qualite && m.qualite !== "bon") {
      showQualiteGlyph(toSquare, m.qualite);
    }
  }

  const moveInfo = document.getElementById("review-move-info");
  const moveSan  = document.getElementById("review-move-san");
  if (reviewIdx === 0) {
    if (moveInfo) moveInfo.textContent = t("common.position_initiale");
    if (moveSan)  moveSan.textContent  = "";
  } else {
    const m = reviewMoves[reviewIdx - 1];
    if (moveInfo) moveInfo.textContent = t("common.coup_num", {n: reviewIdx});
    if (moveSan)  moveSan.textContent  = m ? m.san : "";
  }
  renderHistory(reviewIdx);
  _updateReviewBestMoveBtn();
  _reviewUpdateArrows();
}
// ── Analyse — panneau IA (drawer rétractable, conversation multi-tours, issue #196) ──

let _analyseLlmHistory = [];   // [{role:'user'|'assistant', content:str}] — variable module, pas de persistance entre sessions
let _analyseLlmOpen    = false;
let _analyseLlmBusy    = false;

function analyseLlmSetToggleVisible(visible) {
  const btn = document.getElementById("analyse-llm-toggle");
  if (btn) btn.style.display = visible ? "flex" : "none";
  if (!visible && _analyseLlmOpen) analyseLlmToggle();  // referme le drawer si l'écran Analyse se quitte
}

function analyseLlmToggle() {
  _analyseLlmOpen = !_analyseLlmOpen;
  const drawer = document.getElementById("analyse-llm-drawer");
  if (drawer) drawer.style.display = _analyseLlmOpen ? "flex" : "none";
}

function analyseLlmBuildContext() {
  const fen  = reviewFens[reviewIdx] || "";
  const move = (reviewIdx > 0 && reviewMoves[reviewIdx - 1]) ? (reviewMoves[reviewIdx - 1].san || "") : "";
  let pgn = "";
  for (let i = 0; i < reviewMoves.length; i++) {
    const m = reviewMoves[i];
    if (m.color === "white") pgn += `${Math.floor(i / 2) + 1}. `;
    pgn += `${m.san} `;
  }
  return { fen, move: move.trim(), pgn: pgn.trim() };
}

function stripMarkdownForChat(text) {
  if (!text) return "";
  return text
    .replace(/^#{1,6}\s*/gm, "")       // titres #
    .replace(/\*\*(.+?)\*\*/g, "$1")   // gras **
    .replace(/__(.+?)__/g, "$1")       // gras __
    .replace(/\*(.+?)\*/g, "$1")       // italique *
    .replace(/_(.+?)_/g, "$1")         // italique _
    .replace(/^[ \t]*[-*+]\s+/gm, "")  // puces de liste
    .replace(/\n{3,}/g, "\n\n")        // sauts de ligne multiples
    .trim();
}

function _analyseLlmRenderBubble(role, text) {
  const history = document.getElementById("analyse-llm-history");
  if (!history) return;
  const empty = document.getElementById("analyse-llm-empty");
  if (empty) empty.style.display = "none";
  const bubble = document.createElement("div");
  const isUser = role === "user";
  bubble.style.cssText = `background:${isUser ? "#e8f0f8" : "#dcecdc"}; border-radius:8px; padding:8px 12px; align-self:${isUser ? "flex-end" : "flex-start"}; max-width:88%; font-size:0.85rem; color:#1a2a3a; white-space:pre-wrap;`;
  bubble.textContent = text;
  history.appendChild(bubble);
  history.scrollTop = history.scrollHeight;
}

function analyseLlmClear() {
  _analyseLlmHistory = [];
  const history = document.getElementById("analyse-llm-history");
  if (history) history.innerHTML = '<div id="analyse-llm-empty" style="color:#778; font-size:0.82rem; text-align:center; padding:20px 8px;" data-i18n="analyse_llm.vide">Posez une question sur la position affichée.</div>';
  i18n.applyToDOM();
}

function analyseLlmSend() {
  if (_analyseLlmBusy) return;
  const input = document.getElementById("analyse-llm-input");
  if (!input || !input.value.trim()) return;
  const question = input.value.trim();
  input.value = "";
  _analyseLlmHistory.push({ role: "user", content: question });
  _analyseLlmRenderBubble("user", question);

  _analyseLlmBusy = true;
  const sendBtn = document.getElementById("analyse-llm-send-btn");
  if (sendBtn) sendBtn.disabled = true;
  const spinner = document.getElementById("analyse-llm-spinner");
  if (spinner) spinner.style.display = "flex";

  socket.emit("analyse_llm_ask", {
    messages: _analyseLlmHistory,
    context: analyseLlmBuildContext(),
    language: i18n.locale(),
  });
}

function _analyseLlmDone() {
  _analyseLlmBusy = false;
  const sendBtn = document.getElementById("analyse-llm-send-btn");
  if (sendBtn) sendBtn.disabled = false;
  const spinner = document.getElementById("analyse-llm-spinner");
  if (spinner) spinner.style.display = "none";
}

socket.on("analyse_llm_response", (data) => {
  const text = stripMarkdownForChat((data && data.text) || "");
  if (text) {
    _analyseLlmHistory.push({ role: "assistant", content: text });
    _analyseLlmRenderBubble("assistant", text);
  }
  _analyseLlmDone();
});

socket.on("analyse_llm_error", (data) => {
  const key = (data && data.error === "no_api_key") ? "analyse_llm.erreur_no_api" : "analyse_llm.erreur";
  afficherToast(t(key), "warning");
  _analyseLlmDone();
});

document.addEventListener("DOMContentLoaded", () => {
  const inp = document.getElementById("analyse-llm-input");
  if (inp) inp.addEventListener("keydown", e => { if (e.key === "Enter") analyseLlmSend(); });
});

// ── Import PGN ────────────────────────────────────────────────────────────

function loadPgnFile(event) {
  const file = event.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = (e) => {
    parsePgn(e.target.result);
  };
  reader.readAsText(file);
}

function toggleCollerPgn() {
  document.getElementById('coller-pgn-zone').classList.toggle('is-open');
}

function chargerPgnColle() {
  const pgn = document.getElementById('coller-pgn-input').value.trim();
  if (!pgn) { alert(t('error.pgn_vide') || 'Zone PGN vide.'); return; }
  // Masquer la zone après chargement
  document.getElementById('coller-pgn-zone').classList.remove('is-open');
  document.getElementById('coller-pgn-input').value = '';
  parsePgn(pgn);
}

function parsePgn(pgn) {
  try {
    const chess = new Chess();
    if (!chess.load_pgn(pgn)) {
      alert(t("error.pgn_non_reconnu"));
      return;
    }
    // Extraire les métadonnées
    const headers = chess.header();
    // Issue #349, partie 1, point 2 : cotes WhiteElo/BlackElo du PGN
    // (écrites par build_pgn_headers côté serveur quand Lichess les
    // fournit), affichées dans le même format que partout ailleurs —
    // jamais recalculées ni devinées, absentes si l'en-tête l'est aussi
    // (parseInt("", 10) -> NaN, donc pas un nombre -> aucun suffixe).
    const whiteElo = parseInt(headers.WhiteElo, 10);
    const blackElo = parseInt(headers.BlackElo, 10);
    const white  = _localPlayerName(headers.White, "config.blancs") + _lichessRatingSuffix(whiteElo, false);
    const black  = _localPlayerName(headers.Black, "config.noirs") + _lichessRatingSuffix(blackElo, false);
    const result = headers.Result || "*";
    // Issue #451 : oriente l'échiquier avec les Noirs en bas si le joueur
    // Noir de l'en-tête est l'utilisateur (nom AlChess configuré OU pseudo
    // Lichess connu, voir _reviewRegisterKnownName) et pas le joueur Blanc
    // — Blancs en bas dans tous les autres cas (aucun des deux ne
    // correspond, les deux correspondent, ou en-tête absent), comme avant
    // cette issue. Recalculé à CHAQUE chargement de PGN (coller, fichier,
    // bibliothèque, "Mes parties AlChess", classeur — seul chemin :
    // parsePgn(), voir #440) ; un retournement manuel fait ensuite par
    // l'utilisateur (bouton de retournement) reste respecté tant qu'aucun
    // autre PGN n'est chargé.
    const whiteIsUser = _reviewNameMatchesUser(headers.White);
    const blackIsUser = _reviewNameMatchesUser(headers.Black);
    _boardFlipped = blackIsUser && !whiteIsUser;
    buildBoard();
    const flipBtnPgn = document.getElementById("btn-flip");
    if (flipBtnPgn) flipBtnPgn.title = t(_boardFlipped ? "game.flip_blancs" : "game.flip_noirs");
    // Issue #421, point 4 : en-têtes d'origine conservés tels quels (White/
    // Black/Result restent toujours recalculés selon l'orientation réelle
    // de l'échiquier, voir _reviewWhiteBlackFromTopBottom) — jamais une
    // valeur absente du PGN chargé.
    const pgnHeaders = {};
    for (const k of ["Event", "Site", "Date", "TimeControl", "WhiteElo", "BlackElo"]) {
      if (headers[k]) pgnHeaders[k] = headers[k];
    }
    _reviewPgnHeaders = pgnHeaders;
    // Issue #440 : un PGN chargé depuis l'écran de révision déjà ouvert
    // (coller, fichier, bibliothèque, "Mes parties AlChess", classeur) ne
    // passe jamais par socket.on("app_state")/state==="game_over" ci-dessus
    // (seul chemin qui réinitialisait _lichessRatedInfo/_gameSource) — sans
    // ce reset, la ligne « classée/amicale — nouvelle cote » d'une partie
    // Lichess précédente restait affichée pour un PGN sans rapport. Jamais
    // réaffichée tant qu'un nouvel état "game_over" source Lichess ne la
    // fournit pas à nouveau (voir socket.on("lichess_new_rating") : no-op
    // si _lichessRatedInfo est null).
    _lichessRatedInfo = null;
    _lichessRenderRatedInfo();
    _gameSource = "externe";
    // Reconstruire les FEN et la liste des coups — chess2 repart de la même
    // position de départ que `chess` (balise [FEN] du PGN si présente,
    // ex. partie collée commençant par les Noirs), sinon la position de
    // départ standard ne vaut que pour une partie normale.
    const history  = chess.history({ verbose: true });
    const startFen = chess.header().FEN || undefined;
    const chess2   = startFen ? new Chess(startFen) : new Chess();
    // FEN complet (tour, roque...), pas la seule disposition des pièces :
    // l'écran d'analyse envoie ces positions au moteur pour les flèches
    // des meilleurs coups (#335), qui a besoin du bon camp au trait —
    // issue #338.
    const fens    = [chess2.fen()];
    const moves   = [];
    // Extraire les commentaires de la ligne principale depuis le PGN brut —
    // jamais ceux des variantes RAV (issue #430 : _stripPgnRavVariations
    // retire ces dernières au préalable, sans quoi allComments se décale
    // par rapport à history() dès le premier coup fautif commenté).
    const commentRegex = /\{([^}]*)\}/g;
    const allComments = [];
    let cm;
    const mainlinePgn = _stripPgnRavVariations(pgn);
    while ((cm = commentRegex.exec(mainlinePgn)) !== null) {
      allComments.push(cm[1].trim());
    }

    for (let i = 0; i < history.length; i++) {
      const m = history[i];
      const comment = allComments[i] || "";
      // Issue #430 : lue depuis le texte de qualité réellement écrit par
      // AlChess ("?!"/"?"/"??"/"✓" + "Ncp"), jamais une estimation basée
      // sur "!"/"!!" (symboles jamais utilisés ici) — voir
      // _qualiteDeltaFromCommentText.
      const { qualite: qualiteLue, delta_cp } = _qualiteDeltaFromCommentText(comment);
      const qualite = qualiteLue || "bon";
      // Issue #421, point 2 : horloge déjà présente dans le PGN chargé
      // (ex. export Lichess) — conservée telle quelle, jamais recalculée
      // ni perdue à l'analyse/l'export suivants (clk=null si absente).
      const clk = _extractPgnTag(comment, "clk");
      // Issue #430 : évaluation déjà présente (si le PGN provient d'un
      // export AlChess) — conservée elle aussi, pour qu'un réexport sans
      // relance d'analyse (dejaAnalyse=true ci-dessous) n'écrive pas un
      // PGN amputé de ses "[%eval]".
      const { eval_cp, eval_mate } = _parseEvalTagValue(_extractPgnTag(comment, "eval"));
      // Issue #434, point 2 : note arbitre déjà présente (ré-ouverture
      // d'un PGN déjà annoté) — conservée telle quelle, sans jamais
      // perturber la détection ci-dessus (delta_cp reste lu indépendamment
      // de ce texte, voir _qualiteDeltaFromCommentText).
      const arbiter_text = _extractArbiterNoteText(comment);
      moves.push({
        san: m.san, uci: m.from + m.to + (m.promotion || ""),
        color: m.color === "w" ? "white" : "black",
        qualite, delta_cp, clk, eval_cp, eval_mate, arbiter_text,
      });
      chess2.move(m);
      fens.push(chess2.fen());
    }
    // Peupler la révision
    reviewFens  = fens;
    reviewMoves = moves;
    reviewIdx   = fens.length - 1;
    _basketSource = "Analyse";
    _analyseEmpty = false;
    // Détecter si la partie est déjà analysée, pour ne jamais relancer
    // inutilement un calcul déjà fait (issue #342) : TOUS les coups doivent
    // porter un texte de qualité reconnu avec sa perte chiffrée (issue
    // #430 — un seul coup au format non reconnu, ou un comptage de
    // commentaires qui ne correspond pas au nombre de coups, invalide toute
    // la partie plutôt que d'afficher un mélange marques fraîches/anciennes
    // ou mal alignées).
    const dejaAnalyse = allComments.length === history.length && moves.every(m => m.delta_cp !== null);
    _isAnalysed = dejaAnalyse || moves.some(m => m.qualite && m.qualite !== "bon");
    // Afficher les noms (issue #345 : selon l'orientation réelle de
    // l'échiquier, pas toujours "Noir en haut" — _boardFlipped vient d'être
    // recalculé ci-dessus selon le camp de l'utilisateur dans l'en-tête,
    // issue #451).
    _reviewSetTopBottomNames(white, black);
    document.getElementById("gameover-title").textContent  = t("game.revision_pgn");
    document.getElementById("gameover-result").textContent = result;
    document.getElementById("rv-game-info").textContent    = `${white} vs ${black}`;
    _setNavControls(true);
    renderReview();
    _updateActionButtons();

    const btnVider = document.getElementById("btn-vider-analyse");
    if (btnVider) btnVider.style.display = "inline-block";

    // Lancement automatique de l'analyse complète (issue #342) — jamais
    // pour une partie Lichess en cours (architecturalement impossible ici,
    // "Coller PGN"/bibliothèque ne sont accessibles que sur l'écran
    // d'analyse) ; un PGN copié depuis Lichess reste au contraire le cas
    // d'usage visé par cette issue (Alain l'a constaté sans analyse).
    _reviewMaybeAutoAnalyse(false);
  } catch(e) {
    alert("Erreur lors du parsing PGN : " + e.message);
  }
}

// ── Bibliothèque PGN personnelle (écran Analyse de partie, issue #194) ──────

function _pgnLibEsc(str) {
  return esc(str);
}

function pgnLibSelectTab(tab) {
  _pgnLibActiveTab = tab;
  const aBtn = document.getElementById("analyse-tab-alchess-btn");
  const lBtn = document.getElementById("analyse-tab-library-btn");
  const aContent = document.getElementById("analyse-tab-alchess-content");
  const lContent = document.getElementById("analyse-tab-library-content");
  if (aBtn) { aBtn.style.background = tab === "alchess" ? "#e94560" : "#c2d4e8"; aBtn.style.color = tab === "alchess" ? "white" : "#3a5a7a"; }
  if (lBtn) { lBtn.style.background = tab === "library" ? "#e94560" : "#c2d4e8"; lBtn.style.color = tab === "library" ? "white" : "#3a5a7a"; }
  if (aContent) aContent.style.display = tab === "alchess" ? "flex" : "none";
  if (lContent) lContent.style.display = tab === "library" ? "flex" : "none";
  if (tab === "library") {
    if (!_pgnLibCollectionsLoaded) {
      socket.emit("pgn_lib_list_collections", {});
    } else {
      pgnLibRenderCollectionsSelect();
      pgnLibRenderGamesList();
    }
  }
}

function pgnLibRenderCollectionsSelect() {
  const sel = document.getElementById("pgn-lib-collection-select");
  if (!sel) return;
  if (_pgnLibCollections.length === 0) {
    sel.innerHTML = `<option value="">${t("pgn_lib.select.vide")}</option>`;
    sel.disabled = true;
    return;
  }
  sel.disabled = false;
  sel.innerHTML = _pgnLibCollections.map(c =>
    `<option value="${_pgnLibEsc(c.id)}" ${c.id === _pgnLibActiveCollectionId ? "selected" : ""}>${_pgnLibEsc(c.name)} (${c.game_count})</option>`
  ).join("");
}

function pgnLibRenderGamesList() {
  const list = document.getElementById("pgn-lib-games-list");
  if (!list) return;
  if (_pgnLibGames.length === 0) {
    list.innerHTML = `<div class="pgn-lib-empty">${t("pgn_lib.liste_vide")}</div>`;
    return;
  }
  list.innerHTML = _pgnLibGames.map(g => `
    <div class="pgn-lib-game-row" onclick="pgnLibLoadGame(${g.index})"
      onmouseover="this.style.background='#a0b8d0'" onmouseout="this.style.background='#c2d4e8'"
      style="cursor:pointer; padding:6px 8px; border-radius:4px; background:#c2d4e8; font-size:0.78rem; color:#1a2a3a; line-height:1.4;">
      <div style="font-weight:bold;">${_pgnLibEsc(g.white)} — ${_pgnLibEsc(g.black)}</div>
      <div style="color:#3a5a7a;">${_pgnLibEsc(g.date)} · ${_pgnLibEsc(g.result)}${g.event ? " · " + _pgnLibEsc(g.event) : ""}</div>
    </div>
  `).join("");
}

function pgnLibSelectCollection(id) {
  _pgnLibActiveCollectionId = id;
  _pgnLibGames = [];
  pgnLibRenderGamesList();
  if (id) socket.emit("pgn_lib_list_games", { collection_id: id });
}

function pgnLibOpenCreateModal() {
  document.getElementById("modal-title").textContent = t("pgn_lib.modal.creer_titre");
  const sub = document.getElementById("modal-subtitle");
  if (sub) sub.textContent = "";
  const inputRow = document.getElementById("modal-input-row");
  const input = document.getElementById("modal-input");
  if (inputRow) inputRow.style.display = "block";
  if (input) input.placeholder = t("pgn_lib.modal.creer_placeholder");
  const btn = document.getElementById("modal-confirm");
  btn.textContent = t("pgn_lib.modal.creer_confirmer");
  btn.className = "btn btn-reprendre";
  btn.onclick = () => {
    const name = (input?.value || "").trim();
    if (!name) return;
    fermerModal();
    _pgnLibCreating = true;
    _pgnLibPrevIds = new Set(_pgnLibCollections.map(c => c.id));
    socket.emit("pgn_lib_create_collection", { name });
  };
  const std  = document.getElementById("modal-btns-standard");
  const coul = document.getElementById("modal-btns-couleur");
  if (std)  std.style.display  = "flex";
  if (coul) coul.style.display = "none";
  document.getElementById("modal-overlay").classList.add("open");
  setTimeout(() => input?.focus(), 50);
}

function pgnLibConfirmDelete() {
  if (!_pgnLibActiveCollectionId) return;
  const coll = _pgnLibCollections.find(c => c.id === _pgnLibActiveCollectionId);
  const name = coll ? coll.name : "";
  document.getElementById("modal-title").textContent = t("pgn_lib.modal.supprimer_titre", { nom: name });
  const sub = document.getElementById("modal-subtitle");
  if (sub) sub.textContent = t("pgn_lib.modal.supprimer_sous");
  const btn = document.getElementById("modal-confirm");
  btn.textContent = t("pgn_lib.modal.supprimer_confirmer");
  btn.className = "btn btn-warning";
  const collectionId = _pgnLibActiveCollectionId;
  btn.onclick = () => {
    fermerModal();
    socket.emit("pgn_lib_delete_collection", { collection_id: collectionId });
    _pgnLibActiveCollectionId = "";
  };
  const std  = document.getElementById("modal-btns-standard");
  const coul = document.getElementById("modal-btns-couleur");
  if (std)  std.style.display  = "flex";
  if (coul) coul.style.display = "none";
  document.getElementById("modal-overlay").classList.add("open");
}

function pgnLibImportFile(event) {
  const file = event.target.files[0];
  event.target.value = ""; // permet de réimporter le même fichier ensuite
  if (!file) return;
  if (!_pgnLibActiveCollectionId) {
    afficherToast(t("pgn_lib.import_sans_collection"), "warning");
    return;
  }
  const reader = new FileReader();
  reader.onload = (e) => {
    const btn = document.getElementById("pgn-lib-import-btn");
    const spinner = document.getElementById("pgn-lib-import-spinner");
    if (btn) btn.style.display = "none";
    if (spinner) spinner.style.display = "flex";
    socket.emit("pgn_lib_import_pgn", { collection_id: _pgnLibActiveCollectionId, content: e.target.result });
  };
  reader.readAsText(file);
}

function pgnLibLoadGame(index) {
  if (!_pgnLibActiveCollectionId) return;
  socket.emit("pgn_lib_load_game", { collection_id: _pgnLibActiveCollectionId, index });
}

socket.on("pgn_lib_collections", (data) => {
  _pgnLibCollections = data.collections || [];
  _pgnLibCollectionsLoaded = true;
  if (_pgnLibCreating) {
    const fresh = _pgnLibCollections.find(c => !_pgnLibPrevIds.has(c.id));
    if (fresh) _pgnLibActiveCollectionId = fresh.id;
    _pgnLibCreating = false;
  }
  // Retombe sur la première collection dispo si l'active a été supprimée / n'existe plus
  if (_pgnLibActiveCollectionId && !_pgnLibCollections.some(c => c.id === _pgnLibActiveCollectionId)) {
    _pgnLibActiveCollectionId = "";
  }
  if (!_pgnLibActiveCollectionId && _pgnLibCollections.length > 0) {
    _pgnLibActiveCollectionId = _pgnLibCollections[0].id;
  }
  pgnLibRenderCollectionsSelect();
  if (_pgnLibActiveCollectionId) {
    socket.emit("pgn_lib_list_games", { collection_id: _pgnLibActiveCollectionId });
  } else {
    _pgnLibGames = [];
    pgnLibRenderGamesList();
  }
});

socket.on("pgn_lib_games", (data) => {
  if (data.import_result) {
    const btn = document.getElementById("pgn-lib-import-btn");
    const spinner = document.getElementById("pgn-lib-import-spinner");
    if (btn) btn.style.display = "";
    if (spinner) spinner.style.display = "none";
    const r = data.import_result;
    afficherToast(r.ok ? t("pgn_lib.import_ok", { n: r.imported }) : t("pgn_lib.import_echec"), r.ok ? "success" : "warning");
    // Rafraîchit le compteur de parties affiché dans le dropdown
    socket.emit("pgn_lib_list_collections", {});
  }
  if (data.collection_id !== _pgnLibActiveCollectionId) return;
  _pgnLibGames = data.games || [];
  pgnLibRenderGamesList();
});

socket.on("pgn_lib_game_loaded", (data) => {
  parsePgn(data.pgn);
});

socket.on("pgn_lib_error", (data) => {
  const btn = document.getElementById("pgn-lib-import-btn");
  const spinner = document.getElementById("pgn-lib-import-spinner");
  if (btn) btn.style.display = "";
  if (spinner) spinner.style.display = "none";
  afficherToast(data.message || t("pgn_lib.erreur_generique"), "warning");
});

// ── Init ──────────────────────────────────────────────────────────────────
socket.on("analyse_coup", (data) => {
  // Résultat tardif d'une analyse déjà abandonnée (autre partie chargée
  // depuis) — jamais appliqué à la partie actuellement affichée (#338/#342).
  if (data.gen !== undefined && data.gen !== _analyseGen) return;
  if (reviewMoves[data.index]) {
    reviewMoves[data.index].qualite          = data.qualite;
    reviewMoves[data.index].delta_cp         = data.delta_cp;
    // Issue #431 : vrai si ce coup fait perdre un mat forcé que la
    // position avait avant lui — voir qualiteAnnotation() ci-dessous.
    reviewMoves[data.index].mate_lost        = !!data.mate_lost;
    reviewMoves[data.index].best_move        = data.best_move;
    reviewMoves[data.index].punishment_line  = data.punishment_line || [];
    reviewMoves[data.index].fen_avant_coup   = data.fen_avant_coup  || null;
    // Issue #421, point 3 : évaluation après ce coup, point de vue des
    // Blancs — None/undefined si ce coup précis n'a pas pu être évalué
    // (jamais devinée, voir eval_cp/eval_mate côté serveur).
    reviewMoves[data.index].eval_cp          = data.eval_cp   ?? null;
    reviewMoves[data.index].eval_mate        = data.eval_mate ?? null;
    // Issue #424 : lignes brutes (get_multipv) de la position avant ce
    // coup — transmises telles quelles au serveur par telechargerPgn()
    // pour écrire les variantes d'un coup fautif (build_review_pgn()).
    reviewMoves[data.index].lines            = data.lines || [];
  }
  _reviewSetProgress(Math.round((data.index + 1) / data.total * 100));
  renderReview();
});

socket.on("analyse_terminee", (data) => {
  if (data.gen !== undefined && data.gen !== _analyseGen) return;
  _analyseActive        = false;
  _analyseInProgressKey = null;
  _isAnalysed = true;
  _reviewSetProgress("done");
  _updateActionButtons();
});

// Issue #423, passe 2 — émis seulement pour les coups perdant au moins un
// pion à l'issue de la passe 1 (server.py::on_analyser_pgn) : remplace
// entièrement l'entrée du coup (jamais un mélange marque/flèches à deux
// profondeurs différentes, règle #352), arrivent APRÈS "analyse_terminee"
// (passe 1), sans jamais le retarder.
socket.on("analyse_approfondissement_coup", (data) => {
  if (data.gen !== undefined && data.gen !== _analyseGen) return;
  if (reviewMoves[data.index]) {
    reviewMoves[data.index].qualite          = data.qualite;
    reviewMoves[data.index].delta_cp         = data.delta_cp;
    // Issue #431 : voir commentaire équivalent dans "analyse_coup" ci-dessus.
    reviewMoves[data.index].mate_lost        = !!data.mate_lost;
    reviewMoves[data.index].best_move        = data.best_move;
    reviewMoves[data.index].punishment_line  = data.punishment_line || [];
    reviewMoves[data.index].fen_avant_coup   = data.fen_avant_coup  || null;
    reviewMoves[data.index].eval_cp          = data.eval_cp   ?? null;
    reviewMoves[data.index].eval_mate        = data.eval_mate ?? null;
    // Issue #424 : remplace entièrement les lignes de la passe 1 par
    // celles de la passe 2 (profondeur 22), même règle que le reste de ce
    // coup (#352) — jamais un mélange des deux profondeurs.
    reviewMoves[data.index].lines            = data.lines || [];
  }
  _reviewSetDeepenProgress(Math.round((data.refine_index + 1) / data.refine_total * 100));
  renderReview();
});

socket.on("analyse_approfondissement_terminee", (data) => {
  if (data.gen !== undefined && data.gen !== _analyseGen) return;
  _reviewSetDeepenProgress(null);
});

// ── Séquence review ──────────────────────────────────────────────────────────

function jouerSequenceReview() {
  const m = reviewMoves[reviewIdx - 1];
  if (!m || !m.punishment_line || m.punishment_line.length === 0 || !m.fen_avant_coup) return;

  const btnSeq = document.getElementById("btn-rv-sequence");
  if (btnSeq) btnSeq.disabled = true;

  // Construire la liste des FENs à animer
  const fens = [];
  try {
    const game = new Chess(m.fen_avant_coup);
    // Rejouer le coup humain
    if (m.uci) {
      game.move({ from: m.uci.slice(0,2), to: m.uci.slice(2,4),
                  promotion: m.uci.length === 5 ? m.uci[4] : undefined });
    }
    fens.push(game.fen().split(" ")[0]);
    // Puis la séquence punitive
    for (const uci of m.punishment_line) {
      const ok = game.move({ from: uci.slice(0,2), to: uci.slice(2,4),
                              promotion: uci.length === 5 ? uci[4] : undefined });
      if (!ok) break;
      fens.push(game.fen().split(" ")[0]);
    }
  } catch(e) {
    console.error("jouerSequenceReview erreur:", e);
    if (btnSeq) btnSeq.disabled = false;
    return;
  }

  // Animer
  const ucis = [m.uci, ...m.punishment_line];
  let idx = 0;
  const baseFen = reviewFens[reviewIdx] || fens[0];
  function step() {
    if (idx >= fens.length) {
      setTimeout(() => {
        renderReview();
        if (btnSeq) btnSeq.disabled = false;
      }, 1500);
      return;
    }
    const fen = fens[idx];
    const uci = ucis[idx] || null;
    const [from, to] = uci ? uciToCoords(uci) : [null, null];
    renderBoard(fen, from, to, null, null, null, null);
    idx++;
    setTimeout(step, 1000);
  }
  step();
}


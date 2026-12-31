// app_lichess_puzzles.js — écran Lichess, problèmes (puzzles) : réglages
// (thème/phase/enchaînement, tableau de bord, compteurs du jour),
// échiquier virtuel dédié (_puzzle*), copie du FEN/analyse externe, et
// bilan de fin de séance (découpage d'app.js, issue #474, suite de #457 à
// #473). Pur déplacement depuis app.js — voir CHANGELOG-474.md.
//
// Règle permanente : app_lichess.js doit toujours être chargé AVANT ce
// fichier — `selectPuzzleModeLichess(_lichessPuzzleMode)` ci-dessous
// s'exécute au chargement de CE fichier et appelle aussitôt
// `_applyLichessPuzzleBoardState()` (définie plus bas dans ce fichier), qui
// lit `_lichessNetworkAvailable`, déclarée dans app_lichess.js. Garde :
// test_issue475_lichess_js_order_guard.py.

// Problèmes Lichess — le mode « Échiquier » exige l'échiquier physique,
// jamais le mode « Sur l'écran » (issue #365). Appelée au choix du mode
// (selectPuzzleModeLichess) et à chaque changement d'état de l'échiquier
// (_applyBoardBadge, déclenchée par board_ok/board_error/board_reconnecting)
// — aucun rechargement de page nécessaire.
function _applyLichessPuzzleBoardState() {
  const btn  = document.getElementById("btn-start-lichess-puzzle");
  const hint = document.getElementById("lichess-puzzle-board-hint");
  const needsBoard = _lichessPuzzleMode === "board" && !_boardOk;
  // Réseau indisponible (issue #368, partie 1) : grise le bouton dans les
  // deux modes (Échiquier ET Sur l'écran), mais n'affiche jamais le hint
  // "nécessite l'échiquier" pour cette cause — le bandeau réseau dédié
  // (lichess-network-banner) explique déjà cette cause-là.
  if (btn)  btn.disabled = needsBoard || !_lichessNetworkAvailable;
  if (hint) hint.classList.toggle("hidden", !needsBoard);
}

// Onglet « Puzzles Lichess » (issue #543, onglets #554) — même règle que
// _applyLichessCardState() (app_lichess.js) pour la carte Lichess : sans
// jeton Lichess enregistré, l'onglet se comporte exactement comme le
// bouton Parties en ligne (désactivé + même infobulle, jamais dupliquée).
// Issue #554 : DEUX instances de cet onglet dans le DOM (celui de
// #screen-mes-puzzles, qui y mène, et celui de #screen-config-lichess-
// puzzle lui-même) — toutes deux grisées ensemble, jamais une seule.
function _applyLichessPuzzleCardState() {
  document.querySelectorAll(".puzzles-tab-lichess").forEach((btn) => {
    btn.disabled = !_lichessHasToken;
    btn.title = _lichessHasToken ? "" : t("menu.lichess.requiert_jeton");
  });
}

// Réseau indisponible sur l'écran Puzzles (issue #543) — même mécanisme que
// _applyLichessNetworkState() (app_lichess.js) pour l'écran Parties en
// ligne, scopé à #screen-config-lichess-puzzle : bandeau fixe, liste des
// thèmes et commandes de lancement grisées, « Retour » toujours actif (pas
// de data-needs-network sur ce bouton).
function _lichessPuzzleApplyNetworkState() {
  const banner = document.getElementById("lichess-puzzle-network-banner");
  if (banner) banner.classList.toggle("hidden", _lichessNetworkAvailable);
  document.querySelectorAll("#screen-config-lichess-puzzle [data-needs-network]").forEach(el => {
    el.disabled = !_lichessNetworkAvailable;
  });
  // La liste des thèmes est reconstruite dynamiquement (_lichessPuzzleRenderThemeOptions)
  // — ses boutons (étoile + sélection de chaque ligne) ne portent donc pas
  // data-needs-network en HTML statique, grisés ici directement.
  document.querySelectorAll("#cfg-lichess-puzzle-theme-list button").forEach(el => {
    el.disabled = !_lichessNetworkAvailable;
  });
  _applyLichessPuzzleBoardState();
}

// Tableau de bord des problèmes par thème (issue #388, point 2) — poussé
// une seule fois par ouverture de l'écran Lichess (voir
// check_lichess_puzzle_dashboard, game_manager_modes/lichess.py) ; jamais
// de message d'erreur si `available` est faux (jeton absent, réseau
// coupé, droit manquant) — la liste des thèmes reste affichée, simplement
// sans statistiques ni valeur par défaut calculée.
socket.on("lichess_puzzle_dashboard", (data) => {
  _lichessPuzzleDashboard = data || { available: false, themes: {}, default_theme: "" };
  _lichessPuzzleRenderThemeOptions();
});

// Compteur du jour par type de série (issue #390, point 2) — poussé une
// seule fois par ouverture de l'écran (voir check_lichess_puzzle_daily_counts,
// game_manager_modes/lichess.py), purement local (jamais de réseau, jamais
// d'échec possible côté serveur). `null` tant qu'il n'est pas encore arrivé
// — _lichessPuzzleRenderDailyCounts() n'affiche alors rien plutôt qu'un
// zéro trompeur.
let _lichessPuzzleDailyCounts = null;

socket.on("lichess_puzzle_daily_counts", (data) => {
  _lichessPuzzleDailyCounts = data || null;
  _lichessPuzzleRenderDailyCounts();
});

// Tableau du compteur du jour (issue #390, point 2 ; mis en forme en
// tableau lisible par #393, point 5 — remplace les anciennes phrases
// "Thème : 2 réalisés — 1 réussis, 1 ratés." peu lisibles et aux accords
// fautifs). Une ligne par type (Thème/Phase/Mélange), colonnes Réalisés/
// Réussis/Ratés/Reste — la colonne Reste (et sa cellule par ligne) n'est
// affichée QUE si une taille de séance est réglée (valeur courante du
// champ, PAS forcément celle déjà mémorisée côté serveur — demande
// explicite d'Alain : mise à jour immédiate pendant la saisie, voir
// _lichessPuzzleOnSessionSizeInput ci-dessous). Le type de la série
// actuellement sélectionnée (_lichessPuzzleSeriesMode) est mis en valeur.
// Toute valeur venue des données est insérée en texte (textContent),
// jamais en HTML — données et règles de calcul inchangées (#390).
function _lichessPuzzleRenderDailyCounts() {
  const counts = _lichessPuzzleDailyCounts;
  if (!counts) return;
  const sizeEl = document.getElementById("cfg-lichess-puzzle-session-size");
  const rawSize = sizeEl ? parseInt(sizeEl.value, 10) : NaN;
  const size = Number.isFinite(rawSize) && rawSize >= 0 ? rawSize : 0;
  // Colonne "Reste" (en-tête ET cellule de chaque ligne, toujours la
  // dernière) masquée entièrement via cette classe sur le tableau — voir
  // main.css (:last-child) — plutôt qu'un .hidden par élément (règle
  // générique absente pour th/td dans ce projet).
  const table = document.getElementById("lichess-puzzle-daily-counts-table");
  if (table) table.classList.toggle("lichess-puzzle-daily-counts-no-reste", size <= 0);
  const rows = [
    { type: "theme", id: "lichess-puzzle-daily-counts-theme", labelKey: "config.lichess.probleme_serie_theme" },
    { type: "phase", id: "lichess-puzzle-daily-counts-phase", labelKey: "config.lichess.probleme_serie_phase" },
    { type: "mix", id: "lichess-puzzle-daily-counts-mix", labelKey: "config.lichess.probleme_serie_melange" },
  ];
  rows.forEach(({ type, id, labelKey }) => {
    const row = document.getElementById(id);
    if (!row) return;
    row.classList.toggle("selected", _lichessPuzzleSeriesMode === type);
    const c = counts[type] || { done: 0, solved: 0, failed: 0 };
    const typeCell = row.querySelector(".lichess-puzzle-daily-counts-type");
    if (typeCell) typeCell.textContent = t(labelKey);
    const doneCell = row.querySelector('[data-field="done"]');
    if (doneCell) doneCell.textContent = String(c.done);
    const solvedCell = row.querySelector('[data-field="solved"]');
    if (solvedCell) solvedCell.textContent = String(c.solved);
    const failedCell = row.querySelector('[data-field="failed"]');
    if (failedCell) failedCell.textContent = String(c.failed);
    const resteCell = row.querySelector('[data-field="reste"]');
    if (resteCell) {
      if (size > 0) {
        const reste = Math.max(0, size - c.done);
        resteCell.textContent = String(reste);
        // Accord singulier/pluriel (issue #393, point 5 — fautif avant
        // cette issue, toujours au pluriel) : clé "_un" seulement pour
        // reste === 1, comme ailleurs dans l'application (ex.
        // exercices.end_of_line_feedback_un).
        const resteKey = reste === 1
          ? "config.lichess.probleme_compteur_reste_titre_un"
          : "config.lichess.probleme_compteur_reste_titre";
        resteCell.title = t(resteKey, { reste, taille: size });
      } else {
        resteCell.textContent = "";
        resteCell.title = "";
      }
    }
  });
}

// Mise à jour immédiate pendant la saisie de la taille de séance (issue
// #390, point 2 — reste à faire recalculé ; point 8 — libellé du bouton de
// lancement, voir plus bas) : jamais seulement au "onchange" (qui n'attend
// la perte de focus/Entrée), toujours à chaque frappe, y compris une valeur
// vide ou invalide (repliée sur "sans limite" par _lichessPuzzleRenderDailyCounts
// ci-dessus).
function _lichessPuzzleOnSessionSizeInput() {
  _lichessPuzzleRenderDailyCounts();
  _lichessPuzzleUpdateStartButtonLabel();
}

// Valeur par défaut du serveur (config_manager.py, lichess_puzzle_session_size)
// — repli affiché pour une saisie vide ou invalide, jamais 0 ni 1 (qui sont
// des tailles valides à part entière, pas des replis).
const LICHESS_PUZZLE_SESSION_SIZE_DEFAUT = 25;

// Libellé du bouton de lancement, dépendant de la taille de séance réglée
// (issue #390, point 8) — mis à jour immédiatement à la saisie (voir
// _lichessPuzzleOnSessionSizeInput ci-dessus), à l'arrivée de config_data
// (valeur restaurée depuis config.json) et à chaque changement de langue
// (_refreshDynamicLabels, i18n.js) : AUCUN data-i18n statique sur ce
// bouton, sinon il écraserait cette forme dynamique. N (inséré comme
// texte, via l'interpolation de t()) suit toujours la valeur courante du
// champ, pas la dernière valeur mémorisée côté serveur.
function _lichessPuzzleUpdateStartButtonLabel() {
  const btn = document.getElementById("btn-start-lichess-puzzle");
  if (!btn) return;
  const sizeEl = document.getElementById("cfg-lichess-puzzle-session-size");
  const raw = sizeEl ? parseInt(sizeEl.value, 10) : NaN;
  const n = (Number.isFinite(raw) && raw >= 0) ? raw : LICHESS_PUZZLE_SESSION_SIZE_DEFAUT;
  if (n === 0) {
    btn.textContent = t("config.lichess.probleme_btn_illimite");
  } else if (n === 1) {
    btn.textContent = t("config.lichess.probleme_btn");
  } else {
    btn.textContent = t("config.lichess.probleme_btn_serie", { n: n });
  }
}

// Libellé du bouton de fin de problème — "Voir le bilan" seulement au
// dernier problème d'une séance bornée (issue #390, point 8), sinon
// "Problème suivant" (comportement d'avant cette issue). Appelée à chaque
// résultat (socket.on("lichess_puzzle_result")) et à chaque changement de
// langue (_refreshDynamicLabels) — AUCUN data-i18n statique sur ce bouton.
function _lichessPuzzleUpdateNextButtonLabel() {
  const btn = document.getElementById("lichess-puzzle-btn-next");
  if (!btn) return;
  btn.textContent = t(_puzzlePlayingSessionFinal ? "lichess.puzzle.voir_bilan" : "lichess.puzzle.suivant");
}

// Taille de séance des problèmes Lichess (issue #387, point 2) — mémorisée
// dans config.json (config_save), même mécanisme que lichessToggleBeep
// ci-dessus. 0 = sans limite (comportement d'avant cette issue). Une
// valeur non entière ou négative est repliée sur 25 (défaut serveur,
// config_manager.py), jamais envoyée telle quelle.
function lichessSavePuzzleSessionSize() {
  const el = document.getElementById("cfg-lichess-puzzle-session-size");
  if (!el) return;
  let value = parseInt(el.value, 10);
  if (!Number.isFinite(value) || value < 0) value = 25;
  el.value = value;
  socket.emit("config_save", { lichess_puzzle_session_size: value });
}

// Enchaînement « série Thème puis série Phase (milieu de partie) » — issue
// #409. État mémorisé côté serveur (config.json, comme les réglages
// ci-dessus) : `lichess_puzzle_chain_enabled` et un nombre de problèmes par
// série (`lichess_puzzle_chain_theme_count`/`_phase_count`), bornés
// [LICHESS_PUZZLE_CHAIN_COUNT_MIN, LICHESS_PUZZLE_CHAIN_COUNT_MAX] — mêmes
// bornes que côté serveur (_resolve_chain_series_count,
// game_manager_modes/lichess.py), jamais 0 (contrairement à la taille de
// séance ci-dessus : un enchaînement a besoin d'une transition définie
// entre ses deux séries).
const LICHESS_PUZZLE_CHAIN_COUNT_DEFAUT = 10;
const LICHESS_PUZZLE_CHAIN_COUNT_MIN = 1;
const LICHESS_PUZZLE_CHAIN_COUNT_MAX = 50;
let _lichessPuzzleChainEnabled = false;

function lichessTogglePuzzleChain(checked) {
  _lichessPuzzleChainEnabled = !!checked;
  _lichessPuzzleUpdateSeriesModeButtonsUI();
  socket.emit("config_save", { lichess_puzzle_chain_enabled: _lichessPuzzleChainEnabled });
}

function lichessSavePuzzleChainCounts() {
  const clamp = (raw) => {
    const n = parseInt(raw, 10);
    if (!Number.isFinite(n)) return LICHESS_PUZZLE_CHAIN_COUNT_DEFAUT;
    return Math.min(LICHESS_PUZZLE_CHAIN_COUNT_MAX, Math.max(LICHESS_PUZZLE_CHAIN_COUNT_MIN, n));
  };
  const themeEl = document.getElementById("cfg-lichess-puzzle-chain-theme-count");
  const phaseEl = document.getElementById("cfg-lichess-puzzle-chain-phase-count");
  const themeCount = clamp(themeEl && themeEl.value);
  const phaseCount = clamp(phaseEl && phaseEl.value);
  if (themeEl) themeEl.value = themeCount;
  if (phaseEl) phaseEl.value = phaseCount;
  socket.emit("config_save", {
    lichess_puzzle_chain_theme_count: themeCount,
    lichess_puzzle_chain_phase_count: phaseCount,
  });
}

// ── Problèmes (puzzles) Lichess — issue #354 ────────────────────────────
// Carte autonome de l'écran config_lichess : aucune configuration côté
// navigateur (angle par défaut, pas de cadence/couleur à choisir — c'est
// le problème lui-même qui impose la position et la couleur à jouer).

// Choix du mode des problèmes Lichess (issue #364) — "board" (échiquier
// physique, défaut, inchangé) ou "virtual" (écran seul, sans échiquier) ;
// mémorisé dans localStorage (seul mécanisme de préférence UI déjà en
// place dans l'appli, voir niclink_show_legal) — jamais côté serveur, et
// jamais écrit dans un dossier réel par les tests (localStorage de test).
// `_lichessPuzzlePreferredMode` : préférence mémorisée, changée uniquement
// par un clic explicite de l'utilisateur (selectPuzzleModeLichess).
// `_lichessPuzzleMode` : mode effectif actuellement affiché/utilisé pour
// lancer un problème — peut différer temporairement de la préférence
// lorsque `_lichessPuzzleAutoVirtual` est vrai (issue #366, partie 2).
let _lichessPuzzlePreferredMode = localStorage.getItem("niclink_lichess_puzzle_mode") === "virtual" ? "virtual" : "board";
let _lichessPuzzleMode = _lichessPuzzlePreferredMode;
let _lichessPuzzleAutoVirtual = false;

function _lichessPuzzleUpdateModeButtonsUI() {
  document.getElementById("cfg-lichess-puzzle-mode-board")?.classList.toggle("selected", _lichessPuzzleMode === "board");
  document.getElementById("cfg-lichess-puzzle-mode-virtual")?.classList.toggle("selected", _lichessPuzzleMode === "virtual");
}

function selectPuzzleModeLichess(mode) {
  // Choix explicite de l'utilisateur : toujours respecté et mémorisé, y
  // compris "Échiquier" sans échiquier connecté (l'explication reste alors
  // affichée, voir _applyLichessPuzzleBoardState) — jamais écrasé par la
  // bascule automatique ci-dessous.
  _lichessPuzzleMode = (mode === "virtual") ? "virtual" : "board";
  _lichessPuzzlePreferredMode = _lichessPuzzleMode;
  _lichessPuzzleAutoVirtual = false;
  localStorage.setItem("niclink_lichess_puzzle_mode", _lichessPuzzleMode);
  _lichessPuzzleUpdateModeButtonsUI();
  _applyLichessPuzzleBoardState();
}
selectPuzzleModeLichess(_lichessPuzzleMode);  // synchronise les boutons avec la préférence mémorisée

// Bascule d'affichage temporaire (issue #366, partie 2) : sans échiquier
// connecté, "Sur l'écran" est sélectionné à la place de la préférence
// mémorisée pour que "Jouer un problème" reste utilisable tout de suite —
// jamais écrit dans localStorage (_lichessPuzzlePreferredMode inchangée).
// Dès que l'échiquier est (re)connecté, le mode mémorisé est rétabli, SAUF
// si l'utilisateur a entre-temps cliqué lui-même sur un mode (auto repassé
// à faux par selectPuzzleModeLichess ci-dessus, qui a alors sa propre
// valeur à respecter — jamais écrasée ici). Appelée à l'ouverture de
// l'écran Lichess (app_state, état "config_lichess") et à chaque
// changement d'état de l'échiquier (_applyBoardBadge, déclenchée par
// board_ok/board_error/board_reconnecting).
function _lichessPuzzleSyncDisplayMode() {
  if (!_boardOk) {
    if (_lichessPuzzleMode !== "virtual") {
      _lichessPuzzleMode = "virtual";
      _lichessPuzzleAutoVirtual = true;
      _lichessPuzzleUpdateModeButtonsUI();
    }
  } else if (_lichessPuzzleAutoVirtual) {
    _lichessPuzzleMode = _lichessPuzzlePreferredMode;
    _lichessPuzzleAutoVirtual = false;
    _lichessPuzzleUpdateModeButtonsUI();
  }
}

// ── Choix du thème/de la phase de partie des problèmes (issue #388, point 2) ─
//
// Liste fixe des 70 thèmes (hors phases/mélange) — même ordre et mêmes
// clés que puzzle_themes.PUZZLE_THEME_KEYS (nicsoft/modes/lichess/
// puzzle_themes.py, source canonique) : à maintenir manuellement en
// cohérence si cette liste change côté serveur (vérifié par
// test_issue388_lichess_puzzle_series_ui.py). Jamais de thème choisi via
// une chaîne arbitraire ici : la liste déroulante n'a d'options que pour
// ces clés.
const LICHESS_PUZZLE_THEME_KEYS = [
  "advancedPawn", "advantage", "anastasiaMate", "arabianMate", "attackingF2F7",
  "attraction", "backRankMate", "balestraMate", "bishopEndgame", "blindSwineMate",
  "bodenMate", "capturingDefender", "castling", "clearance", "collinearMove",
  "cornerMate", "crushing", "defensiveMove", "deflection", "discoveredAttack",
  "discoveredCheck", "doubleBishopMate", "doubleCheck", "dovetailMate", "enPassant",
  "epauletteMate", "equality", "exposedKing", "fork", "hangingPiece",
  "hookMate", "interference", "intermezzo", "killBoxMate", "kingsideAttack",
  "knightEndgame", "long", "master", "masterVsMaster", "mate",
  "mateIn1", "mateIn2", "mateIn3", "mateIn4", "mateIn5",
  "morphysMate", "oneMove", "operaMate", "pawnEndgame", "pillsburysMate",
  "pin", "promotion", "queenEndgame", "queenRookEndgame", "queensideAttack",
  "quietMove", "rookEndgame", "sacrifice", "short", "skewer",
  "smotheredMate", "superGM", "swallowstailMate", "trappedPiece", "triangleMate",
  "underPromotion", "veryLong", "vukovicMate", "xRayAttack", "zugzwang",
];
// Phases de partie (puzzle_themes.PUZZLE_PHASE_KEYS) — ordre d'affichage
// voulu (ouverture → milieu de jeu → finale).
const LICHESS_PUZZLE_PHASE_KEYS = ["opening", "middlegame", "endgame"];
// Seuil "peu joué" (puzzle_themes.PUZZLE_THEME_MIN_PLAYS) — même valeur
// que le calcul serveur du thème par défaut, pour rester cohérent avec
// lui à l'affichage.
const LICHESS_PUZZLE_THEME_MIN_PLAYS = 10;

// "mix" (défaut) | "theme" | "phase" — mémorisé côté serveur (config.json,
// comme lichessToggleBeep/lichessSavePuzzleSessionSize).
let _lichessPuzzleSeriesMode = "mix";
// Dernier thème mémorisé (config.json, peut être vide = jamais choisi) —
// distinct de la valeur affichée dans le <select>, qui peut montrer un
// thème par défaut calculé non encore mémorisé (voir
// _lichessPuzzleApplyThemeSelection ci-dessous).
let _lichessPuzzleStoredTheme = "";
let _lichessPuzzleThemeTouchedByUser = false;
// Tableau de bord des problèmes par thème (issue #388, point 2) — reçu une
// seule fois par ouverture de l'écran (voir socket.on("lichess_puzzle_dashboard")
// plus bas) ; null tant qu'il n'est pas encore arrivé ou si indisponible.
let _lichessPuzzleDashboard = null;

// Favoris (issue #504) — clés de LICHESS_PUZZLE_THEME_KEYS, mémorisées côté
// serveur (config.json, lichess_puzzle_favorite_themes) comme le thème
// choisi ci-dessus, jamais dans localStorage. Toujours une liste de clés
// connues (filtrée/dédoublonnée par le serveur ET ici par sécurité, voir
// _lichessPuzzleApplyFavoritesFromConfig) — une valeur absente/abîmée
// retombe sur une liste vide, jamais une erreur.
let _lichessPuzzleFavoriteThemes = [];
// Thème actuellement "choisi" résolu par _lichessPuzzleApplyThemeSelection
// ci-dessous (mémorisé OU défaut calculé) — distinct de
// _lichessPuzzleStoredTheme (valeur mémorisée seule) : sert à la fois à
// surligner la bonne ligne de la liste (même si elle est filtrée par la
// recherche, donc absente du DOM à cet instant) et au texte toujours
// visible au-dessus de la liste (issue #504, point 2).
let _lichessPuzzleSelectedThemeKey = "";

function _lichessPuzzleUpdateSeriesModeButtonsUI() {
  document.getElementById("cfg-lichess-puzzle-serie-mix")?.classList.toggle("selected", _lichessPuzzleSeriesMode === "mix");
  document.getElementById("cfg-lichess-puzzle-serie-theme")?.classList.toggle("selected", _lichessPuzzleSeriesMode === "theme");
  document.getElementById("cfg-lichess-puzzle-serie-phase")?.classList.toggle("selected", _lichessPuzzleSeriesMode === "phase");
  // Issue #409 : enchaînement activé — toujours le sélecteur de thème
  // (série 1), jamais celui de phase (série 2 figée sur "milieu de
  // partie"), les 3 boutons Mélange/Thème/Phase et la taille de séance
  // simple n'ont alors aucun effet (voir _build_puzzle_session côté
  // serveur) donc sont masqués plutôt que laissés actifs sans effet.
  const themeRow = document.getElementById("cfg-lichess-puzzle-theme-row");
  if (themeRow) themeRow.style.display = (_lichessPuzzleChainEnabled || _lichessPuzzleSeriesMode === "theme") ? "" : "none";
  const phaseRow = document.getElementById("cfg-lichess-puzzle-phase-row");
  if (phaseRow) phaseRow.style.display = (!_lichessPuzzleChainEnabled && _lichessPuzzleSeriesMode === "phase") ? "" : "none";
  const serieModeRow = document.getElementById("cfg-lichess-puzzle-serie-mode-row");
  if (serieModeRow) serieModeRow.style.display = _lichessPuzzleChainEnabled ? "none" : "";
  const sizeRow = document.getElementById("cfg-lichess-puzzle-session-size-row");
  if (sizeRow) sizeRow.style.display = _lichessPuzzleChainEnabled ? "none" : "";
  const chainCounts = document.getElementById("cfg-lichess-puzzle-chain-counts");
  if (chainCounts) chainCounts.style.display = _lichessPuzzleChainEnabled ? "" : "none";
}

function selectPuzzleSeriesModeLichess(mode) {
  _lichessPuzzleSeriesMode = ["mix", "theme", "phase"].includes(mode) ? mode : "mix";
  _lichessPuzzleUpdateSeriesModeButtonsUI();
  // Issue #393, point 5 : la ligne mise en valeur dans le tableau des
  // compteurs du jour suit la série actuellement sélectionnée.
  _lichessPuzzleRenderDailyCounts();
  socket.emit("config_save", { lichess_puzzle_series_mode: _lichessPuzzleSeriesMode });
}

// Tri de la liste des thèmes (issue #389) — fonction PURE (aucun accès DOM,
// aucun socket) pour rester testable isolément (voir
// test_issue389_puzzle_theme_sort_e2e.py) et réutilisée à chaque
// reconstruction de la liste (ouverture de l'écran, arrivée tardive du
// tableau de bord, changement de langue) par _lichessPuzzleRenderThemeOptions
// ci-dessous — jamais un tri dupliqué dans le code d'affichage.
//
// Règle (demande d'Alain, suite de #388) : d'abord tous les thèmes JAMAIS
// joués sur la période (`stats` absent ou `nb` non positif), triés par
// ordre alphabétique du libellé affiché ; puis tous les autres (y compris
// les "peu joué", qui gardent leur annotation inchangée dans le texte de
// l'option, voir _lichessPuzzleRenderThemeOptions), triés par performance
// CROISSANTE (le plus faible en premier), égalité départagée par le taux de
// réussite du 1er coup le plus bas, puis par ordre alphabétique du libellé.
// Tableau de bord indisponible/vide (`dashboardThemes` null/{}) : tous les
// thèmes tombent dans le premier groupe ("jamais joué" faute de statistique)
// → liste entièrement alphabétique, exactement le comportement demandé pour
// ce cas. `labelFn(key)` fournit le libellé dans la langue courante — jamais
// recalculé ici (dépend de `t()`, donc de la langue, hors de cette fonction
// pure).
function _lichessPuzzleSortThemeKeys(keys, dashboardThemes, labelFn) {
  const themes = dashboardThemes || {};
  const never = [];
  const played = [];
  keys.forEach((key) => {
    const stats = themes[key];
    const nb = (stats && typeof stats.nb === "number") ? stats.nb : 0;
    const performance = (stats && typeof stats.performance === "number") ? stats.performance : null;
    const label = labelFn(key);
    if (nb > 0 && performance !== null) {
      const firstWins = (stats && typeof stats.first_wins === "number") ? stats.first_wins : null;
      const firstWinRate = (firstWins !== null && nb > 0) ? firstWins / nb : 1.0;
      played.push({ key, label, performance, firstWinRate });
    } else {
      never.push({ key, label });
    }
  });
  never.sort((a, b) => a.label.localeCompare(b.label));
  played.sort((a, b) => {
    if (a.performance !== b.performance) return a.performance - b.performance;
    if (a.firstWinRate !== b.firstWinRate) return a.firstWinRate - b.firstWinRate;
    return a.label.localeCompare(b.label);
  });
  return never.concat(played).map((entry) => entry.key);
}

// Libellé affiché d'un thème OU d'une phase de problème (issue #389) —
// clé connue de PUZZLE_THEME_KEYS/PUZZLE_PHASE_KEYS -> traduction officielle
// (même texte que la liste déroulante de configuration) ; clé inconnue
// (ex. Lichess en ajoute une plus tard) -> affichée telle quelle, jamais
// d'erreur. Utilisé partout où un thème RÉEL de problème (`puzzle.themes`,
// valeurs anglaises brutes de Lichess) est montré à l'utilisateur — jamais
// pour l'historique local ni les journaux, qui gardent la clé brute.
function _lichessPuzzleThemeLabel(key) {
  if (LICHESS_PUZZLE_THEME_KEYS.includes(key)) return t(`lichess.puzzle_theme.${key}`);
  if (LICHESS_PUZZLE_PHASE_KEYS.includes(key)) return t(`lichess.puzzle_phase.${key}`);
  return key;
}

// Recherche (issue #504, point 3) — fonction PURE, insensible à la casse,
// aux accents et au type d'apostrophe (droite ’/courbe `/typographique
// standard, toutes ramenées à "'"). Réutilisée pour le texte de recherche
// ET pour le libellé de chaque thème comparé — jamais une comparaison
// brute des chaînes.
function _lichessPuzzleNormalizeSearchText(s) {
  return (s || "")
    .toLowerCase()
    .normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/[‘’ʼ`]/g, "'");
}

// Filtre + regroupe les clés déjà triées (_lichessPuzzleSortThemeKeys) en
// deux groupes — favoris d'abord, les autres ensuite — chacun gardant
// l'ordre de tri de l'issue #389 ; un favori n'apparaît jamais dans le
// second groupe (issue #504, point 4). Fonction PURE (aucun DOM/socket),
// testable isolément comme _lichessPuzzleSortThemeKeys ci-dessus.
function _lichessPuzzleFilterAndGroupThemeKeys(orderedKeys, favoriteKeys, labelFn, searchText) {
  const favSet = new Set(favoriteKeys || []);
  const needle = _lichessPuzzleNormalizeSearchText(searchText);
  const matches = (key) => !needle || _lichessPuzzleNormalizeSearchText(labelFn(key)).includes(needle);
  return {
    favorites: orderedKeys.filter((key) => favSet.has(key) && matches(key)),
    others: orderedKeys.filter((key) => !favSet.has(key) && matches(key)),
  };
}

// Texte d'une ligne (nom + même statistique qu'avant cette issue) — extrait
// de l'ancienne construction des <option> (issue #389/#393), inchangé.
function _lichessPuzzleThemeRowText(key, available, themes) {
  const label = t(`lichess.puzzle_theme.${key}`);
  const stats = themes[key];
  if (!available) return label;
  if (stats && typeof stats.nb === "number" && stats.nb >= LICHESS_PUZZLE_THEME_MIN_PLAYS) {
    return t("lichess.puzzle.stat_normal", { label, performance: stats.performance, count: stats.nb });
  }
  if (stats && typeof stats.nb === "number" && stats.nb > 0) {
    return t("lichess.puzzle.stat_peu_joue", { label, count: stats.nb });
  }
  return t("lichess.puzzle.stat_jamais_joue", { label });
}

// Une ligne de la liste (issue #504, point 1) : étoile (favori, ne change
// jamais le thème choisi) + bouton de sélection (nom + statistique, même
// texte qu'avant cette issue). `data-key` posé sur la <li> pour que
// _lichessPuzzleApplyThemeSelection ci-dessous puisse retrouver/surligner
// la ligne sans tout reconstruire.
function _lichessPuzzleBuildThemeRow(key, text, isFavorite) {
  const li = document.createElement("li");
  li.className = "lichess-puzzle-theme-row";
  li.dataset.key = key;

  const star = document.createElement("button");
  star.type = "button";
  star.className = "lichess-puzzle-theme-star-btn";
  star.setAttribute("aria-pressed", isFavorite ? "true" : "false");
  const label = t(`lichess.puzzle_theme.${key}`);
  const starTitle = t(isFavorite ? "config.lichess.probleme_theme_favori_retirer" : "config.lichess.probleme_theme_favori_ajouter", { label });
  star.title = starTitle;
  star.setAttribute("aria-label", starTitle);
  star.textContent = isFavorite ? "★" : "☆";
  star.addEventListener("click", (e) => {
    e.stopPropagation();
    _lichessPuzzleToggleFavoriteTheme(key);
  });

  const selectBtn = document.createElement("button");
  selectBtn.type = "button";
  selectBtn.className = "lichess-puzzle-theme-select-btn";
  const mark = document.createElement("span");
  mark.className = "lichess-puzzle-theme-row-mark";
  mark.setAttribute("aria-hidden", "true");
  const textSpan = document.createElement("span");
  textSpan.className = "lichess-puzzle-theme-row-text";
  textSpan.textContent = text;
  selectBtn.appendChild(mark);
  selectBtn.appendChild(textSpan);
  selectBtn.addEventListener("click", () => _lichessPuzzleOnThemeRowClick(key));

  li.appendChild(star);
  li.appendChild(selectBtn);
  return li;
}

// Construit (ou reconstruit, ex. à l'arrivée tardive du tableau de bord, un
// changement de langue, ou un clic sur une étoile) la liste visible des
// thèmes — TOUJOURS les 70 thèmes fixes, qu'ils aient été joués ou non
// (issue #388, point 2), triés par _lichessPuzzleSortThemeKeys ci-dessus
// (issue #389), puis filtrés par la recherche et regroupés favoris
// d'abord (issue #504). Toute valeur venue de Lichess (performance, nombre
// de parties) est insérée via textContent uniquement — jamais en HTML
// (règle de sécurité AlChess).
//
// Issue #393, point 1 (inchangé) : tableau de bord INDISPONIBLE (jeton
// absent, réseau coupé, droit manquant) et DISPONIBLE MAIS VIDE restent
// deux situations distinctes, jamais confondues.
//
// Issue #504 : jamais de remise à zéro de la recherche ni du défilement ici
// (recherche lue directement dans le champ, qui n'est pas reconstruit ;
// position de défilement de la liste restaurée après reconstruction) — seule
// une vraie ouverture de l'écran vide la recherche, voir
// _lichessPuzzleResetThemeSearch.
function _lichessPuzzleRenderThemeOptions() {
  const list = document.getElementById("cfg-lichess-puzzle-theme-list");
  if (!list) return;
  const available = !!(_lichessPuzzleDashboard && _lichessPuzzleDashboard.available === true);
  const hint = document.getElementById("cfg-lichess-puzzle-stats-indisponibles");
  if (hint) hint.classList.toggle("hidden", available);

  const themes = available ? (_lichessPuzzleDashboard.themes || {}) : {};
  const labelFn = (key) => t(`lichess.puzzle_theme.${key}`);
  const orderedKeys = _lichessPuzzleSortThemeKeys(LICHESS_PUZZLE_THEME_KEYS, themes, labelFn);

  const searchEl = document.getElementById("cfg-lichess-puzzle-theme-search");
  const searchText = searchEl ? searchEl.value : "";
  const { favorites, others } = _lichessPuzzleFilterAndGroupThemeKeys(
    orderedKeys, _lichessPuzzleFavoriteThemes, labelFn, searchText,
  );

  const previousScrollTop = list.scrollTop;
  list.textContent = "";
  if (favorites.length) {
    const title = document.createElement("li");
    title.className = "lichess-puzzle-theme-group-title";
    title.textContent = t("config.lichess.probleme_theme_favoris_titre");
    list.appendChild(title);
  }
  favorites.forEach((key) => {
    list.appendChild(_lichessPuzzleBuildThemeRow(key, _lichessPuzzleThemeRowText(key, available, themes), true));
  });
  others.forEach((key) => {
    list.appendChild(_lichessPuzzleBuildThemeRow(key, _lichessPuzzleThemeRowText(key, available, themes), false));
  });
  list.scrollTop = previousScrollTop;

  const noMatch = document.getElementById("cfg-lichess-puzzle-theme-no-match");
  if (noMatch) noMatch.classList.toggle("hidden", favorites.length + others.length > 0);

  _lichessPuzzleApplyThemeSelection();
}

// Thème actuellement "choisi" : le réglage mémorisé s'il existe, sinon le
// thème par défaut calculé par le serveur (point faible, voir
// puzzle_themes.compute_default_theme) dès qu'il est connu — jamais ce
// thème par défaut si l'utilisateur a entre-temps modifié lui-même son
// choix (_lichessPuzzleThemeTouchedByUser), même par une réponse de tableau
// de bord arrivée en retard (issue #389, inchangé ; voir aussi
// _lichessPuzzleThemeTouchedByUser remis à faux par l'annulation, issue
// #509 point 1 ci-dessous). Issue #504 : met à jour le texte TOUJOURS
// visible au-dessus de la liste (même si la ligne choisie est filtrée par
// la recherche ou simplement défilée hors champ) et surligne la ligne
// correspondante si elle est actuellement rendue.
//
// Issue #509, points 3/4 : ce texte distingue désormais un choix explicite
// d'Alain (_lichessPuzzleStoredTheme non vide) du thème par défaut proposé
// par AlChess (le plus faible, jamais mémorisé tant qu'Alain ne clique pas
// dessus) — sinon le déplacement automatique de la coche au plus faible
// (point 1, point 4) serait incompréhensible. Thème par défaut inconnu
// (tableau de bord indisponible/insuffisant) : aucun thème coché, texte
// explicite que les problèmes seront mélangés (comportement déjà en place
// côté serveur, voir _resolve_puzzle_series_angle, game_manager_modes/lichess.py).
function _lichessPuzzleApplyThemeSelection() {
  const list = document.getElementById("cfg-lichess-puzzle-theme-list");
  if (!list) return;
  // Issue #393, point 1 : jamais de thème par défaut appliqué si le
  // tableau de bord est indisponible.
  const available = !!(_lichessPuzzleDashboard && _lichessPuzzleDashboard.available === true);
  const defaultTheme = available && _lichessPuzzleDashboard.default_theme;
  const desired = _lichessPuzzleStoredTheme || (_lichessPuzzleThemeTouchedByUser ? "" : defaultTheme) || "";
  _lichessPuzzleSelectedThemeKey = (desired && LICHESS_PUZZLE_THEME_KEYS.includes(desired)) ? desired : "";

  const currentEl = document.getElementById("cfg-lichess-puzzle-theme-current");
  if (currentEl) {
    if (!_lichessPuzzleSelectedThemeKey) {
      currentEl.textContent = t("config.lichess.probleme_theme_aucun_choisi");
    } else if (_lichessPuzzleStoredTheme) {
      currentEl.textContent = t("config.lichess.probleme_theme_choisi", { label: _lichessPuzzleThemeLabel(_lichessPuzzleSelectedThemeKey) });
    } else {
      currentEl.textContent = t("config.lichess.probleme_theme_propose_defaut", { label: _lichessPuzzleThemeLabel(_lichessPuzzleSelectedThemeKey) });
    }
  }

  const selectedSuffix = t("config.lichess.probleme_theme_etat_selectionne");
  list.querySelectorAll(".lichess-puzzle-theme-row").forEach((row) => {
    const isSelected = row.dataset.key === _lichessPuzzleSelectedThemeKey;
    row.classList.toggle("selected", isSelected);
    const selectBtn = row.querySelector(".lichess-puzzle-theme-select-btn");
    const textSpan = row.querySelector(".lichess-puzzle-theme-row-text");
    const mark = row.querySelector(".lichess-puzzle-theme-row-mark");
    if (selectBtn) {
      selectBtn.setAttribute("aria-pressed", isSelected ? "true" : "false");
      const baseText = textSpan ? textSpan.textContent : "";
      selectBtn.setAttribute("aria-label", isSelected ? `${baseText}, ${selectedSuffix}` : baseText);
    }
    if (mark) mark.textContent = isSelected ? "✓" : "";
  });
}

// Choix explicite d'un thème (toujours "fixe", ne bascule jamais) OU
// mémorisation du thème actuellement résolu avant le lancement d'une
// séance (issue #388, point 2, appel sans argument — voir
// startLichessPuzzle ci-dessous) : `key` manquant retombe sur
// _lichessPuzzleSelectedThemeKey (déjà résolu par
// _lichessPuzzleApplyThemeSelection, mémorisé OU défaut calculé). Ne
// reconstruit jamais toute la liste (recherche/défilement inchangés) —
// seul le surlignage/le texte au-dessus sont mis à jour.
//
// Issue #509, point 5 : cette fonction ne doit JAMAIS annuler un thème déjà
// choisi — utilisée telle quelle par la touche Entrée de la recherche
// (_lichessPuzzleOnThemeSearchKeydown) et par le lancement d'une séance
// (startLichessPuzzle), qui ne doivent jamais basculer. Seul un clic direct
// sur une ligne de la liste passe par _lichessPuzzleOnThemeRowClick
// ci-dessous, qui peut annuler.
function lichessSavePuzzleTheme(key) {
  const themeKey = (typeof key === "string" && key) ? key : _lichessPuzzleSelectedThemeKey;
  _lichessPuzzleThemeTouchedByUser = true;
  _lichessPuzzleStoredTheme = themeKey || "";
  socket.emit("config_save", { lichess_puzzle_theme: _lichessPuzzleStoredTheme });
  _lichessPuzzleApplyThemeSelection();
}

// Clic sur une ligne de la liste (issue #509, point 1) — un clic sur le
// thème DÉJÀ coché annule ce choix : la coche revient aussitôt sur le
// thème par défaut (le plus faible, ou rien s'il est inconnu, voir
// _lichessPuzzleApplyThemeSelection) et le choix mémorisé est effacé
// (persisté immédiatement, même résultat qu'après un rechargement de page).
// Un clic sur un autre thème (y compris le thème par défaut lui-même,
// quand il n'était pas encore un choix explicite — point 2, aucun
// changement visible) reste un choix normal via lichessSavePuzzleTheme
// ci-dessus. Jamais utilisée par la touche Entrée de la recherche ni par le
// lancement d'une séance (point 5) — ceux-ci appellent lichessSavePuzzleTheme
// directement, qui ne bascule jamais.
function _lichessPuzzleOnThemeRowClick(key) {
  if (key && key === _lichessPuzzleSelectedThemeKey) {
    _lichessPuzzleThemeTouchedByUser = false;
    _lichessPuzzleStoredTheme = "";
    socket.emit("config_save", { lichess_puzzle_theme: "" });
    _lichessPuzzleApplyThemeSelection();
    return;
  }
  lichessSavePuzzleTheme(key);
}

// Favoris (issue #504, point 4) — un clic sur l'étoile ajoute/retire le
// thème des favoris SANS jamais le choisir (_lichessPuzzleStoredTheme
// inchangé) ; mémorisé côté serveur (config.json, même mécanisme que
// lichess_puzzle_theme), jamais dans localStorage. Reconstruit la liste
// (les groupes changent) — recherche et défilement préservés, voir
// _lichessPuzzleRenderThemeOptions.
function _lichessPuzzleIsFavoriteTheme(key) {
  return _lichessPuzzleFavoriteThemes.includes(key);
}

function _lichessPuzzleToggleFavoriteTheme(key) {
  if (!LICHESS_PUZZLE_THEME_KEYS.includes(key)) return;
  const idx = _lichessPuzzleFavoriteThemes.indexOf(key);
  if (idx >= 0) {
    _lichessPuzzleFavoriteThemes.splice(idx, 1);
  } else {
    _lichessPuzzleFavoriteThemes.push(key);
  }
  socket.emit("config_save", { lichess_puzzle_favorite_themes: _lichessPuzzleFavoriteThemes.slice() });
  _lichessPuzzleRenderThemeOptions();
}

// Restaure les favoris reçus de config.json (issue #504, point 5) — appelée
// depuis le handler socket.on("config_data") d'app.js (branchement minimal,
// voir CLAUDE.md : le gros de la logique reste ici). Une valeur
// absente/abîmée (pas un tableau, clé inconnue) donne une liste vide,
// jamais une erreur — le serveur filtre déjà, cette vérification locale est
// une seconde défense.
function _lichessPuzzleApplyFavoritesFromConfig(data) {
  const raw = Array.isArray(data.lichess_puzzle_favorite_themes) ? data.lichess_puzzle_favorite_themes : [];
  const seen = new Set();
  _lichessPuzzleFavoriteThemes = raw.filter((key) => {
    if (!LICHESS_PUZZLE_THEME_KEYS.includes(key) || seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

// Recherche (issue #504, point 3) — filtre pendant la frappe (re-rendu
// complet, recherche/défilement gérés par _lichessPuzzleRenderThemeOptions),
// efface sans toucher au thème choisi, Entrée choisit le thème s'il n'en
// reste qu'un (jamais de lancement de séance).
function _lichessPuzzleOnThemeSearchInput() {
  _lichessPuzzleRenderThemeOptions();
}

function _lichessPuzzleClearThemeSearch() {
  const searchEl = document.getElementById("cfg-lichess-puzzle-theme-search");
  if (!searchEl) return;
  searchEl.value = "";
  searchEl.focus();
  _lichessPuzzleRenderThemeOptions();
}

function _lichessPuzzleOnThemeSearchKeydown(event) {
  if (event.key !== "Enter") return;
  event.preventDefault();  // jamais de lancement de séance depuis ce champ
  const themes = (_lichessPuzzleDashboard && _lichessPuzzleDashboard.available) ? (_lichessPuzzleDashboard.themes || {}) : {};
  const labelFn = (key) => t(`lichess.puzzle_theme.${key}`);
  const orderedKeys = _lichessPuzzleSortThemeKeys(LICHESS_PUZZLE_THEME_KEYS, themes, labelFn);
  const { favorites, others } = _lichessPuzzleFilterAndGroupThemeKeys(
    orderedKeys, _lichessPuzzleFavoriteThemes, labelFn, event.target.value,
  );
  const remaining = favorites.concat(others);
  if (remaining.length === 1) lichessSavePuzzleTheme(remaining[0]);
}

// Vidée à chaque ouverture réelle de l'écran config_lichess (issue #504,
// point 3 — jamais à une simple reconstruction de la liste, voir
// socket.on("app_state"), app.js). Le re-rendu qui suit immédiatement
// (config_get/lichess_puzzle_dashboard, déjà déclenchés à cette même
// ouverture) repart donc toujours sans filtre actif.
function _lichessPuzzleResetThemeSearch() {
  const searchEl = document.getElementById("cfg-lichess-puzzle-theme-search");
  if (searchEl) searchEl.value = "";
  _lichessPuzzleRenderThemeOptions();
}

function _lichessPuzzleRenderPhaseOptions() {
  const sel = document.getElementById("cfg-lichess-puzzle-phase");
  if (!sel) return;
  sel.textContent = "";
  LICHESS_PUZZLE_PHASE_KEYS.forEach((key) => {
    const opt = document.createElement("option");
    opt.value = key;
    opt.textContent = t(`lichess.puzzle_phase.${key}`);
    sel.appendChild(opt);
  });
  const stored = _lichessPuzzleStoredPhase;
  sel.value = LICHESS_PUZZLE_PHASE_KEYS.includes(stored) ? stored : "middlegame";
}

let _lichessPuzzleStoredPhase = "middlegame";

function lichessSavePuzzlePhase() {
  const sel = document.getElementById("cfg-lichess-puzzle-phase");
  if (!sel) return;
  _lichessPuzzleStoredPhase = LICHESS_PUZZLE_PHASE_KEYS.includes(sel.value) ? sel.value : "middlegame";
  socket.emit("config_save", { lichess_puzzle_phase: _lichessPuzzleStoredPhase });
}

function startLichessPuzzle() {
  // Garde-fou (issue #365) : le mode "Échiquier" ne doit jamais être lancé
  // sans échiquier connecté, même si le bouton était réactivé par erreur —
  // le mode "Sur l'écran" n'a lui aucune exigence d'échiquier.
  if (_lichessPuzzleMode === "board" && !_boardOk) return;
  // Mémorise la sélection courante AVANT le lancement (issue #388, point 2)
  // — y compris un thème par défaut calculé jamais cliqué par
  // l'utilisateur (_lichessPuzzleApplyThemeSelection ci-dessus l'a déjà
  // résolu) : sans ceci, le lanceur (qui relit config.json, jamais le DOM)
  // retomberait sur "mix" pour une première séance en mode "Thème" jamais
  // confirmée par un clic explicite. Issue #509 : la 1ère série d'un
  // enchaînement (_lichessPuzzleChainEnabled) lit elle aussi
  // lichess_puzzle_theme (voir _build_chained_puzzle_session,
  // game_manager_modes/lichess.py) — même besoin de mémorisation avant
  // lancement, quel que soit _lichessPuzzleSeriesMode (non pertinent en
  // enchaînement).
  if (_lichessPuzzleChainEnabled || _lichessPuzzleSeriesMode === "theme") lichessSavePuzzleTheme();
  if (_lichessPuzzleSeriesMode === "phase") lichessSavePuzzlePhase();
  _basketSource = "Lichess";
  _gameMode = "lichess_puzzle";
  sendAction({ type: "start_lichess_puzzle", puzzle_mode: _lichessPuzzleMode });
}

// Peint les pièces d'un FEN sur la grille construite par _buildBoardPosInit
// (cellPrefix "lp") — sans comparaison à la position de départ standard
// (contrairement à renderBoardPosInit, dédiée aux parties) : une position
// de problème n'a aucune raison de ressembler à la position initiale, toute
// case "différente" y serait presque toujours fausse. `uci` (issue #361) :
// coup à surbrillance (cases de départ/arrivée) — même mécanisme que
// renderBoard() (classes "last-move-from"/"last-move-to"), converti via
// uciToCoords() déjà utilisé pour #board.
function _renderLichessPuzzleBoard(fen, uci) {
  const grid = fenToBoard(fen);
  const [from, to] = uciToCoords(uci);
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const id = `${file}-${rank}`;
      const sq = document.getElementById(`lp-${id}`);
      if (!sq) continue;
      const piece = grid[id];
      sq.innerHTML = piece ? (PIECES[piece] || esc(piece)) : "";
      sq.classList.remove("last-move-from", "last-move-to");
      if (from && id === from) sq.classList.add("last-move-from");
      if (to   && id === to)   sq.classList.add("last-move-to");
    }
  }
}

function _lichessPuzzleShowPromotion(show) {
  const row = document.getElementById("lichess-puzzle-promotion-row");
  if (row) row.style.display = show ? "" : "none";
}

function _lichessPuzzleHideBanners() {
  ["lichess-puzzle-wait-replication", "lichess-puzzle-illegal-position", "lichess-puzzle-board-lost"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.style.display = "none";
  });
}

// État local minimal — seulement ce qui ne peut pas être redérivé d'un
// évènement reçu (orientation de l'échiquier, déjà fixée à l'entrée dans
// l'écran et jamais recalculée coup par coup).
let _lichessPuzzleFlipped = false;

// `data.color` ici désigne le camp qui vient de JOUER ce coup (adverse ou
// solveur selon l'instant — voir puzzle_game.py::_evaluate_user_move/
// animate_opponent_first_move), jamais le camp du joueur lui-même : ne
// doit donc jamais mettre à jour #lichess-puzzle-turn-text, déjà réglé une
// fois pour toutes par l'évènement app_state (lichess_puzzle_playing) et
// invariant pendant tout le problème (issue #361, partie 2 — avant ce
// correctif, cette ligne affichait le camp adverse juste après
// animate_opponent_first_move, ex. « Noirs » alors que le joueur a les
// Blancs).
// Cote du joueur lue en arrière-plan au lancement de la séance (issue #390,
// point 1 — _init_puzzle_session_rating, game_manager_modes/lichess.py) :
// arrive après le premier "lichess_puzzle_playing" (jamais avant, jamais
// bloquant) — met à jour l'affichage du problème EN COURS, sans attendre le
// prochain. Sans effet si le problème est déjà terminé (résultat déjà fondé
// sur sa propre cote « Avant »/« Après », pas sur cette valeur).
socket.on("lichess_puzzle_player_rating", (data) => {
  const playerRatingEl = document.getElementById("lichess-puzzle-player-rating");
  if (playerRatingEl && typeof data.rating === "number") {
    playerRatingEl.textContent = t("lichess.puzzle.votre_cote", { rating: data.rating });
  }
});

socket.on("lichess_puzzle_move", (data) => {
  _lichessPuzzleHideBanners();
  if (data.fen) {
    _renderLichessPuzzleBoard(data.fen, data.uci);
    _puzzleBoardFen = data.fen;
  }
  // Issue #546 : coup faux pendant l'entraînement après un raté déjà acquis
  // (mode "Sur l'écran" seulement) — affiché brièvement par l'évènement
  // ci-dessus (board_after, practice_miss) puis annulé par un second
  // évènement identique sans ce drapeau (position d'avant ce coup, voir
  // VirtualPuzzleGame._practice_flash_and_revert, puzzle_game.py) : jamais
  // d'effet sur le résultat déjà envoyé, seulement ce message transitoire.
  if (data.practice_miss) {
    afficherToast(t("lichess.puzzle.entrainement_rate"), "warning");
  }
});

// Mode virtuel des problèmes Lichess (issue #364) — la main revient au
// joueur : coups légaux fournis par le serveur (python-chess, jamais un
// moteur, voir puzzle_game.py::_legal_moves_map), jamais en mode échiquier
// (VirtualPuzzleGame seul à émettre cet évènement).
socket.on("lichess_puzzle_your_turn", (data) => {
  _puzzleLegalMoves = (data && data.legal_moves) || {};
  if (_puzzleVirtualActive) _puzzleActivateBoard();
});

// Coup refusé côté serveur (garde-fou — l'interface ne propose déjà que
// les destinations légales fournies ci-dessus) : jamais de pénalité, le
// joueur peut réessayer immédiatement avec les mêmes coups légaux.
socket.on("lichess_puzzle_virtual_illegal", (_data) => {
  _puzzleClearHighlights();
  _puzzleSelected = null;
  _puzzleLegalDests = [];
  afficherToast(t("lichess.puzzle_coup_illegal"), "warning");
  if (_puzzleVirtualActive) _puzzleActivateBoard();
});

socket.on("lichess_puzzle_position_wait", (_data) => {
  const el = document.getElementById("lichess-puzzle-wait-replication");
  if (el) el.style.display = "";
});

socket.on("lichess_puzzle_position_ok", (_data) => {
  const el = document.getElementById("lichess-puzzle-wait-replication");
  if (el) el.style.display = "none";
});

socket.on("lichess_puzzle_illegal_position", (data) => {
  const el = document.getElementById("lichess-puzzle-illegal-position");
  if (!el) return;
  if (data.active) {
    el.textContent = t("lichess.puzzle.position_illegale");
    el.style.display = "";
  } else {
    el.style.display = "none";
  }
});

socket.on("lichess_puzzle_promotion_needed", (_data) => {
  _lichessPuzzleShowPromotion(true);
});

socket.on("lichess_puzzle_board_lost", (_data) => {
  const el = document.getElementById("lichess-puzzle-board-lost");
  if (el) el.style.display = "";
});

socket.on("lichess_puzzle_board_ok", (_data) => {
  const el = document.getElementById("lichess-puzzle-board-lost");
  if (el) el.style.display = "none";
});

socket.on("lichess_puzzle_toast", (data) => {
  afficherToast(t(data.message_key, data.vars || {}), data.type || "info", !!data.persistent);
});

socket.on("lichess_puzzle_solution_move", (data) => {
  _lichessPuzzleHideBanners();
  if (data.fen) _renderLichessPuzzleBoard(data.fen, data.uci);
  const banner = document.getElementById("lichess-puzzle-solution-banner");
  if (banner) banner.style.display = "";
});

// ── Copie du FEN / analyse externe (issue #390, point 3) ────────────────
//
// Jamais pendant la résolution : ces deux fonctions ne sont appelables que
// depuis les boutons de #lichess-puzzle-fen-actions, lui-même à l'intérieur
// de #lichess-puzzle-result (display:none jusqu'à la fin du problème, voir
// socket.on("lichess_puzzle_result") plus bas) — fair-play Lichess. Le FEN
// vient de _puzzleSetupFen (données déjà connues de l'application, jamais
// saisi par l'utilisateur), mais reste validé avant d'entrer dans une
// adresse ou le presse-papiers.

// Vérification minimale (pas une validation complète des règles d'échecs,
// défense en profondeur seulement — le FEN vient toujours du serveur,
// jamais d'une saisie) : 6 champs espacés, le premier avec exactement 7
// barres obliques (8 rangées) et seulement des caractères de pièce/chiffre.
function _isLikelyValidFen(fen) {
  if (typeof fen !== "string" || !fen) return false;
  const parts = fen.trim().split(/\s+/);
  if (parts.length !== 6) return false;
  const [board, turn] = parts;
  if (board.split("/").length !== 8) return false;
  if (!/^[pnbrqkPNBRQK1-8/]+$/.test(board)) return false;
  return turn === "w" || turn === "b";
}

function _lichessPuzzleCopyFen() {
  const fen = _puzzleSetupFen;
  if (!_isLikelyValidFen(fen)) return;
  const onOk = () => afficherToast(t("lichess.puzzle.fen_copie"), "success");
  const onFail = () => afficherToast(t("lichess.puzzle.fen_copie_echec"), "warning");
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(fen).then(onOk, () => _copyFenFallback(fen, onOk, onFail));
  } else {
    _copyFenFallback(fen, onOk, onFail);
  }
}



// Adresse d'analyse publique lichess.org/analysis/<fen> — encodeURI (pas
// encodeURIComponent) laisse les "/" du FEN intacts (séparateurs de
// rangées, valides dans un chemin d'URL) et n'encode que les espaces
// (%20) séparant ses 6 champs, format confirmé par la documentation
// publique de Lichess (forum officiel, lien direct depuis un FEN).
//
// Issue #393, point 4 : orientation (couleur jouée par l'utilisateur dans
// CE problème, jamais celle du FEN lui-même qui n'en porte aucune) ajoutée
// via le paramètre "color" — confirmé le 26/11/2026 par lecture du code
// source public de lila (app/controllers/UserAnalysis.scala::load, qui
// lit `getColor()` — RequestGetter.scala::getColor, défaut "color" — puis
// retombe sur la couleur au trait du FEN si absent/invalide) et de
// scalachess (Color.scala::fromName, strictement "white"/"black" en
// minuscules, toute autre valeur ignorée) : jamais une valeur devinée ou
// non validée insérée dans l'adresse.
function _lichessAnalysisColorParam(color) {
  return (color === "white" || color === "black") ? color : "";
}

function _lichessPuzzleAnalyseOnLichess() {
  const fen = _puzzleSetupFen;
  if (!_isLikelyValidFen(fen)) return;
  let url = "https://lichess.org/analysis/" + encodeURI(fen);
  const color = _lichessAnalysisColorParam(_puzzleSetupColor);
  if (color) url += "?color=" + color;
  window.open(url, "_blank", "noopener,noreferrer");
}

socket.on("lichess_puzzle_result", (data) => {
  _lichessPuzzleShowPromotion(false);
  _lichessPuzzleHideBanners();
  // Issue #546 : tant que l'entraînement après un raté reste actif
  // (data.practice_active, mode "Sur l'écran" seulement — absent/faux en
  // mode échiquier), l'échiquier reste cliquable : Alain continue de jouer
  // lui-même la suite. Désactivé dès que la suite est connue (victoire,
  // entraînement terminé, ou "Voir la solution" cliqué).
  if (!data.practice_active) _puzzleDeactivateBoard();
  // Bande des résultats (issue #390, point 5) — le problème en cours
  // (pastille "orange" posée par socket.on("app_state") plus haut) devient
  // vert/rouge, avec la variation de cote si Lichess l'a déjà fournie.
  if (_puzzleSeriesCurrentIndex >= 0) {
    _puzzleSeriesResults[_puzzleSeriesCurrentIndex] = {
      status: data.win ? "solved" : "failed",
      diff: (typeof data.rating_diff === "number") ? data.rating_diff : null,
    };
    _lichessPuzzleRenderSeriesStrip();
  }
  // Issue #390, point 7 : la cote du PROBLÈME, masquée pendant la
  // résolution (voir socket.on("app_state") plus haut), est révélée ici —
  // comme avant cette issue, elle reste affichée pendant tout le temps où
  // le panneau de résultat est visible (y compris après "Voir la solution",
  // qui réémet ce même évènement, voir puzzle_game.py::VirtualPuzzleGame._wait_post_result_decision).
  const ratingEl = document.getElementById("lichess-puzzle-rating");
  if (ratingEl) ratingEl.textContent = (typeof data.rating === "number") ? t("lichess.puzzle.cote", { rating: data.rating }) : "";
  // Issue #390, point 8 ; issue #409 : "Voir le bilan" seulement au
  // DERNIER problème de TOUTE la séance (_puzzlePlayingSessionFinal, voir
  // data.session_final ci-dessus — "sans limite" ou "série intermédiaire
  // d'un enchaînement" gardent toujours "Problème suivant"). Comportement
  // du bouton inchangé : même data-action="lichess_puzzle_next" dans les
  // deux cas, c'est le serveur qui décide d'enchaîner ou d'afficher le bilan.
  _lichessPuzzleUpdateNextButtonLabel();
  const resultBox = document.getElementById("lichess-puzzle-result");
  if (resultBox) resultBox.style.display = "";
  const solutionBanner = document.getElementById("lichess-puzzle-solution-banner");
  if (solutionBanner) solutionBanner.style.display = "none";
  // Issue #389 : le problème est terminé — ni l'invite "À vous de jouer"
  // (figée depuis le début du problème, voir socket.on("app_state") plus
  // haut) ni l'encadré mode virtuel n'ont plus d'objet une fois le résultat
  // affiché ; remis à "" au prochain problème (même socket.on("app_state")).
  const turnBanner = document.getElementById("lichess-puzzle-turn-banner");
  if (turnBanner) turnBanner.style.display = "none";
  const virtualInstr = document.getElementById("lichess-puzzle-virtual-instructions");
  if (virtualInstr) virtualInstr.style.display = "none";
  // Issue #390, point 4 : le thème/phase choisi pour la série n'a plus
  // d'objet une fois le résultat affiché — #lichess-puzzle-result-themes
  // (tous les thèmes réels du problème) le remplace, plus bas.
  const seriesLabelEl = document.getElementById("lichess-puzzle-series-label");
  if (seriesLabelEl) seriesLabelEl.textContent = "";

  const title = document.getElementById("lichess-puzzle-result-title");
  if (title) title.textContent = t(data.win ? "lichess.puzzle.resultat_gagne" : "lichess.puzzle.resultat_perdu");

  // Indication explicite de fin de problème (issue #363, partie 2) — ce
  // même évènement couvre les 3 cas sans qu'aucun état local supplémentaire
  // ne soit nécessaire : résolu (data.win) ou raté pas encore démontré
  // (can_view_solution=true, le problème reste terminé pour autant) →
  // "Problème terminé" ; raté ET solution entièrement rejouée sur
  // l'échiquier physique (can_view_solution redevient false seulement une
  // fois ce rejeu terminé, voir puzzle_game.py::_show_solution) →
  // "Solution terminée". Jamais un second envoi de résultat à Lichess : ce
  // bandeau ne fait que refléter l'état déjà envoyé par le serveur.
  const endBanner = document.getElementById("lichess-puzzle-end-banner");
  if (endBanner) {
    const soluceDemontree = !data.win && !data.can_view_solution;
    endBanner.textContent = t(soluceDemontree ? "lichess.puzzle.solution_terminee" : "lichess.puzzle.termine");
  }

  // Issue #389 : thèmes traduits dans la langue courante (mêmes libellés
  // que la liste déroulante de configuration, voir _lichessPuzzleThemeLabel
  // ci-dessus) — les clés brutes anglaises de Lichess (`data.themes`)
  // restent inchangées dans l'historique local et les journaux (serveur),
  // jamais affichées telles quelles ici sauf si inconnues.
  const themesEl = document.getElementById("lichess-puzzle-result-themes");
  if (themesEl) {
    themesEl.textContent = (data.themes && data.themes.length)
      ? `${t("lichess.puzzle.themes_titre")} ${data.themes.map(_lichessPuzzleThemeLabel).join(", ")}` : "";
  }

  const ratingChangeEl = document.getElementById("lichess-puzzle-rating-change");
  if (ratingChangeEl) {
    const parts = [];
    if (typeof data.rating_before === "number") parts.push(t("lichess.puzzle.cote_avant", { rating: data.rating_before }));
    if (typeof data.rating_after === "number") parts.push(t("lichess.puzzle.cote_apres", { rating: data.rating_after }));
    if (typeof data.rating_diff === "number") {
      const signed = data.rating_diff > 0 ? `+${data.rating_diff}` : `${data.rating_diff}`;
      parts.push(t("lichess.puzzle.cote_variation", { diff: signed }));
    }
    ratingChangeEl.textContent = parts.join(" — ");
  }

  const errBox = document.getElementById("lichess-puzzle-submit-error");
  if (errBox) errBox.style.display = data.submit_pending ? "" : "none";

  const solutionBtn = document.getElementById("lichess-puzzle-btn-solution");
  if (solutionBtn) solutionBtn.style.display = data.can_view_solution ? "" : "none";
});

// Bande des résultats de la séance (issue #390, point 5) — une pastille par
// entrée de _puzzleSeriesResults, dans l'ordre ; rendue à l'identique dans
// le panneau de problème (#lichess-puzzle-series-strip) et dans le bilan de
// séance (#lichess-puzzle-summary-strip, voir _renderLichessPuzzleSessionSummary
// ci-dessous) — même tableau, jamais redemandé au serveur pour le bilan
// (déjà complet au moment où il s'affiche). Couleur jamais seule porteuse de
// l'information : le signe/nombre est du texte, et title/aria-label portent
// le statut en toutes lettres pour les technologies d'assistance. Valeurs
// insérées en texte uniquement (textContent), jamais en HTML.
function _lichessPuzzleBuildPills(results) {
  return results.map((entry) => {
    const pill = document.createElement("span");
    if (entry.status === "current") {
      pill.className = "lichess-puzzle-pill lichess-puzzle-pill-current";
      pill.textContent = "…";
      const label = t("lichess.puzzle.pastille_en_cours");
      pill.title = label;
      pill.setAttribute("aria-label", label);
    } else {
      const solved = entry.status === "solved";
      pill.className = "lichess-puzzle-pill " + (solved ? "lichess-puzzle-pill-solved" : "lichess-puzzle-pill-failed");
      const diff = (typeof entry.diff === "number") ? (entry.diff > 0 ? `+${entry.diff}` : `${entry.diff}`) : "";
      pill.textContent = diff || (solved ? "✓" : "✗");
      const label = t(solved ? "lichess.puzzle.pastille_reussi" : "lichess.puzzle.pastille_rate");
      pill.title = label;
      pill.setAttribute("aria-label", label);
    }
    return pill;
  });
}

// Issue #548 : la bande peut désormais défiler (colonne de gauche de
// #screen-lichess-puzzle, overflow-y:auto) sur une longue séance (25
// problèmes, ou bien plus sans limite) — la pastille "en cours" (toujours
// la dernière rendue) reste amenée dans la zone visible (`scrollIntoView`,
// même motif que la solution, `_lichessPuzzleRenderSolutionNav` plus haut).
// Sans "current" (ex. bilan de séance, toujours terminée) : rien à faire.
function _lichessPuzzleRenderSeriesStrip() {
  ["lichess-puzzle-series-strip", "lichess-puzzle-summary-strip"].forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = "";
    let currentPill = null;
    _lichessPuzzleBuildPills(_puzzleSeriesResults).forEach((pill, i) => {
      el.appendChild(pill);
      if (_puzzleSeriesResults[i] && _puzzleSeriesResults[i].status === "current") currentPill = pill;
    });
    if (currentPill) currentPill.scrollIntoView({ block: "nearest", inline: "nearest" });
  });
}

// ── Bilan de fin de séance de problèmes Lichess (issue #387, point 2) ──────
//
// Appelée depuis socket.on("app_state") pour l'état
// "lichess_puzzle_session_summary" (voir plus haut) — `data` est le
// payload envoyé par _PuzzleSessionTracker.summary_payload()
// (game_manager_modes/lichess.py) : completed/solved/failed/
// avg_duration_s/rating_diff_total/failed_puzzles/series_angle. Toute
// valeur venue de Lichess (identifiant de problème, cote) est insérée en
// texte (textContent) uniquement — jamais en HTML (règle de sécurité
// AlChess, voir architecture.md).
// Dernier payload de bilan reçu (issue #520, partie B) — mémorisé pour que
// "📋 Copier le bilan" (_lichessPuzzleCopierBilan ci-dessous) construise son
// texte sans redemander quoi que ce soit au serveur : même source que
// l'affichage à l'écran, jamais une seconde requête.
let _lichessPuzzleSummaryData = null;

// Libellé "Série : <thème/phase traduit>" ou "Série : mélange" pour un
// angle de série ("" = mélange) — factorisé (issue #520, partie B) pour
// être réutilisé tel quel par _lichessPuzzleCopierBilan ci-dessous, jamais
// une seconde formule de traduction.
function _lichessPuzzleAngleLabel(angle) {
  if (!angle) return t("lichess.puzzle.bilan_serie_melange");
  const key = LICHESS_PUZZLE_PHASE_KEYS.includes(angle) ? `lichess.puzzle_phase.${angle}` : `lichess.puzzle_theme.${angle}`;
  return t("lichess.puzzle.bilan_serie", { label: t(key) });
}

function _renderLichessPuzzleSessionSummary(data) {
  _lichessPuzzleSummaryData = data;
  // Bande des résultats (issue #390, point 5) — déjà complète à cet instant
  // (dernier "lichess_puzzle_result" reçu bien avant que la séance ne soit
  // déclarée terminée, voir le commentaire de _puzzleSeriesResults
  // ci-dessus) ; jamais redemandée au serveur.
  _lichessPuzzleRenderSeriesStrip();

  // Série jouée (issue #388, point 3 ; mise en forme issue #390, point 6) —
  // "" (mélange) ou une clé de PUZZLE_THEME_KEYS/PUZZLE_PHASE_KEYS, comme
  // avant cette issue (contenu/comportement inchangés, seule la présentation
  // change — plus de texte brut en liste à puces).
  // Issue #409 : enchaînement — détail par série (thème, puis phase) à la
  // place de la ligne unique ci-dessous, seulement s'il y a VRAIMENT
  // plusieurs séries (data.series_breakdown.length > 1) ; une séance
  // simple garde exactement l'affichage d'avant cette issue.
  const breakdown = Array.isArray(data.series_breakdown) ? data.series_breakdown : [];
  const serieEl = document.getElementById("lichess-puzzle-summary-serie");
  const breakdownEl = document.getElementById("lichess-puzzle-summary-series-breakdown");
  if (breakdown.length > 1) {
    if (serieEl) serieEl.style.display = "none";
    if (breakdownEl) {
      breakdownEl.style.display = "";
      breakdownEl.textContent = "";
      breakdown.forEach((entry) => {
        const li = document.createElement("li");
        li.textContent = t("lichess.puzzle.bilan_serie_detail", {
          label: _lichessPuzzleAngleLabel(entry.theme || ""),
          solved: entry.solved || 0, failed: entry.failed || 0,
        });
        breakdownEl.appendChild(li);
      });
    }
  } else {
    if (breakdownEl) { breakdownEl.style.display = "none"; breakdownEl.textContent = ""; }
    if (serieEl) {
      serieEl.style.display = "";
      serieEl.textContent = _lichessPuzzleAngleLabel(data.series_angle || "");
    }
  }

  // Indicateurs bien séparés (issue #390, point 6) — mêmes valeurs
  // qu'auparavant (solved/failed/avg_duration_s/rating_diff_total), chacun
  // dans son propre encadré plutôt qu'une ligne de texte parmi d'autres.
  const solvedEl = document.getElementById("lichess-puzzle-summary-solved");
  if (solvedEl) solvedEl.textContent = String(data.solved || 0);
  const failedCountEl = document.getElementById("lichess-puzzle-summary-failed-count");
  if (failedCountEl) failedCountEl.textContent = String(data.failed || 0);
  const avgDurationEl = document.getElementById("lichess-puzzle-summary-avg-duration");
  if (avgDurationEl) {
    avgDurationEl.textContent = (typeof data.avg_duration_s === "number")
      ? `${Math.round(data.avg_duration_s)} s` : "—";
  }
  const ratingDiffEl = document.getElementById("lichess-puzzle-summary-rating-diff");
  if (ratingDiffEl) {
    ratingDiffEl.classList.remove("is-positive", "is-negative");
    if (typeof data.rating_diff_total === "number") {
      const diff = data.rating_diff_total;
      ratingDiffEl.textContent = diff > 0 ? `+${diff}` : `${diff}`;
      ratingDiffEl.classList.add(diff >= 0 ? "is-positive" : "is-negative");
    } else {
      ratingDiffEl.textContent = t("lichess.puzzle.bilan_variation_inconnue_abregee");
    }
  }

  // Liste des problèmes ratés (issue #390, point 6) — identifiant, cote,
  // lien "Voir sur Lichess" distinct (auparavant toute la ligne était le
  // lien) ; même adresse/mêmes attributs de sécurité qu'avant (nouvel
  // onglet, noopener/noreferrer).
  const failedTitle = document.getElementById("lichess-puzzle-summary-failed-title");
  const failedList  = document.getElementById("lichess-puzzle-summary-failed-list");
  if (failedList) {
    failedList.textContent = "";
    const failedPuzzles = Array.isArray(data.failed_puzzles) ? data.failed_puzzles : [];
    if (failedTitle) failedTitle.style.display = failedPuzzles.length ? "" : "none";
    failedPuzzles.forEach((p) => {
      const li = document.createElement("li");
      const span = document.createElement("span");
      const puzzleId = String(p.puzzle_id || "");
      span.textContent = (typeof p.rating === "number")
        ? t("lichess.puzzle.bilan_rate_id_cote", { id: puzzleId, rating: p.rating })
        : puzzleId;
      const a = document.createElement("a");
      a.href = `https://lichess.org/training/${encodeURIComponent(puzzleId)}`;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.textContent = t("lichess.puzzle.bilan_voir_lichess");
      li.appendChild(span);
      li.appendChild(a);
      failedList.appendChild(li);
    });
  }
}

// Issue #520, partie B : "📋 Copier le bilan" — horodatage au format
// "AAAA-MM-JJ HH:MM" (même présentation que les bilans Exercices,
// stats.py::_fmt_date), heure LOCALE du navigateur (aucune information
// temporelle propre à Lichess n'existe pour une séance entière).
function _lichessPuzzleFormatNow() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

// Texte brut du bilan de séance, dans la locale courante — construit à
// partir de `data` (payload "lichess_puzzle_session_summary",
// _PuzzleSessionTracker.summary_payload(), game_manager_modes/lichess.py),
// EXACTEMENT les mêmes données que celles déjà affichées à l'écran par
// _renderLichessPuzzleSessionSummary ci-dessus (aucune nouvelle demande au
// serveur). Les détails par problème raté (thèmes/cote/position/coup/
// solution) ont été mémorisés côté serveur à la fin de CHAQUE problème
// (_PuzzleSessionTracker.record()) — jamais pendant qu'un problème était en
// cours (fair-play inchangé, voir le rapport de clôture). Une information
// absente (cote/thèmes/FEN/coup/solution manquants) est simplement omise.
function _lichessPuzzleBuildBilanText(data) {
  const lines = [];
  lines.push(t("lichess.puzzle.bilan_copie_titre"));
  lines.push(t("lichess.puzzle.bilan_copie_date", { date: _lichessPuzzleFormatNow() }));
  lines.push("");

  // Série jouée, ou détail par série pour un enchaînement (issue #409) —
  // même logique de libellé que l'écran (_lichessPuzzleAngleLabel).
  const breakdown = Array.isArray(data.series_breakdown) ? data.series_breakdown : [];
  if (breakdown.length > 1) {
    breakdown.forEach((entry) => {
      lines.push(t("lichess.puzzle.bilan_serie_detail", {
        label: _lichessPuzzleAngleLabel(entry.theme || ""),
        solved: entry.solved || 0, failed: entry.failed || 0,
      }));
    });
  } else {
    lines.push(_lichessPuzzleAngleLabel(data.series_angle || ""));
  }
  lines.push("");

  const solved = data.solved || 0;
  const failed = data.failed || 0;
  lines.push(t("lichess.puzzle.bilan_reussis", { count: solved }));
  lines.push(t("lichess.puzzle.bilan_rates", { count: failed }));
  if (solved + failed > 0) {
    lines.push(t("lichess.puzzle.bilan_copie_reussite_pct", {
      pct: Math.round((solved / (solved + failed)) * 100),
    }));
  }
  if (typeof data.avg_duration_s === "number") {
    lines.push(t("lichess.puzzle.bilan_duree_moyenne", { duration: `${Math.round(data.avg_duration_s)} s` }));
  }
  if (typeof data.rating_diff_total === "number") {
    const diff = data.rating_diff_total;
    lines.push(t("lichess.puzzle.bilan_variation_totale", { diff: diff > 0 ? `+${diff}` : `${diff}` }));
  } else {
    lines.push(t("lichess.puzzle.bilan_variation_inconnue"));
  }
  lines.push("");

  const failedPuzzles = Array.isArray(data.failed_puzzles) ? data.failed_puzzles : [];
  if (failedPuzzles.length === 0) {
    lines.push(t("lichess.puzzle.bilan_copie_aucun_rate"));
  } else {
    lines.push(t("lichess.puzzle.bilan_rates_titre"));
    failedPuzzles.forEach((p, i) => {
      const puzzleId = String(p.puzzle_id || "");
      const lien = puzzleId ? `https://lichess.org/training/${puzzleId}` : "";
      lines.push(t("lichess.puzzle.bilan_copie_probleme_entete", { n: i + 1, id: puzzleId, lien }));
      if (typeof p.rating === "number") {
        lines.push(t("lichess.puzzle.bilan_copie_cote", { rating: p.rating }));
      }
      if (Array.isArray(p.themes) && p.themes.length) {
        lines.push(t("lichess.puzzle.bilan_copie_themes", {
          themes: p.themes.map(_lichessPuzzleThemeLabel).join(", "),
        }));
      }
      if (p.color === "white" || p.color === "black") {
        lines.push(t("lichess.puzzle.bilan_copie_camp", {
          camp: t(p.color === "white" ? "config.blancs" : "config.noirs"),
        }));
      }
      if (p.fen) {
        lines.push(t("lichess.puzzle.bilan_copie_position", { fen: p.fen }));
      }
      if (p.move_san) {
        lines.push(t("lichess.puzzle.bilan_copie_coup", { coup: p.move_san }));
      }
      if (Array.isArray(p.solution_sans) && p.solution_sans.length) {
        lines.push(t("lichess.puzzle.bilan_copie_suite", { suite: p.solution_sans.join(" ") }));
      }
    });
  }
  return lines.join("\n");
}

// Même mécanisme copier/repli que "Copier le FEN" ci-dessus (navigator.
// clipboard puis _copyFenFallback, app.js) — sans donnée de bilan reçue
// (cas normalement impossible, le bouton n'existe que sur cet écran, lui-
// même affiché EN MÊME TEMPS que la réception de `data`), no-op silencieux.
function _lichessPuzzleCopierBilan() {
  if (!_lichessPuzzleSummaryData) return;
  const text = _lichessPuzzleBuildBilanText(_lichessPuzzleSummaryData);
  const onOk   = () => afficherToast(t("lichess.puzzle.bilan_copie_ok"), "success");
  const onFail = () => afficherToast(t("lichess.puzzle.bilan_copie_echec"), "warning");
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(onOk, () => _copyFenFallback(text, onOk, onFail));
  } else {
    _copyFenFallback(text, onOk, onFail);
  }
}


// ── Navigation dans la solution complète (issue #546, mode "Sur l'écran"
// seulement) ─────────────────────────────────────────────────────────────
//
// Dès que la suite complète est connue avec certitude (trouvée du premier
// coup, trouvée en s'entraînant après un raté, ou affichée par "Voir la
// solution"), le serveur transmet UNE SEULE FOIS la liste complète des
// coups (`lichess_puzzle_solution_list`, VirtualPuzzleGame._announce_solution_known,
// puzzle_game.py) — jamais recalculée ici, jamais un nouveau coup envoyé au
// serveur pour naviguer : cette navigation ne fait QUE montrer (début/
// reculer/avancer/fin + flèches du clavier), sur le modèle de la navigation
// de revue de partie (reviewGoTo/_setNavControls, app.js).

let _puzzleSolutionMoves = [];    // [{uci, san, color, fen}, ...] — reçus une fois, jamais modifiés
let _puzzleSolutionFenBefore = ""; // position AVANT le premier coup de la liste ci-dessus
let _puzzleSolutionNavIdx = -1;    // -1 = position de départ, sinon index dans _puzzleSolutionMoves
let _puzzleSolutionMoveCells = []; // index dans _puzzleSolutionMoves -> élément DOM cliquable (feuille de partie, issue #549)

// Remis à zéro à chaque nouveau problème (socket.on("app_state"), app.js) —
// jamais pendant qu'un problème est en cours (rien à y remettre à zéro, la
// liste n'arrive jamais avant la fin, voir le serveur).
function _lichessPuzzleResetSolutionNav() {
  _puzzleSolutionMoves = [];
  _puzzleSolutionFenBefore = "";
  _puzzleSolutionNavIdx = -1;
  _puzzleSolutionMoveCells = [];
  const nav = document.getElementById("lichess-puzzle-solution-nav");
  if (nav) nav.style.display = "none";
}

function _lichessPuzzleSolutionNavGoto(idx) {
  if (!_puzzleSolutionMoves.length) return;
  _puzzleSolutionNavIdx = Math.max(-1, Math.min(_puzzleSolutionMoves.length - 1, idx));
  _lichessPuzzleRenderSolutionNav();
}

function _lichessPuzzleSolutionNavStep(delta) {
  _lichessPuzzleSolutionNavGoto(_puzzleSolutionNavIdx + delta);
}

// Reconstruit la liste cliquable des coups (notation anglaise, issue #546)
// — appelée une seule fois par problème, à l'arrivée de la liste complète
// (jamais reconstruite ensuite, contrairement à _lichessPuzzleRenderThemeOptions :
// son contenu ne change plus une fois reçu).
//
// Issue #549 : présentée comme une feuille de partie — un numéro de coup
// par ligne, 3 colonnes (numéro, Blancs, Noirs) ajoutées comme enfants
// directs de la grille CSS (main.css), plutôt que le flux #547 ("1. e4 e5
// 2. Nf3 ..." sur une seule ligne, jugé peu lisible par Alain). Quand la
// solution commence par les Noirs (les Blancs ont déjà joué avant ce
// premier coup), la case Blancs de la 1ère ligne montre "…" (jamais
// cliquable — ce n'est pas un coup).
function _lichessPuzzleBuildSolutionNavList() {
  const list = document.getElementById("lichess-puzzle-solution-nav-list");
  if (!list) return;
  list.textContent = "";
  _puzzleSolutionMoveCells = [];

  const addNumCell = (n) => {
    const cell = document.createElement("div");
    cell.className = "lichess-puzzle-solution-num";
    cell.textContent = `${n}.`;
    list.appendChild(cell);
  };
  const addMoveCell = (idx) => {
    const cell = document.createElement("div");
    cell.className = "lichess-puzzle-solution-move";
    cell.textContent = _puzzleSolutionMoves[idx].san;
    cell.addEventListener("click", () => _lichessPuzzleSolutionNavGoto(idx));
    list.appendChild(cell);
    _puzzleSolutionMoveCells[idx] = cell;
  };
  const addBlankCell = (text) => {
    const cell = document.createElement("div");
    cell.className = "lichess-puzzle-solution-blank";
    cell.textContent = text || "";
    list.appendChild(cell);
  };

  const startsWithBlack = _puzzleSolutionMoves.length > 0 && _puzzleSolutionMoves[0].color === "black";
  let i = 0;
  let n = 1;
  if (startsWithBlack) {
    addNumCell(n);
    addBlankCell("…");
    addMoveCell(0);
    i = 1;
    n += 1;
  }
  for (; i < _puzzleSolutionMoves.length; i += 2, n += 1) {
    addNumCell(n);
    addMoveCell(i);
    if (i + 1 < _puzzleSolutionMoves.length) {
      addMoveCell(i + 1);
    } else {
      addBlankCell("");
    }
  }
}

// Affiche la position courante (départ ou coup choisi, dernier coup
// surligné sur l'échiquier comme n'importe quel autre coup — issue #363)
// et met à jour la mise en évidence de la liste + l'état des boutons
// (jamais de défilement circulaire : Début/Reculer grisés en tête, Avancer/
// Fin grisés en fin). Au-delà d'une douzaine de demi-coups, la liste
// défile à l'intérieur de sa carte (voir main.css) — le coup courant reste
// toujours visible (`scrollIntoView`), jamais besoin de défiler soi-même
// pour le retrouver.
function _lichessPuzzleRenderSolutionNav() {
  const atStart = _puzzleSolutionNavIdx < 0;
  const fen = atStart ? _puzzleSolutionFenBefore : _puzzleSolutionMoves[_puzzleSolutionNavIdx].fen;
  const uci = atStart ? "" : _puzzleSolutionMoves[_puzzleSolutionNavIdx].uci;
  if (fen) _renderLichessPuzzleBoard(fen, uci);
  const list = document.getElementById("lichess-puzzle-solution-nav-list");
  if (list) {
    _puzzleSolutionMoveCells.forEach((cell, i) => {
      if (!cell) return;
      const selected = i === _puzzleSolutionNavIdx;
      cell.classList.toggle("selected", selected);
      if (selected) cell.scrollIntoView({ block: "nearest" });
    });
    if (atStart) list.scrollTop = 0;
  }
  const atEnd = _puzzleSolutionNavIdx >= _puzzleSolutionMoves.length - 1;
  const startBtn = document.getElementById("lichess-puzzle-nav-start");
  const prevBtn  = document.getElementById("lichess-puzzle-nav-prev");
  const nextBtn  = document.getElementById("lichess-puzzle-nav-next");
  const endBtn   = document.getElementById("lichess-puzzle-nav-end");
  if (startBtn) startBtn.disabled = atStart;
  if (prevBtn)  prevBtn.disabled  = atStart;
  if (nextBtn)  nextBtn.disabled  = atEnd;
  if (endBtn)   endBtn.disabled   = atEnd;
}

socket.on("lichess_puzzle_solution_list", (data) => {
  const moves = Array.isArray(data.moves) ? data.moves : [];
  const fenBefore = (typeof data.fen_before === "string") ? data.fen_before : "";
  // Issue #549 : la position affichée ne doit JAMAIS sauter si cette liste
  // est reçue à nouveau pour le MÊME problème pendant qu'Alain navigue
  // dedans (défensif — le serveur ne l'envoie qu'une fois par problème,
  // voir puzzle_game.py::_announce_solution_known, mais rien ne doit
  // dépendre de cette garantie côté navigateur) : comparée aux coups déjà
  // chargés, une liste identique laisse _puzzleSolutionNavIdx inchangé.
  const memeSolutionDejaChargee = _puzzleSolutionMoves.length > 0
    && _puzzleSolutionMoves.length === moves.length
    && _puzzleSolutionMoves.every((m, i) => m.uci === moves[i].uci);
  _puzzleSolutionMoves = moves;
  _puzzleSolutionFenBefore = fenBefore;
  if (!memeSolutionDejaChargee) {
    // Nouvelle solution pour ce problème : position de départ pour un
    // problème raté (y compris après "Voir la solution", ou réussi
    // ensuite à l'entraînement) — à parcourir en entier ; dernier coup du
    // problème pour un problème résolu — Alain peut reculer jusqu'au
    // début, mais reste d'abord sur la position qu'il vient d'atteindre.
    _puzzleSolutionNavIdx = (data.win === true) ? moves.length - 1 : -1;
  }
  const nav = document.getElementById("lichess-puzzle-solution-nav");
  if (nav) nav.style.display = moves.length ? "" : "none";
  _lichessPuzzleBuildSolutionNavList();
  _lichessPuzzleRenderSolutionNav();
});

// Flèches du clavier (issue #546) — seulement quand le panneau de
// navigation est visible, sur le modèle des autres écrans d'AlChess
// (reviewGoTo/historique cliquable, app.js) ; jamais pendant la saisie
// d'un champ texte (recherche de thème, etc.). `offsetParent === null`
// (plutôt que son seul style inline) : reste vrai si c'est un ANCÊTRE
// (#screen-lichess-puzzle, en quittant cet écran sans repasser par
// socket.on("app_state") == "lichess_puzzle_playing", voir app.js) qui est
// caché — jamais de fuite de cette navigation vers un autre écran.
document.addEventListener("keydown", (e) => {
  const nav = document.getElementById("lichess-puzzle-solution-nav");
  if (!nav || nav.offsetParent === null) return;
  if (e.target && (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA")) return;
  if (e.key === "ArrowLeft") { e.preventDefault(); _lichessPuzzleSolutionNavStep(-1); }
  else if (e.key === "ArrowRight") { e.preventDefault(); _lichessPuzzleSolutionNavStep(1); }
});


// ── Échiquier cliquable des problèmes Lichess en mode virtuel (issue #364) ──
//
// Même principe que le bloc "Échiquier cliquable (mode virtuel)" d'app.js
// (clic en deux temps, dialog de promotion, classes CSS .virt-selected/
// .virt-legal/.virt-legal-capture, injectées par app.js) mais SANS
// chess.js : les coups légaux viennent exclusivement du serveur
// (_puzzleLegalMoves, rempli par "lichess_puzzle_your_turn") — jamais
// recalculés ici, conformément à la règle de fair-play Lichess ("les coups
// légaux sont fournis par le serveur, jamais calculés avec un moteur").
// État et fonctions dédiés (_puzzle*), distincts de _virtSelected/
// _virtLegalDests/_chessInstance : un problème Lichess peut cohabiter avec
// une autre partie en mode virtuel dans la même session navigateur.

let _puzzleVirtualActive = false;   // true seulement pour LE problème en cours (data.virtual du serveur)
let _puzzleLegalMoves    = {};      // { "e2": ["e3","e4"], ... } — fourni par le serveur
let _puzzleBoardFen      = "";      // dernier FEN connu (board-only ou complet, peu importe ici)
// FEN de départ du problème en cours (issue #390, point 3) — celui de
// l'historique local, utilisé uniquement par "Copier le FEN"/"Analyser sur
// Lichess", jamais affiché ni activable avant la fin du problème.
let _puzzleSetupFen = "";
// Couleur jouée par l'utilisateur dans CE problème ("white"/"black", issue
// #393, point 4) — mémorisée en même temps que _puzzleSetupFen ci-dessus,
// pour orienter "Analyser sur Lichess" (le FEN seul ne porte jamais
// l'orientation de l'échiquier).
let _puzzleSetupColor = "";
// Bande des résultats de la séance en cours (issue #390, point 5) — un
// élément par problème déjà démarré de la séance ({status: "current"|
// "solved"|"failed", diff: number|null}), remis à zéro au premier problème
// d'une nouvelle séance (data.puzzle_index === 1, voir socket.on("app_state")
// plus bas) ; jamais les problèmes du jour (voir le compteur du point 2,
// purement serveur) — uniquement ceux de CETTE séance, connus du navigateur.
let _puzzleSeriesResults = [];
let _puzzleSeriesCurrentIndex = -1;
// Problème EN COURS (issue #390, point 8 ; issue #409) —
// `session_final` du dernier payload "lichess_puzzle_playing" reçu,
// utilisé uniquement pour savoir si le bouton de fin de problème doit dire
// "Voir le bilan" (dernier problème de la séance, toutes séries confondues)
// ou "Problème suivant" (sinon) — jamais pour l'affichage du compteur
// "Problème X / N" (déjà géré séparément, par série depuis l'issue #409).
let _puzzlePlayingSessionFinal = false;
let _puzzleSelected      = null;    // case sélectionnée, coord interne "file-rank"
let _puzzleLegalDests    = [];      // destinations légales (coords internes) pour la case sélectionnée

function _puzzleClearHighlights() {
  document.querySelectorAll(
    "#board-lichess-puzzle .virt-selected, #board-lichess-puzzle .virt-legal, #board-lichess-puzzle .virt-legal-capture"
  ).forEach(sq => sq.classList.remove("virt-selected", "virt-legal", "virt-legal-capture"));
}

function _puzzleActivateBoard() {
  const board = document.getElementById("board-lichess-puzzle");
  if (!board) return;
  board.removeEventListener("click", _puzzleOnSquareClick);
  board.addEventListener("click", _puzzleOnSquareClick);
}

function _puzzleDeactivateBoard() {
  const board = document.getElementById("board-lichess-puzzle");
  if (board) board.removeEventListener("click", _puzzleOnSquareClick);
  _puzzleClearHighlights();
  _puzzleSelected   = null;
  _puzzleLegalDests = [];
}

// Détecte une promotion à partir du FEN connu (pion atteignant la dernière
// rangée) — géométrie pure, jamais besoin de calculer les coups légaux.
function _puzzleIsPromotion(fromAlg, toAlg) {
  const grid  = fenToBoard(_puzzleBoardFen);
  const piece = grid[_algToCoord(fromAlg)];
  if (!piece || piece.toLowerCase() !== "p") return false;
  return toAlg[1] === "8" || toAlg[1] === "1";
}

function _puzzleSendMove(fromAlg, toAlg, promo) {
  sendAction({ type: "lichess_puzzle_virtual_move", from: fromAlg, to: toAlg, promotion: promo || "" });
}

function _puzzleOnSquareClick(e) {
  const sq = e.target.closest(".square");
  if (!sq || !sq.id.startsWith("lp-")) return;
  const coord = sq.id.replace("lp-", "");
  const alg   = _coordToAlg(coord);

  if (_puzzleSelected === null) {
    const dests = _puzzleLegalMoves[alg];
    if (!dests || dests.length === 0) return;  // pas une pièce du joueur, ou sans coup légal

    _puzzleSelected   = coord;
    _puzzleLegalDests = dests.map(_algToCoord);

    _puzzleClearHighlights();
    sq.classList.add("virt-selected");
    const grid = fenToBoard(_puzzleBoardFen);
    _puzzleLegalDests.forEach(destCoord => {
      const destSq = document.getElementById(`lp-${destCoord}`);
      if (!destSq) return;
      destSq.classList.add(grid[destCoord] ? "virt-legal-capture" : "virt-legal");
    });
  } else {
    if (coord === _puzzleSelected) {
      _puzzleClearHighlights();
      _puzzleSelected = null;
      _puzzleLegalDests = [];
      return;
    }

    if (_puzzleLegalDests.includes(coord)) {
      const fromAlg = _coordToAlg(_puzzleSelected);
      const toAlg   = _coordToAlg(coord);
      // Désactive immédiatement : le prochain clic légitime n'arrivera
      // qu'au prochain "lichess_puzzle_your_turn" (coup correct + réponse
      // adverse) ou jamais ("lichess_puzzle_result" si le problème se
      // termine) — évite un second clic pendant que le serveur évalue.
      _puzzleDeactivateBoard();
      if (_puzzleIsPromotion(fromAlg, toAlg)) {
        _virtAskPromotion(promo => _puzzleSendMove(fromAlg, toAlg, promo));
      } else {
        _puzzleSendMove(fromAlg, toAlg, "");
      }
    } else if (_puzzleLegalMoves[alg]) {
      // Clic sur une autre pièce jouable — change la sélection.
      _puzzleClearHighlights();
      _puzzleSelected = null;
      _puzzleLegalDests = [];
      _puzzleOnSquareClick(e);
    } else {
      _puzzleClearHighlights();
      _puzzleSelected = null;
      _puzzleLegalDests = [];
    }
  }
}

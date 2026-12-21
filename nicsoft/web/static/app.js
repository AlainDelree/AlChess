// ── VARIABLES GLOBALES ────────────────────────────────────

// Échappement HTML commun (issue #303) : tout texte venu de l'extérieur
// (serveur, joueur, fichier PGN, réponse LLM) doit passer par esc() avant
// toute insertion via innerHTML/insertAdjacentHTML. null/undefined → "".
function esc(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

let _boardFlipped = false;  // true = noirs en bas

// Orientation échiquier selon la couleur jouée par l'utilisateur (Lichess
// #315 ; réutilisée par la future reprise de partie en cours) : pièces de
// l'utilisateur en bas → noirs en bas si l'utilisateur joue les noirs.
function orientationIsFlipped(color) {
  return color === "black";
}

// Normalise les noms de joueurs reçus du backend : "Blancs"/"Noirs" sont des
// valeurs par défaut Python — les remplace par la traduction courante.
function _localPlayerName(name, defaultKey) {
  if (!name || name === "Blancs" || name === "Noirs") return t(defaultKey);
  return name;
}

// Issue #451 : identités connues de l'utilisateur (nom configuré en
// AlChess, pseudo Lichess) — alimentées uniquement par ce qu'AlChess
// connaît déjà ailleurs (voir les appels à _reviewRegisterKnownName :
// data.player de socket.on("init")/"lichess_init", data.account de
// socket.on("lichess_test_result")), jamais une valeur écrite en dur.
// Réutilisées par parsePgn() pour orienter l'échiquier selon le camp de
// l'utilisateur dans l'en-tête du PGN chargé — comparaison insensible à la
// casse et aux espaces superflus.
const _knownUserNames = new Set();

function _reviewRegisterKnownName(name) {
  const n = (name || "").trim().toLowerCase();
  if (n) _knownUserNames.add(n);
}

function _reviewNameMatchesUser(name) {
  const n = (name || "").trim().toLowerCase();
  return n !== "" && _knownUserNames.has(n);
}

const BASE = "/static/pieces/";

// ── MODE DEBUG ────────────────────────────────────────────
fetch("/debug/mode")
  .then(r => r.json())
  .then(data => {
    if (data.debug) {
      const btn = document.getElementById("btn-debug-mark");
      if (btn) btn.style.display = "inline";
    }
  })
  .catch(() => {});

function debugMark(e) {
  e.preventDefault();
  fetch("/debug/mark")
    .then(() => {
      const btn = document.getElementById("btn-debug-mark");
      if (btn) {
        const orig = btn.textContent;
        btn.textContent = "✅";
        setTimeout(() => { btn.textContent = orig; }, 1000);
      }
    })
    .catch(() => {});
}

// ── MISES À JOUR AUTOMATIQUES (issue #91) ─────────────────
function toggleAutoUpdate() {
  fetch("/toggle-autoupdate", { method: "POST" })
    .then(r => r.json())
    .then(data => {
      const chk = document.getElementById("chk-autoupdate");
      const warning = document.getElementById("autoupdate-warning");
      if (chk) chk.checked = data.active;
      if (warning) warning.classList.toggle("hidden", data.active);
    })
    .catch(() => {});
}

// ── DÉLÉGATION D'ÉVÉNEMENTS data-action (issue #220) ───────
// Remplace les attributs onclick= inline par un unique listener délégué sur
// document. Un élément cliquable porte data-action="nom_action" (et au
// besoin data-mode="..." ou d'autres data-* pour les paramètres) plutôt
// qu'un onclick="...". Modèle à réutiliser tel quel pour les écrans suivants
// (issue #220) : ajouter simplement un nouveau `case` ci-dessous.
document.addEventListener("click", (e) => {
  // Le clic sur le label/checkbox "Mode virtuel" d'une carte ne doit jamais
  // déclencher l'action de la carte parente (menu_card_launch) — on sort
  // avant de chercher un data-action plutôt que d'utiliser
  // event.stopPropagation() sur chaque label (issue #221).
  if (e.target.closest(".menu-card-chk-label")) return;
  const el = e.target.closest("[data-action]");
  if (!el) return;
  switch (el.dataset.action) {
    case "reconnect_board":
      sendAction({ type: "reconnect_board" });
      break;
    case "menu_card_launch":
      _menuCardLaunch(el.dataset.mode, el);
      break;
    case "send_mode":
      sendAction({ type: "mode", value: el.dataset.mode });
      break;
    case "back_menu":
      sendAction({ type: "back_menu" });
      break;
    case "back_config_lichess":
      sendAction({ type: "back_config_lichess" });
      break;
    case "back":
      sendAction({ type: "back" });
      break;
    case "ex_select_tab":
      exSelectTab(el.dataset.tab);
      break;
    case "ex_lancer_drill":
      exLancerDrill();
      break;
    case "ex_aide_drill_priorite":
      exOuvrirAideDrillPriorite();
      break;
    case "exercice_sync":
      sendAction({ type: "exercice_sync" });
      break;
    case "exercice_retry":
      sendAction({ type: "exercice_retry" });
      break;
    case "exercice_continue":
      sendAction({ type: "exercice_continue" });
      break;
    case "exercice_back":
      sendAction({ type: "exercice_back" });
      break;
    case "select_color":
      selectColor(el.dataset.color);
      break;
    case "select_color_hh":
      selectColorHH(el.dataset.color);
      break;
    case "select_engine":
      selectEngine(el.dataset.engine);
      break;
    case "rodent_card_click":
      rodentCardClick(el.dataset.context);
      break;
    case "adjust_elo":
      adjustElo(parseInt(el.dataset.delta, 10));
      break;
    case "adjust_rodent_elo":
      adjustRodentElo(parseInt(el.dataset.delta, 10));
      break;
    case "start_game":
      startGame();
      break;
    case "start_game_hh":
      startGameHH();
      break;
    case "select_color_lichess":
      selectColorLichess(el.dataset.color);
      break;
    case "select_opponent_type_lichess":
      selectOpponentTypeLichess(el.dataset.opponentType);
      break;
    case "lichess_adjust_level":
      lichessAdjustLevel(parseInt(el.dataset.delta, 10));
      break;
    case "start_game_lichess":
      startGameLichess();
      break;
    case "select_puzzle_mode_lichess":
      selectPuzzleModeLichess(el.dataset.puzzleMode);
      break;
    case "select_puzzle_series_mode_lichess":
      selectPuzzleSeriesModeLichess(el.dataset.serieMode);
      break;
    case "start_lichess_puzzle":
      startLichessPuzzle();
      break;
    case "lichess_puzzle_promotion":
      sendAction({ type: "lichess_puzzle_promotion_choice", piece: el.dataset.piece });
      _lichessPuzzleShowPromotion(false);
      break;
    case "lichess_puzzle_view_solution":
      sendAction({ type: "lichess_puzzle_view_solution" });
      break;
    case "lichess_puzzle_next":
      sendAction({ type: "lichess_puzzle_next" });
      break;
    case "lichess_puzzle_retry_submit":
      sendAction({ type: "lichess_puzzle_retry_submit" });
      break;
    case "lichess_resume_game":
      lichessResumeGame(el.dataset.gameId);
      break;
    case "lichess_abandon_ongoing":
      ouvrirModalAbandonOngoing(el.dataset.gameId, el.dataset.opponent || "");
      break;
    case "lichess_draw_accept":
      sendAction({ type: "lichess_draw_accept" });
      break;
    case "lichess_draw_refuse":
      sendAction({ type: "lichess_draw_refuse" });
      break;
    case "lichess_ack_game_over":
      sendAction({ type: "lichess_ack_game_over" });
      _lichessShowOpponentEndBanner(false);
      break;
    case "lichess_claim_victory":
      sendAction({ type: "lichess_claim_victory" });
      break;
    case "lichess_claim_draw":
      sendAction({ type: "lichess_claim_draw" });
      break;
    case "lichess_opponent_gone_ack":
      sendAction({ type: "lichess_opponent_gone_ack" });
      // Issue #340, point 3 : le cadre suit le signal bip/LED, éteint
      // côté matériel par ce même acquittement (voir game.py —
      // lichess_opponent_gone_ack) — aucun événement serveur dédié ne
      // revient pour ce détail purement cosmétique, donc mis à jour ici,
      // localement, exactement comme l'intention de l'utilisateur.
      _lichessOpponentGoneSignalAcked = true;
      _lichessUpdateOpponentGoneFrame();
      break;
    case "lichess_promotion":
      lichessSubmitPromotion(el.dataset.piece);
      break;
    case "parametres_save":
      parametresSave();
      break;
    case "parametres_delete_key":
      parametresSupprimerCle();
      break;
    case "parametres_delete_lichess_token":
      parametresSupprimerJetonLichess();
      break;
    case "parametres_test_lichess":
      lichessTesterConnexion();
      break;
    case "parametres_test_lichess_partie":
      lichessTesterPartie();
      break;
    case "quit_modal":
      ouvrirModal("quit", t("modal.quitter_alchess"), t("modal.quitter_btn"), "btn-warning");
      break;
    case "retrans_resume":
      retransResume(el.dataset.resume === "true");
      break;
    case "retrans_select_tab":
      retransSelectTab(el.dataset.tab);
      break;
    case "retrans_set_camp":
      retransSetCamp(el.dataset.camp);
      break;
    case "start_retranscription":
      startRetranscription();
      break;
    case "retrans_undo":
      sendAction({ type: "retranscription_undo" });
      break;
    case "retrans_clk_toggle":
      _retransClkToggle(el.dataset.idx);
      break;
    case "retrans_arb_toggle":
      _retransArbToggle(el.dataset.idx);
      break;
    case "retrans_arb_color":
      _retransArbSetColor(el.dataset.idx, el.dataset.color);
      break;
    case "retrans_flip":
      retransFlip();
      break;
    case "retrans_save_continue":
      retransSaveContinue();
      break;
    case "retrans_end":
      retransEnd(el.dataset.result);
      break;
    case "aide_panier":
      ouvrirAidePanier();
      break;
    case "basket_add_retrans":
      basketAddRetrans();
      break;
    case "retrans_quit_sans_sauver":
      retransQuitSansSauver();
      break;
    case "retrans_end_open_analyse":
      retransEndOpenAnalyse();
      break;
    case "retrans_end_nouvelle":
      retransEndNouvelle();
      break;
    case "retrans_end_copy_path":
      retransEndCopyPath();
      break;
    case "retrans_end_rename":
      retransEndRename();
      break;
    case "retrans_end_copy_pgn":
      retransEndCopyPgn();
      break;
    case "expl_chat_send":
      explChatSend();
      break;
    case "expl_nav":
      if (el.dataset.direction === "prev") explPrev(); else explNext();
      break;
    case "expl_toggle_tts":
      explToggleTts();
      break;
    case "expl_back_to_select":
      explBackToSelect();
      break;
    case "labo_journal_toggle_filt":
      laboJournalToggleFilt(el.dataset.filt);
      break;
    case "labo_journal_vider":
      laboJournalVider();
      break;
    case "labo_set_camp":
      laboSetCamp(el.dataset.camp);
      break;
    case "labo_set_turn":
      laboSetTurn(el.dataset.turn);
      break;
    case "labo_sync_physique":
      laboSyncPhysique();
      break;
    case "labo_toggle_section":
      laboToggleSection(el.dataset.section);
      break;
    case "labo_select_engine":
      laboSelectEngine(el.dataset.engine);
      break;
    case "labo_adj_elo":
      laboAdjElo(parseInt(el.dataset.delta, 10));
      break;
    case "labo_adj_rodent_elo":
      laboAdjRodentElo(parseInt(el.dataset.delta, 10));
      break;
    case "labo_best_move":
      sendAction({ type: "best_move" });
      break;
    case "labo_set_auto":
      laboSetAuto(el.dataset.auto === "true");
      break;
    case "labo_undo":
      sendAction({ type: "undo_labo" });
      break;
    case "labo_reset":
      laboReset();
      break;
    case "labo_trigger_pgn_input":
      document.getElementById("labo-pgn-input").click();
      break;
    case "basket_load_to_labo":
      basketLoadToLabo();
      break;
    case "labo_pgn_nav":
      if (el.dataset.direction === "prev") laboPgnPrev(); else laboPgnNext();
      break;
    case "labo_copy_to_board":
      laboCopyToBoard();
      break;
    case "labo_flip_board":
      laboFlipBoard();
      break;
    case "labo_open_editor":
      peOpen((fen) => sendAction({ type: "labo_copy_to_board", fen }));
      break;
    case "labo_open_export":
      laboOpenExport();
      break;
    case "labo_export_copy":
      laboExportCopy();
      break;
    case "labo_export_basket":
      laboExportBasket();
      break;
    case "labo_export_download":
      laboExportDownload();
      break;
    case "labo_export_cancel":
      document.getElementById("labo-export-overlay").classList.remove("open");
      break;
    case "pe_set_tool":
      peSetTool(el.dataset.piece || "");
      break;
    case "pe_set_turn":
      peSetTurn(el.dataset.turn);
      break;
    case "pe_clear":
      peClear();
      break;
    case "pe_reset":
      peReset();
      break;
    case "pe_preset":
      peLoadPreset(el.dataset.preset);
      break;
    case "pe_load_fen":
      peApplyPastedFen(document.getElementById("pe-fen-input")?.value || "");
      break;
    case "pe_copy_fen":
      peCopyFen();
      break;
    case "pe_apply":
      peValidateAndApply();
      break;
    case "pe_cancel":
      peClose();
      break;
    case "retrans_set_pos_source":
      retransSetPosSource(el.dataset.source);
      break;
    case "retrans_apply_fen":
      retransApplyFen(document.getElementById("retrans-pos-fen-input")?.value || "");
      break;
    case "flip_board":
      flipBoard();
      break;
    case "meilleur_coup":
      sendAction({ type: "meilleur" });
      break;
    case "jouer_sequence_punitive":
      jouerSequencePunitive();
      break;
    case "continuer":
      sendAction({ type: "continuer" });
      break;
    case "pause":
      sendAction({ type: "pause" });
      break;
    case "ouvrir_modal_abandonner":
      ouvrirModalAbandonner();
      break;
    case "ouvrir_modal_nulle":
      ouvrirModalNulle();
      break;
    case "quit_modal_moteur":
      ouvrirModal("back_menu", t("modal.quitter_moteur"), t("modal.quitter_btn"), "");
      break;
    case "pause_review_nav":
      if (el.dataset.direction === "prev") pauseReviewPrev(); else pauseReviewNext();
      break;
    case "pause_reprendre":
      pauseReprendre();
      break;
    case "resume_pause":
      sendAction({ type: "resume_pause" });
      break;
    case "pause_toggle_changer_couleur":
      pauseToggleChangerCouleur();
      break;
    case "review_best_move":
      showReviewBestMove();
      break;
    case "review_toggle_autoplay":
      toggleAutoPlay();
      break;
    case "review_nav":
      if (el.dataset.direction === "prev") reviewPrev(); else reviewNext();
      break;
    case "save_alchess":
      sauvegarderNicLink();
      break;
    case "basket_add":
      basketAdd();
      break;
    case "pgn_lib_select_tab":
      pgnLibSelectTab(el.dataset.tab);
      break;
    case "trigger_pgn_file_input":
      document.getElementById("pgn-file-input").click();
      break;
    case "toggle_coller_pgn":
      toggleCollerPgn();
      break;
    case "charger_pgn_colle":
      chargerPgnColle();
      break;
    case "basket_load_to_analyse":
      basketLoadToAnalyse();
      break;
    case "pgn_lib_open_create_modal":
      pgnLibOpenCreateModal();
      break;
    case "pgn_lib_confirm_delete":
      pgnLibConfirmDelete();
      break;
    case "trigger_pgn_lib_file_input":
      document.getElementById("pgn-lib-file-input").click();
      break;
    case "jouer_sequence_review":
      jouerSequenceReview();
      break;
    case "telecharger_pgn":
      telechargerPgn();
      break;
    case "vider_analyse":
      _viderAnalyse();
      break;
    case "outils_trigger_pgn_input":
      document.getElementById("outils-pgn-input").click();
      break;
    case "basket_load_to_outils_pgn":
      basketLoadToOutilsPgn();
      break;
    case "outils_pgn_import":
      outilsPgnImport();
      break;
    case "outils_pgn_clear":
      outilsPgnClear();
      break;
    case "basket_load_to_outils_uci":
      basketLoadToOutilsUci();
      break;
    case "outils_uci_copy":
      navigator.clipboard.writeText(document.getElementById("outils-uci-input").value).then(() => afficherToast("Copié !", "success"));
      break;
    case "outils_san_to_uci":
      outilsSanToUci();
      break;
    case "outils_uci_clear":
      document.getElementById("outils-uci-input").value = "";
      document.getElementById("outils-uci-result").style.display = "none";
      break;
    case "outils_eco_search":
      outilsEcoSearch();
      break;
    case "outils_eco_import":
      outilsEcoImport();
      break;
    case "explore_change_book":
      exploreChangeBook();
      break;
    case "explore_back":
      exploreBack();
      break;
    case "explore_reset":
      exploreReset();
      break;
    case "explore_add_verify":
      exploreAddVerify();
      break;
    case "explore_add_cancel":
      document.getElementById("explore-add-section").style.display = "none";
      break;
    case "explore_open_add":
      exploreOpenAdd();
      break;
    case "outils_add_verify":
      outilsAddVerify();
      break;
    case "outils_add_reset":
      outilsAddReset();
      break;
    case "outils_edit_refresh":
      socket.emit('outils_edit_list', {});
      document.getElementById('edit-list-wrap').innerHTML='<em style=color:#888>Chargement…</em>';
      break;
    case "outils_edit_save":
      outilsEditSave();
      break;
    case "outils_edit_cancel":
      document.getElementById('edit-form').style.display='none';
      break;
    case "outils_wiki_update":
      outilsWikiUpdate();
      break;
  }
});

// Champ "temps restant" par coup de la retranscription (issue #428, point
// 2) : même délégation que ci-dessus, mais sur "keydown"/"focusout" (pas
// "click") puisque l'entrée se fait au clavier — le champ est recréé à
// chaque rendu de _retransRenderHistory(), d'où la délégation plutôt qu'un
// addEventListener posé une fois sur l'élément (qui disparaîtrait au
// prochain rendu).
document.addEventListener("keydown", (e) => {
  const inp = e.target.closest(".retrans-clk-input");
  if (!inp) return;
  if (e.key === "Enter") { e.preventDefault(); _retransClkCommit(inp.dataset.idx, inp.value); }
  else if (e.key === "Escape") { e.preventDefault(); _retransClkCancel(); }
});
document.addEventListener("focusout", (e) => {
  const inp = e.target.closest(".retrans-clk-input");
  if (!inp) return;
  _retransClkCommit(inp.dataset.idx, inp.value);
});

// Minutes ajoutées par un arbitre, par coup (issue #434, point 2) — même
// délégation que le champ "temps restant" ci-dessus, pour la même raison
// (champ recréé à chaque rendu de _retransRenderHistory()).
document.addEventListener("keydown", (e) => {
  const inp = e.target.closest(".retrans-arb-input");
  if (!inp) return;
  if (e.key === "Enter") { e.preventDefault(); _retransArbCommit(inp.dataset.idx, inp.value); }
  else if (e.key === "Escape") { e.preventDefault(); _retransArbCancel(); }
});
document.addEventListener("focusout", (e) => {
  const inp = e.target.closest(".retrans-arb-input");
  if (!inp) return;
  // Un clic sur le sélecteur de couleur du MÊME formulaire déclenche aussi
  // "focusout" sur ce champ (perte de focus avant que le clic ne soit
  // traité) — jamais un commit/une fermeture dans ce cas précis, sinon la
  // valeur en cours de saisie serait effacée au moment même où l'on choisit
  // la couleur. Un clic ailleurs (hors formulaire) reste un vrai commit.
  if (e.relatedTarget && e.relatedTarget.closest(".retrans-arb-form")) return;
  _retransArbCommit(inp.dataset.idx, inp.value);
});

// Case "Temps ajouté après un coup" (issue #434, point 1) : affiche/masque
// les deux champs Coup n°/Minutes, sans alourdir l'écran par défaut — champ
// statique du formulaire (jamais recréé), un addEventListener posé une
// fois suffit (pas de délégation nécessaire, contrairement aux cellules
// ci-dessus qui sont reconstruites à chaque rendu de l'historique).
document.addEventListener("DOMContentLoaded", () => {
  const chk = document.getElementById("retrans-bonus-enabled");
  const row = document.getElementById("retrans-bonus-row");
  if (chk && row) {
    chk.addEventListener("change", () => {
      row.classList.toggle("retrans-bonus-row-hidden-init", !chk.checked);
    });
  }
});

// ── MODE TEST ALÉATOIRE ───────────────────────────────────
const _testMode = (window._NICLINK_TEST || "") === "random";

if (_testMode) {
  const btn = document.getElementById("btn-test-save");
  if (btn) btn.style.display = "inline";
}

const _TEST_NAMES  = ["Magnus","Hikaru","Fabiano","Alireza","Ding","Gukesh","Pragg","Arjun","Vidit","Vincent"];

// Cache des dernières valeurs randomisées — persiste même quand le DOM est effacé
let _lastPeda    = null;
let _lastHH      = null;

function _pick(arr) { return arr[Math.floor(Math.random() * arr.length)]; }
function _randBool() { return Math.random() < 0.5; }

function _randomizeConfigPeda() {
  const joueur = _pick(_TEST_NAMES);
  const couleur = _pick(["white", "black", "random"]);
  const engine = _pick(_rodentAvailable ? ["stockfish", "maia", "rodent"] : ["stockfish", "maia"]);
  document.getElementById("cfg-player").value = joueur;
  selectColor(couleur);
  selectEngine(engine);
  let eloSF = document.getElementById("cfg-elo")?.value || "1500";
  let eloMaia = document.getElementById("cfg-maia-elo")?.value || "1500";
  let eloRodent = document.getElementById("cfg-rodent-elo")?.value || "1200";
  let rodentPerso = "Tal";
  if (engine === "stockfish") {
    eloSF = String(Math.round((Math.random() * (3190 - 1320) + 1320) / 50) * 50);
    const inp = document.getElementById("cfg-elo");
    if (inp) { inp.value = eloSF; _updateEloLabel(parseInt(eloSF)); }
  } else if (engine === "maia") {
    eloMaia = _pick(["1100","1200","1300","1400","1500","1600","1700","1800","1900"]);
    const sel = document.getElementById("cfg-maia-elo");
    if (sel) sel.value = eloMaia;
  } else {
    eloRodent = String(Math.round((Math.random() * (2800 - 800) + 800) / 100) * 100);
    const inp = document.getElementById("cfg-rodent-elo");
    if (inp) { inp.value = eloRodent; _updateRodentLabel(parseInt(eloRodent)); }
    rodentPerso = _pick(RODENT_PERSONALITIES);
    const perso = document.getElementById("cfg-rodent-personality");
    if (perso) perso.value = rodentPerso;
  }
  const pause = _pick(["toujours","imprecision","erreur","blunder","jamais"]);
  const pauseSel = document.getElementById("cfg-pause");
  if (pauseSel) pauseSel.value = pause;
  const analyseChk = document.getElementById("cfg-analyse");
  const analyseLbl = document.getElementById("cfg-analyse-label");
  const analyse = _randBool();
  if (analyseChk) { analyseChk.checked = analyse; _refreshDynamicLabels(); }
  const bip = _randBool();
  const bipChk = document.getElementById("cfg-bip");
  if (bipChk) bipChk.checked = bip;
  const legal = _randBool();
  const legalChk = document.getElementById("cfg-show-legal");
  const legalLbl = document.getElementById("cfg-show-legal-label");
  if (legalChk) { legalChk.checked = legal; if (legalLbl) legalLbl.textContent = legal ? t("common.active") : t("common.desactive"); }
  _lastPeda = { joueur, couleur, moteur: engine, eloSF, eloMaia, eloRodent,
                rodentPerso, pause,
                analyse: analyse ? "on" : "off", bip: bip ? "on" : "off",
                legal: legal ? "on" : "off" };
}

function _randomizeConfigHH() {
  const white = _pick(_TEST_NAMES);
  const black = _pick(_TEST_NAMES.filter(n => n !== white));
  const wEl = document.getElementById("cfg-white-name");
  const bEl = document.getElementById("cfg-black-name");
  if (wEl) wEl.value = white;
  if (bEl) bEl.value = black;
  const couleur = _pick(["white", "black", "random"]);
  selectColorHH(couleur);
  const type = _pick(["Serious", "Casual", "Club"]);
  const typeEl = document.getElementById("cfg-hh-type");
  if (typeEl) typeEl.value = type;
  _lastHH = { blancs: white, noirs: black, couleur, type };
}

function saveTestConfig(e) {
  if (e) e.preventDefault();
  const p = _lastPeda || {};
  const h = _lastHH   || {};
  const config = {
    "Pédagogique": {
      "Joueur":       p.joueur       || document.getElementById("cfg-player")?.value || "(non visité)",
      "Couleur":      p.couleur      || _selectedColor,
      "Moteur":       p.moteur       || _selectedEngine,
      "ELO SF":       p.eloSF        || document.getElementById("cfg-elo")?.value || "",
      "ELO Maia":     p.eloMaia      || document.getElementById("cfg-maia-elo")?.value || "",
      "ELO Rodent":   p.eloRodent    || document.getElementById("cfg-rodent-elo")?.value || "",
      "Personnalité Rodent":p.rodentPerso || document.getElementById("cfg-rodent-personality")?.value || "",
      "Pause":        p.pause        || document.getElementById("cfg-pause")?.value || "",
      "Analyse":      p.analyse      || (document.getElementById("cfg-analyse")?.checked ? "on" : "off"),
      "Bip":          p.bip          || (document.getElementById("cfg-bip")?.checked ? "on" : "off"),
      "Coups légaux": p.legal        || (document.getElementById("cfg-show-legal")?.checked ? "on" : "off"),
    },
    "HH": {
      "Blancs":  h.blancs  || "(non visité)",
      "Noirs":   h.noirs   || "(non visité)",
      "Couleur": h.couleur || _hhColor,
      "Type":    h.type    || document.getElementById("cfg-hh-type")?.value || "",
    },
    "Retranscription": {
      "Blancs":    document.getElementById("retrans-white")?.value || "(non visité)",
      "Noirs":     document.getElementById("retrans-black")?.value || "(non visité)",
      "Date":      document.getElementById("retrans-date")?.value  || "(non visité)",
      "Événement": document.getElementById("retrans-event")?.value || "(non visité)",
    },
  };
  fetch("/test/save-config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config),
  })
    .then(() => {
      const btn = document.getElementById("btn-test-save");
      if (btn) { const o = btn.textContent; btn.textContent = "✅"; setTimeout(() => { btn.textContent = o; }, 1200); }
    })
    .catch(() => {});
}
const PIECES = {
  'K': `<img src="${BASE}wK.svg">`,
  'Q': `<img src="${BASE}wQ.svg">`,
  'R': `<img src="${BASE}wR.svg">`,
  'B': `<img src="${BASE}wB.svg">`,
  'N': `<img src="${BASE}wN.svg">`,
  'P': `<img src="${BASE}wP.svg">`,
  'k': `<img src="${BASE}bK.svg">`,
  'q': `<img src="${BASE}bQ.svg">`,
  'r': `<img src="${BASE}bR.svg">`,
  'b': `<img src="${BASE}bB.svg">`,
  'n': `<img src="${BASE}bN.svg">`,
  'p': `<img src="${BASE}bP.svg">`,
};



let currentFen       = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR";
let lastMove         = null;
let lastMoveColor    = "white";
let bestMove         = null;
let _histMoves       = [];
let _pendingMove     = null;
let currentPlayerColor = "white";
let _selectedColor   = "white";
let _boardOk         = false;
let _boardError      = false;
let _boardReconnecting = false; // module de lecture perdu, périphérique encore présent (issue #314)
let _virtualMode     = false;
let _panelPlayingTitleKey = null;
let _socketConnected = false;
let _gameFolders     = null;
let _lastTurnInfo    = null;  // {type: "move"|"turn"|"echec", player, color, san?}
let _analyseEmpty    = false; // true quand l'écran analyse est vide (titre + invite import PGN)

// ── Bibliothèque PGN personnelle (écran Analyse de partie, issue #194) ──────
let _pgnLibActiveTab          = "alchess"; // onglet actif : "alchess" | "library"
let _pgnLibCollections        = [];
let _pgnLibCollectionsLoaded  = false;
let _pgnLibActiveCollectionId = ""; // conservée pour retrouver la dernière sélection au retour sur l'écran
let _pgnLibGames              = [];
let _pgnLibCreating           = false;
let _pgnLibPrevIds            = new Set();


// ── MODE VIRTUEL ──────────────────────────────────────────

function _launchVirtual(mode) {
  _virtualMode = true;
  sendAction({ type: "set_virtual_mode", virtual: true });
  sendAction({ type: "mode", value: mode, virtual: true });
}

function toggleVirtualMode(enabled) {
  _virtualMode = enabled;
  // Le badge échiquier ne dépend plus de _virtualMode (2 états : connecté / non détecté).
}

// Verrouille/déverrouille les checkboxes "Mode virtuel" des cartes selon
// l'état de l'échiquier, et les fait suivre cet état (issue #403,
// remplace la mémorisation de #400) : sans échiquier connecté, le mode
// virtuel est la seule possibilité réelle — la case est cochée et non
// modifiable (grisée, infobulle menu.mode_virtuel_verrouille). Dès qu'un
// échiquier se connecte ou se reconnecte, la case est décochée ET
// redevient librement modifiable — l'utilisateur peut la recocher à la
// main s'il veut quand même jouer en virtuel avec l'échiquier branché.
// La case n'est forcée QUE lors d'un changement réel d'état de connexion
// (connecté ↔ déconnecté), ou au tout premier appel (premier affichage du
// menu) — jamais sur un évènement redondant signalant un état déjà connu
// — pour ne jamais écraser un choix manuel fait pendant que l'échiquier
// reste connecté.
let _virtualChkLastLocked = null; // null = jamais appliqué encore (premier affichage du menu)

function _syncVirtualCheckboxes() {
  const locked = !_boardOk;
  const changed = _virtualChkLastLocked !== locked;
  _virtualChkLastLocked = locked;
  document.querySelectorAll(".menu-card-chk").forEach(chk => {
    if (changed) chk.checked = locked;
    chk.disabled = locked;
    chk.title = locked ? t("menu.mode_virtuel_verrouille") : "";
    const label = chk.closest(".menu-card-chk-label");
    if (label) label.classList.toggle("menu-card-chk-locked", locked);
  });
}

// Lance le mode d'une carte (Pédagogique/Labo/Exercices) — virtuel si la case est cochée
function _menuCardLaunch(mode, headEl) {
  const card = headEl.closest(".menu-card, .outil-card");
  const chk = card ? card.querySelector(".menu-card-chk") : null;
  if (chk && chk.checked) {
    _launchVirtual(mode);
  } else {
    sendAction({ type: "mode", value: mode });
  }
}

// Met à jour le header (fond + filigrane + pill) et le filigrane du menu selon l'état de l'échiquier
function _applyBoardBadge() {
  const header = document.getElementById("app-header");
  const pill   = document.getElementById("board-status-pill");
  const text   = document.getElementById("board-status-text");
  if (header && pill && text) {
    header.classList.toggle("header-connected", _boardOk);
    header.classList.toggle("header-disconnected", !_boardOk);
    pill.classList.toggle("pill-connected", _boardOk);
    pill.classList.toggle("pill-disconnected", !_boardOk);
    pill.classList.toggle("pill-board-absent", _boardError);
    pill.classList.toggle("pill-reconnecting", _boardReconnecting);
    pill.title = _boardError ? t("status.board.non_detecte") : "";
    text.textContent = t(_boardReconnecting ? "status.board.a_reconnecter"
      : (_boardOk ? "status.board.connecte" : "status.board.sans_echiquier"));
  }

  // Bande d'alerte échiquier absent — menu, choix d'ouverture Exercices,
  // écrans de préparation des modes utilisant l'échiquier (issue #299).
  // Disparaît dès que l'échiquier est de nouveau détecté (_boardError=false).
  // #lichess-network-banner réutilise la même classe CSS pour le même style
  // (issue #368) mais sa visibilité dépend du réseau, jamais de l'échiquier
  // — exclu ici pour ne pas écraser _applyLichessNetworkState() ci-dessous.
  document.querySelectorAll(".board-warning-banner:not(#lichess-network-banner)").forEach(el => {
    el.classList.toggle("hidden", !_boardError);
  });
  const schemaConnected    = document.getElementById("schema-connected");
  const schemaDisconnected = document.getElementById("schema-disconnected");
  const btnConnecter       = document.getElementById("btn-connecter");
  const connectHint        = document.getElementById("connect-hint");
  if (schemaConnected)    schemaConnected.style.display    = _boardOk ? "block" : "none";
  if (schemaDisconnected) schemaDisconnected.style.display = _boardOk ? "none"  : "block";
  if (btnConnecter)       btnConnecter.style.display       = _boardOk ? "none"  : "block";
  if (connectHint)        connectHint.classList.toggle("hidden", !_boardError);

  // Explication du bouton de démarrage Humain contre Humain — ce mode
  // n'existe que sur l'échiquier physique (pas de repli virtuel), issue
  // #300. L'état `disabled` lui-même est pris en charge génériquement
  // ci-dessous via `data-needs-board` (le bouton le porte aussi).
  const btnStartHH = document.getElementById("btn-start-hh");
  if (btnStartHH) {
    btnStartHH.title = !_boardOk ? t("menu.hh.requiert_echiquier") : "";
  }

  // Option "Échiquier physique" de la retranscription (issue #404) — même
  // infobulle courte que Humain contre Humain, `disabled` déjà pris en
  // charge génériquement ci-dessous via `data-needs-board`.
  const btnRetransPhysique = document.getElementById("retrans-pos-physique");
  if (btnRetransPhysique) {
    btnRetransPhysique.title = !_boardOk ? t("menu.hh.requiert_echiquier") : "";
  }

  // Boutons génériques `data-needs-board` (menu principal, démarrage HH...)
  // — suivent l'état de l'échiquier en direct, y compris à une déconnexion
  // en cours de session : avant #366, seul `board_ok` les réactivait (voir
  // plus bas), mais rien ne les regrisait jamais à `board_error`/
  // `board_reconnecting`, laissant un bouton exigeant l'échiquier cliquable
  // après une déconnexion. Même état qu'au chargement initial sans
  // échiquier (`disabled` dans le HTML).
  document.querySelectorAll("[data-needs-board]").forEach(btn => {
    if (_virtualMode && btn.hasAttribute("data-physical-only")) return;
    btn.disabled = !_boardOk;
  });

  // Déplace le wrapper HH selon l'état de l'échiquier : en bas de la colonne
  // Jouer (après Exercices) si non connecté, à sa place d'origine (avant Labo) sinon.
  const colJouer = document.querySelector(".menu-col-jouer");
  const wrapHH   = document.getElementById("wrap-hh");
  const wrapLabo = document.getElementById("wrap-labo");
  if (colJouer && wrapHH && wrapLabo) {
    if (_boardOk) colJouer.insertBefore(wrapHH, wrapLabo);
    else          colJouer.appendChild(wrapHH);
  }
  // Partie Lichess réelle — nécessite toujours l'échiquier physique
  // (inchangé), mais mis à jour ici aussi (pas seulement par la réponse
  // config_data) pour refléter une connexion/déconnexion de l'échiquier
  // survenue pendant que l'écran Lichess est déjà ouvert, sans recharger
  // la page (issue #365).
  const btnStartLichess = document.getElementById("btn-start-lichess");
  if (btnStartLichess) btnStartLichess.disabled = !_boardOk || !_lichessHasToken || !_lichessNetworkAvailable;

  _applyLichessCardState();
  _lichessPuzzleSyncDisplayMode();
  _applyLichessPuzzleBoardState();
}

// Carte menu Lichess — contrairement à Humain contre Humain, n'exige PAS
// l'échiquier physique (issue #365) : l'écran Lichess reste accessible sans
// échiquier pour jouer les problèmes en mode « Sur l'écran » (#364) ; seule
// l'exigence d'un jeton personnel enregistré demeure (issue #309, point 1).
// Ce qui exige réellement l'échiquier à l'intérieur de cet écran (parties,
// problèmes en mode « Échiquier ») est grisé séparément, voir
// _applyLichessPuzzleBoardState() et btn-start-lichess.
function _applyLichessCardState() {
  const btn = document.querySelector('.menu-btn-lichess[data-mode="lichess"]');
  if (!btn) return;
  btn.disabled = !_lichessHasToken;
  btn.title = _lichessHasToken ? "" : t("menu.lichess.requiert_jeton");
}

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

// Boutons/contrôles de l'écran Lichess qui exigent le réseau — mécanisme
// générique `data-needs-network` (même pattern que `data-needs-board`,
// issue #366), scopé à l'écran Lichess seul. btn-start-lichess,
// btn-start-lichess-puzzle et cfg-lichess-rated ne portent PAS cet
// attribut : ils sont déjà gérés par des calculs dédiés ci-dessus/ci-dessous
// (board/type d'adversaire ET jeton ET réseau combinés) — leur ajouter aussi
// la boucle générique créerait un second mécanisme écrasant parfois le
// premier selon l'ordre d'exécution (issue #375 : une réponse réseau tardive
// réactivait à tort cfg-lichess-rated alors que « Contre l'IA » était
// sélectionné, la boucle générique ignorant cette autre raison d'être
// désactivée).
function _applyLichessNetworkState() {
  const banner = document.getElementById("lichess-network-banner");
  if (banner) banner.classList.toggle("hidden", _lichessNetworkAvailable);
  document.querySelectorAll("#screen-config-lichess [data-needs-network]").forEach(el => {
    el.disabled = !_lichessNetworkAvailable;
  });
  const ratedCheckbox = document.getElementById("cfg-lichess-rated");
  if (ratedCheckbox) ratedCheckbox.disabled = _lichessOpponentType !== "human" || !_lichessNetworkAvailable;
  // Recalcule uniquement ce qui dépend aussi du réseau (mêmes calculs que
  // dans _applyBoardBadge()) — jamais _applyBoardBadge() en entier, dont
  // _lichessPuzzleSyncDisplayMode() a un effet de bord (bascule automatique
  // du mode problème) qui ne doit se déclencher qu'à un vrai changement de
  // connectivité de l'échiquier, jamais à une simple (re)vérification
  // réseau (issue #375 — les appelants de cette fonction, tous purement
  // réseau, ré-exécutaient sinon cette bascule à un moment imprévisible et
  // écrasaient un choix manuel de mode fait entre-temps par l'utilisateur ;
  // l'entrée sur l'écran Lichess, qui a réellement besoin de
  // _lichessPuzzleSyncDisplayMode(), l'appelle déjà elle-même séparément).
  const btnStartLichess = document.getElementById("btn-start-lichess");
  if (btnStartLichess) btnStartLichess.disabled = !_boardOk || !_lichessHasToken || !_lichessNetworkAvailable;
  _applyLichessPuzzleBoardState();
}

// Déclenche une vérification serveur du réseau Lichess (issue #368, partie
// 1) — une seule à la fois (_lichessNetworkCheckPending), jamais de
// requêtes en rafale : un appel reçu pendant qu'une vérification est déjà
// en cours est simplement ignoré, la minuterie ou le prochain évènement
// online/offline en déclenchera une autre.
let _lichessNetworkAvailable = true;  // supposé disponible jusqu'à preuve du contraire
let _lichessNetworkCheckPending = false;
let _lichessNetworkCheckTimer = null;
let _onLichessConfigScreen = false;  // vrai tant que l'écran config_lichess est affiché
const LICHESS_NETWORK_CHECK_INTERVAL_MS = 20000;
// Issue #416, point 3 : intervalle RAPPROCHÉ tant que la dernière mesure
// connue est "lente" ou pire — pour que l'état de stabilité (fenêtre de
// _INDICATOR_RECENT_WINDOW mesures côté serveur) se reconstitue plus vite
// après un incident, sans jamais envoyer de requêtes en rafale (10s reste
// largement au-dessus de toute mesure réelle observée). Retour automatique
// à l'intervalle normal dès que l'état redevient "correcte" ou mieux.
const LICHESS_NETWORK_CHECK_INTERVAL_FAST_MS = 10000;
const _LICHESS_NET_SLOW_STATES_FOR_INTERVAL = new Set(["lente", "tres_lente", "execrable", "pas_de_connexion"]);
let _lichessNetworkCheckIntervalMs = LICHESS_NETWORK_CHECK_INTERVAL_MS;

function _lichessNetworkCheckNow() {
  if (_lichessNetworkCheckPending) return;
  _lichessNetworkCheckPending = true;
  sendAction({ type: "lichess_network_check" });
}

// Point d'entrée UNIQUE pour (re)démarrer la minuterie (voir
// test_issue412_lichess_net_indicator_e2e.py::test_appjs_minuterie_config_lichess_reutilisee_jamais_une_seconde
// — un seul appel à la primitive native de minuterie doit exister dans
// tout le fichier) : aussi bien l'entrée sur l'écran que l'ajustement
// d'intervalle (issue #416, point 3) passent par cette même fonction.
function _lichessNetworkSetInterval(ms) {
  _lichessNetworkCheckIntervalMs = ms;
  if (_lichessNetworkCheckTimer) clearInterval(_lichessNetworkCheckTimer);
  _lichessNetworkCheckTimer = setInterval(_lichessNetworkCheckNow, ms);
}

// Issue #416, point 3 : appelée à chaque "lichess_network_status" reçu —
// ne change rien si l'intervalle voulu est déjà celui en cours (pas de
// redémarrage inutile de la minuterie).
function _lichessNetworkMaybeAdjustInterval() {
  if (!_onLichessConfigScreen) return;
  const desired = _LICHESS_NET_SLOW_STATES_FOR_INTERVAL.has(_lichessNetIndicatorState)
    ? LICHESS_NETWORK_CHECK_INTERVAL_FAST_MS : LICHESS_NETWORK_CHECK_INTERVAL_MS;
  if (desired === _lichessNetworkCheckIntervalMs) return;
  _lichessNetworkSetInterval(desired);
}

// Évènements de connexion du navigateur (issue #368, partie 1, point c) —
// ne déclenchent une vérification QUE si l'écran Lichess est ouvert (pas de
// requête pour un changement de réseau survenu sur un autre écran).
// "offline" grise immédiatement (retour local, sans attendre la réponse
// serveur) ; la vérification serveur qui suit confirme/corrige.
window.addEventListener("online", () => {
  if (_onLichessConfigScreen) _lichessNetworkCheckNow();
});
window.addEventListener("offline", () => {
  if (!_onLichessConfigScreen) return;
  _lichessNetworkAvailable = false;
  _applyLichessNetworkState();
  _lichessNetworkCheckNow();
});

// ── Indicateur permanent "baromètre" de connexion Lichess (issue #412 ;
// échelle de qualité à 7 niveaux + adéquation à la cadence : issue #413) ──
// Réutilise EXACTEMENT les vérifications déjà existantes (#368/#375 sur
// l'écran de configuration, #410 pendant la recherche d'adversaire) —
// aucun appel réseau n'est déclenché par ce bloc, seulement l'affichage
// de ce que ces vérifications ont déjà mesuré (socket.on("lichess_network_status"),
// voir plus bas). Jamais la couleur seule : toujours un mot associé
// (_LICHESS_NET_LABEL_KEY ci-dessous).
let _lichessNetIndicatorState = null;       // null tant qu'aucune mesure reçue : "checking"
let _lichessNetModalSnapshot = null;        // dernier payload reçu, pour le bouton Copier
let _lichessCadenceFit = null;              // dernière table famille -> verdict reçue (issue #413)
// Issue #416, point 0 : vrai tant que la fenêtre de détails est ouverte —
// permet de la rafraîchir EN DIRECT à chaque nouvelle mesure reçue
// (lichess_network_status) sans jamais la rouvrir/refermer ni lui voler le
// focus une seconde fois (voir socket.on("lichess_network_status"...) et
// socket.on("lichess_network_indicator_snapshot"...) plus bas).
let _lichessNetModalOpen = false;

// Échelle de qualité (issue #413, du meilleur au pire) — remplace les
// quatre anciens états bon/lent/instable/hors_ligne de #412. Valeurs
// identiques à _QUALITY_LEVELS_ORDER + "pas_de_connexion" (côté Python,
// game_manager_modes/lichess.py) : jamais une seconde classification ici,
// seulement l'affichage de l'état déjà calculé côté serveur.
const _LICHESS_NET_STATES = [
  "excellente", "bonne", "correcte", "lente", "tres_lente", "execrable",
  "pas_de_connexion", "checking",
];
const _LICHESS_NET_LABEL_KEY = {
  excellente: "lichess.net.etat.excellente",
  bonne: "lichess.net.etat.bonne",
  correcte: "lichess.net.etat.correcte",
  lente: "lichess.net.etat.lente",
  tres_lente: "lichess.net.etat.tres_lente",
  execrable: "lichess.net.etat.execrable",
  pas_de_connexion: "lichess.net.etat.pas_de_connexion",
  checking: "common.verification",
};
const _LICHESS_NET_EXPLAIN_KEY = {
  excellente: "lichess.net.explication.excellente",
  bonne: "lichess.net.explication.bonne",
  correcte: "lichess.net.explication.correcte",
  lente: "lichess.net.explication.lente",
  tres_lente: "lichess.net.explication.tres_lente",
  execrable: "lichess.net.explication.execrable",
  pas_de_connexion: "lichess.net.explication.pas_de_connexion",
  checking: "lichess.net.explication.verification",
};

// Adéquation à la cadence (issue #413) — mots affichés pour chaque
// verdict de la table Python (_CADENCE_FIT_TABLE), jamais une couleur
// seule. Ordre d'affichage des familles dans la fenêtre de détails/le
// résumé copié.
const _LICHESS_CADENCE_VERDICT_KEY = {
  convient: "lichess.net.cadence.convient",
  deconseille: "lichess.net.cadence.deconseille",
  a_eviter: "lichess.net.cadence.a_eviter",
};
const _LICHESS_CADENCE_FAMILIES = ["longue", "rapide", "blitz", "bullet"];

// Famille de cadence (issue #413) par préréglage de l'écran de
// configuration (#cfg-lichess-cadence) — valeurs précalculées depuis la
// MÊME classification que le reste du code (game.py::speed_key_for_clock
// + CLOCK_PRESETS, game_manager_modes/lichess.py::cadence_family_for_preset),
// jamais une seconde règle de seuils ici. Un nouveau préréglage ajouté à
// #cfg-lichess-cadence doit aussi recevoir une entrée ici — garde :
// test_issue413_lichess_cadence_fit.py (compare à cadence_family_for_preset
// pour chaque clé de CLOCK_PRESETS).
const _LICHESS_CADENCE_KEY_FAMILY = {
  "10+0": "rapide",
  "15+10": "rapide",
  "30+0": "longue",
  "60+0": "longue",
  "90+30": "longue",
};

// Cadence favorite (issue #418) : préférence mémorisée côté serveur
// (config.json, champ "lichess_favorite_cadence" — même mécanisme de
// mémorisation que "lichess_puzzle_session_size") et appliquée comme
// sélection initiale à chaque ouverture de l'écran #cfg-lichess-cadence.
// Repli silencieux sur ce défaut (15+10, comportement actuel inchangé) si
// la valeur mémorisée est absente, vide, ou invalide (ex. préréglage
// retiré depuis) — jamais d'erreur, jamais une cadence hors de celles déjà
// proposées par #cfg-lichess-cadence (_LICHESS_CADENCE_KEY_FAMILY ci-dessus
// est la SEULE liste de référence, jamais dupliquée ici).
const LICHESS_DEFAULT_CADENCE = "15+10";
let _lichessFavoriteCadence = "";

function _lichessCadenceIsValidPreset(value) {
  return Object.prototype.hasOwnProperty.call(_LICHESS_CADENCE_KEY_FAMILY, value);
}

function _lichessResolvedFavoriteCadence() {
  return _lichessCadenceIsValidPreset(_lichessFavoriteCadence) ? _lichessFavoriteCadence : LICHESS_DEFAULT_CADENCE;
}

// Appelée à chaque arrivée de "config_data" (voir socket.on ci-dessous),
// donc à chaque ouverture réelle de l'écran de configuration Lichess
// (app.js émet "config_get" dès l'entrée sur "config_lichess") — jamais
// pendant une recherche ou une partie en cours (le rejeu après annulation,
// lichessAbortedReplay(), reprend lui la cadence DE LA PARTIE ANNULÉE,
// jamais cette favorite, voir _lichessReplaySettings).
function _lichessApplyFavoriteCadenceSelection() {
  const select = document.getElementById("cfg-lichess-cadence");
  if (select) select.value = _lichessResolvedFavoriteCadence();
  _lichessUpdateCadenceFavoriteUI();
}

function _lichessUpdateCadenceFavoriteUI() {
  const select = document.getElementById("cfg-lichess-cadence");
  const note = document.getElementById("lichess-cadence-favorite-note");
  const btn = document.getElementById("btn-lichess-cadence-favorite");
  if (!select) return;
  const resolved = _lichessResolvedFavoriteCadence();
  const label = resolved.replace("+", " + ");
  if (note) note.textContent = t("lichess.cadence_favorite_actuelle", { cadence: label });
  if (btn) {
    // Boutons à texte dynamique (issue #390, point 8) : aucun data-i18n
    // statique en HTML, retraduit ici ET par _refreshDynamicLabels() au
    // changement de langue.
    const isCurrent = select.value === resolved;
    btn.disabled = isCurrent;
    btn.textContent = t(isCurrent ? "lichess.cadence_est_favorite" : "lichess.cadence_definir_favorite");
  }
}

function lichessSetFavoriteCadence() {
  const select = document.getElementById("cfg-lichess-cadence");
  if (!select) return;
  _lichessFavoriteCadence = select.value;
  socket.emit("config_save", { lichess_favorite_cadence: _lichessFavoriteCadence });
  _lichessUpdateCadenceFavoriteUI();
  afficherToast(
    t("toast.lichess_cadence_favorite_definie", { cadence: select.value.replace("+", " + ") }),
    "success",
  );
}

// Navigateur hors ligne (issue #412) : remplace l'état serveur tout de
// suite, sans attendre une vérification — signal local immédiat et sans
// coût, même logique que _lichessNetworkAvailable=false ci-dessus pour le
// bandeau #368.
function _lichessNetIndicatorEffectiveState() {
  if (typeof navigator.onLine === "boolean" && !navigator.onLine) return "pas_de_connexion";
  return _lichessNetIndicatorState || "checking";
}

// Mention non bloquante près du bouton de lancement (issue #413) — purement
// indicative, ne désactive jamais #btn-start-lichess (la vérification
// bloquante reste celle de #410, inchangée).
function _lichessCadenceFamilyForPreset(value) {
  return _LICHESS_CADENCE_KEY_FAMILY[value] || "longue";
}

function _lichessUpdateCadenceMention() {
  const note = document.getElementById("lichess-cadence-fit-note");
  const select = document.getElementById("cfg-lichess-cadence");
  if (!note || !select) return;
  const family = _lichessCadenceFamilyForPreset(select.value);
  const verdict = _lichessCadenceFit ? _lichessCadenceFit[family] : null;
  note.classList.remove("lichess-banner-warning", "lichess-banner-danger");
  if (!verdict || verdict === "convient") {
    note.classList.add("hidden");
    note.textContent = "";
    return;
  }
  note.classList.add(verdict === "a_eviter" ? "lichess-banner-danger" : "lichess-banner-warning");
  note.textContent = t(verdict === "a_eviter" ? "lichess.net.cadence.mention_a_eviter" : "lichess.net.cadence.mention_deconseille");
  note.classList.remove("hidden");
}

function _lichessNetIndicatorRender() {
  const pill = document.getElementById("lichess-net-pill");
  const text = document.getElementById("lichess-net-pill-text");
  if (!pill || !text) return;
  const state = _lichessNetIndicatorEffectiveState();
  _LICHESS_NET_STATES.forEach(s => pill.classList.remove("pill-lichess-" + s));
  pill.classList.add("pill-lichess-" + state);
  text.textContent = t(_LICHESS_NET_LABEL_KEY[state]);
  pill.title = t(_LICHESS_NET_EXPLAIN_KEY[state]);
}

// Visible seulement sur les écrans Lichess concernés (config, recherche
// d'adversaire) — jamais pendant une partie en cours : aucune vérification
// périodique dédiée n'existe pendant le jeu (#410 ne couvre que
// avant/pendant la recherche), un indicateur affiché sans jamais se
// rafraîchir donnerait une fausse impression de fraîcheur, pire qu'une
// absence d'indicateur.
function _lichessNetIndicatorSetVisible(visible) {
  const pill = document.getElementById("lichess-net-pill");
  if (pill) pill.classList.toggle("hidden", !visible);
  if (visible) _lichessNetIndicatorRender();
}

window.addEventListener("online", _lichessNetIndicatorRender);
window.addEventListener("offline", _lichessNetIndicatorRender);

function lichessNetIndicatorOpen() {
  _lichessNetModalOpen = true;
  socket.emit("lichess_network_indicator_details", {});
}

function lichessNetIndicatorClose() {
  _lichessNetModalOpen = false;
  const overlay = document.getElementById("lichess-net-modal-overlay");
  if (overlay) overlay.classList.remove("open");
}

document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  const overlay = document.getElementById("lichess-net-modal-overlay");
  if (overlay && overlay.classList.contains("open")) lichessNetIndicatorClose();
});

function _lichessNetFmtTime(tsSeconds) {
  if (typeof tsSeconds !== "number") return "—";
  return new Date(tsSeconds * 1000).toLocaleTimeString();
}

function _lichessNetFmtMs(ms) {
  return (typeof ms === "number") ? Math.round(ms) + " ms" : "—";
}

function _lichessNetFmtMsValue(ms) {
  return (typeof ms === "number") ? Math.round(ms) : "—";
}

// Issue #416, point 6 : explique le plafond "lente" posé par instabilité
// (voir game_manager_modes/lichess.py::_stability_cap_info — règle ET
// seuils INCHANGÉS depuis #413, seulement expliqués ici) — chiffres réels
// de la fenêtre récente, jamais un texte générique. Absent/inactif ->
// chaîne vide (ligne masquée).
function _lichessNetStabilityCapText(cap) {
  if (!cap || !cap.active) return "";
  const vars = {
    max: _lichessNetFmtMsValue(cap.max_elapsed_ms),
    mediane: _lichessNetFmtMsValue(cap.median_elapsed_ms),
    echecs: cap.failures_recent || 0,
    fenetre: cap.recent_window || 0,
  };
  const key = cap.reason === "echecs" ? "lichess.net.stabilite_limite_echecs" : "lichess.net.stabilite_limite_ecart";
  return t(key, vars);
}

function _lichessNetRenderStabilityCap(data) {
  const el = document.getElementById("lichess-net-modal-stability");
  if (!el) return;
  const texte = _lichessNetStabilityCapText(data && data.stability_cap);
  el.textContent = texte;
  el.classList.toggle("hidden", !texte);
}

// Issue #416, point 0 : liste "Dernières vérifications" visible DANS la
// fenêtre (pas seulement dans le résumé copié) — reconstruite entièrement
// à chaque rafraîchissement (historique court, jamais d'animation à
// préserver) ; même ordre/texte que _lichessNetSummaryText ci-dessous,
// jamais une seconde mise en forme.
function _lichessNetRenderHistoryList(data) {
  const list = document.getElementById("lichess-net-modal-history");
  if (!list) return;
  list.innerHTML = "";
  (data.history || []).forEach(m => {
    const li = document.createElement("li");
    li.textContent = t("lichess.net.resume_ligne", {
      heure: _lichessNetFmtTime(m.ts),
      resultat: t(m.ok ? "lichess.net.resume_ok" : "lichess.net.resume_echec"),
      ms: _lichessNetFmtMs(m.elapsed_ms),
    });
    list.appendChild(li);
  });
}

function _lichessNetRenderModal(data) {
  const state = (data && data.state) || "checking";
  const explainEl = document.getElementById("lichess-net-modal-explain");
  if (explainEl) explainEl.textContent = t(_LICHESS_NET_EXPLAIN_KEY[state] || _LICHESS_NET_EXPLAIN_KEY.checking);
  _lichessNetRenderStabilityCap(data);
  const lastEl = document.getElementById("lichess-net-modal-last");
  if (lastEl) lastEl.textContent = _lichessNetFmtTime(data.last_check_ts);
  const elapsedEl = document.getElementById("lichess-net-modal-elapsed");
  if (elapsedEl) elapsedEl.textContent = _lichessNetFmtMs(data.last_elapsed_ms);
  const medianEl = document.getElementById("lichess-net-modal-median");
  if (medianEl) medianEl.textContent = _lichessNetFmtMs(data.median_elapsed_ms) + " / " + _lichessNetFmtMs(data.max_elapsed_ms);
  const failuresEl = document.getElementById("lichess-net-modal-failures");
  if (failuresEl) failuresEl.textContent = (data.failures_recent || 0) + " / " + (data.recent_window || 0);
  const browserEl = document.getElementById("lichess-net-modal-browser");
  if (browserEl) browserEl.textContent = t(navigator.onLine ? "lichess.net.navigateur_en_ligne" : "lichess.net.navigateur_hors_ligne");
  const versionEl = document.getElementById("lichess-net-modal-version");
  if (versionEl) versionEl.textContent = data.app_version || "—";
  const fit = data.cadence_fit || {};
  _LICHESS_CADENCE_FAMILIES.forEach((fam) => {
    const el = document.getElementById("lichess-net-modal-cadence-" + fam);
    if (!el) return;
    const key = _LICHESS_CADENCE_VERDICT_KEY[fit[fam]];
    el.textContent = key ? t(key) : "—";
  });
  _lichessNetRenderHistoryList(data);
  const fallback = document.getElementById("lichess-net-modal-fallback");
  if (fallback) { fallback.style.display = "none"; fallback.value = ""; }
}

// Résumé texte brut pour le bouton "Copier" (issue #412) — aucune donnée
// personnelle (pas de jeton, pseudo Lichess ni adresse IP) : seulement
// l'état, les mesures de temps de réponse et le navigateur/la version.
function _lichessNetSummaryText(data) {
  const state = (data && data.state) || "checking";
  const lines = [
    t("lichess.net.resume_titre"),
    t("lichess.net.resume_genere_le", { date: new Date().toLocaleString() }),
    t("lichess.net.resume_etat", { etat: t(_LICHESS_NET_LABEL_KEY[state]) }),
  ];
  const capTexte = _lichessNetStabilityCapText(data.stability_cap);
  if (capTexte) lines.push(capTexte);
  lines.push(
    t("lichess.net.resume_derniere_verif", { valeur: _lichessNetFmtTime(data.last_check_ts) }),
    t("lichess.net.resume_temps_reponse", { valeur: _lichessNetFmtMs(data.last_elapsed_ms) }),
    t("lichess.net.resume_mediane", { valeur: _lichessNetFmtMs(data.median_elapsed_ms) }),
    t("lichess.net.resume_maximum", { valeur: _lichessNetFmtMs(data.max_elapsed_ms) }),
    t("lichess.net.resume_echecs", { count: data.failures_recent || 0, window: data.recent_window || 0 }),
    t("lichess.net.resume_navigateur", { valeur: t(navigator.onLine ? "lichess.net.navigateur_en_ligne" : "lichess.net.navigateur_hors_ligne") }),
    t("lichess.net.resume_version", { valeur: data.app_version || "—" }),
    "",
    t("lichess.net.resume_cadence_titre"),
  );
  const fit = data.cadence_fit || {};
  _LICHESS_CADENCE_FAMILIES.forEach((fam) => {
    const key = _LICHESS_CADENCE_VERDICT_KEY[fit[fam]];
    lines.push(t("lichess.net.resume_cadence_ligne", {
      famille: t("lichess.net.cadence." + fam),
      verdict: key ? t(key) : "—",
    }));
  });
  lines.push("", t("lichess.net.resume_liste_titre"));
  (data.history || []).forEach(m => {
    lines.push(t("lichess.net.resume_ligne", {
      heure: _lichessNetFmtTime(m.ts),
      resultat: t(m.ok ? "lichess.net.resume_ok" : "lichess.net.resume_echec"),
      ms: _lichessNetFmtMs(m.elapsed_ms),
    }));
  });
  return lines.join("\n");
}

// Repli en cas de refus du presse-papiers — même motif que "Copier le PGN"
// (issue #408, voir retransEndCopyPgn) : zone de texte visible, contenu
// déjà sélectionné pour un copier manuel (Ctrl+C).
function lichessNetIndicatorCopy() {
  if (!_lichessNetModalSnapshot) return;
  const summary = _lichessNetSummaryText(_lichessNetModalSnapshot);
  const onFail = () => {
    afficherToast(t("lichess.net.copie_echec"), "warning");
    const fallback = document.getElementById("lichess-net-modal-fallback");
    if (fallback) {
      fallback.value = summary;
      fallback.style.display = "block";
      fallback.focus();
      fallback.select();
    }
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(summary).then(() => {
      afficherToast(t("lichess.net.copie_ok"), "success");
    }).catch(onFail);
  } else {
    onFail();
  }
}


// ── ÉCHIQUIER — construction et rendu ─────────────────────

function buildBoard() {
  const board = document.getElementById("board");
  board.innerHTML = "";

  const rankCoord = document.getElementById("coord-rank");
  rankCoord.innerHTML = "";
  const ranks = _boardFlipped ? [0,1,2,3,4,5,6,7] : [7,6,5,4,3,2,1,0];
  ranks.forEach(r => {
    const s = document.createElement("span");
    s.textContent = r + 1;
    rankCoord.appendChild(s);
  });
  const fileCoord = document.getElementById("coord-file");
  fileCoord.innerHTML = "";
  const files = _boardFlipped ? "hgfedcba".split("") : "abcdefgh".split("");
  files.forEach(f => {
    const s = document.createElement("span");
    s.textContent = f;
    fileCoord.appendChild(s);
  });

  const rankOrder = _boardFlipped ? [0,1,2,3,4,5,6,7] : [7,6,5,4,3,2,1,0];
  const fileOrder = _boardFlipped ? [7,6,5,4,3,2,1,0] : [0,1,2,3,4,5,6,7];
  for (const rank of rankOrder) {
    for (const file of fileOrder) {
      const sq = document.createElement("div");
      const isLight = (rank + file) % 2 === 1;
      sq.className = `square ${isLight ? 'light' : 'dark'}`;
      sq.id = `sq-${file}-${rank}`;
      board.appendChild(sq);
    }
  }
}

function fenToBoard(fen) {
  const rows = fen.split("/");
  const grid = {};
  for (let rank = 7; rank >= 0; rank--) {
    let file = 0;
    const row = rows[7 - rank];
    for (const ch of row) {
      if (ch >= '1' && ch <= '8') {
        file += parseInt(ch);
      } else {
        grid[`${file}-${rank}`] = ch;
        file++;
      }
    }
  }
  return grid;
}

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

function renderBoard(fen, from, to, bestFrom, bestTo, feedbackSq, feedbackClass) {
  updateMaterial(fen);
  const grid = fenToBoard(fen);
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const id = `${file}-${rank}`;
      const sq = document.getElementById(`sq-${id}`);
      if (!sq) continue;
      const piece = grid[id];
      sq.innerHTML = piece ? (PIECES[piece] || esc(piece)) : "";
      const isLight = (rank + file) % 2 === 1;
      sq.className = `square ${isLight ? 'light' : 'dark'}`;
      if (from     && id === from)     sq.classList.add("last-move-from");
      if (to       && id === to)       sq.classList.add("last-move-to");
      if (bestFrom && id === bestFrom) sq.classList.add("highlight-best-from");
      if (bestTo   && id === bestTo)   sq.classList.add("highlight-best-to");
      if (feedbackSq && id === feedbackSq && feedbackClass)
        sq.classList.add(`feedback-${feedbackClass}`);
    }
  }
}

function uciToCoords(uci) {
  if (!uci || uci.length < 4) return [null, null];
  const files = "abcdefgh";
  const fromFile = files.indexOf(uci[0]);
  const fromRank = parseInt(uci[1]) - 1;
  const toFile   = files.indexOf(uci[2]);
  const toRank   = parseInt(uci[3]) - 1;
  return [`${fromFile}-${fromRank}`, `${toFile}-${toRank}`];
}

function uciToAlgebraic(uci) {
  if (!uci || uci.length < 4) return [null, null];
  return [uci.slice(0, 2), uci.slice(2, 4)];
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

// ── Flip échiquier ────────────────────────────────────────────────────────

function flipBoard() {
  _boardFlipped = !_boardFlipped;
  buildBoard();
  // Mettre à jour le titre du bouton
  const btn = document.getElementById("btn-flip");
  if (btn) btn.title = t(_boardFlipped ? "game.flip_blancs" : "game.flip_noirs");
  // Inverser les noms et matériaux
  const topName  = document.getElementById("player-top-name");
  const botName  = document.getElementById("player-bottom-name");
  const topMat   = document.getElementById("material-top");
  const botMat   = document.getElementById("material-bottom");
  if (topName && botName) {
    const tmp = topName.textContent; topName.textContent = botName.textContent; botName.textContent = tmp;
    const tmpC = topName.style.color; topName.style.color = botName.style.color; botName.style.color = tmpC;
  }
  // Les pendules Lichess doivent rester sur la ligne de leur joueur,
  // comme les noms qui viennent d'être échangés ci-dessus (issue #316,
  // point 3).
  _lichessClockRowsSwapped = !_lichessClockRowsSwapped;
  if (_lichessLastClockData) _lichessRenderClock(_lichessLastClockData);
  // material est géré par updateMaterial() qui tient compte de _boardFlipped
  // Issue #343 : sur l'écran d'analyse (panel-gameover), la position à
  // afficher est reviewFens[reviewIdx] — PAS currentFen, qui n'est jamais mis
  // à jour par le chemin "Analyse → Coller PGN" (ni par la reprise d'une
  // partie jouée dans AlChess, qui alimente reviewFens de la même façon) et
  // reste donc à sa valeur par défaut (position de départ). renderReview()
  // redessine pièces, dernier coup, flèches et légende dans la nouvelle
  // orientation, et réoriente la barre d'évaluation (issue #341) — tout
  // depuis le cache déjà en mémoire (_reviewLinesCache), jamais une nouvelle
  // requête moteur. reviewIdx n'est pas modifié : l'historique et le titre
  // de navigation restent inchangés. flipBoard() est partagé par tous les
  // écrans (jeu, labo...) : ce chemin ne s'applique que si l'écran d'analyse
  // est bien affiché.
  const panelGameover = document.getElementById("panel-gameover");
  if (panelGameover && panelGameover.style.display !== "none") {
    renderReview();
    return;
  }
  // Autres écrans : re-rendre la position courante depuis currentFen
  const fen = currentFen || "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR";
  renderBoard(fen, null, null, null, null, null, null);
}

// ── Échiquier review ──────────────────────────────────────────────────────


function buildBoardReview() {
  const board = document.getElementById("board");
  if (!board) return;
  board.innerHTML = "";
  const rankOrder = _boardFlipped ? [0,1,2,3,4,5,6,7] : [7,6,5,4,3,2,1,0];
  const fileOrder = _boardFlipped ? [7,6,5,4,3,2,1,0] : [0,1,2,3,4,5,6,7];
  for (const rank of rankOrder) {
    for (const file of fileOrder) {
      const sq = document.createElement("div");
      const isLight = (rank + file) % 2 === 1;
      sq.className = `square ${isLight ? 'light' : 'dark'}`;
      sq.id = `sq-${file}-${rank}`;
      board.appendChild(sq);
    }
  }
}


// ── CONFIG PÉDAGOGIQUE — ELO, moteur, couleur, démarrage ──

const ELO_LABEL_KEYS = [
  [1320, "elo.debutant"],
  [1400, "elo.debutant_confirme"],
  [1500, "elo.joueur_confirme"],
  [1600, "elo.intermediaire"],
  [1700, "elo.intermediaire_plus"],
  [1800, "elo.avance"],
  [1900, "elo.avance_plus"],
  [2000, "elo.expert"],
  [2200, "elo.maitre"],
  [2400, "elo.grand_maitre"],
  [3190, "elo.niveau_max"],
];

function eloLabel(elo) {
  let label = t(ELO_LABEL_KEYS[0][1]);
  for (const [seuil, key] of ELO_LABEL_KEYS) {
    if (elo >= seuil) label = t(key);
  }
  return label;
}

function adjustElo(delta) {
  const input = document.getElementById("cfg-elo");
  let val = parseInt(input.value) + delta;
  val = Math.max(1320, Math.min(3190, val));
  input.value = val;
  _updateEloLabel(val);
}

function clampElo() {
  const input = document.getElementById("cfg-elo");
  let val = parseInt(input.value);
  if (isNaN(val)) return;
  val = Math.max(1320, Math.min(3190, val));
  _updateEloLabel(val);
}

function _updateEloLabel(elo) {
  const el = document.getElementById("cfg-elo-label");
  if (el) el.textContent = `~${elo} Elo — ${eloLabel(elo)}`;
  const analyseLbl = document.getElementById("cfg-analyse-label");
  const analyseChk = document.getElementById("cfg-analyse");
  if (analyseLbl && analyseChk) {
    analyseLbl.textContent = analyseChk.checked ? t("common.activee") : t("common.desactivee");
  }
}

function selectColor(color) {
  _selectedColor = color;
  document.getElementById("cfg-white").classList.toggle("selected",  color === "white");
  document.getElementById("cfg-black").classList.toggle("selected",  color === "black");
  document.getElementById("cfg-random").classList.toggle("selected", color === "random");
}

let _selectedEngine = "stockfish";

// Disponibilité des moteurs — mise à jour par les événements socket "*_status".
// Tant que le serveur n'a pas répondu on suppose disponible pour ne pas griser à tort.
let _stockfishAvailable = true;
let _maiaAvailable = true;
let _rodentAvailable = true;
// true si le serveur tourne sous Windows — seul cas où le téléchargement
// des binaires Rodent IV depuis GitHub est proposé (issue #131).
let _rodentDownloadable = false;
// true pendant un téléchargement Rodent IV en cours (issue #190) — évite un second
// déclenchement si l'utilisateur reclique sur la carte pendant le téléchargement.
let _rodentDownloadInProgress = false;

// Grise les boutons Stockfish (config péda + labo) et affiche le message
// d'indisponibilité si absent. Ré-appelé au changement de langue.
function _applyStockfishAvailability() {
  const msg = t("engine.stockfish.unavailable");
  [["cfg-engine-stockfish", "cfg-stockfish-unavailable"],
   ["labo-eng-sf",          "labo-stockfish-unavailable"]].forEach(([btnId, msgId]) => {
    const btn = document.getElementById(btnId);
    const box = document.getElementById(msgId);
    if (btn) {
      btn.classList.toggle("engine-unavailable", !_stockfishAvailable);
      if (_stockfishAvailable) btn.removeAttribute("title");
      else                     btn.setAttribute("title", msg);
    }
    if (box) box.style.display = _stockfishAvailable ? "none" : "block";
  });
  _checkNoEngineAvailable();
}

// Grise les boutons Maia (config péda + labo) et affiche le message
// d'indisponibilité si absent. Ré-appelé au changement de langue.
function _applyMaiaAvailability() {
  const msg = t("engine.maia.unavailable");
  [["cfg-engine-maia", "cfg-maia-unavailable"],
   ["labo-eng-maia",   "labo-maia-unavailable"]].forEach(([btnId, msgId]) => {
    const btn = document.getElementById(btnId);
    const box = document.getElementById(msgId);
    if (btn) {
      btn.classList.toggle("engine-unavailable", !_maiaAvailable);
      if (_maiaAvailable) btn.removeAttribute("title");
      else                btn.setAttribute("title", msg);
    }
    if (box) box.style.display = _maiaAvailable ? "none" : "block";
  });
  _checkNoEngineAvailable();
}

// Grise les boutons Rodent (config péda + labo) et affiche le message
// d'indisponibilité quand le moteur ne répond pas. Ré-appelé à chaque changement
// de langue via _refreshDynamicLabels() pour retraduire le tooltip.
function _applyRodentAvailability() {
  const msg = t("engine.rodent.unavailable");
  const downloadHint = t("engine.rodent.download");
  const downloadState = _rodentDownloadable && !_rodentAvailable;
  const tagline = downloadState ? t("engine.rodent.install") : t("config.tagline.rodent");
  [["cfg-engine-rodent", "cfg-rodent-unavailable", "cfg-rodent-icon"],
   ["labo-eng-rodent",   "labo-rodent-unavailable", "labo-rodent-icon"]].forEach(([btnId, msgId, iconId]) => {
    const btn = document.getElementById(btnId);
    const box = document.getElementById(msgId);
    const icon = document.getElementById(iconId);
    if (btn) {
      btn.classList.toggle("engine-unavailable", !_rodentAvailable && !downloadState);
      btn.classList.toggle("engine-downloadable", downloadState);
      if (_rodentAvailable)   btn.removeAttribute("title");
      else if (downloadState) btn.setAttribute("title", downloadHint);
      else                    btn.setAttribute("title", msg);
      const taglineEl = btn.querySelector(".engine-tagline");
      if (taglineEl) taglineEl.textContent = tagline;
    }
    if (icon) icon.textContent = downloadState ? "⬇" : "🐭";
    if (box) box.style.display = (!_rodentAvailable && !downloadState) ? "block" : "none";
  });
  _checkNoEngineAvailable();
}

// Point d'entrée onclick des cartes Rodent (config péda + labo) : bascule entre
// sélection normale du moteur et déclenchement du téléchargement selon l'état
// courant (issue #190 — la carte elle-même devient le bouton de téléchargement).
function rodentCardClick(context) {
  if (_rodentDownloadable && !_rodentAvailable) {
    downloadRodent();
    return;
  }
  if (context === "labo") laboSelectEngine("rodent");
  else                     selectEngine("rodent");
}

// Télécharge les binaires Rodent IV depuis GitHub (Windows uniquement, issue #131).
// Déclenché par un clic sur la carte cfg-engine-rodent / labo-eng-rodent quand
// Rodent est indisponible mais téléchargeable (issue #190).
function downloadRodent() {
  if (_rodentDownloadInProgress) return;
  _rodentDownloadInProgress = true;
  ["cfg-engine-rodent", "labo-eng-rodent"].forEach(id => {
    const btn = document.getElementById(id);
    if (btn) btn.classList.add("engine-downloading");
  });
  ["cfg-rodent-download-status", "labo-rodent-download-status"].forEach(id => {
    const status = document.getElementById(id);
    if (status) status.textContent = t("engine.rodent.downloading");
  });
  socket.emit("download_rodent", {});
}

// Vérifie si aucun moteur n'est disponible — grise le bouton Démarrer et affiche l'alerte.
function _checkNoEngineAvailable() {
  const noEngine = !_stockfishAvailable && !_maiaAvailable && !_rodentAvailable;
  const alertBox = document.getElementById("cfg-no-engine-alert");
  const btnStart = document.getElementById("btn-start-peda");
  if (alertBox) alertBox.style.display = noEngine ? "block" : "none";
  if (btnStart) {
    btnStart.disabled = noEngine;
    btnStart.style.opacity = noEngine ? "0.4" : "";
  }
}

function selectEngine(engine) {
  if (engine === "stockfish" && !_stockfishAvailable) {
    afficherToast(t("engine.stockfish.unavailable"), "warning");
    return;
  }
  if (engine === "maia" && !_maiaAvailable) {
    afficherToast(t("engine.maia.unavailable"), "warning");
    return;
  }
  if (engine === "rodent" && !_rodentAvailable) {
    afficherToast(t("engine.rodent.unavailable"), "warning");
    return;
  }
  _selectedEngine = engine;
  document.getElementById("cfg-engine-stockfish").classList.toggle("selected", engine === "stockfish");
  document.getElementById("cfg-engine-maia").classList.toggle("selected",      engine === "maia");
  document.getElementById("cfg-engine-rodent").classList.toggle("selected",    engine === "rodent");
  document.getElementById("cfg-section-stockfish").classList.toggle("cfg-section-hidden", engine !== "stockfish");
  document.getElementById("cfg-section-maia").classList.toggle("cfg-section-hidden",      engine !== "maia");
  document.getElementById("cfg-section-rodent").classList.toggle("cfg-section-hidden",    engine !== "rodent");
}

// Personnalités Rodent IV (valeurs EXACTES de l'option UCI combo "Personality"
// du binaire 0.33 — doivent correspondre à RODENT_PERSONALITIES côté Python).
// "Bosboom.txt" garde son extension dans la déclaration UCI : on l'envoie telle
// quelle mais on l'affiche sans le .txt.
const RODENT_PERSONALITIES = [
  "Alekhine", "Amanda", "Ampere", "Anand", "Anderssen", "Bosboom.txt",
  "Botvinnik", "Cloe", "Deborah", "Defender", "Dynamic", "Fischer",
  "Grumpy", "Karpov", "Kasparov", "Kortchnoi", "Larsen", "Lasker",
  "Marshall", "Morphy", "Nimzowitsch", "Partisan", "Pawnsacker", "Pedrita",
  "Petrosian", "Preston", "Reti", "Rubinstein", "Simple", "Spassky",
  "Spitfire", "Steinitz", "Strangler", "Tarrasch", "Tal", "Topalov",
];
const RODENT_PERSONALITY_DEFAULT = "Tal";

// Remplit un <select> avec les personnalités Rodent, Tal sélectionné par défaut.
function _populateRodentPersonalities(selectId) {
  const sel = document.getElementById(selectId);
  if (!sel || sel.options.length) return;
  RODENT_PERSONALITIES.forEach(p => {
    const opt = document.createElement("option");
    opt.value = p;                                 // valeur exacte envoyée au moteur
    opt.textContent = p.replace(/\.txt$/, "");     // affichage sans extension
    if (p === RODENT_PERSONALITY_DEFAULT) opt.selected = true;
    sel.appendChild(opt);
  });
}

const _rodentLabelKeys = [
  [800,  "rodent.grand_debutant"],
  [1000, "rodent.debutant"],
  [1200, "rodent.debutant_plus"],
  [1400, "rodent.inter_bas"],
  [1600, "rodent.inter"],
  [1800, "rodent.avance"],
  [2000, "rodent.expert"],
  [2200, "rodent.maitre"],
  [2400, "rodent.maitre_inter"],
  [2800, "rodent.elite"],
];

function _updateRodentLabel(val) {
  const el = document.getElementById("cfg-rodent-elo-label");
  if (!el) return;
  let label = val + " Elo";
  for (const [threshold, key] of _rodentLabelKeys) {
    if (val <= threshold) { label = `${val} Elo — ${t(key)}`; break; }
  }
  el.textContent = label;
}

function adjustRodentElo(delta) {
  const input = document.getElementById("cfg-rodent-elo");
  let val = parseInt(input.value) + delta;
  val = Math.max(800, Math.min(2800, val));
  input.value = val;
  _updateRodentLabel(val);
}

function clampRodentElo() {
  const input = document.getElementById("cfg-rodent-elo");
  let val = parseInt(input.value) || 800;
  val = Math.max(800, Math.min(2800, val));
  input.value = val;
  _updateRodentLabel(val);
}

function startGame() {
  const player    = document.getElementById("cfg-player").value.trim() || "Anonyme";
  const elo       = parseInt(document.getElementById("cfg-elo").value) || 1500;
  const pause     = document.getElementById("cfg-pause").value;
  const analyse   = document.getElementById("cfg-analyse")?.checked !== false;
  const bip       = document.getElementById("cfg-bip")?.checked === true;
  const maiaElo   = parseInt(document.getElementById("cfg-maia-elo")?.value) || 1500;
  const rodentElo    = parseInt(document.getElementById("cfg-rodent-elo")?.value) || 1200;
  const rodentPerso  = document.getElementById("cfg-rodent-personality")?.value || "Tal";
  sendAction({
    type: "start",
    player,
    color: _selectedColor,
    level: 5,
    elo,
    pause,
    analyse_active: analyse,
    bip_active: bip,
    engine_type: _selectedEngine,
    maia_elo: maiaElo,
    rodent_elo: rodentElo,
    rodent_personality: rodentPerso,
  });
}

// ── Barre WDL ─────────────────────────────────────────────────────────────

function updateWdlBar(wdl) {
  const container = document.getElementById("wdl-bar-container");
  if (!container) return;
  if (!wdl) { container.style.display = "none"; return; }
  container.style.display = "block";
  document.getElementById("wdl-win").style.width  = wdl.win  + "%";
  document.getElementById("wdl-draw").style.width = wdl.draw + "%";
  document.getElementById("wdl-loss").style.width = wdl.loss + "%";
  document.getElementById("wdl-win-pct").textContent  = wdl.win  > 5 ? wdl.win  + "%" : "";
  document.getElementById("wdl-draw-pct").textContent = wdl.draw > 5 ? wdl.draw + "%" : "";
  document.getElementById("wdl-loss-pct").textContent = wdl.loss > 5 ? wdl.loss + "%" : "";
}


// ── SOCKETIO — connexion et état général ──────────────────

const socket = io();

socket.on("board_error", (data) => {
  _boardOk          = false;
  _boardError       = true;
  _boardReconnecting = false;
  _syncVirtualCheckboxes();
  _retransUpdatePosPhysicalBtn();
  // Appel direct si locale déjà chargée, puis via promise pour garantir le bon locale
  _refreshDynamicLabels();
  _applyBoardBadge();
  (window.i18nReady || Promise.resolve()).then(() => { _refreshDynamicLabels(); _applyBoardBadge(); });
});

socket.on("board_ok", () => {
  _boardOk          = true;
  _boardError       = false;
  _boardReconnecting = false;
  _syncVirtualCheckboxes();
  _retransUpdatePosPhysicalBtn();
  // Réactivation des boutons `[data-needs-board]` déléguée à
  // _applyBoardBadge() ci-dessous — même mécanisme que la (re)désactivation
  // à la déconnexion (issue #366), plus de second mécanisme ad hoc ici.
  _refreshDynamicLabels();
  _applyBoardBadge();
  (window.i18nReady || Promise.resolve()).then(() => { _refreshDynamicLabels(); _applyBoardBadge(); });
});

// Module de lecture perdu alors que le périphérique reste visible sur le bus
// USB (ex. erreur de lecture logicielle) — état informatif distinct d'une
// absence confirmée, reconnexion automatique déjà en cours côté serveur
// (issue #314, point 4).
socket.on("board_reconnecting", () => {
  _boardOk          = false;
  _boardError       = false;
  _boardReconnecting = true;
  _syncVirtualCheckboxes();
  _retransUpdatePosPhysicalBtn();
  _refreshDynamicLabels();
  _applyBoardBadge();
  (window.i18nReady || Promise.resolve()).then(() => { _refreshDynamicLabels(); _applyBoardBadge(); });
});

socket.on("virtual_mode_active", () => {
  // Confirmation serveur que le mode virtuel est actif
  // Le déblocage des boutons est déjà fait côté client dans toggleVirtualMode()
  // Adapter le message de l'écran connecting
  const msg = document.getElementById("connecting-msg");
  const sub = document.getElementById("connecting-sub");
  if (msg) msg.textContent = t("game.demarrage_virtuel");
  if (sub) sub.textContent = t("game.mode_sans_echiquier");
});

socket.on("abandon_nulle_ok", () => {
  // Pendant WAIT_FISH : réactiver Abandonner + Nulle
  const b = document.querySelector(".btn-warning");
  if (b) { b.disabled = false; b.style.opacity = "1"; }
  const n = document.getElementById("btn-nulle");
  if (n) { n.disabled = false; n.style.opacity = "1"; }
});

socket.on("connect", () => {
  const overlay = document.getElementById("startup-overlay");
  if (overlay) setTimeout(() => { overlay.style.display = "none"; }, 5000);
  document.getElementById("status-dot").classList.add("connected");
  document.getElementById("status-text").textContent = t("status.connecte");
  _socketConnected = true;
  _initBasketSelects();
  _renderBasketSelects();
});

socket.on("disconnect", () => {
  document.getElementById("status-dot").classList.remove("connected");
  document.getElementById("status-text").textContent = t("status.deconnecte");
  _socketConnected = false;
});

// ── Filet de sécurité générique — erreur inattendue (issue #445) ───────────
// Toute erreur JS non attrapée ou promesse rejetée affiche un simple toast
// (jamais de changement d'écran ni d'état) et est journalisée côté serveur
// (message tronqué — un message/fichier/ligne d'erreur JS ne contient ni
// donnée personnelle ni jeton : ceux-ci ne sont de toute façon jamais
// envoyés au navigateur, voir docs/contexte/architecture.md). Limité en
// fréquence (espacement minimal entre deux toasts) et sans doublons (une
// même erreur répétée en boucle n'est journalisée qu'une fois par fenêtre
// de temps) — sinon une erreur JS qui se reproduit à chaque frame noierait
// l'utilisateur de toasts et le journal de lignes identiques.
const _UNEXPECTED_TOAST_MIN_GAP_MS = 8000;
const _UNEXPECTED_LOG_DEDUP_MS = 30000;
let _lastUnexpectedToastAt = 0;
const _lastUnexpectedLogAt = new Map();  // signature -> horodatage du dernier envoi

function _showUnexpectedErrorToast() {
  const now = Date.now();
  if (now - _lastUnexpectedToastAt < _UNEXPECTED_TOAST_MIN_GAP_MS) return;
  _lastUnexpectedToastAt = now;
  afficherToast(t("toast.erreur_inattendue"), "error");
}

function _reportClientError(signature, detail) {
  const now = Date.now();
  const last = _lastUnexpectedLogAt.get(signature) || 0;
  if (now - last < _UNEXPECTED_LOG_DEDUP_MS) return;
  _lastUnexpectedLogAt.set(signature, now);
  try { socket.emit("client_error", { detail: String(detail).slice(0, 500) }); }
  catch (e) { /* best-effort — l'absence de connexion ne doit jamais faire planter le filet lui-même */ }
  _showUnexpectedErrorToast();
}

window.addEventListener("error", (event) => {
  _reportClientError(
    `${event.message}|${event.filename}:${event.lineno}`,
    `${event.message} (${event.filename}:${event.lineno}:${event.colno})`,
  );
});

window.addEventListener("unhandledrejection", (event) => {
  const reason = event.reason;
  const msg = (reason && reason.message) ? reason.message : String(reason);
  _reportClientError(`rejection|${msg}`, `Promesse rejetée : ${msg}`);
});

// Pendant du filet ci-dessus côté serveur (server.py::_on_socketio_unexpected_error,
// alchess.py::_thread_excepthook/_handle_menu_action) : même toast générique,
// jamais de changement d'écran ni d'état.
socket.on("unexpected_error", () => {
  _showUnexpectedErrorToast();
});

socket.on("status", (data) => {
  const _stEl = document.getElementById("status-text");
  if (_stEl) _stEl.textContent = data.message_key ? t(data.message_key) : data.message;
});

// Issue #333, point 3 : une seule requête silencieuse par arrivée réelle
// sur le menu principal (pas à chaque remise à "menu" redondante pendant
// un nettoyage de fin de partie) — réarmé dès qu'on quitte le menu.
let _lichessMenuBannerChecked = false;

socket.on("app_state", (data) => {
  // Si game_over avec skip=true (back_menu), on ignore complètement
  if (data.state === "game_over" && data.skip) return;
  // Issue #406 : la fin d'une retranscription (mat/pat/nulle/fin choisie)
  // est TOUJOURS suivie côté serveur d'un retour automatique à "menu" —
  // c'est cet unique app_state automatique qu'on ignore ici pour rester
  // sur l'écran de fin tant que l'utilisateur n'a pas cliqué une action ;
  // tout "menu" ultérieur (vrai retour menu) retrouve le flag déjà consommé.
  if (data.state === "menu" && _retransPendingEndScreen) {
    _retransPendingEndScreen = false;
    return;
  }
  if (data.state === "menu") {
    if (!_lichessMenuBannerChecked) {
      _lichessMenuBannerChecked = true;
      sendAction({ type: "lichess_menu_check" });
    }
  } else {
    _lichessMenuBannerChecked = false;
    const menuBanner = document.getElementById("lichess-menu-banner");
    const menuList = document.getElementById("lichess-menu-banner-list");
    if (menuBanner) menuBanner.style.display = "none";
    // Vide aussi la liste (pas seulement le bandeau masqué) — un bouton
    // resté dans le DOM (même invisible) porterait le même data-game-id
    // que celui de l'écran de configuration Lichess, ambigu pour tout
    // sélecteur non restreint à un conteneur visible.
    if (menuList) menuList.innerHTML = "";
  }
  document.getElementById("screen-menu").style.display                  = data.state === "menu"                  ? "flex" : "none";
  const schemaConnexion = document.getElementById("schema-connexion");
  if (schemaConnexion) schemaConnexion.style.display = data.state === "menu" ? "flex" : "none";
  document.getElementById("screen-config").style.display                = data.state === "config"                ? "flex" : "none";
  const cfgHH = document.getElementById("screen-config-humain");
  if (cfgHH) cfgHH.style.display = data.state === "config_humain" ? "flex" : "none";
  const cfgLichess = document.getElementById("screen-config-lichess");
  if (cfgLichess) cfgLichess.style.display = data.state === "config_lichess" ? "flex" : "none";
  // Recherche d'un adversaire humain (issue #327, point 3).
  const seekingEl = document.getElementById("screen-lichess-seeking");
  if (seekingEl) seekingEl.style.display = data.state === "lichess_seeking" ? "flex" : "none";
  if (data.state === "lichess_seeking") {
    const elapsedEl = document.getElementById("lichess-seeking-elapsed");
    if (elapsedEl) elapsedEl.textContent = t("lichess.recherche.temps_ecoule", { time: "0:00" });
    // Issue #410, point 3 : jamais le bandeau d'une recherche précédente
    // affiché au début d'une nouvelle — remis à caché à CHAQUE vraie
    // transition vers cet état (même convention que les autres écrans).
    const networkBanner = document.getElementById("lichess-seeking-network-banner");
    if (networkBanner) networkBanner.classList.add("hidden");
  }
  // Indicateur permanent de connexion Lichess (issue #412) — visible sur
  // ces deux écrans seulement (voir le commentaire de
  // _lichessNetIndicatorSetVisible : jamais pendant une partie en cours,
  // aucune vérification périodique n'existant à ce stade).
  _lichessNetIndicatorSetVisible(data.state === "config_lichess" || data.state === "lichess_seeking");
  document.getElementById("screen-retranscription").style.display          = data.state === "retranscription"      ? "flex" : "none";
  document.getElementById("screen-retrans-game").style.display             = data.state === "retrans_playing"      ? "grid" : "none";
  // Écran de fin de retranscription (issue #406) : masqué par défaut à
  // chaque VRAIE transition d'état — seul _retransShowEndScreen() (appelé
  // depuis "retranscription_saved") le réaffiche, jamais ce handler.
  const retransEndEl = document.getElementById("screen-retrans-end");
  if (retransEndEl) retransEndEl.style.display = "none";
  let _retransHadCarryOver = false;
  if (data.state === "retranscription") {
    retransSetPosSource("initial");
    _retransUpdatePosPhysicalBtn();
    // "Nouvelle retranscription" depuis l'écran de fin (issue #406) : type
    // de partie, noms/événement/date (ou nom/camp en exercice) repris —
    // la position de départ, elle, reste "initial" (déjà remise ci-dessus).
    if (_retransPendingCarryOver) {
      _retransHadCarryOver = true;
      const c = _retransPendingCarryOver;
      _retransPendingCarryOver = null;
      retransSelectTab(c.mode === "exercice" ? "exercice" : "partie");
      if (c.mode === "exercice") {
        const nomEl = document.getElementById("retrans-nom");
        if (nomEl) nomEl.value = c.nom || "";
        retransSetCamp(c.camp_suggere || "white");
      } else {
        const wEl = document.getElementById("retrans-white");
        const bEl = document.getElementById("retrans-black");
        const dEl = document.getElementById("retrans-date");
        const eEl = document.getElementById("retrans-event");
        const cadEl = document.getElementById("retrans-cadence");
        const cwEl  = document.getElementById("retrans-cote-blancs");
        const cbEl  = document.getElementById("retrans-cote-noirs");
        const bEnEl = document.getElementById("retrans-bonus-enabled");
        const bMvEl = document.getElementById("retrans-bonus-move");
        const bMnEl = document.getElementById("retrans-bonus-minutes");
        const bRowEl = document.getElementById("retrans-bonus-row");
        if (wEl) wEl.value = c.white || "";
        if (bEl) bEl.value = c.black || "";
        if (dEl) dEl.value = c.date  || "";
        if (eEl) eEl.value = c.event || "";
        if (cadEl) cadEl.value = c.cadence || "";
        if (cwEl)  cwEl.value  = c.cote_blancs || "";
        if (cbEl)  cbEl.value  = c.cote_noirs  || "";
        // Temps ajouté après un coup donné (issue #434, point 1) : reprise
        // ne réaffiche le bloc que si les deux valeurs étaient renseignées.
        const bonusPresent = !!(c.bonus_move && c.bonus_minutes);
        if (bEnEl) bEnEl.checked = bonusPresent;
        if (bMvEl) bMvEl.value = c.bonus_move || "40";
        if (bMnEl) bMnEl.value = c.bonus_minutes || "";
        if (bRowEl) bRowEl.classList.toggle("retrans-bonus-row-hidden-init", !bonusPresent);
      }
    }
  }

  // Ouvertures (écran intermédiaire)
  const ouverturesEl = document.getElementById("screen-ouvertures");
  if (ouverturesEl) ouverturesEl.style.display = data.state === "ouvertures" ? "flex" : "none";

  const laboEl = document.getElementById("screen-labo");
  if (laboEl) laboEl.style.display = data.state === "labo" ? "grid" : "none";

  // Exercices
  const exSelEl = document.getElementById("screen-exercices");
  if (exSelEl) exSelEl.style.display = data.state === "exercices" ? "flex" : "none";
  const exRunEl = document.getElementById("screen-exercice-running");
  if (exRunEl) exRunEl.style.display = data.state === "exercice_running" ? "grid" : "none";

  // Outils Exercices
  const outilsEl = document.getElementById("screen-outils-exercices");
  if (outilsEl) outilsEl.style.display = data.state === "outils_exercices" ? "flex" : "none";

  // Paramètres
  const parametresEl = document.getElementById("screen-parametres");
  if (parametresEl) parametresEl.style.display = data.state === "parametres" ? "flex" : "none";

  // Écran "Mes points faibles" (issue #442) : purement client, jamais
  // piloté par app_state — on le referme dès qu'on quitte Exercices pour
  // éviter qu'il reste affiché par-dessus un autre écran.
  if (data.state !== "exercices") {
    const wpEl = document.getElementById("screen-ex-weakpoints");
    if (wpEl) wpEl.style.display = "none";
  }

  if (data.state === "exercices") {
    _exLaunching = false;  // reset au retour sur l'écran de sélection
    _exDrillInitPrioritizeCheckbox();
    if (data.ouvertures) {
      _exMesLignes  = data.mes_lignes  || [];
      _exLigneStats = data.ligne_stats || {};
      if (_exTab === "mes-lignes") {
        exRenderMesLignes(_exMesLignes);
      } else {
        exRenderOuvertures(data.ouvertures);
      }
    }
  }
  // Mettre à jour la source classeur selon l'état entrant
  if (data.state === "labo") {
    _basketSource = "Labo";
  } else if (data.state === "retrans_playing") {
    _basketSource = "Retrans";
  } else if (data.mode === "analyse") {
    _basketSource = "Analyse";
  }
  // Quand on entre dans le labo, réinitialiser la position virtuelle
  if (data.state === "labo") {
    _laboPgnInfoData   = null;
    _lastLaboTurnState = null;
    _lastLaboLastMove  = null;
    _laboVirtualFen = "";
    _laboCopyMode = false;
    const copyBtn = document.getElementById("labo-btn-copy");
    if (copyBtn) copyBtn.style.display = "none";
    if (_virtualMode) {
      _laboLoadingClear();
    } else {
      _laboLoadingShow();
    }
  }
  document.getElementById("screen-connecting").style.display = data.state === "connecting" ? "flex" : "none";
  document.getElementById("screen-pos-init").style.display = data.state === "position_initiale" ? "flex" : "none";
  if (data.state === "position_initiale" && data.fen) {
    // Orienté du point de vue de l'utilisateur pour Lichess (data.color,
    // déjà résolue côté serveur — issue #315, point 3) ; blancs en bas par
    // défaut pour les autres modes qui partagent cet écran.
    _buildBoardPosInit(orientationIsFlipped(data.color));
    // Problèmes Lichess (issue #361) : position cible ARBITRAIRE (celle du
    // problème, transmise via expected_fen), jamais la position de départ
    // standard que renderBoardPosInit compare par défaut.
    renderBoardPosInit(data.fen, "pi", data.puzzle ? data.expected_fen : undefined);
    // Coordonnées a-h / 1-8 : uniquement pour les problèmes Lichess (issue
    // #363, partie 1) — jamais pour la mise en place générique partagée
    // par les autres modes (pédagogique, humain...), pour ne rien y changer.
    const piCoordRank = document.getElementById("pi-coord-rank");
    const piCoordFile = document.getElementById("pi-coord-file");
    if (piCoordRank && piCoordFile) {
      if (data.puzzle) _setCoordLabels(piCoordRank, piCoordFile, orientationIsFlipped(data.color));
      piCoordRank.style.display = data.puzzle ? "" : "none";
      piCoordFile.style.display = data.puzzle ? "" : "none";
    }
  }
  // Problèmes Lichess (issue #354) : texte dédié (position arbitraire,
  // jamais la position de départ standard) à la place du texte générique.
  const posInitTexteStd = document.getElementById("pos-init-texte-standard");
  const posInitTextePuzzle = document.getElementById("pos-init-texte-puzzle");
  if (posInitTexteStd) posInitTexteStd.style.display = (data.state === "position_initiale" && data.puzzle) ? "none" : "";
  if (posInitTextePuzzle) posInitTextePuzzle.style.display = (data.state === "position_initiale" && data.puzzle) ? "" : "none";
  const posInitLichessBackBtn = document.getElementById("pos-init-lichess-back-btn");
  if (posInitLichessBackBtn) posInitLichessBackBtn.style.display = (data.state === "position_initiale" && (_gameMode === "lichess" || _gameMode === "lichess_puzzle")) ? "" : "none";
  // Écran Problèmes Lichess — distinct de "playing" (pas de pendule, pas de
  // flux adverse en direct : voir puzzle_game.py::PuzzleGame).
  const screenLichessPuzzle = document.getElementById("screen-lichess-puzzle");
  if (screenLichessPuzzle) screenLichessPuzzle.style.display = data.state === "lichess_puzzle_playing" ? "flex" : "none";
  if (data.state === "lichess_puzzle_playing" && data.fen) {
    _lichessPuzzleFlipped = orientationIsFlipped(data.color);
    _buildBoardPosInit(_lichessPuzzleFlipped, "board-lichess-puzzle", "lp");
    // Coordonnées a-h / 1-8, orientées comme l'échiquier (issue #363,
    // partie 1) — restent affichées jusqu'à l'écran de fin inclus, mêmes
    // éléments DOM, aucun autre appel nécessaire.
    _setCoordLabels(document.getElementById("lp-coord-rank"), document.getElementById("lp-coord-file"), _lichessPuzzleFlipped);
    _renderLichessPuzzleBoard(data.fen);
    _lichessPuzzleShowPromotion(false);
    _lichessPuzzleHideBanners();
    const resultBox = document.getElementById("lichess-puzzle-result");
    if (resultBox) resultBox.style.display = "none";
    // Thème/phase choisi pour la série (issue #390, point 4) — JAMAIS les
    // thèmes propres du problème reçu (`data.themes` n'existe d'ailleurs pas
    // dans ce payload, voir game_manager_modes/lichess.py : absent par
    // construction, pas seulement caché ici) ; rien pour "mix" (mélange).
    // _lichessPuzzleThemeLabel() traduit aussi bien une clé de thème que de
    // phase (déjà utilisée par l'écran de bilan/résultat).
    const seriesLabelEl = document.getElementById("lichess-puzzle-series-label");
    if (seriesLabelEl) {
      let label = "";
      if (data.series_type === "theme" && data.series_theme) {
        label = t("lichess.puzzle.serie_theme_titre", { label: _lichessPuzzleThemeLabel(data.series_theme) });
      } else if (data.series_type === "phase" && data.series_theme) {
        label = t("lichess.puzzle.serie_phase_titre", { label: _lichessPuzzleThemeLabel(data.series_theme) });
      }
      // Issue #409 : indicateur « Série X sur Y » — uniquement pendant un
      // enchaînement (series_count > 1, toujours 1 pour une séance simple,
      // comportement visuel inchangé dans ce cas).
      if (typeof data.series_count === "number" && data.series_count > 1) {
        const numEl = t("lichess.puzzle.serie_numero", { index: data.series_number, total: data.series_count });
        label = label ? `${numEl} — ${label}` : numEl;
      }
      seriesLabelEl.textContent = label;
    }
    // Issue #390, point 7 : cote du PROBLÈME masquée tant qu'il n'est pas
    // terminé (indice de difficulté — lichess.org la masque aussi) —
    // "masquée" affiché sans condition, jamais `data.rating` (de toute
    // façon absent de ce payload par construction, voir
    // game_manager_modes/lichess.py). Révélée uniquement par
    // socket.on("lichess_puzzle_result") plus bas, comme avant cette issue.
    const ratingEl = document.getElementById("lichess-puzzle-rating");
    if (ratingEl) ratingEl.textContent = t("lichess.puzzle.cote_masquee");
    // Cote du joueur (issue #390, point 1) — affichée dès le début, mise à
    // jour après chaque résultat (voir _PuzzleSessionTracker.record côté
    // serveur) ou par l'arrivée différée de socket.on("lichess_puzzle_player_rating")
    // ci-dessous ; rien si inconnue (jamais de valeur inventée).
    const playerRatingEl = document.getElementById("lichess-puzzle-player-rating");
    if (playerRatingEl) {
      playerRatingEl.textContent = (typeof data.player_rating === "number")
        ? t("lichess.puzzle.votre_cote", { rating: data.player_rating }) : "";
    }
    // Compteur de séance (issue #387, point 2) : "Problème X / N" (séance
    // bornée) ou "Problème X" (data.puzzle_total absent/0 = sans limite,
    // comportement d'avant cette issue) — même affichage en partie sur
    // échiquier physique et en mode écran (écran partagé par les deux).
    const counterEl = document.getElementById("lichess-puzzle-counter");
    if (counterEl) {
      counterEl.textContent = data.puzzle_total
        ? t("lichess.puzzle.compteur", { index: data.puzzle_index, total: data.puzzle_total })
        : t("lichess.puzzle.compteur_illimite", { index: data.puzzle_index });
    }
    const turnText = document.getElementById("lichess-puzzle-turn-text");
    if (turnText) turnText.textContent = t(data.color === "white" ? "lichess.puzzle.a_vous_de_jouer_blancs" : "lichess.puzzle.a_vous_de_jouer_noirs");
    // Issue #389 : réaffichée pour ce nouveau problème — masquée par
    // socket.on("lichess_puzzle_result") une fois le précédent terminé.
    const turnBanner = document.getElementById("lichess-puzzle-turn-banner");
    if (turnBanner) turnBanner.style.display = "";
    // Mode virtuel (issue #364) : `data.virtual` vient du serveur
    // (_run_lichess_puzzle_virtual) — jamais déduit de _lichessPuzzleMode
    // seul, qui n'est qu'une préférence de LANCEMENT, pas l'état réel de
    // la session en cours. Nouveau problème : désactivé jusqu'au premier
    // "lichess_puzzle_your_turn" (coup adverse initial éventuel à montrer
    // d'abord, voir animate_opponent_first_move côté serveur).
    _puzzleVirtualActive = data.virtual === true;
    _puzzleBoardFen      = data.fen;
    _puzzleLegalMoves    = {};
    // Issue #390, point 3 : FEN de départ du problème (celui de
    // l'historique local, voir PuzzleGame._record_history) — connu dès le
    // début, mais les boutons qui s'en servent (#lichess-puzzle-fen-actions)
    // restent masqués jusqu'à la fin du problème (voir
    // #lichess-puzzle-result, fair-play : aucune aide pendant la résolution).
    _puzzleSetupFen = (typeof data.setup_fen === "string") ? data.setup_fen : "";
    // Issue #393, point 4 : mémorisée en même temps que le FEN ci-dessus —
    // `data.color` est la couleur jouée par l'utilisateur DANS ce
    // problème (déjà utilisée plus haut pour l'orientation de
    // l'échiquier physique/virtuel, _lichessPuzzleFlipped).
    _puzzleSetupColor = (data.color === "white" || data.color === "black") ? data.color : "";
    // Bande des résultats (issue #390, point 5) — remise à zéro au tout
    // premier problème de TOUTE LA SÉANCE (data.session_position === 1,
    // toujours vrai au lancement, voir _build_puzzle_session côté serveur)
    // — PAS à chaque nouvelle série d'un enchaînement (issue #409 :
    // session_position continue de progresser au changement de série,
    // puzzle_index/puzzle_total ci-dessous repartent à 1 pour la série
    // mais ne pilotent plus cette remise à zéro, pour garder toute la
    // bande visible dans le bilan commun). Le problème EN COURS obtient
    // une pastille "orange" tout de suite, mise à jour par
    // socket.on("lichess_puzzle_result") plus bas.
    const sessionPos = (typeof data.session_position === "number" && data.session_position > 0)
      ? data.session_position : 1;
    if (sessionPos === 1) _puzzleSeriesResults = [];
    _puzzleSeriesCurrentIndex = sessionPos - 1;
    _puzzleSeriesResults[_puzzleSeriesCurrentIndex] = { status: "current", diff: null };
    _lichessPuzzleRenderSeriesStrip();
    // Issue #390, point 8 ; issue #409 — "Voir le bilan" dépend maintenant
    // directement de data.session_final (calculé côté serveur sur TOUTE la
    // séance, pas la seule série en cours) plutôt que d'être redérivé ici
    // de puzzle_index/puzzle_total (qui ne portent plus que sur la série
    // en cours depuis cette issue).
    _puzzlePlayingSessionFinal = data.session_final === true;
    _puzzleDeactivateBoard();
    const virtualInstr = document.getElementById("lichess-puzzle-virtual-instructions");
    if (virtualInstr) virtualInstr.style.display = _puzzleVirtualActive ? "" : "none";
  }
  // Bilan de fin de séance (issue #387, point 2) — voir
  // _renderLichessPuzzleSessionSummary ci-dessous ; jamais affiché pour un
  // retour au menu en cours de séance (le lanceur ne passe par cet état
  // que lorsque la séance est réellement complète).
  const screenLichessPuzzleSummary = document.getElementById("screen-lichess-puzzle-summary");
  if (screenLichessPuzzleSummary) screenLichessPuzzleSummary.style.display = data.state === "lichess_puzzle_session_summary" ? "flex" : "none";
  if (data.state === "lichess_puzzle_session_summary") {
    _renderLichessPuzzleSessionSummary(data);
  }
  const screenLichessWaitFirstMove = document.getElementById("screen-lichess-wait-first-move");
  if (screenLichessWaitFirstMove) screenLichessWaitFirstMove.style.display = data.state === "lichess_wait_first_move" ? "flex" : "none";
  if (data.state === "lichess_wait_first_move") {
    // L'utilisateur est toujours blanc à ce stade (voir
    // _wait_first_move_white_lichess) — échiquier en position de départ,
    // blancs en bas, comme le reste de la partie (issue #316, point 2).
    _buildBoardPosInit(false, "board-lichess-wait-first-move", "lwfm");
    renderBoardPosInit("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR", "lwfm");
  }
  const isGame = data.state === "playing" || (data.state === "game_over" && !data.skip) || data.state === "paused";
  if (isGame) _analyseEmpty = false;
  document.getElementById("screen-game").style.display = isGame ? "grid" : "none";
  document.getElementById("panel-playing").style.display  = data.state === "playing"                    ? "flex" : "none";
  const isAnalyseReview = data.state === "game_over" && !data.skip;
  document.getElementById("panel-gameover").style.display = isAnalyseReview ? "flex" : "none";
  document.getElementById("panel-pause").style.display    = data.state === "paused"                     ? "flex" : "none";
  analyseLlmSetToggleVisible(isAnalyseReview);
  // Flèches d'analyse (issue #335) : disparaissent proprement en quittant
  // l'écran d'analyse (retour menu, nouvelle partie...). Barre d'évaluation
  // (issue #341) : même nettoyage, sinon elle resterait visible pendant
  // une partie en cours (ex. écran "playing").
  if (!isAnalyseReview) {
    _reviewClearArrowsUI();
    _reviewUpdateEvalBar(null, null);
  }
  if (data.state === "config" && data.last_player) {
    document.getElementById("cfg-player").value = data.last_player;
  }
  if (data.state === "config") {
    _virtInitLegalCheckbox();
    _refreshDynamicLabels();
    if (_testMode) _randomizeConfigPeda();
  }
  if (data.state === "config_humain" && _testMode) {
    _randomizeConfigHH();
  }
  if (data.state === "config_lichess") {
    socket.emit("config_get", {});
    // Issue #344, point 1 : « Contre un humain » présélectionné et
    // « Partie classée » cochée par défaut à CHAQUE ouverture de cet écran
    // (pas seulement au premier chargement de la page).
    selectOpponentTypeLichess("human");
    // Issue #366, partie 2 : sans échiquier connecté, « Sur l'écran » est
    // sélectionné dès l'affichage pour que « Jouer un problème » soit
    // utilisable tout de suite (sans écraser la préférence mémorisée).
    _lichessPuzzleSyncDisplayMode();
    _applyLichessPuzzleBoardState();
    // Retour à l'écran de configuration forcé par un échec de création de
    // partie après le premier coup physique (issue #311, point 1) — les
    // réglages déjà saisis restent dans les champs (SPA, rien à restaurer).
    if (data.toast_message_key || data.toast_message) {
      const msg = data.toast_message_key ? t(data.toast_message_key, data.toast_vars || {}) : data.toast_message;
      afficherToast(msg, data.toast_type || "warning", !!data.toast_persistent);
    }
    // Réseau (issue #368, partie 1) : revérifié à CHAQUE arrivée réelle sur
    // cet écran (pas seulement la toute première, contrairement au bandeau
    // du menu principal) — une minuterie raisonnable tourne tant qu'il
    // reste ouvert ; état déjà connu appliqué immédiatement en attendant la
    // réponse de la vérification.
    _applyLichessNetworkState();
    _lichessUpdateCadenceMention();
    if (!_onLichessConfigScreen) {
      _onLichessConfigScreen = true;
      _lichessNetworkCheckNow();
      _lichessNetworkSetInterval(LICHESS_NETWORK_CHECK_INTERVAL_MS);
    }
  } else if (_onLichessConfigScreen) {
    _onLichessConfigScreen = false;
    if (_lichessNetworkCheckTimer) { clearInterval(_lichessNetworkCheckTimer); _lichessNetworkCheckTimer = null; }
  }

  if (data.state === "game_over" && !data.skip) {
    // Restaurer le fond par défaut — l'écran d'analyse est neutre
    document.body.setAttribute("style", "background: #d8e4f0 !important;");
    // Recharge la config à chaque entrée sur l'écran d'analyse (comme
    // config_lichess) — nécessaire pour restaurer l'état mémorisé de la
    // case « Afficher les flèches » (issue #335) même si l'utilisateur
    // n'est jamais passé par l'écran Paramètres dans cette session.
    socket.emit("config_get", {});
    if (data.result_key) _analyseEmpty = true;
    if (data.title_key || data.title) document.getElementById("gameover-title").textContent = data.title_key ? t(data.title_key) : data.title;
    // data.result peut contenir un score ("0-1", "1-0", "1/2-1/2") ou un message texte
    const isScore = data.result && /^(1-0|0-1|1\/2-1\/2|\*)$/.test(data.result.trim());
    document.getElementById("gameover-result").textContent = isScore ? data.result : "";
    if (data.result_key) {
      document.getElementById("rv-game-info").textContent = t(data.result_key);
    } else {
      document.getElementById("rv-game-info").textContent = isScore ? "" : (data.result || "");
    }
    // Mettre à jour _gameSource si présent dans le payload
    if (data.source) _gameSource = data.source;
    // Issue #421, point 4 : en-têtes PGN d'origine transmis par le serveur
    // (partie Lichess — voir LichessGame._build_pgn_headers) — jamais
    // conservés d'une partie précédente (reset à {} si absents, ex. tout
    // autre mode).
    _reviewPgnHeaders = data.pgn_headers || {};
    // Issue #344, point 3 : « classée »/« amicale » affiché à la fin de la
    // partie aussi, avec la variation de cote si Lichess la fournit à temps
    // (voir socket.on("lichess_rating_diff", ...) plus bas — jamais de
    // valeur inventée si elle n'arrive pas).
    if (data.source === "lichess" && typeof data.rated === "boolean") {
      _lichessRatedInfo = { rated: data.rated, newRating: null, ratingDiff: null };
      _lichessRenderRatedInfo();
    } else {
      _lichessRatedInfo = null;
      _lichessRenderRatedInfo();
    }
    // Toujours utiliser l'historique du serveur — source de vérité absolue
    if (data.history_fen && data.history_fen.length > 0) {
      reviewFens = data.history_fen;
    }
    if (data.history_moves && data.history_moves.length > 0)
      reviewMoves = data.history_moves;
    reviewIdx = Math.max(0, reviewFens.length - 1);
    // Détecter si déjà analysé
    _isAnalysed = reviewMoves.some(m => m.qualite && m.qualite !== "bon");
    _renderHistory();
    if (reviewFens.length > 0) { _setNavControls(true); renderReview(); }
    const cardNavSave = document.getElementById("card-nav-save");
    if (cardNavSave) cardNavSave.style.display = "";
    _updateActionButtons();
    // Lancement automatique de l'analyse complète (issue #342) — y compris
    // pour une partie Lichess qui vient de se terminer (issue #345) : la
    // règle de fair-play (#333) interdit tout moteur pendant une partie
    // Lichess EN COURS, jamais après — cet écran n'est de toute façon
    // atteint qu'une fois l'état serveur passé à "game_over" (garde
    // explicite dans server.py::on_analyser_pgn, défense en profondeur).
    // L'ancien appel passait `data.source === "lichess"` comme `skip`,
    // ce qui désactivait l'analyse automatique même une fois la partie
    // terminée — régression corrigée par #345.
    _reviewMaybeAutoAnalyse(false);
  }
  if (data.state === "retranscription") {
    // Masqué par défaut à chaque ouverture de l'écran — le serveur réaffiche
    // explicitement le bandeau (événement retranscription_en_cours) s'il
    // retrouve une session sauvegardée.
    const resumeBanner = document.getElementById("retrans-resume-banner");
    if (resumeBanner) resumeBanner.style.display = "none";
    _retransResume = false;
    retransSetResult("*");
    _retransMoves = [];
    if (data.white && data.white !== "Blancs") { const el = document.getElementById("retrans-white"); if (el) el.value = data.white; }
    if (data.black && data.black !== "Noirs")  { const el = document.getElementById("retrans-black"); if (el) el.value = data.black; }
    if (data.date)  { const el = document.getElementById("retrans-date");  if (el) el.value = data.date; }
    if (data.event) { const el = document.getElementById("retrans-event"); if (el) el.value = data.event; }
    // Issue #408 : plus de noms/événement tirés au hasard — à chaque VRAI
    // premier lancement (pas une "Nouvelle retranscription" depuis l'écran
    // de fin, qui reprend ses propres valeurs ci-dessus), les champs partent
    // de valeurs neutres : "Blancs"/"Noirs", événement vide (-> "?" dans le
    // PGN), date du jour. L'utilisateur reste libre de les modifier.
    if (!_retransHadCarryOver) {
      const wEl = document.getElementById("retrans-white");
      const bEl = document.getElementById("retrans-black");
      const dEl = document.getElementById("retrans-date");
      const eEl = document.getElementById("retrans-event");
      // Champs facultatifs (issue #428) : eux aussi repartent vides à
      // chaque VRAI premier lancement — sinon une cadence/cote saisie lors
      // d'une session précédente resterait affichée (et donc renvoyée)
      // pour une partie suivante qui n'en a jamais parlé.
      const cadEl = document.getElementById("retrans-cadence");
      const cwEl  = document.getElementById("retrans-cote-blancs");
      const cbEl  = document.getElementById("retrans-cote-noirs");
      if (wEl) wEl.value = t("config.blancs");
      if (bEl) bEl.value = t("config.noirs");
      if (eEl) eEl.value = "";
      if (cadEl) cadEl.value = "";
      if (cwEl)  cwEl.value  = "";
      if (cbEl)  cbEl.value  = "";
      if (dEl) {
        const now = new Date();
        const pad = n => String(n).padStart(2, "0");
        dEl.value = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
      }
    }
  }
  if (data.state === "menu") {
    _lastTurnInfo = null;
    _retransPlayerData = null;
    _gameSource = "externe";
    // Issue #340, point 4 : garantit qu'aucun cadre/bandeau « adversaire
    // parti » ne reste affiché au retour au menu, quel que soit le chemin
    // suivi pour y arriver — contrairement au chemin game_over normal
    // (socket.on("game_over"), ligne ~1834), le chemin back_menu envoie
    // game_over avec skip=true, qui ne nettoie PAS ces banners côté client
    // (ignoré volontairement, voir ce handler) : ce nettoyage générique,
    // exécuté à CHAQUE arrivée réelle sur le menu, couvre aussi ce cas-là
    // (et tout autre retour au menu futur) sans dépendre du chemin suivi.
    _lichessHideStatusBanners();
    // Remis à neutre ici : repris par chaque mode avant sa propre attente de
    // position (Lichess dès le clic "start_lichess" ; pédagogique/HH à leur
    // "init"/"init_hh") — évite qu'un _gameMode="lichess" résiduel affiche à
    // tort le bouton retour menu de l'écran "Position incorrecte" (réservé à
    // Lichess, issue #311, point 1) pendant la partie suivante d'un autre mode.
    _gameMode = "";
    _viderAnalyse();
    pgnLibSelectTab("alchess"); // l'écran Analyse rouvre toujours sur « Mes parties AlChess » par défaut
    _virtDeactivateBoard();
    _chessInstance = null;
    // Quitter le mode virtuel au retour au menu (badge échiquier repasse en mode physique)
    if (_virtualMode) {
      _virtualMode = false;
    }
    // Vider les champs de config HH
    const wName = document.getElementById("cfg-white-name");
    const bName = document.getElementById("cfg-black-name");
    if (wName) wName.value = "";
    if (bName) bName.value = "";
    // Remettre l'échiquier dans le sens normal
    if (_boardFlipped) { _boardFlipped = false; buildBoard(); }
    // Restaurer la couleur de fond par défaut
    document.body.setAttribute("style", "background: #d8e4f0 !important;");
    // Restaurer le message connecting pour la prochaine partie
    const cMsg = document.getElementById("connecting-msg");
    const cSub = document.getElementById("connecting-sub");
    if (cMsg) cMsg.textContent = t("connecting.msg");
    if (cSub) cSub.textContent = t("connecting.sub");
    // Boutons `[data-needs-board]` (ex. Humain contre Humain) à jour selon
    // l'état courant de l'échiquier, via le mécanisme générique (#366).
    _applyBoardBadge();
    // Rafraîchir la présence d'un jeton Lichess (carte menu + écran config) —
    // config_data n'est sinon connu qu'après une visite de l'écran Paramètres.
    socket.emit("config_get", {});
    _applyLichessCardState();
    // Retour menu forcé par une erreur (plateau perdu, moteur KO, timeout...) → toast explicatif
    if (data.toast_message_key || data.toast_message) {
      const msg = data.toast_message_key ? t(data.toast_message_key, data.toast_vars || {}) : data.toast_message;
      afficherToast(msg, data.toast_type || "warning", !!data.toast_persistent);
    }
  }
});

// ── SOCKETIO — événements jeu en cours (coups, tours, feedback) ─

socket.on("undo_move", (data) => {
  currentFen = data.fen || currentFen;
  lastMove   = null;
  const count = data.count || 1;
  for (let i = 0; i < count; i++) {
    if (reviewFens.length > 1)  reviewFens.pop();
    if (reviewMoves.length > 0) reviewMoves.pop();
  }
  reviewIdx = reviewFens.length - 1;
  _renderHistory();
  renderBoard(currentFen, null, null, null, null, null, null);
  hideFeedback();
  if (data.message || data.message_key) {
    const turnInfo = document.getElementById("turn-info");
    if (turnInfo) {
      const msg = data.message_key ? t(data.message_key) : data.message;
      turnInfo.textContent = (typeof msg === "string" && msg && msg !== "[object Object]") ? msg : "";
      turnInfo.className = "warning";
    }
  }
  // Resynchroniser chess.js avec la position après undo (full_fen inclut le tour et le roque)
  if (_virtualMode) _virtSyncChess(data.full_fen || data.fen);
});

socket.on("undo_impossible", (data) => {
  const turnInfo = document.getElementById("turn-info");
  if (turnInfo) {
    turnInfo.textContent = _i18nMsg(data) || t("game.undo_impossible");
    turnInfo.className = "warning";
  }
});

socket.on("undo_wait_position", (data) => {
  const turnInfo = document.getElementById("turn-info");
  if (turnInfo) {
    turnInfo.textContent = _i18nMsg(data) || t("game.undo_wait_position");
    turnInfo.className = "warning";
  }
});

socket.on("undo_confirmed", (data) => {
  const turnInfo = document.getElementById("turn-info");
  if (turnInfo) {
    turnInfo.textContent = _i18nMsg(data) || t("game.undo_confirmed");
    turnInfo.className = "";
  }
});

socket.on("move", (data) => {
  const laboScreen = document.getElementById("screen-labo");
  if (laboScreen && laboScreen.style.display !== "none") {
    if (data.player === "Joueur") {
      const colorSym = data.color === "white" ? "♔" : "♚";
      laboJournalAdd("coups", `${colorSym} ${data.san}`);
    }
    return;
  }
  currentFen    = data.fen;
  lastMove      = data.uci;
  lastMoveColor = data.color;
  bestMove      = null;
  reviewFens.push(data.fen);
  // En HH pas d'analyse → qualite reste null (pas de symbole)
  reviewMoves.push({ san: data.san, color: data.color, qualite: data.qualite || null, uci: data.uci });
  reviewIdx = reviewFens.length - 1;
  _renderHistory();
  // _pendingMove : pour attendre la qualité du coup humain
  if (data.color === currentPlayerColor) {
    _pendingMove = { san: data.san, color: data.color, qualite: null };
  } else {
    _pendingMove = null;
  }

  const [from, to] = uciToCoords(data.uci);
  renderBoard(currentFen, from, to, null, null, null, null);
  hideFeedback();

  // Mettre à jour la barre WDL si présente (coup moteur)
  if (data.wdl) updateWdlBar(data.wdl);

  // Mettre à jour chess.js en mode virtuel (full_fen inclut le tour)
  if (_virtualMode) _virtSyncChess(data.full_fen || data.fen);

  _lastTurnInfo = {type: "move", player: data.player, color: data.color, san: data.san};
  const turnInfo = document.getElementById("turn-info");
  turnInfo.textContent = t("game.a_joue", {player: data.player, color: t(data.color === 'white' ? "config.blancs" : "config.noirs"), san: data.san});
  turnInfo.className = data.color;
});

socket.on("turn", (data) => {
  const btnAbandon = document.querySelector(".btn-warning");
  if (btnAbandon) {
    btnAbandon.disabled    = !data.is_human;
    btnAbandon.style.opacity = data.is_human ? "1" : "0.4";
  }
  const btnPause = document.getElementById("btn-pause");
  if (btnPause) {
    btnPause.disabled = !data.is_human;
    btnPause.style.opacity = data.is_human ? "1" : "0.4";
  }
  const btnNulle = document.getElementById("btn-nulle");
  if (btnNulle) {
    btnNulle.disabled = !data.is_human;
    btnNulle.style.opacity = data.is_human ? "1" : "0.4";
  }
  if (!data.player || !data.color) return;
  _lastTurnInfo = {type: data.in_check ? "echec" : "turn", player: data.player, color: data.color};
  const turnInfo = document.getElementById("turn-info");
  if (data.in_check) {
    turnInfo.textContent = t("game.echec", {player: data.player, color: t(data.color === 'white' ? "config.blancs" : "config.noirs")});
    turnInfo.className = "warning";
  } else {
    turnInfo.textContent = t("game.au_tour", {player: data.player, color: t(data.color === 'white' ? "config.blancs" : "config.noirs")});
    turnInfo.className = data.color;
  }

});

socket.on("board_warning", (data) => {
  const turnInfo = document.getElementById("turn-info");
  if (turnInfo) {
    turnInfo.textContent = t(data.message_key, data.vars || {});
    turnInfo.className = "warning";
  }
});

socket.on("feedback", (data) => { showFeedback(data); });

socket.on("swap_color", (data) => {
  // Issue #350 : changement de camp en Pédagogique — écrit haut/bas selon
  // l'orientation réelle de l'échiquier (_boardFlipped), via la même
  // fonction que l'écran d'analyse (#345) et le changement de camp HH
  // (#348, swap_color_hh), plutôt que de supposer "haut=Noir, bas=Blanc".
  const isWhite  = data.color === "white";
  const opponent = data.opponent || `Stockfish ~${data.level * 100}elo`;
  _reviewSetTopBottomNames(isWhite ? data.player : opponent, isWhite ? opponent : data.player);
  const topName  = document.getElementById("player-top-name");
  const botName  = document.getElementById("player-bottom-name");
  topName.style.color = "#3a5a7a";
  botName.style.color = "#1a2a3a";
});

socket.on("best_move", (data) => {
  bestMove = data.uci;
  const [bFrom, bTo] = uciToCoords(data.uci);
  const [lFrom, lTo] = uciToCoords(lastMove);
  renderBoard(currentFen, lFrom, lTo, bFrom, bTo, null, null);
});

socket.on("qualite", (data) => {
  if (_pendingMove && _pendingMove.san === data.san) {
    _pendingMove.qualite = data.qualite;
    _pendingMove = null;
  }
  // Mettre à jour la qualité dans reviewMoves si le san correspond
  const idx = reviewMoves.findIndex(m => m.san === data.san && (m.qualite === null || m.qualite === "bon"));
  if (idx !== -1) {
    reviewMoves[idx].qualite = data.qualite;
    _renderHistory();
    if (data.qualite && data.qualite !== "bon") {
      _isAnalysed = true;
      _updateActionButtons();
      _updateReviewBestMoveBtn();
    }
  }
  // Mettre à jour la barre WDL après coup humain
  if (data.wdl) updateWdlBar(data.wdl);
});

socket.on("popup", (data) => {
  // Popup simple avec bouton OK — utilisé pour échec et mat, pat, etc.
  document.getElementById("modal-title").textContent = _i18nMsg(data) || t("game.fin_partie_default");
  const std  = document.getElementById("modal-btns-standard");
  const coul = document.getElementById("modal-btns-couleur");
  if (std)  std.style.display  = "flex";
  if (coul) coul.style.display = "none";
  const btn = document.getElementById("modal-confirm");
  btn.textContent = "OK";
  btn.className   = "btn btn-reprendre";
  btn.onclick = () => { fermerModal(); };
  // Cacher le bouton Annuler
  const cancelBtn = std?.querySelector(".btn-continuer");
  if (cancelBtn) cancelBtn.style.display = "none";
  document.getElementById("modal-overlay").classList.add("open");
  // Remettre Annuler visible quand on ferme
  btn.onclick = () => {
    fermerModal();
    if (cancelBtn) cancelBtn.style.display = "";
  };
});

// ── SOCKETIO — fin de partie et navigation review ─────────

socket.on("game_over", (data) => {
  if (data.skip) return;  // back_menu — on ignore
  hideFeedback();
  _gameSource = data.source || "externe";
  if (data.source === "lichess") {
    _lichessSetClocksVisible(false);
    _lichessHideStatusBanners();
    _lichessSetBeepToggleVisible(false);
    // Issue #351, point 0b : plus aucun message persistant du mode Lichess
    // sur l'écran d'analyse — on ferme le toast en cours (remplacé par le
    // résultat affiché juste en-dessous) et on bloque tout nouveau message
    // Lichess qui arriverait après coup (voir les gardes sur _lichessGameOver).
    const toastEl = document.getElementById("toast");
    if (toastEl) toastEl.classList.remove("show");
    _lichessGameOver = true;
  }
  const gameTitle = data.title_key
    ? t(data.title_key, data.title_vars || {})
    : data.title;
  if (gameTitle) document.getElementById("gameover-title").textContent  = gameTitle;
  if (data.result) document.getElementById("gameover-result").textContent = data.result;
  document.getElementById("rv-game-info").textContent = "";
  // Fin de partie provoquée par l'adversaire (issue #331, point 4) — LED
  // allumées côté serveur jusqu'à l'acquittement ci-dessous (bouton "J'ai
  // vu", voir le data-action lichess_ack_game_over).
  _lichessShowOpponentEndBanner(!!data.opponent_caused_end, data.opponent_cause_key, !!data.last_move_rejected);
  const fenToRender = reviewFens[reviewIdx] || currentFen || "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR";
  renderBoard(fenToRender, null, null, null, null, null, null);
});

function _lichessShowOpponentEndBanner(show, causeKey, lastMoveRejected) {
  const banner = document.getElementById("lichess-opponent-end-banner");
  if (!banner) return;
  banner.style.display = show ? "" : "none";
  const causeEl = document.getElementById("lichess-opponent-end-cause");
  if (causeEl) causeEl.textContent = (show && causeKey) ? t(causeKey) : "";
  // Issue #347, partie 2, point 2 : dernier coup physique non accepté par
  // Lichess (partie déjà terminée à sa réception) — précision affichée EN
  // PLUS de la cause ci-dessus, jamais à sa place (évite de laisser croire
  // à un simple coup refusé sans rapport avec la fin de partie).
  const rejectedEl = document.getElementById("lichess-last-move-rejected-note");
  if (rejectedEl) {
    const showRejected = show && !!lastMoveRejected;
    rejectedEl.style.display = showRejected ? "" : "none";
    rejectedEl.textContent = showRejected ? t("lichess.dernier_coup_non_accepte") : "";
  }
}

// ── SOCKETIO — initialisation des parties (pédagogique, HH) ─

socket.on("init", (data) => {
  _gameMode = "pedagogique";
  _basketSource = "Pedagogique";
  currentPlayerColor = data.color || "white";
  _pendingMove = null;
  _histMoves   = [];
  reviewFens  = [data.fen || currentFen];
  reviewMoves = [];
  reviewIdx   = 0;
  currentFen   = data.fen || currentFen;
  const isWhite   = data.color === "white";
  const opponent  = data.opponent || `Stockfish ~${data.elo || data.level * 100}elo`;
  // Issue #451 : nom du joueur AlChess (config pédagogique) — réutilisé par
  // parsePgn() pour orienter l'échiquier d'un PGN chargé selon le camp de
  // l'utilisateur dans son en-tête.
  _reviewRegisterKnownName(data.player);
  // Issue #399 : début de partie Pédagogique — oriente l'échiquier à
  // l'écran avec la couleur du joueur en bas, comme lichess_init (#315) —
  // jusqu'ici _boardFlipped n'était jamais touché ici (seuls les noms
  // haut/bas le suivaient, depuis #350), donc une partie où le joueur
  // jouait les Noirs restait affichée Blancs en bas tant qu'aucun
  // retournement manuel n'avait eu lieu.
  _boardFlipped = orientationIsFlipped(data.color);
  buildBoard();
  const flipBtnPed = document.getElementById("btn-flip");
  if (flipBtnPed) flipBtnPed.title = t(_boardFlipped ? "game.flip_blancs" : "game.flip_noirs");
  // Issue #350 : écrit haut/bas selon l'orientation réelle de l'échiquier
  // (_boardFlipped), via la même fonction que l'écran d'analyse (#345) et
  // l'initialisation HH (#348), plutôt que de supposer "haut=Noir, bas=Blanc".
  _reviewSetTopBottomNames(isWhite ? data.player : opponent, isWhite ? opponent : data.player);
  const topName = document.getElementById("player-top-name");
  const botName = document.getElementById("player-bottom-name");
  // Couleur du nom selon la position haut/bas (purement positionnel, pas lié au camp)
  topName.style.color = "#3a5a7a";
  botName.style.color = "#1a2a3a";

  // Couleur de fond selon le moteur
  if (data.engine_type === "maia") {
    document.body.setAttribute("style", "background: #e8d8dc !important;");
  } else if (data.engine_type === "rodent") {
    document.body.setAttribute("style", "background: #d8e8d8 !important;");
  } else {
    document.body.setAttribute("style", "background: #d8e4f0 !important;");
  }

  renderBoard(currentFen, null, null, null, null, null, null);
  document.getElementById("game-subtitle").textContent = isWhite
    ? `${data.player} ${t("game.contre")} ${opponent}`
    : `${opponent} ${t("game.contre")} ${data.player}`;
  // Cacher la barre WDL au départ
  updateWdlBar(null);
  // Cacher barre si analyse désactivée
  if (!data.analyse) {
    const wdlBar = document.getElementById("wdl-bar-container");
    if (wdlBar) wdlBar.style.display = "none";
  }
  _panelPlayingTitleKey = data.analyse === false ? "game.titre_libre" : "game.titre_pedagogique";
  const titleEl = document.getElementById("panel-playing-title");
  if (titleEl) titleEl.textContent = t(_panelPlayingTitleKey);
  const pauseRow = document.getElementById("pause-select-row");
  if (pauseRow) pauseRow.style.display = data.analyse === false ? "none" : "flex";
  const btnPause = document.getElementById("btn-pause");
  if (btnPause) { btnPause.style.display = ""; }
  const btnQuitPed = document.getElementById("btn-quit-game");
  if (btnQuitPed) btnQuitPed.style.display = "";
  _lichessSetClocksVisible(false);
  _lichessSetBeepToggleVisible(false);
  const btnNulle = document.getElementById("btn-nulle");
  if (btnNulle) btnNulle.textContent = t("game.btn.nulle");
  document.getElementById("turn-info").textContent = t("game.en_attente");
  const pauseSel = document.getElementById("pause-select");
  if (pauseSel && data.pause) {
    pauseSel.value = data.pause;
  }
  document.getElementById("historique").innerHTML = "";
  hideFeedback();
  // Toujours actifs hors Lichess (issue #321, point 1 ne s'applique qu'au
  // mode Lichess) — repli explicite si une partie Lichess précédente les
  // avait laissés désactivés (ex. abandon via "Retour au menu", qui ne
  // déclenche pas toujours _lichessHideStatusBanners()).
  _lichessSetActionButtons(true, true, false);
});

socket.on("init_hh", (data) => {
  _gameMode = "humain";
  _basketSource = "HH";
  currentPlayerColor = "white";
  _pendingMove = null;
  reviewFens  = [data.fen || currentFen];
  reviewMoves = [];
  reviewIdx   = 0;
  currentFen  = data.fen || currentFen;
  // Issue #399 : oriente l'échiquier à l'écran selon le choix fait sur
  // l'écran de configuration HH (_hhColor : "white"/"black" en bas,
  // "random" = tirage côté écran — purement cosmétique, indépendant du
  // tirage éventuel des noms côté serveur dans launch_humain()). Jusqu'ici
  // ce choix ne pilotait que le libellé des champs de saisie des noms
  // (selectColorHH) : "Noirs en bas" n'avait aucun effet sur l'échiquier.
  _boardFlipped = _hhColor === "random" ? Math.random() < 0.5 : _hhColor === "black";
  buildBoard();
  const flipBtnHH = document.getElementById("btn-flip");
  if (flipBtnHH) flipBtnHH.title = t(_boardFlipped ? "game.flip_blancs" : "game.flip_noirs");
  // Issue #350 : même défaut que le "init" Pédagogique — écrit haut/bas
  // selon l'orientation réelle de l'échiquier (_boardFlipped), via la même
  // fonction que #345/#348, plutôt que de supposer "haut=Noir, bas=Blanc".
  _reviewSetTopBottomNames(
    _localPlayerName(data.white, "config.blancs"),
    _localPlayerName(data.black, "config.noirs")
  );
  const topName = document.getElementById("player-top-name");
  const botName = document.getElementById("player-bottom-name");
  topName.style.color  = "#3a5a7a";
  botName.style.color  = "#1a2a3a";
  { const wh = esc(_localPlayerName(data.white, "config.blancs")), bl = esc(_localPlayerName(data.black, "config.noirs"));
    document.getElementById("game-subtitle").innerHTML =
      `<span style="color:#1a2a3a;">♔ ${wh}</span>`+
      `<span style="color:#445; margin:0 8px;">vs</span>`+
      `<span style="color:#3a5a7a;">♚ ${bl}</span>`; }
  _panelPlayingTitleKey = "config.titre.humain";
  const titleElHH = document.getElementById("panel-playing-title");
  if (titleElHH) titleElHH.textContent = t(_panelPlayingTitleKey);
  const pauseRowHH = document.getElementById("pause-select-row");
  if (pauseRowHH) pauseRowHH.style.display = "none";
  const btnPauseHH = document.getElementById("btn-pause");
  if (btnPauseHH) { btnPauseHH.style.display = ""; }
  const btnQuitHH = document.getElementById("btn-quit-game");
  if (btnQuitHH) btnQuitHH.style.display = "";
  _lichessSetClocksVisible(false);
  _lichessSetBeepToggleVisible(false);
  const btnNulleHH = document.getElementById("btn-nulle");
  if (btnNulleHH) btnNulleHH.textContent = t("game.btn.nulle");
  document.getElementById("turn-info").textContent = t("game.en_attente");
  renderBoard(currentFen, null, null, null, null, null, null);
  hideFeedback();
  document.getElementById("historique").innerHTML = "";
  _lichessSetActionButtons(true, true, false);
});

// ── LICHESS — partie amicale contre l'IA (issue #309) ─────

let _lichessLevel = 1;
let _lichessFirstMoveDeadlineSeconds = null;
// Vrai quand le compte à rebours affiché est une estimation locale (issue
// #321, point 6 — Lichess n'envoie pas toujours `expiration`), jamais
// présenté comme exact dans ce cas (texte "environ").
let _lichessFirstMoveDeadlineEstimated = false;
let _lichessFirstMoveDeadlineBannerActive = false;
// Position physique ni attendue ni un coup légal pendant le tour de
// l'utilisateur (issue #321, point 5) — remplace la phrase du premier
// coup tant qu'elle est active, et pilote les cases rouges sur l'échiquier.
let _lichessIllegalPositionActive = false;
// Vrai entre une offre de nulle refusée par l'adversaire et le coup
// suivant de l'utilisateur (issue #321, point 3) — le bandeau doit rester
// visible au moins jusque-là, pas seulement quelques secondes.
let _lichessDrawBannerPendingClearOnOwnMove = false;
// Adversaire parti (issue #334, points 1/2/3) — secondes/claimable/
// draw_claimable viennent toujours du serveur (lichess_opponent_gone,
// recalculés depuis l'instant de réception, jamais une minuterie JS qui
// repartirait de zéro à chaque rendu).
let _lichessOpponentGoneActive = false;
let _lichessOpponentGoneSeconds = null;
let _lichessOpponentGoneClaimable = false;
let _lichessOpponentGoneDrawClaimable = false;
// Cadre de l'échiquier de l'écran (issue #340, point 3) — contrairement au
// bandeau texte (qui reste affiché après « J'ai vu », voir le commentaire
// HTML au-dessus de #lichess-opponent-gone-banner), le cadre suit le signal
// bip/LED et disparaît donc aussi sur acquittement local, pas seulement au
// retour de l'adversaire. Remis à faux à chaque NOUVEAU départ (transition
// gone=false -> gone=true), jamais par un simple re-rendu de la même période.
let _lichessOpponentGoneSignalAcked = false;
// Issue #351, point 0b : vrai dès que la partie Lichess en cours est
// terminée côté client (socket.on("game_over") ci-dessous) — empêche tout
// message persistant du mode Lichess (toast générique, bandeau "adversaire
// de retour"...) reçu après coup (flux Lichess qui se termine, événements
// en vol) de s'afficher sur l'écran d'analyse. Remis à faux au lancement
// d'une nouvelle partie Lichess (socket.on("lichess_init")).
let _lichessGameOver = false;
let _lichessReplaySettings = null;
// Vrai quand un retournement manuel (flipBoard) a échangé les rangées de
// noms haut/bas par rapport à la convention initiale (haut=adversaire,
// bas=utilisateur) — les pendules doivent suivre (issue #316, point 3).
let _lichessClockRowsSwapped = false;
let _lichessLastClockData = null;

function _lichessSetClocksVisible(visible) {
  const clockTop = document.getElementById("clock-top");
  const clockBottom = document.getElementById("clock-bottom");
  if (clockTop) clockTop.style.display = visible ? "" : "none";
  if (clockBottom) clockBottom.style.display = visible ? "" : "none";
}

// Issue #377, point 1 : pendant une coupure réseau, Lichess cesse d'envoyer
// des mises à jour d'horloge — les valeurs affichées ne sont plus qu'une
// extrapolation locale, potentiellement fausse si l'adversaire (toujours
// connecté, lui) a joué pendant la coupure. Les deux pendules sont donc
// marquées visuellement non fiables (grisées/hachurées + infobulle) dès
// "lichess_reconnecting", et ce marquage est retiré dès "lichess_reconnected"
// — réutilisation pure des évènements déjà émis par game.py, aucun nouveau
// message serveur. Retiré aussi par _lichessHideStatusBanners() (jamais
// bloqué : écran quitté en pleine coupure, resynchronisation par un nouveau
// gameFull, ou fin de partie — tous les trois appellent déjà cette fonction).
function _lichessSetClocksUnreliable(active) {
  const clockTop = document.getElementById("clock-top");
  const clockBottom = document.getElementById("clock-bottom");
  const title = active ? t("lichess.horloge_non_fiable") : "";
  [clockTop, clockBottom].forEach(el => {
    if (!el) return;
    el.classList.toggle("clock-unreliable", active);
    el.title = title;
  });
}

// Issue #344, point 3 / #349, partie 1, point 3 : classée/amicale +
// nouvelle cote (et sa variation) à l'écran de fin de partie —
// `newRating`/`ratingDiff` restent `null` tant que Lichess ne les a pas
// fournis (voir socket.on("lichess_new_rating", ...) ci-dessous) ; jamais
// affichés avant d'être réellement reçus.
let _lichessRatedInfo = null;

function _lichessRenderRatedInfo() {
  const el = document.getElementById("rv-lichess-rated-info");
  if (!el) return;
  if (!_lichessRatedInfo) {
    el.style.display = "none";
    el.textContent = "";
    return;
  }
  let text = _lichessRatedInfo.rated ? t("lichess.badge_classee") : t("lichess.badge_amicale");
  if (_lichessRatedInfo.rated && typeof _lichessRatedInfo.newRating === "number") {
    let suffix = `${_lichessRatedInfo.newRating}`;
    if (typeof _lichessRatedInfo.ratingDiff === "number") {
      const sign = _lichessRatedInfo.ratingDiff > 0 ? "+" : "";
      suffix += ` (${sign}${_lichessRatedInfo.ratingDiff})`;
    }
    text += " — " + t("lichess.nouvelle_cote", { rating: suffix });
  }
  el.textContent = text;
  el.style.display = "";
}

// Issue #368, partie 1 : enregistré ici (après `const socket = io();`
// ci-dessus) et non près de _applyLichessNetworkState()/_lichessNetworkCheckNow()
// plus haut dans le fichier — un `socket.on(...)` de premier niveau s'exécute
// immédiatement à l'évaluation du script, avant la déclaration de `socket`
// s'il est placé plus haut, ce qui levait "Cannot access 'socket' before
// initialization" et interrompait toute l'initialisation de la page (plus
// aucun écran ne s'affichait, régression constatée sur tous les tests e2e).
socket.on("lichess_network_status", (data) => {
  _lichessNetworkCheckPending = false;
  _lichessNetworkAvailable = !!(data && data.available);
  _applyLichessNetworkState();
  // Issue #412 : même évènement, champs supplémentaires pour l'indicateur
  // "baromètre" — jamais une vérification réseau séparée (voir le bloc
  // ci-dessus pour le détail du mécanisme réutilisé).
  if (data && typeof data.state === "string") {
    _lichessNetIndicatorState = data.state;
  }
  _lichessNetIndicatorRender();
  // Issue #413 : même évènement porte aussi la table d'adéquation par
  // cadence (famille -> verdict) pour le niveau courant — jamais un appel
  // dédié, et jamais utilisée pour bloquer le lancement (voir #410).
  if (data && data.cadence_fit) {
    _lichessCadenceFit = data.cadence_fit;
  }
  _lichessUpdateCadenceMention();
  // Issue #416, point 3 : intervalle rapproché tant que la connexion reste
  // dégradée, normal sinon — jamais de requêtes en rafale (voir
  // _lichessNetworkMaybeAdjustInterval ci-dessus).
  _lichessNetworkMaybeAdjustInterval();
  // Issue #416, point 0 : la fenêtre de détails, si ouverte, se rafraîchit
  // EN DIRECT à chaque nouvelle mesure — jamais fermée/rouverte (voir
  // socket.on("lichess_network_indicator_snapshot"...) ci-dessous, qui ne
  // (re)focalise/n'(ré)ouvre que la toute première fois). Aucun appel
  // réseau supplémentaire : get_lichess_network_indicator_snapshot() ne
  // fait que relire l'historique déjà en mémoire côté serveur.
  if (_lichessNetModalOpen) socket.emit("lichess_network_indicator_details", {});
});

socket.on("lichess_network_indicator_snapshot", (data) => {
  _lichessNetModalSnapshot = data || null;
  _lichessNetRenderModal(data || {});
  const overlay = document.getElementById("lichess-net-modal-overlay");
  const dejaOuverte = overlay && overlay.classList.contains("open");
  if (overlay) overlay.classList.add("open");
  // Issue #416, point 0 : ne (re)focalise jamais sur un rafraîchissement
  // de la fenêtre déjà ouverte (sans quoi le focus clavier de
  // l'utilisateur serait volé toutes les quelques secondes) — seulement à
  // l'ouverture initiale, comme avant cette issue.
  if (!dejaOuverte) {
    const closeBtn = document.getElementById("lichess-net-modal-close");
    if (closeBtn) closeBtn.focus();
  }
});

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

// Poussé par game.py::_maybe_fetch_new_rating, en meilleur effort et
// uniquement pour une partie classée réellement terminée — jamais si
// Lichess ne la fournit pas à temps (voir son commentaire).
socket.on("lichess_new_rating", (data) => {
  if (!_lichessRatedInfo) return;
  _lichessRatedInfo.newRating = typeof data.new_rating === "number" ? data.new_rating : null;
  _lichessRatedInfo.ratingDiff = typeof data.rating_diff === "number" ? data.rating_diff : null;
  _lichessRenderRatedInfo();
});

// Case « Bip quand l'adversaire joue » (issue #331, point 1) — visible
// seulement pendant une partie Lichess (IA ou humain), cochable/
// décochable à tout moment, effet immédiat (le serveur relit la config à
// chaque évènement, voir game.py::_maybe_beep_opponent). État mémorisé
// dans config.json (config_save), comme tts_enabled.
let _lichessBeepOpponentMove = false;

function _lichessSetBeepToggleVisible(visible) {
  const row = document.getElementById("lichess-beep-toggle-row");
  if (row) row.style.display = visible ? "" : "none";
  const chk = document.getElementById("lichess-beep-toggle");
  if (chk && visible) chk.checked = _lichessBeepOpponentMove;
}

function lichessToggleBeep(checked) {
  _lichessBeepOpponentMove = !!checked;
  socket.emit("config_save", { lichess_beep_opponent_move: _lichessBeepOpponentMove });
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

const LICHESS_STATUS_BANNER_IDS = [
  "lichess-reconnecting-banner", "lichess-board-lost-banner",
  "lichess-draw-offer-banner", "lichess-promotion-row", "lichess-first-move-deadline",
  "lichess-opponent-gone-banner", "lichess-substitutes-banner",
];

function _lichessHideStatusBanners() {
  const statusCard = document.getElementById("lichess-status-card");
  if (statusCard) statusCard.style.display = "none";
  LICHESS_STATUS_BANNER_IDS.forEach(id => {
    const el = document.getElementById(id);
    if (el) el.style.display = "none";
  });
  const waitBanner = document.getElementById("lichess-position-wait");
  if (waitBanner) waitBanner.style.display = "none";
  const illegalBanner = document.getElementById("lichess-illegal-position");
  if (illegalBanner) illegalBanner.style.display = "none";
  const drawWaitMsg = document.getElementById("lichess-draw-wait-msg");
  if (drawWaitMsg) drawWaitMsg.style.display = "none";
  // Issue #432 : vide aussi le contenu (pas seulement l'affichage) — une
  // nouvelle partie démarre toujours sans pièce de remplacement suivie
  // côté serveur (self._substitutes reparti à vide, voir
  // docs/contexte/lichess.md) et n'émet alors aucun nouvel évènement tant
  // qu'aucune n'est enregistrée.
  const substitutesList = document.getElementById("lichess-substitutes-list");
  if (substitutesList) substitutesList.textContent = "";
  // Issue #360 : une mise en place de reprise abandonnée (jamais de
  // lichess_resume_setup {active:false} reçu) laissait ce drapeau à true,
  // masquant à tort la bannière de décompte du premier coup de la partie
  // suivante (_lichessUpdateFirstMoveBanner, condition plus bas).
  const resumeSetupBanner = document.getElementById("lichess-resume-setup");
  if (resumeSetupBanner) resumeSetupBanner.style.display = "none";
  _lichessResumeSetupActive = false;
  _lichessFirstMoveDeadlineSeconds = null;
  _lichessFirstMoveDeadlineEstimated = false;
  _lichessFirstMoveDeadlineBannerActive = false;
  _lichessIllegalPositionActive = false;
  _lichessDrawBannerPendingClearOnOwnMove = false;
  _lichessOpponentGoneActive = false;
  _lichessOpponentGoneSeconds = null;
  _lichessOpponentGoneClaimable = false;
  _lichessOpponentGoneDrawClaimable = false;
  _lichessOpponentGoneSignalAcked = false;
  const btnClaimVictory = document.getElementById("btn-lichess-claim-victory");
  if (btnClaimVictory) btnClaimVictory.disabled = true;
  const btnClaimDraw = document.getElementById("btn-lichess-claim-draw");
  if (btnClaimDraw) btnClaimDraw.disabled = true;
  _lichessSetActionButtons(true, true, false);
  // Issue #340, point 4 : aucun cadre ne doit rester affiché d'une partie
  // à l'autre ni au retour au menu — cette fonction est déjà appelée dans
  // tous ces cas (voir ses appelants existants).
  _lichessUpdateOpponentGoneFrame();
  // Issue #377, point 1 : mêmes appelants (retour menu en pleine coupure,
  // resynchronisation par un nouveau gameFull, fin de partie) garantissent
  // que le marquage des pendules ne reste jamais bloqué.
  _lichessSetClocksUnreliable(false);
}

// Cadre autour de l'échiquier de l'écran tant que l'adversaire est parti
// (issue #340, point 3) — orange pour le simple départ, rouge distinct dès
// que la réclamation devient possible ; disparaît avec le signal (retour
// de l'adversaire, acquittement « J'ai vu », fin de partie ou menu, tous
// gérés par _lichessHideStatusBanners ci-dessus et le handler socket
// ci-dessous).
function _lichessUpdateOpponentGoneFrame() {
  const wrapper = document.getElementById("board-wrapper");
  if (!wrapper) return;
  const show = _lichessOpponentGoneActive && !_lichessOpponentGoneSignalAcked;
  wrapper.classList.toggle("board-opponent-gone-frame", show && !_lichessOpponentGoneClaimable);
  wrapper.classList.toggle("board-opponent-gone-frame-claimable", show && _lichessOpponentGoneClaimable);
}

// Boutons Abandonner/Proposer nulle (issue #321, points 1 et 2) — l'état
// (activé/désactivé) vient toujours du serveur (lichess_action_buttons,
// seule source de vérité du déroulement de la partie) ; jamais recalculé
// ici à partir d'autres signaux, pour que les exceptions de sécurité
// restent cohérentes avec LichessGame._compute_action_buttons().
function _lichessSetActionButtons(resignEnabled, drawEnabled, showHint, drawDisabledVsAi) {
  const btnResign = document.getElementById("btn-resign");
  const btnNulle = document.getElementById("btn-nulle");
  if (btnResign) btnResign.disabled = !resignEnabled;
  if (btnNulle) btnNulle.disabled = !drawEnabled;
  const hint = document.getElementById("lichess-actions-hint");
  if (hint) {
    // Issue #327, point 5 : contre l'IA de Lichess, proposer une nulle est
    // un no-op grisé en PERMANENCE (jamais seulement "pas encore votre
    // tour") — l'indication doit donc être différente et toujours visible,
    // pas seulement pendant l'attente habituelle.
    // Issue #347, partie 1, point 2 : contre un humain, Abandonner est
    // désormais toujours actif (resignEnabled toujours vrai) — seul
    // Proposer nulle peut encore être grisé, pour une raison différente
    // de « pas encore votre tour » (#321) : on propose nulle APRÈS avoir
    // joué son coup, jamais avant (règle FIDE) — d'où un texte dédié,
    // distinct du texte IA et du texte historique "pas encore votre
    // tour" (resté pertinent contre l'IA, où les deux boutons restent
    // liés au trait).
    let text;
    if (drawDisabledVsAi) {
      text = t("lichess.nulle_impossible_ia");
    } else if (!resignEnabled) {
      text = t("lichess.boutons_actifs_a_votre_tour");
    } else {
      text = t("lichess.nulle_apres_son_coup");
    }
    hint.textContent = text;
    hint.style.display = (drawDisabledVsAi || showHint) ? "" : "none";
  }
}

socket.on("lichess_action_buttons", (data) => {
  const resignEnabled = !!data.resign_enabled;
  const drawEnabled = !!data.draw_enabled;
  _lichessSetActionButtons(resignEnabled, drawEnabled, !resignEnabled || !drawEnabled, !!data.draw_disabled_vs_ai);
});

function _lichessShowBanner(id, show) {
  const el = document.getElementById(id);
  if (el) el.style.display = show ? "" : "none";
  const statusCard = document.getElementById("lichess-status-card");
  if (!statusCard) return;
  const anyVisible = LICHESS_STATUS_BANNER_IDS
    .some(bid => { const e = document.getElementById(bid); return e && e.style.display !== "none"; });
  statusCard.style.display = anyVisible ? "flex" : "none";
}

function lichessSubmitPromotion(piece) {
  sendAction({ type: "lichess_promotion_choice", piece: piece || "q" });
  _lichessShowBanner("lichess-promotion-row", false);
  _lichessPromotionSetText(t("lichess.choisir_promotion"));
}

// Issue #429 : texte du bandeau de promotion — par défaut ("choisissez la
// pièce"), ou la confirmation "Promotion en <pièce> — envoi dans 3
// secondes" pendant qu'une pièce reconnue sur l'échiquier physique est en
// cours de confirmation (lichess_promotion_confirm ci-dessous).
function _lichessPromotionSetText(text) {
  const el = document.getElementById("lichess-promotion-text");
  if (el) el.textContent = text;
}

const LICHESS_PROMOTION_PIECE_LABEL_KEYS = {
  q: "lichess.promotion.dame", r: "lichess.promotion.tour",
  b: "lichess.promotion.fou", n: "lichess.promotion.cavalier",
};

// Issue #349, partie 1, point 1 : format de cote commun à l'adversaire et
// à l'utilisateur — "" si inconnue (jamais "0" ni une valeur devinée),
// sinon " (1327)" ou " (1327?)" pour une cote provisoire, exactement comme
// lichess.org affiche un point d'interrogation après une cote provisoire.
function _lichessRatingSuffix(rating, provisional) {
  if (!Number.isFinite(rating)) return "";
  return ` (${rating}${provisional ? "?" : ""})`;
}

// Issue #426 : inverse de _lichessRatingSuffix ci-dessus — le nom affiché
// à l'écran (player-top-name/player-bottom-name, lu par
// _reviewWhiteBlackFromTopBottom) inclut la cote entre parenthèses, mais ni
// l'en-tête White/Black ni le nom de fichier du PGN d'analyse téléchargé
// (telechargerPgn) ou sauvegardé dans la bibliothèque NicLink
// (sauvegarderNicLink) ne doivent la contenir — seuls WhiteElo/BlackElo la
// portent. Ne retire que le même suffixe EXACT produit ci-dessus (nombre
// entier, "?" optionnel) : un nom déjà sans cote (pas de parenthèses
// finales à ce format) ressort inchangé.
function _stripRatingSuffix(name) {
  return (name || "").replace(/ \(\d+\??\)$/, "");
}

function _lichessFormatClock(ms) {
  const totalSeconds = Math.max(0, Math.round((ms || 0) / 1000));
  const mm = Math.floor(totalSeconds / 60);
  const ss = totalSeconds % 60;
  return `${mm}:${ss < 10 ? "0" : ""}${ss}`;
}

// Recherche d'un adversaire humain (issue #327, point 3) — temps écoulé
// affiché, poussé env. une fois par seconde par le serveur tant que la
// recherche reste active (pas de minuteur local : toujours la valeur
// envoyée par le serveur, comme les pendules de partie).
socket.on("lichess_seek_tick", (data) => {
  const elapsedEl = document.getElementById("lichess-seeking-elapsed");
  if (!elapsedEl) return;
  elapsedEl.textContent = t("lichess.recherche.temps_ecoule", { time: _lichessFormatClock((data.elapsed_s || 0) * 1000) });
});

// Issue #410, point 3 : la recherche elle-même ne peut détecter une
// coupure qu'après jusqu'à 90s de silence (transport.py::STREAM_READ_TIMEOUT_S,
// volontairement inchangé — voir docs/contexte/lichess.md) — ce sondage
// périodique côté serveur (_seek_network_watchdog, game_manager_modes/
// lichess.py) est bien plus rapide. Le chrono ci-dessus (lichess_seek_tick)
// continue d'avancer normalement pendant que ce bandeau est affiché : il
// s'agit d'une simple minuterie locale au fil de recherche, pas d'une
// preuve que Lichess a répondu — le bandeau rappelle justement de ne pas
// s'y fier pour "la recherche avance réellement".
socket.on("lichess_seek_network", (data) => {
  const banner = document.getElementById("lichess-seeking-network-banner");
  if (banner) banner.classList.toggle("hidden", !!(data && data.available));
});

socket.on("lichess_init", (data) => {
  _gameMode = "lichess";
  _basketSource = "Lichess";
  // Issue #451 : pseudo Lichess réel (game.py::_apply_game_full) —
  // réutilisé par parsePgn() pour orienter l'échiquier d'un PGN chargé
  // selon le camp de l'utilisateur dans son en-tête.
  _reviewRegisterKnownName(data.player);
  currentPlayerColor = data.color || "white";
  _lichessLevel = data.level || 1;
  _lichessClockRowsSwapped = false;
  _lichessLastClockData = null;
  _pendingMove = null;
  _lichessGameOver = false;
  // Issue #360 : une partie précédente est toujours terminée à ce stade —
  // ne jamais laisser une mise en place de reprise abandonnée masquer la
  // bannière de décompte du premier coup de CETTE partie (voir aussi le
  // reset dans _lichessHideStatusBanners(), appelée plus bas).
  _lichessResumeSetupActive = false;
  // Coups déjà joués avant l'écran de jeu (issue #325, point 5) — une
  // reprise envoie son historique dans history_fen/history_moves ; une
  // partie normale les envoie vides (aucun coup joué encore), donc ce
  // repli reste correct dans les deux cas.
  const hasHistory = Array.isArray(data.history_fen) && data.history_fen.length > 0;
  reviewFens  = hasHistory ? data.history_fen : [data.fen || currentFen];
  reviewMoves = hasHistory ? (data.history_moves || []) : [];
  reviewIdx   = reviewFens.length - 1;
  currentFen  = data.fen || currentFen;
  const isWhite = data.color === "white";
  const playerLabel   = _localPlayerName(data.player, "lichess.vous");
  // Issue #327, point 4 : nom et cote de l'adversaire humain, échappés
  // comme tout texte venu de Lichess — affectés à .textContent plus bas
  // (jamais innerHTML), ce qui suffit déjà à empêcher toute injection HTML.
  const opponentLabel = data.opponent_is_ai
    ? t("lichess.ia_niveau", { level: _lichessLevel })
    : (data.opponent_name || t("lichess.adversaire_inconnu")) + _lichessRatingSuffix(data.opponent_rating, data.opponent_provisional);
  // Issue #349, partie 1, point 1 : MA cote, même format que celle de
  // l'adversaire ci-dessus — toujours celle fournie par Lichess au
  // démarrage de la partie (jamais devinée), y compris contre l'IA (si
  // Lichess la fournit) et après une reprise (L2b, même évènement
  // lichess_init).
  const playerLabelWithRating = playerLabel + _lichessRatingSuffix(data.user_rating, data.user_provisional);
  // L'échiquier de l'écran est orienté du point de vue de l'utilisateur
  // (issue #315, point 1) : la rangée du haut montre toujours l'adversaire
  // et celle du bas l'utilisateur, pour les deux couleurs (point 2) — voir
  // le commentaire de lichess_clock, qui suppose cette même convention.
  _boardFlipped = orientationIsFlipped(data.color);
  buildBoard();
  const flipBtn = document.getElementById("btn-flip");
  if (flipBtn) flipBtn.title = t(_boardFlipped ? "game.flip_blancs" : "game.flip_noirs");
  const topName = document.getElementById("player-top-name");
  const botName = document.getElementById("player-bottom-name");
  topName.textContent = opponentLabel;
  botName.textContent = playerLabelWithRating;
  topName.style.color = "#3a5a7a";
  botName.style.color = "#1a2a3a";
  document.body.setAttribute("style", "background: #d8e4f0 !important;");
  renderBoard(currentFen, null, null, null, null, null, null);
  // Issue #344, point 3 : « classée »/« amicale » affiché dès l'écran de
  // jeu, pas seulement à la fin — jamais déduit localement, toujours
  // `data.rated` tel que confirmé par Lichess (voir game.py::_apply_game_full).
  const ratedBadge = data.rated ? t("lichess.badge_classee") : t("lichess.badge_amicale");
  document.getElementById("game-subtitle").textContent = (isWhite
    ? `${playerLabelWithRating} ${t("game.contre")} ${opponentLabel}`
    : `${opponentLabel} ${t("game.contre")} ${playerLabelWithRating}`) + ` — ${ratedBadge}`;
  updateWdlBar(null);
  const wdlBar = document.getElementById("wdl-bar-container");
  if (wdlBar) wdlBar.style.display = "none";
  _panelPlayingTitleKey = "config.titre.lichess";
  const titleEl = document.getElementById("panel-playing-title");
  if (titleEl) titleEl.textContent = t(_panelPlayingTitleKey);
  const pauseRow = document.getElementById("pause-select-row");
  if (pauseRow) pauseRow.style.display = "none";
  const btnPause = document.getElementById("btn-pause");
  if (btnPause) btnPause.style.display = "none";
  const btnQuit = document.getElementById("btn-quit-game");
  if (btnQuit) btnQuit.style.display = "none";
  const btnNulle = document.getElementById("btn-nulle");
  if (btnNulle) btnNulle.textContent = t("game.btn.nulle");
  document.getElementById("turn-info").textContent = t("game.en_attente");
  if (hasHistory) {
    _renderHistory();
  } else {
    document.getElementById("historique").innerHTML = "";
  }
  hideFeedback();
  _lichessSetClocksVisible(true);
  _lichessSetBeepToggleVisible(true);
  _lichessHideStatusBanners();
  _lichessShowOpponentEndBanner(false);
  // Désactivés par défaut (issue #321, point 1), même au tout début de
  // partie — le premier lichess_action_buttons envoyé juste après par le
  // serveur (dans la même fonction Python _apply_game_full) corrige
  // immédiatement vers l'état réel (tour + position physique), pour les
  // noirs comme pour les blancs.
  _lichessSetActionButtons(false, false, true, !!data.opponent_is_ai);
  const abortedOverlay = document.getElementById("lichess-aborted-overlay");
  if (abortedOverlay) abortedOverlay.style.display = "none";
});

socket.on("lichess_move", (data) => {
  currentFen    = data.fen;
  lastMove      = data.uci;
  lastMoveColor = data.color;
  reviewFens.push(data.fen);
  reviewMoves.push({ san: data.san, color: data.color, qualite: null, uci: data.uci });
  reviewIdx = reviewFens.length - 1;
  _renderHistory();
  const [from, to] = uciToCoords(data.uci);
  renderBoard(currentFen, from, to, null, null, null, null);
  hideFeedback();
  updateMaterial(currentFen);
  // Issue #393, point 3 : un coup adverse n'est pas forcément celui d'une
  // IA (bug réel établi par #391 — un adversaire humain était affiché
  // "IA de Lichess (niveau N)") — `data.opponent_is_ai` (transmis par le
  // serveur, comme à l'initialisation lichess_init) tranche, jamais une
  // supposition fixe ici.
  const playerLabel = data.opponent_move
    ? (data.opponent_is_ai
        ? t("lichess.ia_niveau", { level: data.level || _lichessLevel })
        : (data.opponent_name || t("lichess.adversaire_inconnu")))
    : _localPlayerName(null, "lichess.vous");
  const turnInfo = document.getElementById("turn-info");
  turnInfo.textContent = t("game.a_joue", {
    player: playerLabel,
    color: t(data.color === "white" ? "config.blancs" : "config.noirs"),
    san: data.san,
  });
  turnInfo.className = data.color;
  const waitBanner = document.getElementById("lichess-position-wait");
  if (waitBanner) waitBanner.style.display = data.opponent_move ? "" : "none";
  // Le message de nulle refusée (issue #321, point 3) doit rester visible
  // au moins jusqu'au coup suivant DE L'UTILISATEUR — pas jusqu'au premier
  // coup venu (qui serait celui de l'adversaire qu'on vient de reproduire).
  if (_lichessDrawBannerPendingClearOnOwnMove && !data.opponent_move) {
    _lichessDrawBannerPendingClearOnOwnMove = false;
    const drawWaitMsg = document.getElementById("lichess-draw-wait-msg");
    if (drawWaitMsg) drawWaitMsg.style.display = "none";
  }
});

socket.on("lichess_position_wait", () => {
  const waitBanner = document.getElementById("lichess-position-wait");
  if (waitBanner) waitBanner.style.display = "";
});

socket.on("lichess_position_ok", () => {
  const waitBanner = document.getElementById("lichess-position-wait");
  if (waitBanner) waitBanner.style.display = "none";
});

// Position physique ni attendue ni un coup légal pendant le tour de
// l'utilisateur (issue #321, point 5) — message dédié (jamais le texte
// générique de lichess_position_wait, pensé pour reproduire le coup
// adverse) et cases à corriger en rouge sur l'échiquier, en réutilisant
// l'affichage existant renderBoardWithErrors() (déjà utilisé par la pause
// auto et le labo pour le même besoin).
socket.on("lichess_illegal_position", (data) => {
  _lichessIllegalPositionActive = !!data.active;
  const el = document.getElementById("lichess-illegal-position");
  if (el) {
    el.textContent = t("lichess.position_incorrecte");
    el.style.display = _lichessIllegalPositionActive ? "" : "none";
  }
  if (_lichessIllegalPositionActive) {
    renderBoardWithErrors(data.expected_fen, data.physical_fen);
  } else if (currentFen) {
    renderBoard(currentFen, null, null, null, null, null, null);
  }
  _lichessUpdateFirstMoveBanner();
});

// player-row-top montre l'adversaire et player-row-bottom l'utilisateur
// (voir lichess_init), sauf retournement manuel des noms via flipBoard()
// (_lichessClockRowsSwapped) — indépendant de _boardFlipped, qui ne
// retourne que le dessin de l'échiquier lui-même (issue #316, point 3).
function _lichessRenderClock(data) {
  const clockTop = document.getElementById("clock-top");
  const clockBottom = document.getElementById("clock-bottom");
  const whiteMs = data.white_ms, blackMs = data.black_ms;
  const opponentMs = currentPlayerColor === "white" ? blackMs : whiteMs;
  const userMs     = currentPlayerColor === "white" ? whiteMs : blackMs;
  const topMs    = _lichessClockRowsSwapped ? userMs : opponentMs;
  const bottomMs = _lichessClockRowsSwapped ? opponentMs : userMs;
  // Vrai si c'est le tour du joueur actuellement affiché en haut.
  const topIsTurn = _lichessClockRowsSwapped
    ? (data.turn === currentPlayerColor)
    : (data.turn !== currentPlayerColor);
  // Issue #325, point 7 : temps restant inconnu (champ absent côté Lichess)
  // → jamais un "0:00" en rouge mensonger, un tiret neutre à la place.
  const known = data.known !== false;
  // Issue #436, point 3 : partie SANS pendule (Lichess envoie la sentinelle
  // "illimité", voir game.py::is_unlimited_clock_ms) → "∞" pour les deux
  // camps, jamais un compte à rebours ("35791:24" avant cette issue) ni
  // l'alerte "is-low" (temps bas n'a aucun sens ici).
  const unlimited = known && !!data.unlimited;
  if (clockTop) {
    clockTop.textContent = unlimited ? "∞" : (known ? _lichessFormatClock(topMs) : "—");
    clockTop.classList.toggle("is-turn", known && topIsTurn);
    clockTop.classList.toggle("is-low", known && !unlimited && topMs < 20000);
  }
  if (clockBottom) {
    clockBottom.textContent = unlimited ? "∞" : (known ? _lichessFormatClock(bottomMs) : "—");
    clockBottom.classList.toggle("is-turn", known && !topIsTurn);
    clockBottom.classList.toggle("is-low", known && !unlimited && bottomMs < 20000);
  }
}

socket.on("lichess_clock", (data) => {
  _lichessLastClockData = data;
  _lichessRenderClock(data);
});

socket.on("lichess_reconnecting", () => {
  _lichessShowBanner("lichess-reconnecting-banner", true);
  _lichessSetClocksUnreliable(true);
});

socket.on("lichess_reconnected", () => {
  _lichessShowBanner("lichess-reconnecting-banner", false);
  _lichessSetClocksUnreliable(false);
});

socket.on("lichess_board_lost", () => {
  _lichessShowBanner("lichess-board-lost-banner", true);
});

socket.on("lichess_board_ok", () => {
  _lichessShowBanner("lichess-board-lost-banner", false);
});

// Échiquier perdu pendant l'attente de la position initiale ou du premier
// coup — aucune partie Lichess n'existe encore à ce stade (issue #314,
// point 2). Les deux écrans d'attente ont chacun leur propre bannière,
// basculées ensemble (un seul des deux est visible à la fois).
function _lichessWaitBoardLost(show) {
  ["lichess-wait-board-lost-posinit", "lichess-wait-board-lost-firstmove"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.style.display = show ? "" : "none";
  });
}

socket.on("lichess_wait_board_lost", () => {
  _lichessWaitBoardLost(true);
});

socket.on("lichess_wait_board_ok", () => {
  _lichessWaitBoardLost(false);
});

socket.on("lichess_draw_offered", (data) => {
  _lichessShowBanner("lichess-draw-offer-banner", !!data.offered);
});

socket.on("lichess_promotion_needed", () => {
  // Issue #429 : l'échiquier reste lu pendant toute la promotion (voir
  // LichessGame._check_promotion_progress) — ce bandeau n'affiche donc
  // plus seulement "cliquez" mais explique aussi qu'on peut poser la
  // pièce choisie directement sur l'échiquier (texte par défaut, repris
  // par lichess_promotion_resolved et par lichess_promotion_confirm à
  // {active:false}).
  _lichessPromotionSetText(t("lichess.choisir_promotion"));
  _lichessShowBanner("lichess-promotion-row", true);
});

// Issue #429 : pièce reconnue sur l'échiquier physique, stable depuis
// MOVE_STABLE_DELAY_S — confirmation visible avant l'envoi automatique
// (PROMOTION_CONFIRM_DELAY_S, game.py), avec les mêmes boutons de pièce
// pour changer d'avis. {active:false} : la pièce posée a changé (ou a
// disparu) avant la fin de la confirmation précédente — retour au texte
// par défaut, la promotion reste en attente (jamais annulée par ce seul
// événement, voir lichess_promotion_resolved).
socket.on("lichess_promotion_confirm", (data) => {
  if (data && data.active && data.piece) {
    const pieceLabel = t(LICHESS_PROMOTION_PIECE_LABEL_KEYS[data.piece] || "lichess.promotion.dame");
    _lichessPromotionSetText(t("lichess.promotion_confirmation", { piece: pieceLabel }));
  } else {
    _lichessPromotionSetText(t("lichess.choisir_promotion"));
  }
});

// Issue #429 : la promotion en attente est résolue côté serveur — soit
// envoyée (choix reconnu sur l'échiquier ou clic, déjà masqué localement
// par lichessSubmitPromotion dans ce dernier cas), soit annulée (pion
// remis à sa case de départ) — masque le bandeau dans tous les cas.
socket.on("lichess_promotion_resolved", () => {
  _lichessShowBanner("lichess-promotion-row", false);
  _lichessPromotionSetText(t("lichess.choisir_promotion"));
});

// Issue #432 : labels pour la pièce PHYSIQUE d'une pièce de remplacement —
// superset de LICHESS_PROMOTION_PIECE_LABEL_KEYS (qui ne couvre que les 4
// types virtuels valides) : un pion peut servir de remplaçant physique
// (exemple donné par l'issue).
const LICHESS_PIECE_LABEL_KEYS = Object.assign({ p: "lichess.piece.pion" }, LICHESS_PROMOTION_PIECE_LABEL_KEYS);

// Bandeau discret et PERSISTANT (jamais un toast qui disparaît seul) tant
// qu'au moins une pièce de remplacement est suivie côté serveur (issue
// #432, point 3) — ex. une tour qui représente une 3e dame faute de
// réserve. Reconstruit entièrement à chaque évènement (liste toujours
// complète, jamais un delta) via createElement/textContent (jamais
// innerHTML, convention XSS du projet même si ces données sont purement
// internes).
socket.on("lichess_substitutes", (data) => {
  const list = document.getElementById("lichess-substitutes-list");
  const substitutes = (data && data.substitutes) || [];
  if (list) {
    list.textContent = "";
    substitutes.forEach((sub) => {
      const li = document.createElement("li");
      const physicalLabel = t(LICHESS_PIECE_LABEL_KEYS[sub.physical] || "lichess.piece.pion");
      const virtualLabel = t(LICHESS_PROMOTION_PIECE_LABEL_KEYS[sub.virtual] || "lichess.promotion.dame");
      li.textContent = t("lichess.piece_remplacement", {
        square: sub.square, physical: physicalLabel, virtual: virtualLabel,
      });
      list.appendChild(li);
    });
  }
  _lichessShowBanner("lichess-substitutes-banner", substitutes.length > 0);
});

socket.on("lichess_move_refused", (data) => {
  // Issue #347, partie 2, point 2 : n'arrive plus ici quand Lichess a
  // refusé le coup parce que la partie venait de se terminer (relu côté
  // serveur, voir LichessGame._handle_move_rejected) — seulement pour une
  // vraie erreur (coup réellement illégal, désynchronisation...), donc
  // toujours persistant (catégorie « coup refusé » — ne disparaît pas
  // seul, l'utilisateur doit avoir le temps de le lire avant de corriger
  // la position physique demandée).
  // Issue #393, point 2 : `data.message` reste le texte BRUT de Lichess
  // (jamais affiché) — `detail_key`/`detail_vars` (errors.py::
  // translate_api_detail) donnent la traduction dans la langue courante.
  const detailText = data.detail_key ? t(data.detail_key, data.detail_vars || {}) : "";
  afficherToastLichess(
    detailText ? t("lichess.coup_refuse_detail", { detail: detailText }) : t("lichess.coup_refuse"),
    "warning", true,
  );
});

socket.on("lichess_toast", (data) => {
  // Issue #351, point 0b : un message Lichess (réseau, position...) qui
  // arrive après la fin de la partie (flux encore en vol) ne doit jamais
  // s'afficher sur l'écran d'analyse — il n'est plus pertinent une fois le
  // résultat connu.
  if (_lichessGameOver) return;
  afficherToastLichess(
    data.message_key ? t(data.message_key, _lichessResolveToastVars(data.vars)) : (data.message || ""),
    data.type || "info", !!data.persistent,
  );
});

// Issue #393, point 2 : `vars.detail_key`/`vars.detail_vars` (voir
// errors.py::translate_api_detail côté serveur) désignent un texte de
// Lichess reconnu — jamais le texte anglais brut inséré dans la phrase
// affichée. Résolu ici en {detail} (avec son séparateur " : ", comme
// l'ancien texte brut) pour rester compatible avec les gabarits existants
// (toast.lichess_refus_requete, lichess.reclamation_refusee, ...) — clé
// absente ou vide -> aucun détail affiché ({detail} devient "").
function _lichessResolveToastVars(vars) {
  const result = Object.assign({}, vars || {});
  if (Object.prototype.hasOwnProperty.call(result, "detail_key")) {
    result.detail = result.detail_key ? (" : " + t(result.detail_key, result.detail_vars || {})) : "";
    delete result.detail_key;
    delete result.detail_vars;
  }
  return result;
}

// ── Adversaire parti — réclamer victoire/nulle (issue #334) ──────────────
// Bandeau + décompte toujours recalculés depuis l'instant de réception
// (seconds/claimable viennent du serveur à chaque poussée, ~1x/s, comme
// lichess_first_move_deadline) — jamais une minuterie JS locale qui
// repartirait de zéro à chaque rendu.

function _lichessRenderOpponentGoneBanner() {
  const secEl = document.getElementById("lichess-opponent-gone-seconds");
  if (secEl) {
    secEl.textContent = _lichessOpponentGoneClaimable
      ? t("lichess.adversaire_parti_reclamable")
      : t("lichess.adversaire_parti_decompte", {
          seconds: Math.max(0, Math.round(_lichessOpponentGoneSeconds ?? 0)),
        });
  }
  const btnVictory = document.getElementById("btn-lichess-claim-victory");
  if (btnVictory) btnVictory.disabled = !_lichessOpponentGoneClaimable;
  const btnDraw = document.getElementById("btn-lichess-claim-draw");
  if (btnDraw) btnDraw.disabled = !_lichessOpponentGoneDrawClaimable;
}

socket.on("lichess_opponent_gone", (data) => {
  // Issue #351, point 0b : flux Lichess encore en vol après la fin de la
  // partie — ignoré une fois sur l'écran d'analyse (bandeau et toast ne
  // doivent plus y réapparaître).
  if (_lichessGameOver) return;
  const gone = !!data.gone;
  const wasGone = _lichessOpponentGoneActive;
  if (gone && !wasGone) _lichessOpponentGoneSignalAcked = false;  // nouveau départ
  _lichessOpponentGoneActive = gone;
  _lichessOpponentGoneSeconds = gone ? (data.seconds ?? 0) : null;
  _lichessOpponentGoneClaimable = gone && !!data.claimable;
  _lichessOpponentGoneDrawClaimable = gone && !!data.draw_claimable;
  if (gone) _lichessRenderOpponentGoneBanner();
  _lichessShowBanner("lichess-opponent-gone-banner", gone);
  _lichessUpdateOpponentGoneFrame();
  // Issue #340, point 4 : court message au retour de l'adversaire — le
  // bandeau/cadre viennent de disparaître ci-dessus, ce toast confirme
  // explicitement pourquoi (plutôt que de laisser l'utilisateur deviner).
  if (wasGone && !gone) {
    // Issue #347, partie 2, point 1 : catégorie « adversaire parti » —
    // persistant comme les autres messages importants du mode Lichess.
    afficherToastLichess(t("lichess.adversaire_revenu"), "info", true);
  }
});

// ── Nulle : message persistant près de « Tour en cours » (issue #321,
// point 3) — remplace les anciens messages éphémères, reste affiché
// jusqu'au coup suivant de l'utilisateur ou la fin de partie, jamais
// seulement quelques secondes. Un seul bandeau (#lichess-draw-wait-msg)
// réutilisé pour les 3 états plutôt qu'un second élément.
function _lichessShowDrawBanner(key, danger) {
  const el = document.getElementById("lichess-draw-wait-msg");
  if (!el) return;
  el.textContent = t(key);
  el.classList.toggle("lichess-banner-danger", !!danger);
  el.style.display = "";
}

socket.on("lichess_draw_proposed", () => {
  // Bandeau persistant seul (issue #323, point 7) — le message éphémère
  // faisait doublon avec lui (il restait affiché en plus, en bas de
  // l'écran, après la disparition du toast). Le texte dit explicitement que
  // la réponse vient APRÈS le coup de l'utilisateur, pas avant (confusion
  // réelle d'Alain le 13/11/2026 : il croyait que le coup adverse à
  // reproduire juste après avoir proposé était déjà la réponse).
  _lichessShowDrawBanner("lichess.nulle_attente_reponse", false);
});

socket.on("lichess_draw_refused", () => {
  // Bandeau persistant seul (issue #323, point 7) — voir lichess_draw_proposed.
  _lichessShowDrawBanner("lichess.nulle_refusee_banner", true);
  _lichessDrawBannerPendingClearOnOwnMove = true;
});

socket.on("lichess_draw_accepted", () => {
  // Bandeau persistant seul (issue #323, point 7) — voir lichess_draw_proposed.
  _lichessShowDrawBanner("lichess.nulle_acceptee_banner", false);
});

// ── Compte à rebours du premier coup (noirs) — issue #311, point 2 ───────
// Issue #321, point 6 : estimation locale (jamais présentée comme exacte,
// texte "environ") quand Lichess n'envoie pas `expiration` ; en rouge à
// environ 5 secondes, exact ou estimé.

function _lichessRenderFirstMoveDeadline() {
  const el = document.getElementById("lichess-first-move-deadline");
  if (!el) return;
  const seconds = _lichessFirstMoveDeadlineSeconds;
  if (seconds === null || seconds === undefined) {
    el.textContent = t("lichess.premier_coup_sans_decompte");
    el.classList.remove("lichess-banner-danger");
    return;
  }
  const key = _lichessFirstMoveDeadlineEstimated
    ? "lichess.premier_coup_decompte_estime"
    : "lichess.premier_coup_decompte";
  el.textContent = t(key, { seconds: Math.max(0, Math.round(seconds)) });
  el.classList.toggle("lichess-banner-danger", seconds <= 5);
}

socket.on("lichess_first_move_deadline", (data) => {
  const active = !!data.active;
  _lichessFirstMoveDeadlineSeconds = active ? (data.seconds ?? null) : null;
  _lichessFirstMoveDeadlineEstimated = active ? !!data.estimated : false;
  _lichessFirstMoveDeadlineBannerActive = active;
  if (active) _lichessRenderFirstMoveDeadline();
  _lichessUpdateFirstMoveBanner();
});

// Remplacée par le message de position incorrecte (issue #321, point 5 :
// Alain n'a vu, lors de son coup noir illégal, que cette phrase de premier
// coup — jamais d'indication claire sur ce qui n'allait pas sur
// l'échiquier) ET par l'écran de mise en place d'une reprise (issue #325,
// point 5 : les deux bandeaux s'affichaient ensemble lors de l'essai réel
// d'Alain du 14/11/2026) — centralisé ici car ces trois états changent
// indépendamment les uns des autres.
function _lichessUpdateFirstMoveBanner() {
  _lichessShowBanner(
    "lichess-first-move-deadline",
    _lichessFirstMoveDeadlineBannerActive && !_lichessIllegalPositionActive && !_lichessResumeSetupActive,
  );
}

// ── Fin de partie inattendue — jamais silencieuse (issue #311, point 3) ──

socket.on("lichess_aborted", (data) => {
  // Issue #415, point 2 : titre ET message dépendent désormais du statut
  // réel (jamais "Partie annulée" figé — une fin confirmée pour une
  // raison inconnue, ex. unknownFinish, n'est pas une annulation).
  const titleEl = document.getElementById("lichess-aborted-title");
  if (titleEl) titleEl.textContent = t(data.title_key || "lichess.annulee_titre");
  const msgEl = document.getElementById("lichess-aborted-message");
  if (msgEl) msgEl.textContent = t(data.message_key || "lichess.fin_cause_inconnue");
  _lichessReplaySettings = data.replay_settings || null;
  const overlay = document.getElementById("lichess-aborted-overlay");
  if (overlay) overlay.style.display = "flex";
});

function lichessAbortedBackMenu() {
  const overlay = document.getElementById("lichess-aborted-overlay");
  if (overlay) overlay.style.display = "none";
}

function lichessAbortedReplay() {
  const overlay = document.getElementById("lichess-aborted-overlay");
  if (overlay) overlay.style.display = "none";
  const rs = _lichessReplaySettings;
  if (!rs) return;
  _basketSource = "Lichess";
  _gameMode = "lichess";
  // Issue #418 : reprend EXACTEMENT le type d'adversaire et le statut
  // classée/amicale de la partie annulée (rs.opponent_type/rs.rated,
  // fournis par LichessGame._notify_unexpected_end()) — jamais le défaut
  // "ai" de launch_lichess() quand ce champ manque, cause du bug où un
  // rejeu après annulation d'une partie humaine partait contre l'IA.
  sendAction({
    type: "start_lichess",
    level: rs.level || 1,
    cadence: rs.cadence || "15+10",
    color: rs.color || "random",
    opponent_type: rs.opponent_type || "ai",
    rated: !!rs.rated,
  });
}

socket.on("swap_color_hh", (data) => {
  // Issue #348 : écrit haut/bas selon l'orientation réelle de l'échiquier
  // (_boardFlipped), via la même fonction que l'écran d'analyse (#345) —
  // ce changement de camp peut survenir alors que le plateau est retourné.
  _reviewSetTopBottomNames(
    _localPlayerName(data.white, "config.blancs"),
    _localPlayerName(data.black, "config.noirs")
  );
});

socket.on("history", (data) => {
  _pendingMove = null;
});
socket.on("nulle_refusee", (data) => {
  const reason = _i18nMsg(data, "reason", "reason_key") || t("toast.nulle_refusee_default");
  afficherToast(t("toast.nulle_refusee", {reason}), "warning");
});

socket.on("pgn_sauvegarde", (data) => {
  const nom = data.path ? data.path.split("/").pop() : "fichier";
  afficherToast(t("toast.pgn_sauvegarde_fichier", {nom}), "success");
});

socket.on("position_initiale", (data) => {
  document.getElementById("screen-menu").style.display          = "none";
  document.getElementById("screen-config").style.display        = "none";
  document.getElementById("screen-retranscription").style.display = "none";
  document.getElementById("screen-retrans-game").style.display = "none";
  document.getElementById("screen-connecting").style.display = "none";
  document.getElementById("screen-game").style.display       = "none";
  document.getElementById("screen-pos-init").style.display   = "flex";
  analyseLlmSetToggleVisible(false);
  if (data.fen) renderBoardPosInit(data.fen);
});

// ── UI — utilitaires (toast, boutons, historique, PGN) ────

// Rafraîchit les labels dynamiques (non data-i18n) après un changement de langue.
function _refreshDynamicLabels() {
  // Labels checkboxes config pédagogique
  const analyseChk = document.getElementById("cfg-analyse");
  const analyseLbl = document.getElementById("cfg-analyse-label");
  if (analyseChk && analyseLbl) analyseLbl.textContent = t(analyseChk.checked ? "common.activee" : "common.desactivee");

  const pauseSel = document.getElementById("cfg-pause");
  if (pauseSel && analyseChk) {
    pauseSel.disabled = !analyseChk.checked;
    pauseSel.style.opacity = analyseChk.checked ? "" : "0.4";
    pauseSel.style.cursor  = analyseChk.checked ? "" : "not-allowed";
  }

  const bipChk = document.getElementById("cfg-bip");
  const bipLbl = document.getElementById("cfg-bip-label");
  if (bipChk && bipLbl) bipLbl.textContent = t(bipChk.checked ? "common.active" : "common.desactive");

  // Cadence favorite Lichess (issue #418) — bouton/note à texte dynamique.
  _lichessUpdateCadenceFavoriteUI();

  const legalChk = document.getElementById("cfg-show-legal");
  const legalLbl = document.getElementById("cfg-show-legal-label");
  if (legalChk && legalLbl) legalLbl.textContent = t(legalChk.checked ? "common.active" : "common.desactive");

  // Grisage moteurs + retraduction des messages d'indisponibilité
  _applyStockfishAvailability();
  _applyMaiaAvailability();
  _applyRodentAvailability();

  // Options Maia (format "Maia NNNN — label")
  const maiaSel = document.getElementById("cfg-maia-elo");
  if (maiaSel) {
    const maiaKeys = {"1100":"rodent.grand_debutant","1200":"rodent.debutant","1300":"rodent.debutant_plus",
                      "1400":"rodent.inter_bas","1500":"rodent.inter","1600":"elo.intermediaire_plus",
                      "1700":"elo.avance","1800":"elo.avance_plus","1900":"elo.expert"};
    Array.from(maiaSel.options).forEach(opt => {
      if (maiaKeys[opt.value]) opt.textContent = `Maia ${opt.value} — ${t(maiaKeys[opt.value])}`;
    });
  }

  // Thèmes/phases des problèmes Lichess (issue #388, point 2) — libellés
  // ré-interpolés à chaque changement de langue, comme les options Maia
  // ci-dessus.
  _lichessPuzzleRenderThemeOptions();
  _lichessPuzzleRenderPhaseOptions();
  // Libellé du bouton de lancement, dépendant de la taille de séance
  // réglée (issue #390, point 8) — même mécanisme : réinterpolé à chaque
  // changement de langue plutôt que par data-i18n statique (le libellé
  // "data-i18n" seul écraserait sinon la bonne forme au prochain
  // changement de langue sans retenir la taille réglée).
  _lichessPuzzleUpdateStartButtonLabel();
  _lichessPuzzleUpdateNextButtonLabel();

  // Titre bouton flip
  const flipBtn = document.getElementById("btn-flip");
  if (flipBtn) flipBtn.title = t(_boardFlipped ? "game.flip_blancs" : "game.flip_noirs");

  // Label ELO Stockfish courant
  const eloVal = parseInt(document.getElementById("cfg-elo")?.value || "1500");
  if (!isNaN(eloVal)) _updateEloLabel(eloVal);

  // Label Rodent courant
  const rodentVal = parseInt(document.getElementById("cfg-rodent-elo")?.value || "800");
  if (!isNaN(rodentVal)) _updateRodentLabel(rodentVal);

  // Titre panel-playing (évite le conflit data-i18n / JS)
  if (_panelPlayingTitleKey) {
    const titleEl = document.getElementById("panel-playing-title");
    if (titleEl) titleEl.textContent = t(_panelPlayingTitleKey);
  }

  // Statut connexion serveur
  const statusText = document.getElementById("status-text");
  if (statusText) statusText.textContent = t(_socketConnected ? "status.connecte" : "status.deconnecte");

  // Header + pill échiquier + statut HH
  _applyBoardBadge();

  // Options combobox séquence
  const seqSel = document.getElementById("rv-seq-moves");
  if (seqSel) Array.from(seqSel.options).forEach(opt => { opt.textContent = t("common.n_coups", {n: opt.value}); });

  // Combobox enregistrement PGN
  if (_gameFolders) _populateGameFolders();

  // Réafficher l'historique si une partie est en cours
  if (document.getElementById("historique")?.innerHTML) _renderHistory();

  // Re-rendre les éléments dynamiques du labo si l'écran est visible
  const screenLabo = document.getElementById("screen-labo");
  if (screenLabo && screenLabo.style.display !== "none") {
    if (_laboPgnInfoData) {
      const info = document.getElementById("labo-pgn-info");
      if (info) info.textContent = t("labo.pgn_info", _laboPgnInfoData);
    }
    if (_laboPgnMoves.length > 0) _laboRenderPgnHistory();
    const sanEl = document.getElementById("labo-pgn-san");
    if (sanEl && _laboPgnIdx === 0) sanEl.textContent = t("common.position_initiale");
    // Re-rendre labo-turn-info
    if (_lastLaboTurnState) {
      const turnEl = document.getElementById("labo-turn-info");
      if (turnEl) {
        const msg = _lastLaboTurnState.type === "msg"
          ? _i18nMsg(_lastLaboTurnState.data)
          : t(_lastLaboTurnState.key, _lastLaboTurnState.vars);
        turnEl.textContent = msg;
        turnEl.style.color = _lastLaboTurnState.color;
      }
    }
    // Re-rendre labo-last-move (message labo_info)
    if (_lastLaboLastMove) {
      const lastEl = document.getElementById("labo-last-move");
      if (lastEl) {
        lastEl.textContent = _i18nMsg(_lastLaboLastMove.data);
        lastEl.style.color = _lastLaboLastMove.color;
      }
    }
  }

  // Re-rendre les labels retranscription si l'écran est visible
  const screenRetransGame = document.getElementById("screen-retrans-game");
  if (screenRetransGame && screenRetransGame.style.display !== "none") {
    _retransUpdateTurn();
    _retransUpdatePlayerNames();
  }

  // Re-rendre la liste exercices si l'écran est visible
  const screenEx = document.getElementById("screen-exercices");
  if (screenEx && screenEx.style.display !== "none") {
    if (_exTab === "mes-lignes") {
      exRenderMesLignes(_exMesLignes);
    } else {
      exRenderOuvertures(_exOuvertures);
    }
  }

  // Re-rendre le tour en cours (évite que "White"/"Black" reste figé après changement de langue)
  if (_lastTurnInfo) {
    const turnInfo = document.getElementById("turn-info");
    if (turnInfo) {
      const colorLabel = t(_lastTurnInfo.color === 'white' ? "config.blancs" : "config.noirs");
      if (_lastTurnInfo.type === "move") {
        turnInfo.textContent = t("game.a_joue", {player: _lastTurnInfo.player, color: colorLabel, san: _lastTurnInfo.san});
        turnInfo.className = _lastTurnInfo.color;
      } else if (_lastTurnInfo.type === "echec") {
        turnInfo.textContent = t("game.echec", {player: _lastTurnInfo.player, color: colorLabel});
        turnInfo.className = "warning";
      } else {
        turnInfo.textContent = t("game.au_tour", {player: _lastTurnInfo.player, color: colorLabel});
        turnInfo.className = _lastTurnInfo.color;
      }
    }
  }

  // Re-rendre le titre et l'invite d'import PGN quand l'écran analyse est vide
  if (_analyseEmpty) {
    const titre = document.getElementById("gameover-title");
    const info  = document.getElementById("rv-game-info");
    if (titre) titre.textContent = t("analyse.titre");
    if (info)  info.textContent  = t("analyse.importer_pgn");
  }

  // Titre bouton flip du laboratoire (#400) — même logique que btn-flip ci-dessus.
  _laboUpdateFlipBtnTitle();

  // Infobulle des cases "Mode virtuel" verrouillées (#400)
  document.querySelectorAll(".menu-card-chk").forEach(chk => {
    if (chk.disabled) chk.title = t("menu.mode_virtuel_verrouille");
  });

  // Mention d'adéquation à la cadence (issue #413) — même motif que les
  // libellés ci-dessus : retraduite à chaque changement de langue, jamais
  // un data-i18n statique (texte dépendant du verdict courant).
  _lichessUpdateCadenceMention();
}

// Garantit que _refreshDynamicLabels et le sélecteur s'exécutent après le chargement initial
// de la locale. i18n.js est dans <head> et démarre le fetch avant que le <body> soit parsé,
// donc _updateSelector('en') dans load() trouve parfois lang-selector=null → sélecteur reste à FR.
// Ce .then() s'exécute une fois DOM complet + locale chargée, et resynchronise le sélecteur.
if (window.i18nReady) window.i18nReady.then(() => {
  const _langSel = document.getElementById('lang-selector');
  if (_langSel) _langSel.value = i18n.locale();
  i18n.applyToDOM();
  _refreshDynamicLabels();
});

// Résout un message venant du backend : si message_key présent, on traduit ;
// sinon on utilise le champ texte brut (fallback rétro-compatible).
function _i18nMsg(data, field = "message", keyField = "message_key") {
  if (data[keyField]) {
    const vars = {...(data.vars || {})};
    if (vars.color_key) vars.color = t(vars.color_key);
    if (vars.piece_key) vars.piece = t(vars.piece_key);
    return t(data[keyField], vars);
  }
  const val = data[field];
  return (typeof val === "string" && val && val !== "[object Object]") ? val : "";
}

function afficherToast(message, type, persistent) {
  const toast = document.getElementById("toast");
  if (!toast) return;
  clearTimeout(toast._timer);
  toast._timer = null;
  toast.className = "toast toast-" + (type || "info") + " show" + (persistent ? " toast-persistent" : "");
  if (persistent) {
    // Message persistant (issue #329, point 2) : reste affiché jusqu'à ce
    // que l'utilisateur le ferme — jamais seulement quelques secondes pour
    // un refus Lichess qu'il faut avoir le temps de lire avant de
    // réessayer manuellement (aucune relance automatique de la recherche).
    toast.textContent = "";
    const span = document.createElement("span");
    span.textContent = message;
    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "toast-close";
    closeBtn.textContent = "×";
    closeBtn.setAttribute("aria-label", t("common.fermer"));
    closeBtn.onclick = () => toast.classList.remove("show");
    toast.appendChild(span);
    toast.appendChild(closeBtn);
  } else {
    toast.textContent = message;
    toast._timer = setTimeout(() => { toast.classList.remove("show"); }, 4000);
  }
}

// Issue #347, partie 2, point 1 : durée des toasts du MODE LICHESS
// seulement (Alain alterne échiquier physique et écran, et ne lisait
// jusqu'ici qu'une partie du message avant qu'il ne disparaisse) — durée
// minimale nettement plus longue que les 4000 ms fixes d'afficherToast()
// ci-dessus, et proportionnelle à la longueur du texte pour les messages
// plus longs. Les autres modes gardent leur durée fixe INCHANGÉE (seul le
// DOM partagé #toast est commun — voir le correctif CSS de largeur
// max/retour à la ligne, nécessaire pour tous les modes et documenté dans
// le rapport de clôture). `persistent` (coup refusé, adversaire parti,
// erreurs, connexion perdue/retrouvée — jamais limité par une durée,
// fermé par l'utilisateur ou remplacé par l'événement suivant) passe
// directement à afficherToast(), qui gère déjà ce mode.
const LICHESS_TOAST_MIN_MS = 7000;
const LICHESS_TOAST_MS_PER_CHAR = 90;
const LICHESS_TOAST_MAX_MS = 15000;

function afficherToastLichess(message, type, persistent) {
  afficherToast(message, type, persistent);
  if (persistent) return;
  const toast = document.getElementById("toast");
  if (!toast) return;
  const duration = Math.min(
    LICHESS_TOAST_MAX_MS,
    Math.max(LICHESS_TOAST_MIN_MS, (message || "").length * LICHESS_TOAST_MS_PER_CHAR),
  );
  clearTimeout(toast._timer);
  toast._timer = setTimeout(() => { toast.classList.remove("show"); }, duration);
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

// Construit l'écran de mise en place (issue #315, point 3) — `flipped`
// (blancs en bas par défaut, comme pour tous les modes qui partagent cet
// écran) ne reconstruit que l'ordre des cases dans le DOM, pas leur
// contenu : renderBoardPosInit() peint toujours par id `pi-{file}-{rank}`,
// indépendamment de l'orientation.
function _buildBoardPosInit(flipped, boardId = "board-pos-init", cellPrefix = "pi") {
  const board = document.getElementById(boardId);
  if (!board) return;
  board.innerHTML = "";
  const rankOrder = flipped ? [0,1,2,3,4,5,6,7] : [7,6,5,4,3,2,1,0];
  const fileOrder = flipped ? [7,6,5,4,3,2,1,0] : [0,1,2,3,4,5,6,7];
  for (const rank of rankOrder) {
    for (const file of fileOrder) {
      const sq = document.createElement("div");
      sq.className = `square ${(rank + file) % 2 === 1 ? 'light' : 'dark'}`;
      sq.id = `${cellPrefix}-${file}-${rank}`;
      board.appendChild(sq);
    }
  }
}

// Étiquettes a-h / 1-8 en marge — même mécanisme que buildBoard()/
// exBuildBoard()/laboBuildBoard() (coord-rank/coord-file) : réutilisé ici
// pour les échiquiers du mode problèmes Lichess (issue #363, partie 1).
function _setCoordLabels(rankEl, fileEl, flipped) {
  if (rankEl) {
    rankEl.innerHTML = "";
    const ranks = flipped ? [0,1,2,3,4,5,6,7] : [7,6,5,4,3,2,1,0];
    ranks.forEach(r => { const s = document.createElement("span"); s.textContent = r + 1; rankEl.appendChild(s); });
  }
  if (fileEl) {
    fileEl.innerHTML = "";
    const files = flipped ? "hgfedcba".split("") : "abcdefgh".split("");
    files.forEach(f => { const s = document.createElement("span"); s.textContent = f; fileEl.appendChild(s); });
  }
}

function renderBoardPosInit(fen, cellPrefix = "pi", expectedFen) {
  const INITIAL_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR";
  const grid        = fenToBoard(fen);
  const gridInit    = fenToBoard(expectedFen || INITIAL_FEN);
  // Avec expectedFen (problème Lichess, cible arbitraire — issue #362) :
  // dessine la cible, jamais la lecture physique courante (sinon l'écran
  // montre ce que l'utilisateur a déjà posé au lieu de ce qu'il doit poser).
  // Sans expectedFen (les 3 autres appelants, cible toujours = position de
  // départ standard) : comportement inchangé, on dessine `fen`.
  const gridToDraw = expectedFen ? gridInit : grid;
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const id  = `${file}-${rank}`;
      const sq  = document.getElementById(`${cellPrefix}-${id}`);
      if (!sq) continue;
      const piece = gridToDraw[id];
      sq.innerHTML = piece ? (PIECES[piece] || esc(piece)) : "";
      const isLight = (rank + file) % 2 === 1;
      // Case incorrecte = lecture physique différente de la cible
      const correct = (grid[id] || "") === (gridInit[id] || "");
      if (!correct) {
        sq.className = `square ${isLight ? 'light' : 'dark'} pos-init-error`;
      } else {
        sq.className = `square ${isLight ? 'light' : 'dark'}`;
      }
    }
  }
}
// ── FEEDBACK — qualité des coups et séquence punitive ─────


const LABEL_KEYS = {
  bon:         "feedback.label.bon",
  imprecision: "feedback.label.imprecision",
  erreur:      "feedback.label.erreur",
  blunder:     "feedback.label.blunder",
};

// Séquence punitive stockée lors du feedback
let _punishmentLine = [];
let _fenAvantCoup   = null;

function showFeedback(data) {
  const card   = document.getElementById("feedback-card");
  const box    = document.getElementById("feedback-box");
  const label  = document.getElementById("feedback-label");
  const detail = document.getElementById("feedback-detail");

  if (data.pause_mode === "bloquant") {
    card.style.display = "block";
    box.style.display  = "block";
    box.className      = data.qualite;
    label.textContent  = LABEL_KEYS[data.qualite] ? t(LABEL_KEYS[data.qualite]) : data.qualite;
    detail.textContent = t("game.delta_cp", {san: data.san, delta: data.delta_cp});
    document.getElementById("btn-best").disabled      = !data.best_move_uci;
    document.getElementById("btn-continuer").disabled = false;
    // Bouton séquence — actif si une ligne punitive est disponible
    const btnSeq = document.getElementById("btn-sequence");
    if (btnSeq) {
      _punishmentLine = data.punishment_line || [];
      _fenAvantCoup   = data.fen_avant_coup  || null;
      btnSeq.disabled = _punishmentLine.length === 0;
    }
    // Cacher Actions pendant la pause pédagogique
    const cardActions = document.getElementById("card-actions");
    if (cardActions) cardActions.style.display = "none";
  }

  if (data.best_move_uci) {
    bestMove = data.best_move_uci;
    // Activer le bouton meilleur coup dans le panel pause aussi
    const btnPM = document.getElementById("btn-pause-meilleur");
    if (btnPM) { btnPM.disabled = false; btnPM.style.opacity = "1"; }
  }

  if (_pendingMove) {
    _pendingMove.qualite = data.qualite;
    _pendingMove = null;
  }

  if (lastMove && data.pause_mode === "bloquant") {
    const [lFrom, lTo] = uciToCoords(lastMove);
    const [, to]       = uciToCoords(lastMove);
    renderBoard(currentFen, lFrom, lTo, null, null, to, data.qualite);
  }
}

function hideFeedback() {
  document.getElementById("feedback-card").style.display = "none";
  document.getElementById("feedback-box").style.display  = "none";
  document.getElementById("btn-best").disabled      = true;
  document.getElementById("btn-continuer").disabled = true;
  const btnSeq = document.getElementById("btn-sequence");
  if (btnSeq) btnSeq.disabled = true;
  const btnPM = document.getElementById("btn-pause-meilleur");
  if (btnPM) { btnPM.disabled = true; btnPM.style.opacity = "0.4"; }
  // Remettre card-actions visible
  const cardActions = document.getElementById("card-actions");
  if (cardActions) cardActions.style.display = "flex";
}



function jouerSequencePunitive() {
  if (!_punishmentLine || _punishmentLine.length === 0 || !_fenAvantCoup) return;

  const btnSeq = document.getElementById("btn-sequence");
  if (btnSeq) btnSeq.disabled = true;

  const fens = [currentFen];
  try {
    // Partir du FEN avant le coup humain pour avoir le bon contexte (tour, droits de roque, etc.)
    // _fenAvantCoup est le FEN complet Stockfish envoyé par le serveur
    const game = new Chess(_fenAvantCoup);
    // Rejouer d'abord le coup humain (lastMove)
    if (lastMove) {
      game.move({ from: lastMove.slice(0,2), to: lastMove.slice(2,4),
                  promotion: lastMove.length === 5 ? lastMove[4] : undefined });
    }
    // Puis appliquer la séquence punitive
    for (const uci of _punishmentLine) {
      const from = uci.slice(0, 2);
      const to   = uci.slice(2, 4);
      const promo = uci.length === 5 ? uci[4] : undefined;
      const ok = game.move({ from, to, promotion: promo });
      if (!ok) break;
      fens.push(game.fen().split(" ")[0]);
    }
  } catch(e) {
    console.error("jouerSequencePunitive erreur:", e);
    if (btnSeq) btnSeq.disabled = false;
    return;
  }

  // Animer les positions une par une
  let idx = 0;
  function step() {
    if (idx >= fens.length) {
      // Revenir à la position courante après 1.5s
      setTimeout(() => {
        renderBoard(currentFen, null, null, null, null, null, null);
        if (btnSeq) btnSeq.disabled = false;
      }, 1500);
      return;
    }
    const fen = fens[idx];
    const prevFen = idx > 0 ? fens[idx-1] : null;
    // Calculer from/to depuis le coup UCI si possible
    let from = null, to = null;
    if (idx > 0 && idx - 1 < _punishmentLine.length) {
      const uci = _punishmentLine[idx - 1];
      [from, to] = [uci.slice(0, 2), uci.slice(2, 4)];
    }
    renderBoard(fen, from, to, null, null, to, null);
    idx++;
    setTimeout(step, 1000);
  }
  step();
}

// ── Historique ────────────────────────────────────────────────────────────

function addToHistory(san, qualite, color) {
  _histMoves.push({ san, qualite, color: color || "white" });
  _renderHistory();
}

function qualiteColor(qualite) {
  switch(qualite) {
    case "imprecision": return "#cc7700";
    case "erreur":      return "#cc2200";
    case "blunder":     return "#7b00b0";
    default:            return "#1a2a3a";
  }
}
function qualiteSymbole(qualite) {
  switch(qualite) {
    case "imprecision": return "?!";
    case "erreur":      return "?";
    case "blunder":     return "??";
    default:            return "";
  }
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
function _renderHistory() {
  const hist = document.getElementById("historique");
  if (!hist) return;
  const sym = { bon: "✓", imprecision: "?!", erreur: "?", blunder: "??" };
  // null = pas d'analyse (HH) → pas de symbole

  // Séparer les coups par couleur (utilise m.color, pas l'index)
  const whites = reviewMoves.filter(m => m.color === "white");
  const blacks = reviewMoves.filter(m => m.color === "black");
  const total  = Math.max(whites.length, blacks.length);

  let html = '<table style="width:100%;border-collapse:collapse;font-size:0.85rem;">';
  html += '<tr><th style="color:#3a5a7a;width:24px;text-align:right;padding-right:6px"></th>';
  html += `<th style="color:#1a2a3a;font-weight:600;text-align:left;padding:2px 4px">${t("config.blancs")}</th>`;
  html += `<th style="color:#1a2a3a;font-weight:600;text-align:left;padding:2px 4px">${t("config.noirs")}</th></tr>`;

  for (let i = 0; i < total; i++) {
    const w = whites[i];
    const b = blacks[i];
    html += `<tr><td style="color:#3a5a7a;text-align:right;padding-right:6px;font-size:0.75rem">${i+1}.</td>`;
    const wq = w?.qualite || "bon";
    const bq = b?.qualite || "bon";
    const wsym = w?.qualite ? (sym[wq] || "") : "";
    const bsym = b?.qualite ? (sym[bq] || "") : "";
    html += w ? `<td><span class="move-chip ${esc(wq)}">${esc(w.san)}${wsym}</span></td>` : `<td></td>`;
    html += b ? `<td><span class="move-chip ${esc(bq)}">${esc(b.san)}${bsym}</span></td>` : `<td></td>`;
    html += `</tr>`;
  }
  html += '</table>';
  hist.innerHTML = html;
  hist.scrollTop = hist.scrollHeight;
}

// ── Modal de confirmation ─────────────────────────────────────────────────

function ouvrirModalAbandonner() {
  const std  = document.getElementById("modal-btns-standard");
  const coul = document.getElementById("modal-btns-couleur");
  if (_gameMode === "lichess") {
    document.getElementById("modal-title").textContent = t("modal.abandonner_titre");
    const btn = document.getElementById("modal-confirm");
    btn.textContent = t("modal.confirmer_abandon");
    btn.className   = "btn btn-warning";
    btn.onclick = () => { fermerModal(); sendAction({ type: "lichess_resign" }); };
    if (std)  std.style.display  = "flex";
    if (coul) coul.style.display = "none";
    document.getElementById("modal-overlay").classList.add("open");
    return;
  }
  if (_gameMode === "humain") {
    document.getElementById("modal-title").textContent = t("modal.qui_abandonne");
    // Mettre les vrais noms sur les boutons — issue #348 : lus selon
    // l'orientation réelle de l'échiquier (_boardFlipped), via la fonction
    // déjà factorisée par #345, pas en supposant Blanc toujours en bas.
    const btnBlanc = document.getElementById("modal-btn-blanc");
    const btnNoir  = document.getElementById("modal-btn-noir");
    const { white: nomBlancRaw, black: nomNoirRaw } = _reviewWhiteBlackFromTopBottom();
    const nomBlanc = nomBlancRaw || t("config.blancs");
    const nomNoir  = nomNoirRaw  || t("config.noirs");
    if (btnBlanc) { btnBlanc.textContent = t("modal.abandonner_nom", {nom: nomBlanc}); }
    if (btnNoir)  { btnNoir.textContent  = t("modal.abandonner_nom", {nom: nomNoir}); }
    if (std)  std.style.display  = "none";
    if (coul) coul.style.display = "flex";
  } else {
    document.getElementById("modal-title").textContent = t("modal.abandonner_titre");
    const btn = document.getElementById("modal-confirm");
    btn.textContent = t("modal.confirmer_abandon");
    btn.className   = "btn btn-warning";
    btn.onclick = () => { fermerModal(); sendAction({ type: "abandonner" }); };
    if (std)  std.style.display  = "flex";
    if (coul) coul.style.display = "none";
  }
  document.getElementById("modal-overlay").classList.add("open");
}

function ouvrirModalNulle() {
  const std  = document.getElementById("modal-btns-standard");
  const coul = document.getElementById("modal-btns-couleur");
  if (std)  std.style.display  = "flex";
  if (coul) coul.style.display = "none";
  const btn = document.getElementById("modal-confirm");
  if (_gameMode === "lichess") {
    document.getElementById("modal-title").textContent = t("lichess.proposer_nulle_titre");
    btn.textContent = t("modal.proposer_nulle");
    btn.className   = "btn";
    btn.onclick = () => { fermerModal(); sendAction({ type: "lichess_propose_draw" }); };
    document.getElementById("modal-overlay").classList.add("open");
    return;
  }
  if (_gameMode === "humain") {
    document.getElementById("modal-title").textContent = t("modal.nulle_hh_titre");
    btn.textContent = t("modal.confirmer_nulle");
    btn.className   = "btn btn-reprendre";
    btn.onclick = () => { fermerModal(); sendAction({ type: "nulle_hh" }); };
  } else {
    // Issue #350 : lu selon l'orientation réelle de l'échiquier
    // (_boardFlipped), via la même fonction que #345/#348, plutôt que de
    // supposer "Blanc en bas" pour retrouver le nom de l'adversaire.
    const isWhite = currentPlayerColor === "white";
    const { white, black } = _reviewWhiteBlackFromTopBottom();
    const opponent = (isWhite ? black : white) || t("config.moteur");
    document.getElementById("modal-title").textContent = t("modal.nulle_stockfish_titre", {opponent});
    btn.textContent = t("modal.proposer_nulle");
    btn.className   = "btn";
    btn.onclick = () => { fermerModal(); sendAction({ type: "nulle" }); };
  }
  document.getElementById("modal-overlay").classList.add("open");
}

function ouvrirModalBackMenu() {
  const msg = _gameMode === "humain"
    ? t("modal.quitter_hh")
    : t("modal.quitter_moteur");
  ouvrirModal("back_menu", msg, t("modal.quitter_btn"), "");
}

function ouvrirModal(actionType, titre, labelConfirm, btnClass) {
  document.getElementById("modal-title").textContent = titre;
  const btn = document.getElementById("modal-confirm");
  btn.textContent = labelConfirm;
  btn.className = "btn " + (btnClass || "btn-reprendre");
  btn.onclick = () => {
    fermerModal();
    sendAction({ type: actionType });
    if (actionType === "quit") {
      document.body.innerHTML = `
        <div style="display:flex;flex-direction:column;align-items:center;justify-content:center;
                    height:100vh;background:#1a2a3a;color:#c8d8e8;font-family:sans-serif;gap:1rem;">
          <div style="font-size:2rem;">✕</div>
          <div style="font-size:1.2rem;font-weight:bold;">${t("modal.ferme_titre")}</div>
          <div style="font-size:0.9rem;color:#7a9ab8;">${t("modal.ferme_sous")}</div>
        </div>`;
      setTimeout(() => window.close(), 600);
    }
  };
  // Toujours afficher les boutons standard (pas les boutons couleur)
  const std  = document.getElementById("modal-btns-standard");
  const coul = document.getElementById("modal-btns-couleur");
  if (std)  std.style.display  = "flex";
  if (coul) coul.style.display = "none";
  document.getElementById("modal-overlay").classList.add("open");
}

function fermerModal() {
  document.getElementById("modal-overlay").classList.remove("open");
  const sub = document.getElementById("modal-subtitle");
  if (sub) sub.textContent = "";
  const cancel = document.getElementById("modal-cancel");
  if (cancel) cancel.style.display = "";
  const inputRow = document.getElementById("modal-input-row");
  if (inputRow) inputRow.style.display = "none";
  const input = document.getElementById("modal-input");
  if (input) input.value = "";
}

// ── Aide contextuelle « classeur » ──────────────────────────────────────────
// Modal purement informatif (titre + texte + un seul bouton « Fermer »).
// Réutilise le modal standard mais sans actionType ni bouton de confirmation.
function ouvrirAidePanier() {
  document.getElementById("modal-title").textContent = t("aide.panier.titre");
  const sub = document.getElementById("modal-subtitle");
  if (sub) {
    // Wrapper local : neutralise word-break/text-align du modal-subtitle
    // sans laisser fuiter de style vers les autres usages du modal.
    sub.innerHTML =
      '<div style="text-align:left; word-break:normal; line-height:1.5;">'
      + t("aide.panier.contenu") + '</div>';
  }
  const btn = document.getElementById("modal-confirm");
  btn.textContent = t("aide.panier.fermer");
  btn.className = "btn btn-reprendre";
  btn.onclick = () => fermerModal();
  const std  = document.getElementById("modal-btns-standard");
  const coul = document.getElementById("modal-btns-couleur");
  if (std)  std.style.display  = "flex";
  if (coul) coul.style.display = "none";
  // Variante informative : un seul bouton → masquer « Annuler ».
  const cancel = document.getElementById("modal-cancel");
  if (cancel) cancel.style.display = "none";
  document.getElementById("modal-overlay").classList.add("open");
}

// ── Actions ───────────────────────────────────────────────────────────────

function sendAction(data) {
  socket.emit("action", data);

  if (data.type === "meilleur" && bestMove) {
    const [bFrom, bTo] = uciToCoords(bestMove);
    const [lFrom, lTo] = uciToCoords(lastMove);
    renderBoard(currentFen, lFrom, lTo, bFrom, bTo, null, null);
    document.getElementById("btn-best").disabled = true;
  } else if (data.type === "continuer") {
    hideFeedback();
  } else if (data.type === "reprendre") {
    // L'historique est géré par undo_move du serveur — ne rien toucher ici
    _pendingMove = null;
    hideFeedback();
  }
}

// ── Material ──────────────────────────────────────────────────────────────

function updateMaterial(fen) {
  const vals  = { P:1,N:3,B:3,R:5,Q:9, p:1,n:3,b:3,r:5,q:9 };
  const initW = { P:8,N:2,B:2,R:2,Q:1 };
  const initB = { p:8,n:2,b:2,r:2,q:1 };
  const symW  = { P:'wP',N:'wN',B:'wB',R:'wR',Q:'wQ' };
  const symB  = { p:'bP',n:'bN',b:'bB',r:'bR',q:'bQ' };

  const present = {};
  for (const ch of fen.split(' ')[0])
    if (ch in vals) present[ch] = (present[ch] || 0) + 1;

  let scoreW = 0, scoreB = 0;
  for (const [p, n] of Object.entries(present))
    p === p.toUpperCase() ? scoreW += vals[p] * n : scoreB += vals[p] * n;
  const diff = scoreW - scoreB;

  let topHtml = '', botHtml = '';
  for (const [p, init] of Object.entries(initW)) {
    const cap = init - (present[p] || 0);
    const img = `<img src="/static/pieces/${symW[p]}.svg" style="width:18px;height:18px;">`;
    for (let i = 0; i < cap; i++) topHtml += img;
  }
  if (diff < 0) topHtml += `<span class="mat-score">+${Math.abs(diff)}</span>`;

  for (const [p, init] of Object.entries(initB)) {
    const cap = init - (present[p] || 0);
    const img = `<img src="/static/pieces/${symB[p]}.svg" style="width:18px;height:18px;">`;
    for (let i = 0; i < cap; i++) botHtml += img;
  }
  if (diff > 0) botHtml += `<span class="mat-score">+${diff}</span>`;

  if (_boardFlipped) {
    document.getElementById('material-top').innerHTML    = botHtml || '&nbsp;';
    document.getElementById('material-bottom').innerHTML = topHtml || '&nbsp;';
  } else {
    document.getElementById('material-top').innerHTML    = topHtml || '&nbsp;';
    document.getElementById('material-bottom').innerHTML = botHtml || '&nbsp;';
  }
}

// Issue #345 : le nom affiché de chaque côté de l'échiquier (écran
// d'analyse) doit toujours suivre l'orientation réelle — le joueur dont les
// pièces sont en bas est affiché en bas. Non flipped (par défaut, Blancs en
// bas) : haut=Noir, bas=Blanc. Flipped (Noirs en bas) : haut=Blanc, bas=Noir.
// `_reviewSetTopBottomNames()` écrit les deux cases depuis Blancs/Noirs
// connus (ex. en-têtes PGN) ; `_reviewWhiteBlackFromTopBottom()` fait
// l'inverse (lit les deux cases pour reconstruire Blancs/Noirs, utilisé pour
// écrire les en-têtes PGN téléchargés/sauvegardés/mis au classeur).
function _reviewSetTopBottomNames(white, black) {
  document.getElementById("player-top-name").textContent    = _boardFlipped ? white : black;
  document.getElementById("player-bottom-name").textContent = _boardFlipped ? black : white;
}

function _reviewWhiteBlackFromTopBottom() {
  const top    = document.getElementById("player-top-name")?.textContent    || "";
  const bottom = document.getElementById("player-bottom-name")?.textContent || "";
  return _boardFlipped ? { white: top, black: bottom } : { white: bottom, black: top };
}

// ── Review ────────────────────────────────────────────────────────────────
let reviewFens   = [];
let reviewMoves  = [];
let reviewIdx    = 0;
let _isAnalysed  = false;   // true après analyse_terminee
let _autoPlayTimer = null;  // setInterval handle
let _gameSource  = "externe"; // "niclink" ou "externe"
// Issue #421, point 4 (étendu mode pédagogique par #424) : en-têtes PGN
// d'origine (Event/Site/Date/TimeControl/WhiteElo/BlackElo), connus
// seulement si transmis par le serveur (payload "app_state"/"game_over",
// partie Lichess ou pédagogique — voir `pgn_headers`) ou extraits d'un PGN
// chargé (parsePgn) — jamais inventés, {} sinon. Transmis tels quels au
// serveur par telechargerPgn() (`pgn_manager.build_review_pgn()`) en plus
// de White/Black/Result (eux toujours recalculés selon l'orientation
// réelle de l'échiquier, voir _reviewWhiteBlackFromTopBottom) ; ignorés
// par sauvegarderNicLink() (format simple inchangé, voir CHANGELOG-424.md).
let _reviewPgnHeaders = {};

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

function reviewGoTo(index) {
  const panelPause = document.getElementById("panel-pause");
  if (panelPause && panelPause.style.display !== "none") {
    if (index >= 0 && index < _pauseReviewFens.length) {
      _pauseReviewIdx = index;
      _renderPauseReview();
    }
    return;
  }
  if (index >= 0 && index < reviewFens.length) {
    reviewIdx = index;
    renderReview();
  }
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

// ── CONFIG HUMAIN VS HUMAIN ───────────────────────────────

let _hhColor  = "white";
let _gameMode = "pedagogique";  // "pedagogique" ou "humain"

function selectColorHH(c) {
  _hhColor = c;
  document.getElementById("cfg-hh-white") ?.classList.toggle("selected", c === "white");
  document.getElementById("cfg-hh-black") ?.classList.toggle("selected", c === "black");
  document.getElementById("cfg-hh-random")?.classList.toggle("selected", c === "random");
  const lblWhite = document.getElementById("label-white-name");
  const lblBlack = document.getElementById("label-black-name");
  if (c === "random") {
    if (lblWhite) lblWhite.textContent = t("config.joueur1");
    if (lblBlack) lblBlack.textContent = t("config.joueur2");
  } else {
    if (lblWhite) lblWhite.textContent = t("config.joueur_blancs");
    if (lblBlack) lblBlack.textContent = t("config.joueur_noirs");
  }
}

function startGameHH() {
  const white = document.getElementById("cfg-white-name")?.value.trim() || "Anonyme1";
  const black = document.getElementById("cfg-black-name")?.value.trim() || "Anonyme2";
  const type  = document.getElementById("cfg-hh-type")?.value || "Serious";
  _basketSource = "HH";
  sendAction({ type: "start_humain", white, black, color: _hhColor, game_type: type });
}

// ── CONFIG LICHESS (issue #309 ; choix IA/humain issue #327) ──────────────

let _lichessColor = "random";
// Issue #344, point 1 : « Contre un humain » présélectionné à l'ouverture
// de l'écran (décision d'Alain) — réaffirmé explicitement à chaque entrée
// sur l'écran, voir le bloc `data.state === "config_lichess"` plus bas.
let _lichessOpponentType = "human";
// Case « Partie classée », cochée par défaut, sans objet contre l'IA
// (toujours amicale côté Lichess) — rétablie à "cochée" chaque fois qu'on
// revient sur « Contre un humain » (voir selectOpponentTypeLichess).
let _lichessRated = true;

function selectColorLichess(c) {
  _lichessColor = c;
  document.getElementById("cfg-lichess-white") ?.classList.toggle("selected", c === "white");
  document.getElementById("cfg-lichess-black") ?.classList.toggle("selected", c === "black");
  document.getElementById("cfg-lichess-random")?.classList.toggle("selected", c === "random");
}

// Issue #327, point 1 : bascule IA/humain sur l'écran de configuration —
// masque le niveau d'IA (sans objet contre un humain). Issue #344, point 1 :
// la case « Partie classée » n'a de sens que contre un humain — masquée et
// désactivée contre l'IA (toujours envoyée comme amicale, voir
// startGameLichess), rétablie cochée chaque fois qu'on revient sur
// « Contre un humain ».
function selectOpponentTypeLichess(type) {
  _lichessOpponentType = type === "human" ? "human" : "ai";
  document.getElementById("cfg-lichess-opponent-ai")?.classList.toggle("selected", _lichessOpponentType === "ai");
  document.getElementById("cfg-lichess-opponent-human")?.classList.toggle("selected", _lichessOpponentType === "human");
  const niveauCard = document.getElementById("cfg-lichess-niveau-card");
  if (niveauCard) niveauCard.style.display = _lichessOpponentType === "human" ? "none" : "";
  const aiNote = document.getElementById("cfg-lichess-opponent-ai-note");
  if (aiNote) aiNote.style.display = _lichessOpponentType === "ai" ? "" : "none";
  const ratedRow = document.getElementById("cfg-lichess-rated-row");
  const ratedCheckbox = document.getElementById("cfg-lichess-rated");
  if (_lichessOpponentType === "human") {
    if (ratedRow) ratedRow.style.display = "";
    // Combine ici avec _lichessNetworkAvailable (plutôt que via l'attribut
    // générique `data-needs-network`, retiré de #cfg-lichess-rated en HTML) :
    // une réponse réseau tardive (_applyLichessNetworkState(), issue #375)
    // ne doit jamais réactiver la case alors que « Contre l'IA » est
    // sélectionné — même raison que le calcul déjà combiné de
    // _applyLichessPuzzleBoardState() pour btn-start-lichess-puzzle.
    if (ratedCheckbox) { ratedCheckbox.disabled = !_lichessNetworkAvailable; ratedCheckbox.checked = true; }
    _lichessRated = true;
  } else {
    if (ratedRow) ratedRow.style.display = "none";
    if (ratedCheckbox) ratedCheckbox.disabled = true;
  }
}

function lichessToggleRated(checked) {
  _lichessRated = !!checked;
}

function lichessClampLevel() {
  const el = document.getElementById("cfg-lichess-level");
  if (!el) return;
  let v = parseInt(el.value, 10);
  if (isNaN(v)) v = 1;
  el.value = Math.min(8, Math.max(1, v));
}

function lichessAdjustLevel(delta) {
  const el = document.getElementById("cfg-lichess-level");
  if (!el) return;
  el.value = Math.min(8, Math.max(1, (parseInt(el.value, 10) || 1) + delta));
}

function startGameLichess() {
  const level   = parseInt(document.getElementById("cfg-lichess-level")?.value, 10) || 1;
  const cadence = document.getElementById("cfg-lichess-cadence")?.value || "15+10";
  _basketSource = "Lichess";
  _gameMode = "lichess";
  sendAction({
    type: "start_lichess", level, cadence, color: _lichessColor,
    opponent_type: _lichessOpponentType,
    // Issue #344, point 1 : sans objet contre l'IA — toujours amicale,
    // quel que soit l'état mémorisé de la case (masquée dans ce cas).
    rated: _lichessOpponentType === "human" ? _lichessRated : false,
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

// Construit (ou reconstruit, ex. à l'arrivée tardive du tableau de bord)
// la liste déroulante des thèmes — TOUJOURS les 70 thèmes fixes, qu'ils
// aient été joués ou non (issue #388, point 2), triés par
// _lichessPuzzleSortThemeKeys ci-dessus (issue #389). Toute valeur venue de
// Lichess (performance, nombre de parties) est insérée via les variables
// d'interpolation de t() dans un textContent — jamais en HTML (règle de
// sécurité AlChess).
//
// Issue #393, point 1 : établi par l'étude #391 — le tableau de bord
// INDISPONIBLE (jeton absent, réseau coupé, droit manquant,
// `_lichessPuzzleDashboard` encore `null` avant sa première arrivée) et le
// tableau de bord disponible mais vraiment VIDE (thème jamais joué sur la
// période) sont deux situations différentes, jamais confondues : seul le
// second cas affiche "jamais joué" par thème. Le premier affiche une
// mention neutre UNIQUE en tête de la liste (jamais répétée sur chaque
// thème) et chaque option reste un simple libellé, sans annotation ni
// statistique inventée.
function _lichessPuzzleRenderThemeOptions() {
  const sel = document.getElementById("cfg-lichess-puzzle-theme");
  if (!sel) return;
  const available = !!(_lichessPuzzleDashboard && _lichessPuzzleDashboard.available === true);
  const hint = document.getElementById("cfg-lichess-puzzle-stats-indisponibles");
  if (hint) hint.classList.toggle("hidden", available);
  sel.textContent = "";
  const themes = available ? (_lichessPuzzleDashboard.themes || {}) : {};
  const labelFn = (key) => t(`lichess.puzzle_theme.${key}`);
  const orderedKeys = _lichessPuzzleSortThemeKeys(LICHESS_PUZZLE_THEME_KEYS, themes, labelFn);
  orderedKeys.forEach((key) => {
    const label = labelFn(key);
    const stats = themes[key];
    let text;
    if (!available) {
      text = label;
    } else if (stats && typeof stats.nb === "number" && stats.nb >= LICHESS_PUZZLE_THEME_MIN_PLAYS) {
      text = t("lichess.puzzle.stat_normal", { label, performance: stats.performance, count: stats.nb });
    } else if (stats && typeof stats.nb === "number" && stats.nb > 0) {
      text = t("lichess.puzzle.stat_peu_joue", { label, count: stats.nb });
    } else {
      text = t("lichess.puzzle.stat_jamais_joue", { label });
    }
    const opt = document.createElement("option");
    opt.value = key;
    opt.textContent = text;
    sel.appendChild(opt);
  });
  _lichessPuzzleApplyThemeSelection();
}

// Valeur sélectionnée dans la liste des thèmes : le réglage mémorisé s'il
// existe, sinon le thème par défaut calculé par le serveur (point faible,
// voir puzzle_themes.compute_default_theme) dès qu'il est connu — jamais ce
// thème par défaut si l'utilisateur a entre-temps modifié lui-même la liste
// (_lichessPuzzleThemeTouchedByUser), même par une réponse de tableau de
// bord arrivée en retard. Issue #389 : appelée après CHAQUE reconstruction
// complète des <option> (tri inclus) — `sel.textContent = ""` détruit
// l'option précédemment sélectionnée, ce qui réinitialiserait silencieusement
// `sel.value` sur le premier <option> du nouvel ordre si cette fonction se
// contentait de ne rien faire une fois "touché par l'utilisateur" ; elle
// réapplique donc toujours `_lichessPuzzleStoredTheme` (mémorisé par
// lichessSavePuzzleTheme dès le premier choix explicite), jamais le thème
// par défaut calculé dans ce cas.
function _lichessPuzzleApplyThemeSelection() {
  const sel = document.getElementById("cfg-lichess-puzzle-theme");
  if (!sel) return;
  // Issue #393, point 1 : jamais de thème par défaut appliqué si le
  // tableau de bord est indisponible — le serveur n'en calcule déjà
  // jamais dans ce cas (voir check_lichess_puzzle_dashboard), mais cette
  // vérification locale garde ce comportement correct même si `available`
  // devenait faux pour une autre raison future.
  const available = !!(_lichessPuzzleDashboard && _lichessPuzzleDashboard.available === true);
  const defaultTheme = available && _lichessPuzzleDashboard.default_theme;
  const desired = _lichessPuzzleStoredTheme || (_lichessPuzzleThemeTouchedByUser ? "" : defaultTheme) || "";
  if (desired && LICHESS_PUZZLE_THEME_KEYS.includes(desired)) sel.value = desired;
}

function lichessSavePuzzleTheme() {
  const sel = document.getElementById("cfg-lichess-puzzle-theme");
  if (!sel) return;
  _lichessPuzzleThemeTouchedByUser = true;
  _lichessPuzzleStoredTheme = sel.value || "";
  socket.emit("config_save", { lichess_puzzle_theme: _lichessPuzzleStoredTheme });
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
  // placé dans le <select>) : sans ceci, le lanceur (qui relit
  // config.json, jamais le DOM) retomberait sur "mix" pour une première
  // séance en mode "Thème" jamais confirmée par un clic explicite.
  if (_lichessPuzzleSeriesMode === "theme") lichessSavePuzzleTheme();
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

// Repli pour un navigateur sans API presse-papiers (ou refusée, ex. page non
// servie en HTTPS) — zone de texte temporaire hors écran, jamais ajoutée au
// flux visible de la page.
function _copyFenFallback(fen, onOk, onFail) {
  try {
    const ta = document.createElement("textarea");
    ta.value = fen;
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.focus();
    ta.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    if (ok) onOk(); else onFail();
  } catch (e) {
    onFail();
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
  _puzzleDeactivateBoard();  // plus aucun coup à jouer (résolu, raté, ou solution en cours)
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
  // le panneau de résultat est visible (y compris pendant "Voir la
  // solution", qui réémet ce même évènement, voir puzzle_game.py::_show_solution).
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

function _lichessPuzzleRenderSeriesStrip() {
  ["lichess-puzzle-series-strip", "lichess-puzzle-summary-strip"].forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = "";
    _lichessPuzzleBuildPills(_puzzleSeriesResults).forEach((pill) => el.appendChild(pill));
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
function _renderLichessPuzzleSessionSummary(data) {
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
        const angle = entry.theme || "";
        let label;
        if (!angle) {
          label = t("lichess.puzzle.bilan_serie_melange");
        } else {
          const key = LICHESS_PUZZLE_PHASE_KEYS.includes(angle) ? `lichess.puzzle_phase.${angle}` : `lichess.puzzle_theme.${angle}`;
          label = t("lichess.puzzle.bilan_serie", { label: t(key) });
        }
        li.textContent = t("lichess.puzzle.bilan_serie_detail", {
          label, solved: entry.solved || 0, failed: entry.failed || 0,
        });
        breakdownEl.appendChild(li);
      });
    }
  } else {
    if (breakdownEl) { breakdownEl.style.display = "none"; breakdownEl.textContent = ""; }
    if (serieEl) {
      serieEl.style.display = "";
      const angle = data.series_angle || "";
      if (!angle) {
        serieEl.textContent = t("lichess.puzzle.bilan_serie_melange");
      } else {
        const key = LICHESS_PUZZLE_PHASE_KEYS.includes(angle) ? `lichess.puzzle_phase.${angle}` : `lichess.puzzle_theme.${angle}`;
        serieEl.textContent = t("lichess.puzzle.bilan_serie", { label: t(key) });
      }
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

// ── Partie(s) Lichess en cours (issue #323 ; étendu à la liste complète,
//    une seule partie à la fois, par l'issue #325) ─────────────────────────

let _lichessOngoingGames = [];
let _lichessResumeSetupActive = false;

// Vitesse Lichess (speed) → clé i18n de cadence approximative affichée dans
// le bandeau de reprise — /api/account/playing ne renvoie pas la cadence
// exacte (initial+increment), seulement cette catégorie (voir rapport de
// clôture de l'issue #323).
const _LICHESS_SPEED_KEYS = {
  ultraBullet: "lichess.vitesse.ultraBullet", bullet: "lichess.vitesse.bullet",
  blitz: "lichess.vitesse.blitz", rapid: "lichess.vitesse.rapid",
  classical: "lichess.vitesse.classical", correspondence: "lichess.vitesse.correspondence",
};

// Une carte par partie en cours (issue #325, point 3) — jamais innerHTML
// avec le nom de l'adversaire (vient de Lichess, non fiable) : uniquement
// textContent, et data-action/data-game-id pour rester sur le système de
// délégation d'événements existant (issue #220) plutôt qu'un onclick inline.
function _lichessOngoingGameCard(game) {
  const card = document.createElement("div");
  card.className = "lichess-ongoing-game-card";

  const detail = document.createElement("p");
  detail.className = "lichess-resume-detail";
  const colorKey = game.color === "black" ? "config.color.noirs" : "config.color.blancs";
  const speedKey = _LICHESS_SPEED_KEYS[game.speed] || "lichess.vitesse.inconnue";
  const turnKey  = game.is_my_turn ? "lichess.reprise_mon_tour" : "lichess.reprise_tour_adverse";
  // Issue #325, point 7 : un temps restant ≤ 0 pour une partie encore
  // listée comme « en cours » est suspect (Lichess aurait normalement déjà
  // clos une partie réellement à 0) — jamais affiché plutôt qu'un
  // "0 min restantes" trompeur (voir rapport de clôture).
  const seconds = Number.isFinite(game.seconds_left) && game.seconds_left > 0 ? game.seconds_left : null;
  const minutes = seconds !== null ? Math.max(0, Math.round(seconds / 60)) : null;
  const parts = [t(colorKey), t(speedKey), t(turnKey)];
  if (minutes !== null) parts.push(t("lichess.reprise_minutes_restantes", { minutes }));
  // Issue #436, point 1 : nombre de coups déjà joués, quand l'information
  // est disponible (déduite du FEN courant, comme _ply_count_from_fen côté
  // serveur) — notamment utile pour une partie sans pendule (aucune
  // minute restante affichée ci-dessus dans ce cas).
  const plies = _lichessPlyCountFromFen(game.fen);
  if (plies !== null) parts.push(t("lichess.reprise_coups_joues", { n: plies }));
  detail.textContent = parts.join(" — ") + " — ";
  const opponentSpan = document.createElement("strong");
  const opponentName = game.opponent || t("lichess.ia_niveau", { level: game.ai_level || "?" });
  opponentSpan.textContent = opponentName;
  detail.appendChild(opponentSpan);
  card.appendChild(detail);

  const actions = document.createElement("div");
  actions.className = "lichess-ongoing-game-actions";
  if (game.resumable) {
    const resumeBtn = document.createElement("button");
    resumeBtn.className = "btn btn-reprendre";
    resumeBtn.dataset.action = "lichess_resume_game";
    resumeBtn.dataset.gameId = game.game_id;
    resumeBtn.textContent = t("lichess.reprise_bouton");
    actions.appendChild(resumeBtn);
  } else {
    const note = document.createElement("span");
    note.className = "lichess-ongoing-game-note";
    // Explication exacte de la raison (issue #333, point 1) — "variant"
    // (variante non standard, ex. Chess960) ou "speed" (cadence trop
    // rapide pour l'interface des échiquiers de Lichess, voir
    // client.py::_is_board_compatible) ; repli générique si absente.
    const reasonKey = {
      variant: "lichess.reprise_non_reprenable_variante",
      speed: "lichess.reprise_non_reprenable_cadence",
    }[game.unresumable_reason] || "lichess.reprise_non_reprenable";
    note.textContent = t(reasonKey);
    actions.appendChild(note);
  }
  const abandonBtn = document.createElement("button");
  abandonBtn.className = "btn btn-warning";
  abandonBtn.dataset.action = "lichess_abandon_ongoing";
  abandonBtn.dataset.gameId = game.game_id;
  abandonBtn.dataset.opponent = opponentName;
  abandonBtn.textContent = t("lichess.abandon_bouton");
  actions.appendChild(abandonBtn);
  card.appendChild(actions);

  return card;
}

socket.on("lichess_resumable", (data) => {
  const games = (data && data.available && Array.isArray(data.games)) ? data.games : [];
  _lichessOngoingGames = games;

  const banner = document.getElementById("lichess-resume-banner");
  const form   = document.getElementById("lichess-new-game-form");
  const list   = document.getElementById("lichess-ongoing-games-list");
  if (banner && list) {
    banner.style.display = games.length ? "" : "none";
    // Une seule partie à la fois (issue #325, point 2) : le formulaire de
    // nouvelle partie reste caché tant qu'au moins une partie est en cours,
    // et redevient accessible dès que la liste repasse à vide (abandon,
    // ou fin de partie constatée au prochain rafraîchissement).
    if (form) form.style.display = games.length ? "none" : "";
    list.innerHTML = "";
    games.forEach(g => list.appendChild(_lichessOngoingGameCard(g)));
    const titre = document.getElementById("lichess-resume-titre");
    if (titre) {
      titre.textContent = t(games.length > 1 ? "lichess.reprise_titre_plurielle" : "lichess.reprise_titre");
    }
  }

  // Bandeau du menu principal (issue #333, point 3) — même donnée, juste
  // la partie la plus urgente (liste déjà triée par Lichess) ; sans effet
  // sur l'écran "parties en cours" du mode Lichess ci-dessus. Rempli
  // SEULEMENT si l'écran menu est actuellement affiché (jamais en même
  // temps que la liste de l'écran de configuration Lichess ci-dessus —
  // sinon les deux copient le même bouton Reprendre/Abandonner avec le
  // même data-game-id, dupliqué dans le DOM).
  const screenMenu = document.getElementById("screen-menu");
  const menuBanner = document.getElementById("lichess-menu-banner");
  const menuList   = document.getElementById("lichess-menu-banner-list");
  if (menuBanner && menuList) {
    const surLeMenu = screenMenu && screenMenu.style.display !== "none";
    menuBanner.style.display = (surLeMenu && games.length) ? "" : "none";
    menuList.innerHTML = "";
    if (surLeMenu && games.length) menuList.appendChild(_lichessOngoingGameCard(games[0]));
  }
});

function lichessResumeGame(gameId) {
  const id = gameId || (_lichessOngoingGames[0] && _lichessOngoingGames[0].game_id);
  if (!id) return;
  // Couleur connue (issue #333, point 2) — nécessaire pour reprendre une
  // partie contre un humain, où le serveur ne peut plus la déduire de la
  // présence d'une IA (voir _run_lichess_resume) ; déjà reçue avec la
  // liste des parties en cours (évènement "lichess_resumable").
  const game = _lichessOngoingGames.find(g => g.game_id === id);
  const color = (game && game.color) || "";
  _basketSource = "Lichess";
  _gameMode = "lichess";
  sendAction({ type: "start_lichess_resume", game_id: id, color });
}

// Même seuil que _ply_count_from_fen/abandon_lichess_game côté serveur
// (game_manager_modes/lichess.py) — décision RÉELLE toujours prise
// là-bas (FEN relu au moment de l'action, toujours plus frais que celui
// de cette liste) : ce calcul ne sert qu'à annoncer à l'avance, dans la
// modale de confirmation, ce qui va se passer (issue #436, point 1 —
// « le message dit ce qui va se passer : annulation ou abandon »).
const _LICHESS_ONGOING_ABORT_MAX_PLIES = 2;

function _lichessPlyCountFromFen(fen) {
  const parts = (fen || "").split(" ");
  if (parts.length < 6) return null;
  const sideToMove = parts[1];
  const fullmove = parseInt(parts[5], 10);
  if ((sideToMove !== "w" && sideToMove !== "b") || !Number.isFinite(fullmove)) return null;
  return 2 * (fullmove - 1) + (sideToMove === "b" ? 1 : 0);
}

// Abandon depuis la liste des parties en cours (issue #325, point 3 ;
// message annonçant annulation/abandon par #436, point 1) — confirmation
// explicite « irréversible », même modal générique que
// ouvrirModalAbandonner() (modal-title/modal-confirm/modal-btns-standard).
function ouvrirModalAbandonOngoing(gameId, opponent) {
  if (!gameId) return;
  const std  = document.getElementById("modal-btns-standard");
  const coul = document.getElementById("modal-btns-couleur");
  const game = _lichessOngoingGames.find(g => g.game_id === gameId);
  const plies = game ? _lichessPlyCountFromFen(game.fen) : null;
  const willAbort = plies !== null && plies < _LICHESS_ONGOING_ABORT_MAX_PLIES;
  const titleKey  = willAbort ? "lichess.annuler_confirmer_titre"  : "lichess.abandon_confirmer_titre";
  const btnKey    = willAbort ? "lichess.annuler_confirmer_bouton" : "lichess.abandon_confirmer_bouton";
  document.getElementById("modal-title").textContent = t(titleKey, { opponent: opponent || "?" });
  const btn = document.getElementById("modal-confirm");
  btn.textContent = t(btnKey);
  btn.className   = "btn btn-warning";
  btn.onclick = () => { fermerModal(); sendAction({ type: "lichess_abandon_ongoing", game_id: gameId }); };
  if (std)  std.style.display  = "flex";
  if (coul) coul.style.display = "none";
  document.getElementById("modal-overlay").classList.add("open");
}

// Écran de mise en place d'une partie reprise (issue #323, point 3) — même
// rendu que lichess_illegal_position (cases rouges sur #board, réutilise
// renderBoardWithErrors) mais message et bandeau dédiés : la cause n'est
// pas un coup illégal pendant le tour de l'utilisateur, mais la
// reconstruction initiale de la position après une reprise.
socket.on("lichess_resume_setup", (data) => {
  const active = !!data.active;
  _lichessResumeSetupActive = active;
  const el = document.getElementById("lichess-resume-setup");
  if (el) el.style.display = active ? "" : "none";
  if (active) {
    renderBoardWithErrors(data.expected_fen, data.physical_fen);
  } else if (currentFen) {
    renderBoard(currentFen, null, null, null, null, null, null);
  }
  // Issue #325, point 5 : « Jouez votre premier coup. » (compte à rebours
  // du premier coup, noirs) ne doit jamais s'afficher en même temps que la
  // reconstruction de position — essai réel d'Alain du 14/11/2026, les
  // deux bandeaux apparaissaient ensemble.
  _lichessUpdateFirstMoveBanner();
});

function _stopAutoPlay() {
  if (_autoPlayTimer) { clearInterval(_autoPlayTimer); _autoPlayTimer = null; }
  _setAutoPlayIcon(false);
}

function _setNavControls(enabled) {
  ["btn-autoplay", "autoplay-speed", "btn-review-prev", "btn-review-next"].forEach(id => {
    const el = document.getElementById(id);
    if (!el) return;
    el.disabled = !enabled;
    el.style.opacity = enabled ? "1" : "0.4";
    el.style.pointerEvents = enabled ? "auto" : "none";
  });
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

// Rendu de l'historique cliquable (utilisé par renderReview et _renderPauseReview)
function renderHistory(activeIdx) {
  const histEl = document.getElementById("historique");
  if (!histEl) return;
  // Séparer par color pour être robuste (HH et pédagogique)
  const whites = reviewMoves.map((m, i) => ({...m, _idx: i + 1})).filter(m => m.color === "white");
  const blacks = reviewMoves.map((m, i) => ({...m, _idx: i + 1})).filter(m => m.color === "black");
  const total  = Math.max(whites.length, blacks.length);
  let html = '<table style="width:100%;border-collapse:collapse;">';
  html += `<tr><th style="color:#1a2a3a;font-weight:600;padding:2px 4px;">${t("config.blancs")}</th><th style="color:#1a2a3a;font-weight:600;padding:2px 4px;">${t("config.noirs")}</th></tr>`;
  for (let i = 0; i < total; i++) {
      const mw   = whites[i];
      const mb   = blacks[i];
      const idxW = mw ? mw._idx : -1;
      const idxB = mb ? mb._idx : -1;
      const activeW = activeIdx === idxW ? "font-weight:bold;" : "";
      const activeB = activeIdx === idxB ? "font-weight:bold;" : "";
      const colorW  = activeIdx === idxW ? "#e94560" : qualiteColor(mw ? mw.qualite : "bon");
      const colorB  = activeIdx === idxB ? "#e94560" : qualiteColor(mb ? mb.qualite : "bon");
      html += `<tr>`;
      html += mw ? `<td style="padding:2px 4px;cursor:pointer;color:${colorW};${activeW}" onclick="reviewGoTo(${idxW})">${i+1}. ${esc(mw.san)}${qualiteSymbole(mw.qualite)}</td>` : `<td></td>`;
      html += mb ? `<td style="padding:2px 4px;cursor:pointer;color:${colorB};${activeB}" onclick="reviewGoTo(${idxB})">${esc(mb.san)}${qualiteSymbole(mb.qualite)}</td>` : `<td></td>`;
      html += `</tr>`;
  }
  html += '</table>';
  histEl.innerHTML = html;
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

// ── Pause ──────────────────────────────────────────────────────────────────

let _pauseReviewFens    = [];
let _pauseReviewMoves   = [];
let _pauseReviewIdx     = 0;
let _pauseChangerCouleur = false;  // toggle local pendant la pause
let _pauseIsAuto         = false;  // true = pause auto (après coup), false = pause manuelle

// ── Rendu échiquier avec cases en erreur ──────────────────────────────────
function renderBoardWithErrors(expectedFen, physicalFen) {
  // Afficher la position attendue (pièces correctes à 100%)
  renderBoard(expectedFen, null, null, null, null, null, null);
  if (!physicalFen || physicalFen === expectedFen) return;
  const expected = fenToBoard(expectedFen);
  const physical = fenToBoard(physicalFen);
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const id  = `${file}-${rank}`;
      const sq  = document.getElementById(`sq-${id}`);
      if (!sq) continue;
      const expPiece = expected[id] || null;
      const phyPiece = physical[id] || null;
      if (expPiece !== phyPiece) {
        // Case en erreur : fond rouge translucide
        // La pièce attendue est déjà affichée par renderBoard à 100% d'opacité
        // Si la case doit être vide (expPiece null), on la vide
        sq.classList.add("sq-error");
        if (!expPiece) sq.innerHTML = "";
      }
    }
  }
}

function _populateGameFolders() {
  const sel = document.getElementById("save-type");
  if (!sel || !_gameFolders) return;
  const cur = sel.value;
  const groups = {};
  for (const f of _gameFolders) {
    if (!groups[f.mode]) groups[f.mode] = [];
    groups[f.mode].push(f.type);
  }
  sel.innerHTML = "";
  for (const [mode, types] of Object.entries(groups)) {
    const og = document.createElement("optgroup");
    og.label = `── ${t("pgn.mode." + mode)} ──`;
    for (const type of types) {
      const opt = document.createElement("option");
      opt.value = `${mode}-${type}`;
      opt.textContent = `${t("pgn.mode." + mode)} — ${t("pgn.type." + type)}`;
      og.appendChild(opt);
    }
    sel.appendChild(og);
  }
  if (cur) sel.value = cur;
}

socket.on("game_folders", (data) => {
  if (!data.folders) return;
  _gameFolders = data.folders;
  _populateGameFolders();
});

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

socket.on("position_ok", (data) => {
  const exScreen = document.getElementById("screen-exercice-running");
  if (exScreen && exScreen.style.display !== "none") {
    if (_virtualMode) return;
    exRenderBoard(data.fen, null, null);
    // Réactiver le bouton sync après chaque coup adversaire placé
    exSetSyncBtn(true);
    return;
  }
  const laboScreen = document.getElementById("screen-labo");
  if (laboScreen && laboScreen.style.display !== "none") {
    _laboEnginePlacing = false; // placement confirmé → réactiver board_fen_update
    laboRenderBoard(data.fen, null, null);
    if (_laboCopyMode) {
      _setLaboTurnEl("labo.synchronise", {}, "#4caf50");
      _laboCopyMode = false;
    }
  } else {
    renderBoard(data.fen, null, null, null, null, null, null);
  }
});

socket.on("illegal_position", (data) => {
  const turnInfo = document.getElementById("turn-info");
  if (turnInfo) {
    turnInfo.textContent = _i18nMsg(data) || t("game.illegal_position_default");
    turnInfo.className = "warning";
  }
});

socket.on("resume", (data) => {
  // Réinitialiser l'historique au point de reprise (historique tronqué)
  reviewFens  = data.history_fen   || [];
  reviewMoves = data.history_moves || [];
  reviewIdx   = Math.max(0, reviewFens.length - 1);
  if (reviewFens.length > 0) _setNavControls(true);
  // Réinitialiser aussi _histMoves (panel historique gauche)
  _histMoves = [];
  for (const m of reviewMoves) {
    _histMoves.push({ san: m.san, qualite: m.qualite || "bon", color: m.color || "white" });
  }
  _renderHistory();
  _pendingMove = null;
});

socket.on("pause", (data) => {
  const player = data.player || "Joueur";
  const color  = t(data.playing_white ? "config.blancs" : "config.noirs");

  // Stocker les infos du coup pour la séquence punitive
  if (data.best_move) bestMove = data.best_move;
  if (data.punishment_line) _punishmentLine = data.punishment_line;
  if (data.fen_avant_coup)  _fenAvantCoup   = data.fen_avant_coup;

  // ── Info joueur ──
  const el = document.getElementById("pause-info");
  if (el) el.textContent = t("game.pause_info", {player, color});

  // ── Feedback du coup (pause auto) ──
  const feedbackBox   = document.getElementById("pause-feedback-box");
  const feedbackLabel = document.getElementById("pause-feedback-label");
  const feedbackDetail= document.getElementById("pause-feedback-detail");
  if (feedbackBox) {
    if (data.auto && data.qualite) {
      feedbackBox.style.display  = "block";
      feedbackBox.className      = "feedback-box-pause " + data.qualite;
      if (feedbackLabel)  feedbackLabel.textContent  = LABEL_KEYS[data.qualite] ? t(LABEL_KEYS[data.qualite]) : data.qualite;
      if (feedbackDetail) feedbackDetail.textContent = data.san ? t("game.delta_cp", {san: data.san, delta: data.delta_cp}) : "";
    } else {
      feedbackBox.style.display = "none";
    }
  }

  // ── Boutons contextuels ──
  const btnReprendre = document.getElementById("btn-pause-reprendre");
  const btnContinuer = document.getElementById("btn-pause-continuer");
  const btnMeilleur  = document.getElementById("btn-pause-meilleur");
  const btnSequence  = document.getElementById("btn-pause-sequence");

  // Reprendre : toujours visible dans la pause
  if (btnReprendre) {
    btnReprendre.style.display = "block";
  }
  // Continuer : seulement si pause auto
  if (btnContinuer) {
    btnContinuer.style.display = data.auto ? "block" : "none";
  }
  // Meilleur coup : si best_move disponible
  if (btnMeilleur) {
    const hasBest = !!data.best_move;
    btnMeilleur.disabled = !hasBest;
    btnMeilleur.style.opacity = hasBest ? "1" : "0.4";
  }
  // Séquence punitive : si punishment_line disponible (pause auto seulement)
  if (btnSequence) {
    const hasSeq = data.auto && data.punishment_line && data.punishment_line.length > 0;
    btnSequence.style.display = data.auto ? "block" : "none";
    btnSequence.disabled = !hasSeq;
    btnSequence.style.opacity = hasSeq ? "1" : "0.4";
  }

  // Reset toggle changer_couleur
  _pauseChangerCouleur = false;
  _pauseIsAuto = !!data.auto;
  _updateChangerCouleurBtn();

  // Initialiser la navigation avec l'historique courant
  _pauseReviewFens  = reviewFens.slice();
  _pauseReviewMoves = reviewMoves.slice();
  _pauseReviewIdx   = _pauseReviewFens.length - 1;
  _renderPauseReview();
});

socket.on("pause_wait_position", (data) => {
  // Afficher la position cible + cases en erreur
  renderBoardWithErrors(data.fen, data.physical_fen || null);
});

function _renderPauseReview() {
  const fen = _pauseReviewFens[_pauseReviewIdx];
  if (!fen) return;
  let from = null, to = null;
  const m = _pauseReviewIdx > 0 ? _pauseReviewMoves[_pauseReviewIdx - 1] : null;
  if (m && m.uci) [from, to] = uciToCoords(m.uci);
  renderBoard(fen, from, to, null, null, null, null);
  // Historique cliquable avec le coup courant surligné
  renderHistory(_pauseReviewIdx);
  // SAN du coup courant dans le panneau Navigation
  const sanEl = document.getElementById("pause-move-san");
  if (sanEl) sanEl.textContent = (_pauseReviewIdx === 0) ? "" : (m ? m.san : "");
}

function pauseReviewPrev() {
  if (_pauseReviewIdx > 0) { _pauseReviewIdx--; _renderPauseReview(); }
}

function pauseReviewNext() {
  if (_pauseReviewIdx < _pauseReviewFens.length - 1) { _pauseReviewIdx++; _renderPauseReview(); }
}

// ── Pause : changer couleur (toggle local) + reprendre ───────────────────

function _updateChangerCouleurBtn() {
  const btn = document.getElementById("btn-changer-couleur");
  if (!btn) return;
  if (_pauseChangerCouleur) {
    btn.style.background = "#e94560";
    btn.style.borderColor = "#e94560";
    btn.style.color = "#fff";
    btn.textContent = t("game.btn.annuler_changement");
  } else {
    btn.style.background  = "#0f3460";
    btn.style.borderColor = "#e94560";
    btn.style.color       = "#e0e0e0";
    btn.textContent = t("game.btn.changer_couleur");
  }
}

function pauseToggleChangerCouleur() {
  _pauseChangerCouleur = !_pauseChangerCouleur;
  _updateChangerCouleurBtn();
  // Mise à jour visuelle des noms joueurs (swap_color simulé localement)
  const topName = document.getElementById("player-top-name");
  const botName = document.getElementById("player-bottom-name");
  if (!topName || !botName) return;
  // On inverse les noms/couleurs actuels
  const tmpText  = topName.textContent;
  const tmpColor = topName.style.color;
  topName.textContent = botName.textContent;
  topName.style.color = botName.style.color;
  botName.textContent = tmpText;
  botName.style.color = tmpColor;
}

function pauseReprendre() {
  sendAction({
    type:            "reprendre",
    changer_couleur: _pauseChangerCouleur,
    fen:             null,
  });
}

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

// ── Audio ─────────────────────────────────────────────────────────────────────

function playBeep() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.frequency.value = 440;
    osc.type = 'sine';
    gain.gain.setValueAtTime(0.3, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.15);
    osc.start(ctx.currentTime);
    osc.stop(ctx.currentTime + 0.15);
  } catch (e) {}
}

// ── Exercices ─────────────────────────────────────────────────────────────────

let _exColor       = "white";
let _exVariete     = 3;
let _exOuvertureId = "";
let _exTab         = "white";   // onglet actif : white / black / mes-lignes
let _exMesLignes   = [];        // cache mes lignes perso
let _exOuvertures  = [];        // cache pour re-render au changement d'onglet

// Statistiques Drill/lignes perso (issue #442) — map {source: résumé},
// alimentée par socket.on("app_state") à chaque (ré)affichage de l'écran
// Exercices ; _exBilanData = dernier bilan reçu (exercice_bilan_data) pour
// l'écran "Mes points faibles" ; _exBilanCopie = presse-papiers déjà
// rappelé depuis la dernière remise à zéro (pour le rappel de confirmation).
let _exLigneStats  = {};
let _exBilanData   = null;
let _exBilanCopie  = false;
// Au-delà de ce nombre de passages ratés dans la ligne, un repère visuel
// (🔥) signale une ligne personnelle souvent ratée sur sa carte.
const EX_LIGNE_RATEE_SEUIL = 2;

// Couleurs par famille
const _EX_FAMILY_COLORS = { e4: "#1565c0", d4: "#6a1b9a", other: "#2e7d32" };
const _EX_FAMILY_LABELS = { e4: "1.e4", d4: "1.d4", other: "exercices.autres" };

// Retourne la description traduite d'une ligne personnelle.
// Gère le pattern legacy "Ligne importée depuis X" et les entrées sans desc.
function _exLineDesc(o) {
  const d = o.desc || "";
  const src = o.source || "";
  if (!d && src) return t("exercices.desc_importee", {source: src});
  if (d.startsWith("Ligne importée depuis ")) return t("exercices.desc_importee", {source: src || d.replace("Ligne importée depuis ", "")});
  return d;
}

// Titre traduit d'un exercice/drill (issue #441) : jamais "undefined" ni un
// tiret orphelin — le code ECO n'est préfixé que s'il existe vraiment.
function _exTitre(o) {
  if (o.drill_lignes) {
    return o.drill_groupe
      ? t("exercices.drill_titre_groupe", {groupe: o.drill_groupe, n: o.drill_lignes})
      : t("exercices.drill_titre", {n: o.drill_lignes});
  }
  return o.eco ? `${o.eco} — ${o.nom}` : (o.nom || "");
}

function _exFamily(o) {
  const first = (o.init || [])[0] || "";
  if (first === "e2e4") return "e4";
  if (first === "d2d4") return "d4";
  return "other";
}

// ── Statistiques Drill/lignes perso (issue #442) ─────────────────────────────

// sec=null/undefined -> "—" ; sinon "{m} min {s} s" ou "{s} s".
function _exFormatDuree(sec) {
  if (sec === null || sec === undefined) return t("common.duree_aucune");
  const total = Math.round(sec);
  const m = Math.floor(total / 60), s = total % 60;
  if (m > 0) return t("common.duree_min_sec", {m, s: String(s).padStart(2, "0")});
  return t("common.duree_sec", {s});
}

// Slug restreint à [a-zA-Z0-9_-] : sert d'id DOM et d'argument JS inline
// (onchange/onclick="...('${groupId}')") — jamais le nom de groupe brut
// (PGN utilisateur) lui-même, voir _exGroupIdToName (issue #442, cf. #439).
function _exGroupSlug(nom) {
  return `drill-group-${(nom || "?").replace(/[^a-zA-Z0-9_-]+/g, '_')}`;
}

// Résumé agrégé (HTML déjà échappé) affiché sur l'en-tête d'un groupe —
// chaîne vide si aucune ligne du groupe n'a encore été jouée.
function _exGroupStatsHtml(items) {
  let played = 0, flawless = 0;
  let durationSum = 0, durationWeight = 0;
  items.forEach(o => {
    const s = o.source ? _exLigneStats[o.source] : null;
    if (!s) return;
    played += s.played;
    flawless += s.flawless;
    if (s.avg_duration_sec !== null && s.avg_duration_sec !== undefined) {
      durationSum += s.avg_duration_sec * s.played;
      durationWeight += s.played;
    }
  });
  if (played === 0) return "";
  const duree = durationWeight > 0 ? durationSum / durationWeight : null;
  return esc(t("exercices.groupe.stats", { played, flawless, duree: _exFormatDuree(duree) }));
}

function exSelectTab(tab) {
  _exTab = tab;
  const wBtn = document.getElementById("ex-tab-white");
  const bBtn = document.getElementById("ex-tab-black");
  const mBtn = document.getElementById("ex-tab-mes-lignes");
  if (wBtn) { wBtn.style.background = tab === "white"      ? "#e8c840" : "#16213e"; wBtn.style.color = tab === "white"      ? "#1a1a2e" : "#778"; }
  if (bBtn) { bBtn.style.background = tab === "black"      ? "#444"    : "#16213e"; bBtn.style.color = tab === "black"      ? "#e0e0e0" : "#778"; }
  if (mBtn) { mBtn.style.background = tab === "mes-lignes" ? "#e94560" : "#16213e"; mBtn.style.color = tab === "mes-lignes" ? "white"    : "#778"; }
  _exColor = tab === "mes-lignes" ? "white" : tab;
  const varBar   = document.getElementById("ex-variete-bar");
  const drillBar = document.getElementById("ex-drill-bar");
  if (varBar)   varBar.style.display   = tab === "mes-lignes" ? "none" : "";
  if (drillBar) drillBar.style.display = tab === "mes-lignes" ? "flex" : "none";
  if (tab === "mes-lignes") {
    exRenderMesLignes(_exMesLignes);
  } else {
    exRenderOuvertures(_exOuvertures);
  }
}

function exUpdateVariete() {
  _exVariete = parseInt(document.getElementById("ex-variete")?.value || 3);
  const lbl = document.getElementById("ex-variete-label");
  if (lbl) lbl.textContent = _exVariete;
}

// ── Mini échiquier SVG pour les cartes d'ouverture ───────────────────────────

const _EX_MINI_PIECES = {
  K:"♔",Q:"♕",R:"♖",B:"♗",N:"♘",P:"♙",
  k:"♚",q:"♛",r:"♜",b:"♝",n:"♞",p:"♟",
};

function _exMiniBoardSvg(initMoves) {
  // Rejouer les coups sur un board virtuel
  const grid = {};
  // Position initiale
  const startRows = ["rnbqkbnr","pppppppp","","","","","PPPPPPPP","RNBQKBNR"];
  for (let rank = 0; rank < 8; rank++) {
    let file = 0;
    for (const ch of startRows[7 - rank]) {
      if (ch >= "1" && ch <= "8") { file += parseInt(ch); }
      else { grid[`${file},${rank}`] = ch; file++; }
    }
  }
  const files = "abcdefgh";
  for (const uci of (initMoves || [])) {
    if (uci.length < 4) continue;
    const fc = files.indexOf(uci[0]), fr = parseInt(uci[1]) - 1;
    const tc = files.indexOf(uci[2]), tr = parseInt(uci[3]) - 1;
    const piece = grid[`${fc},${fr}`];
    if (piece) { delete grid[`${fc},${fr}`]; grid[`${tc},${tr}`] = piece; }
  }
  // Derniers coups surlignés
  const lastUci = initMoves && initMoves.length ? initMoves[initMoves.length - 1] : null;
  let hlFrom = null, hlTo = null;
  if (lastUci && lastUci.length >= 4) {
    hlFrom = `${files.indexOf(lastUci[0])},${parseInt(lastUci[1])-1}`;
    hlTo   = `${files.indexOf(lastUci[2])},${parseInt(lastUci[3])-1}`;
  }
  const SZ = 120, sq = SZ / 8;
  let svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${SZ}" height="${SZ}" style="display:block;border-radius:3px;overflow:hidden;">`;
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const x = file * sq, y = (7 - rank) * sq;
      const key = `${file},${rank}`;
      const light = (rank + file) % 2 === 1;
      let fill = light ? "#f0d9b5" : "#b58863";
      if (key === hlFrom || key === hlTo) fill = light ? "#cdd16f" : "#aaa23a";
      svg += `<rect x="${x}" y="${y}" width="${sq}" height="${sq}" fill="${fill}"/>`;
      const piece = grid[key];
      if (piece) {
        const sym = _EX_MINI_PIECES[piece] || "";
        const color = piece === piece.toUpperCase() ? "#fff" : "#111";
        const stroke = piece === piece.toUpperCase() ? "#333" : "#ddd";
        svg += `<text x="${x + sq/2}" y="${y + sq*0.78}" text-anchor="middle" font-size="${sq*0.82}" fill="${color}" stroke="${stroke}" stroke-width="0.4" paint-order="stroke">${sym}</text>`;
      }
    }
  }
  svg += `</svg>`;
  return svg;
}

// ── Hiérarchie ECO : racine vs variante ──────────────────────────────────────

function _exBuildHierarchy(allOuvertures, tabColor) {
  // Hiérarchie basée sur parent_eco (champ écrit par eco_import depuis eco_hierarchy.json)
  // Fallback : plage ECO pour les ouvertures sans parent_eco

  const filtered = allOuvertures.filter(o => (o.camp_suggere||"white") === tabColor);

  // Index par ECO pour résoudre les parent_eco
  const byEco = {};
  for (const o of allOuvertures) {
    byEco[o.eco] = byEco[o.eco] || o;
  }

  const variantsByRoot = {};
  const childIds = new Set();

  for (const v of filtered) {
    if ((v.eco||"").includes("-")) continue;  // plages ECO = toujours racines

    let parent = null;

    // Règle 1 : parent_eco explicite (depuis eco_hierarchy.json via eco_import)
    if (v.parent_eco) {
      // Chercher le parent dans allOuvertures par code ECO exact
      parent = allOuvertures.find(r => r.eco === v.parent_eco || r.eco.startsWith(v.parent_eco));
    }

    // Règle 2 : plage ECO (fallback pour ouvertures sans parent_eco)
    if (!parent) {
      parent = allOuvertures.find(r => {
        if (!r.eco || !r.eco.includes("-")) return false;
        const [lo, hi] = r.eco.split("-");
        return lo <= v.eco && v.eco <= hi;
      });
    }

    if (parent) {
      if (!variantsByRoot[parent.id]) variantsByRoot[parent.id] = [];
      variantsByRoot[parent.id].push(v);
      childIds.add(v.id);
    }
  }

  // Racines = ouvertures de l'onglet sans parent
  // + parents cross-camp (ex: Ruy Lopez white avec variantes black)
  const crossRoots = allOuvertures.filter(r =>
    (r.camp_suggere||"white") !== tabColor &&
    variantsByRoot[r.id]?.length > 0
  );
  const allRoots = [
    ...filtered.filter(o => !childIds.has(o.id)),
    ...crossRoots,
  ];

  return { allRoots, variantsByRoot };
}

function _exBuildCard(o, color, nbVariants, onClick, isVariant) {
  const bg     = isVariant ? "rgba(255,215,0,0.07)" : "#16213e";
  const border = isVariant ? `${color}88` : `${color}44`;
  const card = document.createElement("div");
  card.style.cssText = `background:${bg}; border:2px solid ${border}; border-radius:8px; padding:12px 14px; width:210px; cursor:pointer; transition:border-color 0.15s; box-sizing:border-box; display:flex; flex-direction:column; position:relative;`;
  card.onmouseover = () => card.style.borderColor = color;
  card.onmouseout  = () => card.style.borderColor = border;
  const miniBoard = _exMiniBoardSvg(o.init || []);
  const badge = nbVariants > 0
    ? `<div style="margin-top:8px; font-size:0.72rem; color:${color}; text-align:center; border-top:1px solid ${color}33; padding-top:6px;">` +
      `${nbVariants} ${t(nbVariants > 1 ? "exercices.variantes" : "exercices.variante")} <span id="ex-chevron-${o.id}">▼</span></div>`
    : "";
  card.innerHTML = `
    <div style="font-size:0.7rem; color:${color}${isVariant ? "cc" : "88"}; margin-bottom:3px;">${esc(o.eco)}</div>
    <div style="font-size:0.85rem; font-weight:bold; color:${isVariant ? "#1a2a3a" : "#e0e0e0"}; margin-bottom:8px; line-height:1.3;">${esc(o.nom)}</div>
    <div style="display:flex; justify-content:center;">${miniBoard}</div>
    ${badge}
  `;
  card.onclick = onClick;
  // Bouton ▶ Jouer sur les cartes racines avec variantes
  if (nbVariants > 0) {
    const btn = document.createElement("button");
    btn.textContent = "▶";
    btn.title = t("exercices.tooltip.jouer");
    btn.style.cssText = `position:absolute; top:6px; right:8px; background:none; border:none; color:${color}; font-size:0.9rem; cursor:pointer; opacity:0.5; padding:2px 4px; line-height:1; transition:opacity 0.15s;`;
    btn.onmouseover = (e) => { e.stopPropagation(); btn.style.opacity = "1"; btn.title = t("exercices.tooltip.jouer"); };
    btn.onmouseout  = (e) => { e.stopPropagation(); btn.style.opacity = "0.5"; };
    btn.onclick = (e) => { e.stopPropagation(); exLancer(o.id); };
    card.appendChild(btn);
  }
  return card;
}

function exRenderOuvertures(ouvertures) {
  _exOuvertures = ouvertures;
  const list = document.getElementById("ex-ouvertures-list");
  if (!list) return;
  list.innerHTML = "";

  // Filtrer par camp suggéré = onglet actif
  const filtered = ouvertures.filter(o => (o.camp_suggere || "white") === _exTab);

  // Construire hiérarchie
  const { allRoots, variantsByRoot } = _exBuildHierarchy(ouvertures, _exTab);
  const groups = { e4: [], d4: [], other: [] };
  for (const o of allRoots) groups[_exFamily(o)].push(o);

  for (const [fam, items] of Object.entries(groups)) {
    if (!items.length) continue;
    const color  = _EX_FAMILY_COLORS[fam];
    const label  = t(_EX_FAMILY_LABELS[fam]);
    const domKey = `ex-fam-open-${_exTab}-${fam}`;

    const section = document.createElement("div");
    section.style.cssText = "margin-bottom:16px;";

    // Header famille (e4 / d4 / Autres)
    const header = document.createElement("div");
    const isOpen = sessionStorage.getItem(domKey) !== "closed";
    const totalItems = items.reduce((n, o) => n + 1 + (variantsByRoot[o.id] || []).length, 0);
    header.style.cssText = `display:flex; align-items:center; gap:10px; padding:8px 14px; background:${color}22; border-left:4px solid ${color}; border-radius:4px; cursor:pointer; user-select:none; margin-bottom:${isOpen ? "10px" : "0"};`;
    header.innerHTML = `<span style="color:${color}; font-weight:bold; font-size:0.95rem;">${label}</span><span style="color:#aaa; font-size:0.82rem;">${t("exercices.n_ouvertures", {n: totalItems})}</span><span style="margin-left:auto; color:${color}; font-size:1rem;">${isOpen ? "▲" : "▼"}</span>`;

    const famContent = document.createElement("div");
    famContent.style.cssText = `display:${isOpen ? "block" : "none"};`;

    header.onclick = () => {
      const open = famContent.style.display === "none";
      famContent.style.display = open ? "block" : "none";
      header.style.marginBottom = open ? "10px" : "0";
      header.querySelector("span:last-child").textContent = open ? "▲" : "▼";
      sessionStorage.setItem(domKey, open ? "open" : "closed");
    };

    // Conteneur principal : grille + panneaux en pleine largeur intercalés
    const famBody = document.createElement("div");
    famContent.appendChild(famBody);

    // Une expansion active à la fois par famille
    let activePanel = null;
    let activeChev  = null;
    let activeKey   = null;

    const famGrid = document.createElement("div");
    famGrid.style.cssText = "display:flex; flex-wrap:wrap; gap:12px; padding:0 4px 4px;";
    famBody.appendChild(famGrid);

    // Panneau pleine largeur pour les variantes
    const varExpand = document.createElement("div");
    varExpand.style.cssText = `display:none; flex-wrap:wrap; gap:10px; padding:12px 16px; margin-top:8px; background:${color}0d; border-left:3px solid ${color}; border-radius:0 6px 6px 0;`;
    famBody.appendChild(varExpand);

    // Titre du panneau
    const varTitle = document.createElement("div");
    varTitle.style.cssText = `width:100%; font-size:0.8rem; color:${color}; font-weight:bold; margin-bottom:8px; padding-bottom:6px; border-bottom:1px solid ${color}33;`;
    varExpand.appendChild(varTitle);

    function toggleVariants(o, childVariants, card) {
      const rootKey = `ex-root-open-${_exTab}-${o.id}`;
      const isAlreadyOpen = activeKey === o.id && varExpand.style.display !== "none";

      // Fermer l'expansion courante
      varExpand.style.display = "none";
      if (activeChev) activeChev.textContent = "▼";
      activeKey = null; activeChev = null;

      if (isAlreadyOpen) {
        sessionStorage.removeItem(rootKey);
        return;
      }

      // Ouvrir pour cette ouverture
      const chev = card.querySelector(`#ex-chevron-${o.id}`);
      if (chev) chev.textContent = "▲";
      activeChev = chev;
      activeKey  = o.id;
      sessionStorage.setItem(rootKey, "open");

      // Remplir le panneau
      varTitle.textContent = t("exercices.titre_variantes", {nom: o.nom});
      // Supprimer anciennes cartes (garder le titre)
      while (varExpand.children.length > 1) varExpand.removeChild(varExpand.lastChild);
      for (const v of childVariants) {
        varExpand.appendChild(_exBuildCard(v, color, 0, () => exLancer(v.id), true));
      }
      varExpand.style.display = "flex";
      varExpand.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    // Pour chaque ouverture racine dans cette famille
    for (const o of items) {
      const childVariants = variantsByRoot[o.id] || [];
      const hasVariants   = childVariants.length > 0;

      const card = _exBuildCard(o, color, childVariants.length, () => {
        if (hasVariants) {
          toggleVariants(o, childVariants, card);
        } else {
          exLancer(o.id);
        }
      }, false);

      if (hasVariants) {
        card.ondblclick = (e) => { e.stopPropagation(); exLancer(o.id); };
        card.title = t("exercices.tooltip.variantes");
      }

      famGrid.appendChild(card);

      // Restaurer état ouvert depuis sessionStorage
      const rootKey = `ex-root-open-${_exTab}-${o.id}`;
      if (sessionStorage.getItem(rootKey) === "open" && hasVariants) {
        setTimeout(() => toggleVariants(o, childVariants, card), 0);
      }
    }

    section.appendChild(header);
    section.appendChild(famContent);
    list.appendChild(section);
  }

  if (!filtered.length) {
    list.innerHTML = `<div style="color:#556; text-align:center; padding:20px;">${t("exercices.aucune_dans_onglet")}</div>`;
  }
}

let _exLaunching = false;

function exLancer(ouvertureId) {
  if (_exLaunching) return;
  _exLaunching = true;
  _exOuvertureId = ouvertureId;
  // Afficher spinner en attendant exercice_init
  const spinner = document.getElementById("ex-spinner");
  const wrapper = document.getElementById("ex-board-wrapper");
  if (spinner) spinner.style.display = "flex";
  if (wrapper) wrapper.style.display = "none";
  sendAction({
    type:         "start_exercice",
    ouverture_id: ouvertureId,
    human_color:  _exColor,
    variete:      _exVariete,
  });
}

// Pli/dépli des groupes d'ouverture (issue #439) — mémorisé dans
// localStorage (même mécanisme que niclink_show_legal/niclink_lichess_
// puzzle_mode, voir plus haut dans ce fichier), donc conservé en changeant
// d'onglet, en revenant au menu et après un redémarrage du programme —
// jamais côté serveur. Clé de la map = groupId (slug restreint à
// [a-zA-Z0-9_-], voir exRenderMesLignes), JAMAIS le nom brut de
// l'ouverture : il sert aussi d'id DOM/argument JS inline, donc l'échapper
// à ce niveau suit la même règle que pour ces usages. Groupe absent de la
// map (première fois, ou nouvelle ouverture importée) = déplié par défaut.
let _exMeslCollapsed = {};
try {
  _exMeslCollapsed = JSON.parse(localStorage.getItem("niclink_ex_meslignes_collapsed") || "{}") || {};
} catch (e) {
  _exMeslCollapsed = {};
}

function _exMeslSaveCollapsed() {
  localStorage.setItem("niclink_ex_meslignes_collapsed", JSON.stringify(_exMeslCollapsed));
}

// Clic sur l'en-tête (ou la flèche) d'un groupe : replie/déplie ses cartes,
// sans toucher à la case à cocher du groupe (stoppée en amont par son
// propre onclick, voir exRenderMesLignes) — les deux actions restent
// séparées, comme demandé par l'issue #439.
function exToggleGroupCollapse(groupId) {
  const collapsed = !_exMeslCollapsed[groupId];
  _exMeslCollapsed[groupId] = collapsed;
  _exMeslSaveCollapsed();
  const cards = document.getElementById(`${groupId}-cards`);
  const arrow = document.getElementById(`${groupId}-arrow`);
  if (cards) cards.style.display = collapsed ? "none" : "";
  if (arrow) {
    arrow.textContent = collapsed ? "▸" : "▾";
    arrow.title = collapsed ? t("exercices.deplier_groupe") : t("exercices.replier_groupe");
  }
}

let _exGroupIdToName = {};  // groupId (slug) -> nom brut du groupe (issue #442)

function exRenderMesLignes(lignes) {
  _exMesLignes = lignes;
  _exGroupIdToName = {};
  const list = document.getElementById("ex-ouvertures-list");
  if (!list) return;
  list.innerHTML = "";
  if (!lignes || lignes.length === 0) {
    list.innerHTML = `<div style="color:#556; text-align:center; padding:30px; line-height:1.8;">
      <div style="font-size:1.1rem; margin-bottom:8px;">${t("exercices.aucune_ligne_perso")}</div>
      <div style="font-size:0.82rem;">Placez vos fichiers <b>.pgn</b> dans<br>
      <code style="color:#e94560;">~/NicLink/data/mes_lignes/</code><br>
      puis lancez : <code style="color:#e94560;">python -m nicsoft.exercices.manage</code> → option 6</div>
    </div>`;
    return;
  }
  const grouped = {};
  lignes.forEach(o => {
    const group = o.nom || "?";
    if (!grouped[group]) grouped[group] = [];
    grouped[group].push(o);
  });
  Object.entries(grouped).forEach(([group, items]) => {
    const groupId = _exGroupSlug(group);
    const collapsed = !!_exMeslCollapsed[groupId];
    const section = document.createElement("div");
    section.style.cssText = "margin-bottom:12px;";
    const header = document.createElement("div");
    header.style.cssText = "display:flex; align-items:center; gap:8px; padding:6px 0 4px; border-bottom:1px solid #0f3460; margin-bottom:6px; cursor:pointer;";
    header.title = collapsed ? t("exercices.deplier_groupe") : t("exercices.replier_groupe");
    header.onclick = () => exToggleGroupCollapse(groupId);
    // groupId (slug [a-zA-Z0-9_-]) sert de clé vers le nom brut du groupe —
    // jamais le nom lui-même en argument JS inline (issue #442, cf. #439 :
    // même règle que pour les autres boutons onclick="...('${groupId}')").
    _exGroupIdToName[groupId] = group;
    const groupStatHtml = _exGroupStatsHtml(items);
    header.innerHTML = `
      <input type="checkbox" id="${groupId}" class="ex-drill-group-check"
        style="accent-color:#e94560; width:16px; height:16px; cursor:pointer;"
        onclick="event.stopPropagation()"
        onchange="exDrillToggleGroup('${groupId}', this.checked)">
      <span id="${groupId}-arrow" style="color:#778; font-size:0.7rem; width:0.9em; display:inline-block; text-align:center; flex:0 0 auto;">${collapsed ? "▸" : "▾"}</span>
      <span style="flex:1; min-width:0; display:flex; flex-wrap:wrap; align-items:baseline; column-gap:0.6em; row-gap:0;">
        <span style="font-size:0.85rem; font-weight:700; color:#e94560; letter-spacing:1px; text-transform:uppercase; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; min-width:3em; flex:0 1 auto;">
          ${esc(group)} <span style="color:#556; font-weight:400; font-size:0.75rem;">(${t("exercices.n_lignes", {n: items.length})})</span>
        </span>
        ${groupStatHtml ? `<span style="color:#8aa; font-weight:400; font-size:0.72rem; text-transform:none; letter-spacing:0; flex:0 1 auto;">${groupStatHtml}</span>` : ""}
      </span>
      <button class="btn" style="display:inline-flex; align-items:center; justify-content:center; flex:0 0 auto; width:auto; margin:0; padding:0.2em; font-size:0.85rem; line-height:1; background:transparent; border:none; color:#8aa;"
        onclick="event.stopPropagation(); exCopyGroupBilan('${groupId}')"
        data-i18n-title="exercices.points_faibles.copier" title="${esc(t("exercices.points_faibles.copier"))}">📋</button>`;
    section.appendChild(header);
    const cardsWrap = document.createElement("div");
    cardsWrap.id = `${groupId}-cards`;
    cardsWrap.style.display = collapsed ? "none" : "";
    items.forEach((o, idx) => {
      const card = document.createElement("div");
      card.style.cssText = "background:#16213e; border:1px solid #0f3460; border-radius:8px; padding:12px 14px; margin-bottom:8px; transition:border-color 0.2s;";
      card.onmouseover = () => card.style.borderColor = "#e94560";
      card.onmouseout  = () => card.style.borderColor = "#0f3460";
      const nb = (o.line || o.init || []).length;
      const nbInit = (o.init || []).length;
      const initInfo = nbInit ? ` (${t("exercices.depart_n", {n: nbInit})})` : "";
      const lineLabel = items.length > 1 ? `${group} — ${t("exercices.ligne_n", {n: idx + 1})}` : group;
      // Indication « jouée N fois — M sans faute — durée en moyenne » +
      // repère visuel 🔥 pour les lignes souvent ratées (issue #442).
      const lstat = o.source ? _exLigneStats[o.source] : null;
      let statLine = "";
      if (lstat) {
        const souventRatee = (lstat.played - lstat.flawless) >= EX_LIGNE_RATEE_SEUIL;
        const statTxt = esc(t("exercices.carte.stats", {
          played: lstat.played, flawless: lstat.flawless, duree: _exFormatDuree(lstat.avg_duration_sec),
        }));
        const badge = souventRatee
          ? `<span title="${esc(t("exercices.carte.alerte_ratee"))}" style="margin-left:4px;">🔥</span>` : "";
        statLine = `<div style="font-size:0.74rem; color:#8aa; margin-bottom:6px;">${statTxt}${badge}</div>`;
      }
      card.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
          <label style="display:flex; align-items:center; gap:8px; cursor:pointer;">
            <input type="checkbox" class="ex-drill-check" data-id="${o.id}" data-group="${groupId}"
              style="accent-color:#e94560; width:15px; height:15px;"
              onchange="exDrillUpdateGroupCheck('${groupId}'); exDrillUpdateCount()">
            <span style="font-weight:600; color:#e0e0e0; font-size:0.88rem;">${esc(lineLabel)}</span>
          </label>
          <span style="font-size:0.75rem; color:#556;">${t("common.n_coups", {n: nb})}${initInfo}</span>
        </div>
        <div style="font-size:0.78rem; color:#778; margin-bottom:8px;">${esc(_exLineDesc(o))}</div>
        ${statLine}
        <div style="display:flex; gap:8px;">
          <button class="btn btn-reprendre" style="flex:1; margin-bottom:0; padding:6px; font-size:0.82rem;"
            onclick="event.stopPropagation(); _exColor='white'; exLancer('${o.id}')">${t("exercices.jouer_blancs")}</button>
          <button class="btn btn-continuer" style="flex:1; margin-bottom:0; padding:6px; font-size:0.82rem;"
            onclick="event.stopPropagation(); _exColor='black'; exLancer('${o.id}')">${t("exercices.jouer_noirs")}</button>
        </div>`;
      cardsWrap.appendChild(card);
    });
    section.appendChild(cardsWrap);
    list.appendChild(section);
  });
  exDrillUpdateCount();
}

function exDrillToggleGroup(groupId, checked) {
  document.querySelectorAll(`.ex-drill-check[data-group="${groupId}"]`).forEach(c => c.checked = checked);
  exDrillUpdateCount();
}

function exDrillUpdateGroupCheck(groupId) {
  const checks = document.querySelectorAll(`.ex-drill-check[data-group="${groupId}"]`);
  const checked = Array.from(checks).filter(c => c.checked).length;
  const groupCb = document.getElementById(groupId);
  if (groupCb) { groupCb.checked = checked === checks.length; groupCb.indeterminate = checked > 0 && checked < checks.length; }
}

function exDrillUpdateCount() {
  const checks = document.querySelectorAll(".ex-drill-check:checked");
  const total  = document.querySelectorAll(".ex-drill-check").length;
  const count  = document.getElementById("ex-drill-count");
  const btn    = document.getElementById("ex-drill-btn");
  if (count) count.textContent = t("exercices.drill_selection", {sel: checks.length, total});
  if (btn)   btn.disabled = checks.length === 0;
}

function exDrillToggleAll(checked) {
  document.querySelectorAll(".ex-drill-check").forEach(c => c.checked = checked);
  document.querySelectorAll(".ex-drill-group-check").forEach(c => { c.checked = checked; c.indeterminate = false; });
  exDrillUpdateCount();
}

// Case « Jouer en priorité les lignes ratées » (issue #443) — décochée par
// défaut, persistée dans localStorage (même mécanisme que niclink_show_legal/
// niclink_lichess_puzzle_mode) : jamais écrite dans un fichier de données réel.
let _exDrillPrioritizeMissed = localStorage.getItem("niclink_drill_prioritize_missed") === "true";

function exDrillSavePrioritizePref(checked) {
  _exDrillPrioritizeMissed = !!checked;
  localStorage.setItem("niclink_drill_prioritize_missed", _exDrillPrioritizeMissed ? "true" : "false");
}

// Case « Jouer en priorité les lignes jamais jouées » (issue #449) —
// indépendante de la précédente, combinable avec elle ; même mécanisme de
// mémorisation (localStorage, jamais côté serveur).
let _exDrillPrioritizeNew = localStorage.getItem("niclink_drill_prioritize_new") === "true";

function exDrillSavePrioritizeNewPref(checked) {
  _exDrillPrioritizeNew = !!checked;
  localStorage.setItem("niclink_drill_prioritize_new", _exDrillPrioritizeNew ? "true" : "false");
}

// Initialise les 2 checkboxes depuis localStorage à chaque (ré)affichage de
// l'écran Exercices (même pattern que _virtInitLegalCheckbox).
function _exDrillInitPrioritizeCheckbox() {
  const chk = document.getElementById("ex-drill-priorite");
  if (chk) chk.checked = _exDrillPrioritizeMissed;
  const chkNew = document.getElementById("ex-drill-priorite-neuves");
  if (chkNew) chkNew.checked = _exDrillPrioritizeNew;
}

// Aide « ? » sur les 2 règles de priorité du Drill (issue #449) — modal
// purement informatif, même pattern que ouvrirAidePanier() ci-dessous.
function exOuvrirAideDrillPriorite() {
  document.getElementById("modal-title").textContent = t("exercices.drill.aide_titre");
  const sub = document.getElementById("modal-subtitle");
  if (sub) {
    sub.innerHTML =
      '<div style="text-align:left; word-break:normal; line-height:1.5;">'
      + t("exercices.drill.aide_contenu") + '</div>';
  }
  const btn = document.getElementById("modal-confirm");
  btn.textContent = t("exercices.drill.aide_fermer");
  btn.className = "btn btn-reprendre";
  btn.onclick = () => fermerModal();
  const std  = document.getElementById("modal-btns-standard");
  const coul = document.getElementById("modal-btns-couleur");
  if (std)  std.style.display  = "flex";
  if (coul) coul.style.display = "none";
  const cancel = document.getElementById("modal-cancel");
  if (cancel) cancel.style.display = "none";
  document.getElementById("modal-overlay").classList.add("open");
}

function exLancerDrill() {
  const checks = document.querySelectorAll(".ex-drill-check:checked");
  if (!checks.length) return;
  const ids = Array.from(checks).map(c => c.dataset.id);
  const firstLigne = _exMesLignes.find(l => ids.includes(l.id));
  const camp = firstLigne?.camp_suggere || "white";
  sendAction({
    type: "start_drill", ligne_ids: ids, human_color: camp, variete: ids.length,
    prioritize_missed: _exDrillPrioritizeMissed, prioritize_new: _exDrillPrioritizeNew,
  });
}

// ── Écran "Mes points faibles" (issue #442) ──────────────────────────────────
// Bilan des statistiques Drill/lignes perso : positions les plus ratées,
// résumé par groupe, copie presse-papiers, remise à zéro. Écran purement
// client (jamais piloté par app_state, voir socket.on("app_state") plus
// haut qui le referme en quittant Exercices).

let _exPendingCopyIsGroup = false;  // prochaine réponse bilan = copie d'un seul groupe
let _exPendingResetMsg    = false;  // prochaine réponse bilan = suite d'une remise à zéro

function exOpenWeakpoints() {
  const scr = document.getElementById("screen-ex-weakpoints");
  if (scr) scr.style.display = "flex";
  exRefreshBilan();
}

function exCloseWeakpoints() {
  const scr = document.getElementById("screen-ex-weakpoints");
  if (scr) scr.style.display = "none";
}

function exRefreshBilan() {
  socket.emit("exercice_bilan_get", { locale: i18n.locale() });
}

socket.on("exercice_bilan_data", (data) => {
  if (_exPendingCopyIsGroup) {
    _exPendingCopyIsGroup = false;
    exCopyText(data.clipboard_text);
    return;
  }
  _exBilanData = data;
  exRenderBilan(data);
  if (_exPendingResetMsg) {
    _exPendingResetMsg = false;
    _exWpToast(t("exercices.points_faibles.reset_ok"));
  }
});

function exCopyText(text) {
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(() => {
      _exBilanCopie = true;
      _exWpToast(t("exercices.points_faibles.copie_ok"));
    }).catch(() => _exShowCopyFallback(text));
  } else {
    _exShowCopyFallback(text);
  }
}

function _exShowCopyFallback(text) {
  const ta = document.getElementById("ex-wp-copy-fallback");
  if (ta) {
    ta.value = text;
    ta.style.display = "block";
    ta.focus();
    ta.select();
  }
  _exWpToast(t("exercices.points_faibles.copie_manuelle"));
}

function _exWpToast(msg) {
  const el = document.getElementById("ex-wp-toast");
  if (!el) return;
  el.textContent = msg;
  el.style.display = "block";
  setTimeout(() => { el.style.display = "none"; }, 3000);
}

function exCopierBilanTotal() {
  if (_exBilanData) {
    exCopyText(_exBilanData.clipboard_text);
  } else {
    _exPendingCopyIsGroup = false;
    exRefreshBilan();
    // exercice_bilan_data copiera dès réception — voir le handler ci-dessus,
    // qui appelle exRenderBilan() dans tous les cas (rien à faire de plus ici
    // : l'utilisateur recliquera si besoin, cas très rare — écran tout juste ouvert).
  }
}

function exCopyGroupBilan(groupId) {
  const nom = _exGroupIdToName[groupId];
  if (nom === undefined) return;
  _exPendingCopyIsGroup = true;
  socket.emit("exercice_bilan_get", { locale: i18n.locale(), groupe: nom });
}

function _exModalCustom(titre, sousTitre, labelConfirm, btnClass, onConfirm) {
  document.getElementById("modal-title").textContent = titre;
  const sub = document.getElementById("modal-subtitle");
  if (sub) sub.textContent = sousTitre || "";
  const btn = document.getElementById("modal-confirm");
  btn.textContent = labelConfirm;
  btn.className = "btn " + (btnClass || "btn-reprendre");
  btn.onclick = () => { fermerModal(); onConfirm(); };
  const std  = document.getElementById("modal-btns-standard");
  const coul = document.getElementById("modal-btns-couleur");
  if (std)  std.style.display  = "flex";
  if (coul) coul.style.display = "none";
  document.getElementById("modal-overlay").classList.add("open");
}

function exResetAllConfirm() {
  const rappel = _exBilanCopie ? "" : t("exercices.points_faibles.reset_confirm_rappel");
  _exModalCustom(
    t("exercices.points_faibles.reset_confirm_titre"), rappel,
    t("exercices.points_faibles.reset_tout"), "btn-warning",
    () => {
      _exPendingResetMsg = true;
      _exBilanCopie = false;
      socket.emit("exercice_stats_reset", { scope: "all", locale: i18n.locale() });
    },
  );
}

function exResetGroupConfirm(groupId) {
  const nom = _exGroupIdToName[groupId];
  if (nom === undefined) return;
  const rappel = _exBilanCopie ? "" : t("exercices.points_faibles.reset_confirm_rappel");
  _exModalCustom(
    t("exercices.points_faibles.reset_confirm_titre"), rappel,
    t("exercices.points_faibles.reset_groupe"), "btn-warning",
    () => {
      _exPendingResetMsg = true;
      _exBilanCopie = false;
      socket.emit("exercice_stats_reset", { scope: "group", groupe: nom, locale: i18n.locale() });
    },
  );
}

// Remise à zéro d'UNE seule ligne (issue #449) — ne touche ni aux autres
// lignes ni à la ligne elle-même (ses coups restent dans Mes lignes) ; la
// confirmation nomme la ligne (son libellé condensé, voir _line_label côté
// Python). Une ligne remise à zéro redevient "jamais jouée" — voir
// ExerciceStats.reset/line_ever_played.
function exResetLineConfirm(source, label) {
  const rappel = _exBilanCopie ? "" : t("exercices.points_faibles.reset_confirm_rappel");
  _exModalCustom(
    t("exercices.points_faibles.reset_confirm_titre"),
    (rappel ? rappel + "\n" : "") + t("exercices.points_faibles.reset_ligne_nom", { label }),
    t("exercices.points_faibles.reset_ligne"), "btn-warning",
    () => {
      _exPendingResetMsg = true;
      _exBilanCopie = false;
      socket.emit("exercice_stats_reset", { scope: "line", source, locale: i18n.locale() });
    },
  );
}

function _exBilanPeriodeHtml(resetAt) {
  if (resetAt) {
    const d = new Date(resetAt);
    const fmt = isNaN(d) ? resetAt : d.toLocaleString(i18n.locale());
    return esc(t("exercices.points_faibles.periode_depuis", { date: fmt }));
  }
  return esc(t("exercices.points_faibles.periode_jamais"));
}

function exRenderBilan(data) {
  const periodeEl = document.getElementById("ex-wp-periode");
  if (periodeEl) periodeEl.innerHTML = _exBilanPeriodeHtml(data.reset_at);

  const groupsEl = document.getElementById("ex-wp-groups");
  if (!groupsEl) return;
  groupsEl.innerHTML = "";
  if (!data.groups || !data.groups.length) {
    groupsEl.innerHTML = `<div style="color:#556; font-size:0.85rem;">${esc(t("exercices.points_faibles.aucune_ligne"))}</div>`;
    return;
  }
  data.groups.forEach(g => {
    const groupId = _exGroupSlug(g.nom);
    _exGroupIdToName[groupId] = g.nom;
    const groupTxt = esc(t("exercices.groupe.stats", {
      played: g.played, flawless: g.flawless, duree: _exFormatDuree(g.avg_duration_sec),
    }));
    const wrap = document.createElement("div");
    wrap.style.cssText = "padding:6px 0; border-bottom:1px solid #0f3460;";
    const header = document.createElement("div");
    header.style.cssText = "display:flex; justify-content:space-between; align-items:center; gap:8px;";
    header.innerHTML = `
      <span style="color:#e0e0e0; font-size:0.85rem;"><b>${esc(g.nom)}</b> — ${groupTxt}</span>
      <span style="display:flex; gap:6px; flex-shrink:0;">
        <button class="btn" style="margin:0; padding:4px 8px; font-size:0.72rem; background:#0f3460;"
          onclick="exCopyGroupBilan('${groupId}')" data-i18n-title="exercices.points_faibles.copier"
          title="${esc(t("exercices.points_faibles.copier"))}">📋</button>
        <button class="btn" style="margin:0; padding:4px 8px; font-size:0.72rem; background:#5a2a2a;"
          onclick="exResetGroupConfirm('${groupId}')">${esc(t("exercices.points_faibles.reset_groupe"))}</button>
      </span>`;
    wrap.appendChild(header);
    (g.lines || []).forEach(l => wrap.appendChild(_exRenderLigneBilan(l)));
    groupsEl.appendChild(wrap);
  });
}

// Entrée condensée d'UNE ligne personnelle dans le bilan (issue #448) —
// réussites/essais + les 5 erreurs les plus fréquentes, une par ligne de
// texte ; chaque erreur se déplie au clic pour montrer une miniature de la
// position (réutilise _exMiniBoardSvg, voir ligne ~8663).
function _exRenderLigneBilan(l) {
  const row = document.createElement("div");
  row.style.cssText = "margin:4px 0 6px 14px;";
  const statsTxt = esc(t("exercices.ligne.stats", { flawless: l.flawless, played: l.played }));
  const head = document.createElement("div");
  head.style.cssText = "color:#cdd; font-size:0.8rem; display:flex; justify-content:space-between; align-items:flex-start; gap:8px;";
  const headTxt = document.createElement("span");
  headTxt.style.cssText = "flex:1 1 auto; min-width:0;";
  headTxt.innerHTML = `<b>${esc(l.label)}</b> — ${statsTxt}`;
  head.appendChild(headTxt);
  const resetBtn = document.createElement("button");
  resetBtn.className = "btn";
  // Bouton compact à droite : ne doit jamais hériter de .btn (display:block;
  // width:100%), sinon il écrase le texte de la ligne dans une colonne étroite
  // (issue #453 — même défaut que #447) — flex:0 0 auto + width:auto en priorité
  // sur .btn via le style inline, même motif que le bouton 📋 d'en-tête de groupe
  // ci-dessous (ligne ~9089).
  resetBtn.style.cssText = "display:inline-flex; align-items:center; justify-content:center; flex:0 0 auto; width:auto; margin:0; padding:0.2em 0.4em; font-size:0.85rem; line-height:1; background:#5a2a2a;";
  resetBtn.textContent = "🗑";
  resetBtn.title = t("exercices.points_faibles.reset_ligne");
  resetBtn.setAttribute("data-i18n-title", "exercices.points_faibles.reset_ligne");
  resetBtn.addEventListener("click", () => exResetLineConfirm(l.source, l.label));
  head.appendChild(resetBtn);
  row.appendChild(head);

  if (!l.top_errors || !l.top_errors.length) {
    const ok = document.createElement("div");
    ok.style.cssText = "color:#4caf50; font-size:0.74rem; margin-top:2px;";
    ok.textContent = t("exercices.ligne.aucune_erreur");
    row.appendChild(ok);
  } else {
    l.top_errors.forEach(err => {
      const mauvais = err.count > 1
        ? t("exercices.bilan.mauvais_coup_fois", { san: sanToLang(err.wrong_san), count: err.count })
        : sanToLang(err.wrong_san);
      const erreurTxt = t("exercices.ligne.erreur", {
        move_no: err.move_no, attendu: sanToLang(err.expected_san), mauvais,
      });
      const errRow = document.createElement("div");
      errRow.className = "ex-wp-err-row";
      errRow.style.cssText = "cursor:pointer; color:#8aa; font-size:0.76rem; padding:2px 0; user-select:none;";
      errRow.textContent = "▸ " + erreurTxt;
      errRow.addEventListener("click", () => {
        const next = errRow.nextElementSibling;
        if (next && next.classList.contains("ex-wp-err-board")) {
          const showing = next.style.display === "none";
          next.style.display = showing ? "block" : "none";
          errRow.textContent = (showing ? "▾ " : "▸ ") + erreurTxt;
          return;
        }
        const boardEl = document.createElement("div");
        boardEl.className = "ex-wp-err-board";
        boardEl.style.cssText = "margin:4px 0 4px 10px;";
        boardEl.innerHTML = _exMiniBoardSvg(err.path_uci);
        errRow.insertAdjacentElement("afterend", boardEl);
        errRow.textContent = "▾ " + erreurTxt;
      });
      row.appendChild(errRow);
    });
  }

  // « Bons coups aussi » (issue #450) — à part, de façon discrète (atténués,
  // en italique), jamais mélangés aux erreurs ci-dessus.
  if (l.top_goods && l.top_goods.length) {
    l.top_goods.forEach(g => {
      const joue = g.count > 1
        ? t("exercices.bilan.coup_fois", { san: sanToLang(g.played_san), count: g.count })
        : sanToLang(g.played_san);
      const goodTxt = t("exercices.ligne.bon_coup_aussi", {
        move_no: g.move_no, attendu: sanToLang(g.expected_san), joue,
      });
      const goodRow = document.createElement("div");
      goodRow.style.cssText = "color:#789; font-size:0.72rem; padding:2px 0; font-style:italic; opacity:0.8;";
      goodRow.textContent = "· " + goodTxt;
      row.appendChild(goodRow);
    });
  }
  return row;
}

// Construire l'échiquier de l'exercice
let _exBoardFlipped = false;
let _exBoardFlippedBuilt = null;

function exBuildBoard() {
  const board = document.getElementById("ex-board");
  if (!board) return;
  if (board.children.length && _exBoardFlippedBuilt === _exBoardFlipped) return;
  _exBoardFlippedBuilt = _exBoardFlipped;
  board.innerHTML = "";
  const rankCoord = document.getElementById("ex-coord-rank");
  if (rankCoord) {
    rankCoord.innerHTML = "";
    const ranks = _exBoardFlipped ? [0,1,2,3,4,5,6,7] : [7,6,5,4,3,2,1,0];
    ranks.forEach(r => { const s = document.createElement("span"); s.textContent = r + 1; rankCoord.appendChild(s); });
  }
  const fileCoord = document.getElementById("ex-coord-file");
  if (fileCoord) {
    fileCoord.innerHTML = "";
    const files = _exBoardFlipped ? "hgfedcba".split("") : "abcdefgh".split("");
    files.forEach(f => { const s = document.createElement("span"); s.textContent = f; fileCoord.appendChild(s); });
  }
  const rankOrder = _exBoardFlipped ? [0,1,2,3,4,5,6,7] : [7,6,5,4,3,2,1,0];
  const fileOrder = _exBoardFlipped ? [7,6,5,4,3,2,1,0] : [0,1,2,3,4,5,6,7];
  for (const rank of rankOrder) {
    for (const file of fileOrder) {
      const sq = document.createElement("div");
      sq.className = `square ${(rank + file) % 2 === 1 ? "light" : "dark"}`;
      sq.id = `ex-sq-${file}-${rank}`;
      board.appendChild(sq);
    }
  }
}

function exRenderBoard(fen, from, to) {
  exBuildBoard();
  const grid = fenToBoard(fen);
  const files = "abcdefgh";
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const id = `${file}-${rank}`;
      const sq = document.getElementById(`ex-sq-${id}`);
      if (!sq) continue;
      const piece = grid[id];
      sq.innerHTML = piece ? (PIECES[piece] || esc(piece)) : "";
      sq.className = `square ${(rank + file) % 2 === 1 ? "light" : "dark"}`;
      if (from && id === from) sq.classList.add("last-move-from");
      if (to   && id === to)   sq.classList.add("last-move-to");
    }
  }
}

// ── Traduction SAN selon la langue courante ───────────────────────────────────

const _SAN_PIECES_FR = { K: "Roi",   Q: "Dame",  R: "Tour",    B: "Fou",    N: "Cavalier" };
const _SAN_PIECES_EN = { K: "King",  Q: "Queen", R: "Rook",    B: "Bishop", N: "Knight"   };
const _SAN_PIECES_DE = { K: "König", Q: "Dame",  R: "Turm",    B: "Läufer", N: "Springer" };

const _SAN_LANG = {
  fr: { pieces: _SAN_PIECES_FR, pawn: "pion",    longCastle: "Grand roque",   shortCastle: "Petit roque",    takes: " prend en ", to: " en ",   check: " échec",  mate: " mat"       },
  en: { pieces: _SAN_PIECES_EN, pawn: "pawn",    longCastle: "Long castling", shortCastle: "Short castling", takes: " takes ",    to: " to ",   check: " check",  mate: " checkmate" },
  de: { pieces: _SAN_PIECES_DE, pawn: "Bauer",   longCastle: "Lange Rochade", shortCastle: "Kurze Rochade",  takes: " nimmt ",    to: " nach ", check: " Schach", mate: " Schachmatt"},
};

function sanToLang(san) {
  if (!san) return san;
  const loc = i18n.locale();
  const lang = _SAN_LANG[loc] || _SAN_LANG.fr;
  const { pieces, pawn, longCastle, shortCastle, takes, to, check, mate } = lang;
  if (san.startsWith("O-O-O") || san.startsWith("0-0-0")) return longCastle  + _sanSuffix(san.slice(5), lang);
  if (san.startsWith("O-O")   || san.startsWith("0-0"))   return shortCastle + _sanSuffix(san.slice(3), lang);
  let base = san, suffix = "";
  if (base.endsWith("#"))      { suffix = mate;  base = base.slice(0, -1); }
  else if (base.endsWith("+")) { suffix = check; base = base.slice(0, -1); }
  let promo = "";
  const promoMatch = base.match(/=([QRBN])$/);
  if (promoMatch) { promo = "=" + pieces[promoMatch[1]]; base = base.slice(0, -2); }
  let piece = "";
  if (base[0] && pieces[base[0]]) { piece = pieces[base[0]]; base = base.slice(1); }
  else piece = pawn;
  const capture = base.includes("x");
  base = base.replace("x", "");
  const targetSq = base.slice(-2);
  const disambig = base.slice(0, -2);
  let result = piece;
  if (disambig) result += ` (${disambig})`;
  result += (capture ? takes : to) + targetSq;
  return result + promo + suffix;
}

function _sanSuffix(s, lang) {
  if (s.startsWith("#")) return lang.mate;
  if (s.startsWith("+")) return lang.check;
  return "";
}

// ── Surbrillance cases livre (mousedown/mouseup) ──────────────────────────────

function exHighlightSquares(uci) {
  exClearHint();
  if (!uci || uci.length < 4) return;
  const files = "abcdefgh";
  const sqFrom = document.getElementById(`ex-sq-${files.indexOf(uci[0])}-${parseInt(uci[1])-1}`);
  const sqTo   = document.getElementById(`ex-sq-${files.indexOf(uci[2])}-${parseInt(uci[3])-1}`);
  if (sqFrom) sqFrom.classList.add("ex-hint");
  if (sqTo)   sqTo.classList.add("ex-hint");
}

function exClearHint() {
  document.querySelectorAll(".ex-hint").forEach(sq => sq.classList.remove("ex-hint"));
}

function exSetSyncBtn(enabled) {
  const btn = document.getElementById("ex-btn-sync");
  if (!btn) return;
  btn.disabled  = !enabled;
  btn.style.opacity = enabled ? "1" : "0.4";
  btn.style.cursor  = enabled ? "pointer" : "not-allowed";
}

function exSetInstructions(msg) {
  const el = document.getElementById("ex-run-instructions");
  if (el) el.innerHTML = msg;
}

function exSetFeedback(msg, color, duration = 4000) {
  const fb = document.getElementById("ex-feedback");
  if (!fb) return;
  fb.textContent    = msg;
  fb.style.color    = "#fff";
  fb.style.background = color;
  fb.style.display  = "block";
  if (duration > 0) setTimeout(() => { fb.style.display = "none"; }, duration);
}

// ── Handlers socket exercices ─────────────────────────────────────────────────

let _exHumanColor = "w";  // couleur du joueur humain en exercice

socket.on("exercice_init", (data) => {
  _exLaunching = false;
  // Efface le feedback résiduel d'un exercice précédent (ex. erreur "livre
  // introuvable" ou message de fin de ligne, tous deux affichés sans
  // disparition automatique — duration 0) : sinon il reste visible au
  // retour dans un nouvel exercice même une fois la cause corrigée.
  const fbReset = document.getElementById("ex-feedback");
  if (fbReset) { fbReset.style.display = "none"; fbReset.textContent = ""; }
  exHideLineDoneCheck();
  _exHumanColor = data.human_color === "black" ? "b" : "w";
  _exBoardFlipped = data.human_color === "black";
  // Retourner l'échiquier selon la couleur du joueur
  _exBoardFlipped = data.human_color === "black";
  // Cacher spinner, montrer échiquier
  const spinner = document.getElementById("ex-spinner");
  const wrapper = document.getElementById("ex-board-wrapper");
  if (spinner) spinner.style.display = "none";
  if (wrapper) wrapper.style.display = "flex";
  const btnContinuer = document.getElementById("ex-btn-continuer");
  if (btnContinuer) btnContinuer.style.display = "none";
  exBuildBoard();
  const o = data.ouverture;
  const nomEl = document.getElementById("ex-run-nom");
  if (nomEl) nomEl.textContent = _exTitre(o);
  const varEl = document.getElementById("ex-run-variete");
  if (varEl) varEl.textContent = t("exercices.variete_n", {n: data.variete});
  const topEl = document.getElementById("ex-player-top");
  const botEl = document.getElementById("ex-player-bottom");
  if (topEl) topEl.textContent = t("exercices.adversaire_livre");
  if (botEl) botEl.textContent = data.human_color === "white" ? t("exercices.vous_blancs") : t("exercices.vous_noirs");
  const statusEl = document.getElementById("ex-run-status");
  if (statusEl) { statusEl.textContent = t("exercices.placer_pieces"); statusEl.style.color = "#ff9800"; }
  const infoEl = document.getElementById("ex-run-info");
  if (infoEl) infoEl.textContent = _exLineDesc(o);

  // En mode virtuel : sync automatique, pas besoin du bouton Synchroniser
  const syncBtn = document.getElementById("ex-btn-sync");
  if (_virtualMode) {
    if (syncBtn) syncBtn.style.display = "none";
    const statusEl2 = document.getElementById("ex-run-status");
    if (statusEl2) { statusEl2.textContent = t("common.a_votre_tour"); statusEl2.style.color = "#e0e0e0"; }
    exSetInstructions(t("exercices.cliquer_jouer_virtuel"));
  } else {
    if (syncBtn) syncBtn.style.display = "";
    exSetSyncBtn(true);
    exSetInstructions(t("exercices.instructions_debut"));
  }
});

socket.on("exercice_position", (data) => {
  _exHandlePosition(data);
});

function _exHandlePosition(data) {
  exRenderBoard(data.fen, data.from, data.to);
  if (_virtualMode && data.human_turn) {
    try {
      _chessInstance = new Chess();
      _chessInstance.load(data.fen);
    } catch(e) { _chessInstance = null; }
    _virtActivateExBoard();
  }
  const movesEl = document.getElementById("ex-run-moves-count");
  if (movesEl) movesEl.textContent = t("common.coup_num", {n: data.move_num});
  const statusEl = document.getElementById("ex-run-status");
  if (statusEl) {
    statusEl.textContent = data.human_turn ? t("common.a_votre_tour") : t("exercices.adversaire_reflechit");
    statusEl.style.color = data.human_turn ? "#e0e0e0" : "#aaa";
  }
  const bookEl = document.getElementById("ex-run-book-moves");
  if (data.human_turn) {
    if (bookEl && data.book_moves && data.book_moves.length > 0) {
      bookEl.innerHTML = "";
      data.book_moves.forEach((m, i) => {
        const span = document.createElement("span");
        const fr = sanToLang(m.san || m);
        span.textContent = (i === 0 ? "★ " : "  ") + fr;
        span.style.color  = i === 0 ? "#4caf50" : "#778";
        span.style.cursor = "pointer";
        span.style.userSelect = "none";
        span.title = m.uci || "";
        if (m.uci) {
          span.addEventListener("mousedown",  (e) => { e.preventDefault(); exHighlightSquares(m.uci); });
          span.addEventListener("mouseup",    ()  => exClearHint());
          span.addEventListener("mouseleave", ()  => exClearHint());
        }
        bookEl.appendChild(span);
        bookEl.appendChild(document.createElement("br"));
      });
    } else if (bookEl) {
      bookEl.innerHTML = `<span style="color:#556;">${t("exercices.fin_theorie")}</span>`;
    }
  }
}

let _exSyncPending = false;

socket.on("exercice_wait_position", (data) => {
  _exLaunching = false;
  _exOutOfBook = false;
  exHideLineDoneCheck();
  const btnContinuer = document.getElementById("ex-btn-continuer");
  if (btnContinuer) btnContinuer.style.display = "none";
  exRenderBoard(data.fen, null, null);
  const statusEl = document.getElementById("ex-run-status");
  if (statusEl) {
    const coupsLabel = data.move_count === 1
      ? t("exercices.coup_joue", {n: data.move_count})
      : t("exercices.coups_joues", {n: data.move_count});
    statusEl.textContent = t("exercices.reproduire_position", {moves: coupsLabel});
    statusEl.style.color = "#ff9800";
  }
  // Issue #441 : une nouvelle ligne démarre (Drill suivant, Recommencer,
  // Continuer...) — remettre le cadre d'instructions et le panneau "Coups du
  // livre" dans leur état de début de ligne, sinon le message "Bravo" et les
  // coups de la ligne précédente restent affichés pendant toute la nouvelle.
  exSetInstructions(_virtualMode ? t("exercices.cliquer_jouer_virtuel") : t("exercices.instructions_debut"));
  const bookEl = document.getElementById("ex-run-book-moves");
  if (bookEl) bookEl.innerHTML = "";
  if (_virtualMode) {
    if (!_exSyncPending) {
      _exSyncPending = true;
      setTimeout(() => { _exSyncPending = false; sendAction({type: "exercice_sync"}); }, 300);
    }
  } else {
    exSetSyncBtn(true);
  }
});

let _exOutOfBook = false;  // true = bip déjà émis, bloquer les répétitions

socket.on("exercice_move_ok", (data) => {
  _exOutOfBook = false;
  const rank = data.rank === 1 ? t("exercices.coup_principal") : t("exercices.coup_theorique", {rank: data.rank, total: data.total});
  const color = data.rank === 1 ? "#4caf50" : "#2196f3";
  exSetFeedback(`✓ ${sanToLang(data.san)} — ${rank}`, color, 2500);
});

socket.on("exercice_out_of_book", (data) => {
  const moves = data.valid_moves || (data.valid_sans || []).map(s => ({ san: s, uci: "" }));
  const statusEl = document.getElementById("ex-run-status");
  if (data.bon_coup_aussi) {
    // Issue #450 : coup différent du coup préparé mais perte quasi nulle —
    // jamais le bip/la couleur d'erreur (ce n'est pas une faute), le coup
    // préparé reste exigé pour continuer.
    exSetFeedback(t("exercices.bon_coup_aussi", {san: sanToLang(data.san), best: sanToLang(data.best_san)}), "#2196f3", 0);
    if (statusEl) { statusEl.textContent = t("exercices.bon_coup_aussi_status"); statusEl.style.color = "#2196f3"; }
  } else {
    if (!_exOutOfBook) { playBeep(); _exOutOfBook = true; }
    const validList = moves.length
      ? t("exercices.coups_valides", {list: moves.map(m => sanToLang(m.san)).join(", ")})
      : t("exercices.coup_recommande", {san: sanToLang(data.best_san)});
    exSetFeedback(t("exercices.hors_theorie", {san: sanToLang(data.san)}) + validList, "#e94560", 0);
    if (statusEl) { statusEl.textContent = t("exercices.hors_theorie_status"); statusEl.style.color = "#e94560"; }
  }
  // Afficher dans le panel coups du livre avec surbrillance mousedown
  const bookEl = document.getElementById("ex-run-book-moves");
  if (bookEl && moves.length) {
    bookEl.innerHTML = "";
    const title = document.createElement("div");
    title.style.cssText = `color:${data.bon_coup_aussi ? "#2196f3" : "#e94560"};margin-bottom:4px;`;
    title.textContent = t("exercices.coups_theoriques");
    bookEl.appendChild(title);
    moves.forEach((m, i) => {
      const span = document.createElement("span");
      span.textContent = (i === 0 ? "★ " : "  ") + sanToLang(m.san);
      span.style.color  = i === 0 ? "#4caf50" : "#778";
      span.style.cursor = "pointer";
      span.style.userSelect = "none";
      if (m.uci) {
        span.addEventListener("mousedown",  (e) => { e.preventDefault(); exHighlightSquares(m.uci); });
        span.addEventListener("mouseup",    ()  => exClearHint());
        span.addEventListener("mouseleave", ()  => exClearHint());
      }
      bookEl.appendChild(span);
      bookEl.appendChild(document.createElement("br"));
    });
  }
});



socket.on("exercice_adv_move", (data) => {
  if (data.fen) exRenderBoard(data.fen, data.from || null, data.to || null);
  const statusEl = document.getElementById("ex-run-status");
  if (statusEl) { statusEl.textContent = t("exercices.deplacer_piece"); statusEl.style.color = "#aac4e0"; }
  exSetFeedback(t("exercices.adversaire_joue", {san: sanToLang(data.san)}), "#aac4e0", 2000);
});

socket.on("exercice_synced", (data) => {
  const statusEl = document.getElementById("ex-run-status");
  if (statusEl) { statusEl.textContent = t("exercices.synced_status"); statusEl.style.color = "#4caf50"; }
  exSetFeedback(t("exercices.synced_feedback"), "#4caf50", 2500);
  exSetSyncBtn(false);
  // En mode virtuel : activer les clics sur l'échiquier exercices
  if (_virtualMode) {
    const turn = data.turn || "w";
    // Initialiser chess.js
    try {
      _chessInstance = new Chess();
      _chessInstance.load(data.fen.includes(" ") ? data.fen : data.fen + ` ${turn} - - 0 1`);
    } catch(e) { _chessInstance = null; }
    // Forcer rebuild avec _exBoardFlipped correct en resetant le tracker
    _exBoardFlippedBuilt = null;
    const shortFen = data.fen.includes(" ") ? data.fen.split(" ")[0] : data.fen;
    exRenderBoard(shortFen, null, null);
    _virtActivateExBoard();
  }
  if (!_virtualMode) {
    exSetInstructions(t("exercices.instructions_synced"));
  }
});

socket.on("exercice_sync_error", (data) => {
  exSetFeedback(`⚠ ${_i18nMsg(data)}`, "#e94560", 0);
  const statusEl = document.getElementById("ex-run-status");
  if (statusEl) {
    statusEl.textContent = data.status_key ? t(data.status_key) : t("exercices.sync_error_status");
    statusEl.style.color = "#e94560";
  }
  exSetSyncBtn(data.show_sync_btn !== false);
});

socket.on("exercice_end_of_line", (data) => {
  const nbCoups = data.moves;
  const feedbackKey = nbCoups === 1 ? "exercices.end_of_line_feedback_un" : "exercices.end_of_line_feedback";
  exSetFeedback(t(feedbackKey, {n: nbCoups}), "#4caf50", 0);
  const statusEl = document.getElementById("ex-run-status");
  if (statusEl) { statusEl.textContent = t("exercices.end_of_line_status"); statusEl.style.color = "#4caf50"; }
  exSetSyncBtn(false);
  const btnContinuer = document.getElementById("ex-btn-continuer");
  if (btnContinuer) btnContinuer.style.display = data.can_continue ? "block" : "none";
  let instr = t("exercices.instructions_fin_titre") + "<br>" +
    (data.can_continue ? t("exercices.instructions_fin_continuer") : t("exercices.instructions_fin_restart"));
  if (data.bilan) instr += _exBilanLigneHtml(data.bilan);
  exSetInstructions(instr);
  exShowLineDoneCheck();
});

// Grand V translucide superposé à l'échiquier en fin de ligne (issue #448,
// point 5) — Alain reste concentré sur l'échiquier et ne voit pas toujours
// le message "Bravo" du cadre d'instructions en haut à gauche. Disparaît
// tout seul après un court instant, ou au plus tard au début de la ligne
// suivante (exercice_wait_position/exercice_init ci-dessous) ; jamais de
// pointer-events, donc ne bloque jamais le moindre clic sur l'échiquier.
let _exLineDoneCheckTimer = null;

function exShowLineDoneCheck() {
  const el = document.getElementById("ex-line-done-check");
  if (!el) return;
  el.classList.add("visible");
  if (_exLineDoneCheckTimer) clearTimeout(_exLineDoneCheckTimer);
  _exLineDoneCheckTimer = setTimeout(exHideLineDoneCheck, 1800);
}

function exHideLineDoneCheck() {
  if (_exLineDoneCheckTimer) { clearTimeout(_exLineDoneCheckTimer); _exLineDoneCheckTimer = null; }
  const el = document.getElementById("ex-line-done-check");
  if (el) el.classList.remove("visible");
}

// Bilan de fin de ligne (issue #442) — erreurs/essais de CE passage,
// affiché dans le cadre de fin existant (exercice_end_of_line ci-dessus).
// data.bilan absent (catalogue Polyglot) : rien n'est affiché.
function _exBilanLigneHtml(bilan) {
  let html = `<br><br><b>${esc(t("exercices.bilan_ligne.titre"))}</b><br>`;
  if (!bilan.errors || !bilan.errors.length) {
    html += esc(t("exercices.bilan_ligne.sans_faute"));
  } else {
    html += bilan.errors.map(e => {
      const mauvais = e.wrong_sans.map(sanToLang).join(", ");
      return esc(t("exercices.bilan_ligne.erreur", {
        san: sanToLang(e.expected_san), n: e.attempts - 1, mauvais,
      }));
    }).join("<br>");
  }
  // « Bons coups aussi » (issue #450) — affichés à part, de façon discrète
  // (atténués), jamais mélangés aux erreurs ci-dessus ; utile notamment sur
  // échiquier physique, où rien ne les distingue visuellement d'une vraie
  // erreur pendant la ligne (même absence de bip/LED dans les deux cas).
  if (bilan.goods && bilan.goods.length) {
    html += `<br><span style="opacity:0.65;font-style:italic;">` +
      bilan.goods.map(g => {
        const joue = g.good_sans.map(sanToLang).join(", ");
        return esc(t("exercices.bilan_ligne.bon_coup_aussi", {
          san: sanToLang(g.expected_san), n: g.good_sans.length, joue,
        }));
      }).join("<br>") + `</span>`;
  }
  return html;
}

socket.on("exercice_free_mode", (data) => {
  const btnContinuer = document.getElementById("ex-btn-continuer");
  if (btnContinuer) btnContinuer.style.display = "none";
  exSetFeedback(t("exercices.theorie_terminee"), "#2196f3", 0);
  const statusEl = document.getElementById("ex-run-status");
  if (statusEl) { statusEl.textContent = t("exercices.partie_libre"); statusEl.style.color = "#2196f3"; }
  exSetInstructions(t("exercices.theorie_description"));
  if (data.fen) exRenderBoard(data.fen);
});

socket.on("exercice_free_gameover", (data) => {
  const reasonMsg = _i18nMsg(data, "reason", "reason_key") || t("exercices.partie_terminee");
  exSetFeedback(reasonMsg, "#e57373", 0);
  const statusEl = document.getElementById("ex-run-status");
  if (statusEl) { statusEl.textContent = t("exercices.partie_terminee"); statusEl.style.color = "#e57373"; }
  exSetInstructions(`<b>${esc(reasonMsg)}</b><br>${t("exercices.recommencer_instruction")}`);
});

socket.on("exercice_back", () => {
  // Retour à l'écran de sélection — déjà géré par app_state
});

socket.on("position_error", (data) => {
  const exScreen = document.getElementById("screen-exercice-running");
  if (exScreen && exScreen.style.display !== "none") {
    // Exercice : pas de cases rouges — les LEDs suffisent
    return;
  }
  const laboScreen = document.getElementById("screen-labo");
  if (laboScreen && laboScreen.style.display !== "none") {
    laboRenderBoardWithErrors(data.expected_fen, data.physical_fen);
  } else {
    renderBoardWithErrors(data.expected_fen, data.physical_fen);
  }
});


// ── Échiquier cliquable (mode virtuel) ───────────────────────────────────────

let _virtSelected   = null;   // case sélectionnée : "e2e4" format file-rank ex "4-1"
let _virtLegalDests = [];     // cases destination légales pour la pièce sélectionnée
let _chessInstance  = null;   // instance chess.js pour calcul des coups légaux

// Préférence affichage coups légaux — défaut OFF, persisté dans localStorage
let _virtShowLegal  = localStorage.getItem("niclink_show_legal") === "true";

function virtSaveLegalPref(enabled) {
  _virtShowLegal = enabled;
  localStorage.setItem("niclink_show_legal", enabled ? "true" : "false");
  const lbl = document.getElementById("cfg-show-legal-label");
  if (lbl) lbl.textContent = t(enabled ? "common.active" : "common.desactive");
}

// Initialise la checkbox depuis localStorage au chargement de la config
function _virtInitLegalCheckbox() {
  const chk = document.getElementById("cfg-show-legal");
  const lbl = document.getElementById("cfg-show-legal-label");
  if (chk) chk.checked = _virtShowLegal;
  if (lbl) lbl.textContent = t(_virtShowLegal ? "common.active" : "common.desactive");
}

// Initialise chess.js avec le FEN courant
function _virtInitChess(fen) {
  try {
    _chessInstance = new Chess(fen + " w - - 0 1");
  } catch(e) {
    // FEN complet (avec tour, roque, etc.)
    try { _chessInstance = new Chess(fen); } catch(e2) { _chessInstance = null; }
  }
}

// Convertit coordonnées internes "file-rank" (ex "4-1") en notation algébrique "e2"
function _coordToAlg(coord) {
  const [file, rank] = coord.split("-").map(Number);
  return "abcdefgh"[file] + (rank + 1);
}

// Convertit notation algébrique "e2" en coordonnées internes "4-1"
function _algToCoord(alg) {
  const file = "abcdefgh".indexOf(alg[0]);
  const rank  = parseInt(alg[1]) - 1;
  return `${file}-${rank}`;
}

// Retourne les destinations légales (coords internes) pour une case algébrique
function _virtGetLegalDests(fromAlg) {
  if (!_chessInstance) return [];
  const moves = _chessInstance.moves({ square: fromAlg, verbose: true });
  return moves.map(m => _algToCoord(m.to));
}

// Vérifie si un coup est une promotion
function _virtIsPromotion(fromAlg, toAlg) {
  if (!_chessInstance) return false;
  const moves = _chessInstance.moves({ square: fromAlg, verbose: true });
  return moves.some(m => m.to === toAlg && m.flags.includes("p"));
}

// Affiche le dialog de promotion et retourne la pièce choisie via callback
function _virtAskPromotion(callback) {
  const pieces = [
    { uci: "q", label: t("pieces.dame") },
    { uci: "r", label: t("pieces.tour") },
    { uci: "b", label: t("pieces.fou") },
    { uci: "n", label: t("pieces.cavalier") },
  ];
  // Créer un overlay simple
  const overlay = document.createElement("div");
  overlay.id = "virt-promo-overlay";
  overlay.style.cssText = "position:fixed;inset:0;background:rgba(0,0,0,0.7);z-index:300;display:flex;align-items:center;justify-content:center;";
  const box = document.createElement("div");
  box.style.cssText = "background:#16213e;border:1px solid #e94560;border-radius:10px;padding:24px;display:flex;gap:16px;";
  pieces.forEach(p => {
    const btn = document.createElement("button");
    btn.textContent = p.label;
    btn.style.cssText = "background:#0f3460;color:white;border:1px solid #333;border-radius:6px;padding:12px 18px;font-size:1.2rem;cursor:pointer;";
    btn.onclick = () => { document.body.removeChild(overlay); callback(p.uci); };
    box.appendChild(btn);
  });
  overlay.appendChild(box);
  document.body.appendChild(overlay);
}

// Nettoie les highlights virtuels
function _virtClearHighlights() {
  document.querySelectorAll(".virt-selected, .virt-legal, .virt-legal-capture").forEach(sq => {
    sq.classList.remove("virt-selected", "virt-legal", "virt-legal-capture");
  });
}

// Active/désactive les handlers clic sur l'échiquier
function _virtActivateBoard() {
  const board = document.getElementById("board");
  if (!board) return;
  board.addEventListener("click", _virtOnSquareClick);
}

function _virtDeactivateBoard() {
  const board = document.getElementById("board");
  if (!board) return;
  board.removeEventListener("click", _virtOnSquareClick);
  _virtClearHighlights();
  _virtSelected = null;
  _virtLegalDests = [];
}

// Handler principal — clic sur une case
function _virtOnSquareClick(e) {
  const sq = e.target.closest(".square");
  if (!sq) return;

  const coord = sq.id.replace("sq-", ""); // ex "4-1"
  const alg   = _coordToAlg(coord);       // ex "e2"

  if (_virtSelected === null) {
    // ── Premier clic : sélectionner une pièce ──
    if (!_chessInstance) return;
    const piece = _chessInstance.get(alg);
    if (!piece) return;
    // Vérifier que c'est bien la pièce du joueur dont c'est le tour
    if (piece.color !== _chessInstance.turn()) return;

    const dests = _virtGetLegalDests(alg);
    if (dests.length === 0) return;  // pièce clouée ou sans coup légal

    _virtSelected   = coord;
    _virtLegalDests = dests;

    // Highlights
    _virtClearHighlights();
    sq.classList.add("virt-selected");
    if (_virtShowLegal) {
      dests.forEach(destCoord => {
        const destSq = document.getElementById(`sq-${destCoord}`);
        if (!destSq) return;
        const destAlg = _coordToAlg(destCoord);
        const hasPiece = _chessInstance.get(destAlg);
        destSq.classList.add(hasPiece ? "virt-legal-capture" : "virt-legal");
      });
    }

  } else {
    // ── Deuxième clic ──
    if (coord === _virtSelected) {
      // Désélectionner
      _virtClearHighlights();
      _virtSelected   = null;
      _virtLegalDests = [];
      return;
    }

    if (_virtLegalDests.includes(coord)) {
      // Coup légal — envoyer
      const fromAlg = _coordToAlg(_virtSelected);
      const toAlg   = _coordToAlg(coord);
      const uci     = fromAlg + toAlg;

      _virtClearHighlights();
      _virtSelected   = null;
      _virtLegalDests = [];

      if (_virtIsPromotion(fromAlg, toAlg)) {
        _virtAskPromotion(promo => {
          socket.emit("virtual_move", { uci: uci + promo });
        });
      } else {
        socket.emit("virtual_move", { uci: uci });
      }

    } else {
      // Clic sur une autre pièce — changer la sélection
      const piece = _chessInstance ? _chessInstance.get(alg) : null;
      if (piece && piece.color === _chessInstance.turn()) {
        _virtClearHighlights();
        _virtSelected   = null;
        _virtLegalDests = [];
        // Re-sélectionner
        _virtOnSquareClick(e);
      } else {
        // Clic invalide — désélectionner
        _virtClearHighlights();
        _virtSelected   = null;
        _virtLegalDests = [];
      }
    }
  }
}

function _virtActivateExBoard() {
  const board = document.getElementById("ex-board");
  if (!board) return;
  board.removeEventListener("click", _virtOnExSquareClick);
  board.addEventListener("click", _virtOnExSquareClick);
}

function _virtDeactivateExBoard() {
  const board = document.getElementById("ex-board");
  if (!board) return;
  board.removeEventListener("click", _virtOnExSquareClick);
  _virtClearExHighlights();
  _virtSelected   = null;
  _virtLegalDests = [];
}

function _virtClearExHighlights() {
  document.querySelectorAll("#ex-board .virt-selected, #ex-board .virt-legal, #ex-board .virt-legal-capture")
    .forEach(sq => sq.classList.remove("virt-selected", "virt-legal", "virt-legal-capture"));
}

function _virtOnExSquareClick(e) {
  const sq = e.target.closest(".square");
  if (!sq) return;
  // ex-board utilise des IDs différents — format "ex-sq-FILE-RANK"
  if (!sq.id.startsWith("ex-sq-")) return;
  const idParts = sq.id.replace("ex-sq-", "").split("-");
  const coord   = idParts[0] + "-" + idParts[1];
  const alg     = _coordToAlg(coord);

  if (_virtSelected === null) {
    if (!_chessInstance) return;
    const piece = _chessInstance.get(alg);
    if (!piece || piece.color !== _exHumanColor) return;
    const dests = _virtGetLegalDests(alg);
    if (dests.length === 0) return;
    _virtSelected   = coord;
    _virtLegalDests = dests;
    _virtClearExHighlights();
    sq.classList.add("virt-selected");
    if (_virtShowLegal) {
      dests.forEach(destCoord => {
        const destSq = document.getElementById(`ex-sq-${destCoord}`);
        if (!destSq) return;
        const hasPiece = _chessInstance.get(_coordToAlg(destCoord));
        destSq.classList.add(hasPiece ? "virt-legal-capture" : "virt-legal");
      });
    }
  } else {
    if (coord === _virtSelected) {
      _virtClearExHighlights(); _virtSelected = null; _virtLegalDests = []; return;
    }
    if (_virtLegalDests.includes(coord)) {
      const fromAlg = _coordToAlg(_virtSelected);
      const toAlg   = _coordToAlg(coord);
      const uci     = fromAlg + toAlg;
      _virtClearExHighlights(); _virtSelected = null; _virtLegalDests = [];
      if (_virtIsPromotion(fromAlg, toAlg)) {
        _virtAskPromotion(promo => socket.emit("virtual_move", { uci: uci + promo }));
      } else {
        socket.emit("virtual_move", { uci: uci });
      }
    } else {
      const piece = _chessInstance ? _chessInstance.get(alg) : null;
      if (piece && piece.color === _chessInstance.turn()) {
        _virtClearExHighlights(); _virtSelected = null; _virtLegalDests = [];
        _virtOnExSquareClick(e);
      } else {
        _virtClearExHighlights(); _virtSelected = null; _virtLegalDests = [];
      }
    }
  }
}
function _virtActivateLaboBoard() {
  const board = document.getElementById("labo-board");
  if (!board) return;
  board.removeEventListener("click", _virtOnLaboSquareClick);
  board.addEventListener("click", _virtOnLaboSquareClick);
}

function _virtDeactivateLaboBoard() {
  const board = document.getElementById("labo-board");
  if (!board) return;
  board.removeEventListener("click", _virtOnLaboSquareClick);
  _virtClearLaboHighlights();
  _virtSelected   = null;
  _virtLegalDests = [];
}

function _virtClearLaboHighlights() {
  document.querySelectorAll("#labo-board .virt-selected, #labo-board .virt-legal, #labo-board .virt-legal-capture")
    .forEach(sq => sq.classList.remove("virt-selected", "virt-legal", "virt-legal-capture"));
}

function _virtOnLaboSquareClick(e) {
  const sq = e.target.closest(".square");
  if (!sq || !sq.id.startsWith("labo-sq-")) return;
  const coord = sq.id.replace("labo-sq-", "");
  const alg   = _coordToAlg(coord);

  if (_virtSelected === null) {
    if (!_chessInstance) return;
    const piece = _chessInstance.get(alg);
    if (!piece || piece.color !== _chessInstance.turn()) return;
    const dests = _virtGetLegalDests(alg);
    if (dests.length === 0) return;
    _virtSelected   = coord;
    _virtLegalDests = dests;
    _virtClearLaboHighlights();
    sq.classList.add("virt-selected");
    if (_virtShowLegal) {
      dests.forEach(destCoord => {
        const destSq = document.getElementById(`labo-sq-${destCoord}`);
        if (!destSq) return;
        const hasPiece = _chessInstance.get(_coordToAlg(destCoord));
        destSq.classList.add(hasPiece ? "virt-legal-capture" : "virt-legal");
      });
    }
  } else {
    if (coord === _virtSelected) {
      _virtClearLaboHighlights(); _virtSelected = null; _virtLegalDests = []; return;
    }
    if (_virtLegalDests.includes(coord)) {
      const fromAlg = _coordToAlg(_virtSelected);
      const toAlg   = _coordToAlg(coord);
      const uci     = fromAlg + toAlg;
      _virtClearLaboHighlights(); _virtSelected = null; _virtLegalDests = [];
      if (_virtIsPromotion(fromAlg, toAlg)) {
        _virtAskPromotion(promo => socket.emit("virtual_move", { uci: uci + promo }));
      } else {
        socket.emit("virtual_move", { uci: uci });
      }
    } else {
      const piece = _chessInstance ? _chessInstance.get(alg) : null;
      if (piece && piece.color === _chessInstance.turn()) {
        _virtClearLaboHighlights(); _virtSelected = null; _virtLegalDests = [];
        _virtOnLaboSquareClick(e);
      } else {
        _virtClearLaboHighlights(); _virtSelected = null; _virtLegalDests = [];
      }
    }
  }
}

function _virtSyncChess(fen) {
  if (!_virtualMode) return;
  try {
    _chessInstance = new Chess();
    // Charger depuis le FEN complet si possible
    if (!_chessInstance.load(fen)) {
      // FEN partiel — reconstruire
      _chessInstance = new Chess(fen + " w - - 0 1");
    }
  } catch(e) {
    _chessInstance = null;
  }
}

// ── Échiquier cliquable des problèmes Lichess en mode virtuel (issue #364) ──
//
// Même principe que le bloc "Échiquier cliquable (mode virtuel)" ci-dessus
// (clic en deux temps, dialog de promotion, classes CSS .virt-selected/
// .virt-legal/.virt-legal-capture déjà injectées plus bas) mais SANS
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

// Styles CSS pour les highlights virtuels — injectés une seule fois
(function _virtInjectStyles() {
  const style = document.createElement("style");
  style.textContent = `
    .virt-selected        { background: #7fc97f !important; cursor: grab; }
    .virt-legal::after    { content:''; position:absolute; width:30%; height:30%; background:rgba(0,0,0,0.25); border-radius:50%; pointer-events:none; }
    .virt-legal-capture   { box-shadow: inset 0 0 0 4px rgba(0,0,0,0.35) !important; cursor: pointer; }
    .virt-legal           { cursor: pointer; }
  `;
  document.head.appendChild(style);
})();

// Hook sur les events SocketIO existants pour maintenir chess.js à jour
const _origMoveHandler = null;
socket.on("init", (data) => {
  if (!_virtualMode) return;
  _virtSyncChess(data.fen || "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
  _virtActivateBoard();
});

socket.on("virtual_move_illegal", (data) => {
  showToast("Coup illégal : " + (data.uci || ""), "warning");
});

// ── Classeur de session ──────────────────────────────────────────────────────

let _basket       = [];   // [{label}] — miroir côté JS
let _basketN      = 0;    // compteur d'itération global
let _basketSource = "";   // source courante (Pedagogique, HH, Retrans, Labo)

function _basketLabel() {
  const now = new Date();
  const HH = String(now.getHours()).padStart(2, "0");
  const MM = String(now.getMinutes()).padStart(2, "0");
  const SS = String(now.getSeconds()).padStart(2, "0");
  _basketN++;
  return `${_basketSource || "Partie"}_${HH}_${MM}_${SS}_${_basketN}.pgn`;
}

function _buildPgnForBasket() {
  if (!reviewMoves.length) return "";
  // Issue #345 : Blancs/Noirs lus selon l'orientation réelle de l'échiquier.
  const names  = _reviewWhiteBlackFromTopBottom();
  const white  = names.white || t("config.blancs");
  const black  = names.black || t("config.noirs");
  const result = document.getElementById("gameover-result")?.textContent.trim() || "*";
  let pgn = `[White "${white}"]\n[Black "${black}"]\n[Result "${result}"]\n\n`;
  for (let i = 0; i < reviewMoves.length; i++) {
    const m = reviewMoves[i];
    if (m.color === "white") pgn += `${Math.floor(i / 2) + 1}. `;
    pgn += m.san + " ";
  }
  return pgn.trimEnd() + " " + result;
}

function basketAdd() {
  const pgn = _buildPgnForBasket();
  if (!pgn) { afficherToast(t("toast.aucune_partie"), "warning"); return; }
  socket.emit("basket_add", { label: _basketLabel(), pgn });
}

function basketAddRetrans() {
  if (!_retransMoves.length) { afficherToast(t("toast.aucun_coup"), "warning"); return; }
  const white  = _retransWhite || t("config.blancs");
  const black  = _retransBlack || t("config.noirs");
  const result = _retransResult || "*";
  let pgn = `[White "${white}"]\n[Black "${black}"]\n[Result "${result}"]\n\n`;
  for (let i = 0; i < _retransMoves.length; i++) {
    if (i % 2 === 0) pgn += `${Math.floor(i / 2) + 1}. `;
    pgn += _retransMoves[i] + " ";
  }
  pgn = pgn.trimEnd() + " " + result;
  _basketSource = "Retrans";
  socket.emit("basket_add", { label: _basketLabel(), pgn });
}

const _BASKET_SOURCE_COLORS = {
  Pedagogique: "#e94560",
  HH:          "#7a9aee",
  Retrans:     "#c47820",
  Labo:        "#4aaa8a",
  Analyse:     "#9ab8d8",
};

function _basketOptionColor(label) {
  const prefix = label.split("_")[0];
  return _BASKET_SOURCE_COLORS[prefix] || "#e0e0e0";
}

function _renderBasketSelects() {
  const empty = _basket.length === 0;
  document.querySelectorAll(".basket-select").forEach(sel => {
    const labelEl = sel.querySelector(".basket-sel-label");
    const listEl  = sel.querySelector(".basket-sel-list");
    if (!labelEl || !listEl) return;
    listEl.style.display = "none";
    if (empty) {
      sel.dataset.value = "";
      labelEl.textContent = t("common.corbeille_vide");
      labelEl.style.color = "#556";
      listEl.innerHTML = "";
      sel.style.opacity = "0.45";
      sel.style.pointerEvents = "none";
    } else {
      const cur = sel.dataset.value;
      const curIdx = _basket.findIndex((_, i) => String(i) === cur);
      const selIdx = curIdx >= 0 ? curIdx : 0;
      sel.dataset.value = String(selIdx);
      labelEl.textContent = _basket[selIdx].label;
      labelEl.style.color = "#1a2a3a";
      listEl.innerHTML = _basket.map((e, i) =>
        `<div class="basket-sel-opt" data-value="${i}"
          style="color:${_basketOptionColor(e.label)};padding:5px 8px;cursor:pointer;font-size:0.82rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;"
          onmouseover="this.style.background='#2a3a4a'" onmouseout="this.style.background=''"
        >${esc(e.label)}</div>`
      ).join("");
      sel.style.opacity = "1";
      sel.style.pointerEvents = "";
    }
  });
  document.querySelectorAll(".basket-load-btn").forEach(btn => {
    btn.disabled = empty;
  });
}

function _initBasketSelects() {
  document.querySelectorAll(".basket-select").forEach(sel => {
    const listEl = sel.querySelector(".basket-sel-list");
    if (!listEl) return;
    sel.addEventListener("click", (e) => {
      e.stopPropagation();
      const isOpen = listEl.style.display !== "none";
      document.querySelectorAll(".basket-sel-list").forEach(l => l.style.display = "none");
      if (!isOpen) listEl.style.display = "block";
    });
    listEl.addEventListener("click", (e) => {
      e.stopPropagation();
      const opt = e.target.closest(".basket-sel-opt");
      if (!opt) return;
      const idx = parseInt(opt.dataset.value);
      if (isNaN(idx) || !_basket[idx]) return;
      sel.dataset.value = String(idx);
      const labelEl = sel.querySelector(".basket-sel-label");
      labelEl.textContent = _basket[idx].label;
      labelEl.style.color = "#1a2a3a";
      listEl.style.display = "none";
    });
  });
  document.addEventListener("click", () => {
    document.querySelectorAll(".basket-sel-list").forEach(l => l.style.display = "none");
  });
}

function basketLoadToAnalyse() {
  const sel = document.getElementById("basket-select-analyse");
  const idx = sel ? parseInt(sel.dataset.value) : -1;
  if (isNaN(idx) || idx < 0) return;
  socket.emit("basket_load", { idx });
  socket.once("basket_load_result", (data) => {
    if (data.pgn) parsePgn(data.pgn);
  });
}

function basketLoadToLabo() {
  const sel = document.getElementById("basket-select-labo");
  const idx = sel ? parseInt(sel.dataset.value) : -1;
  if (isNaN(idx) || idx < 0) return;
  socket.emit("basket_load", { idx });
  socket.once("basket_load_result", (data) => {
    if (data.pgn) laboLoadPgnText(data.pgn);
  });
}

function basketLoadToOutilsPgn() {
  const sel = document.getElementById("basket-select-outils-pgn");
  const idx = sel ? parseInt(sel.dataset.value) : -1;
  if (isNaN(idx) || idx < 0) return;
  socket.emit("basket_load", { idx });
  socket.once("basket_load_result", (data) => {
    if (!data.pgn) return;
    _outilsPgnFiles = [{ name: data.label || "classeur.pgn", content: data.pgn }];
    document.getElementById("outils-pgn-preview-list").style.display = "none";
    document.getElementById("outils-pgn-preview-list").innerHTML = "";
    document.getElementById("outils-pgn-result").style.display = "none";
    document.getElementById("outils-pgn-btn-import").style.display = "none";
    document.getElementById("outils-pgn-btn-clear").style.display = "none";
    _outilsPgnPreviewAll();
  });
}

function basketLoadToOutilsUci() {
  const sel = document.getElementById("basket-select-outils-uci");
  const idx = sel ? parseInt(sel.dataset.value) : -1;
  if (isNaN(idx) || idx < 0) return;
  socket.emit("basket_load", { idx });
  socket.once("basket_load_result", (data) => {
    if (data.pgn) document.getElementById("outils-uci-input").value = data.pgn;
  });
}

socket.on("basket_updated", (data) => {
  _basket = data.entries || [];
  _renderBasketSelects();
  if (_basket.length) afficherToast(t("toast.corbeille", {n: _basket.length}), "success");
});

// ── Retranscription ───────────────────────────────────────────────────────────

let _retransResult  = "*";
let _retransMoves   = [];
let _retransUciLine = "";
let _retransChess   = null;
let _retransWhite   = "";
let _retransBlack   = "";
let _retransResume  = false;
let _retransTab     = "partie";
let _retransCamp       = "white";
let _retransPlayerData = null;  // {mode, camp_suggere, black, white} pour re-rendre au changement de langue

// Temps restants par coup (issue #428, point 2) — convention Lichess :
// temps restant du joueur APRÈS ce coup. _retransClockValues : {str(idx
// de demi-coup): "H:MM:SS"}, uniquement les coups réellement saisis
// (jamais d'interpolation). _retransClkOpenIdx : index du champ en édition
// (un seul à la fois), ou null. _retransClkError : {idx, message} pour le
// champ en édition seulement, ou null. _retransClockWarnings : {str(idx):
// true} pour les pendules acceptées mais signalées comme impossibles
// (issue #433) — persiste après fermeture du champ, contrairement à
// _retransClkError qui ne concerne que le champ encore ouvert.
let _retransClockValues = {};
let _retransClkOpenIdx  = null;
let _retransClkError    = null;
let _retransClockWarnings = {};

// Minutes ajoutées par un arbitre, sur un coup donné et pour le joueur
// concerné (issue #434, point 2) — même motif que les pendules ci-dessus.
// _retransArbValues : {str(idx de demi-coup): {color: "white"/"black",
// minutes: int}}, uniquement les coups réellement annotés.
// _retransArbOpenIdx : index du mini-formulaire ouvert (un seul à la
// fois), ou null. _retransArbColor : couleur sélectionnée dans le
// formulaire encore ouvert (par défaut la couleur du coup lui-même).
// _retransArbError : {idx, message} pour le champ en édition seulement.
let _retransArbValues  = {};
let _retransArbOpenIdx = null;
let _retransArbColor   = "white";
let _retransArbError   = null;

// Écran de fin de retranscription (issue #406) — remplace le retour direct
// au menu après mat/pat/nulle/fin choisie. _retransEndData porte le dernier
// payload de "retranscription_saved" (résultat, fichier, PGN complet tel
// qu'écrit sur disque — jamais reconstruit côté client, pour garantir
// l'identité avec le fichier réel). _retransPendingEndScreen fait ignorer
// UNE SEULE fois le prochain app_state "menu" (celui, automatique, qui suit
// toujours la fin de session côté serveur) pour rester sur cet écran tant
// que l'utilisateur n'a pas cliqué une action.
let _retransEndData          = null;
let _retransPendingEndScreen = false;
let _retransPendingAnalysePgn  = null;
let _retransPendingCarryOver   = null;

// Position de départ (issue #401, point 2). _retransStartFen reste null
// pour la position initiale (comportement inchangé) ; sinon il porte le
// FEN choisi, déjà validé côté serveur (même route que l'éditeur, point 1).
let _retransPositionSource = "initial"; // "initial" | "fen" | "editor" | "physical"
let _retransStartFen       = null;
let _retransStartTurn      = "w";
let _retransStartFullmove  = 1;

function _retransUpdatePosStatus(msg) {
  const el = document.getElementById("retrans-pos-status");
  if (!el) return;
  el.classList.remove("retrans-pos-status-error");
  el.textContent = msg || "";
}

// Message d'erreur de lecture physique (délai dépassé, échec, position
// invalide — issue #404) avec bouton "Réessayer", sans bloquer les autres
// choix de position : seul ce statut inline change, le reste de l'écran
// (boutons Position initiale/FEN/Éditeur, Démarrer la partie) reste actif.
function _retransShowPhysicalReadError(msg) {
  const el = document.getElementById("retrans-pos-status");
  if (!el) return;
  el.classList.add("retrans-pos-status-error");
  el.textContent = "";
  const msgSpan = document.createElement("span");
  msgSpan.textContent = msg;
  const retryBtn = document.createElement("button");
  retryBtn.type = "button";
  retryBtn.className = "btn retrans-pos-retry-btn";
  retryBtn.textContent = t("labo.loading.retry");
  retryBtn.addEventListener("click", () => retransSetPosSource("physical"));
  el.appendChild(msgSpan);
  el.appendChild(retryBtn);
}

// Délai maximum de "Lecture de l'échiquier…" (issue #404) — au-delà, un
// message d'erreur avec "Réessayer" remplace le statut au lieu d'un
// chargement sans fin. Valeur large par rapport au temps de connexion USB
// réel observé (jusqu'à ~7s : 2s d'initialisation matérielle + jusqu'à 3s
// d'attente du premier paquet FEN + boucle de stabilisation côté serveur,
// voir hid_backend.connect()/_read_physical_fen_once), même principe que
// LABO_CONNECTING_TIMEOUT_MS ci-dessus.
const RETRANS_PHYSICAL_READ_TIMEOUT_MS = 12000;
let _retransPhysicalReadTimer = null;

function _retransPhysicalReadStart() {
  if (_retransPhysicalReadTimer) clearTimeout(_retransPhysicalReadTimer);
  _retransPhysicalReadTimer = setTimeout(_retransPhysicalReadTimeout, RETRANS_PHYSICAL_READ_TIMEOUT_MS);
  // sendAction (canal "action" -> menu_queue), jamais socket.emit direct
  // (issue #404) : un socket.emit("retrans_read_physical_fen", ...) direct
  // n'a AUCUN handler socketio.on() côté serveur — la requête ne partait
  // donc jamais, quel que soit l'état de l'échiquier, laissant l'écran
  // bloqué indéfiniment sur "Lecture de l'échiquier…". alchess.py (boucle
  // menu) écoute déjà atype == "retrans_read_physical_fen" sur menu_queue,
  // alimentée par on_action (server.py) pour tout sendAction en dehors
  // d'une partie active — seul le déclenchement manquait.
  sendAction({ type: "retrans_read_physical_fen" });
}

function _retransPhysicalReadClearTimer() {
  if (_retransPhysicalReadTimer) {
    clearTimeout(_retransPhysicalReadTimer);
    _retransPhysicalReadTimer = null;
  }
}

function _retransPhysicalReadTimeout() {
  _retransPhysicalReadTimer = null;
  if (_retransPositionSource !== "physical" || _retransStartFen) return; // écran quitté ou déjà résolu
  _retransShowPhysicalReadError(t("retrans.pos.timeout_lecture"));
}

// Option "Échiquier physique" : grisée + infobulle (title, voir
// _applyBoardBadge) sans échiquier connecté (issue #404 — remplace
// l'ancien masquage complet du bouton), active sinon. Si l'échiquier se
// déconnecte alors que cette source est sélectionnée, retombe sur la
// position initiale plutôt que de laisser un statut orphelin.
function _retransUpdatePosPhysicalBtn() {
  if (!_boardOk && _retransPositionSource === "physical") {
    retransSetPosSource("initial");
  }
}

const RETRANS_POS_BTN_IDS = {
  initial:  "retrans-pos-initiale",
  fen:      "retrans-pos-fen",
  editor:   "retrans-pos-editeur",
  physical: "retrans-pos-physique",
};

function retransSetPosSource(source) {
  if (source !== "physical") _retransPhysicalReadClearTimer();
  _retransPositionSource = source;
  Object.entries(RETRANS_POS_BTN_IDS).forEach(([s, id]) => {
    document.getElementById(id)?.classList.toggle("selected", s === source);
  });
  const fenRow = document.getElementById("retrans-pos-fen-row");
  if (fenRow) fenRow.style.display = source === "fen" ? "flex" : "none";
  if (source === "initial") {
    _retransStartFen = null;
    _retransUpdatePosStatus("");
  } else if (source === "editor") {
    peOpen((fen) => {
      _retransStartFen = fen;
      _retransUpdatePosStatus(fen);
    });
  } else if (source === "physical") {
    _retransStartFen = null;
    _retransUpdatePosStatus(t("retrans.pos.lecture_en_cours"));
    _retransPhysicalReadStart();
  }
  // "fen" : l'utilisateur doit encore coller/charger un FEN (retransApplyFen).
}

function retransApplyFen(raw) {
  const fen = (raw || "").trim();
  if (!fen) return;
  const check = new Chess();
  if (!check.load(fen)) {
    _retransUpdatePosStatus(t("position_editor.err_fen_invalide"));
    return;
  }
  socket.emit("validate_position", { fen });
  socket.once("position_editor_validation", (data) => {
    if (!data || !data.ok) {
      _retransUpdatePosStatus(t((data && data.message_key) || "position_editor.err_fen_invalide", (data && data.vars) || {}));
      return;
    }
    _retransStartFen = fen;
    _retransUpdatePosStatus(fen);
  });
}

socket.on("retrans_physical_fen", (data) => {
  if (_retransPositionSource !== "physical") return;
  _retransPhysicalReadClearTimer();
  if (data && data.ok && data.fen) {
    _retransStartFen = data.fen;
    _retransUpdatePosStatus(data.fen);
  } else if (data && data.invalid) {
    _retransShowPhysicalReadError(t(data.message_key || "position_editor.err_fen_invalide", data.vars || {}));
  } else {
    _retransShowPhysicalReadError(t("retrans.pos.echiquier_absent"));
  }
});

function retransSelectTab(tab) {
  _retransTab = tab;
  const pBtn  = document.getElementById("retrans-tab-partie");
  const eBtn  = document.getElementById("retrans-tab-exercice");
  const pForm = document.getElementById("retrans-form-partie");
  const eForm = document.getElementById("retrans-form-exercice");
  if (pBtn)  { pBtn.style.background  = tab === "partie"   ? "#e94560" : "#16213e"; pBtn.style.color  = tab === "partie"   ? "white" : "#778"; }
  if (eBtn)  { eBtn.style.background  = tab === "exercice" ? "#e94560" : "#16213e"; eBtn.style.color  = tab === "exercice" ? "white" : "#778"; }
  if (pForm) pForm.style.display = tab === "partie"   ? "block" : "none";
  if (eForm) eForm.style.display = tab === "exercice" ? "block" : "none";
}

function retransSetCamp(camp) {
  _retransCamp = camp;
  const wBtn = document.getElementById("retrans-camp-white");
  const bBtn = document.getElementById("retrans-camp-black");
  if (wBtn) { wBtn.style.background = camp === "white" ? "#e8c840" : "#16213e"; wBtn.style.color = camp === "white" ? "#1a1a2e" : "#778"; wBtn.style.borderColor = camp === "white" ? "#e8c840" : "#0f3460"; }
  if (bBtn) { bBtn.style.background = camp === "black" ? "#444"    : "#16213e"; bBtn.style.color = camp === "black" ? "#e0e0e0" : "#778"; bBtn.style.borderColor = camp === "black" ? "#444"    : "#0f3460"; }
}

function retransSetResult(r) {
  _retransResult = r;
  ["white","draw","black","unknown"].forEach(k => {
    const btn = document.getElementById(`retrans-r-${k}`);
    if (!btn) return;
    btn.style.background = "#16213e"; btn.style.borderColor = "#0f3460"; btn.style.color = "#778";
  });
  const map = {"1-0":"white","1/2-1/2":"draw","0-1":"black","*":"unknown"};
  const active = document.getElementById(`retrans-r-${map[r]}`);
  if (active) { active.style.background = "#e94560"; active.style.borderColor = "#e94560"; active.style.color = "white"; }
}

function retransResume(resume) {
  _retransResume = resume;
  const banner = document.getElementById("retrans-resume-banner");
  if (banner) banner.style.display = "none";
  if (resume) {
    // Un seul clic : rouvre directement la session reprise, avec les mêmes
    // données que « Démarrer la partie » (le serveur ignore de toute façon
    // les champs du formulaire et recharge la session sauvegardée).
    startRetranscription();
  }
}

function startRetranscription() {
  // Position de départ (issue #401, point 2) : "initial" (défaut, inchangé)
  // n'envoie pas de start_fen. Les autres sources exigent un FEN déjà
  // validé (retransApplyFen / éditeur / lecture physique) avant de démarrer.
  if (!_retransResume && _retransPositionSource !== "initial" && !_retransStartFen) {
    _retransUpdatePosStatus(t("retrans.pos.aucune_position"));
    return;
  }
  const start_fen = (!_retransResume && _retransPositionSource !== "initial") ? _retransStartFen : undefined;
  if (_retransTab === "exercice") {
    const nom = document.getElementById("retrans-nom")?.value.trim() || "Exercice";
    sendAction({ type: "start_retranscription", mode: "exercice",
      nom, camp_suggere: _retransCamp, resume: _retransResume, start_fen });
  } else {
    const white = document.getElementById("retrans-white")?.value.trim() || "Blancs";
    const black = document.getElementById("retrans-black")?.value.trim() || "Noirs";
    const date  = document.getElementById("retrans-date")?.value || "";
    const event = document.getElementById("retrans-event")?.value.trim() || "";
    const cadence     = document.getElementById("retrans-cadence")?.value.trim() || "";
    const cote_blancs = document.getElementById("retrans-cote-blancs")?.value || "";
    const cote_noirs  = document.getElementById("retrans-cote-noirs")?.value || "";
    // Temps ajouté après un coup donné (issue #434, point 1) : les deux
    // champs ne sont envoyés que si la case est cochée — décochée, le
    // bloc reste absent (aucun TimeControl à étapes), jamais à moitié
    // renseigné.
    const bonusEnabled = document.getElementById("retrans-bonus-enabled")?.checked;
    const bonus_move    = bonusEnabled ? (document.getElementById("retrans-bonus-move")?.value.trim() || "") : "";
    const bonus_minutes = bonusEnabled ? (document.getElementById("retrans-bonus-minutes")?.value.trim() || "") : "";
    sendAction({ type: "start_retranscription", mode: "partie",
      white, black, date, event, result: "*", resume: _retransResume, start_fen,
      cadence, cote_blancs, cote_noirs, bonus_move, bonus_minutes });
  }
}

function retransSaveContinue() {
  // Construire la ligne UCI actuelle
  const uciLine = _retransUciLine;

  const btn = document.getElementById("modal-confirm");
  if (btn) {
    document.getElementById("modal-title").textContent = t("retrans.modal.sauver_continuer");
    const sub = document.getElementById("modal-subtitle");
    if (sub) {
      const moves = uciLine.trim() ? uciLine.trim().split(/\s+/) : [];
      const displayed = moves.slice(0, 8);
      let html = `<div style="margin-bottom:6px; font-size:0.78rem; color:#aaa;">${t("retrans.cochez_initMoves")}</div>`;
      html += '<div id="retrans-init-checks" style="display:flex; flex-wrap:wrap; gap:6px; margin-top:4px;">';
      displayed.forEach((uci, i) => {
        const moveNum = Math.floor(i / 2) + 1;
        const side = i % 2 === 0 ? "♔" : "♚";
        html += `<label style="display:flex;align-items:center;gap:4px;background:#0a0a1a;border:1px solid #0f3460;border-radius:4px;padding:4px 8px;cursor:pointer;font-size:0.78rem;">
          <input type="checkbox" data-uci="${esc(uci)}" checked style="accent-color:#e94560;">
          <span style="color:#e94560;font-family:monospace;">${moveNum}${side} ${esc(uci)}</span>
        </label>`;
      });
      html += '</div>';
      if (moves.length > 8) html += `<div style="font-size:0.72rem;color:#556;margin-top:4px;">${t("retrans.coups_non_affiches", {n: moves.length - 8})}</div>`;
      sub.innerHTML = html;
    }
    btn.textContent = t("retrans.btn.sauvegarder");
    btn.className = "btn btn-reprendre";
    btn.onclick = () => {
      const checks = document.querySelectorAll("#retrans-init-checks input[type=checkbox]");
      const initMoves = Array.from(checks).filter(c => c.checked).map(c => c.dataset.uci);
      fermerModal();
      sendAction({ type: "retranscription_save_continue", result: "*", init_moves: initMoves });
    };
    const std  = document.getElementById("modal-btns-standard");
    const coul = document.getElementById("modal-btns-couleur");
    if (std)  std.style.display  = "flex";
    if (coul) coul.style.display = "none";
    const cancel = document.getElementById("modal-cancel");
    if (cancel) cancel.style.display = "";
    document.getElementById("modal-overlay").classList.add("open");
  } else {
    if (confirm(t("confirm.save_continue")))
      sendAction({ type: "retranscription_save_continue", result: "*", init_moves: [] });
  }
}

socket.on("retranscription_saved_continue", (data) => {
  // Extraire juste le nom du fichier
  const parts = data.path.split("/");
  const fname = parts[parts.length - 1];
  afficherToast(t("toast.sauvegarde_continu", {fname}), "success");
});

function retransQuitSansSauver() {
  if (!confirm(t("confirm.quitter_sans_sauver"))) return;
  sendAction({ type: "retrans_quit_no_save" });
}

function retransEnd(result) {
  if (result === "*") {
    sendAction({ type: "retranscription_preview_path" });
    return;
  }
  // Résultat définitif — demander confirmation
  const labelKeys = {"1-0": "retrans.blancs_gagnent", "0-1": "retrans.noirs_gagnent", "1/2-1/2": "retrans.nulle"};
  const label = labelKeys[result] ? t(labelKeys[result]) : result;
  const btn = document.getElementById("modal-confirm");
  if (btn) {
    document.getElementById("modal-title").textContent = t("retrans.modal.terminer", {label});
    const sub = document.getElementById("modal-subtitle");
    if (sub) sub.textContent = t("retrans.modal.pgn_resultat");
    btn.textContent = "✓ " + t("modal.confirmer");
    btn.className = "btn btn-reprendre";
    btn.onclick = () => { fermerModal(); sendAction({ type: "retranscription_end", result }); };
    const std  = document.getElementById("modal-btns-standard");
    const coul = document.getElementById("modal-btns-couleur");
    if (std)  std.style.display  = "flex";
    if (coul) coul.style.display = "none";
    const cancel = document.getElementById("modal-cancel");
    if (cancel) cancel.style.display = "";
    document.getElementById("modal-overlay").classList.add("open");
  } else {
    if (confirm(t("retrans.modal.terminer", {label}) + " ?"))
      sendAction({ type: "retranscription_end", result });
  }
}

let _rtFlipped = false;
let _rtFlippedBuilt = null;

function _retransUpdatePlayerNames() {
  if (!_retransPlayerData) return;
  const d = _retransPlayerData;
  let topText, botText;
  if (d.mode === "exercice") {
    topText = t(d.camp_suggere === "black" ? "retrans.noirs_vous" : "retrans.noirs_sym");
    botText  = t(d.camp_suggere === "white" ? "retrans.blancs_vous" : "retrans.blancs_sym");
  } else {
    topText = t("retrans.joueur_noirs", {name: d.black});
    botText  = t("retrans.joueur_blancs", {name: d.white});
  }
  const top = document.getElementById("retrans-player-top");
  const bot = document.getElementById("retrans-player-bottom");
  if (top) top.textContent = _rtFlipped ? botText : topText;
  if (bot) bot.textContent = _rtFlipped ? topText : botText;
}

function retransFlip() {
  _rtFlipped = !_rtFlipped;
  _rtFlippedBuilt = null; // forcer rebuild
  _retransUpdatePlayerNames();
  // Re-rendre avec la position actuelle
  if (_retransChess) retransRenderBoard(_retransChess.fen(), null, null);
}

function retransBuildBoard() {
  const board = document.getElementById("retrans-board");
  if (!board) return;
  if (board.children.length && _rtFlippedBuilt === _rtFlipped) return;
  _rtFlippedBuilt = _rtFlipped;
  board.innerHTML = "";
  const rankCoord = document.getElementById("retrans-coord-rank");
  if (rankCoord) {
    rankCoord.innerHTML = "";
    const ranks = _rtFlipped ? [0,1,2,3,4,5,6,7] : [7,6,5,4,3,2,1,0];
    ranks.forEach(r => { const s = document.createElement("span"); s.textContent = r + 1; rankCoord.appendChild(s); });
  }
  const fileCoord = document.getElementById("retrans-coord-file");
  if (fileCoord) {
    fileCoord.innerHTML = "";
    const files = _rtFlipped ? "hgfedcba".split("") : "abcdefgh".split("");
    files.forEach(f => { const s = document.createElement("span"); s.textContent = f; fileCoord.appendChild(s); });
  }
  const rankOrder = _rtFlipped ? [0,1,2,3,4,5,6,7] : [7,6,5,4,3,2,1,0];
  const fileOrder = _rtFlipped ? [7,6,5,4,3,2,1,0] : [0,1,2,3,4,5,6,7];
  for (const rank of rankOrder) {
    for (const file of fileOrder) {
      const sq = document.createElement("div");
      sq.className = `square ${(rank + file) % 2 === 1 ? "light" : "dark"}`;
      sq.id = `rt-sq-${file}-${rank}`;
      board.appendChild(sq);
    }
  }
}

function retransRenderBoard(fen, from, to) {
  retransBuildBoard();
  const grid = fenToBoard(fen.includes(" ") ? fen.split(" ")[0] : fen);
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const id = `${file}-${rank}`;
      const sq = document.getElementById(`rt-sq-${id}`);
      if (!sq) continue;
      const piece = grid[id];
      sq.innerHTML = piece ? (PIECES[piece] || esc(piece)) : "";
      sq.className = `square ${(rank + file) % 2 === 1 ? "light" : "dark"}`;
      if (from && id === from) sq.classList.add("last-move-from");
      if (to   && id === to)   sq.classList.add("last-move-to");
    }
  }
}

let _rtSelected = null, _rtLegalDests = [];

function _rtActivateBoard() {
  const board = document.getElementById("retrans-board");
  if (!board) return;
  board.removeEventListener("click", _rtOnClick);
  board.addEventListener("click", _rtOnClick);
}

function _rtClearHighlights() {
  document.querySelectorAll("#retrans-board .virt-selected, #retrans-board .virt-legal, #retrans-board .virt-legal-capture")
    .forEach(sq => sq.classList.remove("virt-selected", "virt-legal", "virt-legal-capture"));
}

function _rtOnClick(e) {
  const sq = e.target.closest(".square");
  if (!sq || !sq.id.startsWith("rt-sq-")) return;
  const coord = sq.id.replace("rt-sq-", "");
  const alg   = _coordToAlg(coord);
  if (_rtSelected === null) {
    if (!_retransChess) return;
    const piece = _retransChess.get(alg);
    if (!piece || piece.color !== _retransChess.turn()) return;
    const dests = _retransChess.moves({ square: alg, verbose: true }).map(m => _algToCoord(m.to));
    if (!dests.length) return;
    _rtSelected = coord; _rtLegalDests = dests;
    _rtClearHighlights(); sq.classList.add("virt-selected");
    if (_virtShowLegal) {
      dests.forEach(d => { const dsq = document.getElementById(`rt-sq-${d}`); if (!dsq) return; dsq.classList.add(_retransChess.get(_coordToAlg(d)) ? "virt-legal-capture" : "virt-legal"); });
    }
  } else {
    if (coord === _rtSelected) { _rtClearHighlights(); _rtSelected = null; _rtLegalDests = []; return; }
    if (_rtLegalDests.includes(coord)) {
      const uci = _coordToAlg(_rtSelected) + _coordToAlg(coord);
      _rtClearHighlights(); _rtSelected = null; _rtLegalDests = [];
      if (_virtIsPromotion(_coordToAlg(_rtSelected || coord), _coordToAlg(coord))) {
        _virtAskPromotion(promo => socket.emit("virtual_move", { uci: uci + promo }));
      } else { socket.emit("virtual_move", { uci }); }
    } else {
      const piece = _retransChess?.get(alg);
      if (piece && piece.color === _retransChess.turn()) { _rtClearHighlights(); _rtSelected = null; _rtLegalDests = []; _rtOnClick(e); }
      else { _rtClearHighlights(); _rtSelected = null; _rtLegalDests = []; }
    }
  }
}

function _retransRenderHistory() {
  const el = document.getElementById("retrans-history");
  if (!el) return;
  // Numérotation cohérente avec le trait/numéro de coup du FEN de départ
  // (issue #401, point 2) : si les Noirs ont le trait au départ, le
  // premier demi-coup de _retransMoves est un coup noir — décalage d'une
  // colonne sur la première ligne, comme en notation PGN ("7... Kd8").
  const offset = _retransStartTurn === "b" ? 1 : 0;
  const total = Math.ceil((_retransMoves.length + offset) / 2);
  let html = '<table style="width:100%;border-collapse:collapse;font-size:0.85rem;">';
  html += '<tr><th style="color:#3a5a7a;width:24px;text-align:right;padding-right:6px"></th>';
  html += `<th style="color:#1a2a3a;font-weight:600;text-align:left;padding:2px 4px">${t("config.blancs")}</th>`;
  html += `<th style="color:#1a2a3a;font-weight:600;text-align:left;padding:2px 4px">${t("config.noirs")}</th></tr>`;
  for (let i = 0; i < total; i++) {
    const wIdx = i * 2 - offset;
    const bIdx = i * 2 + 1 - offset;
    const w = wIdx >= 0 ? (_retransMoves[wIdx] || "") : "";
    const b = bIdx >= 0 ? (_retransMoves[bIdx] || "") : "";
    html += `<tr><td style="color:#3a5a7a;text-align:right;padding-right:6px;font-size:0.75rem">${_retransStartFullmove + i}.</td>`;
    html += wIdx >= 0 && w ? `<td>${_retransMoveClkCell(w, wIdx)}${_retransMoveArbCell(wIdx)}</td>` : `<td></td>`;
    html += bIdx >= 0 && b ? `<td>${_retransMoveClkCell(b, bIdx)}${_retransMoveArbCell(bIdx)}</td>` : `<td></td>`;
    html += `</tr>`;
  }
  html += '</table>';
  el.innerHTML = html;
  el.scrollTop = el.scrollHeight;
  // Le rendu reconstruit tout le HTML du tableau — si un champ était en
  // édition, le remettre au focus après coup (sinon la frappe suivante de
  // l'utilisateur se perdrait sur un élément déjà détruit).
  if (_retransClkOpenIdx !== null) {
    const openInput = el.querySelector(`.retrans-clk-input[data-idx="${_retransClkOpenIdx}"]`);
    if (openInput) { openInput.focus(); openInput.select(); }
  }
  if (_retransArbOpenIdx !== null) {
    const openInput = el.querySelector(`.retrans-arb-input[data-idx="${_retransArbOpenIdx}"]`);
    if (openInput) { openInput.focus(); openInput.select(); }
  }
}

// Coup + contrôle du temps restant (issue #428, point 2) : icône discrète
// si aucun temps n'est connu pour ce coup, pastille cliquable sinon ; un
// clic (sur l'icône ou la pastille) ouvre un petit champ texte à la place,
// validé par Entrée/clic ailleurs, annulé par Échap — voir
// _retransClkToggle/_retransClkCommit/_retransClkCancel ci-dessous.
function _retransMoveClkCell(san, idx) {
  const known = _retransClockValues[String(idx)];
  let html = `<span class="move-chip bon">${esc(san)}</span>`;
  if (_retransClkOpenIdx === idx) {
    html += `<input type="text" class="retrans-clk-input" data-idx="${idx}" value="${esc(known || "")}" placeholder="${esc(t("retrans.clk.placeholder"))}">`;
    if (_retransClkError && _retransClkError.idx === idx) {
      html += `<span class="retrans-clk-error">${esc(_retransClkError.message)}</span>`;
    }
  } else if (known) {
    const warn = !!_retransClockWarnings[String(idx)];
    const badgeClass = warn ? "retrans-clk-badge retrans-clk-badge-warn" : "retrans-clk-badge";
    html += `<span class="${badgeClass}" data-action="retrans_clk_toggle" data-idx="${idx}" title="${esc(t("retrans.clk.title_modifier"))}">⏱ ${esc(known)}</span>`;
    if (warn) {
      html += `<span class="retrans-clk-warn">${esc(t("retrans.clk.warn_impossible"))}</span>`;
    }
  } else {
    html += `<button type="button" class="retrans-clk-btn" data-action="retrans_clk_toggle" data-idx="${idx}" title="${esc(t("retrans.clk.title_ajouter"))}">⏱</button>`;
  }
  return html;
}

function _retransClkToggle(idxRaw) {
  const idx = parseInt(idxRaw, 10);
  _retransClkError = null;
  _retransClkOpenIdx = (_retransClkOpenIdx === idx) ? null : idx;
  _retransRenderHistory();
}

function _retransClkCommit(idxRaw, raw) {
  const idx = parseInt(idxRaw, 10);
  if (_retransClkOpenIdx !== idx) return; // déjà fermé/annulé entre-temps
  sendAction({ type: "retranscription_set_clock", move_index: idx, value: raw });
}

function _retransClkCancel() {
  _retransClkError = null;
  _retransClkOpenIdx = null;
  _retransRenderHistory();
}

const _RETRANS_CLK_ERR_KEYS = { illisible: "retrans.clk.err_illisible", invalide: "retrans.clk.err_invalide" };

socket.on("retranscription_clock_set", (data) => {
  const idx = data.move_index;
  if (data.ok) {
    if (data.value) _retransClockValues[String(idx)] = data.value;
    else delete _retransClockValues[String(idx)];
    if (data.value && data.warning) _retransClockWarnings[String(idx)] = true;
    else delete _retransClockWarnings[String(idx)];
    _retransClkError = null;
    _retransClkOpenIdx = null;
    _retransRenderHistory();
    return;
  }
  _retransClkError = { idx, message: t(_RETRANS_CLK_ERR_KEYS[data.error] || "retrans.clk.err_illisible") };
  // Erreur sur le champ encore ouvert : surtout ne PAS passer par
  // _retransRenderHistory() ici — elle détruirait/recréerait le <input>
  // encore actif (toujours le même index), ce qui déclenche un
  // "focusout" synthétique sur l'ancien noeud lors de son retrait et
  // relance _retransClkCommit() une seconde fois avec la même valeur
  // (boucle de requêtes dupliquées). Mise à jour ciblée du seul message
  // d'erreur, à côté du champ, qui reste le même élément DOM.
  const input = document.querySelector(`.retrans-clk-input[data-idx="${idx}"]`);
  if (!input) { _retransRenderHistory(); return; }
  let errEl = input.parentElement.querySelector(".retrans-clk-error");
  if (!errEl) {
    errEl = document.createElement("span");
    errEl.className = "retrans-clk-error";
    input.insertAdjacentElement("afterend", errEl);
  }
  errEl.textContent = _retransClkError.message;
});

// Coup + contrôle des minutes ajoutées par un arbitre (issue #434, point
// 2) : même motif que _retransMoveClkCell() ci-dessus — icône discrète si
// rien n'est noté, pastille cliquable sinon (affiche la couleur et les
// minutes) ; un clic ouvre un petit formulaire (couleur + minutes), validé
// par Entrée/clic ailleurs sur le champ minutes, annulé par Échap.
function _retransMoveArbCell(idx) {
  const known = _retransArbValues[String(idx)];
  if (_retransArbOpenIdx === idx) {
    const sel = known ? known.color : _retransArbColor;
    let html = '<span class="retrans-arb-form">';
    html += `<button type="button" class="retrans-arb-color${sel === "white" ? " retrans-arb-color-active" : ""}" data-action="retrans_arb_color" data-idx="${idx}" data-color="white" title="${esc(t("config.blancs"))}">♔</button>`;
    html += `<button type="button" class="retrans-arb-color${sel === "black" ? " retrans-arb-color-active" : ""}" data-action="retrans_arb_color" data-idx="${idx}" data-color="black" title="${esc(t("config.noirs"))}">♚</button>`;
    html += `<input type="text" class="retrans-arb-input" data-idx="${idx}" value="${esc(known ? String(known.minutes) : "")}" placeholder="${esc(t("retrans.arb.placeholder"))}">`;
    if (_retransArbError && _retransArbError.idx === idx) {
      html += `<span class="retrans-arb-error">${esc(_retransArbError.message)}</span>`;
    }
    html += '</span>';
    return html;
  }
  if (known) {
    const sym = known.color === "white" ? "♔" : "♚";
    return `<span class="retrans-arb-badge" data-action="retrans_arb_toggle" data-idx="${idx}" title="${esc(t("retrans.arb.title_modifier"))}">⚖ +${known.minutes}' ${sym}</span>`;
  }
  return `<button type="button" class="retrans-arb-btn" data-action="retrans_arb_toggle" data-idx="${idx}" title="${esc(t("retrans.arb.title_ajouter"))}">⚖</button>`;
}

function _retransArbToggle(idxRaw) {
  const idx = parseInt(idxRaw, 10);
  _retransArbError = null;
  if (_retransArbOpenIdx === idx) {
    _retransArbOpenIdx = null;
  } else {
    _retransArbOpenIdx = idx;
    // Couleur de départ du formulaire : celle déjà notée pour ce coup, ou
    // par défaut celle du joueur venant de jouer ce demi-coup (idx pair =
    // Blancs) — reste librement modifiable avant validation.
    const known = _retransArbValues[String(idx)];
    _retransArbColor = known ? known.color : (idx % 2 === 0 ? "white" : "black");
  }
  _retransRenderHistory();
}

function _retransArbSetColor(idxRaw, color) {
  const idx = parseInt(idxRaw, 10);
  if (_retransArbOpenIdx !== idx) return;
  _retransArbColor = color;
  _retransRenderHistory();
}

function _retransArbCommit(idxRaw, raw) {
  const idx = parseInt(idxRaw, 10);
  if (_retransArbOpenIdx !== idx) return; // déjà fermé/annulé entre-temps
  sendAction({ type: "retranscription_set_arbiter", move_index: idx, color: _retransArbColor, value: raw });
}

function _retransArbCancel() {
  _retransArbError = null;
  _retransArbOpenIdx = null;
  _retransRenderHistory();
}

const _RETRANS_ARB_ERR_KEYS = { illisible: "retrans.arb.err_illisible" };

socket.on("retranscription_arbiter_set", (data) => {
  const idx = data.move_index;
  if (data.ok) {
    if (data.value) _retransArbValues[String(idx)] = { color: data.color, minutes: data.value };
    else delete _retransArbValues[String(idx)];
    _retransArbError = null;
    _retransArbOpenIdx = null;
    _retransRenderHistory();
    return;
  }
  _retransArbError = { idx, message: t(_RETRANS_ARB_ERR_KEYS[data.error] || "retrans.arb.err_illisible") };
  // Même précaution que socket.on("retranscription_clock_set") ci-dessus :
  // ne pas détruire le champ encore actif via _retransRenderHistory().
  const input = document.querySelector(`.retrans-arb-input[data-idx="${idx}"]`);
  if (!input) { _retransRenderHistory(); return; }
  let errEl = input.parentElement.querySelector(".retrans-arb-error");
  if (!errEl) {
    errEl = document.createElement("span");
    errEl.className = "retrans-arb-error";
    input.insertAdjacentElement("afterend", errEl);
  }
  errEl.textContent = _retransArbError.message;
});

function _retransUpdateTurn() {
  const el = document.getElementById("retrans-turn");
  if (!el || !_retransChess) return;
  // Numéro de coup courant lu directement dans le FEN (chess.js), toujours
  // correct quelle que soit la position de départ (#401, point 2).
  const fullmove = parseInt(_retransChess.fen().split(" ")[5], 10) || _retransStartFullmove;
  el.textContent = t("retrans.tour", {n: fullmove, color: t(_retransChess.turn() === "w" ? "config.blancs" : "config.noirs")});
}

socket.on("retranscription_en_cours", (data) => {
  const banner = document.getElementById("retrans-resume-banner");
  const info   = document.getElementById("retrans-resume-info");
  if (banner) banner.style.display = "block";
  const coupsLabel = data.moves === 1 ? t("common.n_coup", {n: data.moves}) : t("common.n_coups", {n: data.moves});
  if (info) info.textContent = `${_localPlayerName(data.white, "config.blancs")} vs ${_localPlayerName(data.black, "config.noirs")} — ${coupsLabel}`;
});

socket.on("retranscription_init", (data) => {
  document.getElementById("screen-retranscription").style.display = "none";
  document.getElementById("screen-retrans-game").style.display    = "grid";
  // data.fen = position de DÉPART de la série (#401, point 2) — jamais la
  // position courante : _retransChess doit en partir avant de rejouer
  // data.moves, sinon une reprise de session ou une finale appliquerait
  // les coups sur la mauvaise base (illégal, ou numérotation fausse).
  _retransMoves = []; _retransUciLine = "";
  // Temps restants déjà connus (reprise de session, issue #428, point 2) —
  // remis à zéro à chaque VRAIE nouvelle série, puis réalimentés si le
  // serveur en renvoie (session reprise).
  _retransClockValues = {};
  _retransClockWarnings = {};
  _retransClkOpenIdx = null;
  _retransClkError = null;
  if (data.move_clocks) {
    Object.keys(data.move_clocks).forEach(k => {
      if (data.move_clocks[k]) _retransClockValues[k] = data.move_clocks[k];
    });
  }
  // Minutes ajoutées par un arbitre déjà connues (reprise de session,
  // issue #434, point 2) — même motif que les pendules ci-dessus.
  _retransArbValues = {};
  _retransArbOpenIdx = null;
  _retransArbError = null;
  if (data.arbiter_additions) {
    Object.keys(data.arbiter_additions).forEach(k => {
      const a = data.arbiter_additions[k];
      if (a) _retransArbValues[k] = { color: a.color, minutes: a.minutes };
    });
  }
  if (data.cadence_error) {
    afficherToast(t("retrans.cadence.err_" + data.cadence_error), "warning");
  }
  if (data.bonus_error) {
    afficherToast(t("retrans.bonus.err_" + data.bonus_error), "warning");
  }
  _retransChess = data.fen ? new Chess(data.fen) : new Chess();
  const startParts = (data.fen || "").trim().split(/\s+/);
  _retransStartTurn     = startParts[1] === "b" ? "b" : "w";
  _retransStartFullmove = parseInt(startParts[5], 10) || 1;
  _retransWhite = _localPlayerName(data.white, "config.blancs");
  _retransBlack = _localPlayerName(data.black, "config.noirs");
  _rtFlipped = (data.mode === "exercice" && data.camp_suggere === "black");
  _rtFlippedBuilt = null;
  if (data.moves && data.moves.length) {
    data.moves.forEach(uci => {
      const move = _retransChess?.move({ from: uci.slice(0,2), to: uci.slice(2,4), promotion: uci[4] || "q" });
      if (move) _retransMoves.push(move.san);
    });
  }
  const title = document.getElementById("retrans-title");
  if (title) title.textContent = data.mode === "exercice" ? (data.nom || "Exercice") : `${_retransWhite} vs ${_retransBlack}`;
  // Reste de la partie précédente (message de fin/résultat) sinon affiché
  // sous "Coup 1" dès le démarrage d'une nouvelle session (issue #407).
  const statusEl = document.getElementById("retrans-status");
  if (statusEl) { statusEl.textContent = ""; statusEl.style.color = ""; }
  _retransPlayerData = {mode: data.mode, camp_suggere: data.camp_suggere, black: data.black, white: data.white};
  _retransUpdatePlayerNames();
  retransBuildBoard(); retransRenderBoard(_retransChess.fen(), null, null);
  _rtActivateBoard(); _retransRenderHistory(); _retransUpdateTurn();
  // Bouton "Sauver et continuer" uniquement en mode exercice
  const btnSC = document.getElementById("btn-retrans-save-continue");
  if (btnSC) btnSC.style.display = data.mode === "exercice" ? "block" : "none";
});

socket.on("retranscription_move", (data) => {
  _retransMoves.push(data.san);
  _retransUciLine = data.moves_uci_line || _retransUciLine;
  if (_retransChess) _retransChess.load(data.fen);
  const [from, to] = uciToCoords(data.uci);
  retransRenderBoard(data.fen, from, to);
  _retransRenderHistory(); _retransUpdateTurn();
});

socket.on("retranscription_undo", (data) => {
  _retransMoves.pop();
  _retransUciLine = data.moves_uci_line || "";
  if (typeof data.cleared_move_index === "number") {
    delete _retransClockValues[String(data.cleared_move_index)];
    delete _retransClockWarnings[String(data.cleared_move_index)];
    delete _retransArbValues[String(data.cleared_move_index)];
  }
  _retransClkOpenIdx = null; _retransClkError = null;
  _retransArbOpenIdx = null; _retransArbError = null;
  if (_retransChess) _retransChess.load(data.fen);
  retransRenderBoard(data.fen, null, null);
  _retransRenderHistory(); _retransUpdateTurn();
});

socket.on("retranscription_end", (data) => {
  const statusEl = document.getElementById("retrans-status");
  const reasonKeys = { checkmate: "retrans.fin.checkmate", stalemate: "retrans.fin.stalemate", material: "retrans.fin.material" };
  const reasonTxt = reasonKeys[data.reason] ? t(reasonKeys[data.reason]) : t("game.fin_partie_default");
  if (statusEl) { statusEl.textContent = `${reasonTxt} — ${data.result}`; statusEl.style.color = "#4caf50"; }
  // reason transmis au serveur (issue #406) : repris tel quel dans
  // "retranscription_saved" pour afficher un libellé précis ("Les Blancs
  // gagnent par échec et mat") sur l'écran de fin plutôt qu'un générique.
  sendAction({ type: "retranscription_end", result: data.result, reason: data.reason });
});

socket.on("retranscription_path_preview", (data) => {
  const btn = document.getElementById("modal-confirm");
  if (!btn) return;
  document.getElementById("modal-title").textContent = t("retrans.modal.sauver_quitter");
  const sub = document.getElementById("modal-subtitle");
  if (sub) sub.textContent = t("retrans.pgn_path", {path: data.path});
  btn.textContent = "✓ " + t("modal.confirmer");
  btn.className = "btn btn-reprendre";
  btn.onclick = () => { fermerModal(); sendAction({ type: "retranscription_end", result: "*" }); };
  const std  = document.getElementById("modal-btns-standard");
  const coul = document.getElementById("modal-btns-couleur");
  if (std)  std.style.display  = "flex";
  if (coul) coul.style.display = "none";
  const cancel = document.getElementById("modal-cancel");
  if (cancel) cancel.style.display = "";
  document.getElementById("modal-overlay").classList.add("open");
});

socket.on("retranscription_saved", (data) => {
  // Issue #406 : écran de fin (résultat, fichier créé, actions) au lieu du
  // retour direct au menu — l'ancien toast "fichier créé" est repris comme
  // simple information dans ce nouvel écran plutôt que dupliqué ici.
  fermerModal();
  _retransEndData = data;
  _retransPendingEndScreen = true;
  _retransShowEndScreen(data);
});

// Appelé après "mode":"analyse" déclenché par le bouton "Ouvrir dans
// l'analyse" de l'écran de fin — une fois l'écran d'analyse vide en place
// (voir le gros handler socket.on("app_state") plus haut), charge le PGN
// EXACT écrit sur disque (jamais reconstruit côté client, voir
// retranscription.py::atype=="retranscription_end").
socket.on("app_state", (data) => {
  if (data.state === "game_over" && data.mode === "analyse" && _retransPendingAnalysePgn) {
    const pgn = _retransPendingAnalysePgn;
    _retransPendingAnalysePgn = null;
    parsePgn(pgn);
  }
});

function _retransEndResultLabel(data) {
  if (data.reason === "checkmate") {
    return t(data.result === "1-0" ? "retrans.end.mat_blancs" : "retrans.end.mat_noirs");
  }
  if (data.reason === "stalemate") return t("retrans.fin.stalemate");
  if (data.reason === "material")  return t("retrans.fin.material");
  const labelKeys = {"1-0": "retrans.blancs_gagnent", "0-1": "retrans.noirs_gagnent", "1/2-1/2": "retrans.nulle"};
  return labelKeys[data.result] ? t(labelKeys[data.result]) : t("retrans.end.sans_resultat");
}

// Nom de fichier neutre daté proposé par défaut à l'écran de fin (issue
// #408) — remplace les noms/événement tirés au hasard ; purement une
// suggestion, modifiable avant de cliquer "Enregistrer sous ce nom".
function _retransDefaultFilename() {
  const now = new Date();
  const pad = n => String(n).padStart(2, "0");
  const date = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
  const time = `${pad(now.getHours())}${pad(now.getMinutes())}`;
  return `Retranscription_${date}_${time}`;
}

function _retransShowEndScreen(data) {
  document.getElementById("screen-retrans-game").style.display = "none";
  const screen = document.getElementById("screen-retrans-end");
  if (screen) screen.style.display = "flex";

  const fnameInput = document.getElementById("retrans-end-filename");
  if (fnameInput) fnameInput.value = _retransDefaultFilename();
  const pgnFallback = document.getElementById("retrans-end-pgn-fallback");
  if (pgnFallback) { pgnFallback.style.display = "none"; pgnFallback.value = ""; }

  const titleEl  = document.getElementById("retrans-end-title");
  const resultEl = document.getElementById("retrans-end-result");
  const infoEl   = document.getElementById("retrans-end-info");
  if (titleEl)  titleEl.textContent  = _retransEndResultLabel(data);
  if (resultEl) resultEl.textContent = data.result || "*";

  if (infoEl) {
    if (data.mode === "exercice") {
      const campTxt = t(data.camp_suggere === "black" ? "config.color.noirs" : "config.color.blancs");
      infoEl.textContent = t("retrans.end.exercice_info", { nom: data.nom || "", camp: campTxt });
    } else {
      const white = data.white || t("config.blancs");
      const black = data.black || t("config.noirs");
      let txt = t("retrans.end.vs", { white, black });
      const extras = [];
      if (data.event) extras.push(data.event);
      if (data.date)  extras.push(data.date);
      if (extras.length) txt += " — " + extras.join(" · ");
      infoEl.textContent = txt;
    }
  }

  const nameEl = document.getElementById("retrans-end-file-name");
  const dirEl  = document.getElementById("retrans-end-file-dir");
  if (nameEl) nameEl.textContent = t("retrans.end.fichier_nom", { fname: data.fname || "" });
  if (dirEl) {
    dirEl.textContent = t("retrans.end.fichier_dossier", { dir: data.dir_display || "" });
    dirEl.title = data.path || "";
  }

  const btnAnalyse = document.getElementById("retrans-end-btn-analyse");
  if (btnAnalyse) btnAnalyse.disabled = !data.pgn;
}

function retransEndOpenAnalyse() {
  if (!_retransEndData || !_retransEndData.pgn) return;
  _retransPendingAnalysePgn = _retransEndData.pgn;
  sendAction({ type: "mode", value: "analyse" });
}

function retransEndNouvelle() {
  if (!_retransEndData) return;
  _retransPendingCarryOver = {
    mode: _retransEndData.mode, white: _retransEndData.white, black: _retransEndData.black,
    date: _retransEndData.date, event: _retransEndData.event,
    nom: _retransEndData.nom, camp_suggere: _retransEndData.camp_suggere,
    cadence: _retransEndData.cadence, cote_blancs: _retransEndData.cote_blancs,
    cote_noirs: _retransEndData.cote_noirs,
    bonus_move: _retransEndData.bonus_move, bonus_minutes: _retransEndData.bonus_minutes,
  };
  sendAction({ type: "mode", value: "retranscription" });
}

function retransEndCopyPath() {
  if (!_retransEndData || !_retransEndData.path) return;
  navigator.clipboard.writeText(_retransEndData.path).then(() => {
    afficherToast(t("retrans.end.chemin_copie"), "success");
  });
}

// Renommage du fichier PGN depuis l'écran de fin (issue #408) — le fichier
// reste de toute façon déjà enregistré automatiquement sous son nom neutre
// dès la fin de la partie (export_partie) ; ce bouton ne fait que le
// renommer. Réponse asynchrone : voir socket.on("retrans_end_renamed").
function retransEndRename() {
  if (!_retransEndData || !_retransEndData.path) return;
  const input = document.getElementById("retrans-end-filename");
  const name = input ? input.value.trim() : "";
  if (!name) {
    afficherToast(t("retrans.end.erreur.nom_vide"), "warning");
    return;
  }
  sendAction({ type: "retrans_end_rename", old_path: _retransEndData.path, name });
}

socket.on("retrans_end_renamed", (data) => {
  if (!data || !data.ok) {
    const key = (data && data.error === "empty_name")
      ? "retrans.end.erreur.nom_vide"
      : "retrans.end.erreur.renommage";
    afficherToast(t(key), "warning");
    return;
  }
  if (_retransEndData) {
    _retransEndData.path = data.path;
    _retransEndData.fname = data.fname;
    _retransEndData.dir_display = data.dir_display;
  }
  const nameEl = document.getElementById("retrans-end-file-name");
  const dirEl  = document.getElementById("retrans-end-file-dir");
  if (nameEl) nameEl.textContent = t("retrans.end.fichier_nom", { fname: data.fname || "" });
  if (dirEl) {
    dirEl.textContent = t("retrans.end.fichier_dossier", { dir: data.dir_display || "" });
    dirEl.title = data.path || "";
  }
  const input = document.getElementById("retrans-end-filename");
  if (input) input.value = data.fname ? data.fname.replace(/\.pgn$/i, "") : "";
  afficherToast(
    data.renamed_suffix ? t("retrans.end.renomme_suffixe", { fname: data.fname }) : t("retrans.end.renomme_ok"),
    "success"
  );
});

// "Copier le PGN" (issue #408) — place le texte EXACT reçu avec
// "retranscription_saved" (déjà relu sur le fichier écrit, jamais
// reconstruit) dans le presse-papiers. Repli si l'API est absente/refusée
// (contexte non sécurisé, permission refusée...) : zone de texte visible,
// contenu déjà sélectionné pour un copier manuel (Ctrl+C).
function retransEndCopyPgn() {
  if (!_retransEndData || !_retransEndData.pgn) return;
  const pgn = _retransEndData.pgn;
  const onFail = () => {
    afficherToast(t("retrans.end.pgn_copie_echec"), "warning");
    const fallback = document.getElementById("retrans-end-pgn-fallback");
    if (fallback) {
      fallback.value = pgn;
      fallback.style.display = "block";
      fallback.focus();
      fallback.select();
    }
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(pgn).then(() => {
      afficherToast(t("retrans.end.pgn_copie"), "success");
    }).catch(onFail);
  } else {
    onFail();
  }
}

buildBoard();
_buildBoardPosInit(false);
renderBoard(currentFen, null, null, null, null, null, null);
// Griser les contrôles nav au démarrage (pas de partie chargée)
_setNavControls(false);
toggleVirtualMode(false);  // init bulles desc gauche/droite

// ── Outils Exercices ─────────────────────────────────────────────────────────

let _outilsPgnFiles = [];  // [{name, content}, ...]

function outilsPgnDrop(evt) {
  evt.preventDefault();
  document.getElementById("outils-pgn-dropzone").style.borderColor = "#a0b8d0";
  outilsPgnFilesSelected(evt.dataTransfer.files);
}

function outilsPgnFilesSelected(fileList) {
  _outilsPgnFiles = [];
  const list = document.getElementById("outils-pgn-preview-list");
  list.innerHTML = `<em style='color:#888'>${t("outils.lecture_en_cours")}</em>`;
  list.style.display = "block";
  document.getElementById("outils-pgn-result").style.display = "none";
  document.getElementById("outils-pgn-btn-import").style.display = "none";
  document.getElementById("outils-pgn-btn-clear").style.display = "none";

  const toRead = Array.from(fileList).filter(f => f.name.endsWith(".pgn"));
  if (!toRead.length) {
    list.innerHTML = `<span style='color:#e94560'>${t("outils.aucun_pgn")}</span>`;
    return;
  }

  let done = 0;
  const results = [];
  toRead.forEach((file, idx) => {
    const reader = new FileReader();
    reader.onload = (e) => {
      results[idx] = {name: file.name, content: e.target.result};
      done++;
      if (done === toRead.length) {
        _outilsPgnFiles = results;
        _outilsPgnPreviewAll();
      }
    };
    reader.readAsText(file, "utf-8");
  });
}

function _outilsPgnPreviewAll() {
  const list = document.getElementById("outils-pgn-preview-list");
  list.innerHTML = `<em style='color:#888'>${t("common.verification")}</em>`;
  let pending = _outilsPgnFiles.length;
  const items = new Array(pending);

  _outilsPgnFiles.forEach((f, idx) => {
    socket.emit("outils_pgn_preview", {name: f.name, content: f.content});
    const handler = (res) => {
      if (res.name !== f.name) return;
      socket.off("outils_pgn_preview_result", handler);
      items[idx] = res;
      pending--;
      if (pending === 0) _outilsPgnRenderPreview(items);
    };
    socket.on("outils_pgn_preview_result", handler);
  });
}

function _outilsPgnRenderPreview(items) {
  const list = document.getElementById("outils-pgn-preview-list");
  let html = '<table style="width:100%; border-collapse:collapse; font-size:0.85rem;">';
  html += `<tr style="background:#c2d4e8;"><th style="padding:4px 8px; text-align:left; color:#1a2a3a;">${t("outils.col.fichier")}</th><th style="padding:4px 8px; text-align:left; color:#1a2a3a;">${t("outils.col.nom")}</th><th style="padding:4px 8px; color:#1a2a3a;">ECO</th><th style="padding:4px 8px; color:#1a2a3a;">${t("outils.col.camp")}</th><th style="padding:4px 8px; color:#1a2a3a;">${t("outils.col.coups")}</th><th style="padding:4px 8px; text-align:left; color:#1a2a3a;">${t("outils.col.statut")}</th></tr>`;
  let hasOk = false;
  items.forEach((r, i) => {
    const bg = i % 2 === 0 ? "#f0f4f8" : "#fff";
    if (r.ok) {
      hasOk = true;
      html += `<tr style="background:${bg};">
        <td style="padding:4px 8px; color:#3a5a7a;">${esc(r.name)}</td>
        <td style="padding:4px 8px; color:#1a2a3a; font-weight:600;">${esc(r.nom)}</td>
        <td style="padding:4px 8px; text-align:center; color:#3a5a7a;">${esc(r.eco) || "—"}</td>
        <td style="padding:4px 8px; text-align:center; color:#3a5a7a;">${r.camp}</td>
        <td style="padding:4px 8px; text-align:center; color:#1a2a3a;">${r.nb_coups}</td>
        <td style="padding:4px 8px; color:#2e7d32;">✓ OK</td>
      </tr>`;
    } else {
      html += `<tr style="background:${bg};">
        <td style="padding:4px 8px; color:#3a5a7a;">${esc(r.name)}</td>
        <td colspan="4" style="padding:4px 8px; color:#e94560;">${esc(r.error)}</td>
        <td style="padding:4px 8px; color:#e94560;">✗ Erreur</td>
      </tr>`;
    }
  });
  html += "</table>";
  list.style.display = "block";
  list.innerHTML = html;
  document.getElementById("outils-pgn-btn-clear").style.display = "inline-block";
  if (hasOk) document.getElementById("outils-pgn-btn-import").style.display = "inline-block";
}

function outilsPgnImport() {
  if (!_outilsPgnFiles.length) return;
  const btn = document.getElementById("outils-pgn-btn-import");
  btn.disabled = true;
  btn.textContent = t("outils.import_en_cours");
  const res = document.getElementById("outils-pgn-result");
  res.style.display = "none";
  socket.emit("outils_pgn_import", {files: _outilsPgnFiles});
}

function outilsPgnClear() {
  _outilsPgnFiles = [];
  document.getElementById("outils-pgn-input").value = "";
  document.getElementById("outils-pgn-preview-list").style.display = "none";
  document.getElementById("outils-pgn-preview-list").innerHTML = "";
  document.getElementById("outils-pgn-result").style.display = "none";
  document.getElementById("outils-pgn-btn-import").style.display = "none";
  document.getElementById("outils-pgn-btn-clear").style.display = "none";
}

socket.on("outils_pgn_import_result", (data) => {
  const btn = document.getElementById("outils-pgn-btn-import");
  btn.disabled = false;
  btn.textContent = t("outils.import_pgn.btn");
  const res = document.getElementById("outils-pgn-result");
  if (data.ok) {
    let msg = `<strong style="color:#2e7d32">${t("outils.pgn_import_ok", {n: data.imported, total: data.total})}</strong>`;
    if (data.errors && data.errors.length) {
      msg += `<br><span style="color:#e94560">${data.errors.length} erreur(s) :</span><ul style="margin:4px 0 0 16px;">`;
      data.errors.forEach(e => { msg += `<li style="color:#e94560">${esc(e.name)} — ${esc(e.error)}</li>`; });
      msg += "</ul>";
    }
    res.style.background = "#e8f5e9";
    res.style.border = "1px solid #4caf50";
    res.style.color = "#1a2a3a";
    res.innerHTML = msg;
    afficherToast(t("toast.pgn_importees", {n: data.imported}), "success");
  } else {
    let msg = `<strong style="color:#e94560">${t("outils.pgn_aucune_import")}</strong>`;
    if (data.errors && data.errors.length) {
      msg += `<ul style="margin:4px 0 0 16px;">`;
      data.errors.forEach(e => { msg += `<li style="color:#e94560">${esc(e.name)} — ${esc(e.error)}</li>`; });
      msg += "</ul>";
    }
    res.style.background = "#ffebee";
    res.style.border = "1px solid #e94560";
    res.style.color = "#1a2a3a";
    res.innerHTML = msg;
  }
  res.style.display = "block";
});

function outilsSanToUci() {
  const pgn = document.getElementById("outils-uci-input").value.trim();
  if (!pgn) return;
  const res = document.getElementById("outils-uci-result");
  res.innerHTML = `<em style='color:#888'>${t("common.conversion")}</em>`;
  res.style.display = "block";
  socket.emit("outils_san_to_uci", {pgn});
}

socket.on("outils_san_to_uci_result", (data) => {
  const res = document.getElementById("outils-uci-result");
  if (!data.ok) {
    res.innerHTML = `<span style="color:#e94560">✗ ${esc(data.error)}</span>`;
    return;
  }
  let html = '<table style="width:100%; border-collapse:collapse; font-size:0.88rem; margin-bottom:8px;">';
  html += '<tr style="background:#c2d4e8;"><th style="padding:4px 8px; text-align:left; color:#1a2a3a;">SAN</th><th style="padding:4px 8px; text-align:left; color:#1a2a3a;">UCI</th></tr>';
  data.moves.forEach((m, i) => {
    const bg = i % 2 === 0 ? "#f0f4f8" : "#fff";
    html += `<tr style="background:${bg};"><td style="padding:4px 8px; color:#1a2a3a; font-family:monospace;">${esc(m.san)}</td><td style="padding:4px 8px; color:#2e7d32; font-family:monospace;">${esc(m.uci)}</td></tr>`;
  });
  html += "</table>";
  const uciLine = data.moves.map(m => m.uci).join(" ");
  html += `<div style="background:#f0f4f8; border:1px solid #a0b8d0; border-radius:6px; padding:8px 12px; font-family:monospace; font-size:0.88rem; color:#1a2a3a; display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
    <span style="color:#3a5a7a; font-weight:600;">InitMoves :</span>
    <span id="outils-uci-line">${esc(uciLine)}</span>
    <button class="btn" style="padding:4px 10px; font-size:0.8rem; background:#c2d4e8; color:#1a2a3a; border:1px solid #a0b8d0;" onclick="navigator.clipboard.writeText('${esc(uciLine)}').then(()=>afficherToast(t('toast.copie'),'success'))">${t("common.copier")}</button>
  </div>`;
  res.innerHTML = html;
  res.style.display = "block";
});

// ── Outil 1 — Ajouter une ouverture ──────────────────────────────────────────

function outilsAddAutoId() {
  const nom = document.getElementById("add-nom").value;
  const idEl = document.getElementById("add-id");
  idEl.value = nom
    .toLowerCase()
    .normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 38);
}

function outilsAddReset() {
  ["add-nom","add-id","add-eco","add-desc","add-moves"].forEach(id => {
    document.getElementById(id).value = "";
  });
  document.getElementById("add-camp").value = "white";
  const prev = document.getElementById("outils-add-preview");
  prev.style.display = "none";
  prev.innerHTML = "";
}

let _outilsAddContext = "outil1";  // "outil1" | "explore"

function outilsAddVerify() {
  _outilsAddContext = "outil1";
  const prev = document.getElementById("outils-add-preview");
  prev.innerHTML = `<em style='color:#888'>${t("common.verification")}</em>`;
  prev.style.display = "block";
  socket.emit("outils_add_verify", {
    id:    document.getElementById("add-id").value.trim(),
    eco:   document.getElementById("add-eco").value.trim(),
    nom:   document.getElementById("add-nom").value.trim(),
    desc:  document.getElementById("add-desc").value.trim(),
    camp:  document.getElementById("add-camp").value,
    moves: document.getElementById("add-moves").value.trim(),
  });
}

socket.on("outils_add_verify_result", (data) => {
  const prev = _outilsAddContext === "explore"
    ? document.getElementById("explore-add-preview")
    : document.getElementById("outils-add-preview");
  if (!prev) return;

  if (!data.ok) {
    let html = '<div style="background:#ffebee; border:1px solid #e94560; border-radius:6px; padding:10px 14px;">';
    html += `<strong style="color:#e94560">${t("outils.erreurs")}</strong><ul style="margin:4px 0 0 16px;">`;
    data.errors.forEach(e => {
      const msg = (e && e.key) ? t(e.key, e.vars || {}) : e;
      html += `<li style="color:#e94560">${esc(msg)}</li>`;
    });
    html += "</ul></div>";
    prev.innerHTML = html;
    return;
  }

  const campLabel = t(data.camp === "white" ? "outils.camp.blancs" : "outils.camp.noirs");
  let html = `<div style="background:#e8f5e9; border:1px solid #4caf50; border-radius:6px; padding:12px 16px; margin-bottom:10px;">
    <strong style="color:#2e7d32">${t("outils.donnees_valides")}</strong>
    <table style="margin-top:8px; font-size:0.85rem; border-collapse:collapse; width:100%;">
      <tr><td style="padding:2px 8px 2px 0; color:#3a5a7a; font-weight:600; white-space:nowrap;">ID</td><td style="font-family:monospace;">${esc(data.id)}</td></tr>
      <tr><td style="padding:2px 8px 2px 0; color:#3a5a7a; font-weight:600;">${t("outils.label.nom").trim()}</td><td>${esc(data.nom)}</td></tr>
      ${data.eco ? `<tr><td style="padding:2px 8px 2px 0; color:#3a5a7a; font-weight:600;">ECO</td><td>${esc(data.eco)}${data.parent_eco ? ` ${t("outils.parent_eco_label", {eco: esc(data.parent_eco)})}` : ""}</td></tr>` : ""}
      <tr><td style="padding:2px 8px 2px 0; color:#3a5a7a; font-weight:600;">${t("outils.label.camp")}</td><td>${campLabel}</td></tr>
      <tr><td style="padding:2px 8px 2px 0; color:#3a5a7a; font-weight:600;">${t("outils.label.coups")}</td><td style="font-family:monospace;">${esc(data.moves.join(" "))} <span style="color:#888;">${t("outils.n_demi_coups", {n: data.moves.length})}</span></td></tr>
    </table>
  </div>`;

  if (data.warning_no_book) {
    html += `<div style="background:#fff3e0; border:1px solid #ff9800; border-radius:6px; padding:8px 12px; margin-bottom:10px; font-size:0.85rem; color:#e65100;">
      ${t("outils.warning_no_book")}
    </div>`;
  }

  const fallbackBook = _outilsAddContext === "explore" ? _exploreBook : "";
  let bookSelectHtml = "";
  if (data.book_options && data.book_options.length > 0) {
    if (data.book_options.length === 1) {
      bookSelectHtml = `<input type="hidden" id="add-book-select" value="${esc(data.book_options[0].name)}">
        <div style="font-size:0.85rem; color:#3a5a7a; margin-bottom:10px;">${t("outils.livre_label")} <strong>${esc(data.book_options[0].name)}</strong> — ${t("outils.livre_count", {count: data.book_options[0].count, next: data.book_options[0].next})}</div>`;
    } else {
      bookSelectHtml = `<div style="font-size:0.85rem; margin-bottom:10px;">
        <label class="add-label" style="margin-bottom:4px; display:block;">${t("outils.choisir_livre")}</label>
        <select id="add-book-select" class="add-input">`;
      data.book_options.forEach(b => {
        bookSelectHtml += `<option value="${esc(b.name)}">${esc(b.name)} — ${t("outils.livre_count", {count: b.count, next: b.next})}</option>`;
      });
      bookSelectHtml += `</select></div>`;
    }
  } else {
    bookSelectHtml = `<input type="hidden" id="add-book-select" value="${esc(fallbackBook)}">`;
  }
  html += bookSelectHtml;
  // JSON.stringify() échappe déjà guillemets/backslash internes au JSON ;
  // esc() échappe en plus les guillemets de délimitation pour ne pas sortir
  // de l'attribut onclick="..." (l'un sans l'autre ne suffit pas).
  html += `<button class="btn btn-reprendre" onclick="outilsAddSave(${esc(JSON.stringify(data))})">${t("outils.ajouter_catalogue")}</button>`;
  prev.innerHTML = html;
});

function outilsAddSave(data) {
  const bookEl = document.getElementById("add-book-select");
  data.book = bookEl ? bookEl.value : "";
  const prevId = _outilsAddContext === "explore" ? "explore-add-preview" : "outils-add-preview";
  const btn = document.querySelector(`#${prevId} .btn-reprendre`);
  if (btn) { btn.disabled = true; btn.textContent = t("outils.ajout_en_cours"); }
  socket.emit("outils_add_save", data);
}

socket.on("outils_add_save_result", (data) => {
  const prevId = _outilsAddContext === "explore" ? "explore-add-preview" : "outils-add-preview";
  const prev   = document.getElementById(prevId);
  if (data.ok) {
    const addMsg = _i18nMsg(data);
    if (prev) prev.innerHTML = `<div style="background:#e8f5e9; border:1px solid #4caf50; border-radius:6px; padding:12px 16px; color:#2e7d32; font-weight:600;">✓ ${esc(addMsg)}</div>`;
    afficherToast(addMsg, "success");
    if (_outilsAddContext === "explore") {
      setTimeout(() => { if (prev) prev.style.display = "none"; }, 2500);
    } else {
      outilsAddReset();
    }
  } else {
    if (prev) {
      const errDiv = prev.querySelector("div");
      if (errDiv) errDiv.insertAdjacentHTML("beforeend", `<p style="color:#e94560; margin-top:8px;">✗ ${esc(data.message)}</p>`);
    }
  }
});

// ── Outil 3 — Explorateur Polyglot ───────────────────────────────────────────

let _exploreBook  = "";
let _exploreMoves = [];   // UCI joués

// Quand on entre dans l'écran outils, charger les livres
socket.on("app_state", (data) => {
  if (data.state === "outils_exercices") {
    socket.emit("outils_explore_list", {});
    socket.emit("outils_edit_list", {});
  }
});

socket.on("outils_explore_list_result", (data) => {
  const listEl  = document.getElementById("explore-book-list");
  const noneEl  = document.getElementById("explore-no-books");
  if (!listEl) return;
  listEl.innerHTML = "";
  if (!data.books || !data.books.length) {
    if (noneEl) noneEl.style.display = "block";
    return;
  }
  if (noneEl) noneEl.style.display = "none";
  data.books.forEach(b => {
    const btn = document.createElement("button");
    btn.className = "btn btn-continuer";
    btn.style.cssText = "font-family:monospace; font-size:0.88rem;";
    btn.textContent = `📖 ${b.name}  (${b.size_kb} kB)`;
    btn.onclick = () => exploreSelectBook(b.name);
    listEl.appendChild(btn);
  });
});

function exploreSelectBook(name) {
  _exploreBook  = name;
  _exploreMoves = [];
  document.getElementById("explore-book-selector").style.display = "none";
  document.getElementById("explore-panel").style.display         = "block";
  document.getElementById("explore-book-name").textContent       = name;
  document.getElementById("explore-add-section").style.display   = "none";
  _exploreLoad();
}

function exploreChangeBook() {
  _exploreBook  = "";
  _exploreMoves = [];
  document.getElementById("explore-panel").style.display         = "none";
  document.getElementById("explore-book-selector").style.display = "block";
}

function exploreBack() {
  if (_exploreMoves.length) {
    _exploreMoves.pop();
    document.getElementById("explore-add-section").style.display = "none";
    _exploreLoad();
  }
}

function exploreReset() {
  _exploreMoves = [];
  document.getElementById("explore-add-section").style.display = "none";
  _exploreLoad();
}

function explorePlay(uci) {
  _exploreMoves.push(uci);
  document.getElementById("explore-add-section").style.display = "none";
  _exploreLoad();
}

function _exploreLoad() {
  socket.emit("outils_explore_moves", {book: _exploreBook, moves: _exploreMoves});
}

// ── Rendu échiquier mini ──────────────────────────────────────────────────────

const _EXPLORE_PIECE = {
  'K':'wK','Q':'wQ','R':'wR','B':'wB','N':'wN','P':'wP',
  'k':'bK','q':'bQ','r':'bR','b':'bB','n':'bN','p':'bP',
};

function _exploreRenderBoard(fen, lastFrom, lastTo) {
  const container = document.getElementById("explore-board");
  if (!container) return;
  const SQ = 42;
  const placement = fen.split(" ")[0];
  const ranks = placement.split("/");
  const grid = [];
  for (const rank of ranks) {
    const row = [];
    for (const ch of rank) {
      if (ch >= "1" && ch <= "8") for (let i = 0; i < +ch; i++) row.push(null);
      else row.push(ch);
    }
    grid.push(row);
  }
  let html = `<div style="display:inline-grid;grid-template-columns:repeat(8,${SQ}px);grid-template-rows:repeat(8,${SQ}px);border:2px solid #1a2a3a;border-radius:3px;overflow:hidden;">`;
  for (let r = 0; r < 8; r++) {
    for (let f = 0; f < 8; f++) {
      const sq    = "abcdefgh"[f] + (8 - r);
      const light = (r + f) % 2 === 0;
      const isHL  = sq === lastFrom || sq === lastTo;
      const bg    = isHL ? "#cdd26a" : (light ? "#f0d9b5" : "#b58863");
      const p     = grid[r][f];
      const img   = p ? `<img src="/static/pieces/${_EXPLORE_PIECE[p]}.svg" style="width:${SQ-6}px;height:${SQ-6}px;">` : "";
      html += `<div style="width:${SQ}px;height:${SQ}px;background:${bg};display:flex;align-items:center;justify-content:center;">${img}</div>`;
    }
  }
  html += "</div>";
  html += `<div style="display:flex;width:${SQ*8}px;justify-content:space-around;margin-top:2px;font-size:0.68rem;color:#888;font-family:monospace;">${"abcdefgh".split("").map(c=>`<span>${c}</span>`).join("")}</div>`;
  container.innerHTML = html;
}

// ── Réception des coups ───────────────────────────────────────────────────────

socket.on("outils_explore_moves_result", (data) => {
  if (!data.ok) {
    const ml = document.getElementById("explore-moves-list");
    if (ml) ml.innerHTML = `<span style="color:#e94560">${esc(data.error)}</span>`;
    return;
  }

  _exploreMoves = data.valid_moves || _exploreMoves;

  // Échiquier
  _exploreRenderBoard(data.fen, data.last_from, data.last_to);

  // Historique
  const histEl = document.getElementById("explore-history");
  if (histEl) {
    if (data.san_history && data.san_history.length) {
      let line = "", moveNum = 1;
      data.san_history.forEach((san, i) => {
        if (i % 2 === 0) line += `${moveNum}. ${san} `;
        else { line += `${san}  `; moveNum++; }
      });
      histEl.textContent = line.trim();
    } else {
      histEl.textContent = t("common.position_initiale");
    }
  }

  // Profondeur + bouton retour
  const depthEl = document.getElementById("explore-depth");
  if (depthEl) depthEl.textContent = t("outils.polyglot.profondeur", {n: data.depth});
  const backBtn = document.getElementById("explore-btn-back");
  if (backBtn) backBtn.disabled = data.depth === 0;

  // Coups disponibles
  const ml = document.getElementById("explore-moves-list");
  if (ml) {
    if (!data.moves || !data.moves.length) {
      ml.innerHTML = `<span style="color:#888; font-size:0.85rem; font-style:italic;">${t("outils.polyglot.fin_livre")}</span>`;
    } else {
      let html = "";
      data.moves.forEach((m, i) => {
        const bar  = Math.round(m.pct / 100 * 80);
        const star = m.star ? "★ " : "  ";
        const col  = m.star ? "#2e7d32" : (m.pct >= 15 ? "#e65100" : "#555");
        html += `<div style="display:flex;align-items:center;gap:8px;margin-bottom:5px;cursor:pointer;" onclick="explorePlay('${esc(m.uci)}')">
          <span style="font-family:monospace;font-size:0.9rem;font-weight:${m.star?700:400};color:${col};min-width:72px;">${star}${esc(m.san)}</span>
          <div style="flex:1;height:10px;background:#e0e8f0;border-radius:4px;overflow:hidden;max-width:120px;">
            <div style="width:${bar}%;height:100%;background:${col};border-radius:4px;"></div>
          </div>
          <span style="font-size:0.78rem;color:#888;min-width:30px;">${m.pct}%</span>
        </div>`;
      });
      ml.innerHTML = html;
    }
  }

  // Déjà dans le catalogue ?
  const catEl = document.getElementById("explore-in-catalogue");
  if (catEl) {
    if (data.in_catalogue && data.depth > 0) {
      catEl.textContent = t("outils.polyglot.deja_catalogue", {nom: data.in_catalogue});
      catEl.style.display = "block";
    } else {
      catEl.style.display = "none";
    }
  }

  // Bouton "Ajouter au catalogue"
  const addWrap = document.getElementById("explore-btn-add-wrap");
  if (addWrap) addWrap.style.display = (data.depth > 0 && !data.in_catalogue) ? "block" : "none";
});

// ── Ajout au catalogue depuis l'explorateur ───────────────────────────────────

function exploreOpenAdd() {
  document.getElementById("explore-add-section").style.display = "block";
  document.getElementById("explore-add-nom").value  = "";
  document.getElementById("explore-add-id").value   = "";
  document.getElementById("explore-add-eco").value  = "";
  document.getElementById("explore-add-desc").value = "";
  document.getElementById("explore-add-camp").value = "white";
  document.getElementById("explore-add-preview").style.display = "none";
  document.getElementById("explore-add-nom").focus();
}

function exploreAutoId() {
  const nom = document.getElementById("explore-add-nom").value;
  document.getElementById("explore-add-id").value = nom
    .toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 38);
}

function exploreAddVerify() {
  _outilsAddContext = "explore";
  const prev = document.getElementById("explore-add-preview");
  prev.innerHTML = `<em style='color:#888'>${t("common.verification")}</em>`;
  prev.style.display = "block";
  socket.emit("outils_add_verify", {
    id:    document.getElementById("explore-add-id").value.trim(),
    eco:   document.getElementById("explore-add-eco").value.trim(),
    nom:   document.getElementById("explore-add-nom").value.trim(),
    desc:  document.getElementById("explore-add-desc").value.trim(),
    camp:  document.getElementById("explore-add-camp").value,
    moves: _exploreMoves.join(" "),
  });
}


// ── Outil 4 — Modifier une ouverture ─────────────────────────────────────────

let _editOuvertures = [];  // cache de la liste complète
let _editSelected   = null;

socket.on("outils_edit_list_result", (data) => {
  _editOuvertures = data.ouvertures || [];
  outilsEditRender(_editOuvertures);
});

function outilsEditFilter() {
  const q = document.getElementById("edit-search").value.toLowerCase();
  const filtered = q
    ? _editOuvertures.filter(o =>
        o.id.includes(q) || o.nom.toLowerCase().includes(q) || o.eco.toLowerCase().includes(q))
    : _editOuvertures;
  outilsEditRender(filtered);
}

function outilsEditRender(list) {
  const wrap = document.getElementById("edit-list-wrap");
  if (!wrap) return;
  if (!list.length) {
    wrap.innerHTML = `<em style='color:#888; padding:10px; display:block;'>${t("outils.aucune_ouverture")}</em>`;
    return;
  }
  let html = '<table style="width:100%; border-collapse:collapse; font-size:0.82rem;">';
  html += '<thead><tr style="background:#c2d4e8; position:sticky; top:0;">'
        + '<th style="padding:5px 8px; text-align:left; color:#1a2a3a;">ID</th>'
        + '<th style="padding:5px 8px; color:#1a2a3a;">ECO</th>'
        + '<th style="padding:5px 8px; text-align:left; color:#1a2a3a;">Nom</th>'
        + '<th style="padding:5px 8px; color:#1a2a3a;">Camp</th>'
        + '</tr></thead><tbody>';
  list.forEach((o, i) => {
    const bg = i % 2 === 0 ? "#f0f4f8" : "#fff";
    const campIcon = o.camp_suggere === "black" ? "⬛" : "⬜";
    html += `<tr style="background:${bg}; cursor:pointer;" onclick="outilsEditSelect('${o.id}')"
               onmouseover="this.style.background='#dce8f4'" onmouseout="this.style.background='${bg}'">
      <td style="padding:4px 8px; font-family:monospace; color:#1a2a3a; white-space:nowrap;">${esc(o.id)}</td>
      <td style="padding:4px 8px; text-align:center; color:#3a5a7a;">${esc(o.eco) || "—"}</td>
      <td style="padding:4px 8px; color:#1a2a3a;">${esc(o.nom)}</td>
      <td style="padding:4px 8px; text-align:center;">${campIcon}</td>
    </tr>`;
  });
  html += '</tbody></table>';
  wrap.innerHTML = html;
}

function outilsEditSelect(id) {
  _editSelected = _editOuvertures.find(o => o.id === id);
  if (!_editSelected) return;
  const o = _editSelected;

  document.getElementById("edit-form-id").textContent   = o.id;
  document.getElementById("edit-form-init").textContent = o.init && o.init.length ? t("outils.init_coups", {n: o.init.length, moves: o.init.join(" ")}) : t("outils.aucun_coup_init");
  document.getElementById("edit-nom").value        = o.nom        || "";
  document.getElementById("edit-eco").value        = o.eco        || "";
  document.getElementById("edit-camp").value       = o.camp_suggere === "black" ? "black" : "white";
  document.getElementById("edit-book").value       = o.book       || "";
  document.getElementById("edit-desc").value       = o.desc       || "";
  document.getElementById("edit-parent-eco").value = o.parent_eco || "";

  document.getElementById("edit-result").style.display = "none";
  document.getElementById("edit-form").style.display   = "block";
  document.getElementById("edit-form").scrollIntoView({behavior: "smooth", block: "nearest"});
}

function outilsEditSave() {
  if (!_editSelected) return;
  const o = _editSelected;
  const updated = {};
  const fields = [
    ["nom",          "edit-nom"],
    ["eco",          "edit-eco"],
    ["camp_suggere", "edit-camp"],
    ["book",         "edit-book"],
    ["desc",         "edit-desc"],
    ["parent_eco",   "edit-parent-eco"],
  ];
  fields.forEach(([field, elId]) => {
    const val = document.getElementById(elId).value.trim();
    if (val !== (o[field] || "")) updated[field] = val;
  });
  if (!Object.keys(updated).length) {
    afficherToast(t("outils.aucune_modif"), "");
    return;
  }
  const btn = document.querySelector("#edit-form .btn-continuer");
  if (btn) { btn.disabled = true; btn.textContent = t("outils.enregistrement"); }
  socket.emit("outils_edit_save", {id: o.id, updated});
}

socket.on("outils_edit_save_result", (data) => {
  const btn = document.querySelector("#edit-form .btn-continuer");
  if (btn) { btn.disabled = false; btn.textContent = t("outils.modifier.enregistrer"); }
  const res = document.getElementById("edit-result");
  if (data.ok) {
    res.style.background = "#e8f5e9";
    res.style.border     = "1px solid #4caf50";
    res.style.color      = "#2e7d32";
    const okMsg = _i18nMsg(data);
    res.innerHTML        = `✓ ${esc(okMsg)}`;
    res.style.display    = "block";
    afficherToast(okMsg, "success");
    // Recharger la liste pour refléter les changements
    socket.emit("outils_edit_list", {});
    // Mettre à jour le cache local
    if (_editSelected) {
      const updated = JSON.parse(document.querySelector("#edit-form .btn-continuer") ? "{}" : "{}");
      socket.emit("outils_edit_list", {});
    }
  } else {
    res.style.background = "#ffebee";
    res.style.border     = "1px solid #e94560";
    res.style.color      = "#e94560";
    res.innerHTML        = `✗ ${esc(_i18nMsg(data, "error", "error_key") || _i18nMsg(data))}`;
    res.style.display    = "block";
  }
  res.style.borderRadius = "6px";
  res.style.padding      = "8px 12px";
  res.style.fontSize     = "0.88rem";
});

// ── Outil 2 — Import ECO Lichess ──────────────────────────────────────────────

let _ecoResults = [];  // résultats du dernier filtre

function outilsEcoSearch() {
  const filter = document.getElementById("eco-filter").value.trim().toUpperCase();
  if (!filter) return;
  const wrap = document.getElementById("eco-results-wrap");
  document.getElementById("eco-results-info").textContent = t("outils.recherche_en_cours");
  document.getElementById("eco-results-body").innerHTML = "";
  document.getElementById("eco-import-result").style.display = "none";
  wrap.style.display = "block";
  socket.emit("outils_eco_search", {filter});
}

socket.on("outils_eco_search_result", (data) => {
  const info  = document.getElementById("eco-results-info");
  const tbody = document.getElementById("eco-results-body");
  if (!data.ok) {
    info.textContent = t("outils.erreur_detail", {msg: data.error});
    info.style.color = "#e94560";
    return;
  }
  _ecoResults = data.results || [];
  info.style.color = "#3a5a7a";
  let infoText = t("outils.n_resultats", {n: _ecoResults.length});
  if (data.truncated) infoText += t("outils.resultats_limites", {total: data.total_matched});
  info.textContent = infoText;

  document.getElementById("eco-check-all").checked = false;
  outilsEcoUpdateCount();

  if (!_ecoResults.length) {
    tbody.innerHTML = `<tr><td colspan="5" style="padding:10px; text-align:center; color:#888; font-style:italic;">${t("outils.aucun_resultat")}</td></tr>`;
    return;
  }
  let html = "";
  _ecoResults.forEach((r, i) => {
    const bg       = i % 2 === 0 ? "#f0f4f8" : "#fff";
    const disabled = r.doublon ? "disabled" : "";
    const status   = r.doublon
      ? `<span style="color:#7b1fa2; font-size:0.78rem;">✓ ${esc(r.doublon)}</span>`
      : "";
    html += `<tr style="background:${bg};">
      <td style="padding:4px 8px; text-align:center;">
        <input type="checkbox" class="eco-row-check" data-idx="${i}" ${disabled} ${r.doublon ? "" : ""}>
      </td>
      <td style="padding:4px 8px; font-family:monospace; color:#1a2a3a; white-space:nowrap;">${esc(r.eco)}</td>
      <td style="padding:4px 8px; color:#1a2a3a;">${esc(r.name)}</td>
      <td style="padding:4px 8px; text-align:center; color:#3a5a7a;">${r.nb_coups}</td>
      <td style="padding:4px 8px; text-align:center;">${status}</td>
    </tr>`;
  });
  tbody.innerHTML = html;
  document.querySelectorAll(".eco-row-check").forEach(cb => {
    cb.addEventListener("change", outilsEcoUpdateCount);
  });
});

function outilsEcoToggleAll(checked) {
  document.querySelectorAll(".eco-row-check:not(:disabled)").forEach(cb => {
    cb.checked = checked;
  });
  outilsEcoUpdateCount();
}

function outilsEcoUpdateCount() {
  const n = document.querySelectorAll(".eco-row-check:checked").length;
  document.getElementById("eco-selected-count").textContent = n ? t("outils.n_selectionnes", {n}) : "";
}

function outilsEcoImport() {
  const checked = Array.from(document.querySelectorAll(".eco-row-check:checked"));
  if (!checked.length) { afficherToast(t("error.aucune_ligne"), "warning"); return; }

  const entries = checked.map(cb => {
    const r = _ecoResults[+cb.dataset.idx];
    return {eco: r.eco, name: r.name, uci: r.uci};
  });
  const camp = document.getElementById("eco-camp").value;

  const btn = document.querySelector("#eco-results-wrap .btn-continuer:last-of-type");
  if (btn) { btn.disabled = true; btn.textContent = t("outils.import_en_cours"); }
  document.getElementById("eco-import-result").style.display = "none";
  socket.emit("outils_eco_import", {entries, camp});
}

socket.on("outils_eco_import_result", (data) => {
  const btn = document.querySelector("#eco-results-wrap .btn-continuer:last-of-type");
  if (btn) { btn.disabled = false; btn.textContent = t("outils.eco.importer_sel"); }
  const res = document.getElementById("eco-import-result");

  let html = "";
  if (data.imported && data.imported.length) {
    html += `<div style="background:#e8f5e9; border:1px solid #4caf50; border-radius:6px; padding:10px 14px; margin-bottom:8px;">
      <strong style="color:#2e7d32">${t("outils.eco_importees", {n: data.imported.length})}</strong>
      <ul style="margin:4px 0 0 16px; font-size:0.83rem;">`;
    data.imported.forEach(e => { html += `<li style="color:#1a2a3a;">${esc(e.eco)} — ${esc(e.name)} <code style="color:#888;">(${esc(e.id)})</code></li>`; });
    html += `</ul></div>`;
    afficherToast(t("outils.eco_importees", {n: data.imported.length}), "success");
    socket.emit("outils_edit_list", {});  // rafraîchir outil 4
  }
  if (data.skipped && data.skipped.length) {
    html += `<div style="background:#fff3e0; border:1px solid #ff9800; border-radius:6px; padding:10px 14px;">
      <strong style="color:#e65100">${t("outils.eco_ignorees", {n: data.skipped.length})}</strong>
      <ul style="margin:4px 0 0 16px; font-size:0.83rem;">`;
    data.skipped.forEach(e => { html += `<li style="color:#888;">${esc(e.name)} — ${esc(e.reason)}</li>`; });
    html += `</ul></div>`;
  }
  if (!html) html = `<div style="color:#888; font-size:0.88rem;">${t("outils.aucune_entree_importee")}</div>`;
  res.innerHTML = html;
  res.style.display = "block";
});

// ── Outil 5 — Màj ECO Wikipedia ───────────────────────────────────────────────

function outilsWikiUpdate() {
  const btn    = document.getElementById("wiki-btn");
  const status = document.getElementById("wiki-status");
  const res    = document.getElementById("wiki-result");
  btn.disabled   = true;
  btn.textContent = t("common.chargement");
  res.style.display = "none";
  status.textContent = "";
  socket.emit("outils_wiki_update", {});
}

socket.on("outils_wiki_progress", (data) => {
  const status = document.getElementById("wiki-status");
  if (status) status.textContent = _i18nMsg(data) || "";
});

socket.on("outils_wiki_done", (data) => {
  const btn    = document.getElementById("wiki-btn");
  const status = document.getElementById("wiki-status");
  const res    = document.getElementById("wiki-result");
  if (btn)    { btn.disabled = false; btn.textContent = t("outils.wiki.btn"); }
  if (status) status.textContent = "";

  if (!data.ok) {
    res.innerHTML = `<div style="background:#ffebee; border:1px solid #e94560; border-radius:6px; padding:10px 14px; color:#e94560;">✗ ${esc(data.error)}</div>`;
    res.style.display = "block";
    return;
  }

  let html = `<div style="background:#e8f5e9; border:1px solid #4caf50; border-radius:6px; padding:12px 16px;">
    <strong style="color:#2e7d32">${t("outils.wiki_maj")}</strong>
    <div style="margin-top:8px; font-size:0.85rem; color:#3a5a7a; display:flex; gap:20px; flex-wrap:wrap;">
      <span>${t("outils.wiki_codes_eco", {n: data.total})}</span>
      <span>${t("outils.wiki_noms_article", {n: data.with_name})}</span>
      <span>${t("outils.wiki_parents", {n: data.with_parent})}</span>
    </div>`;

  if (data.preview && data.preview.length) {
    html += `<div style="margin-top:10px; font-size:0.82rem;">
      <div style="font-weight:600; color:#1a2a3a; margin-bottom:4px;">${t("outils.wiki_apercu")}</div>
      <table style="border-collapse:collapse; width:100%;">`;
    data.preview.forEach((p, i) => {
      const bg = i % 2 === 0 ? "#f0f4f8" : "#e8f5e9";
      // p.* vient du scraping Wikipedia — texte externe, échapper.
      const parent = p.parent ? `<span style="color:#888;">← ${esc(p.parent)}</span>` : "";
      html += `<tr style="background:${bg};">
        <td style="padding:2px 8px; font-family:monospace; font-weight:700; color:#1a2a3a; white-space:nowrap;">${esc(p.code)}</td>
        <td style="padding:2px 8px; color:#1a2a3a;">${esc(p.name)}</td>
        <td style="padding:2px 8px; font-family:monospace; font-size:0.78rem; color:#3a5a7a;">${esc(p.moves)}</td>
        <td style="padding:2px 8px;">${parent}</td>
      </tr>`;
    });
    html += `</table></div>`;
  }
  html += `<div style="margin-top:8px; font-size:0.78rem; color:#888;">${t("outils.wiki_sauvegarde", {path: esc(data.output)})}</div></div>`;
  res.innerHTML     = html;
  res.style.display = "block";
  afficherToast(t("outils.wiki_maj_toast", {n: data.total}), "success");
});

// Peuplement des sélecteurs de personnalité Rodent au chargement
_populateRodentPersonalities("cfg-rodent-personality");
_populateRodentPersonalities("labo-rodent-personality");

// Retourne le premier moteur disponible (config: stockfish→maia→rodent ; labo: stockfish→maia)
function _firstAvailableEngine(includeRodent = true) {
  if (_stockfishAvailable) return "stockfish";
  if (_maiaAvailable) return "maia";
  if (includeRodent && _rodentAvailable) return "rodent";
  return null;
}

// Disponibilité de Stockfish → grisage de l'UI
socket.on("stockfish_status", (data) => {
  _stockfishAvailable = data && data.available !== false;
  if (!_stockfishAvailable) {
    const fallback = _firstAvailableEngine(true);
    if (_selectedEngine === "stockfish" && fallback) selectEngine(fallback);
    const laboFallback = _firstAvailableEngine(false) || _firstAvailableEngine(true);
    if (_laboEngine === "stockfish" && laboFallback) laboSelectEngine(laboFallback);
  }
  _applyStockfishAvailability();
});

// Disponibilité de Maia → grisage de l'UI
socket.on("maia_status", (data) => {
  _maiaAvailable = data && data.available !== false;
  if (!_maiaAvailable) {
    const fallback = _firstAvailableEngine(true);
    if (_selectedEngine === "maia" && fallback) selectEngine(fallback);
    const laboFallback = _firstAvailableEngine(false) || _firstAvailableEngine(true);
    if (_laboEngine === "maia" && laboFallback) laboSelectEngine(laboFallback);
  }
  _applyMaiaAvailability();
});

// Disponibilité de Rodent IV (handshake UCI côté serveur) → grisage de l'UI
socket.on("rodent_status", (data) => {
  _rodentAvailable = data && data.available !== false;
  _rodentDownloadable = !!(data && data.downloadable);
  // Si Rodent était sélectionné alors qu'il est indisponible, repli sur premier disponible
  if (!_rodentAvailable) {
    const fallback = _firstAvailableEngine(false);
    if (_selectedEngine === "rodent" && fallback) selectEngine(fallback);
    if (_laboEngine === "rodent" && fallback)     laboSelectEngine(fallback);
  }
  _applyRodentAvailability();
});

socket.on("rodent_download_progress", (data) => {
  const msg = `${t("engine.rodent.downloading")} (${data.index}/${data.total} ${data.file})`;
  ["cfg-rodent-download-status", "labo-rodent-download-status"].forEach(id => {
    const status = document.getElementById(id);
    if (status) status.textContent = msg;
  });
});

socket.on("rodent_download_result", (data) => {
  const msg = data && data.ok ? t("engine.rodent.download_ok") : t("engine.rodent.download_error");
  ["cfg-rodent-download-status", "labo-rodent-download-status"].forEach(id => {
    const status = document.getElementById(id);
    if (status) status.textContent = msg;
  });
  _rodentDownloadInProgress = false;
  ["cfg-engine-rodent", "labo-eng-rodent"].forEach(id => {
    const btn = document.getElementById(id);
    if (btn) btn.classList.remove("engine-downloading");
  });
});

// ── Panneau Paramètres (LLM + TTS) ───────────────────────────────────────────

socket.on("app_state", (data) => {
  if (data.state === "parametres") {
    socket.emit("config_get", {});
  }
});

socket.on("config_data", (data) => {
  if (!data) return;
  const provider = document.getElementById("param-llm-provider");
  const apiKey   = document.getElementById("param-llm-api-key");
  const keyHint  = document.getElementById("param-llm-api-key-hint");
  const model    = document.getElementById("param-llm-model");
  const lichessToken = document.getElementById("param-lichess-token");
  const lichessHint  = document.getElementById("param-lichess-token-hint");
  const ttsOn    = document.getElementById("param-tts-enabled");
  const ttsRate  = document.getElementById("param-tts-rate");
  const ttsRateVal = document.getElementById("param-tts-rate-val");
  // Issue #454 : « Mes noms de joueur » enregistrés (data/config.json) —
  // rechargés dès le démarrage (data.state === "menu" déclenche déjà
  // config_get, voir socket.on("app_state")) et fusionnés dans
  // _knownUserNames (#451) en plus des identités apprises pendant la
  // session, jamais à leur place.
  const playerNamesEl = document.getElementById("param-player-names");
  const savedPlayerNames = Array.isArray(data.player_names) ? data.player_names : [];
  savedPlayerNames.forEach(_reviewRegisterKnownName);
  if (playerNamesEl) playerNamesEl.value = savedPlayerNames.join(", ");
  if (provider) provider.value = data.llm_provider || "claude";
  // Le champ reste toujours vide — la clé n'est jamais renvoyée par le
  // serveur (issue #304) ; seul un indice (4 derniers caractères) l'est.
  if (apiKey)   apiKey.value   = "";
  if (keyHint) {
    keyHint.textContent = data.llm_api_key_hint
      ? t("parametres.llm.cle_enregistree", { suffix: data.llm_api_key_hint })
      : data.has_llm_api_key
        ? t("parametres.llm.cle_enregistree_sans_indice")
        : t("parametres.llm.aucune_cle");
  }
  if (model)    model.value    = data.llm_model || "";
  // Même mécanisme que la clé API LLM (issue #306) : le jeton Lichess
  // n'est jamais renvoyé par le serveur, seul un indice l'est.
  if (lichessToken) lichessToken.value = "";
  if (lichessHint) {
    lichessHint.textContent = data.lichess_token_hint
      ? t("parametres.lichess.jeton_enregistre", { suffix: data.lichess_token_hint })
      : data.has_lichess_token
        ? t("parametres.lichess.jeton_enregistre_sans_indice")
        : t("parametres.lichess.aucun_jeton");
  }
  // Bouton "Tester une partie" (issue #307, étape L1) : désactivé et
  // expliqué sans jeton enregistré.
  _lichessHasToken = !!data.has_lichess_token;
  const lichessTestGameBtn  = document.getElementById("lichess-test-game-btn");
  const lichessTestGameHint = document.getElementById("lichess-test-game-hint");
  if (lichessTestGameBtn) lichessTestGameBtn.disabled = !_lichessHasToken || _lichessTestGameEnCours;
  if (lichessTestGameHint) lichessTestGameHint.style.display = _lichessHasToken ? "none" : "";
  _applyLichessCardState();
  const banner = document.getElementById("board-warning-banner-config-lichess");
  if (banner) banner.classList.toggle("hidden", _boardOk);
  const btnStartLichess = document.getElementById("btn-start-lichess");
  if (btnStartLichess) btnStartLichess.disabled = !_boardOk || !_lichessHasToken || !_lichessNetworkAvailable;
  _applyLichessNetworkState();
  if (ttsOn)    ttsOn.checked  = !!data.tts_enabled;
  if (ttsRate)  ttsRate.value  = data.tts_rate || 150;
  if (ttsRateVal) ttsRateVal.textContent = data.tts_rate || 150;

  // Case « Bip quand l'adversaire joue » (issue #331, point 1) — mémorisée
  // comme tts_enabled ; valeur par défaut décochée (config_manager.py).
  _lichessBeepOpponentMove = !!data.lichess_beep_opponent_move;
  const beepChk = document.getElementById("lichess-beep-toggle");
  if (beepChk) beepChk.checked = _lichessBeepOpponentMove;

  // Taille de séance des problèmes (issue #387, point 2) — défaut 25
  // (config_manager.py) tant que config_data n'a pas encore répondu.
  const puzzleSessionSizeEl = document.getElementById("cfg-lichess-puzzle-session-size");
  if (puzzleSessionSizeEl) {
    puzzleSessionSizeEl.value = (typeof data.lichess_puzzle_session_size === "number")
      ? data.lichess_puzzle_session_size : 25;
  }

  // Cadence favorite (issue #418) — voir _lichessApplyFavoriteCadenceSelection().
  _lichessFavoriteCadence = typeof data.lichess_favorite_cadence === "string" ? data.lichess_favorite_cadence : "";
  _lichessApplyFavoriteCadenceSelection();
  // Libellé du bouton de lancement (issue #390, point 8) — même raison
  // que le tableau des compteurs ci-dessous.
  _lichessPuzzleUpdateStartButtonLabel();

  // Série à jouer des problèmes — mélange/thème/phase (issue #388, point 2)
  // — même mécanisme de mémorisation que la taille de séance ci-dessus.
  // Un nouvel appui sur l'écran de configuration (SPA, pas de rechargement
  // de page) doit pouvoir réinterpréter un thème par défaut pas encore
  // reçu à ce moment-là : "touché par l'utilisateur" est donc réinitialisé
  // à chaque arrivée de config_data, cohérent avec une nouvelle ouverture
  // d'écran.
  _lichessPuzzleSeriesMode = ["mix", "theme", "phase"].includes(data.lichess_puzzle_series_mode)
    ? data.lichess_puzzle_series_mode : "mix";
  _lichessPuzzleStoredTheme = typeof data.lichess_puzzle_theme === "string" ? data.lichess_puzzle_theme : "";
  _lichessPuzzleStoredPhase = LICHESS_PUZZLE_PHASE_KEYS.includes(data.lichess_puzzle_phase)
    ? data.lichess_puzzle_phase : "middlegame";
  _lichessPuzzleThemeTouchedByUser = false;
  // Enchaînement Thème puis Phase (milieu de partie) — issue #409, même
  // mécanisme de mémorisation que la série ci-dessus.
  _lichessPuzzleChainEnabled = !!data.lichess_puzzle_chain_enabled;
  const chainToggle = document.getElementById("lichess-puzzle-chain-toggle");
  if (chainToggle) chainToggle.checked = _lichessPuzzleChainEnabled;
  const chainThemeCountEl = document.getElementById("cfg-lichess-puzzle-chain-theme-count");
  if (chainThemeCountEl) {
    chainThemeCountEl.value = (typeof data.lichess_puzzle_chain_theme_count === "number")
      ? data.lichess_puzzle_chain_theme_count : LICHESS_PUZZLE_CHAIN_COUNT_DEFAUT;
  }
  const chainPhaseCountEl = document.getElementById("cfg-lichess-puzzle-chain-phase-count");
  if (chainPhaseCountEl) {
    chainPhaseCountEl.value = (typeof data.lichess_puzzle_chain_phase_count === "number")
      ? data.lichess_puzzle_chain_phase_count : LICHESS_PUZZLE_CHAIN_COUNT_DEFAUT;
  }
  _lichessPuzzleUpdateSeriesModeButtonsUI();
  _lichessPuzzleRenderThemeOptions();
  _lichessPuzzleRenderPhaseOptions();
  // Compteur du jour (issue #390, point 2) — recalcule le "reste à faire"
  // avec la taille de séance restaurée plus haut, et met en valeur la
  // série ci-dessus tout juste restaurée (issue #393, point 5) — sans
  // effet si _lichessPuzzleDailyCounts n'est pas encore arrivé.
  _lichessPuzzleRenderDailyCounts();

  // Case « Afficher les flèches » de l'écran d'analyse (issue #335) —
  // mémorisée comme lichess_beep_opponent_move ; par défaut cochée
  // (config_manager.py, show_review_arrows: True).
  _reviewArrowsEnabled = data.show_review_arrows !== false;
  const arrowsChk = document.getElementById("review-arrows-toggle");
  if (arrowsChk) arrowsChk.checked = _reviewArrowsEnabled;
  // La valeur mémorisée arrive après le premier rendu de l'écran d'analyse
  // (requête config_get asynchrone) — réapplique l'état réel si l'écran est
  // déjà affiché, plutôt que de rester sur la valeur par défaut du temps
  // de la réponse.
  const panelGameover = document.getElementById("panel-gameover");
  if (panelGameover && panelGameover.style.display !== "none") _reviewUpdateArrows();

  _explHasApiKey = !!data.has_llm_api_key;
  explUpdateChatAvailability();

  _explTtsEnabled = !!data.tts_enabled;
  explUpdateTtsToggle();

  const explVolume = document.getElementById("expl-tts-volume");
  if (explVolume) explVolume.value = data.tts_volume != null ? data.tts_volume : 80;
});

function parametresSave() {
  const provider = document.getElementById("param-llm-provider");
  const apiKey   = document.getElementById("param-llm-api-key");
  const model    = document.getElementById("param-llm-model");
  const lichessToken = document.getElementById("param-lichess-token");
  const playerNames = document.getElementById("param-player-names");
  const ttsOn    = document.getElementById("param-tts-enabled");
  const ttsRate  = document.getElementById("param-tts-rate");
  socket.emit("config_save", {
    llm_provider: provider ? provider.value : "claude",
    // Champ vide = clé/jeton inchangé ; valeur saisie = remplacé (issue #304/#306).
    llm_api_key:  apiKey ? apiKey.value : "",
    llm_model:    model ? model.value : "",
    lichess_token: lichessToken ? lichessToken.value : "",
    // Issue #454 : liste brute (noms séparés par des virgules), normalisée/
    // dédoublonnée côté serveur (config_manager.parse_player_names_input).
    player_names: playerNames ? playerNames.value : "",
    tts_enabled:  ttsOn ? ttsOn.checked : false,
    tts_rate:     ttsRate ? parseInt(ttsRate.value, 10) : 150,
  });
}

let _parametresDeletingKey = false;
let _parametresDeletingLichessToken = false;

function parametresSupprimerCle() {
  _parametresDeletingKey = true;
  socket.emit("config_save", { llm_api_key: "", llm_api_key_delete: true });
}

function parametresSupprimerJetonLichess() {
  _parametresDeletingLichessToken = true;
  socket.emit("config_save", { lichess_token: "", lichess_token_delete: true });
}

socket.on("config_saved", (data) => {
  const wasDeletingKey = _parametresDeletingKey;
  const wasDeletingLichessToken = _parametresDeletingLichessToken;
  _parametresDeletingKey = false;
  _parametresDeletingLichessToken = false;
  if (data && data.ok) {
    const toastKey = wasDeletingLichessToken
      ? "parametres.lichess.toast.jeton_supprime"
      : wasDeletingKey
        ? "parametres.toast.cle_supprimee"
        : "parametres.toast.enregistre";
    afficherToast(t(toastKey), "success");
    // Rafraîchit l'indice affiché (clé/jeton remplacé ou supprimé) sans
    // jamais redemander la clé/le jeton eux-mêmes.
    socket.emit("config_get", {});
  } else {
    afficherToast(t("parametres.toast.erreur"), "warning");
  }
});

// ── Lichess — test de connexion (issue #306, étape L0) ──────────────────────

let _lichessTestEnCours = false;
let _lichessTestGameEnCours = false;
let _lichessHasToken = false;

function lichessTesterConnexion() {
  if (_lichessTestEnCours || _lichessTestGameEnCours) return;
  const btn   = document.getElementById("lichess-test-btn");
  const gameBtn = document.getElementById("lichess-test-game-btn");
  const input = document.getElementById("param-lichess-token");
  const result = document.getElementById("lichess-test-result");
  _lichessTestEnCours = true;
  if (btn) { btn.disabled = true; btn.textContent = t("common.chargement"); }
  if (gameBtn) gameBtn.disabled = true;
  if (result) { result.className = "parametres-lichess-result"; result.textContent = ""; }
  socket.emit("lichess_test_connection", { token: input ? input.value : "" });
}

socket.on("lichess_test_result", (data) => {
  _lichessTestEnCours = false;
  const btn = document.getElementById("lichess-test-btn");
  const gameBtn = document.getElementById("lichess-test-game-btn");
  const result = document.getElementById("lichess-test-result");
  if (btn) { btn.disabled = false; btn.textContent = t("parametres.lichess.tester"); }
  if (gameBtn) gameBtn.disabled = !_lichessHasToken;
  const status = data && data.status;
  // Issue #451 : pseudo Lichess issu du jeton configuré (client.py::
  // test_token) — réutilisé par parsePgn() pour orienter l'échiquier d'un
  // PGN chargé selon le camp de l'utilisateur dans son en-tête. Enregistré
  // indépendamment de la présence de #lichess-test-result dans le DOM.
  if (status === "ok") _reviewRegisterKnownName(data.account);
  // Issue #454 : pseudo ajouté sans doublon à « Mes noms de joueur » côté
  // serveur (config_manager.add_player_name) dès qu'il est confirmé ici —
  // la liste à jour revient avec le résultat, reflétée tout de suite dans
  // le champ si l'écran Paramètres est ouvert.
  if (status === "ok" && Array.isArray(data.player_names)) {
    data.player_names.forEach(_reviewRegisterKnownName);
    const playerNamesEl = document.getElementById("param-player-names");
    if (playerNamesEl) playerNamesEl.value = data.player_names.join(", ");
  }
  if (!result) return;

  if (status === "ok") {
    result.className = "parametres-lichess-result " + (data.has_board_play ? "is-success" : "is-warning");
    const lignes = [t("parametres.lichess.resultat.compte", { compte: data.account || "" })];
    lignes.push(data.has_board_play
      ? t("parametres.lichess.resultat.board_play_ok")
      : t("parametres.lichess.resultat.board_play_manquant"));
    const autres = (data.scopes || []).filter((s) => s !== "board:play");
    if (autres.length) {
      lignes.push(t("parametres.lichess.resultat.autres_droits", { droits: autres.join(", ") }));
    }
    // data.account/data.scopes viennent de Lichess (externe) — textContent
    // échappe automatiquement (issue #303), pas d'innerHTML ici.
    result.textContent = lignes.join(" — ");
  } else if (status === "rate_limited") {
    result.className = "parametres-lichess-result is-warning";
    result.textContent = t("parametres.lichess.resultat.limite");
  } else if (status === "network_error") {
    result.className = "parametres-lichess-result is-error";
    result.textContent = t("parametres.lichess.resultat.reseau");
  } else if (status === "lichess_error") {
    // Issue #368, partie 1 : Lichess a répondu (réseau disponible) mais
    // avec une erreur inattendue — jamais confondu avec un jeton refusé.
    result.className = "parametres-lichess-result is-error";
    result.textContent = t("parametres.lichess.resultat.erreur_lichess");
  } else {
    result.className = "parametres-lichess-result is-error";
    result.textContent = t("parametres.lichess.resultat.invalide");
  }
});

// ── Lichess — test d'une vraie partie (issue #307, étape L1) ────────────────

function lichessTesterPartie() {
  if (_lichessTestEnCours || _lichessTestGameEnCours || !_lichessHasToken) return;
  const btn    = document.getElementById("lichess-test-game-btn");
  const tokenBtn = document.getElementById("lichess-test-btn");
  const result = document.getElementById("lichess-test-result");
  _lichessTestGameEnCours = true;
  if (btn) { btn.disabled = true; btn.textContent = t("common.chargement"); }
  if (tokenBtn) tokenBtn.disabled = true;
  if (result) { result.className = "parametres-lichess-result"; result.textContent = ""; }
  socket.emit("lichess_test_game", {});
}

socket.on("lichess_test_game_result", (data) => {
  _lichessTestGameEnCours = false;
  const btn    = document.getElementById("lichess-test-game-btn");
  const tokenBtn = document.getElementById("lichess-test-btn");
  const result = document.getElementById("lichess-test-result");
  if (btn) { btn.disabled = !_lichessHasToken; btn.textContent = t("parametres.lichess.test_partie.bouton"); }
  if (tokenBtn) tokenBtn.disabled = false;
  if (!result) return;

  const status = data && data.status;
  if (status === "ok") {
    result.className = "parametres-lichess-result is-success";
    const couleur = data.color === "white"
      ? t("parametres.lichess.couleur.blancs")
      : t("parametres.lichess.couleur.noirs");
    // data.opponent vient de Lichess (externe) — textContent échappe
    // automatiquement (issue #303), pas d'innerHTML ici.
    result.textContent = t("parametres.lichess.test_partie.resultat.ok", {
      adversaire: data.opponent || "",
      couleur,
    });
  } else if (status === "missing_scope") {
    result.className = "parametres-lichess-result is-warning";
    result.textContent = t("parametres.lichess.test_partie.resultat.droit_manquant");
  } else if (status === "rate_limited") {
    result.className = "parametres-lichess-result is-warning";
    result.textContent = t("parametres.lichess.resultat.limite");
  } else if (status === "network_error") {
    result.className = "parametres-lichess-result is-error";
    result.textContent = t("parametres.lichess.resultat.reseau");
  } else {
    result.className = "parametres-lichess-result is-error";
    result.textContent = t("parametres.lichess.resultat.invalide");
  }
});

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
  if (_peTool === "") delete _peGrid[key];
  else _peGrid[key] = _peTool;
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

function peOpen(onApply) {
  _peOnApply = onApply;
  _peBuildPalette();
  _peBuildBoard();
  _peTool = null;
  peReset();
  document.getElementById("pe-overlay")?.classList.add("open");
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

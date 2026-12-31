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
  // Issue #527, point 12 : quitter l'écran de saisie "Jouer les coups" du
  // panneau « Recettes » (Finales) avec au moins un coup non enregistré
  // demande confirmation — "Annuler"/"← Retour" de ce panneau sont déjà
  // gardés individuellement (app_finales.js), mais "➕ Nouvelle position"/
  // "← Retour au menu" de l'écran de choix restent, eux, des data-action
  // génériques (send_mode/back_menu, utilisés par de nombreux autres
  // écrans) — interceptés ici UNIQUEMENT quand _finaleRecetteJouerActive
  // est vrai, ce qui n'arrive jamais ailleurs que sur ce sous-écran précis.
  if (typeof _finaleRecetteJouerActive !== "undefined" && _finaleRecetteJouerActive
      && (el.dataset.action === "back_menu" || el.dataset.action === "send_mode")) {
    if (_finaleRecetteJouerHasMoves() && !confirm(t("finales.recettes.jouer.confirm_quitter"))) return;
    _finaleRecetteJouerFermerEcran();
  }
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
    // ── Écran « Nouvelle position » (issue #505) — fonctions dans
    // app_finale_np.js, jamais ici (découpage par écran, voir
    // architecture.md) ; ce commutateur ne fait que relayer le clic.
    case "finale_np_retour":
      sendAction({ type: "finale_np_retour" });
      break;
    case "finale_np_placer_pieces":
      finaleNpPlacerPieces();
      break;
    case "finale_np_ouvrir_import":
      finaleNpOuvrirImport();
      break;
    case "finale_np_analyser_texte":
      finaleNpAnalyserTexte();
      break;
    case "finale_np_annuler_import":
      finaleNpAnnulerImport();
      break;
    case "finale_np_nav_debut":
      finaleNpNaviguer("debut");
      break;
    case "finale_np_nav_reculer":
      finaleNpNaviguer("reculer");
      break;
    case "finale_np_nav_avancer":
      finaleNpNaviguer("avancer");
      break;
    case "finale_np_nav_fin":
      finaleNpNaviguer("fin");
      break;
    case "finale_np_camp":
      finaleNpSetCampAlain(el.dataset.camp);
      break;
    case "finale_np_trait":
      finaleNpSetTrait(el.dataset.trait);
      break;
    case "finale_np_jouer_click":
      finaleNpJouerClick();
      break;
    case "finale_np_ouvrir_enregistrer":
      finaleNpOuvrirEnregistrer();
      break;
    case "finale_np_save_liste":
      finaleNpSetSaveListe(el.dataset.liste);
      break;
    case "finale_np_save_confirmer":
      finaleNpSaveConfirmer();
      break;
    case "finale_np_save_annuler":
      finaleNpSaveAnnuler();
      break;
    // « Tirer au hasard » (issue #508) — fonctions dans app_finale_np.js.
    case "finale_np_ouvrir_tirage":
      finaleNpOuvrirTirage();
      break;
    case "finale_np_annuler_tirage":
      finaleNpAnnulerTirage();
      break;
    case "finale_np_tirage_methode":
      finaleNpTirageSetMethode(el.dataset.methode);
      break;
    case "finale_np_tirage_materiel":
      finaleNpTirageAdjustMateriel(el.dataset.piece, el.dataset.camp, parseInt(el.dataset.delta, 10));
      break;
    case "finale_np_tirage_camp":
      finaleNpTirageSetCamp(el.dataset.camp);
      break;
    case "finale_np_tirage_trait":
      finaleNpTirageSetTrait(el.dataset.trait);
      break;
    case "finale_np_tirage_resultat":
      finaleNpTirageSetResultat(el.dataset.resultat);
      break;
    case "finale_np_tirage_lancer":
      finaleNpTirageLancer();
      break;
    case "finale_np_tirage_remettre_zero":
      finaleNpTirageRemettreAZero();
      break;
    // ── Écran « Puzzles » (onglets, issue #554) — ouverture depuis le menu
    // principal (dernier onglet utilisé, localStorage — jamais d'écran de
    // choix intermédiaire) et bascule d'un onglet à l'autre. Fonctions
    // définies ici (jamais dans app_mes_puzzles.js/app_lichess_puzzles.js) :
    // partagées par les deux onglets/écrans.
    case "open_puzzles":
      openPuzzlesMenu();
      break;
    case "puzzles_tab":
      _puzzlesLastTab = el.dataset.mode;
      // Issue #557 : mémorise toujours le choix, sans aucun message (le
      // message reste pour les autres réglages) — voir _puzzlesTabSilentSave
      // et socket.on("config_saved", ...) plus bas dans ce fichier.
      _puzzlesTabSilentSave = true;
      socket.emit("config_save", { puzzles_last_tab: el.dataset.mode });
      sendAction({ type: "mode", value: el.dataset.mode });
      break;
    // ── Écran « Mes puzzles » (issue #550) — fonctions dans
    // app_mes_puzzles.js, jamais ici (découpage par écran).
    case "mes_puzzles_voir_retour":
      sendAction({ type: "mes_puzzles_voir_retour" });
      break;
    case "mes_puzzles_ajouter":
      mesPuzzlesAjouter();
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
    case "finale_aide_aides":
      finaleOuvrirAideAides();
      break;
    case "exercice_sync":
      sendAction({ type: "exercice_sync" });
      break;
    case "exercice_retry":
      sendAction({ type: "exercice_retry" });
      break;
    case "exercice_retry_same":
      sendAction({ type: "exercice_retry_same" });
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
    case "approfondir_analyse":
      approfondirAnalyse();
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

// Bouton « Puzzles » du menu principal (issue #554) — ouvre directement
// l'onglet le plus récemment utilisé (Puzzles Lichess/Mes puzzles, jamais
// l'ancien écran de choix intermédiaire), "Mes puzzles" par défaut au
// premier passage. Sans jeton Lichess, l'onglet Lichess est grisé comme
// le bouton actuel (_lichessHasToken, app_lichess.js) : on ouvre alors
// toujours "Mes puzzles", quel que soit le dernier onglet mémorisé.
// Mémorisé dans data/config.json (issue #555, clé puzzles_last_tab — jamais
// localStorage, voir _puzzlesLastTab mis à jour par socket.on("config_data")
// et par le case "puzzles_tab" ci-dessus).
let _puzzlesLastTab = "mes_puzzles";
function openPuzzlesMenu() {
  let target = _puzzlesLastTab === "lichess_puzzle" ? "lichess_puzzle" : "mes_puzzles";
  if (target === "lichess_puzzle" && !_lichessHasToken) target = "mes_puzzles";
  sendAction({ type: "mode", value: target });
}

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

  // Même bouton, en cours de partie cette fois (issue #521, point 6) —
  // même infobulle, `disabled` déjà pris en charge via `data-needs-board`.
  const btnRetransGamePhysique = document.getElementById("retrans-game-btn-physical");
  if (btnRetransGamePhysique) {
    btnRetransGamePhysique.title = !_boardOk ? t("menu.hh.requiert_echiquier") : "";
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

  // Issue #535 : l'ancien déplacement dynamique du wrapper HH (en bas de
  // la colonne Jouer si non connecté, avant Labo sinon) est retiré —
  // Labo a rejoint la nouvelle colonne Exercices, et l'ordre statique
  // demandé pour la colonne Jouer (Pédagogique, Lichess, Humain vs
  // Humain) place déjà HH en dernier dans les deux cas.

  // Partie Lichess réelle — nécessite toujours l'échiquier physique
  // (inchangé), mais mis à jour ici aussi (pas seulement par la réponse
  // config_data) pour refléter une connexion/déconnexion de l'échiquier
  // survenue pendant que l'écran Lichess est déjà ouvert, sans recharger
  // la page (issue #365).
  const btnStartLichess = document.getElementById("btn-start-lichess");
  if (btnStartLichess) btnStartLichess.disabled = !_boardOk || !_lichessHasToken || !_lichessNetworkAvailable;

  _applyLichessCardState();
  _applyLichessPuzzleCardState();
  _lichessPuzzleSyncDisplayMode();
  _applyLichessPuzzleBoardState();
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

// autoConnect: false (issue #467) — la connexion réseau n'est lancée qu'à
// DOMContentLoaded, une fois tous les scripts synchrones de la page chargés
// ET exécutés (voir "Découpe d'app.js par écran" dans
// docs/contexte/architecture.md). Sans cela, server.py::on_connect émet
// "app_state" dès la connexion, et son gestionnaire côté navigateur peut
// lui-même réémettre une requête (ex. "config_get") dont la réponse arrive
// avant que les fichiers app_*.js suivants n'aient fini de s'exécuter —
// ReferenceError selon le timing (constaté #465, contourné ponctuellement à
// l'époque, corrigé à la source ici). Tous les `socket.on(...)` de tous les
// fichiers s'enregistrent normalement avant cette connexion : l'objet
// `socket` est créé ici, au même endroit qu'avant.
const socket = io({ autoConnect: false });
document.addEventListener("DOMContentLoaded", () => socket.connect());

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
  // Issue #543 : écran Puzzles Lichess, séparé de l'écran ci-dessus.
  const cfgLichessPuzzle = document.getElementById("screen-config-lichess-puzzle");
  if (cfgLichessPuzzle) cfgLichessPuzzle.style.display = data.state === "config_lichess_puzzle" ? "flex" : "none";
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

  // Finales (issue #481) — liste (choix) et partie en cours
  const finalesEl = document.getElementById("screen-finales");
  if (finalesEl) finalesEl.style.display = data.state === "finales" ? "flex" : "none";
  const finalePlayingEl = document.getElementById("screen-finale-playing");
  if (finalePlayingEl) finalePlayingEl.style.display = data.state === "finale_playing" ? "flex" : "none";
  const finaleNpEl = document.getElementById("screen-finale-np");
  if (finaleNpEl) finaleNpEl.style.display = data.state === "finale_np" ? "flex" : "none";
  // Issue #535 : Finales/« Nouvelle position » tournent désormais TOUJOURS
  // en mode virtuel côté serveur, sans jamais passer par _launchVirtual
  // (carte menu sans case « Mode virtuel » pour Finales, bouton "Nouvelle
  // position" en data-action="send_mode" direct) — sans ceci, _virtualMode
  // resterait faux côté client et _virtSyncChess (appelé seulement si
  // _virtualMode, plus bas dans ce fichier) ne synchroniserait jamais
  // _chessInstance avec le FEN reçu du serveur à chaque "finale_etat".
  if (data.state === "finales" || data.state === "finale_playing" || data.state === "finale_np") {
    _virtualMode = true;
  }
  if (data.state === "finales") finaleRenderListes(data);
  if (data.state === "finale_playing") finaleInitPlaying(data);
  if (data.state === "finale_np") finaleNpRender(data);

  // « Mes puzzles » (issue #550, onglets #554) — liste et formulaire
  // d'ajout/modification, fonctionnant hors ligne. Plus d'écran de choix
  // intermédiaire (#screen-puzzles, retiré par #554) : l'onglet « Puzzles
  // Lichess » de cet écran mène à #screen-config-lichess-puzzle (même paire
  // d'onglets là-bas, voir app_lichess_puzzles.js).
  const mesPuzzlesEl = document.getElementById("screen-mes-puzzles");
  if (mesPuzzlesEl) mesPuzzlesEl.style.display = data.state === "mes_puzzles" ? "flex" : "none";
  const mesPuzzlesEditEl = document.getElementById("screen-mes-puzzles-edit");
  if (mesPuzzlesEditEl) mesPuzzlesEditEl.style.display = data.state === "mes_puzzles_edit" ? "flex" : "none";
  const mesPuzzlesVoirEl = document.getElementById("screen-mes-puzzles-voir");
  if (mesPuzzlesVoirEl) mesPuzzlesVoirEl.style.display = data.state === "mes_puzzles_voir" ? "flex" : "none";
  if (data.state === "mes_puzzles") mesPuzzlesRender(data);
  if (data.state === "mes_puzzles_edit") mesPuzzlesEditRender(data);
  if (data.state === "mes_puzzles_voir") mesPuzzlesVoirRender(data);

  // Séance de jeu « Mes puzzles » (issue #552) — même principe que ci-dessus.
  const mesPuzzlesJouerEl = document.getElementById("screen-mes-puzzles-jouer");
  if (mesPuzzlesJouerEl) mesPuzzlesJouerEl.style.display = data.state === "mes_puzzles_jouer" ? "flex" : "none";
  const mesPuzzlesJouerBilanEl = document.getElementById("screen-mes-puzzles-jouer-bilan");
  if (mesPuzzlesJouerBilanEl) mesPuzzlesJouerBilanEl.style.display = data.state === "mes_puzzles_jouer_bilan" ? "flex" : "none";
  if (data.state === "mes_puzzles_jouer") mesPuzzlesJouerRender(data);
  if (data.state === "mes_puzzles_jouer_bilan") mesPuzzlesJouerRenderBilan(data);

  // Écran "Mes statistiques" (issue #442) : purement client, jamais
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
      _exOuvertures = data.ouvertures;
      _exMesLignes  = data.mes_lignes  || [];
      _exLigneStats = data.ligne_stats || {};
      if (_exTab === "mes-lignes") {
        exRenderMesLignes(_exMesLignes);
      } else {
        exRenderOuvertures(_exOuvertures);
      }
    }
    // Issue #519 : la flèche "remonter en haut" doit refléter tout de suite
    // la position réelle de la page au moment où cet écran redevient
    // visible (retour d'un Drill notamment) — pas seulement au prochain
    // évènement "scroll".
    _exUpdateScrollTopBtn();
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
    // socket.on("lichess_puzzle_result") (app_lichess_puzzles.js), comme avant cette issue.
    const ratingEl = document.getElementById("lichess-puzzle-rating");
    if (ratingEl) ratingEl.textContent = t("lichess.puzzle.cote_masquee");
    // Cote du joueur (issue #390, point 1) — affichée dès le début, mise à
    // jour après chaque résultat (voir _PuzzleSessionTracker.record côté
    // serveur) ou par l'arrivée différée de socket.on("lichess_puzzle_player_rating")
    // (app_lichess_puzzles.js) ; rien si inconnue (jamais de valeur inventée).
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
    // socket.on("lichess_puzzle_result") (app_lichess_puzzles.js) une fois le précédent terminé.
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
    // socket.on("lichess_puzzle_result") (app_lichess_puzzles.js).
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
    // Issue #546 : navigation dans la solution du problème PRÉCÉDENT (s'il
    // y en avait une) jamais conservée pour ce nouveau problème.
    _lichessPuzzleResetSolutionNav();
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
  // Issue #543 : écran Puzzles Lichess (config_lichess_puzzle) séparé de
  // l'écran Parties en ligne (config_lichess) — même minuterie réseau
  // PARTAGÉE (une seule primitive setInterval dans app_lichess.js, voir
  // test_issue412_lichess_net_indicator_e2e.py), un seul point d'entrée/
  // sortie ci-dessous ; ce qui est spécifique à chaque écran reste séparé
  // (adversaire/cadence pour les parties, tableau de bord/thèmes pour les
  // problèmes, déjà gérés par leurs fonctions dédiées plus haut/bas).
  _onLichessPuzzleConfigScreen = (data.state === "config_lichess_puzzle");
  if (data.state === "config_lichess" || data.state === "config_lichess_puzzle") {
    socket.emit("config_get", {});
    // Issue #504, point 3 : la recherche de thème est toujours vide à une
    // vraie ouverture de cet écran — jamais à une simple reconstruction de
    // la liste (tableau de bord tardif, changement de langue, favori
    // cliqué), voir _lichessPuzzleResetThemeSearch (app_lichess_puzzles.js).
    _lichessPuzzleResetThemeSearch();
    // Issue #366, partie 2 : sans échiquier connecté, « Sur l'écran » est
    // sélectionné dès l'affichage pour que « Jouer un problème » soit
    // utilisable tout de suite (sans écraser la préférence mémorisée).
    _lichessPuzzleSyncDisplayMode();
    _applyLichessPuzzleBoardState();
    if (data.state === "config_lichess") {
      // Issue #344, point 1 : « Contre un humain » présélectionné et
      // « Partie classée » cochée par défaut à CHAQUE ouverture de cet écran
      // (pas seulement au premier chargement de la page) — sans objet sur
      // l'écran Puzzles (aucun adversaire à choisir).
      selectOpponentTypeLichess("human");
    }
    // Retour à l'écran de configuration forcé par un échec de création de
    // partie, ou de lancement d'un problème (issue #311, point 1 ; #543) —
    // les réglages déjà saisis restent dans les champs (SPA, rien à restaurer).
    if (data.toast_message_key || data.toast_message) {
      const msg = data.toast_message_key ? t(data.toast_message_key, data.toast_vars || {}) : data.toast_message;
      afficherToast(msg, data.toast_type || "warning", !!data.toast_persistent);
    }
    // Réseau (issue #368, partie 1 ; étendu à l'écran Puzzles par #543) :
    // revérifié à CHAQUE arrivée réelle sur l'un de ces deux écrans (pas
    // seulement la toute première, contrairement au bandeau du menu
    // principal) — une minuterie raisonnable tourne tant que l'un des deux
    // reste ouvert ; état déjà connu appliqué immédiatement en attendant la
    // réponse de la vérification.
    if (data.state === "config_lichess") {
      _applyLichessNetworkState();
      _lichessUpdateCadenceMention();
    } else {
      _lichessPuzzleApplyNetworkState();
    }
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
    // (voir socket.on("lichess_new_rating", ...) dans app_lichess.js — jamais de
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
    // (socket.on("game_over"), plus bas dans ce fichier), le chemin back_menu envoie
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
    _applyLichessPuzzleCardState();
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

// Issue #426 : inverse de _lichessRatingSuffix (app_lichess.js) — le nom affiché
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
  if (data.fen) renderBoardPosInit(data.fen);
});

// ── UI — utilitaires (toast, boutons, historique, PGN) ────

// Rafraîchit les labels dynamiques (non data-i18n) après un changement de langue.
function _refreshDynamicLabels() {
  // i18n.js peut appeler cette fonction dès la fin du fetch de la locale,
  // avant même que tous les <script> de index.html soient chargés et exécutés
  // (ex. app_lichess.js, app_labo.js) — elle utilise pourtant leurs fonctions.
  // Tant que le document est encore en cours de chargement, ne rien faire :
  // le passage complet est de toute façon garanti plus tard par
  // _applyLocaleReadyLabels() (DOMContentLoaded, cf. plus bas).
  if (document.readyState === "loading") return;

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

  // Re-rendre les éléments dynamiques du labo si l'écran est visible.
  // getComputedStyle (pas style.display) : avant le premier app_state, ces
  // écrans sont masqués par la feuille CSS et leur style.display inline est
  // encore vide — style.display !== "none" les prendrait à tort pour visibles.
  const screenLabo = document.getElementById("screen-labo");
  if (screenLabo && getComputedStyle(screenLabo).display !== "none") {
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

  // Re-rendre les labels retranscription si l'écran est visible (cf. note ci-dessus)
  const screenRetransGame = document.getElementById("screen-retrans-game");
  if (screenRetransGame && getComputedStyle(screenRetransGame).display !== "none") {
    _retransUpdateTurn();
    _retransUpdatePlayerNames();
  }

  // Re-rendre la liste exercices si l'écran est visible (cf. note ci-dessus)
  const screenEx = document.getElementById("screen-exercices");
  if (screenEx && getComputedStyle(screenEx).display !== "none") {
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
function _applyLocaleReadyLabels() {
  const _langSel = document.getElementById('lang-selector');
  if (_langSel) _langSel.value = i18n.locale();
  i18n.applyToDOM();
  _refreshDynamicLabels();
}
// Si window.i18nReady est déjà résolue au moment où app.js termine son exécution
// synchrone, un .then() direct s'exécuterait comme microtâche PENDANT que le
// navigateur attend encore le réseau pour les balises <script> suivantes de
// index.html (app_exercices.js, app_retranscription.js) — _refreshDynamicLabels()
// y appelle des fonctions de ces écrans (ex. _retransUpdateTurn) qui seraient alors
// encore indéfinies (ReferenceError constaté sous charge, issue #462; un simple
// setTimeout(0) ne suffit pas non plus : il peut lui aussi s'intercaler pendant
// cette même attente réseau). "DOMContentLoaded" ne survient qu'une fois TOUTES
// les balises <script> synchrones chargées ET exécutées — seul signal fiable ici.
if (window.i18nReady) window.i18nReady.then(() => {
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", _applyLocaleReadyLabels, { once: true });
  } else {
    _applyLocaleReadyLabels();
  }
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


function _setNavControls(enabled) {
  ["btn-autoplay", "autoplay-speed", "btn-review-prev", "btn-review-next"].forEach(id => {
    const el = document.getElementById(id);
    if (!el) return;
    el.disabled = !enabled;
    el.style.opacity = enabled ? "1" : "0.4";
    el.style.pointerEvents = enabled ? "auto" : "none";
  });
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


// ── Pause ──────────────────────────────────────────────────────────────────

let _pauseReviewFens    = [];
let _pauseReviewMoves   = [];
let _pauseReviewIdx     = 0;
let _pauseChangerCouleur = false;  // toggle local pendant la pause
let _pauseIsAuto         = false;  // true = pause auto (après coup), false = pause manuelle

// ── Rendu échiquier avec cases en erreur ──────────────────────────────────
// Compare la position attendue et la position physique, et marque les cases
// qui diffèrent (fond rouge translucide ; case vidée si elle devrait être
// vide). Partagée par la partie (renderBoardWithErrors ci-dessous, idPrefix
// "sq-") et le Laboratoire (laboRenderBoardWithErrors dans app_labo.js,
// idPrefix "labo-sq-") : chaque écran garde son propre rendu de la position
// (renderBoard/laboRenderBoard), seules la comparaison et le marquage sont
// communs.
function _virtMarkErrorSquares(expectedFen, physicalFen, idPrefix) {
  if (!physicalFen || physicalFen === expectedFen) return;
  const expected = fenToBoard(expectedFen);
  const physical = fenToBoard(physicalFen);
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const id  = `${file}-${rank}`;
      const sq  = document.getElementById(`${idPrefix}${id}`);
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

function renderBoardWithErrors(expectedFen, physicalFen) {
  // Afficher la position attendue (pièces correctes à 100%)
  renderBoard(expectedFen, null, null, null, null, null, null);
  _virtMarkErrorSquares(expectedFen, physicalFen, "sq-");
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
// Logique de clic partagée par tous les échiquiers virtuels de l'application
// (partie #board, exercices #ex-board, Laboratoire #labo-board). Un nouvel
// écran qui a besoin d'un échiquier virtuel cliquable ajoute une entrée dans
// _VIRT_BOARDS (conteneur, préfixe des identifiants de case, couleur
// autorisée au premier clic) plutôt que de copier cette logique — voir
// docs/contexte/architecture.md. Les problèmes Lichess (app_lichess_puzzles.js,
// _puzzleOnSquareClick et consorts) restent à part, volontairement : leurs
// coups légaux viennent toujours du serveur, jamais de chess.js (fair-play),
// donc cette logique partagée ne leur est ni appliquée ni applicable.

let _virtSelected   = null;   // case sélectionnée : format file-rank ex "4-1"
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

// Nettoie les highlights virtuels de TOUS les échiquiers — utilisé pour
// l'effet global du retour au menu (_virtDeactivateBoard ci-dessous).
function _virtClearHighlights() {
  document.querySelectorAll(".virt-selected, .virt-legal, .virt-legal-capture").forEach(sq => {
    sq.classList.remove("virt-selected", "virt-legal", "virt-legal-capture");
  });
}

// Nettoie les highlights d'un seul échiquier — utilisé pendant une suite de
// clics normale sur cet échiquier.
function _virtClearBoardHighlights(containerId) {
  document.querySelectorAll(`#${containerId} .virt-selected, #${containerId} .virt-legal, #${containerId} .virt-legal-capture`)
    .forEach(sq => sq.classList.remove("virt-selected", "virt-legal", "virt-legal-capture"));
}

// Fabrique le handler de clic d'un échiquier virtuel à partir de sa
// description (cfg : containerId, idPrefix, firstClickColor — voir
// _VIRT_BOARDS plus bas). Un seul exemplaire du handler est créé par
// échiquier, pour qu'addEventListener/removeEventListener reçoivent
// toujours la même référence de fonction.
function _virtMakeSquareClickHandler(cfg) {
  return function virtSquareClick(e) {
    const sq = e.target.closest(".square");
    if (!sq || !sq.id.startsWith(cfg.idPrefix)) return;

    const coord = sq.id.slice(cfg.idPrefix.length); // ex "4-1"
    const alg   = _coordToAlg(coord);                // ex "e2"

    if (_virtSelected === null) {
      // ── Premier clic : sélectionner une pièce ──
      if (!_chessInstance) return;
      const piece = _chessInstance.get(alg);
      if (!piece) return;
      // Vérifier que c'est bien une pièce que cet échiquier autorise à
      // sélectionner (le trait pour la partie/le Laboratoire ; la couleur
      // du joueur humain pour les exercices, voir _VIRT_BOARDS.exercices).
      if (piece.color !== cfg.firstClickColor()) return;

      const dests = _virtGetLegalDests(alg);
      if (dests.length === 0) return;  // pièce clouée ou sans coup légal

      _virtSelected   = coord;
      _virtLegalDests = dests;

      // Highlights
      _virtClearBoardHighlights(cfg.containerId);
      sq.classList.add("virt-selected");
      if (_virtShowLegal) {
        dests.forEach(destCoord => {
          const destSq = document.getElementById(`${cfg.idPrefix}${destCoord}`);
          if (!destSq) return;
          const hasPiece = _chessInstance.get(_coordToAlg(destCoord));
          destSq.classList.add(hasPiece ? "virt-legal-capture" : "virt-legal");
        });
      }

    } else {
      // ── Deuxième clic ──
      if (coord === _virtSelected) {
        // Désélectionner
        _virtClearBoardHighlights(cfg.containerId);
        _virtSelected   = null;
        _virtLegalDests = [];
        return;
      }

      if (_virtLegalDests.includes(coord)) {
        // Coup légal — envoyer
        const fromAlg = _coordToAlg(_virtSelected);
        const toAlg   = _coordToAlg(coord);
        const uci     = fromAlg + toAlg;

        _virtClearBoardHighlights(cfg.containerId);
        _virtSelected   = null;
        _virtLegalDests = [];

        // Issue #527, point 14 : "cfg.onMove" (si présent) remet le coup à
        // l'appelant (ex. l'écran de saisie "Jouer les coups" des Finales)
        // au lieu de l'envoyer au serveur — SEUL cet échiquier-là (voir
        // _VIRT_BOARDS.recette) ; tous les autres restent inchangés
        // (onMove absent => comportement d'origine, socket.emit).
        if (_virtIsPromotion(fromAlg, toAlg)) {
          _virtAskPromotion(promo => {
            if (cfg.onMove) cfg.onMove(uci + promo);
            else socket.emit("virtual_move", { uci: uci + promo });
          });
        } else {
          if (cfg.onMove) cfg.onMove(uci);
          else socket.emit("virtual_move", { uci: uci });
        }

      } else {
        // Clic sur une autre pièce — changer la sélection selon le trait,
        // puis repasse par le contrôle du premier clic ci-dessus : pour les
        // exercices, c'est donc bien firstClickColor() (couleur du joueur)
        // qui tranche la resélection, pas ce test-ci.
        const piece = _chessInstance ? _chessInstance.get(alg) : null;
        if (piece && piece.color === _chessInstance.turn()) {
          _virtClearBoardHighlights(cfg.containerId);
          _virtSelected   = null;
          _virtLegalDests = [];
          // Re-sélectionner
          virtSquareClick(e);
        } else {
          // Clic invalide — désélectionner
          _virtClearBoardHighlights(cfg.containerId);
          _virtSelected   = null;
          _virtLegalDests = [];
        }
      }
    }
  };
}

// Description de chaque échiquier virtuel cliquable de l'application.
const _VIRT_BOARDS = {
  party: {
    containerId:     "board",
    idPrefix:        "sq-",
    firstClickColor: () => _chessInstance.turn(),
  },
  exercices: {
    // Issue #479 : au premier clic, c'est la couleur du joueur humain qui
    // autorise la sélection, pas celle qui a le trait (l'adversaire — le
    // livre d'ouvertures — ne clique jamais sur cet échiquier).
    containerId:     "ex-board",
    idPrefix:        "ex-sq-",
    firstClickColor: () => _exHumanColor,
  },
  labo: {
    containerId:     "labo-board",
    idPrefix:        "labo-sq-",
    firstClickColor: () => _chessInstance.turn(),
  },
  // Issue #481 : comme les exercices, seul Alain clique sur cet échiquier
  // (jamais l'ordinateur) — la couleur autorisée est la sienne (_finaleCampAlain,
  // app_finales.js), pas celle qui a le trait.
  finales: {
    containerId:     "finale-board",
    idPrefix:        "finale-sq-",
    firstClickColor: () => _finaleCampAlain,
  },
  // Issue #527, partie B : écran de saisie "Jouer les coups" du panneau
  // « Recettes » — Alain joue les DEUX camps (jamais l'ordinateur), donc
  // la couleur autorisée au premier clic est celle qui a le trait, comme
  // "party"/"labo" — "onMove" (jamais présent ailleurs, voir
  // _virtMakeSquareClickHandler ci-dessus) remet le coup à l'écran de
  // saisie au lieu de l'envoyer au serveur : aucune partie/aucun autre
  // mode ne voit jamais un coup joué ici (point 13).
  recette: {
    containerId:     "finale-recette-board",
    idPrefix:        "finale-recette-sq-",
    firstClickColor: () => _chessInstance.turn(),
    onMove:          (uci) => finaleRecetteJouerHandleMove(uci),
  },
  // Issue #550 : écran de saisie "Jouer les coups" du formulaire « Mes
  // puzzles » — même principe que "recette" ci-dessus (Alain joue les deux
  // camps, onMove remet le coup à l'écran de saisie au lieu de l'envoyer
  // au serveur).
  mp_jouer: {
    containerId:     "mp-edit-jouer-board",
    idPrefix:        "mp-edit-jouer-sq-",
    firstClickColor: () => _chessInstance.turn(),
    onMove:          (uci) => mesPuzzlesEditJouerHandleMove(uci),
  },
  // Issue #552 : écran de séance de jeu « Mes puzzles » — contrairement à
  // "mp_jouer" ci-dessus (saisie de solution, Alain joue les deux camps en
  // local), ici Alain ne joue QUE son propre camp (_mpjCampAlain,
  // app_mes_puzzles_jouer.js — les réponses de l'autre camp sont jouées par
  // le serveur) : la couleur autorisée au premier clic est la sienne, comme
  // "finales"/"exercices", jamais celle au trait. "onMove" remet le coup à
  // l'écran de jeu (sendAction, jamais socket.emit("virtual_move") : aucun
  // thread/boucle de jeu ne consomme ce canal générique ici, voir
  // mes_puzzles_jouer.py — entièrement synchrone).
  mp_play: {
    containerId:     "mpj-board",
    idPrefix:        "mpj-sq-",
    firstClickColor: () => _mpjCampAlain,
    onMove:          (uci) => mesPuzzlesJouerHandleMove(uci),
  },
};
Object.values(_VIRT_BOARDS).forEach(cfg => { cfg.handler = _virtMakeSquareClickHandler(cfg); });

// Noms conservés (référencés par des commentaires/tests ailleurs) — ce sont
// directement les handlers stables de chaque échiquier, pas des relais.
const _virtOnSquareClick     = _VIRT_BOARDS.party.handler;
const _virtOnExSquareClick   = _VIRT_BOARDS.exercices.handler;
const _virtOnLaboSquareClick = _VIRT_BOARDS.labo.handler;

// Active le clic sur un échiquier virtuel. Toujours retiré avant d'être
// rajouté : la même référence de fonction stable (cfg.handler) suffirait en
// théorie à éviter un double attachement (le navigateur déduplique un
// addEventListener identique en type+callback+capture), mais ce retrait
// explicite ne dépend plus de cette garantie implicite.
function _virtActivateVirtBoard(key) {
  const cfg   = _VIRT_BOARDS[key];
  const board = document.getElementById(cfg.containerId);
  if (!board) return;
  board.removeEventListener("click", cfg.handler);
  board.addEventListener("click", cfg.handler);
}

function _virtActivateBoard()     { _virtActivateVirtBoard("party"); }
function _virtActivateExBoard()   { _virtActivateVirtBoard("exercices"); }
function _virtActivateLaboBoard() { _virtActivateVirtBoard("labo"); }

function _virtDeactivateBoard() {
  const cfg   = _VIRT_BOARDS.party;
  const board = document.getElementById(cfg.containerId);
  if (board) board.removeEventListener("click", cfg.handler);
  // Effet global conservé (retour au menu, quel que soit l'écran quitté) :
  // efface aussi les surbrillances restées sur les échiquiers exercices/
  // Laboratoire. _virtSelected/_virtLegalDests sont partagés par les trois
  // échiquiers et remis à zéro ici dans tous les cas.
  _virtClearHighlights();
  _virtSelected   = null;
  _virtLegalDests = [];
}

function _virtDeactivateLaboBoard() {
  const cfg   = _VIRT_BOARDS.labo;
  const board = document.getElementById(cfg.containerId);
  if (board) board.removeEventListener("click", cfg.handler);
  _virtClearBoardHighlights(cfg.containerId);
  _virtSelected   = null;
  _virtLegalDests = [];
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
socket.on("init", (data) => {
  if (!_virtualMode) return;
  _virtSyncChess(data.fen || "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
  _virtActivateBoard();
});

socket.on("virtual_move_illegal", (data) => {
  // Seule occurrence historique de "showToast" (jamais défini — la fonction
  // réelle est afficherToast) : touchait TOUS les modes virtuels, pas
  // seulement Finales (#482, point B).
  afficherToast(t("toast.coup_illegal", { uci: data.uci || "" }), "warning");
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

buildBoard();
_buildBoardPosInit(false);
renderBoard(currentFen, null, null, null, null, null, null);
// Griser les contrôles nav au démarrage (pas de partie chargée)
_setNavControls(false);
toggleVirtualMode(false);  // init bulles desc gauche/droite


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

// ── Panneau Paramètres (jeton Lichess + réglages partagés) ──────────────────
// Le reste de l'écran (issue #469) est dans app_parametres.js ; les deux
// gestionnaires ci-dessous sont partagés par toute l'application et restent
// ici (voir docs/contexte/architecture.md).

socket.on("config_data", (data) => {
  if (!data) return;
  const lichessToken = document.getElementById("param-lichess-token");
  const lichessHint  = document.getElementById("param-lichess-token-hint");
  // Issue #454 : « Mes noms de joueur » enregistrés (data/config.json) —
  // rechargés dès le démarrage (data.state === "menu" déclenche déjà
  // config_get, voir socket.on("app_state")) et fusionnés dans
  // _knownUserNames (#451) en plus des identités apprises pendant la
  // session, jamais à leur place.
  const playerNamesEl = document.getElementById("param-player-names");
  const savedPlayerNames = Array.isArray(data.player_names) ? data.player_names : [];
  savedPlayerNames.forEach(_reviewRegisterKnownName);
  if (playerNamesEl) playerNamesEl.value = savedPlayerNames.join(", ");
  // Le jeton Lichess n'est jamais renvoyé par le serveur (issue #306),
  // seul un indice (4 derniers caractères) l'est.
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
  _applyLichessPuzzleCardState();
  const banner = document.getElementById("board-warning-banner-config-lichess");
  if (banner) banner.classList.toggle("hidden", _boardOk);
  // Issue #543 : même bandeau échiquier absent, scopé au nouvel écran Puzzles.
  const bannerPuzzle = document.getElementById("board-warning-banner-config-lichess-puzzle");
  if (bannerPuzzle) bannerPuzzle.classList.toggle("hidden", _boardOk);
  const btnStartLichess = document.getElementById("btn-start-lichess");
  if (btnStartLichess) btnStartLichess.disabled = !_boardOk || !_lichessHasToken || !_lichessNetworkAvailable;
  _applyLichessNetworkState();
  _lichessPuzzleApplyNetworkState();

  // Case « Bip quand l'adversaire joue » (issue #331, point 1) — mémorisée
  // dans config.json ; valeur par défaut décochée (config_manager.py).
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

  // Dernier onglet Puzzles ouvert (issue #555) — voir openPuzzlesMenu() ci-dessus.
  _puzzlesLastTab = data.puzzles_last_tab === "lichess_puzzle" ? "lichess_puzzle" : "mes_puzzles";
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
  // Favoris des thèmes (issue #504) — restaurés depuis config.json comme le
  // reste des réglages ci-dessus (voir app_lichess_puzzles.js).
  _lichessPuzzleApplyFavoritesFromConfig(data);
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
});

let _parametresDeletingLichessToken = false;
// Issue #557 : sauvegarde silencieuse du dernier onglet Puzzles (case
// "puzzles_tab" ci-dessus) — consommé une seule fois ici, jamais pour les
// autres réglages (champ laissé à false avant tout autre config_save).
let _puzzlesTabSilentSave = false;

socket.on("config_saved", (data) => {
  const wasDeletingLichessToken = _parametresDeletingLichessToken;
  const wasPuzzlesTabSave = _puzzlesTabSilentSave;
  _parametresDeletingLichessToken = false;
  _puzzlesTabSilentSave = false;
  if (wasPuzzlesTabSave) {
    socket.emit("config_get", {});
    return;
  }
  if (data && data.ok) {
    const toastKey = wasDeletingLichessToken
      ? "parametres.lichess.toast.jeton_supprime"
      : "parametres.toast.enregistre";
    afficherToast(t(toastKey), "success");
    // Rafraîchit l'indice affiché (jeton remplacé ou supprimé) sans
    // jamais redemander le jeton lui-même.
    socket.emit("config_get", {});
  } else {
    afficherToast(t("parametres.toast.erreur"), "warning");
  }
});

let _lichessHasToken = false;




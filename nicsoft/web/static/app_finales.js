/**
 * AlChess — écran Finales (issue #481, étape 2b du portage ChessCoach)
 *
 * Écran de choix d'une finale ou d'un mat de la bibliothèque
 * (nicsoft/modes/finales/finales.py) et déroulement de la partie contre
 * Stockfish pleine force (nicsoft/core/game_manager_modes/finales.py).
 * Mode virtuel UNIQUEMENT pour l'instant — le serveur refuse de lancer une
 * partie autrement (voir docs/contexte/finales.md) ; cet écran ne fait
 * qu'afficher le message d'erreur qu'il renvoie dans ce cas.
 *
 * Chargé après app.js dans index.html (juste après app_lichess_puzzles.js).
 * `socket` est déclaré dans app.js, connecté à DOMContentLoaded.
 */

// ── État de l'écran ──────────────────────────────────────────────────────────

let _finaleCampAlain        = "w";    // couleur d'Alain ("w"/"b") — lue depuis finale_etat
let _finaleHachures         = true;   // case « Hachures », mémorisée côté serveur (config.json, #478/#481/#484)
let _finaleIndice           = false;  // case « Indice : coup à jouer », mémorisée côté serveur (config.json, #487)
let _finaleCoupDu           = true;   // case « Montrer le coup que j'aurais dû jouer », mémorisée côté serveur (config.json, #489)
let _finaleAdversaireVarie  = true;   // case « Défenses variées de l'adversaire », mémorisée côté serveur (config.json, #487)
let _finaleCinquanteAffiche = false;  // le bandeau de nulle des 50 coups ne s'affiche qu'une fois par épisode
let _finaleLastEtat         = null;
let _finaleEnReflexion      = false;  // true entre le coup d'Alain et le retour du trait (#482)
let _finaleEtape            = null;   // "demonstration"/"partie_libre" — issue #496, étape 4a

// ── Réglage « Hachures » (config.json, jamais localStorage — #478/#481/#484) ─
// Case désormais dans l'écran de la partie seulement (#finale-playing-hachures,
// issue #484) : active à tout moment, partie terminée comprise, effet
// immédiat sur l'échiquier (finaleMarkHachures ci-dessous).

function finaleSaveHachuresPref(checked) {
  _finaleHachures = !!checked;
  socket.emit("config_save", { finales_hachures: _finaleHachures });
  if (_finaleLastEtat) finaleMarkHachures(_finaleLastEtat.hachures || []);
}

// ── Réglage « Indice : coup à jouer » (config.json, issue #487) ─────────────
// Active à tout moment, effet immédiat : config_save persiste la valeur
// (relue au prochain lancement) ET une action dédiée ("finale_indice_toggle")
// déclenche tout de suite un calcul côté serveur si c'est déjà au trait
// d'Alain — jamais via config_save seul, qui ne ferait rien avant le
// prochain évènement "finale_etat". Décochée : l'indice affiché disparaît
// immédiatement, sans attendre le serveur (aucun calcul/envoi tant qu'elle
// reste décochée, voir core/game_manager_modes/finales.py::_IndiceCoordinator).
function finaleToggleIndice(checked) {
  _finaleIndice = !!checked;
  socket.emit("config_save", { finales_indice: _finaleIndice });
  if (!_finaleIndice) finaleMarkIndice(null);
  sendAction({ type: "finale_indice_toggle", value: _finaleIndice });
}

// ── Réglage « Montrer le coup que j'aurais dû jouer » (config.json, issue
// #489) : relu FRAIS par le serveur à chaque coup d'Alain (même principe
// que « Défenses variées », ci-dessous) — aucun calcul tables/moteur côté
// serveur tant qu'elle reste décochée. Décochée : masque tout de suite la
// case rouge ET les parenthèses déjà affichées, sans attendre le serveur
// (même esprit que finaleToggleIndice — jamais un flash du dernier état
// avant que le prochain finale_etat ne confirme la case décochée).
function finaleToggleCoupDu(checked) {
  _finaleCoupDu = !!checked;
  socket.emit("config_save", { finales_coup_du: _finaleCoupDu });
  if (_finaleLastEtat) {
    finaleMarkCoupDu(_finaleCoupDu ? _finaleLastEtat.dernier_coup_du : null);
    finaleRenderMoves(_finaleLastEtat.coups || [], _finaleLastEtat.camp_depart, _finaleLastEtat.fullmove_depart, _finaleLastEtat.coup_du || []);
  }
}

// ── Réglage « Défenses variées de l'adversaire » (config.json, issue #487) ──
// Relu FRAIS par le serveur à chaque coup de l'ordinateur (jamais mémorisé
// au lancement) : la persistance par config_save suffit, le changement
// s'applique de lui-même dès le prochain coup — voir core/game_manager_modes/
// finales.py::jouer_fn_adversaire.
function finaleToggleAdversaireVarie(checked) {
  _finaleAdversaireVarie = !!checked;
  socket.emit("config_save", { finales_adversaire_varie: _finaleAdversaireVarie });
}

// ── Écran de choix (deux listes) ─────────────────────────────────────────────

function _finaleEntryRow(entree) {
  const row = document.createElement("div");
  row.style.cssText = "display:flex; align-items:center; gap:0.6rem; padding:0.5rem 0.75rem; "
    + "margin-bottom:0.4rem; background:#16213e; border:1px solid #0f3460; border-radius:6px; cursor:pointer;";
  row.onclick = () => finaleSelectEntry(entree.id);

  const nom = document.createElement("span");
  nom.style.cssText = "font-weight:bold; color:#e0e0e0;";
  nom.textContent = entree.nom || entree.id || "";
  row.appendChild(nom);

  const camp = document.createElement("span");
  camp.style.cssText = "color:#8aa0b0; font-size:0.8rem; flex-shrink:0;";
  camp.textContent = t(entree.camp_alain === "noirs" ? "config.color.noirs" : "config.color.blancs");
  row.appendChild(camp);

  if (entree.description) {
    const desc = document.createElement("span");
    desc.style.cssText = "color:#aaa; font-size:0.8rem;";
    desc.textContent = entree.description;
    row.appendChild(desc);
  }
  return row;
}

function _finaleRenderOneListe(containerId, entries) {
  const list = document.getElementById(containerId);
  if (!list) return;
  list.innerHTML = "";
  (entries || []).forEach(entree => list.appendChild(_finaleEntryRow(entree)));
}

// Appelée par app.js (socket.on("app_state")) à chaque arrivée sur l'écran
// "finales" — reçoit les deux listes seulement (issue #484 : "Hachures" et
// "Camps inversés" ont déménagé dans l'écran de la partie, voir
// finaleInitPlaying ci-dessous).
function finaleRenderListes(data) {
  _finaleRenderOneListe("finales-liste-finales", data.finales);
  _finaleRenderOneListe("finales-liste-mats", data.mats);
}

// Choisir une entrée lance directement la partie, sans bouton "Démarrer" —
// "Camps inversés" n'est plus transmis ici (issue #484) : le serveur le lit
// lui-même dans config.json au lancement (voir core/game_manager_modes/
// finales.py::launch_finale).
function finaleSelectEntry(id) {
  sendAction({ type: "start_finale", id: id });
}

// ── Échiquier ────────────────────────────────────────────────────────────────

let _finaleBoardFlipped = false;
let _finaleBoardBuilt   = null;

function finaleBuildBoard() {
  const board = document.getElementById("finale-board");
  if (!board) return;
  if (board.children.length && _finaleBoardBuilt === _finaleBoardFlipped) return;
  _finaleBoardBuilt = _finaleBoardFlipped;
  board.innerHTML = "";
  const rankCoord = document.getElementById("finale-coord-rank");
  if (rankCoord) {
    rankCoord.innerHTML = "";
    const ranks = _finaleBoardFlipped ? [0,1,2,3,4,5,6,7] : [7,6,5,4,3,2,1,0];
    ranks.forEach(r => { const s = document.createElement("span"); s.textContent = r + 1; rankCoord.appendChild(s); });
  }
  const fileCoord = document.getElementById("finale-coord-file");
  if (fileCoord) {
    fileCoord.innerHTML = "";
    const files = _finaleBoardFlipped ? "hgfedcba".split("") : "abcdefgh".split("");
    files.forEach(f => { const s = document.createElement("span"); s.textContent = f; fileCoord.appendChild(s); });
  }
  const rankOrder = _finaleBoardFlipped ? [0,1,2,3,4,5,6,7] : [7,6,5,4,3,2,1,0];
  const fileOrder = _finaleBoardFlipped ? [7,6,5,4,3,2,1,0] : [0,1,2,3,4,5,6,7];
  for (const rank of rankOrder) {
    for (const file of fileOrder) {
      const sq = document.createElement("div");
      sq.className = `square ${(rank + file) % 2 === 1 ? "light" : "dark"}`;
      sq.id = `finale-sq-${file}-${rank}`;
      board.appendChild(sq);
    }
  }
}

function finaleRenderBoard(fen) {
  finaleBuildBoard();
  const grid = fenToBoard(fen);
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const id = `${file}-${rank}`;
      const sq = document.getElementById(`finale-sq-${id}`);
      if (!sq) continue;
      const piece = grid[id];
      sq.innerHTML = piece ? (PIECES[piece] || esc(piece)) : "";
      sq.className = `square ${(rank + file) % 2 === 1 ? "light" : "dark"}`;
    }
  }
}

// Hachures (#481) : cases où le roi seul du camp perdant ne peut pas aller
// (liste de cases envoyée par le serveur, PartieFinale.etat()["hachures"]) —
// style propre à Finales ("finale-hachure", main.css), JAMAIS "sq-error"
// (réservé aux cases en erreur de position physique, qui ressemble à une
// alerte et n'a pas sa place ici — correctif #482).
function finaleMarkHachures(squares) {
  document.querySelectorAll('#finale-board .finale-hachure').forEach(sq => sq.classList.remove("finale-hachure"));
  if (!_finaleHachures) return;
  (squares || []).forEach(alg => {
    const sq = document.getElementById(`finale-sq-${_algToCoord(alg)}`);
    if (sq) sq.classList.add("finale-hachure");
  });
}

// Indice "coup à jouer" (#487) : coup UCI reçu via l'évènement
// "finale_indice" (JAMAIS mémorisé/relu à la reconnexion, voir
// server.py::on_connect — un indice calculé pour une position dépassée ne
// doit jamais s'afficher). Style propre ("finale-indice", main.css),
// distinct des hachures, de la case sélectionnée et des coups légaux.
function finaleMarkIndice(uciMove) {
  document.querySelectorAll('#finale-board .finale-indice').forEach(sq => sq.classList.remove("finale-indice"));
  if (!uciMove) return;
  const from = uciMove.slice(0, 2);
  const to   = uciMove.slice(2, 4);
  [from, to].forEach(alg => {
    const sq = document.getElementById(`finale-sq-${_algToCoord(alg)}`);
    if (sq) sq.classList.add("finale-indice");
  });
}

// « Montrer le coup que j'aurais dû jouer » (issue #489) : `jugement` est
// PartieFinale.etat()["dernier_coup_du"] ({"coup_uci","coup_san","raison"}
// ou null) — jamais affiché si la case est décochée, même si le serveur en
// a transmis un (voir finaleToggleCoupDu). Style propre ("finale-coup-du",
// main.css), distinct du bleu de l'indice, des hachures ET de sq-error.
function finaleMarkCoupDu(jugement) {
  document.querySelectorAll('#finale-board .finale-coup-du').forEach(sq => sq.classList.remove("finale-coup-du"));
  if (!_finaleCoupDu || !jugement || !jugement.coup_uci) return;
  const from = jugement.coup_uci.slice(0, 2);
  const to   = jugement.coup_uci.slice(2, 4);
  [from, to].forEach(alg => {
    const sq = document.getElementById(`finale-sq-${_algToCoord(alg)}`);
    if (sq) sq.classList.add("finale-coup-du");
  });
}

// Indicateur "l'ordinateur réfléchit" (#482/#487) : place réservée dans le
// panneau (main.css, min-height) — visibility plutôt que display, pour que
// son apparition/disparition À CHAQUE coup ne déplace jamais les boutons
// dessous.
function finaleMarkReflexion(enReflexion) {
  const indicator = document.getElementById("finale-reflexion-indicator");
  if (indicator) indicator.style.visibility = enReflexion ? "visible" : "hidden";
}

function _finaleActivateBoard() {
  _virtActivateVirtBoard("finales");
}

function _finaleDeactivateBoard() {
  const cfg = _VIRT_BOARDS.finales;
  const board = document.getElementById(cfg.containerId);
  if (board) board.removeEventListener("click", cfg.handler);
  _virtClearBoardHighlights(cfg.containerId);
  _virtSelected   = null;
  _virtLegalDests = [];
}

// ── Partie en cours ──────────────────────────────────────────────────────────

// Appelée par app.js (socket.on("app_state")) à l'entrée sur l'écran
// "finale_playing" (ou à un rafraîchissement de page en pleine partie,
// issue #484, voir server.py::on_connect) — remet l'écran à zéro ; la
// position réelle (après l'éventuel coup d'ouverture de l'adversaire)
// arrive juste après via l'évènement "finale_etat" (y compris "Camps
// inversés", qui en fait partie — seul "Hachures" est porté ici,
// data.hachures_pref, lu côté serveur depuis config.json).
function finaleInitPlaying(data) {
  _finaleCinquanteAffiche = false;
  _finaleLastEtat = null;
  _finaleEnReflexion = false;
  _finaleEtape = null;
  const navWrap = document.getElementById("finale-demo-nav");
  if (navWrap) navWrap.style.display = "none";
  const ligneMenu = document.getElementById("finale-ligne-menu");
  if (ligneMenu) ligneMenu.style.display = "none";
  const commentaireEl = document.getElementById("finale-demo-commentaire");
  if (commentaireEl) { commentaireEl.style.display = "none"; commentaireEl.textContent = ""; }
  const radioDemo = document.getElementById("finale-etape-demonstration");
  const radioLibre = document.getElementById("finale-etape-partie-libre");
  if (radioDemo) radioDemo.checked = false;
  if (radioLibre) radioLibre.checked = false;
  const titre = document.getElementById("finale-playing-titre");
  if (titre) titre.textContent = data.nom || "";
  const finPanel = document.getElementById("finale-fin-panel");
  if (finPanel) finPanel.style.display = "none";
  const banner = document.getElementById("finale-cinquante-banner");
  if (banner) { banner.style.display = "none"; banner.innerHTML = ""; }
  const movesList = document.getElementById("finale-moves-list");
  if (movesList) movesList.innerHTML = "";
  finaleMarkReflexion(false);
  finaleMarkIndice(null);
  finaleMarkCoupDu(null);
  const reprendreBtn = document.getElementById("finale-reprendre-btn");
  if (reprendreBtn) reprendreBtn.disabled = false;
  if (typeof data.hachures_pref === "boolean") _finaleHachures = data.hachures_pref;
  const chkHachures = document.getElementById("finale-playing-hachures");
  if (chkHachures) chkHachures.checked = _finaleHachures;
  if (typeof data.indice_pref === "boolean") _finaleIndice = data.indice_pref;
  const chkIndice = document.getElementById("finale-playing-indice");
  if (chkIndice) chkIndice.checked = _finaleIndice;
  if (typeof data.coup_du_pref === "boolean") _finaleCoupDu = data.coup_du_pref;
  const chkCoupDu = document.getElementById("finale-playing-coup-du");
  if (chkCoupDu) chkCoupDu.checked = _finaleCoupDu;
  if (typeof data.adversaire_varie_pref === "boolean") _finaleAdversaireVarie = data.adversaire_varie_pref;
  const chkAdvVarie = document.getElementById("finale-playing-adversaire-varie");
  if (chkAdvVarie) chkAdvVarie.checked = _finaleAdversaireVarie;
  // "Camps inversés" : grisée tant que le premier "finale_etat" (seul à
  // porter la valeur réelle et "camps_inverses_modifiable") n'est pas
  // encore arrivé.
  const chkInv = document.getElementById("finale-playing-camps-inverses");
  if (chkInv) { chkInv.checked = false; chkInv.disabled = true; }
  finaleBuildBoard();
}

// Issue #492 : fin "promotion" — un pion vient d'être promu et les tables
// Syzygy locales confirment le gain du camp qui a promu, sans réponse de
// l'ordinateur ; "gagnée"/"perdue" du point de vue d'Alain (camp_alain,
// data.camp_alain, "blancs"/"noirs") et nom de la pièce réellement promue
// (jamais "dame" en dur, voir finale_partie.py).
function _finaleTexteFinPromotion(fin, campAlain) {
  const piece = t("finales.fin.piece." + fin.piece_promue);
  const cle = fin.gagnant === campAlain ? "finales.fin.raison.promotion_gagnee" : "finales.fin.raison.promotion_perdue";
  return t(cle, { piece: piece });
}

function finaleRenderFin(fin, campAlain) {
  const panel = document.getElementById("finale-fin-panel");
  if (!panel) return;
  if (!fin) { panel.style.display = "none"; return; }
  panel.style.display = "block";
  const raisonEl = document.getElementById("finale-fin-raison");
  if (!raisonEl) return;
  raisonEl.textContent = fin.raison === "promotion"
    ? _finaleTexteFinPromotion(fin, campAlain)
    : t("finales.fin.raison." + fin.raison);
}

// Règle des 50 coups (#481) : jamais automatique ni réclamable par Alain —
// affichée UNE seule fois par épisode (tant que le signal reste actif côté
// serveur, voir finale_partie.py), jamais reproposée après un refus.
function finaleRenderCinquanteCoups(cinquante) {
  const banner = document.getElementById("finale-cinquante-banner");
  if (!banner) return;
  if (!cinquante) {
    banner.style.display = "none";
    banner.innerHTML = "";
    _finaleCinquanteAffiche = false;
    return;
  }
  if (_finaleCinquanteAffiche) return;
  _finaleCinquanteAffiche = true;
  banner.style.display = "block";
  banner.innerHTML = "";

  const texte = document.createElement("div");
  texte.textContent = t(cinquante.type === "proposition" ? "finales.nulle.proposition" : "finales.nulle.rappel");
  banner.appendChild(texte);

  if (cinquante.type === "proposition") {
    const btns = document.createElement("div");
    btns.style.cssText = "display:flex; gap:0.5rem; margin-top:0.4rem;";

    const accepter = document.createElement("button");
    accepter.className = "btn btn-reprendre";
    accepter.style.cssText = "flex:0 0 auto; width:auto;";
    accepter.textContent = t("finales.btn.accepter_nulle");
    accepter.onclick = finaleAccepterNulle;
    btns.appendChild(accepter);

    const refuser = document.createElement("button");
    refuser.className = "btn btn-continuer";
    refuser.style.cssText = "flex:0 0 auto; width:auto;";
    refuser.textContent = t("finales.btn.refuser_nulle");
    refuser.onclick = finaleRefuserNulle;
    btns.appendChild(refuser);

    banner.appendChild(btns);
  }
}

function finaleReprendre() {
  sendAction({ type: "finale_reprendre_coup" });
}

// « Camps inversés » (issue #484) : le serveur vérifie lui-même qu'Alain
// n'a joué aucun coup — une demande tardive est ignorée et la case reprend
// l'état réel via le prochain "finale_etat" (ci-dessous), jamais appliquée
// ici en optimiste.
function finaleToggleCampsInverses(checked) {
  sendAction({ type: "finale_camps_inverses", value: !!checked });
}

// ── Étape d'entraînement / Démonstration (issue #496, étape 4a) ─────────────
//
// La confirmation « partie non terminée, changer d'étape l'abandonne »
// (point 6) est ENTIÈREMENT côté client : le serveur exécute toujours la
// demande telle quelle, sans second aller-retour (voir
// core/game_manager_modes/finales.py::_handle_finale_action). Ne concerne
// que la PARTIE LIBRE et un coup réellement joué PAR ALAIN (jamais la seule
// ouverture de l'adversaire, voir point 6, "si Alain a déjà joué au moins
// un coup en partie non terminée") — `camps_inverses_modifiable` vaut déjà
// exactement `_coups_alain_joues == 0 and _coups_herites == 0`
// (finale_partie.py::PartieFinale.etat()), donc son inverse est le bon
// signal, sans en dupliquer un second. Naviguer dans une démonstration ne
// redemande jamais rien (elle ne construit jamais cet état).
function _finalePartieLibreEnCoursNonTerminee() {
  return !!_finaleLastEtat
    && _finaleLastEtat.etape === "partie_libre"
    && _finaleLastEtat.camps_inverses_modifiable === false
    && !_finaleLastEtat.fin;
}

// Remet les boutons radio de l'écran en accord avec la DERNIÈRE étape
// confirmée par le serveur — utilisé après un refus de confirmation
// (point 6, "un refus laisse la partie intacte et le bouton radio revient
// à son état précédent").
function _finaleRestaurerRadioEtape() {
  if (_finaleLastEtat) finaleRenderEtape(_finaleLastEtat);
}

function finaleChoisirEtape(etape) {
  if (_finalePartieLibreEnCoursNonTerminee() && !confirm(t("finales.confirm.changer_etape"))) {
    _finaleRestaurerRadioEtape();
    return;
  }
  sendAction({ type: "finale_etape_choisir", etape: etape });
}

// « Recommencer l'étape » (point 7) : relance TOUJOURS l'étape ACTIVE
// (jamais l'autre), même règle de confirmation que ci-dessus.
function finaleRecommencerEtape() {
  if (_finalePartieLibreEnCoursNonTerminee() && !confirm(t("finales.confirm.changer_etape"))) {
    return;
  }
  sendAction({ type: "finale_etape_recommencer" });
}

// Menu « Ligne » (point 13) : ne relance la démonstration qu'avec une
// ligne déjà dans la liste reçue du serveur — jamais de confirmation ici
// (on reste en démonstration, aucune partie libre n'est abandonnée).
function finaleChoisirLigne(fichier) {
  sendAction({ type: "finale_demo_ligne_choisir", fichier: fichier });
}

function finaleDemoAvancer() {
  sendAction({ type: "finale_demo_avancer" });
}

function finaleDemoReculer() {
  sendAction({ type: "finale_demo_reculer" });
}

function finaleDemoDebut() {
  sendAction({ type: "finale_demo_debut" });
}

// « Jouer à partir d'ici » (point 12) : bascule en partie libre depuis la
// position affichée — jamais de confirmation (on QUITTE la démonstration,
// pas une partie libre en cours).
function finaleDemoJouerIci() {
  sendAction({ type: "finale_demo_jouer_ici" });
}

// Radios + description (points 4/5), bouton « Recommencer l'étape » posé
// une fois pour toutes dans le HTML (pas de rendu dynamique nécessaire) et
// menu « Ligne » (point 13, affiché seulement en démonstration avec ≥2
// lignes valides pour cette position de départ).
function finaleRenderEtape(data) {
  _finaleEtape = data.etape;
  const radioDemo  = document.getElementById("finale-etape-demonstration");
  const radioLibre = document.getElementById("finale-etape-partie-libre");
  if (radioDemo)  { radioDemo.checked  = data.etape === "demonstration"; radioDemo.disabled  = _finaleEnReflexion; }
  if (radioLibre) { radioLibre.checked = data.etape === "partie_libre";  radioLibre.disabled = _finaleEnReflexion; }
  const recommencerBtn = document.getElementById("finale-recommencer-etape-btn");
  if (recommencerBtn) recommencerBtn.disabled = _finaleEnReflexion;

  const navWrap = document.getElementById("finale-demo-nav");
  if (navWrap) navWrap.style.display = data.etape === "demonstration" ? "block" : "none";
  const reprendreBtn = document.getElementById("finale-reprendre-btn");
  if (reprendreBtn) reprendreBtn.style.display = data.etape === "partie_libre" ? "" : "none";

  const lignesValides = (data.lignes_demo || []).filter(l => l.valide);
  const ligneMenu = document.getElementById("finale-ligne-menu");
  const afficherMenu = data.etape === "demonstration" && lignesValides.length >= 2;
  if (ligneMenu) ligneMenu.style.display = afficherMenu ? "block" : "none";
  if (afficherMenu) {
    const select = document.getElementById("finale-ligne-select");
    if (select) {
      const cle = lignesValides.map(l => l.fichier).join("\u0000");
      if (select.dataset.cle !== cle) {
        select.dataset.cle = cle;
        select.innerHTML = "";
        lignesValides.forEach(ligne => {
          const opt = document.createElement("option");
          opt.value = ligne.fichier;
          opt.textContent = ligne.titre || ligne.fichier;
          select.appendChild(opt);
        });
      }
      select.value = data.ligne_demo_choisie || "";
      select.disabled = _finaleEnReflexion;
    }
  }
}

// Navigation de démonstration (point 8/9/12) : désactivée pendant la
// réflexion (calcul Stockfish en cours, point 9) ou quand elle n'a pas de
// sens à la position affichée (début/fin de ligne, voir
// SessionDemo.etat()).
function finaleRenderDemoNav(data) {
  const btnDebut    = document.getElementById("finale-demo-debut-btn");
  const btnReculer  = document.getElementById("finale-demo-reculer-btn");
  const btnAvancer  = document.getElementById("finale-demo-avancer-btn");
  const btnJouerIci = document.getElementById("finale-demo-jouer-ici-btn");
  const peutReculer = !!data.demo_peut_reculer;
  if (btnDebut)    btnDebut.disabled    = _finaleEnReflexion || !peutReculer;
  if (btnReculer)  btnReculer.disabled  = _finaleEnReflexion || !peutReculer;
  if (btnAvancer)  btnAvancer.disabled  = _finaleEnReflexion || !data.demo_peut_avancer;
  if (btnJouerIci) btnJouerIci.disabled = _finaleEnReflexion || !data.jouer_ici_dispo;
}

// Commentaire de démonstration (point 8) : commentaire d'introduction
// (position de départ) ou du dernier coup joué — jamais en mode
// "stockfish" (aucun commentaire n'est inventé, voir
// SessionDemo.commentaire_info()). textContent (jamais innerHTML) : le
// commentaire vient d'un fichier PGN, jamais interprété comme du HTML.
function finaleRenderDemoCommentaire(data) {
  const el = document.getElementById("finale-demo-commentaire");
  if (!el) return;
  if (data.etape !== "demonstration" || !data.demo_commentaire) {
    el.style.display = "none";
    el.textContent = "";
    return;
  }
  el.style.display = "block";
  el.textContent = data.demo_commentaire;
}

// « Choisir une autre finale » (issue #484) : disponible à tout moment, y
// compris pendant la réflexion de l'ordinateur et après la fin de partie —
// arrête proprement la partie courante puis affiche l'écran de choix
// (core/game_manager_modes/finales.py::_run_finale), sans passage visible
// par le menu principal.
function finaleChoisirAutre() {
  sendAction({ type: "finale_autre_finale" });
}

function finaleAccepterNulle() {
  sendAction({ type: "finale_accepter_nulle" });
}

function finaleRefuserNulle() {
  // Purement local : la partie continue déjà normalement côté serveur
  // (jamais automatique, voir finale_partie.py) — seule la bannière
  // disparaît, sans redemander tant que le signal ne retombe pas puis ne
  // revient pas (_finaleCinquanteAffiche reste à true entre-temps).
  const banner = document.getElementById("finale-cinquante-banner");
  if (banner) banner.style.display = "none";
}

// Numérotation (#482) : le camp et le numéro de départ viennent de la
// POSITION DE DÉPART (data.camp_depart/data.fullmove_depart, voir
// PartieFinale.etat()) — jamais déduits du seul index dans la liste, sinon
// "1... Kd7 2. Kd5 Ke7" (Noirs au trait au départ) s'affiche à tort
// "1. Kd7 Kd5 2. Ke7 Ke5".
// Issue #489 : clé i18n de l'infobulle selon "raison" — imprécision/erreur/
// gaffe réutilisent les clés déjà traduites de l'écran d'analyse après
// partie (feedback.*, jamais dupliquées ici), seul "gagnant_mais_inutile"
// (verdict technique propre aux tables Syzygy, absent de ce classement) a
// sa propre clé.
function _finaleRaisonCoupDuKey(raison) {
  if (raison === "gagnant_mais_inutile") return "finales.coup_du.raison.gagnant_mais_inutile";
  return "feedback." + raison;
}

function finaleRenderMoves(coups, campDepart, fullmoveDepart, coupDu) {
  const list = document.getElementById("finale-moves-list");
  if (!list) return;
  list.innerHTML = "";
  const depart      = fullmoveDepart || 1;
  const noirsDepart = campDepart === "noirs";
  (coups || []).forEach((san, i) => {
    const traitNoir = noirsDepart ? (i % 2 === 0) : (i % 2 === 1);
    const numero    = depart + Math.floor((i + (noirsDepart ? 1 : 0)) / 2);
    let prefixe = "";
    if (!traitNoir) {
      prefixe = `${numero}. `;
    } else if (i === 0) {
      prefixe = `${numero}... `;
    }
    const span = document.createElement("span");
    // Couleur contrastée sur le fond clair de .card (#c2d4e8) — #cdd
    // (ancienne valeur) y était presque illisible (ratio ~1.1:1, #482).
    span.style.cssText = "display:inline-block; margin-right:0.6rem; color:#1a2a3a;";
    let texte = prefixe + san;
    // « Montrer le coup que j'aurais dû jouer » (issue #489) : bon coup
    // entre parenthèses + infobulle, case décochée = rien (même esprit que
    // finaleMarkCoupDu, jamais affiché si _finaleCoupDu est faux, même si
    // le serveur a bien transmis la trace).
    const jugement = _finaleCoupDu ? (coupDu || [])[i] : null;
    if (jugement && jugement.coup_san) {
      texte += ` (${jugement.coup_san})`;
      span.title = t(_finaleRaisonCoupDuKey(jugement.raison));
    }
    span.textContent = texte;
    list.appendChild(span);
  });
  // Défilement interne qui suit le dernier coup (issue #487, hauteur
  // limitée par .finale-moves-list, main.css) — les réglages placés après
  // dans le panneau ne descendent jamais au fil de la partie.
  list.scrollTop = list.scrollHeight;
}

socket.on("finale_etat", (data) => {
  if (!data) return;
  _finaleLastEtat = data;
  _finaleEnReflexion = !!data.reflexion;
  _finaleCampAlain = data.camp_alain === "noirs" ? "b" : "w";
  _finaleBoardFlipped = orientationIsFlipped(data.camp_alain === "noirs" ? "black" : "white");

  const enPartieLibre = data.etape === "partie_libre";

  // « Camps inversés » (issue #484, étendu #496 point 15) : hors partie
  // libre, ce réglage n'a aucun effet pendant la démonstration — grisé,
  // valeur conservée (data.camps_inverses n'est transmis QUE par
  // PartieFinale.etat(), jamais par SessionDemo.etat() : on ne touche donc
  // jamais .checked hors partie libre, pour ne jamais effacer la valeur
  // réelle mémorisée).
  const chkInv = document.getElementById("finale-playing-camps-inverses");
  if (chkInv) {
    if (enPartieLibre) chkInv.checked = !!data.camps_inverses;
    // Grisée tant qu'Alain a déjà joué un coup (data.camps_inverses_modifiable
    // === false), pendant la réflexion de l'ordinateur (issue #484) OU hors
    // partie libre (issue #496, point 15).
    chkInv.disabled = !enPartieLibre || _finaleEnReflexion || data.camps_inverses_modifiable === false;
  }
  // Indice / « coup que j'aurais dû jouer » / défenses variées : même
  // principe, grisées hors partie libre, valeurs conservées (issue #496,
  // point 15) — Hachures n'est JAMAIS grisée (fonctionne toujours).
  const chkIndice   = document.getElementById("finale-playing-indice");
  const chkCoupDu    = document.getElementById("finale-playing-coup-du");
  const chkAdvVarie = document.getElementById("finale-playing-adversaire-varie");
  if (chkIndice)   chkIndice.disabled   = !enPartieLibre;
  if (chkCoupDu)    chkCoupDu.disabled    = !enPartieLibre;
  if (chkAdvVarie) chkAdvVarie.disabled = !enPartieLibre;

  finaleRenderEtape(data);
  finaleRenderDemoNav(data);
  finaleRenderDemoCommentaire(data);

  finaleRenderBoard(data.fen);
  finaleMarkHachures(data.hachures || []);
  // Position changée : tout indice affiché concernait la position
  // précédente, donc périmée — effacé immédiatement (#487), sans attendre
  // un éventuel nouveau "finale_indice" (qui ne revient que si la case
  // est cochée ET que c'est de nouveau au trait d'Alain).
  finaleMarkIndice(null);
  // « Montrer le coup que j'aurais dû jouer » (issue #489) : affichage
  // courant (case rouge) tiré de data.dernier_coup_du — PartieFinale ne le
  // transmet jamais pour une position périmée (voir finale_partie.py et
  // docs/contexte/finales.md), donc toujours à jour ici, y compris quand
  // il vaut encore null juste après le coup d'Alain (jugement pas encore
  // calculé, voir core/game_manager_modes/finales.py::_run_finale).
  finaleMarkCoupDu(data.dernier_coup_du);
  finaleRenderMoves(data.coups || [], data.camp_depart, data.fullmove_depart, data.coup_du || []);
  finaleRenderFin(data.fin, data.camp_alain);
  finaleRenderCinquanteCoups(data.cinquante_coups);
  if (_virtualMode) _virtSyncChess(data.fen);

  const top    = document.getElementById("finale-player-top");
  const bottom = document.getElementById("finale-player-bottom");
  if (top)    top.textContent    = t("finales.label.ordinateur");
  if (bottom) bottom.textContent = t("finales.label.vous");

  // Coup d'Alain envoyé, réponse de l'ordinateur pas encore arrivée (#482,
  // point A) : indicateur discret + "Reprendre mon coup" inactif — le
  // serveur ignore de toute façon la demande s'il la reçoit quand même
  // (voir core/game_manager_modes/finales.py::_handle_finale_action).
  finaleMarkReflexion(_finaleEnReflexion);
  const reprendreBtn = document.getElementById("finale-reprendre-btn");
  if (reprendreBtn) reprendreBtn.disabled = _finaleEnReflexion;

  // L'échiquier ne répond jamais aux clics pendant une démonstration
  // (issue #496, point 11) — seule la partie libre accepte un coup.
  if (data.fin || _finaleEnReflexion || !enPartieLibre) {
    _finaleDeactivateBoard();
  } else {
    _finaleActivateBoard();
  }
});

socket.on("finale_erreur", (data) => {
  afficherToast(t((data && data.message_key) || "toast.erreur_inattendue"), "warning");
});

// Indice "coup à jouer" (#487) : n'arrive que pour une position encore
// d'actualité et le trait d'Alain (voir _IndiceCoordinator côté serveur) —
// jamais mémorisé/relu à la reconnexion (server.py::on_connect ne renvoie
// jamais cet évènement).
socket.on("finale_indice", (data) => {
  finaleMarkIndice(data && data.move);
});


/**
 * AlChess — écran « Nouvelle position » (issue #505, étape 5a du portage
 * ChessCoach)
 *
 * Poser une position à la main (éditeur partagé, app_position_editor.js,
 * ouvert via peOpen — jamais de copie de son comportement) ou importer un
 * PGN (nicsoft/modes/finales/finale_pgn_import.py, texte lu côté
 * navigateur — jamais un chemin de fichier envoyé au serveur), régler la
 * couleur/le trait, lire un verdict informatif, puis jouer tout de suite
 * (sans l'enregistrer) ou l'enregistrer dans la bibliothèque des Finales.
 *
 * Échiquier de cet écran : purement AFFICHAGE (aucun coup joué ici, voir
 * core/game_manager_modes/finale_np.py) — jamais de _VIRT_BOARDS, jamais
 * de logique de clic.
 *
 * Chargé après app_finales.js dans index.html. `socket` est déclaré dans
 * app.js, connecté à DOMContentLoaded.
 */

let _npData           = null;   // dernier état reçu (socket.on("app_state"), state === "finale_np")
let _npVerdict         = undefined; // undefined = en attente, null = aucun (position invalide), sinon {type,resultat,cp}
let _npImportOverride = null;   // null = suit les données serveur ; true/false = forcé par un clic local (voir finaleNpRender)
let _npBoardBuilt     = null;   // dernière orientation construite (voir _npBuildBoard)
let _npPendingSave    = null;   // {nom, description, liste} en attente de confirmation de doublon
let _npPendingSaveAction = "finale_np_enregistrer"; // type d'action à renvoyer en cas de doublon confirmé — issue #508 : aussi "finale_tirage_enregistrer" (écran finale-playing, voir app_finales.js::finaleTirageSaveConfirmer)
let _npSaveListe      = "finales";
let _npTirageOuvert   = false;  // panneau « Tirer au hasard » (issue #508) — local, jamais transmis au serveur
// Issue #512, point 2 : position/couleur pour lesquelles `_npVerdict`
// reste valable — `data.fen` encode déjà le trait (champ "turn" de la
// FEN), donc inutile de suivre `data.trait` séparément. Remis à
// `undefined` ("calcul en cours") SEULEMENT quand cette clé change —
// jamais à chaque rendu local (ouvrir/fermer un panneau ne doit ni
// effacer le verdict déjà affiché, ni rouvrir à tort la confirmation
// "position perdante/nulle" qui en dépend, voir _npConfirmationNecessaire).
let _npVerdictKey     = null;

// ── Rendu principal (socket.on("app_state"), app.js) ────────────────────────

function finaleNpRender(data) {
  _npData = data || {};
  const verdictKey = _npData.fen ? (_npData.fen + "|" + _npData.camp_alain) : null;
  if (verdictKey !== _npVerdictKey) {
    _npVerdictKey = verdictKey;
    _npVerdict = undefined;
  }

  // Issue #516, point 6 : une partie DÉJÀ CHOISIE (data.partie_index non
  // null, voir finale_np.py::finale_np_choisir_partie) ne doit plus jamais
  // rouvrir ce panneau toute seule — seul `_npData.parties.length > 0` SANS
  // choix encore fait (juste après l'import, avant tout clic sur une
  // partie de la liste) doit le faire. Sans cette garde, un rechargement de
  // page (où `_npImportOverride` revient à `null`, sa valeur initiale)
  // rouvrait à tort le panneau d'import par-dessus la position déjà
  // choisie, qui restait cachée jusqu'à « Annuler » — alors que
  // `_npData.parties` reste rempli tant que l'import texte n'est pas
  // réinitialisé, même une fois une partie choisie.
  const vueImport = _npImportOverride === true
    || (_npImportOverride !== false && (_npData.parties || []).length > 0 && _npData.partie_index == null);
  // Issue #512, point 1 : la position posée reste masquée tant que le
  // panneau d'import OU celui de tirage est ouvert (jamais les deux en
  // même temps en pratique, voir finaleNpOuvrirImport/finaleNpOuvrirTirage
  // ci-dessous) — elle réapparaît dès que les deux se referment.
  const vuePosition = !!_npData.fen && !vueImport && !_npTirageOuvert;

  const importEl = document.getElementById("finale-np-import-panel");
  if (importEl) importEl.style.display = vueImport ? "block" : "none";
  const posEl = document.getElementById("finale-np-position-panel");
  if (posEl) posEl.style.display = vuePosition ? "flex" : "none";

  if (vueImport) _npRenderPartiesListe(_npData);
  if (vuePosition) {
    _npRenderPosition(_npData);
  } else {
    _npCloseSavePanel();
  }

  // « Tirer au hasard » (issue #508) : panneau local, affiché/masqué sans
  // rapport avec la position posée/importée (point 7 : n'efface jamais
  // cette dernière) — rendu à chaque "app_state" tant qu'il est ouvert.
  const tirageEl = document.getElementById("finale-np-tirage-panel");
  if (tirageEl) tirageEl.style.display = _npTirageOuvert ? "block" : "none";
  if (_npTirageOuvert) _npRenderTirage(_npData);
}

// ── Accueil : choix de la source ─────────────────────────────────────────────

// « Placer les pièces » (point 3) : repart de la position déjà posée s'il y
// en a une — le même bouton, toujours visible en haut de l'écran, sert
// donc aussi à rouvrir l'éditeur sur la position courante, sans bouton
// dédié redondant — sinon position initiale classique (peOpen sans fen,
// comportement inchangé pour Labo/retranscription).
function finaleNpPlacerPieces() {
  const fenActuelle = (_npData && _npData.fen) || null;
  peOpen((fen) => {
    // Issue #507, point 4 : poser une position referme le panneau d'import
    // resté ouvert (vide, au-dessus de la position) — sans ce reset,
    // _npImportOverride restait collé à "true" (ouvert explicitement via
    // finaleNpOuvrirImport) même après que le serveur a vidé data.parties.
    // Issue #512, point 1 : « Appliquer » referme aussi le panneau de
    // tirage s'il était ouvert, pour que la position posée réapparaisse.
    _npImportOverride = null;
    _npTirageOuvert = false;
    sendAction({ type: "finale_np_poser_fen", fen: fen });
  }, fenActuelle);
  // Issue #514, point 1 : ouvrir l'éditeur annule toujours un tirage en
  // vol, SANS condition sur `_npData.tirage.en_cours` ici — juste après un
  // clic sur « Tirer au hasard », `_npData` peut encore refléter l'état
  // D'AVANT ce clic (confirmation serveur pas encore reçue) : une garde
  // conditionnelle manquait alors la recherche tout juste lancée (constaté
  // par un vrai clic enchaîné Lancer→Placer les pièces : le message
  // d'échec restait affiché). Sans effet quand aucun tirage n'est en vol
  // (même mécanisme déjà inconditionnel sur finale_np_poser_fen/
  // finale_np_import_texte depuis #508/#513).
  sendAction({ type: "finale_np_tirage_annuler" });
}

// Issue #512, point 1 : « Importer un PGN »/« Tirer au hasard » sont
// mutuellement exclusifs — ouvrir l'un referme l'autre (jamais les deux
// panneaux affichés en même temps) sans jamais effacer le texte PGN déjà
// collé ni les réglages de tirage déjà choisis (readressés tels quels si
// Alain rouvre ce panneau ensuite).
function finaleNpOuvrirImport() {
  _npImportOverride = true;
  _npTirageOuvert = false;
  // Issue #514, point 1 : annule toujours un tirage en vol — voir
  // finaleNpPlacerPieces ci-dessus (même raison, aucune condition sur
  // `_npData.tirage.en_cours`).
  sendAction({ type: "finale_np_tirage_annuler" });
  finaleNpRender(_npData);
}

function finaleNpAnnulerImport() {
  _npImportOverride = false;
  const textarea = document.getElementById("finale-np-import-textarea");
  if (textarea) textarea.value = "";
  const fileInput = document.getElementById("finale-np-import-file");
  if (fileInput) fileInput.value = "";
  finaleNpRender(_npData);
}

// ── « Tirer au hasard » (issue #508) ─────────────────────────────────────
// Réglages mémorisés côté serveur par méthode (data.tirage, voir
// core/game_manager_modes/finale_np.py::etat_ecran) — jamais recalculés ou
// dupliqués ici, cet écran ne fait que les afficher/les modifier via
// "finale_np_tirage_maj" et lancer le tirage via "finale_np_tirage_lancer".

const FINALE_TIRAGE_PIECES = ["dame", "tour", "fou", "cavalier", "pion"];
// Point 3 : icône de la pièce de LA LIGNE (jamais un roi, qui n'a sa place
// nulle part dans ce formulaire — un roi par camp est déjà implicite).
const FINALE_TIRAGE_PIECE_ICONES = {
  dame: { blancs: "♕", noirs: "♛" },
  tour: { blancs: "♖", noirs: "♜" },
  fou: { blancs: "♗", noirs: "♝" },
  cavalier: { blancs: "♘", noirs: "♞" },
  pion: { blancs: "♙", noirs: "♟" },
};
const FINALE_TIRAGE_MAX_PAR_CAMP_STOCKFISH = { dame: 1, tour: 2, fou: 2, cavalier: 2, pion: 8 };
const FINALE_TIRAGE_MAX_TOTAL_TABLES = 7;   // rois compris
const FINALE_TIRAGE_MAX_PIONS_TABLES = 8;   // par camp

function finaleNpOuvrirTirage() {
  _npTirageOuvert = true;
  // Issue #512, point 1 : voir finaleNpOuvrirImport — mutuellement exclusif.
  _npImportOverride = false;
  finaleNpRender(_npData);
}

function finaleNpAnnulerTirage() {
  _npTirageOuvert = false;
  // Issue #514, point 1 : prévenir le serveur — jusqu'ici ce bouton ne
  // fermait le panneau que CÔTÉ ÉCRAN, laissant une recherche en cours
  // tourner en arrière-plan (son message d'échec attendait Alain à la
  // réouverture, ou pire, une partie démarrait seule en cas de succès).
  // Réutilise le mécanisme d'annulation de #513 (jeton + en_cours/erreur
  // remis à zéro côté serveur, voir finale_np.py::_tirage_annuler_locked)
  // pour les deux méthodes — réglages conservés.
  sendAction({ type: "finale_np_tirage_annuler" });
  finaleNpRender(_npData);
}

function _npTirageCourant() {
  const tirage = (_npData && _npData.tirage) || {};
  const methode = tirage.methode === "stockfish" ? "stockfish" : "tables";
  return { methode: methode, reglages: tirage[methode] || {} };
}

// Renvoie TOUJOURS les réglages complets de la méthode visée (le serveur
// remplace entièrement `_tirage[methode]`, jamais une fusion partielle —
// voir finale_np_tirage_maj) — `partiel` ne porte que le ou les champs
// changés par l'appelant.
function _npTirageEnvoyerMaj(partiel, methodeForcee) {
  const { methode: methodeActuelle, reglages } = _npTirageCourant();
  const methode = methodeForcee || methodeActuelle;
  const base = methodeForcee ? ((_npData && _npData.tirage && _npData.tirage[methode]) || {}) : reglages;
  const r = Object.assign({}, base, partiel);
  const payload = {
    type: "finale_np_tirage_maj", methode: methode,
    materiel: r.materiel || {}, camp_alain_pref: r.camp_alain_pref || "blancs",
    trait_pref: r.trait_pref || "camp", resultat_voulu: r.resultat_voulu || "hasard",
  };
  if (methode === "tables") {
    payload.un_seul_coup = !!r.un_seul_coup;
    payload.mat_pas_avant_coups = r.mat_pas_avant_coups || 0;
  }
  sendAction(payload);
}

function finaleNpTirageSetMethode(methode) {
  if (methode !== "tables" && methode !== "stockfish") return;
  _npTirageEnvoyerMaj({}, methode);
}

function finaleNpTirageAdjustMateriel(piece, camp, delta) {
  if (!FINALE_TIRAGE_PIECES.includes(piece) || (camp !== "blancs" && camp !== "noirs")) return;
  const { reglages } = _npTirageCourant();
  const materiel = {};
  FINALE_TIRAGE_PIECES.forEach((p) => {
    const v = (reglages.materiel && reglages.materiel[p]) || {};
    materiel[p] = { blancs: v.blancs || 0, noirs: v.noirs || 0 };
  });
  materiel[piece][camp] = Math.max(0, materiel[piece][camp] + delta);
  _npTirageEnvoyerMaj({ materiel: materiel });
}

// Issue #512, point 4 : « Je joue » entraîne toujours « Trait » avec lui,
// même si Alain avait choisi le trait lui-même au préalable — « Au
// hasard » entraîne « Trait : Au hasard » (jamais "camp", pour que ce soit
// bien visible comme un choix "au hasard" propre, pas juste "suit Je
// joue"). Jamais l'inverse (voir finaleNpTirageSetTrait ci-dessous).
function finaleNpTirageSetCamp(camp) {
  _npTirageEnvoyerMaj({ camp_alain_pref: camp, trait_pref: camp === "hasard" ? "hasard" : "camp" });
}

// « Trait » ne change jamais « Je joue » (issue #512, point 4).
function finaleNpTirageSetTrait(trait) {
  _npTirageEnvoyerMaj({ trait_pref: trait });
}

function finaleNpTirageSetResultat(resultat) {
  _npTirageEnvoyerMaj({ resultat_voulu: resultat });
}

function finaleNpTirageSetUnSeulCoup(checked) {
  _npTirageEnvoyerMaj({ un_seul_coup: !!checked });
}

function finaleNpTirageSetMatPasAvant(valeur) {
  const n = Math.max(0, parseInt(valeur, 10) || 0);
  _npTirageEnvoyerMaj({ mat_pas_avant_coups: n });
}

function finaleNpTirageLancer() {
  sendAction({ type: "finale_np_tirage_lancer" });
}

// Issue #512, point 7 : réglages des DEUX méthodes remis à zéro — jamais
// la méthode active elle-même, jamais écrit dans config.json (mémoire de
// PROCESS, voir finale_np.py).
function finaleNpTirageRemettreAZero() {
  sendAction({ type: "finale_np_tirage_remettre_zero" });
}

// Issue #512, point 6 : code -> libellé court réutilisé dans le message
// d'échec fixe pour nommer les réglages actifs qu'Alain pourrait
// assouplir — mêmes codes que finale_tablebase.py::reglages_tables_actifs.
function _npTirageReglageLabel(code) {
  if (code === "un_seul_coup_gagnant") return t("finales.np.tirage.filtre_un_seul_coup_gagnant");
  if (code === "un_seul_coup_nulle") return t("finales.np.tirage.filtre_un_seul_coup_nulle");
  if (code === "un_seul_coup_hasard") return t("finales.np.tirage.filtre_un_seul_coup_hasard");
  if (code === "mat_pas_avant") return t("finales.np.tirage.filtre_mat_pas_avant_court");
  return code;
}

function _npTirageErreurTexte(erreur) {
  let texte = t("finales.np.tirage.erreur." + erreur.code);
  const reglages = (erreur.reglages_actifs || []).map(_npTirageReglageLabel);
  if (reglages.length) {
    texte += " " + t("finales.np.tirage.erreur.reglages_actifs", { reglages: reglages.join(", ") });
  }
  return texte;
}

function _npTirageMaterielRow(piece, materiel, methode) {
  const v = materiel[piece] || { blancs: 0, noirs: 0 };
  const total = FINALE_TIRAGE_PIECES.reduce((acc, p) => {
    const vp = materiel[p] || {};
    return acc + (vp.blancs || 0) + (vp.noirs || 0);
  }, 0);
  const row = document.createElement("div");
  row.className = "finale-tirage-materiel-row";
  const label = document.createElement("span");
  label.className = "finale-tirage-materiel-label";
  label.textContent = t("finales.np.tirage.piece_" + piece);
  row.appendChild(label);
  ["blancs", "noirs"].forEach((camp) => {
    const n = v[camp] || 0;
    let max;
    if (methode === "stockfish") {
      max = FINALE_TIRAGE_MAX_PAR_CAMP_STOCKFISH[piece];
    } else {
      max = piece === "pion" ? FINALE_TIRAGE_MAX_PIONS_TABLES : Infinity;
    }
    const plafondTotalAtteint = methode === "tables" && total >= FINALE_TIRAGE_MAX_TOTAL_TABLES;
    const group = document.createElement("div");
    group.className = "cfg-elo-row finale-tirage-materiel-group";
    const icone = document.createElement("span");
    icone.className = "finale-tirage-materiel-camp";
    icone.textContent = FINALE_TIRAGE_PIECE_ICONES[piece][camp];
    group.appendChild(icone);
    const moins = document.createElement("button");
    moins.className = "cfg-elo-btn";
    moins.textContent = "−";
    moins.disabled = n <= 0;
    moins.dataset.action = "finale_np_tirage_materiel";
    moins.dataset.piece = piece; moins.dataset.camp = camp; moins.dataset.delta = "-1";
    group.appendChild(moins);
    const compte = document.createElement("span");
    compte.className = "cfg-elo-input finale-tirage-materiel-compte";
    compte.textContent = String(n);
    group.appendChild(compte);
    const plus = document.createElement("button");
    plus.className = "cfg-elo-btn";
    plus.textContent = "+";
    plus.disabled = n >= max || plafondTotalAtteint;
    plus.dataset.action = "finale_np_tirage_materiel";
    plus.dataset.piece = piece; plus.dataset.camp = camp; plus.dataset.delta = "1";
    group.appendChild(plus);
    row.appendChild(group);
  });
  return row;
}

function _npRenderTirage(data) {
  const tirage = data.tirage || {};
  const methode = tirage.methode === "stockfish" ? "stockfish" : "tables";
  const reglages = tirage[methode] || {};
  const materiel = reglages.materiel || {};

  document.getElementById("finale-np-tirage-methode-tables")?.classList.toggle("selected", methode === "tables");
  document.getElementById("finale-np-tirage-methode-stockfish")?.classList.toggle("selected", methode === "stockfish");

  const limiteEl = document.getElementById("finale-np-tirage-materiel-limite");
  if (limiteEl) {
    if (methode === "tables") {
      const total = FINALE_TIRAGE_PIECES.reduce((acc, p) => {
        const vp = materiel[p] || {};
        return acc + (vp.blancs || 0) + (vp.noirs || 0);
      }, 0) + 2;
      limiteEl.textContent = t("finales.np.tirage.materiel_total_tables", { total: total });
    } else {
      limiteEl.textContent = t("finales.np.tirage.materiel_total_stockfish");
    }
  }
  const materielEl = document.getElementById("finale-np-tirage-materiel");
  if (materielEl) {
    materielEl.innerHTML = "";
    FINALE_TIRAGE_PIECES.forEach((piece) => materielEl.appendChild(_npTirageMaterielRow(piece, materiel, methode)));
  }

  ["blancs", "noirs", "hasard"].forEach((camp) => {
    document.getElementById("finale-np-tirage-camp-" + camp)?.classList.toggle("selected", reglages.camp_alain_pref === camp);
  });
  // Issue #516, point 5 : "camp" (= « suit Je joue », valeur par défaut —
  // voir finaleNpTirageSetCamp) n'est représenté par AUCUN des 3 boutons
  // "Trait" ci-dessous, qui restaient tous les trois non sélectionnés à
  // l'ouverture du formulaire/après "Remettre à zéro"/après un clic sur
  // "Je joue". Affichage SEUL corrigé ici (jamais trait_pref lui-même,
  // qui reste "camp" tel quel — le tirage n'est pas touché) : le bouton
  // réellement sélectionné suit la couleur RÉSOLUE, "camp" valant alors
  // camp_alain_pref (toujours "blancs"/"noirs" dans ce cas, jamais
  // "hasard" — voir finaleNpTirageSetCamp, qui force trait_pref à
  // "hasard" plutôt que "camp" dès que "Je joue" lui-même vaut "hasard").
  const traitEffectif = reglages.trait_pref === "camp" ? reglages.camp_alain_pref : reglages.trait_pref;
  ["blancs", "noirs", "hasard"].forEach((trait) => {
    document.getElementById("finale-np-tirage-trait-" + trait)?.classList.toggle("selected", traitEffectif === trait);
  });

  // Point 2 : libellés différents selon la méthode — mêmes boutons,
  // jamais "gagnant"/"nulle" affichés pour Stockfish (simple estimation).
  const estTables = methode === "tables";
  const res1 = document.getElementById("finale-np-tirage-resultat-1");
  const res2 = document.getElementById("finale-np-tirage-resultat-2");
  if (res1) {
    res1.textContent = t(estTables ? "finales.np.tirage.equilibre_gagnant" : "finales.np.tirage.equilibre_avantage");
    res1.dataset.resultat = estTables ? "gagnant" : "avantage";
    res1.classList.toggle("selected", reglages.resultat_voulu === res1.dataset.resultat);
  }
  if (res2) {
    res2.textContent = t(estTables ? "finales.np.tirage.equilibre_nulle" : "finales.np.tirage.equilibre_equilibre");
    res2.dataset.resultat = estTables ? "nulle" : "equilibre";
    res2.classList.toggle("selected", reglages.resultat_voulu === res2.dataset.resultat);
  }
  document.getElementById("finale-np-tirage-resultat-hasard")?.classList.toggle("selected", reglages.resultat_voulu === "hasard");

  const filtresEl = document.getElementById("finale-np-tirage-filtres-tables");
  if (filtresEl) filtresEl.style.display = estTables ? "block" : "none";
  if (estTables) {
    const chk = document.getElementById("finale-np-tirage-un-seul-coup");
    if (chk) chk.checked = !!reglages.un_seul_coup;
    const matPasAvant = document.getElementById("finale-np-tirage-mat-pas-avant");
    if (matPasAvant) matPasAvant.value = reglages.mat_pas_avant_coups || 0;
    // Issue #512, point 5 : le libellé suit le résultat visé choisi —
    // concerne seulement le tout premier coup d'Alain (voir la description
    // fixe sous la case, jamais recalculée ici).
    const unSeulCoupLabel = document.getElementById("finale-np-tirage-un-seul-coup-label");
    if (unSeulCoupLabel) {
      const suffixe = reglages.resultat_voulu === "nulle" ? "nulle"
        : reglages.resultat_voulu === "hasard" ? "hasard" : "gagnant";
      unSeulCoupLabel.textContent = t("finales.np.tirage.filtre_un_seul_coup_" + suffixe);
    }
  }

  const enCours = !!tirage.en_cours;
  const lancerBtn = document.getElementById("finale-np-tirage-lancer-btn");
  if (lancerBtn) lancerBtn.disabled = enCours;
  const enCoursEl = document.getElementById("finale-np-tirage-en-cours");
  if (enCoursEl) enCoursEl.style.visibility = enCours ? "visible" : "hidden";

  // Issue #512, point 6 : message FIXE (jamais un toast) — reste affiché
  // jusqu'à un changement de réglage ou un nouveau tirage (voir
  // finale_np.py, qui efface alors `tirage.erreur`).
  const erreurEl = document.getElementById("finale-np-tirage-erreur");
  if (erreurEl) {
    if (tirage.erreur) {
      erreurEl.textContent = _npTirageErreurTexte(tirage.erreur);
      erreurEl.style.display = "block";
    } else {
      erreurEl.style.display = "none";
      erreurEl.textContent = "";
    }
  }

  // Issue #560 : bilan de séance des positions tirées — masqué tant qu'il
  // est vide (rien à copier/vider), jamais un bouton grisé (plus simple,
  // voir rapport de clôture).
  const bilanRow = document.getElementById("finale-np-bilan-row");
  const bilanN = data.bilan_n || 0;
  if (bilanRow) bilanRow.style.display = bilanN > 0 ? "flex" : "none";
  const bilanTexte = document.getElementById("finale-np-bilan-copier-texte");
  if (bilanTexte) bilanTexte.textContent = t("finales.np.bilan.copier_btn", { n: bilanN });
}

// « Copier le bilan (N) » (issue #560) : le texte PGN complet est construit
// CÔTÉ SERVEUR (python-chess, voir core/game_manager_modes/finales.py::
// _construire_pgn_bilan) — ce navigateur ne fait que le copier, même
// mécanisme que « Copier » (#516, finaleCopierPgn/socket.on("finale_pgn_copie")).
function finaleNpCopierBilan() {
  sendAction({ type: "finale_bilan_copier" });
}

socket.on("finale_bilan_copie", (data) => {
  if (!data || !data.pgn) return;
  const onOk   = () => afficherToast(t("finales.np.bilan.copie"), "success");
  const onFail = () => afficherToast(t("position_editor.err_copie"), "warning");
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(data.pgn).then(onOk, () => _copyFenFallback(data.pgn, onOk, onFail));
  } else {
    _copyFenFallback(data.pgn, onOk, onFail);
  }
});

// « Vider le bilan » (issue #560) : confirmation CÔTÉ ÉCRAN (même
// convention que « Recommencer l'étape » etc.) — le serveur exécute la
// demande telle quelle, sans redemander. Le bouton disparaît ensuite tout
// seul (bilan_n revenu à 0) via le "app_state" normal que
// finale_bilan_vider() ré-émet lui-même côté serveur — ce toast est la
// SEULE raison de "finale_bilan_vide", jamais un second rendu redondant.
function finaleNpViderBilan() {
  if (!confirm(t("finales.np.bilan.vider_confirm"))) return;
  sendAction({ type: "finale_bilan_vider" });
}

socket.on("finale_bilan_vide", () => {
  afficherToast(t("finales.np.bilan.vide"), "success");
});

// Fichier choisi (issue #505, point 4) : lu CÔTÉ NAVIGATEUR (FileReader) —
// seul le texte obtenu est envoyé au serveur, jamais un chemin.
function finaleNpImportFileSelected(evt) {
  const file = evt.target.files && evt.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    const textarea = document.getElementById("finale-np-import-textarea");
    if (textarea) textarea.value = reader.result || "";
  };
  reader.readAsText(file);
}

function finaleNpAnalyserTexte() {
  const textarea = document.getElementById("finale-np-import-textarea");
  const texte = (textarea && textarea.value) || "";
  if (!texte.trim()) {
    afficherToast(t("finales.np.erreur.pgn_aucune_partie"), "warning");
    return;
  }
  sendAction({ type: "finale_np_import_texte", texte: texte });
}

// ── Liste des parties importées (points 4/5) ─────────────────────────────────

function _npRenderPartiesListe(data) {
  const list = document.getElementById("finale-np-parties-liste");
  if (!list) return;
  list.innerHTML = "";
  (data.parties || []).forEach((p) => {
    const row = document.createElement("div");
    row.className = "finale-np-partie-row" + (p.valide ? "" : " finale-np-partie-invalide");
    row.style.cssText = "display:flex; align-items:center; gap:0.6rem; flex-wrap:wrap; "
      + "padding:0.5rem 0.75rem; background:#16213e; border-radius:6px; "
      + "border:1px solid " + (p.index === data.partie_index ? "#e94560" : "#0f3460") + ";"
      + (p.valide ? " cursor:pointer;" : "");
    if (p.valide) {
      row.onclick = () => {
        // Issue #512, point 1 : choisir une partie importée referme le
        // panneau d'import (et celui de tirage, par cohérence) pour que la
        // position de cette partie apparaisse tout de suite.
        _npImportOverride = false;
        _npTirageOuvert = false;
        sendAction({ type: "finale_np_choisir_partie", index: p.index });
      };
    }

    const titre = document.createElement("span");
    titre.style.cssText = "font-weight:bold; color:#e0e0e0;";
    titre.textContent = p.titre || "";
    row.appendChild(titre);

    if (p.valide) {
      const joueurs = document.createElement("span");
      joueurs.style.cssText = "color:#8aa0b0; font-size:0.8rem;";
      joueurs.textContent = `${p.blancs || "?"} – ${p.noirs || "?"} (${p.nb_coups})`;
      row.appendChild(joueurs);
    } else {
      // `p.erreur` (finale_pgn_import.py, module générique partagé —
      // jamais modifié ici, voir sa docstring) est un diagnostic déjà en
      // français, jamais traduit : seul un libellé i18n générique est
      // montré à l'écran (règle absolue i18n) — textContent uniquement.
      const err = document.createElement("span");
      err.style.cssText = "color:#e94560; font-size:0.8rem;";
      err.textContent = t("finales.np.erreur.partie_invalide");
      row.appendChild(err);
    }
    list.appendChild(row);
  });
  if (data.tronque) {
    const warn = document.createElement("div");
    warn.style.cssText = "color:#e94560; font-size:0.8rem; margin-top:0.4rem;";
    warn.textContent = t("finales.np.erreur.pgn_tronque");
    list.appendChild(warn);
  }
}

// ── Échiquier (affichage seul, jamais de clic) ───────────────────────────────

function _npBuildBoard(flip) {
  const board = document.getElementById("finale-np-board");
  if (!board) return;
  if (board.children.length && _npBoardBuilt === flip) return;
  _npBoardBuilt = flip;
  board.innerHTML = "";
  const rankCoord = document.getElementById("finale-np-coord-rank");
  if (rankCoord) {
    rankCoord.innerHTML = "";
    const ranks = flip ? [0, 1, 2, 3, 4, 5, 6, 7] : [7, 6, 5, 4, 3, 2, 1, 0];
    ranks.forEach(r => { const s = document.createElement("span"); s.textContent = r + 1; rankCoord.appendChild(s); });
  }
  const fileCoord = document.getElementById("finale-np-coord-file");
  if (fileCoord) {
    fileCoord.innerHTML = "";
    const files = flip ? "hgfedcba".split("") : "abcdefgh".split("");
    files.forEach(f => { const s = document.createElement("span"); s.textContent = f; fileCoord.appendChild(s); });
  }
  const rankOrder = flip ? [0, 1, 2, 3, 4, 5, 6, 7] : [7, 6, 5, 4, 3, 2, 1, 0];
  const fileOrder = flip ? [7, 6, 5, 4, 3, 2, 1, 0] : [0, 1, 2, 3, 4, 5, 6, 7];
  for (const rank of rankOrder) {
    for (const file of fileOrder) {
      const sq = document.createElement("div");
      sq.className = `square ${(rank + file) % 2 === 1 ? "light" : "dark"}`;
      sq.id = `finale-np-sq-${file}-${rank}`;
      board.appendChild(sq);
    }
  }
}

function _npRenderBoard(fen, flip) {
  _npBuildBoard(flip);
  const grid = fenToBoard(fen);
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const id = `${file}-${rank}`;
      const sq = document.getElementById(`finale-np-sq-${id}`);
      if (!sq) continue;
      const piece = grid[id];
      sq.innerHTML = piece ? (PIECES[piece] || esc(piece)) : "";
    }
  }
}

// ── Position posée/importée : réglages, verdict, navigation ─────────────────

function _npRenderPosition(data) {
  const flip = orientationIsFlipped(data.camp_alain === "noirs" ? "black" : "white");
  _npRenderBoard(data.fen, flip);

  // « Je joue »
  document.getElementById("finale-np-camp-blancs")?.classList.toggle("selected", data.camp_alain === "blancs");
  document.getElementById("finale-np-camp-noirs")?.classList.toggle("selected", data.camp_alain === "noirs");

  // « Trait » — modifiable seulement pour une position placée à la main
  // (point 6) ; vient de la partie pour un import, jamais modifiable ici.
  const traitBlancsBtn = document.getElementById("finale-np-trait-blancs");
  const traitNoirsBtn = document.getElementById("finale-np-trait-noirs");
  if (traitBlancsBtn) {
    traitBlancsBtn.classList.toggle("selected", data.trait === "blancs");
    traitBlancsBtn.disabled = !data.trait_modifiable;
  }
  if (traitNoirsBtn) {
    traitNoirsBtn.classList.toggle("selected", data.trait === "noirs");
    traitNoirsBtn.disabled = !data.trait_modifiable;
  }

  // Navigation dans la partie importée (point 5)
  const navEl = document.getElementById("finale-np-nav");
  const isImportee = data.source === "importee";
  if (navEl) navEl.style.display = isImportee ? "block" : "none";
  if (isImportee) _npRenderNav(data);

  // Problème de position (point 9) : illégale/déjà terminée — bloque jeu
  // ET enregistrement, message clair, jamais de verdict affiché dans ce cas.
  const problemeEl = document.getElementById("finale-np-probleme");
  const verdictEl = document.getElementById("finale-np-verdict");
  if (data.probleme) {
    if (problemeEl) {
      problemeEl.style.display = "block";
      problemeEl.textContent = t("finales.np.erreur.position_" + data.probleme);
    }
    if (verdictEl) verdictEl.textContent = "";
  } else {
    if (problemeEl) { problemeEl.style.display = "none"; problemeEl.textContent = ""; }
    _npRenderVerdict();
  }

  const jouerBtn = document.getElementById("finale-np-jouer-btn");
  const enregistrerBtn = document.getElementById("finale-np-enregistrer-btn");
  if (jouerBtn) jouerBtn.disabled = !!data.probleme;
  if (enregistrerBtn) enregistrerBtn.disabled = !!data.probleme;
}

function _npRenderNav(data) {
  const list = document.getElementById("finale-np-moves-list");
  if (list) {
    list.innerHTML = "";
    (data.sans || []).forEach((san, i) => {
      const span = document.createElement("span");
      span.style.cssText = "display:inline-block; margin-right:0.6rem; color:#1a2a3a;";
      if (i + 1 === data.ply) span.classList.add("finale-np-move-courant");
      span.textContent = san;
      span.onclick = () => sendAction({ type: "finale_np_naviguer", ply: i + 1 });
      list.appendChild(span);
    });
  }
  const peutReculer = (data.ply || 0) > 0;
  const peutAvancer = (data.ply || 0) < (data.nb_ply || 0);
  const debutBtn = document.getElementById("finale-np-nav-debut");
  const reculerBtn = document.getElementById("finale-np-nav-reculer");
  const avancerBtn = document.getElementById("finale-np-nav-avancer");
  const finBtn = document.getElementById("finale-np-nav-fin");
  if (debutBtn) debutBtn.disabled = !peutReculer;
  if (reculerBtn) reculerBtn.disabled = !peutReculer;
  if (avancerBtn) avancerBtn.disabled = !peutAvancer;
  if (finBtn) finBtn.disabled = !peutAvancer;
}

function finaleNpNaviguer(cmd) {
  sendAction({ type: "finale_np_naviguer", cmd: cmd });
}

function finaleNpSetCampAlain(camp) {
  sendAction({ type: "finale_np_set_camp_alain", camp: camp });
}

function finaleNpSetTrait(trait) {
  sendAction({ type: "finale_np_set_trait", trait: trait });
}

// ── Verdict informatif (point 7/8) ───────────────────────────────────────────
// Calculé en arrière-plan côté serveur — l'écran reste utilisable pendant
// le calcul (point 8) ; un verdict arrivé après un changement de position/
// couleur/trait n'est jamais affiché (le serveur ne l'envoie alors même
// pas, voir finale_np.py::_NpVerdictCoordinator). Issue #512, point 2 :
// `finaleNpRender` ne remet `_npVerdict` à `undefined` ("en calcul") QUE
// lorsque `_npVerdictKey` (fen+camp_alain) change réellement — un
// évènement serveur sans rapport (ex. réglages de tirage modifiés, panneau
// ouvert/fermé localement) laisse le verdict déjà reçu affiché tel quel,
// et ne rouvre donc plus à tort la confirmation "position perdante/nulle".
socket.on("finale_np_verdict", (data) => {
  _npVerdict = (data && data.verdict) || null;
  if (_npData && _npData.fen && !_npData.probleme) _npRenderVerdict();
});

function _npLibelleResultat(resultat) {
  if (resultat === "gagnant") return t("finales.np.verdict.gagnant");
  if (resultat === "perdant") return t("finales.np.verdict.perdant");
  if (resultat === "nulle") return t("finales.np.verdict.nulle");
  if (resultat === "equilibre") return t("finales.np.verdict.equilibre");
  return t("finales.np.verdict.inconnu");
}

function _npRenderVerdict() {
  const el = document.getElementById("finale-np-verdict");
  if (!el) return;
  if (_npVerdict === undefined) {
    el.textContent = t("finales.np.verdict.calcul");
    return;
  }
  if (!_npVerdict || !_npVerdict.resultat) {
    el.textContent = t("finales.np.verdict.inconnu");
    return;
  }
  const libelle = _npLibelleResultat(_npVerdict.resultat);
  el.textContent = _npVerdict.type === "sur"
    ? t("finales.np.verdict.sur", { resultat: libelle })
    : t("finales.np.verdict.estime", { resultat: libelle });
}

// Confirmation avant de jouer/enregistrer une position perdante ou nulle
// SÛRE (point 9) — jamais pour une simple estimation équilibrée.
function _npConfirmationNecessaire() {
  if (!_npVerdict || !_npVerdict.resultat) return false;
  if (_npVerdict.resultat === "perdant") return true;
  return _npVerdict.type === "sur" && _npVerdict.resultat === "nulle";
}

function _npConfirmer() {
  if (!_npConfirmationNecessaire()) return true;
  return confirm(t("finales.np.confirm.verdict_defavorable", { resultat: _npLibelleResultat(_npVerdict.resultat) }));
}

// ── Jouer / Enregistrer ──────────────────────────────────────────────────────

function finaleNpJouerClick() {
  if (!_npConfirmer()) return;
  sendAction({ type: "finale_np_jouer" });
}

function finaleNpOuvrirEnregistrer() {
  const panel = document.getElementById("finale-np-save-panel");
  if (panel) panel.style.display = panel.style.display === "none" ? "block" : "none";
}

function _npCloseSavePanel() {
  const panel = document.getElementById("finale-np-save-panel");
  if (panel) panel.style.display = "none";
  // Issue #508 : les deux panneaux d'enregistrement (écran « Nouvelle
  // position » et « Autre position » en partie tirée) ne sont jamais
  // affichés en même temps (écrans mutuellement exclusifs) — les fermer
  // tous les deux ici évite une fonction dédiée redondante.
  const tiragePanel = document.getElementById("finale-tirage-save-panel");
  if (tiragePanel) tiragePanel.style.display = "none";
}

function finaleNpSetSaveListe(liste) {
  _npSaveListe = liste === "mats" ? "mats" : "finales";
  document.getElementById("finale-np-save-liste-finales")?.classList.toggle("selected", _npSaveListe === "finales");
  document.getElementById("finale-np-save-liste-mats")?.classList.toggle("selected", _npSaveListe === "mats");
}

function finaleNpSaveAnnuler() {
  _npCloseSavePanel();
}

function finaleNpSaveConfirmer() {
  const nomEl = document.getElementById("finale-np-save-nom");
  const descEl = document.getElementById("finale-np-save-description");
  const nom = (nomEl && nomEl.value || "").trim();
  if (!nom) {
    afficherToast(t("finales.np.erreur.nom_requis"), "warning");
    return;
  }
  if (!_npConfirmer()) return;
  const payload = { nom: nom, description: (descEl && descEl.value) || "", liste: _npSaveListe };
  _npPendingSave = payload;
  _npPendingSaveAction = "finale_np_enregistrer";
  sendAction({ type: "finale_np_enregistrer", ...payload });
}

// Doublon détecté (point 13) : Alain est prévenu et choisit — une
// confirmation renvoie la MÊME demande avec force=true (jamais un
// écrasement : add_finale() ajoute toujours une nouvelle entrée). Issue
// #508 : _npPendingSaveAction distingue l'écran d'origine (« Nouvelle
// position » ou « Autre position » en partie tirée, voir
// finaleTirageSaveConfirmer dans app_finales.js) — jamais les deux à la
// fois, ces écrans étant mutuellement exclusifs.
socket.on("finale_np_doublon", (data) => {
  if (!_npPendingSave) return;
  const nomExistant = (data && data.nom) || "";
  if (confirm(t("finales.np.confirm.doublon", { nom: nomExistant }))) {
    sendAction({ type: _npPendingSaveAction, ..._npPendingSave, force: true });
  } else {
    _npPendingSave = null;
  }
});

socket.on("finale_np_enregistre", (data) => {
  _npPendingSave = null;
  _npCloseSavePanel();
  // Issue #507, point 5 : formulaire vidé après une réussite (jamais après
  // une erreur/un doublon refusé — ces chemins n'appellent jamais ce
  // handler, voir finale_np_erreur/finale_np_doublon ci-dessous).
  const nomEl = document.getElementById("finale-np-save-nom");
  const descEl = document.getElementById("finale-np-save-description");
  if (nomEl) nomEl.value = "";
  if (descEl) descEl.value = "";
  const tirageNomEl = document.getElementById("finale-tirage-save-nom");
  const tirageDescEl = document.getElementById("finale-tirage-save-description");
  if (tirageNomEl) tirageNomEl.value = "";
  if (tirageDescEl) tirageDescEl.value = "";
  afficherToast(t("finales.np.toast.enregistre", { nom: (data && data.nom) || "" }), "success");
});

socket.on("finale_np_erreur", (data) => {
  afficherToast(t((data && data.message_key) || "toast.erreur_inattendue"), "warning");
});

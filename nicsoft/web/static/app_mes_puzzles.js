/**
 * AlChess — écran « Mes puzzles » (issue #550)
 *
 * Liste/ajout/modification/suppression/import PGN de la bibliothèque de
 * puzzles personnels d'Alain — entièrement hors ligne (aucun échiquier
 * physique, aucun réseau, aucun moteur). Backend : nicsoft/core/
 * game_manager_modes/mes_puzzles.py (liste/suppression/import en lot) et
 * mes_puzzles_edit.py (formulaire d'ajout/modification). Voir docs/
 * contexte/mes_puzzles.md.
 *
 * Position : « Placer les pièces » (éditeur partagé, peOpen — app_position_
 * editor.js) ou « Importer un PGN » (module générique des Finales,
 * finale_pgn_import, même principe que l'écran « Nouvelle position » —
 * app_finale_np.js). Solution saisie en jouant les coups sur un mini
 * échiquier dédié (_VIRT_BOARDS.mp_jouer, app.js) — même principe que
 * « Jouer les coups » du panneau Recettes des Finales (app_finales.js).
 *
 * Chargé après app_finale_np.js dans index.html. `socket`/`_chessInstance`
 * sont déclarés dans app.js.
 */

// ═══════════════════════════════════════════════════════════════════════
// Écran liste (#screen-mes-puzzles)
// ═══════════════════════════════════════════════════════════════════════

let _mpData        = null;   // dernier état reçu (app_state, state === "mes_puzzles")
let _mpFiltreAdversaire = ""; // filtre courant (local, perdu au rechargement — simple)

function mesPuzzlesRender(data) {
  _mpData = data || {};

  const corrompuEl = document.getElementById("mes-puzzles-corrompu");
  if (corrompuEl) corrompuEl.style.display = _mpData.corrompu ? "block" : "none";

  _mpRenderImportLotResultat();
  _mpRenderFiltreOptions();
  mesPuzzlesRenderListe();
}

// Compte rendu d'un import en lot TRAITÉ (≥1 ajouté), ramené ici par le
// retour automatique (issue #559) — message FIXE (jamais un toast,
// `.finale-recettes-resultat` : hauteur bornée, défile en interne pour
// qu'un long compte rendu ne pousse jamais la liste hors de l'écran).
// Disparaît dès que le serveur ne le retransmet plus (tout autre retour à
// cet écran : changement d'onglet, autre écran, nouvel ajout — voir
// mes_puzzles.py::launch_mes_puzzles).
function _mpRenderImportLotResultat() {
  const el = document.getElementById("mes-puzzles-import-lot-resultat");
  if (!el) return;
  const data = _mpData.dernier_import_lot;
  el.style.display = data ? "block" : "none";
  // `.mp-has-import-resultat` (main.css) réduit la hauteur de .mp-liste
  // pendant que ce compte rendu est affiché — sans ça, à la plus petite
  // résolution testée (1298x620), la page elle-même devrait défiler
  // (test_mesure_ecran_liste, issue #554/#555), ce que cet écran ne fait
  // jamais par ailleurs (seul .cfg-hh-scroll défile).
  const main = document.getElementById("mes-puzzles-main");
  if (main) main.classList.toggle("mp-has-import-resultat", !!data);
  if (data) _mpBuildImportLotResultatEl(el, data);
}

function _mpRenderFiltreOptions() {
  const select = document.getElementById("mes-puzzles-filtre-adversaire");
  if (!select) return;
  const valeurCourante = select.value;
  select.querySelectorAll("option:not([value=''])").forEach(o => o.remove());
  (_mpData.adversaires || []).forEach(nom => {
    const opt = document.createElement("option");
    opt.value = nom;
    opt.textContent = nom;
    select.appendChild(opt);
  });
  select.value = (_mpData.adversaires || []).includes(valeurCourante) ? valeurCourante : "";
  _mpFiltreAdversaire = select.value;
}

// Filtre + liste — purement client, aucun aller-retour serveur (les
// données complètes sont déjà dans _mpData.puzzles).
function mesPuzzlesRenderListe() {
  const select = document.getElementById("mes-puzzles-filtre-adversaire");
  _mpFiltreAdversaire = (select && select.value) || "";

  const liste = document.getElementById("mes-puzzles-liste");
  if (!liste) return;
  liste.innerHTML = "";

  const filtreType = (document.getElementById("mes-puzzles-filtre-type") || {}).value || "";
  const filtreCouleur = (document.getElementById("mes-puzzles-filtre-couleur") || {}).value || "";
  const puzzles = (_mpData.puzzles || []).filter(
    p => (!_mpFiltreAdversaire || p.adversaire === _mpFiltreAdversaire)
      && (!filtreType || p.type === filtreType)
      && (!filtreCouleur || p.camp_alain === filtreCouleur),
  );

  if (!puzzles.length) {
    const vide = document.createElement("p");
    vide.className = "finale-aide-desc";
    vide.textContent = t("mes_puzzles.liste.vide");
    liste.appendChild(vide);
    return;
  }

  puzzles.forEach(p => {
    const row = document.createElement("div");
    row.className = "mp-liste-row";

    const nom = document.createElement("span");
    nom.style.cssText = "font-weight:bold; color:#1a2a3a;";
    nom.textContent = p.nom;
    row.appendChild(nom);

    // FEN de départ, sous le nom (issue #556) — flex-basis:100% (.mp-fen-row)
    // force le retour à la ligne juste après "nom" ci-dessus.
    const fenRow = document.createElement("span");
    fenRow.className = "mp-fen-row";
    const fenText = document.createElement("span");
    fenText.className = "mp-fen-text";
    fenText.textContent = p.fen;
    fenRow.appendChild(fenText);
    const fenCopyBtn = document.createElement("button");
    fenCopyBtn.className = "btn mp-fen-copy-btn";
    fenCopyBtn.textContent = "📋";
    fenCopyBtn.title = t("mes_puzzles.liste.copier_fen_titre");
    fenCopyBtn.setAttribute("aria-label", t("mes_puzzles.liste.copier_fen_titre"));
    fenCopyBtn.onclick = () => mesPuzzlesCopierFen(p.fen);
    fenRow.appendChild(fenCopyBtn);
    row.appendChild(fenRow);

    const adversaire = document.createElement("span");
    adversaire.style.cssText = "color:#3a5a7a; font-size:0.85rem;";
    adversaire.textContent = p.adversaire;
    row.appendChild(adversaire);

    const typeBadge = document.createElement("span");
    typeBadge.style.cssText = "color:#e94560; font-size:0.8rem;";
    typeBadge.textContent = t(p.type === "craintes" ? "mes_puzzles.type.craintes" : "mes_puzzles.type.fautes");
    row.appendChild(typeBadge);

    const campBadge = document.createElement("span");
    campBadge.style.cssText = "color:#3a5a7a; font-size:0.8rem;";
    campBadge.textContent = t(p.camp_alain === "noirs" ? "config.color.noirs" : "config.color.blancs");
    row.appendChild(campBadge);

    // Issue #552 : réussites/ratés — calculés ici depuis p.essais (déjà
    // reçu dans la liste complète), jamais un nouveau champ serveur.
    const essais = p.essais || [];
    const reussites = essais.filter(e => e.reussi).length;
    const rates = essais.length - reussites;
    const essaisBadge = document.createElement("span");
    essaisBadge.style.cssText = "color:#3a5a7a; font-size:0.8rem;";
    essaisBadge.textContent = t("mes_puzzles.liste.essais", { reussites, rates });
    row.appendChild(essaisBadge);

    const actions = document.createElement("span");
    actions.style.cssText = "margin-left:auto; display:flex; gap:0.4rem; flex-wrap:wrap;";

    const jouerUnBtn = document.createElement("button");
    jouerUnBtn.className = "btn btn-reprendre";
    jouerUnBtn.style.cssText = "flex:0 0 auto; width:auto; padding:0.3rem 0.6rem; font-size:0.8rem;";
    jouerUnBtn.textContent = t("mes_puzzles.liste.btn.jouer");
    jouerUnBtn.onclick = () => mesPuzzlesJouerUnLancer(p.id);
    actions.appendChild(jouerUnBtn);

    const voirBtn = document.createElement("button");
    voirBtn.className = "btn btn-continuer";
    voirBtn.style.cssText = "flex:0 0 auto; width:auto; padding:0.3rem 0.6rem; font-size:0.8rem;";
    voirBtn.textContent = t("mes_puzzles.liste.btn.voir");
    voirBtn.onclick = () => mesPuzzlesVoir(p.id);
    actions.appendChild(voirBtn);

    const modifierBtn = document.createElement("button");
    modifierBtn.className = "btn";
    modifierBtn.style.cssText = "flex:0 0 auto; width:auto; padding:0.3rem 0.6rem; font-size:0.8rem;";
    modifierBtn.textContent = t("mes_puzzles.liste.btn.modifier");
    modifierBtn.onclick = () => mesPuzzlesModifier(p.id);
    actions.appendChild(modifierBtn);

    const supprimerBtn = document.createElement("button");
    supprimerBtn.className = "btn btn-warning";
    supprimerBtn.style.cssText = "flex:0 0 auto; width:auto; padding:0.3rem 0.6rem; font-size:0.8rem;";
    supprimerBtn.textContent = t("mes_puzzles.liste.btn.supprimer");
    supprimerBtn.onclick = () => mesPuzzlesSupprimer(p.id, p.nom);
    actions.appendChild(supprimerBtn);

    row.appendChild(actions);
    liste.appendChild(row);
  });
}

// « Jouer » (issue #552) — lance une séance avec les puzzles retenus par
// les 3 filtres actuellement affichés sur cet écran (adversaire + type +
// couleur), exactement ceux de la liste visible. Backend : mes_puzzles_jouer.py.
function mesPuzzlesJouerLancer() {
  const adversaire = (document.getElementById("mes-puzzles-filtre-adversaire") || {}).value || "";
  const puzzleType = (document.getElementById("mes-puzzles-filtre-type") || {}).value || "";
  const couleur = (document.getElementById("mes-puzzles-filtre-couleur") || {}).value || "";
  sendAction({ type: "mes_puzzles_jouer_lancer", adversaire, puzzle_type: puzzleType, couleur });
}

// « Jouer » d'UN SEUL puzzle (issue #556) — même déroulement/comptage que
// la séance filtrée ci-dessus ; les filtres de la liste (<select>, purement
// client) ne sont jamais touchés ici, donc retrouvés tels quels au retour.
function mesPuzzlesJouerUnLancer(id) {
  sendAction({ type: "mes_puzzles_jouer_lancer_un", id });
}

// Copier la FEN de départ d'un puzzle (issue #556) — même mécanisme que
// peCopyFen (app_position_editor.js) : clipboard puis repli _copyFenFallback.
function mesPuzzlesCopierFen(fen) {
  const onOk = () => afficherToast(t("toast.copie"), "success");
  const onFail = () => afficherToast(t("mes_puzzles.jouer.copie_echec"), "warning");
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(fen).then(onOk, () => _copyFenFallback(fen, onOk, onFail));
  } else {
    _copyFenFallback(fen, onOk, onFail);
  }
}

// Remet à zéro tout l'état LOCAL (jamais transmis au serveur) d'une
// précédente session d'édition — sans ce reset, "Changer la position"
// (_mpEditForceAccueil) ou un résultat d'import en lot laissé affiché
// (_mpEditBatchResultat) dans une session abandonnée resterait collé à la
// suivante (nouveau puzzle ou puzzle différent), masquant à tort sa
// position derrière l'accueil.
function _mpEditResetEtatLocal() {
  _mpEditDirty        = false;
  _mpEditForceAccueil = false;
  _mpEditBatchResultat = null;
  _mpEditImportAdversaireAuto = true;
  const textarea = document.getElementById("mp-edit-import-textarea");
  if (textarea) textarea.value = "";
  const fileInput = document.getElementById("mp-edit-import-file");
  if (fileInput) fileInput.value = "";
  const adversaireEl = document.getElementById("mp-edit-import-adversaire");
  if (adversaireEl) adversaireEl.value = "";
  const nomsEl = document.getElementById("mp-edit-import-noms");
  if (nomsEl) nomsEl.value = "";
}

function mesPuzzlesAjouter() {
  _mpEditResetEtatLocal();
  sendAction({ type: "mes_puzzles_editer" });
}

function mesPuzzlesModifier(id) {
  _mpEditResetEtatLocal();
  sendAction({ type: "mes_puzzles_editer", id: id });
}

function mesPuzzlesSupprimer(id, nom) {
  if (!confirm(t("mes_puzzles.liste.confirm_suppression", { nom: nom }))) return;
  sendAction({ type: "mes_puzzles_supprimer", id: id });
}

// ── « Voir » (issue #554) : écran séparé (#screen-mes-puzzles-voir), même
// échiquier/mise en page standard que les autres écrans de jeu — aller-
// retour serveur (gm.mes_puzzles_voir), qui redonne nom/adversaire/fen/
// camp_alain pour ce puzzle. ────────────────────────────────────────────

let _mpvBoardBuilt = null; // dernière orientation construite (board reconstruit seulement si elle change)

function mesPuzzlesVoir(id) {
  sendAction({ type: "mes_puzzles_voir", id });
}

function mesPuzzlesVoirRender(data) {
  const flip = orientationIsFlipped(data.camp_alain === "noirs" ? "black" : "white");
  if (_mpvBoardBuilt !== flip) {
    _mpvBoardBuilt = flip;
    _buildBoardPosInit(flip, "mpv-board", "mpv");
    _setCoordLabels(
      document.getElementById("mpv-coord-rank"),
      document.getElementById("mpv-coord-file"),
      flip,
    );
  }
  const grid = fenToBoard(data.fen);
  // Case d'arrivée du dernier coup qui a mené à cette position, en jaune
  // (issue #556) — seule la case d'arrivée, jamais celle de départ (voir
  // mes_puzzles.md) ; .last-move-to déjà utilisée par l'écran "Jouer".
  const [, derniereCase] = uciToCoords(data.dernier_coup_uci || "");
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const id = `${file}-${rank}`;
      const sq = document.getElementById(`mpv-${id}`);
      if (!sq) continue;
      const piece = grid[id];
      sq.innerHTML = piece ? (PIECES[piece] || esc(piece)) : "";
      sq.classList.toggle("last-move-to", id === derniereCase);
    }
  }
  document.getElementById("mpv-nom").textContent = data.nom || "";
  document.getElementById("mpv-adversaire").textContent = t("mes_puzzles.jouer.adversaire", { nom: data.adversaire || "" });
}

// ── Import en lot (texte/fichier PGN) ───────────────────────────────────

// ── Noms de joueurs lus dans un PGN (issue #551) — réutilisés par l'écran
// d'ajout pour proposer automatiquement l'adversaire d'un lot de puzzles
// (voir _mpEditProposerAdversaire ci-dessous). "Mes noms de joueur"
// (paramètres) alimente _knownUserNames (#451/#454, app.js) dès le
// chargement de l'app (config_data) — réutilisé tel quel plutôt que de
// relire data/config.json séparément ici. Comparaison insensible à la
// casse ET aux accents (_knownUserNames ne l'est déjà qu'à la casse) :
// normalisation locale, propre à cette fonctionnalité, jamais appliquée à
// _knownUserNames lui-même (ne doit rien changer à l'orientation
// d'échiquier #451, hors périmètre de cette issue).

function _mpNormalizeNom(nom) {
  return (nom || "").trim().toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}

function _mpNomEstAlain(nom) {
  const n = _mpNormalizeNom(nom);
  if (!n) return false;
  for (const connu of _knownUserNames) {
    if (_mpNormalizeNom(connu) === n) return true;
  }
  return false;
}

// Noms distincts des étiquettes White/Black de TOUTES les parties du
// texte (un ou plusieurs puzzles) — simple lecture d'en-têtes par motif,
// jamais une analyse PGN complète (inutile ici, et tolère un texte encore
// incomplet pendant la saisie).
function _mpExtraireNomsPgn(texte) {
  const noms = [];
  const vus = new Set();
  const re = /\[(?:White|Black)\s+"([^"]*)"\]/g;
  let m;
  while ((m = re.exec(texte || "")) !== null) {
    const nom = (m[1] || "").trim();
    if (!nom || nom === "?") continue;
    const cle = _mpNormalizeNom(nom);
    if (vus.has(cle)) continue;
    vus.add(cle);
    noms.push(nom);
  }
  return noms;
}

socket.on("mes_puzzles_erreur", (data) => {
  afficherToast(t((data && data.message_key) || "toast.erreur_inattendue"), "warning");
});

// ═══════════════════════════════════════════════════════════════════════
// Écran formulaire (#screen-mes-puzzles-edit)
// ═══════════════════════════════════════════════════════════════════════

let _mpEditData          = null;  // dernier état reçu (app_state, state === "mes_puzzles_edit")
let _mpEditDirty         = false; // un champ texte a déjà été modifié à la main — ne plus jamais
                                   // réécraser nom/adversaire/contexte/indice/explication/lien
                                   // depuis les données serveur (jamais renvoyées au serveur avant
                                   // "Enregistrer" — voir mes_puzzles_edit_enregistrer, qui lit
                                   // directement le payload de l'action, pas un état mémorisé).
let _mpEditType          = "fautes";
let _mpEditForceAccueil  = false; // "Changer la position" : revenir à la zone d'import sans effacer le fen côté serveur
// Issue #557 : résultat du dernier import en lot depuis cet écran — purement
// local (jamais persisté côté serveur), affiché à la place de la zone
// d'import tant qu'il est défini (voir mesPuzzlesEditRender).
let _mpEditBatchResultat = null;
let _mpEditImportAdversaireAuto = true; // true tant que "Adversaire" (lot) n'a jamais été saisi à la main
let _mpEditBoardBuilt    = null;

function mesPuzzlesEditRender(data) {
  _mpEditData = data || {};

  // Une validation de solution réussie ("Jouer les coups" → "Valider")
  // referme toujours cet écran de saisie local — voir
  // mesPuzzlesEditJouerValider : un nouvel app_state pendant cet écran ne
  // peut venir que de là (une erreur, elle, n'en produit jamais un).
  if (_mpEditJouerActive) {
    _mpEditJouerFermerEcran();
  }

  const titreEl = document.getElementById("mp-edit-titre");
  if (titreEl) titreEl.textContent = t(_mpEditData.edit_id ? "mes_puzzles.edit.titre_modif" : "mes_puzzles.edit.titre_ajout");

  // Issue #557 : plus d'écran à deux boutons — l'accueil est désormais la
  // zone d'import PGN elle-même (choix de position ET import en lot, voir
  // _mpEditRenderAccueilSousBlocs), toujours affichée tant qu'aucune
  // position n'est posée (ou après « Changer la position »).
  const vuePosition = !!_mpEditData.fen && !_mpEditForceAccueil;
  const vueAccueil = !vuePosition;

  document.getElementById("mp-edit-accueil").style.display = vueAccueil ? "flex" : "none";
  document.getElementById("mp-edit-position-panel").style.display = (vuePosition && !_mpEditJouerActive) ? "flex" : "none";

  if (vueAccueil) {
    _mpEditRenderPartiesListe();
    _mpEditRenderAccueilSousBlocs();
  }
  if (vuePosition) _mpEditRenderPosition();

  _mpEditRenderAdversairesDatalist();
  if (!_mpEditDirty) _mpEditRemplirChamps();
}

function _mpEditRenderAdversairesDatalist() {
  const list = document.getElementById("mp-edit-adversaires-datalist");
  if (!list) return;
  list.innerHTML = "";
  (_mpEditData.adversaires_connus || []).forEach(nom => {
    const opt = document.createElement("option");
    opt.value = nom;
    list.appendChild(opt);
  });
}

// Remplit les champs texte/type depuis les données serveur — UNE SEULE
// fois par session d'édition (voir _mpEditDirty ci-dessus), pour ne jamais
// écraser une saisie en cours quand un changement de position déclenche un
// nouvel app_state.
function _mpEditRemplirChamps() {
  const d = _mpEditData;
  const nomEl = document.getElementById("mp-edit-nom");
  if (nomEl) nomEl.value = d.nom || "";
  const advEl = document.getElementById("mp-edit-adversaire");
  if (advEl) advEl.value = d.adversaire || "";
  const ctxEl = document.getElementById("mp-edit-contexte");
  if (ctxEl) ctxEl.value = d.contexte || "";
  const indEl = document.getElementById("mp-edit-indice");
  if (indEl) indEl.value = d.indice || "";
  const expEl = document.getElementById("mp-edit-explication");
  if (expEl) expEl.value = d.explication || "";
  const lienEl = document.getElementById("mp-edit-lien");
  if (lienEl) lienEl.value = d.lien || "";
  _mpEditType = d.type === "craintes" ? "craintes" : "fautes";
  _mpEditUpdateTypeButtons();
}

function mesPuzzlesEditMarkDirty() {
  _mpEditDirty = true;
}

function mesPuzzlesEditSetType(type) {
  if (type !== "fautes" && type !== "craintes") return;
  _mpEditType = type;
  _mpEditDirty = true;
  _mpEditUpdateTypeButtons();
}

function _mpEditUpdateTypeButtons() {
  document.getElementById("mp-edit-type-fautes")?.classList.toggle("selected", _mpEditType === "fautes");
  document.getElementById("mp-edit-type-craintes")?.classList.toggle("selected", _mpEditType === "craintes");
}

function mesPuzzlesEditRetour() {
  sendAction({ type: "mes_puzzles_edit_retour" });
}

// ── Accueil : zone d'import PGN (issue #557) ────────────────────────────
// Plus d'écran à deux boutons — on arrive directement sur la zone de
// texte/fichier PGN, reconnue automatiquement : au moins une partie avec
// un en-tête FEN = lot de puzzles déjà préparés (import direct, jamais en
// modification — voir _mpEditEstLotDetecte), sinon partie normale (choix
// de la position par navigation, inchangé depuis #550). « Placer les
// pièces » reste à côté, même action qu'avant.

function mesPuzzlesEditPlacerPieces() {
  const fenActuelle = (_mpEditData && _mpEditData.fen) || null;
  peOpen((fen) => {
    _mpEditForceAccueil = false;
    sendAction({ type: "mes_puzzles_edit_poser_fen", fen: fen });
  }, fenActuelle);
}

function mesPuzzlesEditChangerPosition() {
  _mpEditForceAccueil = true;
  _mpEditBatchResultat = null;
  const textarea = document.getElementById("mp-edit-import-textarea");
  if (textarea) textarea.value = "";
  const fileInput = document.getElementById("mp-edit-import-file");
  if (fileInput) fileInput.value = "";
  mesPuzzlesEditRender(_mpEditData);
}

// Vrai si le texte contient au moins une partie avec un en-tête FEN — même
// repérage simple par motif que _mpExtraireNomsPgn ci-dessus (pas une
// analyse PGN complète, inutile ici) — jamais en modification d'un puzzle
// existant (voir docstring de mes_puzzles_edit.py : le PGN n'y sert qu'à
// choisir une position, quel que soit son contenu).
function _mpEditEstLotDetecte(texte) {
  return !(_mpEditData && _mpEditData.edit_id) && /\[FEN\s+"/.test(texte || "");
}

// Affiche/masque les champs propres au lot (Adversaire/Autres orthographes)
// et bascule le bouton d'action (Analyser/Importer) selon la détection
// ci-dessus — purement visuel, aucun aller-retour serveur tant que le
// bouton n'est pas cliqué.
function _mpEditRenderAccueilSousBlocs() {
  const resultatActif = !!_mpEditBatchResultat;
  const textarea = document.getElementById("mp-edit-import-textarea");
  const estLot = !resultatActif && _mpEditEstLotDetecte((textarea && textarea.value) || "");

  const fileEl = document.getElementById("mp-edit-import-file");
  if (fileEl) fileEl.style.display = resultatActif ? "none" : "block";
  if (textarea) textarea.style.display = resultatActif ? "none" : "block";

  const champsLot = document.getElementById("mp-edit-import-lot-champs");
  if (champsLot) champsLot.style.display = estLot ? "block" : "none";

  const analyserBtn = document.getElementById("mp-edit-import-analyser-btn");
  if (analyserBtn) analyserBtn.style.display = (!resultatActif && !estLot) ? "inline-block" : "none";
  const importerBtn = document.getElementById("mp-edit-import-lot-btn");
  if (importerBtn) importerBtn.style.display = estLot ? "inline-block" : "none";

  // Liste "choisir une partie" du dernier texte analysé (serveur) — jamais
  // affichée en même temps qu'un lot détecté/un résultat d'import (sinon
  // une ancienne analyse resterait visible sous les champs du lot après
  // avoir collé un nouveau PGN sans recliquer "Analyser").
  const partiesListe = document.getElementById("mp-edit-parties-liste");
  if (partiesListe) partiesListe.style.display = (!resultatActif && !estLot) ? "flex" : "none";

  const resultatEl = document.getElementById("mp-edit-import-lot-resultat");
  if (resultatEl) resultatEl.style.display = resultatActif ? "block" : "none";
  if (resultatActif) _mpEditRenderImportLotResultat();
}

function mesPuzzlesEditPgnTexteChange() {
  const textarea = document.getElementById("mp-edit-import-textarea");
  const texte = (textarea && textarea.value) || "";
  if (_mpEditEstLotDetecte(texte)) _mpEditProposerAdversaire(texte);
  _mpEditRenderAccueilSousBlocs();
}

function mesPuzzlesEditImportFileSelected(evt) {
  const file = evt.target.files && evt.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    const textarea = document.getElementById("mp-edit-import-textarea");
    if (textarea) textarea.value = reader.result || "";
    mesPuzzlesEditPgnTexteChange();
  };
  reader.readAsText(file);
}

function mesPuzzlesEditAnalyserTexte() {
  const textarea = document.getElementById("mp-edit-import-textarea");
  const texte = (textarea && textarea.value) || "";
  if (!texte.trim()) {
    afficherToast(t("mes_puzzles.edit.erreur.pgn_aucune_partie"), "warning");
    return;
  }
  _mpEditForceAccueil = false;
  sendAction({ type: "mes_puzzles_edit_import_texte", texte: texte });
}

// ── Import en lot depuis cet écran (issue #557, reprend puzzles_import.py
// via mes_puzzles_edit_importer_lot — même logique que l'ancien panneau de
// la liste, #550) — adversaire proposé automatiquement, même mécanisme que
// l'ancien champ de la liste (_mpExtraireNomsPgn/_mpNomEstAlain ci-dessus).

function mesPuzzlesEditImportAdversaireMarkManual() {
  _mpEditImportAdversaireAuto = false;
}

function _mpEditProposerAdversaire(texte) {
  const advEl = document.getElementById("mp-edit-import-adversaire");
  if (!advEl || !_mpEditImportAdversaireAuto) return;
  const autres = _mpExtraireNomsPgn(texte).filter(n => !_mpNomEstAlain(n));
  advEl.value = autres.length === 1 ? autres[0] : "";
}

function mesPuzzlesEditImporterLot() {
  const texte = (document.getElementById("mp-edit-import-textarea") || {}).value || "";
  const adversaire = (document.getElementById("mp-edit-import-adversaire") || {}).value || "";
  const noms = (document.getElementById("mp-edit-import-noms") || {}).value || "";
  if (!texte.trim()) {
    afficherToast(t("mes_puzzles.edit.erreur.pgn_aucune_partie"), "warning");
    return;
  }
  if (!adversaire.trim()) {
    afficherToast(t("mes_puzzles.erreur.adversaire_requis"), "warning");
    return;
  }
  sendAction({
    type: "mes_puzzles_edit_importer_lot", texte: texte, adversaire: adversaire, noms_adversaire: noms,
  });
}

// Contenu du compte rendu d'import en lot — partagé par l'écran d'ajout
// (lot refusé en bloc, _mpEditRenderImportLotResultat ci-dessous) et par
// la liste (lot traité, _mpRenderImportLotResultat ci-dessus, issue #559) :
// même donnée serveur ({ajoutes, ignores, refuses}), même contenu affiché.
function _mpBuildImportLotResultatEl(el, data) {
  el.innerHTML = "";

  const resume = document.createElement("div");
  resume.textContent = t("mes_puzzles.import.resultat", {
    ajoutes: (data.ajoutes || []).length,
    ignores: (data.ignores || []).length,
    refuses: (data.refuses || []).length,
  });
  el.appendChild(resume);

  // Issue #556 : doublons déjà en bibliothèque complétés avec le dernier
  // coup (en-tête "DernierCoup") par ce réimport — nom/textes/essais
  // inchangés, seulement signalé ici.
  const coupsCompletes = (data.ignores || []).filter(i => i.coup_complete).length;
  if (coupsCompletes) {
    const ligneCompletes = document.createElement("div");
    ligneCompletes.textContent = t("mes_puzzles.import.coups_completes", { n: coupsCompletes });
    el.appendChild(ligneCompletes);
  }

  if ((data.refuses || []).length) {
    const titre = document.createElement("div");
    titre.style.cssText = "margin-top:0.4rem; font-weight:bold;";
    titre.textContent = t("mes_puzzles.import.refuses_titre");
    el.appendChild(titre);
    data.refuses.forEach(r => {
      // `r.raison` est un diagnostic déjà en français produit par
      // puzzles_import.py (module indépendant) — jamais traduit, voir
      // _npRenderPartiesListe (app_finale_np.js) pour le même principe.
      const ligne = document.createElement("div");
      ligne.style.cssText = "font-size:0.85rem; color:#8aa0b0;";
      ligne.textContent = `${r.titre} : ${r.raison}`;
      el.appendChild(ligne);
    });
  }
}

// Reste sur cet écran (lot refusé en bloc, rien ajouté — issue #559) pour
// que le résultat reste visible — « ← Retour » (en-tête de l'écran) ramène
// à la liste, déjà à jour (relue depuis le disque à l'ouverture).
function _mpEditRenderImportLotResultat() {
  const el = document.getElementById("mp-edit-import-lot-resultat");
  if (!el || !_mpEditBatchResultat) return;
  _mpBuildImportLotResultatEl(el, _mpEditBatchResultat);
}

socket.on("mes_puzzles_edit_import_lot_resultat", (data) => {
  _mpEditBatchResultat = data;
  mesPuzzlesEditRender(_mpEditData);
});

function _mpEditRenderPartiesListe() {
  const list = document.getElementById("mp-edit-parties-liste");
  if (!list) return;
  list.innerHTML = "";
  (_mpEditData.parties || []).forEach((p) => {
    const row = document.createElement("div");
    row.className = "finale-np-partie-row" + (p.valide ? "" : " finale-np-partie-invalide");
    row.style.cssText = "display:flex; align-items:center; gap:0.6rem; flex-wrap:wrap; "
      + "padding:0.5rem 0.75rem; background:#16213e; border-radius:6px; "
      + "border:1px solid " + (p.index === _mpEditData.partie_index ? "#e94560" : "#0f3460") + ";"
      + (p.valide ? " cursor:pointer;" : "");
    if (p.valide) {
      row.onclick = () => {
        _mpEditForceAccueil = false;
        sendAction({ type: "mes_puzzles_edit_choisir_partie", index: p.index });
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
      const err = document.createElement("span");
      err.style.cssText = "color:#e94560; font-size:0.8rem;";
      err.textContent = t("mes_puzzles.edit.erreur.partie_invalide");
      row.appendChild(err);
    }
    list.appendChild(row);
  });
  if (_mpEditData.tronque) {
    const warn = document.createElement("div");
    warn.style.cssText = "color:#e94560; font-size:0.8rem; margin-top:0.4rem;";
    warn.textContent = t("mes_puzzles.edit.erreur.pgn_tronque");
    list.appendChild(warn);
  }
}

// ── Position choisie : échiquier (lecture seule) + navigation + solution ─

function _mpEditBuildBoard(flip) {
  const board = document.getElementById("mp-edit-board");
  if (!board) return;
  if (board.children.length && _mpEditBoardBuilt === flip) return;
  _mpEditBoardBuilt = flip;
  board.innerHTML = "";
  _setCoordLabels(
    document.getElementById("mp-edit-coord-rank"),
    document.getElementById("mp-edit-coord-file"),
    flip,
  );
  const rankOrder = flip ? [0, 1, 2, 3, 4, 5, 6, 7] : [7, 6, 5, 4, 3, 2, 1, 0];
  const fileOrder = flip ? [7, 6, 5, 4, 3, 2, 1, 0] : [0, 1, 2, 3, 4, 5, 6, 7];
  for (const rank of rankOrder) {
    for (const file of fileOrder) {
      const sq = document.createElement("div");
      sq.className = `square ${(rank + file) % 2 === 1 ? "light" : "dark"}`;
      sq.id = `mp-edit-sq-${file}-${rank}`;
      board.appendChild(sq);
    }
  }
}

function _mpEditRenderBoard(fen, flip) {
  _mpEditBuildBoard(flip);
  const grid = fenToBoard(fen);
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const id = `${file}-${rank}`;
      const sq = document.getElementById(`mp-edit-sq-${id}`);
      if (!sq) continue;
      const piece = grid[id];
      sq.innerHTML = piece ? (PIECES[piece] || esc(piece)) : "";
    }
  }
}

function _mpEditRenderPosition() {
  const data = _mpEditData;
  const flip = orientationIsFlipped(data.camp_alain === "noirs" ? "black" : "white");
  _mpEditRenderBoard(data.fen, flip);

  const traitEl = document.getElementById("mp-edit-trait");
  if (traitEl) {
    const camp = t(data.camp_alain === "noirs" ? "config.color.noirs" : "config.color.blancs");
    traitEl.textContent = t("mes_puzzles.edit.trait", { camp: camp });
  }

  const navEl = document.getElementById("mp-edit-nav");
  const isImportee = data.source === "importee";
  if (navEl) navEl.style.display = isImportee ? "block" : "none";
  if (isImportee) _mpEditRenderNav();

  const solutionVideEl = document.getElementById("mp-edit-solution-vide");
  const solutionTexteEl = document.getElementById("mp-edit-solution-texte");
  const aSolution = (data.solution_sans || []).length > 0;
  if (solutionVideEl) solutionVideEl.style.display = aSolution ? "none" : "block";
  if (solutionTexteEl) {
    solutionTexteEl.style.display = aSolution ? "block" : "none";
    if (aSolution) {
      finaleRenderMoves("mp-edit-solution-texte", data.solution_sans, data.camp_alain, 1, []);
    }
  }
  const jouerBtn = document.getElementById("mp-edit-jouer-btn");
  const rejouerBtn = document.getElementById("mp-edit-rejouer-btn");
  if (jouerBtn) jouerBtn.style.display = aSolution ? "none" : "inline-block";
  if (rejouerBtn) rejouerBtn.style.display = aSolution ? "inline-block" : "none";
}

function _mpEditRenderNav() {
  const data = _mpEditData;
  const list = document.getElementById("mp-edit-moves-list");
  if (list) {
    list.innerHTML = "";
    (data.sans || []).forEach((san, i) => {
      const span = document.createElement("span");
      span.style.cssText = "display:inline-block; margin-right:0.6rem; color:#1a2a3a;";
      if (i + 1 === data.ply) span.classList.add("finale-np-move-courant");
      span.textContent = san;
      span.onclick = () => sendAction({ type: "mes_puzzles_edit_naviguer", ply: i + 1 });
      list.appendChild(span);
    });
  }
  const peutReculer = (data.ply || 0) > 0;
  const peutAvancer = (data.ply || 0) < (data.nb_ply || 0);
  const debutBtn = document.getElementById("mp-edit-nav-debut");
  const reculerBtn = document.getElementById("mp-edit-nav-reculer");
  const avancerBtn = document.getElementById("mp-edit-nav-avancer");
  const finBtn = document.getElementById("mp-edit-nav-fin");
  if (debutBtn) debutBtn.disabled = !peutReculer;
  if (reculerBtn) reculerBtn.disabled = !peutReculer;
  if (avancerBtn) avancerBtn.disabled = !peutAvancer;
  if (finBtn) finBtn.disabled = !peutAvancer;
}

function mesPuzzlesEditNaviguer(cmd) {
  sendAction({ type: "mes_puzzles_edit_naviguer", cmd: cmd });
}

// ── Champs du formulaire + Enregistrer ───────────────────────────────────

function mesPuzzlesEditEnregistrer() {
  const nom = (document.getElementById("mp-edit-nom") || {}).value || "";
  const adversaire = (document.getElementById("mp-edit-adversaire") || {}).value || "";
  const contexte = (document.getElementById("mp-edit-contexte") || {}).value || "";
  const indice = (document.getElementById("mp-edit-indice") || {}).value || "";
  const explication = (document.getElementById("mp-edit-explication") || {}).value || "";
  const lien = (document.getElementById("mp-edit-lien") || {}).value || "";
  const erreurEl = document.getElementById("mp-edit-erreur");
  if (erreurEl) { erreurEl.style.display = "none"; erreurEl.textContent = ""; }
  sendAction({
    type: "mes_puzzles_edit_enregistrer",
    nom: nom, adversaire: adversaire, puzzle_type: _mpEditType,
    contexte: contexte, indice: indice, explication: explication, lien: lien,
  });
}

// ─────────────────────────────────────────────────────────────────────
// « Jouer les coups » — mini échiquier interactif pour saisir la
// solution (remplace #mp-edit-position-panel tant qu'ouvert). Même
// principe que finaleRecetteJouer* (app_finales.js, écran "Recettes" des
// Finales) — Alain joue les deux camps, _VIRT_BOARDS.mp_jouer.onMove remet
// le coup ici au lieu de l'envoyer au serveur. _chessInstance (position
// partagée de tous les échiquiers virtuels) est repris TEL QUEL pendant
// cette saisie, sans risque de résidu : tout retour à un échiquier
// "normal" le resynchronise de toute façon depuis le FEN du serveur.
// ─────────────────────────────────────────────────────────────────────

let _mpEditJouerActive    = false;
let _mpEditJouerFlipped   = false;
let _mpEditJouerBoardBuilt = null;

function _mpEditJouerHasMoves() {
  return !!(_chessInstance && _chessInstance.history().length > 0);
}

function _mpEditJouerGuardQuitter(onConfirme) {
  if (_mpEditJouerHasMoves() && !confirm(t("finales.recettes.jouer.confirm_quitter"))) return;
  onConfirme();
}

function mesPuzzlesEditJouerOuvrir() {
  const data = _mpEditData;
  if (!data || !data.fen) return;
  _mpEditJouerActive  = true;
  _mpEditJouerFlipped = orientationIsFlipped(data.camp_alain === "noirs" ? "black" : "white");

  _chessInstance = new Chess();
  _chessInstance.load(data.fen);

  document.getElementById("mp-edit-position-panel").style.display = "none";
  const panel = document.getElementById("mp-edit-jouer-panel");
  if (panel) panel.style.display = "block";
  const erreur = document.getElementById("mp-edit-jouer-erreur");
  if (erreur) { erreur.style.display = "none"; erreur.textContent = ""; }

  _mpEditJouerBoardBuilt = null;
  _mpEditJouerBuildBoard();
  _mpEditJouerRender();
  _virtActivateVirtBoard("mp_jouer");
}

function _mpEditJouerFermerEcran() {
  _mpEditJouerActive = false;
  const cfg = _VIRT_BOARDS.mp_jouer;
  const board = document.getElementById(cfg.containerId);
  if (board) board.removeEventListener("click", cfg.handler);
  _virtClearBoardHighlights(cfg.containerId);
  _virtSelected   = null;
  _virtLegalDests = [];
  const panel = document.getElementById("mp-edit-jouer-panel");
  if (panel) panel.style.display = "none";
  const posPanel = document.getElementById("mp-edit-position-panel");
  if (posPanel && _mpEditData && _mpEditData.fen) posPanel.style.display = "flex";
}

function mesPuzzlesEditJouerAnnuler() {
  _mpEditJouerGuardQuitter(_mpEditJouerFermerEcran);
}

function _mpEditJouerBuildBoard() {
  const board = document.getElementById("mp-edit-jouer-board");
  if (!board) return;
  if (board.children.length && _mpEditJouerBoardBuilt === _mpEditJouerFlipped) return;
  _mpEditJouerBoardBuilt = _mpEditJouerFlipped;
  board.innerHTML = "";
  _setCoordLabels(
    document.getElementById("mp-edit-jouer-coord-rank"),
    document.getElementById("mp-edit-jouer-coord-file"),
    _mpEditJouerFlipped,
  );
  const rankOrder = _mpEditJouerFlipped ? [0, 1, 2, 3, 4, 5, 6, 7] : [7, 6, 5, 4, 3, 2, 1, 0];
  const fileOrder = _mpEditJouerFlipped ? [7, 6, 5, 4, 3, 2, 1, 0] : [0, 1, 2, 3, 4, 5, 6, 7];
  for (const rank of rankOrder) {
    for (const file of fileOrder) {
      const sq = document.createElement("div");
      sq.className = `square ${(rank + file) % 2 === 1 ? "light" : "dark"}`;
      sq.id = `mp-edit-jouer-sq-${file}-${rank}`;
      board.appendChild(sq);
    }
  }
}

function _mpEditJouerRenderBoard() {
  _mpEditJouerBuildBoard();
  const grid = fenToBoard(_chessInstance.fen());
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const id = `${file}-${rank}`;
      const sq = document.getElementById(`mp-edit-jouer-sq-${id}`);
      if (!sq) continue;
      const piece = grid[id];
      sq.innerHTML = piece ? (PIECES[piece] || esc(piece)) : "";
      sq.className = `square ${(rank + file) % 2 === 1 ? "light" : "dark"}`;
    }
  }
}

function _mpEditJouerMarkDernierCoup() {
  document.querySelectorAll("#mp-edit-jouer-board .finale-dernier-coup").forEach(
    sq => sq.classList.remove("finale-dernier-coup"),
  );
  const hist = _chessInstance.history({ verbose: true });
  if (!hist.length) return;
  const dernier = hist[hist.length - 1];
  [dernier.from, dernier.to].forEach(alg => {
    const sq = document.getElementById(`mp-edit-jouer-sq-${_algToCoord(alg)}`);
    if (sq) sq.classList.add("finale-dernier-coup");
  });
}

function _mpEditJouerUpdateTrait() {
  const el = document.getElementById("mp-edit-jouer-trait");
  if (!el) return;
  const camp = _chessInstance.turn() === "w" ? t("config.color.blancs") : t("config.color.noirs");
  el.textContent = t("finales.recettes.jouer.trait", { camp });
}

function _mpEditJouerUpdateButtons() {
  const actif = _mpEditJouerHasMoves();
  ["mp-edit-jouer-back", "mp-edit-jouer-restart", "mp-edit-jouer-valider"].forEach(id => {
    const btn = document.getElementById(id);
    if (btn) btn.disabled = !actif;
  });
}

function _mpEditJouerRender() {
  _mpEditJouerRenderBoard();
  _mpEditJouerMarkDernierCoup();
  _mpEditJouerUpdateTrait();
  _mpEditJouerUpdateButtons();
  finaleRenderMoves("mp-edit-jouer-moves", _chessInstance.history(), _mpEditData.camp_alain, 1, []);
}

// Appelée par _VIRT_BOARDS.mp_jouer.onMove (app.js).
function mesPuzzlesEditJouerHandleMove(uci) {
  if (!_chessInstance) return;
  const from = uci.slice(0, 2);
  const to   = uci.slice(2, 4);
  const promotion = uci.length > 4 ? uci.slice(4) : undefined;
  const resultat = _chessInstance.move({ from, to, promotion });
  if (!resultat) return;
  const erreur = document.getElementById("mp-edit-jouer-erreur");
  if (erreur) { erreur.style.display = "none"; erreur.textContent = ""; }
  _mpEditJouerRender();
}

function mesPuzzlesEditJouerReculer() {
  if (!_mpEditJouerHasMoves()) return;
  _chessInstance.undo();
  const erreur = document.getElementById("mp-edit-jouer-erreur");
  if (erreur) { erreur.style.display = "none"; erreur.textContent = ""; }
  _mpEditJouerRender();
}

function mesPuzzlesEditJouerRecommencer() {
  if (!_mpEditJouerHasMoves()) return;
  _chessInstance = new Chess();
  _chessInstance.load(_mpEditData.fen);
  const erreur = document.getElementById("mp-edit-jouer-erreur");
  if (erreur) { erreur.style.display = "none"; erreur.textContent = ""; }
  _mpEditJouerRender();
}

// « Valider la solution » : envoie la liste UCI complète en un seul
// message, revalidée coup par coup côté serveur (jamais de confiance dans
// le SAN calculé ici) — voir mes_puzzles_edit_solution_valider. Succès =
// fermeture automatique (prochain app_state, voir mesPuzzlesEditRender) ;
// échec = message affiché ICI, écran laissé ouvert pour corriger.
function mesPuzzlesEditJouerValider() {
  if (!_mpEditJouerHasMoves()) return;
  const moves = _chessInstance.history({ verbose: true }).map(
    m => m.from + m.to + (m.promotion || ""),
  );
  sendAction({ type: "mes_puzzles_edit_solution_valider", moves: moves });
}

// Une seule et même erreur serveur ("mes_puzzles_edit_erreur") peut venir
// de n'importe quelle action de cet écran (poser une position, importer un
// PGN, valider une solution...) — affichée dans l'écran de saisie "Jouer
// les coups" s'il est actif (mp-edit-jouer-erreur), en toast générique
// sinon.
socket.on("mes_puzzles_edit_erreur", (data) => {
  const message = t((data && data.message_key) || "toast.erreur_inattendue");
  if (_mpEditJouerActive) {
    const el = document.getElementById("mp-edit-jouer-erreur");
    if (el) { el.style.display = "block"; el.textContent = message; }
  } else {
    afficherToast(message, "warning");
  }
});

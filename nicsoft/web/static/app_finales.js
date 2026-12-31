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
// Issue #525, point 5 : les 3 indicateurs discrets de #finale-messages
// (réflexion/tirage « Position au hasard »/tirage d'une position tirée) ne
// s'affichent jamais ensemble — mémorisés ici pour que la case d'affichage
// partagée (#finale-reflexion-indicator) sache toujours laquelle montrer
// sans qu'aucun des 3 points d'écriture (finaleMarkReflexion/
// finaleRenderEtape) n'ait besoin de connaître l'état des 2 autres.
let _finaleHasardEnCoursAff = false;
let _finaleTirageEnCoursAff = false;
let _finaleEtape            = null;   // "demonstration"/"partie_libre" — issue #496, étape 4a
// Issue #507 : champs figés au lancement de la session (payload initial,
// app_state — jamais transmis par "finale_etat", voir finaleInitPlaying).
let _finaleNomOrigine         = "";    // nom (ou nom_key traduit) de la finale d'origine — point 13
let _finaleCampsInversesDispo = true;  // point 1 : jamais pour une position posée/importée
let _finaleHasardDispo        = false; // point 9 : jamais pour un mat ni une position posée/importée
let _finaleHasardRaison       = null;  // "mat"/"posee" si indisponible, sinon null
// Issue #508 : position tirée depuis l'écran « Nouvelle position » (jamais
// transmis par "finale_etat", figés au lancement de la session comme les
// champs ci-dessus).
let _finaleOrigine               = null;  // "tirage" seulement pour une position tirée
let _finaleTirageMethode         = null;  // "tables"/"stockfish"
let _finaleAdversaireVarieDispo  = true;  // point 12 : toujours false pour une position tirée avec les tables
// Issue #518, partie A : deux aides de plus, pour une position placée/
// importée/tirée seulement (_finaleAidesResultatDispo, figé au lancement
// de la session comme _finaleCampsInversesDispo/_finaleHasardDispo).
let _finaleMontrerResultat    = true;
let _finaleSignalerErreurs    = false;
let _finaleAidesResultatDispo = false;
let _finaleTitreBase          = "";    // titre SANS le résultat (nom/"Position posée"/etc.) — jamais réécrit après le lancement
let _finaleResultatDepart     = null;  // {type, resultat, cp, source} reçu via "finale_resultat_depart", ou null tant qu'il n'est pas prêt/pas pertinent
// Issue #558 : verdict de la position ACTUELLE — {type, resultat, cp,
// source} reçu via "finale_resultat_actuel", ou null tant qu'il n'est pas
// prêt/pas pertinent/périmé (position changée depuis, voir socket.on
// "finale_etat" ci-dessous). _finaleAidesLibres : même condition que côté
// serveur (_etape_libre_active) — "Maintenant : …" n'est affiché qu'en
// partie libre (ou répétition sans filet après écart), jamais pendant une
// démonstration/répétition encore sur sa recette, mise à jour à CHAQUE
// "finale_etat" reçu.
let _finaleResultatActuel     = null;
let _finaleAidesLibres        = false;
// Issue #522 : retournement MANUEL de l'affichage (bouton « ⇅ ») — signifie
// littéralement « mon camp est en haut », jamais envoyé au serveur (le camp
// d'Alain/le trait/la partie/« Camps inversés » ne changent pas). Persiste
// pendant toute la session (coups joués, « Reprendre mon coup », changement
// d'étape, « Recommencer l'étape », « Autre position », « Camps inversés » —
// _finaleBoardFlipped, recalculé à CHAQUE "finale_etat" depuis _finaleCampAlain,
// en tient compte à chaque fois, voir _finaleComputeBoardFlipped ci-dessous) —
// remis à false SEULEMENT par finaleInitPlaying (autre finale choisie, ou
// rechargement de page, qui ré-émet le même "app_state").
let _finaleManualFlip = false;

// Issue #513, point 7 : texte du titre d'une position TIRÉE — fonction PURE
// (jamais de lecture/écriture d'état), appelée à la fois par
// finaleInitPlaying() (lancement de la session) ET par socket.on("finale_etat")
// ci-dessous (CHAQUE état reçu, y compris après rechargement de page), pour
// que le titre suive toujours la position RÉELLEMENT affichée plutôt qu'un
// verdict figé au lancement (ex. « Autre position » qui fait passer
// gagnant<->nulle).
// Issue #518, partie A, point 1 : `montrerResultat` (case « Montrer le
// résultat », _finaleMontrerResultat) gouverne désormais aussi ce titre —
// décochée, le titre de la position tirée ne contient plus aucun objectif
// (même texte de base, sans le "— {objectif}"), exactement comme pour une
// position posée/importée (_finaleTitreAvecResultat ci-dessous).
function _finaleTirageTitre(methode, resultat, montrerResultat) {
  const estTables = methode === "tables";
  if (!montrerResultat) {
    return t(estTables ? "finales.playing.tirage_titre_tables_masque" : "finales.playing.tirage_titre_stockfish_masque");
  }
  const objKey = resultat === "nulle"
    ? (estTables ? "finales.playing.tirage_obj_nulle" : "finales.playing.tirage_obj_equilibre")
    : (estTables ? "finales.playing.tirage_obj_gagnante" : "finales.playing.tirage_obj_avantage");
  const titreKey = estTables ? "finales.playing.tirage_titre_tables" : "finales.playing.tirage_titre_stockfish";
  return t(titreKey, { objectif: t(objKey) });
}

// Libellé du résultat de départ (point 1) — "gagnante"/"nulle"/"perdante"
// (tables, type "sur") ou "estimée gagnante" etc. (Stockfish, type
// "estime") ; null si inconnu (moteur absent, pas encore calculé) ou non
// pertinent — jamais de message d'erreur dans ce cas (juste pas de
// suffixe, voir docstring de finale_verdict_estime.py).
function _finaleResultatLabel(resultatDepart) {
  if (!resultatDepart || !resultatDepart.resultat) return null;
  const base = t("finales.resultat." + resultatDepart.resultat);
  if (resultatDepart.type === "estime") return t("finales.resultat.estime_prefixe", { resultat: base });
  return base;
}

// Ajoute le résultat au titre de BASE (_finaleTitreBase, jamais réécrit
// après le lancement) — décochée, ou résultat pas encore connu/inconnu :
// titre de base tel quel, SANS aucun flash du résultat avant de le cacher
// (appelée seulement une fois les deux connus, jamais avant).
function _finaleTitreAvecResultat(titreBase) {
  if (!_finaleMontrerResultat) return titreBase;
  const label = _finaleResultatLabel(_finaleResultatDepart);
  if (!label) return titreBase;
  return t("finales.resultat.suffixe", { titre: titreBase, resultat: label });
}

// Recalcule SEULEMENT _finaleNomOrigine (jamais le DOM — à la charge de
// l'appelant, qui peut avoir besoin de l'envelopper davantage, voir
// l'étape « Position au hasard »/finales.playing.hasard_titre dans
// socket.on("finale_etat") ci-dessous) depuis l'état courant : au
// lancement, à chaque "finale_etat" (point 1 : suit le résultat RÉEL
// affiché pour une position tirée, comme tirage_resultat), à l'arrivée du
// verdict en arrière-plan ("finale_resultat_depart") et au changement de
// case (effet immédiat, sans attendre le serveur).
function _finaleRebuildTitre(tirageResultatCourant) {
  if (_finaleOrigine === "tirage") {
    _finaleNomOrigine = _finaleTirageTitre(_finaleTirageMethode, tirageResultatCourant, _finaleMontrerResultat);
  } else if (_finaleAidesResultatDispo) {
    _finaleNomOrigine = _finaleTitreAvecResultat(_finaleTitreBase);
  } else {
    _finaleNomOrigine = _finaleTitreBase;
  }
}

// Issue #558 : libellé du verdict de la position ACTUELLE, en nommant le
// camp qui gagne (jamais "pour Alain", contrairement à _finaleResultatLabel
// ci-dessus) — "resultatActuel.resultat" reste du point de vue d'Alain
// (même fonction serveur que la position de départ, finale_verdict_estime.
// verdict_estime_pour_alain) : "gagnant"/"perdant" sont donc traduits ici
// vers le camp réel, "nulle" (sûr, tables)/"equilibre" (estimation,
// Stockfish — jamais "nulle") restent neutres. null si inconnu (moteur
// indisponible) ou pas encore calculé — jamais de message d'erreur.
function _finaleResultatActuelLabel(resultatActuel) {
  if (!resultatActuel || !resultatActuel.resultat) return null;
  const r = resultatActuel.resultat;
  let base;
  if (r === "nulle") {
    base = t("finales.resultat_actuel.nulle");
  } else if (r === "equilibre") {
    base = t("finales.resultat_actuel.equilibre");
  } else {
    const campAlainBlancs = _finaleCampAlain === "w";
    const blancsGagnent = campAlainBlancs === (r === "gagnant");
    base = t(blancsGagnent ? "finales.resultat_actuel.blancs_gagnent" : "finales.resultat_actuel.noirs_gagnent");
  }
  return resultatActuel.type === "estime" ? t("finales.resultat_actuel.estime_suffixe", { verdict: base }) : base;
}

// Affiche/masque "Maintenant : …" — jamais "display" (réservé par
// finaleInitPlaying selon _finaleAidesResultatDispo, main.css), seuls le
// texte et "visibility" changent, pour qu'une apparition/disparition/un
// changement à chaque coup ne déplace jamais ce qui suit (même principe que
// finaleMarkReflexion). Masqué si l'aide n'existe pas pour cette session,
// si la case est décochée, hors partie libre (démonstration/répétition
// encore sur sa recette, _finaleAidesLibres), ou si le verdict est encore
// inconnu/périmé (_finaleResultatActuel déjà remis à null par socket.on
// "finale_etat" dès que la position change, voir plus bas).
function _finaleRenderResultatActuel() {
  const el = document.getElementById("finale-resultat-actuel");
  if (!el) return;
  const label = (_finaleAidesResultatDispo && _finaleAidesLibres && _finaleMontrerResultat)
    ? _finaleResultatActuelLabel(_finaleResultatActuel) : null;
  if (!label) {
    el.style.visibility = "hidden";
    el.textContent = "";
    return;
  }
  el.textContent = t("finales.resultat_actuel.ligne", { verdict: label });
  el.style.visibility = "visible";
}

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
    finaleRenderMoves("finale-moves-list", _finaleLastEtat.coups || [], _finaleLastEtat.camp_depart, _finaleLastEtat.fullmove_depart, _finaleLastEtat.coup_du || []);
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

// ── Réglages « Montrer le résultat »/« Signaler mes erreurs » (config.json,
// issue #518, partie A) — positions placées/importées/tirées seulement. ──

// Effet immédiat (point 1) : le verdict de départ (_finaleResultatDepart,
// déjà reçu ou non) ne change pas, seul le titre affiché est recalculé
// tout de suite — jamais besoin d'un aller-retour serveur (contrairement
// à l'Indice/« coup que j'aurais dû jouer », qui, eux, déclenchent un
// nouveau calcul).
function finaleToggleMontrerResultat(checked) {
  _finaleMontrerResultat = !!checked;
  socket.emit("config_save", { finales_montrer_resultat: _finaleMontrerResultat });
  _finaleRebuildTitre(_finaleLastEtat ? _finaleLastEtat.tirage_resultat : null);
  const titre = document.getElementById("finale-playing-titre");
  if (titre) titre.textContent = _finaleNomOrigine;
  // Issue #558 : masque tout de suite "Maintenant : …" si affiché, sans
  // attendre le serveur — et, décochée, annule un calcul "actuel" encore
  // en vol (action dédiée, même principe que finale_signaler_erreurs_toggle
  // ci-dessous) pour qu'un résultat tardif ne soit jamais envoyé/affiché.
  _finaleRenderResultatActuel();
  sendAction({ type: "finale_montrer_resultat_toggle", value: _finaleMontrerResultat });
}

// Case décochée : aucun calcul côté serveur (relu FRAIS à chaque coup
// d'Alain, voir core/game_manager_modes/finales.py) — masque tout de
// suite un message déjà affiché, sans attendre le prochain "finale_etat"
// (même esprit que finaleToggleIndice/finaleToggleCoupDu). Issue #522,
// partie 5 : envoie en plus une action dédiée — sans elle, le message déjà
// mémorisé côté serveur (session["erreur_signalee"]) réapparaîtrait au
// prochain "finale_etat" (ex. la réponse d'un calcul encore en vol), et
// resterait affiché après un rechargement de page (qui rejoue le dernier
// "finale_etat" mémorisé par server.py) — jamais réglé par "config_save"
// seul, qui ne fait que persister la préférence.
function finaleToggleSignalerErreurs(checked) {
  _finaleSignalerErreurs = !!checked;
  socket.emit("config_save", { finales_signaler_erreurs: _finaleSignalerErreurs });
  if (!_finaleSignalerErreurs) {
    const erreurEl = document.getElementById("finale-erreur-signalee");
    if (erreurEl) { erreurEl.style.display = "none"; erreurEl.textContent = ""; }
  }
  sendAction({ type: "finale_signaler_erreurs_toggle", value: _finaleSignalerErreurs });
}

// Aide « ? » sur le panneau « Aides » (issue #525, point 1) : les
// explications, retirées de sous chaque case pour que la liste des coups
// gagne la place (voir index.html), sont reprises ici dans une fenêtre
// modale — même pattern que exOuvrirAideDrillPriorite() (app_exercices.js).
// Ne liste QUE les cases réellement affichées à cet instant
// (_finaleAidesResultatDispo, figé pour toute la session) ; la raison du
// grisage de « Signaler mes erreurs » reste, elle, sous sa case (voir
// index.html), jamais reprise ici.
function finaleOuvrirAideAides() {
  const items = [
    ["finales.hachures_label", "finales.hachures_desc"],
    ["finales.indice_label", "finales.indice_desc"],
    ["finales.coup_du_label", "finales.coup_du_desc"],
    ["finales.adversaire_varie_label", "finales.adversaire_varie_desc"],
  ];
  if (_finaleAidesResultatDispo) {
    items.push(["finales.montrer_resultat_label", "finales.montrer_resultat_desc"]);
    items.push(["finales.signaler_erreurs_label", "finales.signaler_erreurs_desc"]);
  }
  const contenu = "<ul>" + items.map(
    ([labelKey, descKey]) => "<li><strong>" + esc(t(labelKey)) + "</strong> — " + esc(t(descKey)) + "</li>",
  ).join("") + "</ul>";
  document.getElementById("modal-title").textContent = t("finales.aide.titre");
  const sub = document.getElementById("modal-subtitle");
  if (sub) {
    sub.innerHTML = '<div style="text-align:left; word-break:normal; line-height:1.5;">' + contenu + "</div>";
  }
  const btn = document.getElementById("modal-confirm");
  btn.textContent = t("common.fermer");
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

// Verdict de la position de DÉPART (point 1), calculé en arrière-plan par
// le serveur — jamais retardé le lancement de la partie (voir
// core/game_manager_modes/finales.py::_run_finale) : arrive après coup,
// complète le titre dès que prêt, sans jamais l'avoir montré entre-temps
// (_finaleResultatDepart valait null jusqu'ici, voir finaleInitPlaying).
socket.on("finale_resultat_depart", (data) => {
  _finaleResultatDepart = (data && data.resultat_depart) || null;
  _finaleRebuildTitre(_finaleLastEtat ? _finaleLastEtat.tirage_resultat : null);
  const titre = document.getElementById("finale-playing-titre");
  if (titre) titre.textContent = _finaleNomOrigine;
});

// Verdict de la position ACTUELLE (issue #558), calculé en arrière-plan par
// le serveur après chaque coup/action qui change la position — un calcul
// pour une position déjà dépassée n'arrive jamais ici (jeton de génération
// serveur, voir _ResultatActuelCoordinator) ; _finaleRenderResultatActuel()
// revérifie en plus l'étape/la case courantes (un résultat arrivé juste
// après un changement d'étape, ex. passage à la démonstration, ne doit
// jamais s'afficher).
socket.on("finale_resultat_actuel", (data) => {
  _finaleResultatActuel = (data && data.resultat_actuel) || null;
  _finaleRenderResultatActuel();
});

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

  // Issue #526, point A.1 : bouton « Recettes » (nombre de recettes
  // VALIDES, 0 compris) sur TOUTE entrée, fournie comprise — un clic
  // dessus ouvre le panneau « Recettes » (finaleRecettesOuvrir), jamais la
  // finale elle-même (stopPropagation, même principe que ✏️/🗑 ci-dessous).
  const spacer0 = document.createElement("span");
  spacer0.style.cssText = "flex:1 1 auto;";
  row.appendChild(spacer0);

  const btnRecettes = document.createElement("button");
  btnRecettes.className = "btn";
  btnRecettes.style.cssText = "flex:0 0 auto; width:auto; padding:0.2rem 0.5rem;";
  btnRecettes.textContent = "📖 " + (entree.recettes || 0);
  btnRecettes.title = t("finales.recettes.btn.title");
  btnRecettes.setAttribute("data-i18n-title", "finales.recettes.btn.title");
  btnRecettes.onclick = (ev) => {
    ev.stopPropagation();
    finaleRecettesOuvrir(entree.id);
  };
  row.appendChild(btnRecettes);

  // Issue #518, partie B, point 4 : ✏️/🗑 uniquement sur les entrées
  // D'ALAIN (jamais sur une position fournie avec AlChess, voir
  // finales.est_fournie côté serveur, repris tel quel dans "fournie") — un
  // clic dessus ne lance jamais la finale (stopPropagation).
  if (!entree.fournie) {
    const nom = entree.nom || entree.id || "";

    const btnEdit = document.createElement("button");
    btnEdit.className = "btn";
    btnEdit.style.cssText = "flex:0 0 auto; width:auto; padding:0.2rem 0.5rem;";
    btnEdit.textContent = "✏️";
    btnEdit.title = t("finales.gestion.renommer");
    btnEdit.setAttribute("data-i18n-title", "finales.gestion.renommer");
    btnEdit.onclick = (ev) => {
      ev.stopPropagation();
      finaleGestionOuvrirRenommer(entree.id, nom, entree.description || "");
    };
    row.appendChild(btnEdit);

    const btnDel = document.createElement("button");
    btnDel.className = "btn btn-warning";
    btnDel.style.cssText = "flex:0 0 auto; width:auto; padding:0.2rem 0.5rem;";
    btnDel.textContent = "🗑";
    btnDel.title = t("finales.gestion.supprimer");
    btnDel.setAttribute("data-i18n-title", "finales.gestion.supprimer");
    btnDel.onclick = (ev) => {
      ev.stopPropagation();
      finaleGestionConfirmerSuppression(entree.id, nom);
    };
    row.appendChild(btnDel);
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
  // Issue #528, partie B, point 6/8 : case/champ « Enregistrer mes
  // parties » — état relu depuis config.json par le serveur à chaque
  // arrivée sur l'écran (_finales_screen_payload), jamais localStorage.
  _finaleEnregistrerRender(data);
  // La liste vient d'être redessinée (nouvel ajout/retrait/renommage, ou
  // simple arrivée sur l'écran) : tout formulaire de renommage resté
  // ouvert de la fois précédente n'a plus de sens, voir
  // finaleGestionOuvrirRenommer ci-dessous.
  finaleGestionRenommerAnnuler();
  // Issue #526, point D.14 : un ajout/suppression de recette redessine
  // aussi les deux listes (nombre à côté de 📖 à jour) SANS fermer le
  // panneau « Recettes » resté ouvert — distingué d'une arrivée FRAÎCHE sur
  // l'écran (qui, elle, doit tout refermer, "rien ne doit rester ouvert
  // d'une finale à l'autre") via _finaleRecettesKeepOpenNext, posé juste
  // avant d'envoyer finale_recette_ajouter/finale_recette_supprimer —
  // jamais posé par finale_recettes_ouvrir lui-même (qui ne redessine pas
  // les listes, voir plus bas).
  if (_finaleRecettesKeepOpenNext) {
    _finaleRecettesKeepOpenNext = false;
  } else {
    finaleRecettesRetour();
  }
}

// ── « Enregistrer mes parties » (issue #528, partie B) ──────────────────────
// Case + champ « Dossier » de l'écran de choix. Réglages lus/écrits
// UNIQUEMENT dans config.json côté serveur (jamais localStorage) — l'écran
// ne fait qu'afficher ce que le serveur renvoie, jamais d'état optimiste
// qui pourrait diverger (voir socket.on("finale_enregistrer_etat")).

function _finaleEnregistrerRender(data) {
  const caseEl = document.getElementById("finale-enregistrer-case");
  const bloc = document.getElementById("finale-enregistrer-dossier-bloc");
  const champ = document.getElementById("finale-enregistrer-dossier");
  const erreurEl = document.getElementById("finale-enregistrer-erreur");
  if (!caseEl || !bloc || !champ || !erreurEl) return;
  caseEl.checked = !!data.enregistrer_parties;
  bloc.style.display = caseEl.checked ? "block" : "none";
  // Ne jamais écraser ce qu'Alain est en train de taper si le champ a le
  // focus (évite de lui reprendre la main pendant la frappe).
  if (document.activeElement !== champ) champ.value = data.enregistrer_dossier || "";
  // Issue #528, partie B, points 8 et 15 : deux messages distincts
  // peuvent apparaître au même endroit (à côté du champ « Dossier ») —
  // "erreur_code" (dossier refusé, réponse immédiate à finale_enregistrer_
  // toggle/dossier) a priorité sur "enregistrer_echec_ecriture" (message
  // fixe, persistant au niveau du PROCESSUS, qui ne survit lui qu'à un
  // retour sur l'écran de choix, voir _enregistrement_dernier_echec).
  if (data.erreur_code) {
    erreurEl.textContent = t("finales.enregistrer.erreur." + data.erreur_code);
    erreurEl.style.display = "block";
  } else if (data.enregistrer_echec_ecriture) {
    erreurEl.textContent = t("finales.enregistrer.echec_ecriture");
    erreurEl.style.display = "block";
  } else {
    erreurEl.style.display = "none";
    erreurEl.textContent = "";
  }
}

function finaleEnregistrerToggle() {
  const caseEl = document.getElementById("finale-enregistrer-case");
  if (!caseEl) return;
  sendAction({ type: "finale_enregistrer_toggle", value: caseEl.checked });
}

function finaleEnregistrerDossierChange() {
  const champ = document.getElementById("finale-enregistrer-dossier");
  if (!champ) return;
  sendAction({ type: "finale_enregistrer_dossier", value: champ.value });
}

socket.on("finale_enregistrer_etat", (data) => {
  if (!data) return;
  _finaleEnregistrerRender(data);
});

// Issue #528, partie B, point 15 : message bref une fois par partie en
// cas de succès ; avertissement UNE FOIS par session en cas d'échec
// d'écriture (le message fixe à côté du champ « Dossier », lui, reste
// affiché via finale_enregistrer_etat/erreur_code tant qu'Alain n'a pas
// revalidé le dossier).
socket.on("finale_enregistrement_ok", (data) => {
  afficherToast(t("finales.enregistrer.toast_ok", { fichier: (data && data.fichier) || "" }), "success");
});

socket.on("finale_enregistrement_echec", () => {
  afficherToast(t("finales.enregistrer.toast_echec"), "warning");
});

// ── Renommer/supprimer une position d'Alain (issue #518, partie B) ──────────

let _finaleGestionEditId = null;        // id de l'entrée en cours de renommage, ou null
let _finaleGestionPendingRenommer = null; // {id, nom, description} en attente de confirmation de doublon

function finaleGestionOuvrirRenommer(id, nom, description) {
  _finaleGestionEditId = id;
  const panel = document.getElementById("finale-gestion-renommer-panel");
  const champNom = document.getElementById("finale-gestion-renommer-nom");
  const champDesc = document.getElementById("finale-gestion-renommer-description");
  if (!panel || !champNom || !champDesc) return;
  champNom.value = nom || "";
  champDesc.value = description || "";
  panel.style.display = "block";
  panel.scrollIntoView({ block: "nearest" });
  champNom.focus();
}

function finaleGestionRenommerAnnuler() {
  _finaleGestionEditId = null;
  _finaleGestionPendingRenommer = null;
  const panel = document.getElementById("finale-gestion-renommer-panel");
  if (panel) panel.style.display = "none";
}

function finaleGestionRenommerConfirmer() {
  if (!_finaleGestionEditId) return;
  const nom = (document.getElementById("finale-gestion-renommer-nom").value || "").trim();
  const description = (document.getElementById("finale-gestion-renommer-description").value || "").trim();
  if (!nom) {
    afficherToast(t("finales.np.erreur.nom_requis"), "warning");
    return;
  }
  _finaleGestionPendingRenommer = { id: _finaleGestionEditId, nom, description };
  sendAction({ type: "finale_renommer", id: _finaleGestionEditId, nom, description });
}

// Avertissement « ce nom existe déjà » (point 5, même mécanique de
// confirmation que le doublon de position de l'écran « Nouvelle position »,
// voir socket.on("finale_np_doublon"), app_finale_np.js).
socket.on("finale_gestion_doublon", (data) => {
  if (!data || !_finaleGestionPendingRenommer || _finaleGestionPendingRenommer.id !== data.id) return;
  if (confirm(t("finales.gestion.confirm_doublon", { nom: data.nom }))) {
    sendAction({
      type: "finale_renommer", id: data.id, force: true,
      nom: data.nom_demande, description: data.description_demandee,
    });
  } else {
    _finaleGestionPendingRenommer = null;
  }
});

socket.on("finale_gestion_erreur", (data) => {
  afficherToast(t((data && data.message_key) || "toast.erreur_inattendue"), "warning");
});

// Suppression — confirmation avec le nom de la position, « Annuler » par
// défaut (point 6) : réutilise la fenêtre modale générique déjà partagée
// par tout AlChess (#modal-overlay, voir app.js::ouvrirModal/fermerModal),
// avec le focus posé explicitement sur « Annuler » pour qu'un simple
// Entrée n'efface jamais une position par accident.
function finaleGestionConfirmerSuppression(id, nom) {
  document.getElementById("modal-title").textContent = t("finales.gestion.confirm_suppr_titre");
  const sub = document.getElementById("modal-subtitle");
  if (sub) sub.textContent = nom;
  const btn = document.getElementById("modal-confirm");
  btn.textContent = t("finales.gestion.supprimer_btn");
  btn.className = "btn btn-warning";
  btn.onclick = () => { fermerModal(); sendAction({ type: "finale_supprimer", id: id }); };
  const std  = document.getElementById("modal-btns-standard");
  const coul = document.getElementById("modal-btns-couleur");
  if (std)  std.style.display  = "flex";
  if (coul) coul.style.display = "none";
  document.getElementById("modal-overlay").classList.add("open");
  const cancel = document.getElementById("modal-cancel");
  if (cancel) cancel.focus();
}

// Choisir une entrée lance directement la partie, sans bouton "Démarrer" —
// "Camps inversés" n'est plus transmis ici (issue #484) : le serveur le lit
// lui-même dans config.json au lancement (voir core/game_manager_modes/
// finales.py::launch_finale).
function finaleSelectEntry(id) {
  sendAction({ type: "start_finale", id: id });
}

// ── Panneau « Recettes » (issue #526, étape 6, 1/2) ──────────────────────────
// Remplace les deux listes dans #screen-finales tant qu'il est ouvert —
// jamais mémorisé côté serveur (voir finale_recettes_ouvrir) : un
// rechargement de page revient simplement aux listes (point A.2). Posé à
// _finaleRecettesKeepOpenNext = true juste avant d'envoyer
// finale_recette_ajouter/finale_recette_supprimer (voir finaleRenderListes
// ci-dessus), jamais par finale_recettes_ouvrir (qui ne redessine pas les
// listes).

let _finaleRecettesId            = null;   // id de la finale affichée dans le panneau, ou null (fermé)
let _finaleRecettesKeepOpenNext  = false;
let _finaleRecettesPendingSuppr  = null;    // {fichier, titre} en attente de confirmation
let _finaleRecettesAutresFinales = [];      // noms des autres finales partageant la même position (point C.11)

function finaleRecettesOuvrir(id) {
  sendAction({ type: "finale_recettes_ouvrir", id: id });
}

function finaleRecettesRetour() {
  // Issue #527, point 12 : quitter l'écran de saisie "Jouer les coups"
  // avec au moins un coup non enregistré demande confirmation — jamais
  // quand finaleRecettesRetour() est appelée en INTERNE par
  // finaleRenderListes (toujours APRÈS que _finaleRecetteJouerFermerEcran
  // a déjà remis ce drapeau à faux, voir finaleRecetteJouerEnregistrer/
  // socket.on("finale_recette_resultat") ci-dessous).
  if (_finaleRecetteJouerActive) {
    if (_finaleRecetteJouerHasMoves() && !confirm(t("finales.recettes.jouer.confirm_quitter"))) return;
    _finaleRecetteJouerFermerEcran();
  }
  _finaleRecettesId = null;
  _finaleRecettesPendingSuppr = null;
  const panel = document.getElementById("finale-recettes-panel");
  const listes = document.getElementById("finales-listes");
  if (panel) panel.style.display = "none";
  if (listes) listes.style.display = "block";
  // Issue #528, partie B, point 6 : case/champ « Enregistrer mes parties »
  // réapparaissent avec les deux listes (jamais pendant le panneau
  // « Recettes », voir socket.on("finale_recettes_etat") ci-dessous).
  const enrPanel = document.getElementById("finale-enregistrer-panel");
  if (enrPanel) enrPanel.style.display = "block";
  // Rien ne doit rester affiché d'une finale à l'autre (texte collé,
  // fichier choisi, message de résultat) — remis à zéro à chaque
  // fermeture, pas seulement à l'ouverture suivante.
  const fichier = document.getElementById("finale-recettes-file");
  const texte   = document.getElementById("finale-recettes-textarea");
  const resultat = document.getElementById("finale-recettes-resultat");
  if (fichier) fichier.value = "";
  if (texte) texte.value = "";
  if (resultat) { resultat.style.display = "none"; resultat.innerHTML = ""; }
}

function _finaleRecettesLigneRow(ligne) {
  const row = document.createElement("div");
  row.className = "finale-recette-row" + (ligne.valide ? "" : " finale-recette-invalide");
  row.style.cssText = "display:flex; align-items:center; gap:0.6rem; flex-wrap:wrap; "
    + "padding:0.5rem 0.75rem; margin-bottom:0.4rem; background:#16213e; "
    + "border:1px solid #0f3460; border-radius:6px;";

  const titre = document.createElement("span");
  titre.style.cssText = "font-weight:bold; color:#e0e0e0;";
  titre.textContent = ligne.titre || ligne.fichier || "";
  row.appendChild(titre);

  if (ligne.valide) {
    // Issue #527, défaut A.5 : "nb_coups" (coups COMPLETS, déjà corrigé
    // côté serveur pour une ligne qui commence par les Noirs), jamais
    // "nb_demi_coups" affiché tel quel comme s'il s'agissait de coups
    // complets. "apercu" arrive déjà numéroté façon PGN ("1... d5",
    // "2. exd6") — simple jointure, jamais de numérotation ici.
    const n = ligne.nb_coups || 0;
    const infos = document.createElement("span");
    infos.style.cssText = "color:#8aa0b0; font-size:0.8rem;";
    infos.textContent = n === 1 ? t("common.n_coup", { n }) : t("common.n_coups", { n });
    row.appendChild(infos);

    if (ligne.apercu && ligne.apercu.length) {
      const apercu = document.createElement("span");
      apercu.style.cssText = "color:#aaa; font-size:0.8rem; font-family:monospace;";
      apercu.textContent = ligne.apercu.join(" ") + (ligne.apercu_tronque ? " …" : "");
      row.appendChild(apercu);
    }
  } else {
    const warn = document.createElement("span");
    warn.style.cssText = "color:#e9a560; font-size:0.8rem; font-style:italic;";
    warn.textContent = t(ligne.raison_invalide_key || "finales.recettes.ligne_invalide");
    row.appendChild(warn);
  }

  const spacer = document.createElement("span");
  spacer.style.cssText = "flex:1 1 auto;";
  row.appendChild(spacer);

  const btnDel = document.createElement("button");
  btnDel.className = "btn btn-warning";
  btnDel.style.cssText = "flex:0 0 auto; width:auto; padding:0.2rem 0.5rem;";
  btnDel.textContent = "🗑";
  btnDel.title = t("finales.gestion.supprimer");
  btnDel.setAttribute("data-i18n-title", "finales.gestion.supprimer");
  btnDel.onclick = () => finaleRecetteConfirmerSuppression(ligne.fichier, ligne.titre || ligne.fichier || "");
  row.appendChild(btnDel);

  return row;
}

function _finaleRecettesRenderListe(data) {
  const titreEl = document.getElementById("finale-recettes-titre");
  if (titreEl) titreEl.textContent = t("finales.recettes.titre", { nom: data.nom || "" });

  const liste = document.getElementById("finale-recettes-liste");
  if (!liste) return;
  liste.innerHTML = "";
  if (!data.recettes || !data.recettes.length) {
    const vide = document.createElement("p");
    vide.className = "finale-aide-desc";
    vide.textContent = t("finales.recettes.vide");
    liste.appendChild(vide);
    return;
  }
  data.recettes.forEach(ligne => liste.appendChild(_finaleRecettesLigneRow(ligne)));
}

socket.on("finale_recettes_etat", (data) => {
  if (!data) return;
  _finaleRecettesId = data.id;
  _finaleRecettesLastData = data;  // issue #527, point 7 : fen/camp_alain pour "Jouer les coups"
  _finaleRecettesAutresFinales = data.autres_finales || [];
  const panel = document.getElementById("finale-recettes-panel");
  const listes = document.getElementById("finales-listes");
  if (panel) panel.style.display = "block";
  if (listes) listes.style.display = "none";
  // Issue #528, partie B, point 6 : masqué tant que le panneau
  // « Recettes » est ouvert.
  const enrPanel = document.getElementById("finale-enregistrer-panel");
  if (enrPanel) enrPanel.style.display = "none";
  finaleGestionRenommerAnnuler();
  _finaleRecettesRenderListe(data);
});

// Issue #527, défaut A.2 : une erreur d'ajout/suppression (ou un ajout qui
// n'accepte aucune partie, voir finale_recette_resultat ci-dessous) n'est
// JAMAIS suivie d'un évènement "app_state" côté serveur — sans ce reset
// explicite, _finaleRecettesKeepOpenNext restait bloqué à true jusqu'au
// prochain succès, et la PROCHAINE arrivée sur l'écran (retour au menu puis
// retour aux Finales) retrouvait alors à tort l'ancien panneau au lieu des
// listes (finaleRenderListes avale ce flag sans jamais rouvrir le panneau).
socket.on("finale_recette_erreur", (data) => {
  _finaleRecettesKeepOpenNext = false;
  afficherToast(t((data && data.message_key) || "toast.erreur_inattendue"), "warning");
});

// Fichier choisi (issue #526, point B.5 — même principe que l'écran
// « Nouvelle position », finaleNpImportFileSelected) : lu CÔTÉ NAVIGATEUR,
// jamais un chemin transmis au serveur.
function finaleRecetteFileSelected(evt) {
  const file = evt.target.files && evt.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    const textarea = document.getElementById("finale-recettes-textarea");
    if (textarea) textarea.value = reader.result || "";
  };
  reader.readAsText(file);
}

function finaleRecetteAjouter() {
  if (!_finaleRecettesId) return;
  const textarea = document.getElementById("finale-recettes-textarea");
  const texte = (textarea && textarea.value) || "";
  if (!texte.trim()) {
    afficherToast(t("finales.np.erreur.pgn_aucune_partie"), "warning");
    return;
  }
  _finaleRecettesKeepOpenNext = true;
  sendAction({ type: "finale_recette_ajouter", id: _finaleRecettesId, texte: texte });
}

// Résultat affiché dans un message FIXE du panneau (point B.8, jamais un
// toast) : nombre de recettes ajoutées, puis chaque partie refusée avec son
// titre et sa raison traduite — défile en interne sans pousser le reste
// hors de l'écran (.finale-recettes-resultat, main.css, défaut A.1). Le
// texte collé n'est vidé QUE si au moins une recette a été ajoutée ET
// qu'aucune partie n'a été refusée (défaut A.3) — gardé dans tous les
// autres cas, y compris quand rien n'a été trouvé du tout dans le texte.
socket.on("finale_recette_resultat", (data) => {
  if (!data) return;
  const n = (data.ajoutees || []).length;
  const refusees = data.refusees || [];

  // Issue #527, point B.10 : "Enregistrer" de l'écran de saisie passe par
  // CE MÊME évènement (voir finaleRecetteJouerEnregistrer) — succès :
  // retour au panneau normal (la liste à jour + CE message, ci-dessous,
  // via le code partagé qui suit) ; refus : message FIXE dédié dans
  // l'écran de saisie lui-même, coups ET nom gardés en place (jamais
  // touchés ici).
  if (_finaleRecetteJouerActive) {
    if (n > 0) {
      _finaleRecetteJouerFermerEcran();
    } else {
      // Défaut #528 A.1 : un refus (ex. doublon) depuis "Jouer les coups"
      // n'est JAMAIS suivi de finaleRenderListes (l'écran de saisie reste
      // affiché, aucun ajout réel) — sans ce reset, _finaleRecettesKeepOpenNext
      // restait à true, et la PROCHAINE arrivée fraîche sur l'écran des
      // Finales (après "Annuler" ici, "Retour au menu", "Finales") retrouvait
      // à tort le panneau "Recettes" au lieu des deux listes.
      _finaleRecettesKeepOpenNext = false;
      const zoneJouer = document.getElementById("finale-recette-jouer-erreur");
      if (zoneJouer) {
        const raisonKey = refusees.length ? refusees[0].raison_key : null;
        zoneJouer.textContent = raisonKey
          ? t("finales.recettes.jouer.erreur", { raison: t("finales.recettes.refus." + raisonKey) })
          : t("finales.recettes.jouer.erreur_generique");
        zoneJouer.style.display = "block";
      }
      return;
    }
  }

  // Défaut A.2 : le serveur n'envoie "app_state" qu'après un AJOUT réussi
  // (data.ajoutees non vide) — sinon ce flag resterait bloqué à true et
  // ferait réapparaître à tort ce panneau périmé à la prochaine arrivée
  // fraîche sur l'écran.
  if (n === 0) _finaleRecettesKeepOpenNext = false;

  const zone = document.getElementById("finale-recettes-resultat");
  if (!zone) return;
  const lignes = [];
  if (n === 0 && refusees.length === 0) {
    // Défaut A.3 : texte qui n'est pas du PGN (ou ne contenant aucune
    // partie) — message dédié, jamais confondu avec "0 recette ajoutée".
    lignes.push(esc(t("finales.recettes.aucune_partie")));
  } else {
    lignes.push(esc(n === 1 ? t("finales.recettes.n_ajoutee", { n }) : t("finales.recettes.n_ajoutees", { n })));
  }
  if (data.tronque) lignes.push(esc(t("finales.np.erreur.pgn_tronque")));
  refusees.forEach(r => {
    lignes.push(
      esc(t("finales.recettes.refus.ligne", {
        titre: r.titre || "", raison: t("finales.recettes.refus." + r.raison_key),
      })),
    );
  });
  zone.innerHTML = lignes.join("<br>");
  zone.style.display = "block";

  const textarea = document.getElementById("finale-recettes-textarea");
  const fichier = document.getElementById("finale-recettes-file");
  if (textarea && n > 0 && refusees.length === 0) {
    textarea.value = "";
    if (fichier) fichier.value = "";
  }
});

// Suppression — même fenêtre de confirmation que pour une position (#518),
// « Annuler » par défaut (point C.11) ; si une autre finale de la
// bibliothèque partage la même position, la confirmation le signale en une
// phrase (elle perd aussi cette recette, association par position).
function finaleRecetteConfirmerSuppression(fichier, titre) {
  _finaleRecettesPendingSuppr = { fichier, titre };
  document.getElementById("modal-title").textContent = t("finales.recettes.confirm_suppr_titre");
  const sub = document.getElementById("modal-subtitle");
  if (sub) {
    let texte = titre;
    if (_finaleRecettesAutresFinales && _finaleRecettesAutresFinales.length) {
      texte += "\n" + t("finales.recettes.confirm_suppr_partagee", {
        noms: _finaleRecettesAutresFinales.join(", "),
      });
    }
    sub.textContent = texte;
  }
  const btn = document.getElementById("modal-confirm");
  btn.textContent = t("finales.gestion.supprimer_btn");
  btn.className = "btn btn-warning";
  btn.onclick = () => {
    fermerModal();
    if (!_finaleRecettesPendingSuppr || !_finaleRecettesId) return;
    _finaleRecettesKeepOpenNext = true;
    sendAction({
      type: "finale_recette_supprimer", id: _finaleRecettesId,
      fichier: _finaleRecettesPendingSuppr.fichier,
    });
    _finaleRecettesPendingSuppr = null;
  };
  const std  = document.getElementById("modal-btns-standard");
  const coul = document.getElementById("modal-btns-couleur");
  if (std)  std.style.display  = "flex";
  if (coul) coul.style.display = "none";
  document.getElementById("modal-overlay").classList.add("open");
  const cancel = document.getElementById("modal-cancel");
  if (cancel) cancel.focus();
}

// Dernier payload "finale_recettes_etat" reçu — alimente l'ouverture de
// l'écran de saisie ci-dessous (fen/camp_alain de la finale affichée),
// sans aucun aller-retour serveur supplémentaire (issue #527, point 7).
let _finaleRecettesLastData = null;

// ── Panneau « Recettes » : créer une recette en jouant les coups (issue
// #527, partie B) ───────────────────────────────────────────────────────────
// Remplace #finale-recettes-liste ET .finale-np-import-panel tant qu'ouvert
// (jamais les deux en même temps) — le reste du panneau « Recettes »
// (titre, ← Retour) ne change pas. Réutilise l'échiquier virtuel partagé
// (_VIRT_BOARDS.recette, app.js) SANS recopier sa logique de clic (point
// 14) : le coup choisi revient ici via finaleRecetteJouerHandleMove plutôt
// que d'être envoyé au serveur. _chessInstance (position partagée de tous
// les échiquiers virtuels) est repris TEL QUEL pendant cette saisie — sans
// risque de résidu d'une finale/partie/exercice à l'autre : chaque retour
// sur un échiquier "normal" le resynchronise de toute façon depuis le FEN
// du serveur (_virtSyncChess, app.js), jamais depuis cet état local.

let _finaleRecetteJouerActive    = false;  // écran de saisie affiché ?
let _finaleRecetteJouerFlipped   = false;  // orientation (camp d'Alain en bas)
let _finaleRecetteJouerCampAlain = "blancs";
let _finaleRecetteJouerCampDepart     = "blancs"; // camp au trait sur la position de départ
let _finaleRecetteJouerFullmoveDepart = 1;

function _finaleRecetteJouerHasMoves() {
  return !!(_chessInstance && _chessInstance.history().length > 0);
}

// Point 12 : confirmation seulement s'il y a au moins un coup non
// enregistré — exécute `onConfirme` immédiatement sinon.
function _finaleRecetteJouerGuardQuitter(onConfirme) {
  if (_finaleRecetteJouerHasMoves() && !confirm(t("finales.recettes.jouer.confirm_quitter"))) return;
  onConfirme();
}

function finaleRecetteJouerOuvrir() {
  const data = _finaleRecettesLastData;
  if (!data || !data.fen) return;
  _finaleRecetteJouerActive        = true;
  _finaleRecetteJouerCampAlain     = data.camp_alain === "noirs" ? "noirs" : "blancs";
  _finaleRecetteJouerFlipped       = orientationIsFlipped(_finaleRecetteJouerCampAlain === "noirs" ? "black" : "white");
  const champsFen = data.fen.split(" ");
  _finaleRecetteJouerCampDepart     = champsFen[1] === "b" ? "noirs" : "blancs";
  _finaleRecetteJouerFullmoveDepart = parseInt(champsFen[5], 10) || 1;

  _chessInstance = new Chess();
  _chessInstance.load(data.fen);

  document.getElementById("finale-recettes-liste").style.display      = "none";
  document.getElementById("finale-recettes-import-panel").style.display = "none";
  const panel = document.getElementById("finale-recette-jouer-panel");
  if (panel) panel.style.display = "block";
  const nomInput = document.getElementById("finale-recette-jouer-nom");
  if (nomInput) nomInput.value = "";
  const erreur = document.getElementById("finale-recette-jouer-erreur");
  if (erreur) { erreur.style.display = "none"; erreur.textContent = ""; }

  _finaleRecetteJouerBoardBuilt = null;
  _finaleRecetteJouerBuildBoard();
  _finaleRecetteJouerRender();
  _virtActivateVirtBoard("recette");
}

// Referme l'écran de saisie SANS passer par le serveur, en remontrant la
// liste/le panneau d'ajout — utilisé par "Annuler" (après confirmation
// éventuelle) et par le retour automatique après un enregistrement réussi
// (voir socket.on("finale_recette_resultat") plus bas).
function _finaleRecetteJouerFermerEcran() {
  _finaleRecetteJouerActive = false;
  const cfg = _VIRT_BOARDS.recette;
  const board = document.getElementById(cfg.containerId);
  if (board) board.removeEventListener("click", cfg.handler);
  _virtClearBoardHighlights(cfg.containerId);
  _virtSelected   = null;
  _virtLegalDests = [];
  const panel = document.getElementById("finale-recette-jouer-panel");
  if (panel) panel.style.display = "none";
  document.getElementById("finale-recettes-liste").style.display      = "block";
  document.getElementById("finale-recettes-import-panel").style.display = "";
}

function finaleRecetteJouerAnnuler() {
  _finaleRecetteJouerGuardQuitter(_finaleRecetteJouerFermerEcran);
}

let _finaleRecetteJouerBoardBuilt = null;

function _finaleRecetteJouerBuildBoard() {
  const board = document.getElementById("finale-recette-board");
  if (!board) return;
  if (board.children.length && _finaleRecetteJouerBoardBuilt === _finaleRecetteJouerFlipped) return;
  _finaleRecetteJouerBoardBuilt = _finaleRecetteJouerFlipped;
  board.innerHTML = "";
  const rankOrder = _finaleRecetteJouerFlipped ? [0,1,2,3,4,5,6,7] : [7,6,5,4,3,2,1,0];
  const fileOrder = _finaleRecetteJouerFlipped ? [7,6,5,4,3,2,1,0] : [0,1,2,3,4,5,6,7];
  for (const rank of rankOrder) {
    for (const file of fileOrder) {
      const sq = document.createElement("div");
      sq.className = `square ${(rank + file) % 2 === 1 ? "light" : "dark"}`;
      sq.id = `finale-recette-sq-${file}-${rank}`;
      board.appendChild(sq);
    }
  }
  // Défaut #528 A.4 : lettres a-h/chiffres 1-8, orientées comme le reste de
  // l'échiquier (_setCoordLabels partagée, app.js).
  _setCoordLabels(
    document.getElementById("finale-recette-coord-rank"),
    document.getElementById("finale-recette-coord-file"),
    _finaleRecetteJouerFlipped,
  );
}

function _finaleRecetteJouerRenderBoard() {
  _finaleRecetteJouerBuildBoard();
  const grid = fenToBoard(_chessInstance.fen());
  for (let rank = 7; rank >= 0; rank--) {
    for (let file = 0; file < 8; file++) {
      const id = `${file}-${rank}`;
      const sq = document.getElementById(`finale-recette-sq-${id}`);
      if (!sq) continue;
      const piece = grid[id];
      sq.innerHTML = piece ? (PIECES[piece] || esc(piece)) : "";
      sq.className = `square ${(rank + file) % 2 === 1 ? "light" : "dark"}`;
    }
  }
}

function _finaleRecetteJouerMarkDernierCoup() {
  document.querySelectorAll("#finale-recette-board .finale-dernier-coup").forEach(
    sq => sq.classList.remove("finale-dernier-coup"),
  );
  const hist = _chessInstance.history({ verbose: true });
  if (!hist.length) return;
  const dernier = hist[hist.length - 1];
  [dernier.from, dernier.to].forEach(alg => {
    const sq = document.getElementById(`finale-recette-sq-${_algToCoord(alg)}`);
    if (sq) sq.classList.add("finale-dernier-coup");
  });
}

// Point 8 : le trait est indiqué — point 11 : aucun verdict, jamais de
// mention de mat/pat ici (une absence de coup jouable suffit à elle seule).
function _finaleRecetteJouerUpdateTrait() {
  const el = document.getElementById("finale-recette-jouer-trait");
  if (!el) return;
  const camp = _chessInstance.turn() === "w" ? t("config.color.blancs") : t("config.color.noirs");
  el.textContent = t("finales.recettes.jouer.trait", { camp });
}

function _finaleRecetteJouerUpdateButtons() {
  const actif = _finaleRecetteJouerHasMoves();
  ["finale-recette-jouer-back", "finale-recette-jouer-restart", "finale-recette-jouer-save"].forEach(id => {
    const btn = document.getElementById(id);
    if (btn) btn.disabled = !actif;
  });
}

function _finaleRecetteJouerRender() {
  _finaleRecetteJouerRenderBoard();
  _finaleRecetteJouerMarkDernierCoup();
  _finaleRecetteJouerUpdateTrait();
  _finaleRecetteJouerUpdateButtons();
  finaleRenderMoves(
    "finale-recette-jouer-moves", _chessInstance.history(), _finaleRecetteJouerCampDepart,
    _finaleRecetteJouerFullmoveDepart, [],
  );
}

// Appelée par _VIRT_BOARDS.recette.onMove (app.js) — un coup cliqué comme
// sur les autres échiquiers (cases possibles, promotion, prise en passant,
// roque gérés en amont par la fabrique commune), jamais envoyé au serveur.
function finaleRecetteJouerHandleMove(uci) {
  if (!_chessInstance) return;
  const from = uci.slice(0, 2);
  const to   = uci.slice(2, 4);
  const promotion = uci.length > 4 ? uci.slice(4) : undefined;
  const resultat = _chessInstance.move({ from, to, promotion });
  if (!resultat) return;
  const erreur = document.getElementById("finale-recette-jouer-erreur");
  if (erreur) { erreur.style.display = "none"; erreur.textContent = ""; }
  _finaleRecetteJouerRender();
}

function finaleRecetteJouerReculer() {
  if (!_finaleRecetteJouerHasMoves()) return;
  _chessInstance.undo();
  const erreur = document.getElementById("finale-recette-jouer-erreur");
  if (erreur) { erreur.style.display = "none"; erreur.textContent = ""; }
  _finaleRecetteJouerRender();
}

// Point 12 : "Recommencer" n'est PAS une sortie de l'écran de saisie
// (contrairement à "Annuler"/"Retour"/"Nouvelle position"/"Retour au
// menu") — jamais de confirmation ici, même avec des coups déjà joués.
function finaleRecetteJouerRecommencer() {
  if (!_finaleRecetteJouerHasMoves()) return;
  _chessInstance = new Chess();
  _chessInstance.load(_finaleRecettesLastData.fen);
  const erreur = document.getElementById("finale-recette-jouer-erreur");
  if (erreur) { erreur.style.display = "none"; erreur.textContent = ""; }
  _finaleRecetteJouerRender();
}

// « Enregistrer » (point 10) : MÊME chemin que le texte collé — construit
// un PGN d'une seule partie (chess.js) et envoie la MÊME action
// "finale_recette_ajouter" que finaleRecetteAjouter ci-dessus (même
// contrôle serveur, même règle de doublon, mêmes titres). _finaleRecettesKeepOpenNext
// = true comme pour le texte collé, pour que le panneau reste ouvert sur
// la liste à jour en cas de succès (voir socket.on("finale_recette_resultat")).
function finaleRecetteJouerEnregistrer() {
  if (!_finaleRecettesId || !_finaleRecetteJouerHasMoves()) return;
  const nomInput = document.getElementById("finale-recette-jouer-nom");
  const nom = (nomInput && nomInput.value.trim()) || "";
  _chessInstance.header("Result", "*");
  // Défaut #528 A.2 : TOUJOURS fixer l'en-tête Event, même vide — un refus
  // précédent (nom non vidé par chess.js lui-même, _chessInstance conservé
  // d'un essai à l'autre) laissait sinon l'ANCIEN nom en place une fois le
  // champ vidé, au lieu de laisser le serveur choisir « Ligne N ».
  _chessInstance.header("Event", nom);
  const texte = _chessInstance.pgn();
  _finaleRecettesKeepOpenNext = true;
  sendAction({ type: "finale_recette_ajouter", id: _finaleRecettesId, texte: texte });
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

// Issue #522 : orientation RÉELLEMENT affichée — le camp d'Alain
// (_finaleCampAlain, lu depuis "finale_etat") combiné au retournement
// manuel (_finaleManualFlip, "mon camp est en haut") — jamais l'inverse :
// si le camp d'Alain change (ex. "Camps inversés"), un retournement déjà
// actif continue de signifier "mon camp en haut" sur le NOUVEAU camp.
function _finaleComputeBoardFlipped() {
  const natural = orientationIsFlipped(_finaleCampAlain === "b" ? "black" : "white");
  return _finaleManualFlip ? !natural : natural;
}

// Noms "Vous"/"Ordinateur" + petit pion de la couleur du camp de chacun —
// suivent le retournement (_finaleManualFlip, "mon camp en haut") ET le
// camp d'Alain (corrige le pion figé noir en haut/blanc en bas, faux dès
// qu'Alain jouait les Noirs, même sans aucun retournement). Appelée par
// socket.on("finale_etat") ET par finaleFlipBoard ci-dessous.
function _finaleRenderPlayerLabels() {
  const alainEnHaut = _finaleManualFlip;
  const alainPawn = _finaleCampAlain === "b" ? "♟" : "♙";
  const ordiPawn  = _finaleCampAlain === "b" ? "♙" : "♟";
  const top        = document.getElementById("finale-player-top");
  const bottom     = document.getElementById("finale-player-bottom");
  const topPawn    = document.getElementById("finale-player-top-pawn");
  const bottomPawn = document.getElementById("finale-player-bottom-pawn");
  if (top)       top.textContent    = t(alainEnHaut ? "finales.label.vous" : "finales.label.ordinateur");
  if (bottom)    bottom.textContent = t(alainEnHaut ? "finales.label.ordinateur" : "finales.label.vous");
  if (topPawn)    topPawn.textContent    = alainEnHaut ? alainPawn : ordiPawn;
  if (bottomPawn) bottomPawn.textContent = alainEnHaut ? ordiPawn  : alainPawn;
  const flipBtn = document.getElementById("finale-btn-flip");
  if (flipBtn) flipBtn.title = t(_finaleBoardFlipped ? "game.flip_blancs" : "game.flip_noirs");
}

// Bouton « ⇅ » (issue #522) : retournement d'AFFICHAGE seul — jamais de
// coup, jamais d'envoi au serveur, le camp d'Alain/le trait/la partie/
// "Camps inversés" ne changent pas. Une pièce sélectionnée au moment du
// clic est annulée proprement (sans marque ni sélection fantôme) plutôt
// que risquée sur la case désormais visuellement différente. Les cases
// portent toujours la même coordonnée ABSOLUE (file-rank, jamais la
// position visuelle) : même principe que laboFlipBoard (app_labo.js) —
// capture des marques déjà posées avant reconstruction du plateau (par
// coordonnée), restaurées après, pour que hachures/dernier coup/indice/
// coup fautif restent sur leurs cases (point 3) — l'indice n'étant jamais
// mémorisé ailleurs, le perdre ici serait définitif (ne peut pas être
// redemandé).
function finaleFlipBoard() {
  _virtClearBoardHighlights("finale-board");
  _virtSelected   = null;
  _virtLegalDests = [];

  const snapshot = {};
  for (let rank = 0; rank <= 7; rank++) {
    for (let file = 0; file <= 7; file++) {
      const id = `${file}-${rank}`;
      const sq = document.getElementById(`finale-sq-${id}`);
      if (sq) {
        snapshot[id] = {
          html: sq.innerHTML,
          hachure:     sq.classList.contains("finale-hachure"),
          indice:      sq.classList.contains("finale-indice"),
          coupDu:      sq.classList.contains("finale-coup-du"),
          dernierCoup: sq.classList.contains("finale-dernier-coup"),
        };
      }
    }
  }

  _finaleManualFlip   = !_finaleManualFlip;
  _finaleBoardFlipped = _finaleComputeBoardFlipped();
  _finaleBoardBuilt   = null; // force la reconstruction (nouvel ordre des cases)
  finaleBuildBoard();

  for (const id in snapshot) {
    const sq = document.getElementById(`finale-sq-${id}`);
    if (!sq) continue;
    const s = snapshot[id];
    sq.innerHTML = s.html;
    if (s.hachure)     sq.classList.add("finale-hachure");
    if (s.indice)      sq.classList.add("finale-indice");
    if (s.coupDu)      sq.classList.add("finale-coup-du");
    if (s.dernierCoup) sq.classList.add("finale-dernier-coup");
  }

  _finaleRenderPlayerLabels();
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

// Dernier coup joué (issue #512, point 8) : case de départ ET d'arrivée,
// Alain OU l'ordinateur — `uciMove` vient de data.dernier_coup_uci
// (PartieFinale/SessionDemo/SessionRepetition.etat(), toujours recalculé
// depuis l'historique réel du plateau côté serveur, donc déjà à jour après
// « Reprendre mon coup » et après un rechargement de page, point 9 compris
// pour le premier coup forcé d'une position tirée).
function finaleMarkDernierCoup(uciMove) {
  document.querySelectorAll('#finale-board .finale-dernier-coup').forEach(sq => sq.classList.remove("finale-dernier-coup"));
  if (!uciMove) return;
  const from = uciMove.slice(0, 2);
  const to   = uciMove.slice(2, 4);
  [from, to].forEach(alg => {
    const sq = document.getElementById(`finale-sq-${_algToCoord(alg)}`);
    if (sq) sq.classList.add("finale-dernier-coup");
  });
}

// Indicateur "l'ordinateur réfléchit" (#482/#487) : place réservée dans le
// panneau (main.css, min-height) — visibility plutôt que display, pour que
// son apparition/disparition À CHAQUE coup ne déplace jamais les boutons
// dessous.
// Issue #525, point 5 : une SEULE case partagée (jamais 3 blocs "visibility:
// hidden; min-height" empilés, qui réservaient chacun leur ligne même
// inactifs — vide constaté au-dessus de "Partie terminée", 3 lignes
// réservées en pure perte) — priorité réflexion > tirage "Position au
// hasard" > tirage d'une position tirée (jamais affichés ensemble en
// pratique : les boutons qui lancent les 2 derniers sont désactivés pendant
// la réflexion, voir finaleRenderEtape) ; texte ET visibilité posés ici,
// jamais par les 3 anciens points d'écriture séparément.
function _finaleRenderEtatIndicator() {
  const indicator = document.getElementById("finale-reflexion-indicator");
  if (!indicator) return;
  let cle = null;
  if (_finaleEnReflexion) cle = "finales.ordinateur_reflechit";
  else if (_finaleHasardEnCoursAff) cle = "finales.hasard.tirage_en_cours";
  else if (_finaleTirageEnCoursAff) cle = "finales.tirage.en_cours";
  if (cle) {
    indicator.textContent = t(cle);
    indicator.style.visibility = "visible";
    // Issue #525, point 5 : "display" en plus de "visibility" — seul
    // "visibility:hidden" (hérité de .finale-reflexion, qui réserve sa
    // ligne via min-height, voir main.css) laissait un vide constant
    // au-dessus du message réellement affiché (ex. "Partie terminée")
    // quand cette case était inactive ; "display:none" la retire
    // entièrement du flux SANS jamais déplacer ce qui suit #finale-messages
    // (sa hauteur FIXE, #498/#501, protège déjà "Reprendre mon coup"/les
    // aides de tout mouvement, indépendamment du contenu interne).
    indicator.style.display = "block";
  } else {
    indicator.style.visibility = "hidden";
    indicator.style.display = "none";
  }
}

function finaleMarkReflexion(enReflexion) {
  _finaleEnReflexion = !!enReflexion;
  _finaleRenderEtatIndicator();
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
  _finaleHasardEnCoursAff = false;
  _finaleTirageEnCoursAff = false;
  _finaleRenderEtatIndicator();
  _finaleEtape = null;
  // Issue #522, point 4 : le retournement manuel ne survit ni à une autre
  // finale choisie, ni à un rechargement de page — les deux déclenchent cet
  // appel (voir docstring ci-dessus), jamais "finale_etat" seul.
  _finaleManualFlip = false;
  const navWrap = document.getElementById("finale-demo-nav");
  if (navWrap) navWrap.style.display = "none";
  const ligneMenu = document.getElementById("finale-ligne-menu");
  if (ligneMenu) ligneMenu.style.display = "none";
  const commentaireEl = document.getElementById("finale-demo-commentaire");
  if (commentaireEl) { commentaireEl.style.display = "none"; commentaireEl.textContent = ""; }
  ["finale-etape-demonstration", "finale-etape-repetition-guidee", "finale-etape-repetition-sans-filet", "finale-etape-partie-libre"]
    .forEach(id => { const r = document.getElementById(id); if (r) r.checked = false; });
  const resumePanel = document.getElementById("finale-repetition-resume-panel");
  if (resumePanel) resumePanel.style.display = "none";
  const statsEl = document.getElementById("finale-repetition-stats");
  if (statsEl) { statsEl.style.display = "none"; statsEl.textContent = ""; }
  const voirCoupBtn = document.getElementById("finale-repetition-voir-coup-btn");
  if (voirCoupBtn) voirCoupBtn.style.display = "none";
  const titre = document.getElementById("finale-playing-titre");
  // "Position posée"/"Position importée" (issue #505, lancement depuis
  // #screen-finale-np) : le serveur transmet une clé i18n (data.nom_key)
  // plutôt qu'un texte en dur, jamais traduit pour une finale de la
  // bibliothèque (data.nom, texte libre d'Alain, inchangé).
  _finaleTitreBase = data.nom_key ? t(data.nom_key) : (data.nom || "");
  _finaleNomOrigine = _finaleTitreBase;
  // Issue #518, partie A, point 1 : « Montrer le résultat »/« Signaler mes
  // erreurs » — jamais pour une finale de la BIBLIOTHÈQUE
  // (_finaleAidesResultatDispo, figé pour toute la session, voir
  // core/game_manager_modes/finales.py::_demarrer_session_finale). Le
  // verdict de départ (_finaleResultatDepart) arrive PLUS TARD (calcul en
  // arrière-plan, "finale_resultat_depart") — jamais ici, pour ne jamais
  // montrer le résultat un instant avant de le cacher.
  if (typeof data.montrer_resultat_pref === "boolean") _finaleMontrerResultat = data.montrer_resultat_pref;
  if (typeof data.signaler_erreurs_pref === "boolean") _finaleSignalerErreurs = data.signaler_erreurs_pref;
  _finaleAidesResultatDispo = !!data.aides_resultat_dispo;
  _finaleResultatDepart = null;
  // Issue #558 : même principe — le verdict ACTUEL arrive lui aussi plus
  // tard (calcul en arrière-plan après le premier "finale_etat"/coup
  // d'ouverture de l'adversaire), jamais ici. "display" posé UNE SEULE
  // FOIS pour toute la session (jamais pour une finale de la
  // BIBLIOTHÈQUE) — main.css réserve la ligne (min-height) tant qu'elle
  // est affichée, pour qu'aucun changement ultérieur ne déplace ce qui suit.
  _finaleResultatActuel = null;
  _finaleAidesLibres = false;
  const resultatActuelEl = document.getElementById("finale-resultat-actuel");
  if (resultatActuelEl) {
    resultatActuelEl.style.display = _finaleAidesResultatDispo ? "block" : "none";
    resultatActuelEl.style.visibility = "hidden";
    resultatActuelEl.textContent = "";
  }
  const aideResultatEl = document.getElementById("finale-aide-montrer-resultat");
  if (aideResultatEl) aideResultatEl.style.display = _finaleAidesResultatDispo ? "" : "none";
  const aideErreursEl = document.getElementById("finale-aide-signaler-erreurs");
  if (aideErreursEl) aideErreursEl.style.display = _finaleAidesResultatDispo ? "" : "none";
  const chkResultat = document.getElementById("finale-playing-montrer-resultat");
  if (chkResultat) chkResultat.checked = _finaleMontrerResultat;
  const chkErreurs = document.getElementById("finale-playing-signaler-erreurs");
  if (chkErreurs) chkErreurs.checked = _finaleSignalerErreurs;
  const erreurBanner = document.getElementById("finale-erreur-signalee");
  if (erreurBanner) { erreurBanner.style.display = "none"; erreurBanner.textContent = ""; }
  // Issue #508, point 14 : le titre d'une position tirée annonce aussi
  // l'objectif — repris du verdict du TIRAGE lui-même (data.tirage_resultat,
  // "gagnant"/"nulle" dans les deux méthodes). Issue #513, point 7 : ce
  // verdict n'est PLUS figé ici — _finaleTirageTitre() (appelée aussi par
  // socket.on("finale_etat") ci-dessous) le recalcule à chaque état reçu,
  // pour suivre la position RÉELLEMENT affichée après « Autre position »
  // (qui peut changer gagnant<->nulle) et après un rechargement de page.
  _finaleOrigine = data.origine || null;
  _finaleTirageMethode = data.tirage_methode || null;
  _finaleRebuildTitre(data.tirage_resultat);
  if (titre) titre.textContent = _finaleNomOrigine;
  // Issue #507 : figés pour toute la session (jamais transmis par
  // "finale_etat", voir core/game_manager_modes/finales.py::
  // _demarrer_session_finale) — points 1/9.
  _finaleCampsInversesDispo = data.camps_inverses_dispo !== false;
  _finaleHasardDispo = !!data.hasard_dispo;
  _finaleHasardRaison = data.hasard_raison || null;
  // Issue #508, point 12 : l'adversaire joue toujours le meilleur coup des
  // tables pour une position tirée avec les tables — « Défenses variées »
  // grisée (réglage lui-même inchangé, voir chkAdvVarie ci-dessous).
  _finaleAdversaireVarieDispo = data.adversaire_varie_dispo !== false;
  const finPanel = document.getElementById("finale-fin-panel");
  if (finPanel) finPanel.style.display = "none";
  const banner = document.getElementById("finale-cinquante-banner");
  if (banner) { banner.style.display = "none"; banner.innerHTML = ""; }
  const movesList = document.getElementById("finale-moves-list");
  if (movesList) movesList.innerHTML = "";
  finaleMarkReflexion(false);
  finaleMarkIndice(null);
  finaleMarkCoupDu(null);
  finaleMarkDernierCoup(null);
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
// (point 6, étendue par #500 point 5 aux deux répétitions) est ENTIÈREMENT
// côté client : le serveur exécute toujours la demande telle quelle, sans
// second aller-retour (voir core/game_manager_modes/
// finales.py::_handle_finale_action). Ne concerne jamais la démonstration
// (ses coups ne sont jamais "joués par Alain") ni un coup qui ne serait que
// l'ouverture automatique de l'adversaire en répétition — seulement un coup
// RÉELLEMENT joué par Alain, en partie libre OU dans l'une des deux
// répétitions, tant que la partie/ligne n'est pas terminée.
//
// Issue #500, correctif A2 : `camps_inverses_modifiable` (finale_partie.py)
// vaut `_coups_alain_joues == 0 ET _coups_herites == 0` — après « Jouer à
// partir d'ici », `_coups_herites` est déjà > 0 dès que la démonstration
// avait avancé, ce qui rendait `camps_inverses_modifiable` faux et
// déclenchait donc à tort cette confirmation alors qu'Alain n'avait encore
// joué AUCUN coup lui-même. Signal correct : `coups_alain_joues` (champ
// dédié, ajouté par #500, présent aussi dans l'état des deux répétitions),
// qui ne compte jamais les coups hérités ni l'ouverture de l'adversaire.
function _finaleEtapeEnCoursNonTerminee() {
  return !!_finaleLastEtat
    && (_finaleLastEtat.coups_alain_joues || 0) > 0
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
  if (_finaleEtapeEnCoursNonTerminee() && !confirm(t("finales.confirm.changer_etape"))) {
    _finaleRestaurerRadioEtape();
    return;
  }
  sendAction({ type: "finale_etape_choisir", etape: etape });
}

// « Recommencer l'étape » (point 7) : relance TOUJOURS l'étape ACTIVE
// (jamais l'autre), même règle de confirmation que ci-dessus.
function finaleRecommencerEtape() {
  if (_finaleEtapeEnCoursNonTerminee() && !confirm(t("finales.confirm.changer_etape"))) {
    return;
  }
  sendAction({ type: "finale_etape_recommencer" });
}

// « Position au hasard » (issue #507, point 11) : remplacent « Recommencer
// l'étape » à cette étape — "autre" tire une NOUVELLE position, "rejouer"
// reprend la DERNIÈRE tirée depuis son début ; même confirmation que les
// autres changements d'étape si une partie est en cours, mais possibles
// aussi une fois la partie terminée (_finaleEtapeEnCoursNonTerminee tient
// déjà compte de data.fin).
function finaleHasardAutre() {
  if (_finaleEtapeEnCoursNonTerminee() && !confirm(t("finales.confirm.changer_etape"))) return;
  sendAction({ type: "finale_hasard_autre" });
}

function finaleHasardRejouer() {
  if (_finaleEtapeEnCoursNonTerminee() && !confirm(t("finales.confirm.changer_etape"))) return;
  sendAction({ type: "finale_hasard_rejouer" });
}

// « Autre position »/« Réglages du tirage »/« Enregistrer » (issue #508,
// point 14) : propres à une position tirée — jamais affichés sinon (voir
// finaleRenderEtape ci-dessus). Même règle de confirmation qu'un
// changement d'étape ; un tirage manqué ne touche jamais la partie en
// cours (géré côté serveur, _lancer_tirage_autre).
function finaleTirageAutre() {
  if (_finaleEtapeEnCoursNonTerminee() && !confirm(t("finales.confirm.changer_etape"))) return;
  sendAction({ type: "finale_tirage_autre" });
}

function finaleTirageReglages() {
  if (_finaleEtapeEnCoursNonTerminee() && !confirm(t("finales.confirm.changer_etape"))) return;
  sendAction({ type: "finale_tirage_reglages" });
}

function finaleTirageOuvrirEnregistrer() {
  const panel = document.getElementById("finale-tirage-save-panel");
  if (!panel) return;
  const ouvre = panel.style.display === "none";
  panel.style.display = ouvre ? "block" : "none";
  if (ouvre) {
    // Issue #512, point 12 : le formulaire s'ouvrait plus bas dans
    // .finale-col-left (overflow-y:auto, voir main.css) que la partie déjà
    // visible à l'écran — défiler pour le montrer EN ENTIER, puis donner le
    // focus au champ "Nom" directement.
    panel.scrollIntoView({ block: "nearest" });
    document.getElementById("finale-tirage-save-nom")?.focus();
  }
}

function finaleTirageSetSaveListe(liste) {
  _npSaveListe = liste === "mats" ? "mats" : "finales";
  document.getElementById("finale-tirage-save-liste-finales")?.classList.toggle("selected", _npSaveListe === "finales");
  document.getElementById("finale-tirage-save-liste-mats")?.classList.toggle("selected", _npSaveListe === "mats");
}

function finaleTirageSaveAnnuler() {
  _npCloseSavePanel();
}

// Enregistre la position de DÉPART tirée (jamais la position courante de
// la partie, voir core/game_manager_modes/finales.py::_handle_finale_action
// — branche "finale_tirage_enregistrer") — la partie continue ensuite,
// inchangée. Même formulaire/contrôle de doublon que l'écran « Nouvelle
// position », _npPendingSaveAction (app_finale_np.js) distinguant les deux
// écrans pour la confirmation de doublon.
function finaleTirageSaveConfirmer() {
  const nomEl = document.getElementById("finale-tirage-save-nom");
  const descEl = document.getElementById("finale-tirage-save-description");
  const nom = (nomEl && nomEl.value || "").trim();
  if (!nom) {
    afficherToast(t("finales.np.erreur.nom_requis"), "warning");
    return;
  }
  const payload = { nom: nom, description: (descEl && descEl.value) || "", liste: _npSaveListe };
  _npPendingSave = payload;
  _npPendingSaveAction = "finale_tirage_enregistrer";
  sendAction({ type: "finale_tirage_enregistrer", ...payload });
}

// Menu « Ligne » (point 4/13) : ne relance l'étape active (démonstration
// OU l'une des deux répétitions, voir core/game_manager_modes/
// finales.py::_handle_finale_action) qu'avec une ligne déjà dans la liste
// reçue du serveur — jamais de confirmation ici (on reste dans la même
// étape, aucune partie libre n'est abandonnée).
function finaleChoisirLigne(fichier) {
  sendAction({ type: "finale_demo_ligne_choisir", fichier: fichier });
}

// « Voir le coup » (issue #500, point 12, répétition guidée seulement) :
// compte comme une aide côté serveur (une seule fois par coup) — jamais le
// jouer soi-même, seulement le montrer sur l'échiquier.
function finaleRepetitionVoirCoup() {
  sendAction({ type: "finale_repetition_voir_coup" });
}

// Boutons du résumé de fin de ligne (points 18) : "Rejouer" relance la
// MÊME étape/ligne (même action que "Recommencer l'étape" — jamais de
// confirmation ici, la ligne précédente est déjà terminée) ; "Autre ligne"
// choisit la ligne valide suivante dans le menu "Ligne" (ordre de la liste
// reçue du serveur, boucle au début) et relance avec elle.
function finaleRepetitionRejouer() {
  sendAction({ type: "finale_etape_recommencer" });
}

function finaleRepetitionAutreLigne() {
  const lignesValides = ((_finaleLastEtat && _finaleLastEtat.lignes_demo) || []).filter(l => l.valide);
  if (lignesValides.length < 2) return;
  const actuelle = _finaleLastEtat.ligne_fichier;
  const idx = lignesValides.findIndex(l => l.fichier === actuelle);
  const suivante = lignesValides[(idx + 1) % lignesValides.length];
  finaleChoisirLigne(suivante.fichier);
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

// Issue #500, point 4 : étapes qui partagent le menu "Ligne" (même liste
// que ETAPES_AVEC_LIGNE côté serveur, core/game_manager_modes/finales.py).
const FINALE_ETAPES_AVEC_LIGNE = ["demonstration", "repetition_guidee", "repetition_sans_filet"];
const FINALE_ETAPES_REPETITION = ["repetition_guidee", "repetition_sans_filet"];

// Radios + description (points 3/4/5), bouton « Recommencer l'étape » posé
// une fois pour toutes dans le HTML (pas de rendu dynamique nécessaire) et
// menu « Ligne » (point 4/13, affiché pour la démonstration ET les deux
// répétitions dès que ≥2 lignes valides existent pour cette position de
// départ). Issue #500, point 3 : une répétition sans aucune recette valide
// est grisée (radio + case à cocher inaccessibles), avec la raison
// affichée dessous — jamais seulement un refus serveur après coup.
function finaleRenderEtape(data) {
  _finaleEtape = data.etape;
  const lignesValides = (data.lignes_demo || []).filter(l => l.valide);
  const repetitionDispo = lignesValides.length >= 1;
  const hasardEnCours = !!data.hasard_en_cours;

  const radios = {
    demonstration: document.getElementById("finale-etape-demonstration"),
    repetition_guidee: document.getElementById("finale-etape-repetition-guidee"),
    repetition_sans_filet: document.getElementById("finale-etape-repetition-sans-filet"),
    partie_libre: document.getElementById("finale-etape-partie-libre"),
    position_hasard: document.getElementById("finale-etape-position-hasard"),
  };
  Object.entries(radios).forEach(([etape, radio]) => {
    if (!radio) return;
    radio.checked = data.etape === etape;
    const indisponible = (FINALE_ETAPES_REPETITION.includes(etape) && !repetitionDispo)
      || (etape === "position_hasard" && (!_finaleHasardDispo || hasardEnCours));
    radio.disabled = _finaleEnReflexion || indisponible;
  });
  ["finale-etape-repetition-guidee-raison", "finale-etape-repetition-sans-filet-raison"].forEach(id => {
    const raison = document.getElementById(id);
    if (raison) raison.style.display = repetitionDispo ? "none" : "block";
  });
  // Issue #507, point 9 : raison affichée sous le choix grisé, même motif
  // que les répétitions ci-dessus — deux textes possibles selon le cas
  // (mat / position posée ou importée), jamais les deux à la fois.
  const hasardRaisonEl = document.getElementById("finale-etape-position-hasard-raison");
  if (hasardRaisonEl) {
    if (_finaleHasardDispo) {
      hasardRaisonEl.style.display = "none";
    } else {
      hasardRaisonEl.style.display = "block";
      hasardRaisonEl.textContent = t("finales.etape.hasard_raison_" + (_finaleHasardRaison || "posee"));
    }
  }

  // Issue #507, point 11 : « Recommencer l'étape » est remplacé par
  // « Autre position au hasard »/« Rejouer cette position » à cette étape
  // seulement (jamais les deux groupes de boutons affichés ensemble).
  const enHasard = data.etape === "position_hasard";
  const recommencerBtn = document.getElementById("finale-recommencer-etape-btn");
  if (recommencerBtn) {
    recommencerBtn.style.display = enHasard ? "none" : "";
    recommencerBtn.disabled = _finaleEnReflexion;
  }
  const hasardBtns = document.getElementById("finale-hasard-btns");
  if (hasardBtns) hasardBtns.style.display = enHasard ? "flex" : "none";
  const hasardAutreBtn = document.getElementById("finale-hasard-autre-btn");
  const hasardRejouerBtn = document.getElementById("finale-hasard-rejouer-btn");
  if (hasardAutreBtn) hasardAutreBtn.disabled = _finaleEnReflexion || hasardEnCours;
  if (hasardRejouerBtn) hasardRejouerBtn.disabled = _finaleEnReflexion || hasardEnCours;
  // Issue #525, point 5 : case partagée avec les 2 autres indicateurs
  // discrets (voir _finaleRenderEtatIndicator) — plus de bloc dédié.
  _finaleHasardEnCoursAff = hasardEnCours;
  _finaleRenderEtatIndicator();

  // Issue #508, point 14 : boutons propres à une position tirée — s'AJOUTENT
  // à « Recommencer l'étape » ci-dessus (jamais masqué, rejoue la même
  // position), jamais affichés pour une finale de la bibliothèque ou une
  // position posée/importée (_finaleOrigine, figé au lancement).
  const enTirage = _finaleOrigine === "tirage";
  const tirageEnCours = !!data.tirage_en_cours;
  const tirageBtns = document.getElementById("finale-tirage-btns");
  if (tirageBtns) tirageBtns.style.display = enTirage ? "flex" : "none";
  if (enTirage) {
    ["finale-tirage-autre-btn", "finale-tirage-reglages-btn", "finale-tirage-enregistrer-btn"].forEach(id => {
      const btn = document.getElementById(id);
      if (btn) btn.disabled = _finaleEnReflexion || tirageEnCours;
    });
  }
  // Issue #525, point 5 : idem, case partagée.
  _finaleTirageEnCoursAff = tirageEnCours;
  _finaleRenderEtatIndicator();

  // Issue #512, point 6 : message FIXE près du bouton « Autre position »
  // (jamais un toast) — porté par CHAQUE évènement finale_etat tant qu'il
  // n'a pas été effacé côté serveur (nouveau réglage/tirage, voir
  // finales.py::_lancer_tirage_autre).
  const tirageErreurEl = document.getElementById("finale-tirage-erreur");
  if (tirageErreurEl) {
    if (enTirage && data.tirage_erreur) {
      tirageErreurEl.textContent = _finaleTirageErreurTexte(data.tirage_erreur);
      tirageErreurEl.style.display = "block";
    } else {
      tirageErreurEl.style.display = "none";
      tirageErreurEl.textContent = "";
    }
  }

  const navWrap = document.getElementById("finale-demo-nav");
  if (navWrap) navWrap.style.display = data.etape === "demonstration" ? "block" : "none";

  // « Reprendre mon coup » (issue #500, point 16) : disponible en partie
  // libre ET en répétition sans filet, mais seulement APRÈS un écart dans
  // ce dernier cas (tant qu'on suit encore la recette, il n'y a rien à
  // "reprendre" — voir _etape_libre_active côté serveur, même règle).
  const reprendreBtn = document.getElementById("finale-reprendre-btn");
  if (reprendreBtn) {
    // Issue #507, point 10 : disponible aussi à l'étape « Position au
    // hasard », qui se joue de bout en bout comme une partie libre.
    const dispoReprendre = data.etape === "partie_libre" || data.etape === "position_hasard"
      || (data.etape === "repetition_sans_filet" && !!data.rep_diverged);
    reprendreBtn.style.display = dispoReprendre && !data.rep_resume ? "" : "none";
  }
  // « Voir le coup » (point 12) : répétition guidée seulement, jamais une
  // fois la ligne terminée (data.fin, voir rep_hint_dispo côté serveur qui
  // vaut déjà False dans ce cas — grisée plutôt que masquée pour rester
  // visible tant que la ligne n'est pas finie).
  const voirCoupBtn = document.getElementById("finale-repetition-voir-coup-btn");
  if (voirCoupBtn) {
    voirCoupBtn.style.display = data.etape === "repetition_guidee" && !data.rep_resume ? "" : "none";
    voirCoupBtn.disabled = _finaleEnReflexion || !data.rep_hint_dispo;
  }

  const ligneMenu = document.getElementById("finale-ligne-menu");
  const afficherMenu = FINALE_ETAPES_AVEC_LIGNE.includes(data.etape) && lignesValides.length >= 2;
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

  finaleRenderRepetitionStats(data);
  finaleRenderRepetitionResume(data, lignesValides);
}

// Compteurs de répétition (point 17) : affichés dès que l'étape est l'une
// des deux répétitions, mis à jour à chaque coup — jamais pendant la
// démonstration/partie libre (rep_erreurs/rep_aides sont alors absents de
// l'état, voir SessionRepetition.etat() / PartieFinale.etat()). Masqués
// pendant le résumé de fin de ligne (issue #501) : le résumé (voir
// finaleRenderRepetitionResume) répète déjà les mêmes compteurs dans une
// phrase complète — les deux affichés ensemble se chevauchaient visuellement
// une fois cette ligne sortie de la zone de messages à défilement interne.
function finaleRenderRepetitionStats(data) {
  const el = document.getElementById("finale-repetition-stats");
  if (!el) return;
  if (!FINALE_ETAPES_REPETITION.includes(data.etape) || data.rep_resume) {
    el.style.display = "none";
    el.textContent = "";
    return;
  }
  el.style.display = "block";
  const vars = { erreurs: data.rep_erreurs || 0, aides: data.rep_aides || 0 };
  if (data.etape === "repetition_guidee") {
    vars.aussi_valables = data.rep_aussi_valables || 0;
    el.textContent = t("finales.repetition.stats_guidee", vars);
  } else {
    el.textContent = t("finales.repetition.stats_sans_filet", vars);
  }
}

// Résumé de fin de ligne (points 17/18) : `data.rep_resume` n'est jamais
// transmis hors répétition (voir SessionRepetition.etat()/
// _rep_overlay_libre côté serveur) — rempli seulement à la fin de ligne
// (répétition guidée) ou à la fin de partie après un écart (sans filet).
// "Autre ligne" n'apparaît que s'il existe au moins une AUTRE ligne valide
// que celle jouée (point 18).
function finaleRenderRepetitionResume(data, lignesValides) {
  const panel = document.getElementById("finale-repetition-resume-panel");
  if (!panel) return;
  const resume = data.rep_resume;
  const affiche = FINALE_ETAPES_REPETITION.includes(data.etape) && !!resume;
  // Issue #501, point 4 : le résumé (+ ses boutons) doit rester visible
  // sans défilement à 1912x958 — la liste des coups (déjà figée à la fin
  // de la ligne, sans nouveau coup à y suivre) cède alors toute sa place
  // plutôt que de garder ses 7rem fixes en pure perte à côté du résumé.
  const movesTitle = document.getElementById("finale-moves-title");
  const movesList  = document.getElementById("finale-moves-list");
  if (movesTitle) movesTitle.style.display = affiche ? "none" : "";
  if (movesList)  movesList.style.display  = affiche ? "none" : "";
  if (!affiche) {
    panel.style.display = "none";
    return;
  }
  panel.style.display = "block";
  const titre = document.getElementById("finale-repetition-resume-titre");
  if (titre) titre.textContent = resume.ligne_titre || t("finales.demo.ligne_titre");

  const texte = document.getElementById("finale-repetition-resume-texte");
  if (texte) {
    // Les compteurs à zéro restent écrits en toutes lettres ("0 erreur, 0
    // aide") — déjà une façon claire de les annoncer (point 17), sans
    // avoir besoin d'une phrase séparée pour ce cas.
    const vars = { nb_coups: resume.nb_coups || 0, erreurs: resume.erreurs || 0, aides: resume.aides || 0 };
    const estGuidee = resume.aussi_valables !== null && resume.aussi_valables !== undefined;
    if (estGuidee) vars.aussi_valables = resume.aussi_valables;
    texte.textContent = t(estGuidee ? "finales.repetition.resume_guidee" : "finales.repetition.resume_sans_filet", vars);
  }

  const autreLigneBtn = document.getElementById("finale-repetition-autre-ligne-btn");
  if (autreLigneBtn) {
    const autresLignes = lignesValides.filter(l => l.fichier !== data.ligne_fichier);
    autreLigneBtn.style.display = autresLignes.length >= 1 ? "" : "none";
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
// Issue #500, point 13 : réutilise le même affichage pour le commentaire
// de la répétition guidée (data.rep_commentaire, SessionRepetition.
// commentaire_info()) — jamais en répétition sans filet (point 14, "pas de
// commentaire, il pourrait trahir la suite" — rep_commentaire y est
// toujours null côté serveur).
function finaleRenderDemoCommentaire(data) {
  const el = document.getElementById("finale-demo-commentaire");
  if (!el) return;
  const texte = data.etape === "demonstration" ? data.demo_commentaire
    : data.etape === "repetition_guidee" ? data.rep_commentaire
    : null;
  if (!texte) {
    el.style.display = "none";
    el.textContent = "";
    return;
  }
  el.style.display = "block";
  el.textContent = texte;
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

// Issue #527 : `containerId` ajouté en premier paramètre (était toujours
// "finale-moves-list" en dur) pour que l'écran de saisie "Jouer les coups"
// (finaleRecetteJouerRenderMoves ci-dessous) réutilise la même numérotation
// (même règle qu'une ligne qui commence par les Noirs) sans la recopier.
function finaleRenderMoves(containerId, coups, campDepart, fullmoveDepart, coupDu) {
  const list = document.getElementById(containerId);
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

// « Copier » (issue #516, partie A) : demande au serveur le PGN complet
// de la partie EN COURS (construit avec python-chess, voir
// core/game_manager_modes/finales.py::_construire_pgn_copie — jamais le
// texte affiché à l'écran) — `titre` = _finaleNomOrigine, déjà calculé et
// traduit ici (nom de la finale/titre d'une position tirée avec son
// objectif), repris tel quel par le serveur pour l'étiquette "Event".
function finaleCopierPgn() {
  sendAction({ type: "finale_copier_pgn", titre: _finaleNomOrigine });
}

// Réponse du serveur — même mécanisme copier/repli que Laboratoire
// (laboExportCopy, app_labo.js) et retranscription (retransEndCopyPgn,
// app_retranscription.js) : navigator.clipboard puis _copyFenFallback.
socket.on("finale_pgn_copie", (data) => {
  if (!data || !data.pgn) return;
  const onOk   = () => afficherToast(t("finales.playing.pgn_copie"), "success");
  const onFail = () => afficherToast(t("position_editor.err_copie"), "warning");
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(data.pgn).then(onOk, () => _copyFenFallback(data.pgn, onOk, onFail));
  } else {
    _copyFenFallback(data.pgn, onOk, onFail);
  }
});

socket.on("finale_etat", (data) => {
  if (!data) return;
  // Correctif issue #505 (point A) : un verdict de répétition guidée
  // calculé en arrière-plan (_RepetitionVerdictCoordinator) renvoie un
  // "finale_etat" complet jusqu'à une seconde après le coup refusé, pour
  // tenir les compteurs à jour (#502) — MAIS la position elle-même n'a pas
  // changé dans ce cas (le coup refusé n'a jamais été joué). Sans cette
  // garde, finaleRenderBoard() réinitialise le "className" de TOUTES les
  // cases (efface la sélection/les cases légales d'un clic en cours,
  // classes "virt-*") et finaleMarkIndice(null) efface "Voir le coup" —
  // alors qu'Alain n'a rien vu bouger. Si la position a RÉELLEMENT changé
  // depuis entre-temps, ce "finale_etat" tardif reflète de toute façon
  // déjà l'état courant (même fen que le dernier évènement reçu), donc le
  // sauter ici ne perd jamais une mise à jour réelle.
  const _finalePositionChangee = !_finaleLastEtat || _finaleLastEtat.fen !== data.fen;
  _finaleLastEtat = data;
  _finaleEnReflexion = !!data.reflexion;
  _finaleCampAlain = data.camp_alain === "noirs" ? "b" : "w";
  // Issue #522 : tient compte du retournement manuel éventuel
  // (_finaleManualFlip, persistant pour la session) — jamais recalculé "à
  // nu" comme avant cette issue, ce qui annulait le choix d'Alain au coup
  // suivant.
  _finaleBoardFlipped = _finaleComputeBoardFlipped();

  const enPartieLibre = data.etape === "partie_libre";
  const enHasard = data.etape === "position_hasard";
  // Issue #500, point 15 (étendu #507 point 10) : une répétition sans
  // filet qui a divergé, ET « Position au hasard » de bout en bout, se
  // comportent "comme une partie libre" pour les aides (jamais pour
  // « Camps inversés », qui reste grisé même alors — voir ci-dessous) —
  // même règle que _etape_libre_active côté serveur.
  const aidesLibres = enPartieLibre || enHasard || (data.etape === "repetition_sans_filet" && !!data.rep_diverged);
  _finaleAidesLibres = aidesLibres;
  // Issue #558 : position changée -> le verdict ACTUEL affiché concernait
  // la position d'avant, désormais périmé — effacé tout de suite (même
  // principe que finaleMarkIndice(null) un peu plus bas), jamais affiché
  // en attendant le prochain "finale_resultat_actuel" (qui peut prendre
  // jusqu'à ~1s, calcul Stockfish en arrière-plan).
  if (_finalePositionChangee) _finaleResultatActuel = null;
  // L'échiquier accepte un coup d'Alain dans toutes les étapes SAUF la
  // démonstration (issue #496, point 11 ; étendu #500 aux deux
  // répétitions, qui sont justement là pour que ce soit Alain qui joue).
  const accepteCoupsAlain = data.etape !== "demonstration";

  // Issue #513, point 7 : pour une position TIRÉE, le titre suit la
  // position RÉELLEMENT affichée — recalculé à CHAQUE "finale_etat" depuis
  // data.tirage_resultat (jamais figé au lancement, qui restait alors faux
  // après « Autre position » quand le verdict change gagnant<->nulle, ou
  // après un rechargement de page). Issue #518, partie A, point 1 :
  // _finaleRebuildTitre() applique aussi « Montrer le résultat » (tirée,
  // et posée/importée via _finaleResultatDepart).
  _finaleRebuildTitre(data.tirage_resultat);

  // Titre (issue #507, point 13) : à l'étape « Position au hasard »,
  // indique clairement que la position est tirée au hasard, avec le nom
  // de la finale d'origine (_finaleNomOrigine) — toute autre étape revient
  // au titre d'origine tel quel.
  const titreEl = document.getElementById("finale-playing-titre");
  if (titreEl) {
    titreEl.textContent = enHasard
      ? t("finales.playing.hasard_titre", { nom: _finaleNomOrigine })
      : _finaleNomOrigine;
  }

  // Issue #513, point 9 : ligne fixe signalant que la distance au mat n'a
  // pas pu être vérifiée en ligne pour la position tirée actuelle (tirage
  // par matériel, tables, « Mat pas avant » demandé, service hors
  // connexion) — disparaît avec la position suivante si celle-ci, elle, a
  // été vérifiée (data.mat_pas_avant_ignore porte toujours la valeur de la
  // position COURANTE, voir core/game_manager_modes/finales.py::_augmenter).
  const matPasAvantNonVerifieEl = document.getElementById("finale-mat-pas-avant-non-verifie");
  if (matPasAvantNonVerifieEl) {
    matPasAvantNonVerifieEl.style.display = data.mat_pas_avant_ignore ? "block" : "none";
  }

  // « Camps inversés » (issue #484, étendu #496 point 15, #500 point 15,
  // #507 points 1/12) : hors partie libre, ce réglage n'a aucun effet (y
  // compris en répétition sans filet après un écart, ET à l'étape
  // « Position au hasard », qui tire la position pour garder le résultat
  // du camp prévu, point 12) — grisé, valeur conservée (data.
  // camps_inverses n'est transmis QUE par PartieFinale.etat(), jamais par
  // SessionDemo.etat()/SessionRepetition.etat() : on ne touche donc jamais
  // .checked hors partie libre, pour ne jamais effacer la valeur réelle
  // mémorisée). Issue #507, point 1 : grisée aussi en partie libre pour
  // une position posée/importée (_finaleCampsInversesDispo, figé au
  // lancement de la session).
  const chkInv = document.getElementById("finale-playing-camps-inverses");
  if (chkInv) {
    if (enPartieLibre) chkInv.checked = !!data.camps_inverses;
    // Grisée tant qu'Alain a déjà joué un coup (data.camps_inverses_modifiable
    // === false), pendant la réflexion de l'ordinateur (issue #484), hors
    // partie libre (issue #496, point 15) OU pour une position posée/
    // importée (issue #507, point 1).
    chkInv.disabled = !enPartieLibre || _finaleEnReflexion
      || data.camps_inverses_modifiable === false || !_finaleCampsInversesDispo;
  }
  // Indice / « coup que j'aurais dû jouer » / défenses variées : même
  // principe, grisées hors partie libre (étendu #500 point 15 : actives
  // aussi en répétition sans filet après un écart), valeurs conservées —
  // Hachures n'est JAMAIS grisée (fonctionne toujours).
  const chkIndice   = document.getElementById("finale-playing-indice");
  const chkCoupDu    = document.getElementById("finale-playing-coup-du");
  const chkAdvVarie = document.getElementById("finale-playing-adversaire-varie");
  if (chkIndice)   chkIndice.disabled   = !aidesLibres;
  if (chkCoupDu)    chkCoupDu.disabled    = !aidesLibres;
  if (chkAdvVarie) chkAdvVarie.disabled = !aidesLibres || !_finaleAdversaireVarieDispo;
  // Issue #518, partie A, point 2 : « Signaler mes erreurs » ne fonctionne
  // que quand Alain joue librement — grisée, avec la raison, dans les
  // autres étapes (même garde que les 3 cases ci-dessus) ; "Montrer le
  // résultat" n'a lui aucune notion d'étape (porte sur la position de
  // DÉPART, jamais grisé).
  const chkErreurs = document.getElementById("finale-playing-signaler-erreurs");
  const raisonErreurs = document.getElementById("finale-signaler-erreurs-raison");
  if (chkErreurs) chkErreurs.disabled = !aidesLibres;
  if (raisonErreurs) raisonErreurs.style.display = aidesLibres ? "none" : "block";
  // Message fixe (jamais un toast) — EN PREMIER dans #finale-messages,
  // toujours visible sans défiler (voir index.html). Persiste jusqu'au
  // coup SUIVANT d'Alain ou « Reprendre mon coup » (data.erreur_signalee
  // déjà remis à None à ce moment côté serveur, voir _run_finale/
  // _handle_finale_action) — jamais recalculé ici.
  const erreurEl = document.getElementById("finale-erreur-signalee");
  if (erreurEl) {
    if (data.erreur_signalee) {
      const avant = t("finales.resultat." + data.erreur_signalee.avant);
      const apres = t("finales.resultat." + data.erreur_signalee.apres);
      erreurEl.textContent = t(
        data.erreur_signalee.estimation ? "finales.erreur_signalee.texte_estimation" : "finales.erreur_signalee.texte",
        { avant, apres },
      );
      erreurEl.style.display = "block";
    } else {
      erreurEl.style.display = "none";
      erreurEl.textContent = "";
    }
  }

  finaleRenderEtape(data);
  finaleRenderDemoNav(data);
  finaleRenderDemoCommentaire(data);

  if (_finalePositionChangee) finaleRenderBoard(data.fen);
  finaleMarkHachures(data.hachures || []);
  // Position changée : tout indice affiché concernait la position
  // précédente, donc périmée — effacé immédiatement (#487), sans attendre
  // un éventuel nouveau "finale_indice" (qui ne revient que si la case
  // est cochée ET que c'est de nouveau au trait d'Alain). Position
  // inchangée (verdict tardif, #505 point A) : ne touche ni l'indice ni
  // "Voir le coup", potentiellement affiché par-dessus la même position.
  if (_finalePositionChangee) finaleMarkIndice(null);
  // Dernier coup joué (issue #512, point 8) : même garde que le plateau/
  // l'indice ci-dessus — un "finale_etat" tardif à position INCHANGÉE (#505
  // point A) ne doit jamais effacer la mise en évidence déjà affichée.
  if (_finalePositionChangee) finaleMarkDernierCoup(data.dernier_coup_uci);
  // « Montrer le coup que j'aurais dû jouer » (issue #489) : affichage
  // courant (case rouge) tiré de data.dernier_coup_du — PartieFinale ne le
  // transmet jamais pour une position périmée (voir finale_partie.py et
  // docs/contexte/finales.md), donc toujours à jour ici, y compris quand
  // il vaut encore null juste après le coup d'Alain (jugement pas encore
  // calculé, voir core/game_manager_modes/finales.py::_run_finale).
  finaleMarkCoupDu(data.dernier_coup_du);
  finaleRenderMoves("finale-moves-list", data.coups || [], data.camp_depart, data.fullmove_depart, data.coup_du || []);
  // Bouton « Copier » (issue #516, partie A) : disponible dans toutes les
  // étapes (démonstration/répétition/partie libre/position au hasard),
  // pendant et après la partie, dès qu'au moins un coup est joué — jamais
  // conditionné à l'étape elle-même, seulement au nombre de coups déjà
  // affichés (data.coups, même source que finaleRenderMoves ci-dessus).
  const copierBtn = document.getElementById("finale-copier-btn");
  if (copierBtn) copierBtn.disabled = !(data.coups || []).length;
  finaleRenderFin(data.fin, data.camp_alain);
  finaleRenderCinquanteCoups(data.cinquante_coups);
  if (_virtualMode) _virtSyncChess(data.fen);
  // Issue #558 : reflète _finaleAidesLibres/la position déjà périmée
  // ci-dessus — jamais la toute dernière chose rendue, pour ne jamais
  // afficher un "Maintenant : …" obsolète ne serait-ce qu'un instant.
  _finaleRenderResultatActuel();

  // Issue #522 : noms + petit pion suivent désormais le retournement ET le
  // camp d'Alain (voir _finaleRenderPlayerLabels) — jamais plus figés
  // "Ordinateur" en haut/"Vous" en bas.
  _finaleRenderPlayerLabels();

  // Coup d'Alain envoyé, réponse de l'ordinateur pas encore arrivée (#482,
  // point A) : indicateur discret + "Reprendre mon coup" inactif — le
  // serveur ignore de toute façon la demande s'il la reçoit quand même
  // (voir core/game_manager_modes/finales.py::_handle_finale_action).
  finaleMarkReflexion(_finaleEnReflexion);
  const reprendreBtn = document.getElementById("finale-reprendre-btn");
  if (reprendreBtn) reprendreBtn.disabled = _finaleEnReflexion;

  // L'échiquier ne répond jamais aux clics pendant une démonstration
  // (issue #496, point 11) — toutes les autres étapes acceptent un coup
  // d'Alain (étendu #500 aux deux répétitions).
  if (data.fin || _finaleEnReflexion || !accepteCoupsAlain) {
    _finaleDeactivateBoard();
  } else {
    _finaleActivateBoard();
  }
});

socket.on("finale_erreur", (data) => {
  afficherToast(t((data && data.message_key) || "toast.erreur_inattendue"), "warning");
});

// Issue #512, point 6 : composition du message d'échec fixe de « Autre
// position » — mêmes codes/clés que _npTirageReglageLabel/_npTirageErreurTexte
// (app_finale_np.js, chargé APRÈS ce fichier, voir en-tête de module —
// jamais partagé directement, courte duplication volontaire).
function _finaleTirageReglageLabel(code) {
  if (code === "un_seul_coup_gagnant") return t("finales.np.tirage.filtre_un_seul_coup_gagnant");
  if (code === "un_seul_coup_nulle") return t("finales.np.tirage.filtre_un_seul_coup_nulle");
  if (code === "un_seul_coup_hasard") return t("finales.np.tirage.filtre_un_seul_coup_hasard");
  if (code === "mat_pas_avant") return t("finales.np.tirage.filtre_mat_pas_avant_court");
  return code;
}

function _finaleTirageErreurTexte(erreur) {
  let texte = t("finales.np.tirage.erreur." + erreur.code);
  const reglages = (erreur.reglages_actifs || []).map(_finaleTirageReglageLabel);
  if (reglages.length) {
    texte += " " + t("finales.np.tirage.erreur.reglages_actifs", { reglages: reglages.join(", ") });
  }
  return texte;
}

// Indice "coup à jouer" (#487) : n'arrive que pour une position encore
// d'actualité et le trait d'Alain (voir _IndiceCoordinator côté serveur) —
// jamais mémorisé/relu à la reconnexion (server.py::on_connect ne renvoie
// jamais cet évènement).
socket.on("finale_indice", (data) => {
  finaleMarkIndice(data && data.move);
});

// Répétition guidée (issue #500, points 9/12) : coup refusé — la pièce est
// déjà revenue côté serveur (rien n'a été joué, voir SessionRepetition.
// jouer_coup_alain), Alain peut réessayer immédiatement. Jamais le coup de
// la recette ici (point 10, le message ne doit jamais le révéler).
socket.on("finale_repetition_refus", () => {
  afficherToast(t("finales.repetition.refus"), "warning");
});

// Répétition guidée (points 10/11) : verdict d'un coup refusé, calculé en
// arrière-plan — le serveur ne transmet jamais un verdict périmé (jeton de
// génération, _RepetitionVerdictCoordinator), donc tout ce qui arrive ici
// concerne bien le DERNIER essai en cours.
socket.on("finale_repetition_verdict", (data) => {
  const verdict = data && data.verdict;
  if (verdict === "aussi_valable") afficherToast(t("finales.repetition.verdict_aussi_valable"), "info");
  else if (verdict === "moins_bon") afficherToast(t("finales.repetition.verdict_moins_bon"), "warning");
});

// « Voir le coup » (point 12) : affiché en bleu, même couleur que l'indice
// (finaleMarkIndice), jamais joué automatiquement.
socket.on("finale_repetition_coup_recette", (data) => {
  finaleMarkIndice(data && data.move);
});

// Répétition sans filet (point 15) : écart accepté — annonce le coup de la
// recette qu'il fallait jouer (jamais révélé en répétition guidée, qui
// refuse plutôt que d'accepter, voir finale_repetition_refus ci-dessus).
socket.on("finale_repetition_ecart", (data) => {
  afficherToast(t("finales.repetition.ecart", { coup: (data && data.attendu_san) || "?" }), "warning");
});


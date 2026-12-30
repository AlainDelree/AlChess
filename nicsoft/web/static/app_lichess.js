// app_lichess.js — écran Lichess : carte menu, réseau, baromètre de
// connexion, configuration et partie amicale, parties en cours (découpage
// d'app.js, étape 10 — #457 à #474 pour les écrans précédents, #475 pour
// celui-ci). Les problèmes/puzzles Lichess sont dans app_lichess_puzzles.js
// (#474) — ce fichier doit être chargé AVANT lui, voir index.html et
// docs/contexte/architecture.md.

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
let _lichessNetworkCheckPendingTimeout = null;
let _lichessNetworkCheckTimer = null;
let _onLichessConfigScreen = false;  // vrai tant que l'écran config_lichess OU config_lichess_puzzle est affiché (minuterie réseau partagée, issue #543)
let _onLichessPuzzleConfigScreen = false;  // vrai tant que l'écran config_lichess_puzzle précisément est affiché (issue #543 — sert à redemander le tableau de bord à la reconnexion réseau)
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

// Issue #545 : garde-fou générique — la réponse "lichess_network_status"
// d'une vérification peut se perdre (quelle qu'en soit la raison ; cause
// réelle reproduite : socket.io-client ferme lui-même la liaison dès que le
// navigateur passe hors ligne, SAUF si l'adresse est "localhost" — Alain
// utilise 127.0.0.1 — la réponse du serveur, même très rapide, part alors
// vers une liaison déjà fermée et n'arrive jamais, voir
// docs/contexte/lichess.md). Sans ce garde-fou, _lichessNetworkCheckPending
// reste vrai pour toujours et `if (_lichessNetworkCheckPending) return;`
// ci-dessous bloque alors TOUTES les vérifications suivantes, y compris
// après reconnexion. Délai au-dessus de _INDICATOR_CHECK_TIMEOUT_S (8s,
// borne serveur, game_manager_modes/lichess.py) avec marge réseau, mais
// nettement sous l'intervalle de la minuterie pour ne pas entamer le délai
// de réactivation attendu.
const LICHESS_NETWORK_CHECK_PENDING_TIMEOUT_MS = 10000;

function _lichessNetworkCheckNow() {
  if (_lichessNetworkCheckPending) return;
  _lichessNetworkCheckPending = true;
  sendAction({ type: "lichess_network_check" });
  if (_lichessNetworkCheckPendingTimeout) clearTimeout(_lichessNetworkCheckPendingTimeout);
  _lichessNetworkCheckPendingTimeout = setTimeout(() => {
    _lichessNetworkCheckPendingTimeout = null;
    _lichessNetworkCheckPending = false;
  }, LICHESS_NETWORK_CHECK_PENDING_TIMEOUT_MS);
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
  // Issue #544 : _applyLichessNetworkState() ci-dessus ne grise que l'écran
  // "Parties en ligne" (#lichess-network-banner, #screen-config-lichess
  // [data-needs-network]) — sans cet appel, le bandeau et la liste des
  // thèmes de l'écran Puzzles restaient visuellement actifs tant que la
  // vérification serveur qui suit (_lichessNetworkCheckNow() ci-dessous)
  // n'avait pas encore répondu, alors que _lichessNetworkAvailable était
  // déjà faux — même fonction que socket.on("lichess_network_status")
  // appelle déjà dans les deux cas (voir plus bas), jamais un second
  // mécanisme, définie dans app_lichess_puzzles.js (chargé après ce
  // fichier mais déjà disponible au moment où cet évènement arrive, comme
  // ce même socket.on(...) ci-dessous).
  _lichessPuzzleApplyNetworkState();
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
// terminée côté client (socket.on("game_over"), app.js) — empêche tout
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

socket.on("lichess_network_status", (data) => {
  _lichessNetworkCheckPending = false;
  const _lichessWasNetworkAvailable = _lichessNetworkAvailable;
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
  // Issue #545 : réponse réellement arrivée — annule le garde-fou de
  // minuterie posé par _lichessNetworkCheckNow() (plus rien à abandonner).
  clearTimeout(_lichessNetworkCheckPendingTimeout);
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
  // Issue #543 : même mécanisme réseau réutilisé pour l'écran Puzzles (sans
  // effet si cet écran n'est pas affiché, scopé par id) — voir
  // _lichessPuzzleApplyNetworkState() (app_lichess_puzzles.js).
  _lichessPuzzleApplyNetworkState();
  // Issue #543 : dès que la connexion revient (transition indisponible ->
  // disponible) pendant que l'écran Puzzles est affiché, si le tableau de
  // bord n'avait pas pu être chargé jusque-là, on le redemande — c'est ce
  // qui permet aux statistiques par thème restées non chargées de l'être
  // sans quitter l'écran (demande explicite de l'issue). _lichessPuzzleDashboard
  // est déclarée dans app_lichess_puzzles.js, chargé après ce fichier mais
  // déjà disponible au moment où cet évènement arrive (même motif que
  // _applyLichessPuzzleBoardState() ci-dessous).
  if (!_lichessWasNetworkAvailable && _lichessNetworkAvailable && _onLichessPuzzleConfigScreen &&
      !(_lichessPuzzleDashboard && _lichessPuzzleDashboard.available)) {
    sendAction({ type: "lichess_puzzle_dashboard_refresh" });
  }
});

socket.on("lichess_network_indicator_snapshot", (data) => {
  // Issue #480 : une demande de détails part à l'ouverture ET à chaque
  // rafraîchissement en direct (#416, voir ci-dessus) — si l'utilisateur
  // ferme la fenêtre pendant qu'une de ces demandes est encore en vol, la
  // réponse arrive APRÈS la fermeture et ne doit jamais la rouvrir toute
  // seule. `_lichessNetModalOpen` est mis à jour de façon synchrone par
  // lichessNetIndicatorOpen()/lichessNetIndicatorClose() (clic, clavier,
  // Échap, clic extérieur, bouton Fermer) — donc toujours à jour au moment
  // où cette réponse, forcément plus tardive, est traitée ici.
  if (!_lichessNetModalOpen) return;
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

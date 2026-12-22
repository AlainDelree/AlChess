/**
 * AlChess — écran Paramètres (clé LLM, TTS, jeton Lichess) + tests Lichess
 * L0 (connexion) et L1 (partie)
 *
 * Extrait de app.js (issue #469, étape 6 du découpage #457/#459/#462/#463/
 * #465/#468). Chargé après app_opening_explorer.js dans index.html. `socket`
 * est déclaré dans app.js, connecté à DOMContentLoaded. Les gestionnaires
 * "config_data" et "config_saved" restent dans app.js : partagés par toute
 * l'application (voir docs/contexte/architecture.md).
 */

socket.on("app_state", (data) => {
  if (data.state === "parametres") {
    socket.emit("config_get", {});
  }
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

function parametresSupprimerCle() {
  _parametresDeletingKey = true;
  socket.emit("config_save", { llm_api_key: "", llm_api_key_delete: true });
}

function parametresSupprimerJetonLichess() {
  _parametresDeletingLichessToken = true;
  socket.emit("config_save", { lichess_token: "", lichess_token_delete: true });
}

// ── Lichess — test de connexion (issue #306, étape L0) ──────────────────────

let _lichessTestEnCours = false;
let _lichessTestGameEnCours = false;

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

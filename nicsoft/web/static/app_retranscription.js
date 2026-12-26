/**
 * AlChess — écran Retranscription (saisie de parties papier)
 *
 * Extrait de app.js (issue #462, étape 2 du découpage #455/#457/#459).
 * Chargé après app.js dans index.html. `socket` est déclaré dans app.js,
 * connecté à DOMContentLoaded.
 */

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
// Issue #523, point 2 : mis à true juste avant le "retranscription_init"
// qui suit une lecture physique RÉUSSIE en cours de partie (voir
// socket.on("retranscription_physical_fen", ...) ci-dessous) — fait sauter
// UNE SEULE fois le recalcul d'orientation de ce même handler, pour garder
// l'orientation déjà choisie par Alain au lieu de la remettre à l'endroit.
let _retransKeepOrientationNextInit = false;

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

// ── Position de l'échiquier physique EN COURS de retranscription (issue
// #521, point 6) — même lecture/contrôles/messages que l'écran de
// configuration (retransSetPosSource('physical')), mais : le trait est
// demandé explicitement (l'échiquier physique ne l'indique jamais) et des
// coups déjà saisis sont prévenus avant d'être effacés. Overlay dédié,
// simple et isolé (même esprit que _virtAskPromotion) plutôt que le modal
// générique #modal-overlay : ses boutons Blancs/Noirs (#modal-btn-blanc/
// noir) ont déjà un onclick figé pour "Abandonner" (humain contre humain)
// — les détourner ici obligerait à les restaurer soigneusement ensuite,
// pour un gain nul.
let _retransGamePhysicalTimer = null;

function _retransGamePhysicalSetStatus(msg, isError) {
  const el = document.getElementById("retrans-game-physical-status");
  if (!el) return;
  el.textContent = msg || "";
  el.classList.toggle("retrans-game-physical-status-error", !!isError);
}

function _retransGamePhysicalClearPending() {
  if (_retransGamePhysicalTimer) { clearTimeout(_retransGamePhysicalTimer); _retransGamePhysicalTimer = null; }
}

function _retransGamePhysicalOverlay(titre, boutons) {
  const overlay = document.createElement("div");
  overlay.id = "retrans-game-physical-overlay";
  overlay.style.cssText = "position:fixed;inset:0;background:rgba(0,0,0,0.7);z-index:300;display:flex;align-items:center;justify-content:center;";
  const box = document.createElement("div");
  box.style.cssText = "background:#16213e;border:1px solid #e94560;border-radius:10px;padding:24px;display:flex;flex-direction:column;align-items:center;gap:16px;max-width:22rem;";
  const titreEl = document.createElement("div");
  titreEl.style.cssText = "color:#e0e0e0;font-size:0.95rem;text-align:center;";
  titreEl.textContent = titre;
  box.appendChild(titreEl);
  const row = document.createElement("div");
  row.style.cssText = "display:flex;gap:12px;";
  boutons.forEach(({label, action, primary}) => {
    const btn = document.createElement("button");
    btn.textContent = label;
    btn.style.cssText = `background:${primary ? "#0f3460" : "#333"};color:white;border:1px solid #333;border-radius:6px;padding:10px 16px;font-size:1rem;cursor:pointer;`;
    btn.onclick = () => { document.body.removeChild(overlay); action(); };
    row.appendChild(btn);
  });
  box.appendChild(row);
  overlay.appendChild(box);
  document.body.appendChild(overlay);
  return overlay;
}

function retransReadPhysicalMidGame() {
  const demanderTrait = () => {
    // "Annuler" (issue #523, point 3) : ferme la fenêtre sans lancer de
    // lecture ni rien changer à la partie — présent que des coups aient
    // déjà été saisis ou non (contrairement à la confirmation de
    // remplacement ci-dessous, qui ne s'affiche que si des coups existent).
    _retransGamePhysicalOverlay(t("retrans.physical.qui_a_le_trait"), [
      { label: t("config.color.blancs"), action: () => _retransGamePhysicalStart("w") },
      { label: t("config.color.noirs"),  action: () => _retransGamePhysicalStart("b") },
      { label: t("common.annuler"), action: () => {} },
    ]);
  };
  if (_retransMoves.length > 0) {
    // "Annuler" d'abord et mis en avant (comportement par défaut, issue
    // #521) : un clic hâtif ne doit jamais effacer des coups déjà saisis.
    _retransGamePhysicalOverlay(t("retrans.physical.confirmer_remplacement"), [
      { label: t("common.annuler"), action: () => {}, primary: true },
      { label: t("retrans.physical.confirmer_btn"), action: demanderTrait },
    ]);
  } else {
    demanderTrait();
  }
}

function _retransGamePhysicalStart(turn) {
  _retransGamePhysicalClearPending();
  _retransGamePhysicalSetStatus(t("retrans.pos.lecture_en_cours"), false);
  _retransGamePhysicalTimer = setTimeout(() => {
    _retransGamePhysicalTimer = null;
    _retransGamePhysicalSetStatus(t("retrans.pos.timeout_lecture"), true);
  }, RETRANS_PHYSICAL_READ_TIMEOUT_MS);
  sendAction({ type: "retranscription_read_physical", turn });
}

socket.on("retranscription_physical_fen", (data) => {
  // Une réponse tardive après l'expiration du délai local, ou après un
  // départ de l'écran, n'a plus de minuterie à annuler (déjà nulle) —
  // sans effet ici, jamais une erreur.
  _retransGamePhysicalClearPending();
  if (data && data.ok) {
    _retransGamePhysicalSetStatus("", false);
    // La position elle-même est appliquée par "retranscription_init"
    // (évènement séparé, envoyé juste après celui-ci par le serveur) —
    // rien à faire ici de plus que d'effacer le statut "Lecture…". Issue
    // #523, point 2 : garder l'orientation choisie (_rtFlipped) pour CE
    // "retranscription_init"-là seulement — une lecture en cours de partie
    // ne doit jamais remettre l'échiquier à l'endroit si Alain l'avait
    // retourné. Une VRAIE nouvelle retranscription (pas ce chemin) garde,
    // elle, son calcul habituel d'orientation.
    _retransKeepOrientationNextInit = true;
  } else if (data && data.invalid) {
    _retransGamePhysicalSetStatus(t(data.message_key || "position_editor.err_fen_invalide", data.vars || {}), true);
  } else {
    _retransGamePhysicalSetStatus(t("retrans.pos.echiquier_absent"), true);
  }
});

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

// Vérifie si un coup est une promotion SUR L'ÉCHIQUIER DE LA RETRANSCRIPTION
// (_retransChess, jamais _chessInstance — l'échiquier virtuel général d'un
// autre mode, voir _virtIsPromotion dans app.js) : une partie/un exercice en
// cours de retranscription a sa PROPRE position, souvent différente de celle
// (ou de l'absence) de l'échiquier virtuel général (issue #521, point 4).
function _rtIsPromotion(fromAlg, toAlg) {
  if (!_retransChess) return false;
  const moves = _retransChess.moves({ square: fromAlg, verbose: true });
  return moves.some(m => m.to === toAlg && m.flags.includes("p"));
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
      const fromAlg = _coordToAlg(_rtSelected);
      const toAlg   = _coordToAlg(coord);
      const uci = fromAlg + toAlg;
      _rtClearHighlights(); _rtSelected = null; _rtLegalDests = [];
      if (_rtIsPromotion(fromAlg, toAlg)) {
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
  if (_retransKeepOrientationNextInit) {
    // Issue #523, point 2 : lecture physique réussie en cours de partie —
    // garder l'orientation déjà choisie (_rtFlipped inchangé).
    _retransKeepOrientationNextInit = false;
  } else {
    _rtFlipped = (data.mode === "exercice" && data.camp_suggere === "black");
  }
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
  _rtActivateBoard(); _retransRenderHistory(); _retransUpdateTurn(); _retransUpdateCopyBtn();
  _retransGamePhysicalClearPending(); _retransGamePhysicalSetStatus("", false);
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
  _retransRenderHistory(); _retransUpdateTurn(); _retransUpdateCopyBtn();
  // Un coup joué pendant une lecture physique en cours l'annule (le
  // serveur invalide déjà le résultat via son propre jeton) — rien ici ne
  // doit rester affiché comme "en cours".
  _retransGamePhysicalClearPending(); _retransGamePhysicalSetStatus("", false);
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
  _retransRenderHistory(); _retransUpdateTurn(); _retransUpdateCopyBtn();
});

// « Copier » (issue #521, point 5) — à côté du titre "Coups", même motif
// que Finales (finaleCopierPgn/finale_pgn_copie, issue #516) : PGN COMPLET
// de la partie EN COURS, construit côté serveur (_current_pgn,
// retranscription.py — MÊME construction d'en-têtes que l'export réel),
// sans écrire de fichier ni terminer la session. Grisé tant qu'aucun coup
// n'est joué (_retransUpdateCopyBtn, appelé après chaque coup/annulation/
// init — jamais recalculé ici).
function retransCopyPgn() {
  sendAction({ type: "retranscription_copy_pgn" });
}

function _retransUpdateCopyBtn() {
  const btn = document.getElementById("retrans-copy-pgn-btn");
  if (btn) btn.disabled = _retransMoves.length === 0;
}

socket.on("retranscription_pgn_copie", (data) => {
  if (!data || !data.pgn) return;
  const onOk   = () => afficherToast(t("retrans.pgn_copie"), "success");
  const onFail = () => afficherToast(t("position_editor.err_copie"), "warning");
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(data.pgn).then(onOk, () => _copyFenFallback(data.pgn, onOk, onFail));
  } else {
    _copyFenFallback(data.pgn, onOk, onFail);
  }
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
// (voir le gros handler socket.on("app_state") d'app.js), charge le PGN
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

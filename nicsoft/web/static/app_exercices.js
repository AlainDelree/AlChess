/**
 * AlChess — écran Exercices / Drill / Mes lignes / Mes statistiques
 *
 * Extrait de app.js (issue #459, étape 1 du découpage #455/#457).
 * Chargé après app.js dans index.html. `socket` est déclaré dans app.js,
 * connecté à DOMContentLoaded.
 */

// ── Exercices ─────────────────────────────────────────────────────────────────

let _exColor       = "white";
let _exVariete     = 3;
let _exOuvertureId = "";
let _exTab         = "mes-lignes";   // onglet actif : mes-lignes / white / black — "mes-lignes" par défaut à la 1re visite (issue #531), conservé ensuite
let _exMesLignes   = [];        // cache mes lignes perso
let _exOuvertures  = [];        // cache pour re-render au changement d'onglet

// Statistiques Drill/lignes perso (issue #442) — map {source: résumé},
// alimentée par socket.on("app_state") à chaque (ré)affichage de l'écran
// Exercices ; _exBilanData = dernier bilan reçu (exercice_bilan_data) pour
// l'écran "Mes statistiques" ; _exBilanCopie = presse-papiers déjà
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

// Nom affiché d'une ligne personnelle : le groupe seul si ce groupe n'a
// qu'une ligne, sinon "groupe — Ligne N" avec le même numéro que sur sa
// carte "Mes lignes" (ordre d'apparition dans le groupe au sein de
// _exMesLignes) — calcul unique, réutilisé par exRenderMesLignes (carte)
// ET par le nom de ligne affiché en fin de Drill (issue #491), jamais
// recopié.
// Issue #517 : le nom de la ligne (champ facultatif "titre", en-tête PGN
// [Variation "..."]) prime sur "Ligne N" dès qu'il existe, même pour une
// ligne seule dans son groupe — le numéro "Ligne N" d'une ligne SANS nom
// garde toujours le même calcul (position dans siblings, indépendante de
// qui a un nom ou non) : nommer une ligne ne décale jamais les autres.
function _exLigneLabel(o) {
  const group = o.nom || "?";
  const siblings = _exMesLignes.filter(l => (l.nom || "?") === group);
  const idx = siblings.indexOf(o);
  const suffix = o.titre || (siblings.length > 1 ? t("exercices.ligne_n", {n: idx + 1}) : null);
  return suffix ? `${group} — ${suffix}` : group;
}

// Titre traduit d'un exercice/drill (issue #441) : jamais "undefined" ni un
// tiret orphelin — le code ECO n'est préfixé que s'il existe vraiment.
function _exTitre(o) {
  if (o.drill_lignes) {
    // Issue #517 : le nom du sous-groupe s'ajoute après celui du groupe,
    // seulement quand TOUTES les lignes du Drill en viennent (sinon
    // drill_sousgroupe est absent/null, voir drill_sousgroupe_unique côté
    // serveur) — jamais sans drill_groupe, un sous-groupe n'a de sens qu'à
    // l'intérieur d'un seul groupe commun.
    if (o.drill_groupe && o.drill_sousgroupe) {
      return t("exercices.drill_titre_groupe_sousgroupe", {
        groupe: o.drill_groupe, sousgroupe: o.drill_sousgroupe, n: o.drill_lignes,
      });
    }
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
  _exUpdateScrollTopBtn();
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
// puzzle_mode), donc conservé en changeant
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

// Pli/dépli des SOUS-groupes (issue #517) — même mécanisme que ci-dessus,
// mais clé = {nom de groupe brut: {nom de sous-groupe brut: bool}} : ces
// noms ne servent ici que de clés d'objet JS/JSON (jamais un id DOM ni un
// argument onclick, voir _exSubGroupIdToName plus bas pour ça), donc
// aucun besoin de slug — deux groupes différents avec un sous-groupe de
// même nom ne se gênent pas (objets imbriqués séparés par groupe). Clé
// "\u0000non_rangees" (jamais un nom de sous-groupe réel, qui ne peut pas
// contenir ce caractère de contrôle une fois tapé au clavier) pour le
// repli du bloc "Non rangées".
let _exMeslSubCollapsed = {};
try {
  _exMeslSubCollapsed = JSON.parse(localStorage.getItem("niclink_ex_meslignes_sub_collapsed") || "{}") || {};
} catch (e) {
  _exMeslSubCollapsed = {};
}

function _exMeslSaveSubCollapsed() {
  localStorage.setItem("niclink_ex_meslignes_sub_collapsed", JSON.stringify(_exMeslSubCollapsed));
}

const _EX_NON_RANGEES_KEY = "\u0000non_rangees";

// subId (slug [a-zA-Z0-9_-], voir exRenderMesLignes) -> {groupId, group, nom}
// — nom=null pour le bloc "Non rangées" pseudo-sous-groupe (issue #517,
// même pattern que _exGroupIdToName ci-dessus pour les groupes).
let _exSubGroupIdToName = {};

function exToggleSubCollapse(subId) {
  const info = _exSubGroupIdToName[subId];
  if (!info) return;
  const key = info.nom === null ? _EX_NON_RANGEES_KEY : info.nom;
  if (!_exMeslSubCollapsed[info.group]) _exMeslSubCollapsed[info.group] = {};
  const collapsed = !_exMeslSubCollapsed[info.group][key];
  _exMeslSubCollapsed[info.group][key] = collapsed;
  _exMeslSaveSubCollapsed();
  const cards = document.getElementById(`${subId}-cards`);
  const arrow = document.getElementById(`${subId}-arrow`);
  if (cards) cards.style.display = collapsed ? "none" : "";
  if (arrow) {
    arrow.textContent = collapsed ? "▸" : "▾";
    arrow.title = collapsed ? t("exercices.deplier_sousgroupe") : t("exercices.replier_sousgroupe");
  }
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

// ── Ctrl+clic : ouvrir une ligne dans l'import Lichess (issue #486) ─────────
// lichess.org/paste accepte un paramètre "pgn" qui préremplit le formulaire
// d'import (app/controllers/Importer.scala::importGame, route publique
// GET /paste, code source public de lila lu le 22/12/2026) — rien n'est
// importé tant qu'Alain ne clique pas lui-même sur le bouton d'import, dans
// son propre navigateur, avec son propre compte. Aucun jeton nécessaire.

// Échappement PGN d'une valeur d'en-tête (ex. Event) : chess.js (header(),
// vendor/chess.js/chess.min.js) n'échappe rien lui-même — backslash
// d'abord, puis guillemet (ordre important : échapper le guillemet avant
// le backslash doublerait l'échappement du backslash qu'on vient d'y
// ajouter), puis retours à la ligne (jamais plusieurs lignes dans une
// valeur de tag PGN).
function _exPgnEscapeHeaderValue(str) {
  return String(str || "")
    .replace(/\\/g, "\\\\")
    .replace(/"/g, '\\"')
    .replace(/[\r\n]+/g, " ");
}

// Coups UCI complets de la ligne depuis la position initiale — "line"
// (tous les coups, départ inclus) prime sur "init" dès qu'il existe ;
// "init" n'est qu'un repli pour les lignes qui n'ont pas de "line" (même
// règle que _get_book_moves/_finalize_line_stats côté serveur,
// exercices.py) — jamais une concaténation des deux, "init" ne s'ajoute
// pas devant "line" : il n'en est qu'un sous-ensemble (coups de départ
// déjà comptés dedans), voir import_lignes.py.
function _exLignePgnMovesUci(o) {
  if (Array.isArray(o.line) && o.line.length) return o.line;
  return o.init || [];
}

// Construit le texte PGN complet de la ligne (coups en SAN anglais depuis
// la position initiale, résultat "*", en-tête Event/ECO) via chess.js
// (déjà chargé pour l'échiquier virtuel — vendor/chess.js/chess.min.js) —
// null si la ligne est vide ou contient un coup illégal, jamais une
// exception qui remonterait jusqu'à l'appelant.
function _exBuildLignePgn(o, eventName) {
  const movesUci = _exLignePgnMovesUci(o);
  if (!movesUci.length) return null;
  const game = new Chess();
  for (const uci of movesUci) {
    if (typeof uci !== "string" || uci.length < 4) return null;
    const played = game.move({
      from: uci.slice(0, 2), to: uci.slice(2, 4),
      promotion: uci.length >= 5 ? uci[4] : undefined,
    });
    if (!played) return null;
  }
  game.header("Event", _exPgnEscapeHeaderValue(eventName), "Result", "*");
  if (o.eco) game.header("ECO", _exPgnEscapeHeaderValue(o.eco));
  return game.pgn();
}

// Ctrl+clic sur une carte (jamais sur la case à cocher ni les boutons
// Jouer, voir exRenderMesLignes ci-dessous) : ouvre lichess.org/paste avec
// le PGN prérempli — même procédé que le bouton « Analyser sur Lichess »
// des problèmes (_lichessPuzzleAnalyseOnLichess, app_lichess_puzzles.js) :
// adresse fixe en https, contenu encodé, noopener+noreferrer.
function exOuvrirLigneSurLichess(o, eventName) {
  const pgn = _exBuildLignePgn(o, eventName);
  if (!pgn) {
    afficherToast(t("exercices.carte.lichess_import_echec"), "error");
    return;
  }
  const url = "https://lichess.org/paste?pgn=" + encodeURIComponent(pgn);
  window.open(url, "_blank", "noopener,noreferrer");
}

// Position de défilement de la liste "★ Mes lignes" (issue #497) — mise à
// jour en continu tant que #screen-exercices reste visible, PAS capturée au
// moment de la reconstruction (trop tard : un aller-retour par un Drill
// cache #screen-exercices entre-temps — display:none — le temps de la
// session, et un contenu plus court pendant ce laps (#screen-exercice-running)
// peut avoir déjà fait redescendre window.scrollY bien avant qu'on revienne
// à la liste). Défilement de la PAGE (window), pas d'un conteneur interne :
// #screen-exercices porte bien `overflow-y:auto` (main.css) mais `body` n'a
// qu'un `min-height:100vh` (jamais de hauteur bornée) — sans ancêtre à
// hauteur fixe au-dessus, cette règle ne crée donc jamais de barre de
// défilement interne en pratique ; c'est la page elle-même qui défile.
// getComputedStyle (pas style.display) : fiable que la visibilité vienne de
// la feuille de style (état initial) ou d'un style inline posé par app.js.
let _exSavedScrollY = 0;
window.addEventListener("scroll", () => {
  const scr = document.getElementById("screen-exercices");
  if (scr && getComputedStyle(scr).display !== "none") {
    _exSavedScrollY = window.scrollY;
    _exUpdateScrollTopBtn();
  }
}, { passive: true });

// Flèche "remonter en haut" (issue #519) — affichée seulement une fois
// descendu dans la page (_EX_SCROLL_TOP_THRESHOLD), sur les 3 onglets de
// #screen-exercices (même écran, même barre de défilement de la PAGE que
// ci-dessus) ; jamais sur un autre écran (le bouton est un enfant de
// #screen-exercices, voir index.html). Masquée explicitement pendant
// l'overlay "Mes statistiques" (exOpenWeakpoints/exCloseWeakpoints
// ci-dessous), qui reste un enfant de ce même écran affiché par-dessus.
const _EX_SCROLL_TOP_THRESHOLD = 200;

function _exUpdateScrollTopBtn() {
  const btn = document.getElementById("ex-scroll-top-btn");
  if (!btn) return;
  const scr = document.getElementById("screen-exercices");
  const wpScr = document.getElementById("screen-ex-weakpoints");
  const visible = !!(scr && getComputedStyle(scr).display !== "none")
    && !(wpScr && getComputedStyle(wpScr).display !== "none");
  btn.style.display = (visible && window.scrollY > _EX_SCROLL_TOP_THRESHOLD) ? "flex" : "none";
}

function exScrollToTop() {
  window.scrollTo({ top: 0, behavior: "smooth" });
}

// Capture/restitution de la sélection Drill (cases cochées) autour d'une
// reconstruction complète de la liste (retour d'un Drill, remise à zéro) —
// exRenderMesLignes vide et reconstruit tout le DOM à chaque appel. Les
// groupes repliés sont déjà conservés par ailleurs (_exMeslCollapsed,
// persistant en localStorage) — rien à faire pour eux ici.
function _exCaptureSelectionState() {
  const checkedIds = new Set(
    Array.from(document.querySelectorAll(".ex-drill-check:checked")).map(c => c.dataset.id)
  );
  return { checkedIds };
}

function _exRestoreSelectionState(state) {
  if (!state || !state.checkedIds.size) return;
  document.querySelectorAll(".ex-drill-check").forEach(c => {
    if (state.checkedIds.has(c.dataset.id)) c.checked = true;
  });
  document.querySelectorAll(".ex-drill-sub-check").forEach(cb => exDrillUpdateSubCheck(cb.id));
  document.querySelectorAll(".ex-drill-group-check").forEach(cb => exDrillUpdateGroupCheck(cb.id));
  exDrillUpdateCount();
}

// Construit une carte de ligne personnelle — groupId/subId servent à
// retrouver quelle case "tout cocher" mettre à jour (groupe, et
// sous-groupe le cas échéant) ; subId est null pour un groupe affiché à
// plat (sans aucun sous-groupe, issue #517 point 3 : rendu identique à
// avant cette issue dans ce cas).
function _exBuildLigneCard(o, groupId, subId) {
  const card = document.createElement("div");
  card.style.cssText = "background:#16213e; border:1px solid #0f3460; border-radius:8px; padding:12px 14px; margin-bottom:8px; transition:border-color 0.2s;";
  card.onmouseover = () => card.style.borderColor = "#e94560";
  card.onmouseout  = () => card.style.borderColor = "#0f3460";
  card.title = t("exercices.carte.lichess_ctrl_clic");
  const lineLabel = _exLigneLabel(o);
  // Ctrl+clic ouvre la ligne dans l'import Lichess (issue #486) — SAUF
  // sur la case à cocher elle-même (laissée intacte, sinon la case ne
  // se cocherait jamais au Ctrl+clic) ou sur les boutons Jouer (déjà
  // protégés par leur propre stopPropagation ci-dessous, qui empêche
  // même d'atteindre ce gestionnaire). Clic simple : inchangé (sortie
  // immédiate, aucun preventDefault).
  card.onclick = (ev) => {
    if (!ev.ctrlKey) return;
    if (ev.target.closest(".ex-drill-check")) return;
    ev.preventDefault();
    exOuvrirLigneSurLichess(o, lineLabel);
  };
  const nb = (o.line || o.init || []).length;
  const nbInit = (o.init || []).length;
  const initInfo = nbInit ? ` (${t("exercices.depart_n", {n: nbInit})})` : "";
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
  const subAttr = subId ? ` data-subgroup="${subId}"` : "";
  const onchangeChain = subId
    ? `exDrillUpdateSubCheck('${subId}'); exDrillUpdateGroupCheck('${groupId}'); exDrillUpdateCount()`
    : `exDrillUpdateGroupCheck('${groupId}'); exDrillUpdateCount()`;
  card.innerHTML = `
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
      <label style="display:flex; align-items:center; gap:8px; cursor:pointer;">
        <input type="checkbox" class="ex-drill-check" data-id="${o.id}" data-group="${groupId}"${subAttr}
          style="accent-color:#e94560; width:15px; height:15px;"
          onchange="${onchangeChain}">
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
  return card;
}

// Ligne de titre d'un sous-groupe (issue #517, point 3) — même case à
// cocher/flèche/stats qu'un groupe, en plus discret (retrait, taille et
// couleur réduites). sousGroupe = {nom, items} — nom=null pour le bloc
// "Non rangées" (choix fait sur un doute de l'issue : rendu avec le même
// composant qu'un vrai sous-groupe, pour rester cohérent et permettre de
// sélectionner d'un coup toutes les lignes non rangées — voir rapport de
// clôture). subIndex = position dans l'ordre d'affichage de CE groupe,
// utilisé pour construire un id DOM sans jamais dépendre du nom lui-même
// (deux noms différents pourraient donner le même identifiant une fois
// simplifiés — accents, ponctuation).
function _exBuildSousGroupeBlock(group, groupId, sousGroupe, subIndex) {
  const subId = `${groupId}-sg${subIndex}`;
  _exSubGroupIdToName[subId] = { groupId, group, nom: sousGroupe.nom };
  const collapseKey = sousGroupe.nom === null ? _EX_NON_RANGEES_KEY : sousGroupe.nom;
  const collapsed = !!(_exMeslSubCollapsed[group] && _exMeslSubCollapsed[group][collapseKey]);
  const displayName = sousGroupe.nom === null ? t("exercices.sousgroupe.non_rangees") : sousGroupe.nom;

  const wrap = document.createElement("div");
  wrap.style.cssText = "margin:0 0 6px 1.4em;";
  const header = document.createElement("div");
  header.style.cssText = "display:flex; align-items:center; gap:6px; padding:3px 0; cursor:pointer; opacity:0.9;";
  header.title = collapsed ? t("exercices.deplier_sousgroupe") : t("exercices.replier_sousgroupe");
  header.onclick = () => exToggleSubCollapse(subId);
  const groupStatHtml = _exGroupStatsHtml(sousGroupe.items);
  header.innerHTML = `
    <input type="checkbox" id="${subId}" class="ex-drill-sub-check"
      style="accent-color:#e94560; width:14px; height:14px; cursor:pointer;"
      onclick="event.stopPropagation()"
      onchange="exDrillToggleSub('${subId}', this.checked)">
    <span id="${subId}-arrow" style="color:#667; font-size:0.65rem; width:0.9em; display:inline-block; text-align:center; flex:0 0 auto;">${collapsed ? "▸" : "▾"}</span>
    <span style="flex:1; min-width:0; display:flex; flex-wrap:wrap; align-items:baseline; column-gap:0.5em;">
      <span style="font-size:0.76rem; font-weight:600; color:#aab; letter-spacing:0.5px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
        ${esc(displayName)} <span style="color:#556; font-weight:400; font-size:0.7rem;">(${t("exercices.n_lignes", {n: sousGroupe.items.length})})</span>
      </span>
      ${groupStatHtml ? `<span style="color:#8aa; font-weight:400; font-size:0.68rem;">${groupStatHtml}</span>` : ""}
    </span>`;
  wrap.appendChild(header);
  const cardsWrap = document.createElement("div");
  cardsWrap.id = `${subId}-cards`;
  cardsWrap.style.display = collapsed ? "none" : "";
  sousGroupe.items.forEach(o => cardsWrap.appendChild(_exBuildLigneCard(o, groupId, subId)));
  wrap.appendChild(cardsWrap);
  return wrap;
}

function exRenderMesLignes(lignes) {
  const _selState = _exCaptureSelectionState();
  _exMesLignes = lignes;
  _exGroupIdToName = {};
  _exSubGroupIdToName = {};
  const list = document.getElementById("ex-ouvertures-list");
  if (!list) return;
  list.innerHTML = "";
  if (!lignes || lignes.length === 0) {
    list.innerHTML = `<div style="color:#556; text-align:center; padding:30px; line-height:1.8;">
      <div style="font-size:1.1rem; margin-bottom:8px;">${t("exercices.aucune_ligne_perso")}</div>
      <div style="font-size:0.82rem;">${t("exercices.aucune_ligne_perso_aide", {chemin: "~/NicLink/data/mes_lignes/", commande: "python -m nicsoft.exercices.manage"})}</div>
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

    // Issue #517 : sous-groupes facultatifs à l'intérieur du groupe — un
    // groupe sans AUCUNE ligne rangée s'affiche à plat, exactement comme
    // avant cette issue (jamais de titre "Non rangées" dans ce cas).
    const hasSousGroupes = items.some(o => o.sousgroupe);
    if (!hasSousGroupes) {
      items.forEach(o => cardsWrap.appendChild(_exBuildLigneCard(o, groupId, null)));
    } else {
      const bySousGroupe = {};
      items.forEach(o => {
        const key = o.sousgroupe || _EX_NON_RANGEES_KEY;
        if (!bySousGroupe[key]) bySousGroupe[key] = { nom: o.sousgroupe || null, items: [] };
        bySousGroupe[key].items.push(o);
      });
      // Ordre alphabétique des VRAIS sous-groupes, puis "Non rangées" en dernier.
      const nonRangees = bySousGroupe[_EX_NON_RANGEES_KEY];
      const sousNoms = Object.entries(bySousGroupe)
        .filter(([key]) => key !== _EX_NON_RANGEES_KEY)
        .map(([, sg]) => sg)
        .sort((a, b) => a.nom.localeCompare(b.nom));
      const ordered = nonRangees ? [...sousNoms, nonRangees] : sousNoms;
      ordered.forEach((sg, idx) => {
        cardsWrap.appendChild(_exBuildSousGroupeBlock(group, groupId, sg, idx));
      });
    }
    section.appendChild(cardsWrap);
    list.appendChild(section);
  });
  exDrillUpdateCount();
  _exRestoreSelectionState(_selState);
  window.scrollTo(0, _exSavedScrollY);
  _exUpdateScrollTopBtn();
}

function exDrillToggleGroup(groupId, checked) {
  document.querySelectorAll(`.ex-drill-check[data-group="${groupId}"]`).forEach(c => c.checked = checked);
  // Les sous-groupes de CE groupe doivent refléter l'état "tout coché" /
  // "tout décoché" qui vient d'être posé sur leurs lignes (issue #517).
  document.querySelectorAll(".ex-drill-sub-check").forEach(cb => {
    const info = _exSubGroupIdToName[cb.id];
    if (info && info.groupId === groupId) exDrillUpdateSubCheck(cb.id);
  });
  exDrillUpdateCount();
}

function exDrillUpdateGroupCheck(groupId) {
  const checks = document.querySelectorAll(`.ex-drill-check[data-group="${groupId}"]`);
  const checked = Array.from(checks).filter(c => c.checked).length;
  const groupCb = document.getElementById(groupId);
  if (groupCb) { groupCb.checked = checked === checks.length; groupCb.indeterminate = checked > 0 && checked < checks.length; }
}

// Case à cocher d'un sous-groupe (issue #517, point 4) : coche/décoche
// toutes ses lignes, puis répercute sur la case du groupe (état
// "partiellement coché" compris, exDrillUpdateGroupCheck ci-dessus).
function exDrillToggleSub(subId, checked) {
  document.querySelectorAll(`.ex-drill-check[data-subgroup="${subId}"]`).forEach(c => c.checked = checked);
  const info = _exSubGroupIdToName[subId];
  if (info) exDrillUpdateGroupCheck(info.groupId);
  exDrillUpdateCount();
}

function exDrillUpdateSubCheck(subId) {
  const checks = document.querySelectorAll(`.ex-drill-check[data-subgroup="${subId}"]`);
  const checked = Array.from(checks).filter(c => c.checked).length;
  const cb = document.getElementById(subId);
  if (cb) { cb.checked = checked > 0 && checked === checks.length; cb.indeterminate = checked > 0 && checked < checks.length; }
}

function exDrillUpdateCount() {
  const checks = document.querySelectorAll(".ex-drill-check:checked");
  const total  = document.querySelectorAll(".ex-drill-check").length;
  const count  = document.getElementById("ex-drill-count");
  const btn    = document.getElementById("ex-drill-btn");
  if (count) count.textContent = t("exercices.drill_selection", {sel: checks.length, total});
  if (btn)   btn.disabled = checks.length === 0;
  _exRangerUpdateButton();
}

// ── Panneau "Ranger" (sous-groupes, issue #517) ─────────────────────────────
// Le bouton n'est actif que si au moins une ligne est cochée ET que toutes
// les lignes cochées sont du même groupe (point A.1 de l'issue) ; sinon
// grisé, avec la raison au survol.
function _exRangerSelection() {
  const checks = Array.from(document.querySelectorAll(".ex-drill-check:checked"));
  const ids = checks.map(c => c.dataset.id);
  const items = ids.map(id => _exMesLignes.find(l => l.id === id)).filter(Boolean);
  if (!items.length) return { ids: [], groupe: null, items: [] };
  const groupes = new Set(items.map(l => l.nom || "?"));
  return { ids, groupe: groupes.size === 1 ? [...groupes][0] : null, items };
}

function _exRangerUpdateButton() {
  const btn = document.getElementById("ex-drill-ranger-btn");
  if (!btn) return;
  const { ids, groupe } = _exRangerSelection();
  btn.disabled = !ids.length || groupe === null;
  btn.title = !ids.length
    ? t("exercices.ranger.raison_aucune")
    : (groupe === null ? t("exercices.ranger.raison_groupes_differents") : "");
}

let _exRangerIds = [];

function exOuvrirRangerPanel() {
  const { ids, groupe, items } = _exRangerSelection();
  if (!ids.length || groupe === null) return;
  _exRangerIds = ids;
  const input = document.getElementById("ex-ranger-input");
  if (input) input.value = "";
  // Sous-groupes déjà existants de CE groupe (hors "Non rangées"), à
  // choisir d'un clic — ordre alphabétique (point 2 de l'issue).
  const existants = [...new Set(
    _exMesLignes.filter(l => (l.nom || "?") === groupe && l.sousgroupe).map(l => l.sousgroupe)
  )].sort((a, b) => a.localeCompare(b));
  const wrap = document.getElementById("ex-ranger-existants");
  if (wrap) {
    wrap.innerHTML = "";
    existants.forEach(nom => {
      const b = document.createElement("button");
      b.className = "btn";
      b.style.cssText = "flex:0 0 auto; width:auto; margin:0; background:#16213e; color:#e0e0e0; border:1px solid #0f3460;";
      b.textContent = nom;
      b.onclick = () => exRangerValider(nom);
      wrap.appendChild(b);
    });
  }
  // "Retirer du sous-groupe" seulement si au moins une ligne cochée est
  // déjà rangée (point 2 de l'issue).
  const retirerBtn = document.getElementById("ex-ranger-retirer-btn");
  if (retirerBtn) retirerBtn.style.display = items.some(l => l.sousgroupe) ? "" : "none";
  document.getElementById("ex-ranger-overlay").classList.add("open");
  setTimeout(() => input?.focus(), 50);
}

function exRangerFermer() {
  document.getElementById("ex-ranger-overlay").classList.remove("open");
}

// nomForce : nom choisi d'un clic sur un sous-groupe déjà existant — sinon
// le contenu du champ texte (curseur dedans, Entrée valide, voir le
// gestionnaire "keydown" délégué plus bas).
function exRangerValider(nomForce) {
  const input = document.getElementById("ex-ranger-input");
  const nom = (nomForce !== undefined ? nomForce : (input?.value || "")).trim();
  if (!nom) return;
  _exRangerEnvoyer(nom);
}

function exRangerRetirer() {
  _exRangerEnvoyer(null);
}

function _exRangerEnvoyer(sousgroupe) {
  const ids = _exRangerIds;
  exRangerFermer();
  // Décoche immédiatement ces lignes (point 2 de l'issue, "pour enchaîner
  // avec le lot suivant") — la liste sera redessinée au même endroit par
  // la réponse "app_state" qui suit (socket.on("app_state") existant,
  // app.js), en conservant cet état décoché : exRenderMesLignes capture
  // toujours la sélection depuis le DOM AVANT de reconstruire, voir
  // _exCaptureSelectionState.
  document.querySelectorAll(".ex-drill-check").forEach(c => {
    if (ids.includes(c.dataset.id)) c.checked = false;
  });
  document.querySelectorAll(".ex-drill-sub-check").forEach(cb => exDrillUpdateSubCheck(cb.id));
  document.querySelectorAll(".ex-drill-group-check").forEach(cb => exDrillUpdateGroupCheck(cb.id));
  exDrillUpdateCount();
  socket.emit("exercice_sousgroupe_set", { ligne_ids: ids, sousgroupe });
}

// Entrée dans le champ de nom = valider (délégué, pas besoin que l'élément
// existe déjà au moment où ce script s'exécute).
document.addEventListener("keydown", (e) => {
  if (!e.target || e.target.id !== "ex-ranger-input") return;
  if (e.key === "Enter") { e.preventDefault(); exRangerValider(); }
});

socket.on("exercice_sousgroupe_error", (data) => {
  const code = data && data.code;
  const msg = code === "nom_invalide"
    ? t("exercices.ranger.erreur_nom")
    : t("exercices.ranger.erreur_selection");
  afficherToast(msg, "error");
});

// Case « Jouer en priorité les lignes ratées » (issue #443) — décochée par
// défaut, mémorisée côté serveur dans data/config.json (drill_prioritize_missed,
// issue #478 — remplace l'ancien localStorage : lié à l'adresse complète de la
// page, port compris, qui peut changer d'un lancement d'AlChess à l'autre).
// Valeur réelle reçue à chaque arrivée sur l'écran Exercices, voir
// socket.on("app_state") plus bas.
let _exDrillPrioritizeMissed = false;

function exDrillSavePrioritizePref(checked) {
  _exDrillPrioritizeMissed = !!checked;
  socket.emit("config_save", { drill_prioritize_missed: _exDrillPrioritizeMissed });
}

// Case « Jouer en priorité les lignes jamais jouées » (issue #449) —
// indépendante de la précédente, combinable avec elle ; même mécanisme de
// mémorisation côté serveur (issue #478).
let _exDrillPrioritizeNew = false;

function exDrillSavePrioritizeNewPref(checked) {
  _exDrillPrioritizeNew = !!checked;
  socket.emit("config_save", { drill_prioritize_new: _exDrillPrioritizeNew });
}

// Initialise les 2 checkboxes depuis les valeurs courantes (reçues du serveur
// à chaque arrivée sur l'écran Exercices, voir socket.on("app_state")
// ci-dessous) — même pattern que _virtInitLegalCheckbox.
function _exDrillInitPrioritizeCheckbox() {
  const chk = document.getElementById("ex-drill-priorite");
  if (chk) chk.checked = _exDrillPrioritizeMissed;
  const chkNew = document.getElementById("ex-drill-priorite-neuves");
  if (chkNew) chkNew.checked = _exDrillPrioritizeNew;
}

// Gestionnaire propre à cet écran (issue #478) — app.js appelle déjà
// _exDrillInitPrioritizeCheckbox() dans son propre socket.on("app_state"),
// mais avant que les 2 réglages serveur ci-dessus ne soient connus ; celui-ci,
// chargé après app.js, s'exécute ensuite et a le dernier mot sur l'état réel
// des cases. Valeur absente de l'évènement (ex. app_state d'un autre écran,
// ou champ non envoyé) : on garde la valeur en cours, jamais de remise à
// zéro implicite.
socket.on("app_state", (data) => {
  if (!data || data.state !== "exercices") return;
  if (typeof data.drill_prioritize_missed === "boolean") _exDrillPrioritizeMissed = data.drill_prioritize_missed;
  if (typeof data.drill_prioritize_new === "boolean") _exDrillPrioritizeNew = data.drill_prioritize_new;
  _exDrillInitPrioritizeCheckbox();
});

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
  // Issue #499 : simple repli par défaut côté serveur pour une ligne SANS
  // camp_suggere enregistré (même défaut qu'avant cette issue) — le camp
  // réellement joué à chaque passage suit désormais la ligne tirée, jamais
  // ce seul camp pour toute la session ; jamais recalculé ici après le
  // lancement (DrillSession, nicsoft/modes/exercices/exercices.py).
  const camp = firstLigne?.camp_suggere || "white";
  // État réel des 2 cases au moment du lancement (issue #478) — lu
  // directement dans le DOM plutôt que les variables mises en cache, qui
  // restent toujours synchronisées par ailleurs (onchange).
  const chkMissed = document.getElementById("ex-drill-priorite");
  const chkNew    = document.getElementById("ex-drill-priorite-neuves");
  sendAction({
    type: "start_drill", ligne_ids: ids, human_color: camp, variete: ids.length,
    prioritize_missed: chkMissed ? chkMissed.checked : _exDrillPrioritizeMissed,
    prioritize_new:    chkNew    ? chkNew.checked    : _exDrillPrioritizeNew,
  });
}

// ── Écran "Mes statistiques" (issue #442) ──────────────────────────────────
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
  _exUpdateScrollTopBtn();
}

function exCloseWeakpoints() {
  const scr = document.getElementById("screen-ex-weakpoints");
  if (scr) scr.style.display = "none";
  _exUpdateScrollTopBtn();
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
        <button class="btn" style="margin:0; padding:4px 8px; font-size:0.72rem; background:#5a2a2a; color:#fff;"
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
// position (réutilise _exMiniBoardSvg, plus haut dans ce fichier).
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
  // plus haut dans ce fichier.
  resetBtn.style.cssText = "display:inline-flex; align-items:center; justify-content:center; flex:0 0 auto; width:auto; margin:0; padding:0.2em 0.4em; font-size:0.85rem; line-height:1; background:#5a2a2a; color:#fff;";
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

let _exHumanColor = "w";  // couleur du joueur humain pour LE PASSAGE EN COURS
// true pendant un Drill (exercice_init avec o.drill_lignes) — conditionne
// l'affichage du nom de la ligne tirée en fin de ligne (issue #491) ; une
// ligne seule ou une ouverture du catalogue affiche déjà son nom pendant
// toute la session, rien à faire pour elles.
let _exIsDrill = false;

// Pose _exHumanColor/_exBoardFlipped/le nom "Vous (Blancs/Noirs)" d'après le
// camp reçu du serveur (issue #499 : SEULE source, jamais recalculé ici à
// partir d'une ligne mise en cache) — appelée par "exercice_init" (début de
// session) ET "exercice_wait_position" (chaque passage, un Drill mélangeant
// des lignes Blancs/Noirs changeant alors de camp d'un passage à l'autre).
// `campStr` absent (évènement sans ce champ) : ne change rien, jamais de
// remise à zéro implicite.
function _exApplyHumanColor(campStr) {
  if (campStr !== "white" && campStr !== "black") return;
  _exHumanColor   = campStr === "black" ? "b" : "w";
  _exBoardFlipped = campStr === "black";
  const botEl = document.getElementById("ex-player-bottom");
  if (botEl) botEl.textContent = campStr === "white" ? t("exercices.vous_blancs") : t("exercices.vous_noirs");
}

// Compteurs du Drill en cours (issue #519) — `progress` = {played, seen,
// total} venu du serveur (DrillSession._drill_progress, seule source :
// jamais recalculé ici), ou null/undefined hors Drill (ligne seule,
// catalogue) pour masquer le bloc. Le pourcentage est arrondi vers le bas
// (Math.floor), pour n'afficher 100 % que si TOUTES les lignes ont été
// vues — calcul client, seuls les comptes bruts viennent du serveur.
function _exUpdateDrillProgress(progress) {
  const box = document.getElementById("ex-run-drill-progress");
  if (!box) return;
  if (!progress) { box.style.display = "none"; return; }
  box.style.display = "";
  const played = progress.played || 0;
  const seen   = progress.seen   || 0;
  const total  = progress.total  || 0;
  const pct    = total > 0 ? Math.floor((seen * 100) / total) : 0;
  const playedEl = document.getElementById("ex-run-drill-played");
  const seenEl   = document.getElementById("ex-run-drill-seen");
  if (playedEl) {
    playedEl.textContent = played === 1
      ? t("exercices.drill_progress.ligne_jouee", {n: played})
      : t("exercices.drill_progress.lignes_jouees", {n: played});
  }
  if (seenEl) {
    seenEl.textContent = total === 1
      ? t("exercices.drill_progress.ligne_vue", {seen, total, pct})
      : t("exercices.drill_progress.lignes_vues", {seen, total, pct});
  }
}

// ── Courbe des erreurs de la séance de Drill (issue #541) ──────────────────
// Ouverte à la demande (jamais automatiquement) depuis l'écran Drill en
// cours (séance EN COURS) ou depuis "Mes statistiques" (DERNIÈRE séance
// terminée) — même panneau, mêmes données, demandées à chaque ouverture
// (exercice_drill_curve_get/_data, jamais mises en cache côté client : le
// serveur reste la seule source, voir game_manager_modes.exercices).
function exCourbeErreursOuvrir() {
  document.getElementById("ex-drill-curve-overlay").classList.add("open");
  socket.emit("exercice_drill_curve_get", {});
}

function exCourbeErreursFermer() {
  document.getElementById("ex-drill-curve-overlay").classList.remove("open");
}

socket.on("exercice_drill_curve_data", (data) => {
  _exRenderCourbeErreurs((data && data.points) || []);
  _exRenderCourbeDetailLignes((data && data.line_points) || []);
});

// SVG construit à la main (pas de bibliothèque de graphique) — un point par
// ligne TERMINÉE de la séance (jamais la ligne en cours, qui n'a pas encore
// de point, voir DrillSession._on_drill_line_result) : abscisse = numéro de
// la ligne dans la séance, ordonnée = part de coups ratés sur cette ligne
// (wrong/total, 0 si la ligne n'a aucun coup humain). Tendance lissée =
// moyenne mobile sur une fenêtre adaptée au nombre de lignes (3 à 15), pour
// rester lisible aussi bien à 10 qu'à 200 lignes.
function _exRenderCourbeErreurs(points) {
  const chartEl = document.getElementById("ex-drill-curve-chart");
  const emptyEl = document.getElementById("ex-drill-curve-empty");
  const legEl   = document.getElementById("ex-drill-curve-legende");
  if (!chartEl) return;
  const n = points.length;
  if (!n) {
    chartEl.innerHTML = "";
    if (legEl) legEl.textContent = "";
    if (emptyEl) emptyEl.style.display = "block";
    return;
  }
  if (emptyEl) emptyEl.style.display = "none";

  const fractions = points.map(p => (p.total > 0 ? p.wrong / p.total : 0));
  const windowSize = Math.min(15, Math.max(3, Math.round(n / 10)));
  const trend = fractions.map((_, i) => {
    const start = Math.max(0, i - windowSize + 1);
    const slice = fractions.slice(start, i + 1);
    return slice.reduce((a, b) => a + b, 0) / slice.length;
  });

  const W = 600, H = 220, padL = 32, padR = 10, padT = 10, padB = 22;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const xAt = (i) => padL + (n === 1 ? plotW / 2 : (plotW * i) / (n - 1));
  const yAt = (frac) => padT + plotH * (1 - Math.min(1, Math.max(0, frac)));

  let svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" `
    + `style="width:100%; height:auto; display:block; background:#0f1f33; border-radius:6px;">`;
  [0, 0.5, 1].forEach((f) => {
    const gy = yAt(f);
    svg += `<line x1="${padL}" y1="${gy.toFixed(1)}" x2="${W - padR}" y2="${gy.toFixed(1)}" stroke="#2a3a4a" stroke-width="0.5"/>`;
    svg += `<text x="${padL - 4}" y="${(gy + 3).toFixed(1)}" text-anchor="end" font-size="8" fill="#8aa">${Math.round(f * 100)}%</text>`;
  });
  // Lien fin entre les points réels, sous la tendance et les marqueurs.
  const rawPath = fractions.map((f, i) => `${i === 0 ? "M" : "L"} ${xAt(i).toFixed(1)} ${yAt(f).toFixed(1)}`).join(" ");
  svg += `<path d="${rawPath}" fill="none" stroke="#556" stroke-width="1" opacity="0.6"/>`;
  // Tendance lissée, bien visible, au-dessus du lien fin.
  const trendPath = trend.map((f, i) => `${i === 0 ? "M" : "L"} ${xAt(i).toFixed(1)} ${yAt(f).toFixed(1)}`).join(" ");
  svg += `<path d="${trendPath}" fill="none" stroke="#2196f3" stroke-width="2.2" opacity="0.9"/>`;
  // Marqueurs : vert = ligne sans faute, rouge = au moins un coup raté.
  fractions.forEach((f, i) => {
    const color = points[i].flawless ? "#4caf50" : "#e94560";
    svg += `<circle cx="${xAt(i).toFixed(1)}" cy="${yAt(f).toFixed(1)}" r="2.6" fill="${color}"/>`;
  });
  // Graduations de l'axe des lignes — espacées pour rester lisibles même à
  // 200 lignes (une sur ~10, plus toujours la dernière).
  const tickEvery = Math.max(1, Math.ceil(n / 10));
  for (let i = 0; i < n; i += tickEvery) {
    svg += `<text x="${xAt(i).toFixed(1)}" y="${H - 6}" text-anchor="middle" font-size="7" fill="#8aa">${i + 1}</text>`;
  }
  if ((n - 1) % tickEvery !== 0) {
    svg += `<text x="${xAt(n - 1).toFixed(1)}" y="${H - 6}" text-anchor="middle" font-size="7" fill="#8aa">${n}</text>`;
  }
  svg += `</svg>`;
  chartEl.innerHTML = svg;

  if (legEl) {
    const flawlessCount = points.filter(p => p.flawless).length;
    legEl.textContent = n === 1
      ? t("exercices.courbe.legende_une", {flawless: flawlessCount})
      : t("exercices.courbe.legende", {n, flawless: flawlessCount});
  }
}

// Détail par ligne, sous la courbe (issue #542) — `linePoints` = un point
// {key, flawless} par ligne COMPTÉE terminée, dans l'ordre réel de la
// séance (même source que les points de la courbe ci-dessus, voir
// DrillSession._on_drill_line_result/_record_drill_line_point) : regroupés
// ici par clé "source", dans l'ordre de 1re apparition de chaque ligne —
// ses passages restent numérotés DANS CETTE LIGNE (1, 2, 3…), jamais le
// numéro global de la séance. Nom résolu via _exMesLignes/_exLigneLabel,
// même calcul unique que la révélation de fin de ligne (issue #491) —
// repli sur la clé brute si la ligne a été supprimée de "Mes lignes"
// depuis (cas rare, choix le plus simple). Lignes ratées au moins une
// fois en premier (tri stable : ordre de 1re apparition conservé au sein
// de chaque sous-groupe).
function _exRenderCourbeDetailLignes(linePoints) {
  const wrapEl   = document.getElementById("ex-drill-curve-detail-wrap");
  const detailEl = document.getElementById("ex-drill-curve-detail");
  if (!detailEl) return;
  if (!linePoints.length) {
    detailEl.innerHTML = "";
    if (wrapEl) wrapEl.style.display = "none";
    return;
  }
  if (wrapEl) wrapEl.style.display = "";

  const order = [];
  const byKey = {};
  linePoints.forEach((p) => {
    const key = p.key;
    if (!key) return;
    if (!byKey[key]) { byKey[key] = []; order.push(key); }
    byKey[key].push(!!p.flawless);
  });

  const rows = order.map((key) => {
    const passages = byKey[key];
    const ligne = _exMesLignes.find(l => l.source === key);
    return {
      label:  ligne ? _exLigneLabel(ligne) : key,
      passages,
      missed: passages.some(ok => !ok),
    };
  });
  // Tri stable : conserve l'ordre de 1re apparition au sein de chaque
  // sous-groupe (ratées d'abord, puis sans faute).
  rows.sort((a, b) => (a.missed === b.missed) ? 0 : (a.missed ? -1 : 1));

  let html = "";
  rows.forEach((row) => {
    html += `<div style="margin:0.4rem 0; padding:0.3rem 0; border-top:1px solid #9ab;">`;
    html += `<div style="font-size:0.82rem; margin-bottom:0.25rem;"><b>${esc(row.label)}</b></div>`;
    html += `<div style="display:flex; flex-wrap:wrap; gap:3px;">`;
    row.passages.forEach((ok, i) => {
      const bg    = ok ? "#2e7d32" : "#5a2a2a";
      const sym   = ok ? "✓" : "✗";
      const title = ok
        ? t("exercices.courbe.detail_passage_ok", {n: i + 1})
        : t("exercices.courbe.detail_passage_rate", {n: i + 1});
      html += `<span title="${esc(title)}" style="display:inline-flex; align-items:center; `
        + `justify-content:center; min-width:1.7em; height:1.4em; padding:0 2px; border-radius:3px; `
        + `font-size:0.62rem; font-weight:bold; background:${bg}; color:#fff;">${esc(String(i + 1))}${sym}</span>`;
    });
    html += `</div></div>`;
  });
  detailEl.innerHTML = html;
}

socket.on("exercice_init", (data) => {
  _exLaunching = false;
  // Efface le feedback résiduel d'un exercice précédent (ex. erreur "livre
  // introuvable" ou message de fin de ligne, tous deux affichés sans
  // disparition automatique — duration 0) : sinon il reste visible au
  // retour dans un nouvel exercice même une fois la cause corrigée.
  const fbReset = document.getElementById("ex-feedback");
  if (fbReset) { fbReset.style.display = "none"; fbReset.textContent = ""; }
  exHideLineDoneCheck();
  // Retourner l'échiquier selon le camp du 1er passage (issue #499 : celui
  // de la ligne déjà tirée côté serveur pour un Drill — jamais un camp
  // "par défaut" de toute la session qui mélangerait Blancs et Noirs).
  _exApplyHumanColor(data.human_color);
  // Cacher spinner, montrer échiquier
  const spinner = document.getElementById("ex-spinner");
  const wrapper = document.getElementById("ex-board-wrapper");
  if (spinner) spinner.style.display = "none";
  if (wrapper) wrapper.style.display = "flex";
  const btnContinuer = document.getElementById("ex-btn-continuer");
  if (btnContinuer) btnContinuer.style.display = "none";
  exBuildBoard();
  const o = data.ouverture;
  _exIsDrill = !!o.drill_lignes;
  // Compteurs du Drill (issue #519) — affichés à zéro dès le début du
  // Drill, masqués pour une ligne seule/le catalogue (data.drill_progress
  // absent dans ces cas, voir _run_exercice/_run_drill côté serveur).
  _exUpdateDrillProgress(_exIsDrill ? data.drill_progress : null);
  // Bouton « Recommencer cette ligne (non comptée) » — Drill uniquement
  // (issue #493), jamais pour une ligne jouée seule ni le catalogue
  // d'ouvertures (_exIsDrill, posé juste au-dessus).
  const btnRetrySame = document.getElementById("ex-btn-retry-same");
  if (btnRetrySame) btnRetrySame.style.display = _exIsDrill ? "block" : "none";
  const nomEl = document.getElementById("ex-run-nom");
  if (nomEl) nomEl.textContent = _exTitre(o);
  const varEl = document.getElementById("ex-run-variete");
  if (varEl) varEl.textContent = t("exercices.variete_n", {n: data.variete});
  const topEl = document.getElementById("ex-player-top");
  if (topEl) topEl.textContent = t("exercices.adversaire_livre");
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
  // Issue #491 : une nouvelle ligne de Drill démarre (tirage suivant ou
  // recommencement) — effacer le nom de la ligne précédente, affiché
  // seulement entre sa fin et le début de celle-ci. Jamais touché hors
  // Drill : la zone contient alors la description de l'ouverture/ligne
  // seule, affichée pendant toute la session (exercice_init).
  if (_exIsDrill) {
    const infoElReset = document.getElementById("ex-run-info");
    if (infoElReset) infoElReset.textContent = "";
  }
  const btnContinuer = document.getElementById("ex-btn-continuer");
  if (btnContinuer) btnContinuer.style.display = "none";
  // Issue #499 : le camp de CE passage (suit la ligne tirée côté serveur
  // pour un Drill) — posé AVANT exRenderBoard ci-dessous, dans ce même
  // gestionnaire synchrone, pour qu'aucun repaint intermédiaire ne montre
  // encore l'ancien sens de l'échiquier.
  _exApplyHumanColor(data.human_color);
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
  // Compteurs du Drill (issue #519) — mis à jour dès la fin de la ligne
  // (data.drill_progress absent hors Drill, voir _play_line_loop côté
  // serveur, _finalize_line_stats/_on_line_completed).
  _exUpdateDrillProgress(_exIsDrill ? data.drill_progress : null);
  // Issue #491 : à la fin d'une ligne de Drill, révéler (seulement
  // maintenant — jamais avant, voir server-side _drill_line_source)
  // le nom de la ligne tirée, pour ne pas influencer Alain pendant la
  // ligne. Même nom/numéro que sur la carte "Mes lignes" (_exLigneLabel,
  // calcul partagé) + sa description si elle existe. Reste affiché
  // jusqu'au début de la ligne suivante (exercice_wait_position).
  if (_exIsDrill && data.drill_line_source) {
    const ligne = _exMesLignes.find(l => l.source === data.drill_line_source);
    const infoEl = document.getElementById("ex-run-info");
    if (infoEl && ligne) {
      const desc = _exLineDesc(ligne);
      infoEl.innerHTML = `<b>${esc(_exLigneLabel(ligne))}</b>` + (desc ? `<br>${esc(desc)}` : "");
    }
  }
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
  // Passage recommencé via « Recommencer cette ligne (non comptée) »
  // (issue #493) : le bilan s'affiche comme d'habitude, avec cette mention
  // en plus — rien n'a été écrit dans les statistiques pour ce passage.
  if (bilan.uncounted) {
    html += `<span style="color:#ff9800;">${esc(t("exercices.bilan_ligne.non_compte"))}</span><br>`;
  }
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

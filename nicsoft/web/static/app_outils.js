/**
 * AlChess — écran Outils Exercices (import PGN, SAN→UCI, ajout/modification
 * d'ouvertures, explorateur Polyglot, import ECO Lichess, màj ECO Wikipedia)
 *
 * Extrait de app.js (issue #463, étape 3 du découpage #457/#459/#462).
 * Chargé après app_retranscription.js dans index.html. `socket` est déclaré
 * dans app.js, connecté à DOMContentLoaded.
 */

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

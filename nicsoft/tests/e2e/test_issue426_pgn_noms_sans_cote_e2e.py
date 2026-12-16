"""
nicsoft/tests/e2e/test_issue426_pgn_noms_sans_cote_e2e.py — AlChess

Issue #426, point 2 : le PGN d'analyse téléchargé (en-têtes White/Black et
nom de fichier) et la sauvegarde dans la bibliothèque NicLink
(sauvegarderNicLink) ne doivent plus contenir la cote entre parenthèses
que `_lichessRatingSuffix()` (app.js) ajoute au nom affiché à l'écran
(player-top-name/player-bottom-name) — seuls WhiteElo/BlackElo la portent.
L'affichage à l'écran lui-même (modales, rv-game-info...) n'est jamais
touché, voir `_stripRatingSuffix()` dans app.js, appliquée seulement par
`telechargerPgn()`/`sauvegarderNicLink()` juste avant d'utiliser le nom
comme en-tête/nom de fichier.

Même patron que test_issue421_pgn_eval_clock_e2e.py / #424 pour atteindre
l'écran de revue sans moteur/réseau réel : simulation directe de
`_reviewSetTopBottomNames()` (jamais un vrai PGN Lichess téléchargé) pour
contrôler exactement le texte affiché, orientation réelle de l'échiquier
respectée (`_reviewWhiteBlackFromTopBottom()`, déjà couvert par #345,
non dupliqué ici).

Page/session socket.io PARTAGÉES entre tous les tests e2e (fixture `page`,
session-scoped) : chaque test restaure l'état de base avant de rendre la
main.
"""
import io

import chess.pgn
import pytest

pytestmark = pytest.mark.slow

_TELECHARGER_CAPTURE_JS = """
async () => {
  const origCreate = URL.createObjectURL;
  const origRevoke = URL.revokeObjectURL;
  const origClick  = HTMLAnchorElement.prototype.click;
  let blob = null, filename = null;
  URL.createObjectURL = (b) => { blob = b; return "blob:captured-issue426"; };
  URL.revokeObjectURL = () => {};
  HTMLAnchorElement.prototype.click = function() { filename = this.download; };
  try {
    await telechargerPgn();
    return { text: blob ? await blob.text() : null, filename };
  } finally {
    URL.createObjectURL = origCreate;
    URL.revokeObjectURL = origRevoke;
    HTMLAnchorElement.prototype.click = origClick;
  }
}
"""

_SAUVEGARDER_CAPTURE_JS = """
() => {
  const orig = socket.emit;
  let captured = null;
  socket.emit = function(name, data) {
    if (name === "save_pgn_externe") { captured = data; return; }
    return orig.apply(this, arguments);
  };
  try {
    sauvegarderNicLink();
  } finally {
    socket.emit = orig;
  }
  return captured;
}
"""


def _read_pgn(text):
    game = chess.pgn.read_game(io.StringIO(text))
    assert game is not None, f"PGN non relu par python-chess :\n{text}"
    return game


def _charger_pgn_colle(page, pgn):
    page.locator("button.menu-btn-analyse").click()
    page.wait_for_selector("#panel-gameover", state="visible", timeout=5000)
    page.locator("#panel-gameover button[data-action=\"toggle_coller_pgn\"]").click()
    page.locator("#coller-pgn-input").fill(pgn)
    page.locator("button[data-action=\"charger_pgn_colle\"]").click()
    page.wait_for_selector("#btn-review-prev:not([disabled])", timeout=5000)


def _retour_menu(page):
    page.locator("#panel-gameover button[data-action=\"back_menu\"]").click()
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _reset_state(page):
    page.evaluate(
        """() => {
            reviewFens = []; reviewMoves = []; reviewIdx = 0;
            _reviewPgnHeaders = {};
            _gameMode = '';
            _gameSource = 'niclink';
            if (_boardFlipped) { flipBoard(); }
        }"""
    )


_PGN_SIMPLE = "1. e4 e5 2. Nf3 Nc6"


# ═══════════════════════════════════════════════════════════════════════
# 1. Nom affiché AVEC cote ("Joueur (1651)") -> en-tête/nom de fichier
#    SANS cote, affichage à l'écran inchangé.
# ═══════════════════════════════════════════════════════════════════════

def test_telecharger_pgn_retire_la_cote_des_entetes_et_du_fichier(at_menu):
    _charger_pgn_colle(at_menu, _PGN_SIMPLE)
    at_menu.evaluate(
        "() => _reviewSetTopBottomNames('Athanatos123 (1651)', 'Antoniods1959 (1606)')"
    )
    # L'affichage à l'écran garde la cote (jamais modifié par cette issue).
    noms_ecran = at_menu.evaluate(
        "() => ({top: document.getElementById('player-top-name').textContent, "
        "bottom: document.getElementById('player-bottom-name').textContent})"
    )
    assert "(1651)" in noms_ecran["top"] or "(1651)" in noms_ecran["bottom"]

    result = at_menu.evaluate(
        "() => { document.getElementById('gameover-result').textContent = '1-0'; return true; }"
    )
    captured = at_menu.evaluate(_TELECHARGER_CAPTURE_JS)
    assert captured["text"], "telechargerPgn() n'a produit aucun Blob"
    game = _read_pgn(captured["text"])
    assert game.headers["White"] == "Athanatos123"
    assert game.headers["Black"] == "Antoniods1959"
    assert "(1651)" not in captured["filename"]
    assert "(1606)" not in captured["filename"]
    assert captured["filename"] == "Athanatos123_vs_Antoniods1959_analyse.pgn"

    # L'affichage à l'écran n'a pas changé entre-temps.
    noms_ecran_apres = at_menu.evaluate(
        "() => ({top: document.getElementById('player-top-name').textContent, "
        "bottom: document.getElementById('player-bottom-name').textContent})"
    )
    assert noms_ecran_apres == noms_ecran

    _reset_state(at_menu)
    _retour_menu(at_menu)


def test_sauvegarder_niclink_retire_la_cote(at_menu):
    _charger_pgn_colle(at_menu, _PGN_SIMPLE)
    at_menu.evaluate(
        "() => _reviewSetTopBottomNames('Athanatos123 (1651)', 'Antoniods1959 (1606)')"
    )
    at_menu.evaluate(
        "() => { document.getElementById('gameover-result').textContent = '1-0'; return true; }"
    )
    captured = at_menu.evaluate(_SAUVEGARDER_CAPTURE_JS)
    assert captured is not None, "sauvegarderNicLink() n'a pas émis save_pgn_externe"
    assert captured["white"] == "Athanatos123"
    assert captured["black"] == "Antoniods1959"

    _reset_state(at_menu)
    _retour_menu(at_menu)


# ═══════════════════════════════════════════════════════════════════════
# 2. Non-régression : nom déjà sans cote -> inchangé (en-tête ET fichier).
# ═══════════════════════════════════════════════════════════════════════

def test_telecharger_pgn_nom_sans_cote_inchange(at_menu):
    _charger_pgn_colle(at_menu, _PGN_SIMPLE)
    at_menu.evaluate("() => _reviewSetTopBottomNames('Alain', 'Jessica')")
    at_menu.evaluate(
        "() => { document.getElementById('gameover-result').textContent = '1-0'; return true; }"
    )
    captured = at_menu.evaluate(_TELECHARGER_CAPTURE_JS)
    game = _read_pgn(captured["text"])
    assert game.headers["White"] == "Alain"
    assert game.headers["Black"] == "Jessica"
    assert captured["filename"] == "Alain_vs_Jessica_analyse.pgn"

    _reset_state(at_menu)
    _retour_menu(at_menu)


def test_sauvegarder_niclink_nom_sans_cote_inchange(at_menu):
    _charger_pgn_colle(at_menu, _PGN_SIMPLE)
    at_menu.evaluate("() => _reviewSetTopBottomNames('Alain', 'Jessica')")
    at_menu.evaluate(
        "() => { document.getElementById('gameover-result').textContent = '1-0'; return true; }"
    )
    captured = at_menu.evaluate(_SAUVEGARDER_CAPTURE_JS)
    assert captured["white"] == "Alain"
    assert captured["black"] == "Jessica"

    _reset_state(at_menu)
    _retour_menu(at_menu)

"""
nicsoft/tests/e2e/test_issue424_pgn_variations_e2e.py — AlChess

Issue #424 : variantes des coups fautifs dans le PGN d'analyse téléchargé,
bout en bout côté navigateur (nicsoft/web/static/app.js::telechargerPgn(),
désormais un aller-retour socket.io vers le vrai serveur de test —
pgn_manager.build_review_pgn(), aucun moteur réel). Même chemin que
test_issue421_pgn_eval_clock_e2e.py pour atteindre l'écran de revue :
menu « Analyse » → « Coller PGN », puis simulation de "analyse_coup" avec
des "lines" fournies à la main (jamais un vrai calcul moteur).

Page/session socket.io PARTAGÉES entre tous les tests e2e (fixture `page`,
session-scoped) : chaque test restaure l'état de base avant de rendre la
main, comme le reste de la suite.
"""
import io

import chess.pgn
import pytest

pytestmark = pytest.mark.slow

_DOWNLOAD_CAPTURE_JS = """
async () => {
  const origCreate = URL.createObjectURL;
  const origRevoke = URL.revokeObjectURL;
  const origClick  = HTMLAnchorElement.prototype.click;
  let blob = null;
  URL.createObjectURL = (b) => { blob = b; return "blob:captured-issue424"; };
  URL.revokeObjectURL = () => {};
  HTMLAnchorElement.prototype.click = function() {};
  try {
    await telechargerPgn();
    return blob ? await blob.text() : null;
  } finally {
    URL.createObjectURL = origCreate;
    URL.revokeObjectURL = origRevoke;
    HTMLAnchorElement.prototype.click = origClick;
  }
}
"""


def _telecharger_et_capturer(page) -> str:
    text = page.evaluate(_DOWNLOAD_CAPTURE_JS)
    assert text, "telechargerPgn() n'a produit aucun Blob"
    return text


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


def _read_pgn(text):
    game = chess.pgn.read_game(io.StringIO(text))
    assert game is not None, f"PGN non relu par python-chess :\n{text}"
    return game


def _simuler_analyse_coup(page, **data):
    base = {
        "index": 0, "total": 4, "qualite": "bon", "delta_cp": 0,
        "best_move": None, "punishment_line": [], "fen_avant_coup": "",
        "eval_cp": None, "eval_mate": None, "lines": [], "gen": None,
    }
    base.update(data)
    page.evaluate(
        """(data) => { socket.listeners('analyse_coup').forEach(h => h(data)); }""",
        base,
    )


_PGN_SIMPLE = "1. e4 e5 2. Nf3 Nc6"
_FEN_APRES_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"


def test_coup_fautif_telecharge_avec_ses_variantes(at_menu):
    _charger_pgn_colle(at_menu, _PGN_SIMPLE)
    gen = at_menu.evaluate("() => _analyseGen")

    _simuler_analyse_coup(at_menu, index=0, eval_cp=30, qualite="bon", gen=gen)
    # 1... e5 fautif (perte de 220cp pour les Noirs) — 3 lignes fournies,
    # "e7e5" (coup joué) ne doit jamais réapparaître en variante.
    _simuler_analyse_coup(
        at_menu, index=1, eval_cp=200, qualite="erreur", delta_cp=220,
        fen_avant_coup=_FEN_APRES_E4, gen=gen,
        lines=[
            {"move": "c7c5", "cp": 20, "mate": None, "pv": ["c7c5", "g1f3", "b8c6"]},
            {"move": "e7e5", "cp": -200, "mate": None, "pv": ["e7e5"]},
            {"move": "g8f6", "cp": 10, "mate": None, "pv": ["g8f6"]},
        ],
    )
    _simuler_analyse_coup(at_menu, index=2, eval_cp=25, qualite="bon", gen=gen)
    _simuler_analyse_coup(at_menu, index=3, eval_cp=20, qualite="bon", gen=gen)

    text = _telecharger_et_capturer(at_menu)
    game = _read_pgn(text)
    node_e4 = game.next()
    variations = node_e4.variations
    assert len(variations) == 3  # coup joué (e5) + 2 alternatives (e7e5 exclu)
    alt_moves = [v.move.uci() for v in variations[1:]]
    assert alt_moves == ["c7c5", "g8f6"]
    assert [m.san() for m in variations[1].mainline()] == ["Nf3", "Nc6"]

    _reset_state(at_menu)
    _retour_menu(at_menu)


def test_coup_non_fautif_telecharge_sans_variante(at_menu):
    _charger_pgn_colle(at_menu, _PGN_SIMPLE)
    gen = at_menu.evaluate("() => _analyseGen")

    for idx in range(4):
        _simuler_analyse_coup(
            at_menu, index=idx, eval_cp=10, qualite="bon", delta_cp=5,
            fen_avant_coup=_FEN_APRES_E4, gen=gen,
            lines=[{"move": "c7c5", "cp": 20, "mate": None, "pv": ["c7c5"]}],
        )

    text = _telecharger_et_capturer(at_menu)
    game = _read_pgn(text)
    # Jamais de variante alternative, même avec des "lines" fournies : seule
    # la continuation jouée (variations[0], toujours présente tant qu'il y a
    # un coup suivant) doit apparaître — jamais une variation[1] en plus.
    node = game
    for _ in range(4):
        node = node.next()
        assert len(node.variations) <= 1

    _reset_state(at_menu)
    _retour_menu(at_menu)

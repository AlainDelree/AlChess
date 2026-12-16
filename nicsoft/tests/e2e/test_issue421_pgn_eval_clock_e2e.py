"""
nicsoft/tests/e2e/test_issue421_pgn_eval_clock_e2e.py — AlChess

Issue #421 : PGN d'analyse — horloges, évaluations et en-têtes format
Lichess, côté navigateur (nicsoft/web/static/app.js). Même chemin que
test_issue342_auto_analyse_e2e.py / test_issue345_analyse_lichess_fixes_e2e.py
pour atteindre l'écran de revue sans échiquier ni moteur réel : menu
« Analyse » → « Coller PGN », ou simulation directe de l'évènement
"app_state" (fin de partie Lichess), toujours avec
`socket.listeners(event).forEach(h => h(data))` — jamais de vraie
requête réseau ni de vrai moteur (serveur de test lancé avec
ALCHESS_SKIP_AUTO_ANALYSE=1, voir conftest.py).

Le téléchargement du PGN (telechargerPgn()) est intercepté SANS déclencher
de vrai téléchargement navigateur : `URL.createObjectURL`/`revokeObjectURL`
et `HTMLAnchorElement.prototype.click` sont monkeypatchés LE TEMPS DE
L'APPEL SEULEMENT (restaurés dans le même `page.evaluate`, jamais d'état
qui fuit vers le test suivant) pour capturer le texte du Blob au lieu de le
télécharger réellement.

Page/session socket.io PARTAGÉES entre tous les tests (fixture `page`,
session-scoped) : chaque test restaure l'état de base (écran menu,
`reviewMoves`/`reviewFens`/`_reviewPgnHeaders` vidés) avant de rendre la
main, comme le reste de la suite e2e.

Issue #424 : `telechargerPgn()` construit désormais le PGN côté serveur
(aller-retour `telecharger_pgn_analyse`/`pgn_analyse_construit` via le vrai
serveur socket.io de test, aucun moteur impliqué) et retourne une Promise
résolue une fois le Blob prêt — `_DOWNLOAD_CAPTURE_JS` l'attend (`await`).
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
  URL.createObjectURL = (b) => { blob = b; return "blob:captured-issue421"; };
  URL.revokeObjectURL = () => {};
  HTMLAnchorElement.prototype.click = function() {};
  try {
    // Issue #424 : telechargerPgn() construit désormais le PGN côté
    // serveur (aller-retour socket.io) — la Promise qu'elle retourne se
    // résout seulement une fois le Blob prêt (ou null en cas d'échec).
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
    """Même principe que test_issue345_analyse_lichess_fixes_e2e.py::
    _reset_state — remet l'état JS partagé à son défaut avant de rendre la
    main (page/session socket.io partagées entre tous les tests e2e)."""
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


# ═══════════════════════════════════════════════════════════════════════
# Point 1 + 4 : fin de partie Lichess simulée — horloges et en-têtes
# transmis par le serveur (history_moves[].clk, pgn_headers), repris tels
# quels dans le PGN téléchargé.
# ═══════════════════════════════════════════════════════════════════════

def test_fin_de_partie_lichess_simulee_horloges_et_entetes_dans_le_telechargement(at_menu):
    at_menu.evaluate("() => { _gameMode = 'lichess'; }")
    at_menu.evaluate(
        """(data) => { socket.listeners('app_state').forEach(h => h(data)); }""",
        {
            "state": "game_over", "source": "lichess", "result": "1-0",
            "history_fen": [
                "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
                "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
                "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",
            ],
            "history_moves": [
                {"san": "e4", "uci": "e2e4", "color": "white", "qualite": None, "clk": "0:14:59"},
                # Horloge inconnue pour ce coup (ex. état manquant) — jamais devinée.
                {"san": "e5", "uci": "e7e5", "color": "black", "qualite": None, "clk": None},
            ],
            "pgn_headers": {
                "Event": "Lichess, amicale contre un humain",
                "Site": "https://lichess.org/abcd1234",
                "Date": "2026.12.16",
                "TimeControl": "900+10",
                "WhiteElo": "1400",
                "BlackElo": "1500",
            },
        },
    )
    at_menu.evaluate("() => { _reviewSetTopBottomNames('Vous', 'tomatoloss'); }")

    headers_vus = at_menu.evaluate("() => ({..._reviewPgnHeaders})")
    assert headers_vus["Event"] == "Lichess, amicale contre un humain"
    clks_vus = at_menu.evaluate("() => reviewMoves.map(m => m.clk)")
    assert clks_vus == ["0:14:59", None]

    text = _telecharger_et_capturer(at_menu)
    game = _read_pgn(text)
    for key, attendu in headers_vus.items():
        assert game.headers.get(key) == attendu
    assert game.headers["White"] == "Vous"
    assert game.headers["Black"] == "tomatoloss"
    assert game.headers["Result"] == "1-0"

    node = game
    node = node.next()
    assert node.clock() == pytest.approx(899.0, abs=0.05)
    node = node.next()
    assert node.clock() is None  # horloge inconnue -> jamais devinée

    _reset_state(at_menu)
    _retour_menu(at_menu)


# ═══════════════════════════════════════════════════════════════════════
# Point 2 : horloges déjà présentes dans un PGN chargé — conservées
# jusqu'au téléchargement (jamais perdues ni recalculées).
# ═══════════════════════════════════════════════════════════════════════

_PGN_AVEC_CLK = (
    '[Event "Lichess, amicale contre un humain"]\n'
    '[White "tomatoloss"]\n[Black "Vous"]\n[Result "0-1"]\n\n'
    "1. e4 { [%clk 0:14:59] } e5 { [%clk 0:14:50] } "
    "2. Qh5 { [%clk 0:14:40] } Ke7 { [%clk 0:14:30] } 0-1"
)


def test_pgn_charge_avec_horloges_les_conserve_au_telechargement(at_menu):
    _charger_pgn_colle(at_menu, _PGN_AVEC_CLK)
    clks_charges = at_menu.evaluate("() => reviewMoves.map(m => m.clk)")
    assert clks_charges == ["0:14:59", "0:14:50", "0:14:40", "0:14:30"]

    text = _telecharger_et_capturer(at_menu)
    game = _read_pgn(text)
    node = game
    attendu_s = [899.0, 890.0, 880.0, 870.0]
    for attendu in attendu_s:
        node = node.next()
        assert node.clock() == pytest.approx(attendu, abs=0.05)

    _reset_state(at_menu)
    _retour_menu(at_menu)


# ═══════════════════════════════════════════════════════════════════════
# Point 3 : évaluation simulée (analyse_coup) -> « [%eval ...] » dans le
# MÊME commentaire que l'horloge/le texte de qualité existant.
# ═══════════════════════════════════════════════════════════════════════

_PGN_SIMPLE = "1. e4 e5 2. Nf3 Nc6"


def _simuler_analyse_coup(page, index, total, gen, eval_cp=None, eval_mate=None,
                           qualite="bon", delta_cp=0):
    page.evaluate(
        """(data) => { socket.listeners('analyse_coup').forEach(h => h(data)); }""",
        {
            "index": index, "total": total, "qualite": qualite, "delta_cp": delta_cp,
            "best_move": None, "punishment_line": [], "fen_avant_coup": "",
            "eval_cp": eval_cp, "eval_mate": eval_mate, "gen": gen,
        },
    )


def test_telechargement_inclut_eval_et_qualite_dans_un_seul_commentaire(at_menu):
    _charger_pgn_colle(at_menu, _PGN_SIMPLE)
    gen = at_menu.evaluate("() => _analyseGen")
    # 1. e4 (+0.30, bon), 1... e5 (-0.10 vue des Blancs, imprécision),
    # 2. Nf3 (mat en 3 pour les Blancs — jamais une vraie position de mat,
    # juste une valeur simulée), 2... Nc6 (bon, sans eval connue).
    _simuler_analyse_coup(at_menu, 0, 4, gen, eval_cp=30, qualite="bon")
    _simuler_analyse_coup(at_menu, 1, 4, gen, eval_cp=-10, qualite="imprecision", delta_cp=15)
    _simuler_analyse_coup(at_menu, 2, 4, gen, eval_mate=3, qualite="bon")
    _simuler_analyse_coup(at_menu, 3, 4, gen, qualite="bon")  # ni eval_cp ni eval_mate connus

    text = _telecharger_et_capturer(at_menu)
    # Un seul commentaire entre accolades par coup annoté — jamais deux
    # blocs séparés (ex. "{ [%eval ...] }{ ?! ... }").
    assert "}{" not in text.replace(" ", "")
    game = _read_pgn(text)

    node = game.next()
    assert node.eval().white().score() == 30
    node = node.next()
    assert node.eval().white().score() == -10
    assert "?!" in node.comment and "15cp" in node.comment
    node = node.next()
    assert node.eval().white().mate() == 3
    node = node.next()
    assert node.eval() is None  # jamais devinée

    _reset_state(at_menu)
    _retour_menu(at_menu)


# ═══════════════════════════════════════════════════════════════════════
# Jamais d'étiquette inventée quand rien n'est connu.
# ═══════════════════════════════════════════════════════════════════════

def test_telechargement_sans_analyse_naffiche_ni_eval_ni_clk(at_menu):
    _charger_pgn_colle(at_menu, _PGN_SIMPLE)
    text = _telecharger_et_capturer(at_menu)
    assert "[%eval" not in text
    assert "[%clk" not in text

    _reset_state(at_menu)
    _retour_menu(at_menu)

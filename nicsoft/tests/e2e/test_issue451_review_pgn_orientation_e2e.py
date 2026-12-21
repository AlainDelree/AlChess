"""
nicsoft/tests/e2e/test_issue451_review_pgn_orientation_e2e.py — AlChess

Issue #451 : à l'écran de révision/analyse, charger un PGN (coller,
fichier, bibliothèque, "Mes parties AlChess", classeur — tous passent par
`parsePgn()`, seul chemin, voir #440) laissait l'échiquier dans son
orientation précédente (ou Blancs en bas par défaut), même quand
l'utilisateur jouait les Noirs dans la partie chargée — il fallait alors
retourner l'échiquier à la main.

Correctif (app.js) : `parsePgn()` recalcule désormais `_boardFlipped`
depuis les tags [White]/[Black] du PGN chargé, comparés (casse et espaces
ignorés) à l'ensemble des identités connues de l'utilisateur
(`_knownUserNames`, alimenté par `_reviewRegisterKnownName()`) — nom
AlChess configuré (`data.player` de `socket.on("init")`, mode
Pédagogique) OU pseudo Lichess (`data.player` de `socket.on("lichess_init")`,
ou `data.account` de `socket.on("lichess_test_result")`, lui-même lu du
jeton configuré par `client.py::test_token`). Noirs en bas seulement si le
joueur Noir correspond à l'utilisateur ET pas le joueur Blanc ; Blancs en
bas dans tous les autres cas (aucun des deux, les deux, ou en-tête
absent) — comme avant cette issue.

Un retournement manuel (bouton `#btn-flip`, `flipBoard()`) fait ensuite par
l'utilisateur reste respecté tant qu'aucun autre PGN n'est chargé — la
navigation (Précédent/Suivant) ne touche jamais `_boardFlipped`.

Même chemin que test_issue430_review_marks_sync_e2e.py / test_issue440_
review_pgn_reset_e2e.py pour atteindre l'écran de revue ("Analyse" →
"Coller PGN") et pour simuler, sans aucun réseau ni jeton réel, ce
qu'AlChess apprend ailleurs sur l'identité de l'utilisateur (callbacks
socket.on déjà enregistrées par app.js, rejouées directement — le pseudo
Lichess utilisé ici est fictif). `_boardFlipped` est forcé à une valeur
connue AVANT chaque chargement testé (`_forcer_flip`) pour que le test
prouve bien que `parsePgn()` le RECALCULE, pas qu'il hérite d'un état
laissé par un test précédent — sans le correctif, chaque assertion
`_boardFlipped is True` ci-dessous échoue (la valeur forcée à False avant
le chargement n'est alors jamais changée).

UNE seule page Playwright / UNE seule session socket.io (fixture `page`,
session-scoped, voir conftest.py) — état de base (écran menu) restauré en
fin de fichier.
"""
import pytest

pytestmark = pytest.mark.slow


def _declencher_evenement_socket_client(page, event, data):
    page.evaluate(
        "([event, data]) => { "
        "const cbs = socket.listeners(event) || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, data],
    )


def _retour_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("() => { sendAction({type: 'back_menu'}); }")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _forcer_flip(page, flipped):
    page.evaluate("(v) => { _boardFlipped = v; }", flipped)


def _charger_pgn_colle(page, pgn, depuis_menu=True):
    if depuis_menu:
        page.locator("button.menu-btn-analyse").click()
        page.wait_for_selector("#panel-gameover", state="visible", timeout=5000)
    page.locator("#panel-gameover button[data-action=\"toggle_coller_pgn\"]").click()
    page.locator("#coller-pgn-input").fill(pgn)
    page.locator("button[data-action=\"charger_pgn_colle\"]").click()
    page.wait_for_selector("#btn-review-prev:not([disabled])", timeout=5000)


def _est_flipped(page):
    return page.evaluate("() => _boardFlipped")


def _noms_haut_bas(page):
    return page.evaluate(
        """() => ({
            top: document.getElementById('player-top-name').textContent,
            bottom: document.getElementById('player-bottom-name').textContent,
        })"""
    )


def _enregistrer_nom_alchess(page, nom):
    """Simule ce qu'apprend AlChess du nom du joueur en mode Pédagogique
    (data.player de socket.on("init")) — même mécanisme que la vraie
    partie, sans en lancer une (callback rejouée directement, aucun accès
    USB/moteur)."""
    _declencher_evenement_socket_client(page, "init", {
        "color": "white", "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "player": nom, "opponent": "Stockfish ~1500elo", "elo": 1500,
        "level": 5, "analyse": True, "pause": "blunder", "engine_type": "stockfish",
    })


def _enregistrer_pseudo_lichess(page, pseudo):
    """Simule ce qu'apprend AlChess du pseudo Lichess via le test de jeton
    des Paramètres (data.account de socket.on("lichess_test_result"),
    lui-même lu du jeton configuré — aucun vrai jeton ni appel réseau ici :
    callback rejouée directement). Pseudo fictif, sans rapport avec un
    compte réel."""
    _declencher_evenement_socket_client(page, "lichess_test_result", {
        "status": "ok", "account": pseudo, "has_board_play": True,
        "scopes": ["board:play"], "has_puzzle_read": True, "has_puzzle_write": True,
    })


_PGN_SANS_RAPPORT = (
    '[White "Aucun"]\n[Black "Rapport"]\n[Result "*"]\n\n'
    "1. d4 d5 2. c4 e6 *"
)


def test_noir_reconnu_par_nom_alchess_oriente_noirs_en_bas(at_menu):
    page = at_menu
    _enregistrer_nom_alchess(page, "Alain")
    _retour_menu(page)
    _forcer_flip(page, False)

    pgn = '[White "Adversaire"]\n[Black "Alain"]\n[Result "*"]\n\n1. d4 d5 2. c4 e6 *'
    _charger_pgn_colle(page, pgn)

    assert _est_flipped(page) is True
    noms = _noms_haut_bas(page)
    assert "Alain" in noms["bottom"]
    assert "Adversaire" in noms["top"]

    _retour_menu(page)


def test_noir_reconnu_par_pseudo_lichess_casse_differente_oriente_noirs_en_bas(at_menu):
    page = at_menu
    _enregistrer_pseudo_lichess(page, "ZeTesteur451")
    _retour_menu(page)
    _forcer_flip(page, False)

    # Même pseudo, casse différente de celle enregistrée — doit tout de
    # même être reconnu (comparaison insensible à la casse, espaces
    # superflus ignorés).
    pgn = '[White "Adversaire"]\n[Black "  zetesteur451  "]\n[Result "*"]\n\n1. d4 d5 2. c4 e6 *'
    _charger_pgn_colle(page, pgn)

    assert _est_flipped(page) is True

    _retour_menu(page)


def test_utilisateur_blanc_reste_blancs_en_bas(at_menu):
    page = at_menu
    _enregistrer_nom_alchess(page, "Alain")
    _retour_menu(page)
    _forcer_flip(page, True)

    pgn = '[White "Alain"]\n[Black "Adversaire"]\n[Result "*"]\n\n1. d4 d5 2. c4 e6 *'
    _charger_pgn_colle(page, pgn)

    assert _est_flipped(page) is False
    noms = _noms_haut_bas(page)
    assert "Alain" in noms["bottom"]

    _retour_menu(page)


def test_aucun_joueur_reconnu_reste_blancs_en_bas(at_menu):
    page = at_menu
    _enregistrer_nom_alchess(page, "Alain")
    _enregistrer_pseudo_lichess(page, "ZeTesteur451")
    _retour_menu(page)
    _forcer_flip(page, True)

    _charger_pgn_colle(page, _PGN_SANS_RAPPORT)

    assert _est_flipped(page) is False

    _retour_menu(page)


def test_en_tete_absent_reste_blancs_en_bas(at_menu):
    page = at_menu
    _enregistrer_nom_alchess(page, "Alain")
    _retour_menu(page)
    _forcer_flip(page, True)

    # Aucun tag [White]/[Black] du tout.
    pgn = "1. e4 e5 2. Nf3 Nc6 *"
    _charger_pgn_colle(page, pgn)

    assert _est_flipped(page) is False

    _retour_menu(page)


def test_retournement_manuel_conserve_pendant_la_navigation(at_menu):
    page = at_menu
    _enregistrer_nom_alchess(page, "Alain")
    _retour_menu(page)
    _forcer_flip(page, False)

    # Utilisateur Blanc : orientation calculée = Blancs en bas (non flipped).
    pgn = '[White "Alain"]\n[Black "Adversaire"]\n[Result "*"]\n\n1. d4 d5 2. c4 e6 3. Nf3 Nf6 *'
    _charger_pgn_colle(page, pgn)
    assert _est_flipped(page) is False

    # Retournement manuel.
    page.locator("#btn-flip").click()
    assert _est_flipped(page) is True

    # La navigation dans la partie ne doit jamais réinitialiser l'orientation.
    page.locator("#btn-review-prev").click()
    assert _est_flipped(page) is True
    page.locator("#btn-review-next").click()
    assert _est_flipped(page) is True
    page.locator("#btn-review-prev").click()
    assert _est_flipped(page) is True

    # Un nouveau chargement de PGN recalcule bien l'orientation (ici
    # toujours Blancs en bas pour la même partie) plutôt que de garder le
    # retournement manuel précédent.
    _charger_pgn_colle(page, pgn, depuis_menu=False)
    assert _est_flipped(page) is False

    _retour_menu(page)

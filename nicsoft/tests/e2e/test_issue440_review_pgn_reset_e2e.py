"""
nicsoft/tests/e2e/test_issue440_review_pgn_reset_e2e.py — AlChess

Issue #440 : l'écran de révision affichait encore « Partie classée —
nouvelle cote : ... » d'une partie Lichess précédente après le chargement
d'un autre PGN (coller/bibliothèque/"Mes parties AlChess"/classeur) depuis
ce même écran déjà ouvert.

Cause établie : `parsePgn()` (app.js) est le seul chemin emprunté par tout
chargement de PGN depuis l'écran de révision déjà ouvert (coller, fichier,
bibliothèque personnelle, "Mes parties AlChess", classeur — tous les
appelants de `parsePgn` dans app.js) ; seul `socket.on("app_state")` pour
`state === "game_over"` réinitialisait `_lichessRatedInfo`/`_gameSource`
(voir test_issue349_lichess_rating_e2e.py), un évènement jamais émis par ce
chemin puisque le serveur considère l'écran déjà dans l'état "game_over".
`_lichessRatedInfo` (classée/amicale + nouvelle cote) restait donc celui de
la DERNIÈRE partie Lichess réellement terminée, sans rapport avec le PGN
nouvellement affiché.

Même procédé que test_issue349_lichess_rating_e2e.py pour simuler la fin de
partie Lichess (callbacks socket.on déjà enregistrées par app.js, aucun
vrai réseau/jeton) et que test_issue430_review_marks_sync_e2e.py pour
charger un PGN "Coller PGN" une fois déjà sur l'écran de révision — ici
sans repasser par le menu, puisque le panneau #panel-gameover est déjà
ouvert (cas réel du défaut signalé par Alain).

UNE seule page Playwright / UNE seule session socket.io (fixture `page`,
session-scoped, voir conftest.py) — état de base (écran menu) restauré en
fin de test.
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
    page.evaluate("() => { sendAction({type: 'back_menu'}); }")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _partie_lichess_classee_terminee(page):
    """Simule une partie Lichess classée venant de se terminer, avec sa
    nouvelle cote — exactement l'état initial décrit par l'issue (carte
    « Révision PGN » montrant « Partie classée — nouvelle cote : 1667
    (+10) »)."""
    _declencher_evenement_socket_client(page, "app_state", {"state": "playing"})
    page.wait_for_selector("#screen-game", state="visible", timeout=5000)
    _declencher_evenement_socket_client(page, "lichess_init", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "color": "white", "level": 1, "player": "Testeur e2e",
        "opponent_name": "Adversaire", "opponent_rating": 1650,
        "opponent_provisional": False, "opponent_is_ai": False,
        "user_rating": 1657, "user_provisional": False, "rated": True,
    })
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "game_over", "source": "lichess", "rated": True,
        "title": "Victoire", "result": "1-0",
    })
    page.wait_for_selector("#panel-gameover", state="visible", timeout=5000)
    _declencher_evenement_socket_client(page, "lichess_new_rating", {
        "new_rating": 1667, "rating_diff": 10,
    })


_PGN_OUVERTURE_SANS_RAPPORT = (
    '[White "Démonstration"]\n[Black "Démonstration"]\n[Result "*"]\n\n'
    "1. d4 d5 2. c4 e6 *"
)


def _charger_pgn_colle_depuis_review_deja_ouverte(page, pgn):
    """Comme `_charger_pgn_colle` de test_issue430_review_marks_sync_e2e.py,
    mais SANS le clic initial sur `button.menu-btn-analyse` : ici l'écran de
    révision est déjà ouvert (fin de partie Lichess), exactement le scénario
    de l'issue — jamais un retour au menu entre les deux parties."""
    page.locator("#panel-gameover button[data-action=\"toggle_coller_pgn\"]").click()
    page.locator("#coller-pgn-input").fill(pgn)
    page.locator("button[data-action=\"charger_pgn_colle\"]").click()
    page.wait_for_selector("#btn-review-prev:not([disabled])", timeout=5000)


def test_nouveau_pgn_efface_la_ligne_classee_de_la_partie_precedente(at_menu):
    page = at_menu
    _partie_lichess_classee_terminee(page)

    el = page.locator("#rv-lichess-rated-info")
    assert el.is_visible()
    texte_avant = el.text_content()
    assert "1667" in texte_avant and "+10" in texte_avant

    _charger_pgn_colle_depuis_review_deja_ouverte(page, _PGN_OUVERTURE_SANS_RAPPORT)

    # Défaut #440 : sans la correction, cette ligne resterait affichée avec
    # la cote de la partie Lichess précédente alors que le PGN chargé n'a
    # aucun rapport avec Lichess.
    assert not el.is_visible()
    assert el.text_content() == ""

    # Aucune information résiduelle de la partie précédente par ailleurs :
    # titre de la carte, noms des joueurs, résultat.
    assert document_text(page, "gameover-title") == page.evaluate("() => t('game.revision_pgn')")
    assert document_text(page, "gameover-result") == "*"
    noms = page.evaluate(
        """() => ({
            top: document.getElementById('player-top-name').textContent,
            bottom: document.getElementById('player-bottom-name').textContent,
        })"""
    )
    assert "Testeur e2e" not in noms["top"] and "Testeur e2e" not in noms["bottom"]
    assert "Adversaire" not in noms["top"] and "Adversaire" not in noms["bottom"]

    # Un évènement tardif de la partie Lichess précédente (nouvelle cote
    # reçue après coup, en meilleur effort côté serveur) ne doit pas non
    # plus faire réapparaître la ligne pour le PGN maintenant affiché.
    _declencher_evenement_socket_client(page, "lichess_new_rating", {
        "new_rating": 1668, "rating_diff": 11,
    })
    assert not el.is_visible()

    _retour_menu(page)


def test_fin_de_partie_classee_affiche_toujours_classee_et_nouvelle_cote(at_menu):
    """Non-régression (point 3 de l'issue) : une partie Lichess qui vient de
    se terminer doit continuer à afficher classée/amicale + la nouvelle
    cote comme aujourd'hui."""
    page = at_menu
    _partie_lichess_classee_terminee(page)
    el = page.locator("#rv-lichess-rated-info")
    assert el.is_visible()
    texte = el.text_content()
    assert "1667" in texte and "+10" in texte
    _retour_menu(page)


def document_text(page, element_id):
    return page.evaluate(f"() => document.getElementById('{element_id}').textContent")

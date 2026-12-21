"""
nicsoft/tests/e2e/test_issue448_drill_v_overlay_e2e.py — AlChess

Issue #448, point 5 : un grand V translucide se superpose à l'échiquier de
l'écran Exercices/Drill quand une ligne se termine (avec ou sans erreurs) —
Alain reste concentré sur l'échiquier et ne voit pas toujours le message de
fin dans le cadre d'instructions en haut à gauche. Le V (`#ex-line-done-
check`) disparaît tout seul après un court instant, ou au plus tard au
début de la ligne suivante (`exercice_wait_position`/`exercice_init`), et
ne doit jamais bloquer de clic (`pointer-events: none`).

Partage la page/session socket.io avec les autres fichiers e2e (voir
conftest.py), même procédé de simulation d'évènements serveur que
test_issue441_drill_titre_bravo_e2e.py — aucun vrai Drill lancé côté
serveur. État de base (écran menu, _virtualMode désactivé) restauré en fin
de test.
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


def _montrer_exercice_running(page):
    page.evaluate("() => { _virtualMode = false; }")
    _declencher_evenement_socket_client(page, "app_state", {"state": "exercice_running"})
    page.wait_for_selector("#screen-exercice-running", state="visible", timeout=5000)


def _retour_menu(page):
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)
    page.evaluate("() => { _virtualMode = false; }")


@pytest.fixture
def ex_state(at_menu):
    page = at_menu
    _montrer_exercice_running(page)
    yield page
    _retour_menu(page)


def _is_visible_check(page):
    return page.evaluate(
        "() => document.getElementById('ex-line-done-check').classList.contains('visible')"
    )


def test_v_affiche_a_la_fin_de_ligne(ex_state):
    page = ex_state
    assert not _is_visible_check(page)
    _declencher_evenement_socket_client(page, "exercice_end_of_line", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        "moves": 5, "nom": "Slave 3.cxd5", "can_continue": False,
    })
    assert _is_visible_check(page)


def test_v_retire_au_debut_de_la_ligne_suivante(ex_state):
    page = ex_state
    _declencher_evenement_socket_client(page, "exercice_end_of_line", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        "moves": 5, "nom": "Slave 3.cxd5", "can_continue": False,
    })
    assert _is_visible_check(page)

    _declencher_evenement_socket_client(page, "exercice_wait_position", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        "nom": "Slave 3.cxd5", "move_count": 1,
    })
    assert not _is_visible_check(page)


def test_v_disparait_tout_seul_apres_un_court_instant(ex_state):
    page = ex_state
    _declencher_evenement_socket_client(page, "exercice_end_of_line", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        "moves": 5, "nom": "Slave 3.cxd5", "can_continue": False,
    })
    assert _is_visible_check(page)
    page.wait_for_function(
        "() => !document.getElementById('ex-line-done-check').classList.contains('visible')",
        timeout=4000,
    )


def test_v_ne_bloque_aucun_clic(ex_state):
    """pointer-events: none en permanence, visible ou pas — un clic sur
    l'échiquier doit toujours atteindre la case en dessous, jamais le V."""
    page = ex_state
    _declencher_evenement_socket_client(page, "exercice_end_of_line", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        "moves": 5, "nom": "Slave 3.cxd5", "can_continue": False,
    })
    assert _is_visible_check(page)
    pointer_events = page.evaluate(
        "() => getComputedStyle(document.getElementById('ex-line-done-check')).pointerEvents"
    )
    assert pointer_events == "none"

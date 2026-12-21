"""
nicsoft/tests/e2e/test_issue450_bon_coup_aussi_e2e.py — AlChess

Issue #450 : quand le coup joué en Drill/ligne perso est un « bon coup
aussi » (perte < BON_COUP_AUSSI_SEUIL_PIONS selon Stockfish, vérifié côté
Python sans navigateur dans test_issue450_bon_coup_aussi.py), le front ne
doit JAMAIS émettre le bip d'erreur ni la couleur/le message d'erreur — un
message et un statut différents, dédiés, sont affichés à la place. Le coup
préparé reste exigé pour continuer (comportement inchangé, pas testé ici —
c'est le serveur qui ne pousse pas le coup, voir exercices.py::run()).

Même procédé de simulation d'évènements serveur que
test_issue448_drill_v_overlay_e2e.py (socket.io simulé côté client, aucun
vrai Drill/moteur lancé côté serveur) — page/session Playwright PARTAGÉE
avec les autres fichiers e2e (fixture `at_menu`, conftest.py). État de base
(écran menu, _virtualMode désactivé) restauré en fin de test.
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
    # Espionne playBeep() (déclaration de fonction globale, donc propriété de
    # `window`) sans jamais jouer le vrai son dans les tests.
    page.evaluate("() => { window._beepCount = 0; window._origPlayBeep = window.playBeep; "
                  "window.playBeep = () => { window._beepCount += 1; }; }")
    yield page
    page.evaluate("() => { window.playBeep = window._origPlayBeep; delete window._origPlayBeep; delete window._beepCount; }")
    _retour_menu(page)


def _feedback_text(page):
    return page.evaluate("() => document.getElementById('ex-feedback').textContent")


def _feedback_background(page):
    return page.evaluate("() => document.getElementById('ex-feedback').style.background")


def _status_color(page):
    return page.evaluate("() => document.getElementById('ex-run-status').style.color")


def _san_affiche(page, san):
    """SAN affiché par le front dans la locale courante (sanToLang) — pour
    rester correct quelle que soit la locale par défaut de la session e2e
    partagée, jamais une traduction française codée en dur ici."""
    return page.evaluate("(san) => sanToLang(san)", san)


def test_bon_coup_aussi_sans_bip_ni_couleur_erreur(ex_state):
    page = ex_state
    # SAN canonique (python-chess, comme envoyé par exercices.py::san_ep) —
    # sanToLang() les traduit côté client selon la locale active.
    _declencher_evenement_socket_client(page, "exercice_out_of_book", {
        "san": "O-O", "uci": "e1g1", "best_san": "Qb6", "best_uci": "d8b6",
        "valid_moves": [{"san": "Qb6", "uci": "d8b6"}], "bon_coup_aussi": True,
    })
    assert page.evaluate("() => window._beepCount") == 0
    texte = _feedback_text(page)
    assert _san_affiche(page, "O-O") in texte
    assert _san_affiche(page, "Qb6") in texte
    # Jamais la couleur d'erreur (#e94560, voir le cas "hors théorie" ci-dessous).
    assert "233, 69, 96" not in _feedback_background(page)
    assert _status_color(page) != "rgb(233, 69, 96)"


def test_hors_theorie_normal_garde_le_bip_et_la_couleur_erreur(ex_state):
    """Comportement actuel inchangé quand bon_coup_aussi est absent/faux —
    non-régression : c'est ce même évènement qui est utilisé depuis
    longtemps pour une vraie sortie de théorie."""
    page = ex_state
    _declencher_evenement_socket_client(page, "exercice_out_of_book", {
        "san": "e4", "uci": "e2e4", "best_san": "d4", "best_uci": "d2d4",
        "valid_moves": [{"san": "d4", "uci": "d2d4"}], "bon_coup_aussi": False,
    })
    assert page.evaluate("() => window._beepCount") == 1
    assert "233, 69, 96" in _feedback_background(page)
    assert _status_color(page) == "rgb(233, 69, 96)"


def test_bilan_fin_de_ligne_affiche_les_bons_coups_aussi_a_part(ex_state):
    page = ex_state
    _declencher_evenement_socket_client(page, "exercice_end_of_line", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        "moves": 5, "nom": "Slave 3.cxd5", "can_continue": False,
        "bilan": {
            "flawless": True,
            "errors": [],
            "goods": [{"expected_san": "Qb6", "wrong_sans": [], "good_sans": ["O-O"], "attempts": 1}],
            "duration_sec": 12.0,
        },
    })
    html = page.evaluate("() => document.getElementById('ex-run-instructions').innerHTML")
    assert _san_affiche(page, "O-O") in html
    assert _san_affiche(page, "Qb6") in html
    # Jamais mélangé au texte "sans faute" (la ligne reste bien comptée comme
    # telle malgré le bon coup aussi, voir le bilan Python ci-dessus).
    sans_faute = page.evaluate("() => t('exercices.bilan_ligne.sans_faute')")
    assert sans_faute in html

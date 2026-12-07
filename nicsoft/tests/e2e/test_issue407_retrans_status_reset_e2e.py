"""
nicsoft/tests/e2e/test_issue407_retrans_status_reset_e2e.py — AlChess

Issue #407 : après une retranscription terminée par échec et mat, le panneau
d'état (#retrans-status, en haut à gauche de l'écran de jeu) gardait le
message de fin ("Échec et mat ! — 1-0") de la partie précédente à l'ouverture
d'une nouvelle session — qu'elle démarre via "Nouvelle retranscription" (écran
de fin, #406) ou via un retour au menu suivi d'un nouveau lancement.

Round-trip serveur réel, même pattern que test_issue406_retrans_end_screen_
e2e.py. Partage la page/session socket.io avec les autres fichiers e2e :
l'état de base (écran menu, aucun écran de fin affiché) est restauré en fin
de chaque test.
"""
import pytest

pytestmark = pytest.mark.slow


def _aller_au_menu(page):
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _ouvrir_retranscription(page):
    page.evaluate("() => sendAction({type: 'mode', value: 'retranscription'})")
    page.wait_for_selector("#screen-retranscription", state="visible", timeout=5000)
    # Onglet "Partie" forcé : _retransTab est une variable JS globale, non
    # remise à zéro à l'ouverture de l'écran (seule la position de départ
    # l'est) — un test précédent resté sur l'onglet "Exercice" (page/session
    # partagée entre fichiers e2e) laisserait sinon le bouton "Partie"
    # invisible ici.
    page.click("[data-action='retrans_select_tab'][data-tab='partie']")


def _jouer_coup(page, uci, n_attendu):
    page.evaluate("(uci) => socket.emit('virtual_move', {uci})", uci)
    page.wait_for_function("(n) => _retransMoves.length === n", arg=n_attendu, timeout=5000)


def _terminer_par_mat(page):
    """Fool's mate — mat le plus rapide, délivré par les Noirs (0-1)."""
    page.click("#retrans-form-partie [data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)
    _jouer_coup(page, "f2f3", 1)
    _jouer_coup(page, "e7e5", 2)
    _jouer_coup(page, "g2g4", 3)
    _jouer_coup(page, "d8h4", 4)
    page.wait_for_selector("#screen-retrans-end", state="visible", timeout=5000)


@pytest.fixture
def retrans_status_state(at_menu):
    page = at_menu
    _ouvrir_retranscription(page)
    yield page
    # Restaure l'état de base, même mécanisme que test_issue406_retrans_end_
    # screen_e2e.py::retrans_end_state.
    page.evaluate("""() => {
        if (document.getElementById('modal-overlay').classList.contains('open')) fermerModal();
        if (document.getElementById('screen-retrans-end').style.display !== 'none') {
            sendAction({type: 'back_menu'});
        } else if (document.getElementById('screen-retrans-game').style.display !== 'none') {
            sendAction({type: 'retrans_quit_no_save'});
        }
        retransSetPosSource('initial');
        retransSelectTab('partie');
    }""")
    _aller_au_menu(page)


def test_nouvelle_retranscription_apres_mat_ne_garde_pas_le_message_de_fin(retrans_status_state):
    page = retrans_status_state
    _terminer_par_mat(page)
    assert page.evaluate("() => document.getElementById('retrans-status').textContent") != ""

    page.click("[data-action='retrans_end_nouvelle']")
    page.wait_for_selector("#screen-retranscription", state="visible", timeout=5000)
    page.click("#retrans-form-partie [data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)

    assert page.evaluate("() => document.getElementById('retrans-status').textContent") == ""
    assert page.evaluate("() => _retransMoves.length") == 0


def test_retour_menu_puis_nouveau_lancement_apres_mat_ne_garde_pas_le_message_de_fin(retrans_status_state):
    page = retrans_status_state
    _terminer_par_mat(page)
    assert page.evaluate("() => document.getElementById('retrans-status').textContent") != ""

    page.click("#screen-retrans-end [data-action='back_menu']")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)

    _ouvrir_retranscription(page)
    page.click("#retrans-form-partie [data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)

    assert page.evaluate("() => document.getElementById('retrans-status').textContent") == ""
    assert page.evaluate("() => _retransMoves.length") == 0

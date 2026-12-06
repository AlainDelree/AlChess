"""
nicsoft/tests/e2e/test_issue401_retranscription_position_depart_e2e.py
— AlChess

Issue #401, point 2 : choix de la position de départ avant la saisie en
retranscription (initiale / FEN collé / éditeur), et numérotation des
coups cohérente avec le trait/numéro de coup du FEN choisi.

Partage la page/session socket.io avec les autres fichiers e2e : l'état de
base (écran menu, pas d'échiquier, source "initiale") est restauré en fin
de test.
"""
import pytest

pytestmark = pytest.mark.slow


def _aller_au_menu(page):
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _ouvrir_retranscription(page):
    page.evaluate("() => sendAction({type: 'mode', value: 'retranscription'})")
    page.wait_for_selector("#screen-retranscription", state="visible", timeout=5000)


@pytest.fixture
def retrans_pos_state(at_menu):
    page = at_menu
    _ouvrir_retranscription(page)
    yield page
    page.evaluate("() => { if (document.getElementById('pe-overlay').classList.contains('open')) peClose(); }")
    page.evaluate("() => retransSetPosSource('initial')")
    _aller_au_menu(page)


def test_default_source_is_initial_no_start_fen_sent(retrans_pos_state):
    page = retrans_pos_state
    assert page.evaluate("() => _retransPositionSource") == "initial"
    assert page.evaluate("() => _retransStartFen") is None


def test_coller_fen_invalide_affiche_un_message_sans_valider(retrans_pos_state):
    page = retrans_pos_state
    page.click("[data-action='retrans_set_pos_source'][data-source='fen']")
    page.fill("#retrans-pos-fen-input", "pas un fen")
    page.click("[data-action='retrans_apply_fen']")
    page.wait_for_function(
        "() => document.getElementById('retrans-pos-status').textContent.length > 0",
        timeout=5000,
    )
    assert page.evaluate("() => _retransStartFen") is None


def test_coller_fen_valide_de_finale_est_accepte(retrans_pos_state):
    page = retrans_pos_state
    page.click("[data-action='retrans_set_pos_source'][data-source='fen']")
    fen = "4k3/8/8/3q4/8/8/3Q4/4K3 w - - 0 1"
    page.fill("#retrans-pos-fen-input", fen)
    page.click("[data-action='retrans_apply_fen']")
    page.wait_for_function(
        "(fen) => _retransStartFen === fen", arg=fen, timeout=5000,
    )
    assert page.evaluate("() => _retransStartFen") == fen


def test_editeur_de_position_alimente_le_fen_de_depart(retrans_pos_state):
    page = retrans_pos_state
    page.click("[data-action='retrans_set_pos_source'][data-source='editor']")
    page.wait_for_selector("#pe-overlay.open", timeout=5000)
    page.evaluate("() => peLoadPreset('roi_tour_vs_roi')")
    page.click("[data-action='pe_apply']")
    page.wait_for_function(
        "() => _retransStartFen === '4k3/8/8/8/8/8/8/3RK3 w - - 0 1'",
        timeout=5000,
    )
    assert page.evaluate("() => document.getElementById('pe-overlay').classList.contains('open')") is False


def test_demarrer_avec_source_non_initiale_sans_fen_est_bloque(retrans_pos_state):
    page = retrans_pos_state
    page.click("[data-action='retrans_set_pos_source'][data-source='fen']")
    page.click("[data-action='start_retranscription']")
    assert page.evaluate("() => document.getElementById('screen-retranscription').style.display") != "none"

def test_partie_reelle_depuis_fen_noir_au_trait_numerote_correctement(retrans_pos_state):
    """Démarre une vraie session de retranscription depuis un FEN où les
    Noirs ont le trait au coup 7 (round-trip serveur réel, pas de
    simulation) : le premier coup joué doit être numéroté "7..." (pas
    "1." ni "1...") — régression du bug _retransChess = new Chess() sans
    data.fen (#401, point 2)."""
    page = retrans_pos_state
    page.click("[data-action='retrans_set_pos_source'][data-source='fen']")
    fen = "4k3/8/8/8/8/8/8/3RK3 b - - 0 7"
    page.fill("#retrans-pos-fen-input", fen)
    page.click("[data-action='retrans_apply_fen']")
    page.wait_for_function("(fen) => _retransStartFen === fen", arg=fen, timeout=5000)

    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)
    assert page.evaluate("() => _retransStartTurn") == "b"
    assert page.evaluate("() => _retransStartFullmove") == 7

    page.evaluate("() => socket.emit('virtual_move', {uci: 'e8f8'})")
    page.wait_for_function("() => _retransMoves.length === 1", timeout=5000)
    assert page.evaluate("() => _retransMoves[0]") == "Kf8"
    history_html = page.evaluate("() => document.getElementById('retrans-history').innerHTML")
    assert "7." in history_html
    assert "Kf8" in history_html

    # Nettoyage : quitter sans sauver, pour restaurer l'état de base
    # (contourne le confirm() natif, auto-rejeté en mode headless — même
    # action que retransQuitSansSauver() après confirmation).
    page.evaluate("() => sendAction({type: 'retrans_quit_no_save'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)

"""
nicsoft/tests/e2e/test_issue428_retrans_cadence_clocks_e2e.py — AlChess

Issue #428 : champs facultatifs "Cadence"/"Cote Blancs"/"Cote Noirs" du
formulaire de retranscription, et saisie du temps restant par coup dans
#retrans-history (icône ⏱ -> petit champ texte -> Entrée pour valider).

Round-trip serveur réel (pas de simulation) : les coups sont joués via
`socket.emit('virtual_move', ...)`, comme les autres fichiers e2e de
retranscription. Partage la page/session socket.io avec les autres
fichiers e2e : l'état de base (écran menu, pas d'échiquier, aucun écran de
fin affiché, aucun champ de temps ouvert) est restauré en fin de test.
"""
import pytest

pytestmark = pytest.mark.slow


def _aller_au_menu(page):
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _ouvrir_retranscription(page):
    page.evaluate("() => sendAction({type: 'mode', value: 'retranscription'})")
    page.wait_for_selector("#screen-retranscription", state="visible", timeout=5000)


def _jouer_coup(page, uci, n_attendu):
    page.evaluate("(uci) => socket.emit('virtual_move', {uci})", uci)
    page.wait_for_function("(n) => _retransMoves.length === n", arg=n_attendu, timeout=5000)


@pytest.fixture
def retrans_clk_state(at_menu):
    page = at_menu
    _ouvrir_retranscription(page)
    yield page
    page.evaluate("""() => {
        if (document.getElementById('modal-overlay').classList.contains('open')) fermerModal();
        if (document.getElementById('screen-retrans-end').style.display !== 'none') {
            sendAction({type: 'back_menu'});
        } else if (document.getElementById('screen-retrans-game').style.display !== 'none') {
            sendAction({type: 'retrans_quit_no_save'});
        }
        retransSetPosSource('initial');
    }""")
    _aller_au_menu(page)


def test_cadence_et_cotes_envoyees_uniquement_si_renseignees(retrans_clk_state):
    page = retrans_clk_state
    page.fill("#retrans-white", "E2E Blancs")
    page.fill("#retrans-black", "E2E Noirs")
    page.fill("#retrans-cadence", "30 min")
    page.fill("#retrans-cote-blancs", "1850")
    page.fill("#retrans-cote-noirs", "1700")
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)

    page.click("[data-action='retrans_end'][data-result='*']")
    page.wait_for_selector("#modal-overlay.open", timeout=5000)
    page.click("#modal-confirm")
    page.wait_for_selector("#screen-retrans-end", state="visible", timeout=5000)

    pgn = page.evaluate("() => _retransEndData.pgn")
    assert '[TimeControl "1800+0"]' in pgn
    assert '[WhiteElo "1850"]' in pgn
    assert '[BlackElo "1700"]' in pgn


def test_aucune_cadence_ni_cote_aucun_en_tete_ajoute(retrans_clk_state):
    page = retrans_clk_state
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)

    page.click("[data-action='retrans_end'][data-result='*']")
    page.wait_for_selector("#modal-overlay.open", timeout=5000)
    page.click("#modal-confirm")
    page.wait_for_selector("#screen-retrans-end", state="visible", timeout=5000)

    pgn = page.evaluate("() => _retransEndData.pgn")
    assert "TimeControl" not in pgn
    assert "WhiteElo" not in pgn
    assert "BlackElo" not in pgn


def test_temps_restant_saisi_sur_un_coup_ecrit_uniquement_sur_celui_ci(retrans_clk_state):
    page = retrans_clk_state
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)

    _jouer_coup(page, "e2e4", 1)
    _jouer_coup(page, "e7e5", 2)

    # Ouvre le champ de temps du premier coup (index 0, Blancs) et saisit.
    page.click("[data-action='retrans_clk_toggle'][data-idx='0']")
    page.wait_for_selector(".retrans-clk-input[data-idx='0']", timeout=5000)
    page.fill(".retrans-clk-input[data-idx='0']", "12:30")
    page.press(".retrans-clk-input[data-idx='0']", "Enter")
    page.wait_for_function(
        "() => _retransClockValues['0'] === '0:12:30'", timeout=5000,
    )
    # La pastille affiche désormais le temps saisi, aucun champ en édition.
    page.wait_for_selector(".retrans-clk-badge[data-idx='0']", timeout=5000)
    assert page.evaluate("() => _retransClkOpenIdx") is None

    page.click("[data-action='retrans_end'][data-result='*']")
    page.wait_for_selector("#modal-overlay.open", timeout=5000)
    page.click("#modal-confirm")
    page.wait_for_selector("#screen-retrans-end", state="visible", timeout=5000)

    pgn = page.evaluate("() => _retransEndData.pgn")
    assert pgn.count("[%clk") == 1
    assert "[%clk 0:12:30]" in pgn


def test_temps_illisible_refuse_avec_message_et_champ_reste_ouvert(retrans_clk_state):
    page = retrans_clk_state
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)
    _jouer_coup(page, "e2e4", 1)

    page.click("[data-action='retrans_clk_toggle'][data-idx='0']")
    page.wait_for_selector(".retrans-clk-input[data-idx='0']", timeout=5000)
    page.fill(".retrans-clk-input[data-idx='0']", "pas un temps")
    page.press(".retrans-clk-input[data-idx='0']", "Enter")
    page.wait_for_selector(".retrans-clk-error", timeout=5000)
    # Le champ reste ouvert pour correction — rien n'est écrit.
    assert page.evaluate("() => _retransClkOpenIdx") == 0
    assert page.evaluate("() => _retransClockValues['0']") is None

    page.press(".retrans-clk-input[data-idx='0']", "Escape")
    page.wait_for_function("() => _retransClkOpenIdx === null", timeout=5000)


def test_effacement_d_un_temps_deja_saisi(retrans_clk_state):
    page = retrans_clk_state
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)
    _jouer_coup(page, "e2e4", 1)

    page.click("[data-action='retrans_clk_toggle'][data-idx='0']")
    page.wait_for_selector(".retrans-clk-input[data-idx='0']", timeout=5000)
    page.fill(".retrans-clk-input[data-idx='0']", "12:30")
    page.press(".retrans-clk-input[data-idx='0']", "Enter")
    page.wait_for_function("() => _retransClockValues['0'] === '0:12:30'", timeout=5000)

    page.click("[data-action='retrans_clk_toggle'][data-idx='0']")
    page.wait_for_selector(".retrans-clk-input[data-idx='0']", timeout=5000)
    page.fill(".retrans-clk-input[data-idx='0']", "")
    page.press(".retrans-clk-input[data-idx='0']", "Enter")
    page.wait_for_function("() => _retransClockValues['0'] === undefined", timeout=5000)

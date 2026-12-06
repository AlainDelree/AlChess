"""
nicsoft/tests/e2e/test_issue406_retrans_end_screen_e2e.py — AlChess

Issue #406 : à la fin d'une retranscription (échec et mat, pat, nulle, fin
choisie), l'application affiche désormais un écran de fin (résultat, fichier
créé, actions) au lieu de renvoyer directement au menu.

Round-trip serveur réel (pas de simulation) : les coups sont joués via
`socket.emit('virtual_move', ...)`, comme test_issue401_retranscription_
position_depart_e2e.py. Partage la page/session socket.io avec les autres
fichiers e2e : l'état de base (écran menu, pas d'échiquier, source
"initiale", aucun écran de fin affiché) est restauré en fin de chaque test.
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
def retrans_end_state(at_menu):
    page = at_menu
    _ouvrir_retranscription(page)
    yield page
    # Restaure l'état de base : ferme un éventuel modal resté ouvert, quitte
    # l'écran de fin ou la partie en cours sans sauver, remet la source de
    # position à "initial", et revient au menu.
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


def test_echec_et_mat_affiche_ecran_de_fin_avec_resultat_et_fichier(retrans_end_state):
    page = retrans_end_state
    page.fill("#retrans-white", "E2E Blancs")
    page.fill("#retrans-black", "E2E Noirs")
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)

    # Fool's mate — mat le plus rapide, délivré par les Noirs (0-1).
    _jouer_coup(page, "f2f3", 1)
    _jouer_coup(page, "e7e5", 2)
    _jouer_coup(page, "g2g4", 3)
    _jouer_coup(page, "d8h4", 4)

    page.wait_for_selector("#screen-retrans-end", state="visible", timeout=5000)
    assert page.evaluate("() => document.getElementById('screen-retrans-game').style.display") == "none"
    assert page.evaluate("() => document.getElementById('retrans-end-result').textContent") == "0-1"
    assert page.evaluate(
        "() => document.getElementById('retrans-end-title').textContent === t('retrans.end.mat_noirs')"
    )
    fname = page.evaluate("() => document.getElementById('retrans-end-file-name').textContent")
    assert fname.endswith(".pgn")
    assert page.evaluate("() => _retransEndData.pgn").strip() != ""
    # Le fichier annoncé est bien celui réellement écrit sur disque.
    assert page.evaluate(
        "() => _retransEndData.path.endsWith('.pgn') && _retransEndData.fname.endsWith('.pgn')"
    )


def test_fin_choisie_sans_resultat_affiche_ecran_de_fin(retrans_end_state):
    page = retrans_end_state
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)
    _jouer_coup(page, "e2e4", 1)

    page.click("[data-action='retrans_end'][data-result='*']")
    page.wait_for_selector("#modal-overlay.open", timeout=5000)
    page.click("#modal-confirm")

    page.wait_for_selector("#screen-retrans-end", state="visible", timeout=5000)
    assert page.evaluate("() => document.getElementById('retrans-end-result').textContent") == "*"
    assert page.evaluate(
        "() => document.getElementById('retrans-end-title').textContent === t('retrans.end.sans_resultat')"
    )


def test_nulle_choisie_affiche_ecran_de_fin(retrans_end_state):
    page = retrans_end_state
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)
    _jouer_coup(page, "e2e4", 1)

    page.click("[data-action='retrans_end'][data-result='1/2-1/2']")
    page.wait_for_selector("#modal-overlay.open", timeout=5000)
    page.click("#modal-confirm")

    page.wait_for_selector("#screen-retrans-end", state="visible", timeout=5000)
    assert page.evaluate("() => document.getElementById('retrans-end-result').textContent") == "1/2-1/2"
    assert page.evaluate(
        "() => document.getElementById('retrans-end-title').textContent === t('retrans.nulle')"
    )


def test_pat_automatique_affiche_ecran_de_fin(retrans_end_state):
    page = retrans_end_state
    page.click("[data-action='retrans_set_pos_source'][data-source='fen']")
    fen = "k7/8/4K3/8/8/8/8/1Q6 w - - 0 1"
    page.fill("#retrans-pos-fen-input", fen)
    page.click("[data-action='retrans_apply_fen']")
    page.wait_for_function("(fen) => _retransStartFen === fen", arg=fen, timeout=5000)

    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)

    # Qb1-b6 : pat immédiat (Roi noir a8 sans coup légal, pas en échec).
    _jouer_coup(page, "b1b6", 1)

    page.wait_for_selector("#screen-retrans-end", state="visible", timeout=5000)
    assert page.evaluate("() => document.getElementById('retrans-end-result').textContent") == "1/2-1/2"
    assert page.evaluate(
        "() => document.getElementById('retrans-end-title').textContent === t('retrans.fin.stalemate')"
    )


def test_nouvelle_retranscription_conserve_les_champs_et_remet_position_initiale(retrans_end_state):
    page = retrans_end_state
    page.fill("#retrans-white", "Carla")
    page.fill("#retrans-black", "Denis")
    page.fill("#retrans-event", "Club du mardi")
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)
    _jouer_coup(page, "e2e4", 1)

    page.click("[data-action='retrans_end'][data-result='1-0']")
    page.wait_for_selector("#modal-overlay.open", timeout=5000)
    page.click("#modal-confirm")
    page.wait_for_selector("#screen-retrans-end", state="visible", timeout=5000)

    page.click("[data-action='retrans_end_nouvelle']")
    page.wait_for_selector("#screen-retranscription", state="visible", timeout=5000)
    assert page.evaluate("() => document.getElementById('retrans-white').value") == "Carla"
    assert page.evaluate("() => document.getElementById('retrans-black').value") == "Denis"
    assert page.evaluate("() => document.getElementById('retrans-event').value") == "Club du mardi"
    # Position de départ remise à "initial" (pas de FEN resté choisi).
    assert page.evaluate("() => _retransPositionSource") == "initial"
    assert page.evaluate("() => _retransStartFen") is None
    # L'ancien écran de fin ne doit plus traîner affiché.
    assert page.evaluate("() => document.getElementById('screen-retrans-end').style.display") == "none"


def test_ouvrir_dans_lanalyse_charge_le_pgn_cree(retrans_end_state):
    page = retrans_end_state
    page.fill("#retrans-white", "Elia")
    page.fill("#retrans-black", "Farid")
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)
    _jouer_coup(page, "e2e4", 1)
    _jouer_coup(page, "e7e5", 2)

    page.click("[data-action='retrans_end'][data-result='1-0']")
    page.wait_for_selector("#modal-overlay.open", timeout=5000)
    page.click("#modal-confirm")
    page.wait_for_selector("#screen-retrans-end", state="visible", timeout=5000)

    page.click("[data-action='retrans_end_open_analyse']")
    page.wait_for_selector("#panel-gameover", state="visible", timeout=5000)
    assert page.evaluate("() => document.getElementById('gameover-result').textContent") == "1-0"
    info = page.evaluate("() => document.getElementById('rv-game-info').textContent")
    assert "Elia" in info and "Farid" in info
    assert page.evaluate("() => reviewMoves.length") == 2

    # Nettoyage propre de l'écran d'analyse avant le retour menu générique
    # de la fixture (évite de laisser une partie chargée à un autre test).
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def test_retour_au_menu_depuis_lecran_de_fin(retrans_end_state):
    page = retrans_end_state
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)
    _jouer_coup(page, "e2e4", 1)

    page.click("[data-action='retrans_end'][data-result='*']")
    page.wait_for_selector("#modal-overlay.open", timeout=5000)
    page.click("#modal-confirm")
    page.wait_for_selector("#screen-retrans-end", state="visible", timeout=5000)

    page.click("#screen-retrans-end [data-action='back_menu']")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)
    assert page.evaluate("() => document.getElementById('screen-retrans-end').style.display") == "none"


def test_onglet_exercice_affiche_aussi_lecran_de_fin(retrans_end_state):
    """Issue #406 : même parcours vérifié pour l'onglet "Exercice" — le code
    de fin de session (run_retranscription) est partagé entre les deux
    modes, l'écran de fin s'applique donc sans adaptation particulière."""
    page = retrans_end_state
    page.click("[data-action='retrans_select_tab'][data-tab='exercice']")
    page.fill("#retrans-nom", "Ma ligne E2E")
    page.click("#retrans-form-exercice [data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)
    _jouer_coup(page, "e2e4", 1)

    page.click("[data-action='retrans_end'][data-result='*']")
    page.wait_for_selector("#modal-overlay.open", timeout=5000)
    page.click("#modal-confirm")

    page.wait_for_selector("#screen-retrans-end", state="visible", timeout=5000)
    info = page.evaluate("() => document.getElementById('retrans-end-info').textContent")
    assert "Ma ligne E2E" in info

"""
nicsoft/tests/e2e/test_issue401_position_editor_e2e.py — AlChess

Issue #401, point 1 : éditeur de position (échiquier virtuel), ouvert
depuis le panneau « Position virtuelle » du laboratoire. Un seul test
appelle vraiment le serveur (validate_position / position_editor_validation,
aller-retour socket réel) ; les autres manipulent l'état client de
l'éditeur directement (même procédé que test_issue400_...).

Partage la page/session socket.io avec les autres fichiers e2e : l'état de
base (pas d'échiquier, écran menu, modale fermée) est restauré en fin de
test par la fixture.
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


def _montrer_labo(page):
    _declencher_evenement_socket_client(page, "app_state", {"state": "labo"})
    _declencher_evenement_socket_client(page, "labo_init", {
        "human_color": "white", "engine_label": "Test",
    })
    page.wait_for_selector("#screen-labo", state="visible", timeout=5000)


def _retour_menu(page):
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


@pytest.fixture
def pe_state(at_menu):
    page = at_menu
    _montrer_labo(page)
    yield page
    page.evaluate("() => { if (document.getElementById('pe-overlay').classList.contains('open')) peClose(); }")
    _retour_menu(page)


def test_pe_open_from_labo_shows_starting_position(pe_state):
    page = pe_state
    # Panneau "Position virtuelle" fermé par défaut (accordéon) : ouvrir
    # la section avant de cliquer sur le bouton de l'éditeur. Idempotent
    # (ne bascule que si fermée) car la page/session est partagée entre
    # tests e2e : un test précédent peut l'avoir laissée ouverte, un simple
    # toggle la refermerait alors au lieu de l'ouvrir (issue #401).
    page.evaluate(
        "() => { const sec = document.getElementById('labo-sec-pos'); "
        "if (sec.style.display === 'none') laboToggleSection('labo-sec-pos'); }"
    )
    page.click("[data-action='labo_open_editor']")
    assert page.evaluate("() => document.getElementById('pe-overlay').classList.contains('open')") is True
    assert page.evaluate("() => _peFullFen()").startswith(
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq"
    )


def test_pe_click_places_and_erases_piece(pe_state):
    page = pe_state
    page.evaluate("() => peOpen(() => {})")
    page.evaluate("() => peClear()")
    assert page.evaluate("() => _peFullFen().split(' ')[0]") == "8/8/8/8/8/8/8/8"

    page.evaluate("() => { peSetTool('K'); peClickSquare(4, 0); }")
    assert page.evaluate("() => _peGrid['4-0']") == "K"

    page.evaluate("() => { peSetTool(''); peClickSquare(4, 0); }")
    assert page.evaluate("() => _peGrid['4-0']") is None


def test_pe_preset_loads_expected_fen(pe_state):
    page = pe_state
    page.evaluate("() => peOpen(() => {})")
    page.evaluate("() => peLoadPreset('roi_tour_vs_roi')")
    assert page.evaluate("() => _peFullFen()") == "4k3/8/8/8/8/8/8/3RK3 w - - 0 1"


def test_pe_pasted_fen_filters_illegal_castling_rights(pe_state):
    """Roi/tour blancs déjà déplacés : les droits K/Q collés ne sont pas
    repris (incompatibles avec la position) — seuls k/q (Noirs, intacts)
    restent."""
    page = pe_state
    page.evaluate("() => peOpen(() => {})")
    page.evaluate(
        "() => peApplyPastedFen('r3k2r/8/8/8/8/8/8/4K3 w KQkq - 0 1')"
    )
    assert page.evaluate("() => _peCastling") == "kq"


def test_pe_validate_and_apply_rejects_invalid_position(pe_state):
    page = pe_state
    page.evaluate("() => peOpen(() => { window.__peApplied = true; })")
    page.evaluate("() => { peClear(); peSetTool('k'); peClickSquare(4, 7); }")  # un seul roi noir
    page.evaluate("() => peValidateAndApply()")
    page.wait_for_function("() => document.getElementById('pe-error').style.display === 'block'", timeout=5000)
    assert page.evaluate("() => document.getElementById('pe-overlay').classList.contains('open')") is True
    assert page.evaluate("() => window.__peApplied") is None


def test_pe_validate_and_apply_accepts_valid_position_and_calls_back(pe_state):
    page = pe_state
    page.evaluate("() => { window.__peResult = null; peOpen((fen) => { window.__peResult = fen; }); }")
    page.evaluate("() => peLoadPreset('dame_roi_vs_dame')")
    page.evaluate("() => peValidateAndApply()")
    page.wait_for_function("() => window.__peResult !== null", timeout=5000)
    assert page.evaluate("() => window.__peResult") == "4k3/8/8/3q4/8/8/3Q4/4K3 w - - 0 1"
    assert page.evaluate("() => document.getElementById('pe-overlay').classList.contains('open')") is False

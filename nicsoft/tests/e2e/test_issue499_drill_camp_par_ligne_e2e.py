"""
nicsoft/tests/e2e/test_issue499_drill_camp_par_ligne_e2e.py — AlChess

Issue #499 : quand un Drill mélange des lignes personnelles jouées avec
les Blancs et d'autres avec les Noirs, le camp doit suivre la ligne tirée
à CHAQUE passage — jamais un camp fixé une fois pour toute la session.
Côté client (app_exercices.js), seule source : le champ "human_color" de
chaque évènement "exercice_init"/"exercice_wait_position"
(_exApplyHumanColor), jamais un calcul local.

Ce test e2e vérifie, après un changement de camp simulé par
"exercice_wait_position" (nouvelle ligne tirée, Blancs → Noirs) :
  - le sens de l'échiquier (_exBoardFlipped) ;
  - le nom du joueur en bas ("Vous (Blancs)" → "Vous (Noirs)") ;
  - les pièces qu'Alain peut déplacer en mode virtuel (_exHumanColor,
    seule couleur autorisée au premier clic — issue #479) : celles de son
    nouveau camp seulement, jamais celles de l'ancien.

Purement côté client (simulation d'évènements socket — même procédé que
test_issue493_drill_retry_non_compte_e2e.py / test_issue479_virtual_board_
unification_e2e.py), aucun vrai Drill lancé côté serveur. Partage la
page/session socket.io avec les autres fichiers e2e (conftest.py). État de
base (écran menu, mode virtuel désactivé) restauré en fin de test.
"""
import pytest

pytestmark = pytest.mark.slow

# Position avec une pièce de chaque camp, en dehors des rois (cavalier blanc
# c2, pion noir d4) — même position que test_issue479_virtual_board_
# unification_e2e.py, pour distinguer sans ambiguïté quel camp est
# sélectionnable après le changement de camp.
_FEN_PLACEMENT = "4k3/8/8/8/3p4/8/2N5/4K3"


def _fire(page, event, data):
    page.evaluate(
        "([event, data]) => { "
        "const cbs = socket.listeners(event) || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, data],
    )


def _click(page, sq_id):
    page.evaluate("(id) => document.getElementById(id).click()", sq_id)


def _virt_selected(page):
    return page.evaluate("() => _virtSelected")


def _retour_menu(page):
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


@pytest.fixture
def camp_state(at_menu):
    page = at_menu
    page.evaluate("() => { _virtualMode = true; }")
    _fire(page, "app_state", {"state": "exercice_running"})
    # Session de Drill (issue #499) : camp initial Blancs.
    _fire(page, "exercice_init", {
        "human_color": "white",
        "ouverture": {"id": "drill_multi", "nom": "Drill (2 lignes)", "drill_lignes": 2, "drill_groupe": None},
        "variete": 2,
    })
    page.wait_for_selector("#screen-exercice-running", state="visible", timeout=5000)
    yield page
    page.evaluate(
        """() => {
            const overlay = document.getElementById('virt-promo-overlay');
            if (overlay) overlay.remove();
            _virtSelected = null;
            _virtLegalDests = [];
            _virtualMode = false;
        }"""
    )
    _retour_menu(page)


def test_etat_initial_blancs_non_retourne_et_nom_blancs(camp_state):
    page = camp_state
    assert page.evaluate("() => _exBoardFlipped") is False
    assert page.evaluate("() => _exHumanColor") == "w"
    bottom = page.locator("#ex-player-bottom").text_content()
    assert bottom == page.evaluate("() => t('exercices.vous_blancs')")


def test_changement_de_camp_retourne_echiquier_et_renomme_joueur(camp_state):
    """"exercice_wait_position" avec un nouveau camp (nouvelle ligne de
    Drill tirée, issue #499) : le sens de l'échiquier et le nom du joueur
    en bas doivent suivre IMMÉDIATEMENT, avant le premier coup."""
    page = camp_state
    _fire(page, "exercice_wait_position", {
        "fen": _FEN_PLACEMENT, "nom": "Drill (2 lignes)", "move_count": 0,
        "human_color": "black",
    })
    assert page.evaluate("() => _exBoardFlipped") is True
    assert page.evaluate("() => _exHumanColor") == "b"
    bottom = page.locator("#ex-player-bottom").text_content()
    assert bottom == page.evaluate("() => t('exercices.vous_noirs')")


def test_changement_de_camp_pieces_deplacables_suivent_le_nouveau_camp(camp_state):
    """Mode virtuel : après le changement de camp, seules les pièces du
    NOUVEAU camp d'Alain (Noirs) sont sélectionnables au premier clic —
    jamais celles de l'ancien camp (Blancs), même pièce/même échiquier."""
    page = camp_state
    _fire(page, "exercice_wait_position", {
        "fen": _FEN_PLACEMENT, "nom": "Drill (2 lignes)", "move_count": 0,
        "human_color": "black",
    })
    _fire(page, "exercice_position", {
        "fen": f"{_FEN_PLACEMENT} b - - 0 1", "from": None, "to": None,
        "human_turn": True, "move_num": 1,
    })

    _click(page, "ex-sq-2-1")  # c2 : cavalier BLANC — ancien camp, jamais sélectionnable
    assert _virt_selected(page) is None

    _click(page, "ex-sq-3-3")  # d4 : pion NOIR — nouveau camp d'Alain
    assert _virt_selected(page) == "3-3"

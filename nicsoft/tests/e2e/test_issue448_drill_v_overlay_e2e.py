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

Issue #491 (complète ce fichier plutôt que d'en créer un nouveau, même
"grand V" de fin de ligne) : à la fin d'une ligne de Drill, le nom de la
ligne tirée (groupe + numéro, même calcul que la carte "Mes lignes",
_exLigneLabel dans app_exercices.js) s'affiche dans la zone d'info
(#ex-run-info, vide pendant un Drill), à partir de "drill_line_source"
porté par "exercice_end_of_line" — jamais avant. Il s'efface au début de
la ligne suivante ("exercice_wait_position"). Hors Drill (ligne seule,
catalogue), rien ne change : cette zone garde la description affichée
depuis "exercice_init" pendant toute la session.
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


# ── Issue #491 : nom de la ligne de Drill affiché en fin de ligne ──────────

def _init_drill(page, lignes_count=2):
    """Simule exercice_init pour un Drill (drill_lignes renseigné) — pose
    _exIsDrill à true côté client, condition d'affichage du nom de ligne."""
    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {
            "id": "drill_multi", "nom": f"Drill ({lignes_count} lignes)",
            "camp_suggere": "white", "drill_lignes": lignes_count, "drill_groupe": None,
        },
        "human_color": "white", "variete": lignes_count,
    })


def test_nom_ligne_drill_affiche_a_la_fin_avec_bon_numero(ex_state):
    """À la fin d'une ligne de Drill, #ex-run-info (vide pendant la ligne,
    exercice_init sans "desc" pour l'ouverture synthétique) affiche "Groupe
    — Ligne N" — même numéro que sur la carte "Mes lignes" (_exLigneLabel,
    calcul partagé, jamais recopié) — puis sa description."""
    page = ex_state
    _init_drill(page)
    page.evaluate("""() => {
        _exMesLignes = [
            {id: "a", nom: "Groupe", source: "a.pgn", desc: "Premiere ligne", line: ["e4"], init: []},
            {id: "b", nom: "Groupe", source: "b.pgn", desc: "Deuxieme ligne", line: ["e4", "e5"], init: []},
        ];
    }""")
    assert page.locator("#ex-run-info").text_content() == ""

    _declencher_evenement_socket_client(page, "exercice_end_of_line", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        "moves": 5, "nom": "Drill (2 lignes)", "can_continue": False,
        "drill_line_source": "b.pgn",
    })
    attendu_label = page.evaluate("() => t('exercices.ligne_n', {n: 2})")
    info_html = page.locator("#ex-run-info").inner_html()
    assert "Groupe" in info_html
    assert attendu_label in info_html
    assert "Deuxieme ligne" in info_html
    assert "Premiere ligne" not in info_html


def test_nom_ligne_drill_efface_au_debut_de_la_ligne_suivante(ex_state):
    """Le nom reste affiché tant que la ligne suivante n'a pas commencé,
    et disparaît dès "exercice_wait_position" (tirage suivant ou
    recommencement, voir docstring de l'extension #491 en tête de
    fichier)."""
    page = ex_state
    _init_drill(page, lignes_count=1)
    page.evaluate("""() => {
        _exMesLignes = [
            {id: "a", nom: "Groupe", source: "a.pgn", desc: "", line: ["e4"], init: []},
        ];
    }""")

    _declencher_evenement_socket_client(page, "exercice_end_of_line", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        "moves": 1, "nom": "Drill (1 lignes)", "can_continue": False,
        "drill_line_source": "a.pgn",
    })
    assert page.locator("#ex-run-info").text_content() != ""

    _declencher_evenement_socket_client(page, "exercice_wait_position", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        "nom": "Drill (1 lignes)", "move_count": 1,
    })
    assert page.locator("#ex-run-info").text_content() == ""


def test_nom_ligne_hors_drill_jamais_remplace(ex_state):
    """Ligne seule (hors Drill) : #ex-run-info garde la description de
    l'ouverture affichée depuis exercice_init pendant toute la session,
    jamais remplacée par un nom de ligne — comportement inchangé (issue
    #491, périmètre strictement limité au Drill)."""
    page = ex_state
    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {
            "id": "ma_ligne", "nom": "Ma ligne", "desc": "Une description",
            "eco": "", "camp_suggere": "white",
        },
        "human_color": "white", "variete": 1,
    })
    assert page.locator("#ex-run-info").text_content() == "Une description"

    _declencher_evenement_socket_client(page, "exercice_end_of_line", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        "moves": 1, "nom": "Ma ligne", "can_continue": False,
    })
    assert page.locator("#ex-run-info").text_content() == "Une description"

"""
nicsoft/tests/e2e/test_issue493_drill_retry_non_compte_e2e.py — AlChess

Issue #493 : bouton « Recommencer cette ligne (non comptée) »
(#ex-btn-retry-same, app_exercices.js) :
  - visible seulement en Drill (_exIsDrill, posé par "exercice_init") —
    jamais pour une ligne jouée seule ni le catalogue d'ouvertures ;
  - un clic envoie l'action "exercice_retry_same" (capturée ici via
    window.sendAction, jamais réellement émise au serveur — voir fixture
    ex_state) ;
  - le bilan de fin de ligne ("exercice_end_of_line", champ bilan.uncounted,
    posé côté serveur par ExerciceSession._finalize_line_stats) affiche la
    mention "non compté" (clé i18n exercices.bilan_ligne.non_compte)
    quand ce passage n'a rien écrit dans les statistiques, jamais sinon ;
  - le nom de la ligne de Drill (issue #491, drill_line_source) n'est
    jamais révélé par un recommencement : "exercice_wait_position" efface
    #ex-run-info exactement comme pour un début de ligne normal, qu'il
    s'agisse de "exercice_retry" (déjà couvert par
    test_issue448_drill_v_overlay_e2e.py) ou de ce nouveau bouton.

Purement côté client (simulation d'évènements socket, même procédé que
test_issue448_drill_v_overlay_e2e.py) — aucun vrai Drill lancé côté
serveur, aucune action réellement émise (sendAction remplacé). Partage la
page/session socket.io avec les autres fichiers e2e (conftest.py). État de
base (écran menu, onglet Blancs, _virtualMode désactivé) restauré en fin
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
    page.evaluate("() => { window.sendAction = window.__sendActionAvant493 || window.sendAction; }")
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)
    page.evaluate("() => { _virtualMode = false; }")


@pytest.fixture
def ex_state(at_menu):
    page = at_menu
    # Capture les actions sans jamais les émettre réellement au serveur
    # (aucun vrai Drill n'est en cours côté serveur pendant ces tests).
    page.evaluate(
        "() => { "
        "window.__sendActionAvant493 = window.sendAction; "
        "window.__actions493 = []; "
        "window.sendAction = (a) => { window.__actions493.push(a); }; "
        "}"
    )
    _montrer_exercice_running(page)
    yield page
    _retour_menu(page)


def _init_drill(page, lignes_count=1):
    """Simule exercice_init pour un Drill — pose _exIsDrill à true côté
    client, condition d'affichage du nouveau bouton (comme pour le nom de
    ligne de fin, issue #491)."""
    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {
            "id": "drill_multi", "nom": f"Drill ({lignes_count} lignes)",
            "camp_suggere": "white", "drill_lignes": lignes_count, "drill_groupe": None,
        },
        "human_color": "white", "variete": lignes_count,
    })


def _init_ligne_seule(page):
    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {
            "id": "ma_ligne", "nom": "Ma ligne", "desc": "Une description",
            "eco": "", "camp_suggere": "white",
        },
        "human_color": "white", "variete": 1,
    })


# ── Point 1 : visible en Drill seulement ────────────────────────────────────

def test_bouton_visible_en_drill(ex_state):
    page = ex_state
    _init_drill(page)
    assert page.locator("#ex-btn-retry-same").is_visible()


def test_bouton_absent_hors_drill_ligne_seule(ex_state):
    page = ex_state
    _init_ligne_seule(page)
    assert not page.locator("#ex-btn-retry-same").is_visible()


# ── Clic → action exercice_retry_same ───────────────────────────────────────

def test_clic_envoie_exercice_retry_same(ex_state):
    page = ex_state
    _init_drill(page)
    page.evaluate("() => { window.__actions493 = []; }")
    page.locator("#ex-btn-retry-same").click()
    actions = page.evaluate("() => window.__actions493")
    assert {"type": "exercice_retry_same"} in actions


# ── Mention "non compté" dans le bilan ──────────────────────────────────────

def test_mention_non_compte_affichee_si_bilan_uncounted(ex_state):
    page = ex_state
    _init_drill(page)
    _declencher_evenement_socket_client(page, "exercice_end_of_line", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        "moves": 1, "nom": "Drill (1 lignes)", "can_continue": False,
        "bilan": {"flawless": True, "errors": [], "goods": [], "duration_sec": 1.0, "uncounted": True},
    })
    attendu = page.evaluate("() => t('exercices.bilan_ligne.non_compte')")
    instructions_html = page.locator("#ex-run-instructions").inner_html()
    assert attendu in instructions_html


def test_mention_non_compte_absente_si_bilan_compte(ex_state):
    page = ex_state
    _init_drill(page)
    _declencher_evenement_socket_client(page, "exercice_end_of_line", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        "moves": 1, "nom": "Drill (1 lignes)", "can_continue": False,
        "bilan": {"flawless": True, "errors": [], "goods": [], "duration_sec": 1.0, "uncounted": False},
    })
    attendu = page.evaluate("() => t('exercices.bilan_ligne.non_compte')")
    instructions_html = page.locator("#ex-run-instructions").inner_html()
    assert attendu not in instructions_html


# ── Point 8 : le nom de la ligne n'est jamais révélé par un recommencement ──

def test_nom_ligne_non_revele_apres_recommencement_non_compte(ex_state):
    """Même garantie que pour "exercice_retry" (test_issue448_drill_v_
    overlay_e2e.py, issue #491) : le nom affiché en fin de ligne s'efface
    dès "exercice_wait_position", quel que soit le bouton qui a déclenché
    le recommencement côté serveur — ce dernier n'envoie jamais
    "drill_line_source" avant une vraie fin de ligne."""
    page = ex_state
    _init_drill(page)
    page.evaluate("""() => {
        _exMesLignes = [
            {id: "a", nom: "Groupe", source: "a.pgn", desc: "Premiere ligne", line: ["e4"], init: []},
        ];
    }""")
    _declencher_evenement_socket_client(page, "exercice_end_of_line", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        "moves": 1, "nom": "Drill (1 lignes)", "can_continue": False,
        "drill_line_source": "a.pgn",
    })
    assert page.locator("#ex-run-info").text_content() != ""

    page.locator("#ex-btn-retry-same").click()
    _declencher_evenement_socket_client(page, "exercice_wait_position", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        "nom": "Drill (1 lignes)", "move_count": 1,
    })
    assert page.locator("#ex-run-info").text_content() == ""

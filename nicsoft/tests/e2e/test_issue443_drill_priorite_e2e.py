"""
nicsoft/tests/e2e/test_issue443_drill_priorite_e2e.py — AlChess

Issue #443 : case « Jouer en priorité les lignes ratées », onglet
★ Mes lignes de l'écran Exercices — décochée par défaut, retenue entre les
séances (localStorage, même mécanisme que niclink_show_legal), et son état
transmis au serveur dans l'action "start_drill" (champ prioritize_missed).
Le tirage pondéré lui-même (Python, DrillSession._line_weight) est testé
sans navigateur dans test_issue443_drill_priorite.py.

Page/session socket.io PARTAGÉES avec les autres fichiers e2e (fixture
`at_menu`, voir conftest.py) : écran Exercices atteint en simulant
directement l'évènement socket "app_state" avec des lignes personnelles
FACTICES (jamais le vrai fichier mes_lignes.json de l'utilisateur, jamais
de vrai Drill lancé côté serveur). État de base (écran menu, localStorage
de la préférence, onglet) restauré en fin de test.
"""
import pytest

pytestmark = pytest.mark.slow

_LIGNE_FICTIVE = {
    "id": "fictive1", "nom": "Groupe fictif issue443", "eco": "", "desc": "",
    "init": [], "line": ["d2d4", "d7d5"], "camp_suggere": "white", "source": "fictive1.pgn",
}


def _declencher_evenement_socket_client(page, event, data):
    page.evaluate(
        "([event, data]) => { "
        "const cbs = socket.listeners(event) || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, data],
    )


def _montrer_mes_lignes(page):
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "exercices", "ouvertures": [], "mes_lignes": [_LIGNE_FICTIVE], "ligne_stats": {},
    })
    page.wait_for_selector("#screen-exercices", state="visible", timeout=5000)
    page.evaluate("() => exSelectTab('mes-lignes')")
    page.wait_for_selector("#ex-drill-bar", state="visible", timeout=5000)
    page.wait_for_selector(".ex-drill-check", state="visible", timeout=5000)


def _retour_menu(page):
    # Onglet par défaut ("white") restauré AVANT de quitter — _exTab est un
    # état JS global qui survit au retour menu (partagé avec les autres
    # fichiers e2e, page/session unique) ; sans ce reset, le prochain test
    # arrivant sur Exercices retrouverait l'onglet "mes-lignes" encore actif
    # (barre Drill visible à la place de la barre Variété/← Menu normale).
    page.evaluate("() => exSelectTab('white')")
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


@pytest.fixture
def mes_lignes_state(at_menu):
    page = at_menu
    page.evaluate("() => localStorage.removeItem('niclink_drill_prioritize_missed')")
    _montrer_mes_lignes(page)
    yield page
    # État de base restauré : case décochée, préférence effacée, onglet par
    # défaut, retour menu.
    page.evaluate("() => localStorage.removeItem('niclink_drill_prioritize_missed')")
    _retour_menu(page)


def _capturer_start_drill(page):
    """Coche la première ligne et lance exLancerDrill() en interceptant
    socket.emit("action", ...) — jamais un vrai Drill côté serveur."""
    return page.evaluate(
        """() => {
            document.querySelector('.ex-drill-check').checked = true;
            exDrillUpdateCount();
            const orig = socket.emit;
            let captured = null;
            socket.emit = function(name, data) {
                if (name === "action" && data.type === "start_drill") { captured = data; return; }
                return orig.apply(this, arguments);
            };
            try {
                exLancerDrill();
            } finally {
                socket.emit = orig;
            }
            return captured;
        }"""
    )


def test_case_decochee_par_defaut(mes_lignes_state):
    page = mes_lignes_state
    chk = page.locator("#ex-drill-priorite")
    assert chk.is_visible()
    assert not chk.is_checked()


def test_infobulle_sans_jargon_present(mes_lignes_state):
    page = mes_lignes_state
    attendu = page.evaluate("() => t('exercices.drill.priorite_title')")
    assert attendu  # sanity : la clé existe dans les 3 locales (I18N.md)
    # Locator scopé à CE label précis — depuis l'issue #449, une 2e case
    # (.ex-drill-priority elle aussi) existe à côté pour « lignes jamais
    # jouées », voir test_issue449_drill_priorite_neuves_e2e.py.
    titre = page.locator("label.ex-drill-priority:has(#ex-drill-priorite)").get_attribute("title")
    assert titre == attendu


def test_case_cochee_persistee_dans_localstorage_et_au_retour(mes_lignes_state):
    page = mes_lignes_state
    page.locator("#ex-drill-priorite").check()
    assert page.evaluate("() => localStorage.getItem('niclink_drill_prioritize_missed')") == "true"

    # Quitter puis revenir sur l'écran Exercices : la case reste cochée.
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)
    _montrer_mes_lignes(page)
    assert page.locator("#ex-drill-priorite").is_checked()

    page.locator("#ex-drill-priorite").uncheck()
    assert page.evaluate("() => localStorage.getItem('niclink_drill_prioritize_missed')") == "false"


def test_action_start_drill_transporte_la_preference(mes_lignes_state):
    page = mes_lignes_state

    page.locator("#ex-drill-priorite").uncheck()
    captured = _capturer_start_drill(page)
    assert captured is not None
    assert captured["type"] == "start_drill"
    assert captured["prioritize_missed"] is False

    page.locator("#ex-drill-priorite").check()
    captured = _capturer_start_drill(page)
    assert captured["prioritize_missed"] is True

"""
nicsoft/tests/e2e/test_issue443_drill_priorite_e2e.py — AlChess

Issue #443 : case « Jouer en priorité les lignes ratées », onglet
★ Mes lignes de l'écran Exercices — décochée par défaut, transmise au
serveur dans l'action "start_drill" (champ prioritize_missed). Retenue
d'un lancement d'AlChess à l'autre CÔTÉ SERVEUR (data/config.json,
drill_prioritize_missed, issue #478 — remplace l'ancien localStorage, lié
à l'adresse complète de la page/port qui peut changer d'un lancement à
l'autre). Le tirage pondéré lui-même (Python, DrillSession._line_weight)
est testé sans navigateur dans test_issue443_drill_priorite.py ; la
mémorisation serveur elle-même (config_manager, _exercices_menu_payload)
est testée sans navigateur dans test_issue478_drill_priorite_config.py.

Page/session socket.io PARTAGÉES avec les autres fichiers e2e (fixture
`at_menu`, voir conftest.py) : la plupart des tests ci-dessous atteignent
l'écran Exercices en simulant directement l'évènement socket "app_state"
avec des lignes personnelles FACTICES (jamais le vrai fichier
mes_lignes.json de l'utilisateur, jamais de vrai Drill lancé côté
serveur). La persistance serveur, elle, est vérifiée par un VRAI
aller-retour socket.io (sendAction "mode"/"exercices" puis "app_state" en
retour, comme à une relance réelle de l'application après changement de
port) — jamais `page.reload()` (interdit, voir test_issue439 : ouvrirait
une nouvelle session socket.io, contraire à « UNE page Playwright + UNE
session socket.io »). État de base (écran menu, réglage serveur, onglet)
restauré en fin de test.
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
        "drill_prioritize_missed": False, "drill_prioritize_new": False,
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


def _reset_pref_js(page):
    # Pas de localStorage depuis l'issue #478 — seule la variable JS en
    # cache doit être remise à zéro ici (la synthèse _montrer_mes_lignes
    # ci-dessus fournit de toute façon explicitement les 2 réglages à
    # False, qui l'emportent de toute façon via le gestionnaire app_state
    # propre à app_exercices.js).
    page.evaluate("() => { _exDrillPrioritizeMissed = false; }")


@pytest.fixture
def mes_lignes_state(at_menu):
    page = at_menu
    _reset_pref_js(page)
    _montrer_mes_lignes(page)
    yield page
    _reset_pref_js(page)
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


def test_case_cochee_declenche_config_save_et_rien_d_autre(mes_lignes_state):
    """Cocher/décocher la case émet bien l'évènement `config_save` existant
    avec SA SEULE clé (drill_prioritize_missed) — jamais localStorage,
    jamais un autre réglage touché (issue #478)."""
    page = mes_lignes_state

    def _cocher_et_capturer(checked):
        return page.evaluate(
            """(checked) => {
                const orig = socket.emit;
                let captured = null;
                socket.emit = function(name, data) {
                    if (name === "config_save") { captured = data; return; }
                    return orig.apply(this, arguments);
                };
                const chk = document.getElementById('ex-drill-priorite');
                chk.checked = checked;
                chk.dispatchEvent(new Event('change'));
                socket.emit = orig;
                return captured;
            }""",
            checked,
        )

    assert _cocher_et_capturer(True) == {"drill_prioritize_missed": True}
    assert _cocher_et_capturer(False) == {"drill_prioritize_missed": False}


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


def _config_save_et_attendre(page, payload):
    page.evaluate(
        "(payload) => new Promise((resolve) => { "
        "const once = () => { socket.off('config_saved', once); resolve(); }; "
        "socket.on('config_saved', once); "
        "socket.emit('config_save', payload); "
        "})",
        payload,
    )


def _entrer_exercices_reel(page):
    """Navigation RÉELLE vers l'écran Exercices (sendAction 'mode'/
    'exercices', comme un vrai clic du menu) — PAS la simulation
    _montrer_mes_lignes ci-dessus : passe réellement par
    launch_exercices()/_exercices_menu_payload() côté serveur, donc par le
    VRAI data/config.json isolé du serveur de test (voir conftest.py)."""
    page.evaluate(
        "() => new Promise((resolve) => { "
        "const once = (data) => { if (data.state !== 'exercices') return; "
        "socket.off('app_state', once); resolve(); }; "
        "socket.on('app_state', once); "
        "sendAction({type: 'mode', value: 'exercices'}); "
        "})"
    )
    page.wait_for_selector("#screen-exercices", state="visible", timeout=5000)
    page.evaluate("() => exSelectTab('mes-lignes')")
    page.wait_for_selector("#ex-drill-bar", state="visible", timeout=5000)


def test_case_cochee_persistee_cote_serveur_au_retour(at_menu):
    """Round-trip réel (config_save puis une VRAIE nouvelle arrivée sur
    l'écran Exercices, comme à une relance d'AlChess sur un port
    différent) : la case cochée reste cochée — même avec un localStorage
    vidé entre-temps, preuve qu'il n'est plus consulté du tout (issue
    #478)."""
    page = at_menu
    try:
        _config_save_et_attendre(page, {"drill_prioritize_missed": False})
        _entrer_exercices_reel(page)
        assert not page.locator("#ex-drill-priorite").is_checked()

        # Coche la case comme un vrai utilisateur (déclenche le handler
        # onchange="exDrillSavePrioritizePref(...)" réel, qui émet
        # config_save) — attend la confirmation réelle du serveur de test
        # avant de continuer (sinon la navigation suivante peut relire
        # config.json avant la fin de l'écriture disque, course déjà
        # observée pour lichess_favorite_cadence, voir #418).
        page.evaluate(
            "() => new Promise((resolve) => { "
            "const once = () => { socket.off('config_saved', once); resolve(); }; "
            "socket.on('config_saved', once); "
            "const chk = document.getElementById('ex-drill-priorite'); "
            "chk.checked = true; "
            "chk.dispatchEvent(new Event('change')); "
            "})"
        )

        page.evaluate("() => sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)

        # Localstorage vidé AVANT la ré-arrivée : équivaut à un changement
        # de port d'un lancement d'AlChess à l'autre — la case doit malgré
        # tout revenir cochée, puisqu'elle n'est plus jamais lue de là.
        page.evaluate("() => localStorage.clear()")

        _entrer_exercices_reel(page)
        assert page.locator("#ex-drill-priorite").is_checked()
    finally:
        _config_save_et_attendre(page, {"drill_prioritize_missed": False})
        page.evaluate("() => exSelectTab('white')")
        page.evaluate("() => sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)

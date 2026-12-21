"""
nicsoft/tests/e2e/test_issue449_drill_priorite_neuves_e2e.py — AlChess

Issue #449, écran Exercices / onglet ★ Mes lignes :
  - case indépendante « Jouer en priorité les lignes jamais jouées »
    (#ex-drill-priorite-neuves), décochée par défaut, persistée dans
    localStorage (niclink_drill_prioritize_new) et transmise au serveur
    dans l'action "start_drill" (champ prioritize_new), combinable avec
    #ex-drill-priorite (prioritize_missed) ;
  - bouton d'aide « ? » commun aux deux cases (modal informatif) ;
  - bouton de remise à zéro par LIGNE dans l'écran « Mes points faibles ».

Le tirage pondéré lui-même (Python, DrillSession._line_weight) et le
handler socketio exercice_stats_reset(scope="line") sont testés sans
navigateur dans test_issue449_drill_priorite_neuves.py.

Page/session socket.io PARTAGÉES avec les autres fichiers e2e (fixture
`at_menu`, voir conftest.py) : écran Exercices atteint en simulant
directement l'évènement socket "app_state" avec des lignes personnelles
FACTICES (jamais le vrai mes_lignes.json de l'utilisateur, jamais de vrai
Drill lancé côté serveur, jamais de vrai appel exercice_stats_reset réseau
— intercepté côté client). État de base restauré en fin de test (onglet
Blancs, préférences localStorage effacées, écran menu).
"""
import pytest

pytestmark = pytest.mark.slow

_LIGNE_FICTIVE = {
    "id": "fictive1", "nom": "Groupe fictif issue449", "eco": "", "desc": "",
    "init": [], "line": ["d2d4", "d7d5"], "camp_suggere": "white", "source": "fictive1.pgn",
}

_BILAN_UNE_LIGNE = {
    "reset_at": None,
    "groups": [
        {
            "nom": "Groupe fictif issue449",
            "line_keys": ["fictive1.pgn"],
            "played": 2, "flawless": 1, "avg_duration_sec": 10.0, "last_played": None,
            "lines": [
                {
                    "source": "fictive1.pgn", "label": "1.d4 d5",
                    "played": 2, "flawless": 1, "top_errors": [],
                },
            ],
        },
    ],
    "clipboard_text": "...",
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
    page.evaluate("() => exSelectTab('white')")
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _reset_prioritize_prefs(page):
    # Remet aussi à zéro les variables JS globales (pas seulement
    # localStorage) : page/session partagée avec les autres fichiers e2e,
    # qui peuvent avoir coché une case sans que ce changement en mémoire ne
    # soit annulé par un simple removeItem (voir exDrillSavePrioritizePref).
    page.evaluate("() => { exDrillSavePrioritizePref(false); exDrillSavePrioritizeNewPref(false); }")
    page.evaluate("() => localStorage.removeItem('niclink_drill_prioritize_missed')")
    page.evaluate("() => localStorage.removeItem('niclink_drill_prioritize_new')")


@pytest.fixture
def mes_lignes_state(at_menu):
    page = at_menu
    _reset_prioritize_prefs(page)
    _montrer_mes_lignes(page)
    yield page
    _reset_prioritize_prefs(page)
    _retour_menu(page)


def _capturer_start_drill(page):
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


# ── Case indépendante, décochée par défaut ──────────────────────────────────

def test_case_neuves_presente_et_decochee_par_defaut(mes_lignes_state):
    page = mes_lignes_state
    chk = page.locator("#ex-drill-priorite-neuves")
    assert chk.is_visible()
    assert not chk.is_checked()
    # Indépendante de la case "lignes ratées" — pas liée à son état.
    assert not page.locator("#ex-drill-priorite").is_checked()


def test_case_neuves_persistee_independamment(mes_lignes_state):
    page = mes_lignes_state
    page.locator("#ex-drill-priorite-neuves").check()
    assert page.evaluate("() => localStorage.getItem('niclink_drill_prioritize_new')") == "true"
    assert page.evaluate("() => localStorage.getItem('niclink_drill_prioritize_missed')") != "true"

    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)
    _montrer_mes_lignes(page)
    assert page.locator("#ex-drill-priorite-neuves").is_checked()
    assert not page.locator("#ex-drill-priorite").is_checked()

    page.locator("#ex-drill-priorite-neuves").uncheck()
    assert page.evaluate("() => localStorage.getItem('niclink_drill_prioritize_new')") == "false"


def test_action_start_drill_transporte_les_deux_preferences(mes_lignes_state):
    page = mes_lignes_state

    page.locator("#ex-drill-priorite").uncheck()
    page.locator("#ex-drill-priorite-neuves").uncheck()
    captured = _capturer_start_drill(page)
    assert captured["prioritize_missed"] is False
    assert captured["prioritize_new"] is False

    # Les deux cases cochées ensemble (combinables, issue #449).
    page.locator("#ex-drill-priorite").check()
    page.locator("#ex-drill-priorite-neuves").check()
    captured = _capturer_start_drill(page)
    assert captured["prioritize_missed"] is True
    assert captured["prioritize_new"] is True


# ── Aide « ? » ───────────────────────────────────────────────────────────────

def test_aide_affiche_les_deux_regles_sans_jargon(mes_lignes_state):
    page = mes_lignes_state
    page.locator('[data-action="ex_aide_drill_priorite"]').click()
    page.wait_for_selector("#modal-overlay.open", timeout=5000)

    titre = page.locator("#modal-title").inner_text()
    attendu_titre = page.evaluate("() => t('exercices.drill.aide_titre')")
    assert titre == attendu_titre

    contenu = page.locator("#modal-subtitle").inner_text()
    # Les 2 règles sont bien expliquées (texte des clés i18n correspondantes).
    assert "5" in contenu or "6" in contenu  # nombre approximatif de réussites d'affilée
    assert page.evaluate("() => t('exercices.points_faibles.titre')") not in contenu  # sanity : pas le mauvais texte

    page.locator("#modal-confirm").click()
    page.wait_for_selector("#modal-overlay.open", state="hidden", timeout=5000)


# ── Remise à zéro d'UNE ligne, dans « Mes points faibles » ─────────────────

def _montrer_points_faibles(page, data):
    page.evaluate(
        """(data) => {
            document.getElementById('screen-ex-weakpoints').style.display = 'flex';
            exRenderBilan(data);
        }""",
        data,
    )


def _fermer_points_faibles(page):
    page.evaluate("() => document.getElementById('screen-ex-weakpoints').style.display = 'none'")


@pytest.fixture
def wp_state(at_menu):
    page = at_menu
    page.evaluate("() => i18n.load('fr')")
    yield page
    _fermer_points_faibles(page)
    page.evaluate("() => i18n.load('fr')")


def test_bouton_remise_a_zero_par_ligne_present(wp_state):
    page = wp_state
    _montrer_points_faibles(page, _BILAN_UNE_LIGNE)
    attendu = page.evaluate("() => t('exercices.points_faibles.reset_ligne')")
    # Depuis #453, le bouton de ligne est une petite icône compacte (🗑) —
    # le texte complet n'est plus que l'infobulle (title), repérée ici.
    bouton = page.locator(f'#ex-wp-groups button[title="{attendu}"]')
    assert bouton.count() == 1


def test_remise_a_zero_ligne_confirmation_nomme_la_ligne_et_emet_scope_line(wp_state):
    page = wp_state
    _montrer_points_faibles(page, _BILAN_UNE_LIGNE)
    attendu = page.evaluate("() => t('exercices.points_faibles.reset_ligne')")
    page.locator(f'#ex-wp-groups button[title="{attendu}"]').click()
    page.wait_for_selector("#modal-overlay.open", timeout=5000)

    sous_titre = page.locator("#modal-subtitle").inner_text()
    assert "1.d4 d5" in sous_titre  # confirmation nomme bien la ligne (son libellé)

    captured = page.evaluate(
        """() => {
            const orig = socket.emit;
            let captured = null;
            socket.emit = function(name, data) {
                if (name === "exercice_stats_reset") { captured = data; return; }
                return orig.apply(this, arguments);
            };
            document.getElementById('modal-confirm').click();
            socket.emit = orig;
            return captured;
        }"""
    )
    assert captured is not None
    assert captured["scope"] == "line"
    assert captured["source"] == "fictive1.pgn"

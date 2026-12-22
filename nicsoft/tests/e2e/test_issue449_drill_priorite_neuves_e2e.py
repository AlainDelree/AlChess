"""
nicsoft/tests/e2e/test_issue449_drill_priorite_neuves_e2e.py — AlChess

Issue #449, écran Exercices / onglet ★ Mes lignes :
  - case indépendante « Jouer en priorité les lignes jamais jouées »
    (#ex-drill-priorite-neuves), décochée par défaut, transmise au serveur
    dans l'action "start_drill" (champ prioritize_new), combinable avec
    #ex-drill-priorite (prioritize_missed) ;
  - bouton d'aide « ? » commun aux deux cases (modal informatif) ;
  - bouton de remise à zéro par LIGNE dans l'écran « Mes points faibles ».

Retenue d'un lancement d'AlChess à l'autre CÔTÉ SERVEUR (data/config.json,
drill_prioritize_new, issue #478 — remplace l'ancien localStorage, lié à
l'adresse complète de la page/port qui peut changer d'un lancement à
l'autre) : le round-trip réel (config_save → nouvelle arrivée sur l'écran)
est couvert par test_issue443_drill_priorite_e2e.py (même mécanisme,
seule la clé change) ; la mémorisation serveur elle-même
(config_manager, _exercices_menu_payload) est testée sans navigateur dans
test_issue478_drill_priorite_config.py.

Le tirage pondéré lui-même (Python, DrillSession._line_weight) et le
handler socketio exercice_stats_reset(scope="line") sont testés sans
navigateur dans test_issue449_drill_priorite_neuves.py.

Page/session socket.io PARTAGÉES avec les autres fichiers e2e (fixture
`at_menu`, voir conftest.py) : écran Exercices atteint en simulant
directement l'évènement socket "app_state" avec des lignes personnelles
FACTICES (jamais le vrai mes_lignes.json de l'utilisateur, jamais de vrai
Drill lancé côté serveur, jamais de vrai appel exercice_stats_reset réseau
— intercepté côté client). État de base restauré en fin de test (onglet
Blancs, préférences JS effacées, écran menu).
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
        "drill_prioritize_missed": False, "drill_prioritize_new": False,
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
    # Remet à zéro les 2 variables JS globales en cache — pas de
    # localStorage depuis l'issue #478 (mémorisation désormais côté
    # serveur, data/config.json) : page/session partagée avec les autres
    # fichiers e2e, qui peuvent avoir coché une case sans que ce
    # changement en mémoire ne soit annulé autrement (voir
    # exDrillSavePrioritizePref/exDrillSavePrioritizeNewPref). La synthèse
    # _montrer_mes_lignes ci-dessus fournit de toute façon explicitement
    # les 2 réglages à False à chaque arrivée simulée sur l'écran.
    page.evaluate("() => { _exDrillPrioritizeMissed = false; _exDrillPrioritizeNew = false; }")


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


def test_case_neuves_sauvegardee_cote_serveur_independamment(mes_lignes_state):
    """Cocher la case émet `config_save` avec SA SEULE clé
    (drill_prioritize_new, jamais drill_prioritize_missed) — issue #478 :
    plus de localStorage, et la 2e case reste décochée (indépendance)."""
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
                const chk = document.getElementById('ex-drill-priorite-neuves');
                chk.checked = checked;
                chk.dispatchEvent(new Event('change'));
                socket.emit = orig;
                return captured;
            }""",
            checked,
        )

    assert _cocher_et_capturer(True) == {"drill_prioritize_new": True}
    assert not page.locator("#ex-drill-priorite").is_checked()

    # Nouvelle arrivée (simulée) sur l'écran, avec la valeur que le
    # serveur vient d'enregistrer — l'autre case reste décochée, preuve de
    # l'indépendance des 2 réglages, voir aussi le round-trip réel complet
    # dans test_issue443_drill_priorite_e2e.py.
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "exercices", "ouvertures": [], "mes_lignes": [_LIGNE_FICTIVE], "ligne_stats": {},
        "drill_prioritize_missed": False, "drill_prioritize_new": True,
    })
    page.wait_for_selector("#screen-exercices", state="visible", timeout=5000)
    page.evaluate("() => exSelectTab('mes-lignes')")
    assert page.locator("#ex-drill-priorite-neuves").is_checked()
    assert not page.locator("#ex-drill-priorite").is_checked()

    assert _cocher_et_capturer(False) == {"drill_prioritize_new": False}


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

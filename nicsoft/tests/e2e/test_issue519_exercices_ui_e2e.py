"""
nicsoft/tests/e2e/test_issue519_exercices_ui_e2e.py — AlChess

Issue #519 — 3 points, écran Exercices/Drill :

1. Le compteur "N / M lignes sélectionnées" (#ex-drill-count) est déplacé
   juste à gauche du bouton "🎲 Drill" (#ex-drill-btn) — un seul compteur
   dans la barre, toujours visible et à jour comme avant (checkDrillUpdateCount).

2. Flèche "↑" fixe (#ex-scroll-top-btn), bas-droite de l'écran de sélection
   Exercices — visible seulement une fois descendu dans la page (page
   entière, pas un cadre interne — voir docs/contexte/interface.md et
   test_issue497_mes_statistiques_e2e.py::test_defilement_de_la_page_conserve_apres_un_aller_retour_drill,
   qui reste inchangé et continue de passer), jamais sur un autre écran, et
   masquée explicitement par-dessus l'overlay "Mes statistiques".

3. Compteurs "Lignes jouées"/"Lignes vues au moins une fois" pendant un
   Drill (#ex-run-drill-progress, carte PROGRESSION de l'écran d'exercice)
   — jamais pour une ligne seule/le catalogue. Le calcul lui-même (played/
   seen/total) est testé sans navigateur dans test_issue519_drill_progress.py ;
   ce fichier ne vérifie QUE le rendu côté client (_exUpdateDrillProgress,
   app_exercices.js) à partir d'un payload déjà calculé.

Même pattern que test_issue441_drill_titre_bravo_e2e.py et
test_issue497_mes_statistiques_e2e.py (page/session socket.io partagées,
évènements serveur simulés via `socket.listeners(event).forEach(h => h(data))`
— jamais de vrai Drill lancé, donc jamais de mes_lignes.json réel). État de
base (écran menu, onglet Blancs, _virtualMode désactivé) restauré en fin de
test.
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


def _go_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("() => sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


# ── Assez de lignes pour que la liste dépasse la hauteur du viewport (900px
# côté test, voir conftest.py) et puisse réellement défiler. ───────────────
_LIGNES_SCROLL = [
    {
        "id": f"l{i}", "nom": "Groupe scroll", "eco": "", "desc": "",
        "init": [], "line": ["d2d4", "d7d5"], "camp_suggere": "white", "source": f"l{i}.pgn",
    }
    for i in range(1, 30)
]


def _montrer_mes_lignes(page, lignes=None):
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "exercices", "ouvertures": [], "mes_lignes": lignes if lignes is not None else [],
        "ligne_stats": {}, "drill_prioritize_missed": False, "drill_prioritize_new": False,
    })
    page.wait_for_selector("#screen-exercices", state="visible", timeout=5000)
    page.evaluate("() => exSelectTab('mes-lignes')")
    page.wait_for_selector("#ex-drill-bar", state="visible", timeout=5000)


def _retour_menu_mes_lignes(page):
    page.evaluate("() => window.scrollTo(0, 0)")
    page.evaluate("() => exSelectTab('white')")
    _go_menu(page)


@pytest.fixture
def mes_lignes_state(at_menu):
    page = at_menu
    page.evaluate("() => i18n.load('fr')")
    _montrer_mes_lignes(page, [
        {"id": "a1", "nom": "Groupe A", "eco": "", "desc": "", "init": [],
         "line": ["e2e4", "e7e5"], "camp_suggere": "white", "source": "a1.pgn"},
    ])
    yield page
    _retour_menu_mes_lignes(page)


@pytest.fixture
def mes_lignes_scroll_state(at_menu):
    page = at_menu
    page.evaluate("() => i18n.load('fr')")
    _montrer_mes_lignes(page, _LIGNES_SCROLL)
    yield page
    _retour_menu_mes_lignes(page)


def _montrer_exercice_running(page):
    page.evaluate("() => { _virtualMode = false; }")
    _declencher_evenement_socket_client(page, "app_state", {"state": "exercice_running"})
    page.wait_for_selector("#screen-exercice-running", state="visible", timeout=5000)


def _retour_menu_running(page):
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)
    page.evaluate("() => { _virtualMode = false; }")


@pytest.fixture
def ex_running_state(at_menu):
    page = at_menu
    _montrer_exercice_running(page)
    yield page
    _retour_menu_running(page)


# ── Point 1 : compteur juste à gauche du bouton Drill ──────────────────────

def test_compteur_immediatement_avant_le_bouton_drill(mes_lignes_state):
    page = mes_lignes_state
    # Pas de 2e compteur ailleurs dans la barre.
    assert page.locator("#ex-drill-bar .ex-drill-count").count() == 1
    juste_avant = page.evaluate(
        "() => document.getElementById('ex-drill-count').nextElementSibling === document.getElementById('ex-drill-btn')"
    )
    assert juste_avant, "le compteur doit être le frère immédiatement précédent du bouton Drill"


def test_compteur_visible_et_a_jour(mes_lignes_state):
    page = mes_lignes_state
    page.locator(".ex-drill-check").first.check()
    attendu = page.evaluate("() => t('exercices.drill_selection', {sel: 1, total: 1})")
    texte = page.locator("#ex-drill-count").text_content()
    assert texte == attendu
    assert page.locator("#ex-drill-count").is_visible()


# ── Point 2 : flèche "remonter en haut" ─────────────────────────────────────

def test_fleche_absente_en_haut_visible_plus_bas(mes_lignes_scroll_state):
    page = mes_lignes_scroll_state
    assert not page.locator("#ex-scroll-top-btn").is_visible(), "cachée tant qu'on est en haut"

    page.evaluate("() => window.scrollTo(0, 400)")
    page.wait_for_function("() => window.scrollY > 0", timeout=5000)
    page.wait_for_selector("#ex-scroll-top-btn", state="visible", timeout=5000)

    page.evaluate("() => window.scrollTo(0, 0)")
    page.wait_for_function("() => window.scrollY === 0", timeout=5000)
    page.wait_for_selector("#ex-scroll-top-btn", state="hidden", timeout=5000)


def test_fleche_remonte_en_haut_au_clic(mes_lignes_scroll_state):
    page = mes_lignes_scroll_state
    page.evaluate("() => window.scrollTo(0, 400)")
    page.wait_for_selector("#ex-scroll-top-btn", state="visible", timeout=5000)
    page.locator("#ex-scroll-top-btn").click()
    page.wait_for_function("() => window.scrollY === 0", timeout=5000)


def test_fleche_absente_sur_les_autres_ecrans(mes_lignes_scroll_state):
    page = mes_lignes_scroll_state
    page.evaluate("() => window.scrollTo(0, 400)")
    page.wait_for_selector("#ex-scroll-top-btn", state="visible", timeout=5000)

    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)
    assert not page.locator("#ex-scroll-top-btn").is_visible(), (
        "la flèche ne doit jamais apparaître sur un autre écran que #screen-exercices"
    )

    # Revenir sur l'écran Exercices pour que le fixture puisse nettoyer normalement.
    _montrer_mes_lignes(page, _LIGNES_SCROLL)


def test_fleche_masquee_sous_overlay_mes_statistiques(mes_lignes_scroll_state):
    page = mes_lignes_scroll_state
    page.evaluate("() => window.scrollTo(0, 400)")
    page.wait_for_selector("#ex-scroll-top-btn", state="visible", timeout=5000)

    page.evaluate("() => exOpenWeakpoints()")
    page.wait_for_selector("#screen-ex-weakpoints", state="visible", timeout=5000)
    assert not page.locator("#ex-scroll-top-btn").is_visible(), (
        "la flèche ne doit pas apparaître par-dessus l'écran Mes statistiques"
    )

    page.evaluate("() => exCloseWeakpoints()")
    page.wait_for_selector("#screen-ex-weakpoints", state="hidden", timeout=5000)
    page.wait_for_selector("#ex-scroll-top-btn", state="visible", timeout=5000)


# ── Point 3 : compteurs du Drill en cours ───────────────────────────────────

def _init_drill(page, played, seen, total):
    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {
            "id": "drill_multi", "nom": f"Drill ({total} lignes)",
            "camp_suggere": "white", "drill_lignes": total, "drill_groupe": None,
        },
        "human_color": "white", "variete": total,
        "drill_progress": {"played": played, "seen": seen, "total": total},
    })


def test_compteurs_affiches_a_zero_au_debut_du_drill(ex_running_state):
    page = ex_running_state
    _init_drill(page, played=0, seen=0, total=29)
    page.wait_for_selector("#ex-run-drill-progress", state="visible", timeout=5000)
    attendu_jouees = page.evaluate("() => t('exercices.drill_progress.lignes_jouees', {n: 0})")
    attendu_vues = page.evaluate(
        "() => t('exercices.drill_progress.lignes_vues', {seen: 0, total: 29, pct: 0})"
    )
    assert page.locator("#ex-run-drill-played").text_content() == attendu_jouees
    assert page.locator("#ex-run-drill-seen").text_content() == attendu_vues


def test_compteurs_mis_a_jour_a_la_fin_de_ligne(ex_running_state):
    page = ex_running_state
    _init_drill(page, played=0, seen=0, total=3)
    page.wait_for_selector("#ex-run-drill-progress", state="visible", timeout=5000)

    _declencher_evenement_socket_client(page, "exercice_end_of_line", {
        "fen": "", "moves": 2, "nom": "Drill (3 lignes)", "can_continue": False,
        "drill_progress": {"played": 1, "seen": 1, "total": 3},
    })
    attendu_jouees = page.evaluate("() => t('exercices.drill_progress.ligne_jouee', {n: 1})")
    attendu_vues = page.evaluate(
        "() => t('exercices.drill_progress.lignes_vues', {seen: 1, total: 3, pct: 33})"
    )
    assert page.locator("#ex-run-drill-played").text_content() == attendu_jouees
    assert page.locator("#ex-run-drill-seen").text_content() == attendu_vues


def test_pourcentage_arrondi_vers_le_bas(ex_running_state):
    """2/3 vues ne doit jamais afficher 67 % (arrondi "normal") : seul le
    floor (66 %) garantit que 100 % signifie VRAIMENT "toutes vues"."""
    page = ex_running_state
    _init_drill(page, played=0, seen=0, total=3)
    page.wait_for_selector("#ex-run-drill-progress", state="visible", timeout=5000)
    _declencher_evenement_socket_client(page, "exercice_end_of_line", {
        "fen": "", "moves": 2, "nom": "Drill (3 lignes)", "can_continue": False,
        "drill_progress": {"played": 2, "seen": 2, "total": 3},
    })
    texte = page.locator("#ex-run-drill-seen").text_content()
    assert "66" in texte
    assert "67" not in texte


def test_compteurs_masques_hors_drill(ex_running_state):
    page = ex_running_state
    _init_drill(page, played=0, seen=0, total=5)
    page.wait_for_selector("#ex-run-drill-progress", state="visible", timeout=5000)

    # Repasse sur une ligne seule (pas de drill_lignes/drill_progress) :
    # le bloc doit disparaître.
    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {"id": "o1", "nom": "Ouverture seule", "eco": "", "camp_suggere": "white"},
        "human_color": "white", "variete": 3,
    })
    page.wait_for_selector("#ex-run-drill-progress", state="hidden", timeout=5000)


def test_jamais_affiche_pour_le_catalogue(ex_running_state):
    page = ex_running_state
    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {"id": "ruy_lopez", "nom": "Ruy Lopez", "eco": "C60", "camp_suggere": "white"},
        "human_color": "white", "variete": 3,
    })
    assert not page.locator("#ex-run-drill-progress").is_visible()

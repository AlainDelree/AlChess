"""
nicsoft/tests/e2e/test_issue541_drill_courbe_erreurs_e2e.py — AlChess

Issue #541 : courbe des erreurs au fil des lignes jouées PENDANT une même
séance de Drill (voir docs/contexte/exercices.md pour le calcul côté
serveur — DrillSession._on_drill_line_result, game_manager_modes.exercices
._drill_curve, server.py::on_exercice_drill_curve_get).

Côté client (app_exercices.js) : panneau unique `#ex-drill-curve-overlay`,
ouvert soit depuis l'écran Drill en cours (`#ex-run-drill-curve-btn`, dans
`#ex-run-drill-progress`, visible seulement pendant un Drill), soit depuis
"Mes statistiques" (bouton dédié, nommé explicitement "dernière séance de
Drill") — mêmes fonctions `exCourbeErreursOuvrir`/`exCourbeErreursFermer`,
mêmes évènements socket `exercice_drill_curve_get`/`_data`.

Page/session socket.io PARTAGÉES avec les autres fichiers e2e (fixture
`at_menu`, voir conftest.py) : le serveur réel répond à
"exercice_drill_curve_get" (aucun Drill réel lancé dans cette session de
test → liste vide, voir server.py), le rendu avec des points est vérifié
en simulant directement la réception de "exercice_drill_curve_data" (même
procédé que test_issue448_drill_v_overlay_e2e.py). État de base (overlay
fermé, écran menu, locale fr) restauré en fin de test.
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


def _is_overlay_open(page):
    return page.evaluate(
        "() => document.getElementById('ex-drill-curve-overlay').classList.contains('open')"
    )


def _montrer_exercice_running(page):
    """Affiche #screen-exercice-running (piloté par app_state, voir app.js)
    — même procédé que test_issue448_drill_v_overlay_e2e.py : "exercice_init"
    seul ne fait QUE remplir ce qui est déjà visible, jamais basculer
    l'écran lui-même."""
    _declencher_evenement_socket_client(page, "app_state", {"state": "exercice_running"})
    page.wait_for_selector("#screen-exercice-running", state="visible", timeout=5000)


@pytest.fixture
def overlay_ferme(at_menu):
    page = at_menu
    page.evaluate("() => i18n.load('fr')")
    assert not _is_overlay_open(page), "état de base inattendu : overlay déjà ouvert"
    yield page
    page.evaluate("() => exCourbeErreursFermer()")
    page.evaluate("() => i18n.load('fr')")
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("() => sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


# ── Ouverture depuis "Mes statistiques", nommée explicitement comme telle ──

def test_bouton_mes_statistiques_nomme_derniere_seance_de_drill(overlay_ferme):
    page = overlay_ferme
    page.evaluate("() => exOpenWeakpoints()")
    page.wait_for_selector("#screen-ex-weakpoints", state="visible", timeout=5000)
    try:
        attendu = page.evaluate("() => t('exercices.courbe.btn_stats')")
        assert "dernière séance de Drill" in attendu
        bouton = page.locator('#screen-ex-weakpoints [onclick="exCourbeErreursOuvrir()"]')
        assert bouton.inner_text().strip() == attendu

        bouton.click()
        page.wait_for_function(
            "() => document.getElementById('ex-drill-curve-overlay').classList.contains('open')",
            timeout=5000,
        )
    finally:
        page.evaluate("() => exCloseWeakpoints()")


# ── Serveur réel, aucun Drill lancé dans cette session : état vide ─────────

def test_aucun_drill_lance_affiche_etat_vide(overlay_ferme):
    page = overlay_ferme
    page.evaluate("() => exCourbeErreursOuvrir()")
    page.wait_for_function(
        "() => document.getElementById('ex-drill-curve-overlay').classList.contains('open')",
        timeout=5000,
    )
    # Aller-retour RÉEL avec le serveur (pas de simulation ici) : vérifie
    # que exercice_drill_curve_get/_data sont bien câblés de bout en bout.
    page.wait_for_function(
        "() => document.getElementById('ex-drill-curve-empty').style.display === 'block'",
        timeout=5000,
    )
    assert page.locator("#ex-drill-curve-chart").inner_html().strip() == ""
    attendu_vide = page.evaluate("() => t('exercices.courbe.vide')")
    assert page.locator("#ex-drill-curve-empty").inner_text() == attendu_vide


# ── Rendu avec des points simulés : marqueurs colorés + légende ────────────

_POINTS_MELANGES = [
    {"total": 2, "wrong": 0, "flawless": True},
    {"total": 3, "wrong": 1, "flawless": False},
    {"total": 1, "wrong": 0, "flawless": True},
]


def test_rendu_points_marqueurs_colores_et_legende(overlay_ferme):
    page = overlay_ferme
    # Ouvre le panneau SANS passer par exCourbeErreursOuvrir() (qui ferait
    # un VRAI aller-retour réseau "exercice_drill_curve_get/_data" avec le
    # serveur réel partagé par les autres tests e2e — la réponse réelle
    # (liste vide, aucun Drill lancé dans cette session) pourrait alors
    # arriver après notre évènement simulé ci-dessous et écraser son rendu,
    # racy) : simule directement l'ouverture et la réception des données.
    page.evaluate("() => document.getElementById('ex-drill-curve-overlay').classList.add('open')")
    _declencher_evenement_socket_client(page, "exercice_drill_curve_data", {"points": _POINTS_MELANGES})

    assert page.locator("#ex-drill-curve-empty").is_hidden()
    cercles = page.locator("#ex-drill-curve-chart circle")
    assert cercles.count() == len(_POINTS_MELANGES)
    couleurs = [cercles.nth(i).get_attribute("fill") for i in range(cercles.count())]
    assert couleurs == ["#4caf50", "#e94560", "#4caf50"]

    # Une tendance lissée distincte des points bruts : au moins 2 <path>
    # (lien fin entre points + courbe de tendance), couleur bleue dédiée.
    traces_bleues = page.locator('#ex-drill-curve-chart path[stroke="#2196f3"]')
    assert traces_bleues.count() == 1

    legende_attendue = page.evaluate(
        "(n) => t('exercices.courbe.legende', {n, flawless: 2})", len(_POINTS_MELANGES),
    )
    assert page.locator("#ex-drill-curve-legende").inner_text() == legende_attendue


# ── Jamais la ligne en cours : seuls les points reçus sont dessinés ────────

def test_jamais_plus_de_points_que_recus_meme_pendant_un_drill_en_cours(overlay_ferme):
    """La ligne en cours d'un Drill ne devient un point qu'à sa fin
    réelle (DrillSession._on_drill_line_result, voir en-tête de fichier) —
    rien côté client ne doit jamais ajouter de point en plus de ceux reçus
    du serveur, même avec l'écran Drill affiché et une ligne en train
    d'être jouée."""
    page = overlay_ferme
    _montrer_exercice_running(page)
    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {
            "id": "drill_multi", "nom": "Drill (2 lignes)",
            "camp_suggere": "white", "drill_lignes": 2, "drill_groupe": None,
        },
        "human_color": "white", "variete": 2,
        "drill_progress": {"played": 1, "seen": 1, "total": 2},
    })
    try:
        # Même précaution que ci-dessus : pas de vrai aller-retour réseau ici.
        page.evaluate("() => document.getElementById('ex-drill-curve-overlay').classList.add('open')")
        _declencher_evenement_socket_client(page, "exercice_drill_curve_data", {
            "points": [{"total": 2, "wrong": 0, "flawless": True}],
        })
        assert page.locator("#ex-drill-curve-chart circle").count() == 1
    finally:
        page.evaluate("() => sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


# ── Bouton visible pendant un Drill, masqué hors Drill (ligne seule) ────────

def test_bouton_visible_pendant_drill_masque_hors_drill(overlay_ferme):
    page = overlay_ferme
    _montrer_exercice_running(page)
    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {
            "id": "drill_multi", "nom": "Drill (1 lignes)",
            "camp_suggere": "white", "drill_lignes": 1, "drill_groupe": None,
        },
        "human_color": "white", "variete": 1,
        "drill_progress": {"played": 0, "seen": 0, "total": 1},
    })
    try:
        assert page.locator("#ex-run-drill-curve-btn").is_visible()

        # Ligne seule (hors Drill) : drill_progress absent → le bloc entier
        # (et donc ce bouton, qui y est imbriqué) reste masqué.
        _declencher_evenement_socket_client(page, "exercice_init", {
            "ouverture": {
                "id": "ma_ligne", "nom": "Ma ligne", "desc": "", "eco": "",
                "camp_suggere": "white",
            },
            "human_color": "white", "variete": 1,
        })
        assert not page.locator("#ex-run-drill-curve-btn").is_visible()
    finally:
        page.evaluate("() => sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


# ── Fermeture : bouton "Fermer" et clic hors du panneau ─────────────────────

def test_fermeture_bouton_et_clic_exterieur(overlay_ferme):
    page = overlay_ferme
    page.evaluate("() => exCourbeErreursOuvrir()")
    page.wait_for_function(
        "() => document.getElementById('ex-drill-curve-overlay').classList.contains('open')",
        timeout=5000,
    )
    page.locator('#ex-drill-curve-overlay button:has-text("Fermer")').click()
    assert not _is_overlay_open(page)

    page.evaluate("() => exCourbeErreursOuvrir()")
    assert _is_overlay_open(page)
    page.locator("#ex-drill-curve-overlay").click(position={"x": 2, "y": 2})
    assert not _is_overlay_open(page)


# ── i18n allemand : textes traduits, jamais la clé brute ───────────────────

def test_textes_traduits_en_allemand(overlay_ferme):
    page = overlay_ferme
    page.evaluate("() => i18n.load('de')")
    try:
        page.evaluate("() => exCourbeErreursOuvrir()")
        page.wait_for_function(
            "() => document.getElementById('ex-drill-curve-overlay').classList.contains('open')",
            timeout=5000,
        )
        page.wait_for_function(
            "() => document.getElementById('ex-drill-curve-empty').style.display === 'block'",
            timeout=5000,
        )
        titre = page.locator("#ex-drill-curve-titre").inner_text()
        vide = page.locator("#ex-drill-curve-empty").inner_text()
        assert titre == "📈 Fehlerkurve dieser Sitzung"
        assert vide == "Noch keine abgeschlossene Linie in dieser Drill-Sitzung."
    finally:
        page.evaluate("() => i18n.load('fr')")

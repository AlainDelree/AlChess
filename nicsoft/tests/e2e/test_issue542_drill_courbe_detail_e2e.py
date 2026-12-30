"""
nicsoft/tests/e2e/test_issue542_drill_courbe_detail_e2e.py — AlChess

Issue #542 : détail par ligne sous la courbe des erreurs de la séance de
Drill (#541) — pour chaque ligne jouée dans la séance, ses passages
numérotés DANS CETTE LIGNE (1, 2, 3…), réussi/raté, lignes ratées au moins
une fois en premier. Même panneau `#ex-drill-curve-overlay` que #541, même
évènements socket `exercice_drill_curve_get`/`_data` — champ "line_points"
en plus de "points" (voir docs/contexte/exercices.md, server.py::
on_exercice_drill_curve_get).

Page/session socket.io PARTAGÉES avec les autres fichiers e2e (fixture
`at_menu`, voir conftest.py) : comme test_issue541_drill_courbe_erreurs_e2e.py,
le rendu avec des points est vérifié en simulant directement la réception
de "exercice_drill_curve_data" (aucun Drill réel lancé dans cette session
de test). État de base (overlay fermé, écran menu, locale fr, `_exMesLignes`
remis à sa valeur d'avant le test) restauré en fin de test.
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


def _ouvrir_overlay_avec_points(page, points, line_points):
    """Même précaution que test_issue541_drill_courbe_erreurs_e2e.py : pas
    de vrai aller-retour réseau ici (racy avec la réponse réelle — liste
    vide — du serveur partagé par les autres tests e2e)."""
    page.evaluate("() => document.getElementById('ex-drill-curve-overlay').classList.add('open')")
    _declencher_evenement_socket_client(page, "exercice_drill_curve_data", {
        "points": points, "line_points": line_points,
    })


@pytest.fixture
def overlay_ferme(at_menu):
    page = at_menu
    page.evaluate("() => i18n.load('fr')")
    mes_lignes_avant = page.evaluate("() => _exMesLignes")
    assert not page.evaluate(
        "() => document.getElementById('ex-drill-curve-overlay').classList.contains('open')"
    ), "état de base inattendu : overlay déjà ouvert"
    yield page
    page.evaluate("() => exCourbeErreursFermer()")
    page.evaluate("(v) => { _exMesLignes = v; }", mes_lignes_avant)
    page.evaluate("() => i18n.load('fr')")
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("() => sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


# ── État vide : aucun détail affiché (même garde que le graphique) ─────────

def test_aucun_point_aucun_detail_affiche(overlay_ferme):
    page = overlay_ferme
    page.evaluate("() => exCourbeErreursOuvrir()")
    page.wait_for_function(
        "() => document.getElementById('ex-drill-curve-empty').style.display === 'block'",
        timeout=5000,
    )
    assert page.locator("#ex-drill-curve-detail").inner_html().strip() == ""
    assert not page.locator("#ex-drill-curve-detail-wrap").is_visible()


# ── Regroupement par ligne, numérotation DANS la ligne, repli sur la clé ───

_LINE_POINTS_UNE_LIGNE = [
    {"key": "a.pgn", "flawless": True},
    {"key": "a.pgn", "flawless": False},
    {"key": "a.pgn", "flawless": True},
]


def test_une_ligne_trois_passages_numerotes_et_marques(overlay_ferme):
    page = overlay_ferme
    _ouvrir_overlay_avec_points(
        page,
        [{"total": 1, "wrong": 0, "flawless": True}] * 3,
        _LINE_POINTS_UNE_LIGNE,
    )
    page.wait_for_function(
        "() => document.getElementById('ex-drill-curve-detail').children.length > 0",
        timeout=5000,
    )
    assert page.locator("#ex-drill-curve-detail-wrap").is_visible()
    lignes = page.locator("#ex-drill-curve-detail > div")
    assert lignes.count() == 1
    # Repli sur la clé brute : "a.pgn" absent de _exMesLignes dans ce test.
    assert "a.pgn" in lignes.nth(0).inner_text()

    chips = lignes.nth(0).locator("span")
    assert chips.count() == 3
    textes = [chips.nth(i).inner_text() for i in range(3)]
    assert textes == ["1✓", "2✗", "3✓"]
    couleurs = [chips.nth(i).evaluate("el => el.style.backgroundColor") for i in range(3)]
    # Vert pour réussi, une autre couleur (marron foncé) pour raté — jamais
    # la même, pour rester lisible même sans distinguer les teintes.
    assert couleurs[0] == couleurs[2]
    assert couleurs[0] != couleurs[1]


# ── Lignes ratées au moins une fois en premier, ordre de 1re apparition ────
# conservé au sein de chaque sous-groupe ────────────────────────────────────

_LINE_POINTS_DEUX_LIGNES = [
    {"key": "b.pgn", "flawless": True},   # jouée en 1er, jamais ratée
    {"key": "a.pgn", "flawless": True},
    {"key": "a.pgn", "flawless": False},  # ratée à son 2e passage
]


def test_lignes_ratees_en_premier(overlay_ferme):
    page = overlay_ferme
    _ouvrir_overlay_avec_points(page, [{"total": 1, "wrong": 0, "flawless": True}] * 3, _LINE_POINTS_DEUX_LIGNES)
    page.wait_for_function(
        "() => document.getElementById('ex-drill-curve-detail').children.length > 0",
        timeout=5000,
    )
    lignes = page.locator("#ex-drill-curve-detail > div")
    assert lignes.count() == 2
    assert "a.pgn" in lignes.nth(0).inner_text()
    assert "b.pgn" in lignes.nth(1).inner_text()


# ── Nom résolu via _exMesLignes/_exLigneLabel — deux lignes du même groupe ──
# sans titre restent distinguables ("groupe — Ligne N") ─────────────────────

def test_label_via_exlignelabel_lignes_du_meme_groupe_distinguables(overlay_ferme):
    page = overlay_ferme
    page.evaluate("""() => {
        _exMesLignes = [
            {source: "a.pgn", nom: "Slave", titre: null},
            {source: "b.pgn", nom: "Slave", titre: null},
        ];
    }""")
    _ouvrir_overlay_avec_points(
        page,
        [{"total": 1, "wrong": 0, "flawless": True}] * 2,
        [{"key": "a.pgn", "flawless": True}, {"key": "b.pgn", "flawless": True}],
    )
    page.wait_for_function(
        "() => document.getElementById('ex-drill-curve-detail').children.length > 0",
        timeout=5000,
    )
    textes = page.locator("#ex-drill-curve-detail > div").all_inner_texts()
    labels = [t.splitlines()[0] for t in textes]
    assert "Slave — " in labels[0] and "Slave — " in labels[1]
    assert labels[0] != labels[1]  # numéros "Ligne 1"/"Ligne 2" distincts


# ── i18n allemand : titre du détail traduit, jamais la clé brute ───────────

def test_titre_detail_traduit_en_allemand(overlay_ferme):
    page = overlay_ferme
    page.evaluate("() => i18n.load('de')")
    try:
        _ouvrir_overlay_avec_points(
            page, [{"total": 1, "wrong": 0, "flawless": True}], [{"key": "a.pgn", "flawless": True}],
        )
        page.wait_for_function(
            "() => document.getElementById('ex-drill-curve-detail').children.length > 0",
            timeout=5000,
        )
        titre = page.evaluate(
            "() => document.querySelector('#ex-drill-curve-detail-wrap h3').textContent"
        )
        assert titre == "Detail nach Linie"
    finally:
        page.evaluate("() => i18n.load('fr')")

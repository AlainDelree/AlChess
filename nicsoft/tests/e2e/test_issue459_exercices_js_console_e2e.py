"""
nicsoft/tests/e2e/test_issue459_exercices_js_console_e2e.py — AlChess

Issue #459, étape 1 du découpage d'`app.js` par écran (#455/#457) : premier
test de bout en bout générique qui ouvre un écran JS fraîchement extrait
(ici l'écran Exercices → `app_exercices.js`, avec ses sous-écrans Drill /
Mes lignes / Mes points faibles) et vérifie qu'AUCUNE erreur JavaScript
(`console.error`, exception non interceptée — `ReferenceError` en
particulier, le risque principal d'une extraction qui casserait l'ordre de
chargement des scripts, voir "app.js" dans docs/contexte/architecture.md)
n'apparaît pendant la navigation.

Conçu pour être réutilisé aux prochaines étapes du découpage : il suffit
d'ajouter une entrée à `SCENARIOS` (nom, fonction d'ouverture de l'écran,
fonction d'ouverture de ses onglets/sous-écrans) — `test_ecran_sans_erreur_js`
couvre alors automatiquement le nouvel écran, sans dupliquer le mécanisme de
capture console/pageerror.

Partage la page/session socket.io de session (fixture `page`/`at_menu`,
conftest.py) — JAMAIS une seconde page/onglet (un seul client socket.io à la
fois, voir CLAUDE.md et architecture.md). État de base restauré à la fin de
chaque scénario : onglet Blancs ré-affiché, overlay "Mes points faibles"
refermé, retour à l'écran menu.

Lancer : pytest nicsoft/tests/e2e/test_issue459_exercices_js_console_e2e.py -v
"""
import pytest

pytestmark = pytest.mark.slow


def _go_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("() => sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _open_exercices(page):
    """Menu → Ouvertures → carte Exercices (même chemin que
    test_smoke_e2e.py::go_exercices, dupliqué ici pour ne pas coupler les
    deux fichiers de test — sélecteurs indépendants de la locale, issue #212)."""
    _go_menu(page)
    page.locator("#wrap-ouvertures button").click()
    page.wait_for_selector("#screen-ouvertures", state="visible", timeout=5000)
    page.locator('.outil-card-clickable[data-mode="exercices"]').click()
    page.wait_for_selector("#screen-exercices", state="visible", timeout=5000)


def _open_exercices_onglets(page):
    """Parcourt les sous-écrans de l'écran Exercices : onglet ★ Mes lignes
    (bascule la barre Drill en visible), overlay 📉 Mes points faibles (aller-
    retour réel socket "exercice_bilan_get"/"exercice_bilan_data"), puis
    remet l'onglet Blancs par défaut avant de rendre la main (état de base)."""
    page.locator("#ex-tab-mes-lignes").click()
    page.wait_for_selector("#ex-drill-bar", state="visible", timeout=5000)

    page.evaluate("() => exOpenWeakpoints()")
    page.wait_for_selector("#screen-ex-weakpoints", state="visible", timeout=5000)
    page.evaluate("() => exCloseWeakpoints()")
    page.wait_for_selector("#screen-ex-weakpoints", state="hidden", timeout=5000)

    page.locator("#ex-tab-white").click()
    page.wait_for_selector("#ex-drill-bar", state="hidden", timeout=5000)


# Scénarios couverts par ce test générique — ajouter une entrée ici à chaque
# nouvelle étape du découpage d'app.js plutôt que de dupliquer le mécanisme
# de capture console/pageerror ci-dessous.
SCENARIOS = [
    ("exercices", _open_exercices, _open_exercices_onglets),
]


@pytest.mark.parametrize(
    "nom, ouvrir_ecran, ouvrir_onglets",
    SCENARIOS,
    ids=[nom for nom, _, _ in SCENARIOS],
)
def test_ecran_sans_erreur_js_console(at_menu, nom, ouvrir_ecran, ouvrir_onglets):
    page = at_menu
    erreurs = []

    def _on_console(msg):
        if msg.type == "error":
            erreurs.append(f"console.error: {msg.text}")

    def _on_pageerror(exc):
        erreurs.append(f"pageerror: {exc}")

    page.on("console", _on_console)
    page.on("pageerror", _on_pageerror)
    try:
        ouvrir_ecran(page)
        ouvrir_onglets(page)
    finally:
        page.remove_listener("console", _on_console)
        page.remove_listener("pageerror", _on_pageerror)
        _go_menu(page)

    assert erreurs == [], (
        f"erreur(s) JavaScript détectée(s) sur l'écran {nom!r} : {erreurs}"
    )

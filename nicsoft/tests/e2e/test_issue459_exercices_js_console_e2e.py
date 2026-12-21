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

Issue #462, étape 2 : ajout du scénario Retranscription (`app_retranscription.js`)
— formulaire seulement (onglets Partie/Exercice, source de position, camp),
sans démarrer de vraie session de retranscription (pas d'échiquier physique,
voir ALCHESS_SKIP_BOARD).

Issue #463, étape 3 : ajout du scénario Outils Exercices (`app_outils.js`).
Le catalogue d'ouvertures (`nicsoft/modes/exercices/_catalogue.py::CATALOGUE`)
est en réalité un fichier source du dépôt (`exercices.py`), jamais un fichier
de données isolé — voir `_build_isolated_alchess_dir` ci-dessous, qui n'en
isole PAS de copie. Ce scénario n'actionne donc QUE des interactions
strictement en lecture ou purement client (jamais `outils_add_save`,
`outils_edit_save`, `outils_eco_import`, ni aucun bouton qui y mène) et
jamais `outils_wiki_update` (vrai réseau vers Wikipedia) : conversion SAN→UCI
(lecture python-chess pure), recherche ECO (lecture des `eco_*.tsv`), et
génération d'ID / filtrage de la liste d'édition (purement côté client,
`outilsAddAutoId`/`outilsEditFilter`, sans aller-retour socket).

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


def _open_retranscription(page):
    """Menu → Retranscrire → formulaire (ciblage par classe CSS, indépendant
    de la locale, même sélecteur que test_smoke_e2e.py::test_retranscription_formulaire)."""
    _go_menu(page)
    page.locator("button.menu-btn-retrans").click()
    page.wait_for_selector("#screen-retranscription", state="visible", timeout=5000)


def _open_retranscription_onglets(page):
    """Parcourt le formulaire Retranscription sans démarrer de session (pas
    d'échiquier physique) : onglet Exercice (camp Noirs puis Blancs), source
    de position FEN (affiche le champ) puis retour à Position initiale,
    puis remise de l'onglet Partie par défaut avant de rendre la main (état
    de base)."""
    page.locator("#retrans-tab-exercice").click()
    page.wait_for_selector("#retrans-form-exercice", state="visible", timeout=5000)

    page.locator("#retrans-camp-black").click()
    page.locator("#retrans-camp-white").click()

    page.locator("#retrans-pos-fen").click()
    page.wait_for_selector("#retrans-pos-fen-row", state="visible", timeout=5000)
    page.locator("#retrans-pos-initiale").click()
    page.wait_for_selector("#retrans-pos-fen-row", state="hidden", timeout=5000)

    page.locator("#retrans-tab-partie").click()
    page.wait_for_selector("#retrans-form-partie", state="visible", timeout=5000)


def _open_outils(page):
    """Menu → bouton « Outils Exercices » (accès direct depuis le menu,
    pas d'écran intermédiaire)."""
    _go_menu(page)
    page.locator('button[data-mode="outils_exercices"]').click()
    page.wait_for_selector("#screen-outils-exercices", state="visible", timeout=5000)


def _open_outils_onglets(page):
    """Visite chaque outil de l'écran (une seule page, pas d'onglets réels) :
    Outil 1 (ajouter) via `outilsAddAutoId`, conversion SAN→UCI (lecture pure
    python-chess), Outil 3 (explorateur Polyglot — liste des livres déjà
    chargée automatiquement à l'entrée sur l'écran, lecture seule), Outil 4
    (filtre d'édition, purement client), Outil 2 (recherche ECO, lecture des
    `eco_*.tsv`). Jamais `outils_add_save`/`outils_edit_save`/
    `outils_eco_import`/`outils_wiki_update` (écriture dans le catalogue ou
    réseau réel, voir docstring du module). État remis à vide en fin de
    fonction pour chaque champ touché."""
    # Outil 3 — explorateur Polyglot : liste des livres chargée automatiquement
    # à l'entrée sur l'écran (socket.on("app_state") dans app_outils.js).
    page.wait_for_selector("#explore-book-selector", state="visible", timeout=5000)

    # Outil 4 — liste d'édition chargée automatiquement (outils_edit_list) ;
    # attend la fin du "Chargement…" initial avant de filtrer.
    page.wait_for_function(
        "() => !document.getElementById('edit-list-wrap').textContent.includes('Chargement')",
        timeout=5000,
    )
    page.locator("#edit-search").fill("zzz_aucune_correspondance_zzz")
    page.locator("#edit-search").fill("")

    # Outil 1 — ajouter une ouverture : génération d'ID purement cliente.
    page.locator("#add-nom").fill("Test e2e outils")
    page.wait_for_function(
        "() => document.getElementById('add-id').value.length > 0",
        timeout=5000,
    )
    page.locator('button[data-action="outils_add_reset"]').click()

    # Convertir SAN → UCI : lecture seule (python-chess), aucune écriture.
    page.locator("#outils-uci-input").fill("1. e4 e5 2. Nf3")
    page.locator('button[data-action="outils_san_to_uci"]').click()
    page.wait_for_selector("#outils-uci-result", state="visible", timeout=5000)
    page.locator('button[data-action="outils_uci_clear"]').click()

    # Outil 2 — recherche ECO : lecture seule des eco_*.tsv, jamais l'import.
    page.locator("#eco-filter").fill("C60")
    page.locator('button[data-action="outils_eco_search"]').click()
    page.wait_for_selector("#eco-results-wrap", state="visible", timeout=5000)
    page.wait_for_function(
        "() => document.getElementById('eco-results-info').textContent.trim().length > 0",
        timeout=5000,
    )

    # Outil 5 — màj ECO Wikipedia : jamais cliqué (vrai réseau), bouton
    # seulement vérifié visible (on "passe" sur l'outil sans l'actionner).
    page.wait_for_selector('button[data-action="outils_wiki_update"]', state="visible", timeout=5000)


# Scénarios couverts par ce test générique — ajouter une entrée ici à chaque
# nouvelle étape du découpage d'app.js plutôt que de dupliquer le mécanisme
# de capture console/pageerror ci-dessous.
SCENARIOS = [
    ("exercices", _open_exercices, _open_exercices_onglets),
    ("retranscription", _open_retranscription, _open_retranscription_onglets),
    ("outils", _open_outils, _open_outils_onglets),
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

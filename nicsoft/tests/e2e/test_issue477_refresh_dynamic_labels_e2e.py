"""
nicsoft/tests/e2e/test_issue477_refresh_dynamic_labels_e2e.py — AlChess

Issue #477, « Main — Nettoyage après découpage d'app.js (2) » : deux corrections
de `_refreshDynamicLabels()` (app.js), repérées après le découpage par écran
(#457 à #475) et le premier nettoyage (#476).

1. `_refreshDynamicLabels()` pouvait être appelée par `i18n.js` dès la fin du
   fetch de la locale, avant que tous les `<script>` de `index.html` (ex.
   `app_lichess.js`) soient chargés ET exécutés — elle utilise pourtant leurs
   fonctions (ex. `_lichessUpdateCadenceFavoriteUI`). Corrigé par un retour
   anticipé en tête de fonction tant que `document.readyState === "loading"`
   (le passage complet reste garanti plus tard par `_applyLocaleReadyLabels()`
   à `DOMContentLoaded`, inchangé).
2. Pour le Laboratoire, la Retranscription et la liste Exercices,
   `_refreshDynamicLabels()` testait `style.display !== "none"` — avant le
   premier `app_state`, ces écrans sont masqués par la feuille CSS
   (`main.css`, `display: none` sur `#screen-labo`/`#screen-retrans-game`/
   `#screen-exercices`) et leur `style.display` INLINE est encore vide, donc
   pris à tort pour un écran visible. Corrigé par `getComputedStyle(...)
   .display !== "none"` pour ces trois cas seulement (les gestionnaires
   "move"/"position_ok"/"position_error", etc., qui n'y sont jamais exposés
   avant le premier app_state, restent inchangés).

Partage la page/session socket.io de session (fixture `at_menu`, conftest.py)
— JAMAIS une seconde page/onglet. Chaque test ne fait que des manipulations
JS directes (`page.evaluate`) sans provoquer de nouvel aller-retour socket.io
et restaure intégralement l'état qu'il a modifié (variables JS, `style.
display`, contenu textuel) dans un `finally`, conformément à la convention
e2e du projet.

Lancer : pytest nicsoft/tests/e2e/test_issue477_refresh_dynamic_labels_e2e.py -v
"""
import pytest

pytestmark = pytest.mark.slow


def test_refresh_dynamic_labels_ignore_pendant_chargement_puis_fonctionne_apres(at_menu):
    """1a. Tant que `document.readyState === "loading"`, l'appel ne doit avoir
    AUCUN effet (donc jamais d'erreur, y compris si des fonctions d'écrans pas
    encore chargés sont référencées plus loin dans la fonction) ; une fois le
    document chargé, l'appel redevient pleinement opérant. Sans la correction,
    `_refreshDynamicLabels()` retraduirait `#status-text` immédiatement, même
    avec `readyState` à "loading" — ce test échouerait alors dès la première
    assertion."""
    page = at_menu
    sentinelle = "__SENTINEL_477__"

    try:
        page.evaluate(
            """
            (sentinelle) => {
                document.getElementById('status-text').textContent = sentinelle;
                Object.defineProperty(document, 'readyState', {
                    value: 'loading', configurable: true,
                });
            }
            """,
            sentinelle,
        )

        resultat_pendant_chargement = page.evaluate(
            """
            () => {
                _refreshDynamicLabels();
                return document.getElementById('status-text').textContent;
            }
            """
        )
        assert resultat_pendant_chargement == sentinelle, (
            "_refreshDynamicLabels() a modifié #status-text alors que "
            "document.readyState valait encore \"loading\" — elle devrait "
            "ne rien faire tant que le document est en cours de chargement."
        )
    finally:
        page.evaluate("() => { delete document.readyState; }")

    # Document réellement chargé désormais (readyState restauré ci-dessus) :
    # un appel normal doit retraduire le libellé de statut.
    resultat_apres_chargement = page.evaluate(
        """
        () => {
            _refreshDynamicLabels();
            return document.getElementById('status-text').textContent;
        }
        """
    )
    assert resultat_apres_chargement != sentinelle, (
        "_refreshDynamicLabels() n'a pas retraduit #status-text une fois le "
        "document chargé (readyState restauré à sa valeur réelle)."
    )


def test_refresh_dynamic_labels_ignore_ecrans_masques_par_css_avant_app_state(at_menu):
    """1b. Avant le premier `app_state`, les écrans Laboratoire/Retranscription/
    Exercices ont un `style.display` inline VIDE (masqués par la feuille CSS
    seulement) : `_refreshDynamicLabels()` ne doit pas les traiter comme
    visibles. Sans la correction (test sur `style.display !== "none"`, vrai
    pour une chaîne vide), les trois fonctions ci-dessous seraient appelées et
    `#labo-pgn-san` serait retraduit — ce test échouerait alors."""
    page = at_menu

    etat_avant = page.evaluate(
        """
        () => ({
            labo:          document.getElementById('screen-labo').style.display,
            retransGame:   document.getElementById('screen-retrans-game').style.display,
            exercices:     document.getElementById('screen-exercices').style.display,
            laboPgnIdx:    _laboPgnIdx,
            laboSanTexte:  document.getElementById('labo-pgn-san').textContent,
        })
        """
    )

    try:
        appels = page.evaluate(
            """
            () => {
                window.__appels477 = [];
                window.__orig477 = {
                    retransUpdateTurn:        _retransUpdateTurn,
                    retransUpdatePlayerNames: _retransUpdatePlayerNames,
                    exRenderMesLignes:        exRenderMesLignes,
                    exRenderOuvertures:       exRenderOuvertures,
                };
                _retransUpdateTurn        = () => window.__appels477.push('retrans_turn');
                _retransUpdatePlayerNames = () => window.__appels477.push('retrans_names');
                exRenderMesLignes         = () => window.__appels477.push('ex_mes_lignes');
                exRenderOuvertures        = () => window.__appels477.push('ex_ouvertures');

                document.getElementById('screen-labo').style.display         = '';
                document.getElementById('screen-retrans-game').style.display = '';
                document.getElementById('screen-exercices').style.display    = '';
                _laboPgnIdx = 0;
                document.getElementById('labo-pgn-san').textContent = '__SENTINEL_477_LABO__';

                _refreshDynamicLabels();
                return window.__appels477;
            }
            """
        )
        san_texte = page.evaluate("() => document.getElementById('labo-pgn-san').textContent")

        assert appels == [], (
            "fonction(s) d'écran masqué par la feuille CSS appelée(s) à tort "
            f"par _refreshDynamicLabels() avant le premier app_state : {appels}"
        )
        assert san_texte == "__SENTINEL_477_LABO__", (
            "#labo-pgn-san a été retraduit alors que #screen-labo est masqué "
            "par la feuille CSS (style.display inline encore vide)."
        )
    finally:
        page.evaluate(
            """
            (etat) => {
                _retransUpdateTurn        = window.__orig477.retransUpdateTurn;
                _retransUpdatePlayerNames = window.__orig477.retransUpdatePlayerNames;
                exRenderMesLignes         = window.__orig477.exRenderMesLignes;
                exRenderOuvertures        = window.__orig477.exRenderOuvertures;
                delete window.__appels477;
                delete window.__orig477;

                document.getElementById('screen-labo').style.display         = etat.labo;
                document.getElementById('screen-retrans-game').style.display = etat.retransGame;
                document.getElementById('screen-exercices').style.display    = etat.exercices;
                _laboPgnIdx = etat.laboPgnIdx;
                document.getElementById('labo-pgn-san').textContent = etat.laboSanTexte;
            }
            """,
            etat_avant,
        )


def _ouvrir_exercices(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("() => sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)
    page.locator("#wrap-ouvertures button").click()
    page.wait_for_selector("#screen-ouvertures", state="visible", timeout=5000)
    page.locator('.outil-card-clickable[data-mode="exercices"]').click()
    page.wait_for_selector("#screen-exercices", state="visible", timeout=5000)


def test_changement_langue_retraduit_liste_exercices_affichee(at_menu):
    """3. Non-régression : sur un écran RÉELLEMENT affiché (liste Exercices),
    un changement de langue doit continuer à retraduire son contenu dynamique
    — ce test doit rester au vert aussi bien avant qu'après la correction."""
    page = at_menu
    try:
        _ouvrir_exercices(page)
        page.wait_for_function(
            "() => document.querySelectorAll('#ex-ouvertures-list > div').length > 0",
            timeout=5000,
        )
        selecteur_compte = "#ex-ouvertures-list > div:first-child span:nth-child(2)"
        page.wait_for_selector(selecteur_compte, timeout=5000)

        texte_avant = page.locator(selecteur_compte).text_content()
        locale_depart = page.evaluate("() => i18n.locale()")
        locale_test = "en" if locale_depart != "en" else "fr"

        page.locator("#lang-selector").select_option(locale_test)
        page.wait_for_function("(l) => i18n.locale() === l", arg=locale_test, timeout=5000)
        texte_apres = page.locator(selecteur_compte).text_content()

        assert texte_apres != texte_avant, (
            "le compte d'ouvertures de l'écran Exercices affiché n'a pas été "
            "retraduit après un changement de langue."
        )

        page.locator("#lang-selector").select_option(locale_depart)
        page.wait_for_function("(l) => i18n.locale() === l", arg=locale_depart, timeout=5000)
        texte_restaure = page.locator(selecteur_compte).text_content()
        assert texte_restaure == texte_avant
    finally:
        page.evaluate("() => sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)

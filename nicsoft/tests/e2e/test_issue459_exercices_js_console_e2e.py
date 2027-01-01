"""
nicsoft/tests/e2e/test_issue459_exercices_js_console_e2e.py — AlChess

Issue #459, étape 1 du découpage d'`app.js` par écran (#455/#457) : premier
test de bout en bout générique qui ouvre un écran JS fraîchement extrait
(ici l'écran Exercices → `app_exercices.js`, avec ses sous-écrans Drill /
Mes lignes / Mes statistiques) et vérifie qu'AUCUNE erreur JavaScript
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

Issue #468, étape 5 : ajout du scénario Éditeur de position
(`app_position_editor.js`). Composant partagé, ouvert ici par un chemin réel
(Retranscription → « Éditeur de position », `retransSetPosSource("editor")`
→ `peOpen`), jamais appelé directement — pose puis efface une pièce, charge
un préréglage (`PE_PRESETS`, purement client, aucun aller-retour socket),
puis ferme sans appliquer (`pe_cancel`) : `_peOnApply` n'est donc jamais
invoqué et aucun FEN n'est renvoyé au serveur.

Issue #469, étape 6 : ajout du scénario Paramètres (`app_parametres.js`).
Ouvre seulement l'écran et attend que `config_data` ait rempli les champs
(indice du jeton Lichess) ; ne clique aucun des boutons d'action
(enregistrer, supprimer le jeton Lichess, tester la connexion L0, tester
une partie L1) : aucune écriture dans `data/config.json`, aucun appel réseau.

Issue #472, étape 7 : ajout du scénario Laboratoire (`app_labo.js`). Ouvre
l'écran par le chemin réel depuis le menu (carte « Laboratoire », case
« Mode virtuel » cochée et verrouillée par défaut sans échiquier —
`ALCHESS_SKIP_BOARD=1` — donc une session virtuelle démarre sans rien
forcer explicitement), attend que l'échiquier soit construit et affiché,
retourne puis remet l'échiquier dans le bon sens (`#labo-btn-flip`,
`laboFlipBoard()`), masque puis réaffiche le filtre « Coups » du journal
d'événements (`#jfilt-coups`, `laboJournalToggleFilt()`, purement client),
puis change la langue via `#lang-selector` et la restaure (exerce
`_refreshDynamicLabels()`, qui lit l'état du Labo et appelle
`_laboUpdateFlipBtnTitle()` — voir docs/contexte/architecture.md). Aucune
écriture dans le classeur/data/config.json, aucun appel réseau réel.

Issue #473, étape 8 : ajout du scénario Analyse de partie (`app_review.js`).
Ouvre l'écran par le chemin réel depuis le menu (bouton « Analyse de partie »,
`button.menu-btn-analyse`), colle un PGN court et le charge (même chemin que
test_issue342_auto_analyse_e2e.py::_charger_pgn_colle), avance et recule d'un
coup, clique un coup dans l'historique, lance puis arrête la lecture
automatique (`toggleAutoPlay`, bouton `#btn-autoplay` — arrêtée avant le
premier déplacement de l'intervalle de 2s, jamais un `wait_for_timeout` qui
laisserait l'analyse avancer toute seule), retourne l'échiquier puis le remet
dans le bon sens (`#btn-flip`, partagé avec la partie en cours — reste dans
app.js, voir docs/contexte/architecture.md). Affiche l'onglet « Bibliothèque »
puis revient au premier onglet (`pgnLibSelectTab`) —
la bibliothèque PGN personnelle est une COPIE isolée de celle d'Alain (voir
`_REAL_DATA_ITEMS_A_COPIER`/`_build_isolated_alchess_dir` ci-dessous dans
conftest.py) : ce scénario ne fait que l'afficher, jamais créer/supprimer une
collection ni importer/charger une partie. Enlève enfin la partie chargée
(`vider_analyse`) et revient au menu (`back_menu`) — aucun enregistrement
(`save_alchess`), aucun ajout au classeur (`basket_add`), aucun téléchargement
(`telecharger_pgn`) : l'analyse automatique reste sans effet réel
(ALCHESS_SKIP_AUTO_ANALYSE=1, conftest.py — jamais de vrai moteur).

Issue #474, étape 9 : ajout du scénario Lichess — problèmes (puzzles)
(`app_lichess_puzzles.js`). Ouvre l'écran Lichess par l'action de menu
`sendAction({type: 'mode', value: 'lichess'})` (même procédé que
test_issue389_puzzle_theme_sort_e2e.py) plutôt qu'un clic sur
`.menu-btn-lichess` : cette carte reste grisée sans jeton personnel
enregistré (serveur de test sans jeton, voir conftest.py), un `.click()`
Playwright échouerait par timeout d'actionabilité. Attend que la liste des
thèmes (`#cfg-lichess-puzzle-theme`, toujours peuplée même tableau de bord
indisponible — `_lichessPuzzleRenderThemeOptions`) et le compteur du jour
(`#lichess-puzzle-daily-counts-mix`, purement local, voir
check_lichess_puzzle_daily_counts) soient remplis. Aucun appel réseau ne
part (jeton absent). Ne clique ni sur les boutons de mode (Échiquier/Sur
l'écran) ni sur les choix de série (Mélange/Thème/Phase) : ils mémorisent
un réglage côté serveur (config_save) — et ne lance aucun problème.

Issue #475, étape 10 (dernière) : ajout du scénario Lichess — partie en ligne
(`app_lichess.js`). Réutilise `_open_lichess` sous un nom distinct
(`lichess_game`) — jusqu'à l'issue #543, même écran que le scénario
`lichess_puzzles` ci-dessus (deux onglets d'un même écran) ; depuis #543,
écran séparé « Parties en ligne » (`config_lichess`), les puzzles ayant
leur propre écran « Puzzles » (`config_lichess_puzzle`, ouvert par
`_open_lichess_puzzle`). Bascule « Contre un humain » → « Contre l'IA »
(affiche la carte « Niveau de l'IA Lichess », masquée contre un humain),
change le niveau d'IA puis le rétablit (`lichessAdjustLevel`/
`lichessClampLevel`), revient à « Contre un humain » (masque de nouveau la
carte de niveau), puis ouvre et referme la fenêtre de détails de connexion
(`#lichess-net-pill` → `lichessNetIndicatorOpen`/`lichessNetIndicatorClose`).
Ne lance aucune partie ni recherche (jamais `start_lichess`/
`start_lichess_human_search`), et ne clique ni sur la cadence favorite
(`btn-lichess-cadence-favorite`) ni sur le bip adversaire
(`lichess-beep-toggle`) : les deux mémorisent un réglage côté serveur
(`config_save`).

Issue #481, étape 2b du portage du mode Finales : ajout du scénario Finales
(`app_finales.js`, désormais dernier fichier chargé). Bibliothèque réduite
au socle fourni par le code (`_SEED_FINALES`/mats fournis,
`fusionner_mats_fournis()`), jamais les données personnelles d'Alain —
aucune n'existe dans le dossier isolé de `server_url` (`finales` absent de
`_REAL_DATA_ITEMS_EN_LIEN`/`_REAL_DATA_ITEMS_A_COPIER`, voir plus haut dans
ce fichier). Adversaire factice (`ALCHESS_FINALES_FAKE_ENGINE=1`, posée sur
le serveur de test par `server_url` ci-dessus) : jamais de vrai Stockfish.
Coche puis décoche « Hachures » et « Camps inversés » (mémorisation
`config_save`/lecture au lancement seulement), choisit la première entrée
de la liste « Finales » (lance directement la partie, sans bouton
« Démarrer »), joue le premier coup légal d'Alain par un vrai clic sur
l'échiquier virtuel (deux cases, même chemin que l'utilisateur réel — pas
un appel direct à `socket.emit`), puis clique « Reprendre mon coup ».
Retour au menu laissé au `finally` générique du test (`_go_menu`), qui
traverse `back_menu` normalement même depuis `#screen-finale-playing`
(état actif, voir `_ACTIVE_GAME_STATES`).

Issue #519 : extension du scénario "exercices" existant — l'onglet ★ Mes
lignes scrolle désormais la page puis remonte (exerce la flèche "↑" fixe,
#ex-scroll-top-btn, jamais un nouvel écran en soi). Nouveau scénario dédié
"exercices_drill_running" (écran #screen-exercice-running, atteint par le
même procédé que le scénario "exercices" ci-dessus pour #screen-exercices —
évènement "app_state" simulé, jamais un vrai Drill lancé) : "exercice_init"
d'un Drill avec compteurs à zéro (#ex-run-drill-progress), une fin de ligne
("exercice_end_of_line" avec drill_progress mis à jour), puis "exercice_init"
d'une ligne seule pour vérifier que le bloc disparaît. Les assertions de
contenu (textes, pourcentage arrondi vers le bas) sont dans
test_issue519_exercices_ui_e2e.py ; le calcul serveur (played/seen/total)
dans test_issue519_drill_progress.py (sans navigateur) — ce fichier-ci ne
vérifie que l'ABSENCE d'erreur JS pendant ces nouveaux échanges.

Issue #520, partie B : nouveau scénario dédié "lichess_puzzle_summary"
(écran #screen-lichess-puzzle-summary, atteint comme "exercices_drill_running"
ci-dessus — évènement "app_state" simulé, jamais une vraie séance) : clique
« 📋 Copier le bilan » (`_lichessPuzzleCopierBilan`, app_lichess_puzzles.js)
et vérifie le texte réellement copié (identifiants/cotes/SAN, dont une
promotion). Les scénarios dédiés de non-régression (séance sans raté,
plusieurs séries, variation de cote inconnue, mesures d'écran par résolution/
langue) sont dans test_issue520_lichess_puzzle_bilan_copie_e2e.py — ce
fichier-ci ne vérifie que l'ABSENCE d'erreur JS pendant ces échanges.

Issue #531 : suppression de l'Explorateur d'ouvertures — scénario
"opening_explorer" (`app_opening_explorer.js`, écrans `#screen-opening-
explorer-select`/`-play`) retiré avec l'écran lui-même ; le scénario
"exercices" ouvre désormais directement la carte « Ouvertures » du menu
principal (plus d'écran intermédiaire `#screen-ouvertures`).

Issue #532 : suppression complète de l'assistant IA et de la synthèse
vocale. Scénario "parametres" : n'attend plus l'indice de la clé LLM
(carte retirée) mais celui du jeton Lichess, seul champ secret restant sur
l'écran. Scénario "analyse" : le panneau IA (`#analyse-llm-toggle`/
`#analyse-llm-drawer`, `analyseLlmToggle`) a disparu avec le bouton et le
tiroir — plus rien à ouvrir/fermer à cette étape du scénario.

Issue #533 : l'approfondissement (passe 2) ne se lance plus tout seul à la
suite de la passe 1 — un bouton dédié ("🔍 Approfondir l'analyse",
`#btn-approfondir-analyse`) le lance désormais sur demande. Extension du
scénario "review" (`_open_review_onglets`) : simule (évènements socket.io,
même procédé que `_declencher_evenement_socket_client` ci-dessous, jamais
un vrai moteur — ALCHESS_SKIP_AUTO_ANALYSE=1 sur ce serveur de test) une
passe 1 complète avec un coup perdant au moins un pion pour faire
apparaître le bouton, le clique (message fixe d'attente visible pendant le
calcul), puis simule la fin de l'approfondissement (le bouton disparaît).
Non-régression détaillée (apparition seulement s'il y a des coups à
approfondir, annulation en quittant la partie en cours de calcul, etc.) :
test_issue423_approfondissement_e2e.py — ce fichier-ci ne vérifie que
l'ABSENCE d'erreur JS pendant ces nouveaux échanges.

Issue #546 : nouveau scénario dédié "lichess_puzzle_solution_nav" (écran
#screen-lichess-puzzle, mode "Sur l'écran") — simule un coup faux pendant
l'entraînement après un raté déjà acquis (practice_miss/practice_active,
voir puzzle_game.py::VirtualPuzzleGame) puis la réception de la solution
complète (lichess_puzzle_solution_list) et exerce les 4 boutons de
navigation (début/reculer/avancer/fin) et les flèches du clavier. Non-
régression détaillée (comportement du raté continué, mesures d'écran par
résolution/langue) : test_issue546_puzzle_continue_after_fail_e2e.py — ce
fichier-ci ne vérifie que l'ABSENCE d'erreur JS pendant ces échanges.

Issue #550 : nouveau scénario dédié "mes_puzzles" (`app_mes_puzzles.js`,
écrans `#screen-mes-puzzles`/`#screen-mes-puzzles-edit`/`#screen-mes-puzzles-voir`)
— bibliothèque de puzzles personnels d'Alain, entièrement hors ligne (voir
docs/contexte/mes_puzzles.md). Parcourt liste/ajout (position par import
PGN générique + solution jouée sur l'échiquier dédié `_VIRT_BOARDS.
mp_jouer`)/voir/modifier/suppression/import en lot/filtre par adversaire ;
n'y laisse aucun puzzle à la fin (bibliothèque isolée du dossier de test).

Issue #551 (mise en page + adversaire proposé) : aucun nouvel `_app_state`
(toujours "puzzles"/"mes_puzzles"/"mes_puzzles_edit"), donc aucune nouvelle
entrée `SCENARIOS` — le scénario "mes_puzzles" existant est complété pour
couvrir : « Voir » qui remplace désormais tout le reste de l'écran
(`#mes-puzzles-main` masqué, voir app_mes_puzzles.js) plutôt que de
s'ajouter en dessous, et l'adversaire proposé automatiquement à l'import en
lot à partir des en-têtes White/Black du PGN collé (noms d'Alain écartés
via `_knownUserNames`, alimenté par `config_data`/« Mes noms de joueur »).

Issue #554 : l'écran de choix intermédiaire "puzzles" est retiré (onglets
« Puzzles Lichess »/« Mes puzzles » en haut de #screen-mes-puzzles/
#screen-config-lichess-puzzle à la place) ; « Voir » devient l'écran séparé
`#screen-mes-puzzles-voir` (`_app_state` "mes_puzzles_voir", nouveau) —
le scénario "mes_puzzles" existant est à nouveau complété ci-dessous pour
suivre ce nouveau chemin.

Issue #559 : un lot TRAITÉ (≥1 ajouté) ramène désormais seul à la liste,
compte rendu affiché là en message FIXE (`#mes-puzzles-import-lot-
resultat`, nouvel état de l'écran liste — toujours `_app_state`
"mes_puzzles", aucune nouvelle entrée `SCENARIOS`) ; un lot refusé EN BLOC
(rien ajouté) reste sur l'écran d'ajout, inchangé. Le scénario dédié
"mes_puzzles_ajouter_lot" (`_open_mes_puzzles_ajouter_lot_onglets`
ci-dessous) couvre désormais les deux chemins, dans cet ordre, ainsi que la
disparition du compte rendu en quittant la liste (changement d'onglet) et
l'écran d'ajout vide une fois rouvert.

Conçu pour être réutilisé aux prochaines étapes du découpage : il suffit
d'ajouter une entrée à `SCENARIOS` (nom, fonction d'ouverture de l'écran,
fonction d'ouverture de ses onglets/sous-écrans) — `test_ecran_sans_erreur_js`
couvre alors automatiquement le nouvel écran, sans dupliquer le mécanisme de
capture console/pageerror.

Partage la page/session socket.io de session (fixture `page`/`at_menu`,
conftest.py) — JAMAIS une seconde page/onglet (un seul client socket.io à la
fois, voir CLAUDE.md et architecture.md). État de base restauré à la fin de
chaque scénario : onglet Blancs ré-affiché, overlay "Mes statistiques"
refermé, retour à l'écran menu.

Lancer : pytest nicsoft/tests/e2e/test_issue459_exercices_js_console_e2e.py -v
"""
import io
import re

import chess.pgn
import pytest

from nicsoft import config

pytestmark = pytest.mark.slow


def _go_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("() => sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _declencher_evenement_socket_client(page, event, data):
    """Simule un évènement serveur côté client (issue #519) — même procédé
    que test_issue441_drill_titre_bravo_e2e.py/test_issue497_mes_statistiques_e2e.py :
    jamais un vrai Drill lancé pour atteindre #screen-exercice-running."""
    page.evaluate(
        "([event, data]) => { "
        "const cbs = socket.listeners(event) || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, data],
    )


def _open_exercices(page):
    """Menu → carte « Ouvertures » (même chemin que test_smoke_e2e.py::
    go_exercices, dupliqué ici pour ne pas coupler les deux fichiers de
    test — sélecteurs indépendants de la locale, issue #212 ; plus d'écran
    intermédiaire depuis l'issue #531)."""
    _go_menu(page)
    page.locator('#wrap-ouvertures .menu-card-head[data-mode="exercices"]').click()
    page.wait_for_selector("#screen-exercices", state="visible", timeout=5000)


def _open_exercices_onglets(page):
    """Parcourt les sous-écrans de l'écran Exercices : onglet ★ Mes lignes
    (bascule la barre Drill en visible), overlay 📊 Mes statistiques (aller-
    retour réel socket "exercice_bilan_get"/"exercice_bilan_data"), issue
    #519 : défilement de la page puis remontée (flèche "↑" fixe,
    #ex-scroll-top-btn — purement client, aucun échange socket), puis remet
    l'onglet Blancs par défaut avant de rendre la main (état de base).

    Issue #542 : overlay 📈 Courbe de la dernière séance de Drill (aller-
    retour réel socket "exercice_drill_curve_get"/"_data"), ouvert depuis
    "Mes statistiques" — aucun Drill réel lancé dans cette session de test,
    donc état vide (détail par ligne masqué, voir
    test_issue541_drill_courbe_erreurs_e2e.py pour le rendu avec des
    points simulés) : ce scénario ne garantit ici que l'absence d'erreur JS."""
    page.locator("#ex-tab-mes-lignes").click()
    page.wait_for_selector("#ex-drill-bar", state="visible", timeout=5000)

    page.evaluate("() => exOpenWeakpoints()")
    page.wait_for_selector("#screen-ex-weakpoints", state="visible", timeout=5000)
    page.evaluate("() => exCourbeErreursOuvrir()")
    page.wait_for_function(
        "() => document.getElementById('ex-drill-curve-overlay').classList.contains('open')",
        timeout=5000,
    )
    page.evaluate("() => exCourbeErreursFermer()")
    page.evaluate("() => exCloseWeakpoints()")
    page.wait_for_selector("#screen-ex-weakpoints", state="hidden", timeout=5000)

    # Issue #519 : flèche "remonter en haut" — purement client
    # (_exUpdateScrollTopBtn), exercée ici même sans liste assez longue pour
    # réellement déborder (le scénario dédié "exercices_drill_running" et
    # test_issue519_exercices_ui_e2e.py couvrent le rendu/comportement réel).
    page.evaluate("() => window.scrollTo(0, 400)")
    page.evaluate("() => _exUpdateScrollTopBtn()")
    page.evaluate("() => window.scrollTo(0, 0)")
    page.evaluate("() => _exUpdateScrollTopBtn()")

    page.locator("#ex-tab-white").click()
    page.wait_for_selector("#ex-drill-bar", state="hidden", timeout=5000)


def _open_exercices_drill_running(page):
    """Issue #519 — écran "Exercice en cours" atteint comme dans
    test_issue441_drill_titre_bravo_e2e.py (évènement "app_state" simulé),
    jamais un vrai Drill lancé (pas de mes_lignes.json de test)."""
    page.evaluate("() => { _virtualMode = false; }")
    _declencher_evenement_socket_client(page, "app_state", {"state": "exercice_running"})
    page.wait_for_selector("#screen-exercice-running", state="visible", timeout=5000)


def _open_exercices_drill_running_onglets(page):
    """Compteurs du Drill en cours (#ex-run-drill-progress, issue #519) :
    "exercice_init" d'un Drill avec compteurs à zéro, une fin de ligne
    ("exercice_end_of_line" avec drill_progress mis à jour), puis retour à
    une ligne seule (le bloc doit disparaître) — contenu/pourcentage vérifiés
    dans test_issue519_exercices_ui_e2e.py, ce scénario ne garantit ici que
    l'absence d'erreur JS."""
    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {
            "id": "drill_multi", "nom": "Drill (5 lignes)",
            "camp_suggere": "white", "drill_lignes": 5, "drill_groupe": None,
        },
        "human_color": "white", "variete": 5,
        "drill_progress": {"played": 0, "seen": 0, "total": 5},
    })
    page.wait_for_selector("#ex-run-drill-progress", state="visible", timeout=5000)

    _declencher_evenement_socket_client(page, "exercice_end_of_line", {
        "fen": "", "moves": 2, "nom": "Drill (5 lignes)", "can_continue": False,
        "drill_progress": {"played": 1, "seen": 1, "total": 5},
    })

    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {"id": "o1", "nom": "Ouverture seule", "eco": "", "camp_suggere": "white"},
        "human_color": "white", "variete": 3,
    })
    page.wait_for_selector("#ex-run-drill-progress", state="hidden", timeout=5000)
    page.evaluate("() => { _virtualMode = false; }")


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


def _open_retranscription_game(page):
    """Menu → Retranscrire → partie depuis la position initiale — seul
    moyen d'atteindre #screen-retrans-game, requis par les boutons
    "Copier" et "Position de l'échiquier physique" (issue #521, points 5
    et 6), absents de l'écran de configuration couvert par le scénario
    "retranscription" ci-dessus."""
    _open_retranscription(page)
    page.locator("#retrans-form-partie [data-action='start_retranscription']").click()
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)


def _open_retranscription_game_onglets(page):
    """Joue un coup (active "Copier"), déclenche la copie (round trip réel,
    sans vérifier le presse-papiers ici — déjà couvert par
    test_issue521_retrans_copy_physical_mid_game_e2e.py), puis ouvre et
    annule la demande de lecture physique (overlay local, jamais de vrai
    échiquier ni d'évènement simulé ici)."""
    page.locator("#rt-sq-4-1").click()  # e2
    page.locator("#rt-sq-4-3").click()  # e4
    page.wait_for_function("() => _retransMoves.length === 1", timeout=5000)

    page.locator("#retrans-copy-pgn-btn").click()
    page.wait_for_function(
        "() => document.getElementById('toast').classList.contains('show')", timeout=5000,
    )

    page.evaluate("() => retransReadPhysicalMidGame()")
    page.wait_for_selector("#retrans-game-physical-overlay", state="visible", timeout=5000)
    annuler = page.evaluate("() => t('common.annuler')")
    page.locator(f"#retrans-game-physical-overlay button:has-text('{annuler}')").click()
    page.wait_for_selector("#retrans-game-physical-overlay", state="hidden", timeout=5000)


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


def _open_parametres(page):
    """Menu → bouton « Paramètres » (accès direct, pas d'écran intermédiaire)."""
    _go_menu(page)
    page.locator('[data-action="send_mode"][data-mode="parametres"]').click()
    page.wait_for_selector("#screen-parametres", state="visible", timeout=5000)


def _open_parametres_onglets(page):
    """Attend que « config_data » (déclenché par l'entrée sur l'écran, voir
    socket.on("app_state") dans app_parametres.js, issue #469) ait rempli les
    champs — ici l'indice du jeton Lichess, toujours posé (vide ou non) par ce
    gestionnaire. N'enregistre rien (`parametresSave`), ne supprime pas le
    jeton (`parametresSupprimerJetonLichess`) et ne lance aucun test Lichess
    L0/L1 (`lichessTesterConnexion`/`lichessTesterPartie`) : aucune écriture
    dans data/config.json, aucun appel réseau réel."""
    page.wait_for_function(
        "() => document.getElementById('param-lichess-token-hint').textContent.trim().length > 0",
        timeout=5000,
    )

    # Issue #535, point 4 : le bouton rouge « Supprimer le jeton » héritait
    # de `.btn` (display:block;width:100%) dans sa rangée flex
    # (`.parametres-llm-key-row`) et s'étirait sur toute sa largeur,
    # écrasant la mention « Jeton enregistré (…) » au-dessus/en dessous —
    # vérifié ici en comparant sa largeur réelle à celle de la rangée
    # (nettement moins que la moitié désormais) plutôt qu'au texte de
    # l'indice, qui dépend d'un jeton enregistré (absent dans ce dossier
    # isolé, voir conftest.py).
    row_box = page.locator(".parametres-llm-key-row").bounding_box()
    btn_box = page.locator(".parametres-llm-key-delete").bounding_box()
    assert btn_box["width"] < row_box["width"] * 0.5, (
        "« Supprimer le jeton » devrait rester compact, pas étiré sur toute la rangée"
    )


def _open_position_editor(page):
    """Menu → Retranscrire → bouton « Éditeur de position » (chemin réel,
    choix de la position de départ) — ouvre l'éditeur via
    `retransSetPosSource("editor")` → `peOpen(onApply)`, jamais un appel
    direct à `peOpen()`."""
    _open_retranscription(page)
    page.locator("#retrans-pos-editeur").click()
    page.wait_for_selector("#pe-overlay.open", state="visible", timeout=5000)


def _open_position_editor_onglets(page):
    """Pose puis efface une pièce sur une case vide de la position initiale
    (e4, `#pe-sq-4-3`, vide tant qu'aucun coup n'est joué), charge un
    préréglage (`roi_tour_vs_roi` — vérifie que le FEN affiché change en
    conséquence, purement client, aucun aller-retour socket), place un
    second roi blanc (issue #512, point 14 : déplace le premier plutôt que
    de le dupliquer), vérifie l'emplacement des boutons « Annuler »/
    « Appliquer » (point 16) et le libellé du préréglace "Dame+Roi vs Dame"
    (point 17), rouvre après défilement pour vérifier le retour en haut
    (point 15), puis ferme sans appliquer (`pe_cancel` → `peClose()` :
    `_peOnApply` n'est jamais invoqué). Remet la source de position de la
    retranscription sur « Position initiale » avant de rendre la main
    (état de base)."""
    page.locator('#pe-palette button[data-piece="Q"]').click()
    page.locator("#pe-sq-4-3").click()

    page.locator("#pe-tool-erase").click()
    page.locator("#pe-sq-4-3").click()

    page.locator('button[data-action="pe_preset"][data-preset="roi_tour_vs_roi"]').click()
    page.wait_for_function(
        "() => document.getElementById('pe-fen-display').value.startsWith('4k3/8/8/8/8/8/8/3RK3')",
        timeout=5000,
    )

    # Issue #512, point 14 : un seul roi blanc à la fois — en placer un
    # second ailleurs déplace le premier plutôt que de le dupliquer.
    page.locator('#pe-palette button[data-piece="K"]').click()
    page.locator("#pe-sq-4-3").click()  # e4, roi blanc (déplace celui du préréglage, e1)
    nb_rois_blancs = page.evaluate(
        "() => Object.values(_peGrid).filter((p) => p === 'K').length"
    )
    assert nb_rois_blancs == 1, "un second roi blanc aurait dû déplacer le premier, jamais le dupliquer"
    assert page.evaluate("() => _peGrid['4-3']") == "K"

    # Issue #512, point 16 : « Annuler »/« Appliquer » déménagés sous
    # l'échiquier (.pe-board-col), jamais en bas de .pe-controls-col.
    assert page.evaluate(
        "() => document.querySelector('.pe-board-col .pe-final-actions') !== null"
    )
    assert page.evaluate(
        "() => document.querySelector('.pe-controls-col .pe-final-actions')"
    ) is None

    # Issue #512, point 17 : la position du préréglage "Dame+Roi vs Dame"
    # contient aussi le roi noir.
    assert page.evaluate(
        "() => document.querySelector('[data-action=\"pe_preset\"][data-preset=\"dame_roi_vs_dame\"]').textContent"
    ) == "♕♔ vs ♛♚"

    # Issue #512, point 15 : rouvrir après avoir défilé tout en bas revient
    # TOUJOURS en haut (jamais là où « Annuler » avait laissé le défilement).
    page.evaluate("() => { document.querySelector('.pe-box').scrollTop = 99999; }")
    page.locator('button[data-action="pe_cancel"]').click()
    page.wait_for_selector("#pe-overlay.open", state="hidden", timeout=5000)
    page.locator("#retrans-pos-editeur").click()
    page.wait_for_selector("#pe-overlay.open", state="visible", timeout=5000)
    assert page.evaluate("() => document.querySelector('.pe-box').scrollTop") == 0

    page.locator('button[data-action="pe_cancel"]').click()
    page.wait_for_selector("#pe-overlay.open", state="hidden", timeout=5000)

    page.locator("#retrans-pos-initiale").click()
    page.wait_for_selector("#retrans-pos-fen-row", state="hidden", timeout=5000)


def _open_labo(page):
    """Menu → carte « Laboratoire » (`#wrap-labo`, chemin réel — même
    mécanisme de clic que les autres cartes `data-action="menu_card_launch"`
    ci-dessus). Sans échiquier (`ALCHESS_SKIP_BOARD=1`), la case « Mode
    virtuel » de la carte est cochée et verrouillée par défaut
    (`_syncVirtualCheckboxes()`), donc ce clic suffit à lancer une session
    virtuelle — aucun besoin de la cocher explicitement.

    Issue #535, point 3 : avant ce lancement réel, vérifie qu'un clic loin
    à DROITE de la case/du texte « Mode virtuel » (alignés à gauche), mais
    toujours SOUS le trait de séparation (`.menu-card-foot`), coche/décoche
    la case SANS lancer le mode — jamais seulement l'étroite bande du
    label comme avant cette issue. Échiquier simulé CONNECTÉ, purement
    côté client, pour déverrouiller la case (`_declencher_evenement_
    socket_client`) ; état de base (verrouillée, décochée) rétabli avant
    le lancement réel ci-dessous."""
    _go_menu(page)
    _declencher_evenement_socket_client(page, "board_ok", {})
    foot = page.locator('#wrap-labo .menu-card-foot')
    chk = page.locator('#wrap-labo .menu-card-chk')
    assert not chk.is_checked()
    box = foot.bounding_box()
    foot.click(position={"x": box["width"] - 6, "y": box["height"] / 2})
    assert chk.is_checked(), "un clic sous le trait doit cocher la case"
    assert page.locator("#screen-menu").is_visible(), "un clic sous le trait ne doit jamais lancer le mode"
    foot.click(position={"x": box["width"] - 6, "y": box["height"] / 2})
    assert not chk.is_checked(), "un second clic sous le trait doit décocher la case"
    _declencher_evenement_socket_client(page, "board_error", {})

    page.locator('#wrap-labo .menu-card-head[data-mode="labo"]').click()
    page.wait_for_selector("#screen-labo", state="visible", timeout=15000)
    page.wait_for_function(
        "() => document.getElementById('labo-engine-label').textContent.length > 0",
        timeout=15000,
    )
    assert page.evaluate("() => document.getElementById('labo-board').children.length") > 0


def _open_labo_onglets(page):
    """Retourne puis remet l'échiquier dans le bon sens, masque puis
    réaffiche le filtre « Coups » du journal (purement client, aucun aller-
    retour socket), puis change la langue et la restaure (exerce
    `_refreshDynamicLabels()`, qui lit l'état du Labo — `_laboPgnInfoData`,
    `_lastLaboTurnState`, `_lastLaboLastMove` — et appelle toujours
    `_laboUpdateFlipBtnTitle()`, voir docs/contexte/architecture.md). État
    remis à l'identique (orientation, filtre, langue) avant de rendre la
    main."""
    # Retournement — bouton dédié, pas d'appel direct à laboFlipBoard().
    assert page.evaluate("() => _laboBoardFlipped") is False
    page.locator("#labo-btn-flip").click()
    page.wait_for_function("() => _laboBoardFlipped === true", timeout=5000)
    page.locator("#labo-btn-flip").click()
    page.wait_for_function("() => _laboBoardFlipped === false", timeout=5000)

    # Filtre « Coups » du journal — masquer puis réafficher.
    assert "active" in (page.locator("#jfilt-coups").get_attribute("class") or "")
    page.locator("#jfilt-coups").click()
    page.wait_for_function(
        "() => !document.getElementById('jfilt-coups').classList.contains('active')",
        timeout=5000,
    )
    page.locator("#jfilt-coups").click()
    page.wait_for_function(
        "() => document.getElementById('jfilt-coups').classList.contains('active')",
        timeout=5000,
    )

    # Langue — changer puis restaurer (déclenche _refreshDynamicLabels(),
    # y compris sa partie Labo).
    locale_depart = page.evaluate("() => i18n.locale()")
    locale_test = "en" if locale_depart != "en" else "fr"
    page.locator("#lang-selector").select_option(locale_test)
    page.wait_for_function(
        "(l) => i18n.locale() === l", arg=locale_test, timeout=5000,
    )
    page.locator("#lang-selector").select_option(locale_depart)
    page.wait_for_function(
        "(l) => i18n.locale() === l", arg=locale_depart, timeout=5000,
    )

    # Retour au menu ici plutôt que de laisser le seul _go_menu() partagé du
    # test générique s'en charger : la session labo réelle lancée par
    # _open_labo (moteur Stockfish inclus) a besoin d'un court délai pour se
    # terminer proprement côté serveur avant le scénario/test suivant — même
    # précaution que test_issue401_labo_export_pgn_e2e.py::_retour_menu.
    _go_menu(page)
    page.wait_for_timeout(2000)


# Partie courte, sans aucun commentaire — l'analyse automatique (inoffensive,
# voir docstring du module) ne change rien à la navigation testée ici.
_REVIEW_PGN = "1. e4 e5 2. Nf3 Nc6"


def _open_review(page):
    """Menu → bouton « Analyse de partie » (accès direct, pas d'écran
    intermédiaire)."""
    _go_menu(page)
    page.locator("button.menu-btn-analyse").click()
    page.wait_for_selector("#panel-gameover", state="visible", timeout=5000)


def _open_review_onglets(page):
    """Voir la docstring du module (issue #473, étape 8) pour le détail du
    chemin parcouru."""
    # Coller PGN → charger (même chemin que
    # test_issue342_auto_analyse_e2e.py::_charger_pgn_colle).
    page.locator('#panel-gameover button[data-action="toggle_coller_pgn"]').click()
    page.locator("#coller-pgn-input").fill(_REVIEW_PGN)
    page.locator('button[data-action="charger_pgn_colle"]').click()
    page.wait_for_selector("#btn-review-prev:not([disabled])", timeout=5000)

    # Reculer puis avancer d'un coup (reviewPrev/reviewNext, reste dans app.js).
    avant = page.evaluate("() => document.getElementById('review-move-info').textContent")
    page.locator("#btn-review-prev").click()
    page.wait_for_function(
        "(before) => document.getElementById('review-move-info').textContent !== before",
        arg=avant, timeout=5000,
    )
    avant = page.evaluate("() => document.getElementById('review-move-info').textContent")
    page.locator("#btn-review-next").click()
    page.wait_for_function(
        "(before) => document.getElementById('review-move-info').textContent !== before",
        arg=avant, timeout=5000,
    )

    # Cliquer un coup dans l'historique (reviewGoTo, reste dans app.js).
    avant = page.evaluate("() => document.getElementById('review-move-info').textContent")
    page.locator("#historique td[onclick]").first.click()
    page.wait_for_function(
        "(before) => document.getElementById('review-move-info').textContent !== before",
        arg=avant, timeout=5000,
    )

    # Lecture automatique : démarrer puis arrêter aussitôt (toggleAutoPlay),
    # jamais de wait_for_timeout qui laisserait l'intervalle de 2s avancer
    # la position tout seul.
    page.locator("#btn-autoplay").click()
    page.wait_for_function("() => _autoPlayTimer !== null", timeout=5000)
    page.locator("#btn-autoplay").click()
    page.wait_for_function("() => _autoPlayTimer === null", timeout=5000)

    # Retourner l'échiquier puis le remettre dans le bon sens (#btn-flip,
    # partagé avec la partie en cours — flipBoard() reste dans app.js).
    flip_depart = page.evaluate("() => _boardFlipped")
    page.locator("#btn-flip").click()
    page.wait_for_function(
        "(b) => _boardFlipped !== b", arg=flip_depart, timeout=5000,
    )
    page.locator("#btn-flip").click()
    page.wait_for_function(
        "(b) => _boardFlipped === b", arg=flip_depart, timeout=5000,
    )

    # Bibliothèque PGN personnelle : afficher l'onglet puis revenir au
    # premier (pgnLibSelectTab) — lecture seule, voir docstring du module.
    page.locator("#analyse-tab-library-btn").click()
    page.wait_for_selector("#analyse-tab-library-content", state="visible", timeout=5000)
    page.wait_for_selector("#analyse-tab-alchess-content", state="hidden", timeout=5000)
    page.locator("#analyse-tab-alchess-btn").click()
    page.wait_for_selector("#analyse-tab-alchess-content", state="visible", timeout=5000)
    page.wait_for_selector("#analyse-tab-library-content", state="hidden", timeout=5000)

    # Issue #533 : bouton "🔍 Approfondir l'analyse" — simule (événements
    # socket.io, jamais un vrai moteur, ALCHESS_SKIP_AUTO_ANALYSE=1 sur ce
    # serveur de test) une passe 1 complète avec un coup perdant au moins
    # un pion, pour faire apparaître le bouton, le cliquer (inactif
    # pendant le calcul, message fixe d'attente visible), puis simuler la
    # fin de l'approfondissement (le bouton disparaît alors).
    gen = page.evaluate("() => _analyseGen")
    total = page.evaluate("() => reviewMoves.length")
    for idx in range(total):
        _declencher_evenement_socket_client(page, "analyse_coup", {
            "index": idx, "total": total,
            "qualite": "erreur" if idx == 0 else "bon",
            "delta_cp": 150 if idx == 0 else 0,
            "best_move": None, "punishment_line": [], "fen_avant_coup": "", "gen": gen,
        })
    _declencher_evenement_socket_client(page, "analyse_terminee", {"total": total, "gen": gen})
    page.wait_for_selector("#btn-approfondir-analyse", state="visible", timeout=5000)
    page.wait_for_selector("#review-approfondir-warning", state="hidden", timeout=5000)

    page.locator("#btn-approfondir-analyse").click()
    page.wait_for_function("() => _approfondirActive === true", timeout=5000)
    page.wait_for_selector("#review-approfondir-warning", state="visible", timeout=5000)

    _declencher_evenement_socket_client(page, "analyse_approfondissement_coup", {
        "index": 0, "refine_index": 0, "refine_total": 1,
        "qualite": "erreur", "delta_cp": 150, "best_move": None,
        "punishment_line": [], "fen_avant_coup": "", "eval_cp": None, "eval_mate": None, "gen": gen,
    })
    _declencher_evenement_socket_client(page, "analyse_approfondissement_terminee", {"total": 1, "gen": gen})
    page.wait_for_selector("#btn-approfondir-analyse", state="hidden", timeout=5000)

    # Enlever la partie chargée (vider_analyse), puis retour au menu
    # (back_menu) — état de départ restauré.
    page.locator('#panel-gameover button[data-action="vider_analyse"]').click()
    page.wait_for_selector("#btn-vider-analyse", state="hidden", timeout=5000)
    page.locator('#panel-gameover button[data-action="back_menu"]').click()
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _open_lichess(page):
    """Ouvre l'écran « Parties en ligne » directement par l'action de menu —
    la carte `.menu-btn-lichess` reste `disabled` sans jeton (serveur de test
    sans jeton), même procédé que test_issue389_puzzle_theme_sort_e2e.py.
    Depuis l'issue #543, cet écran ne contient plus les problèmes (voir
    `_open_lichess_puzzle` ci-dessous pour l'écran dédié)."""
    _go_menu(page)
    page.evaluate("() => sendAction({type: 'mode', value: 'lichess'})")
    page.wait_for_selector("#screen-config-lichess", state="visible", timeout=5000)


def _open_lichess_puzzle(page):
    """Issue #543 : ouvre l'écran « Puzzles » (bouton dédié de la colonne
    Exercices, `data-mode="lichess_puzzle"`) — même procédé que
    `_open_lichess` ci-dessus (carte grisée sans jeton, mais l'écran reste
    accessible par `sendAction` direct, comportement du bouton Lichess
    inchangé)."""
    _go_menu(page)
    page.evaluate("() => sendAction({type: 'mode', value: 'lichess_puzzle'})")
    page.wait_for_selector("#screen-config-lichess-puzzle", state="visible", timeout=5000)


def _open_lichess_onglets(page):
    """Attend que la liste des thèmes des problèmes et le compteur du jour
    soient remplis (voir docstring du module ci-dessus) — jamais de clic sur
    les boutons de mode/série (mémorisent un réglage côté serveur), jamais
    de lancement de problème. Change ensuite la langue puis la restaure
    (`_refreshDynamicLabels()`, qui appelle désormais plusieurs fonctions de
    `app_lichess_puzzles.js` — listes de thèmes/phases, libellé du bouton de
    lancement) pour reconfirmer qu'aucune erreur ni effet visible anormal
    n'en résulte (même vérification que pour le Labo ci-dessus)."""
    # Issue #504 : l'ancienne liste déroulante (#cfg-lichess-puzzle-theme,
    # <option>) est remplacée par une liste visible (<li class=
    # "lichess-puzzle-theme-row">, #cfg-lichess-puzzle-theme-list) — compte
    # inchangé (toujours les 70 thèmes fixes), vérifié sur les nouvelles
    # lignes plutôt que sur les anciennes <option>.
    THEME_ROWS = "#cfg-lichess-puzzle-theme-list .lichess-puzzle-theme-row"
    page.wait_for_function(
        f"() => document.querySelectorAll('{THEME_ROWS}').length > 0",
        timeout=5000,
    )
    page.wait_for_function(
        "() => (document.querySelector('#lichess-puzzle-daily-counts-mix [data-field=\"done\"]')"
        " || {}).textContent.length > 0",
        timeout=5000,
    )
    theme_count_avant = page.evaluate(f"() => document.querySelectorAll('{THEME_ROWS}').length")
    phase_count_avant = page.evaluate("() => document.getElementById('cfg-lichess-puzzle-phase').options.length")
    label_avant = page.evaluate("() => document.getElementById('btn-start-lichess-puzzle').textContent")

    locale_depart = page.evaluate("() => i18n.locale()")
    locale_test = "en" if locale_depart != "en" else "fr"
    page.locator("#lang-selector").select_option(locale_test)
    page.wait_for_function("(l) => i18n.locale() === l", arg=locale_test, timeout=5000)
    assert page.evaluate(f"() => document.querySelectorAll('{THEME_ROWS}').length") == theme_count_avant
    assert page.evaluate("() => document.getElementById('cfg-lichess-puzzle-phase').options.length") == phase_count_avant
    assert page.evaluate("() => document.getElementById('btn-start-lichess-puzzle').textContent").strip() != ""

    page.locator("#lang-selector").select_option(locale_depart)
    page.wait_for_function("(l) => i18n.locale() === l", arg=locale_depart, timeout=5000)
    assert page.evaluate(f"() => document.querySelectorAll('{THEME_ROWS}').length") == theme_count_avant
    assert page.evaluate("() => document.getElementById('cfg-lichess-puzzle-phase').options.length") == phase_count_avant
    assert page.evaluate("() => document.getElementById('btn-start-lichess-puzzle').textContent") == label_avant


def _open_lichess_game_onglets(page):
    """Issue #475, étape 10 : parcourt les contrôles de partie en ligne de
    l'écran Lichess (`app_lichess.js`) — voir la docstring du module pour le
    détail du chemin parcouru. État de base restauré (« Contre un humain »,
    fenêtre de détails refermée) avant de rendre la main."""
    page.wait_for_selector("#cfg-lichess-opponent-human.selected", timeout=5000)

    # Contre l'IA : affiche la carte « Niveau de l'IA Lichess ».
    page.locator("#cfg-lichess-opponent-ai").click()
    page.wait_for_selector("#cfg-lichess-niveau-card", state="visible", timeout=5000)

    niveau_avant = page.evaluate("() => document.getElementById('cfg-lichess-level').value")
    page.locator('#cfg-lichess-niveau-card .cfg-elo-btn[data-delta="1"]').click()
    page.wait_for_function(
        "(avant) => document.getElementById('cfg-lichess-level').value !== avant",
        arg=niveau_avant, timeout=5000,
    )
    page.locator('#cfg-lichess-niveau-card .cfg-elo-btn[data-delta="-1"]').click()
    page.wait_for_function(
        "(avant) => document.getElementById('cfg-lichess-level').value === avant",
        arg=niveau_avant, timeout=5000,
    )

    # Retour à « Contre un humain » : masque de nouveau la carte de niveau
    # (elle n'est visible que contre l'IA, voir selectOpponentTypeLichess).
    page.locator("#cfg-lichess-opponent-human").click()
    page.wait_for_selector("#cfg-lichess-niveau-card", state="hidden", timeout=5000)

    # Fenêtre de détails de connexion (pastille #lichess-net-pill, visible
    # sur cet écran) : ouvrir puis fermer, sans rien lancer.
    page.locator("#lichess-net-pill").click()
    page.wait_for_selector("#lichess-net-modal-overlay.open", timeout=5000)
    page.locator("#lichess-net-modal-close").click()
    page.wait_for_function(
        "() => !document.getElementById('lichess-net-modal-overlay').classList.contains('open')",
        timeout=5000,
    )


def _open_lichess_puzzle_summary(page):
    """Issue #520, partie B : écran de bilan de séance de problèmes Lichess
    — jamais une vraie séance (aucun jeton Lichess enregistré sur le
    serveur de test) : évènement "app_state" simulé directement, même
    procédé que les autres scénarios "déjà sur un écran" (ex.
    exercices_drill_running ci-dessus). Deux problèmes ratés aux détails
    complets (mémorisés par le serveur depuis cette issue — thèmes/camp/
    FEN/coup joué/suite de solution) pour exercer le rendu le plus riche
    possible, dont une promotion comme coup raté."""
    _go_menu(page)
    page.evaluate(
        "(data) => { const cbs = socket.listeners('app_state') || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour app_state'); "
        "cbs.forEach((cb) => cb(data)); }",
        {
            "state": "lichess_puzzle_session_summary",
            "completed": 3, "solved": 1, "failed": 2, "avg_duration_s": 12.3,
            "rating_diff_total": None, "series_angle": "fork",
            "series_breakdown": [
                {"theme": "fork", "series_type": "theme", "completed": 3, "solved": 1, "failed": 2},
            ],
            "failed_puzzles": [
                {
                    "puzzle_id": "pzl1", "rating": 1532, "themes": ["fork", "middlegame"],
                    "color": "white",
                    "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
                    "move_san": "e3", "solution_sans": ["d4", "d5"],
                },
                {
                    "puzzle_id": "pzl2", "rating": 1601, "themes": ["promotion"],
                    "color": "black", "fen": "8/8/8/8/8/8/p6K/7k b - - 0 1",
                    "move_san": "a1=Q", "solution_sans": ["Kxa1"],
                },
            ],
        },
    )
    page.wait_for_selector("#screen-lichess-puzzle-summary", state="visible", timeout=5000)


def _open_lichess_puzzle_summary_onglets(page):
    """Clique « 📋 Copier le bilan » et vérifie le texte copié (même
    technique que telechargerPgn/pgn_copie ci-dessus : navigator.clipboard
    réel, jamais une simulation) — identifiants, cotes, SAN du coup joué
    et de la promotion, jamais mélangés aux seuls totaux "réussis"/
    "ratés". Changement de langue inclus (comme les autres scénarios) pour
    vérifier que le nouveau bouton reste traduit."""
    page.evaluate("() => navigator.clipboard.writeText('')")
    page.locator('button[onclick="_lichessPuzzleCopierBilan()"]').click()
    page.wait_for_function(
        "async () => (await navigator.clipboard.readText()).length > 0", timeout=5000,
    )
    texte = page.evaluate("() => navigator.clipboard.readText()")
    for attendu in ("pzl1", "pzl2", "1532", "1601", "e3", "a1=Q", "d4", "Kxa1"):
        assert attendu in texte, texte

    locale_depart = page.evaluate("() => i18n.locale()")
    locale_test = "en" if locale_depart != "en" else "fr"
    page.locator("#lang-selector").select_option(locale_test)
    page.wait_for_function("(l) => i18n.locale() === l", arg=locale_test, timeout=5000)
    assert page.locator('button[onclick="_lichessPuzzleCopierBilan()"]').text_content().strip() != ""
    page.locator("#lang-selector").select_option(locale_depart)
    page.wait_for_function("(l) => i18n.locale() === l", arg=locale_depart, timeout=5000)


def _open_lichess_puzzle_solution_nav(page):
    """Issue #546 : écran « Problème Lichess » (#screen-lichess-puzzle) en
    mode "Sur l'écran" — jamais une vraie séance (aucun jeton Lichess
    enregistré sur le serveur de test), évènements socket simulés comme les
    autres scénarios "déjà sur un écran" ci-dessus (ex.
    lichess_puzzle_summary)."""
    _go_menu(page)
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "lichess_puzzle_playing",
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR", "color": "white",
        "puzzle_id": "pzl1", "virtual": True, "puzzle_index": 1, "puzzle_total": 1,
    })
    page.wait_for_selector("#screen-lichess-puzzle", state="visible", timeout=5000)


def _open_lichess_puzzle_solution_nav_onglets(page):
    """Continuer soi-même après un raté (coup faux affiché brièvement —
    "practice_miss" — puis annulé, échiquier laissé actif via
    `practice_active`) puis naviguer dans la solution complète, une fois
    connue (début/reculer/avancer/fin + flèches du clavier) — ne vérifie
    que l'ABSENCE d'erreur JS pendant ces nouveaux échanges, le détail
    (comportement, mesures d'écran par résolution/langue) est dans
    test_issue546_puzzle_continue_after_fail_e2e.py."""
    _declencher_evenement_socket_client(page, "lichess_puzzle_move", {
        "fen": "rnbqkbnr/pppppppp/8/8/3P4/8/PPP1PPPP/RNBQKBNR", "uci": "d2d4",
        "san": "d4", "color": "white", "practice_miss": True,
    })
    _declencher_evenement_socket_client(page, "lichess_puzzle_result", {
        "win": False, "themes": ["fork"], "rating": 1500,
        "rating_before": None, "rating_after": None, "rating_diff": None,
        "submit_pending": False, "submit_error_key": None,
        "can_view_solution": True, "practice_active": True,
    })
    _declencher_evenement_socket_client(page, "lichess_puzzle_move", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
    })
    _declencher_evenement_socket_client(page, "lichess_puzzle_your_turn", {
        "legal_moves": {"e2": ["e3", "e4"]},
    })
    _declencher_evenement_socket_client(page, "lichess_puzzle_solution_list", {
        "fen_before": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "moves": [
            {"uci": "e2e4", "san": "e4", "color": "white",
             "fen": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"},
            {"uci": "e7e5", "san": "e5", "color": "black",
             "fen": "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"},
        ],
    })
    _declencher_evenement_socket_client(page, "lichess_puzzle_result", {
        "win": False, "themes": ["fork"], "rating": 1500,
        "rating_before": None, "rating_after": None, "rating_diff": None,
        "submit_pending": False, "submit_error_key": None,
        "can_view_solution": False, "practice_active": False,
    })
    page.wait_for_selector("#lichess-puzzle-solution-nav", state="visible", timeout=5000)
    page.wait_for_function(
        "() => document.querySelectorAll('#lichess-puzzle-solution-nav-list .lichess-puzzle-solution-move').length === 2",
        timeout=5000,
    )

    # Début par défaut (issue #547, cas raté réaffirmé par #549 : position
    # proposée à résoudre, aucun coup joué) : Début/Reculer grisés,
    # Avancer/Fin actifs.
    assert page.evaluate("() => document.getElementById('lichess-puzzle-nav-start').disabled") is True
    assert page.evaluate("() => document.getElementById('lichess-puzzle-nav-prev').disabled") is True
    assert page.evaluate("() => document.getElementById('lichess-puzzle-nav-next').disabled") is False
    assert page.evaluate("() => document.getElementById('lichess-puzzle-nav-end').disabled") is False

    # Flèche droite du clavier : avance d'un coup.
    page.keyboard.press("ArrowRight")
    page.wait_for_function(
        "() => document.querySelectorAll('#lichess-puzzle-solution-nav-list .lichess-puzzle-solution-move.selected').length === 1"
        " && document.querySelectorAll('#lichess-puzzle-solution-nav-list .lichess-puzzle-solution-move')[0]"
        ".classList.contains('selected')",
        timeout=5000,
    )

    # Clic direct sur le 2e coup de la liste : Avancer/Fin grisés (fin
    # atteinte), Début/Reculer de nouveau actifs.
    page.locator("#lichess-puzzle-solution-nav-list .lichess-puzzle-solution-move").nth(1).click()
    page.wait_for_function(
        "() => document.getElementById('lichess-puzzle-nav-end').disabled === true", timeout=5000,
    )
    assert page.evaluate("() => document.getElementById('lichess-puzzle-nav-start').disabled") is False

    # Flèche gauche du clavier : recule d'un coup.
    page.keyboard.press("ArrowLeft")
    page.wait_for_function(
        "() => document.getElementById('lichess-puzzle-nav-end').disabled === false", timeout=5000,
    )

    # Début (bouton) : revient à la position affichée par défaut.
    page.locator("#lichess-puzzle-nav-start").click()
    page.wait_for_function(
        "() => document.getElementById('lichess-puzzle-nav-start').disabled === true", timeout=5000,
    )


def _open_finales(page):
    """Menu → carte « Finales » (`#wrap-finales`, même mécanisme de clic que
    les autres cartes `data-action="menu_card_launch"` ci-dessus).

    Issue #535, point 2 : la carte n'a plus de case « Mode virtuel » — le
    serveur force désormais lui-même le mode virtuel pour ce mode, quel
    que soit l'état de l'échiquier (vérifié ici avec un échiquier simulé
    CONNECTÉ, purement côté client, pour s'assurer que ce clic ouvre
    toujours l'écran de choix plutôt que d'être refusé — l'ancien
    comportement, testé de façon déterministe côté Python par
    test_issue535_menu_virtuel.py, dépendait de la case pour forcer le
    mode virtuel)."""
    _go_menu(page)
    assert page.locator('#wrap-finales .menu-card-chk').count() == 0, (
        "la carte Finales ne doit plus avoir de case « Mode virtuel » (#535)"
    )
    page.locator('#wrap-finales .menu-card-head[data-mode="finales"]').click()
    page.wait_for_selector("#screen-finales", state="visible", timeout=5000)
    page.wait_for_function(
        "() => document.getElementById('finales-liste-finales').children.length > 0",
        timeout=5000,
    )


def _open_finales_onglets(page):
    """Issue #481, étape 2b : parcourt l'écran Finales (`app_finales.js`).
    Choisit la première entrée de la liste « Finales » (démarre directement
    la partie, pas de bouton « Démarrer »), joue le premier coup légal
    d'Alain par un vrai clic sur les deux cases de l'échiquier virtuel (même
    chemin que l'utilisateur réel, voir _virtMakeSquareClickHandler dans app.js),
    puis clique « Reprendre mon coup ». L'adversaire est un faux moteur
    (ALCHESS_FINALES_FAKE_ENGINE=1, posé par server_url ci-dessus) : jamais
    de vrai Stockfish. Retour au menu laissé au `finally` générique du test
    (_go_menu), qui fonctionne aussi depuis #screen-finale-playing (état actif,
    voir _ACTIVE_GAME_STATES côté serveur).

    Issue #482, correctifs après #481 : vérifie en plus, dans le MÊME
    scénario (une seule page/session, voir CLAUDE.md) —
    - la numérotation de l'historique quand les Noirs ouvrent ("1... Kd7"
      jamais "1. Kd7 Kd5") sur cette même entrée de départ ;
    - le coup d'Alain affiché AVANT la réponse du faux moteur (délai
      ALCHESS_FINALES_FAKE_ENGINE_DELAY_S posé par server_url ci-dessus),
      l'indicateur "réfléchit"/bouton "Reprendre mon coup" inactifs pendant
      ce temps, et un second coup envoyé pendant cette fenêtre (ici le même
      coup, pour reproduire exactement le défaut rapporté) silencieusement
      ignoré (jamais rejoué, jamais signalé illégal) ;
    - le message de coup illégal (socket "virtual_move_illegal"), affiché
      sans aucune erreur JavaScript (showToast n'existe pas — voir
      app.js) ;
    - la numérotation quand les Blancs ouvrent ("1. ..."), sur une entrée
      « Mats » où Alain (Blancs) a le trait dès le départ — état de base
      restauré avant le retour au menu (dernière étape du scénario).

    Issue #484 : « Hachures »/« Camps inversés » ont déménagé dans l'écran
    de la partie (#finale-playing-hachures/#finale-playing-camps-inverses,
    jamais plus dans l'écran de choix) — bascule chacune dans un sens puis
    dans l'autre avant le premier coup d'Alain. Le bouton « Choisir une
    autre finale » est cliqué pendant la réflexion du faux moteur retardé —
    arrête la partie puis affiche l'écran de choix, jamais le menu
    principal — et la finale « Mats » choisie juste après doit se lancer
    normalement (remplace l'ancien passage par _open_finales(page)/
    _go_menu). La garde de timing exacte (l'écran de choix n'apparaît pas
    AVANT la fin de la réflexion) est vérifiée séparément, de façon
    déterministe, côté Python (test_issue482_finales_reflexion.py).

    Issue #490, partie B (complète #489 — case « Montrer le coup que
    j'aurais dû jouer », jamais couverte en e2e jusqu'ici) :
    `_FakeEngine.evaluate_move` (core/game_manager_modes/finales.py)
    classe maintenant TOUJOURS "gaffe" le dernier coup d'Alain — vérifie,
    sur le premier coup joué plus haut, l'apparition de la case rouge
    (.finale-coup-du) et de la parenthèse dans la liste, leur masquage
    immédiat (purement local, sans requête serveur) quand la case
    #finale-playing-coup-du est décochée, et leur disparition après
    « Reprendre mon coup ». Jamais de vraie table Syzygy ni de vrai appel
    réseau Lichess ici (dossier isolé de ce test, branche "hors tables" de
    finale_coup_du.py) — le repli/la vraie DTM (#490, point A) sont testés
    séparément, de façon déterministe, côté Python
    (test_issue489_finale_coup_du.py/test_issue458_finale_tablebase.py).

    Issue #496, étape 4a (ajouté juste après la vérification de l'ordre du
    panneau, AVANT le premier coup d'Alain — `_coups_alain_joues` encore à
    0, donc aucune confirmation n'est demandée) : bascule en
    « Démonstration » (aucune recette PGN dans ce dossier isolé, source
    "stockfish" — même faux moteur que l'adversaire), avance d'un demi-coup
    (le faux moteur répond après le même délai que d'habitude), recule puis
    ravance (rejoue EXACTEMENT le même coup, sans recalcul), revient au
    début, puis « Jouer à partir d'ici » depuis cette position de départ —
    reconstruit une partie libre où l'adversaire rejoue aussitôt son
    ouverture, exactement comme au lancement initial un peu plus haut, sans
    aucun coup hérité (« Camps inversés » reste modifiable). L'échiquier
    virtuel n'est cliqué nulle part dans ce passage (point 11)."""
    # Choix direct d'une entrée — démarre la partie sans bouton « Démarrer ».
    page.locator("#finales-liste-finales > div").first.click()
    page.wait_for_selector("#screen-finale-playing", state="visible", timeout=10000)
    page.wait_for_function(
        "() => document.getElementById('finale-board').children.length > 0",
        timeout=10000,
    )

    # Issue #518, partie A, point 3 : les deux aides « Montrer le résultat »/
    # « Signaler mes erreurs » n'existent JAMAIS pour une finale de la
    # BIBLIOTHÈQUE ("id" présent dans l'entrée) — masquées ici, contrairement
    # au scénario `finale_np` (position posée/importée/tirée) ci-dessous.
    assert page.evaluate(
        "() => document.getElementById('finale-aide-montrer-resultat').style.display"
    ) == "none"
    assert page.evaluate(
        "() => document.getElementById('finale-aide-signaler-erreurs').style.display"
    ) == "none"

    # L'entrée de départ ("roi_pion_colonne_e") a le trait aux Noirs dans sa
    # FEN alors qu'Alain joue les Blancs — l'adversaire (faux moteur) répond
    # donc toujours en premier. Attendre que ce soit au tour d'Alain avant de
    # calculer son coup (sinon _chessInstance.moves() rendrait les coups de
    # l'adversaire).
    page.wait_for_function(
        "() => _chessInstance && _chessInstance.turn() === _finaleCampAlain",
        timeout=10000,
    )

    # Numérotation (#482, point C) : les Noirs ont déjà ouvert la partie
    # (coup unique affiché) — "1... <coup>", jamais "1. <coup>".
    premier_coup_affiche = page.evaluate(
        "() => document.getElementById('finale-moves-list').children[0].textContent"
    )
    assert premier_coup_affiche.startswith("1... "), premier_coup_affiche

    # Issue #487, point A (retouché #498) : disposition du panneau de haut
    # en bas — titre, messages, bouton Reprendre, coups, chacun dans la
    # carte "jeu" (.finale-card-jeu, à DROITE de l'échiquier depuis #498) —
    # vérifiée par la position RÉELLEMENT RENDUE (getBoundingClientRect),
    # pas seulement l'ordre du code HTML (déjà couvert côté Python,
    # test_issue487_finales_aides.py). "Camps inversés" vit désormais dans
    # une colonne séparée À GAUCHE de l'échiquier (.finale-col-left) :
    # comparer sa position verticale à celle des aides (toujours à droite,
    # sous la carte "jeu") n'aurait plus de sens, ces deux blocs n'étant
    # plus dans la même colonne. Issue #525, point 5 : "finale-messages"
    # (le conteneur, toujours rendu) remplace "finale-reflexion-indicator"
    # dans cette liste — l'indicateur partagé est désormais retiré du flux
    # par `display:none` quand inactif (plus de ligne réservée, voir
    # index.html/app_finales.js), son rect devient alors (0,0,0,0) et ne
    # peut plus servir à vérifier un ORDRE.
    tops_jeu = page.evaluate(
        """() => [
            'finale-playing-titre', 'finale-messages', 'finale-reprendre-btn',
            'finale-moves-list',
        ].map(id => document.getElementById(id).getBoundingClientRect().top)"""
    )
    assert tops_jeu == sorted(tops_jeu), f"ordre de la carte jeu inattendu : {tops_jeu}"
    tops_aides = page.evaluate(
        """() => [
            'finale-playing-hachures', 'finale-playing-indice', 'finale-playing-adversaire-varie',
        ].map(id => document.getElementById(id).getBoundingClientRect().top)"""
    )
    assert tops_aides == sorted(tops_aides), f"ordre des aides inattendu : {tops_aides}"
    left_x = page.evaluate(
        "() => document.getElementById('finale-playing-camps-inverses').getBoundingClientRect().left"
    )
    right_x = page.evaluate(
        "() => document.getElementById('finale-playing-hachures').getBoundingClientRect().left"
    )
    assert left_x < right_x, (
        "« Camps inversés » (colonne de gauche) devrait être à gauche des aides "
        f"(colonne de droite) : {left_x} >= {right_x}"
    )

    # Issue #507, points 9/11/12/13 : étape « Position au hasard » — testée
    # ICI aussi, AVANT le premier coup d'Alain (_coups_alain_joues encore à
    # 0, aucune confirmation demandée). L'entrée de départ a un "id" et une
    # catégorie "finale" (pas un mat) : l'étape est disponible, jamais
    # grisée. Le tirage lui-même (finale_hasard.py) est déjà vérifié côté
    # Python (test_issue458_finale_hasard.py/test_issue507_finale_position_
    # hasard.py) — ici, seule l'absence d'erreur JS/le câblage visuel
    # comptent (titre, case grisée, menu « Ligne » absent, les deux boutons).
    assert not page.locator("#finale-etape-position-hasard").is_disabled()
    titre_avant_hasard = page.evaluate(
        "() => document.getElementById('finale-playing-titre').textContent"
    )
    page.locator("#finale-etape-position-hasard").click()
    page.wait_for_function("() => _finaleEtape === 'position_hasard'", timeout=10000)
    titre_hasard = page.evaluate(
        "() => document.getElementById('finale-playing-titre').textContent"
    )
    assert titre_hasard != titre_avant_hasard, "le titre doit indiquer le tirage (point 13)"
    assert page.locator("#finale-playing-camps-inverses").is_disabled(), (
        "« Camps inversés » doit rester grisé à l'étape « Position au hasard » (point 12)"
    )
    assert page.locator("#finale-ligne-menu").is_hidden(), (
        "le menu « Ligne » ne doit jamais apparaître à cette étape (point 13)"
    )

    # « Autre position au hasard » : tire une position fraîche (fen différent).
    fen_avant_autre = page.evaluate("() => _chessInstance.fen()")
    page.locator("#finale-hasard-autre-btn").click()
    page.wait_for_function(
        "(fenAvant) => _chessInstance && _chessInstance.fen() !== fenAvant",
        arg=fen_avant_autre, timeout=10000,
    )
    # « Rejouer cette position » : reprend la même position (fen inchangé).
    fen_avant_rejouer = page.evaluate("() => _chessInstance.fen()")
    page.locator("#finale-hasard-rejouer-btn").click()
    page.wait_for_function("() => _finaleEtape === 'position_hasard'", timeout=10000)
    assert page.evaluate("() => _chessInstance.fen()") == fen_avant_rejouer

    # Retour à « Partie libre » (état attendu par la suite du scénario,
    # démonstration ci-dessous) — la position d'ORIGINE de la finale,
    # jamais celle tirée au hasard (point 13).
    page.locator("#finale-etape-partie-libre").click()
    page.wait_for_function("() => _finaleEtape === 'partie_libre'", timeout=10000)

    # Issue #496, étape 4a : étape d'entraînement / démonstration — testée
    # ICI, AVANT le premier coup d'Alain (_coups_alain_joues encore à 0,
    # donc aucune confirmation ne doit être demandée, voir
    # _finaleEtapeEnCoursNonTerminee dans app_finales.js). Aucune
    # recette PGN n'existe dans le dossier isolé de ce test (même remarque
    # que la bibliothèque, docstring ci-dessus) : "Démonstration" fait donc
    # jouer le faux moteur des deux camps (source "stockfish").
    assert page.evaluate("() => _finaleEtape") == "partie_libre"
    assert page.evaluate("() => document.getElementById('finale-demo-nav').style.display") == "none"
    assert page.evaluate("() => document.getElementById('finale-ligne-menu').style.display") == "none"
    coups_adversaire_ouverture = page.evaluate(
        "() => document.getElementById('finale-moves-list').children.length"
    )

    page.locator("#finale-etape-demonstration").click()
    page.wait_for_function("() => _finaleEtape === 'demonstration'", timeout=5000)
    assert page.evaluate("() => document.getElementById('finale-demo-nav').style.display") != "none"
    # La démonstration repart TOUJOURS de la position de DÉPART de la
    # finale (point 14) : liste vide, jamais les coups de la partie libre
    # quittée (ici l'ouverture de l'adversaire, pourtant déjà affichée).
    assert page.evaluate("() => document.getElementById('finale-moves-list').children.length") == 0
    # L'échiquier ne répond à aucun clic pendant une démonstration (point 11).
    assert not page.locator("#finale-demo-avancer-btn").is_disabled()
    assert page.locator("#finale-demo-reculer-btn").is_disabled()

    page.locator("#finale-demo-avancer-btn").click()
    page.wait_for_function(
        "() => document.getElementById('finale-moves-list').children.length === 1", timeout=10000,
    )
    page.wait_for_function(
        "() => document.getElementById('finale-reflexion-indicator').style.visibility === 'hidden'",
        timeout=5000,
    )
    premier_coup_demo = page.evaluate(
        "() => document.getElementById('finale-moves-list').children[0].textContent"
    )

    # Reculer puis avancer rejoue EXACTEMENT le même coup sans recalcul
    # (point 9, SessionDemo.avancer ne recalcule qu'à la frontière) — aucun
    # nouvel indicateur "réfléchit" ici (sinon le wait_for_function suivant,
    # sur un délai bien plus court que celui du faux moteur, échouerait).
    page.locator("#finale-demo-reculer-btn").click()
    page.wait_for_function("() => document.getElementById('finale-moves-list').children.length === 0", timeout=5000)
    page.locator("#finale-demo-avancer-btn").click()
    page.wait_for_function("() => document.getElementById('finale-moves-list').children.length === 1", timeout=5000)
    assert page.evaluate(
        "() => document.getElementById('finale-moves-list').children[0].textContent"
    ) == premier_coup_demo

    page.locator("#finale-demo-debut-btn").click()
    page.wait_for_function("() => document.getElementById('finale-moves-list').children.length === 0", timeout=5000)
    assert page.locator("#finale-demo-reculer-btn").is_disabled()

    # Issue #500, point 3 : aucune recette PGN n'existe dans le dossier
    # isolé de ce test (même remarque que plus haut) — les deux radios de
    # répétition sont donc grisées, avec la raison affichée dessous ; un
    # clic dessus reste sans effet (toujours en démonstration).
    assert page.locator("#finale-etape-repetition-guidee").is_disabled()
    assert page.locator("#finale-etape-repetition-sans-filet").is_disabled()
    assert page.evaluate(
        "() => document.getElementById('finale-etape-repetition-guidee-raison').style.display"
    ) != "none"
    assert page.evaluate(
        "() => document.getElementById('finale-etape-repetition-sans-filet-raison').style.display"
    ) != "none"

    # « Jouer à partir d'ici », depuis le DÉBUT de la démonstration (aucun
    # coup hérité, point 12) : reconstruit la partie libre depuis cette
    # même position de départ — l'adversaire (qui a le trait dans la FEN de
    # départ) rejoue alors immédiatement son ouverture, exactement comme au
    # lancement initial de cette même finale un peu plus haut.
    page.locator("#finale-demo-jouer-ici-btn").click()
    page.wait_for_function("() => _finaleEtape === 'partie_libre'", timeout=10000)
    page.wait_for_function(
        "(n) => document.getElementById('finale-moves-list').children.length === n",
        arg=coups_adversaire_ouverture, timeout=10000,
    )
    assert page.evaluate("() => document.getElementById('finale-demo-nav').style.display") == "none"
    # Aucun coup hérité ici (reprise depuis le tout début) : « Camps
    # inversés » reste modifiable, comme avant ce détour (point 15).
    assert not page.locator("#finale-playing-camps-inverses").is_disabled()

    # Place réservée à l'indicateur de réflexion (issue #487, point A) : sa
    # visibilité seule (visibility, jamais display) ne doit jamais déplacer
    # le bouton "Reprendre mon coup" sous lui.
    top_reprendre_avant = page.evaluate(
        "() => document.getElementById('finale-reprendre-btn').getBoundingClientRect().top"
    )

    # Issue #484 : « Hachures »/« Camps inversés », désormais dans l'écran
    # de la partie, actives toutes les deux tant qu'Alain n'a joué aucun
    # coup — bascule dans un sens puis dans l'autre, état de base restauré
    # (« Camps inversés » relance la finale depuis son départ : la liste
    # des coups se vide le temps de l'échange, puis se repeuple à
    # l'identique au retour, le faux moteur étant déterministe).
    assert page.locator("#finale-playing-hachures").is_checked()
    page.locator("#finale-playing-hachures").click()
    page.wait_for_function(
        "() => document.getElementById('finale-playing-hachures').checked === false",
        timeout=5000,
    )
    page.locator("#finale-playing-hachures").click()
    page.wait_for_function(
        "() => document.getElementById('finale-playing-hachures').checked === true",
        timeout=5000,
    )

    # Issue #525, point 1 : « ? » du panneau « Aides » — ici une finale de
    # la BIBLIOTHÈQUE (4 cases seulement, "Montrer le résultat"/"Signaler
    # mes erreurs" absentes, voir assertion plus haut) ; le scénario
    # `finale_np` ci-dessous couvre les 6 cases. Ferme toujours le modal
    # AVANT de poursuivre (sinon les clics suivants, dont les cases
    # d'Aides, ne pourraient plus atteindre l'écran en dessous).
    page.locator('[data-action="finale_aide_aides"]').click()
    page.wait_for_selector("#modal-overlay.open", timeout=5000)
    # Comparaison par clé traduite via t() (jamais un texte français en dur)
    # — ce test tourne dans la locale par défaut du navigateur (anglais,
    # voir i18n.js::DEFAULT_LOCALE), pas forcément le français.
    contenu_aide = page.evaluate("() => document.getElementById('modal-subtitle').innerHTML")
    assert page.evaluate("() => t('finales.hachures_label')") in contenu_aide
    assert page.evaluate("() => t('finales.montrer_resultat_label')") not in contenu_aide
    assert page.evaluate("() => t('finales.signaler_erreurs_label')") not in contenu_aide
    page.locator("#modal-confirm").click()
    page.wait_for_function(
        "() => !document.getElementById('modal-overlay').classList.contains('open')",
        timeout=5000,
    )

    assert not page.locator("#finale-playing-camps-inverses").is_checked()
    assert not page.locator("#finale-playing-camps-inverses").is_disabled()
    page.locator("#finale-playing-camps-inverses").click()
    page.wait_for_function(
        "() => document.getElementById('finale-moves-list').children.length === 0",
        timeout=5000,
    )
    # Issue #522, point 2 : Alain passe aux Noirs (« Camps inversés ») — les
    # noms ET les petits pions doivent suivre, y compris sans aucun
    # retournement manuel (corrige le bug pré-existant : pion toujours noir
    # en haut/blanc en bas, quel que soit le camp d'Alain). La FEN de départ
    # donne le trait aux Noirs : Alain (désormais Noirs) a donc la main dès
    # le départ, sans ouverture automatique de l'adversaire (liste toujours
    # vide, contrairement au retour à "Blancs" ci-dessous).
    page.wait_for_function("() => _finaleCampAlain === 'b'", timeout=5000)
    assert page.evaluate("() => document.getElementById('finale-moves-list').children.length") == 0
    assert page.evaluate(
        "() => document.getElementById('finale-player-bottom-pawn').textContent"
    ) == "♟"
    assert page.evaluate(
        "() => document.getElementById('finale-player-top-pawn').textContent"
    ) == "♙"
    assert page.evaluate(
        "() => document.getElementById('finale-player-bottom').textContent"
    ) == page.evaluate("() => t('finales.label.vous')")
    assert page.evaluate(
        "() => document.getElementById('finale-player-top').textContent"
    ) == page.evaluate("() => t('finales.label.ordinateur')")
    page.locator("#finale-playing-camps-inverses").click()
    page.wait_for_function(
        "() => document.getElementById('finale-moves-list').children.length === 1",
        timeout=5000,
    )
    assert page.evaluate(
        "() => document.getElementById('finale-moves-list').children[0].textContent"
    ).startswith("1... ")

    # Premier coup légal d'Alain, joué par un vrai clic sur les deux cases
    # (pas un appel direct à socket.emit) — même chemin que l'utilisateur.
    coups_avant = page.evaluate(
        "() => document.getElementById('finale-moves-list').children.length"
    )
    de, vers = page.evaluate(
        "() => { const m = _chessInstance.moves({verbose: true})[0]; "
        "return [_algToCoord(m.from), _algToCoord(m.to)]; }"
    )
    page.locator(f"#finale-sq-{de}").click()
    page.locator(f"#finale-sq-{vers}").click()

    # #482, point A : le coup d'Alain s'affiche tout de suite (liste des
    # coups déjà à jour), AVANT la réponse du faux moteur (retardée par
    # ALCHESS_FINALES_FAKE_ENGINE_DELAY_S) — indicateur "réfléchit" et
    # bouton "Reprendre mon coup" inactifs pendant ce temps.
    page.wait_for_function(
        "(n) => document.getElementById('finale-moves-list').children.length > n",
        arg=coups_avant, timeout=10000,
    )
    # Issue #512, point 8 : le dernier coup joué (ici celui d'Alain, AVANT
    # même la réponse du faux moteur) est surligné en jaune transparent sur
    # ses deux cases, et seulement ces deux-là.
    assert page.evaluate(
        "([de, vers]) => document.getElementById('finale-sq-' + de).classList.contains('finale-dernier-coup') "
        "&& document.getElementById('finale-sq-' + vers).classList.contains('finale-dernier-coup')",
        [de, vers],
    )
    assert page.evaluate(
        "() => document.querySelectorAll('#finale-board .finale-dernier-coup').length"
    ) == 2
    # Issue #487, point A : place réservée (visibility, jamais display) —
    # son apparition ne déplace plus jamais les boutons.
    page.wait_for_function(
        "() => document.getElementById('finale-reflexion-indicator').style.visibility === 'visible'",
        timeout=5000,
    )
    assert page.locator("#finale-reprendre-btn").is_disabled()
    top_reprendre_pendant = page.evaluate(
        "() => document.getElementById('finale-reprendre-btn').getBoundingClientRect().top"
    )
    assert top_reprendre_pendant == top_reprendre_avant, (
        f"le bouton 'Reprendre mon coup' a bougé pendant la réflexion : "
        f"{top_reprendre_avant} -> {top_reprendre_pendant}"
    )

    # Second coup envoyé pendant la réflexion (ici le même coup, pour
    # reproduire exactement le défaut rapporté : "e5d5 envoyé deux fois") —
    # doit être ignoré en silence : jamais rejoué, jamais signalé illégal.
    # "Reprendre mon coup" arrivant quand même (bouton inactif contourné ici
    # volontairement, via sendAction direct) doit, lui aussi, rester sans
    # effet (voir _handle_finale_action, core/game_manager_modes/finales.py).
    page.evaluate("(uci) => socket.emit('virtual_move', {uci: uci})", de + vers)
    page.evaluate("() => sendAction({type: 'finale_reprendre_coup'})")

    # Réponse du faux moteur : le trait revient à Alain, l'indicateur et le
    # bouton redeviennent actifs. Le nombre de coups retombe EXACTEMENT à
    # coups_avant + 2 (coup d'Alain + réponse) — jamais +3, ce qui prouverait
    # que le second coup envoyé ci-dessus a quand même été rejoué.
    page.wait_for_function(
        "(n) => document.getElementById('finale-moves-list').children.length === n",
        arg=coups_avant + 2, timeout=10000,
    )
    page.wait_for_function(
        "() => document.getElementById('finale-reflexion-indicator').style.visibility === 'hidden'",
        timeout=5000,
    )
    assert not page.locator("#finale-reprendre-btn").is_disabled()
    # Issue #512, point 8 : la réponse de l'ordinateur devient à son tour
    # le "dernier coup" surligné — jamais plus celui d'Alain, et toujours
    # exactement deux cases (jamais accumulées).
    assert not page.evaluate(
        "([de, vers]) => document.getElementById('finale-sq-' + de).classList.contains('finale-dernier-coup') "
        "&& document.getElementById('finale-sq-' + vers).classList.contains('finale-dernier-coup')",
        [de, vers],
    ), "le surlignage du dernier coup n'a pas suivi la réponse de l'ordinateur"
    assert page.evaluate(
        "() => document.querySelectorAll('#finale-board .finale-dernier-coup').length"
    ) == 2
    # Aucune fuite différée du coup/de la reprise ignorés ci-dessus : le
    # compte reste stable une fois la réponse retombée.
    page.wait_for_timeout(300)
    assert page.evaluate(
        "() => document.getElementById('finale-moves-list').children.length"
    ) == coups_avant + 2

    # Issue #490, partie B (complète #489) : « Montrer le coup que j'aurais
    # dû jouer » — le faux moteur (_FakeEngine.evaluate_move,
    # core/game_manager_modes/finales.py) classe maintenant TOUJOURS le
    # dernier coup d'Alain "gaffe", avec un autre coup légal comme "bon
    # coup" (dossier isolé de ce test : aucune vraie table Syzygy, branche
    # "hors tables" de finale_coup_du.py, jamais de requête réseau). Le
    # coup d'Alain (index coups_avant, juste avant la réponse du faux
    # moteur à coups_avant+1) doit porter la parenthèse, et les deux cases
    # du "bon coup" suggéré doivent être rouges sur l'échiquier
    # (.finale-coup-du, main.css).
    assert page.evaluate(
        "() => document.querySelectorAll('#finale-board .finale-coup-du').length"
    ) == 2
    texte_coup_alain = page.evaluate(
        "(i) => document.getElementById('finale-moves-list').children[i].textContent",
        coups_avant,
    )
    assert "(" in texte_coup_alain and ")" in texte_coup_alain, texte_coup_alain

    # Case décochée (#finale-playing-coup-du) : masquage immédiat, purement
    # local — la case rouge ET la parenthèse disparaissent SANS attendre le
    # serveur (finaleToggleCoupDu, app_finales.js).
    assert page.locator("#finale-playing-coup-du").is_checked()
    page.locator("#finale-playing-coup-du").click()
    assert page.evaluate(
        "() => document.querySelectorAll('#finale-board .finale-coup-du').length"
    ) == 0
    texte_apres_decoche = page.evaluate(
        "(i) => document.getElementById('finale-moves-list').children[i].textContent",
        coups_avant,
    )
    assert "(" not in texte_apres_decoche, texte_apres_decoche

    # Recochée : le dernier jugement connu redevient visible tout de suite,
    # sans nouveau coup (même mécanisme) — état de base restauré avant la
    # suite du scénario.
    page.locator("#finale-playing-coup-du").click()
    assert page.evaluate(
        "() => document.querySelectorAll('#finale-board .finale-coup-du').length"
    ) == 2

    # Issue #516, partie A : bouton « Copier » — actif dès qu'au moins un
    # coup est joué (ici coups_avant+2 coups déjà affichés, voir plus
    # haut), jamais avant (voir plus bas, scénario finale_np, pour le cas
    # "aucun coup" avec bouton grisé). Même mécanisme clipboard que
    # Laboratoire/retranscription (grant_permissions + clipboard.readText).
    # Le texte reçu doit être un PGN valide, reconstruit server-side par
    # python-chess (core/game_manager_modes/finales.py::
    # _construire_pgn_copie, jamais une lecture de l'écran) : relu ICI MÊME
    # par python-chess (chess.pgn.read_game), la position finale obtenue
    # doit retomber exactement sur celle affichée (_chessInstance.fen()).
    assert not page.locator("#finale-copier-btn").is_disabled()
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.evaluate("() => navigator.clipboard.writeText('')")
    page.locator("#finale-copier-btn").click()
    page.wait_for_function(
        "async () => (await navigator.clipboard.readText()).length > 0", timeout=5000,
    )
    pgn_copie = page.evaluate("() => navigator.clipboard.readText()")
    assert page.evaluate(
        "() => document.getElementById('toast').classList.contains('show') "
        "&& document.getElementById('toast').textContent === t('finales.playing.pgn_copie')"
    ), pgn_copie
    assert "e.p." not in pgn_copie, pgn_copie  # jamais la marque écran, voir san_ep()
    game_copie = chess.pgn.read_game(io.StringIO(pgn_copie))
    assert game_copie is not None, pgn_copie
    assert game_copie.headers["White"] == "Alain", pgn_copie  # Alain joue les Blancs ici
    assert game_copie.headers["Black"] == "Ordinateur", pgn_copie
    board_copie = game_copie.end().board()
    # Comparaison sur le placement des pièces + le trait seulement (jamais
    # la chaîne FEN entière) : chess.js (_chessInstance) et python-chess
    # n'ont aucune raison de formater identiquement le compteur de demi-
    # coups/les droits au roque absents, non pertinent ici.
    fen_affichee = page.evaluate("() => _chessInstance.fen()").split(" ")
    assert board_copie.board_fen() == fen_affichee[0], pgn_copie
    assert ("w" if board_copie.turn else "b") == fen_affichee[1], pgn_copie

    # Issue #505, point A : un "finale_etat" TARDIF pour la MÊME position
    # (fen inchangée — ex. le verdict d'un coup refusé en répétition
    # guidée, calculé en arrière-plan, voir _RepetitionVerdictCoordinator)
    # ne doit JAMAIS redessiner l'échiquier ni effacer un indice affiché —
    # seul un "finale_etat" dont le fen change doit le faire (voir
    # _finalePositionChangee, app_finales.js). Rejoue directement le
    # DERNIER évènement reçu (_finaleLastEtat, fen inchangé) via les
    # gestionnaires déjà enregistrés par socket.io-client (`socket.
    # listeners(...)`) — jamais `socket.emit` (le serveur ignorerait un
    # évènement qu'il n'a jamais émis) : reproduit le défaut EXACTEMENT
    # comme avant la correction (ce test échoue sans elle, les deux
    # marqueurs posés ci-dessous étant alors effacés par le second appel).
    page.evaluate(
        "() => { document.getElementById('finale-board').children[0]"
        ".classList.add('np-test-marker'); finaleMarkIndice('a2a3'); }"
    )
    assert page.evaluate(
        "() => document.querySelectorAll('#finale-board .finale-indice').length"
    ) == 2
    etat_identique = page.evaluate("() => _finaleLastEtat")
    page.evaluate(
        "(etat) => socket.listeners('finale_etat').forEach(h => h(etat))", etat_identique,
    )
    assert page.evaluate(
        "() => document.getElementById('finale-board').children[0].classList.contains('np-test-marker')"
    ), "un finale_etat tardif à fen inchangé a redessiné l'échiquier (point A, issue #505)"
    assert page.evaluate(
        "() => document.querySelectorAll('#finale-board .finale-indice').length"
    ) == 2, "un finale_etat tardif à fen inchangé a effacé l'indice affiché (point A, issue #505)"
    # Nettoyage de la classe de test — jamais laissée pour la suite du
    # scénario (qui redessine de toute façon l'échiquier au prochain coup).
    page.evaluate(
        "() => document.getElementById('finale-board').children[0].classList.remove('np-test-marker')"
    )
    finaleMarkIndice_reset = page.evaluate("() => { finaleMarkIndice(null); return true; }")
    assert finaleMarkIndice_reset

    # Issue #487, point B : « Indice » — décochée par défaut, effet
    # immédiat à la coche (le faux moteur, déterministe, répond après le
    # même délai que la réponse de l'adversaire) ; coup affiché en bleu
    # (.finale-indice) sur l'échiquier tant que c'est au trait d'Alain.
    assert not page.locator("#finale-playing-indice").is_checked()
    page.locator("#finale-playing-indice").click()
    page.wait_for_function(
        "() => document.querySelectorAll('#finale-board .finale-indice').length > 0",
        timeout=5000,
    )
    # Décochée : disparition immédiate, locale, sans attendre le serveur.
    page.locator("#finale-playing-indice").click()
    assert page.evaluate(
        "() => document.querySelectorAll('#finale-board .finale-indice').length"
    ) == 0

    # Issue #487, point C : « Défenses variées de l'adversaire » — cochée
    # par défaut, bascule sans erreur (le faux moteur de ce scénario n'a
    # pas de get_multipv : repli sur le coup déterministe habituel, déjà
    # vérifié côté Python — ici, seule l'interaction de la case compte).
    assert page.locator("#finale-playing-adversaire-varie").is_checked()
    page.locator("#finale-playing-adversaire-varie").click()
    page.wait_for_function(
        "() => document.getElementById('finale-playing-adversaire-varie').checked === false",
        timeout=5000,
    )
    page.locator("#finale-playing-adversaire-varie").click()
    page.wait_for_function(
        "() => document.getElementById('finale-playing-adversaire-varie').checked === true",
        timeout=5000,
    )

    # « Reprendre mon coup » — annule le coup d'Alain (et la réponse du faux
    # moteur), ramène la liste des coups à son état d'avant ce coup.
    # (`.btn-reprendre` est une classe de couleur partagée par de nombreux
    # boutons du site, non unique — scoper par l'attribut onclick dédié.)
    page.locator('#screen-finale-playing button[onclick="finaleReprendre()"]').click()
    page.wait_for_function(
        "(n) => document.getElementById('finale-moves-list').children.length === n",
        arg=coups_avant, timeout=10000,
    )
    # Issue #512, point 8 : le surlignage reste cohérent après « Reprendre
    # mon coup » (jamais plus les cases du coup annulé, jamais vide ni en
    # double, puisque l'adversaire a lui-même déjà ouvert la partie ici).
    assert not page.evaluate(
        "([de, vers]) => document.getElementById('finale-sq-' + de).classList.contains('finale-dernier-coup') "
        "&& document.getElementById('finale-sq-' + vers).classList.contains('finale-dernier-coup')",
        [de, vers],
    ), "le coup annulé par « Reprendre mon coup » est resté surligné"
    assert page.evaluate(
        "() => document.querySelectorAll('#finale-board .finale-dernier-coup').length"
    ) == 2
    # Issue #490, partie B : « Reprendre mon coup » efface aussi la trace
    # ET l'affichage courant du coup dû (finale_partie.py, même
    # comportement que ChessCoach — voir docs/contexte/finales.md, étape
    # 3b) — la case rouge disparaît (le coup lui-même a disparu de la
    # liste, voir l'assertion de longueur ci-dessus).
    assert page.evaluate(
        "() => document.querySelectorAll('#finale-board .finale-coup-du').length"
    ) == 0

    # Issue #522 : bouton « ⇅ » — retournement d'AFFICHAGE seul. On est ici
    # juste après « Reprendre mon coup » : au trait d'Alain (Blancs), aucun
    # retournement manuel encore appliqué. Recoche « Indice » (décochée plus
    # haut) pour disposer d'une marque déjà posée AVANT le retournement
    # (point 3) — les hachures de la case « Hachures » (cochée) sont, elles,
    # comparées mais pas nécessairement non vides selon l'entrée.
    page.locator("#finale-playing-indice").click()
    page.wait_for_function(
        "() => document.querySelectorAll('#finale-board .finale-indice').length > 0",
        timeout=5000,
    )
    # Les hachures n'existent pas forcément pour cette entrée précise (zone
    # interdite non applicable à cette position) : comparées quand même
    # (même vides des deux côtés, point 3 reste honnêtement vérifié), mais
    # seul l'indice (toujours présent ici, trait d'Alain) doit être non vide.
    hachures_avant = sorted(page.evaluate(
        "() => [...document.querySelectorAll('#finale-board .finale-hachure')].map(sq => sq.id)"
    ))
    indices_avant = sorted(page.evaluate(
        "() => [...document.querySelectorAll('#finale-board .finale-indice')].map(sq => sq.id)"
    ))
    assert indices_avant

    assert page.evaluate("() => _finaleManualFlip") is False
    assert page.evaluate("() => _finaleBoardFlipped") is False
    titre_flip_avant = page.locator("#finale-btn-flip").get_attribute("title")
    assert titre_flip_avant == page.evaluate("() => t('game.flip_noirs')")

    # Rien n'est envoyé au serveur par ce bouton (point 2) : le camp
    # d'Alain, le trait, la partie et « Camps inversés » restent inchangés —
    # vérifié en interceptant TOUT appel à `socket.emit` le temps du clic
    # (restauré juste après, jamais laissé en place pour la suite du
    # scénario).
    page.evaluate(
        "() => { window.__origEmit522 = socket.emit.bind(socket); window.__emits522 = []; "
        "socket.emit = (...a) => { window.__emits522.push(a[0]); return window.__origEmit522(...a); }; }"
    )
    camp_avant_flip = page.evaluate("() => _finaleCampAlain")
    fen_avant_flip = page.evaluate("() => _chessInstance.fen()")
    page.locator("#finale-btn-flip").click()
    assert page.evaluate("() => window.__emits522") == []
    page.evaluate("() => { socket.emit = window.__origEmit522; delete window.__origEmit522; delete window.__emits522; }")

    assert page.evaluate("() => _finaleManualFlip") is True
    assert page.evaluate("() => _finaleBoardFlipped") is True
    assert page.evaluate("() => _finaleCampAlain") == camp_avant_flip
    assert page.evaluate("() => _chessInstance.fen()") == fen_avant_flip
    assert not page.locator("#finale-playing-camps-inverses").is_checked()
    assert page.locator("#finale-btn-flip").get_attribute("title") == page.evaluate(
        "() => t('game.flip_blancs')"
    )
    # Alain (Blancs ici) passe en haut, avec ses noms ET son pion blanc —
    # l'Ordinateur descend avec son pion noir (point 2).
    assert page.evaluate(
        "() => document.getElementById('finale-player-top').textContent"
    ) == page.evaluate("() => t('finales.label.vous')")
    assert page.evaluate(
        "() => document.getElementById('finale-player-bottom').textContent"
    ) == page.evaluate("() => t('finales.label.ordinateur')")
    assert page.evaluate(
        "() => document.getElementById('finale-player-top-pawn').textContent"
    ) == "♙"
    assert page.evaluate(
        "() => document.getElementById('finale-player-bottom-pawn').textContent"
    ) == "♟"
    # Point 3 : hachures et indice toujours sur les MÊMES cases (coordonnée
    # absolue, jamais la position visuelle) après le retournement.
    assert sorted(page.evaluate(
        "() => [...document.querySelectorAll('#finale-board .finale-hachure')].map(sq => sq.id)"
    )) == hachures_avant
    assert sorted(page.evaluate(
        "() => [...document.querySelectorAll('#finale-board .finale-indice')].map(sq => sq.id)"
    )) == indices_avant

    # Un coup joué par un vrai clic SUR L'ÉCHIQUIER RETOURNÉ — les cases
    # portent toujours leur coordonnée absolue, un clic réel fonctionne donc
    # à l'identique, retourné ou non.
    coups_avant_flip = page.evaluate(
        "() => document.getElementById('finale-moves-list').children.length"
    )
    de_flip, vers_flip = page.evaluate(
        "() => { const m = _chessInstance.moves({verbose: true})[0]; "
        "return [_algToCoord(m.from), _algToCoord(m.to)]; }"
    )
    page.locator(f"#finale-sq-{de_flip}").click()
    page.locator(f"#finale-sq-{vers_flip}").click()
    page.wait_for_function(
        "(n) => document.getElementById('finale-moves-list').children.length > n",
        arg=coups_avant_flip, timeout=10000,
    )
    # Réponse de l'ordinateur : l'orientation est gardée (point 4).
    page.wait_for_function(
        "(n) => document.getElementById('finale-moves-list').children.length === n",
        arg=coups_avant_flip + 2, timeout=10000,
    )
    assert page.evaluate("() => _finaleBoardFlipped") is True
    assert page.evaluate("() => _finaleManualFlip") is True
    dernier_coup_avant = sorted(page.evaluate(
        "() => [...document.querySelectorAll('#finale-board .finale-dernier-coup')].map(sq => sq.id)"
    ))
    coup_du_avant = sorted(page.evaluate(
        "() => [...document.querySelectorAll('#finale-board .finale-coup-du')].map(sq => sq.id)"
    ))
    assert dernier_coup_avant and coup_du_avant

    # Une pièce sélectionnée au moment du clic doit être annulée proprement
    # (point 3) — jamais de marque ni de sélection fantôme. Combine ce
    # contrôle avec le retournement RETOUR (second clic sur le bouton) : les
    # marques « dernier coup »/« coup dû » posées ci-dessus doivent, elles
    # aussi, survivre à ce second retournement.
    de_sel, _ = page.evaluate(
        "() => { const m = _chessInstance.moves({verbose: true})[0]; "
        "return [_algToCoord(m.from), _algToCoord(m.to)]; }"
    )
    page.locator(f"#finale-sq-{de_sel}").click()
    assert page.evaluate("() => _virtSelected") is not None
    page.locator("#finale-btn-flip").click()
    assert page.evaluate("() => _virtSelected") is None
    assert page.evaluate(
        "() => document.querySelectorAll('#finale-board .virt-selected, "
        "#finale-board .virt-legal, #finale-board .virt-legal-capture').length"
    ) == 0
    assert page.evaluate("() => _finaleManualFlip") is False
    assert page.evaluate("() => _finaleBoardFlipped") is False
    assert sorted(page.evaluate(
        "() => [...document.querySelectorAll('#finale-board .finale-dernier-coup')].map(sq => sq.id)"
    )) == dernier_coup_avant
    assert sorted(page.evaluate(
        "() => [...document.querySelectorAll('#finale-board .finale-coup-du')].map(sq => sq.id)"
    )) == coup_du_avant

    # « Reprendre mon coup » — l'orientation (ici redevenue normale) est
    # gardée (point 4), annule le coup joué sur l'échiquier retourné ci-dessus
    # pour rendre la main au reste du scénario dans le même état qu'avant ce
    # passage.
    page.locator('#screen-finale-playing button[onclick="finaleReprendre()"]').click()
    page.wait_for_function(
        "(n) => document.getElementById('finale-moves-list').children.length === n",
        arg=coups_avant_flip, timeout=10000,
    )
    assert page.evaluate("() => _finaleManualFlip") is False
    assert page.evaluate("() => _finaleBoardFlipped") is False

    # Changement d'étape — l'orientation est gardée (point 4) dans les deux
    # sens. Des coups ont déjà été joués : confirmation nécessaire
    # (_finaleEtapeEnCoursNonTerminee), acceptée le temps de ces deux clics.
    def _accepter_dialogue_522(dialog):
        dialog.accept()
    page.on("dialog", _accepter_dialogue_522)
    try:
        page.locator("#finale-etape-demonstration").click()
        page.wait_for_function("() => _finaleEtape === 'demonstration'", timeout=10000)
        assert page.evaluate("() => _finaleManualFlip") is False
        assert page.evaluate("() => _finaleBoardFlipped") is False
        page.locator("#finale-etape-partie-libre").click()
        page.wait_for_function("() => _finaleEtape === 'partie_libre'", timeout=10000)
        assert page.evaluate("() => _finaleManualFlip") is False
        assert page.evaluate("() => _finaleBoardFlipped") is False
    finally:
        page.remove_listener("dialog", _accepter_dialogue_522)
    page.wait_for_function(
        "() => _chessInstance && _chessInstance.turn() === _finaleCampAlain",
        timeout=10000,
    )

    # #482, point B : message de coup illégal — déclenché directement (un
    # clic réel sur l'échiquier ne propose jamais une destination illégale),
    # jamais "showToast" (inexistant, voir app.js) : ni erreur JS (vérifié
    # par le test générique ci-dessous), ni blocage, texte traduit affiché.
    # "a2a3" (jamais "a1a1", UCI invalide pour python-chess : from==to n'est
    # accepté que sous la forme "0000") : syntaxiquement valide, mais jamais
    # un coup légal dans les positions roi/pion de ce scénario.
    page.evaluate("() => socket.emit('virtual_move', {uci: 'a2a3'})")
    page.wait_for_function(
        "() => document.getElementById('toast').classList.contains('show') "
        "&& document.getElementById('toast').textContent.includes('a2a3')",
        timeout=5000,
    )

    # Issue #484, bouton « Choisir une autre finale » : un nouveau coup
    # (même fenêtre de réflexion retardée que ci-dessus), puis clic sur ce
    # bouton PENDANT la réflexion — le fil s'arrête proprement (fils et
    # moteur fermés) puis affiche l'écran de choix, jamais de passage
    # visible par le menu principal (la garde de timing exacte — l'écran de
    # choix n'apparaît pas AVANT la fin de la réflexion — est déjà vérifiée
    # de façon déterministe côté Python, moteur bloqué sur un évènement :
    # test_issue482_finales_reflexion.py::
    # test_finale_autre_finale_pendant_reflexion_puis_relance_immediate).
    de3, vers3 = page.evaluate(
        "() => { const m = _chessInstance.moves({verbose: true})[0]; "
        "return [_algToCoord(m.from), _algToCoord(m.to)]; }"
    )
    page.locator(f"#finale-sq-{de3}").click()
    page.locator(f"#finale-sq-{vers3}").click()
    page.wait_for_function(
        "() => document.getElementById('finale-reflexion-indicator').style.visibility === 'visible'",
        timeout=5000,
    )

    # Issue #522, point 4 : un retournement manuel actif ne doit PAS
    # survivre au choix d'une autre finale (seuls ce choix et un
    # rechargement de page réinitialisent l'orientation — jamais un simple
    # changement d'étape, déjà vérifié plus haut).
    page.locator("#finale-btn-flip").click()
    assert page.evaluate("() => _finaleManualFlip") is True

    page.locator('#screen-finale-playing button[onclick="finaleChoisirAutre()"]').click()
    page.wait_for_selector("#screen-finales", state="visible", timeout=10000)

    # Lancer aussitôt une autre finale doit fonctionner — numérotation
    # (#482, point C) côté Blancs : nouvelle partie, sur une entrée où
    # Alain (Blancs) a le trait dès le départ ("— Mats —", premier mat
    # fourni) — termine le scénario sur cet état de base (Alain aux Blancs,
    # aucun camp inversé) avant le retour au menu.
    page.wait_for_function(
        "() => document.getElementById('finales-liste-mats').children.length > 0",
        timeout=5000,
    )
    page.locator("#finales-liste-mats > div").first.click()
    page.wait_for_selector("#screen-finale-playing", state="visible", timeout=10000)
    page.wait_for_function(
        "() => _chessInstance && _chessInstance.turn() === _finaleCampAlain",
        timeout=10000,
    )
    # Issue #522, point 4 : orientation normale restaurée par le choix de
    # cette nouvelle finale (jamais conservée depuis la finale précédente).
    assert page.evaluate("() => _finaleManualFlip") is False
    assert page.evaluate("() => _finaleBoardFlipped") is False
    de2, vers2 = page.evaluate(
        "() => { const m = _chessInstance.moves({verbose: true})[0]; "
        "return [_algToCoord(m.from), _algToCoord(m.to)]; }"
    )
    page.locator(f"#finale-sq-{de2}").click()
    page.locator(f"#finale-sq-{vers2}").click()
    page.wait_for_function(
        "() => document.getElementById('finale-moves-list').children.length > 0",
        timeout=10000,
    )
    premier_coup_blancs = page.evaluate(
        "() => document.getElementById('finale-moves-list').children[0].textContent"
    )
    assert premier_coup_blancs.startswith("1. ") and not premier_coup_blancs.startswith("1... "), premier_coup_blancs


def _open_finale_np(page):
    """Menu → Finales → « Nouvelle position » (issue #505, étape 5a) — même
    point d'entrée que _open_finales (carte « Finales »), puis clic sur le
    bouton dédié (`#screen-finales`)."""
    _open_finales(page)
    page.locator('[data-action="send_mode"][data-mode="finale_np"]').click()
    page.wait_for_selector("#screen-finale-np", state="visible", timeout=5000)


def _open_finale_np_onglets(page):
    """Parcourt l'écran « Nouvelle position » (app_finale_np.js) de bout en
    bout : écran vide, placer les pièces (éditeur partagé réutilisé tel
    quel), réglages « Je joue »/« Trait » (point 6), verdict informatif
    (point 7/8, faux moteur — jamais de vraie table/requête réseau : la
    position initiale a 32 pièces, largement au-dessus de MAX_PIECES_TOTAL
    = 7, voir finale_tablebase.py), enregistrement + doublon (point 13),
    import PGN avec une partie illisible parmi les valides (point 4), une
    partie réduite à un en-tête FEN sans coup (point 5), navigation, puis
    lancement de la partie (point 10/11) et persistance en session
    (point 12). Étend aussi, sur les entrées « Test e2e #505 » enregistrées
    ici (issue #518 ✏️/🗑, puis issue #526 panneau « Recettes » 📖 : ajout
    par texte collé avec un refus de doublon, suppression, badge/panneau
    mis à jour sans rechargement, fermeture propre via « ← Retour »)."""
    # 1. Écran vide au premier passage de cette session de test.
    assert page.evaluate(
        "() => document.getElementById('finale-np-position-panel').style.display"
    ) == "none"

    # 2. « Placer les pièces » — éditeur partagé (app_position_editor.js,
    #    jamais modifié dans son comportement pour Labo/retranscription,
    #    voir le scénario "position_editor" ci-dessus), position initiale
    #    par défaut appliquée telle quelle.
    page.locator('[data-action="finale_np_placer_pieces"]').click()
    page.wait_for_selector("#pe-overlay.open", timeout=5000)
    page.locator('[data-action="pe_apply"]').click()
    page.wait_for_function(
        "() => document.getElementById('finale-np-position-panel').style.display !== 'none'",
        timeout=5000,
    )
    assert page.evaluate("() => document.getElementById('finale-np-board').children.length") == 64

    # Verdict informatif (point 7/8) : "en calcul" d'abord, remplacé par
    # l'estimation du faux moteur sans bloquer l'écran.
    page.wait_for_function(
        "() => { const el = document.getElementById('finale-np-verdict'); "
        "return el.textContent && el.textContent !== t('finales.np.verdict.calcul'); }",
        timeout=5000,
    )
    assert page.evaluate("() => document.getElementById('finale-np-verdict').textContent") != ""

    # Issue #512, point 1/2 : ouvrir/fermer le panneau de tirage masque la
    # position posée pendant que c'est ouvert, sans jamais effacer le
    # verdict déjà reçu (qui ne devait plus se remettre à "calcul en
    # cours" à chaque rendu local, bug signalé par Alain après essais).
    verdict_avant = page.evaluate("() => document.getElementById('finale-np-verdict').textContent")
    page.locator('[data-action="finale_np_ouvrir_tirage"]').click()
    page.wait_for_selector("#finale-np-tirage-panel", state="visible", timeout=5000)
    assert page.evaluate(
        "() => document.getElementById('finale-np-position-panel').style.display"
    ) == "none", "la position posée aurait dû être masquée pendant que le panneau de tirage est ouvert"
    page.locator('[data-action="finale_np_annuler_tirage"]').click()
    page.wait_for_function(
        "() => document.getElementById('finale-np-position-panel').style.display !== 'none'", timeout=5000,
    )
    assert page.evaluate("() => document.getElementById('finale-np-verdict').textContent") == verdict_avant, (
        "le verdict déjà reçu n'aurait pas dû être effacé par l'ouverture/fermeture du panneau de tirage"
    )

    # 3. « Je joue »/« Trait » (issue #512, point 4) : « Je joue » entraîne
    #    TOUJOURS « Trait » avec lui, même après qu'Alain a lui-même modifié
    #    le trait juste avant — jamais l'inverse.
    page.locator('[data-action="finale_np_camp"][data-camp="blancs"]').click()
    page.wait_for_function("() => _npData && _npData.camp_alain === 'blancs'", timeout=5000)
    assert page.evaluate("() => _npData.trait") == "blancs"
    page.locator('[data-action="finale_np_trait"][data-trait="noirs"]').click()
    page.wait_for_function("() => _npData && _npData.trait === 'noirs'", timeout=5000)
    assert page.evaluate("() => _npData.camp_alain") == "blancs", "« Trait » ne doit jamais changer « Je joue »"
    # « Je joue » reprend la main sur le trait MÊME après qu'Alain l'a
    # lui-même modifié juste avant (ligne ci-dessus) — jamais figé une fois
    # "touché", contrairement au comportement d'avant cette issue.
    page.locator('[data-action="finale_np_camp"][data-camp="noirs"]').click()
    page.wait_for_function("() => _npData && _npData.camp_alain === 'noirs'", timeout=5000)
    assert page.evaluate("() => _npData.trait") == "noirs"
    page.locator('[data-action="finale_np_camp"][data-camp="blancs"]').click()
    page.wait_for_function("() => _npData && _npData.camp_alain === 'blancs'", timeout=5000)
    assert page.evaluate("() => _npData.trait") == "blancs", "« Je joue » aurait dû entraîner le trait avec lui"

    # 4. Enregistrement (point 13) — « Finales » d'abord, puis un doublon
    #    EXACT (même position/trait, même liste) signalé avant écriture.
    page.locator('[data-action="finale_np_ouvrir_enregistrer"]').click()
    page.wait_for_selector("#finale-np-save-panel", state="visible", timeout=5000)
    page.fill("#finale-np-save-nom", "Test e2e #505")
    page.locator('[data-action="finale_np_save_confirmer"]').click()
    page.wait_for_function(
        "() => document.getElementById('toast').classList.contains('show') "
        "&& document.getElementById('toast').textContent.includes('Test e2e #505')",
        timeout=5000,
    )
    page.locator('[data-action="finale_np_ouvrir_enregistrer"]').click()
    page.fill("#finale-np-save-nom", "Test e2e #505 bis")

    def _accepter_dialogue(dialog):
        dialog.accept()
    page.on("dialog", _accepter_dialogue)
    try:
        page.locator('[data-action="finale_np_save_confirmer"]').click()
        page.wait_for_function(
            "() => document.getElementById('toast').classList.contains('show') "
            "&& document.getElementById('toast').textContent.includes('Test e2e #505 bis')",
            timeout=5000,
        )
    finally:
        page.remove_listener("dialog", _accepter_dialogue)

    # 5. Import PGN (points 4/5) : une partie valide, une réduite à un
    #    en-tête FEN sans aucun coup, une illisible — signalée sans
    #    bloquer les deux autres.
    page.locator('[data-action="finale_np_ouvrir_import"]').click()
    page.wait_for_selector("#finale-np-import-panel", state="visible", timeout=5000)
    pgn_texte = (
        '[Event "Partie valide"]\n[White "A"]\n[Black "B"]\n\n1. e4 e5 2. Nf3 Nc6 *\n\n'
        '[Event "Position seule"]\n[SetUp "1"]\n'
        '[FEN "8/8/8/4k3/8/8/4K3/4R3 w - - 0 1"]\n\n*\n\n'
        '[Event "Partie illisible"]\n\n1. e4 e5 2. Nf6 *\n'
    )
    page.fill("#finale-np-import-textarea", pgn_texte)
    page.locator('[data-action="finale_np_analyser_texte"]').click()
    page.wait_for_function("() => (_npData.parties || []).length === 3", timeout=5000)
    assert page.evaluate("() => _npData.parties[0].valide") is True
    assert page.evaluate("() => _npData.parties[1].valide") is True
    assert page.evaluate("() => _npData.parties[1].nb_coups") == 0
    assert page.evaluate("() => _npData.parties[2].valide") is False

    # Choix de la première partie — position de départ par défaut : la FIN
    # de la partie (choix fait par CCL, l'issue laissait le doute, voir
    # core/game_manager_modes/finale_np.py::finale_np_choisir_partie).
    page.locator("#finale-np-parties-liste .finale-np-partie-row").nth(0).click()
    page.wait_for_function("() => _npData && _npData.source === 'importee'", timeout=5000)
    assert page.evaluate("() => _npData.ply") == 4
    assert page.evaluate("() => _npData.trait_modifiable") is False

    # Navigation (point 5) : début, avancer, clic sur un coup, fin.
    page.locator("#finale-np-nav-debut").click()
    page.wait_for_function("() => _npData.ply === 0", timeout=5000)
    page.locator("#finale-np-nav-avancer").click()
    page.wait_for_function("() => _npData.ply === 1", timeout=5000)
    page.locator("#finale-np-moves-list span").nth(2).click()
    page.wait_for_function("() => _npData.ply === 3", timeout=5000)
    page.locator("#finale-np-nav-fin").click()
    page.wait_for_function("() => _npData.ply === 4", timeout=5000)

    # Issue #516, point 6 : après un « redémarrage » simulé (page.reload()
    # interdit ici — une seconde session socket.io, voir test_issue439 et
    # CLAUDE.md — seul `_npImportOverride` revient à `null`, sa valeur
    # initiale à un vrai chargement de page) : l'état RÉEL du serveur est
    # rejoué via le MÊME évènement que la reconnexion (server.py::
    # on_connect, branche "finale_np", `emit("app_state", {"state":
    # "finale_np", **finale_np.etat_ecran()})`) — ici `_npData` lui-même,
    # déjà synchronisé avec ce même état serveur. La partie déjà choisie
    # (`_npData.partie_index` non nul) doit rester affichée — jamais le
    # panneau d'import qui la masquerait (avant le correctif,
    # `_npData.parties` restant rempli après un choix, ce panneau se
    # rouvrait à tort).
    page.evaluate(
        "() => { _npImportOverride = null; "
        "const data = Object.assign({}, _npData, {state: 'finale_np'}); "
        "socket.listeners('app_state').forEach(h => h(data)); }"
    )
    assert page.evaluate(
        "() => document.getElementById('finale-np-import-panel').style.display"
    ) == "none"
    assert page.evaluate(
        "() => document.getElementById('finale-np-position-panel').style.display"
    ) != "none"

    # 6. « Jouer cette position » (point 10/11) : lancée SANS l'enregistrer,
    #    nom "Position importée" (data.nom_key, jamais data.nom) — fait
    #    AVANT le test de position illégale ci-dessous, qui repose à la
    #    main et efface donc volontairement la liste de parties importées
    #    côté serveur (finale_np_poser_fen, voir sa docstring).
    page.locator('[data-action="finale_np_jouer_click"]').click()
    page.wait_for_selector("#screen-finale-playing", state="visible", timeout=10000)
    titre_attendu = page.evaluate("() => t('finales.np.nom_importee')")
    assert page.evaluate(
        "() => document.getElementById('finale-playing-titre').textContent"
    ) == titre_attendu

    # Issue #518, partie A, points 1/2 : « Montrer le résultat »/« Signaler
    # mes erreurs » — ici une position SANS "id" (posée/importée, voir
    # finale_np.launch_finale_posee), donc les deux cases doivent être
    # visibles (jamais pour une finale de la bibliothèque, voir plus haut
    # dans ce même scénario, _open_finales_onglets). « Montrer le résultat »
    # cochée par défaut, « Signaler mes erreurs » décochée — ni l'une ni
    # l'autre grisée ici (l'étape initiale est "partie_libre", aucune
    # recette PGN dans le dossier isolé de ce test, même remarque que
    # plus haut).
    assert page.evaluate(
        "() => document.getElementById('finale-aide-montrer-resultat').style.display"
    ) != "none"
    assert page.evaluate(
        "() => document.getElementById('finale-aide-signaler-erreurs').style.display"
    ) != "none"
    assert page.locator("#finale-playing-montrer-resultat").is_checked()
    assert not page.locator("#finale-playing-signaler-erreurs").is_checked()
    assert not page.locator("#finale-playing-signaler-erreurs").is_disabled()

    # Issue #525, point 1 : « ? » du panneau « Aides » — ici une position
    # posée/importée (6 cases, "Montrer le résultat"/"Signaler mes erreurs"
    # EN PLUS des 4 de base, contrairement à _open_finales_onglets
    # ci-dessus) ; échoue avec la disposition d'avant cette issue (6 cases
    # listées sous chacune leur description, jamais derrière un « ? »).
    page.locator('[data-action="finale_aide_aides"]').click()
    page.wait_for_selector("#modal-overlay.open", timeout=5000)
    contenu_aide = page.evaluate("() => document.getElementById('modal-subtitle').innerHTML")
    assert page.evaluate("() => t('finales.hachures_label')") in contenu_aide
    assert page.evaluate("() => t('finales.montrer_resultat_label')") in contenu_aide
    assert page.evaluate("() => t('finales.signaler_erreurs_label')") in contenu_aide
    page.locator("#modal-confirm").click()
    page.wait_for_function(
        "() => !document.getElementById('modal-overlay').classList.contains('open')",
        timeout=5000,
    )

    # Décocher « Montrer le résultat » : effet immédiat, purement local
    # (aucun flash du résultat avant de le masquer, voir
    # app_finales.js::_finaleTitreAvecResultat) — le titre perd son éventuel
    # suffixe de résultat. Ici, position à 32 pièces (hors tables) ET faux
    # moteur sans `evaluate()` (ALCHESS_FINALES_FAKE_ENGINE, voir
    # core/game_manager_modes/finales.py::_build_jouer_fn) : le résultat
    # reste "inconnu" (finale_verdict_estime.TYPE_INCONNU), donc le titre ne
    # change pas visuellement dans ce cas précis — seule l'absence
    # d'erreur JS/le câblage de la case comptent ici (le texte AVEC
    # résultat, lui, est déjà vérifié côté Python,
    # test_issue518_finales_resultat_erreurs.py).
    page.locator("#finale-playing-montrer-resultat").click()
    page.wait_for_function(
        "() => document.getElementById('finale-playing-montrer-resultat').checked === false",
        timeout=5000,
    )
    page.locator("#finale-playing-montrer-resultat").click()
    page.wait_for_function(
        "() => document.getElementById('finale-playing-montrer-resultat').checked === true",
        timeout=5000,
    )

    # « Signaler mes erreurs » : cochée, un coup légal d'Alain (faux moteur
    # sans `evaluate()`, voir plus haut — le jugement en arrière-plan reste
    # donc toujours `None`, jamais de bannière) ne doit provoquer aucune
    # erreur JS ; la bannière reste masquée.
    page.locator("#finale-playing-signaler-erreurs").click()
    page.wait_for_function(
        "() => document.getElementById('finale-playing-signaler-erreurs').checked === true",
        timeout=5000,
    )
    page.wait_for_function(
        "() => _chessInstance && _chessInstance.turn() === _finaleCampAlain",
        timeout=10000,
    )
    de_np, vers_np = page.evaluate(
        "() => { const m = _chessInstance.moves({verbose: true})[0]; "
        "return [_algToCoord(m.from), _algToCoord(m.to)]; }"
    )
    page.locator(f"#finale-sq-{de_np}").click()
    page.locator(f"#finale-sq-{vers_np}").click()
    page.wait_for_function(
        "() => document.getElementById('finale-moves-list').children.length > 0",
        timeout=10000,
    )
    assert page.evaluate(
        "() => document.getElementById('finale-erreur-signalee').style.display"
    ) == "none"
    page.locator("#finale-playing-signaler-erreurs").click()
    page.wait_for_function(
        "() => document.getElementById('finale-playing-signaler-erreurs').checked === false",
        timeout=5000,
    )

    # 7. Persistance en session (point 12) : « Choisir une autre finale »
    #    (retour aux listes), puis réouverture de « Nouvelle position » —
    #    la même position importée doit encore être là.
    page.locator('#screen-finale-playing button[onclick="finaleChoisirAutre()"]').click()
    page.wait_for_selector("#screen-finales", state="visible", timeout=5000)

    # Issue #518, partie B, points 4/5/6 : ✏️/🗑 sur les deux entrées
    # D'ALAIN enregistrées plus haut (étape 4, "Test e2e #505"/"Test e2e
    # #505 bis") — jamais sur une entrée FOURNIE (première ligne de la
    # liste, toujours présente, voir _SEED_FINALES). Renomme la première,
    # supprime la seconde (confirmation avec son nom, « Annuler » par
    # défaut — vérifié par le focus, jamais cliqué ici) ; un clic sur l'un
    # de ces deux boutons ne doit jamais lancer la finale (stopPropagation,
    # voir app_finales.js::_finaleEntryRow).
    # Issue #526 : le bouton 📖 « Recettes » est désormais présent sur
    # TOUTE entrée, y compris les FOURNIE (une seule, inconditionnelle,
    # jamais ✏️/🗑 sur celles-ci).
    premiere_ligne = page.locator("#finales-liste-finales > div").first
    assert premiere_ligne.locator("button").count() == 1, (
        "une entrée FOURNIE ne doit avoir que le bouton 📖, jamais ✏️/🗑"
    )
    # Deux lignes voisines partagent le même préfixe ("Test e2e #505" est
    # un préfixe de "Test e2e #505 bis") : chacune est retrouvée par le
    # texte EXACT de son nom (premier <span>), jamais par un simple
    # "contains" (has_text), qui matcherait les deux à la fois.
    ligne_renommer = page.locator("#finales-liste-finales > div").filter(
        has=page.locator("span", has_text=re.compile(r"^Test e2e #505$")),
    )
    ligne_supprimer = page.locator("#finales-liste-finales > div").filter(
        has=page.locator("span", has_text=re.compile(r"^Test e2e #505 bis$")),
    )
    # 3 boutons désormais : 📖 (index 0, issue #526), ✏️ (index 1), 🗑 (index 2).
    assert ligne_renommer.locator("button").count() == 3
    assert ligne_supprimer.locator("button").count() == 3

    ligne_renommer.locator("button").nth(1).click()
    page.wait_for_selector("#finale-gestion-renommer-panel", state="visible", timeout=5000)
    # Le clic n'a jamais lancé la finale (resté sur l'écran de choix).
    assert page.locator("#screen-finales").is_visible()
    page.fill("#finale-gestion-renommer-nom", "Test e2e #505 renommé")
    page.locator('button[onclick="finaleGestionRenommerConfirmer()"]').click()
    try:
        page.wait_for_function(
            """() => Array.from(document.querySelectorAll('#finales-liste-finales > div > span'))
                .some(el => el.textContent === 'Test e2e #505 renommé')""",
            timeout=5000,
        )
    except Exception:
        print("DEBUG noms:", page.evaluate(
            "() => Array.from(document.querySelectorAll('#finales-liste-finales > div > span')).map(e=>e.textContent)"
        ))
        print("DEBUG toast:", page.evaluate("() => document.getElementById('toast').textContent"))
        print("DEBUG editId:", page.evaluate("() => _finaleGestionEditId"))
        print("DEBUG panel display:", page.evaluate("() => document.getElementById('finale-gestion-renommer-panel').style.display"))
        raise
    assert page.evaluate(
        "() => document.getElementById('finale-gestion-renommer-panel').style.display"
    ) == "none"

    ligne_supprimer = page.locator("#finales-liste-finales > div").filter(
        has=page.locator("span", has_text=re.compile(r"^Test e2e #505 bis$")),
    )
    ligne_supprimer.locator("button").nth(2).click()
    page.wait_for_selector("#modal-overlay.open", timeout=5000)
    # « Annuler » par défaut (point 6) : le focus doit être posé dessus,
    # jamais sur « Confirmer » — un simple Entrée ne doit donc jamais
    # supprimer la position.
    assert page.evaluate("() => document.activeElement && document.activeElement.id") == "modal-cancel"
    page.locator("#modal-confirm").click()
    page.wait_for_function(
        """() => !document.getElementById('modal-overlay').classList.contains('open')
            && !Array.from(document.querySelectorAll('#finales-liste-finales > div > span'))
                .some(el => el.textContent === 'Test e2e #505 bis')""",
        timeout=5000,
    )

    # Issue #526 : panneau « Recettes » sur l'entrée encore présente
    # ("Test e2e #505 renommé" — "Test e2e #505 bis" vient d'être
    # supprimée ci-dessus). Un texte collé avec une ligne valide et un
    # doublon EXACT (mêmes coups) dans le même texte : un refus visible
    # sans bloquer l'ajout de l'autre ; suppression de la recette ajoutée ;
    # badge 📖 et panneau mis à jour sans recharger la page (point D.14) ;
    # « ← Retour » referme et vide tout proprement pour la prochaine
    # ouverture.
    ligne_recettes = page.locator("#finales-liste-finales > div").filter(
        has=page.locator("span", has_text=re.compile(r"^Test e2e #505 renommé$")),
    )
    btn_recettes = ligne_recettes.locator("button").first
    assert btn_recettes.text_content().strip() == "📖 0"
    btn_recettes.click()
    # Le clic n'a jamais lancé la finale (resté sur l'écran de choix).
    assert page.locator("#screen-finales").is_visible()
    page.wait_for_selector("#finale-recettes-panel", state="visible", timeout=5000)
    assert page.evaluate("() => document.getElementById('finales-listes').style.display") == "none"
    page.wait_for_function(
        "() => document.getElementById('finale-recettes-titre').textContent.includes('Test e2e #505 renommé')",
        timeout=5000,
    )
    # Panneau vide au premier passage sur cette finale (aucune recette).
    assert page.locator("#finale-recettes-liste p.finale-aide-desc").count() == 1

    pgn_recette = (
        '[Event "E2E Recette A"]\n\n1. e4 e5 2. Nf3 *\n\n'
        '[Event "E2E Recette B"]\n\n1. e4 e5 2. Nf3 *\n\n'
    )
    page.fill("#finale-recettes-textarea", pgn_recette)
    page.locator('button[onclick="finaleRecetteAjouter()"]').click()
    page.wait_for_selector("#finale-recettes-resultat", state="visible", timeout=5000)
    resultat_texte = page.locator("#finale-recettes-resultat").inner_text()
    assert "E2E Recette B" in resultat_texte, (
        "le doublon dans le même texte doit être signalé par son titre, nommément"
    )
    # Le texte collé est gardé puisqu'il y a eu au moins un refus (point B.8).
    assert page.evaluate(
        "() => document.getElementById('finale-recettes-textarea').value"
    ) != ""
    # Panneau resté ouvert après l'action (point D.14) — jamais de rechargement.
    assert page.evaluate("() => document.getElementById('finale-recettes-panel').style.display") != "none"
    page.wait_for_function(
        "() => document.querySelectorAll('#finale-recettes-liste .finale-recette-row').length === 1",
        timeout=5000,
    )
    # Badge 📖 mis à jour SANS recharger la page, bien que la liste des
    # finales soit masquée derrière le panneau à cet instant.
    assert btn_recettes.text_content().strip() == "📖 1"

    # Suppression de la recette tout juste ajoutée — même fenêtre de
    # confirmation que pour une position (#518), « Annuler » par défaut.
    page.locator("#finale-recettes-liste .finale-recette-row button").first.click()
    page.wait_for_selector("#modal-overlay.open", timeout=5000)
    assert page.evaluate("() => document.activeElement && document.activeElement.id") == "modal-cancel"
    page.locator("#modal-confirm").click()
    page.wait_for_function(
        "() => document.querySelectorAll('#finale-recettes-liste .finale-recette-row').length === 0",
        timeout=5000,
    )
    assert btn_recettes.text_content().strip() == "📖 0"
    assert page.evaluate("() => document.getElementById('finale-recettes-panel').style.display") != "none"

    # Issue #527, partie A — défaut A.3 : texte qui n'est pas du PGN, message
    # dédié ("aucune partie trouvée"), jamais confondu avec "0 recette
    # ajoutée", texte collé GARDÉ (aucun refus, mais aucun ajout non plus).
    # Le panneau est déjà ouvert (suppression ci-dessus, jamais refermée).
    page.fill("#finale-recettes-textarea", "ceci n'est pas du PGN du tout")
    page.locator('button[onclick="finaleRecetteAjouter()"]').click()
    page.wait_for_selector("#finale-recettes-resultat", state="visible", timeout=5000)
    assert "aucune partie" in page.locator("#finale-recettes-resultat").inner_text().lower() or \
        "no game" in page.locator("#finale-recettes-resultat").inner_text().lower()
    assert page.evaluate("() => document.getElementById('finale-recettes-textarea').value") != ""
    # Défaut A.2 : ce refus (0 ajoutée) n'est jamais suivi d'un "app_state"
    # côté serveur — une arrivée FRAÎCHE sur l'écran doit malgré tout
    # montrer les listes, pas ce panneau périmé (vérifié en quittant vers
    # le menu puis en revenant, plus bas après la mesure A.1 ci-dessous).

    # Défaut A.1 : zone de résultat avec 60 refus — mesure RÉELLE de sa
    # hauteur (le défaut d'origine la laissait dépasser 1300px et pousser
    # toute la page, la classe CSS ne correspondant jamais à celle posée
    # par app_finales.js/index.html). 61 lignes identiques : la première
    # acceptée, les 60 autres refusées comme doublons du MÊME texte.
    ligne_e2e_60 = '[Event "E2E Soixante"]\n\n1. d4 d5 *\n\n'
    pgn_60 = ligne_e2e_60 * 61
    page.fill("#finale-recettes-textarea", pgn_60)
    page.locator('button[onclick="finaleRecetteAjouter()"]').click()
    page.wait_for_function(
        "() => (document.getElementById('finale-recettes-resultat').textContent.match(/déjà présente|already present|bereits vorhanden/gi) || []).length >= 60",
        timeout=10000,
    )
    hauteur = page.evaluate(
        "() => document.getElementById('finale-recettes-resultat').getBoundingClientRect().height"
    )
    scroll_h = page.evaluate("() => document.getElementById('finale-recettes-resultat').scrollHeight")
    overflow_y = page.evaluate(
        "() => getComputedStyle(document.getElementById('finale-recettes-resultat')).overflowY"
    )
    assert overflow_y == "auto", overflow_y
    assert scroll_h > hauteur, (hauteur, scroll_h)  # le contenu dépasse bien la zone — défilement interne réel
    assert hauteur < 300, f"zone de résultat trop haute ({hauteur}px) — défaut A.1 non corrigé"
    print(f"DEBUG issue527 A.1 — hauteur réelle de .finale-recettes-resultat avec 60 refus : {hauteur:.1f}px "
          f"(scrollHeight={scroll_h:.1f}px)")

    # Nettoyage : la recette "E2E Soixante" ajoutée pour la mesure A.1
    # ci-dessus n'a plus d'utilité — supprimée pour repartir d'un panneau
    # vide avant les étapes suivantes.
    page.wait_for_function(
        "() => document.querySelectorAll('#finale-recettes-liste .finale-recette-row').length === 1",
        timeout=5000,
    )
    page.locator("#finale-recettes-liste .finale-recette-row button").first.click()
    page.wait_for_selector("#modal-overlay.open", timeout=5000)
    page.locator("#modal-confirm").click()
    page.wait_for_function(
        "() => document.querySelectorAll('#finale-recettes-liste .finale-recette-row').length === 0",
        timeout=5000,
    )

    # Point D.14/A.2 : « ← Retour » referme proprement : listes ré-affichées,
    # rien ne reste (texte collé, message de résultat) pour la prochaine
    # ouverture.
    page.locator('button[onclick="finaleRecettesRetour()"]').click()
    page.wait_for_selector("#finale-recettes-panel", state="hidden", timeout=5000)
    assert page.evaluate("() => document.getElementById('finales-listes').style.display") != "none"
    assert page.evaluate("() => document.getElementById('finale-recettes-textarea').value") == ""
    assert page.evaluate("() => document.getElementById('finale-recettes-resultat').style.display") == "none"

    # Défaut A.2, suite : retour au menu puis retour aux Finales — l'ancien
    # panneau périmé (ci-dessus, resté "ouvert" tant que _finaleRecettesKeepOpenNext
    # n'était jamais remis à zéro après un refus) ne doit JAMAIS réapparaître ;
    # seules les deux listes.
    _open_finales(page)
    assert page.evaluate("() => document.getElementById('finale-recettes-panel').style.display") == "none"
    assert page.evaluate("() => document.getElementById('finales-listes').style.display") != "none"

    # ═════════════════════════════════════════════════════════════════════
    # Issue #527, partie B : créer une recette en jouant les coups des deux
    # camps à l'écran (panneau « Recettes » → « Jouer les coups »).
    # ═════════════════════════════════════════════════════════════════════
    ligne_recettes = page.locator("#finales-liste-finales > div").filter(
        has=page.locator("span", has_text=re.compile(r"^Test e2e #505 renommé$")),
    )
    ligne_recettes.locator("button").first.click()
    page.wait_for_selector("#finale-recettes-panel", state="visible", timeout=5000)

    page.locator('button[onclick="finaleRecetteJouerOuvrir()"]').click()
    page.wait_for_selector("#finale-recette-jouer-panel", state="visible", timeout=5000)
    assert page.evaluate("() => document.getElementById('finale-recettes-liste').style.display") == "none"
    assert page.evaluate("() => document.getElementById('finale-recettes-import-panel').style.display") == "none"
    assert page.evaluate("() => document.getElementById('finale-recette-board').children.length") == 64
    # Boutons grisés tant qu'aucun coup n'est joué (point 9).
    for btn_id in ("finale-recette-jouer-back", "finale-recette-jouer-restart", "finale-recette-jouer-save"):
        assert page.evaluate(f"() => document.getElementById('{btn_id}').disabled") is True
    # Trait indiqué (point 8) — position de départ standard, Blancs au trait.
    assert "Blancs" in page.evaluate(
        "() => document.getElementById('finale-recette-jouer-trait').textContent"
    ) or "White" in page.evaluate("() => document.getElementById('finale-recette-jouer-trait').textContent")

    def _clic_case(file_rank):
        page.locator(f"#finale-recette-sq-{file_rank}").click()
    # Chaque coup est un <span> séparé (marge CSS, jamais d'espace textuel
    # entre eux) — les vérifications ci-dessous les rejoignent elles-mêmes
    # par un espace pour comparer.

    # 1. e4 — clic réel sur les deux cases (comme n'importe quel autre
    #    échiquier virtuel, _virtMakeSquareClickHandler).
    _clic_case("4-1")  # e2
    _clic_case("4-3")  # e4
    page.wait_for_function(
        "() => document.getElementById('finale-recette-jouer-moves').textContent.includes('e4')", timeout=5000,
    )
    assert page.evaluate("() => document.getElementById('finale-recette-jouer-back').disabled") is False

    # 1... e5
    _clic_case("4-6")  # e7
    _clic_case("4-4")  # e5
    page.wait_for_function(
        "() => Array.from(document.getElementById('finale-recette-jouer-moves').children).map(s => s.textContent).join(' ') === '1. e4 e5'", timeout=5000,
    )

    # « Reculer d'un coup » puis un AUTRE coup (point testé explicitement
    # par l'issue) : 1... d5 à la place de 1... e5.
    page.locator("#finale-recette-jouer-back").click()
    page.wait_for_function(
        "() => Array.from(document.getElementById('finale-recette-jouer-moves').children).map(s => s.textContent).join(' ') === '1. e4'", timeout=5000,
    )
    _clic_case("3-6")  # d7
    _clic_case("3-4")  # d5
    page.wait_for_function(
        "() => Array.from(document.getElementById('finale-recette-jouer-moves').children).map(s => s.textContent).join(' ') === '1. e4 d5'", timeout=5000,
    )
    # Dernier coup marqué (point 8).
    assert page.evaluate(
        "() => document.getElementById('finale-recette-sq-3-4').classList.contains('finale-dernier-coup')"
    ) is True

    # « Enregistrer », avec un nom — succès : retour au panneau normal,
    # liste à jour, message de résultat (point 10).
    page.fill("#finale-recette-jouer-nom", "E2E Jouer Ligne")
    page.locator("#finale-recette-jouer-save").click()
    page.wait_for_selector("#finale-recette-jouer-panel", state="hidden", timeout=5000)
    page.wait_for_function(
        "() => document.getElementById('finale-recettes-resultat').textContent.includes('1')", timeout=5000,
    )
    page.wait_for_function(
        "() => document.querySelectorAll('#finale-recettes-liste .finale-recette-row').length === 1", timeout=5000,
    )
    # Même titre que celui donné, même règle qu'un texte collé (point 10),
    # nombre de COUPS COMPLETS affiché (1, pas 2 demi-coups — défaut A.5).
    ligne_texte = page.locator("#finale-recettes-liste .finale-recette-row").first.inner_text()
    assert "E2E Jouer Ligne" in ligne_texte
    assert "1. e4 d5" in ligne_texte, f"aperçu numéroté attendu dans {ligne_texte!r}"

    # Rejouer la MÊME ligne — refus pour doublon, message FIXE dans l'écran
    # de saisie lui-même, coups ET nom restent en place (point 10).
    page.locator('button[onclick="finaleRecetteJouerOuvrir()"]').click()
    page.wait_for_selector("#finale-recette-jouer-panel", state="visible", timeout=5000)
    _clic_case("4-1"); _clic_case("4-3")   # e4
    _clic_case("3-6"); _clic_case("3-4")   # d5
    page.wait_for_function(
        "() => Array.from(document.getElementById('finale-recette-jouer-moves').children).map(s => s.textContent).join(' ') === '1. e4 d5'", timeout=5000,
    )
    page.fill("#finale-recette-jouer-nom", "E2E Doublon")
    page.locator("#finale-recette-jouer-save").click()
    page.wait_for_selector("#finale-recette-jouer-erreur", state="visible", timeout=5000)
    assert page.evaluate("() => document.getElementById('finale-recette-jouer-panel').style.display") != "none", (
        "un refus doit laisser l'écran de saisie ouvert, coups et nom en place"
    )
    assert page.evaluate(
        "() => Array.from(document.getElementById('finale-recette-jouer-moves').children).map(s => s.textContent).join(' ')"
    ) == "1. e4 d5"
    assert page.evaluate("() => document.getElementById('finale-recette-jouer-nom').value") == "E2E Doublon"
    # Défaut #528 A.1 : un refus depuis "Jouer les coups" doit remettre
    # _finaleRecettesKeepOpenNext à faux tout de suite (sinon la PROCHAINE
    # arrivée fraîche sur l'écran des Finales retrouve à tort ce panneau
    # périmé au lieu des deux listes).
    assert page.evaluate("() => _finaleRecettesKeepOpenNext") is False

    # « Annuler » avec un coup joué : confirmation demandée — rejetée
    # d'abord (l'écran reste ouvert), puis acceptée (ferme sans enregistrer).
    dialogues = []

    def _rejeter_puis_accepter(dialog):
        dialogues.append(dialog.message)
        if len(dialogues) == 1:
            dialog.dismiss()
        else:
            dialog.accept()
    page.on("dialog", _rejeter_puis_accepter)
    try:
        page.locator('button[onclick="finaleRecetteJouerAnnuler()"]').click()
        page.wait_for_timeout(200)
        assert page.evaluate("() => document.getElementById('finale-recette-jouer-panel').style.display") != "none", (
            "dialogue rejeté : la saisie ne doit pas se fermer"
        )
        page.locator('button[onclick="finaleRecetteJouerAnnuler()"]').click()
        page.wait_for_selector("#finale-recette-jouer-panel", state="hidden", timeout=5000)
    finally:
        page.remove_listener("dialog", _rejeter_puis_accepter)
    assert len(dialogues) == 2
    # Toujours une seule recette enregistrée (le doublon ET l'abandon n'ont
    # rien ajouté).
    assert page.evaluate(
        "() => document.querySelectorAll('#finale-recettes-liste .finale-recette-row').length"
    ) == 1

    # Sans aucun coup joué : pas de question (point 12).
    page.locator('button[onclick="finaleRecetteJouerOuvrir()"]').click()
    page.wait_for_selector("#finale-recette-jouer-panel", state="visible", timeout=5000)
    page.locator('button[onclick="finaleRecetteJouerAnnuler()"]').click()
    page.wait_for_selector("#finale-recette-jouer-panel", state="hidden", timeout=5000)

    # Défaut #528 A.2 : enregistrer avec un nom, se faire refuser (doublon
    # de "E2E Jouer Ligne" ci-dessus), vider le champ, jouer un coup de
    # plus, enregistrer — doit prendre "Ligne N" (premier numéro libre),
    # jamais l'ancien nom resté sur l'objet chess.js partagé (l'étiquette
    # Event n'était remise à jour QUE si le champ était non vide).
    page.locator('button[onclick="finaleRecetteJouerOuvrir()"]').click()
    page.wait_for_selector("#finale-recette-jouer-panel", state="visible", timeout=5000)
    _clic_case("4-1"); _clic_case("4-3")   # e4
    _clic_case("3-6"); _clic_case("3-4")   # d5
    page.wait_for_function(
        "() => Array.from(document.getElementById('finale-recette-jouer-moves').children).map(s => s.textContent).join(' ') === '1. e4 d5'", timeout=5000,
    )
    page.fill("#finale-recette-jouer-nom", "E2E Ancien Nom")
    page.locator("#finale-recette-jouer-save").click()
    page.wait_for_selector("#finale-recette-jouer-erreur", state="visible", timeout=5000)
    page.fill("#finale-recette-jouer-nom", "")
    _clic_case("6-0"); _clic_case("5-2")   # Ng1-f3 — diverge du doublon
    page.wait_for_function(
        "() => Array.from(document.getElementById('finale-recette-jouer-moves').children).map(s => s.textContent).join(' ') === '1. e4 d5 2. Nf3'", timeout=5000,
    )
    page.locator("#finale-recette-jouer-save").click()
    page.wait_for_selector("#finale-recette-jouer-panel", state="hidden", timeout=5000)
    page.wait_for_function(
        "() => document.querySelectorAll('#finale-recettes-liste .finale-recette-row').length === 2", timeout=5000,
    )
    lignes_ligne_n = page.locator("#finale-recettes-liste .finale-recette-row").all_inner_texts()
    assert any("Ligne 1" in l for l in lignes_ligne_n), lignes_ligne_n
    assert not any("E2E Ancien Nom" in l for l in lignes_ligne_n), lignes_ligne_n

    # Point 12/14 : une saisie ABANDONNÉE (coup joué, jamais enregistré) ne
    # doit laisser AUCUNE trace dans _chessInstance — lancer une finale
    # juste après doit démarrer sur la VRAIE position de cette finale,
    # jamais celle de la saisie abandonnée. Retour aux listes puis entrée
    # dans la saisie, un coup joué, "Annuler" accepté.
    page.locator('button[onclick="finaleRecettesRetour()"]').click()
    page.wait_for_selector("#finale-recettes-panel", state="hidden", timeout=5000)

    def _accepter(dialog):
        dialog.accept()
    page.on("dialog", _accepter)
    try:
        ligne_recettes = page.locator("#finales-liste-finales > div").filter(
            has=page.locator("span", has_text=re.compile(r"^Test e2e #505 renommé$")),
        )
        ligne_recettes.locator("button").first.click()
        page.wait_for_selector("#finale-recettes-panel", state="visible", timeout=5000)
        page.locator('button[onclick="finaleRecetteJouerOuvrir()"]').click()
        page.wait_for_selector("#finale-recette-jouer-panel", state="visible", timeout=5000)
        _clic_case("4-1"); _clic_case("4-3")   # e4 — position "abandonnée"
        page.wait_for_function(
            "() => Array.from(document.getElementById('finale-recette-jouer-moves').children).map(s => s.textContent).join(' ') === '1. e4'", timeout=5000,
        )
        page.locator('button[onclick="finaleRecetteJouerAnnuler()"]').click()
        page.wait_for_selector("#finale-recette-jouer-panel", state="hidden", timeout=5000)
        page.locator('button[onclick="finaleRecettesRetour()"]').click()
        page.wait_for_selector("#finale-recettes-panel", state="hidden", timeout=5000)
    finally:
        page.remove_listener("dialog", _accepter)

    page.locator("#finales-liste-finales > div").first.click()
    page.wait_for_selector("#screen-finale-playing", state="visible", timeout=10000)
    page.wait_for_function(
        "() => document.getElementById('finale-board').children.length > 0", timeout=10000,
    )
    # La position réelle de la partie ne porte AUCUN coup hérité de la
    # saisie abandonnée (coup "e4" joué plus haut, jamais dans l'historique
    # réel reçu du serveur).
    assert "e4" not in (page.evaluate("() => (_finaleLastEtat && _finaleLastEtat.coups) || []")), (
        "résidu de la saisie 'Jouer les coups' détecté dans la partie réelle (point 14)"
    )
    page.locator('#screen-finale-playing button[onclick="finaleChoisirAutre()"]').click()
    page.wait_for_selector("#screen-finales", state="visible", timeout=5000)

    page.locator('[data-action="send_mode"][data-mode="finale_np"]').click()
    page.wait_for_selector("#screen-finale-np", state="visible", timeout=5000)
    assert page.evaluate("() => _npData && _npData.source") == "importee"

    # Issue #527, partie B, suite : une finale où les NOIRS ont le trait
    # dès le départ ET où Alain joue les Noirs, enregistrée via l'import
    # PGN (en-tête FEN seul, même mécanisme que « Position seule » plus
    # haut) pour servir de base à une ligne « Jouer les coups » avec prise
    # en passant, promotion en cavalier ET petit roque dans le même coup à
    # coup — relue ensuite sans erreur via le panneau « Recettes ».
    page.locator('[data-action="finale_np_ouvrir_import"]').click()
    page.wait_for_selector("#finale-np-import-panel", state="visible", timeout=5000)
    fen_527 = "4k3/1P2p3/8/3P4/8/8/8/4K2R b K - 0 1"
    page.fill(
        "#finale-np-import-textarea",
        f'[Event "E2E EP Promo Roque"]\n[SetUp "1"]\n[FEN "{fen_527}"]\n\n*\n\n',
    )
    page.locator('[data-action="finale_np_analyser_texte"]').click()
    page.wait_for_function("() => (_npData.parties || []).length === 1", timeout=5000)
    assert page.evaluate("() => _npData.parties[0].valide") is True
    page.locator("#finale-np-parties-liste .finale-np-partie-row").nth(0).click()
    page.wait_for_function("() => _npData && _npData.source === 'importee'", timeout=5000)
    # Alain joue les Noirs sur cette finale (en plus des Noirs au trait
    # dès la position de départ — les deux cas demandés par l'issue tenus
    # en une seule entrée).
    page.locator('[data-action="finale_np_camp"][data-camp="noirs"]').click()
    page.wait_for_function("() => _npData && _npData.camp_alain === 'noirs'", timeout=5000)

    page.locator('[data-action="finale_np_ouvrir_enregistrer"]').click()
    page.wait_for_selector("#finale-np-save-panel", state="visible", timeout=5000)
    page.fill("#finale-np-save-nom", "Test e2e #527 EP Promo Roque")
    page.locator('[data-action="finale_np_save_confirmer"]').click()
    page.wait_for_function(
        "() => document.getElementById('toast').classList.contains('show') "
        "&& document.getElementById('toast').textContent.includes('Test e2e #527 EP Promo Roque')",
        timeout=5000,
    )

    _open_finales(page)
    ligne_527 = page.locator("#finales-liste-finales > div").filter(
        has=page.locator("span", has_text=re.compile(r"^Test e2e #527 EP Promo Roque$")),
    )
    ligne_527.locator("button").first.click()
    page.wait_for_selector("#finale-recettes-panel", state="visible", timeout=5000)
    page.locator('button[onclick="finaleRecetteJouerOuvrir()"]').click()
    page.wait_for_selector("#finale-recette-jouer-panel", state="visible", timeout=5000)
    # Trait indiqué dès l'ouverture : Noirs (position de départ à "b").
    assert "Noirs" in page.evaluate(
        "() => document.getElementById('finale-recette-jouer-trait').textContent"
    ) or "Black" in page.evaluate("() => document.getElementById('finale-recette-jouer-trait').textContent")

    # 1... e5 (pousse de deux cases, juxtapose le pion blanc d5).
    _clic_case("4-6"); _clic_case("4-4")   # e7-e5
    page.wait_for_function(
        "() => Array.from(document.getElementById('finale-recette-jouer-moves').children).map(s => s.textContent).join(' ') === '1... e5'", timeout=5000,
    )
    # 2. dxe6 — prise en passant.
    _clic_case("3-4"); _clic_case("4-5")   # d5xe6 e.p.
    page.wait_for_function(
        "() => document.getElementById('finale-recette-jouer-moves').textContent.includes('dxe6')", timeout=5000,
    )
    # 2... Kd8
    _clic_case("4-7"); _clic_case("3-7")   # Ke8-d8
    # 3. b8=N — promotion en cavalier, choix explicite dans le dialogue
    #    (overlay générique _virtAskPromotion, un bouton par pièce,
    #    texte localisé — jamais de data-action ici).
    _clic_case("1-6"); _clic_case("1-7")   # b7-b8
    page.wait_for_selector("#virt-promo-overlay", state="visible", timeout=5000)
    cavalier = page.evaluate("() => t('pieces.cavalier')")
    page.locator("#virt-promo-overlay button", has_text=cavalier).click()
    page.wait_for_function(
        "() => document.getElementById('finale-recette-jouer-moves').textContent.includes('=N')", timeout=5000,
    )
    # 3... Kc8
    _clic_case("3-7"); _clic_case("2-7")   # Kd8-c8
    # 4. O-O — petit roque, droits intacts (roi/tour jamais déplacés avant).
    _clic_case("4-0"); _clic_case("6-0")   # Ke1-g1 (roque)
    page.wait_for_function(
        "() => document.getElementById('finale-recette-jouer-moves').textContent.includes('O-O')", timeout=5000,
    )

    page.fill("#finale-recette-jouer-nom", "E2E EP Promo Roque")
    page.locator("#finale-recette-jouer-save").click()
    page.wait_for_selector("#finale-recette-jouer-panel", state="hidden", timeout=5000)
    page.wait_for_function(
        "() => document.querySelectorAll('#finale-recettes-liste .finale-recette-row').length === 1", timeout=5000,
    )
    # Relue ensuite SANS ERREUR : le fichier PGN écrit (san_ep pour la
    # prise en passant, jamais "e.p." dans le fichier lui-même, voir
    # ecrire_pgn_demo_recette) est repris tel quel par le panneau, aperçu
    # numéroté affiché sans exception JS ni refus.
    apercu_527 = page.locator("#finale-recettes-liste .finale-recette-row").first.inner_text()
    assert "E2E EP Promo Roque" in apercu_527
    assert "1... e5" in apercu_527
    page.locator('button[onclick="finaleRecettesRetour()"]').click()
    page.wait_for_selector("#finale-recettes-panel", state="hidden", timeout=5000)

    # Issue #528, défaut A.5 : « Je joue » (camp_alain) est un état de
    # PROCESS volontairement conservé d'une visite à l'autre de l'écran
    # (finale_np.py::launch_finale_np, jamais réinitialisé à l'arrivée) —
    # ce scénario laisse Alain aux Noirs juste au-dessus, ce qui faisait
    # échouer à volonté test_issue516_finale_hachures_dernier_coup_e2e.py::
    # test_hachure_survit_sous_le_dernier_coup quand il s'exécutait après
    # dans la MÊME suite (position posée avec le trait aux Blancs, mais
    # "Je joue" encore aux Noirs forçant le trait à suivre). Remis aux
    # Blancs ici, en sortant, plutôt que de compter sur chaque test suivant
    # pour s'en prémunir.
    page.evaluate("() => sendAction({type: 'finale_np_set_camp_alain', camp: 'blancs'})")
    page.wait_for_function("() => _npData && _npData.camp_alain === 'blancs'", timeout=5000)

    # 8. Position illégale (point 9), en dernier : envoyée directement au
    #    serveur (celui-ci revérifie tout ce qui vient du navigateur,
    #    jamais de confiance dans l'éditeur seul) — rois adjacents,
    #    toujours illégal pour python-chess quel que soit le trait.
    page.evaluate(
        "() => sendAction({type: 'finale_np_poser_fen', "
        "fen: '8/8/8/4k3/4K3/8/8/8 w - - 0 1'})"
    )
    page.wait_for_function(
        "() => document.getElementById('finale-np-probleme').style.display !== 'none'",
        timeout=5000,
    )
    assert page.locator("#finale-np-jouer-btn").is_disabled()
    assert page.locator("#finale-np-enregistrer-btn").is_disabled()
    # Une tentative directe (contournant les boutons désactivés) est
    # refusée sans ni jeu ni écriture — message clair, jamais d'exception.
    page.evaluate("() => sendAction({type: 'finale_np_jouer'})")
    page.wait_for_function(
        "() => document.getElementById('toast').classList.contains('show')",
        timeout=5000,
    )
    assert page.evaluate("() => document.getElementById('screen-finale-np').style.display") != "none"


def _open_finale_np_tirage_onglets(page):
    """Parcourt « Tirer au hasard » (issue #508, étape 5b 2/2 ; étendu
    #512) : panneau de réglages (méthode, matériel, « Je joue »/« Trait »/
    « Résultat visé », filtres propres aux tables, libellé dynamique de
    « Un seul bon coup », message d'échec fixe, « Remettre à zéro »), puis
    lancement — avec Stockfish uniquement (`ALCHESS_FINALES_FAKE_ENGINE=1`,
    posé par server_url pour toute la session e2e) : jamais la méthode
    « tables », qui interrogerait de vraies tables Syzygy locales. Puis les
    actions en partie : un coup joué, « Reprendre mon coup », un second
    coup, « Autre position » (clôture l'entrée de bilan — issue #560),
    « Réglages du tirage », « Enregistrer », puis le bilan de séance
    (« Copier le bilan »/« Vider le bilan » sur l'écran « Nouvelle
    position »)."""
    # 1. Panneau fermé par défaut, ouvert par le bouton dédié.
    assert page.evaluate(
        "() => document.getElementById('finale-np-tirage-panel').style.display"
    ) == "none"
    page.locator('[data-action="finale_np_ouvrir_tirage"]').click()
    page.wait_for_selector("#finale-np-tirage-panel", state="visible", timeout=5000)

    # 1b. Issue #514, point 1 : « Annuler » prévient désormais le serveur —
    #     « avantage » n'est JAMAIS satisfait par le faux moteur (WDL fixe
    #     350/300/350, catégorie "nulle"), donc le tirage tourne ses 40
    #     essais avant d'échouer — un vrai clic sur « Annuler » juste après
    #     « Lancer » doit l'annuler en silence : ni partie lancée, ni
    #     message, panneau réutilisable tout de suite. Toast effacé ici
    #     d'abord : le scénario précédent (_open_finale_np_onglets, point 9)
    #     en affiche un en tout dernier sans attendre qu'il disparaisse
    #     (page `session`-scoped, voir conftest.py::page) — sans rapport
    #     avec « Annuler », jamais effacé ici pour autre chose.
    page.evaluate("() => document.getElementById('toast').classList.remove('show')")
    page.locator('[data-action="finale_np_tirage_methode"][data-methode="stockfish"]').click()
    page.wait_for_function(
        "() => _npData && _npData.tirage && _npData.tirage.methode === 'stockfish'", timeout=5000,
    )
    page.locator('[data-action="finale_np_tirage_resultat"][data-resultat="avantage"]').click()
    page.wait_for_function(
        "() => _npData.tirage.stockfish.resultat_voulu === 'avantage'", timeout=5000,
    )
    page.locator('[data-action="finale_np_tirage_lancer"]').click()
    page.locator('[data-action="finale_np_annuler_tirage"]').click()
    page.wait_for_function(
        "() => _npData && _npData.tirage && _npData.tirage.en_cours === false", timeout=5000,
    )
    # Laisse le fil annulé (jamais rejoint, voir finale_np_tirage_annuler)
    # achever ses essais restants en arrière-plan — jamais nécessaire pour
    # la correction elle-même (déjà garantie par le jeton), seulement pour
    # ne pas faire concurrence aux assertions suivantes de ce scénario.
    page.wait_for_timeout(1500)
    assert page.evaluate("() => document.getElementById('screen-finale-playing').style.display") == "none"
    assert page.evaluate("() => document.getElementById('screen-finale-np').style.display") != "none"
    assert not page.evaluate(
        "() => document.getElementById('toast').classList.contains('show')"
    )
    # Réouverture : réglages conservés, aucun message de la recherche
    # annulée, « Tirer au hasard » utilisable tout de suite.
    page.locator('[data-action="finale_np_ouvrir_tirage"]').click()
    page.wait_for_selector("#finale-np-tirage-panel", state="visible", timeout=5000)
    assert page.evaluate("() => _npData.tirage.en_cours") is False
    assert page.evaluate("() => _npData.tirage.erreur") is None
    assert page.evaluate("() => _npData.tirage.stockfish.resultat_voulu") == "avantage"
    assert not page.locator("#finale-np-tirage-lancer-btn").is_disabled()

    # 2. Méthode Stockfish — matériel par défaut (une tour blanche) adapté
    #    au passage, « Je joue »/« Trait »/« Équilibre voulu ».
    page.locator('[data-action="finale_np_tirage_methode"][data-methode="stockfish"]').click()
    page.wait_for_function(
        "() => _npData && _npData.tirage && _npData.tirage.methode === 'stockfish'", timeout=5000,
    )
    page.locator(
        '[data-action="finale_np_tirage_materiel"][data-piece="dame"]'
        '[data-camp="blancs"][data-delta="1"]'
    ).click()
    # Issue #512 : avant le retour serveur (matériel par défaut, sans clé
    # "dame"), lire `.materiel.dame.blancs` directement lèverait — accès
    # protégé (`?.`), comme ailleurs dans ce fichier (`_npData &&
    # _npData.tirage &&`), pour ne jamais dépendre d'un ordre de rendu.
    page.wait_for_function(
        "() => _npData.tirage.stockfish.materiel.dame?.blancs === 1", timeout=5000,
    )
    page.locator('[data-action="finale_np_tirage_camp"][data-camp="noirs"]').click()
    page.wait_for_function(
        "() => _npData.tirage.stockfish.camp_alain_pref === 'noirs'", timeout=5000,
    )
    # Issue #512/#516, point 5 : « Trait » suit toujours « Je joue » tant
    # qu'il n'a jamais été changé à la main (trait_pref === "camp", valeur
    # par défaut) — AUCUN des 3 boutons ne la représentant littéralement,
    # celui de la couleur RÉSOLUE (ici "noirs", = camp_alain_pref) doit
    # être affiché sélectionné (avant le correctif : aucun des 3 ne
    # l'était jamais).
    assert page.evaluate("() => _npData.tirage.stockfish.trait_pref") == "camp"
    assert page.locator('[data-action="finale_np_tirage_trait"][data-trait="noirs"]').evaluate(
        "el => el.classList.contains('selected')"
    )
    page.locator('[data-action="finale_np_tirage_trait"][data-trait="blancs"]').click()
    page.wait_for_function(
        "() => _npData.tirage.stockfish.trait_pref === 'blancs'", timeout=5000,
    )
    page.locator('[data-action="finale_np_tirage_resultat"][data-resultat="equilibre"]').click()
    page.wait_for_function(
        "() => _npData.tirage.stockfish.resultat_voulu === 'equilibre'", timeout=5000,
    )

    # 3. Méthode tables — réglages/filtres propres (point 2), jamais
    #    lancée ici (voir docstring ci-dessus).
    page.locator('[data-action="finale_np_tirage_methode"][data-methode="tables"]').click()
    page.wait_for_function(
        "() => _npData.tirage.methode === 'tables'", timeout=5000,
    )
    page.locator("#finale-np-tirage-un-seul-coup").check()
    page.wait_for_function(
        "() => _npData.tirage.tables.un_seul_coup === true", timeout=5000,
    )
    page.fill("#finale-np-tirage-mat-pas-avant", "6")
    page.locator("#finale-np-tirage-mat-pas-avant").dispatch_event("change")
    page.wait_for_function(
        "() => _npData.tirage.tables.mat_pas_avant_coups === 6", timeout=5000,
    )

    # Issue #512, point 5 : le libellé de la case suit le résultat visé —
    # resté "hasard" (jamais changé pour "tables" dans ce scénario).
    assert page.evaluate(
        "() => document.getElementById('finale-np-tirage-un-seul-coup-label').textContent"
    ) == page.evaluate("() => t('finales.np.tirage.filtre_un_seul_coup_hasard')")

    # Issue #512, point 6 : message d'échec fixe — vérifié directement en
    # fabriquant `tirage.erreur` (jamais un vrai tirage raté ici, qui
    # dépendrait de vraies tables Syzygy/d'un vrai réseau, hors de portée
    # d'un test e2e) : seul le câblage d'affichage est en jeu.
    page.evaluate(
        "() => { _npData.tirage.erreur = {code: 'impossible', reglages_actifs: ['mat_pas_avant']}; "
        "_npRenderTirage(_npData); }"
    )
    assert page.evaluate("() => document.getElementById('finale-np-tirage-erreur').style.display") == "block"
    erreur_texte = page.evaluate("() => document.getElementById('finale-np-tirage-erreur').textContent")
    assert page.evaluate("() => t('finales.np.tirage.erreur.impossible')") in erreur_texte
    assert page.evaluate("() => t('finales.np.tirage.filtre_mat_pas_avant_court')") in erreur_texte
    page.evaluate("() => { _npData.tirage.erreur = null; _npRenderTirage(_npData); }")
    assert page.evaluate("() => document.getElementById('finale-np-tirage-erreur').style.display") == "none"

    # Issue #512, point 7 : « Remettre à zéro » restaure les réglages par
    # défaut de la méthode (ici "tables", modifiée ci-dessus) — jamais la
    # méthode active elle-même. Valeur par défaut de "Mat pas avant" lue
    # depuis la config (config.FINALE_TABLEBASE_MAT_PAS_AVANT_DEFAUT, jamais
    # 0) plutôt que recopiée en dur ici, pour ne jamais se désynchroniser.
    page.locator('[data-action="finale_np_tirage_remettre_zero"]').click()
    page.wait_for_function(
        "(defaut) => _npData.tirage.tables.un_seul_coup === false "
        "&& _npData.tirage.tables.mat_pas_avant_coups === defaut",
        arg=config.FINALE_TABLEBASE_MAT_PAS_AVANT_DEFAUT, timeout=5000,
    )
    assert page.evaluate("() => _npData.tirage.methode") == "tables"  # méthode active inchangée

    # 4. Retour à Stockfish (seule méthode lancée dans ce scénario) puis
    #    tirage — WDL fixe du faux moteur (voir finale_np.py,
    #    _FakeTirageEngine) : réussite déterministe dès le premier essai.
    page.locator('[data-action="finale_np_tirage_methode"][data-methode="stockfish"]').click()
    page.wait_for_function(
        "() => _npData.tirage.methode === 'stockfish'", timeout=5000,
    )
    page.locator('[data-action="finale_np_tirage_lancer"]').click()
    page.wait_for_selector("#screen-finale-playing", state="visible", timeout=10000)
    assert page.evaluate("() => document.getElementById('finale-tirage-btns').style.display") != "none"
    titre = page.evaluate("() => document.getElementById('finale-playing-titre').textContent")
    assert "Stockfish" in titre, titre

    # Issue #518, partie A, point 1 : « Montrer le résultat » s'applique
    # aussi à une position TIRÉE (aides_resultat_dispo vrai, "id" absent de
    # l'entrée construite par launch_finale_tirage, comme pour une position
    # posée/importée) — les deux cases sont visibles ici, et décocher
    # « Montrer le résultat » retire l'objectif (« — gagnante »/etc.) du
    # titre, qui le reprend aussitôt une fois recochée.
    assert page.evaluate(
        "() => document.getElementById('finale-aide-montrer-resultat').style.display"
    ) != "none"
    assert page.evaluate(
        "() => document.getElementById('finale-aide-signaler-erreurs').style.display"
    ) != "none"
    assert page.locator("#finale-playing-montrer-resultat").is_checked()
    assert "—" in titre  # objectif présent par défaut (case cochée)
    page.locator("#finale-playing-montrer-resultat").click()
    page.wait_for_function(
        "() => document.getElementById('finale-playing-montrer-resultat').checked === false",
        timeout=5000,
    )
    titre_masque = page.evaluate("() => document.getElementById('finale-playing-titre').textContent")
    assert "—" not in titre_masque, titre_masque
    assert "Stockfish" in titre_masque
    page.locator("#finale-playing-montrer-resultat").click()
    page.wait_for_function(
        "() => document.getElementById('finale-playing-montrer-resultat').checked === true",
        timeout=5000,
    )
    titre_revenu = page.evaluate("() => document.getElementById('finale-playing-titre').textContent")
    assert "—" in titre_revenu, titre_revenu

    # Issue #516, partie A : le bouton « Copier » suit exactement le nombre
    # de coups déjà affichés, y compris à l'étape « Position au hasard »
    # (ETAPES_PARTIE_PURE, jamais spécial-casée dans finaleCopierPgn/
    # app_finales.js) — ici juste après le tirage, 0 ou 1 coup déjà joué
    # selon le trait tiré, jamais présumé dans un sens ou l'autre.
    assert page.locator("#finale-copier-btn").is_disabled() == (
        page.evaluate("() => (_finaleLastEtat.coups || []).length") == 0
    )

    # 4c. Issue #560 : bilan de séance — un coup joué par Alain sur CETTE
    #     position tirée (mémorisé par `_run_finale`), puis « Reprendre mon
    #     coup » (capture un instantané/une variante et incrémente les
    #     reprises), puis un second coup (qui devient la ligne principale
    #     de l'entrée, clôturée plus bas par « Autre position »). Même
    #     chemin qu'un vrai clic que le point 4 ci-dessus (`_chessInstance`/
    #     `_algToCoord`/`#finale-sq-{case}`), jamais `virtual_move` direct.
    coups_avant_bilan = page.evaluate(
        "() => document.getElementById('finale-moves-list').children.length"
    )
    de1, vers1 = page.evaluate(
        "() => { const m = _chessInstance.moves({verbose: true})[0]; "
        "return [_algToCoord(m.from), _algToCoord(m.to)]; }"
    )
    page.locator(f"#finale-sq-{de1}").click()
    page.locator(f"#finale-sq-{vers1}").click()
    page.wait_for_function(
        "(n) => document.getElementById('finale-moves-list').children.length > n",
        arg=coups_avant_bilan, timeout=10000,
    )
    # Attend la fin de la réflexion de l'adversaire (faux moteur) avant de
    # reprendre : « Reprendre mon coup » doit annuler le coup d'Alain ET sa
    # réponse (un « coup complet », voir PartieFinale.reprendre_mon_coup).
    page.wait_for_function(
        "() => !document.getElementById('finale-reprendre-btn').disabled", timeout=10000,
    )
    page.locator("#finale-reprendre-btn").click()
    page.wait_for_function(
        "(n) => document.getElementById('finale-moves-list').children.length === n",
        arg=coups_avant_bilan, timeout=10000,
    )
    # Second coup (pas forcément le même que le premier, peu importe pour ce
    # scénario) — deviendra la ligne principale de l'entrée de bilan quand
    # « Autre position » clôturera cette tentative (point 5 ci-dessous).
    de2, vers2 = page.evaluate(
        "() => { const m = _chessInstance.moves({verbose: true})[0]; "
        "return [_algToCoord(m.from), _algToCoord(m.to)]; }"
    )
    page.locator(f"#finale-sq-{de2}").click()
    page.locator(f"#finale-sq-{vers2}").click()
    page.wait_for_function(
        "(n) => document.getElementById('finale-moves-list').children.length > n",
        arg=coups_avant_bilan, timeout=10000,
    )
    page.wait_for_function(
        "() => !document.getElementById('finale-reprendre-btn').disabled", timeout=10000,
    )

    # 5. « Autre position » : nouveau tirage SANS perdre l'écran (même
    #    réussite déterministe, point 14).
    # Issue #516, point 8 (instabilité #514) : le bouton est DÉJÀ actif
    # avant même que le clic n'ait atteint le serveur (le passage à
    # `disabled` n'arrive qu'au prochain "finale_etat" réellement reçu,
    # voir app_finales.js) — attendre seulement `!disabled` pouvait donc
    # réussir tout de suite, sans qu'aucun tirage n'ait eu lieu, avant que
    # le VRAI état du serveur ne remplace celui fabriqué par cette fonction
    # elle-même aux étapes précédentes. Un écouteur supplémentaire compte
    # ici les "finale_etat" RÉELLEMENT reçus (événement socket.io, jamais
    # les évènements fabriqués de l'étape 5b ci-dessous, qui rejouent les
    # écouteurs déjà enregistrés via `socket.listeners(...).forEach(...)` —
    # ce compteur serait donc aussi incrémenté par eux, mais seulement
    # après cette attente, qui a déjà cessé de le consulter) — preuve
    # explicite qu'un évènement serveur est arrivé depuis le clic, combinée
    # à `!disabled` pour s'assurer que c'est bien celui de FIN de tirage.
    #
    # Issue #560, point 4c ci-dessus : au moins un coup joué par Alain sur
    # CETTE position tirée (« étape en cours NON terminée ») — contrairement
    # au reste de ce scénario (jamais aucun coup joué avant), ce clic passe
    # donc par la confirmation native de `finaleTirageAutre()`
    # (`_finaleEtapeEnCoursNonTerminee()`, app_finales.js) : sans écouteur
    # "dialog", Playwright la rejette automatiquement, et `sendAction`
    # n'est alors JAMAIS appelé (silencieux, aucune erreur JS) — seule
    # cause du blocage observé ici avant ce correctif.
    page.evaluate("() => { window.__ap_etat_count = 0; socket.on('finale_etat', () => { window.__ap_etat_count++; }); }")

    def _accepter_dialogue_autre_position(dialog):
        dialog.accept()
    page.on("dialog", _accepter_dialogue_autre_position)
    try:
        page.locator('#finale-tirage-autre-btn').click()
        page.wait_for_function(
            "() => window.__ap_etat_count >= 1 "
            "&& !document.getElementById('finale-tirage-autre-btn').disabled", timeout=10000,
        )
    finally:
        page.remove_listener("dialog", _accepter_dialogue_autre_position)
    assert page.evaluate("() => document.getElementById('screen-finale-playing').style.display") != "none"

    # 5b. Issue #513, points 7/9 : le titre suit `data.tirage_resultat` et la
    #     mention « distance au mat non vérifiée » suit `data.
    #     mat_pas_avant_ignore` — à CHAQUE "finale_etat", jamais figés au
    #     lancement. Fabriqué à partir du dernier état RÉEL déjà reçu
    #     (_finaleLastEtat, voir app_finales.js), seuls les deux champs visés
    #     étant modifiés — même convention que les autres scénarios de ce
    #     fichier pour simuler un évènement serveur sans requête réelle
    #     (`socket.listeners(event).forEach(h => h(data))`).
    page.evaluate(
        "() => { const data = Object.assign({}, _finaleLastEtat, "
        "{tirage_resultat: 'nulle', mat_pas_avant_ignore: true}); "
        "socket.listeners('finale_etat').forEach(h => h(data)); }"
    )
    titre_nulle = page.evaluate("() => document.getElementById('finale-playing-titre').textContent")
    assert "Stockfish" in titre_nulle, titre_nulle
    assert page.evaluate(
        "() => document.getElementById('finale-mat-pas-avant-non-verifie').style.display"
    ) == "block"
    assert page.evaluate(
        "() => document.getElementById('finale-mat-pas-avant-non-verifie').textContent"
    ) == page.evaluate("() => t('finales.playing.mat_pas_avant_non_verifie')")

    page.evaluate(
        "() => { const data = Object.assign({}, _finaleLastEtat, "
        "{tirage_resultat: 'gagnant', mat_pas_avant_ignore: false}); "
        "socket.listeners('finale_etat').forEach(h => h(data)); }"
    )
    assert page.evaluate(
        "() => document.getElementById('finale-mat-pas-avant-non-verifie').style.display"
    ) == "none"
    titre_gagnant = page.evaluate("() => document.getElementById('finale-playing-titre').textContent")
    assert titre_gagnant != titre_nulle, "le titre doit suivre le verdict, jamais rester figé"

    # 6. « Enregistrer » : la position de DÉPART, partie inchangée ensuite.
    page.locator('#finale-tirage-enregistrer-btn').click()
    page.wait_for_selector("#finale-tirage-save-panel", state="visible", timeout=5000)
    page.fill("#finale-tirage-save-nom", "Test e2e #508 tirage")
    page.locator('button[onclick="finaleTirageSaveConfirmer()"]').click()
    page.wait_for_function(
        "() => document.getElementById('toast').classList.contains('show') "
        "&& document.getElementById('toast').textContent.includes('Test e2e #508 tirage')",
        timeout=5000,
    )

    # 7. « Réglages du tirage » : retour à l'écran « Nouvelle position »,
    #    panneau de tirage encore ouvert (réglages conservés, point 6).
    page.locator('#finale-tirage-reglages-btn').click()
    page.wait_for_selector("#screen-finale-np", state="visible", timeout=5000)
    assert page.evaluate(
        "() => document.getElementById('finale-np-tirage-panel').style.display"
    ) != "none"

    # 8. Issue #560 : bilan de séance — l'entrée ouverte au point 4c (un
    #    coup joué, une reprise, un second coup) a été clôturée par « Autre
    #    position » (point 5) : une seule entrée dans le bilan, rangée
    #    visible avec son compteur. « Copier le bilan » (presse-papiers
    #    accordé comme ailleurs dans ce fichier, ex. test_issue408/412) puis
    #    « Vider le bilan » (confirmation native, `window.confirm`).
    page.wait_for_function(
        "() => document.getElementById('finale-np-bilan-row').style.display === 'flex'",
        timeout=5000,
    )
    texte_bilan_1 = page.evaluate(
        "() => document.getElementById('finale-np-bilan-copier-texte').textContent"
    )
    assert texte_bilan_1 == page.evaluate("(n) => t('finales.np.bilan.copier_btn', {n: n})", 1)

    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.evaluate("() => navigator.clipboard.writeText('')")
    page.locator("#finale-np-bilan-copier-btn").click()
    page.wait_for_function(
        "async () => (await navigator.clipboard.readText()).length > 0", timeout=5000,
    )
    pgn_bilan = page.evaluate("() => navigator.clipboard.readText()")
    assert "[Methode " in pgn_bilan and "[Issue " in pgn_bilan, pgn_bilan
    assert page.evaluate("() => document.getElementById('toast').classList.contains('show')")
    assert page.evaluate("() => t('finales.np.bilan.copie')") in page.evaluate(
        "() => document.getElementById('toast').textContent"
    )

    def _accepter_dialogue_bilan(dialog):
        dialog.accept()
    page.on("dialog", _accepter_dialogue_bilan)
    try:
        page.locator('[onclick="finaleNpViderBilan()"]').click()
        page.wait_for_function(
            "() => document.getElementById('finale-np-bilan-row').style.display === 'none'",
            timeout=5000,
        )
    finally:
        page.remove_listener("dialog", _accepter_dialogue_bilan)
    assert page.evaluate("() => t('finales.np.bilan.vide')") in page.evaluate(
        "() => document.getElementById('toast').textContent"
    )


def _open_mes_puzzles(page):
    """Menu → « Puzzles » (issue #554 : ouvre directement le dernier onglet
    utilisé, plus d'écran de choix intermédiaire) → onglet « Mes puzzles »
    s'il n'est pas déjà celui ouvert — « Puzzles Lichess » reste grisé sur
    ce serveur de test sans jeton (voir `_applyLichessPuzzleCardState`),
    donc "mes_puzzles" est toujours atteignable."""
    _go_menu(page)
    page.locator('[data-mode="puzzles"]').click()
    # Jamais `wait_for_selector("#a, #b")` : un sélecteur combiné ne garde que
    # le premier nœud rencontré dans l'ORDRE DU DOM (#screen-config-lichess-
    # puzzle précède #screen-mes-puzzles dans index.html), pas forcément celui
    # qui devient visible — on attend donc explicitement l'un OU l'autre.
    page.wait_for_function(
        "() => document.getElementById('screen-mes-puzzles')?.offsetParent "
        "|| document.getElementById('screen-config-lichess-puzzle')?.offsetParent",
        timeout=5000,
    )
    if not page.locator("#screen-mes-puzzles").is_visible():
        page.locator('[data-mode="mes_puzzles"]').first.click()
        page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)


def _open_mes_puzzles_onglets(page):
    """Parcourt l'écran « Mes puzzles » (`app_mes_puzzles.js`) de bout en
    bout : écran vide au premier passage, ajout d'un puzzle (position
    choisie par import PGN générique — même module que « Nouvelle
    position » des Finales — puis solution jouée à la main sur l'échiquier
    dédié, `_VIRT_BOARDS.mp_jouer`), liste/voir/modifier (préremplissage)/
    supprimer (confirmation), import en lot (texte collé) et filtre par
    adversaire. Bibliothèque isolée du dossier de test (jamais les données
    d'Alain, voir `_build_isolated_alchess_dir`) — état de base restauré à
    la fin (aucun puzzle laissé), retour au menu laissé au `finally`
    générique de `test_ecran_sans_erreur_js_console`."""
    # 1. Écran vide au premier passage de cette session de test.
    assert page.evaluate("() => (_mpData.puzzles || []).length") == 0

    # 2. Ajouter — position par import PGN générique, solution jouée à la main.
    # Issue #557 : on arrive directement sur la zone d'import PGN (plus
    # d'écran à deux boutons) — aucune partie du texte ne porte d'en-tête
    # FEN, donc reconnue automatiquement comme une partie normale.
    page.locator('[data-action="mes_puzzles_ajouter"]').click()
    page.wait_for_selector("#mp-edit-accueil", state="visible", timeout=5000)
    pgn_texte = '[Event "Partie"]\n[White "A"]\n[Black "B"]\n\n1. e4 e5 2. Nf3 Nc6 *\n'
    page.fill("#mp-edit-import-textarea", pgn_texte)
    page.locator("#mp-edit-import-analyser-btn").click()
    # Scopé à #mp-edit-parties-liste : le scénario "finale_np" laisse sa
    # propre liste (#finale-np-parties-liste) dans le DOM, bien que masquée
    # — un sélecteur non scopé y verrait un second ".finale-np-partie-row".
    page.wait_for_selector("#mp-edit-parties-liste .finale-np-partie-row", state="visible", timeout=5000)
    page.locator("#mp-edit-parties-liste .finale-np-partie-row").nth(0).click()
    page.wait_for_selector("#mp-edit-position-panel", state="visible", timeout=5000)

    page.locator("#mp-edit-jouer-btn").click()
    page.wait_for_selector("#mp-edit-jouer-panel", state="visible", timeout=5000)
    fen = page.evaluate("() => _mpEditData.fen")
    board = chess.Board(fen)
    move = next(iter(board.legal_moves))
    from_sq, to_sq = chess.square_name(move.from_square), chess.square_name(move.to_square)

    def _alg_to_id(alg):
        return f"mp-edit-jouer-sq-{ord(alg[0]) - ord('a')}-{int(alg[1]) - 1}"

    page.locator(f"#{_alg_to_id(from_sq)}").click()
    page.locator(f"#{_alg_to_id(to_sq)}").click()
    page.wait_for_function(
        "() => !document.getElementById('mp-edit-jouer-valider').disabled", timeout=5000,
    )
    page.locator("#mp-edit-jouer-valider").click()
    page.wait_for_selector("#mp-edit-position-panel", state="visible", timeout=5000)

    page.fill("#mp-edit-nom", "Test e2e #550")
    page.fill("#mp-edit-adversaire", "Adversaire e2e")
    page.locator("#mp-edit-enregistrer-btn").click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)
    assert "Test e2e #550" in page.locator("#mes-puzzles-liste").inner_text()

    # 2bis. FEN de départ sous le nom + copie (issue #556) — la partie
    # importée ("1. e4 e5 2. Nf3 Nc6") positionnée à la fin (#mp-edit-parties
    # -liste ci-dessus) mémorise aussi son dernier coup (Nc6 = "b8c6"),
    # revérifié par la case jaune de "Voir" juste en dessous.
    fen_affichee = page.locator("#mes-puzzles-liste .mp-fen-text").first.inner_text()
    assert len(fen_affichee) > 10 and " " in fen_affichee
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.evaluate("() => navigator.clipboard.writeText('')")
    page.locator("#mes-puzzles-liste .mp-fen-copy-btn").first.click()
    page.wait_for_function(
        "async () => (await navigator.clipboard.readText()).length > 10", timeout=5000,
    )

    # 3. Voir (remplace tout le reste de l'écran, issue #551) / Modifier
    # (préremplissage) / Retour (sans enregistrer). Issue #554 : « Voir »
    # est désormais un écran séparé (#screen-mes-puzzles-voir), jamais un
    # panneau masquant #screen-mes-puzzles.
    page.locator("#mes-puzzles-liste button.btn-continuer").first.click()
    page.wait_for_selector("#screen-mes-puzzles-voir", state="visible", timeout=5000)
    assert not page.locator("#screen-mes-puzzles").is_visible()
    # Issue #556 : case d'arrivée du dernier coup (Nc6) en jaune — SEULE la
    # case d'arrivée, jamais celle de départ.
    assert page.evaluate(
        "() => { const [, to] = uciToCoords('b8c6'); "
        "return document.getElementById('mpv-' + to).classList.contains('last-move-to'); }",
    )
    assert not page.evaluate(
        "() => { const [from] = uciToCoords('b8c6'); "
        "return document.getElementById('mpv-' + from).classList.contains('last-move-from'); }",
    )
    page.locator("#screen-mes-puzzles-voir button.btn-continuer").click()
    page.wait_for_selector("#screen-mes-puzzles-voir", state="hidden", timeout=5000)
    assert page.locator("#screen-mes-puzzles").is_visible()

    # Issue #556 : exclut aussi ".btn-reprendre" (nouveau bouton "Jouer" par
    # puzzle, jamais le bouton "Jouer" global hors de .mp-liste-row) et
    # ".mp-fen-copy-btn" (bouton de copie de la FEN, lui aussi dans la
    # ligne) — tous deux précèdent "Modifier" dans le DOM (app_mes_puzzles.js).
    page.locator(
        "#mes-puzzles-liste button:not(.btn-continuer):not(.btn-warning)"
        ":not(.btn-reprendre):not(.mp-fen-copy-btn)",
    ).first.click()
    page.wait_for_selector("#screen-mes-puzzles-edit", state="visible", timeout=5000)
    page.wait_for_function(
        "() => document.getElementById('mp-edit-nom').value === 'Test e2e #550'", timeout=5000,
    )
    page.locator('[onclick="mesPuzzlesEditRetour()"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)

    # 4. Supprimer (confirmation).
    def _accepter_dialogue(dialog):
        dialog.accept()
    page.on("dialog", _accepter_dialogue)
    try:
        page.locator("#mes-puzzles-liste button.btn-warning").first.click()
        page.wait_for_function(
            "() => (_mpData.puzzles || []).every(p => p.nom !== 'Test e2e #550')", timeout=5000,
        )

        # 5. Import en lot (texte collé) + adversaire proposé (issue #551,
        # désormais sur l'écran d'ajout — issue #557) + filtre par adversaire.
        page.locator('[data-action="mes_puzzles_ajouter"]').click()
        page.wait_for_selector("#mp-edit-accueil", state="visible", timeout=5000)
        # "Alain" simulé connu (normalement « Mes noms de joueur », voir
        # config_data/_reviewRegisterKnownName, app.js) — le texte collé
        # ci-dessous l'oppose à un seul autre nom (Dupont e2e), qui doit
        # remplir seul « Adversaire » SANS saisie manuelle.
        page.evaluate("() => _reviewRegisterKnownName('Alain')")
        pgn_lot = (
            '[Event "Puzzle import e2e"]\n[White "Alain"]\n[Black "Dupont e2e"]\n[SetUp "1"]\n'
            '[FEN "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"]\n\n1. e4 *\n'
        )
        page.fill("#mp-edit-import-textarea", pgn_lot)
        page.wait_for_function(
            "() => document.getElementById('mp-edit-import-adversaire').value === 'Dupont e2e'",
            timeout=5000,
        )
        # Issue #559 : lot traité (≥1 ajouté) → retour automatique seul à la
        # liste, compte rendu affiché là en message fixe (jamais besoin de
        # cliquer « Retour » ici, ce bouton n'est plus sur l'écran courant).
        page.locator("#mp-edit-import-lot-btn").click()
        page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)
        page.wait_for_selector("#mes-puzzles-import-lot-resultat", state="visible", timeout=5000)
        assert "Puzzle import e2e" in page.locator("#mes-puzzles-liste").inner_text()

        page.select_option("#mes-puzzles-filtre-adversaire", "Dupont e2e")
        page.wait_for_function(
            "() => document.getElementById('mes-puzzles-liste').children.length === 1", timeout=5000,
        )
        page.select_option("#mes-puzzles-filtre-adversaire", "")

        # État de base : n'y laisse aucun puzzle.
        page.locator("#mes-puzzles-liste button.btn-warning").first.click()
        page.wait_for_function("() => (_mpData.puzzles || []).length === 0", timeout=5000)
    finally:
        page.remove_listener("dialog", _accepter_dialogue)


_MPJ_PGN = (
    '[Event "Puzzle 459"]\n[White "Joueur 459"]\n[Black "Adversaire459"]\n[SetUp "1"]\n'
    '[FEN "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"]\n\n'
    '{ Contexte. Indice : jouez au centre. }\n1. e4 { Explication. } *\n'
)


def _open_mes_puzzles_jouer(page):
    """Menu → Puzzles → Mes puzzles, comme `_open_mes_puzzles` ci-dessus —
    la séance de jeu elle-même (issue #552, `app_mes_puzzles_jouer.js`) est
    ouverte par `_open_mes_puzzles_jouer_onglets`, pas ici (même convention
    que les autres scénarios à onglets dédiés : `lichess_puzzle_summary`,
    `lichess_puzzle_solution_nav`)."""
    _open_mes_puzzles(page)


def _open_mes_puzzles_jouer_onglets(page):
    """Importe UN puzzle (texte collé), joue la séance de bout en bout
    (coup faux repris/continuer à chercher, indice, voir la solution,
    copier pour Claude, bilan de séance, copier le bilan, retour) — état de
    base restauré à la fin (puzzle supprimé, aucun résidu), comme
    `_open_mes_puzzles_onglets` ci-dessus."""
    assert page.evaluate("() => (_mpData.puzzles || []).length") == 0

    page.locator('[data-action="mes_puzzles_ajouter"]').click()
    page.wait_for_selector("#mp-edit-accueil", state="visible", timeout=5000)
    page.fill("#mp-edit-import-textarea", _MPJ_PGN)
    page.fill("#mp-edit-import-adversaire", "Adversaire459")
    # Issue #559 : lot traité → retour automatique seul à la liste.
    page.locator("#mp-edit-import-lot-btn").click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)
    assert "Adversaire459" in page.locator("#mes-puzzles-liste").inner_text()

    page.select_option("#mes-puzzles-filtre-adversaire", "Adversaire459")
    page.locator("#mes-puzzles-jouer-btn").click()
    page.wait_for_selector("#screen-mes-puzzles-jouer", state="visible", timeout=5000)

    # Indice (jamais compté comme un raté).
    page.locator("#mpj-btn-indice").click()
    page.wait_for_selector("#mpj-indice-texte", state="visible", timeout=5000)

    # Coup faux (légal, pas la solution) — repris, aucune révélation.
    page.locator("#mpj-sq-3-1").click()  # d2
    page.locator("#mpj-sq-3-3").click()  # d4
    page.wait_for_function(
        "() => document.getElementById('toast').classList.contains('show')", timeout=5000,
    )
    assert not page.locator("#mpj-result").is_visible()

    # Voir la solution — termine le puzzle (raté déjà acquis, inchangé).
    page.locator("#mpj-btn-voir-solution").click()
    page.wait_for_selector("#mpj-result", state="visible", timeout=5000)
    page.wait_for_selector("#mpj-solution-nav", state="visible", timeout=5000)

    # Copier pour Claude.
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.evaluate("() => navigator.clipboard.writeText('')")
    page.locator('[onclick="mesPuzzlesJouerCopierPourClaude()"]').click()
    page.wait_for_function(
        "async () => (await navigator.clipboard.readText()).length > 0", timeout=5000,
    )

    # Recommencer (ne recompte pas), puis Puzzle suivant → bilan (un seul
    # puzzle dans cette séance, donc le bouton affiche déjà "Voir le bilan").
    page.locator("#mpj-btn-recommencer").click()
    page.wait_for_function("() => _mpjData.termine === false", timeout=5000)
    page.locator("#mpj-btn-voir-solution").click()
    page.wait_for_selector("#mpj-result", state="visible", timeout=5000)
    page.locator("#mpj-btn-suivant").click()
    page.wait_for_selector("#screen-mes-puzzles-jouer-bilan", state="visible", timeout=5000)

    # Issue #557 : "1er coup", jamais "1e coup" — seul coup de ce puzzle
    # (_MPJ_PGN, une seule case e4), donc toujours le premier.
    attendu_premier_coup = page.evaluate(
        "() => t('mes_puzzles.jouer.quel_coup_premier', {total: 1})",
    )
    assert attendu_premier_coup in page.locator("#mpj-bilan-failed-list").inner_text()

    # Copier le bilan, puis retour à la liste.
    page.evaluate("() => navigator.clipboard.writeText('')")
    page.locator('[onclick="mesPuzzlesJouerCopierBilan()"]').click()
    page.wait_for_function(
        "async () => (await navigator.clipboard.readText()).length > 0", timeout=5000,
    )
    page.locator('[onclick="mesPuzzlesJouerBilanRetour()"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)

    # État de base : n'y laisse aucun puzzle (un seul essai compté, raté).
    def _accepter_dialogue(dialog):
        dialog.accept()
    page.on("dialog", _accepter_dialogue)
    try:
        page.locator("#mes-puzzles-liste button.btn-warning").first.click()
        page.wait_for_function("() => (_mpData.puzzles || []).length === 0", timeout=5000)
    finally:
        page.remove_listener("dialog", _accepter_dialogue)
    page.select_option("#mes-puzzles-filtre-adversaire", "")

    _open_mes_puzzles_jouer_un_puzzle(page)


# PGN d'un puzzle à 3 coups d'Alain (Nf3/Bb5/Ba4, séparés par les réponses
# automatiques Nc6/a6) avec un dernier coup connu (en-tête "DernierCoup",
# issue #556) — position de départ après 1. e4 e5 (Blancs au trait, Alain
# joue les Blancs), jamais réutilisée par _MPJ_PGN ci-dessus (adversaire
# distinct, pour ne jamais mélanger les deux bibliothèques de test).
_MPJ_PGN_B = (
    '[Event "Puzzle459B"]\n[White "Joueur459B"]\n[Black "Adversaire459B"]\n[SetUp "1"]\n'
    '[FEN "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"]\n'
    '[DernierCoup "e7e5"]\n\n2. Nf3 Nc6 3. Bb5 a6 4. Ba4 *\n'
)


def _open_mes_puzzles_jouer_un_puzzle(page):
    """Complète le scénario "mes_puzzles_jouer" (issue #556) : bouton
    « Jouer » propre à UN SEUL puzzle (jamais le bouton global, déjà
    couvert par `_open_mes_puzzles_jouer_onglets` ci-dessus), camp joué par
    Alain affiché en grand, case d'arrivée du dernier coup surlignée en
    jaune avant tout coup joué — y compris après « Recommencer » — et quel
    coup d'Alain a été fautif (sur combien) dans le bilan de séance.
    Bibliothèque vidée avant (déjà le cas, suite du scénario ci-dessus) et
    après (aucun résidu)."""
    assert page.evaluate("() => (_mpData.puzzles || []).length") == 0

    page.locator('[data-action="mes_puzzles_ajouter"]').click()
    page.wait_for_selector("#mp-edit-accueil", state="visible", timeout=5000)
    page.fill("#mp-edit-import-textarea", _MPJ_PGN_B)
    page.fill("#mp-edit-import-adversaire", "Adversaire459B")
    # Issue #559 : lot traité → retour automatique seul à la liste.
    page.locator("#mp-edit-import-lot-btn").click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)
    assert "Adversaire459B" in page.locator("#mes-puzzles-liste").inner_text()

    # Bouton « Jouer » DE CE PUZZLE (".btn-reprendre" DANS sa ligne — jamais
    # "#mes-puzzles-jouer-btn", le bouton global des filtres ; le bouton de
    # copie de la FEN précède celui-ci dans le DOM, d'où ce ciblage par
    # classe plutôt que par position).
    page.locator("#mes-puzzles-liste .mp-liste-row button.btn-reprendre").first.click()
    page.wait_for_selector("#screen-mes-puzzles-jouer", state="visible", timeout=5000)
    assert page.evaluate("() => _mpjData.puzzle_total") == 1

    # Camp joué par Alain, en grand, sous le titre "Mes puzzles" (issue #556).
    camp_blancs = page.evaluate("() => t('config.color.blancs')")
    attendu = page.evaluate(
        "([camp]) => t('mes_puzzles.jouer.camp_alain', {camp})", [camp_blancs],
    )
    assert page.locator("#mpj-camp-alain").inner_text() == attendu

    # Case d'arrivée du dernier coup (e5) en jaune AVANT tout coup joué —
    # seule la case d'arrivée, jamais celle de départ (e7).
    def _surlignage_dernier_coup_avant():
        return page.evaluate(
            "() => { const [from, to] = uciToCoords('e7e5'); const sq = id => "
            "document.getElementById('mpj-sq-' + id); "
            "return [sq(from).classList.contains('last-move-from'), "
            "sq(to).classList.contains('last-move-to')]; }",
        )
    assert _surlignage_dernier_coup_avant() == [False, True]

    # 1er coup d'Alain, correct (Nf3) — réponse adverse (Nc6) auto-jouée,
    # le surlignage à 2 cases habituel reprend (#554, hors périmètre #556
    # de revérifier ici en détail).
    page.locator("#mpj-sq-6-0").click()  # g1
    page.locator("#mpj-sq-5-2").click()  # f3
    page.wait_for_function("() => _mpjData.last_move_uci === 'b8c6'", timeout=5000)

    # « Recommencer » — le surlignage du dernier coup AVANT la position de
    # départ réapparaît (issue #556, explicitement demandé).
    page.locator("#mpj-btn-recommencer").click()
    page.wait_for_function("() => _mpjData.last_move_uci === null", timeout=5000)
    assert _surlignage_dernier_coup_avant() == [False, True]

    # Rejoue le 1er coup (Nf3, correct), puis échoue sur le 2e coup d'Alain
    # (joue d4 au lieu de Bb5) — raté compté, mais pas encore "termine"
    # (Alain peut continuer à chercher, voir mes_puzzles_jouer.py).
    page.locator("#mpj-sq-6-0").click()  # g1
    page.locator("#mpj-sq-5-2").click()  # f3
    page.wait_for_function("() => _mpjData.last_move_uci === 'b8c6'", timeout=5000)
    page.locator("#mpj-sq-3-1").click()  # d2
    page.locator("#mpj-sq-3-3").click()  # d4
    page.wait_for_function(
        "() => document.getElementById('toast').classList.contains('show')", timeout=5000,
    )
    assert not page.locator("#mpj-result").is_visible()

    page.locator("#mpj-btn-voir-solution").click()
    page.wait_for_selector("#mpj-result", state="visible", timeout=5000)
    page.locator("#mpj-btn-suivant").click()
    page.wait_for_selector("#screen-mes-puzzles-jouer-bilan", state="visible", timeout=5000)

    # Bilan : auquel des coups d'Alain l'erreur a eu lieu, sur combien (2e
    # coup sur 3 — Nf3 réussi, Bb5 fautif, Ba4 jamais atteint), avec le coup
    # fautif (d4) — issue #556.
    attendu_quel_coup = page.evaluate(
        "() => t('mes_puzzles.jouer.quel_coup', {numero: 2, total: 3})",
    )
    texte_bilan = page.locator("#mpj-bilan-failed-list").inner_text()
    assert attendu_quel_coup in texte_bilan
    assert "d4" in texte_bilan

    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.evaluate("() => navigator.clipboard.writeText('')")
    page.locator('[onclick="mesPuzzlesJouerCopierBilan()"]').click()
    page.wait_for_function(
        "async ([attendu]) => (await navigator.clipboard.readText()).includes(attendu)",
        arg=[attendu_quel_coup], timeout=5000,
    )

    page.locator('[onclick="mesPuzzlesJouerBilanRetour()"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)

    def _accepter_dialogue(dialog):
        dialog.accept()
    page.on("dialog", _accepter_dialogue)
    try:
        page.locator("#mes-puzzles-liste button.btn-warning").first.click()
        page.wait_for_function("() => (_mpData.puzzles || []).length === 0", timeout=5000)
    finally:
        page.remove_listener("dialog", _accepter_dialogue)


def _open_mes_puzzles_ajouter_lot_onglets(page):
    """Issue #557 : nouveaux sous-états de l'écran d'ajout — un texte PGN
    reconnu comme un lot de puzzles déjà préparés (au moins un en-tête FEN)
    affiche les champs propres au lot (Adversaire/Autres orthographes) et un
    bouton « Importer » à la place d'« Analyser ».

    Issue #559 : un lot refusé EN BLOC (rien ajouté, ex. coup impossible
    depuis la position de départ) reste sur CET écran avec le message et le
    texte saisi ; un lot ensuite TRAITÉ (≥1 ajouté) ramène seul à la liste,
    compte rendu affiché là en message FIXE (jamais un toast) — qui
    disparaît en changeant d'onglet, et laisse l'écran d'ajout vide une fois
    rouvert."""
    assert page.evaluate("() => (_mpData.puzzles || []).length") == 0

    page.locator('[data-action="mes_puzzles_ajouter"]').click()
    page.wait_for_selector("#mp-edit-accueil", state="visible", timeout=5000)

    # 1. Lot refusé EN BLOC (1. e5 illégal depuis la position de départ) —
    # reste sur l'écran d'ajout, message + texte saisi inchangés.
    pgn_refuse = (
        '[Event "Puzzle 459 ter refuse"]\n[White "Joueur459ter"]\n[Black "Adversaire459ter"]\n[SetUp "1"]\n'
        '[FEN "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"]\n\n1. e5 *\n'
    )
    page.fill("#mp-edit-import-textarea", pgn_refuse)
    page.wait_for_selector("#mp-edit-import-lot-champs", state="visible", timeout=5000)
    page.wait_for_selector("#mp-edit-import-analyser-btn", state="hidden", timeout=5000)
    page.fill("#mp-edit-import-adversaire", "Adversaire459ter")
    page.locator("#mp-edit-import-lot-btn").click()
    page.wait_for_selector("#mp-edit-import-lot-resultat", state="visible", timeout=5000)
    attendu_refus = page.evaluate(
        "() => t('mes_puzzles.import.resultat', {ajoutes: 0, ignores: 0, refuses: 1})",
    )
    assert attendu_refus in page.locator("#mp-edit-import-lot-resultat").inner_text()
    assert page.locator("#screen-mes-puzzles-edit").is_visible()
    # La zone de texte, masquée tant que le résultat reste affiché (voir
    # _mpEditRenderAccueilSousBlocs), garde malgré tout sa valeur — lue par
    # input_value() indépendamment de l'affichage.
    assert page.locator("#mp-edit-import-textarea").input_value() == pgn_refuse
    assert not page.locator("#mes-puzzles-import-lot-resultat").is_visible()

    # Aucun chemin de reprise SUR CET écran une fois le résultat affiché
    # (comme aujourd'hui, voir docstring) — seul « ← Retour » permet de
    # recommencer, sans rien avoir ajouté à la bibliothèque.
    page.locator('[onclick="mesPuzzlesEditRetour()"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)
    assert page.evaluate("() => (_mpData.puzzles || []).length") == 0
    assert not page.locator("#mes-puzzles-import-lot-resultat").is_visible()

    # 2. Nouvel ajout, texte valide (position de départ légale) cette fois
    # — lot TRAITÉ → retour automatique seul à la liste, compte rendu
    # affiché là, jamais en toast (#toast masqué juste après).
    page.locator('[data-action="mes_puzzles_ajouter"]').click()
    page.wait_for_selector("#mp-edit-accueil", state="visible", timeout=5000)
    pgn_lot = (
        '[Event "Puzzle 459 ter"]\n[White "Joueur459ter"]\n[Black "Adversaire459ter"]\n[SetUp "1"]\n'
        '[FEN "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"]\n\n1. e4 *\n'
    )
    page.fill("#mp-edit-import-textarea", pgn_lot)
    page.wait_for_selector("#mp-edit-import-lot-champs", state="visible", timeout=5000)
    page.fill("#mp-edit-import-adversaire", "Adversaire459ter")
    page.locator("#mp-edit-import-lot-btn").click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)
    page.wait_for_selector("#mes-puzzles-import-lot-resultat", state="visible", timeout=5000)
    attendu_ajout = page.evaluate(
        "() => t('mes_puzzles.import.resultat', {ajoutes: 1, ignores: 0, refuses: 0})",
    )
    assert attendu_ajout in page.locator("#mes-puzzles-import-lot-resultat").inner_text()
    assert "Adversaire459ter" in page.locator("#mes-puzzles-liste").inner_text()
    # Message fixe, jamais un toast — `page` est SESSION-scoped (conftest.py,
    # issue #483) : un toast d'un scénario précédent peut encore être visible
    # ici (son minuteur de 4s non écoulé), donc jamais `classList.contains
    # ("show")` seul ; on vérifie plutôt que CE compte rendu n'est jamais
    # passé à afficherToast (son texte n'apparaît jamais dans #toast).
    assert attendu_ajout not in page.evaluate("() => document.getElementById('toast').textContent")

    # 3. Changer d'onglet (Puzzles Lichess, grisé mais navigable par
    # `sendAction` direct sur ce serveur de test sans jeton — même procédé
    # que `_open_lichess_puzzle` ci-dessus) puis revenir — le compte rendu a
    # disparu.
    page.evaluate("() => sendAction({type: 'mode', value: 'lichess_puzzle'})")
    page.wait_for_selector("#screen-config-lichess-puzzle", state="visible", timeout=5000)
    page.evaluate("() => sendAction({type: 'mode', value: 'mes_puzzles'})")
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)
    assert not page.locator("#mes-puzzles-import-lot-resultat").is_visible()

    # 4. Nouvel ajout : l'écran rouvert est vide (jamais le texte du lot
    # précédent), puis retour à la liste (toujours sans compte rendu).
    page.locator('[data-action="mes_puzzles_ajouter"]').click()
    page.wait_for_selector("#mp-edit-accueil", state="visible", timeout=5000)
    assert page.locator("#mp-edit-import-textarea").input_value() == ""
    assert not page.locator("#mp-edit-import-lot-resultat").is_visible()
    page.locator('[onclick="mesPuzzlesEditRetour()"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)
    assert not page.locator("#mes-puzzles-import-lot-resultat").is_visible()

    def _accepter_dialogue(dialog):
        dialog.accept()
    page.on("dialog", _accepter_dialogue)
    try:
        page.locator("#mes-puzzles-liste button.btn-warning").first.click()
        page.wait_for_function("() => (_mpData.puzzles || []).length === 0", timeout=5000)
    finally:
        page.remove_listener("dialog", _accepter_dialogue)


# Scénarios couverts par ce test générique — ajouter une entrée ici à chaque
# nouvelle étape du découpage d'app.js plutôt que de dupliquer le mécanisme
# de capture console/pageerror ci-dessous.
SCENARIOS = [
    ("exercices", _open_exercices, _open_exercices_onglets),
    ("exercices_drill_running", _open_exercices_drill_running, _open_exercices_drill_running_onglets),
    ("retranscription", _open_retranscription, _open_retranscription_onglets),
    ("retranscription_game", _open_retranscription_game, _open_retranscription_game_onglets),
    ("outils", _open_outils, _open_outils_onglets),
    ("position_editor", _open_position_editor, _open_position_editor_onglets),
    ("parametres", _open_parametres, _open_parametres_onglets),
    ("labo", _open_labo, _open_labo_onglets),
    ("review", _open_review, _open_review_onglets),
    ("lichess_puzzles", _open_lichess_puzzle, _open_lichess_onglets),
    ("lichess_game", _open_lichess, _open_lichess_game_onglets),
    ("lichess_puzzle_summary", _open_lichess_puzzle_summary, _open_lichess_puzzle_summary_onglets),
    ("lichess_puzzle_solution_nav", _open_lichess_puzzle_solution_nav, _open_lichess_puzzle_solution_nav_onglets),
    ("finales", _open_finales, _open_finales_onglets),
    ("finale_np", _open_finale_np, _open_finale_np_onglets),
    ("finale_np_tirage", _open_finale_np, _open_finale_np_tirage_onglets),
    ("mes_puzzles", _open_mes_puzzles, _open_mes_puzzles_onglets),
    ("mes_puzzles_jouer", _open_mes_puzzles_jouer, _open_mes_puzzles_jouer_onglets),
    ("mes_puzzles_ajouter_lot", _open_mes_puzzles, _open_mes_puzzles_ajouter_lot_onglets),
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

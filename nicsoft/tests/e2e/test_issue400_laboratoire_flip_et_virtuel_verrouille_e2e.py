"""
nicsoft/tests/e2e/test_issue400_laboratoire_flip_et_virtuel_verrouille_e2e.py
— AlChess

Issue #400, deux points :

1. Laboratoire : aucun moyen de retourner l'échiquier affiché à l'écran
   (les autres écrans de jeu ont un bouton de retournement sous
   l'échiquier). #399 a volontairement laissé le laboratoire sans
   retournement AUTOMATIQUE (camp libre, modifiable en continu pour les
   deux camps à la fois) — mais l'absence totale de bouton MANUEL gênait.
   Corrigé en réutilisant le même mécanisme que celui déjà en place pour
   l'écran de jeu (`_boardFlipped`/`buildBoard()`) et la retranscription
   (`_rtFlipped`/`retransBuildBoard()`/`retransFlip()`) : un booléen
   `_laboBoardFlipped` propre au laboratoire, un jeton de reconstruction
   `_laboBoardFlippedBuilt`, et `laboFlipBoard()` qui reconstruit
   l'échiquier (cases, coordonnées) dans le nouvel ordre tout en
   conservant le contenu déjà affiché (pièces, dernier coup, meilleur
   coup) — les cases du laboratoire sont identifiées par coordonnée
   (`labo-sq-{file}-{rank}`), pas par position visuelle, donc aucune
   surbrillance ne se perd au retournement. La barre d'évaluation suit via
   la classe CSS `.labo-eval-bar-flipped` (même principe que
   `.review-eval-bar-flipped` sur l'écran de jeu/analyse). Jamais de
   retournement automatique ; `socket.on("labo_init")` réinitialise
   `_laboBoardFlipped` à chaque nouvelle ouverture du laboratoire.

2. Menu : la case « Mode virtuel » (Pédagogique, Laboratoire, Exercices —
   `.menu-card-chk`) pouvait être décochée alors qu'aucun échiquier n'est
   connecté, ce qui n'a pas de sens (le mode virtuel est alors la seule
   possibilité réelle). Corrigé dans `_syncVirtualCheckboxes()` (app.js) :
   sans échiquier, la case est forcée cochée ET désactivée (`disabled`,
   infobulle `menu.mode_virtuel_verrouille`) ; dès qu'un échiquier est
   détecté, elle redevient librement modifiable.

   Issue #403 (remplace la règle de mémorisation ci-dessus, désormais
   obsolète) : Alain a jugé la mémorisation d'un décochage explicite entre
   deux connexions trop imprévisible. Nouvelle règle, plus simple — la
   case SUIT l'état de l'échiquier : à la connexion ou à la reconnexion,
   elle est décochée ET déverrouillée (l'utilisateur peut la recocher à la
   main) ; à la déconnexion, elle est cochée et verrouillée. Elle n'est
   forcée que lors d'un changement RÉEL d'état de connexion (ou au premier
   affichage du menu) — jamais sur un évènement redondant — pour que le
   choix manuel de l'utilisateur pendant que l'échiquier reste connecté ne
   soit jamais écrasé. Mécanisme de mémorisation (`dataset.preLockChecked`/
   `dataset.locked`) entièrement supprimé.

   Protection côté serveur (nicsoft/web/alchess.py) : AVANT ce correctif,
   les branches `atype == "mode"` pour "pedagogique"/"labo"/"exercices"
   appelaient `gm.set_virtual_mode(action.get("virtual", False))` sans
   jamais vérifier l'état réel de l'échiquier (`web_server._board_status`)
   — contrairement à la branche "opening_explorer", qui forçait déjà
   `virtual = action.get("virtual", False) or (web_server._board_status
   != "ok")`. Un client qui enverrait "mode"/"labo" avec `virtual` absent
   ou faux alors qu'aucun échiquier n'est connecté (page restée ouverte
   depuis avant une déconnexion, ou contournement direct de l'UI
   désormais verrouillée) démarrait alors une session en mode PHYSIQUE
   sans échiquier réel : pour le laboratoire, ceci laissait
   `_run_labo_session` (labo_session.py) attendre jusqu'à 5s un
   `nl_inst_ref` jamais posé (l'échec de `create_board(virtual=False)`
   dans `_poll_board_fen_labo` n'émettait par ailleurs aucun `board_error`
   vers le navigateur), puis `return`ait silencieusement SANS jamais
   envoyer `labo_init` — le navigateur restait bloqué indéfiniment sur le
   chevauchement de chargement « Connexion à l'échiquier… », sans la
   moindre erreur visible. Pédagogique/Exercices restaient corrects dans
   ce même scénario (gestion d'erreur déjà présente, `toast.
   board_not_found`/`board_error` explicite), mais démarraient quand même
   à tort la tentative de connexion physique. Corrigé en appliquant le
   même garde-fou que l'explorateur d'ouvertures aux trois branches
   "pedagogique"/"labo"/"exercices" : `virtual` est désormais forcé à vrai
   dès que `web_server._board_status != "ok"`, quelle que soit la valeur
   envoyée par le client — jamais de nouvelle erreur introduite, jamais
   d'état incohérent, toujours traité comme virtuel.

Tests simulés par événements socket (`socket.listeners(event).forEach(h =>
h(data))`), sans échiquier physique — même procédé que
test_issue366_regrisage_echiquier_e2e.py / test_issue398_board_uniform_
size_e2e.py — SAUF le test de garde-fou serveur ci-dessous, qui envoie une
vraie action au serveur réel de la suite e2e (`ALCHESS_SKIP_BOARD=1` : son
`_board_status` reste tout le temps différent de "ok", jamais modifié par
les simulations socket purement client des autres tests de ce fichier).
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


def _retour_menu(page):
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _montrer_labo(page):
    _declencher_evenement_socket_client(page, "app_state", {"state": "labo"})
    _declencher_evenement_socket_client(page, "labo_init", {
        "human_color": "white", "engine_label": "Test",
    })
    page.wait_for_selector("#screen-labo", state="visible", timeout=5000)


def _premier_sq_id(page):
    return page.evaluate(
        "() => document.getElementById('labo-board').children[0].id"
    )


# ── Point 1 : retournement manuel de l'échiquier du laboratoire ────────────

@pytest.fixture
def labo_flip_state(at_menu):
    page = at_menu
    _montrer_labo(page)
    yield page
    # Repartir propre pour les tests suivants : orientation normale, écran
    # menu, pas d'échiquier (état de base partagé par tout le fichier).
    page.evaluate("() => { if (_laboBoardFlipped) laboFlipBoard(); }")
    _retour_menu(page)
    _declencher_evenement_socket_client(page, "board_error", {})


def test_labo_flip_retourne_les_cases_et_coordonnees(labo_flip_state):
    page = labo_flip_state
    assert page.evaluate("() => _laboBoardFlipped") is False
    # Par défaut (Blancs en bas) : la première case du DOM est a8.
    assert _premier_sq_id(page) == "labo-sq-0-7"
    assert page.evaluate(
        "() => document.getElementById('labo-coord-file').children[0].textContent"
    ) == "a"

    page.evaluate("() => laboFlipBoard()")

    assert page.evaluate("() => _laboBoardFlipped") is True
    # Retourné (Noirs en bas) : la première case du DOM devient h1.
    assert _premier_sq_id(page) == "labo-sq-7-0"
    assert page.evaluate(
        "() => document.getElementById('labo-coord-file').children[0].textContent"
    ) == "h"


def test_labo_flip_bouton_titre_et_barre_eval_suivent(labo_flip_state):
    page = labo_flip_state
    titre_normal   = page.evaluate("() => t('game.flip_noirs')")
    titre_retourne = page.evaluate("() => t('game.flip_blancs')")

    assert page.evaluate(
        "() => document.getElementById('labo-btn-flip').title"
    ) == titre_normal
    assert page.evaluate(
        "() => document.getElementById('labo-eval-bar-track')"
        ".classList.contains('labo-eval-bar-flipped')"
    ) is False

    page.evaluate("() => laboFlipBoard()")

    assert page.evaluate(
        "() => document.getElementById('labo-btn-flip').title"
    ) == titre_retourne
    assert page.evaluate(
        "() => document.getElementById('labo-eval-bar-track')"
        ".classList.contains('labo-eval-bar-flipped')"
    ) is True


def test_labo_flip_conserve_piece_et_surbrillance_affichees(labo_flip_state):
    """Les cases sont identifiées par coordonnée (labo-sq-{file}-{rank}),
    pas par position visuelle : une pièce et une surbrillance déjà
    affichées sur e2 (file=4, rank=1) doivent rester sur e2 après
    retournement, pas glisser sur une autre case."""
    page = labo_flip_state
    page.evaluate(
        """() => {
            const sq = document.getElementById('labo-sq-4-1');
            sq.innerHTML = '♙';
            sq.classList.add('last-move-to');
        }"""
    )
    page.evaluate("() => laboFlipBoard()")
    assert page.evaluate(
        "() => document.getElementById('labo-sq-4-1').innerHTML"
    ) == "♙"
    assert page.evaluate(
        "() => document.getElementById('labo-sq-4-1')"
        ".classList.contains('last-move-to')"
    ) is True


def test_labo_init_reinitialise_toujours_l_orientation_normale(labo_flip_state):
    """Pas de mémorisation du retournement manuel entre deux ouvertures du
    laboratoire : une nouvelle session (`labo_init`) repart toujours
    Blancs en bas, même si l'écran précédent était resté retourné."""
    page = labo_flip_state
    page.evaluate("() => laboFlipBoard()")
    assert page.evaluate("() => _laboBoardFlipped") is True

    _declencher_evenement_socket_client(page, "labo_init", {
        "human_color": "white", "engine_label": "Test",
    })

    assert page.evaluate("() => _laboBoardFlipped") is False
    assert _premier_sq_id(page) == "labo-sq-0-7"
    assert page.evaluate(
        "() => document.getElementById('labo-eval-bar-track')"
        ".classList.contains('labo-eval-bar-flipped')"
    ) is False


# ── Point 2 : case "Mode virtuel" verrouillée sans échiquier connecté ──────

_SELECTEURS_CHK = [
    ("pedagogique", ".menu-card-primary .menu-card-chk"),
    # Scopé à #wrap-labo depuis #481 : la carte « Finales » partage aussi
    # la classe .menu-card-secondary (même style de carte à case « Mode
    # virtuel »), qui n'identifie donc plus Labo à elle seule.
    ("labo",        "#wrap-labo .menu-card-secondary .menu-card-chk"),
    ("exercices",   ".ouvertures-chk-label .menu-card-chk"),
]


@pytest.fixture
def virtuel_lock_state(at_menu):
    page = at_menu
    yield page
    # État de base pour les fichiers e2e suivants : pas d'échiquier.
    _declencher_evenement_socket_client(page, "board_error", {})


def test_cases_mode_virtuel_cochees_et_verrouillees_sans_echiquier(virtuel_lock_state):
    page = virtuel_lock_state
    _declencher_evenement_socket_client(page, "board_error", {})
    for nom, selecteur in _SELECTEURS_CHK:
        chk = page.locator(selecteur)
        assert chk.is_checked(),  f"case Mode virtuel ({nom}) devrait être cochée sans échiquier"
        assert chk.is_disabled(), f"case Mode virtuel ({nom}) devrait être verrouillée sans échiquier"
        titre = chk.get_attribute("title")
        assert titre, f"case Mode virtuel ({nom}) devrait porter une infobulle quand verrouillée"


def test_cases_mode_virtuel_decochees_et_modifiables_a_la_connexion(virtuel_lock_state):
    """Issue #403 : la connexion d'un échiquier décoche désormais les cases
    (plus de mémorisation d'un état précédent) et les déverrouille."""
    page = virtuel_lock_state
    _declencher_evenement_socket_client(page, "board_ok", {})
    for nom, selecteur in _SELECTEURS_CHK:
        chk = page.locator(selecteur)
        assert not chk.is_disabled(), f"case Mode virtuel ({nom}) devrait être modifiable avec échiquier"
        assert not chk.is_checked(), f"case Mode virtuel ({nom}) devrait être décochée à la connexion de l'échiquier"
    # Librement cochable/décochable (Pédagogique, à titre d'exemple).
    chk_ped = page.locator(".menu-card-primary .menu-card-chk")
    chk_ped.check()
    assert chk_ped.is_checked()
    chk_ped.uncheck()
    assert not chk_ped.is_checked()


def test_connexion_deconnexion_reconnexion_applique_la_regle_a_chaque_transition(virtuel_lock_state):
    """Issue #403 : remplace la mémorisation #400 (restauration d'un état
    précédent) — la case suit désormais strictement l'état de connexion de
    l'échiquier à chaque transition, sans jamais se souvenir d'un choix
    antérieur."""
    page = virtuel_lock_state
    chk_ped = page.locator(".menu-card-primary .menu-card-chk")

    _declencher_evenement_socket_client(page, "board_ok", {})
    assert not chk_ped.is_checked()
    assert not chk_ped.is_disabled()

    # L'utilisateur recoche la case à la main pendant que l'échiquier reste
    # connecté — doit être respecté (voir test suivant), mais la
    # déconnexion qui suit doit malgré tout re-verrouiller cochée.
    chk_ped.check()
    _declencher_evenement_socket_client(page, "board_error", {})
    assert chk_ped.is_checked()
    assert chk_ped.is_disabled()

    # Reconnexion : décochée à nouveau, jamais restaurée dans un état
    # mémorisé (ici, "cochée", laissé par l'utilisateur avant la
    # déconnexion précédente).
    _declencher_evenement_socket_client(page, "board_ok", {})
    assert not chk_ped.is_checked()
    assert not chk_ped.is_disabled()


def test_choix_manuel_conserve_tant_que_l_echiquier_reste_connecte(virtuel_lock_state):
    """La règle ne s'applique qu'aux CHANGEMENTS d'état de connexion — un
    évènement redondant signalant un état déjà connu (ex. un nouveau
    `board_ok` alors que l'échiquier était déjà connecté) ne doit jamais
    écraser le choix manuel de l'utilisateur."""
    page = virtuel_lock_state
    chk_ped = page.locator(".menu-card-primary .menu-card-chk")

    _declencher_evenement_socket_client(page, "board_ok", {})
    assert not chk_ped.is_checked()
    chk_ped.check()
    assert chk_ped.is_checked()

    # Évènement board_ok redondant (même état de connexion) : pas d'écrasement.
    _declencher_evenement_socket_client(page, "board_ok", {})
    assert chk_ped.is_checked()


# ── Point 2 (suite) : garde-fou serveur — jamais de partie sans échiquier ──

def test_labo_lance_sans_echiquier_virtual_false_ne_bloque_jamais(at_menu):
    """Action réelle envoyée au serveur réel de la suite e2e (pas une
    simulation socket côté client) : `virtual` absent (donc faux côté
    client) sur "mode"/"labo", alors qu'aucun échiquier n'est — et n'a
    jamais été — connecté côté serveur pour toute cette suite
    (ALCHESS_SKIP_BOARD=1, voir conftest.py). Avant le garde-fou serveur
    ajouté par #400, ce scénario laissait `_run_labo_session` attendre en
    vain un échiquier physique inexistant puis abandonner en silence : le
    laboratoire restait bloqué sur "Connexion à l'échiquier…" sans jamais
    recevoir `labo_init`, sans la moindre erreur affichée. Désormais,
    `virtual` est forcé à vrai côté serveur dès que l'échiquier n'est pas
    réellement "ok" : la session démarre normalement, en virtuel."""
    page = at_menu
    page.evaluate("() => sendAction({type: 'mode', value: 'labo'})")
    page.wait_for_selector("#screen-labo", state="visible", timeout=15000)
    # Avant #400 : jamais atteint (labo_init jamais envoyé, session bloquée
    # en silence côté serveur) — la session démarre désormais normalement.
    page.wait_for_function(
        "() => document.getElementById('labo-engine-label').textContent.length > 0",
        timeout=15000,
    )
    _retour_menu(page)
    # Laisser le temps à la session labo réelle (moteur Stockfish inclus)
    # de finir sa fermeture côté serveur avant de rendre la main aux tests
    # suivants. Constaté en déboguant ce test (latence préexistante, pas
    # introduite par #400) : labo_session.py::_run_labo_session traite
    # "back_menu" dans SON PROPRE fil, séparé de celui qui a déjà renvoyé
    # l'écran menu au navigateur (server.py::on_action), et referme
    # l'échiquier virtuel ET le moteur (session.quit(), potentiellement
    # lent) avant de rappeler lui-même set_app_state("menu") — un second
    # évènement "app_state" redondant, envoyé à retardement. Sans cette
    # pause, ce second évènement peut arriver pendant un test SUIVANT déjà
    # reparti sur un autre écran (ex. Outils Exercices) et l'y faire
    # brutalement revenir au menu en pleine interaction — observé de façon
    # reproductible sur `test_outils_exercices_e2e.py` enchaîné juste après
    # celui-ci. Signalé dans le rapport de clôture plutôt que corrigé dans
    # labo_session.py, hors périmètre de #400 et partagé avec d'autres
    # modes (même redondance après pedagogique/exercices/retranscription).
    page.wait_for_timeout(2000)

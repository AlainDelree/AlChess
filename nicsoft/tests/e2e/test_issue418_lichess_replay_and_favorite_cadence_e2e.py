"""
nicsoft/tests/e2e/test_issue418_lichess_replay_and_favorite_cadence_e2e.py
— AlChess

Issue #418 : deux correctifs indépendants sur l'écran Lichess, testés ici
côté navigateur (app.js) — aucun appel réel à Lichess, aucun échiquier
physique.

Partie A — « Rejouer avec les mêmes réglages » (fenêtre "Partie annulée",
#415) : `lichessAbortedReplay()` ne transmettait jamais `opponent_type`/
`rated` dans son `sendAction({type: "start_lichess", ...})` — le serveur
retombait alors sur son défaut "ai" (`launch_lichess()`,
game_manager_modes/lichess.py), rejouant silencieusement contre l'IA de
Lichess une partie qui était contre un humain. `window.sendAction` est
remplacé pour CAPTURER l'action sans l'émettre réellement (même procédé
que test_issue365_lichess_sans_echiquier_e2e.py/
test_issue402_labo_connecting_timeout_e2e.py) — aucune vraie recherche
Lichess n'est donc jamais lancée par ces tests.

Partie B — cadence favorite mémorisée (config.json, `config_get`/
`config_save` — même mécanisme que `lichess_puzzle_session_size`) et
appliquée comme sélection initiale de `#cfg-lichess-cadence` à l'ouverture
de l'écran. `#cfg-lichess-cadence` existe en permanence dans le DOM (SPA à
page unique, cf. docs/contexte/architecture.md) : les tests qui ne portent
que sur la logique de résolution (défaut/repli) appellent directement les
fonctions app.js sans naviguer jusqu'à l'écran ; le test de persistance
réelle (round-trip serveur) navigue, lui, pour de vrai.

Page/session e2e PARTAGÉE : chaque test restaure l'état de base (cadence
favorite réinitialisée à "" côté serveur si modifiée réellement, écran
menu) en terminant son tour."""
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
        page.evaluate("sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


# ═══════════════════════════════════════════════════════════════════════
# Partie A — Rejouer avec les mêmes réglages (#418, point 1)
# ═══════════════════════════════════════════════════════════════════════

@pytest.fixture
def capture_send_action(at_menu):
    """Remplace `window.sendAction` pour capturer l'action SANS l'émettre
    réellement vers le serveur (même procédé que #365/#402) — aucune vraie
    recherche/partie Lichess n'est donc jamais déclenchée par ce test."""
    page = at_menu
    page.evaluate(
        "() => { window.__sendActionAvant418 = window.sendAction; "
        "window.__capturedAction418 = null; "
        "window.sendAction = (a) => { window.__capturedAction418 = a; }; }"
    )
    yield page
    page.evaluate(
        "() => { window.sendAction = window.__sendActionAvant418; "
        "delete window.__sendActionAvant418; delete window.__capturedAction418; }"
    )
    _go_menu(page)


def _replay(page, replay_settings, message_key="lichess.annulee_avant_debut", title_key=None):
    data = {"message_key": message_key, "replay_settings": replay_settings}
    if title_key:
        data["title_key"] = title_key
    _declencher_evenement_socket_client(page, "lichess_aborted", data)
    page.wait_for_selector("#lichess-aborted-overlay", state="visible", timeout=5000)
    page.evaluate("() => lichessAbortedReplay()")
    return page.evaluate("() => window.__capturedAction418")


def test_replay_humaine_classee_transmet_opponent_type_et_rated(capture_send_action):
    """Partie classée contre un humain, annulée : le rejeu doit relancer
    une recherche HUMAINE classée — reproduction directe + correction du
    bug signalé."""
    action = _replay(capture_send_action, {
        "level": 0, "cadence": "30+0", "color": "black", "player": "Testeur e2e",
        "opponent_type": "human", "rated": True,
    })
    assert action["type"] == "start_lichess"
    assert action["opponent_type"] == "human"
    assert action["rated"] is True
    assert action["cadence"] == "30+0"
    assert action["color"] == "black"
    # Issue #431 : plus de champ "Nom" saisi — lichessAbortedReplay() ne
    # transmet plus "player" dans l'action de rejeu (le vrai pseudo sera
    # résolu depuis le gameFull de la nouvelle partie), jamais une valeur
    # porteuse d'un ancien replay_settings.
    assert "player" not in action
    assert not capture_send_action.locator("#lichess-aborted-overlay").is_visible()


def test_replay_humaine_amicale_transmet_rated_false(capture_send_action):
    """Idem, partie amicale — `rated` doit rester False (jamais oublié ni
    forcé à True)."""
    action = _replay(capture_send_action, {
        "level": 0, "cadence": "15+10", "color": "white", "player": "Testeur e2e",
        "opponent_type": "human", "rated": False,
    })
    assert action["opponent_type"] == "human"
    assert action["rated"] is False


def test_replay_humaine_autre_cadence_preservee(capture_send_action):
    """Une cadence différente du défaut (ici 60+0) doit être transmise
    telle quelle, jamais remplacée par 15+10."""
    action = _replay(capture_send_action, {
        "level": 0, "cadence": "60+0", "color": "random", "player": "Testeur e2e",
        "opponent_type": "human", "rated": True,
    })
    assert action["cadence"] == "60+0"
    assert action["opponent_type"] == "human"


def test_replay_ia_reste_ia(capture_send_action):
    """Partie contre l'IA de Lichess, annulée : le rejeu doit rester
    contre l'IA — jamais l'inverse (bascule humain -> IA était le bug ;
    l'inverse ne doit pas non plus se produire)."""
    action = _replay(capture_send_action, {
        "level": 5, "cadence": "15+10", "color": "white", "player": "Testeur e2e",
        "opponent_type": "ai", "rated": False,
    })
    assert action["opponent_type"] == "ai"
    assert action["level"] == 5
    assert action["rated"] is False


def test_replay_disponible_aussi_pour_fin_inconnue(capture_send_action):
    """Issue #418, point 2 : le bouton "Rejouer" reste disponible et
    fonctionnel pour "unknownFinish" (fin ambiguë, jamais une vraie
    annulation, voir #415) — c'est un cas où relancer avec les mêmes
    réglages a toujours un sens (aucune partie conclue normalement)."""
    action = _replay(
        capture_send_action,
        {"level": 0, "cadence": "15+10", "color": "black", "player": "X",
         "opponent_type": "human", "rated": True},
        message_key="lichess.fin_cause_inconnue", title_key="lichess.fin_inconnue_titre",
    )
    assert action["opponent_type"] == "human"


def test_replay_sans_reglages_ne_fait_rien(capture_send_action):
    """Non-régression #415 : un `lichess_aborted` sans `replay_settings`
    (ex. retour menu explicite ailleurs) ne doit déclencher aucune
    action si l'utilisateur clique quand même sur "Rejouer" — jamais
    d'action avec des champs absents/indéfinis."""
    page = capture_send_action
    _declencher_evenement_socket_client(page, "lichess_aborted", {
        "message_key": "lichess.fin_cause_inconnue", "replay_settings": None,
    })
    page.wait_for_selector("#lichess-aborted-overlay", state="visible", timeout=5000)
    page.evaluate("() => lichessAbortedReplay()")
    action = page.evaluate("() => window.__capturedAction418")
    assert action is None


# ═══════════════════════════════════════════════════════════════════════
# Partie B — Cadence favorite par défaut (#418, point 4)
# ═══════════════════════════════════════════════════════════════════════

@pytest.fixture
def cadence_select(at_menu):
    """`#cfg-lichess-cadence` existe en permanence dans le DOM (SPA à page
    unique) — ces tests manipulent directement les fonctions app.js sans
    naviguer jusqu'à l'écran de configuration Lichess, sauf le test de
    persistance réelle ci-dessous qui, lui, navigue pour de vrai."""
    page = at_menu
    yield page
    # Jamais de modification réelle de config.json par ce groupe de tests
    # (lichessSetFavoriteCadence() n'est appelée que par le test de
    # persistance, qui restaure lui-même) — rien à restaurer ici.
    page.evaluate(
        "() => { _lichessFavoriteCadence = ''; _lichessApplyFavoriteCadenceSelection(); }"
    )


def test_favorite_cadence_appliquee_a_la_resolution(cadence_select):
    """Une cadence favorite valide est bien celle résolue/sélectionnée."""
    page = cadence_select
    page.evaluate(
        "() => { _lichessFavoriteCadence = '30+0'; _lichessApplyFavoriteCadenceSelection(); }"
    )
    assert page.locator("#cfg-lichess-cadence").input_value() == "30+0"
    note = page.locator("#lichess-cadence-favorite-note").text_content()
    assert "30" in note
    assert page.locator("#btn-lichess-cadence-favorite").is_disabled()


def test_sans_cadence_favorite_defaut_15_10(cadence_select):
    """Aucune favorite mémorisée (valeur vide, comme config.json neuf) :
    repli sur 15+10 (comportement actuel inchangé)."""
    page = cadence_select
    page.evaluate(
        "() => { _lichessFavoriteCadence = ''; _lichessApplyFavoriteCadenceSelection(); }"
    )
    assert page.locator("#cfg-lichess-cadence").input_value() == "15+10"


def test_cadence_favorite_invalide_repli_15_10_sans_erreur(cadence_select):
    """Une cadence favorite devenue invalide (ex. préréglage retiré, ou
    valeur corrompue) retombe sur 15+10 sans erreur JS."""
    page = cadence_select
    page.evaluate(
        "() => { _lichessFavoriteCadence = '99+99'; _lichessApplyFavoriteCadenceSelection(); }"
    )
    assert page.locator("#cfg-lichess-cadence").input_value() == "15+10"


def test_bouton_definir_favorite_se_desactive_une_fois_favorite(cadence_select):
    """Le bouton "Définir comme cadence par défaut" s'affiche différemment
    (désactivé) une fois que la sélection courante EST déjà la favorite —
    indication claire de la cadence favorite actuelle."""
    page = cadence_select
    page.evaluate(
        "() => { _lichessFavoriteCadence = '60+0'; _lichessApplyFavoriteCadenceSelection(); }"
    )
    btn = page.locator("#btn-lichess-cadence-favorite")
    assert btn.is_disabled()
    # `#cfg-lichess-cadence` vit sur un écran non affiché ici (menu) — SPA
    # à page unique (voir docstring du fichier) : `select_option()` exige
    # la visibilité, donc valeur posée directement puis ré-appliquée par
    # la même fonction que l'évènement "onchange" réel du <select>.
    page.evaluate("() => { document.getElementById('cfg-lichess-cadence').value = '10+0'; }")
    page.evaluate("() => _lichessUpdateCadenceFavoriteUI()")
    assert not btn.is_disabled()


def test_favorite_cadence_persiste_apres_relance_simulee(at_menu):
    """Round-trip réel (config_save puis config_get/config_data, comme à
    une relance de l'application) : la cadence choisie comme favorite est
    bien celle proposée à l'ouverture SUIVANTE de l'écran de
    configuration Lichess."""
    page = at_menu

    def _entrer_et_attendre_config_data(page):
        # Attache le listener temporaire AVANT de déclencher la navigation
        # (qui émet elle-même "config_get" côté app.js) : les callbacks
        # d'un même évènement socket.io s'exécutent dans leur ordre
        # d'attachement, donc le VRAI gestionnaire de app.js (attaché au
        # chargement de la page, avant ce test) a déjà fini de s'exécuter
        # quand cette promesse se résout — sans cette garantie, la suite
        # du test peut s'exécuter AVANT que ce premier round-trip
        # config_get/config_data n'ait fini d'appliquer la cadence
        # favorite déjà connue, et l'écraser après coup (course observée
        # en pratique).
        page.evaluate(
            "() => new Promise((resolve) => { "
            "const once = () => { socket.off('config_data', once); resolve(); }; "
            "socket.on('config_data', once); "
            "sendAction({type: 'mode', value: 'lichess'}); "
            "})"
        )
        page.wait_for_selector("#screen-config-lichess", state="visible", timeout=5000)

    _entrer_et_attendre_config_data(page)
    page.locator("#cfg-lichess-cadence").select_option("60+0")
    # `config_save` n'est pas acquittée par lichessSetFavoriteCadence() —
    # attend explicitement "config_saved" (réponse réelle du serveur de
    # test) avant de naviguer : sans cette attente, la navigation suivante
    # peut relire config.json AVANT que l'écriture disque de cette
    # sauvegarde ne soit terminée (course observée en pratique).
    page.evaluate(
        "() => new Promise((resolve) => { "
        "const once = () => { socket.off('config_saved', once); resolve(); }; "
        "socket.on('config_saved', once); "
        "lichessSetFavoriteCadence(); "
        "})"
    )
    page.wait_for_function(
        "document.getElementById('btn-lichess-cadence-favorite').disabled === true",
        timeout=5000,
    )

    try:
        # Retour au menu puis réouverture — simule une nouvelle ouverture
        # de l'écran, y compris après relance (round-trip réel, rien de
        # simulé ici : le serveur de test répond réellement à config_get).
        page.evaluate("sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)
        _entrer_et_attendre_config_data(page)
        assert page.locator("#cfg-lichess-cadence").input_value() == "60+0"
    finally:
        # Restaure le défaut pour ne jamais influencer les tests suivants
        # de la session e2e partagée — attend aussi "config_saved" (même
        # raison que ci-dessus).
        page.evaluate(
            "() => new Promise((resolve) => { "
            "const once = () => { socket.off('config_saved', once); resolve(); }; "
            "socket.on('config_saved', once); "
            "socket.emit('config_save', { lichess_favorite_cadence: '' }); "
            "})"
        )
        _go_menu(page)


def test_favorite_ne_modifie_pas_le_rejeu(capture_send_action):
    """Issue #418, point 4 : la cadence favorite ne doit jamais influencer
    le rejeu après annulation — celui-ci reprend la cadence DE LA PARTIE
    ANNULÉE, jamais la favorite mémorisée."""
    page = capture_send_action
    page.evaluate(
        "() => { _lichessFavoriteCadence = '90+30'; _lichessApplyFavoriteCadenceSelection(); }"
    )
    action = _replay(page, {
        "level": 0, "cadence": "10+0", "color": "white", "player": "Testeur e2e",
        "opponent_type": "human", "rated": True,
    })
    assert action["cadence"] == "10+0"
    page.evaluate(
        "() => { _lichessFavoriteCadence = ''; _lichessApplyFavoriteCadenceSelection(); }"
    )

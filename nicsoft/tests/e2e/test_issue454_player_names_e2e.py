"""
nicsoft/tests/e2e/test_issue454_player_names_e2e.py — AlChess

Issue #454 : Paramètres → « Mes noms de joueur » — enregistré localement
(data/config.json via config_save/config_get, même mécanisme que
lichess_favorite_cadence #418), rechargé au démarrage, et utilisé en plus
des identités apprises en session (#451, `_knownUserNames`) pour orienter
l'échiquier d'analyse (Noirs en bas) — sans jamais passer par Lichess ni le
formulaire Pédagogique après un redémarrage.

Couvre :
  - enregistrement puis rechargement de la liste après un « redémarrage »
    simulé (round-trip réel config_save → config_get sur le VRAI
    config.json isolé du serveur de test, comme test_issue418 — `page.
    reload()` interdit, voir test_issue439 : ouvrirait une nouvelle session
    socket.io, contraire à « UNE page Playwright + UNE session socket.io ».
    `_knownUserNames` est vidé juste avant (`_simuler_redemarrage`) pour
    prouver que l'orientation vient bien de la liste rechargée, pas d'une
    identité déjà apprise plus tôt dans cette session partagée — exactement
    le même procédé que `_forcer_flip` dans test_issue451) ;
  - orientation Noirs en bas d'un PGN chargé juste après, sans aucun appel à
    Lichess ni au formulaire Pédagogique ;
  - ajout automatique du pseudo Lichess connu (callback "lichess_test_result"
    rejouée directement, aucun jeton ni appel réseau réel — même procédé que
    test_issue451::_enregistrer_pseudo_lichess), sans doublon (casse/espaces
    ignorés) ; l'ajout/dédoublonnage réel côté serveur (data/config.json)
    est lui couvert par nicsoft/tests/test_issue454_player_names.py.

État de base restauré en fin de fichier : liste de noms remise à vide,
onglet "Mes parties AlChess" (déjà rétabli par le retour au menu normal) et
retour à l'écran menu. `_knownUserNames` n'est jamais nettoyé (comme
test_issue451) : les identités apprises en session sont censées persister
tant que la page reste ouverte.
"""
import pytest

pytestmark = pytest.mark.slow


def _retour_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("() => { sendAction({type: 'back_menu'}); }")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _config_save_et_attendre(page, payload):
    page.evaluate(
        "(payload) => new Promise((resolve) => { "
        "const once = () => { socket.off('config_saved', once); resolve(); }; "
        "socket.on('config_saved', once); "
        "socket.emit('config_save', payload); "
        "})",
        payload,
    )


def _config_get_et_attendre(page):
    return page.evaluate(
        "() => new Promise((resolve) => { "
        "const once = (data) => { socket.off('config_data', once); resolve(data); }; "
        "socket.on('config_data', once); "
        "socket.emit('config_get', {}); "
        "})"
    )


def _simuler_redemarrage(page):
    """Simule un redémarrage côté page : `_knownUserNames` repart vide
    (comme à un tout nouveau chargement du script app.js), puis la config
    réellement écrite sur disque est relue (round-trip serveur réel, pas de
    page.reload() — voir docstring du fichier)."""
    page.evaluate("() => { _knownUserNames.clear(); }")
    return _config_get_et_attendre(page)


def _champ_noms(page):
    return page.evaluate(
        "() => { const el = document.getElementById('param-player-names'); return el ? el.value : null; }"
    )


def _declencher_evenement_socket_client(page, event, data):
    page.evaluate(
        "([event, data]) => { "
        "const cbs = socket.listeners(event) || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, data],
    )


def _charger_pgn_colle(page, pgn, depuis_menu=True):
    if depuis_menu:
        page.locator("button.menu-btn-analyse").click()
        page.wait_for_selector("#panel-gameover", state="visible", timeout=5000)
    page.locator("#panel-gameover button[data-action=\"toggle_coller_pgn\"]").click()
    page.locator("#coller-pgn-input").fill(pgn)
    page.locator("button[data-action=\"charger_pgn_colle\"]").click()
    page.wait_for_selector("#btn-review-prev:not([disabled])", timeout=5000)


def _est_flipped(page):
    return page.evaluate("() => _boardFlipped")


def _forcer_flip(page, flipped):
    page.evaluate("(v) => { _boardFlipped = v; }", flipped)


def test_enregistrement_et_rechargement_apres_redemarrage_simule(at_menu):
    page = at_menu
    _config_save_et_attendre(page, {"player_names": " Alain , athanatos123 "})
    try:
        data = _simuler_redemarrage(page)
        assert data["player_names"] == ["Alain", "athanatos123"]
        # Champ Paramètres rempli par config_data, même sans avoir visité
        # l'écran Paramètres au préalable (élément toujours dans le DOM, SPA
        # à page unique).
        assert _champ_noms(page) == "Alain, athanatos123"
    finally:
        _config_save_et_attendre(page, {"player_names": ""})
        _retour_menu(page)


def test_nom_enregistre_oriente_analyse_sans_lichess_ni_pedagogique(at_menu):
    page = at_menu
    _config_save_et_attendre(page, {"player_names": "Alain, athanatos123"})
    try:
        _simuler_redemarrage(page)
        _retour_menu(page)
        _forcer_flip(page, False)

        # Chargement direct de l'écran Analyse (aucun passage par Lichess ni
        # par le formulaire Pédagogique) — le joueur Noir du PGN correspond
        # à un des noms enregistrés (casse différente, espaces superflus).
        pgn = '[White "Adversaire"]\n[Black "  ATHANATOS123  "]\n[Result "*"]\n\n1. d4 d5 2. c4 e6 *'
        _charger_pgn_colle(page, pgn)

        assert _est_flipped(page) is True

        _retour_menu(page)
    finally:
        _config_save_et_attendre(page, {"player_names": ""})
        _retour_menu(page)


def test_pseudo_lichess_connu_ajoute_automatiquement_sans_doublon(at_menu):
    page = at_menu
    _config_save_et_attendre(page, {"player_names": "Alain"})
    try:
        _simuler_redemarrage(page)

        # Pseudo Lichess confirmé (callback "lichess_test_result" rejouée
        # directement — aucun jeton ni appel réseau réel, voir docstring).
        # Le champ `player_names` du payload reflète ce que le serveur réel
        # renvoie désormais (config_manager.add_player_name), simulé ici
        # pour vérifier UNIQUEMENT la réaction de la page — l'ajout/
        # dédoublonnage réel sur data/config.json est couvert par
        # nicsoft/tests/test_issue454_player_names.py.
        _declencher_evenement_socket_client(page, "lichess_test_result", {
            "status": "ok", "account": "ZeTesteur454",
            "player_names": ["Alain", "ZeTesteur454"],
            "has_board_play": True, "scopes": ["board:play"],
        })
        assert _champ_noms(page) == "Alain, ZeTesteur454"

        # Un second test avec le même pseudo (casse différente) — jamais de
        # doublon, le serveur réel renverrait la même liste inchangée.
        _declencher_evenement_socket_client(page, "lichess_test_result", {
            "status": "ok", "account": "zetesteur454",
            "player_names": ["Alain", "ZeTesteur454"],
            "has_board_play": True, "scopes": ["board:play"],
        })
        assert _champ_noms(page) == "Alain, ZeTesteur454"

        _retour_menu(page)
        _forcer_flip(page, False)
        pgn = '[White "Adversaire"]\n[Black "ZeTesteur454"]\n[Result "*"]\n\n1. d4 d5 2. c4 e6 *'
        _charger_pgn_colle(page, pgn)
        assert _est_flipped(page) is True

        _retour_menu(page)
    finally:
        _config_save_et_attendre(page, {"player_names": ""})
        _retour_menu(page)

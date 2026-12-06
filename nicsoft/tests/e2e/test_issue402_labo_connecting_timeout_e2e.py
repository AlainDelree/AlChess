"""
nicsoft/tests/e2e/test_issue402_labo_connecting_timeout_e2e.py — AlChess

Issue #402, exigence "dans tous les cas" : l'écran « Connexion à
l'échiquier… » du laboratoire (overlay `#labo-loading`, mode physique)
doit avoir un délai maximum (`LABO_CONNECTING_TIMEOUT_MS`, app.js) au-delà
duquel un message d'erreur clair apparaît avec un moyen de réessayer ou de
revenir au menu, au lieu d'un chargement sans fin.

Tests purement côté client (simulation d'événements socket, même procédé
que test_issue400_laboratoire_flip_et_virtuel_verrouille_e2e.py /
test_issue366_regrisage_echiquier_e2e.py) — on invoque directement
`_laboLoadingTimeout()` plutôt que d'attendre réellement
LABO_CONNECTING_TIMEOUT_MS (10s) pour un test rapide et déterministe.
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


def _entrer_labo_physique(page):
    """Simule l'entrée dans le laboratoire en mode physique (overlay de
    connexion visible) — sans attendre un vrai échiquier. `_virtualMode`
    est une variable de script top-level (pas sur `window`) : on passe par
    la fonction existante toggleVirtualMode() plutôt que de la réassigner
    directement, pour la même raison que laboFlipBoard()/t() sont déjà
    appelées ainsi dans test_issue400_laboratoire_flip_et_virtuel_
    verrouille_e2e.py (fonctions top-level, accessibles globalement)."""
    page.evaluate("() => toggleVirtualMode(false)")
    _declencher_evenement_socket_client(page, "app_state", {"state": "labo"})
    page.wait_for_selector("#screen-labo", state="visible", timeout=5000)


@pytest.fixture
def labo_timeout_state(at_menu):
    page = at_menu
    page.evaluate(
        "() => { "
        "window.__sendActionAvant402 = window.sendAction; "
        "window.__actions402 = []; "
        "window.sendAction = (a) => { window.__actions402.push(a); }; "
        "}"
    )
    yield page
    page.evaluate("() => { window.sendAction = window.__sendActionAvant402; }")
    # État de base propre pour les fichiers e2e suivants (voir test_issue400) :
    # pas d'échiquier, _virtualMode remis à sa valeur par défaut (false).
    page.evaluate("() => toggleVirtualMode(false)")
    _retour_menu(page)
    _declencher_evenement_socket_client(page, "board_error", {})


def test_labo_loading_affiche_le_spinner_en_mode_physique(labo_timeout_state):
    page = labo_timeout_state
    _entrer_labo_physique(page)
    assert page.locator("#labo-loading").is_visible()
    assert page.locator("#labo-loading-spinner-wrap").is_visible()
    assert not page.locator("#labo-loading-error").is_visible()


def test_labo_loading_jamais_affiche_en_mode_virtuel(labo_timeout_state):
    page = labo_timeout_state
    page.evaluate("() => toggleVirtualMode(true)")
    _declencher_evenement_socket_client(page, "app_state", {"state": "labo"})
    page.wait_for_selector("#screen-labo", state="visible", timeout=5000)
    assert not page.locator("#labo-loading").is_visible()


def test_labo_board_fen_update_annule_le_delai_et_masque_le_chargement(labo_timeout_state):
    """Un échiquier qui répond avant le délai maximum doit normalement
    masquer le chargement — jamais de message d'erreur affiché ensuite."""
    page = labo_timeout_state
    _entrer_labo_physique(page)
    _declencher_evenement_socket_client(page, "board_fen_update", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
    })
    assert not page.locator("#labo-loading").is_visible()
    # Le minuteur a bien été annulé : déclencher le callback de délai
    # manuellement ne doit plus rien afficher (sinon il aurait fallu
    # attendre LABO_CONNECTING_TIMEOUT_MS réel pour le constater).
    page.evaluate("() => _laboLoadingTimeout()")
    assert not page.locator("#labo-loading-error").is_visible()


def test_labo_delai_depasse_affiche_erreur_avec_reessayer_et_retour_menu(labo_timeout_state):
    page = labo_timeout_state
    _entrer_labo_physique(page)

    page.evaluate("() => _laboLoadingTimeout()")

    assert page.locator("#labo-loading-error").is_visible()
    assert not page.locator("#labo-loading-spinner-wrap").is_visible()
    assert page.locator(".labo-loading-error-text").inner_text()

    retry_label = page.evaluate("() => t('labo.loading.retry')")
    page.locator("#labo-loading-error .btn", has_text=retry_label).click()
    actions = page.evaluate("() => window.__actions402")
    assert any(a.get("type") == "mode" and a.get("value") == "labo" for a in actions)


def test_labo_delai_depasse_bouton_retour_menu_envoie_back_menu(labo_timeout_state):
    page = labo_timeout_state
    _entrer_labo_physique(page)
    page.evaluate("() => _laboLoadingTimeout()")

    retour_label = page.evaluate("() => t('common.retour_menu')")
    page.locator("#labo-loading-error .btn", has_text=retour_label).click()
    actions = page.evaluate("() => window.__actions402")
    assert any(a.get("type") == "back_menu" for a in actions)


def test_labo_delai_depasse_ne_s_affiche_plus_apres_avoir_quitte_l_ecran(labo_timeout_state):
    """Si le minuteur arrive à échéance alors que l'écran du laboratoire a
    déjà été quitté (retour menu avant les 10s), rien ne doit s'afficher.
    `sendAction` est capturé sans relais réel par la fixture (voir
    labo_timeout_state) : le retour au menu est simulé comme l'entrée dans
    le laboratoire, par un évènement socket plutôt que par back_menu."""
    page = labo_timeout_state
    _entrer_labo_physique(page)
    _declencher_evenement_socket_client(page, "app_state", {"state": "menu"})
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)

    page.evaluate("() => _laboLoadingTimeout()")
    assert not page.locator("#labo-loading-error").is_visible()

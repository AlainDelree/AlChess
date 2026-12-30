"""
nicsoft/tests/e2e/test_issue545_lichess_lost_response_e2e.py — AlChess

Issue #545, suite de la #544 : l'essai réel d'Alain montrait encore l'écran
Puzzles/Parties en ligne bloqué pour toujours après une coupure — plus
AUCUNE vérification réseau n'atteignait le serveur, même longtemps après le
retour d'internet.

Cause réelle (vrai navigateur, confirmée par lecture du bundle vendoré
nicsoft/web/static/vendor/socket.io/socket.io.min.js) : engine.io-client
ferme LUI-MÊME la liaison dès que le navigateur passe hors ligne, SAUF si
l'adresse est exactement "localhost" — Alain utilise 127.0.0.1, comme ce
serveur de test (voir conftest.py::wait_for_server_url, toujours
"http://127.0.0.1:<port>"). Une vérification lancée à cet instant précis
échoue vite (réseau simulé en échec IMMÉDIAT ici, jamais un blocage DNS
comme dans la #544) ; sa réponse ("lichess_network_status") part alors
vers une liaison déjà fermée et n'arrive donc jamais — sans le correctif,
`_lichessNetworkCheckPending` (app_lichess.js) reste vrai pour toujours,
et `if (_lichessNetworkCheckPending) return;` bloque alors CHAQUE
vérification suivante, y compris celle déclenchée par un nouvel "app_state"
reçu à la reconnexion (voir app.js, écran config_lichess/config_lichess_puzzle).

Reproduit ici de façon déterministe — jamais en rejouant la course exacte
d'un vrai évènement "offline" (qui dépend de l'ordre d'enregistrement des
écouteurs sur `window` et serait fragile en test) : la vérification est
lancée PUIS la liaison est coupée immédiatement après, dans le même appel.
Effet observable identique à une fermeture causée par l'évènement
"offline" réel — la réponse, même très rapide, ne peut de toute façon
jamais atteindre une liaison déjà fermée.

Sans le correctif (garde-fou `_lichessNetworkCheckPendingTimeout`,
app_lichess.js), ce test échoue : l'écran ne se réactive jamais, même
après le retour réel du réseau et la reconnexion de la liaison, bien
au-delà du délai de réactivation accordé.

Jeton Lichess FICTIF, jamais le vrai d'Alain (config.json isolé de la
session e2e). Fichier réseau simulé remis à "" (disponible) en fin de
module.
"""
import time

import pytest

pytestmark = pytest.mark.slow

FAKE_TOKEN = "lip_e2e_fake_token_issue545_jamais_reel"
REACTIVATION_DEADLINE_S = 30


def go_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


@pytest.fixture(scope="module", autouse=True)
def _jeton_fictif(page, lichess_fake_network_file_path):
    """Même mécanisme que test_issue544_lichess_network_reactivation_e2e.py
    — jeton fictif posé le temps du module, jamais le vrai jeton d'Alain."""
    lichess_fake_network_file_path.write_text("", encoding="utf-8")
    page.evaluate("(token) => { socket.emit('config_save', {lichess_token: token}); }", FAKE_TOKEN)
    page.wait_for_timeout(300)  # laisser le serveur écrire/accuser réception
    yield
    lichess_fake_network_file_path.write_text("", encoding="utf-8")
    page.evaluate("() => { socket.emit('config_save', {lichess_token_delete: true}); }")
    page.wait_for_timeout(300)
    go_menu(page)


def _wait_reactivated(page, banner_id, button_id, deadline_s):
    """Attend, en ne lisant QUE l'état affiché (jamais en provoquant quoi
    que ce soit), que le bandeau disparaisse et que le bouton redevienne
    cliquable — échoue (retourne None) si ce n'est pas arrivé avant
    `deadline_s`."""
    start = time.monotonic()
    while time.monotonic() - start < deadline_s:
        if not page.locator(f"#{banner_id}").is_visible() and not page.locator(f"#{button_id}").is_disabled():
            return time.monotonic() - start
        time.sleep(0.5)
    return None


def test_reponse_reseau_perdue_ne_bloque_jamais_les_verifications_suivantes(
        page, lichess_fake_network_file_path, at_menu):
    # Condition réelle de la fermeture automatique de la liaison côté
    # socket.io-client (voir docstring) — ce serveur de test tourne
    # toujours sur 127.0.0.1, jamais "localhost" (conftest.py).
    hostname = page.evaluate("() => location.hostname")
    assert hostname != "localhost", "ce test exige 127.0.0.1, jamais localhost (issue #545)"

    lichess_fake_network_file_path.write_text("network_error", encoding="utf-8")
    page.evaluate("sendAction({type: 'mode', value: 'lichess'})")
    page.wait_for_selector("#screen-config-lichess", state="visible", timeout=5000)
    page.wait_for_timeout(500)  # laisser passer la toute première vérification

    assert page.locator("#lichess-network-banner").is_visible()
    assert page.locator("#cfg-lichess-opponent-ai").is_disabled()

    # Vérification lancée PUIS liaison coupée dans la foulée (voir
    # docstring pour l'équivalence avec la fermeture causée par l'évènement
    # "offline" réel) — la réponse à CETTE vérification précise (échec
    # réseau immédiat, déjà simulé ci-dessus) est donc irrémédiablement
    # perdue, quelle que soit sa rapidité.
    assert page.evaluate("() => typeof _lichessNetworkCheckNow === 'function'")
    page.evaluate("() => { _lichessNetworkCheckNow(); socket.disconnect(); }")
    page.wait_for_timeout(500)  # laisser la réponse (perdue) revenir côté serveur

    # Retour d'internet : réseau redevenu disponible, liaison reconnectée —
    # jamais signalé à la main par l'évènement qui débloquerait l'écran.
    lichess_fake_network_file_path.write_text("ok", encoding="utf-8")
    page.evaluate("() => socket.connect()")

    elapsed = _wait_reactivated(page, "lichess-network-banner", "cfg-lichess-opponent-ai", REACTIVATION_DEADLINE_S)
    assert elapsed is not None, (
        f"une seule réponse réseau perdue a bloqué définitivement les vérifications "
        f"suivantes — l'écran Parties en ligne ne s'est pas réactivé en moins de "
        f"{REACTIVATION_DEADLINE_S}s après le retour réel d'internet et la "
        f"reconnexion de la liaison (issue #545)"
    )

    go_menu(page)

"""
nicsoft/tests/test_issue445_erreur_inattendue.py — AlChess

Issue #445, point 2 (volet serveur) : toute exception non prévue levée par
un gestionnaire @socketio.on(...) (ex. "action") doit être consignée avec
sa trace complète et signalée au navigateur par le même message générique
("unexpected_error", message_key="toast.erreur_inattendue") — sans jamais
changer _app_state de façon inexpliquée.

Avant ce correctif, flask_socketio.SocketIO._handle_event() ré-élevait
l'exception telle quelle (aucun default_exception_handler enregistré) et le
logger socket.io par défaut est désactivé (SocketIO(..., logger=False)
implicite) : la requête disparaissait donc sans AUCUNE trace ni réponse —
voir test_sans_filet_l_exception_se_propage_sans_trace ci-dessous, qui
retire le filet pour vérifier que ce test échouerait bien sans lui.

Round-trip via flask_socketio.SocketIO.test_client() (pas un simple appel
Python direct à server.on_action : le filet vit dans le mécanisme de
dispatch de flask_socketio lui-même, _handle_event(), qui n'est traversé
que par ce client de test — un appel direct à on_action() le contournerait
entièrement et ne prouverait rien).
"""
import logging

import pytest

from nicsoft.web import server


@pytest.fixture
def socketio_client(monkeypatch):
    monkeypatch.setattr(server, "_app_state", "playing")
    client = server.socketio.test_client(server.app)
    client.get_received()  # vider les évènements de connexion (app_state, etc.)
    yield client
    # client.disconnect() traverse le vrai handler @socketio.on("disconnect")
    # (server.py) : il arme _disconnect_timer, un vrai threading.Timer de
    # _DISCONNECT_TIMEOUT (30s depuis #483) qui appelle réellement
    # os.kill(os.getpid(), SIGTERM) — ici le PID du worker pytest lui-même,
    # puisque server.py est importé en process, pas lancé en sous-processus.
    # Sans l'annuler explicitement ici, monkeypatch ne protège plus rien
    # après la fin de ce test : le minuteur reste armé en fil daemon et tue
    # toute la suite ~30s plus tard, où qu'elle en soit rendue (observé lors
    # de l'issue #447 : les deux lancements complets demandés mouraient vers
    # 94-96% de progression, sans trace dans journalctl — signal interne, pas
    # externe).
    client.disconnect()
    with server._disconnect_timer_lock:
        if server._disconnect_timer and server._disconnect_timer.is_alive():
            server._disconnect_timer.cancel()
        server._disconnect_timer = None


def _boom(*_args, **_kwargs):
    raise RuntimeError("boom-test-445")


def test_exception_dans_gestionnaire_action_emet_message_generique(socketio_client, monkeypatch, caplog):
    monkeypatch.setattr(server, "set_app_state", _boom)

    with caplog.at_level(logging.ERROR, logger="niclink.server"):
        socketio_client.emit("action", {"type": "back_menu"})

    recu = socketio_client.get_received()
    noms = [paquet["name"] for paquet in recu]
    assert "unexpected_error" in noms
    payload = next(p["args"][0] for p in recu if p["name"] == "unexpected_error")
    assert payload == {"message_key": "toast.erreur_inattendue"}

    # Trace complète consignée (pas seulement le message de l'exception).
    erreurs = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert any("boom-test-445" in r.getMessage() for r in erreurs)
    assert any(r.exc_info for r in erreurs)


def test_exception_dans_gestionnaire_action_ne_change_pas_app_state(socketio_client, monkeypatch):
    monkeypatch.setattr(server, "set_app_state", _boom)

    socketio_client.emit("action", {"type": "back_menu"})

    # set_app_state("menu") a levé AVANT toute mutation — l'état affiché à
    # l'utilisateur reste donc celui d'avant l'action, jamais un retour au
    # menu "réussi" en apparence mais en réalité incohérent.
    assert server._app_state == "playing"


def test_sans_filet_l_exception_se_propage_sans_trace(socketio_client, monkeypatch, caplog):
    """Vérifie que le test ci-dessus échouerait bien sans le filet de
    sécurité (#445) : en retirant le default_exception_handler, la même
    exception se propage telle quelle à travers test_client.emit(), sans
    jamais produire d'évènement "unexpected_error" ni de ligne de journal
    — exactement le symptôme d'origine (retour au menu — ou ici, absence
    totale de réponse — sans aucune explication)."""
    monkeypatch.setattr(server, "set_app_state", _boom)
    monkeypatch.setattr(server.socketio, "default_exception_handler", None)

    with caplog.at_level(logging.ERROR, logger="niclink.server"):
        with pytest.raises(RuntimeError, match="boom-test-445"):
            socketio_client.emit("action", {"type": "back_menu"})

    assert socketio_client.get_received() == []
    assert not any(r.levelno >= logging.ERROR for r in caplog.records)

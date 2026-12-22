"""
nicsoft/tests/test_issue483_disconnect_close_timer.py — AlChess

Issue #483, volet A : journal d'Alain, 22/12/2026 — "on_disconnect() takes 0
positional arguments but 1 was given". Avec Flask-SocketIO 5.6.1 /
python-socketio 5.16.2, une VRAIE déconnexion (contrairement à un simple
appel Python direct à on_disconnect(), voir test_issue337) transmet un
motif au gestionnaire "disconnect" (socketio/server.py::_handle_disconnect
-> _trigger_event('disconnect', namespace, sid, reason)) — l'ancien
on_disconnect() sans paramètre levait donc un TypeError, intercepté en
silence par le filet #445 (@socketio.on_error_default) : la minuterie de
fermeture n'était alors JAMAIS armée, et AlChess restait ouvert en
arrière-plan après fermeture de la page.

Correctif (server.py) : on_disconnect(reason=None) accepte le motif (et
reste appelable sans, comme avant) et le consigne. La minuterie ne démarre
plus que lorsque la DERNIÈRE page connue (compteur _connected_pages,
incrémenté par on_connect/décrémenté par on_disconnect, protégé par
_disconnect_timer_lock) vient de se déconnecter ; une page encore ouverte
ne déclenche jamais la fermeture, et une reconnexion pendant le délai
annule la minuterie — comme avant #483, mais désormais avec le délai porté
à 30s (_DISCONNECT_TIMEOUT).

Round-trip via flask_socketio.SocketIO.test_client() (comme
test_issue445_erreur_inattendue.py) : seul ce client traverse le vrai
mécanisme de dispatch socket.io qui transmet le motif — un appel direct à
server.on_disconnect() (test_issue337) ne le reproduirait pas.
"""
import logging
import os
import signal
import threading

import pytest

from nicsoft.web import server


def _cancel_timer_and_reset():
    with server._disconnect_timer_lock:
        if server._disconnect_timer and server._disconnect_timer.is_alive():
            server._disconnect_timer.cancel()
        server._disconnect_timer = None
        server._connected_pages = 0


@pytest.fixture(autouse=True)
def _reset_server_state():
    _cancel_timer_and_reset()
    yield
    _cancel_timer_and_reset()


@pytest.fixture
def fast_timeout(monkeypatch):
    monkeypatch.setattr(server, "_DISCONNECT_TIMEOUT", 0.05)


@pytest.fixture
def no_real_kill(monkeypatch):
    kill_calls = []
    monkeypatch.setattr(os, "kill", lambda pid, sig: kill_calls.append((pid, sig)))
    return kill_calls


def _connect_client():
    client = server.socketio.test_client(server.app)
    client.get_received()  # vide les évènements de connexion (app_state, etc.)
    return client


def test_vraie_deconnexion_socketio_demarre_la_minuterie(fast_timeout, no_real_kill, caplog):
    """Reproduit #483 : une déconnexion socket.io réelle (motif transmis par
    python-socketio) doit armer la minuterie de fermeture — avant le
    correctif, le TypeError levé par l'ancien on_disconnect() sans
    paramètre était avalé par le filet #445 et aucune minuterie ne
    démarrait jamais (ce test échouait)."""
    client = _connect_client()
    with caplog.at_level(logging.ERROR, logger="niclink.server"):
        client.disconnect()

    # Le TypeError d'origine serait consigné par le filet #445 — sa
    # disparition prouve que le gestionnaire a réellement accepté le motif.
    assert not any("positional argument" in r.getMessage() for r in caplog.records)

    with server._disconnect_timer_lock:
        timer = server._disconnect_timer
    assert isinstance(timer, threading.Timer)
    timer.join(timeout=2)
    assert no_real_kill == [(os.getpid(), signal.SIGTERM)]


def test_motif_de_deconnexion_consigne_dans_le_journal(fast_timeout, no_real_kill, caplog):
    client = _connect_client()
    with caplog.at_level(logging.INFO, logger="niclink.server"):
        client.disconnect()

    assert any("client disconnect" in r.getMessage() for r in caplog.records)
    _cancel_timer_and_reset()


def test_on_disconnect_reste_appelable_sans_motif(fast_timeout, no_real_kill):
    """Chemin direct (#337) : on_disconnect() doit rester utilisable sans
    argument — appelé ainsi par du code qui ne transite pas par un vrai
    paquet socket.io."""
    server.on_disconnect()
    with server._disconnect_timer_lock:
        timer = server._disconnect_timer
    assert isinstance(timer, threading.Timer)


def test_une_page_encore_ouverte_ne_ferme_jamais_alchess(fast_timeout, no_real_kill):
    client_a = _connect_client()
    client_b = _connect_client()

    client_a.disconnect()

    with server._disconnect_timer_lock:
        timer = server._disconnect_timer
        pages = server._connected_pages
    assert pages == 1
    assert timer is None

    client_b.disconnect()


def test_derniere_page_fermee_ferme_alchess_apres_le_delai(fast_timeout, no_real_kill):
    client_a = _connect_client()
    client_b = _connect_client()

    client_a.disconnect()
    client_b.disconnect()

    with server._disconnect_timer_lock:
        timer = server._disconnect_timer
        pages = server._connected_pages
    assert pages == 0
    assert isinstance(timer, threading.Timer)
    timer.join(timeout=2)
    assert no_real_kill == [(os.getpid(), signal.SIGTERM)]


def test_reconnexion_pendant_le_delai_annule_la_fermeture(fast_timeout, no_real_kill):
    client = _connect_client()
    client.disconnect()

    with server._disconnect_timer_lock:
        timer_avant = server._disconnect_timer
    assert isinstance(timer_avant, threading.Timer)

    # Reconnexion (rafraîchissement de page) avant l'expiration du délai.
    reconnected = _connect_client()

    with server._disconnect_timer_lock:
        assert server._disconnect_timer is None
        assert server._connected_pages == 1

    timer_avant.join(timeout=0.3)
    assert no_real_kill == []

    reconnected.disconnect()

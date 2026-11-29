"""
nicsoft/tests/test_issue395_point2_lichess_game_over_ack_timeout.py — AlChess

Issue #395, point 2 (suite de l'étude #394 et du point 1 — voir
test_issue395_point1_lichess_game_over_ack_timeout.py) : l'étude a constaté
qu'aucun acquittement (lichess_ack_game_over ou back_menu) n'avait été
journalisé pour la partie en cause, alors que l'utilisateur était bien
revenu au menu — le fil abandonné par le point 1 (avant son correctif)
restait bloqué en attente d'une action qui ne viendrait jamais.

Correctif : `LichessGame._wait_for_game_over_ack()` libère désormais
l'attente dès que `_app_state` quitte "game_over", par N'IMPORTE QUEL
chemin — pas seulement les trois types d'action reconnus explicitement
(`lichess_ack_game_over`, `back_menu`, changement de mode) — jamais besoin
d'un clic sur un bouton précis pour qu'un fil ne reste bloqué indéfiniment.

Entièrement hors ligne/hors matériel : aucun temps réel attendu (délais
monkeypatchés), aucune partie Lichess réelle, jeton jamais journalisé.
"""
import queue
import threading
import time

import pytest

import nicsoft.core.config_manager as cm
import nicsoft.core.game_manager_modes.lichess as lichess_launcher
import nicsoft.core.game_manager_modes.state as gm_state
from nicsoft.modes.lichess.game import LichessGame
from nicsoft.modes.lichess.game_client import GameClient
from nicsoft.tests.test_issue309_lichess_l2a import FakeBoard, FakeTransport, _make_recorder


@pytest.fixture
def isolated_config(tmp_path, monkeypatch):
    cfg_file = tmp_path / "config.json"
    monkeypatch.setattr(cm, "CONFIG_FILE", cfg_file)
    return cfg_file


@pytest.fixture(autouse=True)
def _reset_launcher_state():
    lichess_launcher.web_server._app_state = "menu"
    gm_state.set_game_over_ack_pending(False)
    yield
    lichess_launcher.web_server._app_state = "menu"
    gm_state.set_game_over_ack_pending(False)


def _make_game(monkeypatch, **kwargs):
    events, states, actions = _make_recorder(monkeypatch)
    nl_inst = FakeBoard()
    transport = kwargs.pop("transport", FakeTransport())
    client = GameClient("lip_test_token", transport=transport)
    game = LichessGame(
        nl_inst, client, kwargs.pop("game_id", "gid395"),
        level=kwargs.pop("level", 1), player_name=kwargs.pop("player_name", "Alain"),
        clock_limit_s=kwargs.pop("clock_limit_s", 900), clock_increment_s=kwargs.pop("clock_increment_s", 10),
        **kwargs,
    )
    return game, events, states, actions


def _started(game, user_color="white"):
    white = {"id": "alain"} if user_color == "white" else {"aiLevel": 1}
    black = {"aiLevel": 1} if user_color == "white" else {"id": "alain"}
    game._apply_game_full({"white": white, "black": black, "state": {"status": "started", "moves": ""}})
    assert game.user_color == user_color


def test_wait_for_game_over_ack_se_termine_sur_sortie_implicite_sans_action_reconnue(isolated_config, monkeypatch):
    """Point 2 : l'attente se termine dès que _app_state quitte "game_over",
    MÊME si aucune action reconnue (lichess_ack_game_over/back_menu/mode...)
    n'a jamais été reçue — jamais besoin d'un clic sur un bouton précis."""
    import nicsoft.modes.lichess.game as game_mod

    game, events, states, actions = _make_game(monkeypatch)
    _started(game, "white")
    game._apply_game_state({"status": "resign", "moves": "", "winner": "black"})
    game._finalize()
    assert states[-1][0] == "game_over"

    # Simule une sortie par un chemin qui ne passe par AUCUN des trois types
    # d'action reconnus explicitement (ex. futur bouton, navigation du
    # navigateur gérée ailleurs...) — la file d'actions reste vide.
    game_mod.set_app_state("menu")

    t0 = time.monotonic()
    game._wait_for_game_over_ack()  # ne doit jamais bloquer au-delà du polling (0.2s)
    elapsed = time.monotonic() - t0
    assert elapsed < 1.0, f"attente restée bloquée {elapsed:.2f}s sans action reconnue"


@pytest.mark.parametrize("atype", ["lichess_ack_game_over", "back_menu", "mode", "start_lichess"])
def test_wait_for_game_over_ack_se_termine_sur_chacune_des_actions_reconnues(isolated_config, monkeypatch, atype):
    game, events, states, actions = _make_game(monkeypatch)
    _started(game, "white")
    game._apply_game_state({"status": "resign", "moves": "", "winner": "black"})
    game._finalize()

    actions.put({"type": atype})
    t0 = time.monotonic()
    game._wait_for_game_over_ack()
    elapsed = time.monotonic() - t0
    assert elapsed < 1.0


class _SharedFakeBackend:
    """Un seul état partagé entre les deux vues que ce test doit faire
    coïncider — `LichessGame` (modes/lichess/game.py, via get_app_state/
    set_app_state) et `_join_lichess_launcher_thread`
    (game_manager_modes/lichess.py, via `web_server._app_state` lu/écrit
    directement) — exactement comme le fait le vrai backend en production
    (`nicsoft.core.ihm_port._backend`, un seul objet pour les deux). Un
    double DÉDIÉ plutôt que le vrai singleton d'ihm_port : son identité
    dépend de quel module a été importé en premier ailleurs dans la suite
    (_NullBackend ou _WebBackend une fois nicsoft.web.alchess importé),
    donc un test qui s'y fierait directement serait sensible à l'ordre
    d'exécution des autres fichiers de test."""

    def __init__(self):
        self._app_state = "menu"


def test_fil_se_termine_proprement_sans_acquittement_explicite_integration(monkeypatch):
    """Scénario bout-en-bout de l'issue (exerce aussi le point 1) : abandon
    adverse, lecture de l'écran d'analyse plus de 15s (simulé, jamais une
    vraie attente), puis sortie SANS avoir cliqué "J'ai vu" ni "Retour au
    menu" (ex. changement d'écran détecté autrement) — ni fil abandonné,
    ni toast, et le fil se termine proprement une fois la sortie survenue.
    Un nouveau lancement juste après doit alors toujours fonctionner (aucun
    fil ni action résiduelle ne doit l'en empêcher)."""
    import nicsoft.modes.lichess.game as game_mod

    shared = _SharedFakeBackend()
    monkeypatch.setattr(lichess_launcher, "web_server", shared)
    monkeypatch.setattr(lichess_launcher, "_LICHESS_STOP_TIMEOUT_S", 0.2)

    toasts = []
    actions = queue.Queue()

    def fake_send_event(event_type, data):
        pass

    def fake_set_app_state(state, data=None):
        shared._app_state = state
        if data and data.get("toast_message_key"):
            toasts.append(data["toast_message_key"])

    def fake_get_app_state():
        return shared._app_state

    def fake_get_action(timeout=0.0):
        try:
            return actions.get(timeout=timeout)
        except queue.Empty:
            return None

    # LichessGame (modes/lichess/game.py) et le lanceur
    # (game_manager_modes/lichess.py) partagent le MÊME `shared` ci-dessus
    # pour l'état applicatif — comme en production, où les deux passent par
    # le même backend ihm_port.
    monkeypatch.setattr(game_mod, "send_event", fake_send_event)
    monkeypatch.setattr(game_mod, "set_app_state", fake_set_app_state)
    monkeypatch.setattr(game_mod, "get_app_state", fake_get_app_state)
    monkeypatch.setattr(game_mod, "get_action", fake_get_action)
    monkeypatch.setattr(lichess_launcher, "set_app_state", fake_set_app_state)

    nl_inst = FakeBoard()
    client = GameClient("lip_test_token", transport=FakeTransport())
    game = LichessGame(
        nl_inst, client, "gid395_integration",
        level=1, player_name="Alain", clock_limit_s=900, clock_increment_s=10,
    )
    _started(game, "white")
    game._apply_game_state({"status": "resign", "moves": "", "winner": "black"})

    def _fil_lanceur():
        game._finalize()
        if game.opponent_caused_end:
            try:
                game._wait_for_game_over_ack()
            finally:
                gm_state.set_game_over_ack_pending(False)

    t = threading.Thread(target=_fil_lanceur, daemon=True)
    t.start()
    # Laisse le fil atteindre l'attente d'acquittement.
    for _ in range(50):
        if gm_state.get_game_over_ack_pending():
            break
        time.sleep(0.02)
    assert gm_state.get_game_over_ack_pending() is True
    assert shared._app_state == "game_over"

    joiner_result = {}

    def _joiner():
        joiner_result["completed"] = lichess_launcher._join_lichess_launcher_thread(t, "test_integration_395")

    joiner_thread = threading.Thread(target=_joiner, daemon=True)
    joiner_thread.start()

    # « Lecture de l'écran d'analyse » largement au-delà de 15s simulées (0.2s ici).
    time.sleep(0.6)
    assert t.is_alive(), "le fil ne doit pas avoir été abandonné pendant la lecture de l'écran"
    assert not toasts, f"aucun toast d'erreur ne doit être émis, reçu : {toasts}"
    assert shared._app_state == "game_over", "aucun retour forcé au menu ne doit avoir eu lieu"

    # Sortie sans acquittement explicite : l'état applicatif change (ex.
    # navigation détectée ailleurs), sans action reconnue dans la file.
    fake_set_app_state("menu")

    t.join(timeout=2.0)
    joiner_thread.join(timeout=2.0)

    assert not t.is_alive(), "le fil doit s'être terminé proprement après la sortie"
    assert joiner_result.get("completed") is True
    assert not toasts, f"aucun toast d'erreur ne doit être émis, reçu : {toasts}"
    assert shared._app_state == "menu"
    assert gm_state.get_game_over_ack_pending() is False

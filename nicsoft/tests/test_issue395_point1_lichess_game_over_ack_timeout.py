"""
nicsoft/tests/test_issue395_point1_lichess_game_over_ack_timeout.py — AlChess

Issue #395, point 1 (suite de l'étude #394) : un abandon adverse (ou toute
fin causée par l'adversaire) fait passer _app_state à "game_over" puis
bloque le fil du lanceur dans LichessGame._wait_for_game_over_ack() (sans
aucune limite depuis #331). Mais l'attente BORNÉE à 15s de #383
(_join_lichess_launcher_thread) classait déjà "game_over" comme un état de
SORTIE, armant son compte à rebours dès cet instant : si l'utilisateur
lisait l'écran d'analyse plus de 15s, le fil était abandonné à tort (faux
toast « l'arrêt de la session a pris trop de temps »).

Correctif : `get_game_over_ack_pending()`/`set_game_over_ack_pending()`
(game_manager_modes/state.py) — posé par LichessGame._finalize() AVANT même
que _app_state ne passe à "game_over", lu par _join_lichess_launcher_thread
comme une attente active — sans jamais toucher à _LICHESS_ACTIVE_STATES/
_LICHESS_EXIT_STATES ni à leur garde statique (#392).

Entièrement hors ligne/hors matériel : aucun temps réel attendu (délais
monkeypatchés, comme test_issue383_point1_stop_timeout.py), aucune partie
Lichess réelle, jeton jamais journalisé.
"""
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


def test_drapeau_par_defaut_faux():
    assert gm_state.get_game_over_ack_pending() is False


@pytest.mark.parametrize("status,winner", [
    ("resign", "black"), ("timeout", "black"), ("outoftime", "black"),
    ("mate", "black"), ("draw", None), ("stalemate", None),
])
def test_finalize_pose_le_drapeau_pour_chaque_cause_adverse_du_catalogue(isolated_config, monkeypatch, status, winner):
    """Catalogue de l'étude #394 : abandon, temps écoulé, mat adverse,
    nulle adverse — chacune doit poser le drapeau d'attente d'acquittement
    dès _finalize(), AVANT même que le fil n'entre dans l'attente elle-même."""
    game, events, states, actions = _make_game(monkeypatch)
    _started(game, "white")
    payload = {"status": status, "moves": "e2e4 e7e5"}
    if winner:
        payload["winner"] = winner
    game._apply_game_state(payload)
    assert gm_state.get_game_over_ack_pending() is False  # jamais avant _finalize()
    game._finalize()
    assert game.opponent_caused_end is True, f"statut {status!r} devrait être classé causé par l'adversaire"
    assert gm_state.get_game_over_ack_pending() is True
    assert states[-1][0] == "game_over"


def test_finalize_ne_pose_pas_le_drapeau_pour_une_fin_demandee_par_lutilisateur(isolated_config, monkeypatch):
    """Non-régression : un abandon demandé par l'utilisateur (ou tout autre
    chemin où opponent_caused_end reste faux) ne doit jamais poser le
    drapeau — sinon un compte à rebours légitime (ex. sortie anormale
    suivante) serait neutralisé à tort."""
    game, events, states, actions = _make_game(monkeypatch)
    _started(game, "white")
    game._user_initiated_end = True
    game._apply_game_state({"status": "resign", "moves": "", "winner": "black"})
    game._finalize()
    assert game.opponent_caused_end is False
    assert gm_state.get_game_over_ack_pending() is False


def test_join_launcher_thread_namortit_jamais_pendant_lattente_dacquittement(monkeypatch):
    """Cœur du point 1 : même largement au-delà de _LICHESS_STOP_TIMEOUT_S,
    un fil bloqué dans "game_over" avec le drapeau d'acquittement posé
    n'est JAMAIS abandonné — contrairement au comportement d'avant #395 où
    "game_over" seul armait déjà le compte à rebours."""
    monkeypatch.setattr(lichess_launcher, "_LICHESS_STOP_TIMEOUT_S", 0.2)
    lichess_launcher.web_server._app_state = "game_over"
    gm_state.set_game_over_ack_pending(True)

    finished = threading.Event()

    def _lecture_longue_de_lecran_danalyse():
        time.sleep(0.6)  # largement au-delà des 0.2s de la borne ci-dessus
        finished.set()

    t = threading.Thread(target=_lecture_longue_de_lecran_danalyse, daemon=True)
    t.start()

    completed = lichess_launcher._join_lichess_launcher_thread(t, "test_attente_ack")

    assert completed is True, "fil abandonné à tort pendant l'attente légitime d'acquittement"
    assert finished.is_set()
    assert not t.is_alive()
    assert lichess_launcher.web_server._app_state == "game_over", "aucun retour forcé au menu ne doit avoir eu lieu"


def test_join_launcher_thread_reste_borne_si_game_over_sans_acquittement_en_attente(monkeypatch):
    """Non-régression de #383 : "game_over" SANS le drapeau d'acquittement
    (fin non causée par l'adversaire, ou appelant qui force déjà l'état
    sans jamais attendre) reste une sortie bornée à 15s — sinon un vrai
    blocage anormal ne serait plus jamais détecté."""
    monkeypatch.setattr(lichess_launcher, "_LICHESS_STOP_TIMEOUT_S", 0.2)
    lichess_launcher.web_server._app_state = "game_over"
    assert gm_state.get_game_over_ack_pending() is False

    never_set = threading.Event()
    t = threading.Thread(target=never_set.wait, daemon=True)
    t.start()

    completed = lichess_launcher._join_lichess_launcher_thread(t, "test_game_over_sans_ack")

    assert completed is False
    assert lichess_launcher.web_server._app_state == "menu"
    never_set.set()
    t.join(timeout=2.0)


def test_le_drapeau_retombe_reamorce_le_compte_a_rebours(monkeypatch):
    """Si le drapeau retombe (acquittement reçu) alors que l'état reste
    "game_over" un court instant (fenêtre normale avant que le lanceur ne
    nettoie et change d'état) et que le fil reste bloqué pour une AUTRE
    raison, le compte à rebours doit reprendre normalement — jamais
    neutralisé indéfiniment par un drapeau déjà retombé."""
    monkeypatch.setattr(lichess_launcher, "_LICHESS_STOP_TIMEOUT_S", 0.2)
    lichess_launcher.web_server._app_state = "game_over"
    gm_state.set_game_over_ack_pending(True)

    never_set = threading.Event()
    t = threading.Thread(target=never_set.wait, daemon=True)
    t.start()

    def _retombee_du_drapeau():
        time.sleep(0.1)
        gm_state.set_game_over_ack_pending(False)

    threading.Thread(target=_retombee_du_drapeau, daemon=True).start()

    completed = lichess_launcher._join_lichess_launcher_thread(t, "test_drapeau_retombe")

    assert completed is False, "le fil aurait dû être abandonné une fois le drapeau retombé"
    never_set.set()
    t.join(timeout=2.0)

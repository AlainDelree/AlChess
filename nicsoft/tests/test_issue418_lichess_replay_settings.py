"""
nicsoft/tests/test_issue418_lichess_replay_settings.py — AlChess

Issue #418, point 1 : « Rejouer avec les mêmes réglages » (fenêtre
"Partie annulée", voir #415) relançait toujours une recherche contre l'IA
de Lichess, même quand la partie annulée était contre un humain — cause
réelle : `LichessGame._notify_unexpected_end()` (nicsoft/modes/lichess/
game.py) ne transmettait dans `replay_settings` ni le type d'adversaire
(`opponent_type`) ni le statut classée/amicale (`rated`) ; côté navigateur,
`lichessAbortedReplay()` (app.js) ne les envoyait donc jamais dans son
`sendAction({type: "start_lichess", ...})`, et
`launch_lichess()` (game_manager_modes/lichess.py) retombe alors sur son
défaut `config.get("opponent_type") or "ai"` — une partie humaine rejouée
partait silencieusement contre l'IA.

Ce fichier teste la correction côté Python : `replay_settings` doit
désormais toujours contenir `opponent_type`/`rated` reflétant fidèlement
la partie annulée (`self._opponent_is_ai`/`self.rated`, jamais devinés).
La correction côté navigateur (transmission de ces deux champs par
`lichessAbortedReplay()`) est testée côté e2e
(test_issue418_lichess_replay_and_favorite_cadence_e2e.py).

Entièrement sans réseau (faux transport/client, voir test_issue309) et
sans matériel (faux plateau, voir test_issue311) — même infrastructure
que ces deux suites, réutilisée ici sans duplication.
"""
import time as real_time

import pytest

import nicsoft.modes.lichess.game as game_mod
from nicsoft.modes.lichess.game import LichessGame
from nicsoft.modes.lichess.game_client import GameClient
from nicsoft.tests.test_issue309_lichess_l2a import FakeTransport, _make_recorder
from nicsoft.tests.test_issue311_lichess_sequencing import INITIAL_FEN_W, _ScriptedBoard


def _make_bare_game(monkeypatch, cadence_key="15+10", level=2):
    events, states, actions = _make_recorder(monkeypatch)
    client = GameClient("lip_test", transport=FakeTransport())
    game = LichessGame(
        _ScriptedBoard([INITIAL_FEN_W]), client, "gid418",
        level=level, player_name="Alain", clock_limit_s=900, clock_increment_s=10,
        chosen_color_setting="random", cadence_key=cadence_key,
    )
    return game, events, states, actions


def _last_replay_settings(events):
    aborted_events = [d for t, d in events if t == "lichess_aborted"]
    assert aborted_events, "lichess_aborted jamais émis"
    return aborted_events[-1]["replay_settings"]


@pytest.mark.parametrize("status", ["aborted", "noStart", "unknownFinish"])
def test_replay_settings_humaine_classee_reste_humaine(monkeypatch, status):
    """Partie classée contre un humain, annulée : le rejeu doit reprendre
    EXACTEMENT humain + classée — jamais la bascule implicite vers l'IA
    (cause réelle du bug signalé)."""
    game, events, _, _ = _make_bare_game(monkeypatch, cadence_key="30+0")
    game._apply_game_full({
        "white": {"id": "alain"}, "black": {"id": "adversaire"},
        "rated": True,
        "state": {"status": "started", "moves": ""},
    })
    game._status = status
    game._winner = ""
    game._aborted = status == "aborted"
    game._finalize()

    rs = _last_replay_settings(events)
    assert rs["opponent_type"] == "human"
    assert rs["rated"] is True
    assert rs["cadence"] == "30+0"
    assert rs["color"] == "random"


@pytest.mark.parametrize("status", ["aborted", "noStart", "unknownFinish"])
def test_replay_settings_humaine_amicale(monkeypatch, status):
    """Même chose en amicale — `rated` doit rester False, jamais
    True/absent par défaut."""
    game, events, _, _ = _make_bare_game(monkeypatch)
    game._apply_game_full({
        "white": {"id": "alain"}, "black": {"id": "adversaire"},
        "rated": False,
        "state": {"status": "started", "moves": ""},
    })
    game._status = status
    game._winner = ""
    game._aborted = status == "aborted"
    game._finalize()

    rs = _last_replay_settings(events)
    assert rs["opponent_type"] == "human"
    assert rs["rated"] is False


@pytest.mark.parametrize("status", ["aborted", "noStart", "unknownFinish"])
def test_replay_settings_ia_reste_ia(monkeypatch, status):
    """Partie contre l'IA de Lichess, annulée : le rejeu doit rester
    contre l'IA (jamais rated=True, Lichess ne classe jamais ces
    parties — voir docs/contexte/lichess.md)."""
    game, events, _, _ = _make_bare_game(monkeypatch, level=5)
    game._apply_game_full({
        "white": {"id": "alain"}, "black": {"aiLevel": 5},
        "state": {"status": "started", "moves": ""},
    })
    game._status = status
    game._winner = ""
    game._aborted = status == "aborted"
    game._finalize()

    rs = _last_replay_settings(events)
    assert rs["opponent_type"] == "ai"
    assert rs["rated"] is False
    assert rs["level"] == 5


def test_replay_settings_jamais_de_bascule_implicite(monkeypatch):
    """Non-régression explicite de la cause du bug : `opponent_type` est
    TOUJOURS présent dans `replay_settings` (jamais omis, ce qui faisait
    retomber `launch_lichess()` sur son défaut "ai" côté serveur)."""
    game, events, _, _ = _make_bare_game(monkeypatch)
    game._apply_game_full({
        "white": {"id": "alain"}, "black": {"id": "adversaire"},
        "rated": True,
        "state": {"status": "started", "moves": ""},
    })
    game._status = "aborted"
    game._winner = ""
    game._aborted = True
    game._finalize()

    rs = _last_replay_settings(events)
    assert "opponent_type" in rs
    assert "rated" in rs


# ── Non-régression #311/#415 : titre/message/signal inchangés ───────────────

def test_non_regression_titre_message_et_signal_fin_inattendue(monkeypatch):
    """Les ajouts de ce fichier (opponent_type/rated) ne doivent rien
    changer au comportement déjà couvert par #311/#415 : titre/message
    corrects, écran d'analyse jamais affiché en silence, triple bip + LED
    dédiée toujours émis pour une fin inattendue."""
    game, events, states, _ = _make_bare_game(monkeypatch)
    game._apply_game_full({
        "white": {"id": "alain"}, "black": {"id": "adversaire"},
        "rated": True,
        "state": {"status": "started", "moves": ""},
    })
    game._status = "aborted"
    game._winner = ""
    game._aborted = True
    game.nl_inst.beeped = 0
    game.nl_inst.signal_calls = []
    game._finalize()

    aborted_events = [d for t, d in events if t == "lichess_aborted"]
    assert aborted_events[-1]["title_key"] == "lichess.annulee_titre"
    assert aborted_events[-1]["message_key"] == "lichess.annulee_avant_debut"
    game_over_events = [d for t, d in events if t == "game_over"]
    assert game_over_events and game_over_events[-1]["skip"] is True
    assert [d for s, d in states if s == "game_over"] == []
    real_time.sleep(2 * game_mod._DOUBLE_BEEP_GAP_S + 0.15)
    assert game.nl_inst.beeped == 3
    assert game.nl_inst.signal_calls == [game_mod._UNEXPECTED_END_SIG_NUM]

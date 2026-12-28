"""
nicsoft/tests/test_issue424_server_pgn_analyse.py — AlChess

Issue #424 : server.py transmet désormais "lines" (brutes de get_multipv)
dans "analyse_coup"/"analyse_approfondissement_coup", et expose un nouveau
handler "telecharger_pgn_analyse" qui construit le PGN annoté via
pgn_manager.build_review_pgn() et répond par "pgn_analyse_construit". Même
patron que test_issue423_server_approfondissement.py : faux EngineManager,
aucun vrai moteur ni thread réel.
"""
import threading

import pytest

from nicsoft.web import server


class _FakeEngineManager:
    instances = []

    def __init__(self, engine_path, engine_elo=1500, analyse_active=True, engine_options=None):
        _FakeEngineManager.instances.append(self)
        self.pass1 = [
            {"qualite": "bon", "delta_cp": 0, "best_move": None,
             "punishment_line": [], "fen_avant_coup": "", "eval_cp": 0, "eval_mate": None,
             "pass": 1, "lines": [{"move": "e2e4", "cp": 30, "mate": None}]},
        ]
        self.pass2 = []

    def analyser_partie(self, moves_uci, callback=None, seq_moves=3, should_continue=None, faire_passe2=True):
        total = len(moves_uci)
        resultats = []
        for idx, res in enumerate(self.pass1[:total]):
            if should_continue is not None and not should_continue():
                return resultats
            resultats.append(res)
            if callback:
                callback(idx, total, res)
        return resultats

    def approfondir_partie(self, moves_uci, resultats, callback=None, seq_moves=3, should_continue=None):
        total = len(moves_uci)
        for idx, res in self.pass2:
            if should_continue is not None and not should_continue():
                return resultats
            if callback:
                callback(idx, total, res)
        return resultats

    def quit(self):
        pass


class _ImmediateThread:
    def __init__(self, target=None, daemon=None):
        self._target = target

    def start(self):
        self._target()


@pytest.fixture(autouse=True)
def _reset(monkeypatch, tmp_path):
    _FakeEngineManager.instances.clear()
    monkeypatch.setattr(server, "_analyse_cancel_event", None)
    monkeypatch.setattr(server, "_approfondir_cancel_event", None)
    monkeypatch.setattr(server, "_dernier_pass1", None)
    monkeypatch.setattr(server, "SKIP_AUTO_ANALYSE", False)
    monkeypatch.setattr(server, "_app_state", "game_over")
    monkeypatch.setattr(server, "_review_multipv_service", None)
    monkeypatch.setattr(server, "DATA_DIR", tmp_path)
    monkeypatch.setattr(threading, "Thread", _ImmediateThread)
    import nicsoft.engine.engine_manager as engine_manager_module
    monkeypatch.setattr(engine_manager_module, "EngineManager", _FakeEngineManager)
    monkeypatch.setattr(engine_manager_module, "find_stockfish", lambda: "stockfish-factice")
    yield


def _emitted(monkeypatch):
    events = []
    monkeypatch.setattr(server.socketio, "emit", lambda name, data=None: events.append((name, data)))
    return events


# ═══════════════════════════════════════════════════════════════════════
# 1. "lines" transmises dans "analyse_coup" (passe 1).
# ═══════════════════════════════════════════════════════════════════════

def test_analyse_coup_transmet_les_lignes_brutes(monkeypatch):
    events = _emitted(monkeypatch)

    server.on_analyser_pgn({"moves": ["e2e4"], "gen": 1})

    coup = dict(events[0][1])
    assert coup["lines"] == [{"move": "e2e4", "cp": 30, "mate": None}]


# ═══════════════════════════════════════════════════════════════════════
# 2. "lines" transmises dans "analyse_approfondissement_coup" (passe 2).
# ═══════════════════════════════════════════════════════════════════════

def test_approfondissement_transmet_les_lignes_brutes(monkeypatch):
    class _AvecApprofondissement(_FakeEngineManager):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.pass2 = [
                (0, {"qualite": "erreur", "delta_cp": 150, "best_move": "d2d4",
                     "punishment_line": ["d7d5"], "fen_avant_coup": "fen0",
                     "eval_cp": -150, "eval_mate": None, "pass": 2,
                     "refine_index": 0, "refine_total": 1,
                     "lines": [{"move": "d2d4", "cp": 10, "mate": None, "pv": ["d2d4", "d7d5"]}]}),
            ]

    import nicsoft.engine.engine_manager as engine_manager_module
    monkeypatch.setattr(engine_manager_module, "EngineManager", _AvecApprofondissement)
    events = _emitted(monkeypatch)

    server.on_analyser_pgn({"moves": ["e2e4"], "gen": 1})
    server.on_approfondir_analyse_pgn({"gen": 1})

    approf = dict(next(d for n, d in events if n == "analyse_approfondissement_coup"))
    assert approf["lines"] == [{"move": "d2d4", "cp": 10, "mate": None, "pv": ["d2d4", "d7d5"]}]


# ═══════════════════════════════════════════════════════════════════════
# 3. Nouveau handler "telecharger_pgn_analyse".
# ═══════════════════════════════════════════════════════════════════════

def test_telecharger_pgn_analyse_construit_et_repond(monkeypatch):
    events = _emitted(monkeypatch)

    server.on_telecharger_pgn_analyse({
        "white": "Alain", "black": "Jessica", "result": "1-0",
        "headers": {"Event": "Club"},
        "start_fen": None,
        "moves": [
            {"uci": "e2e4", "eval_cp": 30, "eval_mate": None, "clk": None,
             "quality_text": None, "delta_cp": 0, "fen_avant_coup": None, "lines": None},
        ],
    })

    assert len(events) == 1
    name, data = events[0]
    assert name == "pgn_analyse_construit"
    assert "[White \"Alain\"]" in data["pgn"]
    assert "[Black \"Jessica\"]" in data["pgn"]
    assert "[Event \"Club\"]" in data["pgn"]
    assert "[%eval 0.30]" in data["pgn"]


def test_telecharger_pgn_analyse_erreur_ne_leve_pas(monkeypatch):
    events = _emitted(monkeypatch)
    import nicsoft.engine.pgn_manager as pgn_manager_module

    def _boom(*a, **k):
        raise RuntimeError("cassé exprès")

    monkeypatch.setattr(pgn_manager_module, "build_review_pgn", _boom)

    server.on_telecharger_pgn_analyse({"white": "A", "black": "B", "result": "*", "moves": []})

    assert len(events) == 1
    name, data = events[0]
    assert name == "pgn_analyse_construit"
    assert "error" in data

"""
nicsoft/tests/test_issue423_server_approfondissement.py — AlChess

Issue #423 : orchestration côté server.py de l'analyse en deux passes —
"analyse_terminee" (passe 1) émis dès que la passe 1 est complète, SANS
attendre la passe 2 ; passe 2 ("approfondissement") routée vers des
événements dédiés ("analyse_approfondissement_coup"/"_terminee") ; Threads/
Hash (#423, point 3) transmis à l'instance moteur de l'analyse. Même
patron que test_issue342_auto_analyse.py : faux EngineManager, aucun vrai
moteur ni thread réel (threading.Thread remplacé par une exécution
synchrone immédiate).
"""
import threading

import pytest

from nicsoft.web import server


class _FakeEngineManager:
    """Remplace EngineManager — produit lui-même des résultats "pass": 1
    puis "pass": 2 (contrôlés par le test), comme le ferait le vrai
    EngineAnalysisMixin.analyser_partie()."""

    instances = []

    def __init__(self, engine_path, engine_elo=1500, analyse_active=True, engine_options=None):
        self.engine_path = engine_path
        self.engine_elo = engine_elo
        self.engine_options = engine_options
        self.quit_called = False
        _FakeEngineManager.instances.append(self)
        # Script par défaut : 2 coups "bon" en passe 1, rien à approfondir.
        self.pass1 = [
            {"qualite": "bon", "delta_cp": 0, "best_move": None,
             "punishment_line": [], "fen_avant_coup": "", "eval_cp": 0, "eval_mate": None, "pass": 1},
            {"qualite": "bon", "delta_cp": 0, "best_move": None,
             "punishment_line": [], "fen_avant_coup": "", "eval_cp": 0, "eval_mate": None, "pass": 1},
        ]
        self.pass2 = []

    def analyser_partie(self, moves_uci, callback=None, seq_moves=3, should_continue=None):
        total = len(moves_uci)
        for idx, res in enumerate(self.pass1[:total]):
            if should_continue is not None and not should_continue():
                return
            if callback:
                callback(idx, total, res)
        for idx, res in self.pass2:
            if should_continue is not None and not should_continue():
                return
            if callback:
                callback(idx, total, res)

    def quit(self):
        self.quit_called = True


class _ImmediateThread:
    def __init__(self, target=None, daemon=None):
        self._target = target

    def start(self):
        self._target()


@pytest.fixture(autouse=True)
def _reset(monkeypatch, tmp_path):
    _FakeEngineManager.instances.clear()
    monkeypatch.setattr(server, "_analyse_cancel_event", None)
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


# ── Threads/Hash transmis à l'instance d'analyse ──────────────────────────

def test_engine_options_transmises_a_la_construction(monkeypatch):
    import nicsoft.engine.engine_manager as engine_manager_module
    monkeypatch.setattr(engine_manager_module, "analysis_engine_options", lambda: {"Threads": 5, "Hash": 512})
    _emitted(monkeypatch)

    server.on_analyser_pgn({"moves": ["e2e4", "e7e5"], "gen": 1})

    assert _FakeEngineManager.instances[0].engine_options == {"Threads": 5, "Hash": 512}


# ── "analyse_terminee" (passe 1) émis AVANT la passe 2 ────────────────────

def test_analyse_terminee_emis_des_la_fin_de_la_passe1_sans_approfondissement(monkeypatch):
    events = _emitted(monkeypatch)

    server.on_analyser_pgn({"moves": ["e2e4", "e7e5"], "gen": 1})

    noms = [e[0] for e in events]
    assert noms == ["analyse_coup", "analyse_coup", "analyse_terminee"]
    assert noms.count("analyse_terminee") == 1
    assert "analyse_approfondissement_coup" not in noms
    assert "analyse_approfondissement_terminee" not in noms


def test_approfondissement_arrive_apres_analyse_terminee(monkeypatch):
    manager_cls = _FakeEngineManager

    class _AvecApprofondissement(manager_cls):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.pass2 = [
                (0, {"qualite": "erreur", "delta_cp": 150, "best_move": "d2d4",
                     "punishment_line": ["d7d5"], "fen_avant_coup": "fen0",
                     "eval_cp": -150, "eval_mate": None,
                     "pass": 2, "refine_index": 0, "refine_total": 1, "lines": []}),
            ]

    import nicsoft.engine.engine_manager as engine_manager_module
    monkeypatch.setattr(engine_manager_module, "EngineManager", _AvecApprofondissement)
    events = _emitted(monkeypatch)

    server.on_analyser_pgn({"moves": ["e2e4", "e7e5"], "gen": 9})

    noms = [e[0] for e in events]
    assert noms == [
        "analyse_coup", "analyse_coup", "analyse_terminee",
        "analyse_approfondissement_coup", "analyse_approfondissement_terminee",
    ]
    approf = events[noms.index("analyse_approfondissement_coup")][1]
    assert approf["index"] == 0
    assert approf["qualite"] == "erreur"
    assert approf["gen"] == 9
    termine = events[-1][1]
    assert termine == {"total": 1, "gen": 9}


def test_plusieurs_coups_approfondis_terminee_seulement_a_la_fin(monkeypatch):
    manager_cls = _FakeEngineManager

    class _Deux(manager_cls):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.pass2 = [
                (0, {"qualite": "erreur", "delta_cp": 150, "best_move": "d2d4",
                     "punishment_line": [], "fen_avant_coup": "fen0", "eval_cp": None, "eval_mate": None,
                     "pass": 2, "refine_index": 0, "refine_total": 2, "lines": []}),
                (1, {"qualite": "imprecision", "delta_cp": 110, "best_move": "g8f6",
                     "punishment_line": [], "fen_avant_coup": "fen1", "eval_cp": None, "eval_mate": None,
                     "pass": 2, "refine_index": 1, "refine_total": 2, "lines": []}),
            ]

    import nicsoft.engine.engine_manager as engine_manager_module
    monkeypatch.setattr(engine_manager_module, "EngineManager", _Deux)
    events = _emitted(monkeypatch)

    server.on_analyser_pgn({"moves": ["e2e4", "e7e5"], "gen": 1})

    noms = [e[0] for e in events]
    assert noms.count("analyse_approfondissement_terminee") == 1
    assert noms.index("analyse_approfondissement_terminee") == len(noms) - 1


# ── Annulation en cours de passe 2 ──────────────────────────────────────

def test_annulation_pendant_passe2_pas_de_terminee_approfondissement(monkeypatch):
    manager_cls = _FakeEngineManager

    class _AnnuleePendantPasse2(manager_cls):
        def analyser_partie(self, moves_uci, callback=None, seq_moves=3, should_continue=None):
            total = len(moves_uci)
            for idx, res in enumerate(self.pass1[:total]):
                if callback:
                    callback(idx, total, res)
            # Simule l'annulation déclenchée par le client juste avant le
            # premier coup approfondi.
            server.on_annuler_analyse_pgn({})
            res2 = {"qualite": "erreur", "delta_cp": 150, "best_move": "d2d4",
                    "punishment_line": [], "fen_avant_coup": "fen0", "eval_cp": None, "eval_mate": None,
                    "pass": 2, "refine_index": 0, "refine_total": 1, "lines": []}
            if should_continue is not None and not should_continue():
                return
            if callback:
                callback(0, total, res2)

    import nicsoft.engine.engine_manager as engine_manager_module
    monkeypatch.setattr(engine_manager_module, "EngineManager", _AnnuleePendantPasse2)
    events = _emitted(monkeypatch)

    server.on_analyser_pgn({"moves": ["e2e4", "e7e5"], "gen": 1})

    noms = [e[0] for e in events]
    assert "analyse_terminee" in noms          # la passe 1 s'est bien terminée
    assert "analyse_approfondissement_coup" not in noms
    assert "analyse_approfondissement_terminee" not in noms


# ── Seed du service de lignes à la demande pendant la passe 2 ────────────

def test_approfondissement_seed_le_service_de_lignes_a_la_demande(monkeypatch):
    manager_cls = _FakeEngineManager
    fen_avant = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"

    class _AvecApprofondissement(manager_cls):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.pass2 = [
                (0, {"qualite": "erreur", "delta_cp": 150, "best_move": "d2d4",
                     "punishment_line": [], "fen_avant_coup": fen_avant,
                     "eval_cp": None, "eval_mate": None, "pass": 2,
                     "refine_index": 0, "refine_total": 1,
                     "lines": [{"move": "c7c5", "cp": 10, "mate": None}]}),
            ]

    class _FakeReviewService:
        def __init__(self):
            self.seed_calls = []

        def has_pending(self):
            return False

        def seed(self, fen, board, lines):
            self.seed_calls.append((fen, board.fen(), lines))

    import nicsoft.engine.engine_manager as engine_manager_module
    monkeypatch.setattr(engine_manager_module, "EngineManager", _AvecApprofondissement)
    fake_service = _FakeReviewService()
    monkeypatch.setattr(server, "_review_multipv_service", fake_service)
    _emitted(monkeypatch)

    server.on_analyser_pgn({"moves": ["e2e4", "e7e5"], "gen": 1})

    assert len(fake_service.seed_calls) == 1
    fen, board_fen, lines = fake_service.seed_calls[0]
    assert fen == fen_avant
    assert board_fen == fen_avant
    assert lines == [{"move": "c7c5", "cp": 10, "mate": None}]


# ── Partie vide : repli pour "analyse_terminee" ────────────────────────────

def test_partie_vide_emet_quand_meme_analyse_terminee(monkeypatch):
    events = _emitted(monkeypatch)

    server.on_analyser_pgn({"moves": [], "gen": 1})

    assert events == [("analyse_terminee", {"total": 0, "gen": 1})]

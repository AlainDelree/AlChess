"""
nicsoft/tests/test_issue424_engine_analysis_lines.py — AlChess

Issue #424 : `get_multipv()` expose désormais la continuation complète de
chaque ligne ("pv") en plus de son premier coup, et `analyser_partie()`
garde les lignes brutes ("lines") même en passe 1 — nécessaire pour écrire
les variantes des coups fautifs dans le PGN d'analyse quand la passe 2 n'a
pas (encore) tourné pour ce coup. Aucun vrai moteur ici (même patron que
test_issue352_harmonisation_marques_fleches.py / test_issue423_analyse_deux_passes.py).
"""
import chess
import chess.engine

from nicsoft.engine.engine_analysis import EngineAnalysisMixin
from nicsoft.tests.test_issue423_analyse_deux_passes import _FakeAnalyser as _FakeAnalyserParDepth


# ═══════════════════════════════════════════════════════════════════════
# 1. get_multipv() réel expose "pv" en plus de "move"/"cp"/"mate".
# ═══════════════════════════════════════════════════════════════════════

class _FakeInfo(dict):
    """Imite un élément de la liste renvoyée par
    chess.engine.SimpleEngine.analyse(..., multipv=n) : un dict avec "pv"
    (liste de chess.Move) et "score" (chess.engine.PovScore)."""


class _FakeEngineEval:
    def __init__(self, infos):
        self._infos = infos
        self.calls = []

    def analyse(self, board, limit, multipv=None, root_moves=None, info=None):
        self.calls.append({"multipv": multipv, "root_moves": root_moves})
        return self._infos


class _RealGetMultipv(EngineAnalysisMixin):
    """N'override PAS get_multipv() : exerce le vrai code de
    engine_analysis.py, seul `_engine_eval.analyse()` est remplacé."""

    def __init__(self, fake_engine):
        self._analyse_active = True
        self._fake_engine = fake_engine

    class _FakeLock:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    @property
    def _lock_eval(self):
        return self._FakeLock()

    @property
    def _engine_eval(self):
        return self._fake_engine


def test_get_multipv_reel_expose_pv_complet():
    board = chess.Board()
    pv1 = [chess.Move.from_uci(u) for u in ["g1f3", "b8c6", "f1c4"]]
    pv2 = [chess.Move.from_uci(u) for u in ["e2e4", "e7e5"]]
    infos = [
        _FakeInfo(pv=pv1, score=chess.engine.PovScore(chess.engine.Cp(50), chess.WHITE)),
        _FakeInfo(pv=pv2, score=chess.engine.PovScore(chess.engine.Cp(30), chess.WHITE)),
    ]
    analyser = _RealGetMultipv(_FakeEngineEval(infos))

    lines = analyser.get_multipv(board, n=2, depth=12)

    assert lines[0]["move"] == "g1f3"
    assert lines[0]["pv"] == ["g1f3", "b8c6", "f1c4"]
    assert lines[1]["move"] == "e2e4"
    assert lines[1]["pv"] == ["e2e4", "e7e5"]


def test_get_multipv_reel_pv_absent_jamais_erreur():
    board = chess.Board()
    infos = [_FakeInfo(pv=[], score=None)]
    analyser = _RealGetMultipv(_FakeEngineEval(infos))

    lines = analyser.get_multipv(board, n=1, depth=12)

    assert lines == []  # pv vide -> ligne ignorée (comportement inchangé)


# ═══════════════════════════════════════════════════════════════════════
# 2. analyser_partie() garde "lines" en passe 1 (pas seulement en passe 2).
# ═══════════════════════════════════════════════════════════════════════

def test_passe1_garde_les_lignes_brutes_pour_chaque_coup():
    moves = ["e2e4", "e7e5"]
    board = chess.Board()
    fens = [board.fen()]
    for uci in moves:
        board.push_uci(uci)
        fens.append(board.fen())

    from nicsoft.engine.move_quality import REVIEW_DEPTH
    lignes_0 = [{"move": "e2e4", "cp": 30, "mate": None, "pv": ["e2e4", "e7e5"]}]
    lignes_1 = [{"move": "e7e5", "cp": -20, "mate": None, "pv": ["e7e5"]}]
    analyser = _FakeAnalyserParDepth({
        (fens[0], REVIEW_DEPTH): lignes_0,
        (fens[1], REVIEW_DEPTH): lignes_1,
    })

    resultats = analyser.analyser_partie(moves)

    assert resultats[0]["pass"] == 1
    assert resultats[0]["lines"] == lignes_0
    assert resultats[1]["lines"] == lignes_1


def test_coup_non_evaluable_lines_vide_sans_erreur():
    analyser = _FakeAnalyserParDepth({})
    resultats = analyser.analyser_partie(["zz99"])
    assert resultats[0]["lines"] == []
    assert resultats[0]["qualite"] == "bon"

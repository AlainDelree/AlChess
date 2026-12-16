"""
nicsoft/tests/test_issue423_review_multipv_seed.py — AlChess

Issue #423 : ReviewMultiPVService.seed() permet à la passe 2 de l'analyse
automatique (profondeur 22, voir EngineAnalysisMixin.analyser_partie)
d'injecter directement son résultat dans le cache des flèches à la
demande (#335) — pour qu'une position déjà approfondie ne soit JAMAIS
recalculée à DEPTH (18, plus faible) par une navigation ultérieure de
l'utilisateur sur ce même coup (règle #352 : jamais deux profondeurs
différentes pour un même coup). Aucun vrai moteur ici — même faux moteur
que test_issue335_review_multipv.py.
"""

import chess
import pytest

from nicsoft.engine.review_multipv import ReviewMultiPVService

FEN_A = chess.Board().fen()


class _FakeEngine:
    def __init__(self):
        self.calls = []

    def get_multipv(self, board, n=3, depth=12):
        self.calls.append((board.fen(), depth, n))
        return [{"move": "e2e4", "cp": 999, "mate": None}]  # jamais appelé si seed() a fonctionné

    def quit(self):
        pass


def test_seed_remplit_le_cache_sans_appel_moteur():
    engine = _FakeEngine()
    service = ReviewMultiPVService(lambda: engine)
    board = chess.Board()

    service.seed(FEN_A, board, [{"move": "g1f3", "cp": 30, "mate": None}])

    cached = service.get_cached(FEN_A)
    assert cached is not None
    assert cached["lines"][0]["move"] == "g1f3"
    assert cached["lines"][0]["san"] == "Nf3"
    assert engine.calls == []  # aucun calcul moteur déclenché


def test_seed_formate_comme_compute_san_pov_blancs_bar():
    engine = _FakeEngine()
    service = ReviewMultiPVService(lambda: engine)
    board = chess.Board()
    board.push_san("e4")  # Noirs au trait

    service.seed(board.fen(), board, [{"move": "e7e5", "cp": 20, "mate": None}])

    result = service.get_cached(board.fen())
    # cp est du point de vue du camp au trait (Noirs ici) dans l'entrée
    # brute, reconverti point de vue Blancs par le même formatage que
    # _compute() (issue #341) : -20.
    assert result["lines"][0]["cp"] == -20
    assert result["bar_text"] == result["lines"][0]["score_text"]


def test_requete_ulterieure_sur_une_position_deja_seedee_ne_recalcule_pas():
    """Une demande "review_request_lines" normale, APRÈS que la passe 2 a
    approfondi cette position, doit renvoyer le résultat seedé — jamais un
    recalcul à DEPTH (18) qui contredirait la marque déjà affichée pour ce
    coup (règle #352)."""
    engine = _FakeEngine()
    service = ReviewMultiPVService(lambda: engine)
    board = chess.Board()

    service.seed(FEN_A, board, [{"move": "g1f3", "cp": 30, "mate": None}])
    cached = service.request(FEN_A)

    assert cached is not None
    assert cached["lines"][0]["move"] == "g1f3"
    assert engine.calls == []


def test_seed_retire_la_position_de_la_file_dattente():
    """Si une demande de flèches était déjà en attente pour cette position
    (l'utilisateur l'affichait pendant que la passe 2 tournait), seed() ne
    doit jamais laisser le fil interne la recalculer ensuite à DEPTH et
    écraser le résultat plus profond."""
    engine = _FakeEngine()
    service = ReviewMultiPVService(lambda: engine)
    board = chess.Board()

    with service._cv:
        service._queue.append(FEN_A)
        service._queued.add(FEN_A)

    service.seed(FEN_A, board, [{"move": "g1f3", "cp": 30, "mate": None}])

    with service._cv:
        assert FEN_A not in service._queue
        assert FEN_A not in service._queued


def test_seed_lignes_vides_est_ignore_sans_erreur():
    engine = _FakeEngine()
    service = ReviewMultiPVService(lambda: engine)
    board = chess.Board()

    service.seed(FEN_A, board, [])

    assert service.get_cached(FEN_A) is None

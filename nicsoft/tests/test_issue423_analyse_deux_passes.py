"""
nicsoft/tests/test_issue423_analyse_deux_passes.py — AlChess

Issue #423 : l'analyse après partie passe à profondeur 18 (au lieu de 12)
pour toute la partie (passe 1), puis réanalyse à profondeur 22 avec 3
variantes (passe 2) les seuls coups qui perdent au moins 100 centipions à
l'issue de la passe 1 — en remplaçant ENTIÈREMENT (marque, évaluation,
perte, flèches, ligne punitive) les résultats de la passe 1 pour ces
coups, jamais un mélange des deux profondeurs sur un même coup (règle
#352). Aucun vrai moteur ici : faux EngineAnalysisMixin dont get_multipv()
renvoie des lignes prédéfinies selon (position, profondeur), comme
_FakeAnalyser dans test_issue352_harmonisation_marques_fleches.py.

Issue #534 : la passe 1 revient à profondeur 12 (trop lente/coûteuse à 18
en automatique) — la passe 2 (bouton « Approfondir l'analyse ») reste
inchangée à 22.
"""

import chess
import pytest

from nicsoft.engine.engine_analysis import EngineAnalysisMixin
from nicsoft.engine.move_quality import (
    REVIEW_DEPTH,
    REVIEW_DEPTH_PASS2,
    REVIEW_N_LINES,
    REVIEW_PASS2_SEUIL_CP,
)


def test_constantes_passe1_et_passe2():
    assert REVIEW_DEPTH == 12
    assert REVIEW_DEPTH_PASS2 == 22
    assert REVIEW_N_LINES == 3
    assert REVIEW_PASS2_SEUIL_CP == 100


class _FakeAnalyser(EngineAnalysisMixin):
    """get_multipv()/get_punishment_line() renvoient des réponses
    prédéfinies, indexées par (fen, depth) — permet de vérifier précisément
    quelle profondeur a été demandée pour quelle position, sans jamais
    lancer de vrai moteur."""

    def __init__(self, lines_by_fen_depth):
        self._analyse_active = True
        self._lines_by_fen_depth = lines_by_fen_depth
        self.get_multipv_calls = []     # [(fen, depth, n), ...]
        self.punishment_calls = []      # [(fen, depth), ...]

    def get_multipv(self, board, n=3, depth=12):
        fen = board.fen()
        self.get_multipv_calls.append((fen, depth, n))
        lines = self._lines_by_fen_depth.get((fen, depth), [])
        return [dict(line) for line in lines]

    def get_punishment_line(self, board, move, depth=12, max_moves=3):
        self.punishment_calls.append((board.fen(), depth))
        return ["d7d5"]


def _fens(moves_uci):
    """Les FEN successives (avant chaque coup) d'une partie donnée."""
    board = chess.Board()
    fens = [board.fen()]
    for uci in moves_uci:
        board.push_uci(uci)
        fens.append(board.fen())
    return fens


# ── Passe 1 : toute la partie à REVIEW_DEPTH (12), jamais une autre ───────

def test_passe1_interroge_toujours_une_seule_profondeur_pour_toute_la_partie():
    moves = ["e2e4", "e7e5", "g1f3"]
    fens = _fens(moves)
    lines_by_fen_depth = {
        (fens[0], REVIEW_DEPTH): [{"move": "e2e4", "cp": 30, "mate": None}],
        (fens[1], REVIEW_DEPTH): [{"move": "e7e5", "cp": -20, "mate": None}],
        (fens[2], REVIEW_DEPTH): [{"move": "g1f3", "cp": 25, "mate": None}],
    }
    analyser = _FakeAnalyser(lines_by_fen_depth)

    resultats = analyser.analyser_partie(moves)

    assert len(resultats) == 3
    assert all(res["pass"] == 1 for res in resultats)
    depths_demandees = {depth for (_fen, depth, _n) in analyser.get_multipv_calls}
    assert depths_demandees == {REVIEW_DEPTH}
    # Chaque coup joué était déjà la meilleure ligne trouvée : aucun n'a dû
    # être approfondi par la passe 2 (aucun appel à REVIEW_DEPTH_PASS2).
    assert all(res["delta_cp"] == 0 for res in resultats)
    assert REVIEW_DEPTH_PASS2 not in depths_demandees


# ── Passe 2 : seulement les coups perdant >= REVIEW_PASS2_SEUIL_CP ────────

def _scenario_un_coup_a_approfondir():
    """1.e4 e5 2.Nf3 — le coup "e7e5" (joué) est bien pire que "c7c5" en
    passe 1 (perte affichée de 220cp, >= 100) : doit être approfondi.
    Les deux autres coups restent "bon" (déjà la meilleure ligne)."""
    moves = ["e2e4", "e7e5", "g1f3"]
    fens = _fens(moves)
    lines_by_fen_depth = {
        (fens[0], REVIEW_DEPTH): [{"move": "e2e4", "cp": 30, "mate": None}],
        (fens[1], REVIEW_DEPTH): [
            {"move": "c7c5", "cp": 20, "mate": None},
            {"move": "e7e5", "cp": -200, "mate": None},
            {"move": "g8f6", "cp": 10, "mate": None},
        ],
        (fens[2], REVIEW_DEPTH): [{"move": "g1f3", "cp": 25, "mate": None}],
        # Passe 2, même position que fens[1] (avant "e7e5") — résultat
        # DIFFÉRENT de la passe 1 pour vérifier le remplacement intégral.
        (fens[1], REVIEW_DEPTH_PASS2): [
            {"move": "c7c5", "cp": 15, "mate": None},
            {"move": "e7e5", "cp": -50, "mate": None},
            {"move": "g8f6", "cp": 5, "mate": None},
        ],
    }
    return moves, fens, lines_by_fen_depth


def test_seul_le_coup_perdant_au_moins_le_seuil_est_approfondi():
    moves, fens, lines_by_fen_depth = _scenario_un_coup_a_approfondir()
    analyser = _FakeAnalyser(lines_by_fen_depth)

    resultats = analyser.analyser_partie(moves)

    appels_pass2 = [c for c in analyser.get_multipv_calls if c[1] == REVIEW_DEPTH_PASS2]
    assert appels_pass2 == [(fens[1], REVIEW_DEPTH_PASS2, REVIEW_N_LINES)]
    assert resultats[0]["pass"] == 1
    assert resultats[2]["pass"] == 1
    assert resultats[1]["pass"] == 2
    assert resultats[1]["refine_total"] == 1
    assert resultats[1]["refine_index"] == 0


def test_remplacement_integral_jamais_un_melange_de_profondeurs():
    moves, fens, lines_by_fen_depth = _scenario_un_coup_a_approfondir()
    analyser = _FakeAnalyser(lines_by_fen_depth)

    resultats = analyser.analyser_partie(moves)
    res = resultats[1]

    # Passe 1 aurait classé "e7e5" en gaffe (-200 contre +20) ; la passe 2
    # (résultat -50 contre +15, écart bien plus faible) doit entièrement
    # remplacer cette classification — jamais une marque de la passe 1
    # avec des flèches/une ligne punitive de la passe 2 ou inversement.
    assert res["delta_cp"] == 65   # 15 - (-50), passe 2 seulement
    assert res["qualite"] != "blunder"
    assert res["punishment_line"] == ["d7d5"]
    # La ligne punitive FINALE de ce coup a bien été (re)calculée à
    # REVIEW_DEPTH_PASS2 (celle de la passe 1, à profondeur 12, a aussi été
    # calculée en cours de route mais entièrement écrasée par la passe 2 —
    # jamais mélangée au résultat final).
    assert (fens[1], REVIEW_DEPTH_PASS2) in analyser.punishment_calls
    # Les lignes brutes de cette recherche plus profonde sont exposées (pour
    # que server.py les réinjecte dans le cache des flèches à la demande,
    # ReviewMultiPVService.seed() — jamais un recalcul à REVIEW_DEPTH pour
    # cette même position, règle #352).
    assert res["lines"][0]["move"] == "c7c5"


def test_resultats_passe1_dej_disponibles_sans_attendre_la_passe2():
    """Le callback doit recevoir le résultat de la passe 1 pour CHAQUE coup
    AVANT que la passe 2 ne démarre (issue #423, point 4 : fournir la
    passe 1 sans attendre la passe 2)."""
    moves, fens, lines_by_fen_depth = _scenario_un_coup_a_approfondir()
    analyser = _FakeAnalyser(lines_by_fen_depth)
    appels = []

    analyser.analyser_partie(moves, callback=lambda idx, total, res: appels.append((idx, res["pass"])))

    # Les 3 callbacks de la passe 1 arrivent avant celui (unique) de la passe 2.
    passes = [p for (_idx, p) in appels]
    assert passes == [1, 1, 1, 2]


# ── Annulation en cours de passe 2 : résultats de la passe 1 conservés ────

def test_annulation_au_debut_de_la_passe2_garde_les_resultats_de_la_passe1():
    moves, fens, lines_by_fen_depth = _scenario_un_coup_a_approfondir()
    analyser = _FakeAnalyser(lines_by_fen_depth)
    compteur = {"n": 0}

    def should_continue():
        compteur["n"] += 1
        # Les 3 premiers appels (passe 1) continuent ; le 4e (début de la
        # passe 2) arrête tout.
        return compteur["n"] <= 3

    resultats = analyser.analyser_partie(moves, should_continue=should_continue)

    assert len(resultats) == 3  # passe 1 complète
    assert all(res["pass"] == 1 for res in resultats)
    # Jamais de recherche à REVIEW_DEPTH_PASS2 : la passe 2 n'a pas démarré.
    assert all(c[1] != REVIEW_DEPTH_PASS2 for c in analyser.get_multipv_calls)
    # Le coup qui aurait dû être approfondi garde sa classification (moins
    # fiable) de la passe 1, sans jamais planter.
    assert resultats[1]["delta_cp"] == 220


def test_annulation_au_milieu_dune_passe2_a_plusieurs_coups_est_partielle():
    """Deux coups à approfondir ; l'annulation survient juste après le
    premier — le second doit garder ses valeurs de la passe 1, sans erreur
    (issue #423, point 2, dernière phrase)."""
    moves = ["e2e4", "e7e5", "g1f3", "b8c6"]
    fens = _fens(moves)
    lines_by_fen_depth = {
        (fens[0], REVIEW_DEPTH): [{"move": "e2e4", "cp": 30, "mate": None}],
        (fens[1], REVIEW_DEPTH): [
            {"move": "c7c5", "cp": 20, "mate": None},
            {"move": "e7e5", "cp": -200, "mate": None},
        ],
        (fens[2], REVIEW_DEPTH): [
            {"move": "d2d4", "cp": 40, "mate": None},
            {"move": "g1f3", "cp": -90, "mate": None},
        ],
        (fens[3], REVIEW_DEPTH): [{"move": "b8c6", "cp": 10, "mate": None}],
        (fens[1], REVIEW_DEPTH_PASS2): [
            {"move": "c7c5", "cp": 15, "mate": None},
            {"move": "e7e5", "cp": -60, "mate": None},
        ],
        (fens[2], REVIEW_DEPTH_PASS2): [
            {"move": "d2d4", "cp": 35, "mate": None},
            {"move": "g1f3", "cp": -80, "mate": None},
        ],
    }
    analyser = _FakeAnalyser(lines_by_fen_depth)
    compteur = {"n": 0}

    def should_continue():
        compteur["n"] += 1
        # 4 appels de la passe 1, puis le 1er coup de la passe 2 (5e appel)
        # continue, le 2e (6e appel) est refusé.
        return compteur["n"] <= 5

    resultats = analyser.analyser_partie(moves, should_continue=should_continue)

    assert len(resultats) == 4
    assert resultats[1]["pass"] == 2     # approfondi
    assert resultats[2]["pass"] == 1     # pas approfondi (annulé avant)
    assert resultats[2]["delta_cp"] == 130  # valeur de la passe 1 conservée


# ── evaluate_move (API publique inchangée) ─────────────────────────────────

def test_evaluate_move_retourne_toujours_un_triplet():
    fens = _fens([])
    analyser = _FakeAnalyser({
        (fens[0], 12): [{"move": "g1f3", "cp": 50, "mate": None}],
    })
    board = chess.Board()
    qualite, delta_cp, best = analyser.evaluate_move(board, chess.Move.from_uci("g1f3"), depth=12)
    assert (qualite, delta_cp, best) == ("bon", 0, None)

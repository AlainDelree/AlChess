"""
nicsoft/tests/test_issue458_finale_hasard.py — AlChess (issue #458)

Socle du mode Finales (portage ChessCoach, voir docs/contexte/finales.md) :
bouton "Position au hasard" (nicsoft/modes/finales/finale_hasard.py).
`verifier_position` est un callable injecté (voir le docstring du module),
ici des stubs déterministes — jamais de vraie table Syzygy ni de vrai
Stockfish, conformément à la consigne de l'issue.
"""

import random

import chess

from nicsoft import config
from nicsoft.modes.finales import finale_hasard
from nicsoft.modes.finales import syzygy_tables

# K + P (e4) contre K isolé, trait aux Noirs — gagnante pour les Blancs
# (camp d'Alain).
FEN_ROI_PION_GAGNANT = "8/4k3/8/4K3/4P3/8/8/8 b - - 0 1"


def _game_over_info(board: chess.Board) -> dict | None:
    outcome = board.outcome(claim_draw=True)
    if outcome is None:
        return None
    if outcome.winner is True:
        return {"gagnant": "blancs", "message": "mat"}
    if outcome.winner is False:
        return {"gagnant": "noirs", "message": "mat"}
    return {"gagnant": None, "message": "nulle"}


def _verifier_syzygy_seul(board: chess.Board, camp_alain: str) -> dict:
    """Même contrat que l'ancien app._verifier_position_depart_finale de
    ChessCoach, SANS repli Stockfish — utilise la VRAIE fonction
    syzygy_tables.probe_dtz, mais celle-ci est monkeypatchée par les tests
    qui en ont besoin (jamais une vraie table Syzygy lue ici)."""
    camp_alain_color = chess.WHITE if camp_alain == "blancs" else chess.BLACK
    game_over = _game_over_info(board)
    if game_over is not None:
        verdict = "nulle" if game_over["gagnant"] is None else (
            "gagnant" if game_over["gagnant"] == camp_alain else "perdant"
        )
        return {"game_over_info": game_over, "verdict": verdict, "verdict_source": "fin_de_partie"}

    dtz = syzygy_tables.probe_dtz(board)
    if dtz is None:
        return {"game_over_info": None, "verdict": None, "verdict_source": "indisponible"}
    dtz_alain = dtz if board.turn == camp_alain_color else -dtz
    verdict = "nulle" if dtz_alain == 0 else ("gagnant" if dtz_alain > 0 else "perdant")
    return {"game_over_info": None, "verdict": verdict, "verdict_source": "syzygy"}


def _verifier_stub_accepte_tout(board: chess.Board, camp_alain: str) -> dict:
    """Stub déterministe (aucune table/moteur) : verdict "gagnant" fixe dès
    que la position n'est pas terminale, source "stockfish" — simule le
    repli Stockfish hors périmètre/tables absentes, sans jamais appeler de
    vrai moteur."""
    game_over = _game_over_info(board)
    if game_over is not None:
        return {"game_over_info": game_over, "verdict": None, "verdict_source": "indisponible"}
    return {"game_over_info": None, "verdict": "gagnant", "verdict_source": "stockfish"}


def _faire_verifier_jamais_preserve(fen_origine: str):
    """Stub qui renvoie "gagnant" pour la position d'ORIGINE (comparaison
    par disposition des pièces) et "perdant" pour TOUTE AUTRE position —
    force l'épuisement du nombre maximal d'essais de façon rapide et
    déterministe, sans dépendre d'aucune table/moteur réel."""
    disposition_origine = chess.Board(fen_origine).board_fen()

    def verifier(board, camp_alain):
        game_over = _game_over_info(board)
        if game_over is not None:
            return {"game_over_info": game_over, "verdict": None, "verdict_source": "indisponible"}
        if board.board_fen() == disposition_origine:
            return {"game_over_info": None, "verdict": "gagnant", "verdict_source": "stockfish"}
        return {"game_over_info": None, "verdict": "perdant", "verdict_source": "stockfish"}

    return verifier


def test_legalite_et_pas_fin_de_partie_immediate():
    random.seed(1)
    res = finale_hasard.generer_position_hasard(
        FEN_ROI_PION_GAGNANT, "blancs", _verifier_stub_accepte_tout,
    )
    assert "erreur" not in res
    board = chess.Board(res["fen"])
    assert board.is_valid()
    assert _game_over_info(board) is None


def test_meme_materiel_que_la_finale_d_origine():
    random.seed(2)
    res = finale_hasard.generer_position_hasard(
        FEN_ROI_PION_GAGNANT, "blancs", _verifier_stub_accepte_tout,
    )
    assert "erreur" not in res
    materiel_origine = sorted(finale_hasard.materiel_depuis_fen(FEN_ROI_PION_GAGNANT))
    materiel_genere = sorted(finale_hasard.materiel_depuis_fen(res["fen"]))
    assert materiel_origine == materiel_genere
    # Trait conservé.
    assert chess.Board(res["fen"]).turn == chess.Board(FEN_ROI_PION_GAGNANT).turn


def test_pions_jamais_sur_rangees_1_et_8():
    fen_riche = "4k3/pp6/8/8/8/8/PP6/4K3 w - - 0 1"
    assert chess.Board(fen_riche).is_valid()
    for seed in range(30):
        random.seed(seed)
        res = finale_hasard.generer_position_hasard(fen_riche, "blancs", _verifier_stub_accepte_tout)
        assert "erreur" not in res, f"seed={seed}"
        board = chess.Board(res["fen"])
        for sq, piece in board.piece_map().items():
            if piece.piece_type == chess.PAWN:
                assert chess.square_rank(sq) not in (0, 7), f"seed={seed}, fen={res['fen']}"


def test_verdict_origine_indisponible_ne_bloque_pas():
    def verifier_toujours_indisponible(board, camp_alain):
        game_over = _game_over_info(board)
        if game_over is not None:
            return {"game_over_info": game_over, "verdict": None, "verdict_source": "indisponible"}
        return {"game_over_info": None, "verdict": None, "verdict_source": "indisponible"}

    random.seed(3)
    res = finale_hasard.generer_position_hasard(
        FEN_ROI_PION_GAGNANT, "blancs", verifier_toujours_indisponible,
    )
    assert "erreur" not in res


def test_repli_stockfish_hors_perimetre_et_tables_absentes_simule():
    random.seed(4)
    res = finale_hasard.generer_position_hasard(
        FEN_ROI_PION_GAGNANT, "blancs", _verifier_stub_accepte_tout,
    )
    assert "erreur" not in res
    assert res["verdict"] == "gagnant"
    assert res["verdict_source"] == "stockfish"


def test_echec_propre_apres_nombre_maximal_d_essais():
    random.seed(5)
    verifier = _faire_verifier_jamais_preserve(FEN_ROI_PION_GAGNANT)
    res = finale_hasard.generer_position_hasard(
        FEN_ROI_PION_GAGNANT, "blancs", verifier, max_essais=5,
    )
    assert res == {"erreur": "impossible", "essais": 5}


# ── Convention de signe DTZ via le repli Syzygy (simulé) ─────────────────

def test_resultat_conserve_gagnant_avec_tables_syzygy_simulees(monkeypatch):
    # Trait toujours aux Noirs ici (FEN_ROI_PION_GAGNANT) : DTZ NÉGATIF pour
    # le camp au trait (Noirs perdent) <=> gagnant pour Alain (Blancs) —
    # convention de signe vérifiée explicitement (point de vue du camp au
    # trait, voir syzygy_tables.py).
    monkeypatch.setattr(syzygy_tables, "probe_dtz", lambda board: -10)
    succes = 0
    for seed in range(10):
        random.seed(seed)
        res = finale_hasard.generer_position_hasard(
            FEN_ROI_PION_GAGNANT, "blancs", _verifier_syzygy_seul,
        )
        if "erreur" in res:
            continue
        succes += 1
        assert res["verdict"] == "gagnant", f"seed={seed}"
        assert res["verdict_source"] == "syzygy"
    assert succes > 0, "aucun tirage réussi sur 10 essais"


def test_resultat_conserve_nulle_avec_tables_syzygy_simulees(monkeypatch):
    monkeypatch.setattr(syzygy_tables, "probe_dtz", lambda board: 0)
    succes = 0
    for seed in range(10):
        random.seed(seed)
        res = finale_hasard.generer_position_hasard(
            FEN_ROI_PION_GAGNANT, "blancs", _verifier_syzygy_seul,
        )
        if "erreur" in res:
            continue
        succes += 1
        assert res["verdict"] == "nulle", f"seed={seed}"
    assert succes > 0, "aucun tirage réussi sur 10 essais"


def test_distance_minimale_respectee_pour_un_verdict_gagnant_syzygy(monkeypatch):
    # DTZ fixé à exactement la distance minimale exigée — pris du point de
    # vue du camp au trait, qui PERD ici (Noirs) : -distance_min.
    distance_min = config.FINALE_HASARD_DISTANCE_MIN_DEMI_COUPS
    monkeypatch.setattr(syzygy_tables, "probe_dtz", lambda board: -distance_min)
    au_moins_un = False
    for seed in range(10):
        random.seed(seed)
        res = finale_hasard.generer_position_hasard(
            FEN_ROI_PION_GAGNANT, "blancs", _verifier_syzygy_seul,
        )
        if "erreur" in res or res["verdict_source"] != "syzygy":
            continue
        au_moins_un = True
        assert res["verdict"] == "gagnant", f"seed={seed}"
    assert au_moins_un, "aucun tirage réussi par les tables sur 10 essais"


def test_distance_minimale_rejette_un_tirage_trop_proche_du_mat(monkeypatch):
    distance_min = config.FINALE_HASARD_DISTANCE_MIN_DEMI_COUPS
    monkeypatch.setattr(syzygy_tables, "probe_dtz", lambda board: -(distance_min - 1))
    random.seed(6)
    res = finale_hasard.generer_position_hasard(
        FEN_ROI_PION_GAGNANT, "blancs", _verifier_syzygy_seul, max_essais=5,
    )
    assert res == {"erreur": "impossible", "essais": 5}


def test_distance_minimale_configurable_pour_les_tests(monkeypatch):
    distance_min = config.FINALE_HASARD_DISTANCE_MIN_DEMI_COUPS
    monkeypatch.setattr(syzygy_tables, "probe_dtz", lambda board: -(distance_min - 1))
    random.seed(6)
    res = finale_hasard.generer_position_hasard(
        FEN_ROI_PION_GAGNANT, "blancs", _verifier_syzygy_seul,
        max_essais=50, distance_min=0,
    )
    assert "erreur" not in res

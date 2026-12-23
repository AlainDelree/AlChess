"""
nicsoft/tests/test_issue496_finale_partie_depuis_demo.py — AlChess (issue #496,
étape 4a)

« Jouer à partir d'ici » côté PartieFinale (nicsoft/modes/finales/finale_partie.py
::depuis_demo) : reprend la position/les coups déjà montrés par une
démonstration en partie libre — jamais annulables par « Reprendre mon
coup » (aucun n'a été réellement joué par Alain), « Camps inversés »
indisponible tant qu'il en reste. Positions entièrement inventées pour ce
fichier, aucun vrai moteur (jouer_fn déterministe minimal).
"""

import chess
import pytest

from nicsoft.modes.finales.finale_partie import PartieFinale


def _premier_coup_legal(board: chess.Board):
    moves = list(board.legal_moves)
    return moves[0] if moves else None


FEN_DEPART = "8/8/8/8/4k3/8/4P3/4K3 w - - 0 1"  # roi+pion vs roi, Blancs (Alain) au trait


def test_depuis_demo_sans_coup_herite_adversaire_ne_joue_pas_si_alain_au_trait():
    board_actuel = chess.Board(FEN_DEPART)
    partie = PartieFinale.depuis_demo(
        FEN_DEPART, "blancs", "finale", board_actuel, [], _premier_coup_legal,
    )
    assert partie.coups_san == []
    assert partie.board.turn == chess.WHITE
    assert partie.fin is None


def test_depuis_demo_adversaire_joue_immediatement_si_c_est_son_tour():
    """Point 12 : si l'adversaire a le trait sur la position affichée par
    la démonstration, il joue tout de suite."""
    board_actuel = chess.Board(FEN_DEPART)
    board_actuel.push(chess.Move.from_uci("e1d2"))  # Alain a "montré" 1 coup -> trait aux Noirs
    partie = PartieFinale.depuis_demo(
        FEN_DEPART, "blancs", "finale", board_actuel, ["Kd2"], _premier_coup_legal,
    )
    assert len(partie.coups_san) == 2  # "Kd2" hérité + la réponse immédiate
    assert partie.coups_san[0] == "Kd2"
    assert partie.board.turn == chess.WHITE


def test_coups_herites_jamais_annulables_par_reprendre_mon_coup():
    board_actuel = chess.Board(FEN_DEPART)
    board_actuel.push(chess.Move.from_uci("e1d2"))
    board_actuel.push(chess.Move.from_uci("e4d4"))
    partie = PartieFinale.depuis_demo(
        FEN_DEPART, "blancs", "finale", board_actuel, ["Kd2", "Kd4"], _premier_coup_legal,
    )
    assert partie.coups_san == ["Kd2", "Kd4"]
    # Aucun coup réellement joué par Alain depuis la reprise : "Reprendre
    # mon coup" doit rester sans effet, même si l'historique n'est pas vide.
    assert partie.reprendre_mon_coup() is False
    assert partie.coups_san == ["Kd2", "Kd4"]
    assert partie.etat()["camps_inverses_modifiable"] is False


def test_reprend_mon_coup_s_arrete_a_la_frontiere_des_coups_herites():
    # 1 seul coup hérité ("Kd2") ; c'est alors aux Noirs de jouer, qui
    # répondent IMMÉDIATEMENT à la reprise (point 12) — ce coup-là N'EST
    # PAS hérité (_coups_herites vaut 1, pas 2), mais ce n'est pas non plus
    # un coup d'Alain : comme pour l'ouverture de l'adversaire d'une
    # partie normale, il reste protégé tant qu'aucun coup d'Alain ne
    # vient après.
    board_actuel = chess.Board(FEN_DEPART)
    board_actuel.push(chess.Move.from_uci("e1d2"))
    partie = PartieFinale.depuis_demo(
        FEN_DEPART, "blancs", "finale", board_actuel, ["Kd2"], _premier_coup_legal,
    )
    assert partie.coups_san == ["Kd2", "Kf5"]
    assert partie.board.turn == chess.WHITE  # Alain (Blancs) au trait

    coup_alain = _premier_coup_legal(partie.board)
    etat = partie.jouer_coup_alain(coup_alain)
    assert "erreur" not in etat
    nb_avant_reprise = len(partie.coups_san)
    assert nb_avant_reprise == 4

    assert partie.reprendre_mon_coup() is True
    # Revenu exactement à la position de la reprise ("Kd2" hérité + la
    # réponse immédiate de l'adversaire) — jamais en deçà : un second
    # "Reprendre mon coup" (qui devrait annuler jusqu'à "Kd2" inclus,
    # pourtant pas lui-même compté dans _coups_herites) reste refusé,
    # puisque aucun coup d'Alain ne le précède encore.
    assert partie.coups_san == ["Kd2", "Kf5"]
    assert partie.reprendre_mon_coup() is False
    assert partie.coups_san == ["Kd2", "Kf5"]


def test_camp_alain_toujours_normal_jamais_invers_meme_si_camp_alain_noir():
    """Point 15 : la démonstration (et donc la position héritée) se
    regarde toujours du côté NORMAL d'Alain."""
    fen = "4k3/8/8/8/8/8/4R3/4K3 b - - 0 1"
    board_actuel = chess.Board(fen)
    partie = PartieFinale.depuis_demo(fen, "noirs", "finale", board_actuel, [], _premier_coup_legal)
    assert partie.camp_alain == chess.BLACK
    assert partie.camps_inverses is False


def test_depuis_demo_position_deja_terminee_ne_plante_pas():
    """Défensif — le bouton « Jouer à partir d'ici » est normalement
    inactif dans ce cas (point 12), mais depuis_demo() ne doit jamais
    planter si l'appelant le fait quand même."""
    fen_mat = "7k/8/6K1/8/8/8/8/Q7 w - - 0 1"
    board_mat = chess.Board(fen_mat)
    board_mat.push(chess.Move.from_uci("a1g7"))
    assert board_mat.is_checkmate()
    partie = PartieFinale.depuis_demo(fen_mat, "blancs", "finale", board_mat, ["Qg7#"], _premier_coup_legal)
    assert partie.fin is not None
    assert partie.fin["raison"] == "echec_et_mat"

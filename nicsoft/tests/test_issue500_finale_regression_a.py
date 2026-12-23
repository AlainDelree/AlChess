"""
nicsoft/tests/test_issue500_finale_regression_a.py — AlChess (issue #500,
point A)

Deux défauts de l'étape 4a (#496) corrigés AVANT la répétition proprement
dite (étape 4b) :

A1. `SessionDemo.avancer()` (nicsoft/modes/finales/finale_demo_session.py)
    ajoutait la notation du coup à `coups_san` même quand il ne faisait que
    REJOUER un coup déjà connu (retour en arrière puis ré-avancement) — la
    liste affichée, le coup associé au commentaire et les coups transmis
    par « Jouer à partir d'ici » devenaient faux après un ou plusieurs
    allers-retours. Ces tests échouent sur le code d'avant #500 (la
    correction retire l'ajout inconditionnel, voir le commentaire de
    `avancer()`).
A2. `_finaleEtapeEnCoursNonTerminee()` (app_finales.js, renommée depuis
    `_finalePartieLibreEnCoursNonTerminee()` lors de sa généralisation aux
    répétitions, point 5) utilisait
    `camps_inverses_modifiable` (faux dès qu'il existe des coups HÉRITÉS,
    même si Alain lui-même n'a encore rien joué) au lieu d'un signal dédié
    aux coups RÉELLEMENT joués par Alain — ce fichier vérifie le champ
    serveur ajouté pour permettre ce correctif (`coups_alain_joues`,
    PartieFinale.etat()) ; la logique JS elle-même n'est pas exécutable en
    Python, voir nicsoft/tests/e2e pour sa couverture réelle.
"""

import chess

from nicsoft.modes.finales import finale_demo_session
from nicsoft.modes.finales.finale_partie import PartieFinale


def _premier_coup_legal(board: chess.Board):
    moves = list(board.legal_moves)
    return moves[0] if moves else None


# ── A1 : coups_san ne grossit plus sur un simple rejeu ──────────────────────

def _jouer_fn_deterministe(board: chess.Board):
    """1e/3e demi-coup (Blancs) : Ke1->e2 puis e2->d2. 2e/4e (Noirs) :
    e8->e7 puis e7->d7. Jamais un échec (distance toujours >= 2 cases)."""
    roi = board.king(board.turn)
    if board.turn == chess.WHITE:
        cible = chess.E2 if roi == chess.E1 else chess.D2
    else:
        cible = chess.E7 if roi == chess.E8 else chess.D7
    return chess.Move(roi, cible)


# Un pion de chaque côté, loin des rois et jamais déplacé par
# _jouer_fn_deterministe : évite la nulle automatique pour matériel
# insuffisant (rois seuls) qui arrêterait la "démonstration" dès le 1er coup.
FEN_DEPART_A1 = "4k3/7p/8/8/8/8/P7/4K3 w - - 0 1"


def test_a1_reculer_deux_fois_puis_avancer_jusqu_au_4e_coup():
    """Reproduit EXACTEMENT le scénario du rapport : on avance de 3 demi-
    coups, on recule de 2, puis on avance jusqu'au 4e demi-coup — la liste
    affichée (coups_san[:cursor]) doit contenir le VRAI 4e coup, jamais une
    répétition du 2e/3e."""
    demo = finale_demo_session.SessionDemo(
        chess.Board(FEN_DEPART_A1), "blancs", "finale", "stockfish", None, None, [], None, None,
    )
    assert demo.avancer(_jouer_fn_deterministe) is True  # 1. Ke2
    assert demo.avancer(_jouer_fn_deterministe) is True  # 2. Ke7
    assert demo.avancer(_jouer_fn_deterministe) is True  # 3. Kd2
    assert demo.coups_san == ["Ke2", "Ke7", "Kd2"]

    assert demo.reculer() is True  # cursor 3 -> 2
    assert demo.reculer() is True  # cursor 2 -> 1

    # Ré-avance jusqu'au 4e demi-coup TOTAL : deux rejeux (Ke7, Kd2) puis un
    # VRAI nouveau coup (Kd7).
    assert demo.avancer(_jouer_fn_deterministe) is True  # rejoue Ke7
    assert demo.avancer(_jouer_fn_deterministe) is True  # rejoue Kd2
    assert demo.avancer(_jouer_fn_deterministe) is True  # NOUVEAU : Kd7
    assert demo.cursor == 4
    assert demo.etat()["coups"] == ["Ke2", "Ke7", "Kd2", "Kd7"], (
        "la liste affichée doit montrer le vrai 4e coup (Kd7), jamais une "
        "répétition d'un coup antérieur (défaut #500, point A1)"
    )


def test_a1_meme_defaut_apres_debut():
    """« Même défaut après Début » : Début puis un rejeu partiel suivi d'un
    coup réellement nouveau doit, lui aussi, afficher la bonne liste."""
    demo = finale_demo_session.SessionDemo(
        chess.Board(FEN_DEPART_A1), "blancs", "finale", "stockfish", None, None, [], None, None,
    )
    demo.avancer(_jouer_fn_deterministe)  # Ke2
    demo.avancer(_jouer_fn_deterministe)  # Ke7
    demo.debut()
    assert demo.cursor == 0

    demo.avancer(_jouer_fn_deterministe)  # rejoue Ke2
    demo.avancer(_jouer_fn_deterministe)  # rejoue Ke7
    demo.avancer(_jouer_fn_deterministe)  # NOUVEAU : Kd2
    assert demo.etat()["coups"] == ["Ke2", "Ke7", "Kd2"]


def test_a1_jouer_a_partir_d_ici_apres_allers_retours():
    """Les coups transmis par « Jouer à partir d'ici » doivent eux aussi
    être exacts après des allers-retours."""
    demo = finale_demo_session.SessionDemo(
        chess.Board(FEN_DEPART_A1), "blancs", "finale", "stockfish", None, None, [], None, None,
    )
    demo.avancer(_jouer_fn_deterministe)
    demo.avancer(_jouer_fn_deterministe)
    demo.avancer(_jouer_fn_deterministe)
    demo.reculer()
    demo.reculer()
    demo.avancer(_jouer_fn_deterministe)
    demo.avancer(_jouer_fn_deterministe)
    demo.avancer(_jouer_fn_deterministe)

    board, coups = demo.jouer_a_partir_d_ici()
    assert coups == ["Ke2", "Ke7", "Kd2", "Kd7"]
    assert board.fen() == demo.board.fen()


# ── A2 : signal dédié aux coups RÉELLEMENT joués par Alain ──────────────────

def test_a2_coups_alain_joues_distinct_des_coups_herites():
    """`coups_alain_joues` (PartieFinale.etat()) doit rester à 0 juste après
    "Jouer à partir d'ici" même si des coups HÉRITÉS existent déjà dans
    l'historique — seul un coup RÉELLEMENT joué par Alain doit l'incrémenter,
    contrairement à `camps_inverses_modifiable` qui, lui, tient compte à
    la fois des coups hérités ET des coups d'Alain (voir docstring de
    PartieFinale.etat())."""
    board_herite = chess.Board("4k3/7p/8/8/8/8/P3K3/8 b - - 1 1")
    partie = PartieFinale.depuis_demo(
        "4k3/7p/8/8/8/8/P7/4K3 w - - 0 1", "blancs", "finale",
        board_herite, ["Ke2"], jouer_fn=_jouer_fn_deterministe,
    )
    etat = partie.etat()
    assert etat["coups_alain_joues"] == 0
    # ... alors que camps_inverses_modifiable est déjà faux à cause du coup
    # hérité — exactement la divergence qui causait le défaut A2 (la
    # confirmation « partie non terminée » se basait à tort sur ce champ).
    assert etat["camps_inverses_modifiable"] is False

    # Alain joue effectivement un coup : le nouveau compteur avance.
    coup_alain = next(iter(partie.board.legal_moves))
    partie.jouer_coup_alain_seul(coup_alain)
    assert partie.etat()["coups_alain_joues"] == 1

"""
nicsoft/tests/test_issue466_finale_partie.py — AlChess (issue #466, étape 2a)

Déroulement d'une partie de finale (nicsoft/modes/finales/finale_partie.py),
en Python pur, SANS aucun branchement écran/serveur. Toutes les positions de
ce fichier sont construites et vérifiées avec python-chess seul (jamais un
vrai moteur, jamais une vraie table Syzygy) — l'adversaire est un faux
`jouer_fn` fourni par chaque test (scripté ou tiré d'une liste), conformément
au principe d'injection du paquet `nicsoft.modes.finales`.
"""

import chess
import pytest

from nicsoft.modes.finales import finale_partie as fp


def _jouer_fn_scripte(coups_uci):
    """Faux moteur : renvoie les coups de `coups_uci` dans l'ordre, un par
    appel, puis None (moteur "épuisé"/indisponible) une fois la liste vide."""
    it = iter(coups_uci)

    def _jouer(board):
        try:
            return chess.Move.from_uci(next(it))
        except StopIteration:
            return None

    return _jouer


def _jamais_appele(board):
    raise AssertionError("jouer_fn ne doit jamais être appelé ici")


# ── Fin de partie décidée par le serveur seul ───────────────────────────

def test_echec_et_mat():
    partie = fp.PartieFinale(
        "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1", "blancs", False, _jamais_appele,
    )
    etat = partie.jouer_coup_alain(chess.Move.from_uci("b1b8"))
    assert etat["fin"] == {"gagnant": "blancs", "raison": fp.RAISON_ECHEC_ET_MAT}
    assert etat["coups"] == ["Qb8#"]
    # Partie terminée : un coup supplémentaire est refusé, jamais une exception.
    suite = partie.jouer_coup_alain(chess.Move.from_uci("b8b7"))
    assert suite["erreur"] == "partie_terminee"


def test_pat():
    partie = fp.PartieFinale(
        "7k/8/8/8/8/8/8/KQ6 w - - 0 1", "blancs", False, _jamais_appele,
    )
    etat = partie.jouer_coup_alain(chess.Move.from_uci("b1g6"))
    assert etat["fin"] == {"gagnant": None, "raison": fp.RAISON_PAT}


def test_materiel_insuffisant():
    partie = fp.PartieFinale(
        "7k/8/8/5p2/8/3B4/8/7K w - - 0 1", "blancs", False, _jamais_appele,
    )
    etat = partie.jouer_coup_alain(chess.Move.from_uci("d3f5"))
    assert etat["fin"] == {"gagnant": None, "raison": fp.RAISON_MATERIEL_INSUFFISANT}


def test_triple_repetition_en_cours_de_partie():
    """Séquence vérifiée (voir rapport) : 4 allers-retours de rois, aucun
    autre motif de fin ne doit se déclencher avant la 8e demi-coup (la
    position de départ revient alors une 3e fois)."""
    partie = fp.PartieFinale(
        "7k/8/8/8/8/8/Q7/K7 w - - 0 1", "blancs", False,
        _jouer_fn_scripte(["h8h7", "h7h8", "h8h7", "h7h8"]),
    )
    coups_alain = ["a1b1", "b1a1", "a1b1", "b1a1"]
    etat = None
    for uci in coups_alain:
        etat = partie.jouer_coup_alain(chess.Move.from_uci(uci))
        if etat.get("fin"):
            break
    assert etat["fin"] == {"gagnant": None, "raison": fp.RAISON_TRIPLE_REPETITION}
    assert len(etat["coups"]) == 8


def test_board_jamais_reconstruit_depuis_une_fen_en_cours_de_partie():
    """Garde-fou explicite (CLAUDE.md : chess.Board(fen) efface move_stack) :
    l'historique move_stack doit rester intact après plusieurs coups —
    condition nécessaire à la détection de la répétition ci-dessus."""
    partie = fp.PartieFinale(
        "7k/8/8/8/8/8/Q7/K7 w - - 0 1", "blancs", False,
        _jouer_fn_scripte(["h8h7", "h7h8"]),
    )
    partie.jouer_coup_alain(chess.Move.from_uci("a1b1"))
    partie.jouer_coup_alain(chess.Move.from_uci("b1a1"))
    assert len(partie.board.move_stack) == 4


# ── Règle des 50/75 coups ────────────────────────────────────────────────

def _construire_sequence_sans_fin_precoce(fen, n_demi_coups, seed):
    """Construit une suite de `n_demi_coups` coups qui n'avance aucun pion
    et ne capture jamais (pour faire grimper halfmove_clock), sans
    déclencher mat/pat/matériel insuffisant/triple répétition avant la fin
    de la suite — recherche gloutonne, déterministe (graine fixée),
    uniquement avec python-chess (jamais de moteur)."""
    import random

    board = chess.Board(fen)
    rng = random.Random(seed)
    coups = []
    for _ in range(n_demi_coups):
        candidats = [
            m for m in board.legal_moves
            if not board.is_capture(m) and board.piece_type_at(m.from_square) != chess.PAWN
        ]
        rng.shuffle(candidats)
        trouve = None
        for m in candidats:
            board.push(m)
            s_arrete = (
                board.is_checkmate() or board.is_stalemate()
                or board.is_insufficient_material() or board.is_repetition(3)
            )
            if s_arrete:
                board.pop()
                continue
            trouve = m
            break
        assert trouve is not None, "séquence introuvable — ajuster la graine"
        coups.append(trouve)
    return coups


def test_cinquantieme_coup_ordinateur_defend_propose_la_nulle():
    """Alain (camp_perdant != camp_alain) attaque avec tour+roi : au 50e
    coup sans prise ni coup de pion, l'ORDINATEUR (qui défend) propose la
    nulle."""
    fen = "7k/8/8/8/8/8/R7/4K3 w - - 0 1"  # roi+tour blancs (Alain) vs roi seul noir
    coups = _construire_sequence_sans_fin_precoce(fen, 100, seed=1)
    coups_alain = coups[0::2]   # demi-coups impairs (Alain, Blancs)
    coups_adversaire = coups[1::2]

    partie = fp.PartieFinale(fen, "blancs", False, _jouer_fn_scripte([m.uci() for m in coups_adversaire]))
    etat = None
    for m in coups_alain:
        etat = partie.jouer_coup_alain(m)
    assert etat["fin"] is None
    assert partie.board.halfmove_clock == 100
    assert etat["cinquante_coups"] == {"qui_defend": "ordinateur", "type": "proposition"}


def test_cinquantieme_coup_alain_defend_simple_rappel():
    """Même matériel, mais Alain joue le camp qui n'a que son roi (il
    défend) : seulement un RAPPEL, jamais une proposition — et Alain ne
    peut jamais la réclamer (aucune méthode de réclamation n'est exposée).
    Séquence à 101 demi-coups : le 50e coup d'Alain (camp_alain="noirs")
    tombe exactement sur le 100e demi-coup ; la réponse de l'adversaire qui
    suit aussitôt (101e demi-coup) ne doit PAS effacer le signal — c'est la
    persistance documentée dans finale_partie.py (le flash au seul coup où
    le seuil est franchi serait effacé par ce coup immédiat)."""
    fen = "7k/8/8/8/8/8/R7/4K3 w - - 0 1"
    coups = _construire_sequence_sans_fin_precoce(fen, 101, seed=1)
    coups_blancs = coups[0::2]   # 51 coups, joués par l'adversaire (ordinateur)
    coups_noirs = coups[1::2]    # 50 coups, joués par Alain (camp_alain = "noirs")
    assert len(coups_blancs) == 51 and len(coups_noirs) == 50

    # Alain = noirs (camp_perdant) : l'adversaire (blancs) a le trait de
    # départ, il joue donc avant qu'Alain ne voie la position.
    partie = fp.PartieFinale(fen, "noirs", False, _jouer_fn_scripte([m.uci() for m in coups_blancs]))
    assert partie.coups_san == [partie.coups_san[0]]  # ouverture de l'adversaire déjà jouée

    etat = None
    for m in coups_noirs:
        etat = partie.jouer_coup_alain(m)
    assert partie.board.halfmove_clock == 101  # 50e coup d'Alain (100) + réponse adverse (101)
    assert etat["fin"] is None
    assert etat["cinquante_coups"] == {"qui_defend": "alain", "type": "rappel"}
    assert not hasattr(partie, "reclamer_cinquante_coups")


def test_soixante_quinzieme_coup_nulle_automatique():
    fen = "7k/8/8/8/8/8/R7/4K3 w - - 0 1"
    coups = _construire_sequence_sans_fin_precoce(fen, 150, seed=3)
    coups_alain = coups[0::2]
    coups_adversaire = coups[1::2]

    partie = fp.PartieFinale(fen, "blancs", False, _jouer_fn_scripte([m.uci() for m in coups_adversaire]))
    etat = None
    for m in coups_alain:
        etat = partie.jouer_coup_alain(m)
        if etat.get("fin"):
            break
    assert etat["fin"] == {"gagnant": None, "raison": fp.RAISON_75_COUPS}
    assert partie.board.halfmove_clock >= 150


# ── Trait et camps inversés ──────────────────────────────────────────────

def test_adversaire_a_le_trait_joue_avant_le_premier_coup_d_alain():
    fen = "7k/8/8/8/8/8/8/QK6 b - - 0 1"  # trait aux Noirs (adversaire, Alain=blancs)
    partie = fp.PartieFinale(fen, "blancs", False, _jouer_fn_scripte(["h8h7"]))
    assert partie.coups_san == ["Kh7"]
    assert partie.etat()["trait"] == "blancs"


def test_camps_inverses_applique_une_seule_fois_au_lancement():
    """camp_perdant reste déterminé par le MATÉRIEL (noirs, roi seul) même
    si camps_inverses fait jouer Alain avec les noirs (le camp perdant) —
    "fixé par la finale même si les camps sont inversés"."""
    fen = "7k/8/6K1/8/8/8/Q7/8 w - - 0 1"  # blancs (K+Q) au trait, noirs = roi seul
    partie = fp.PartieFinale(fen, "blancs", True, _jouer_fn_scripte(["a2a3"]))
    assert partie.camp_alain == chess.BLACK      # camps inversés : Alain joue les noirs
    assert partie.camp_perdant == chess.BLACK    # mais le camp perdant reste les noirs (matériel)
    assert partie.coups_san == ["Qa3"]           # l'adversaire (blancs) a joué en premier


def test_camps_inverses_refuses_des_le_premier_coup():
    fen = "7k/8/8/8/8/8/8/QK6 b - - 0 1"  # trait aux Noirs (adversaire, Alain=blancs)
    partie = fp.PartieFinale(fen, "blancs", False, _jouer_fn_scripte(["h8h7"]))
    # L'adversaire a déjà ouvert la partie (trait de départ) : un coup a
    # déjà été joué, le changement est donc refusé.
    assert partie.coups_san == ["Kh7"]
    assert partie.changer_camps_inverses(True) is False
    assert partie.camp_alain == chess.WHITE  # inchangé


def test_camps_inverses_accepte_avant_le_premier_coup():
    fen = "6k1/8/6K1/8/8/8/Q7/8 b - - 0 1"  # trait aux noirs = Alain (camp_alain="noirs")
    partie = fp.PartieFinale(fen, "noirs", False, _jamais_appele)
    # Alain a le trait (c'est lui qui doit jouer en premier) : aucun coup
    # joué encore -> le changement doit réussir.
    assert partie.coups_san == []
    assert partie.changer_camps_inverses(True) is True
    assert partie.camp_alain == chess.WHITE


# ── Reprendre mon coup ───────────────────────────────────────────────────

def test_reprendre_mon_coup_recule_d_un_coup_complet():
    fen = "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1"
    partie = fp.PartieFinale(fen, "blancs", False, _jouer_fn_scripte(["h8g8"]))
    partie.jouer_coup_alain(chess.Move.from_uci("b1b2"))  # Qb2+ : seul Kg8 répond
    assert len(partie.coups_san) == 2
    ok = partie.reprendre_mon_coup()
    assert ok is True
    assert partie.coups_san == []
    assert partie.board.turn == chess.WHITE
    assert partie.fin is None


def test_reprendre_mon_coup_apres_mat_annule_seulement_le_coup_de_mat():
    fen = "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1"
    partie = fp.PartieFinale(fen, "blancs", False, _jamais_appele)
    partie.jouer_coup_alain(chess.Move.from_uci("b1b8"))
    assert partie.fin is not None
    ok = partie.reprendre_mon_coup()
    assert ok is True
    assert partie.fin is None
    assert partie.coups_san == []
    assert partie.board.turn == chess.WHITE


def test_reprendre_mon_coup_refuse_si_seul_le_trait_d_ouverture_a_ete_joue():
    fen = "7k/8/8/8/8/8/8/QK6 b - - 0 1"  # adversaire (Alain=blancs) a le trait de départ
    partie = fp.PartieFinale(fen, "blancs", False, _jouer_fn_scripte(["h8h7"]))
    assert partie.coups_san == ["Kh7"]
    ok = partie.reprendre_mon_coup()
    assert ok is False
    assert partie.coups_san == ["Kh7"]


# ── Hachures ──────────────────────────────────────────────────────────────

def test_hachures_position_connue():
    fen = "7k/8/6K1/8/8/8/Q7/8 w - - 0 1"
    partie = fp.PartieFinale(fen, "blancs", False, _jamais_appele)
    assert set(partie.etat()["hachures"]) == {"g7", "g8", "h7"}


def test_hachures_aucun_camp_perdant_liste_vide():
    """Position hors du cas "camp perdant" (aucun camp n'a QUE son roi,
    les deux ont une pièce en plus) : aucune hachure, jamais une exception."""
    fen = "7k/8/6K1/8/8/8/5p2/5N2 w - - 0 1"  # cavalier blanc, pion noir
    board = chess.Board(fen)
    assert fp.determiner_camp_perdant(board) is None
    partie = fp.PartieFinale(fen, "blancs", False, _jamais_appele)
    assert partie.camp_perdant is None
    assert partie.etat()["hachures"] == []


# ── Moteur indisponible : jamais d'exception ────────────────────────────

def test_adversaire_indisponible_ne_joue_rien_ni_exception():
    fen = "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1"
    partie = fp.PartieFinale(fen, "blancs", False, lambda board: None)
    etat = partie.jouer_coup_alain(chess.Move.from_uci("b1b7"))  # coup neutre, pas de mat
    assert etat["fin"] is None
    assert etat["trait"] == "noirs"  # l'adversaire n'a pas répondu, mais aucune exception
    assert len(etat["coups"]) == 1


# ── nouvelle_partie() : construction depuis une entrée de bibliothèque ──

def test_nouvelle_partie_depuis_entree_bibliotheque():
    entree = {"fen": "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1", "camp_alain": "blancs"}
    partie = fp.nouvelle_partie(entree, False, _jamais_appele)
    assert isinstance(partie, fp.PartieFinale)
    assert partie.camp_alain == chess.WHITE

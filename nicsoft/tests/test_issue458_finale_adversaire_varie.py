"""
nicsoft/tests/test_issue458_finale_adversaire_varie.py — AlChess (issue #458)

Socle du mode Finales (portage ChessCoach, voir docs/contexte/finales.md) :
choix du coup de l'adversaire automatique quand "Adversaire varié" est
coché (nicsoft/modes/finales/finale_adversaire_varie.py). Deux régimes :
tables Syzygy (simulées — jamais de vraie table ni de vrai moteur) et
repli moteur (callable factice, jamais de vrai Stockfish), conformément à
la consigne de l'issue.
"""

import random
from unittest.mock import patch

import chess
import pytest

from nicsoft import config
from nicsoft.modes.finales import finale_adversaire_varie as fav
from nicsoft.modes.finales import syzygy_tables


FEN_HORS_PERIMETRE = "7k/4p3/8/8/4K3/3N1B2/4Q3/8 w - - 0 1"  # 6 pièces


# ── Régime Syzygy (tables simulées via monkeypatch) ──────────────────────

def test_source_syzygy_dans_le_perimetre():
    board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")
    with patch.object(
        syzygy_tables, "distances_dtz_coups_preservant_resultat",
        return_value={"resultat": 1, "distances": {"e4f5": 43}},
    ):
        random.seed(0)
        resultat = fav.choisir_coup_adversaire_varie(board, lambda: [])
    assert resultat["source"] == "syzygy"
    assert resultat["move"] == chess.Move.from_uci("e4f5")
    assert resultat["est_meilleur"]


def test_graine_fixee_reproductible():
    board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")
    distances = {"g7h8": 40, "g7g8": 40, "g7f8": 40, "g7h7": 40, "g7h6": 40}
    with patch.object(
        syzygy_tables, "distances_dtz_coups_preservant_resultat",
        return_value={"resultat": -1, "distances": distances},
    ):
        random.seed(2)
        r1 = fav.choisir_coup_adversaire_varie(board, lambda: [])
        random.seed(2)
        r2 = fav.choisir_coup_adversaire_varie(board, lambda: [])
    assert r1["move"] == r2["move"]


def test_tirage_produit_plusieurs_defenses_differentes():
    """Même principe que l'exemple de l'issue ChessCoach #170 (fou+cavalier,
    deux lignes selon la défense noire) : sur plusieurs graines, le tirage
    doit visiter plus d'une des 5 défenses à distance égale."""
    board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")
    distances = {"g7h8": 40, "g7g8": 40, "g7f8": 40, "g7h7": 40, "g7h6": 40}
    resultats = set()
    with patch.object(
        syzygy_tables, "distances_dtz_coups_preservant_resultat",
        return_value={"resultat": -1, "distances": distances},
    ):
        for seed in range(10):
            random.seed(seed)
            r = fav.choisir_coup_adversaire_varie(board, lambda: [])
            resultats.add(r["move"].uci())
    assert len(resultats) > 1
    assert resultats.issubset(set(distances))


def test_meilleur_move_deterministe_departage_alphabetique():
    board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")
    distances = {"g7h8": 40, "g7g8": 40, "g7f8": 40, "g7h7": 40, "g7h6": 40}
    with patch.object(
        syzygy_tables, "distances_dtz_coups_preservant_resultat",
        return_value={"resultat": -1, "distances": distances},
    ):
        for seed in range(5):
            random.seed(seed)
            r = fav.choisir_coup_adversaire_varie(board, lambda: [])
            assert r["meilleur_move"] == chess.Move.from_uci("g7f8")


def test_perdant_choisit_la_meilleure_defense_distance_maximale():
    board = chess.Board("7k/8/8/5K2/8/3N1B2/8/8 b - - 1 1")
    # Résultat perdant (-1) : meilleure défense = distance MAXIMALE (42).
    distances = {"h8g8": 42, "h8h7": 10, "h8g7": 42}
    with patch.object(
        syzygy_tables, "distances_dtz_coups_preservant_resultat",
        return_value={"resultat": -1, "distances": distances},
    ):
        for seed in range(5):
            random.seed(seed)
            r = fav.choisir_coup_adversaire_varie(board, lambda: [], marge_demi_coups=0)
            # Avec une marge nulle, seul le coup à la distance maximale reste.
            assert r["move"].uci() in ("h8g8", "h8g7")
            assert r["meilleur_move"].uci() in ("h8g8", "h8g7")


def test_gagnant_ne_sous_promeut_jamais_au_hasard_phase_suivante_hors_marge():
    """Issue #488 : à distance corrigée égale (1, deux coups de pion/prises
    qui gagnent), seul celui dont la phase suivante reste proche de la
    meilleure (même marge) est tiré au sort — jamais une sous-promotion qui
    gagne mais mate beaucoup plus lentement (tour plutôt que dame)."""
    board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")
    info = {
        "resultat": 1,
        "distances": {"e7e8q": 1, "e7e8r": 1},
        "distances_phase_suivante": {"e7e8q": 14, "e7e8r": 24},
        "zeroing": {"e7e8q", "e7e8r"},
        "mats": frozenset(),
    }
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=info):
        for seed in range(10):
            random.seed(seed)
            r = fav.choisir_coup_adversaire_varie(board, lambda: [], marge_demi_coups=4)
            # e7e8r resterait dans la marge de DISTANCE (1 == 1), mais sa
            # phase suivante (24) est hors marge (4) de la meilleure (14).
            assert r["move"] == chess.Move.from_uci("e7e8q")
            assert r["meilleur_move"] == chess.Move.from_uci("e7e8q")


def test_un_seul_coup_acceptable_le_joue_directement():
    board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")
    with patch.object(
        syzygy_tables, "distances_dtz_coups_preservant_resultat",
        return_value={"resultat": 1, "distances": {"e4f5": 43}},
    ):
        r = fav.choisir_coup_adversaire_varie(board, lambda: [])
    assert r["move"] == chess.Move.from_uci("e4f5")
    assert r["est_meilleur"]


def test_marge_demi_coups_configurable_en_parametre():
    board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")
    with patch.object(
        syzygy_tables, "distances_dtz_coups_preservant_resultat",
        return_value={"resultat": 1, "distances": {"a1a2": 10, "a1a3": 12}},
    ):
        for seed in range(5):
            random.seed(seed)
            r = fav.choisir_coup_adversaire_varie(board, lambda: [], marge_demi_coups=0)
            assert r["move"] == chess.Move.from_uci("a1a2")


def test_jamais_de_coup_hors_de_l_ensemble_preservant_le_resultat():
    board = chess.Board("5r2/5k2/5P2/5K2/8/8/8/3R4 b - - 0 1")
    with patch.object(
        syzygy_tables, "distances_dtz_coups_preservant_resultat",
        return_value={"resultat": 0, "distances": {"f8d8": 0, "f8c8": 0, "f8b8": 0, "f8a8": 0}},
    ):
        for seed in range(10):
            random.seed(seed)
            r = fav.choisir_coup_adversaire_varie(board, lambda: [])
            assert r["move"].uci() in {"f8d8", "f8c8", "f8b8", "f8a8"}
            assert r["move"].uci() != "f8h8"


def test_choisir_coup_adversaire_varie_replie_sur_le_moteur_sans_tables():
    """Tables absentes (None) sur une position pourtant dans leur périmètre :
    doit basculer sur le régime moteur, jamais renvoyer None juste parce
    que les tables manquent."""
    board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")
    appele = []

    def top():
        appele.append(True)
        return [{"move": "e4f5", "cp": 900, "mate": None}]

    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
        resultat = fav.choisir_coup_adversaire_varie(board, top)
    assert appele, "le régime moteur doit être sollicité"
    assert resultat["move"] == chess.Move.from_uci("e4f5")
    assert resultat["source"] == "moteur"


# ── Régime moteur (hors périmètre/tables absentes) — callable factice ───

def test_top3_et_marge_cp_filtrent_les_candidats():
    board = chess.Board(FEN_HORS_PERIMETRE)

    def top():
        return [
            {"move": "e4e5", "cp": 500, "mate": None},
            {"move": "d3e5", "cp": 480, "mate": None},   # écart 20 <= marge 30
            {"move": "f3g2", "cp": 440, "mate": None},   # écart 60 > marge 30
        ]

    vus = set()
    for seed in range(20):
        random.seed(seed)
        r = fav.choisir_coup_adversaire_varie(board, top, marge_cp=30)
        assert r["source"] == "moteur"
        vus.add(r["move"].uci())
    assert vus == {"e4e5", "d3e5"}


def test_jamais_plus_de_marge_que_le_meilleur():
    board = chess.Board(FEN_HORS_PERIMETRE)

    def top():
        return [{"move": "e4e5", "cp": 100, "mate": None}, {"move": "d3e5", "cp": 50, "mate": None}]

    for seed in range(20):
        random.seed(seed)
        r = fav.choisir_coup_adversaire_varie(board, top, marge_cp=30)
        assert r["move"] == chess.Move.from_uci("e4e5")


def test_score_mate_prioritaire_sur_cp():
    board = chess.Board(FEN_HORS_PERIMETRE)

    def top():
        return [{"move": "a1a2", "cp": None, "mate": 3}, {"move": "b1b2", "cp": 900, "mate": None}]

    r = fav.choisir_coup_adversaire_varie(board, top, marge_cp=30)
    assert r["move"] == chess.Move.from_uci("a1a2")
    assert r["est_meilleur"]


def test_moteur_totalement_indisponible_retourne_none():
    board = chess.Board(FEN_HORS_PERIMETRE)
    r = fav.choisir_coup_adversaire_varie(board, lambda: [])
    assert r is None


def test_un_seul_coup_dans_le_top():
    board = chess.Board(FEN_HORS_PERIMETRE)

    def top():
        return [{"move": "e4e5", "cp": 10, "mate": None}]

    r = fav.choisir_coup_adversaire_varie(board, top, marge_cp=30)
    assert r["move"] == chess.Move.from_uci("e4e5")
    assert r["est_meilleur"]


def test_tables_absentes_sur_moins_de_5_pieces_utilise_aussi_le_moteur():
    """Distingue hors périmètre (>5 pièces) de tables absentes (<=5 pièces
    mais sonde en échec) — les deux doivent retomber sur le régime moteur."""
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
        board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")

        def top():
            return [{"move": "e4f5", "cp": 900, "mate": None}]

        r = fav.choisir_coup_adversaire_varie(board, top)
    assert r["source"] == "moteur"


# ── Constantes de config.py lues par défaut ──────────────────────────────

def test_constantes_existent_avec_les_valeurs_de_depart():
    assert config.FINALE_ADVERSAIRE_VARIE_MARGE_DEMI_COUPS == 4
    assert config.FINALE_ADVERSAIRE_VARIE_MARGE_CP == 30


def test_valeur_par_defaut_relue_depuis_config_pas_figee_a_l_import():
    """Un override de config (comme un futur réglage) doit être repris sans
    avoir à relancer le process — vérifie que choisir_coup_adversaire_varie
    relit config.FINALE_ADVERSAIRE_VARIE_MARGE_CP à chaque appel plutôt que
    de capturer sa valeur une fois pour toutes."""
    board = chess.Board(FEN_HORS_PERIMETRE)

    def top():
        return [{"move": "e4e5", "cp": 100, "mate": None}, {"move": "d3e5", "cp": 50, "mate": None}]

    ancienne = config.FINALE_ADVERSAIRE_VARIE_MARGE_CP
    try:
        config.FINALE_ADVERSAIRE_VARIE_MARGE_CP = 0
        for seed in range(5):
            random.seed(seed)
            r = fav.choisir_coup_adversaire_varie(board, top)
            assert r["move"] == chess.Move.from_uci("e4e5")
    finally:
        config.FINALE_ADVERSAIRE_VARIE_MARGE_CP = ancienne

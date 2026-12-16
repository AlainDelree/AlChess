"""
nicsoft/tests/test_issue424_pgn_review_export.py — AlChess

Issue #424 : export PGN annoté de l'écran d'analyse (évaluations,
horloges connues, variantes des coups fautifs, en-têtes), format Lichess.

Couvre `nicsoft.engine.pgn_manager.build_review_pgn()` — entièrement hors
ligne/sans moteur réel : les "lines"/pv sont des dicts fournis à la main,
comme le ferait le navigateur après une analyse simulée. Chaque PGN produit
est relu avec python-chess (node.eval()/node.clock()/node.variations),
exigence centrale de l'issue.
"""
import io

import chess
import chess.pgn
import pytest

from nicsoft.engine.pgn_manager import build_review_pgn
from nicsoft.engine.move_quality import REVIEW_PASS2_SEUIL_CP


def _read(pgn_text):
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    assert game is not None, f"PGN non relu par python-chess :\n{pgn_text}"
    return game


def _variation_sans(variation_node):
    """SAN de toute la variante (coup joué par ce nœud INCLUS) — `.mainline()`
    d'un GameNode ne parcourt que ses propres enfants, jamais son propre coup."""
    return [variation_node.san()] + [m.san() for m in variation_node.mainline()]


def _mv(uci, eval_cp=None, eval_mate=None, clk=None, quality_text=None,
       delta_cp=None, fen_avant_coup=None, lines=None):
    return {
        "uci": uci, "eval_cp": eval_cp, "eval_mate": eval_mate, "clk": clk,
        "quality_text": quality_text, "delta_cp": delta_cp,
        "fen_avant_coup": fen_avant_coup, "lines": lines,
    }


# ═══════════════════════════════════════════════════════════════════════
# 1. Évaluations « [%eval ...] » — point de vue Blancs, mat, signe.
# ═══════════════════════════════════════════════════════════════════════

def test_eval_cp_point_de_vue_blancs():
    pgn = build_review_pgn({}, [_mv("e2e4", eval_cp=45)], "*")
    game = _read(pgn)
    node = game.next()
    assert node.eval().white().score() == 45


def test_eval_mate_blancs_matent():
    pgn = build_review_pgn({}, [_mv("e2e4", eval_mate=3)], "*")
    game = _read(pgn)
    node = game.next()
    assert node.eval().white().mate() == 3
    assert "#3" in node.comment


def test_eval_mate_noirs_matent_signe_negatif():
    pgn = build_review_pgn({}, [_mv("e2e4", eval_mate=-3)], "*")
    game = _read(pgn)
    node = game.next()
    assert node.eval().white().mate() == -3
    assert "#-3" in node.comment


def test_eval_absente_jamais_devinee():
    pgn = build_review_pgn({}, [_mv("e2e4")], "*")
    game = _read(pgn)
    node = game.next()
    assert node.eval() is None
    assert "[%eval" not in (node.comment or "")


# ═══════════════════════════════════════════════════════════════════════
# 2. Horloges — jamais devinées/interpolées, conservées si connues.
# ═══════════════════════════════════════════════════════════════════════

def test_horloge_connue_ecrite_et_relue():
    pgn = build_review_pgn({}, [_mv("e2e4", clk="0:14:59")], "*")
    game = _read(pgn)
    node = game.next()
    assert node.clock() == pytest.approx(899.0, abs=0.05)


def test_horloge_inconnue_jamais_devinee():
    pgn = build_review_pgn(
        {}, [_mv("e2e4", clk="0:14:59"), _mv("e7e5", clk=None)], "*",
    )
    game = _read(pgn)
    node = game.next()
    assert node.clock() == pytest.approx(899.0, abs=0.05)
    node = node.next()
    assert node.clock() is None


def test_horloges_jamais_interpolees_entre_deux_coups_connus():
    # Deux coups avec horloge connue encadrant un coup sans horloge : le
    # coup du milieu doit rester None, jamais une moyenne/interpolation.
    pgn = build_review_pgn({}, [
        _mv("e2e4", clk="0:14:59"),
        _mv("e7e5", clk=None),
        _mv("g1f3", clk="0:14:30"),
    ], "*")
    game = _read(pgn)
    clocks = []
    node = game
    for _ in range(3):
        node = node.next()
        clocks.append(node.clock())
    assert clocks[0] == pytest.approx(899.0, abs=0.05)
    assert clocks[1] is None
    assert clocks[2] == pytest.approx(870.0, abs=0.05)


# ═══════════════════════════════════════════════════════════════════════
# 3. Un seul commentaire, ordre eval/clk/qualité.
# ═══════════════════════════════════════════════════════════════════════

def test_un_seul_commentaire_ordre_eval_clk_qualite():
    pgn = build_review_pgn({}, [
        _mv("e2e4", eval_cp=-10, clk="0:14:59", quality_text="?! 15cp"),
    ], "*")
    game = _read(pgn)
    node = game.next()
    assert node.comment == "[%eval -0.10] [%clk 0:14:59] ?! 15cp"
    assert "}{" not in pgn.replace(" ", "")


# ═══════════════════════════════════════════════════════════════════════
# 4. Variantes des coups fautifs (>= REVIEW_PASS2_SEUIL_CP).
# ═══════════════════════════════════════════════════════════════════════

_FEN_APRES_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"


def test_coup_fautif_noir_recoit_3_variantes_sans_repeter_le_coup_joue():
    lignes = [
        {"move": "c7c5", "cp": 20, "mate": None, "pv": ["c7c5", "g1f3", "b8c6"]},
        {"move": "e7e5", "cp": -200, "mate": None, "pv": ["e7e5"]},  # coup joué -> exclu
        {"move": "g8f6", "cp": 10, "mate": None, "pv": ["g8f6", "e4e5"]},
        {"move": "c7c6", "cp": 5, "mate": None, "pv": ["c7c6"]},
    ]
    pgn = build_review_pgn({}, [
        _mv("e2e4", eval_cp=30),
        _mv("e7e5", eval_cp=200, delta_cp=REVIEW_PASS2_SEUIL_CP + 120,
            fen_avant_coup=_FEN_APRES_E4, lines=lignes, quality_text="?! 220cp"),
    ], "*")
    game = _read(pgn)
    node_e4 = game.next()
    variations = node_e4.variations
    assert len(variations) == 4  # coup joué + 3 alternatives
    alt_moves = [v.move.uci() for v in variations[1:]]
    assert "e7e5" not in alt_moves
    assert alt_moves == ["c7c5", "g8f6", "c7c6"]
    # Première variante : eval du point de vue Blancs (mover = Noir ici,
    # donc cp inversé : 20 (Noirs) -> -0.20 (Blancs)).
    assert variations[1].eval().white().score() == -20
    assert _variation_sans(variations[1]) == ["c5", "Nf3", "Nc6"]


def test_coup_fautif_blanc_eval_variante_pas_inversee():
    fen_depart = chess.STARTING_FEN
    lignes = [
        {"move": "g1f3", "cp": 50, "mate": None, "pv": ["g1f3"]},
        {"move": "d2d4", "cp": 40, "mate": None, "pv": ["d2d4"]},
        {"move": "c2c4", "cp": 30, "mate": None, "pv": ["c2c4"]},
    ]
    pgn = build_review_pgn({}, [
        _mv("a2a3", eval_cp=-150, delta_cp=REVIEW_PASS2_SEUIL_CP + 50,
            fen_avant_coup=fen_depart, lines=lignes, quality_text="?! 150cp"),
    ], "*")
    game = _read(pgn)
    # Le coup fautif est le PREMIER de la partie : ses alternatives vivent
    # dans game.variations (le parent), pas dans node.variations (celles
    # du coup suivant APRÈS a3, qui n'existe pas ici).
    variations = game.variations
    assert len(variations) == 4
    # Mover = Blancs : cp de la ligne déjà en point de vue Blancs, pas d'inversion.
    assert variations[1].eval().white().score() == 50


def test_coup_non_fautif_aucune_variante():
    lignes = [
        {"move": "c7c5", "cp": 20, "mate": None, "pv": ["c7c5"]},
        {"move": "g8f6", "cp": 10, "mate": None, "pv": ["g8f6"]},
    ]
    pgn = build_review_pgn({}, [
        _mv("e2e4", eval_cp=30),
        _mv("e7e5", eval_cp=25, delta_cp=10,  # sous le seuil
            fen_avant_coup=_FEN_APRES_E4, lines=lignes),
    ], "*")
    game = _read(pgn)
    node_e4 = game.next()
    assert len(node_e4.variations) == 1  # seulement le coup joué


def test_coup_fautif_sans_lignes_disponibles_aucune_variante_sans_erreur():
    pgn = build_review_pgn({}, [
        _mv("e2e4", eval_cp=30),
        _mv("e7e5", eval_cp=200, delta_cp=REVIEW_PASS2_SEUIL_CP + 50,
            fen_avant_coup=_FEN_APRES_E4, lines=None),
    ], "*")
    game = _read(pgn)
    node_e4 = game.next()
    assert len(node_e4.variations) == 1


def test_variante_limitee_a_8_demi_coups():
    pv_long = ["c7c5", "g1f3", "b8c6", "f1b5", "a7a6", "b5a4", "g8f6", "e1g1", "f8e7"]
    lignes = [{"move": "c7c5", "cp": 20, "mate": None, "pv": pv_long}]
    pgn = build_review_pgn({}, [
        _mv("e2e4", eval_cp=30),
        _mv("e7e5", eval_cp=200, delta_cp=REVIEW_PASS2_SEUIL_CP + 50,
            fen_avant_coup=_FEN_APRES_E4, lines=lignes),
    ], "*")
    game = _read(pgn)
    node_e4 = game.next()
    variation = node_e4.variations[1]
    sans = _variation_sans(variation)
    assert len(sans) == 8  # jamais plus que MAX_VARIATION_HALF_MOVES
    assert sans == ["c5", "Nf3", "Nc6", "Bb5", "a6", "Ba4", "Nf6", "O-O"]


def test_variante_ligne_sans_pv_utilise_quand_meme_le_premier_coup():
    # Rétro-compatibilité : une "line" ne portant pas encore "pv" (ancien
    # format get_multipv) doit toujours produire une variante d'un coup.
    lignes = [{"move": "c7c5", "cp": 20, "mate": None}]
    pgn = build_review_pgn({}, [
        _mv("e2e4", eval_cp=30),
        _mv("e7e5", eval_cp=200, delta_cp=REVIEW_PASS2_SEUIL_CP + 50,
            fen_avant_coup=_FEN_APRES_E4, lines=lignes),
    ], "*")
    game = _read(pgn)
    node_e4 = game.next()
    variation = node_e4.variations[1]
    assert _variation_sans(variation) == ["c5"]


def test_variante_coup_illegal_ignoree_sans_erreur():
    lignes = [
        {"move": "a1a1", "cp": 999, "mate": None, "pv": ["a1a1"]},  # illégal
        {"move": "c7c5", "cp": 20, "mate": None, "pv": ["c7c5"]},
    ]
    pgn = build_review_pgn({}, [
        _mv("e2e4", eval_cp=30),
        _mv("e7e5", eval_cp=200, delta_cp=REVIEW_PASS2_SEUIL_CP + 50,
            fen_avant_coup=_FEN_APRES_E4, lines=lignes),
    ], "*")
    game = _read(pgn)
    node_e4 = game.next()
    alt_moves = [v.move.uci() for v in node_e4.variations[1:]]
    assert alt_moves == ["c7c5"]


# ═══════════════════════════════════════════════════════════════════════
# 5. En-têtes — seulement s'ils sont connus, jamais inventés.
# ═══════════════════════════════════════════════════════════════════════

def test_entetes_connus_ecrits():
    pgn = build_review_pgn({
        "Event": "Club Alain", "Date": "2026.12.16", "WhiteElo": "1500",
    }, [_mv("e2e4")], "1-0")
    game = _read(pgn)
    assert game.headers["Event"] == "Club Alain"
    assert game.headers["Date"] == "2026.12.16"
    assert game.headers["WhiteElo"] == "1500"
    assert game.headers["Result"] == "1-0"


def test_entetes_inconnus_absents():
    pgn = build_review_pgn({}, [_mv("e2e4")], "*")
    game = _read(pgn)
    # python-chess met "?" par défaut pour un en-tête jamais fourni —
    # jamais une valeur inventée par build_review_pgn lui-même.
    assert "TimeControl" not in dict(game.headers) or game.headers["TimeControl"] == "?"
    assert "BlackElo" not in dict(game.headers) or game.headers["BlackElo"] == "?"


def test_white_black_toujours_ecrits_separement_des_headers_connus():
    pgn = build_review_pgn({"White": "Alain", "Black": "Jessica"}, [_mv("e2e4")], "1-0")
    game = _read(pgn)
    assert game.headers["White"] == "Alain"
    assert game.headers["Black"] == "Jessica"


# ═══════════════════════════════════════════════════════════════════════
# 6. Position de départ non standard (FEN) — préservée.
# ═══════════════════════════════════════════════════════════════════════

def test_start_fen_personnalise_preserve():
    fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 5"
    pgn = build_review_pgn({}, [_mv("e2e4")], "*", start_fen=fen)
    game = _read(pgn)
    assert game.headers.get("FEN") == fen


# ═══════════════════════════════════════════════════════════════════════
# 7. Coup invalide ignoré sans faire échouer toute la construction.
# ═══════════════════════════════════════════════════════════════════════

def test_coup_uci_invalide_ignore_sans_lever():
    pgn = build_review_pgn({}, [_mv("e2e4"), {"uci": "zz99"}, _mv("e7e5")], "*")
    game = _read(pgn)
    sans = [m.san() for m in game.mainline()]
    assert sans == ["e4", "e5"]

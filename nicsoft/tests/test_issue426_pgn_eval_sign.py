"""
nicsoft/tests/test_issue426_pgn_eval_sign.py — AlChess

Issue #426 : les évaluations « [%eval ...] » des variantes proposées pour
un coup fautif des NOIRS étaient du point de vue des Noirs au lieu du
point de vue des Blancs dans le PGN d'analyse téléchargé — alors que
`pgn_manager.build_review_pgn()`/`_add_fautif_variations()` convertit
correctement (voir test_issue424_pgn_review_export.py, déjà vert).

Cause réelle : `server.py::on_analyser_pgn()` (callback de la passe 2,
coups fautifs) appelait `_review_multipv_service.seed(fen, board,
res["lines"])` AVANT d'émettre `analyse_approfondissement_coup` avec ces
mêmes `res["lines"]`. `ReviewMultiPVService.seed()` délègue à
`_format_lines()`, qui convertit `cp`/`mate` en point de vue Blancs EN
PLACE dans les dicts reçus (`line["cp"] = cp_white`, voir
review_multipv.py) — pour alimenter son propre cache des flèches. Comme
`seed()` recevait la liste PARTAGÉE avec l'événement émis juste après
(jamais une copie), cette conversion contaminait les lignes envoyées au
navigateur : déjà converties point de vue Blancs une première fois ici,
elles l'étaient une seconde fois par `build_review_pgn()` au téléchargement
— double conversion, donc un signe inversé pour toute position où le
camp au trait est NOIR (sans négation, un camp au trait BLANC donne la
même valeur dans les deux sens, d'où l'absence de symptôme côté Blancs).

Corrigé en passant une copie des dicts à `seed()` (`[dict(line) for line
in res["lines"]]`) — jamais les dicts originaux.

Sections :
1. Reproduction isolée de la contamination (ReviewMultiPVService.seed())
   et non-régression du cache qu'il alimente.
2. Bout en bout server.py::on_analyser_pgn (faux EngineManager, aucun
   moteur réel) : "lines" émises dans analyse_approfondissement_coup
   restent au point de vue du camp au trait, jamais mutées par le seed.
3. pgn_manager.build_review_pgn() : mat dans une variante des Noirs
   ("#-n") et des Blancs ("#n", non-régression) — jamais testé par
   test_issue424_pgn_review_export.py (seulement le mat du coup joué).
"""
import copy
import io
import threading

import chess
import chess.pgn
import pytest

from nicsoft.engine.move_quality import REVIEW_PASS2_SEUIL_CP
from nicsoft.engine.pgn_manager import build_review_pgn
from nicsoft.engine.review_multipv import ReviewMultiPVService
from nicsoft.web import server

_FEN_APRES_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"


def _read(pgn_text):
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    assert game is not None, f"PGN non relu par python-chess :\n{pgn_text}"
    return game


def _mv(uci, eval_cp=None, eval_mate=None, delta_cp=None,
       fen_avant_coup=None, lines=None, quality_text=None):
    return {
        "uci": uci, "eval_cp": eval_cp, "eval_mate": eval_mate, "clk": None,
        "quality_text": quality_text, "delta_cp": delta_cp,
        "fen_avant_coup": fen_avant_coup, "lines": lines,
    }


# ═══════════════════════════════════════════════════════════════════════
# 1. ReviewMultiPVService.seed() : conversion EN PLACE — jamais sur les
#    dicts originaux si l'appelant lui passe une copie.
# ═══════════════════════════════════════════════════════════════════════

def test_seed_mute_les_dicts_recus_en_place():
    """Caractérise le mécanisme exact de la contamination : seed() modifie
    les dicts qu'on lui donne, jamais une copie interne. C'est pour ça que
    server.py doit lui passer une copie (section 2) plutôt que res["lines"]
    directement."""
    lines = [{"move": "c7c5", "cp": 530, "mate": None, "pv": ["c7c5"]}]
    svc = ReviewMultiPVService(engine_factory=lambda: None)
    svc.seed(_FEN_APRES_E4, chess.Board(_FEN_APRES_E4), lines)
    # Camp au trait = Noir : converti point de vue Blancs, donc négatif.
    assert lines[0]["cp"] == -530


def test_seed_sur_une_copie_laisse_loriginal_intact():
    lines = [{"move": "c7c5", "cp": 530, "mate": None, "pv": ["c7c5"]}]
    svc = ReviewMultiPVService(engine_factory=lambda: None)
    svc.seed(_FEN_APRES_E4, chess.Board(_FEN_APRES_E4), [dict(l) for l in lines])
    assert lines[0]["cp"] == 530  # jamais touché
    cached = svc.get_cached(_FEN_APRES_E4)
    assert cached["lines"][0]["cp"] == -530  # le cache, lui, est bien converti


# ═══════════════════════════════════════════════════════════════════════
# 2. server.py::on_analyser_pgn — bout en bout (faux EngineManager, aucun
#    moteur réel) : non-régression de la contamination pour un coup fautif
#    des NOIRS en passe 2 (le seul cas visible, voir docstring du module).
# ═══════════════════════════════════════════════════════════════════════

class _FakeEngineManagerApprofondiNoir:
    """Simule un coup fautif des Noirs approfondi en passe 2 — aucun vrai
    moteur. "lines" brutes, point de vue du camp au trait (Noir ici),
    comme le ferait réellement EngineAnalysisMixin.get_multipv(). Issue
    #533 : la passe 2 n'est plus produite par analyser_partie() (passe 1
    seule désormais, faire_passe2=False) mais par approfondir_partie(),
    appelée séparément par on_approfondir_analyse_pgn."""

    def __init__(self, engine_path, engine_elo=1500, analyse_active=True, engine_options=None):
        pass

    def analyser_partie(self, moves_uci, callback=None, seq_moves=3, should_continue=None, faire_passe2=True):
        res = {
            "qualite": "erreur", "delta_cp": 220, "best_move": "c7c5",
            "punishment_line": [], "fen_avant_coup": _FEN_APRES_E4,
            "eval_cp": -530, "eval_mate": None, "pass": 1,
            "lines": [
                {"move": "c7c5", "cp": 530, "mate": None, "pv": ["c7c5"]},
                {"move": "g8f6", "cp": 480, "mate": None, "pv": ["g8f6"]},
            ],
        }
        resultats = [res]
        if callback:
            callback(0, len(moves_uci), res)
        return resultats

    def approfondir_partie(self, moves_uci, resultats, callback=None, seq_moves=3, should_continue=None):
        res2 = {
            "qualite": "erreur", "delta_cp": 220, "best_move": "c7c5",
            "punishment_line": [], "fen_avant_coup": _FEN_APRES_E4,
            "eval_cp": -530, "eval_mate": None, "pass": 2,
            "refine_index": 0, "refine_total": 1,
            "lines": [
                {"move": "c7c5", "cp": 530, "mate": None, "pv": ["c7c5"]},
                {"move": "g8f6", "cp": 480, "mate": None, "pv": ["g8f6"]},
            ],
        }
        if callback:
            callback(0, len(moves_uci), res2)
        return resultats

    def quit(self):
        pass


class _ImmediateThread:
    def __init__(self, target=None, daemon=None):
        self._target = target

    def start(self):
        self._target()


@pytest.fixture
def _server_env(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "_analyse_cancel_event", None)
    monkeypatch.setattr(server, "_approfondir_cancel_event", None)
    monkeypatch.setattr(server, "_dernier_pass1", None)
    monkeypatch.setattr(server, "SKIP_AUTO_ANALYSE", False)
    monkeypatch.setattr(server, "_app_state", "game_over")
    # Issue #426 : contrairement à test_issue424_server_pgn_analyse.py
    # (_review_multipv_service=None, qui désactive l'appel à seed() et donc
    # ne peut PAS détecter cette contamination), on utilise ici une vraie
    # instance — seed() est réellement appelé, comme en production.
    monkeypatch.setattr(server, "_review_multipv_service", ReviewMultiPVService(engine_factory=lambda: None))
    monkeypatch.setattr(server, "DATA_DIR", tmp_path)
    monkeypatch.setattr(threading, "Thread", _ImmediateThread)
    import nicsoft.engine.engine_manager as engine_manager_module
    monkeypatch.setattr(engine_manager_module, "EngineManager", _FakeEngineManagerApprofondiNoir)
    monkeypatch.setattr(engine_manager_module, "find_stockfish", lambda: "stockfish-factice")
    events = []
    monkeypatch.setattr(server.socketio, "emit", lambda name, data=None: events.append((name, data)))
    return events


def test_approfondissement_noir_emet_des_lignes_non_contaminees(_server_env):
    events = _server_env
    server.on_analyser_pgn({"moves": ["e7e5"], "gen": 1})
    server.on_approfondir_analyse_pgn({"gen": 1})

    approf = dict(next(d for n, d in events if n == "analyse_approfondissement_coup"))
    # Jamais déjà reconverties point de vue Blancs ici : build_review_pgn()
    # fait cette conversion lui-même à partir du camp au trait — les
    # recevoir déjà converties causerait un double-retournement de signe.
    assert approf["lines"] == [
        {"move": "c7c5", "cp": 530, "mate": None, "pv": ["c7c5"]},
        {"move": "g8f6", "cp": 480, "mate": None, "pv": ["g8f6"]},
    ]


def test_approfondissement_noir_alimente_quand_meme_le_cache_des_fleches(_server_env):
    """Non-régression #423/#352 : seed() doit continuer à alimenter le
    cache des flèches avec la conversion point de vue Blancs, même si on
    lui passe désormais une copie plutôt que res["lines"] directement."""
    events = _server_env
    server.on_analyser_pgn({"moves": ["e7e5"], "gen": 1})
    server.on_approfondir_analyse_pgn({"gen": 1})

    cached = server._review_multipv_service.get_cached(_FEN_APRES_E4)
    assert cached is not None
    cp_par_coup = {l["move"]: l["cp"] for l in cached["lines"]}
    assert cp_par_coup["c7c5"] == -530
    assert cp_par_coup["g8f6"] == -480


def test_approfondissement_noir_telecharge_avec_le_bon_signe(_server_env):
    """Bout en bout, émission -> build_review_pgn() : la ligne la plus
    favorable aux Noirs (cp le plus élevé point de vue Noir, c7c5=530)
    doit avoir l'évaluation la PLUS BASSE point de vue Blancs dans le PGN
    téléchargé — résultat attendu explicite de l'issue #426."""
    events = _server_env
    server.on_analyser_pgn({"moves": ["e7e5"], "gen": 1})
    server.on_approfondir_analyse_pgn({"gen": 1})
    approf = dict(next(d for n, d in events if n == "analyse_approfondissement_coup"))

    pgn = build_review_pgn({}, [
        _mv("e7e5", eval_cp=approf["eval_cp"], delta_cp=approf["delta_cp"],
            fen_avant_coup=approf["fen_avant_coup"], lines=approf["lines"],
            quality_text="? 220cp"),
    ], "*", start_fen=_FEN_APRES_E4)
    game = _read(pgn)
    variations = game.variations
    assert len(variations) == 3  # coup joué (e5) + 2 alternatives
    alt_moves = [v.move.uci() for v in variations[1:]]
    assert alt_moves == ["c7c5", "g8f6"]
    # c7c5 (meilleur pour les Noirs, cp Noir le plus élevé) doit avoir
    # l'évaluation la plus BASSE point de vue Blancs.
    scores = [v.eval().white().score() for v in variations[1:]]
    assert scores == [-530, -480]
    assert scores[0] < scores[1]


# ═══════════════════════════════════════════════════════════════════════
# 3. build_review_pgn() : mat dans une variante — Noirs matent ("#-n"),
#    Blancs matent ("#n", non-régression). Jamais couvert par
#    test_issue424_pgn_review_export.py (seulement le mat du coup joué).
# ═══════════════════════════════════════════════════════════════════════

def test_variante_mat_des_noirs_signe_negatif_point_de_vue_blancs():
    lignes = [
        {"move": "c7c5", "cp": None, "mate": 3, "pv": ["c7c5"]},  # mat Noir en 3 (point de vue Noir, mover)
        {"move": "g8f6", "cp": 480, "mate": None, "pv": ["g8f6"]},
    ]
    pgn = build_review_pgn({}, [
        _mv("e2e4", eval_cp=30),
        _mv("e7e5", eval_cp=-999, delta_cp=REVIEW_PASS2_SEUIL_CP + 500,
            fen_avant_coup=_FEN_APRES_E4, lines=lignes, quality_text="?? mat"),
    ], "*")
    game = _read(pgn)
    node_e4 = game.next()
    variations = node_e4.variations
    assert variations[1].eval().white().mate() == -3
    assert "#-3" in variations[1].comment


def test_variante_mat_des_blancs_signe_positif_non_regression():
    fen_depart = chess.STARTING_FEN
    lignes = [
        {"move": "g1f3", "cp": None, "mate": 4, "pv": ["g1f3"]},  # mat Blanc en 4 (mover = Blancs)
        {"move": "b1c3", "cp": 50, "mate": None, "pv": ["b1c3"]},
    ]
    pgn = build_review_pgn({}, [
        _mv("a2a3", eval_cp=-150, delta_cp=REVIEW_PASS2_SEUIL_CP + 50,
            fen_avant_coup=fen_depart, lines=lignes, quality_text="?! 150cp"),
    ], "*")
    game = _read(pgn)
    variations = game.variations
    assert variations[1].eval().white().mate() == 4
    assert "#4" in variations[1].comment

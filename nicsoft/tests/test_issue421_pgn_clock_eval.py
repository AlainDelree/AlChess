"""
nicsoft/tests/test_issue421_pgn_clock_eval.py — AlChess

Issue #421 : PGN d'analyse — horloges, évaluations et en-têtes format
Lichess.

Couvre (entièrement hors ligne/sans moteur réel, mêmes doubles que le
reste de la suite Lichess — voir conftest.py) :

  1. format_lichess_clock_ms() : minutes, heures, décimale sous 10s.
  2. LichessGame._apply_new_moves()/_apply_game_state() mémorisent
     l'horloge du joueur qui vient de jouer (wtime/btime de l'évènement),
     jamais pour une lecture initiale (reprise/reconnexion, `initial=True`)
     ni quand wtime/btime sont absents.
  3. _save_pgn() écrit « [%clk ...] » coup par coup, relu correctement par
     python-chess (node.clock()) — absent (pas de node.clock()) pour un
     coup dont le temps est inconnu.
  4. _history_from_board() expose le même « clk » par coup, aligné avec
     move_stack.
  5. _build_pgn_headers()/_finalize() transmettent au navigateur les
     mêmes en-têtes (Event/Site/Date/TimeControl/WhiteElo/BlackElo) que le
     PGN enregistré sur disque.
  6. engine_analysis.analyser_partie()/_evaluate_move_full() exposent
     eval_cp/eval_mate — toujours du point de vue des Blancs (inversion
     correcte pour un coup joué par les Noirs), None si inévaluable.
"""
import chess
import chess.engine
import chess.pgn
import pytest

from nicsoft.modes.lichess.game import format_lichess_clock_ms
from nicsoft.tests.test_issue331_lichess_opponent_alerts import _AlertBoard, _make_game
from nicsoft.tests.test_issue352_harmonisation_marques_fleches import _FakeAnalyser


# ═══════════════════════════════════════════════════════════════════════
# 1. format_lichess_clock_ms() — fonction pure.
# ═══════════════════════════════════════════════════════════════════════

@pytest.mark.parametrize("ms, attendu", [
    (3_661_000, "1:01:01"),     # heures
    (65_000, "0:01:05"),        # minutes
    (3_000, "0:00:03.0"),       # moins de 10s -> décimale
    (7_700, "0:00:07.7"),       # moins de 10s, décimale non nulle
    (500, "0:00:00.5"),         # moins d'une seconde
    (10_000, "0:00:10"),        # exactement 10s -> jamais de décimale
    (0, "0:00:00.0"),
])
def test_format_lichess_clock_ms(ms, attendu):
    assert format_lichess_clock_ms(ms) == attendu


def test_format_lichess_clock_ms_jamais_negatif():
    assert format_lichess_clock_ms(-500) == "0:00:00.0"


def test_format_lichess_clock_ms_relu_par_python_chess():
    # Forme acceptée par chess.pgn.CLOCK_REGEX, quelle que soit la valeur.
    for ms in (0, 500, 3_000, 7_700, 65_000, 3_661_000):
        node = chess.pgn.Game()
        node.comment = f"[%clk {format_lichess_clock_ms(ms)}]"
        assert node.clock() == pytest.approx(ms / 1000.0, abs=0.05)


# ═══════════════════════════════════════════════════════════════════════
# 2. Mémorisation de l'horloge par coup (_apply_new_moves).
# ═══════════════════════════════════════════════════════════════════════

def _started_humain(monkeypatch, user_color="white", white_extra=None, black_extra=None, with_events=False):
    game, client, events, states, actions = _make_game(monkeypatch, nl_inst=_AlertBoard())
    game._known_user_color = user_color
    white_id = "alain" if user_color == "white" else "opp"
    black_id = "opp" if user_color == "white" else "alain"
    white = {"id": white_id, **(white_extra or {})}
    black = {"id": black_id, **(black_extra or {})}
    game._apply_game_full({
        "white": white, "black": black,
        "state": {"status": "started", "moves": ""},
    })
    if with_events:
        return game, events
    return game


def test_horloge_memorisee_pour_chaque_coup(monkeypatch):
    game = _started_humain(monkeypatch, "white")
    # 1. e4 (Blancs) — wtime/btime de CET évènement reflètent le temps
    # restant juste après ce coup (convention Lichess).
    game._apply_game_state({
        "status": "started", "moves": "e2e4", "wtime": 899_000, "btime": 900_000,
    })
    assert game._move_clocks == ["0:14:59"]
    # 1... e5 (Noirs)
    game._apply_game_state({
        "status": "started", "moves": "e2e4 e7e5", "wtime": 899_000, "btime": 893_500,
    })
    # 893.5s >= 10s -> jamais de décimale, arrondi à la seconde la plus
    # proche (voir format_lichess_clock_ms).
    assert game._move_clocks == ["0:14:59", "0:14:54"]


def test_horloge_inconnue_sans_wtime_btime_nest_jamais_devinee(monkeypatch):
    game = _started_humain(monkeypatch, "white")
    game._apply_game_state({"status": "started", "moves": "e2e4"})  # pas de wtime/btime
    assert game._move_clocks == [None]


def test_horloge_jamais_devinee_a_une_reprise_initiale(monkeypatch):
    """Lecture initiale (_apply_game_full, `initial=True`) — l'historique
    peut contenir plusieurs coups déjà joués, wtime/btime ne reflètent que
    l'instant présent (pas chaque coup) : jamais une horloge devinée."""
    game, client, events, states, actions = _make_game(monkeypatch, nl_inst=_AlertBoard())
    game._known_user_color = "white"
    game._apply_game_full({
        "white": {"id": "alain"}, "black": {"id": "opp"},
        "state": {"status": "started", "moves": "e2e4 e7e5", "wtime": 890_000, "btime": 880_000},
    })
    assert game._move_clocks == [None, None]


def test_horloge_blanche_vs_noire_sur_le_bon_camp(monkeypatch):
    """wtime alimente l'horloge du coup blanc, btime celle du coup noir —
    jamais l'inverse."""
    game = _started_humain(monkeypatch, "white")
    game._apply_game_state({
        "status": "started", "moves": "e2e4", "wtime": 1, "btime": 900_000,
    })
    assert game._move_clocks[0] == "0:00:00.0"
    game._apply_game_state({
        "status": "started", "moves": "e2e4 e7e5", "wtime": 899_000, "btime": 2,
    })
    assert game._move_clocks[1] == "0:00:00.0"


# ═══════════════════════════════════════════════════════════════════════
# 3. _save_pgn() : « [%clk ...] » relu par python-chess.
# ═══════════════════════════════════════════════════════════════════════

def test_save_pgn_ecrit_les_horloges_connues_et_rien_pour_les_inconnues(monkeypatch, _isolate_games_dir):
    game = _started_humain(monkeypatch, "white")
    game._apply_game_state({
        "status": "started", "moves": "e2e4", "wtime": 895_000, "btime": 900_000,
    })
    # Coup noir sans wtime/btime fourni (état incomplet) -> horloge inconnue.
    game._apply_game_state({"status": "started", "moves": "e2e4 e7e5"})
    game._apply_game_state({
        "status": "started", "moves": "e2e4 e7e5 g1f3", "wtime": 890_000, "btime": 900_000,
    })
    game._status, game._winner = "mate", "white"
    game._save_pgn("1-0")

    pgn_path = _isolate_games_dir / "Lichess" / "Amicale"
    files = list(pgn_path.glob("*.pgn"))
    assert len(files) == 1, f"PGN non trouvé sous {pgn_path}"
    with open(files[0], "r", encoding="utf-8") as f:
        parsed = chess.pgn.read_game(f)
    node = parsed
    clocks = []
    for _ in range(3):
        node = node.next()
        clocks.append(node.clock())
    assert clocks[0] == pytest.approx(895.0, abs=0.05)
    assert clocks[1] is None  # coup noir inconnu -> jamais devinée
    assert clocks[2] == pytest.approx(890.0, abs=0.05)


# ═══════════════════════════════════════════════════════════════════════
# 4. _history_from_board() : même « clk » par coup.
# ═══════════════════════════════════════════════════════════════════════

def test_history_from_board_porte_les_memes_horloges(monkeypatch):
    game = _started_humain(monkeypatch, "white")
    game._apply_game_state({
        "status": "started", "moves": "e2e4", "wtime": 895_000, "btime": 900_000,
    })
    game._apply_game_state({"status": "started", "moves": "e2e4 e7e5"})
    _fens, moves = game._history_from_board()
    assert [m["clk"] for m in moves] == ["0:14:55", None]


# ═══════════════════════════════════════════════════════════════════════
# 5. En-têtes PGN transmis au navigateur == en-têtes du PGN enregistré.
# ═══════════════════════════════════════════════════════════════════════

def test_build_pgn_headers_identiques_a_ceux_envoyes_au_navigateur(monkeypatch, _isolate_games_dir):
    game, events = _started_humain(
        monkeypatch, "white",
        white_extra={"rating": 1400}, black_extra={"rating": 1500},
        with_events=True,
    )
    game._apply_game_state({"status": "started", "moves": "e2e4"})
    disk_headers, _game_type = game._build_pgn_headers("1-0")

    game._apply_game_state({"status": "resign", "moves": "e2e4", "winner": "white"})
    game._finalize()

    game_over_payloads = [d for t, d in events if t == "game_over"]
    assert game_over_payloads, "aucun évènement game_over envoyé"
    sent = game_over_payloads[-1]
    assert "pgn_headers" in sent
    for key in ("Event", "Site", "Date", "TimeControl", "WhiteElo", "BlackElo"):
        assert sent["pgn_headers"].get(key) == disk_headers.get(key)


# ═══════════════════════════════════════════════════════════════════════
# 6. engine_analysis : eval_cp/eval_mate, toujours point de vue Blancs.
# ═══════════════════════════════════════════════════════════════════════

def test_analyser_partie_eval_cp_point_de_vue_blancs_pour_les_deux_camps():
    analyser = _FakeAnalyser(
        lines=[{"move": "d2d4", "cp": 10, "mate": None}],
        root_moves_score=chess.engine.PovScore(chess.engine.Cp(30), chess.WHITE),
    )
    resultats = analyser.analyser_partie(["e2e4", "e7e5"])
    assert resultats[0]["eval_cp"] == 30   # coup blanc : pas d'inversion
    assert resultats[1]["eval_cp"] == 30   # coup noir : reconverti point de vue Blancs
    assert resultats[0]["eval_mate"] is None
    assert resultats[1]["eval_mate"] is None


def test_analyser_partie_eval_mate_point_de_vue_blancs_pour_les_deux_camps():
    analyser = _FakeAnalyser(
        lines=[{"move": "d2d4", "cp": 10, "mate": None}],
        root_moves_score=chess.engine.PovScore(chess.engine.Mate(3), chess.WHITE),
    )
    resultats = analyser.analyser_partie(["e2e4", "e7e5"])
    assert resultats[0]["eval_mate"] == 3
    assert resultats[1]["eval_mate"] == 3  # reconverti point de vue Blancs
    assert resultats[0]["eval_cp"] is None
    assert resultats[1]["eval_cp"] is None


def test_analyser_partie_eval_absente_quand_analyse_inactive():
    analyser = _FakeAnalyser(lines=[{"move": "e2e4", "cp": 30, "mate": None}])
    analyser._analyse_active = False
    resultats = analyser.analyser_partie(["e2e4"])
    assert resultats[0]["eval_cp"] is None
    assert resultats[0]["eval_mate"] is None
    assert resultats[0]["qualite"] == "bon"


def test_analyser_partie_eval_absente_pour_coup_non_evaluable():
    analyser = _FakeAnalyser(lines=[{"move": "e2e4", "cp": 30, "mate": None}])
    resultats = analyser.analyser_partie(["zz99"])  # coup UCI invalide
    assert resultats[0]["eval_cp"] is None
    assert resultats[0]["eval_mate"] is None
    assert resultats[0]["qualite"] == "bon"


def test_evaluate_move_api_inchangee_toujours_un_triplet():
    analyser = _FakeAnalyser(lines=[{"move": "g1f3", "cp": 50, "mate": None}])
    board = chess.Board()
    result = analyser.evaluate_move(board, chess.Move.from_uci("g1f3"), depth=12)
    assert len(result) == 3

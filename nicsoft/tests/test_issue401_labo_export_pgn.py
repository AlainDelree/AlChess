"""
nicsoft/tests/test_issue401_labo_export_pgn.py — AlChess

Issue #401, point 3 : export en PGN de la série de coups jouée au
laboratoire. Point de départ retenu : position au début de la séance, ou
après la dernière application d'une position (set_board_from_fen /
sync_from_physical, mêmes actions que « Position virtuelle »/« Source
physique → Virtuel » et l'éditeur du point 1) — jamais rejouée au-delà
d'un « Annuler coup ».

LaboSession est construite via __new__ (sans appeler __init__, qui exige
un moteur UCI réel) : seuls les attributs utilisés par les méthodes
testées sont posés à la main, même procédé que les doubles de test déjà
utilisés pour ce module (voir test_issue295_mode_cleanup.py::_FakeLaboFullSession).
"""
import chess
import chess.pgn
import io

from nicsoft.modes.labo.labo import LaboSession


class _FakeNlInst:
    def __init__(self):
        self.current_fen = ""
        self.game_board = None

    def turn_off_all_leds(self):
        pass

    def set_move_leds(self, uci):
        pass


def _make_session(start_fen=None):
    session = LaboSession.__new__(LaboSession)
    session.nl_inst = _FakeNlInst()
    session.board = chess.Board(start_fen) if start_fen else chess.Board()
    session._fen_history = [session.board.fen()]
    session._start_fen = session.board.fen()
    session._move_history = []
    session.active_turn = "white" if session.board.turn == chess.WHITE else "black"
    session.engine_color = chess.BLACK
    session._auto_on = False
    session._engine_busy = False
    session._placement_in_progress = False
    session._running = False
    return session


def test_nouvelle_session_sans_coup_export_vide():
    session = _make_session()
    assert session._move_history == []
    pgn = session.export_pgn()
    assert "[SetUp" not in pgn
    assert "[FEN" not in pgn


def test_set_board_from_fen_redefinit_le_point_de_depart():
    session = _make_session()
    session._move_history = ["e2e4"]  # un coup joué avant le changement de position
    finale_fen = "4k3/8/8/3q4/8/8/3Q4/4K3 w - - 0 1"
    session.set_board_from_fen(finale_fen)
    assert session._start_fen == finale_fen
    assert session._move_history == []


def test_coup_joue_puis_annule_n_apparait_pas_dans_l_export():
    session = _make_session()
    move = chess.Move.from_uci("e2e4")
    session.board.push(move)
    session._fen_history.append(session.board.fen())
    session._move_history.append("e2e4")

    session.do_undo()

    assert session._move_history == []
    assert session._start_fen == chess.STARTING_FEN
    pgn = session.export_pgn()
    assert "e4" not in pgn.split("\n\n")[-1]  # section des coups, vide


def test_export_pgn_depuis_position_initiale_sans_setup():
    session = _make_session()
    session.board.push(chess.Move.from_uci("e2e4"))
    session._move_history.append("e2e4")
    session.board.push(chess.Move.from_uci("e7e5"))
    session._move_history.append("e7e5")

    pgn = session.export_pgn(title="Ma partie", result="1-0")
    assert "[SetUp" not in pgn
    assert "[FEN" not in pgn
    assert '[Event "Ma partie"]' in pgn
    assert '[Result "1-0"]' in pgn
    assert "1. e4 e5" in pgn


def test_export_pgn_depuis_finale_a_setup_fen_et_numerotation():
    start_fen = "4k3/8/8/3q4/8/8/3Q4/4K3 b - - 0 7"
    session = _make_session(start_fen)
    session.board.push(chess.Move.from_uci("e8d8"))
    session._move_history.append("e8d8")

    pgn = session.export_pgn(title="Dame contre Dame", result="*")
    assert '[SetUp "1"]' in pgn
    assert f'[FEN "{start_fen}"]' in pgn
    assert "7... Kd8" in pgn


def test_export_pgn_est_rejouable_par_python_chess():
    start_fen = "4k3/8/8/8/8/8/8/3RK3 w - - 0 1"
    session = _make_session(start_fen)
    session.board.push(chess.Move.from_uci("d1d8"))
    session._move_history.append("d1d8")

    pgn = session.export_pgn()
    game = chess.pgn.read_game(io.StringIO(pgn))
    board = game.board()
    assert board.fen() == start_fen
    moves = list(game.mainline_moves())
    assert [m.uci() for m in moves] == ["d1d8"]


def test_can_export_dans_send_position_reflete_move_history():
    session = _make_session()
    events = []
    import nicsoft.modes.labo.labo as labo_mod

    class _Capture:
        def send_event(self, event_type, data):
            events.append((event_type, data))

        def emit(self, event_type, data):
            pass

    import nicsoft.core.ihm_port as ihm_port
    old_backend = ihm_port._backend
    ihm_port.register_backend(_Capture())
    try:
        session._send_position()
        assert events[-1][1]["can_export"] is False
        session.board.push(chess.Move.from_uci("e2e4"))
        session._move_history.append("e2e4")
        session._send_position()
        assert events[-1][1]["can_export"] is True
    finally:
        ihm_port._backend = old_backend

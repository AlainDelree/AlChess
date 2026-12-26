"""
nicsoft/tests/test_issue523_retrans_castling.py — AlChess

Issue #523, Partie A, point 1 : une lecture de la position physique
(read_physical_board_position / _compute_castling_rights,
nicsoft/modes/retranscription/retranscription.py) ne posait plus aucun
droit de roque ("-" systématique), rendant tout roque définitivement
impossible après la moindre lecture. L'échiquier physique ne peut pas dire
si le roi/la tour a déjà bougé : chaque roque (K/Q/k/q) est donc autorisé
séparément dès que le roi ET la tour concernée sont présentes, de la bonne
couleur, sur leur case de départ.

Aucun matériel requis : read_physical_board_position() est testée via un
faux hid_backend/create_board (même procédé que test_issue404_retrans_
physical_read.py) pour les tests bout-en-bout ci-dessous ; _compute_
castling_rights() est aussi testée directement (pure fonction de la
chaîne de placement FEN).
"""
from unittest.mock import patch

import chess
import chess.pgn
import pytest

from nicsoft.niclink import hid_backend
import nicsoft.modes.retranscription.retranscription as retr

INITIAL_PLACEMENT = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"


class _SyncThread:
    """Même procédé que test_issue521_retrans_copy_pgn_physical_read.py :
    rend le thread d'arrière-plan de la lecture physique synchrone et
    déterministe pour le test (pas de vrai matériel, pas de délai)."""

    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self._target = target
        self._args = args
        self._kwargs = kwargs or {}

    def start(self):
        self._target(*self._args, **self._kwargs)


@pytest.fixture(autouse=True)
def _thread_synchrone(monkeypatch):
    monkeypatch.setattr(retr.threading, "Thread", _SyncThread)


# ── _compute_castling_rights : les quatre roques séparément ────────────────

def test_position_initiale_autorise_les_quatre_roques():
    assert retr._compute_castling_rights(INITIAL_PLACEMENT) == "KQkq"


def test_roi_blanc_absent_interdit_les_deux_roques_blancs():
    # Roi blanc déplacé en d1 (hors case de départ) : plus de roque blanc,
    # les roques noirs restent.
    board = chess.Board(INITIAL_PLACEMENT + " w KQkq - 0 1")
    board.remove_piece_at(chess.E1)
    board.set_piece_at(chess.D1, chess.Piece(chess.KING, chess.WHITE))
    rights = retr._compute_castling_rights(board.board_fen())
    assert rights == "kq"


def test_tour_blanche_h1_absente_interdit_seulement_le_petit_roque_blanc():
    board = chess.Board(INITIAL_PLACEMENT + " w KQkq - 0 1")
    board.remove_piece_at(chess.H1)
    rights = retr._compute_castling_rights(board.board_fen())
    assert rights == "Qkq"


def test_tour_blanche_a1_absente_interdit_seulement_le_grand_roque_blanc():
    board = chess.Board(INITIAL_PLACEMENT + " w KQkq - 0 1")
    board.remove_piece_at(chess.A1)
    rights = retr._compute_castling_rights(board.board_fen())
    assert rights == "Kkq"


def test_roi_noir_absent_interdit_les_deux_roques_noirs():
    board = chess.Board(INITIAL_PLACEMENT + " w KQkq - 0 1")
    board.remove_piece_at(chess.E8)
    board.set_piece_at(chess.D8, chess.Piece(chess.KING, chess.BLACK))
    rights = retr._compute_castling_rights(board.board_fen())
    assert rights == "KQ"


def test_tour_noire_h8_absente_interdit_seulement_le_petit_roque_noir():
    board = chess.Board(INITIAL_PLACEMENT + " w KQkq - 0 1")
    board.remove_piece_at(chess.H8)
    rights = retr._compute_castling_rights(board.board_fen())
    assert rights == "KQq"


def test_tour_noire_a8_absente_interdit_seulement_le_grand_roque_noir():
    board = chess.Board(INITIAL_PLACEMENT + " w KQkq - 0 1")
    board.remove_piece_at(chess.A8)
    rights = retr._compute_castling_rights(board.board_fen())
    assert rights == "KQk"


def test_tour_adverse_sur_la_case_de_la_tour_interdit_ce_roque():
    """Une tour NOIRE posée sur h1 (case de la tour blanche) ne doit jamais
    être prise pour la tour blanche : le petit roque blanc reste interdit."""
    board = chess.Board(INITIAL_PLACEMENT + " w KQkq - 0 1")
    board.remove_piece_at(chess.H1)
    board.set_piece_at(chess.H1, chess.Piece(chess.ROOK, chess.BLACK))
    rights = retr._compute_castling_rights(board.board_fen())
    assert rights == "Qkq"


def test_aucun_roque_possible_retourne_tiret():
    rights = retr._compute_castling_rights("8/8/8/4k3/8/8/4K3/8")
    assert rights == "-"


# ── read_physical_board_position : bout-en-bout avec un faux échiquier ─────

class _FakePhysicalBoard:
    def __init__(self, fen):
        self.current_fen = fen

    def disconnect(self):
        pass


def _lire(monkeypatch, placement, turn="w"):
    monkeypatch.delenv("ALCHESS_SKIP_BOARD", raising=False)
    monkeypatch.setattr(hid_backend, "check_physically_present", lambda: True)
    board = _FakePhysicalBoard(placement)
    with patch("nicsoft.modes.retranscription.retranscription.create_board", return_value=board):
        return retr.read_physical_board_position(turn)


def test_lecture_position_initiale_autorise_les_quatre_roques(monkeypatch):
    result = _lire(monkeypatch, INITIAL_PLACEMENT)
    assert result == {"ok": True, "fen": f"{INITIAL_PLACEMENT} w KQkq - 0 1"}


def test_lecture_sans_tours_interdit_tout_roque(monkeypatch):
    placement = "4k3/8/8/8/8/8/8/4K3"
    result = _lire(monkeypatch, placement, turn="b")
    assert result == {"ok": True, "fen": f"{placement} b - - 0 1"}


# ── Un roque réellement joué après une lecture, présent dans le PGN ─────────

def test_roque_joue_apres_lecture_physique_est_legal_et_dans_le_pgn(tmp_path, monkeypatch):
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")
    # Rois/tours sur leur case de départ, cases intermédiaires vides (jamais
    # la position initiale complète : f1/g1 y sont occupés par le fou/
    # cavalier, ce qui rendrait e1g1 illégal pour une tout autre raison que
    # les droits de roque).
    placement = "r3k2r/8/8/8/8/8/8/R3K2R"
    monkeypatch.setattr(
        retr, "read_physical_board_position",
        lambda turn="w": {"ok": True, "fen": f"{placement} {turn} KQkq - 0 1"},
    )

    events = []

    def fake_send_event(name, data):
        events.append((name, data))

    vb_holder = {}

    def fake_set_virtual_board(vb):
        vb_holder["vb"] = vb

    class FakeWebServer:
        _app_state = "retranscription"

    # Itération 1 : déclenche la lecture physique (appliquée via le thread
    # synchrone ci-dessus, donc déjà dans physical_read_queue en fin
    # d'itération). Itération 2 : le résultat est consommé en tête de
    # boucle -> start_fen/board remplacés, droits de roque KQkq posés.
    # Itération 3 : le petit roque blanc (e1g1) est injecté dans la file des
    # coups virtuels AU MOMENT de la demande d'action (donc avant que cette
    # même itération ne lise cette file) — légal seulement si KQkq a bien
    # été posé par la lecture. Itération 4 : fin de partie.
    actions = [
        {"type": "retranscription_read_physical", "turn": "w"},
        None,
        None,
        {"type": "retranscription_end", "result": "*"},
    ]
    call_count = {"n": 0}

    def fake_get_action(timeout=0.2):
        i = call_count["n"]
        call_count["n"] += 1
        if i == 2:
            vb_holder["vb"]._move_queue.put("e1g1")
        return actions[i] if i < len(actions) else None

    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        fake_send_event, fake_get_action, fake_set_virtual_board, FakeWebServer(),
    )

    moves = [d for (n, d) in events if n == "retranscription_move"]
    assert [d["san"] for d in moves] == ["O-O"]

    saved = [d for (n, d) in events if n == "retranscription_saved"][0]
    game = chess.pgn.read_game(__import__("io").StringIO(saved["pgn"]))
    assert game.next().san() == "O-O"

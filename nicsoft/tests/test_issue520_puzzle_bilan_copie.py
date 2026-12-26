"""
nicsoft/tests/test_issue520_puzzle_bilan_copie.py — AlChess

Issue #520, partie B : détails d'un problème Lichess RATÉ (thèmes, camp,
position au moment du coup raté, coup joué, suite de la solution)
mémorisés par le serveur au moment où CE problème se termine
(`PuzzleGame._evaluate_user_move`/`_finish`, puzzle_game.py) — pour le
bilan copiable de fin de séance (`_PuzzleSessionTracker.record()`,
game_manager_modes/lichess.py) uniquement, jamais pendant que ce problème
(ou un autre) est en cours.

Même esprit/mêmes doubles que test_issue354_lichess_puzzles_l3.py
(échiquier physique) et test_issue364_lichess_puzzle_virtuel.py (mode
virtuel) : aucun réseau ni moteur réel. PUZZLE_HISTORY_FILE déjà redirigé
par la fixture autouse de conftest.py (voir son en-tête) — rien à isoler
ici.
"""
import queue
import threading
import time

import chess
import pytest

import nicsoft.modes.lichess.puzzle_game as puzzle_game_mod
from nicsoft.modes.lichess.puzzle_game import PuzzleGame, VirtualPuzzleGame


def _make_recorder(monkeypatch):
    events = []
    actions = queue.Queue()

    def fake_send_event(event_type, data):
        events.append((event_type, data))

    def fake_get_action(timeout=0.0):
        try:
            return actions.get(timeout=timeout)
        except queue.Empty:
            return None

    monkeypatch.setattr(puzzle_game_mod, "send_event", fake_send_event)
    monkeypatch.setattr(puzzle_game_mod, "get_action", fake_get_action)
    return events, actions


def _events_of(events, etype):
    return [d for t, d in events if t == etype]


def _puzzle(solution, fen=None, puzzle_id="pzl1", rating=1500, themes=None):
    fen = fen or chess.Board().fen()
    return {
        "puzzle_id": puzzle_id, "rating": rating, "themes": themes or ["fork"],
        "solution": list(solution), "fen": fen, "setup_fen": fen,
        "opponent_first_move": None, "game_id": "g1", "rated": True, "players": [],
    }


class FakeBoard:
    """Double minimal du plateau physique — même contrat que
    test_issue354_lichess_puzzles_l3.py::FakeBoard."""

    def __init__(self, initial_fen):
        self.current_fen = initial_fen + " w - - 0 1"

    def get_fen(self):
        return self.current_fen

    def set_led(self, square, status):
        pass

    def turn_off_all_leds(self):
        pass

    def signal_lights(self, sig):
        pass

    def beep(self):
        pass

    def connect(self):
        pass

    def disconnect(self):
        pass


def _wait_until(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


# ═══════════════════════════════════════════════════════════════════════
# Coup raté au tout premier coup du problème
# ═══════════════════════════════════════════════════════════════════════

def test_echec_au_premier_coup_memorise_fen_et_toute_la_suite(monkeypatch):
    _make_recorder(monkeypatch)
    monkeypatch.setattr(puzzle_game_mod, "submit_puzzle_result", lambda *a, **k: {"status": "ok"})
    puzzle = _puzzle(["d2d4", "d7d5", "g1f3"])
    game = VirtualPuzzleGame(None, "lip_x", puzzle)

    game._handle_virtual_move({"from": "e2", "to": "e3"})  # légal, pas la solution

    assert game.outcome == "failed"
    assert game._fail_point_fen == chess.Board().fen()
    assert game._fail_move_san == "e3"
    # Suite complète de la solution depuis cette position (jamais le coup
    # raté lui-même) — alternance solveur/adversaire inchangée.
    assert game._fail_remaining_sans == ["d4", "d5", "Nf3"]


# ═══════════════════════════════════════════════════════════════════════
# Coup raté plus loin dans le problème (après des coups corrects)
# ═══════════════════════════════════════════════════════════════════════

def test_echec_plus_loin_memorise_la_position_a_cet_instant(monkeypatch):
    _make_recorder(monkeypatch)
    monkeypatch.setattr(puzzle_game_mod, "submit_puzzle_result", lambda *a, **k: {"status": "ok"})
    puzzle = _puzzle(["d2d4", "d7d5", "g1f3", "b8c6", "e2e4"])
    game = VirtualPuzzleGame(None, "lip_x", puzzle)

    # d2d4 (solveur) puis réplique forcée d7d5 (automatique) ; g1f3
    # (solveur) puis réplique forcée b8c6 — 4 demi-coups corrects déjà
    # joués avant le coup raté.
    game._handle_virtual_move({"from": "d2", "to": "d4"})
    assert game.outcome is None
    game._handle_virtual_move({"from": "g1", "to": "f3"})
    assert game.outcome is None

    board_avant = chess.Board()
    for uci in ("d2d4", "d7d5", "g1f3", "b8c6"):
        board_avant.push_uci(uci)

    game._handle_virtual_move({"from": "e2", "to": "e3"})  # légal, pas e2e4

    assert game.outcome == "failed"
    assert game._fail_point_fen == board_avant.fen()
    assert game._fail_move_san == "e3"
    assert game._fail_remaining_sans == ["e4"]


# ═══════════════════════════════════════════════════════════════════════
# Promotion comme coup raté
# ═══════════════════════════════════════════════════════════════════════

def test_promotion_comme_coup_rate_san_avec_signe_egal(monkeypatch):
    _make_recorder(monkeypatch)
    monkeypatch.setattr(puzzle_game_mod, "submit_puzzle_result", lambda *a, **k: {"status": "ok"})
    fen = "8/P7/8/8/8/8/k6K/8 w - - 0 1"
    puzzle = _puzzle(["a7a8q"], fen=fen)
    game = VirtualPuzzleGame(None, "lip_x", puzzle)

    # Légale (une promotion existe bien en a8), mais pas la solution
    # (Dame attendue, pas Tour) : san_ep doit rendre "a8=R+" (échec au roi
    # noir en h2), jamais lever.
    game._handle_virtual_move({"from": "a7", "to": "a8", "promotion": "r"})

    assert game.outcome == "failed"
    assert game._fail_move_san == "a8=R+"
    # Suite de la solution depuis cette même position (pas le coup raté
    # lui-même) : ici le seul coup de la solution, la vraie promotion.
    assert game._fail_remaining_sans == ["a8=Q+"]


# ═══════════════════════════════════════════════════════════════════════
# Aucune info nouvelle révélée pendant qu'un problème est en cours
# ═══════════════════════════════════════════════════════════════════════

def test_result_payload_ne_revele_jamais_les_nouveaux_champs(monkeypatch):
    """`_result_payload()` alimente "lichess_puzzle_result", envoyé dès la
    fin du problème — AVANT que l'utilisateur n'ait cliqué "Problème
    suivant"/"Voir le bilan" (le problème est donc encore "en cours" du
    point de vue de la séance, `session.record()` n'a pas encore tourné).
    Les champs ajoutés par cette issue (fen/move_san/solution_sans/color)
    ne doivent JAMAIS y figurer."""
    _make_recorder(monkeypatch)
    monkeypatch.setattr(puzzle_game_mod, "submit_puzzle_result", lambda *a, **k: {"status": "ok"})
    puzzle = _puzzle(["e2e4"])
    game = VirtualPuzzleGame(None, "lip_x", puzzle)
    game._handle_virtual_move({"from": "d2", "to": "d4"})  # faux dès le premier coup

    assert game.outcome == "failed"
    payload = game._result_payload()
    for champ_interdit in ("fen", "move_san", "solution_sans", "color"):
        assert champ_interdit not in payload, (champ_interdit, payload)
    # Les champs déjà révélés depuis #390 (rating/thèmes du PROBLÈME, une
    # fois résolu) restent inchangés par cette issue.
    assert payload["themes"] == ["fork"]
    assert payload["rating"] == 1500


# ═══════════════════════════════════════════════════════════════════════
# Échiquier physique et mode virtuel : mêmes détails mémorisés
# ═══════════════════════════════════════════════════════════════════════

def test_physique_et_virtuel_memorisent_les_memes_details(monkeypatch):
    """Issue #520, partie B, point 7 : le bilan doit être identique avec
    l'échiquier physique (PuzzleGame._tick_physical) et en mode virtuel
    (VirtualPuzzleGame._handle_virtual_move) — deux boucles différentes,
    mêmes détails mémorisés pour un coup raté identique."""
    puzzle = _puzzle(["d2d4", "d7d5", "g1f3"])

    _make_recorder(monkeypatch)
    monkeypatch.setattr(puzzle_game_mod, "submit_puzzle_result", lambda *a, **k: {"status": "ok"})
    virtual = VirtualPuzzleGame(None, "lip_x", puzzle)
    virtual._handle_virtual_move({"from": "e2", "to": "e3"})
    assert virtual.outcome == "failed"

    start = chess.Board()
    board = FakeBoard(start.board_fen())
    _, actions_phys = _make_recorder(monkeypatch)
    monkeypatch.setattr(puzzle_game_mod, "submit_puzzle_result", lambda *a, **k: {"status": "ok"})
    physical = PuzzleGame(board, "lip_x", puzzle)

    wrong = start.copy()
    wrong.push_uci("e2e3")

    def _drive():
        assert _wait_until(lambda: not physical.back_menu_requested and physical.outcome is None)
        board.current_fen = wrong.board_fen() + " w - - 0 1"
        assert _wait_until(lambda: physical.outcome == "failed")
        actions_phys.put({"type": "back_menu"})

    driver = threading.Thread(target=_drive, daemon=True)
    driver.start()
    outcome = physical.run()
    driver.join(timeout=1.0)

    assert outcome == "back_menu"
    assert physical.outcome == "failed"
    assert physical._fail_point_fen == virtual._fail_point_fen
    assert physical._fail_move_san == virtual._fail_move_san
    assert physical._fail_remaining_sans == virtual._fail_remaining_sans

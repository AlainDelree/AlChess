"""
nicsoft/tests/test_issue401_retranscription_start_fen.py — AlChess

Issue #401, point 2 : la retranscription doit pouvoir démarrer d'une
position autre que la position initiale, avec en-têtes SetUp/FEN corrects
dans le PGN produit, et une numérotation des coups cohérente avec le trait
et le numéro de coup du FEN de départ. Les retranscriptions depuis la
position initiale doivent rester identiques à avant (pas de SetUp/FEN).
"""
import chess
import chess.pgn
import io

from nicsoft.modes.retranscription.retranscription import (
    _build_pgn, export_partie, export_exercice, save_session, load_session,
    delete_session,
)


def test_build_pgn_sans_start_fen_inchange_pas_de_setup():
    pgn = _build_pgn(["e2e4", "e7e5"], {"Event": "Test", "Result": "*"})
    assert "[SetUp" not in pgn
    assert "[FEN" not in pgn
    assert "1. e4 e5" in pgn


def test_build_pgn_avec_start_fen_initiale_pas_de_setup():
    pgn = _build_pgn(["e2e4"], {"Event": "Test"}, start_fen=chess.STARTING_FEN)
    assert "[SetUp" not in pgn
    assert "[FEN" not in pgn


def test_build_pgn_avec_start_fen_finale_setup_et_numerotation():
    start_fen = "4k3/8/8/3q4/8/8/3Q4/4K3 b - - 0 7"
    pgn = _build_pgn(["e8d8", "e1f2"], {"Event": "Finale"}, start_fen=start_fen)
    assert '[SetUp "1"]' in pgn
    assert f'[FEN "{start_fen}"]' in pgn
    assert "7... Kd8 8. Kf2" in pgn


def test_build_pgn_rejouable_par_python_chess():
    start_fen = "4k3/8/8/3q4/8/8/3Q4/4K3 w - - 0 1"
    pgn = _build_pgn(["d2d5"], {"Event": "Finale"}, start_fen=start_fen)
    game = chess.pgn.read_game(io.StringIO(pgn))
    board = game.board()
    assert board.fen() == start_fen
    moves = list(game.mainline_moves())
    assert [m.uci() for m in moves] == ["d2d5"]


def test_export_partie_avec_start_fen(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path)
    start_fen = "4k3/8/8/8/8/8/8/3RK3 w - - 0 1"
    path = export_partie(["d1d7"], "Alain", "Test", "2026-12-06", "", "*", start_fen)
    content = open(path, encoding="utf-8").read()
    assert f'[FEN "{start_fen}"]' in content
    assert '[SetUp "1"]' in content


def test_export_exercice_sans_start_fen_identique_a_avant(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "LIGNES_DIR", tmp_path)
    path = export_exercice(["e2e4"], "MaLigne", "white", [])
    content = open(path, encoding="utf-8").read()
    assert "[SetUp" not in content
    assert "[FEN" not in content


def test_save_and_load_session_roundtrip_start_fen(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    start_fen = "4k3/8/8/3q4/8/8/3Q4/4K3 w - - 0 1"
    save_session(["d2d5"], {"mode": "partie", "white": "A", "black": "B",
                            "date": "", "event": "", "result": "*",
                            "nom": "", "camp_suggere": "white",
                            "start_fen": start_fen})
    loaded = load_session()
    assert loaded["start_fen"] == start_fen
    assert loaded["moves"] == ["d2d5"]
    delete_session()
    assert load_session() is None


def test_run_retranscription_starts_from_start_fen_and_exports_setup(tmp_path, monkeypatch):
    """Exerce run_retranscription() de bout en bout (sans socket réel, comme
    test_retranscription_resume_event.py) : vérifie que l'événement initial
    porte le FEN de départ demandé et que l'export final contient SetUp/FEN."""
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    start_fen = "4k3/8/8/3q4/8/8/3Q4/4K3 w - - 0 1"
    events = []

    def fake_send_event(name, data):
        events.append((name, data))

    actions = iter([
        {"type": "retranscription_end", "result": "1-0"},
    ])

    def fake_get_action(timeout=0.2):
        return next(actions, None)

    class FakeWebServer:
        _app_state = "retranscription"

    retr.run_retranscription(
        {"mode": "partie", "white": "Alain", "black": "Jessica",
         "date": "", "event": "", "result": "*", "start_fen": start_fen},
        fake_send_event, fake_get_action, lambda vb: None, FakeWebServer(),
    )

    init_events = [d for (n, d) in events if n == "retranscription_init"]
    assert init_events, "retranscription_init jamais envoyé"
    assert init_events[0]["fen"] == start_fen

    saved_events = [d for (n, d) in events if n == "retranscription_saved"]
    assert saved_events, "retranscription_saved jamais envoyé"
    content = open(saved_events[0]["path"], encoding="utf-8").read()
    assert f'[FEN "{start_fen}"]' in content
    assert '[SetUp "1"]' in content

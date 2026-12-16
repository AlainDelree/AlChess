"""
nicsoft/tests/test_issue424_retranscription_clocks.py — AlChess

Issue #424, point 2 : provision pour qu'une partie de retranscription
puisse porter une table de temps par coup ("clocks"), écrite en
"[%clk ...]" quand elle existe — aucune saisie ne l'alimente encore (pas de
champ horloge à l'écran de retranscription, laissé à une autre issue) :
`_build_pgn()`/`export_partie()` doivent rester inchangés en son absence
(régression #401/#406) et écrire l'horloge connue sans jamais en deviner
une pour un coup qui n'en a pas.
"""
import io

import chess.pgn

from nicsoft.modes.retranscription.retranscription import _build_pgn, export_partie


def _read(pgn_text):
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    assert game is not None
    return game


def test_sans_table_de_temps_aucune_horloge_comportement_inchange():
    pgn = _build_pgn(["e2e4", "e7e5"], {"White": "Alain", "Black": "Jessica"})
    game = _read(pgn)
    node = game.next()
    assert node.clock() is None
    node = node.next()
    assert node.clock() is None
    assert "[%clk" not in pgn


def test_table_de_temps_fournie_ecrite_coup_par_coup():
    pgn = _build_pgn(
        ["e2e4", "e7e5", "g1f3"],
        {"White": "Alain", "Black": "Jessica"},
        clocks=["1:30:00", None, "1:28:12"],
    )
    game = _read(pgn)
    node = game.next()
    assert node.clock() == 5400.0
    node = node.next()
    assert node.clock() is None  # coup sans horloge connue -> jamais devinée
    node = node.next()
    assert node.clock() == 5292.0


def test_table_de_temps_plus_courte_que_les_coups_aucune_erreur():
    pgn = _build_pgn(
        ["e2e4", "e7e5"], {"White": "A", "Black": "B"}, clocks=["1:30:00"],
    )
    game = _read(pgn)
    node = game.next()
    assert node.clock() == 5400.0
    node = node.next()
    assert node.clock() is None


def test_export_partie_sans_clocks_toujours_sans_horloge(_isolate_games_dir):
    filepath = export_partie(["e2e4"], "Alain", "Jessica", "2026.12.16", "Club", "*")
    pgn_text = __import__("pathlib").Path(filepath).read_text(encoding="utf-8")
    assert "[%clk" not in pgn_text


def test_export_partie_avec_clocks_les_ecrit_sur_disque(_isolate_games_dir):
    filepath = export_partie(
        ["e2e4"], "Alain", "Jessica", "2026.12.16", "Club", "*",
        clocks=["1:30:00"],
    )
    pgn_text = __import__("pathlib").Path(filepath).read_text(encoding="utf-8")
    game = _read(pgn_text)
    assert game.next().clock() == 5400.0

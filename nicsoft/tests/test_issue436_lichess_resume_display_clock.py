"""
nicsoft/tests/test_issue436_lichess_resume_display_clock.py — AlChess

Issue #436 : trois défauts constatés par Alain lors de la reprise (sans
avertissement préalable) d'une ancienne partie Lichess IA niveau 1, sans
pendule, commencée depuis une position personnalisée :

1. Avertissement de reprise manquant — couvert côté détection par les
   nouveaux tests de test_issue323_lichess_resume.py (une partie sans
   pendule/correspondance n'est plus invisible au garde-fou "une seule
   partie à la fois" ni à la liste des parties en cours). Ce fichier-ci
   couvre les points 2 et 3.
2. Position/historique faux à la reprise : self.board repartait TOUJOURS
   de chess.Board() standard (LichessGame._apply_game_full), ignorant
   gameFull["initialFen"] — cause établie ici.
3. Horloge d'une partie sans pendule : Lichess envoie la sentinelle
   Integer.MAX_VALUE (2147483647 ms) pour wtime/btime, affichée avant
   cette issue comme un vrai temps restant ("35791:24").

Entièrement sans réseau (FakeTransport/FakeBoard, voir test_issue309) —
aucun appel ni jeton Lichess réel.
"""
import chess

import nicsoft.modes.lichess.game as game_mod
from nicsoft.modes.lichess.game import LICHESS_UNLIMITED_CLOCK_MS, is_unlimited_clock_ms
from nicsoft.tests.test_issue309_lichess_l2a import _make_game, _make_recorder, _events_of

# Position à peine après deux coups, pas la position de départ standard —
# correspond à la "fin de partie avec quelques pièces" du rapport d'Alain
# (simplifiée ici à un matériel réduit, suffisant pour vérifier la
# reconstruction, pas pour rejouer une vraie partie).
_CUSTOM_START_FEN = "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"


# ═══════════════════════════════════════════════════════════════════════
# Point 2 : position de départ personnalisée jamais ignorée
# ═══════════════════════════════════════════════════════════════════════

def test_apply_game_full_reconstruit_depuis_initial_fen_personnalise(monkeypatch):
    """Cause établie : avant cette issue, self.board = chess.Board() dans
    _apply_game_full ignorait inconditionnellement gameFull["initialFen"]
    — l'échiquier affiché restait à la position de départ standard, et
    l'historique restait vide (ou pire, une exception silencieuse) dès
    qu'un coup réel ne correspondait plus à cette position supposée."""
    _make_recorder(monkeypatch)
    game, _, _ = _make_game()
    game._handle_stream_event({
        "type": "gameFull",
        "initialFen": _CUSTOM_START_FEN,
        "white": {"id": "alain"}, "black": {"aiLevel": 1},
        "state": {"status": "started", "moves": "e2e4"},
    })
    # Position attendue : pion e2-e4 joué depuis la position personnalisée
    # (jamais depuis la position de départ standard, qui n'a pas ce pion
    # en e2 dans cette configuration réduite — un coup e2e4 y serait
    # d'ailleurs un doublé normal, donc ce test vérifie surtout le FEN
    # résultant plutôt que la seule absence d'exception).
    assert game.board.board_fen() == "4k3/8/8/8/4P3/8/8/4K3"
    assert game._moves_applied == 1
    assert game._initial_board_fen == chess.Board(_CUSTOM_START_FEN).fen()


def test_apply_game_full_sans_initial_fen_reste_standard(monkeypatch):
    """Garde de non-régression : une partie normale (initialFen absent, ou
    "startpos") continue de partir de la position standard, comme avant
    cette issue."""
    _make_recorder(monkeypatch)
    game, _, _ = _make_game()
    game._handle_stream_event({
        "type": "gameFull",
        "white": {"id": "alain"}, "black": {"aiLevel": 1},
        "state": {"status": "started", "moves": "e2e4"},
    })
    assert game.board.board_fen() != chess.STARTING_BOARD_FEN
    assert game._initial_board_fen is None

    _make_recorder(monkeypatch)
    game2, _, _ = _make_game()
    game2._handle_stream_event({
        "type": "gameFull", "initialFen": "startpos",
        "white": {"id": "alain"}, "black": {"aiLevel": 1},
        "state": {"status": "started", "moves": ""},
    })
    assert game2._initial_board_fen is None


def test_history_from_board_rejoue_depuis_la_position_personnalisee(monkeypatch):
    """_history_from_board() (envoyée dans lichess_init.history_fen/
    history_moves, et servant de start_fen au PGN téléchargé côté
    navigateur, voir telechargerPgn()/app.js) doit rejouer depuis la même
    position que self.board — jamais chess.Board() standard par défaut
    (l'autre endroit où le bug se manifestait : un historique vide/faux
    même une fois self.board corrigé)."""
    _make_recorder(monkeypatch)
    game, _, _ = _make_game()
    game._handle_stream_event({
        "type": "gameFull",
        "initialFen": _CUSTOM_START_FEN,
        "white": {"id": "alain"}, "black": {"aiLevel": 1},
        "state": {"status": "started", "moves": "e2e4"},
    })
    fens, moves = game._history_from_board()
    assert fens[0] == chess.Board(_CUSTOM_START_FEN).fen()
    assert len(moves) == 1
    assert moves[0]["uci"] == "e2e4"
    assert moves[0]["san"] == "e4"


# ═══════════════════════════════════════════════════════════════════════
# Point 3 : horloge d'une partie sans pendule
# ═══════════════════════════════════════════════════════════════════════

def test_is_unlimited_clock_ms_detecte_la_sentinelle_lichess():
    assert is_unlimited_clock_ms(LICHESS_UNLIMITED_CLOCK_MS) is True
    assert is_unlimited_clock_ms(LICHESS_UNLIMITED_CLOCK_MS - 1) is False
    assert is_unlimited_clock_ms(900_000) is False
    assert is_unlimited_clock_ms(None) is False


def test_lichess_clock_signale_unlimited_pour_une_partie_sans_pendule(monkeypatch):
    events, _, _ = _make_recorder(monkeypatch)
    game, _, _ = _make_game(
        initial_wtime_ms=LICHESS_UNLIMITED_CLOCK_MS, initial_btime_ms=LICHESS_UNLIMITED_CLOCK_MS,
        clock_known=True,
    )
    game._maybe_push_clock(force=True)
    clocks = _events_of(events, "lichess_clock")
    assert clocks and clocks[-1]["unlimited"] is True
    assert clocks[-1]["known"] is True


def test_lichess_clock_ne_signale_pas_unlimited_pour_une_partie_normale(monkeypatch):
    events, _, _ = _make_recorder(monkeypatch)
    game, _, _ = _make_game(
        initial_wtime_ms=600_000, initial_btime_ms=600_000, clock_known=True,
    )
    game._maybe_push_clock(force=True)
    clocks = _events_of(events, "lichess_clock")
    assert clocks and clocks[-1]["unlimited"] is False


def test_move_clocks_jamais_une_valeur_absurde_pour_un_coup_sans_pendule(monkeypatch):
    """_apply_new_moves ne doit jamais écrire un "[%clk ...]" calculé sur
    la sentinelle "illimité" (ex. "596523:14:07") — None (horloge
    inconnue pour ce coup, comme la convention existante) à la place."""
    _make_recorder(monkeypatch)
    game, _, _ = _make_game()
    game._handle_stream_event({
        "type": "gameFull",
        "white": {"id": "alain"}, "black": {"aiLevel": 1},
        "state": {"status": "started", "moves": ""},
    })
    game._handle_stream_event({
        "type": "gameState", "status": "started", "moves": "e2e4",
        "wtime": LICHESS_UNLIMITED_CLOCK_MS, "btime": LICHESS_UNLIMITED_CLOCK_MS,
    })
    assert game._move_clocks[-1] is None

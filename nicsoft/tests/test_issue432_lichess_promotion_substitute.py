"""
nicsoft/tests/test_issue432_lichess_promotion_substitute.py — AlChess

Issue #432 : dans le jeu d'Alain, il n'y a qu'une seule dame de réserve et
aucune tour/fou/cavalier supplémentaire — une 3e dame (ou une 2e tour, ...)
est donc représentée physiquement par une autre pièce (ex. une tour
retournée, ou un pion). Avant cette issue, AlChess comparait la lecture
physique à la position attendue type de pièce compris : une telle "pièce
de remplacement" faisait que la position ne correspondait jamais, bloquant
indéfiniment l'attente de réplication/le recalage.

Ce fichier vérifie :
  1. normalize_hardware_board_fen() / legal_move_for_hardware() (fonctions
     pures) — la case suivie compte pour son type virtuel, une incohérence
     n'est jamais devinée ;
  2. LichessGame : un clic de promotion dont la pièce physique diffère
     devient un remplaçant (tour OU pion) ; une promotion ADVERSE
     répliquée sans réserve physique devient aussi un remplaçant ;
  3. suivi pendant la partie : déplacement (coup du joueur, réplication
     d'un coup adverse), capture, deux remplaçants de couleurs
     différentes, un vrai pion voisin jamais confondu ;
  4. un coup réellement illégal reste refusé, une incohérence reste
     signalée (jamais devinée) ;
  5. reprise de partie : le suivi n'est pas conservé (nouvelle instance),
     jamais de blocage silencieux.

Entièrement sans réseau (FakeTransport/GameClient) et sans matériel
(FakeBoard) — mêmes doubles que test_issue309/test_issue429. Horloge
entièrement simulée (_install_fake_clock, comme test_issue429) — aucun
délai réel.
"""
import chess

from nicsoft.modes.lichess.game import (
    MOVE_STABLE_DELAY_S,
    LichessGame,
    denormalize_virtual_board_fen,
    legal_move_for_hardware,
    normalize_hardware_board_fen,
)
from nicsoft.tests.test_issue309_lichess_l2a import (
    FakeBoard,
    FakeTransport,
    _events_of,
    _make_game,
    _make_recorder,
    _settle_physical_move,
)
from nicsoft.tests.test_issue323_lichess_resume import _make_resuming_game
from nicsoft.tests.test_issue429_lichess_promotion_piece_recognition import (
    _advance_to_autosend,
    _detect_promotion,
    _install_fake_clock,
    _make_promotion_game,
)


# ═══════════════════════════════════════════════════════════════════════
# 1. Fonctions pures : normalize_hardware_board_fen / denormalize /
#    legal_move_for_hardware.
# ═══════════════════════════════════════════════════════════════════════

def test_normalize_remplace_la_case_suivie_par_le_type_virtuel():
    substitutes = {chess.D8: (chess.WHITE, chess.QUEEN, chess.ROOK)}
    hw = "3R4/8/8/8/8/8/8/8"
    assert normalize_hardware_board_fen(hw, substitutes) == "3Q4/8/8/8/8/8/8/8"


def test_normalize_laisse_une_incoherence_telle_quelle_jamais_devinee():
    substitutes = {chess.D8: (chess.WHITE, chess.QUEEN, chess.ROOK)}
    hw = "3B4/8/8/8/8/8/8/8"  # un fou à la place de la tour suivie : jamais deviné
    assert normalize_hardware_board_fen(hw, substitutes) == hw


def test_normalize_sans_substituts_inchange_textuellement():
    fen = "8/8/8/8/8/8/8/8"
    assert normalize_hardware_board_fen(fen, {}) is fen or normalize_hardware_board_fen(fen, {}) == fen


def test_normalize_ne_confond_jamais_un_vrai_pion_avec_un_remplacant_pion():
    # Remplaçant pion->dame en a8 ; un VRAI pion en b7 ne doit jamais être
    # touché (seule la case suivie compte).
    substitutes = {chess.A8: (chess.WHITE, chess.QUEEN, chess.PAWN)}
    hw = "P7/1P6/8/8/8/8/8/8"
    assert normalize_hardware_board_fen(hw, substitutes) == "Q7/1P6/8/8/8/8/8/8"


def test_denormalize_est_linverse_de_normalize():
    substitutes = {chess.D8: (chess.WHITE, chess.QUEEN, chess.ROOK)}
    virtual_fen = "3Q4/8/8/8/8/8/8/8"
    assert denormalize_virtual_board_fen(virtual_fen, substitutes) == "3R4/8/8/8/8/8/8/8"


def test_legal_move_for_hardware_reconnait_le_deplacement_du_remplacant():
    board = chess.Board("3Q4/8/8/8/8/8/8/k6K w - - 0 1")
    substitutes = {chess.D8: (chess.WHITE, chess.QUEEN, chess.ROOK)}
    # La tour (remplaçant) se déplace physiquement de d8 à d4 — un coup de
    # DAME virtuel, jamais reconnu sans tenir compte de `substitutes`.
    hw_fen = "8/8/8/8/3R4/8/8/k6K"
    move = legal_move_for_hardware(board, hw_fen, substitutes)
    assert move == chess.Move.from_uci("d8d4")
    # Sans substituts, cette même lecture physique (une tour en d4) ne
    # correspond à aucun coup légal de dame (le type physique ne matche
    # aucune pièce de self.board).
    assert legal_move_for_hardware(board, hw_fen) is None


def test_legal_move_for_hardware_ignore_les_substituts_sans_rapport():
    board = chess.Board()
    move = chess.Move.from_uci("e2e4")
    test_board = board.copy()
    test_board.push(move)
    substitutes = {chess.A8: (chess.BLACK, chess.QUEEN, chess.KNIGHT)}  # sans rapport avec ce coup
    found = legal_move_for_hardware(board, test_board.board_fen(), substitutes)
    assert found == move


# ═══════════════════════════════════════════════════════════════════════
# 2. Enregistrement d'un remplaçant — promotion de l'UTILISATEUR (clic),
#    tour OU pion, propre partie.
# ═══════════════════════════════════════════════════════════════════════

def test_dame_representee_par_une_tour_via_clic(monkeypatch):
    _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")
    board.current_fen = "R7/8/8/8/8/8/8/k6K w - - 0 1"  # tour posée, pas de dame disponible
    game._submit_promotion("q")
    assert sent == ["a7a8q"]
    assert game._substitutes == {chess.A8: (chess.WHITE, chess.QUEEN, chess.ROOK)}
    subst_events = _events_of(events, "lichess_substitutes")
    assert subst_events[-1] == {
        "substitutes": [{"square": "a8", "color": "white", "virtual": "q", "physical": "r"}],
    }


def test_dame_representee_par_un_pion_via_clic(monkeypatch):
    _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")
    board.current_fen = "P7/8/8/8/8/8/8/k6K w - - 0 1"  # un pion posé — exemple donné par l'issue
    game._submit_promotion("q")
    assert sent == ["a7a8q"]
    assert game._substitutes == {chess.A8: (chess.WHITE, chess.QUEEN, chess.PAWN)}
    subst_events = _events_of(events, "lichess_substitutes")
    assert subst_events[-1] == {
        "substitutes": [{"square": "a8", "color": "white", "virtual": "q", "physical": "p"}],
    }


def test_piece_physique_conforme_nenregistre_aucun_remplacant(monkeypatch):
    """Non-régression : la pièce reconnue correspond exactement au choix
    — comportement inchangé par cette issue, jamais de remplaçant inventé."""
    _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")
    board.current_fen = "Q7/8/8/8/8/8/8/k6K w - - 0 1"
    game._submit_promotion("q")
    assert sent == ["a7a8q"]
    assert game._substitutes == {}
    assert _events_of(events, "lichess_substitutes") == []


# ═══════════════════════════════════════════════════════════════════════
# 3. Enregistrement d'un remplaçant — promotion ADVERSE répliquée
#    physiquement, sans réserve.
# ═══════════════════════════════════════════════════════════════════════

def test_remplacant_pour_promotion_adverse_repliquee(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    events, _, _ = _make_recorder(monkeypatch)
    board = FakeBoard("7k/P7/8/8/8/8/8/7K")
    game, client, _ = _make_game(nl_inst=board)
    game._apply_game_full({
        "white": {"aiLevel": 1}, "black": {"id": "alain"},
        "state": {"status": "started", "moves": ""},
    })
    game.board = chess.Board("7k/P7/8/8/8/8/8/7K w - - 0 1")
    game._apply_game_state({"status": "started", "moves": "a7a8q"})
    assert game._awaiting_physical_replication is True
    assert game._replication_promotion == (chess.A8, chess.WHITE, chess.QUEEN)
    # L'utilisateur reproduit le coup avec une tour — aucune dame de réserve.
    board.current_fen = "R6k/8/8/8/8/8/8/7K w - - 0 1"
    game._tick_physical()
    assert game._awaiting_physical_replication is True  # pas encore stable
    assert game._substitutes == {}
    clock.advance(MOVE_STABLE_DELAY_S + 0.05)
    game._tick_physical()
    assert game._awaiting_physical_replication is False
    assert game._substitutes == {chess.A8: (chess.WHITE, chess.QUEEN, chess.ROOK)}
    subst_events = _events_of(events, "lichess_substitutes")
    assert subst_events[-1] == {
        "substitutes": [{"square": "a8", "color": "white", "virtual": "q", "physical": "r"}],
    }


# ═══════════════════════════════════════════════════════════════════════
# 4. Suivi pendant la partie : déplacement du remplaçant (coup du joueur),
#    capture, un vrai pion voisin jamais confondu.
# ═══════════════════════════════════════════════════════════════════════

def test_deplacement_du_remplacant_par_le_joueur(monkeypatch):
    _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")
    board.current_fen = "R7/8/8/8/8/8/8/k6K w - - 0 1"
    game._submit_promotion("q")
    game._apply_game_state({"status": "started", "moves": "a7a8q"})
    assert game._substitutes == {chess.A8: (chess.WHITE, chess.QUEEN, chess.ROOK)}
    # Coup noir neutre (le roi bouge) pour rendre la main aux blancs —
    # déclenche une attente de réplication normale (#309) : la case du
    # remplaçant reste inchangée (toujours la tour physique), satisfaite ici
    # avant de passer au coup de l'utilisateur.
    game._apply_game_state({"status": "started", "moves": "a7a8q a1b1"})
    board.current_fen = "R7/8/8/8/8/8/8/1k5K w - - 0 1"
    game._tick_physical()
    assert game._awaiting_physical_replication is False
    sent.clear()
    # L'utilisateur déplace physiquement la tour (dame virtuelle) de a8 à
    # d5 (diagonale — un coup de DAME, impossible pour une vraie tour :
    # prouve que la reconnaissance suit bien le type VIRTUEL).
    board.current_fen = "8/8/8/3R4/8/8/8/1k5K w - - 0 1"
    _settle_physical_move(game)
    assert sent == ["a8d5"]
    game._apply_game_state({"status": "started", "moves": "a7a8q a1b1 a8d5"})
    assert game._substitutes == {chess.D5: (chess.WHITE, chess.QUEEN, chess.ROOK)}


def test_capture_du_remplacant_est_oubliee(monkeypatch):
    _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(
        monkeypatch, start_fen="7k/P7/8/8/8/8/r7/7K w - - 0 1",
    )
    _detect_promotion(game, board, "N6k/8/8/8/8/8/r7/7K")
    board.current_fen = "R6k/8/8/8/8/8/r7/7K w - - 0 1"
    game._submit_promotion("q")
    assert sent == ["a7a8q"]
    game._apply_game_state({"status": "started", "moves": "a7a8q"})
    assert game._substitutes == {chess.A8: (chess.WHITE, chess.QUEEN, chess.ROOK)}
    # La tour noire a2 capture le remplaçant en a8 (coup adverse reçu).
    game._apply_game_state({"status": "started", "moves": "a7a8q a2a8"})
    assert game._substitutes == {}
    assert _events_of(events, "lichess_substitutes")[-1] == {"substitutes": []}


def test_un_vrai_pion_voisin_nest_jamais_confondu_avec_le_remplacant(monkeypatch):
    _install_fake_clock(monkeypatch)
    # Pion a7 (promotion à venir) + un second pion blanc en b2 (vrai pion,
    # jamais touché par la normalisation ni confondu avec le remplaçant).
    game, board, sent, events, beeps = _make_promotion_game(
        monkeypatch, start_fen="8/P7/8/8/8/8/1P6/k6K w - - 0 1",
    )
    _detect_promotion(game, board, "N7/8/8/8/8/8/1P6/k6K")
    board.current_fen = "P7/8/8/8/8/8/1P6/k6K w - - 0 1"  # un pion représente la dame
    game._submit_promotion("q")
    assert sent == ["a7a8q"]
    game._apply_game_state({"status": "started", "moves": "a7a8q"})
    assert game._substitutes == {chess.A8: (chess.WHITE, chess.QUEEN, chess.PAWN)}
    # Coup noir neutre (le roi, en échec par la dame, s'écarte).
    game._apply_game_state({"status": "started", "moves": "a7a8q a1b1"})
    board.current_fen = "P7/8/8/8/8/8/1P6/1k5K w - - 0 1"
    game._tick_physical()
    assert game._awaiting_physical_replication is False
    sent.clear()
    # Le VRAI pion b2 avance normalement (b2b4) — reconnu comme un coup
    # ordinaire, sans toucher au remplaçant toujours en a8.
    board.current_fen = "P7/8/8/8/1P6/8/8/1k5K w - - 0 1"
    _settle_physical_move(game)
    assert sent == ["b2b4"]
    assert game._substitutes == {chess.A8: (chess.WHITE, chess.QUEEN, chess.PAWN)}


# ═══════════════════════════════════════════════════════════════════════
# 5. Deux remplaçants de couleurs différentes, suivis indépendamment.
# ═══════════════════════════════════════════════════════════════════════

def test_deux_remplacants_de_couleurs_differentes(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(
        monkeypatch, start_fen="8/P5k1/8/8/8/8/7p/1K6 w - - 0 1",
    )
    _detect_promotion(game, board, "N7/6k1/8/8/8/8/7p/1K6")
    board.current_fen = "R7/6k1/8/8/8/8/7p/1K6 w - - 0 1"  # dame blanche -> tour
    game._submit_promotion("q")
    assert sent == ["a7a8q"]
    game._apply_game_state({"status": "started", "moves": "a7a8q"})
    assert game._substitutes == {chess.A8: (chess.WHITE, chess.QUEEN, chess.ROOK)}
    # L'IA (noire) promeut aussi en dame (h2h1q) — aucune dame noire de
    # réserve non plus : un cavalier la représente physiquement.
    game._apply_game_state({"status": "started", "moves": "a7a8q h2h1q"})
    assert game._replication_promotion == (chess.H1, chess.BLACK, chess.QUEEN)
    board.current_fen = "R7/6k1/8/8/8/8/8/1K5n w - - 0 1"
    game._tick_physical()
    clock.advance(MOVE_STABLE_DELAY_S + 0.05)
    game._tick_physical()
    assert game._awaiting_physical_replication is False
    assert game._substitutes == {
        chess.A8: (chess.WHITE, chess.QUEEN, chess.ROOK),
        chess.H1: (chess.BLACK, chess.QUEEN, chess.KNIGHT),
    }


# ═══════════════════════════════════════════════════════════════════════
# 6. Un coup réellement illégal reste refusé ; une position incohérente
#    reste signalée (jamais devinée comme un nouveau remplaçant).
# ═══════════════════════════════════════════════════════════════════════

def test_coup_illegal_toujours_refuse_malgre_un_remplacant_actif(monkeypatch):
    _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(
        monkeypatch, start_fen="8/P7/8/8/8/8/1P6/k6K w - - 0 1",
    )
    _detect_promotion(game, board, "N7/8/8/8/8/8/1P6/k6K")
    board.current_fen = "R7/8/8/8/8/8/1P6/k6K w - - 0 1"
    game._submit_promotion("q")
    game._apply_game_state({"status": "started", "moves": "a7a8q"})
    game._apply_game_state({"status": "started", "moves": "a7a8q a1b1"})
    board.current_fen = "R7/8/8/8/8/8/1P6/1k5K w - - 0 1"
    game._tick_physical()
    assert game._awaiting_physical_replication is False
    sent.clear()
    # Position physique absurde : le pion b2 "saute" en b5 (coup illégal),
    # le remplaçant en a8 restant par ailleurs cohérent.
    board.current_fen = "R7/8/8/1P6/8/8/8/1k5K w - - 0 1"
    for _ in range(9):
        game._tick_physical()
    assert sent == []
    illegal_events = _events_of(events, "lichess_illegal_position")
    assert illegal_events and illegal_events[-1]["active"] is True


def test_position_incoherente_sur_la_case_du_remplacant_est_signalee(monkeypatch):
    """Si la pièce physique suivie change de type de façon incohérente
    (ni le type physique enregistré, ni une capture réelle), la correction
    habituelle s'affiche — jamais une supposition silencieuse (issue,
    point 3)."""
    _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")
    board.current_fen = "R7/8/8/8/8/8/8/k6K w - - 0 1"
    game._submit_promotion("q")
    game._apply_game_state({"status": "started", "moves": "a7a8q"})
    game._apply_game_state({"status": "started", "moves": "a7a8q a1b1"})
    board.current_fen = "R7/8/8/8/8/8/8/1k5K w - - 0 1"
    game._tick_physical()
    assert game._awaiting_physical_replication is False
    sent.clear()
    # La case du remplaçant (a8) porte maintenant un FOU — ni le type
    # physique suivi (tour), ni une capture légale : jamais deviné.
    board.current_fen = "B7/8/8/8/8/8/8/1k5K w - - 0 1"
    for _ in range(9):
        game._tick_physical()
    assert sent == []
    illegal_events = _events_of(events, "lichess_illegal_position")
    assert illegal_events and illegal_events[-1]["active"] is True
    # Le remplaçant suivi n'est jamais modifié par une lecture incohérente.
    assert game._substitutes == {chess.A8: (chess.WHITE, chess.QUEEN, chess.ROOK)}


# ═══════════════════════════════════════════════════════════════════════
# 7. Reprise de partie : le suivi n'est PAS conservé (nouvelle instance de
#    LichessGame) — jamais un blocage silencieux (bandeau habituel tant
#    que la VRAIE pièce virtuelle n'est pas posée).
# ═══════════════════════════════════════════════════════════════════════

def test_reprise_ne_conserve_pas_le_remplacant_et_ne_bloque_jamais_silencieusement(monkeypatch):
    game, board, events = _make_resuming_game(
        monkeypatch, moves="", user_color_is_black=False, board=FakeBoard("8/8/8/8/8/8/8/8"),
    )
    # Nouvelle instance : aucun remplaçant suivi, quel qu'ait été l'état
    # avant le redémarrage/la reprise (non conservé, voir docs/contexte).
    assert game._substitutes == {}
    game.board = chess.Board("Q7/8/8/8/8/8/8/k6K w - - 0 1")
    target = game.board.board_fen()
    # L'utilisateur pose la tour qu'il utilisait avant la reprise : jamais
    # acceptée silencieusement — le bandeau de mise en place reste actif.
    board.current_fen = target.replace("Q", "R") + " w - - 0 1"
    game._tick_physical()
    assert game._resume_pending is True
    setup_events = _events_of(events, "lichess_resume_setup")
    assert setup_events and setup_events[-1]["active"] is True
    # Poser la VRAIE dame termine la mise en place normalement.
    board.current_fen = target + " w - - 0 1"
    game._tick_physical()
    assert game._resume_pending is False

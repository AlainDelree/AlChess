"""
nicsoft/tests/test_issue437_lichess_opponent_promotion.py — AlChess

Issue #437 : incident réel (partie Lichess classée, décembre 2026) — la
promotion de l'ADVERSAIRE (h7h8q) a été reçue sans erreur, mais le geste
physique naturel d'Alain (poser le pion sur la case de promotion, prendre
une dame, puis remplacer le pion par la dame) n'a pas abouti : Alain a dû
terminer la partie sur lichess.org. Aucune ligne de journal ne permettait
de savoir ce qui s'était passé pendant cette phase.

Cause réelle trouvée par lecture du code : `_maybe_register_replication_substitute`
(mécanisme des "pièces de remplacement sans réserve", #432) traitait un PION
momentanément posé sur la case de promotion — l'état intermédiaire normal
du geste décrit ci-dessus — comme une pièce de remplacement légitime dès
MOVE_STABLE_DELAY_S (0.35s, largement dépassé par un geste humain normal).
Une fois ce "remplaçant" enregistré à tort, la réplication se terminait
AVANT que la vraie pièce ne soit posée ; retirer ensuite le pion laissait
la case momentanément vide, lue comme une position illégale alors que
l'utilisateur reproduisait correctement le coup — ce qui correspond
exactement à l'échec décrit par Alain. Le pion est maintenant exclu des
candidats de remplacement pour une promotion ADVERSE répliquée (jamais pour
la promotion de l'utilisateur lui-même via clic, #432, inchangée).

Ce fichier vérifie :
  1. chacun des gestes physiques raisonnables listés par l'issue (pion posé
     puis remplacé, pion retiré puis pièce posée, pièce posée directement ;
     avec et sans capture ; dame et sous-promotion) aboutit sans jamais
     déclencher de position illégale ni de remplaçant inventé ;
  2. un vrai remplaçant (sans réserve, pièce AUTRE qu'un pion) reste accepté
     normalement — non-régression de #432 ;
  3. le journal dédié de partie trace désormais le coup attendu, la lecture
     physique à chaque CHANGEMENT, et la décision prise.

Horloge entièrement simulée (comme test_issue429/432) — aucun délai réel.
Entièrement sans réseau (FakeTransport/GameClient) et sans matériel
(FakeBoard) — mêmes doubles que test_issue309/429/432.
"""
import chess

from nicsoft.modes.lichess.game import MOVE_STABLE_DELAY_S
from nicsoft.modes.lichess.game_log import GameLog
from nicsoft.tests.test_issue309_lichess_l2a import FakeBoard, _events_of, _make_game, _make_recorder
from nicsoft.tests.test_issue429_lichess_promotion_piece_recognition import _install_fake_clock


def _make_opponent_promotion_game(monkeypatch, start_fen, game_log=None):
    """Partie où l'ADVERSAIRE (blancs, IA) est sur le point de promouvoir —
    l'utilisateur (noirs, "alain") doit répliquer physiquement son coup,
    comme dans l'incident réel décrit en tête de fichier."""
    events, _, _ = _make_recorder(monkeypatch)
    board = FakeBoard(start_fen.split()[0])
    kwargs = {} if game_log is None else {"game_log": game_log}
    game, client, _ = _make_game(nl_inst=board, **kwargs)
    game._apply_game_full({
        "white": {"aiLevel": 1}, "black": {"id": "alain"},
        "state": {"status": "started", "moves": ""},
    })
    game.board = chess.Board(start_fen)
    return game, board, events


def _simulate_natural_gesture(clock, game, board, pawn_fen_board, piece_fen_board, illegal_events):
    """Reproduit le geste "pion posé sur la case de promotion, puis
    remplacé par la pièce" — l'état intermédiaire (pion visible, puis case
    vide un instant lors du retrait) ne doit jamais déclencher de position
    illégale ni de remplaçant inventé, quelle que soit la durée pendant
    laquelle le pion reste visible (grappin de la vraie pièce)."""
    # 1. Le pion apparaît sur la case de promotion (intermédiaire naturel).
    board.current_fen = pawn_fen_board + " w - - 0 1"
    game._tick_physical()
    assert game._awaiting_physical_replication is True
    assert game._substitutes == {}
    # 2. Il y reste largement plus longtemps que MOVE_STABLE_DELAY_S — la
    #    durée réelle de la main d'Alain cherchant la dame dans la boîte.
    clock.advance(MOVE_STABLE_DELAY_S + 0.05)
    game._tick_physical()
    assert game._awaiting_physical_replication is True
    assert game._substitutes == {}  # jamais de remplaçant "pion" inventé
    clock.advance(5.0)
    game._tick_physical()
    assert game._awaiting_physical_replication is True
    assert game._substitutes == {}
    # 3. La vraie pièce est posée : la réplication se termine normalement.
    board.current_fen = piece_fen_board + " w - - 0 1"
    game._tick_physical()
    assert game._awaiting_physical_replication is False
    assert game._substitutes == {}
    assert illegal_events == [] or illegal_events[-1]["active"] is False


# ═══════════════════════════════════════════════════════════════════════
# 1. Promotion simple en dame — chacun des trois gestes listés par l'issue.
# ═══════════════════════════════════════════════════════════════════════

def test_promotion_adverse_pion_pose_puis_remplace_par_la_dame(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, events = _make_opponent_promotion_game(monkeypatch, "7k/P7/8/8/8/8/8/7K w - - 0 1")
    game._apply_game_state({"status": "started", "moves": "a7a8q"})
    assert game._awaiting_physical_replication is True
    assert game._replication_promotion == (chess.A8, chess.WHITE, chess.QUEEN)
    illegal = _events_of(events, "lichess_illegal_position")
    _simulate_natural_gesture(clock, game, board, "P6k/8/8/8/8/8/8/7K", "Q6k/8/8/8/8/8/8/7K", illegal)


def test_promotion_adverse_pion_retire_puis_piece_posee(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, events = _make_opponent_promotion_game(monkeypatch, "7k/P7/8/8/8/8/8/7K w - - 0 1")
    game._apply_game_state({"status": "started", "moves": "a7a8q"})
    # Le pion est retiré SANS repasser par la case (cas "retiré puis posé") :
    # case vide, jamais de panique ni de correction demandée.
    board.current_fen = "7k/8/8/8/8/8/8/7K w - - 0 1"
    game._tick_physical()
    assert game._awaiting_physical_replication is True
    clock.advance(2.0)
    game._tick_physical()
    assert game._awaiting_physical_replication is True
    board.current_fen = "Q6k/8/8/8/8/8/8/7K w - - 0 1"
    game._tick_physical()
    assert game._awaiting_physical_replication is False
    assert game._substitutes == {}
    assert _events_of(events, "lichess_illegal_position") == []


def test_promotion_adverse_piece_posee_directement(monkeypatch):
    """Non-régression : le geste direct (sans jamais poser le pion dessus)
    fonctionnait déjà — doit continuer à fonctionner après le correctif."""
    _install_fake_clock(monkeypatch)
    game, board, events = _make_opponent_promotion_game(monkeypatch, "7k/P7/8/8/8/8/8/7K w - - 0 1")
    game._apply_game_state({"status": "started", "moves": "a7a8q"})
    board.current_fen = "Q6k/8/8/8/8/8/8/7K w - - 0 1"
    game._tick_physical()
    assert game._awaiting_physical_replication is False
    assert game._substitutes == {}
    assert _events_of(events, "lichess_illegal_position") == []


# ═══════════════════════════════════════════════════════════════════════
# 2. Avec capture sur la case de promotion.
# ═══════════════════════════════════════════════════════════════════════

def test_promotion_adverse_avec_capture_geste_naturel(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    # Pion blanc g7 prend la tour noire h8 en promouvant (g7h8q).
    game, board, events = _make_opponent_promotion_game(
        monkeypatch, "1k5r/6P1/8/8/8/8/8/7K w - - 0 1",
    )
    game._apply_game_state({"status": "started", "moves": "g7h8q"})
    assert game._awaiting_physical_replication is True
    illegal = _events_of(events, "lichess_illegal_position")
    _simulate_natural_gesture(clock, game, board, "1k5P/8/8/8/8/8/8/7K", "1k5Q/8/8/8/8/8/8/7K", illegal)


# ═══════════════════════════════════════════════════════════════════════
# 3. Sous-promotion (cavalier) — même mécanisme, aucun cas particulier.
# ═══════════════════════════════════════════════════════════════════════

def test_sous_promotion_adverse_geste_naturel(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, events = _make_opponent_promotion_game(monkeypatch, "7k/P7/8/8/8/8/8/7K w - - 0 1")
    game._apply_game_state({"status": "started", "moves": "a7a8n"})
    assert game._replication_promotion == (chess.A8, chess.WHITE, chess.KNIGHT)
    illegal = _events_of(events, "lichess_illegal_position")
    _simulate_natural_gesture(clock, game, board, "P6k/8/8/8/8/8/8/7K", "N6k/8/8/8/8/8/8/7K", illegal)


# ═══════════════════════════════════════════════════════════════════════
# 4. Non-régression #432 : un vrai remplaçant (AUTRE qu'un pion, sans
#    réserve physique) reste accepté normalement après le correctif.
# ═══════════════════════════════════════════════════════════════════════

def test_remplacant_non_pion_toujours_accepte_apres_correctif(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, events = _make_opponent_promotion_game(monkeypatch, "7k/P7/8/8/8/8/8/7K w - - 0 1")
    game._apply_game_state({"status": "started", "moves": "a7a8q"})
    # Aucune dame de réserve : une tour la représente physiquement.
    board.current_fen = "R6k/8/8/8/8/8/8/7K w - - 0 1"
    game._tick_physical()
    assert game._awaiting_physical_replication is True  # pas encore stable
    assert game._substitutes == {}
    clock.advance(MOVE_STABLE_DELAY_S + 0.05)
    game._tick_physical()
    assert game._awaiting_physical_replication is False
    assert game._substitutes == {chess.A8: (chess.WHITE, chess.QUEEN, chess.ROOK)}


# ═══════════════════════════════════════════════════════════════════════
# 5. Journalisation (point 2 de l'issue) : coup attendu, lecture à chaque
#    changement, décision prise — vérifiée sur le fichier réellement écrit.
# ═══════════════════════════════════════════════════════════════════════

def test_journal_trace_la_sequence_dune_promotion_adverse(monkeypatch, tmp_path):
    clock = _install_fake_clock(monkeypatch)
    log = GameLog("gid437", logs_dir=tmp_path)
    game, board, events = _make_opponent_promotion_game(
        monkeypatch, "7k/P7/8/8/8/8/8/7K w - - 0 1", game_log=log,
    )
    game._apply_game_state({"status": "started", "moves": "a7a8q"})
    # Pion posé (intermédiaire) — doit être journalisé comme "attente".
    board.current_fen = "P6k/8/8/8/8/8/8/7K w - - 0 1"
    game._tick_physical()
    # Une lecture IDENTIQUE à la précédente ne doit jamais rajouter de ligne.
    game._tick_physical()
    game._tick_physical()
    # La vraie dame est posée — doit être journalisée comme "acceptée".
    board.current_fen = "Q6k/8/8/8/8/8/8/7K w - - 0 1"
    game._tick_physical()
    log.close()
    content = log.path.read_text(encoding="utf-8")

    assert "coup adverse a7a8q reçu" in content
    assert "décision : attente de réplication physique" in content
    assert content.count("réplication coup adverse — position lue P6k/8/8/8/8/8/8/7K") == 1
    assert "décision : attente." in content
    assert "réplication coup adverse — position lue Q6k/8/8/8/8/8/8/7K" in content
    assert "décision : réplication acceptée." in content

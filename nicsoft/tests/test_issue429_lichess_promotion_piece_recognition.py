"""
nicsoft/tests/test_issue429_lichess_promotion_piece_recognition.py — AlChess

Issue #429 : incident réel du 17/12/2026 (partie Lichess o0C24Rra) — une
fois une promotion détectée, l'ancien code arrêtait toute lecture de
l'échiquier physique (`_pending_promotion is not None` -> `return` dans
`_tick_physical_inner`) jusqu'à un clic à l'écran, jamais signalé par bip
ni texte explicite. Ce fichier vérifie que `LichessGame` reconnaît
désormais la pièce posée sur l'échiquier physique pendant toute la durée
de l'attente (`_check_promotion_progress`), et ne l'envoie qu'après une
double garantie (stabilité `MOVE_STABLE_DELAY_S` puis confirmation visible
`PROMOTION_CONFIRM_DELAY_S`) — jamais un coup irréversible envoyé à
Lichess sur une lecture fugace.

Horloge entièrement simulée (comme test_issue386) — aucun délai réel.
Entièrement sans réseau (FakeTransport/GameClient) et sans matériel
(FakeBoard), voir test_issue309_lichess_l2a.
"""
import time

import chess

import nicsoft.modes.lichess.game as game_mod
from nicsoft.modes.lichess.game import MOVE_STABLE_DELAY_S, PROMOTION_CONFIRM_DELAY_S
from nicsoft.tests.test_issue309_lichess_l2a import FakeBoard, _make_game, _make_recorder


# ── Horloge monotone contrôlable (jamais de sleep réel) ──────────────────────

class _FakeClock:
    def __init__(self, start=1000.0):
        self.now = start

    def monotonic(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def _install_fake_clock(monkeypatch, start=1000.0):
    clock = _FakeClock(start)
    monkeypatch.setattr(time, "monotonic", clock.monotonic)
    return clock


# ── Double léger — partie Lichess (utilisateur blanc, IA noire), pion a7 ────
# prêt à promouvoir en a8 — même position de départ que
# test_issue309::test_promotion_demande_a_l_ecran_puis_soumise.

def _make_promotion_game(monkeypatch, start_fen="8/P7/8/8/8/8/8/k6K w - - 0 1"):
    events, _, _ = _make_recorder(monkeypatch)
    board = FakeBoard()
    beeps = []
    monkeypatch.setattr(board, "beep", lambda: beeps.append(1))
    sent = []
    game, client, _ = _make_game(nl_inst=board)
    monkeypatch.setattr(client, "play_move", lambda gid, uci, offer_draw=False: sent.append(uci))
    game._apply_game_full({
        "white": {"id": "alain"}, "black": {"aiLevel": 1},
        "state": {"status": "started", "moves": ""},
    })
    game.board = chess.Board(start_fen)
    beeps.clear()  # _apply_game_full a déjà émis le bip de début de partie (#344)
    return game, board, sent, events, beeps


def _detect_promotion(game, board, hardware_fen_after_pawn_gone):
    """Amène la partie en état "promotion détectée" (a7->a8) — un pion
    quelconque (ici le roi noir en a1 reste inchangé) laisse la place à
    n'importe quelle pièce du bon camp en a8, déclenchant la détection
    initiale (pending_promotion_move, inchangée par cette issue)."""
    board.current_fen = hardware_fen_after_pawn_gone + " w - - 0 1"
    game._tick_physical()
    assert game._pending_promotion == (chess.A7, chess.A8)


def _settle_piece(clock, game, board, piece_fen_char, dest="a8"):
    """Pose `piece_fen_char` (ex. "Q") sur la case d'arrivée `dest` (a8
    pour une promotion simple, b8 pour une prise en promotion) et fait
    lire cette position une première fois (démarre le chronométrage de
    _check_promotion_progress)."""
    if dest == "a8":
        board.current_fen = f"{piece_fen_char}7/8/8/8/8/8/8/k6K w - - 0 1"
    else:
        board.current_fen = f"1{piece_fen_char}6/8/8/8/8/8/8/k6K w - - 0 1"
    game._tick_physical()


def _advance_to_autosend(clock, game):
    """Avance l'horloge et déclenche les deux ticks nécessaires à l'envoi
    automatique d'une pièce déjà posée et stable depuis le dernier appel à
    _settle_piece (ou la dernière lecture d'une pièce inchangée) : un
    premier tick franchit MOVE_STABLE_DELAY_S (affiche la confirmation),
    un second franchit PROMOTION_CONFIRM_DELAY_S (envoie le coup) — la
    pièce posée doit rester inchangée entre les deux appels."""
    clock.advance(MOVE_STABLE_DELAY_S + 0.05)
    game._tick_physical()
    clock.advance(PROMOTION_CONFIRM_DELAY_S + 0.05)
    game._tick_physical()


# ═══════════════════════════════════════════════════════════════════════
# 1. Reconnaissance de chacune des quatre pièces (dame/tour/fou/cavalier),
#    envoyée automatiquement après stabilité + confirmation.
# ═══════════════════════════════════════════════════════════════════════

def test_reconnaissance_dame_envoyee_apres_confirmation(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")  # pièce quelconque au départ
    _settle_piece(clock, game, board, "Q")
    clock.advance(MOVE_STABLE_DELAY_S + 0.05)
    game._tick_physical()  # stabilité atteinte : confirmation affichée
    assert sent == []
    confirm_events = [d for t, d in events if t == "lichess_promotion_confirm"]
    assert confirm_events[-1] == {"piece": "q", "active": True}
    clock.advance(PROMOTION_CONFIRM_DELAY_S - 0.05)
    game._tick_physical()
    assert sent == []  # pas encore les 3 secondes pleines
    clock.advance(0.1)
    game._tick_physical()
    assert sent == ["a7a8q"]
    assert game._pending_promotion is None


def test_reconnaissance_tour_envoyee_apres_confirmation(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")
    _settle_piece(clock, game, board, "R")
    _advance_to_autosend(clock, game)
    assert sent == ["a7a8r"]


def test_reconnaissance_fou_envoyee_apres_confirmation(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")
    _settle_piece(clock, game, board, "B")
    _advance_to_autosend(clock, game)
    assert sent == ["a7a8b"]


def test_reconnaissance_cavalier_envoyee_apres_confirmation(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "Q7/8/8/8/8/8/8/k6K")
    _settle_piece(clock, game, board, "N")
    _advance_to_autosend(clock, game)
    assert sent == ["a7a8n"]


# ═══════════════════════════════════════════════════════════════════════
# 2. Changement de pièce pendant les 3 secondes : le compte à rebours
#    repart (jamais d'envoi de l'ancienne NI de la nouvelle avant une
#    nouvelle attente complète).
# ═══════════════════════════════════════════════════════════════════════

def test_changement_de_piece_relance_le_compte_a_rebours(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")
    _settle_piece(clock, game, board, "Q")
    clock.advance(MOVE_STABLE_DELAY_S + 0.05)
    game._tick_physical()  # confirmation "Dame" affichée
    confirm_events = [d for t, d in events if t == "lichess_promotion_confirm"]
    assert confirm_events[-1] == {"piece": "q", "active": True}
    clock.advance(PROMOTION_CONFIRM_DELAY_S - 0.1)  # presque envoyé...

    # ...mais la pièce posée change : on remplace la dame par une tour.
    board.current_fen = "R7/8/8/8/8/8/8/k6K w - - 0 1"
    game._tick_physical()
    assert sent == []
    confirm_events = [d for t, d in events if t == "lichess_promotion_confirm"]
    assert confirm_events[-1] == {"active": False}  # confirmation précédente annulée

    # Même en avançant du temps qui aurait suffi pour l'ANCIENNE pièce,
    # rien n'est envoyé : il faut une nouvelle attente complète pour "R".
    clock.advance(0.2)
    game._tick_physical()
    assert sent == []

    _advance_to_autosend(clock, game)
    assert sent == ["a7a8r"]


# ═══════════════════════════════════════════════════════════════════════
# 3. Pion encore en place, ou case vide (pion en train d'être remplacé) :
#    rien n'est envoyé, la promotion reste en attente.
# ═══════════════════════════════════════════════════════════════════════

def test_pion_encore_en_place_rien_envoye(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")

    # Le pion est remis sur la case d'ARRIVÉE (a8) — pas celle de départ :
    # pas un coup légal, pas un retour à la position initiale -> attente.
    board.current_fen = "P7/8/8/8/8/8/8/k6K w - - 0 1"
    for _ in range(5):
        game._tick_physical()
        clock.advance(5.0)
    assert sent == []
    assert game._pending_promotion == (chess.A7, chess.A8)


def test_case_arrivee_vide_rien_envoye(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")

    board.current_fen = "8/8/8/8/8/8/8/k6K w - - 0 1"  # pion retiré, rien reposé encore
    for _ in range(5):
        game._tick_physical()
        clock.advance(5.0)
    assert sent == []
    assert game._pending_promotion == (chess.A7, chess.A8)


# ═══════════════════════════════════════════════════════════════════════
# 4. Pion retiré PUIS pièce posée : la reconnaissance démarre à la pose,
#    pas avant.
# ═══════════════════════════════════════════════════════════════════════

def test_pion_retire_puis_piece_posee(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")

    board.current_fen = "8/8/8/8/8/8/8/k6K w - - 0 1"
    game._tick_physical()
    clock.advance(1.0)
    game._tick_physical()
    assert sent == []

    board.current_fen = "Q7/8/8/8/8/8/8/k6K w - - 0 1"
    game._tick_physical()  # première lecture de "Q" : candidat posé, horloge démarrée
    assert sent == []
    _advance_to_autosend(clock, game)
    assert sent == ["a7a8q"]


# ═══════════════════════════════════════════════════════════════════════
# 5. Pion remis à sa case de départ : annulation, jamais de coup envoyé.
# ═══════════════════════════════════════════════════════════════════════

def test_pion_remis_case_depart_annule_la_promotion(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")

    board.current_fen = "8/P7/8/8/8/8/8/k6K w - - 0 1"  # position AVANT le coup
    game._tick_physical()
    assert sent == []
    assert game._pending_promotion is None
    resolved = [d for t, d in events if t == "lichess_promotion_resolved"]
    assert resolved == [{}]

    # Position toujours "avant le coup" ensuite : jamais de ré-détection
    # tant que board.turn == blanc et qu'aucune pièce n'apparaît en a8 —
    # un nouveau tick la redétecte normalement comme avant cette issue.
    clock.advance(10.0)
    game._tick_physical()
    assert sent == []


def test_annulation_pendant_la_confirmation_narrete_jamais_lenvoi_en_cours(monkeypatch):
    """Si le pion est remis à sa case de départ APRÈS qu'une confirmation
    ait commencé, l'annulation l'emporte quand même — jamais d'envoi."""
    clock = _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")
    _settle_piece(clock, game, board, "Q")
    clock.advance(MOVE_STABLE_DELAY_S + 0.05)
    game._tick_physical()  # confirmation en cours

    board.current_fen = "8/P7/8/8/8/8/8/k6K w - - 0 1"
    game._tick_physical()
    assert sent == []
    assert game._pending_promotion is None


# ═══════════════════════════════════════════════════════════════════════
# 6. Une autre pièce (roi) en a8 est ignorée — comme le pion encore en
#    place : attente, jamais d'envoi.
# ═══════════════════════════════════════════════════════════════════════

def test_roi_en_case_arrivee_ignore(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")

    # Un roi blanc supplémentaire en a8 (scénario artificiel, seule la
    # détection de candidat est testée ici) : jamais un candidat valide.
    board.current_fen = "K7/8/8/8/8/8/8/k6K w - - 0 1"
    for _ in range(5):
        game._tick_physical()
        clock.advance(5.0)
    assert sent == []
    assert game._pending_promotion == (chess.A7, chess.A8)
    confirm_events = [d for t, d in events if t == "lichess_promotion_confirm"]
    assert confirm_events == []


# ═══════════════════════════════════════════════════════════════════════
# 7. Prise en promotion (pièce adverse déjà présente sur la case
#    d'arrivée avant le coup) : même logique.
# ═══════════════════════════════════════════════════════════════════════

def test_prise_en_promotion_fonctionne_comme_une_promotion_simple(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(
        monkeypatch, start_fen="1n6/P7/8/8/8/8/8/k6K w - - 0 1",
    )
    # Pion blanc a7 peut prendre le cavalier noir en b8 en promouvant.
    _detect_promotion_capture(game, board)
    _settle_piece(clock, game, board, "Q", dest="b8")
    _advance_to_autosend(clock, game)
    assert sent == ["a7b8q"]


def _detect_promotion_capture(game, board):
    board.current_fen = "1N6/8/8/8/8/8/8/k6K w - - 0 1"  # case b8 : pièce quelconque
    game._tick_physical()
    assert game._pending_promotion == (chess.A7, chess.B8)


# ═══════════════════════════════════════════════════════════════════════
# 8. Le clic sur le bandeau reste prioritaire à tout moment — y compris
#    pendant une confirmation automatique déjà en cours.
# ═══════════════════════════════════════════════════════════════════════

def test_clic_prioritaire_pendant_la_confirmation(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")
    _settle_piece(clock, game, board, "Q")
    clock.advance(MOVE_STABLE_DELAY_S + 0.05)
    game._tick_physical()  # confirmation "Dame" en cours (3s restantes)

    # L'utilisateur clique "Tour" à l'écran avant la fin des 3 secondes —
    # exactement le chemin de on_action("lichess_promotion_choice").
    game._submit_promotion("r")
    assert sent == ["a7a8r"]
    assert game._pending_promotion is None

    # Aucun second envoi même si l'horloge continue d'avancer.
    clock.advance(10.0)
    assert sent == ["a7a8r"]


def test_clic_immediat_sans_attendre_la_stabilite(monkeypatch):
    """Le clic n'a jamais besoin d'attendre MOVE_STABLE_DELAY_S ni
    PROMOTION_CONFIRM_DELAY_S — c'est un choix explicite de l'utilisateur,
    pas une reconnaissance automatique (comportement déjà existant,
    inchangé par cette issue — non-régression)."""
    _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")
    game._submit_promotion("q")
    assert sent == ["a7a8q"]


# ═══════════════════════════════════════════════════════════════════════
# 9. Bip émis une seule fois (à la détection), jamais répété ensuite.
# ═══════════════════════════════════════════════════════════════════════

def test_bip_emis_une_seule_fois(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")
    assert len(beeps) == 1

    _settle_piece(clock, game, board, "Q")
    _advance_to_autosend(clock, game)
    assert sent == ["a7a8q"]
    assert len(beeps) == 1  # toujours un seul bip pour toute cette promotion


def test_toast_explicatif_et_persistant_emis_a_la_detection(monkeypatch):
    clock = _install_fake_clock(monkeypatch)
    game, board, sent, events, beeps = _make_promotion_game(monkeypatch)
    _detect_promotion(game, board, "N7/8/8/8/8/8/8/k6K")
    toasts = [d for t, d in events if t == "lichess_toast"]
    assert toasts == [{
        "message_key": "lichess.promotion_explication", "type": "info", "persistent": True,
    }]

"""
nicsoft/tests/test_issue516_finale_pgn_copie.py — AlChess (issue #516, partie A)

Bouton « Copier » de l'écran de la partie de finale : PGN construit par
`nicsoft.core.game_manager_modes.finales._construire_pgn_copie` (python-chess
SEUL, jamais le texte affiché à l'écran) — voir sa docstring et celle de
`_pgn_source_active`/`_pgn_resultat`. Testé directement sur des objets
PartieFinale/SessionDemo/SessionRepetition construits à la main (jamais de
vrai moteur/réseau/thread/serveur, même esprit que test_issue466_finale_partie.py),
sauf le dernier test (câblage de l'action elle-même), qui réutilise le
harnais `_FakeBackend` déjà partagé par les autres tests de câblage du
paquet (ex. test_issue500_finale_repetition_wiring.py).
"""

import queue as _queue

import chess
import chess.pgn
import io

import nicsoft.core.game_manager_modes.finales as finales_launcher
import nicsoft.core.ihm_port as ihm_port
from nicsoft.modes.finales import finale_demo_session, finale_partie, finale_repetition


def _jamais_appele(board):
    raise AssertionError("jouer_fn ne doit jamais être appelé ici")


def _relire(pgn_texte):
    """Relit le PGN avec python-chess — retourne (game, board_final) ou
    lève une AssertionError si la relecture échoue (aucune erreur
    silencieuse tolérée, voir "Résultat attendu" de l'issue)."""
    game = chess.pgn.read_game(io.StringIO(pgn_texte))
    assert game is not None, f"PGN illisible :\n{pgn_texte}"
    board = game.end().board()
    return game, board


# ── Cas simples : Alain Blancs / Alain Noirs ────────────────────────────

def test_alain_blancs_quelques_coups():
    partie = finale_partie.PartieFinale(
        "8/8/8/4k3/8/8/4K3/4R3 w - - 0 1", "blancs", False, _jamais_appele,
    )
    # jouer_coup_alain_seul (jamais jouer_coup_alain) : la réponse de
    # l'adversaire n'est pas le sujet de ce test, et _jamais_appele
    # lèverait sinon dès qu'elle serait tentée.
    partie.jouer_coup_alain_seul(chess.Move.from_uci("e1d1"))
    session = {"partie": partie, "demo": None, "repetition": None}
    pgn = finales_launcher._construire_pgn_copie(session, "Tour contre roi")
    assert pgn is not None
    game, board = _relire(pgn)
    assert board.fen() == partie.board.fen()
    assert game.headers["White"] == "Alain"
    assert game.headers["Black"] == "Ordinateur"
    assert game.headers["Event"] == "Tour contre roi"
    assert game.headers["Result"] == "*"
    assert "SetUp" in game.headers  # position de départ non standard (toute finale en a une)


def test_alain_noirs_ordinateur_premier_coup():
    # Roi+Tour (Blancs) vs Roi (Noirs) : matériel suffisant, jamais
    # "matériel insuffisant" dès le premier coup (deux rois seuls le
    # seraient). Coup forcé = roi blanc (e2d2), jamais la tour (e1), pour
    # qu'aucune ambiguïté de SAN ne subsiste.
    fen_avant = "4k3/8/8/8/8/8/4K3/R7 w - - 0 1"  # Blancs (l'ordinateur) au trait
    partie = finale_partie.PartieFinale(
        fen_avant, "noirs", False, lambda board: chess.Move.from_uci("e2d2"),
    )
    # L'adversaire (Blancs) a le trait de départ : il joue tout seul dans
    # __init__ (voir docstring de PartieFinale) — déjà dans l'historique.
    assert partie.coups_san == ["Kd2"]
    partie.jouer_coup_alain(chess.Move.from_uci("e8d8"))
    session = {"partie": partie, "demo": None, "repetition": None}
    pgn = finales_launcher._construire_pgn_copie(session, "Finale de tour")
    game, board = _relire(pgn)
    assert board.fen() == partie.board.fen()
    assert game.headers["White"] == "Ordinateur"
    assert game.headers["Black"] == "Alain"
    # Ordinateur au premier coup : la position de départ est celle
    # d'AVANT ce coup, le coup lui-même apparaît dans la liste ("1. Kd2").
    assert "FEN" in game.headers
    assert chess.Board(game.headers["FEN"]) == chess.Board(fen_avant)
    assert game.variations[0].san() == "Kd2"


# ── Position de départ non standard (SetUp/FEN) ─────────────────────────

def test_position_tiree_premier_coup_force_avant_le_coup():
    """Issue #512, point 9 : le premier coup de l'ordinateur pendant un
    tirage est capturé à part (fen_avant_premier_coup_force/
    premier_coup_force_uci) — la position de départ du PGN doit être celle
    d'AVANT ce coup, lui-même présent dans la liste des coups."""
    fen_avant = "4k3/8/8/8/8/8/4K3/R7 w - - 0 1"  # Blancs (l'ordinateur) au trait
    board_avant = chess.Board(fen_avant)
    move_force = chess.Move.from_uci("e2d2")
    board_apres = board_avant.copy()
    board_apres.push(move_force)
    partie = finale_partie.PartieFinale.depuis_demo(
        fen_avant, "noirs", "finale", board_apres, ["Kd2"], _jamais_appele,
    )
    partie.jouer_coup_alain_seul(chess.Move.from_uci("e8d8"))
    session = {"partie": partie, "demo": None, "repetition": None}
    pgn = finales_launcher._construire_pgn_copie(session, "Position tirée")
    game, board = _relire(pgn)
    assert board.fen() == partie.board.fen()
    assert chess.Board(game.headers["FEN"]) == board_avant
    assert game.variations[0].san() == "Kd2"
    assert game.variations[0].variations[0].san() == "Kd8"


# ── Prise en passant (jamais la marque "e.p." de l'écran) ───────────────

def test_prise_en_passant_jamais_la_marque_ecran():
    # Case ep "d6" (case SURVOLÉE par ...d5, jamais "d5" elle-même) : le
    # pion blanc, pour capturer en passant, doit être sur la MÊME rangée
    # que le pion noir qui vient de doubler (rangée 5, ici e5 — jamais
    # e4) — il capture EN d6, retirant le pion noir réellement sur d5.
    fen = "4k3/8/8/3pP3/8/8/4K3/8 w - d6 0 1"  # Blancs peuvent prendre en passant
    partie = finale_partie.PartieFinale(fen, "blancs", False, _jamais_appele)
    move_ep = chess.Move.from_uci("e5d6")
    assert partie.board.is_en_passant(move_ep)
    partie.jouer_coup_alain_seul(move_ep)
    assert "e.p." in partie.coups_san[0]  # confirme que l'écran PORTE la marque
    session = {"partie": partie, "demo": None, "repetition": None}
    pgn = finales_launcher._construire_pgn_copie(session, "Prise en passant")
    assert "e.p." not in pgn
    game, board = _relire(pgn)
    assert board.fen() == partie.board.fen()


# ── Promotion gagnante ───────────────────────────────────────────────────

def test_promotion_gagnante_resultat():
    fen = "8/4P3/4K3/8/8/8/8/6k1 w - - 0 1"
    partie = finale_partie.PartieFinale(fen, "blancs", False, _jamais_appele)
    move_promo = chess.Move.from_uci("e7e8q")
    partie.jouer_coup_alain_seul(move_promo)
    # Confirmation RÉELLE par les tables Syzygy locales (_fin_promotion_
    # confirmee) hors de portée ici (garde globale de test, aucune vraie
    # table ouverte) — fin posée directement, seul le mappage Résultat de
    # _pgn_resultat() est sous test, pas la détection elle-même (déjà
    # couverte par test_issue492_finale_promotion.py).
    partie.fin = {"gagnant": "blancs", "raison": finale_partie.RAISON_PROMOTION, "piece_promue": "dame"}
    session = {"partie": partie, "demo": None, "repetition": None}
    pgn = finales_launcher._construire_pgn_copie(session, "Promotion")
    game, board = _relire(pgn)
    assert board.fen() == partie.board.fen()
    assert game.headers["Result"] == "1-0"


# ── Nulle acceptée (règle des 50 coups) ─────────────────────────────────

def test_nulle_cinquante_coups_acceptee():
    partie = finale_partie.PartieFinale(
        "8/8/8/4k3/8/8/4K3/4R3 w - - 0 1", "blancs", False, _jamais_appele,
    )
    partie.jouer_coup_alain_seul(chess.Move.from_uci("e1d1"))
    partie.fin = {"gagnant": None, "raison": finales_launcher.RAISON_NULLE_CINQUANTE_ACCEPTEE}
    session = {"partie": partie, "demo": None, "repetition": None}
    pgn = finales_launcher._construire_pgn_copie(session, "Nulle acceptée")
    game, _board = _relire(pgn)
    assert game.headers["Result"] == "1/2-1/2"


def test_partie_non_finie_etoile():
    partie = finale_partie.PartieFinale(
        "8/8/8/4k3/8/8/4K3/4R3 w - - 0 1", "blancs", False, _jamais_appele,
    )
    partie.jouer_coup_alain_seul(chess.Move.from_uci("e1d1"))
    assert partie.fin is None
    session = {"partie": partie, "demo": None, "repetition": None}
    pgn = finales_launcher._construire_pgn_copie(session, "Partie en cours")
    game, _board = _relire(pgn)
    assert game.headers["Result"] == "*"


# ── Coup repris : jamais dans le PGN ─────────────────────────────────────

def test_coup_repris_absent_du_pgn():
    partie = finale_partie.PartieFinale(
        "8/8/8/4k3/8/8/4K3/4R3 w - - 0 1", "blancs", False,
        lambda board: list(board.legal_moves)[0],
    )
    partie.jouer_coup_alain(chess.Move.from_uci("e2d2"))  # "Kd2"
    nb_avant_reprise = len(partie.board.move_stack)
    assert partie.reprendre_mon_coup()
    assert len(partie.board.move_stack) < nb_avant_reprise
    partie.jouer_coup_alain(chess.Move.from_uci("e2f2"))  # "Kf2" — coup DIFFÉRENT du repris
    session = {"partie": partie, "demo": None, "repetition": None}
    pgn = finales_launcher._construire_pgn_copie(session, "Coup repris")
    game, board = _relire(pgn)
    assert board.fen() == partie.board.fen()
    assert "Kd2" not in pgn  # le coup repris n'apparaît nulle part
    assert "Kf2" in pgn


# ── « Jouer à partir d'ici » : coups hérités présents, pas les abandonnés

def test_jouer_a_partir_d_ici_coups_herites_presents():
    # Tour en a1 (jamais e1) : un roi blanc qui quitte la colonne e ne
    # découvre alors aucun échec sur le roi noir e5 — SAN simples ("Kd2"),
    # sans quoi un roi qui démasque la tour donnerait "Kd2+" (toujours
    # légal, mais cette exactitude-là n'est pas le sujet de ce test).
    fen_depart = "8/8/8/4k3/8/8/4K3/R7 w - - 0 1"
    board_depart = chess.Board(fen_depart)
    demo = finale_demo_session.SessionDemo(
        board_depart, "blancs", "finale", "stockfish", None, None, [],
        None, None,
    )
    demo.avancer(lambda board: chess.Move.from_uci("e2d2"))  # "Kd2"
    demo.avancer(lambda board: chess.Move.from_uci("e5d5"))  # "Kd5"
    demo.reculer()  # un retour en arrière : "Kd5" abandonné de jouer_a_partir_d_ici
    board_actuel, coups_herites = demo.jouer_a_partir_d_ici()
    assert coups_herites == ["Kd2"]
    # Depuis cette position, c'est le trait des Noirs (l'adversaire) —
    # depuis_demo() le fait jouer tout seul, comme à l'ouverture d'une
    # partie libre normale (voir sa docstring) : un vrai jouer_fn est
    # donc nécessaire ici, jamais _jamais_appele.
    partie = finale_partie.PartieFinale.depuis_demo(
        fen_depart, "blancs", "finale", board_actuel, coups_herites,
        lambda board: chess.Move.from_uci("e5f5"),
    )
    session = {"partie": partie, "demo": None, "repetition": None}
    pgn = finales_launcher._construire_pgn_copie(session, "Jouer à partir d'ici")
    game, board = _relire(pgn)
    assert board.fen() == partie.board.fen()
    # "Kd2" (hérité) puis "Kf5" (réponse immédiate de l'adversaire, Noirs
    # ayant le trait sur la position reprise) — jamais "Kd5" (abandonné
    # par le retour en arrière, n'a jamais existé pour cette partie).
    mainline = list(game.mainline())
    assert [n.san() for n in mainline] == ["Kd2", "Kf5"]
    assert "Kd5" not in pgn


# ── Démonstration : coups affichés jusqu'au curseur seulement ───────────

def test_demonstration_coups_jusqua_la_position_actuelle():
    board_depart = chess.Board("8/8/8/4k3/8/8/4K3/4R3 w - - 0 1")
    demo = finale_demo_session.SessionDemo(
        board_depart, "blancs", "finale", "stockfish", None, None, [],
        None, None,
    )
    demo.avancer(lambda board: chess.Move.from_uci("e2d2"))  # "Kd2"
    demo.avancer(lambda board: chess.Move.from_uci("e5d5"))  # "Kd5"
    demo.reculer()  # revient après "Kd2" seulement — "Kd5" pas montré actuellement
    session = {"partie": None, "demo": demo, "repetition": None}
    pgn = finales_launcher._construire_pgn_copie(session, "Démonstration")
    game, board = _relire(pgn)
    assert board.fen() == demo.board.fen()
    assert len(list(game.mainline())) == 1
    assert game.headers["Result"] == "*"  # une démo n'a pas de Result fixé par la partie


# ── Répétition guidée : essais annulés absents ───────────────────────────

def test_repetition_guidee_essais_annules_absents():
    board_depart = chess.Board("8/8/8/4k3/8/8/4K3/4R3 w - - 0 1")
    rep = finale_repetition.SessionRepetition(
        board_depart, "blancs", "finale", finale_repetition.MODE_GUIDEE,
        [chess.Move.from_uci("e2d2")], [None], None, "Ligne test", "ligne_test.pgn",
    )
    # Essai refusé (coup différent de la recette) : "refuse", RIEN n'est poussé.
    assert rep.jouer_coup_alain(chess.Move.from_uci("e2f2")) == "refuse"
    assert rep.board.move_stack == []
    assert rep.jouer_coup_alain(chess.Move.from_uci("e2d2")) == "accepte"
    session = {"partie": None, "demo": None, "repetition": rep}
    pgn = finales_launcher._construire_pgn_copie(session, "Répétition guidée")
    game, board = _relire(pgn)
    assert board.fen() == rep.board.fen()
    assert len(list(game.mainline())) == 1
    assert "Kf2" not in pgn  # l'essai refusé n'apparaît jamais


# ── Coup fautif commenté (bon coup + raison, aucun nouveau calcul) ──────

def test_coup_fautif_commente_sans_nouveau_calcul():
    partie = finale_partie.PartieFinale(
        "8/8/8/4k3/8/8/4K3/4R3 w - - 0 1", "blancs", False,
        lambda board: list(board.legal_moves)[0],
    )
    # Jugement FABRIQUÉ directement (même esprit que l'écran, "aucun
    # nouveau calcul" : le PGN doit juste reprendre coup_du tel quel).
    etat = partie.jouer_coup_alain_seul(chess.Move.from_uci("e1d1"))
    assert "erreur" not in etat
    partie.coup_du[-1] = {"coup_uci": "e1f1", "coup_san": "Kf1", "raison": "gaffe"}
    partie.dernier_coup_du = partie.coup_du[-1]
    session = {"partie": partie, "demo": None, "repetition": None}
    pgn = finales_launcher._construire_pgn_copie(session, "Coup fautif")
    assert "Il fallait Kf1" in pgn and "gaffe" in pgn
    game, board = _relire(pgn)
    assert board.fen() == partie.board.fen()
    premier_coup = game.variations[0]
    # Issue #518, partie C, point 7 : texte lisible hors d'AlChess —
    # « { Kf1 — Gaffe } » (ancien format, se lisait mal) devient
    # « { Il fallait Kf1 (gaffe) } ».
    assert premier_coup.comment == "Il fallait Kf1 (gaffe)"


# ── Aucun coup joué : rien à copier (bouton grisé côté écran) ───────────

def test_aucun_coup_rien_a_copier():
    partie = finale_partie.PartieFinale(
        "8/8/8/4k3/8/8/4K3/4R3 w - - 0 1", "blancs", False, _jamais_appele,
    )
    session = {"partie": partie, "demo": None, "repetition": None}
    assert finales_launcher._construire_pgn_copie(session, "Rien") is None


# ── Rechargement de page : la session (objet Python en mémoire process)
# ne change pas, seule la REQUÊTE change — un second appel redonne
# EXACTEMENT le même PGN (pas de recalcul qui diverge).

def test_rechargement_page_meme_pgn():
    partie = finale_partie.PartieFinale(
        "8/8/8/4k3/8/8/4K3/4R3 w - - 0 1", "blancs", False, _jamais_appele,
    )
    partie.jouer_coup_alain_seul(chess.Move.from_uci("e1d1"))
    session = {"partie": partie, "demo": None, "repetition": None}
    pgn1 = finales_launcher._construire_pgn_copie(session, "Titre")
    pgn2 = finales_launcher._construire_pgn_copie(session, "Titre")
    assert pgn1 == pgn2


# ── Câblage de l'action "finale_copier_pgn" (harnais _FakeBackend) ──────

class _FakeBackend(ihm_port._NullBackend):
    def __init__(self):
        super().__init__()
        self.events = []

    def get_action(self, timeout=0.0):
        try:
            return self.action_queue.get(timeout=timeout)
        except _queue.Empty:
            return None

    def send_event(self, event_type, data):
        self.events.append((event_type, data))


def test_action_finale_copier_pgn_emet_finale_pgn_copie():
    partie = finale_partie.PartieFinale(
        "8/8/8/4k3/8/8/4K3/4R3 w - - 0 1", "blancs", False, _jamais_appele,
    )
    partie.jouer_coup_alain_seul(chess.Move.from_uci("e1d1"))
    session = {"etape": "partie_libre", "partie": partie, "demo": None, "repetition": None}
    import threading
    ctx = {
        "session": session, "partie_lock": threading.Lock(), "vb": _FakeVb(),
        "indice": None, "entree": {"fen": partie.fen_depart, "camp_alain": "blancs"},
        "jouer_fn": _jamais_appele, "jouer_fn_adversaire": _jamais_appele,
        "juger_coup_fn": lambda fen, move: None, "lignes_demo": [], "ligne_pref": [None],
        "verdict_coord": None, "erreur_coord": None,
    }
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    try:
        finales_launcher._handle_finale_action(
            ctx, {"type": "finale_copier_pgn", "titre": "Tour contre roi"},
            threading.Event(), threading.Event(), threading.Event(),
        )
    finally:
        ihm_port.register_backend(ihm_port._NullBackend())
    pgn_events = [data for (etype, data) in backend.events if etype == "finale_pgn_copie"]
    assert len(pgn_events) == 1
    game, board = _relire(pgn_events[0]["pgn"])
    assert board.fen() == partie.board.fen()
    assert game.headers["Event"] == "Tour contre roi"


class _FakeVb:
    class kill_switch:
        @staticmethod
        def set():
            pass

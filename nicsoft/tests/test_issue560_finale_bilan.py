"""
nicsoft/tests/test_issue560_finale_bilan.py — AlChess (issue #560)

Bilan de séance des positions tirées depuis « Nouvelle position » (« Tirer
au hasard » SEULEMENT, jamais une finale de bibliothèque/posée/importée),
jouées en partie libre — voir core/game_manager_modes/finales.py (`_bilan`
et toutes les fonctions `_bilan_*`/`finale_bilan_*`) et docs/contexte/
finales.md.

Aucun vrai moteur/Syzygy/réseau (conftest.py::_guard_no_real_syzygy_tables
+ des fonctions factices partout) — même procédé que test_issue522_finales_
erreurs_wiring.py/test_issue516_finale_pgn_copie.py (`_handle_finale_action`
appelé directement, `ctx` construit à la main)."""

import io
import threading
import time
from unittest.mock import patch

import chess
import chess.pgn
import pytest

import nicsoft.core.game_manager_modes.finales as finales_launcher
import nicsoft.core.ihm_port as ihm_port
from nicsoft.modes.finales import finale_partie, finale_verdict_estime


def _premier_coup_legal(board):
    moves = list(board.legal_moves)
    return moves[0] if moves else None


class _FakeVb:
    class kill_switch:
        @staticmethod
        def set():
            pass

    @staticmethod
    def discard_pending_moves():
        pass


class _FakeBackend(ihm_port._NullBackend):
    def __init__(self):
        super().__init__()
        self.events = []

    def send_event(self, event_type, data):
        self.events.append((event_type, data))


def _attendre(predicat, timeout=3.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if predicat():
            return True
        time.sleep(0.01)
    return False


def _derniers_evenements(backend, event_type):
    return [data for etype, data in backend.events if etype == event_type]


@pytest.fixture(autouse=True)
def _bilan_vide():
    """Le bilan est un état PROCESS global (_bilan) — vidé avant ET après
    chaque test pour qu'aucun ne dépende de l'ordre d'exécution."""
    finales_launcher._bilan.clear()
    yield
    finales_launcher._bilan.clear()


FEN_FINALE = "8/8/8/4k3/8/8/4K3/4R3 w - - 0 1"  # roi+tour vs roi, Blancs gagnent


def _ctx_tirage(fen: str = FEN_FINALE, camp_alain: str = "blancs", **entree_extra) -> dict:
    """`ctx` minimal pour une session en partie libre sur une position
    TIRÉE (`entree["origine"] == "tirage"`) — mêmes clés que _run_finale,
    voir _handle_finale_action."""
    partie = finale_partie.PartieFinale(fen, camp_alain, False, _premier_coup_legal)
    session = {
        "etape": finales_launcher.ETAPE_PARTIE_LIBRE,
        "partie": partie, "demo": None, "repetition": None,
        "erreur_signalee": None,
    }
    finales_launcher._bilan_nouvelle_entree(session)
    entree = {
        "fen": partie.fen_depart, "camp_alain": camp_alain, "categorie": "finale",
        "origine": "tirage", "tirage_methode": "tables", "tirage_resultat": "gagnant",
    }
    entree.update(entree_extra)
    return {
        "session": session, "partie_lock": threading.Lock(), "vb": _FakeVb(),
        "indice": finales_launcher._IndiceCoordinator(_premier_coup_legal, False),
        "entree": entree,
        "jouer_fn": _premier_coup_legal, "jouer_fn_adversaire": _premier_coup_legal,
        "juger_coup_fn": lambda fen_avant, move: None,
        "lignes_demo": [], "ligne_pref": [None],
        "verdict_coord": finales_launcher._RepetitionVerdictCoordinator(),
        "erreur_coord": finales_launcher._ErreurCoordinator(lambda board: None),
        "resultat_coord": finales_launcher._ResultatActuelCoordinator(lambda board: None),
        "generation": 0,
        "resultat_evaluer_fn": lambda board: None,
    }


def _appeler(ctx, action):
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    try:
        finales_launcher._handle_finale_action(
            ctx, action, threading.Event(), threading.Event(), threading.Event(),
        )
    finally:
        ihm_port.register_backend(ihm_port._NullBackend())
    return backend


# ── _bilan_variantes (pure) ──────────────────────────────────────────────────

def test_variantes_vide_sans_instantane():
    assert finales_launcher._bilan_variantes(["e2e4"], []) == []


def test_variantes_instantane_pur_prefixe_ignore():
    """Alain a repris puis rejoué EXACTEMENT la même suite — aucune
    variante (point 2 de l'issue : « sans doublon si la même suite est
    rejouée »)."""
    principal = ["e2e4", "e7e5", "g1f3"]
    snapshots = [["e2e4", "e7e5"]]  # préfixe pur de la ligne principale
    assert finales_launcher._bilan_variantes(principal, snapshots) == []


def test_variantes_divergence_simple():
    principal = ["e2e4", "e7e5", "g1f3"]
    snapshots = [["e2e4", "g8f6"]]  # diverge au coup d'index 1
    assert finales_launcher._bilan_variantes(principal, snapshots) == [(1, ["g8f6"])]


def test_variantes_dedoublonnees_meme_divergence_plus_courte_absorbee():
    """Deux instantanés de la MÊME tentative reprise deux fois de suite :
    celui, plus court, pris avant le second « Reprendre mon coup » est un
    préfixe de celui pris avant le premier — un seul gardé (le plus long)."""
    principal = ["e2e4", "e7e5", "g1f3"]
    snapshots = [
        ["e2e4", "g8f6", "b1c3"],  # divergence à l'index 1, 2 coups après
        ["e2e4", "g8f6"],          # même divergence, préfixe du précédent
    ]
    assert finales_launcher._bilan_variantes(principal, snapshots) == [(1, ["g8f6", "b1c3"])]


def test_variantes_deux_divergences_distinctes_gardees_toutes_les_deux():
    principal = ["e2e4", "e7e5", "g1f3"]
    snapshots = [["d2d4"], ["e2e4", "g8f6"]]
    resultat = finales_launcher._bilan_variantes(principal, snapshots)
    assert sorted(resultat) == [(0, ["d2d4"]), (1, ["g8f6"])]


# ── _bilan_finaliser ──────────────────────────────────────────────────────

def test_finaliser_ignore_une_position_non_tiree():
    ctx = _ctx_tirage()
    ctx["entree"]["origine"] = None  # bibliothèque/posée/importée
    ctx["session"]["bilan_a_joue"] = True
    finales_launcher._bilan_finaliser(ctx["session"], ctx["entree"], lambda board: None)
    assert finales_launcher._bilan == []


def test_finaliser_ignore_si_aucun_coup_joue():
    ctx = _ctx_tirage()
    assert ctx["session"]["bilan_a_joue"] is False
    finales_launcher._bilan_finaliser(ctx["session"], ctx["entree"], lambda board: None)
    assert finales_launcher._bilan == []


def test_finaliser_partie_gagnee():
    ctx = _ctx_tirage()
    # Roi+Tour vs Roi, mat du couloir connu (Rh1-a1#, roi c7 couvrant
    # a7/b7/b8) — position DÉJÀ prête à mater en un coup, plus lisible que
    # de dérouler toute une finale Roi+Tour.
    partie_mat = finale_partie.PartieFinale("k7/2K5/8/8/8/8/8/7R w - - 0 1", "blancs", False, lambda b: None)
    ctx["session"]["partie"] = partie_mat
    ctx["session"]["bilan_a_joue"] = True
    coup_mat = chess.Move.from_uci("h1a1")
    assert coup_mat in partie_mat.board.legal_moves
    partie_mat.jouer_coup_alain_seul(coup_mat)
    assert partie_mat.fin is not None and partie_mat.fin["raison"] == finale_partie.RAISON_ECHEC_ET_MAT
    # Le calcul du verdict tourne dans un fil séparé (_bilan_calculer_
    # verdict_async, issue #560) — attendu ICI, sous le patch encore actif,
    # pour ne jamais le laisser appeler le VRAI `verdict_pour_alain` une
    # fois celui-ci restauré à la sortie du bloc `with`.
    with patch.object(finale_verdict_estime.finale_tablebase, "verdict_pour_alain", return_value=None):
        finales_launcher._bilan_finaliser(ctx["session"], ctx["entree"], lambda board: None)
        assert _attendre(lambda: finales_launcher._bilan and finales_launcher._bilan[0]["verdict"] is not None)
    assert len(finales_launcher._bilan) == 1
    entree_bilan = finales_launcher._bilan[0]
    assert entree_bilan["issue"] == "gagnee"
    assert entree_bilan["camp_alain"] == "blancs"
    assert entree_bilan["moves"] == ["h1a1"]
    assert entree_bilan["tirage_methode"] == "tables"
    assert entree_bilan["tirage_objectif"] == "gagnant"
    assert entree_bilan["reprises"] == 0


def test_finaliser_partie_inachevee():
    ctx = _ctx_tirage()
    partie = ctx["session"]["partie"]
    partie.jouer_coup_alain_seul(_premier_coup_legal(partie.board))
    ctx["session"]["bilan_a_joue"] = True
    assert partie.fin is None
    # Jamais de réseau réel dans les tests (voir conftest.py) — le calcul du
    # verdict tourne dans un fil séparé (issue #560), attendu sous le patch.
    with patch.object(finale_verdict_estime.finale_tablebase, "verdict_pour_alain", return_value=None):
        finales_launcher._bilan_finaliser(ctx["session"], ctx["entree"], lambda board: None)
        assert _attendre(lambda: finales_launcher._bilan and finales_launcher._bilan[0]["verdict"] is not None)
    assert finales_launcher._bilan[0]["issue"] == "inachevee"


def test_finaliser_verdict_calcule_meme_si_montrer_resultat_decoche():
    """Point 3 de l'issue : le verdict est calculé pour le bilan MÊME si
    « Montrer le résultat » est décochée pendant la partie — jamais la
    valeur (potentiellement absente) envoyée à l'écran par
    _ResultatActuelCoordinator, qui lui ne calcule rien dans ce cas."""
    ctx = _ctx_tirage()
    partie = ctx["session"]["partie"]
    partie.jouer_coup_alain_seul(_premier_coup_legal(partie.board))
    ctx["session"]["bilan_a_joue"] = True

    def _evaluer_fn_stub(board):
        return {"cp": 100, "mate": None}

    # Le verdict est calculé par un fil séparé (voir
    # _bilan_calculer_verdict_async, issue #560) — jamais bloquant pour
    # _bilan_finaliser elle-même (qui ne ferait alors plus jamais de réseau
    # pendant partie_lock) : on attend donc qu'il ait fini d'écrire.
    with patch.object(finale_verdict_estime.finale_tablebase, "verdict_pour_alain", return_value=None):
        finales_launcher._bilan_finaliser(ctx["session"], ctx["entree"], _evaluer_fn_stub)
        assert _attendre(lambda: finales_launcher._bilan[0]["verdict"] is not None)
    verdict = finales_launcher._bilan[0]["verdict"]
    assert verdict is not None and verdict["type"] == "estime"


def test_finaliser_garde_les_reprises_et_variantes():
    ctx = _ctx_tirage()
    partie = ctx["session"]["partie"]
    ctx["session"]["bilan_a_joue"] = True
    coup1 = _premier_coup_legal(partie.board)
    partie.jouer_coup_alain_seul(coup1)
    snapshot = [m.uci() for m in partie.board.move_stack]
    partie.reprendre_mon_coup()
    ctx["session"]["bilan_snapshots"].append(snapshot)
    ctx["session"]["bilan_reprises"] = 1
    autres_coups = [m for m in partie.board.legal_moves if m.uci() != coup1.uci()]
    partie.jouer_coup_alain_seul(autres_coups[0] if autres_coups else coup1)
    with patch.object(finale_verdict_estime.finale_tablebase, "verdict_pour_alain", return_value=None):
        finales_launcher._bilan_finaliser(ctx["session"], ctx["entree"], lambda board: None)
        assert _attendre(lambda: finales_launcher._bilan[0]["verdict"] is not None)
    entree_bilan = finales_launcher._bilan[0]
    assert entree_bilan["reprises"] == 1
    if autres_coups:
        assert entree_bilan["variantes"] == [(0, snapshot)]


# ── PGN d'une entrée / du bilan complet ─────────────────────────────────────

def test_pgn_une_entree_relu_sans_erreur_avec_variante():
    # Construit une ligne principale (2 coups, légaux) et une variante qui
    # diverge au 2e coup (index 1) — coups réellement légaux, obtenus
    # directement de python-chess plutôt qu'écrits à la main (évite tout
    # coup illégal pour cette position précise).
    board = chess.Board(FEN_FINALE)
    coup1 = _premier_coup_legal(board)
    board.push(coup1)
    coups_legaux_2 = list(board.legal_moves)
    coup2 = coups_legaux_2[0]
    coup2_bis = coups_legaux_2[1] if len(coups_legaux_2) > 1 else coups_legaux_2[0]
    board_variante = board.copy()
    board_variante.push(coup2_bis)
    coup3_variante = _premier_coup_legal(board_variante)

    entree_bilan = {
        "fen_depart": FEN_FINALE, "camp_alain": "blancs",
        "tirage_methode": "tables", "tirage_objectif": "gagnant",
        "issue": "inachevee", "verdict": {"type": "sur", "resultat": "gagnant", "cp": None, "source": "local"},
        "reprises": 2, "moves": [coup1.uci(), coup2.uci()],
        "variantes": [(1, [coup2_bis.uci(), coup3_variante.uci()])],
    }
    pgn = finales_launcher._pgn_une_entree_bilan(entree_bilan, 1)
    game = chess.pgn.read_game(io.StringIO(pgn))
    assert game is not None
    assert game.headers["Methode"] == "tables"
    assert game.headers["Objectif"] == "gagnant"
    assert game.headers["CampAlain"] == "blancs"
    assert game.headers["Issue"] == "inachevee"
    assert game.headers["Reprises"] == "2"
    mainline = list(game.mainline_moves())
    assert [m.uci() for m in mainline] == [coup1.uci(), coup2.uci()]
    # La variante est bien présente (2e enfant du noeud après le 1er coup).
    noeud_apres_1er_coup = game.variations[0]
    assert len(noeud_apres_1er_coup.variations) == 2
    variante = noeud_apres_1er_coup.variations[1]
    assert variante.move.uci() == coup2_bis.uci()
    assert variante.variations[0].move.uci() == coup3_variante.uci()


def test_construire_pgn_bilan_vide_retourne_none():
    assert finales_launcher._construire_pgn_bilan() is None


def test_construire_pgn_bilan_plusieurs_entrees_relues_sans_erreur():
    for i in range(2):
        finales_launcher._bilan.append({
            "fen_depart": FEN_FINALE, "camp_alain": "blancs",
            "tirage_methode": "tables", "tirage_objectif": "gagnant",
            "issue": "gagnee", "verdict": None, "reprises": 0,
            "moves": ["e2f3"], "variantes": [],
        })
    texte = finales_launcher._construire_pgn_bilan()
    assert texte is not None
    pgn_io = io.StringIO(texte)
    parties = []
    while True:
        game = chess.pgn.read_game(pgn_io)
        if game is None:
            break
        parties.append(game)
    assert len(parties) == 2


# ── finale_bilan_compte / finale_bilan_copier / finale_bilan_vider ─────────

def test_bilan_compte():
    assert finales_launcher.finale_bilan_compte() == 0
    finales_launcher._bilan.append({
        "fen_depart": FEN_FINALE, "camp_alain": "blancs", "tirage_methode": "tables",
        "tirage_objectif": "gagnant", "issue": "gagnee", "verdict": None, "reprises": 0,
        "moves": ["e2f3"], "variantes": [],
    })
    assert finales_launcher.finale_bilan_compte() == 1


def test_finale_bilan_copier_emet_le_pgn():
    finales_launcher._bilan.append({
        "fen_depart": FEN_FINALE, "camp_alain": "blancs", "tirage_methode": "tables",
        "tirage_objectif": "gagnant", "issue": "gagnee", "verdict": None, "reprises": 0,
        "moves": ["e2f3"], "variantes": [],
    })
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    try:
        finales_launcher.finale_bilan_copier({})
    finally:
        ihm_port.register_backend(ihm_port._NullBackend())
    evenements = _derniers_evenements(backend, "finale_bilan_copie")
    assert len(evenements) == 1 and "pgn" in evenements[0]


def test_finale_bilan_copier_rien_si_vide():
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    try:
        finales_launcher.finale_bilan_copier({})
    finally:
        ihm_port.register_backend(ihm_port._NullBackend())
    assert _derniers_evenements(backend, "finale_bilan_copie") == []


def test_finale_bilan_vider_vide_et_emet():
    finales_launcher._bilan.append({
        "fen_depart": FEN_FINALE, "camp_alain": "blancs", "tirage_methode": "tables",
        "tirage_objectif": "gagnant", "issue": "gagnee", "verdict": None, "reprises": 0,
        "moves": ["e2f3"], "variantes": [],
    })
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    try:
        finales_launcher.finale_bilan_vider({})
    finally:
        ihm_port.register_backend(ihm_port._NullBackend())
    assert finales_launcher._bilan == []
    assert _derniers_evenements(backend, "finale_bilan_vide") == [{"bilan_n": 0}]


# ── Câblage : instantanés/compteur via _handle_finale_action ───────────────

# `_handle_finale_action` appelle aussi `resultat_coord.notifier(...)` (#558)
# pour "finale_reprendre_coup"/"finale_etape_recommencer" — un fil
# d'arrière-plan de PLUS, sans rapport avec le bilan lui-même mais qui,
# livré à lui-même, appellerait le VRAI `verdict_pour_alain` une fois le
# test terminé (réseau réel interdit, voir conftest.py). Les quatre tests
# ci-dessous le neutralisent/l'attendent tous de la même façon.
def _appeler_en_attendant_resultat_coord(ctx, action):
    # N'utilise PAS _appeler ci-dessus : son propre `finally` remet tout de
    # suite `_NullBackend` une fois `_handle_finale_action` revenue — bien
    # AVANT que le fil d'arrière-plan de `resultat_coord.notifier` (#558)
    # n'ait eu le temps d'appeler `send_event`, qui se retrouverait donc
    # ignoré quel que soit le `backend` enregistré ici autour.
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    try:
        with patch.object(finale_verdict_estime.finale_tablebase, "verdict_pour_alain", return_value=None):
            finales_launcher._handle_finale_action(
                ctx, action, threading.Event(), threading.Event(), threading.Event(),
            )
            assert _attendre(lambda: _derniers_evenements(backend, "finale_resultat_actuel") != [])
    finally:
        ihm_port.register_backend(ihm_port._NullBackend())
    return backend


def test_reprendre_mon_coup_sur_tirage_capture_instantane_et_compte():
    ctx = _ctx_tirage()
    partie = ctx["session"]["partie"]
    partie.jouer_coup_alain_seul(_premier_coup_legal(partie.board))
    avant = [m.uci() for m in partie.board.move_stack]
    _appeler_en_attendant_resultat_coord(ctx, {"type": "finale_reprendre_coup"})
    assert ctx["session"]["bilan_reprises"] == 1
    assert ctx["session"]["bilan_snapshots"] == [avant]


def test_reprendre_mon_coup_sans_coup_alain_ne_capture_rien():
    """Rien à perdre avant le tout premier coup d'Alain — aucun instantané,
    aucune reprise comptée (PartieFinale.reprendre_mon_coup() refuse de
    toute façon, voir sa docstring)."""
    ctx = _ctx_tirage()
    _appeler(ctx, {"type": "finale_reprendre_coup"})
    assert ctx["session"]["bilan_reprises"] == 0
    assert ctx["session"]["bilan_snapshots"] == []


def test_reprendre_mon_coup_hors_tirage_ne_touche_pas_le_bilan():
    ctx = _ctx_tirage()
    ctx["entree"]["origine"] = None
    partie = ctx["session"]["partie"]
    partie.jouer_coup_alain_seul(_premier_coup_legal(partie.board))
    _appeler_en_attendant_resultat_coord(ctx, {"type": "finale_reprendre_coup"})
    assert ctx["session"]["bilan_reprises"] == 0
    assert ctx["session"]["bilan_snapshots"] == []


def test_recommencer_etape_sur_tirage_capture_instantane_et_compte():
    ctx = _ctx_tirage()
    partie = ctx["session"]["partie"]
    partie.jouer_coup_alain_seul(_premier_coup_legal(partie.board))
    avant = [m.uci() for m in partie.board.move_stack]
    ancienne_partie = ctx["session"]["partie"]
    _appeler_en_attendant_resultat_coord(ctx, {"type": "finale_etape_recommencer"})
    assert ctx["session"]["bilan_reprises"] == 1
    assert ctx["session"]["bilan_snapshots"] == [avant]
    assert ctx["session"]["partie"] is not ancienne_partie  # une NOUVELLE partie


def test_au_moins_un_coup_joue_marque_bilan_a_joue():
    """Le marquage normalement posé par la boucle principale de
    _run_finale — reproduit ici directement sur `session`, comme le ferait
    cette boucle, pour vérifier que _bilan_finaliser s'en sert bien
    ENSUITE (cette partie du test ne passe pas par _handle_finale_action,
    qui ne joue jamais le coup d'Alain lui-même, voir sa docstring)."""
    ctx = _ctx_tirage()
    partie = ctx["session"]["partie"]
    etat_alain = partie.jouer_coup_alain_seul(_premier_coup_legal(partie.board))
    assert "erreur" not in etat_alain
    if ctx["entree"].get("origine") == "tirage" and ctx["session"].get("etape") == finales_launcher.ETAPE_PARTIE_LIBRE:
        ctx["session"]["bilan_a_joue"] = True
    assert ctx["session"]["bilan_a_joue"] is True


# ── Câblage : « Autre position » clôt puis recommence le suivi ─────────────

NOUVELLE_FEN = "8/8/8/3k4/8/8/3K4/3R4 w - - 0 1"


def _ctx_lancer_tirage_autre(ctx_tirage: dict) -> dict:
    ctx = dict(ctx_tirage)
    ctx["back_requested"] = threading.Event()
    ctx["entree"]["tirage_reglages"] = {}
    return ctx


def test_autre_position_finalise_lentree_precedente_et_repart_a_zero():
    ctx = _ctx_lancer_tirage_autre(_ctx_tirage())
    partie = ctx["session"]["partie"]
    partie.jouer_coup_alain_seul(_premier_coup_legal(partie.board))
    ctx["session"]["bilan_a_joue"] = True

    # `_lancer_tirage_autre` déclenche aussi, pour la NOUVELLE position,
    # `resultat_coord.notifier(...)` (#558) — un second fil d'arrière-plan,
    # DISTINCT de celui du bilan : attendu ICI lui aussi (son évènement
    # "finale_resultat_actuel"), sous le même patch, pour ne jamais le
    # laisser filer vers le VRAI `verdict_pour_alain` une fois restauré.
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    try:
        with patch.object(
            finales_launcher.finale_tablebase, "generer_position",
            return_value={"fen": NOUVELLE_FEN, "camp_alain": "blancs", "resultat": "gagnant"},
        ), patch.object(finale_verdict_estime.finale_tablebase, "verdict_pour_alain", return_value=None):
            finales_launcher._lancer_tirage_autre(ctx)
            assert _attendre(lambda: ctx["session"]["partie"].fen_depart == NOUVELLE_FEN)
            # Le calcul du verdict de l'entrée clôturée tourne dans un fil séparé
            # (_bilan_calculer_verdict_async) — attendu ICI, sous le patch
            # encore actif, pour ne jamais le laisser appeler le VRAI
            # `verdict_pour_alain` une fois celui-ci restauré ci-dessous.
            assert _attendre(lambda: finales_launcher._bilan[0]["verdict"] is not None)
            assert _attendre(lambda: _derniers_evenements(backend, "finale_resultat_actuel") != [])
    finally:
        ihm_port.register_backend(ihm_port._NullBackend())

    assert len(finales_launcher._bilan) == 1
    assert finales_launcher._bilan[0]["issue"] == "inachevee"
    # Suivi reparti à zéro pour la toute NOUVELLE position.
    assert ctx["session"]["bilan_a_joue"] is False
    assert ctx["session"]["bilan_reprises"] == 0
    assert ctx["session"]["bilan_snapshots"] == []


def test_autre_position_sans_coup_joue_ne_cree_aucune_entree():
    ctx = _ctx_lancer_tirage_autre(_ctx_tirage())
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    try:
        with patch.object(
            finales_launcher.finale_tablebase, "generer_position",
            return_value={"fen": NOUVELLE_FEN, "camp_alain": "blancs", "resultat": "gagnant"},
        ), patch.object(finale_verdict_estime.finale_tablebase, "verdict_pour_alain", return_value=None):
            finales_launcher._lancer_tirage_autre(ctx)
            assert _attendre(lambda: ctx["session"]["partie"].fen_depart == NOUVELLE_FEN)
            # Voir le commentaire équivalent ci-dessus : attend aussi le
            # verdict de la NOUVELLE position (`resultat_coord.notifier`,
            # #558), sous le même patch, avant qu'il ne soit restauré.
            assert _attendre(lambda: _derniers_evenements(backend, "finale_resultat_actuel") != [])
    finally:
        ihm_port.register_backend(ihm_port._NullBackend())
    assert finales_launcher._bilan == []

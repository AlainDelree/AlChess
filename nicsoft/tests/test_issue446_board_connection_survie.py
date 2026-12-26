"""
nicsoft/tests/test_issue446_board_connection_survie.py — AlChess

Issue #446 : « Drill sans échiquier : le programme s'arrête net avec
"Can not connect to the chess board" ».

Cause exacte (voir rapport de clôture de l'issue) : NicLinkManager.__init__
(nicsoft/niclink/driver.py) lève SystemExit("board connection error.") —
pas une Exception normale — quand la connexion USB échoue. Plusieurs
lanceurs de mode entouraient déjà ce cas d'un `except SystemExit` dédié
(pedagogique.py, humain.py, lichess.py, alchess.py, explorer.py — ce
dernier allant jusqu'à retomber automatiquement en mode virtuel), mais
trois endroits ne l'interceptaient qu'avec un `except Exception` générique,
qui n'attrape PAS SystemExit (hérite de BaseException) :
- core/game_manager_modes/exercices.py : _run_exercice/_run_drill (chemin
  direct du bug signalé — Drill ET exercice sur une ligne seule/catalogue,
  même fonction) ;
- core/game_manager_modes/labo.py : _poll_board_fen_labo ;
- web/server.py : _reconnect_board (bouton "Connecter").

Ces trois chemins sont corrigés ici : les deux premiers (exercices.py) à
la manière d'explorer.py — bascule automatique en virtuel, jamais de
SystemExit qui s'échappe du fil daemon qui exécute le lanceur ; les deux
suivants (labo.py, server.py) attrapent désormais SystemExit comme
Exception pour ne plus jamais laisser le fil mourir en silence sans
journalisation cohérente / sans message à la page.

Aucun accès USB réel : `create_board` est systématiquement remplacé par
un double qui simule l'échec de connexion en levant SystemExit (jamais le
vrai hid_backend/driver.py). Pas d'écran Playwright ici — ces fonctions
sont les lanceurs appelés par les fils daemon eux-mêmes (pas de rendu
HTML), un test unitaire direct est donc le niveau pertinent (voir aussi
test_issue441_drill_titre.py, même procédé de double de backend).
"""
import queue

import chess
import pytest


# ── Doubles communs (même procédé que test_issue441_drill_titre.py) ─────────

class _RecordingBackend:
    """Backend ihm_port minimal — capture send_event(), implémente le
    strict nécessaire pour que _run_drill/_run_exercice tournent jusqu'au
    bout sans navigateur ni SocketIO réel."""

    def __init__(self):
        self.events = []
        self.action_queue = queue.Queue()
        self._app_state = "exercices"

    def send_event(self, event_type, data):
        self.events.append((event_type, data))

    def get_action(self, timeout=0.0):
        try:
            return self.action_queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def set_app_state(self, state, data=None):
        self._app_state = state

    def get_app_state(self):
        return self._app_state

    def set_raw_app_state(self, state):
        self._app_state = state

    def set_virtual_board(self, vb):
        pass


class _FakeSession:
    """Double de DrillSession/ExerciceSession — construit sans échiquier
    réel ni moteur, `run()` se termine immédiatement (succès), pour
    vérifier que _run_drill/_run_exercice vont bien jusqu'au bout une fois
    la bascule virtuelle faite."""
    instances = []

    def __init__(self, nl_inst, *a, **k):
        self.nl_inst = nl_inst
        self.board = chess.Board()
        self.ran = False
        self._engine = None
        self.human_color = chess.WHITE
        _FakeSession.instances.append(self)

    def run(self):
        self.ran = True

    def prime_first_line(self):
        """Double de DrillSession.prime_first_line (issue #499) — appelée
        par _run_drill AVANT l'envoi de "exercice_init" ; rien à tirer ici,
        ce double n'a pas de ligne réelle."""
        pass

    def _drill_progress(self):
        """Double de DrillSession._drill_progress (issue #519) — appelée
        par _run_drill juste après prime_first_line() pour joindre les
        compteurs à zéro à "exercice_init" ; ce double n'a pas de ligne
        réelle, renvoie un snapshot neutre."""
        return {"played": 0, "seen": 0, "total": 0}

    @property
    def human_color_str(self):
        return "white" if self.human_color == chess.WHITE else "black"


def _make_failing_create_board():
    """Double de create_board (board_adapter.py) : virtual=False échoue
    comme le ferait NicLinkManager.__init__ sans échiquier branché
    (SystemExit, jamais une Exception normale — driver.py) ; virtual=True
    réussit toujours (VirtualBoard réelle, aucun matériel)."""
    calls = []

    def _fake(virtual=False, logger_name="NicLink"):
        calls.append(virtual)
        if not virtual:
            raise SystemExit("board connection error.")
        from nicsoft.niclink.virtual_board import VirtualBoard
        return VirtualBoard()

    return _fake, calls


# ── 1. Drill sans échiquier connecté : bascule automatique en virtuel ───────

def test_run_drill_sans_echiquier_bascule_en_virtuel_sans_planter(monkeypatch):
    import nicsoft.core.game_manager_modes.exercices as drill_mod
    import nicsoft.modes.exercices.exercices as exercices_mod
    from nicsoft.core import ihm_port

    backend = _RecordingBackend()
    monkeypatch.setattr(ihm_port, "_backend", backend)

    fake_create_board, calls = _make_failing_create_board()
    monkeypatch.setattr(drill_mod, "create_board", fake_create_board)
    # virtual_mode à False : scénario du rapport — aucun échiquier branché,
    # mais le drapeau serveur n'a (pour une raison ou une autre, ex.
    # fenêtre de course décrite dans le rapport) pas été positionné à True.
    monkeypatch.setattr(drill_mod, "get_virtual_mode", lambda: False)

    lignes = [
        {"id": "l1", "nom": "Slave prépa 4.e3", "init": [], "line": [], "camp_suggere": "black"},
    ]
    monkeypatch.setattr(exercices_mod, "get_mes_lignes", lambda: lignes)
    _FakeSession.instances = []
    monkeypatch.setattr(exercices_mod, "DrillSession", _FakeSession)
    # Jamais de vrai moteur Stockfish — EngineManager échoue, déjà absorbé
    # par le except Exception existant (warning seulement).
    import nicsoft.engine.engine_manager as engine_mgr
    monkeypatch.setattr(engine_mgr, "EngineManager", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("pas de moteur en test")))

    drill_mod._exercice_running = False
    drill_mod._run_drill({"ligne_ids": ["l1"], "human_color": "black"})

    # Jamais de SystemExit remonté (la fonction retourne normalement,
    # sinon pytest l'aurait laissé remonter comme une erreur de test).
    assert calls == [False, True]  # essai physique, échec, puis repli virtuel
    assert len(_FakeSession.instances) == 1
    session = _FakeSession.instances[0]
    assert session.ran is True  # la session s'est bien déroulée jusqu'au bout
    from nicsoft.niclink.virtual_board import VirtualBoard
    assert isinstance(session.nl_inst, VirtualBoard)

    # Jamais de toast d'erreur affiché : la bascule est silencieuse, comme
    # pour l'Opening Explorer (explorer.py::explorer_load, même procédé).
    assert not any(t == "board_error" for t, _ in backend.events)
    # Retour à l'écran de sélection normal en fin de session.
    assert backend._app_state == "exercices"
    assert drill_mod._exercice_running is False


# ── 2. Exercice sur une ligne seule / catalogue : même chemin, même fix ─────

def test_run_exercice_ligne_seule_sans_echiquier_bascule_en_virtuel(monkeypatch):
    """_run_exercice est le même lanceur pour une ligne personnelle seule
    ET pour le catalogue Polyglot (ouverture_id cherché d'abord dans
    OUVERTURES, puis dans get_mes_lignes) — un seul test suffit pour les
    deux cas, le chemin de code est identique."""
    import nicsoft.core.game_manager_modes.exercices as ex_mod
    import nicsoft.modes.exercices.exercices as exercices_mod
    from nicsoft.core import ihm_port

    backend = _RecordingBackend()
    monkeypatch.setattr(ihm_port, "_backend", backend)

    fake_create_board, calls = _make_failing_create_board()
    monkeypatch.setattr(ex_mod, "create_board", fake_create_board)
    monkeypatch.setattr(ex_mod, "get_virtual_mode", lambda: False)

    ligne = {
        "id": "l1", "nom": "Slave prépa 4.e3", "init": [], "line": [],
        "camp_suggere": "black",
    }
    monkeypatch.setattr(exercices_mod, "OUVERTURES", [])
    monkeypatch.setattr(exercices_mod, "get_mes_lignes", lambda: [ligne])
    _FakeSession.instances = []
    monkeypatch.setattr(exercices_mod, "ExerciceSession", _FakeSession)
    import nicsoft.engine.engine_manager as engine_mgr
    monkeypatch.setattr(engine_mgr, "EngineManager", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("pas de moteur en test")))

    ex_mod._exercice_running = False
    ex_mod._run_exercice({"ouverture_id": "l1", "human_color": "black"})

    assert calls == [False, True]
    assert len(_FakeSession.instances) == 1
    assert _FakeSession.instances[0].ran is True
    from nicsoft.niclink.virtual_board import VirtualBoard
    assert isinstance(_FakeSession.instances[0].nl_inst, VirtualBoard)
    assert not any(t == "board_error" for t, _ in backend.events)
    assert ex_mod._exercice_running is False


# ── 3. Labo (poll physique) : échec de connexion n'arrête jamais le fil ─────

def test_poll_board_fen_labo_echec_connexion_ne_plante_pas(monkeypatch, caplog):
    """_poll_board_fen_labo n'a pas de repli virtuel (il n'est appelé que
    lorsque l'utilisateur a explicitement demandé l'échiquier physique) —
    mais un échec de connexion (SystemExit, driver.py) ne doit plus jamais
    s'échapper du fil : nl reste None, ce qui laisse _run_labo_session
    (labo_session.py) détecter l'absence après son délai d'attente et
    afficher lui-même le message à l'utilisateur (déjà en place, non
    modifié ici)."""
    import nicsoft.core.game_manager_modes.labo as labo_mod
    from nicsoft.core.game_manager_modes.state import get_nl_inst_ref, set_nl_inst_ref

    set_nl_inst_ref(None)

    def _fake_create_board(virtual=False, logger_name="NicLink"):
        assert virtual is False
        raise SystemExit("board connection error.")

    monkeypatch.setattr(labo_mod, "create_board", _fake_create_board)
    monkeypatch.setattr(labo_mod.web_server, "_app_state", "labo", raising=False)

    import logging
    caplog.set_level(logging.ERROR, logger="niclink.game_manager")

    labo_mod._poll_board_fen_labo()  # ne doit lever aucune exception

    assert get_nl_inst_ref() is None
    assert any("[LABO POLL] Erreur" in r.getMessage() for r in caplog.records)
    set_nl_inst_ref(None)


# ── 4. Bouton "Connecter" (server.py) : message clair, jamais de crash ──────

def test_reconnect_board_echec_connexion_affiche_message_et_ne_plante_pas(monkeypatch):
    from nicsoft.web import server
    from nicsoft.core.game_manager_modes.state import set_nl_inst_ref

    set_nl_inst_ref(None)
    events = []
    monkeypatch.setattr(server, "send_event", lambda t, d: events.append((t, d)))

    def _fake_create_board(virtual=False, logger_name="NicLink"):
        assert virtual is False
        raise SystemExit("board connection error.")

    import nicsoft.core.board_adapter as board_adapter
    monkeypatch.setattr(board_adapter, "create_board", _fake_create_board)

    server._reconnect_board()  # ne doit lever aucune exception

    assert events, "aucun évènement envoyé au navigateur après l'échec"
    event_type, data = events[-1]
    assert event_type == "board_error"
    assert "message" in data and data["message"]
    set_nl_inst_ref(None)

"""
nicsoft/tests/test_issue402_labo_connecting_apres_virtuel.py — AlChess

Issue #402 : après une session de laboratoire en mode virtuel (même sans
aucune action utilisateur), ouvrir le laboratoire en mode physique
restait bloqué sur l'écran « Connexion à l'échiquier… ».

Cause établie : `_nl_inst_ref` (référence globale d'échiquier courant,
nicsoft/core/game_manager_modes/state.py) n'était jamais réinitialisée à
la fin d'une session labo. `_run_labo_session` (labo_session.py) l'utilise
comme signal « l'échiquier est prêt » via une boucle d'attente
(`for _ in range(50): if get_nl_inst_ref() is not None: break`) — si cette
référence contient encore l'ancien échiquier (déjà déconnecté) au moment
où une NOUVELLE session labo démarre, la boucle d'attente réussit
immédiatement sur la MAUVAISE référence au lieu d'attendre le nouveau
plateau physique construit en parallèle par `_poll_board_fen_labo`. La
nouvelle session labo se retrouve alors liée à un échiquier mort : ses
lectures de position (`sync_from_physical`, `session.nl_inst.current_fen`)
reflètent l'ancien échiquier virtuel (resté en position initiale, d'où le
« 32 pièces » observé par Alain), jamais le vrai plateau physique.

Le second facteur aggravant (confirmé en lisant nicsoft/web/server.py::
on_action, cas "back_menu") est que le retour au menu change l'état
affiché IMMÉDIATEMENT, avant même que le fil de la session labo n'ait eu
le temps de se terminer et de nettoyer — un nouveau clic sur
« Laboratoire » peut donc déclencher launch_labo() alors que l'ancienne
session tourne encore. labo.py ne joignait jamais l'ancien fil avant de
démarrer un nouveau (contrairement à exercices.py::start_exercice/
start_drill, qui applique déjà ce garde-fou) — c'est ce qui laissait la
fenêtre de course grande ouverte.

Ces tests utilisent les fonctions RÉELLES de labo.py/labo_session.py (pas
de simulation du comportement) et l'état global réel (state.py,
ihm_port._NullBackend par défaut, sans serveur Flask) — seuls
`_make_labo_session` (évite un vrai moteur Stockfish) et `create_board`
(évite un vrai périphérique USB) sont substitués, même procédé que
nicsoft/tests/test_issue295_mode_cleanup.py.
"""
import threading
import time

import chess
import pytest

import nicsoft.core.game_manager_modes.labo as labo_launcher
import nicsoft.core.ihm_port as ihm_port
from nicsoft.core.game_manager_modes.state import (
    get_nl_inst_ref, set_nl_inst_ref, set_virtual_mode,
)


class _FakeNl:
    """Double minimal d'un échiquier connecté (virtuel ou physique)."""

    def __init__(self, tag, fen=chess.STARTING_BOARD_FEN):
        self.tag         = tag
        self.current_fen = fen
        self.disconnected = False

    def get_fen(self):
        return self.current_fen

    def turn_off_all_leds(self):
        pass

    def disconnect(self):
        self.disconnected = True

    def make_virtual_board_watcher(self, session):
        return threading.Thread(target=lambda: None, daemon=True)


class _FakeSession:
    """Double de LaboSession — capture le nl_inst reçu par _make_labo_session
    (c'est ce qui est au cœur du défaut : la session doit recevoir le BON
    échiquier, pas celui de la session précédente)."""

    def __init__(self, nl_inst, config):
        self.nl_inst       = nl_inst
        self.engine_label  = "Test"
        self.engine_color  = chess.BLACK
        self.active_turn   = "white"
        self._auto_on      = False
        self._engine_busy  = False
        self._running      = False
        self.board         = chess.Board()
        self.quit_called   = False

    def board_watcher(self):
        pass

    def sync_from_physical(self, *a, **kw):
        pass

    def _send_position(self, *a, **kw):
        pass

    def quit(self):
        self.quit_called = True


class _FakeBackend(ihm_port._NullBackend):
    """_NullBackend (par défaut hors serveur Flask réel) répond toujours
    None à get_action(), sans jamais consulter action_queue — insuffisant
    ici, où le test doit piloter _run_labo_session via de vraies actions
    (back_menu...) comme le ferait nicsoft/web/server.py::get_action en
    conditions réelles."""

    def get_action(self, timeout=0.0):
        import queue as _q
        try:
            return self.action_queue.get(timeout=timeout)
        except _q.Empty:
            return None


@pytest.fixture(autouse=True)
def _reset_labo_state():
    old_backend = ihm_port._backend
    ihm_port.register_backend(_FakeBackend())
    set_nl_inst_ref(None)
    set_virtual_mode(False)
    labo_launcher._labo_session_thread = None
    labo_launcher._labo_poll_thread    = None
    yield
    set_nl_inst_ref(None)
    set_virtual_mode(False)
    labo_launcher._labo_session_thread = None
    labo_launcher._labo_poll_thread    = None
    ihm_port.register_backend(old_backend)


def _attendre(predicat, timeout=5.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if predicat():
            return True
        time.sleep(0.02)
    return False


def _lancer_session_virtuelle(monkeypatch, sessions):
    def fake_make(nl_inst, config):
        s = _FakeSession(nl_inst, config)
        sessions.append(s)
        return s
    monkeypatch.setattr(labo_launcher, "_make_labo_session", fake_make)
    set_virtual_mode(True)
    labo_launcher.launch_labo()
    assert _attendre(lambda: len(sessions) >= 1), "la session virtuelle n'a jamais démarré"


def _retour_menu_et_attendre_fin(sessions, index=0):
    ihm_port.get_action_queue().put({"type": "back_menu"})
    assert _attendre(lambda: sessions[index].quit_called), (
        "la session labo ne s'est jamais arrêtée après la demande de retour au menu"
    )


# ── Cas principal (reproduit 3 fois par Alain) ──────────────────────────────

def test_labo_physique_apres_virtuel_sans_action_recoit_le_bon_plateau(monkeypatch):
    """Laboratoire virtuel, AUCUNE action, retour au menu, puis laboratoire
    physique (échiquier simulé) : la nouvelle session doit recevoir le
    plateau physique nouvellement connecté — jamais l'ancien échiquier
    virtuel, déjà déconnecté."""
    sessions = []
    _lancer_session_virtuelle(monkeypatch, sessions)
    ancien_plateau = get_nl_inst_ref()

    _retour_menu_et_attendre_fin(sessions)

    nouveau_plateau = _FakeNl("physique", fen="8/8/8/4k3/8/8/4K3/8")
    def fake_create_board(**kw):
        # Simule le temps réel d'ouverture USB — assez long pour exposer la
        # course si la référence globale n'est pas nettoyée entre les deux
        # sessions (voir docstring du module).
        time.sleep(0.3)
        return nouveau_plateau
    monkeypatch.setattr(labo_launcher, "create_board", fake_create_board)
    set_virtual_mode(False)

    labo_launcher.launch_labo()
    assert _attendre(lambda: len(sessions) >= 2, timeout=5.0), (
        "la seconde session labo (physique) n'a jamais démarré"
    )
    assert sessions[1].nl_inst is nouveau_plateau, (
        f"la session physique a reçu {sessions[1].nl_inst!r} au lieu du nouveau "
        "plateau physique réellement connecté — référence globale non réinitialisée "
        "entre deux sessions labo (issue #402)"
    )
    assert sessions[1].nl_inst is not ancien_plateau

    _retour_menu_et_attendre_fin(sessions, index=1)


# ── Variante : quelques actions avant le retour au menu ─────────────────────

def test_labo_physique_apres_virtuel_avec_actions_recoit_le_bon_plateau(monkeypatch):
    """Variante avec actions (Réinitialiser) avant le retour au menu —
    même garantie que le cas minimal."""
    sessions = []
    _lancer_session_virtuelle(monkeypatch, sessions)

    ihm_port.get_action_queue().put({
        "type": "labo_copy_to_board",
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
    })
    time.sleep(0.2)  # laisser _run_labo_session traiter l'action

    _retour_menu_et_attendre_fin(sessions)

    nouveau_plateau = _FakeNl("physique", fen="8/8/8/4k3/8/8/4K3/8")
    def fake_create_board(**kw):
        time.sleep(0.3)
        return nouveau_plateau
    monkeypatch.setattr(labo_launcher, "create_board", fake_create_board)
    set_virtual_mode(False)

    labo_launcher.launch_labo()
    assert _attendre(lambda: len(sessions) >= 2, timeout=5.0)
    assert sessions[1].nl_inst is nouveau_plateau

    _retour_menu_et_attendre_fin(sessions, index=1)


# ── Variante : Auto ON avant le retour au menu ──────────────────────────────

def test_labo_physique_apres_virtuel_avec_auto_on_recoit_le_bon_plateau(monkeypatch):
    """Variante avec « Auto ON » (moteur automatique) avant le retour au
    menu — même garantie que le cas minimal."""
    sessions = []
    _lancer_session_virtuelle(monkeypatch, sessions)

    ihm_port.get_action_queue().put({"type": "engine_auto", "value": True})
    time.sleep(0.3)  # laisser _run_labo_session traiter l'action

    _retour_menu_et_attendre_fin(sessions)

    nouveau_plateau = _FakeNl("physique", fen="8/8/8/4k3/8/8/4K3/8")
    def fake_create_board(**kw):
        time.sleep(0.3)
        return nouveau_plateau
    monkeypatch.setattr(labo_launcher, "create_board", fake_create_board)
    set_virtual_mode(False)

    labo_launcher.launch_labo()
    assert _attendre(lambda: len(sessions) >= 2, timeout=5.0)
    assert sessions[1].nl_inst is nouveau_plateau

    _retour_menu_et_attendre_fin(sessions, index=1)


# ── Variante : physique → virtuel → physique ────────────────────────────────

def test_labo_physique_virtuel_physique_recoit_toujours_le_bon_plateau(monkeypatch):
    """Enchaînement physique -> virtuel -> physique : chaque nouvelle
    session doit recevoir son propre échiquier, jamais celui de la
    précédente."""
    sessions = []
    def fake_make(nl_inst, config):
        s = _FakeSession(nl_inst, config)
        sessions.append(s)
        return s
    monkeypatch.setattr(labo_launcher, "_make_labo_session", fake_make)

    premier_plateau = _FakeNl("physique-1", fen="8/8/8/4k3/8/8/4K3/8")
    monkeypatch.setattr(labo_launcher, "create_board", lambda **kw: premier_plateau)
    set_virtual_mode(False)
    labo_launcher.launch_labo()
    assert _attendre(lambda: len(sessions) >= 1)
    assert sessions[0].nl_inst is premier_plateau
    _retour_menu_et_attendre_fin(sessions, index=0)

    set_virtual_mode(True)
    labo_launcher.launch_labo()
    assert _attendre(lambda: len(sessions) >= 2)
    virtuel = sessions[1].nl_inst
    assert virtuel is not premier_plateau
    _retour_menu_et_attendre_fin(sessions, index=1)

    second_plateau = _FakeNl("physique-2", fen="8/8/8/3k4/8/8/3K4/8")
    def fake_create_board(**kw):
        time.sleep(0.3)
        return second_plateau
    monkeypatch.setattr(labo_launcher, "create_board", fake_create_board)
    set_virtual_mode(False)
    labo_launcher.launch_labo()
    assert _attendre(lambda: len(sessions) >= 3, timeout=5.0)
    assert sessions[2].nl_inst is second_plateau
    assert sessions[2].nl_inst is not virtuel
    _retour_menu_et_attendre_fin(sessions, index=2)

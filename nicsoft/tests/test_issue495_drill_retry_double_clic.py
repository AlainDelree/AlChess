"""
nicsoft/tests/test_issue495_drill_retry_double_clic.py — AlChess

Issue #495 (suite de #493) : un second clic (ou plus) sur « Recommencer
cette ligne (non comptée) », avant tout coup du passage qui vient d'être
lancé par le 1er clic, ne doit PAS faire regagner son statut "compté" à une
ligne déjà non comptée. Avant le fix, chaque appel décidait seul avec
_line_pass_started() (toujours faux avant un coup) — le 2e clic perdait le
statut acquis par le 1er. _restart_same_line() est désormais le seul point
qui tranche (ExerciceSession._restart) : il écrit TOUJOURS `_uncounted_pass
or _line_pass_started()`, jamais `_line_pass_started()` seul.

Même pattern (_RecordingBackend + VirtualBoard + thread, isole_stats) que
test_issue493_drill_retry_non_compte.py.
"""
import queue
import threading
import time

import pytest

from nicsoft.core import ihm_port
from nicsoft.modes.exercices import stats as ex_stats
from nicsoft.modes.exercices.exercices import DrillSession
from nicsoft.niclink.virtual_board import VirtualBoard


@pytest.fixture
def isole_stats(tmp_path, monkeypatch):
    path = tmp_path / "mes_lignes_stats.json"
    monkeypatch.setattr(ex_stats, "STATS_JSON", path)
    return path


def _ligne(source, nom, line, camp="white", init=None):
    return {
        "id": source.replace(".pgn", ""), "eco": "", "nom": nom, "desc": "",
        "init": init or [], "line": line, "camp_suggere": camp, "book": "",
        "source": source,
    }


class _RecordingBackend(ihm_port._NullBackend):
    def __init__(self):
        super().__init__()
        self.events = []

    def send_event(self, event_type, data):
        self.events.append((event_type, data))

    def get_action(self, timeout=0.0):
        try:
            return self.action_queue.get(timeout=timeout)
        except queue.Empty:
            return None


@pytest.fixture
def backend(monkeypatch):
    b = _RecordingBackend()
    monkeypatch.setattr(ihm_port, "_backend", b)
    return b


def _run_and_wait(session):
    thread = threading.Thread(target=session.run, daemon=True)
    thread.start()
    return thread


def _abandon(backend, thread, timeout=3.0):
    backend.action_queue.put({"type": "exercice_back"})
    thread.join(timeout=timeout)
    assert not thread.is_alive(), "la session ne s'est pas terminée après exercice_back"


def _play_and_settle(nl_inst, uci, delay=0.3):
    nl_inst.post_move(uci)
    time.sleep(delay)


def _end_of_line_payloads(backend):
    return [d for e, d in backend.events if e == "exercice_end_of_line"]


def _retry_same_and_resync(backend, delay=0.3):
    """Un clic sur « Recommencer cette ligne (non comptée) » — en mode
    virtuel, _restart() re-sollicite _wait_initial_sync() ; la resynchro
    automatique est faite côté JS réel (app_exercices.js), simulée ici en
    reposant exercice_sync juste après, comme les tests #493."""
    backend.action_queue.put({"type": "exercice_retry_same"})
    time.sleep(delay)
    backend.action_queue.put({"type": "exercice_sync"})
    time.sleep(delay)


# ── Deux puis trois clics d'affilée avant tout coup : statut non compté
#    conservé, jamais regagné à "compté" ──────────────────────────────────

def test_deux_puis_trois_clics_gardent_le_statut_non_compte(isole_stats, backend):
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4", "e7e5"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white")
    session._pick_drill_line = lambda: ligne_a

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.5)  # 1er passage, terminé normalement (compté)
        assert _end_of_line_payloads(backend)[0]["bilan"]["uncounted"] is False

        # 1er clic : passage suivant marqué non compté (aucun coup encore joué).
        _retry_same_and_resync(backend)
        assert session._uncounted_pass is True

        # 2e clic consécutif, toujours avant le moindre coup de CE passage :
        # avant le fix #495, _line_pass_started() (faux ici) écrasait le
        # statut à "compté" — ne doit plus se reproduire.
        _retry_same_and_resync(backend)
        assert session._uncounted_pass is True

        # 3e clic consécutif : même garantie, quel que soit le nombre de clics.
        _retry_same_and_resync(backend)
        assert session._uncounted_pass is True

        _play_and_settle(session.nl_inst, "e2e4", 1.5)  # rejoue la ligne jusqu'au bout
    finally:
        _abandon(backend, thread)

    payloads = _end_of_line_payloads(backend)
    assert len(payloads) == 2
    assert payloads[1]["bilan"]["uncounted"] is True
    # Toujours un seul passage écrit (le tout premier) — aucune écriture
    # supplémentaire après les clics répétés et le 2e passage jusqu'au bout.
    assert session._stats.data["lines"]["a.pgn"]["played"] == 1


# ── Une ligne normale (jamais rendue non comptée) reste comptée après un clic,
#    même répété, tant qu'aucun coup n'a été joué ───────────────────────────

def test_ligne_normale_jamais_commencee_reste_comptee_apres_plusieurs_clics(isole_stats, backend):
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4", "e7e5"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white")
    session._pick_drill_line = lambda: ligne_a

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        time.sleep(0.5)  # écran d'attente / tour d'Alain avant le 1er coup
        assert session._uncounted_pass is False

        _retry_same_and_resync(backend)
        assert session._uncounted_pass is False

        _retry_same_and_resync(backend)
        assert session._uncounted_pass is False

        _play_and_settle(session.nl_inst, "e2e4", 1.5)
    finally:
        _abandon(backend, thread)

    payloads = _end_of_line_payloads(backend)
    assert payloads[0]["bilan"]["uncounted"] is False
    assert session._stats.data["lines"]["a.pgn"]["played"] == 1


# ── "Recommencer l'exercice" après plusieurs clics sur l'autre bouton :
#    la ligne suivante, nouvellement tirée, compte de nouveau ──────────────

def test_recommencer_exercice_apres_plusieurs_clics_retry_same_compte(isole_stats, backend):
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4", "e7e5"])
    ligne_b = _ligne("b.pgn", "Groupe", ["d2d4", "d7d5"])
    session = DrillSession(VirtualBoard(), [ligne_a, ligne_b], "white")
    picks = [ligne_a, ligne_b]
    calls = []

    def fake_pick():
        calls.append(1)
        return picks[len(calls) - 1]

    session._pick_drill_line = fake_pick

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        time.sleep(0.3)
        assert session._current_line_ligne is ligne_a
        _play_and_settle(session.nl_inst, "e2e4", 1.5)  # ligne_a terminée, comptée

        _retry_same_and_resync(backend)
        _retry_same_and_resync(backend)
        _retry_same_and_resync(backend)
        assert session._uncounted_pass is True
        assert session._current_line_ligne is ligne_a  # toujours aucun nouveau tirage

        backend.action_queue.put({"type": "exercice_retry"})  # bouton normal
        time.sleep(0.3)
        backend.action_queue.put({"type": "exercice_sync"})
        time.sleep(0.5)
        assert len(calls) == 2
        assert session._current_line_ligne is ligne_b
        assert session._uncounted_pass is False  # nouvelle ligne : compte de nouveau

        _play_and_settle(session.nl_inst, "d2d4", 1.5)
    finally:
        _abandon(backend, thread)

    assert session._stats.data["lines"]["b.pgn"]["played"] == 1
    assert session._stats.data["lines"]["a.pgn"]["played"] == 1

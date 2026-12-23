"""
nicsoft/tests/test_issue493_drill_retry_non_compte.py — AlChess

Issue #493 : Drill — bouton « Recommencer cette ligne (non comptée) ».
Relance EXACTEMENT la ligne tirée pour le passage en cours (jamais un
nouveau tirage, contrairement à « Recommencer l'exercice » /
exercice_retry) et n'écrit rien dans les statistiques persistées pour le(s)
passage(s) qui suivent, tant qu'un tirage normal n'a pas eu lieu
(DrillSession._reset_stats_passage_state(redraw=False),
ExerciceSession._restart(keep_line, uncounted), _finalize_line_stats).

Corrige aussi, au passage, un défaut préexistant de "exercice_retry" :
cliqué pendant l'attente du coup adverse (_wait_placement_adv), il mettait
fin à la session (self._running = False) au lieu de recommencer — même
procédé que les tests ci-dessous pour "exercice_retry_same".

Même pattern que test_issue491_drill_nom_ligne.py / test_exercices_stats.py
(_RecordingBackend + VirtualBoard + thread, isole_stats pour ne jamais
écrire dans le vrai fichier de statistiques).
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


def _wait_positions(backend):
    return [d for e, d in backend.events if e == "exercice_wait_position"]


# ── Même ligne relancée, jamais un nouveau tirage ───────────────────────────

def test_retry_same_ne_tire_pas_une_nouvelle_ligne(isole_stats, backend):
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4", "e7e5"])
    ligne_b = _ligne("b.pgn", "Groupe", ["d2d4", "d7d5"])
    session = DrillSession(VirtualBoard(), [ligne_a, ligne_b], "white")
    picks = [ligne_a, ligne_b]  # si un 2e tirage avait lieu, il sortirait ligne_b
    calls = []

    def fake_pick():
        calls.append(1)
        return picks[len(calls) - 1]

    session._pick_drill_line = fake_pick

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        time.sleep(0.3)  # laisser run() faire son 1er tirage (préambule)
        assert len(calls) == 1
        assert session._current_line_ligne is ligne_a
        _play_and_settle(session.nl_inst, "e2e4", 1.5)  # fin de ligne (+ réponse adverse e7e5)
        assert len(_end_of_line_payloads(backend)) == 1
        backend.action_queue.put({"type": "exercice_retry_same"})
        time.sleep(0.5)
        # La ligne suivie reste la même — aucun second tirage.
        assert len(calls) == 1
        assert session._current_line_ligne is ligne_a
        assert session._uncounted_pass is True
        _play_and_settle(session.nl_inst, "e2e4", 1.5)  # rejoue la MÊME ligne
    finally:
        _abandon(backend, thread)

    assert len(calls) == 1  # toujours aucun second tirage, même après la 2e fin de ligne


# ── Un passage recommencé terminé n'écrit rien ; le 1er reste compté ───────

def test_passage_recommence_termine_n_ecrit_rien_mais_le_premier_reste(isole_stats, backend):
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4", "e7e5"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white")
    session._pick_drill_line = lambda: ligne_a

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.5)  # 1er passage, terminé normalement
        payloads = _end_of_line_payloads(backend)
        assert len(payloads) == 1
        assert payloads[0]["bilan"]["uncounted"] is False
        lines_after_1er = dict(session._stats.data["lines"])
        positions_after_1er = dict(session._stats.data["positions"])
        assert lines_after_1er["a.pgn"]["played"] == 1

        backend.action_queue.put({"type": "exercice_retry_same"})
        time.sleep(0.3)
        # _restart() rappelle _wait_initial_sync() — simule la resynchro
        # automatique du mode virtuel (app_exercices.js côté client réel).
        backend.action_queue.put({"type": "exercice_sync"})
        time.sleep(0.5)
        _play_and_settle(session.nl_inst, "e2e4", 1.5)  # 2e passage, recommencé "non compté"
    finally:
        _abandon(backend, thread)

    payloads = _end_of_line_payloads(backend)
    assert len(payloads) == 2
    assert payloads[1]["bilan"]["uncounted"] is True
    # Rien n'a changé dans les statistiques persistées après le 2e passage.
    assert session._stats.data["lines"] == lines_after_1er
    assert session._stats.data["positions"] == positions_after_1er
    assert session._stats.data["lines"]["a.pgn"]["played"] == 1


# ── La ligne suivante, tirée par "Recommencer l'exercice", compte de nouveau ─

def test_apres_retry_normal_une_nouvelle_ligne_est_tiree_et_compte(isole_stats, backend):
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
        time.sleep(0.3)  # laisser run() faire son 1er tirage (préambule)
        assert len(calls) == 1
        assert session._current_line_ligne is ligne_a
        _play_and_settle(session.nl_inst, "e2e4", 1.5)  # ligne_a terminée, comptée
        backend.action_queue.put({"type": "exercice_retry_same"})
        time.sleep(0.5)
        assert session._uncounted_pass is True
        backend.action_queue.put({"type": "exercice_retry"})  # bouton normal : nouveau tirage
        time.sleep(0.3)
        # _restart() rappelle _wait_initial_sync() — simule la resynchro
        # automatique du mode virtuel (app_exercices.js côté client réel).
        backend.action_queue.put({"type": "exercice_sync"})
        time.sleep(0.5)
        assert len(calls) == 2
        assert session._current_line_ligne is ligne_b
        assert session._uncounted_pass is False
        _play_and_settle(session.nl_inst, "d2d4", 1.5)  # ligne_b jouée entièrement
    finally:
        _abandon(backend, thread)

    assert session._stats.data["lines"]["b.pgn"]["played"] == 1
    # ligne_a n'a jamais été rejouée dans ce test après son 1er passage —
    # son compteur reste donc à 1 (pas d'écriture supplémentaire par le
    # passage "non compté" intermédiaire).
    assert session._stats.data["lines"]["a.pgn"]["played"] == 1


# ── Bouton "non compté" sur l'écran d'attente d'une ligne NORMALE : no-op ──

def test_retry_same_avant_tout_coup_sur_ligne_normale_reste_compte(isole_stats, backend):
    """Point 5 de l'issue #493 : cliqué sur l'écran d'attente, avant tout
    coup, d'une ligne qui n'a pas encore commencé (jamais recommencée en
    "non compté" avant) — la ligne garde son statut normal."""
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4", "e7e5"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white")
    session._pick_drill_line = lambda: ligne_a

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        time.sleep(0.5)  # laisser la synchro initiale se terminer (écran d'attente)
        assert session._uncounted_pass is False
        # À ce stade, c'est déjà le tour d'Alain (1er coup) — le clic est
        # intercepté par _wait_human_move (watcher), pas _wait_initial_sync,
        # mais le résultat attendu est le même : aucun coup n'a encore été
        # joué dans ce passage (_line_pass_started() est faux), donc no-op.
        # _restart() re-sollicite _wait_initial_sync() : en mode virtuel la
        # resynchro automatique est faite côté JS (app_exercices.js) — on la
        # simule ici en reposant exercice_sync.
        backend.action_queue.put({"type": "exercice_retry_same"})
        time.sleep(0.3)
        backend.action_queue.put({"type": "exercice_sync"})
        time.sleep(0.5)
        # Avant le premier coup : no-op sur le statut compté.
        assert session._uncounted_pass is False
        _play_and_settle(session.nl_inst, "e2e4", 1.5)
    finally:
        _abandon(backend, thread)

    assert session._stats.data["lines"]["a.pgn"]["played"] == 1
    assert session._stats.data["lines"]["a.pgn"]["flawless"] == 1


# ── Recommencement pendant l'attente du coup adverse, pour les 2 boutons ──

def test_retry_pendant_attente_coup_adverse_recommence_normal(isole_stats, backend):
    """Issue #493, point 9 : avant le fix, "exercice_retry" pendant
    _wait_placement_adv mettait fin à la session (self._running = False)
    au lieu de recommencer — Alain se retrouvait renvoyé à la liste des
    exercices. Ici la ligne a 4 demi-coups, pour garder l'adversaire en
    attente de placement assez longtemps (pause virtuelle de 1s puis
    polling de _wait_placement_adv, voir VirtualBoard)."""
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4", "e7e5", "g1f3", "b8c6"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white")
    session._pick_drill_line = lambda: ligne_a

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        session.nl_inst.post_move("e2e4")
        time.sleep(0.3)  # coup humain traité, adversaire pousse e7e5 puis pause virtuelle (1s)
        backend.action_queue.put({"type": "exercice_retry"})
        time.sleep(1.5)  # laisser _wait_placement_adv consommer l'action puis recommencer

        assert thread.is_alive(), "la session ne doit plus s'arrêter sur ce recommencement (#493)"
        assert session._running is True
        waits = _wait_positions(backend)
        assert len(waits) >= 1, "un nouvel écran d'attente doit avoir été envoyé"
        assert len(session.board.move_stack) == 0, "position remise au départ de la ligne"

        _play_and_settle(session.nl_inst, "e2e4", 0.3)
    finally:
        _abandon(backend, thread)


def test_retry_same_pendant_attente_coup_adverse_recommence_non_compte(isole_stats, backend):
    """Même scénario que ci-dessus, avec le nouveau bouton "non compté"."""
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4", "e7e5", "g1f3", "b8c6"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white")
    session._pick_drill_line = lambda: ligne_a

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        session.nl_inst.post_move("e2e4")
        time.sleep(0.3)
        backend.action_queue.put({"type": "exercice_retry_same"})
        time.sleep(1.5)

        assert thread.is_alive(), "la session ne doit pas s'arrêter sur ce recommencement"
        assert session._running is True
        assert session._uncounted_pass is True
        assert len(session.board.move_stack) == 0
    finally:
        _abandon(backend, thread)

    # Le passage abandonné ensuite (exercice_back) ne laisse de toute façon
    # aucune trace (issue #448) — on vérifie juste qu'aucune ligne n'a été
    # comptée, cohérent avec l'absence d'écriture pendant un passage
    # "non compté" ET avec l'abandon.
    assert session._stats.data["lines"] == {}


# ── Recommencement après "Continuer avec Stockfish" ─────────────────────────

class _FakeEngine:
    """Moteur minimal — joue toujours le premier coup légal, déterministe."""

    def get_move(self, board, think_time=1.0):
        return next(iter(board.legal_moves))


def test_retry_same_apres_jeu_libre_reste_non_compte(isole_stats, backend):
    """Issue #493, point 6 : le bouton fonctionne aussi après "Continuer
    avec Stockfish", y compris en gardant l'indicateur "même ligne, non
    comptée" au travers du passage libre — sans le double tirage/double
    remise à zéro qu'un simple _restart() + run() aurait réintroduit
    (voir _play_line_loop)."""
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4", "e7e5"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white", engine=_FakeEngine())
    session._pick_drill_line = lambda: ligne_a

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.5)  # fin de ligne normale (comptée)
        assert session._stats.data["lines"]["a.pgn"]["played"] == 1

        backend.action_queue.put({"type": "exercice_continue"})
        time.sleep(0.5)  # entre en _run_free, moteur blanc... c'est aux Noirs de jouer

        backend.action_queue.put({"type": "exercice_retry_same"})
        time.sleep(1.0)

        assert thread.is_alive()
        assert session._running is True
        assert session._uncounted_pass is True
        assert len(session.board.move_stack) == 0, "position remise au départ de la ligne, pas celle du jeu libre"

        _play_and_settle(session.nl_inst, "e2e4", 1.5)  # rejoue la ligne, non comptée
    finally:
        _abandon(backend, thread)

    # Toujours un seul passage compté (le tout premier) malgré le passage
    # recommencé pendant/depuis le jeu libre.
    assert session._stats.data["lines"]["a.pgn"]["played"] == 1


# ── Bouton absent hors Drill : vérifié côté serveur par l'absence d'effet ──
# de redessin — ExerciceSession (ligne seule/catalogue) n'a pas de tirage à
# sauter ; la visibilité du bouton lui-même est garantie côté client par
# `_exIsDrill` (app_exercices.js, exercice_init) — voir le test e2e dédié.

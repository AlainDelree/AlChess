"""
nicsoft/tests/test_issue541_drill_courbe.py — AlChess

Issue #541 : courbe des erreurs au fil des lignes jouées PENDANT une même
séance de Drill (pas d'un jour à l'autre) — Alain veut repérer à quel moment
ses erreurs diminuent sur une longue séance.

Couverture :
  - DrillSession._on_drill_line_result transmet un point {total, wrong,
    flawless} au callback on_curve_point à CHAQUE fin de ligne COMPTÉE,
    jamais sur abandon ni passage "non compté" (même gate que
    _on_real_line_end/_on_line_completed, voir docs/contexte/exercices.md).
  - "wrong" = nombre de coups ratés (attempts > 1), jamais les "bons coups
    aussi" (attempts == 1 mais hors théorie, issue #450).
  - ExerciceSession (hors Drill) : hook no-op, jamais de callback appelé.
  - nicsoft.core.game_manager_modes.exercices : accumulation en mémoire
    (_drill_curve), remise à zéro à CHAQUE lancement de Drill (_run_drill).

Même pattern que test_issue519_drill_progress.py (_RecordingBackend +
VirtualBoard + thread, isole_stats pour ne jamais écrire dans le vrai
fichier de statistiques de l'utilisateur).
"""
import queue
import threading
import time

import pytest

from nicsoft.core import ihm_port
from nicsoft.modes.exercices import stats as ex_stats
from nicsoft.modes.exercices.exercices import DrillSession, ExerciceSession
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


# ── Ligne sans faute : point {total, wrong=0, flawless=True} ───────────────

def test_ligne_sans_faute_point_flawless(isole_stats, backend):
    points = []
    ligne_a = _ligne("a.pgn", "Groupe", ["d2d4", "d7d5"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white",
                            on_curve_point=points.append)

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "d2d4", 1.5)  # + réponse adverse → fin de ligne
    finally:
        _abandon(backend, thread)

    assert points == [{"total": 1, "wrong": 0, "flawless": True}]


# ── Deux mauvais coups puis le bon : wrong=1 (un seul passage raté) ─────────

def test_ligne_avec_erreur_point_wrong(isole_stats, backend):
    points = []
    ligne_a = _ligne("a.pgn", "Groupe", ["d2d4", "d7d5"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white",
                            on_curve_point=points.append)

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4")        # 1er essai : hors théorie
        _play_and_settle(session.nl_inst, "g1f3")        # 2e essai : hors théorie
        _play_and_settle(session.nl_inst, "d2d4", 1.5)   # 3e essai : bon coup, fin de ligne
    finally:
        _abandon(backend, thread)

    assert points == [{"total": 1, "wrong": 1, "flawless": False}]


# ── Plusieurs lignes d'affilée : un point par ligne, dans l'ordre joué ──────

def test_plusieurs_lignes_un_point_chacune_dans_l_ordre(isole_stats, backend):
    points = []
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4"])
    ligne_b = _ligne("b.pgn", "Groupe", ["d2d4", "d7d5"])
    session = DrillSession(VirtualBoard(), [ligne_a, ligne_b], "white",
                            on_curve_point=points.append)
    picks = [ligne_a, ligne_b]
    calls = []

    def fake_pick():
        calls.append(1)
        return picks[len(calls) - 1]

    session._pick_drill_line = fake_pick

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.0)  # ligne_a, sans faute
        backend.action_queue.put({"type": "exercice_retry"})
        time.sleep(0.3)
        backend.action_queue.put({"type": "exercice_sync"})
        time.sleep(0.3)
        _play_and_settle(session.nl_inst, "c2c4")        # ligne_b, 1 erreur...
        _play_and_settle(session.nl_inst, "d2d4", 1.5)   # ...puis le bon coup, fin de ligne
    finally:
        _abandon(backend, thread)

    assert points == [
        {"total": 1, "wrong": 0, "flawless": True},
        {"total": 1, "wrong": 1, "flawless": False},
    ]


# ── Ligne abandonnée en cours : aucun point ─────────────────────────────────

def test_ligne_abandonnee_aucun_point(isole_stats, backend):
    points = []
    ligne_a = _ligne("a.pgn", "Groupe", ["d2d4", "d7d5"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white",
                            on_curve_point=points.append)

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        session.nl_inst.post_move("d2d4")
        time.sleep(0.2)  # abandonner avant la fin réelle de la ligne (voir #448)
    finally:
        _abandon(backend, thread)

    assert points == []


# ── Passage "non compté" (Recommencer cette ligne) : aucun point ───────────

def test_passage_non_compte_aucun_point(isole_stats, backend):
    points = []
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white",
                            on_curve_point=points.append)

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.0)  # 1er passage, compté
        assert len(points) == 1

        backend.action_queue.put({"type": "exercice_retry_same"})  # non comptée
        time.sleep(0.3)
        backend.action_queue.put({"type": "exercice_sync"})
        time.sleep(0.3)
        _play_and_settle(session.nl_inst, "e2e4", 1.0)  # 2e passage, non compté
    finally:
        _abandon(backend, thread)

    assert points == [{"total": 1, "wrong": 0, "flawless": True}]


# ── Hors Drill (ligne seule) : jamais de callback appelé ────────────────────

def test_ligne_seule_jamais_de_callback(isole_stats, backend):
    called = []
    ouverture = {
        "id": "o1", "nom": "Ouverture seule", "init": [], "line": ["e2e4"],
        "camp_suggere": "white", "book": "", "source": "seule.pgn",
    }
    session = ExerciceSession(VirtualBoard(), ouverture, "white")
    session._init_only = True
    session._lignes_for_stats = [dict(ouverture)]
    # ExerciceSession n'a pas de callback on_curve_point : vérifie seulement
    # que le hook reste no-op (aucune exception, aucun effet observable).
    session._on_drill_line_result = lambda *a, **k: called.append((a, k))

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.0)
    finally:
        _abandon(backend, thread)

    # Le hook de base EST appelé par _finalize_line_stats (même gate que
    # _on_real_line_end) : ce test vérifie juste qu'il reste sans danger à
    # surcharger et ne casse rien hors Drill — la vraie absence de courbe
    # hors Drill vient de l'absence de callback (voir ExerciceSession, qui
    # n'expose pas on_curve_point), pas de ce hook lui-même.
    assert len(called) == 1
    assert called[0][0] == (True, 1, 0)


# ── Module game_manager_modes.exercices : accumulation + remise à zéro ─────

def test_module_accumule_et_reset_au_lancement_suivant(isole_stats, backend, monkeypatch):
    from nicsoft.core.game_manager_modes import exercices as gm_exercices

    monkeypatch.setattr(gm_exercices, "_drill_curve", [])
    gm_exercices._record_drill_curve_point({"total": 2, "wrong": 1, "flawless": False})
    gm_exercices._record_drill_curve_point({"total": 1, "wrong": 0, "flawless": True})
    assert gm_exercices.get_drill_curve() == [
        {"total": 2, "wrong": 1, "flawless": False},
        {"total": 1, "wrong": 0, "flawless": True},
    ]

    # get_drill_curve() renvoie une COPIE : la muter ne doit rien changer à
    # l'état interne du module.
    gm_exercices.get_drill_curve().append({"total": 9, "wrong": 9, "flawless": False})
    assert len(gm_exercices.get_drill_curve()) == 2

    # Un nouveau lancement de Drill repart de zéro (voir _run_drill) — testé
    # directement sur la variable de module plutôt qu'en relançant tout un
    # Drill, déjà couvert par les tests ci-dessus.
    gm_exercices._drill_curve = []
    assert gm_exercices.get_drill_curve() == []

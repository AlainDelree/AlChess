"""
nicsoft/tests/test_issue519_drill_progress.py — AlChess

Issue #519, point 3 : compteurs « Lignes jouées »/« Lignes vues au moins une
fois » pendant un Drill — propres à LA SESSION en cours (repartent de zéro à
chaque lancement, jamais lus depuis l'historique persisté de « Mes
statistiques »). Calculés côté serveur (DrillSession._drill_lines_played/
_drill_lines_seen/_drill_total_lines, DrillSession._on_line_completed/
_drill_progress), avec la même définition de « ligne terminée »/« non
comptée » que les statistiques existantes (ExerciceSession._finalize_line_stats
— voir docs/contexte/exercices.md) : le hook `_on_line_completed` est appelé
UNIQUEMENT depuis `_finalize_line_stats`, au même endroit que l'écriture
`ExerciceStats.record_line`, donc jamais sur abandon ni passage « non
compté », et jamais deux fois pour la même fin de ligne — les DEUX points
d'appel de `_finalize_line_stats` dans `_play_line_loop` (fin après un coup
d'Alain ou de l'adversaire) partagent ce même code.

Le snapshot {played, seen, total} est joint à "exercice_init" (à zéro — voir
nicsoft/core/game_manager_modes/exercices.py::_run_drill, hors périmètre de
ce fichier sans navigateur/serveur) et à "exercice_end_of_line" (après
chaque fin de ligne comptée) sous la clé "drill_progress" — jamais pour une
ligne seule/le catalogue (ExerciceSession._drill_progress() renvoie None,
jamais ajouté au payload).

Même pattern que test_issue491_drill_nom_ligne.py / test_issue493_drill_retry_non_compte.py
(_RecordingBackend + VirtualBoard + thread, isole_stats pour ne jamais
écrire dans le vrai fichier de statistiques de l'utilisateur).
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


def _end_of_line_payloads(backend):
    return [d for e, d in backend.events if e == "exercice_end_of_line"]


# ── Même ligne terminée deux fois : "jouées" compte 2, "vues" reste à 1 ─────

def test_meme_ligne_terminee_deux_fois(isole_stats, backend):
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4"])  # 1 seul groupe : tirage trivial
    session = DrillSession(VirtualBoard(), [ligne_a], "white")

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.0)  # 1ère fin de ligne
        payloads = _end_of_line_payloads(backend)
        assert len(payloads) == 1
        assert payloads[0]["drill_progress"] == {"played": 1, "seen": 1, "total": 1}

        backend.action_queue.put({"type": "exercice_retry"})  # tirage normal (recompte)
        time.sleep(0.3)
        backend.action_queue.put({"type": "exercice_sync"})  # resynchro virtuelle, cf. #493
        time.sleep(0.3)
        _play_and_settle(session.nl_inst, "e2e4", 1.0)  # 2e fin de la MÊME ligne
    finally:
        _abandon(backend, thread)

    payloads = _end_of_line_payloads(backend)
    assert len(payloads) == 2
    assert payloads[1]["drill_progress"] == {"played": 2, "seen": 1, "total": 1}


# ── Ligne abandonnée en cours : ne compte dans aucun des deux ──────────────

def test_ligne_abandonnee_ne_compte_pas(isole_stats, backend):
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4", "e7e5"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white")

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        session.nl_inst.post_move("e2e4")
        # Coup humain traité, l'adversaire pousse déjà e7e5 en interne puis
        # entame sa pause virtuelle (1s, voir _play_line_loop) — abandonner
        # bien AVANT cette pause ne laisse jamais le temps à
        # _finalize_line_stats (appelé seulement après _wait_placement_adv)
        # de s'exécuter.
        time.sleep(0.2)
    finally:
        _abandon(backend, thread)

    assert _end_of_line_payloads(backend) == []
    assert session._drill_lines_played == 0
    assert session._drill_lines_seen == set()


# ── Passage "non compté" (Recommencer cette ligne) : ne compte pas non plus ─

def test_passage_non_compte_ne_compte_pas(isole_stats, backend):
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white")

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.0)  # 1er passage, compté
        assert session._drill_lines_played == 1
        assert session._drill_lines_seen == {"a.pgn"}

        backend.action_queue.put({"type": "exercice_retry_same"})  # non comptée
        time.sleep(0.3)
        backend.action_queue.put({"type": "exercice_sync"})
        time.sleep(0.3)
        _play_and_settle(session.nl_inst, "e2e4", 1.0)  # 2e passage, non compté
    finally:
        _abandon(backend, thread)

    payloads = _end_of_line_payloads(backend)
    assert len(payloads) == 2
    assert payloads[1]["bilan"]["uncounted"] is True
    # Les compteurs n'ont pas bougé depuis le 1er passage.
    assert payloads[1]["drill_progress"] == {"played": 1, "seen": 1, "total": 1}
    assert session._drill_lines_played == 1


# ── Toutes les lignes vues : "seen" atteint "total" ─────────────────────────

def test_toutes_les_lignes_vues(isole_stats, backend):
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4"])
    ligne_b = _ligne("b.pgn", "Groupe", ["d2d4"])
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
        _play_and_settle(session.nl_inst, "e2e4", 1.0)  # ligne_a terminée
        backend.action_queue.put({"type": "exercice_retry"})
        time.sleep(0.3)
        backend.action_queue.put({"type": "exercice_sync"})
        time.sleep(0.3)
        _play_and_settle(session.nl_inst, "d2d4", 1.0)  # ligne_b terminée
    finally:
        _abandon(backend, thread)

    payloads = _end_of_line_payloads(backend)
    assert len(payloads) == 2
    assert payloads[1]["drill_progress"] == {"played": 2, "seen": 2, "total": 2}


# ── Fin après un coup d'Alain ET après un coup de l'adversaire : même résultat ─

def test_fin_apres_coup_alain_et_coup_adversaire_meme_comptage(isole_stats, backend):
    """ligne_a se termine sur le dernier coup d'Alain (1 seul demi-coup,
    humain) ; ligne_b se termine sur le dernier coup de l'adversaire (2
    demi-coups, le 2e joué par le livre) — les deux points d'appel de
    _finalize_line_stats dans _play_line_loop doivent incrémenter les
    compteurs de façon identique, sans doublon."""
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4"])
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
        _play_and_settle(session.nl_inst, "e2e4", 1.0)  # fin après coup HUMAIN
        payloads = _end_of_line_payloads(backend)
        assert payloads[-1]["drill_progress"] == {"played": 1, "seen": 1, "total": 2}

        backend.action_queue.put({"type": "exercice_retry"})
        time.sleep(0.3)
        backend.action_queue.put({"type": "exercice_sync"})
        time.sleep(0.3)
        _play_and_settle(session.nl_inst, "d2d4", 1.5)  # fin après coup ADVERSAIRE (d7d5)
    finally:
        _abandon(backend, thread)

    payloads = _end_of_line_payloads(backend)
    assert len(payloads) == 2
    assert payloads[1]["drill_progress"] == {"played": 2, "seen": 2, "total": 2}


# ── Un second Drill repart de zéro (nouvelle instance = nouveaux compteurs) ──

def test_second_drill_repart_de_zero(isole_stats, backend):
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4"])
    session1 = DrillSession(VirtualBoard(), [ligne_a], "white")

    backend.action_queue.put({"type": "exercice_sync"})
    thread1 = _run_and_wait(session1)
    try:
        _play_and_settle(session1.nl_inst, "e2e4", 1.0)
    finally:
        _abandon(backend, thread1)
    assert session1._drill_progress() == {"played": 1, "seen": 1, "total": 1}

    # Un nouveau Drill (nouvelle instance, même ligne persistée côté stats)
    # repart bien de zéro — les compteurs ne sont jamais lus depuis
    # l'historique de "Mes statistiques".
    session2 = DrillSession(VirtualBoard(), [ligne_a], "white")
    assert session2._drill_progress() == {"played": 0, "seen": 0, "total": 1}


# ── Hors Drill (ligne seule) : jamais de "drill_progress" ───────────────────

def test_ligne_seule_jamais_de_drill_progress(isole_stats, backend):
    ouverture = {
        "id": "o1", "nom": "Ouverture seule", "init": [], "line": ["e2e4"],
        "camp_suggere": "white", "book": "", "source": "seule.pgn",
    }
    session = ExerciceSession(VirtualBoard(), ouverture, "white")
    session._init_only = True
    session._lignes_for_stats = [dict(ouverture)]
    assert session._drill_progress() is None

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.0)
    finally:
        _abandon(backend, thread)

    payloads = _end_of_line_payloads(backend)
    assert len(payloads) == 1
    assert "drill_progress" not in payloads[0]


# ── "Continuer avec Stockfish" : ne change rien aux compteurs ───────────────

class _FakeEngine:
    """Moteur minimal — joue toujours le premier coup légal, déterministe."""

    def get_move(self, board, think_time=1.0):
        return next(iter(board.legal_moves))


def test_continuer_avec_stockfish_ne_change_rien(isole_stats, backend):
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white", engine=_FakeEngine())

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.0)  # fin de ligne normale (comptée)
        assert session._drill_progress() == {"played": 1, "seen": 1, "total": 1}

        backend.action_queue.put({"type": "exercice_continue"})
        time.sleep(0.5)  # entre en _run_free (jeu libre contre Stockfish)
        assert session._drill_progress() == {"played": 1, "seen": 1, "total": 1}
    finally:
        _abandon(backend, thread)

    assert session._drill_progress() == {"played": 1, "seen": 1, "total": 1}

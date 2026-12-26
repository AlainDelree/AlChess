"""
nicsoft/tests/test_issue521_drill_lignes_doublons.py — AlChess

Issue #521, point 3 : deux lignes personnelles SÉLECTIONNÉES pour le Drill
avec exactement les mêmes coups ("line"/"init" identiques, sources
différentes) sont toutes deux candidates au même instant pour
`ExerciceSession._lignes_for_stats` — `_finalize_line_stats`
(nicsoft/modes/exercices/exercices.py) les matche donc TOUTES LES DEUX sur
`played_ucis` à la fin d'UNE seule vraie ligne jouée. Avant ce correctif,
`_on_line_completed(key)` était appelé une fois PAR clé correspondante,
donc "Lignes jouées" (`DrillSession._drill_lines_played`) avançait de 2 au
lieu de 1 pour une seule fin de ligne réelle. Depuis ce correctif,
`_on_line_completed(keys)` reçoit la liste complète et n'incrémente
"played" qu'UNE fois, tout en ajoutant les 2 clés à "Lignes vues"
(`_drill_lines_seen`, qui dédoublonne par clé) — et les statistiques
PERSISTÉES de chacune des 2 lignes (`ExerciceStats.record_line`, un
"played"/"flawless" propre par clé "source") restent inchangées : chacune
est quand même enregistrée séparément, voir `test_les_deux_lignes_restent_
enregistrees_separement` ci-dessous.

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


def test_doublon_exact_ajoute_1_a_lignes_jouees_mais_2_a_lignes_vues(isole_stats, backend):
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4"])
    ligne_b = _ligne("b.pgn", "Groupe", ["e2e4"])  # doublon exact de ligne_a
    session = DrillSession(VirtualBoard(), [ligne_a, ligne_b], "white")
    session._pick_drill_line = lambda: ligne_a  # tirage déterministe

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.0)
    finally:
        _abandon(backend, thread)

    payloads = _end_of_line_payloads(backend)
    assert len(payloads) == 1
    # "played" = 1 (une seule vraie fin de ligne), "seen" = 2 (les 2 clés
    # dupliquées comptent bien comme vues) — jamais "played" == 2.
    assert payloads[0]["drill_progress"] == {"played": 1, "seen": 2, "total": 2}
    assert session._drill_lines_played == 1
    assert session._drill_lines_seen == {"a.pgn", "b.pgn"}


def test_les_deux_lignes_restent_enregistrees_separement(isole_stats, backend):
    """Les statistiques PERSISTÉES de chaque ligne (par clé "source") ne
    changent pas : le correctif ne touche que le compteur EN DIRECT de la
    session, jamais ExerciceStats.record_line (appelé pour CHAQUE clé
    correspondante, comme avant)."""
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4"])
    ligne_b = _ligne("b.pgn", "Groupe", ["e2e4"])
    session = DrillSession(VirtualBoard(), [ligne_a, ligne_b], "white")
    session._pick_drill_line = lambda: ligne_a

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.0)
    finally:
        _abandon(backend, thread)

    stats = ex_stats.ExerciceStats()
    assert stats.line_summary("a.pgn")["played"] == 1
    assert stats.line_summary("a.pgn")["flawless"] == 1
    assert stats.line_summary("b.pgn")["played"] == 1
    assert stats.line_summary("b.pgn")["flawless"] == 1

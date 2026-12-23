"""
nicsoft/tests/test_issue491_drill_nom_ligne.py — AlChess

Issue #491 : Drill — afficher le nom de la ligne jouée une fois qu'elle est
terminée. La ligne tirée pour le passage (DrillSession._current_line_ligne)
n'était jusqu'ici jamais communiquée au client : l'écran n'affichait que le
titre générique du Drill, et Alain ne savait jamais laquelle de ses lignes
cochées venait d'être jouée.

Le fix ajoute DrillSession._drill_line_source() (None sur ExerciceSession,
la clé "source" de la ligne tirée sur DrillSession), joint à l'évènement
"exercice_end_of_line" sous la clé "drill_line_source" — jamais à un autre
évènement, pour ne rien révéler pendant la ligne. Le nom complet (groupe +
numéro + description) est reconstruit côté client à partir du cache "Mes
lignes" déjà chargé (_exLigneLabel, app_exercices.js) — jamais recopié ici.

Ce fichier vérifie, sans interface ni matériel (même procédé que
test_issue456_drill_tirage_ligne.py — _RecordingBackend + VirtualBoard
+ thread) :
1. La clé est présente et correcte à la fin de ligne après un coup d'Alain.
2. La clé est présente et correcte à la fin de ligne après un coup de
   l'adversaire (livre).
3. Aucun évènement envoyé AVANT la fin de ligne ne porte "drill_line_source"
   (ni aucun champ permettant de deviner la ligne tirée).
4. Une ligne seule (ExerciceSession, hors Drill) n'envoie jamais cette clé.

Aucun test n'écrit dans le vrai fichier de statistiques de l'utilisateur
(fixture `isole_stats`, même pattern que test_issue456_drill_tirage_ligne.py).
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


def _ligne(source, nom, line, camp="white", init=None, desc=""):
    return {
        "id": source.replace(".pgn", ""), "eco": "", "nom": nom, "desc": desc,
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


def _end_of_line_payload(backend):
    fins = [d for e, d in backend.events if e == "exercice_end_of_line"]
    assert len(fins) == 1, "une seule fin de ligne attendue dans ce scénario"
    return fins[0]


# ── Fin après un coup d'Alain (dernier coup de la ligne joué par le joueur) ──

def test_drill_line_source_fin_apres_coup_alain(isole_stats, backend):
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4"])
    ligne_b = _ligne("b.pgn", "Groupe", ["e2e4", "e7e5"])
    session = DrillSession(VirtualBoard(), [ligne_a, ligne_b], "white")
    session._pick_drill_line = lambda: ligne_a  # tirage forcé, déterministe

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.0)  # seul coup de la ligne tirée → fin
    finally:
        _abandon(backend, thread)

    payload = _end_of_line_payload(backend)
    assert payload["drill_line_source"] == "a.pgn"


# ── Fin après un coup de l'adversaire (dernier coup de la ligne, livre) ─────

def test_drill_line_source_fin_apres_coup_adversaire(isole_stats, backend):
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4"])
    ligne_b = _ligne("b.pgn", "Groupe", ["e2e4", "e7e5"])
    session = DrillSession(VirtualBoard(), [ligne_a, ligne_b], "white")
    session._pick_drill_line = lambda: ligne_b  # tirage forcé, déterministe

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.5)  # + réponse adverse (e7e5) → fin
    finally:
        _abandon(backend, thread)

    payload = _end_of_line_payload(backend)
    assert payload["drill_line_source"] == "b.pgn"


# ── Rien n'est révélé avant la fin ───────────────────────────────────────────

def test_rien_envoye_avant_la_fin_de_ligne(isole_stats, backend):
    """Groupe à 2 lignes, la 2e ligne (2 demi-coups) laisse le temps
    d'observer un évènement intermédiaire (exercice_move_ok) avant la fin —
    aucun évènement avant exercice_end_of_line ne doit porter
    "drill_line_source", ni le nom/la source de la ligne sous quelque
    forme que ce soit."""
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4"])
    ligne_b = _ligne("b.pgn", "Groupe", ["e2e4", "e7e5"])
    session = DrillSession(VirtualBoard(), [ligne_a, ligne_b], "white")
    session._pick_drill_line = lambda: ligne_b

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.5)
    finally:
        _abandon(backend, thread)

    event_types_before_end = [e for e, _ in backend.events if e != "exercice_end_of_line"]
    assert "exercice_move_ok" in event_types_before_end, "le coup d'Alain doit bien avoir été traité"
    for event_type, data in backend.events:
        if event_type == "exercice_end_of_line":
            continue
        assert "drill_line_source" not in data
        assert "b.pgn" not in str(data)
        assert "a.pgn" not in str(data)


# ── Hors Drill : jamais de "drill_line_source" (comportement inchangé) ─────

def test_ligne_seule_jamais_de_drill_line_source(isole_stats, backend):
    ouverture = {
        "id": "o1", "nom": "Ouverture seule", "init": [], "line": ["e2e4"],
        "camp_suggere": "white", "book": "", "source": "seule.pgn",
    }
    session = ExerciceSession(VirtualBoard(), ouverture, "white")
    session._init_only = True
    session._lignes_for_stats = [dict(ouverture)]

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.0)
    finally:
        _abandon(backend, thread)

    payload = _end_of_line_payload(backend)
    assert "drill_line_source" not in payload

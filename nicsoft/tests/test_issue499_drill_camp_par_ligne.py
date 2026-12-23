"""
nicsoft/tests/test_issue499_drill_camp_par_ligne.py — AlChess

Issue #499 : Drill — quand la sélection mélange des lignes personnelles
jouées avec les Blancs et d'autres avec les Noirs, le camp du passage doit
suivre CELUI DE LA LIGNE TIRÉE (ligne["camp_suggere"]), jamais un camp fixé
une fois pour toute la session (DrillSession.human_color, avant cette
issue). Couvre :
  - le camp change d'un passage à l'autre selon la ligne tirée, dans les
    deux ordres (Noirs puis Blancs, Blancs puis Noirs) ;
  - « Recommencer l'exercice » (nouveau tirage) prend le camp de la
    nouvelle ligne ; « Recommencer cette ligne (non comptée) » garde le
    camp de la ligne en cours ;
  - « Continuer avec Stockfish » après un changement de camp utilise le
    camp de la ligne alors en cours, pas celui d'une ligne précédente ;
  - le champ "human_color" de "exercice_wait_position" (seule source
    transmise au client, voir app_exercices.js::_exApplyHumanColor) suit
    les mêmes changements.

Même pattern que test_issue493_drill_retry_non_compte.py (_RecordingBackend
+ VirtualBoard + thread, isole_stats pour ne jamais écrire dans le vrai
fichier de statistiques) — rien n'y est modifié.
"""
import queue
import threading
import time

import chess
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


def _ligne(source, nom, line, camp, init=None):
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


def _wait_positions(backend):
    return [d for e, d in backend.events if e == "exercice_wait_position"]


def _end_of_line_payloads(backend):
    return [d for e, d in backend.events if e == "exercice_end_of_line"]


# ── Deux lignes, camps opposés — l'ordre de tirage ne doit rien changer ─────

def _lignes_mixtes():
    ligne_noire = _ligne("noire.pgn", "Groupe", ["e2e4", "e7e5"], camp="black")
    ligne_blanche = _ligne("blanche.pgn", "Groupe", ["d2d4", "d7d5"], camp="white")
    return ligne_noire, ligne_blanche


def _force_picks(session, picks):
    calls = []

    def fake_pick():
        calls.append(1)
        return picks[len(calls) - 1]

    session._pick_drill_line = fake_pick
    return calls


def test_camp_noir_puis_blanc_apres_recommencer_exercice(isole_stats, backend):
    """Tirage imposé : ligne Noirs, puis (après "Recommencer l'exercice")
    ligne Blancs — le camp doit suivre, dans cet ordre."""
    ligne_noire, ligne_blanche = _lignes_mixtes()
    session = DrillSession(VirtualBoard(), [ligne_noire, ligne_blanche], "white")
    _force_picks(session, [ligne_noire, ligne_blanche])

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        time.sleep(1.5)  # laisser l'adversaire (Blancs, forcé par la ligne) jouer e2e4
        assert session.human_color == chess.BLACK
        assert _wait_positions(backend)[-1]["human_color"] == "black"
        _play_and_settle(session.nl_inst, "e7e5", 1.5)  # réponse d'Alain (Noirs) → fin de ligne
        assert len(_end_of_line_payloads(backend)) == 1

        backend.action_queue.put({"type": "exercice_retry"})
        time.sleep(0.3)
        backend.action_queue.put({"type": "exercice_sync"})
        time.sleep(0.5)
        assert session.human_color == chess.WHITE
        assert _wait_positions(backend)[-1]["human_color"] == "white"
        _play_and_settle(session.nl_inst, "d2d4", 1.5)  # Alain (Blancs) joue le 1er coup
    finally:
        _abandon(backend, thread)

    assert len(_end_of_line_payloads(backend)) == 2


def test_camp_blanc_puis_noir_apres_recommencer_exercice(isole_stats, backend):
    """Même test, ordre de tirage inversé : ligne Blancs, puis ligne Noirs."""
    ligne_noire, ligne_blanche = _lignes_mixtes()
    session = DrillSession(VirtualBoard(), [ligne_noire, ligne_blanche], "white")
    _force_picks(session, [ligne_blanche, ligne_noire])

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        time.sleep(0.3)
        assert session.human_color == chess.WHITE
        assert _wait_positions(backend)[-1]["human_color"] == "white"
        _play_and_settle(session.nl_inst, "d2d4", 1.5)  # Alain (Blancs) joue le 1er coup → fin de ligne
        assert len(_end_of_line_payloads(backend)) == 1

        backend.action_queue.put({"type": "exercice_retry"})
        time.sleep(0.3)
        backend.action_queue.put({"type": "exercice_sync"})
        time.sleep(1.5)  # laisser l'adversaire (Blancs, forcé) jouer e2e4
        assert session.human_color == chess.BLACK
        assert _wait_positions(backend)[-1]["human_color"] == "black"
        _play_and_settle(session.nl_inst, "e7e5", 1.5)  # réponse d'Alain (Noirs)
    finally:
        _abandon(backend, thread)

    assert len(_end_of_line_payloads(backend)) == 2


# ── "Recommencer cette ligne (non comptée)" garde la ligne ET son camp ─────

def test_retry_same_garde_le_camp_de_la_ligne_tiree(isole_stats, backend):
    ligne_noire, _ = _lignes_mixtes()
    session = DrillSession(VirtualBoard(), [ligne_noire], "white")
    session._pick_drill_line = lambda: ligne_noire

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        time.sleep(1.5)  # l'adversaire (Blancs, forcé) joue e2e4 — Alain (Noirs) attend son tour
        assert session.human_color == chess.BLACK

        backend.action_queue.put({"type": "exercice_retry_same"})
        time.sleep(0.3)
        backend.action_queue.put({"type": "exercice_sync"})
        time.sleep(1.5)
        # Même ligne, jamais un nouveau tirage — le camp ne peut donc pas
        # avoir changé (ici il n'y a qu'une seule ligne de toute façon, le
        # test vérifie surtout qu'aucun code ne le remet à une valeur par
        # défaut au passage de _restart(keep_line=True)).
        assert session._current_line_ligne is ligne_noire
        assert session.human_color == chess.BLACK
        assert _wait_positions(backend)[-1]["human_color"] == "black"
        assert session._uncounted_pass is True

        _play_and_settle(session.nl_inst, "e7e5", 1.5)
    finally:
        _abandon(backend, thread)


# ── "Continuer avec Stockfish" après un changement de camp ─────────────────

class _FakeEngine:
    """Moteur minimal — joue toujours le premier coup légal, déterministe
    (même double que test_issue493_drill_retry_non_compte.py)."""

    def get_move(self, board, think_time=1.0):
        return next(iter(board.legal_moves))


def test_continuer_stockfish_utilise_le_camp_de_la_ligne_courante(isole_stats, backend):
    """Après un changement de camp (ligne Blancs tirée puis, via
    "Recommencer l'exercice", ligne Noirs), "Continuer avec Stockfish" doit
    faire jouer le moteur pour les Blancs (camp de la ligne alors en cours,
    les Noirs), jamais retomber sur l'ancien camp (Blancs, celui de la 1re
    ligne ET valeur par défaut historique de DrillSession.human_color)."""
    ligne_noire, ligne_blanche = _lignes_mixtes()
    session = DrillSession(VirtualBoard(), [ligne_noire, ligne_blanche], "white",
                            engine=_FakeEngine())
    _force_picks(session, [ligne_blanche, ligne_noire])

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        time.sleep(0.3)
        assert session.human_color == chess.WHITE
        _play_and_settle(session.nl_inst, "d2d4", 1.5)  # Alain (Blancs) → fin de ligne blanche

        backend.action_queue.put({"type": "exercice_retry"})
        time.sleep(0.3)
        backend.action_queue.put({"type": "exercice_sync"})
        time.sleep(1.5)  # adversaire (Blancs, forcé par la ligne noire) joue e2e4
        assert session.human_color == chess.BLACK
        _play_and_settle(session.nl_inst, "e7e5", 1.5)  # Alain (Noirs) → fin de ligne noire
        assert session.human_color == chess.BLACK  # toujours le camp de la ligne noire

        backend.action_queue.put({"type": "exercice_continue"})
        # En jeu libre, c'est maintenant au moteur de jouer en 1er (les
        # Blancs) — Alain a les Noirs sur cette ligne, jamais l'inverse.
        time.sleep(1.5)

        adv   = [d for e, d in backend.events if e == "exercice_adv_move"]
        assert adv, "le moteur doit avoir joué automatiquement pour les Blancs"
        assert adv[-1]["color"] == "white", "le moteur doit jouer pour les Blancs, camp de la ligne courante"

        move_events_avant = len(backend.events)
        coup_noir = next(iter(session.board.legal_moves)).uci()
        _play_and_settle(session.nl_inst, coup_noir, 1.0)  # coup libre d'Alain (Noirs)
        moves = [d for e, d in backend.events[move_events_avant:] if e == "move"]
        assert moves and moves[0]["color"] == "black", "le coup libre d'Alain doit être attribué aux Noirs"
    finally:
        _abandon(backend, thread)


# ── "exercice_init" porte déjà le camp de la 1re ligne tirée ───────────────
# (évite un flash de l'ancien sens de l'échiquier, corrigé une fraction de
# seconde plus tard par "exercice_wait_position" — voir
# DrillSession.prime_first_line, appelée par _run_drill AVANT l'envoi de
# "exercice_init", game_manager_modes/exercices.py).

def test_exercice_init_porte_le_camp_de_la_1re_ligne_tiree(isole_stats, monkeypatch, tmp_path):
    import nicsoft.core.game_manager_modes.exercices as drill_mod
    import nicsoft.modes.exercices.exercices as exercices_mod
    import nicsoft.engine.engine_manager as engine_mgr_mod

    ligne_noire, ligne_blanche = _lignes_mixtes()
    monkeypatch.setattr(exercices_mod, "get_mes_lignes", lambda: [ligne_noire, ligne_blanche])
    monkeypatch.setattr(drill_mod, "DATA_DIR", tmp_path)
    monkeypatch.setattr(engine_mgr_mod, "find_stockfish", lambda: None)
    monkeypatch.setattr(
        engine_mgr_mod, "EngineManager",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("pas de moteur en test")),
    )
    # Tirage forcé sur la ligne Noirs — human_color envoyé par le client
    # ("white", calculé sur la 1re ligne cochée dans l'ordre d'affichage,
    # jamais garanti d'être la ligne noire ici) ne doit donc PAS se
    # retrouver dans "exercice_init".
    monkeypatch.setattr(exercices_mod.DrillSession, "_pick_drill_line", lambda self: ligne_noire)

    class _StopApresInit(Exception):
        pass

    def _raise_stop(self):
        raise _StopApresInit()

    monkeypatch.setattr(exercices_mod.DrillSession, "run", _raise_stop)

    backend2 = _RecordingBackend()
    monkeypatch.setattr(ihm_port, "_backend", backend2)
    monkeypatch.setattr(drill_mod, "create_board", lambda *a, **k: VirtualBoard())
    monkeypatch.setattr(drill_mod, "get_virtual_mode", lambda: True)

    drill_mod._exercice_running = False
    drill_mod._run_drill({"ligne_ids": ["noire", "blanche"], "human_color": "white"})

    event_types = [e for e, _ in backend2.events]
    assert "exercice_init" in event_types
    _, data = next(e for e in backend2.events if e[0] == "exercice_init")
    assert data["human_color"] == "black"
    assert data["ouverture"]["camp_suggere"] == "black"

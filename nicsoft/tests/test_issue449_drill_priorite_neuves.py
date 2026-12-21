"""
nicsoft/tests/test_issue449_drill_priorite_neuves.py — AlChess

Issue #449 : case indépendante « Jouer en priorité les lignes jamais
jouées » du Drill, aide « ? » (texte i18n) et remise à zéro d'une seule
ligne.

Règle testée (DrillSession._fork_weight / _prioritize_new) : une ligne qui
n'a encore jamais été terminée (ExerciceStats.line_ever_played) reçoit le
poids maximal _DRILL_PRIORITY_CAP, net (contrairement à la moyenne mobile de
la case « lignes ratées », issue #443) — dès qu'elle a été jouée une fois
(même avec des erreurs), elle retombe au poids normal 1.0. Une ligne
abandonnée (jamais finalisée, voir #448) reste "jamais jouée". Les deux
cases cochées ensemble ne s'additionnent pas : le poids retenu est le MAX
des deux scores.

Aucun test n'écrit dans le vrai fichier de statistiques de l'utilisateur :
STATS_JSON redirigé vers tmp_path (fixture `isole_stats`, même pattern que
test_exercices_stats.py / test_issue443_drill_priorite.py).
"""
import queue
import threading
import time

import chess
import pytest

from nicsoft.core import ihm_port
from nicsoft.modes.exercices import stats as ex_stats
from nicsoft.modes.exercices.exercices import DrillSession, ExerciceSession, _DRILL_PRIORITY_CAP
from nicsoft.niclink.virtual_board import VirtualBoard


@pytest.fixture
def isole_stats(tmp_path, monkeypatch):
    """Redirige STATS_JSON vers un fichier temporaire — jamais le vrai
    fichier de statistiques de l'utilisateur."""
    path = tmp_path / "mes_lignes_stats.json"
    monkeypatch.setattr(ex_stats, "STATS_JSON", path)
    return path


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


def _ligne(source, nom, line, camp="white", init=None):
    return {
        "id": source.replace(".pgn", ""), "eco": "", "nom": nom, "desc": "",
        "init": init or [], "line": line, "camp_suggere": camp, "book": "",
        "source": source,
    }


_LIGNE_A = _ligne("a.pgn", "Groupe A", ["d2d4", "d7d5", "c2c4"])
_LIGNE_B = _ligne("b.pgn", "Groupe B", ["d2d4", "g8f6", "c2c4"])


def _board_after_d4():
    board = chess.Board()
    board.push(chess.Move.from_uci("d2d4"))
    return board


def _make_drill(lignes, prioritize_missed=False, prioritize_new=True):
    session = DrillSession(VirtualBoard(), lignes, "white",
                            prioritize_missed=prioritize_missed, prioritize_new=prioritize_new)
    session._stats = ex_stats.ExerciceStats.load()
    return session


# ── ExerciceStats.line_ever_played ──────────────────────────────────────────

def test_line_ever_played_faux_si_jamais_enregistree(isole_stats):
    es = ex_stats.ExerciceStats.load()
    assert es.line_ever_played("a.pgn") is False


def test_line_ever_played_vrai_apres_record_line(isole_stats):
    es = ex_stats.ExerciceStats.load()
    es.record_line("a.pgn", "Groupe A", True, 10)
    assert es.line_ever_played("a.pgn") is True


def test_line_ever_played_redevient_faux_apres_reset(isole_stats):
    es = ex_stats.ExerciceStats.load()
    es.record_line("a.pgn", "Groupe A", True, 10)
    assert es.line_ever_played("a.pgn") is True
    es.reset({"a.pgn"})
    assert es.line_ever_played("a.pgn") is False


# ── Poids « lignes jamais jouées » (pur, _fork_weight) ──────────────────────

def test_ligne_jamais_jouee_recoit_le_poids_maximal(isole_stats):
    session = _make_drill([_LIGNE_A, _LIGNE_B])
    session._stats.record_line("b.pgn", "Groupe B", True, 10)  # b.pgn déjà jouée, pas a.pgn
    board = _board_after_d4()

    poids_a = session._fork_weight(board, chess.Move.from_uci("d7d5"))
    poids_b = session._fork_weight(board, chess.Move.from_uci("g8f6"))

    assert poids_a == pytest.approx(_DRILL_PRIORITY_CAP)
    assert poids_b == pytest.approx(1.0)


def test_ligne_redevient_normale_apres_une_partie_terminee(isole_stats):
    session = _make_drill([_LIGNE_A, _LIGNE_B])
    board = _board_after_d4()
    assert session._fork_weight(board, chess.Move.from_uci("d7d5")) == pytest.approx(_DRILL_PRIORITY_CAP)

    session._stats.record_line("a.pgn", "Groupe A", True, 10)

    assert session._fork_weight(board, chess.Move.from_uci("d7d5")) == pytest.approx(1.0)


def test_case_decochee_tirage_egal_meme_pour_une_ligne_neuve(isole_stats):
    session = _make_drill([_LIGNE_A, _LIGNE_B], prioritize_new=False)
    board = _board_after_d4()
    assert session._fork_weight(board, chess.Move.from_uci("d7d5")) == pytest.approx(1.0)
    assert session._fork_weight(board, chess.Move.from_uci("g8f6")) == pytest.approx(1.0)


# ── Combinaison des deux cases (max, pas de somme) ──────────────────────────

def test_deux_cases_cochees_ligne_neuve_pese_comme_ligne_tres_ratee(isole_stats):
    """b.pgn jamais jouée (case "neuves") ; a.pgn très ratée récemment
    (case "ratées") — les deux doivent atteindre le MÊME plafond, jamais
    plus (pas de cumul des deux scores)."""
    session = _make_drill([_LIGNE_A, _LIGNE_B], prioritize_missed=True, prioritize_new=True)
    board = _board_after_d4()
    pos_key_a = ex_stats.position_key(_apply(board, "d7d5"))
    for _ in range(50):
        session._stats.record_passage(pos_key_a, ["d2d4"], "c2c4", ["e2e4"], ["a.pgn"])
    session._stats.record_line("a.pgn", "Groupe A", True, 10)  # a.pgn jouée → "neuve" ne s'applique plus

    poids_a = session._fork_weight(board, chess.Move.from_uci("d7d5"))  # très ratée
    poids_b = session._fork_weight(board, chess.Move.from_uci("g8f6"))  # jamais jouée

    assert poids_a < _DRILL_PRIORITY_CAP          # moyenne mobile, asymptote jamais atteinte
    assert poids_a > _DRILL_PRIORITY_CAP - 0.1
    assert poids_b == pytest.approx(_DRILL_PRIORITY_CAP)  # poids net, jamais au-delà


def _apply(board, uci):
    b = board.copy()
    b.push(chess.Move.from_uci(uci))
    return b


# ── Intégration : abandon ne compte jamais comme "jouée" ────────────────────

def _run_and_wait(session, backend):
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


def test_ligne_abandonnee_reste_jamais_jouee(isole_stats, backend):
    """Une ligne abandonnée avant sa fin (jamais finalisée, issue #448) ne
    doit jamais être comptée "jouée" pour la case « lignes jamais jouées » —
    elle garde donc le poids maximal au prochain Drill."""
    ligne = _ligne("l1.pgn", "Test", ["d2d4", "d7d5", "c2c4"])
    session = ExerciceSession(VirtualBoard(), ligne, "white", 1)
    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session, backend)
    try:
        _play_and_settle(session.nl_inst, "d2d4")  # correct, mais ligne pas terminée
    finally:
        _abandon(backend, thread)

    assert session._stats.line_ever_played("l1.pgn") is False


# ── Handler socketio exercice_stats_reset scope="line" ──────────────────────

def test_handler_exercice_stats_reset_scope_line_ne_touche_pas_les_autres(isole_stats, monkeypatch):
    import nicsoft.web.server as server

    captured = []
    monkeypatch.setattr(server, "emit", lambda event, data: captured.append((event, data)))
    monkeypatch.setattr(
        "nicsoft.modes.exercices.exercices.get_mes_lignes",
        lambda: [_ligne("a.pgn", "Groupe A", ["d2d4"]), _ligne("b.pgn", "Groupe A", ["e2e4"])],
    )
    es = ex_stats.ExerciceStats.load()
    es.record_line("a.pgn", "Groupe A", True, 10)
    es.record_line("b.pgn", "Groupe A", True, 20)

    server.on_exercice_stats_reset({"scope": "line", "source": "a.pgn", "locale": "fr"})

    event, data = captured[-1]
    assert event == "exercice_bilan_data"
    group = data["groups"][0]
    sources = {l["source"]: l for l in group["lines"]}
    assert "a.pgn" not in sources       # remise à zéro : plus terminée sur cette période
    assert "b.pgn" in sources           # jamais touchée
    assert sources["b.pgn"]["played"] == 1

    es_reloaded = ex_stats.ExerciceStats.load()
    assert es_reloaded.line_ever_played("a.pgn") is False
    assert es_reloaded.line_ever_played("b.pgn") is True
    assert es_reloaded.data["reset_at"] is None  # remise à zéro partielle : date globale inchangée


def test_reset_ligne_puis_groupe_n_affecte_jamais_les_autres(isole_stats):
    """Remise à zéro d'une ligne (groupe A), puis du groupe B tout entier :
    la 2e ligne du groupe A (jamais touchée par aucune des deux opérations)
    garde ses statistiques intactes — aucune des deux remises à zéro
    partielles ne modifie non plus `reset_at` (réservé à la remise à zéro
    TOTALE)."""
    es = ex_stats.ExerciceStats.load()
    es.record_line("a1.pgn", "Groupe A", True, 10)
    es.record_line("a2.pgn", "Groupe A", True, 15)
    es.record_line("b1.pgn", "Groupe B", True, 20)

    es.reset({"a1.pgn"})
    assert es.line_ever_played("a1.pgn") is False
    assert es.line_ever_played("a2.pgn") is True
    assert es.line_ever_played("b1.pgn") is True

    es.reset({"b1.pgn"})
    assert es.line_ever_played("b1.pgn") is False
    assert es.line_ever_played("a2.pgn") is True   # jamais touchée par les 2 remises à zéro
    assert es.data["reset_at"] is None

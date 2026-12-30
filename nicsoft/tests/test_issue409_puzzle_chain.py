"""
nicsoft/tests/test_issue409_puzzle_chain.py — AlChess

Issue #409 : enchaîner une série par thème puis une série par phase de jeu
(milieu de partie), avec un seul bilan commun, sans limite de temps.

Même esprit que test_issue387_lichess_puzzle_session.py : mode virtuel
(jamais d'échiquier physique à simuler), faux client Lichess, jamais de
réseau réel. `_PuzzleSessionTracker` supportait déjà une LISTE de séries
(voir son commentaire, prévu dès #387) — cette issue ajoute l'avancée
entre séries (`advance_series`/`is_series_complete`/`has_next_series`) et
la composition fixe « thème puis phase milieu de partie »
(`_build_chained_puzzle_session`), sans toucher au comportement d'une
séance à une seule série (voir test_issue387_lichess_puzzle_session.py,
inchangé, et les assertions de compatibilité ci-dessous)."""

import queue
import threading
import time

import chess
import pytest

import nicsoft.core.game_manager_modes.lichess as lichess_launcher
import nicsoft.modes.lichess.puzzle_game as puzzle_game_mod
from nicsoft.core.game_manager_modes.lichess import (
    PUZZLE_CHAIN_DEFAULT_COUNT,
    PUZZLE_CHAIN_MAX_COUNT,
    PUZZLE_CHAIN_MIN_COUNT,
    _build_chained_puzzle_session,
    _build_puzzle_session,
    _PuzzleSeriesSpec,
    _PuzzleSessionTracker,
    _resolve_chain_series_count,
)


def _wait_until(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def _start_driver(func):
    import traceback
    errors = []

    def _wrapped():
        try:
            func()
        except BaseException:  # noqa: BLE001 — capturé pour le fil principal
            errors.append(traceback.format_exc())

    t = threading.Thread(target=_wrapped, daemon=True)
    t.start()
    return t, errors


class _FakeGame:
    def __init__(self, outcome, puzzle_id="pzl1", rating=1500, duration_s=1.0, rating_diff=None,
                 rating_after=None):
        self.outcome = outcome
        self.puzzle_id = puzzle_id
        self.rating = rating
        self.duration_s = duration_s
        self.rating_diff = rating_diff
        self.rating_after = rating_after
        # Issue #520, partie B : lus par record() pour un problème RATÉ
        # (bilan de fin de séance) — défauts neutres, sans effet sur ces
        # tests d'enchaînement de séries, qui ne portent pas sur ces champs.
        self.themes = []
        self.solver_color = "white"
        self._fail_point_fen = None
        self._fail_move_san = None
        self._fail_remaining_sans = []


class _FakeGameLog:
    def __init__(self, *a, **k):
        pass

    def state_change(self, *a, **k):
        pass

    def exception(self, *a, **k):
        pass

    def close(self):
        pass


def _make_recorder(monkeypatch, patch_launcher_get_action=False):
    events = []
    actions = queue.Queue()

    def fake_send_event(event_type, data):
        events.append((event_type, data))

    def fake_get_action(timeout=0.0):
        try:
            return actions.get(timeout=timeout)
        except queue.Empty:
            return None

    monkeypatch.setattr(puzzle_game_mod, "send_event", fake_send_event)
    monkeypatch.setattr(puzzle_game_mod, "get_action", fake_get_action)
    if patch_launcher_get_action:
        monkeypatch.setattr(lichess_launcher, "get_action", fake_get_action)
    return events, actions


def _events_of(events, etype):
    return [d for t, d in events if t == etype]


def _puzzle(solution, fen=None, puzzle_id="pzl1", rating=1500, themes=None):
    fen = fen or chess.Board().fen()
    return {
        "puzzle_id": puzzle_id,
        "rating": rating,
        "themes": themes or ["fork"],
        "solution": list(solution),
        "fen": fen,
        "setup_fen": fen,
        "opponent_first_move": None,
        "game_id": "g1",
        "rated": True,
        "players": [],
    }


# ── _PuzzleSessionTracker — enchaînement, unités pures ──────────────────────

def test_une_seule_serie_has_next_series_toujours_faux():
    tracker = _PuzzleSessionTracker([_PuzzleSeriesSpec("", 2)])
    assert tracker.has_next_series() is False
    assert tracker.current_series_number == 1
    assert tracker.series_count == 1


def test_deux_series_avancee_sans_bilan_intermediaire():
    tracker = _PuzzleSessionTracker([
        _PuzzleSeriesSpec("fork", 2, series_type="theme"),
        _PuzzleSeriesSpec("middlegame", 3, series_type="phase"),
    ])
    assert tracker.series_count == 2
    assert tracker.current_series_number == 1
    assert tracker.current_theme == "fork"
    assert tracker.total == 5  # somme des deux séries

    tracker.record(_FakeGame("solved"))
    assert tracker.is_series_complete() is False
    assert tracker.is_complete() is False

    tracker.record(_FakeGame("failed"))
    # Série 1 (2 problèmes) terminée, mais la séance ENTIÈRE ne l'est pas
    # encore (il reste la série 2) — jamais de bilan à ce stade.
    assert tracker.is_series_complete() is True
    assert tracker.has_next_series() is True
    assert tracker.is_complete() is False

    tracker.advance_series()
    assert tracker.series_index == 1
    assert tracker.completed_in_series == 0
    assert tracker.current_series_number == 2
    assert tracker.current_theme == "middlegame"
    assert tracker.current_series_type == "phase"
    # Les totaux cumulés ne sont jamais réinitialisés par advance_series().
    assert tracker.completed == 2
    assert tracker.solved == 1
    assert tracker.failed == 1

    for _ in range(3):
        assert tracker.is_complete() is False
        tracker.record(_FakeGame("solved"))
    assert tracker.is_series_complete() is True
    assert tracker.has_next_series() is False
    assert tracker.is_complete() is True


def test_is_session_final_puzzle_seulement_dernier_probleme_derniere_serie():
    tracker = _PuzzleSessionTracker([
        _PuzzleSeriesSpec("fork", 1, series_type="theme"),
        _PuzzleSeriesSpec("middlegame", 2, series_type="phase"),
    ])
    # Un seul problème dans la série 1 : c'est déjà le dernier DE LA SÉRIE,
    # mais pas de toute la séance (il reste la série 2).
    assert tracker.is_session_final_puzzle() is False
    tracker.record(_FakeGame("solved"))
    tracker.advance_series()
    # Série 2, 1er problème sur 2 : pas encore le dernier.
    assert tracker.is_session_final_puzzle() is False
    tracker.record(_FakeGame("solved"))
    # Série 2, sur le point de jouer le 2e et dernier problème.
    assert tracker.is_session_final_puzzle() is True


def test_summary_payload_series_breakdown_detail_par_serie():
    tracker = _PuzzleSessionTracker([
        _PuzzleSeriesSpec("fork", 2, series_type="theme"),
        _PuzzleSeriesSpec("middlegame", 1, series_type="phase"),
    ])
    tracker.record(_FakeGame("solved"))
    tracker.record(_FakeGame("failed"))
    tracker.advance_series()
    tracker.record(_FakeGame("solved"))

    payload = tracker.summary_payload()
    assert payload["completed"] == 3
    assert payload["solved"] == 2
    assert payload["failed"] == 1
    assert payload["series_breakdown"] == [
        {"theme": "fork", "series_type": "theme", "completed": 2, "solved": 1, "failed": 1},
        {"theme": "middlegame", "series_type": "phase", "completed": 1, "solved": 1, "failed": 0},
    ]
    # Rétrocompatibilité : series_angle reste l'angle de la 1ère série.
    assert payload["series_angle"] == "fork"


def test_summary_payload_une_seule_serie_breakdown_longueur_1():
    """Une séance simple (comme avant cette issue) a un `series_breakdown`
    d'une seule entrée — jamais affiché en détail par l'écran de bilan
    (voir app.js, condition `length > 1`), mais toujours présent et
    cohérent avec les totaux."""
    tracker = _PuzzleSessionTracker([_PuzzleSeriesSpec("", 3)])
    tracker.record(_FakeGame("solved"))
    payload = tracker.summary_payload()
    assert len(payload["series_breakdown"]) == 1
    assert payload["series_breakdown"][0]["completed"] == 1


# ── _build_chained_puzzle_session / _resolve_chain_series_count ────────────

def test_build_chained_session_valeurs_par_defaut():
    session = _build_chained_puzzle_session({})
    assert session.series_count == 2
    assert session.series[0].series_type == "theme"
    assert session.series[0].theme == ""  # thème absent -> mélange, jamais d'erreur
    assert session.series[0].count == PUZZLE_CHAIN_DEFAULT_COUNT
    assert session.series[1].series_type == "phase"
    assert session.series[1].theme == "middlegame"
    assert session.series[1].count == PUZZLE_CHAIN_DEFAULT_COUNT


def test_build_chained_session_theme_et_tailles_personnalisees():
    session = _build_chained_puzzle_session({
        "lichess_puzzle_theme": "fork",
        "lichess_puzzle_chain_theme_count": 7,
        "lichess_puzzle_chain_phase_count": 12,
    })
    assert session.series[0].theme == "fork"
    assert session.series[0].count == 7
    assert session.series[1].count == 12


def test_build_chained_session_theme_invalide_replie_sur_melange():
    session = _build_chained_puzzle_session({"lichess_puzzle_theme": "pas_un_vrai_theme"})
    assert session.series[0].theme == ""


@pytest.mark.parametrize("raw,expected", [
    (0, PUZZLE_CHAIN_MIN_COUNT),      # minimum 1, jamais 0 (pas de "sans limite" en enchaînement)
    (-5, PUZZLE_CHAIN_MIN_COUNT),
    (1, 1),
    (50, PUZZLE_CHAIN_MAX_COUNT),
    (999, PUZZLE_CHAIN_MAX_COUNT),    # maximum borné (issue #409 : "cohérent avec les données disponibles")
    ("abc", PUZZLE_CHAIN_DEFAULT_COUNT),
    (None, PUZZLE_CHAIN_DEFAULT_COUNT),
])
def test_resolve_chain_series_count_bornes(raw, expected):
    cfg = {"k": raw} if raw is not None else {}
    assert _resolve_chain_series_count(cfg, "k") == expected


def test_build_puzzle_session_chain_disabled_comportement_simple_inchange(monkeypatch):
    """L'enchaînement désactivé (comportement par défaut, config.json
    absent) retombe EXACTEMENT sur le comportement d'une séance simple
    d'avant cette issue — voir test_issue387_lichess_puzzle_session.py."""
    monkeypatch.setattr(lichess_launcher, "load_config", lambda: {})
    session = _build_puzzle_session()
    assert session.series_count == 1
    assert session.total == 25


def test_build_puzzle_session_chain_enabled_delegue(monkeypatch):
    monkeypatch.setattr(lichess_launcher, "load_config", lambda: {
        "lichess_puzzle_chain_enabled": True,
        "lichess_puzzle_chain_theme_count": 3,
        "lichess_puzzle_chain_phase_count": 4,
    })
    session = _build_puzzle_session()
    assert session.series_count == 2
    assert session.total == 7
    assert session.series[0].series_type == "theme"
    assert session.series[1].series_type == "phase"


# ── Intégration bout en bout (mode virtuel) ─────────────────────────────────

def _setup_chain_launch(monkeypatch, sent_states, events, actions, theme_count=1, phase_count=1,
                         puzzles=None):
    monkeypatch.setattr(lichess_launcher, "set_app_state", lambda state, data=None: sent_states.append((state, data)))
    monkeypatch.setattr(lichess_launcher, "load_config", lambda: {
        "lichess_token": "lip_test_token",
        "lichess_puzzle_chain_enabled": True,
        "lichess_puzzle_theme": "fork",
        "lichess_puzzle_chain_theme_count": theme_count,
        "lichess_puzzle_chain_phase_count": phase_count,
    })
    monkeypatch.setattr(lichess_launcher, "check_board_presence_silent", lambda: None)

    import nicsoft.modes.lichess.client as lichess_client
    monkeypatch.setattr(lichess_client, "test_token", lambda token: {
        "status": "ok", "has_puzzle_read": True, "has_puzzle_write": True,
    })

    puzzles = puzzles or []
    served = {"n": 0, "angles": []}

    import nicsoft.modes.lichess.puzzle_client as puzzle_client_mod

    def fake_get_next_puzzle(token, difficulty=None, angle=None):
        served["angles"].append(angle)
        idx = served["n"]
        served["n"] += 1
        if idx >= len(puzzles):
            return {"status": "network_error"}
        return {"status": "ok", **puzzles[idx]}

    monkeypatch.setattr(puzzle_client_mod, "get_next_puzzle", fake_get_next_puzzle)

    def fake_submit(token, puzzle_id, win, rated=True):
        return {"status": "ok", "rating_diff": 5 if win else -3, "new_rating": 1505 if win else 1497}

    monkeypatch.setattr(puzzle_game_mod, "submit_puzzle_result", fake_submit)

    import nicsoft.modes.lichess.game_log as game_log_mod
    monkeypatch.setattr(game_log_mod, "GameLog", _FakeGameLog)

    lichess_launcher.web_server._app_state = "config_lichess_puzzle"
    return served


def test_enchainement_theme_puis_phase_un_seul_bilan_commun(monkeypatch):
    """Scénario principal de l'issue : une série "fork" (1 problème) puis
    une série "middlegame" (1 problème), enchaînées sans jamais repasser
    par le menu, un seul bilan à la fin — jamais un bilan après la
    série 1."""
    events, actions = _make_recorder(monkeypatch, patch_launcher_get_action=True)
    sent_states = []
    puzzle1 = _puzzle(["e2e4"], puzzle_id="pzl_theme", rating=1500)
    puzzle2 = _puzzle(["d2d4"], puzzle_id="pzl_phase", rating=1510)
    served = _setup_chain_launch(monkeypatch, sent_states, events, actions,
                                  theme_count=1, phase_count=1, puzzles=[puzzle1, puzzle2])

    def _drive():
        # Problème 1 (série 1 : thème "fork").
        assert _wait_until(lambda: lichess_launcher.web_server._app_state == "lichess_puzzle_playing")
        assert _wait_until(lambda: _events_of(events, "lichess_puzzle_your_turn"))
        actions.put({"type": "lichess_puzzle_virtual_move", "from": "e2", "to": "e4"})
        assert _wait_until(lambda: any(
            r.get("win") is True for r in _events_of(events, "lichess_puzzle_result")
        ))
        time.sleep(0.1)  # course bénigne, voir test_issue387 pour le même motif
        actions.put({"type": "lichess_puzzle_next"})
        # Doit enchaîner DIRECTEMENT sur le problème de la série 2, sans
        # bilan intermédiaire ni retour au menu.
        assert _wait_until(lambda: served["n"] >= 2)
        assert not any(s == "lichess_puzzle_session_summary" for s, _ in sent_states)
        assert _wait_until(lambda: len(_events_of(events, "lichess_puzzle_your_turn")) >= 2)
        actions.put({"type": "lichess_puzzle_virtual_move", "from": "d2", "to": "d4"})
        assert _wait_until(lambda: any(
            r.get("win") is True for r in _events_of(events, "lichess_puzzle_result")
        ))
        time.sleep(0.1)
        actions.put({"type": "lichess_puzzle_next"})
        assert _wait_until(lambda: any(s == "lichess_puzzle_session_summary" for s, _ in sent_states))
        actions.put({"type": "back_menu"})

    launcher_thread = threading.Thread(
        target=lambda: lichess_launcher.launch_lichess_puzzle({"player": "Alain", "puzzle_mode": "virtual"}),
        daemon=True,
    )
    driver, errors = _start_driver(_drive)
    launcher_thread.start()
    try:
        launcher_thread.join(timeout=5.0)
    finally:
        driver.join(timeout=1.0)
        lichess_launcher.web_server._app_state = "menu"

    assert not errors, errors
    assert not launcher_thread.is_alive()
    assert served["n"] == 2
    assert served["angles"] == ["fork", "middlegame"]

    playing_states = [d for s, d in sent_states if s == "lichess_puzzle_playing"]
    assert len(playing_states) == 2
    # Compteur PAR SÉRIE (issue #409) — repart à 1 pour la série 2.
    assert [d["puzzle_index"] for d in playing_states] == [1, 1]
    assert [d["puzzle_total"] for d in playing_states] == [1, 1]
    assert [d["series_number"] for d in playing_states] == [1, 2]
    assert [d["series_count"] for d in playing_states] == [2, 2]
    # Position/indicateur de fin à l'échelle de TOUTE la séance.
    assert [d["session_position"] for d in playing_states] == [1, 2]
    assert [d["session_final"] for d in playing_states] == [False, True]
    assert [d["series_theme"] for d in playing_states] == ["fork", "middlegame"]
    assert [d["series_type"] for d in playing_states] == ["theme", "phase"]

    summary_states = [d for s, d in sent_states if s == "lichess_puzzle_session_summary"]
    assert len(summary_states) == 1  # UN SEUL bilan, jamais un par série
    summary = summary_states[0]
    assert summary["completed"] == 2
    assert summary["solved"] == 2
    assert summary["failed"] == 0
    assert summary["series_breakdown"] == [
        {"theme": "fork", "series_type": "theme", "completed": 1, "solved": 1, "failed": 0},
        {"theme": "middlegame", "series_type": "phase", "completed": 1, "solved": 1, "failed": 0},
    ]


def test_abandon_en_cours_de_premiere_serie_jamais_de_bilan(monkeypatch):
    """Retour au menu pendant la série 1 (sur 1+1 prévus) — direct, sans
    bilan (même comportement qu'une séance simple, voir
    test_issue387_lichess_puzzle_session.py::test_retour_menu_en_cours_de_seance_ne_montre_jamais_le_bilan)."""
    events, actions = _make_recorder(monkeypatch, patch_launcher_get_action=True)
    sent_states = []
    puzzle1 = _puzzle(["e2e4"], puzzle_id="pzl_theme")
    puzzle2 = _puzzle(["d2d4"], puzzle_id="pzl_phase")
    served = _setup_chain_launch(monkeypatch, sent_states, events, actions,
                                  theme_count=2, phase_count=2, puzzles=[puzzle1, puzzle2])

    def _drive():
        assert _wait_until(lambda: lichess_launcher.web_server._app_state == "lichess_puzzle_playing")
        assert _wait_until(lambda: _events_of(events, "lichess_puzzle_your_turn"))
        actions.put({"type": "lichess_puzzle_virtual_move", "from": "e2", "to": "e4"})
        assert _wait_until(lambda: any(
            r.get("win") is True for r in _events_of(events, "lichess_puzzle_result")
        ))
        actions.put({"type": "back_menu"})

    launcher_thread = threading.Thread(
        target=lambda: lichess_launcher.launch_lichess_puzzle({"player": "Alain", "puzzle_mode": "virtual"}),
        daemon=True,
    )
    driver, errors = _start_driver(_drive)
    launcher_thread.start()
    try:
        launcher_thread.join(timeout=5.0)
    finally:
        driver.join(timeout=1.0)
        lichess_launcher.web_server._app_state = "menu"

    assert not errors, errors
    assert not launcher_thread.is_alive()
    assert served["n"] == 1  # jamais la série 2 (ni un 2e problème de la série 1)
    assert not any(s == "lichess_puzzle_session_summary" for s, _ in sent_states)


def test_serie_insuffisamment_fournie_signale_clairement_sans_echec_silencieux(monkeypatch):
    """Issue #409 : "si une série n'a pas assez de problèmes, l'indiquer
    clairement au lieu d'échouer" — get_next_puzzle() renvoie un statut
    différent de "ok" (mécanisme déjà en place pour toute cause d'échec de
    cet appel, voir puzzle_client.get_next_puzzle) dès la série 2 (plus de
    problème servi par le double de test) : le lanceur doit s'arrêter
    proprement avec une erreur signalée, jamais une boucle infinie ni un
    plantage."""
    events, actions = _make_recorder(monkeypatch, patch_launcher_get_action=True)
    sent_states = []
    puzzle1 = _puzzle(["e2e4"], puzzle_id="pzl_theme")
    # Un seul problème servi : la série 1 (1 problème) se termine, puis le
    # tout premier appel pour la série 2 échoue (double de test : liste
    # d'un seul élément).
    served = _setup_chain_launch(monkeypatch, sent_states, events, actions,
                                  theme_count=1, phase_count=1, puzzles=[puzzle1])

    def _drive():
        assert _wait_until(lambda: lichess_launcher.web_server._app_state == "lichess_puzzle_playing")
        assert _wait_until(lambda: _events_of(events, "lichess_puzzle_your_turn"))
        actions.put({"type": "lichess_puzzle_virtual_move", "from": "e2", "to": "e4"})
        assert _wait_until(lambda: any(
            r.get("win") is True for r in _events_of(events, "lichess_puzzle_result")
        ))
        time.sleep(0.1)
        actions.put({"type": "lichess_puzzle_next"})

    _error = {"occurred": False, "toast_key": None, "return_to": "config_lichess_puzzle"}

    def _run_virtual_directly():
        lichess_launcher._run_lichess_puzzle_virtual("lip_test_token", "Alain", "alain", _error)

    launcher_thread = threading.Thread(target=_run_virtual_directly, daemon=True)
    driver, errors = _start_driver(_drive)
    launcher_thread.start()
    try:
        launcher_thread.join(timeout=5.0)
    finally:
        driver.join(timeout=1.0)
        lichess_launcher.web_server._app_state = "menu"

    assert not errors, errors
    assert not launcher_thread.is_alive()
    assert served["n"] == 2  # le problème de la série 1, puis la tentative échouée pour la série 2
    assert _error["occurred"] is True
    assert _error["toast_key"]  # un message précis, jamais un échec muet
    assert not any(s == "lichess_puzzle_session_summary" for s, _ in sent_states)


def test_lancement_suivant_sans_etat_residuel(monkeypatch):
    """Chaque appel à _build_puzzle_session() construit un _PuzzleSessionTracker
    tout neuf (aucun état module-level conservé entre deux séances) — un
    enchaînement précédent ne doit jamais laisser de compteur/série en
    cours pour le suivant."""
    monkeypatch.setattr(lichess_launcher, "load_config", lambda: {
        "lichess_puzzle_chain_enabled": True,
        "lichess_puzzle_theme": "fork",
        "lichess_puzzle_chain_theme_count": 1,
        "lichess_puzzle_chain_phase_count": 1,
    })
    first = _build_puzzle_session()
    first.record(_FakeGame("solved"))
    first.advance_series()
    first.record(_FakeGame("failed"))
    assert first.is_complete() is True

    second = _build_puzzle_session()
    assert second.series_index == 0
    assert second.completed == 0
    assert second.completed_in_series == 0
    assert second.solved == 0
    assert second.failed == 0
    assert second.is_complete() is False

"""
nicsoft/tests/test_issue546_puzzle_continue_after_fail.py — AlChess

Issue #546 : continuer soi-même après un raté + naviguer dans la solution
complète — mode "Sur l'écran" (VirtualPuzzleGame) UNIQUEMENT, le mode
"Échiquier" (PuzzleGame) n'est pas concerné (voir le rapport de clôture).
Même esprit/mêmes doublures que test_issue364_lichess_puzzle_virtuel.py
(faux client Lichess, jamais de réseau/matériel réel, coups injectés
directement comme le ferait le navigateur)."""

import queue
import time

import chess
import pytest

import nicsoft.modes.lichess.puzzle_game as puzzle_game_mod
from nicsoft.modes.lichess.puzzle_game import VirtualPuzzleGame


def _make_recorder(monkeypatch):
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


def _wait_until(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture(autouse=True)
def _fast_virtual_pause(monkeypatch):
    """Les pauses du mode virtuel n'ont aucune raison de ralentir les tests
    — raccourcies ici, jamais côté produit (voir puzzle_game.py)."""
    monkeypatch.setattr(puzzle_game_mod, "_VIRTUAL_PAUSE_S", 0.03)
    monkeypatch.setattr(puzzle_game_mod, "_VIRTUAL_PAUSE_STEP_S", 0.01)


@pytest.fixture(autouse=True)
def _no_real_history(monkeypatch):
    """Jamais une écriture réelle sur disque dans ces tests — même garde que
    les autres fichiers de tests de ce module (compteur d'appels, pas de
    chemin réel)."""
    calls = {"n": 0}

    def fake_append(entry):
        calls["n"] += 1

    monkeypatch.setattr(puzzle_game_mod, "append_puzzle_history", fake_append)
    return calls


# ── Continuer soi-même après un raté : aucun second envoi/enregistrement ──

def test_premier_rate_affiche_brievement_puis_revient_en_arriere(monkeypatch, _no_real_history):
    import threading

    events, actions = _make_recorder(monkeypatch)
    puzzle = _puzzle(["e2e4", "e7e5", "d1h5"])
    monkeypatch.setattr(puzzle_game_mod, "submit_puzzle_result", lambda *a, **k: {"status": "ok"})
    game = VirtualPuzzleGame(None, "lip_x", puzzle)

    game._handle_virtual_move({"from": "d2", "to": "d4"})  # faux, dès le premier coup

    assert game.outcome == "failed"
    assert _no_real_history["n"] == 1

    # Le résultat (une seule fois) indique practice_active=True dès ce
    # premier évènement — le navigateur ne doit pas désactiver l'échiquier.
    results = _events_of(events, "lichess_puzzle_result")
    assert len(results) == 1
    assert results[0]["practice_active"] is True
    assert results[0]["win"] is False

    # Coup faux affiché brièvement (practice_miss) — le retour en arrière
    # n'est PAS encore parti : _handle_virtual_move ne bloque jamais (issue
    # #546, voir le rapport de clôture) — il programme seulement
    # self._practice_revert_deadline, exécuté de façon coopérative par
    # _wait_post_result_decision() (run()), pour ne jamais risquer de
    # perdre une action reçue entre-temps (ex. "Problème suivant").
    moves = _events_of(events, "lichess_puzzle_move")
    assert len(moves) == 1
    assert moves[0]["uci"] == "d2d4"
    assert moves[0]["practice_miss"] is True

    def _drive():
        assert _wait_until(lambda: _events_of(events, "lichess_puzzle_your_turn"))
        actions.put({"type": "back_menu"})

    driver = threading.Thread(target=_drive, daemon=True)
    driver.start()
    outcome = game.run()
    driver.join(timeout=2.0)
    assert outcome == "back_menu"

    # Le retour en arrière est bien parti depuis run() (position de départ,
    # sans uci) et le joueur a pu rejouer (nouveau "your_turn").
    moves = _events_of(events, "lichess_puzzle_move")
    assert len(moves) == 2
    assert "uci" not in moves[1]
    assert moves[1]["fen"].split(" ")[0] == chess.Board().fen().split(" ")[0]

    turns = _events_of(events, "lichess_puzzle_your_turn")
    assert len(turns) == 1
    assert sorted(turns[0]["legal_moves"]["e2"]) == ["e3", "e4"]


def test_nouvelle_tentative_fausse_sans_limite_ni_second_envoi(monkeypatch, _no_real_history):
    events, actions = _make_recorder(monkeypatch)
    puzzle = _puzzle(["e2e4", "e7e5", "d1h5"])
    submit_calls = {"n": 0}

    def fake_submit(token, puzzle_id, win, rated=True):
        submit_calls["n"] += 1
        assert win is False
        return {"status": "ok", "rating_diff": -8, "new_rating": 1492}

    monkeypatch.setattr(puzzle_game_mod, "submit_puzzle_result", fake_submit)
    game = VirtualPuzzleGame(None, "lip_x", puzzle)

    game._handle_virtual_move({"from": "d2", "to": "d4"})  # 1er raté — acquis
    assert game.outcome == "failed"
    assert submit_calls["n"] == 1

    # Deux tentatives fausses SUPPLÉMENTAIRES pendant l'entraînement, sans
    # limite — via le même chemin que le navigateur emploierait après le
    # premier raté (run() -> _wait_post_result_decision -> virtual_move).
    actions.put({"type": "lichess_puzzle_virtual_move", "from": "g1", "to": "f3"})
    actions.put({"type": "lichess_puzzle_virtual_move", "from": "b1", "to": "c3"})
    actions.put({"type": "back_menu"})
    outcome = game.run()

    assert outcome == "back_menu"
    assert submit_calls["n"] == 1  # jamais un second envoi
    assert _no_real_history["n"] == 1  # jamais un second enregistrement
    assert game._fail_remaining == ["e2e4", "e7e5", "d1h5"]  # jamais modifié par les essais suivants


def test_retour_menu_pendant_le_flash_d_une_tentative_suivante(monkeypatch, _no_real_history):
    """Un retour au menu demandé PENDANT le court instant où une nouvelle
    tentative fausse est affichée (pas seulement au tout premier raté)
    interrompt immédiatement, sans coup ni message supplémentaire — même
    si AUCUN des deux retours en arrière programmés (1er raté, puis 2e
    tentative) n'a encore eu l'occasion de partir (self.board n'est de
    toute façon jamais modifié par un coup faux, voir _evaluate_user_move —
    rien n'est donc jamais "en attente" côté position réelle, seulement
    côté affichage)."""
    events, actions = _make_recorder(monkeypatch)
    puzzle = _puzzle(["e2e4", "e7e5", "d1h5"])
    monkeypatch.setattr(puzzle_game_mod, "submit_puzzle_result", lambda *a, **k: {"status": "ok"})
    game = VirtualPuzzleGame(None, "lip_x", puzzle)

    game._handle_virtual_move({"from": "d2", "to": "d4"})  # 1er raté
    assert game.outcome == "failed"

    # Une 2e tentative fausse, puis back_menu — déjà en file avant même le
    # premier passage de run() : le retour en arrière du 1er raté (programmé
    # mais jamais encore exécuté, voir ci-dessus) est simplement supplanté
    # par le flash de cette 2e tentative, jamais lui-même envoyé.
    actions.put({"type": "lichess_puzzle_virtual_move", "from": "g1", "to": "f3"})
    actions.put({"type": "back_menu"})
    outcome = game.run()

    assert outcome == "back_menu"
    # Les deux tentatives sont affichées (flash), aucune des deux jamais
    # "annulée" (back_menu interrompt avant que l'un ou l'autre retour en
    # arrière programmé n'ait eu l'occasion de partir).
    moves = _events_of(events, "lichess_puzzle_move")
    assert len(moves) == 2
    assert moves[0]["uci"] == "d2d4" and moves[0].get("practice_miss") is True
    assert moves[1]["uci"] == "g1f3" and moves[1].get("practice_miss") is True
    # Et le retour en arrière programmé par ce 2e flash n'a lui non plus
    # jamais eu l'occasion de partir (interrompu par back_menu).
    assert game._practice_revert_deadline is not None


# ── Entraînement réussi après un raté : solution entièrement connue ───────

def test_entrainement_reussi_termine_sans_second_envoi_et_connait_la_solution(monkeypatch, _no_real_history):
    events, _actions = _make_recorder(monkeypatch)
    puzzle = _puzzle(["e2e4", "e7e5", "d1h5"])
    submit_calls = {"n": 0}

    def fake_submit(token, puzzle_id, win, rated=True):
        submit_calls["n"] += 1
        assert win is False
        return {"status": "ok", "rating_diff": -8, "new_rating": 1492}

    monkeypatch.setattr(puzzle_game_mod, "submit_puzzle_result", fake_submit)
    game = VirtualPuzzleGame(None, "lip_x", puzzle)

    game._handle_virtual_move({"from": "d2", "to": "d4"})  # raté dès le premier coup
    assert game.outcome == "failed"

    # Rejoue ensuite soi-même toute la solution officielle, demi-coup par
    # demi-coup, via le canal "virtual_move" (navigateur) — appels directs,
    # comme le reste de ce fichier de test (voir test_issue364, même
    # pattern) : la réponse adverse forcée (e7e5) est jouée par le serveur
    # lui-même, synchrone, pas besoin de l'injecter.
    game._handle_virtual_move({"from": "e2", "to": "e4"})
    assert game.outcome == "failed"  # jamais "solved" après un raté déjà acquis
    game._handle_virtual_move({"from": "d1", "to": "h5"})  # dernier coup, termine la solution
    assert game.outcome == "failed"

    assert submit_calls["n"] == 1
    assert _no_real_history["n"] == 1

    solution_list = _events_of(events, "lichess_puzzle_solution_list")[-1]
    assert [m["uci"] for m in solution_list["moves"]] == ["e2e4", "e7e5", "d1h5"]
    assert solution_list["fen_before"] == chess.Board().fen()

    # Le dernier "lichess_puzzle_result" reflète la fin de l'entraînement :
    # plus rien à jouer (practice_active faux) ni à voir (solution déjà
    # démontrée soi-même).
    last_result = _events_of(events, "lichess_puzzle_result")[-1]
    assert last_result["practice_active"] is False
    assert last_result["can_view_solution"] is False

    # Plus aucun coup accepté une fois l'entraînement terminé.
    game._handle_virtual_move({"from": "g1", "to": "f3"})
    assert len(_events_of(events, "lichess_puzzle_solution_list")) == 1  # jamais un second envoi


def test_mat_alternatif_pendant_l_entrainement_connait_la_solution_officielle(monkeypatch, _no_real_history):
    events, _actions = _make_recorder(monkeypatch)
    fen = "6pk/6p1/8/8/8/8/5Q2/7K w - - 0 1"
    puzzle = _puzzle(["f2h4"], fen=fen)
    monkeypatch.setattr(puzzle_game_mod, "submit_puzzle_result", lambda *a, **k: {"status": "ok"})
    game = VirtualPuzzleGame(None, "lip_x", puzzle)

    game._handle_virtual_move({"from": "f2", "to": "f5"})  # faux, pas mat
    assert game.outcome == "failed"

    game._handle_virtual_move({"from": "f2", "to": "h2"})  # mat réel, différent de la solution
    assert game.outcome == "failed"  # jamais "solved" après un raté déjà acquis

    solution_list = _events_of(events, "lichess_puzzle_solution_list")[-1]
    # La solution navigable reste l'officielle — jamais le mat alternatif
    # réellement joué.
    assert [m["uci"] for m in solution_list["moves"]] == ["f2h4"]


def test_voir_la_solution_connait_aussi_la_solution_complete(monkeypatch, _no_real_history):
    import threading

    events, actions = _make_recorder(monkeypatch)
    puzzle = _puzzle(["e2e4"])
    monkeypatch.setattr(puzzle_game_mod, "submit_puzzle_result", lambda *a, **k: {"status": "ok"})
    game = VirtualPuzzleGame(None, "lip_x", puzzle)

    game._handle_virtual_move({"from": "d2", "to": "d4"})  # faux
    assert game.outcome == "failed"

    def _drive():
        actions.put({"type": "lichess_puzzle_view_solution"})
        # Attend la fin RÉELLE du rejeu avant d'envoyer back_menu — sinon
        # il interromprait le rejeu avant son terme (voir
        # test_retour_menu_pendant_voir_la_solution, test_issue364).
        assert _wait_until(lambda: _events_of(events, "lichess_puzzle_solution_list"), timeout=2.0)
        actions.put({"type": "back_menu"})

    driver = threading.Thread(target=_drive, daemon=True)
    driver.start()
    outcome = game.run()
    driver.join(timeout=2.0)

    assert outcome == "back_menu"
    solution_lists = _events_of(events, "lichess_puzzle_solution_list")
    assert len(solution_lists) == 1
    assert [m["uci"] for m in solution_lists[0]["moves"]] == ["e2e4"]
    # Une fois cliqué, plus aucune tentative virtuelle n'est acceptée (sinon
    # elle percuterait le rejeu automatique de "Voir la solution").
    assert game._practice_active is False


# ── "Problème suivant"/"Voir la solution" jamais perdus pendant les pauses
# cosmétiques de _evaluate_user_move/_show_solution (bug trouvé en revue
# a posteriori, même classe que le flash déjà corrigé ci-dessus) ─────────

def test_probleme_suivant_jamais_perdu_pendant_la_reponse_adverse_forcee(monkeypatch, _no_real_history):
    """Pendant l'entraînement après un raté, un coup correct qui déclenche
    une réponse adverse forcée (solution à 3 demi-coups ou plus) ouvre une
    courte pause cosmétique (_wait_for_board_fen, mode virtuel) avant de
    rendre la main au joueur. "Problème suivant" cliqué PENDANT cette pause
    ne doit jamais être silencieusement perdu (_ActionDuringPause)."""
    events, actions = _make_recorder(monkeypatch)
    puzzle = _puzzle(["e2e4", "e7e5", "d1h5"])
    monkeypatch.setattr(puzzle_game_mod, "submit_puzzle_result", lambda *a, **k: {"status": "ok"})
    game = VirtualPuzzleGame(None, "lip_x", puzzle)

    game._handle_virtual_move({"from": "d2", "to": "d4"})  # 1er raté
    assert game.outcome == "failed"

    # Coup correct (1er demi-coup de la solution officielle) puis, déjà en
    # file avant même que run() ne démarre, "Problème suivant" — doit être
    # honoré malgré la pause qui suit la réponse adverse forcée (e7e5).
    actions.put({"type": "lichess_puzzle_virtual_move", "from": "e2", "to": "e4"})
    actions.put({"type": "lichess_puzzle_next"})
    outcome = game.run()

    assert outcome == "next_puzzle"
    # La réponse adverse forcée a bien été jouée/affichée avant que
    # "Problème suivant" n'interrompe la pause cosmétique qui la suit.
    moves = _events_of(events, "lichess_puzzle_move")
    assert moves[-1]["uci"] == "e7e5"
    assert _no_real_history["n"] == 1  # jamais un second enregistrement


def test_probleme_suivant_jamais_perdu_pendant_que_voir_la_solution_se_deroule(monkeypatch, _no_real_history):
    """Même défaut, autre chemin : _show_solution rejoue la solution coup
    par coup, chaque coup séparé par la même pause cosmétique. "Problème
    suivant" cliqué EN COURS de ce rejeu (pas seulement avant/après) ne doit
    jamais être perdu."""
    import threading

    events, actions = _make_recorder(monkeypatch)
    puzzle = _puzzle(["e2e4", "e7e5", "d1h5"])
    monkeypatch.setattr(puzzle_game_mod, "submit_puzzle_result", lambda *a, **k: {"status": "ok"})
    game = VirtualPuzzleGame(None, "lip_x", puzzle)

    game._handle_virtual_move({"from": "d2", "to": "d4"})  # raté dès le premier coup
    assert game.outcome == "failed"

    actions.put({"type": "lichess_puzzle_view_solution"})

    def _drive():
        # Attend le premier coup rejoué (e2e4) avant d'injecter "Problème
        # suivant" — pour vérifier l'interruption EN COURS de rejeu, pas
        # juste avant son tout premier coup.
        assert _wait_until(lambda: _events_of(events, "lichess_puzzle_solution_move"))
        actions.put({"type": "lichess_puzzle_next"})

    driver = threading.Thread(target=_drive, daemon=True)
    driver.start()
    outcome = game.run()
    driver.join(timeout=2.0)

    assert outcome == "next_puzzle"
    # Rejeu interrompu avant son terme (jamais les 3 coups) — mais
    # "Problème suivant" a bien été honoré, jamais silencieusement perdu
    # pendant une pause cosmétique entre deux coups de la solution.
    solution_moves = _events_of(events, "lichess_puzzle_solution_move")
    assert 0 < len(solution_moves) < 3
    assert solution_moves[0]["uci"] == "e2e4"


def test_victoire_du_premier_coup_connait_aussi_la_solution(monkeypatch, _no_real_history):
    events, _actions = _make_recorder(monkeypatch)
    puzzle = _puzzle(["e2e4"])
    monkeypatch.setattr(puzzle_game_mod, "submit_puzzle_result", lambda *a, **k: {"status": "ok"})
    game = VirtualPuzzleGame(None, "lip_x", puzzle)

    game._handle_virtual_move({"from": "e2", "to": "e4"})  # bon coup du premier coup
    assert game.outcome == "solved"

    solution_lists = _events_of(events, "lichess_puzzle_solution_list")
    assert len(solution_lists) == 1
    assert [m["uci"] for m in solution_lists[0]["moves"]] == ["e2e4"]
    last_result = _events_of(events, "lichess_puzzle_result")[-1]
    assert last_result["practice_active"] is False

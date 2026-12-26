"""
nicsoft/tests/test_issue521_retrans_copy_pgn_physical_read.py — AlChess

Issue #521, points 5 et 6 (retranscription) :

5. Bouton "Copier" le PGN de la partie EN COURS (_current_pgn(), action
   "retranscription_copy_pgn") — doit produire EXACTEMENT le même texte que
   celui écrit ensuite dans le fichier réel par "retranscription_end" (même
   résultat "*", mêmes coups).

6. Bouton "Position de l'échiquier physique" PENDANT une retranscription
   (action "retranscription_read_physical") — même lecture/contrôles/
   messages que l'écran de configuration (read_physical_board_position,
   déjà testée avec un faux échiquier dans test_issue404_retrans_physical_
   read.py), mais : le trait est demandé explicitement, une suite de coups
   déjà saisis est effacée (temps/ajouts d'arbitre compris, joueurs/date/
   cadence gardés), un coup joué pendant la lecture annule son résultat, et
   la position obtenue doit survivre à une reprise de session.

Aucun matériel requis : read_physical_board_position() est mockée (jamais
hid_backend/create_board réels) — même esprit que test_issue404 ci-dessus,
qui couvre déjà le faux échiquier au niveau de cette fonction partagée.

Le thread d'arrière-plan (_do_physical_read) est rendu synchrone via
threading.Thread mocké (évite toute dépendance aux délais d'ordonnancement
réels — le résultat est disponible dès le retour de l'action, comme si le
thread s'exécutait instantanément) : seul l'ORDRE jeton/coup compte ici,
jamais un vrai minutage.
"""
import json

import chess.pgn
import pytest

import nicsoft.modes.retranscription.retranscription as retr


class _SyncThread:
    """Remplace threading.Thread pendant ces tests : start() exécute la
    cible immédiatement sur le thread courant au lieu d'en ouvrir un
    nouveau — déterministe, sans jamais attendre un vrai ordonnancement."""

    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self._target = target
        self._args = args
        self._kwargs = kwargs or {}

    def start(self):
        self._target(*self._args, **self._kwargs)


@pytest.fixture(autouse=True)
def _thread_synchrone(monkeypatch):
    monkeypatch.setattr(retr.threading, "Thread", _SyncThread)


def _isoler_sessions(monkeypatch, tmp_path):
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")


def _fake_queues(actions, moves_to_play=None):
    """Même motif que test_issue428_retrans_cadence_clocks.py."""
    events = []

    def fake_send_event(name, data):
        events.append((name, data))

    it = iter(actions)

    def fake_get_action(timeout=0.2):
        return next(it, None)

    def fake_set_virtual_board(vb):
        if vb is not None and moves_to_play:
            for uci in moves_to_play:
                vb._move_queue.put(uci)

    class FakeWebServer:
        _app_state = "retranscription"

    return events, fake_send_event, fake_get_action, fake_set_virtual_board, FakeWebServer()


def _inits(events):
    return [d for (n, d) in events if n == "retranscription_init"]


def _physical_events(events):
    return [d for (n, d) in events if n == "retranscription_physical_fen"]


# ── Point 5 : copie du PGN, identique au fichier enregistré ensuite ────────

def test_copier_pgn_identique_au_fichier_enregistre_ensuite(tmp_path, monkeypatch):
    _isoler_sessions(monkeypatch, tmp_path)
    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None, None,  # laisser les 2 coups se jouer
         {"type": "retranscription_copy_pgn"},
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4", "e7e5"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        send_event, get_action, set_vb, web_server,
    )
    copies = [d for (n, d) in events if n == "retranscription_pgn_copie"]
    assert len(copies) == 1
    saved = [d for (n, d) in events if n == "retranscription_saved"][0]
    fichier_texte = pathlib_read(saved["path"])
    assert copies[0]["pgn"] == fichier_texte


def pathlib_read(path):
    import pathlib
    return pathlib.Path(path).read_text(encoding="utf-8")


def test_copier_pgn_sans_coup_saisi(tmp_path, monkeypatch):
    """Aucun coup : le texte copié reste un PGN valide (en-têtes seules)."""
    _isoler_sessions(monkeypatch, tmp_path)
    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [{"type": "retranscription_copy_pgn"}, {"type": "back_menu"}],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        send_event, get_action, set_vb, web_server,
    )
    copies = [d for (n, d) in events if n == "retranscription_pgn_copie"]
    assert len(copies) == 1
    game = chess.pgn.read_game(__import__("io").StringIO(copies[0]["pgn"]))
    assert game.headers["Result"] == "*"
    assert game.next() is None  # aucun coup


# ── Point 6 : lecture physique en cours de partie ───────────────────────────

def test_lecture_sans_coup_saisi_applique_la_position_et_le_trait(tmp_path, monkeypatch):
    _isoler_sessions(monkeypatch, tmp_path)
    monkeypatch.setattr(retr, "read_physical_board_position",
                         lambda turn="w": {"ok": True, "fen": f"8/8/8/4k3/8/8/4K3/8 {turn} - - 0 1"})

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [{"type": "retranscription_read_physical", "turn": "b"},
         None,  # un tour de boucle pour vider physical_read_queue
         {"type": "back_menu"}],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        send_event, get_action, set_vb, web_server,
    )
    phys = _physical_events(events)
    assert phys == [{"ok": True}]
    inits = _inits(events)
    assert len(inits) == 2  # démarrage + après la position physique
    assert inits[1]["fen"] == "8/8/8/4k3/8/8/4K3/8 b - - 0 1"
    assert inits[1]["moves"] == []
    # Joueurs gardés (jamais réinitialisés par un changement de position).
    assert inits[1]["white"] == "Alice" and inits[1]["black"] == "Bob"


def test_lecture_avec_coups_deja_saisis_les_efface_et_garde_les_renseignements(tmp_path, monkeypatch):
    _isoler_sessions(monkeypatch, tmp_path)
    monkeypatch.setattr(retr, "read_physical_board_position",
                         lambda turn="w": {"ok": True, "fen": f"8/8/8/4k3/8/8/4K3/8 {turn} - - 0 1"})

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None, None,  # e2e4, e7e5
         {"type": "retranscription_set_clock", "move_index": 0, "value": "12:30"},
         {"type": "retranscription_set_arbiter", "move_index": 0, "color": "white", "value": "5"},
         {"type": "retranscription_read_physical", "turn": "w"},
         None,
         {"type": "back_menu"}],
        moves_to_play=["e2e4", "e7e5"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob",
         "date": "2026.01.01", "event": "Club", "cadence": "30 min"},
        send_event, get_action, set_vb, web_server,
    )
    inits = _inits(events)
    assert len(inits) == 2
    final = inits[1]
    assert final["moves"] == []
    assert final["move_clocks"] == {}
    assert final["arbiter_additions"] == {}
    # Joueurs/date/événement gardés — seule la position change.
    assert final["white"] == "Alice" and final["black"] == "Bob"
    assert final["date"] == "2026.01.01" and final["event"] == "Club"

    # La reprise ultérieure (JSON de session) reflète bien la nouvelle
    # position, jamais l'ancienne ni les coups effacés.
    session = json.loads((tmp_path / "retranscription_en_cours.json").read_text(encoding="utf-8"))
    assert session["moves"] == []
    assert session["start_fen"] == "8/8/8/4k3/8/8/4K3/8 w - - 0 1"
    assert session["cadence"] == "30 min"


def test_position_invalide_ne_change_rien(tmp_path, monkeypatch):
    _isoler_sessions(monkeypatch, tmp_path)
    monkeypatch.setattr(retr, "read_physical_board_position",
                         lambda turn="w": {"ok": False, "invalid": True,
                                            "message_key": "position_editor.err_rois", "vars": {}})

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None,  # e2e4 déjà joué
         {"type": "retranscription_read_physical", "turn": "w"},
         None,
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        send_event, get_action, set_vb, web_server,
    )
    phys = _physical_events(events)
    assert phys == [{"ok": False, "invalid": True,
                      "message_key": "position_editor.err_rois", "vars": {}}]
    # Rien n'a été réinitialisé : un seul retranscription_init (le départ).
    assert len(_inits(events)) == 1
    saved = [d for (n, d) in events if n == "retranscription_saved"][0]
    game = chess.pgn.read_game(__import__("io").StringIO(
        pathlib_read(saved["path"])))
    assert game.next().san() == "e4"  # coup joué avant la lecture conservé


def test_echiquier_absent_ou_muet_message_generique(tmp_path, monkeypatch):
    _isoler_sessions(monkeypatch, tmp_path)
    monkeypatch.setattr(retr, "read_physical_board_position", lambda turn="w": {"ok": False})

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [{"type": "retranscription_read_physical", "turn": "w"},
         None,
         {"type": "back_menu"}],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        send_event, get_action, set_vb, web_server,
    )
    phys = _physical_events(events)
    assert phys == [{"ok": False, "invalid": False, "message_key": None, "vars": None}]
    assert len(_inits(events)) == 1


def test_coup_joue_pendant_la_lecture_annule_son_resultat(tmp_path, monkeypatch):
    """Le coup arrive à l'itération SUIVANT la demande de lecture (donc
    après que le jeton courant a déjà été incrémenté pour cette demande) :
    quand le résultat est consommé, son jeton ne correspond plus — ignoré
    silencieusement, exactement comme une demande invalidée par un nouveau
    coup "en vrai" (voir le commentaire de physical_read_token dans
    run_retranscription)."""
    _isoler_sessions(monkeypatch, tmp_path)
    monkeypatch.setattr(retr, "read_physical_board_position",
                         lambda turn="w": {"ok": True, "fen": f"8/8/8/4k3/8/8/4K3/8 {turn} - - 0 1"})

    vb_holder = {}
    call_count = {"n": 0}
    events = []

    def fake_send_event(name, data):
        events.append((name, data))

    actions = [
        {"type": "retranscription_read_physical", "turn": "w"},
        None,
        {"type": "back_menu"},
    ]

    def fake_get_action(timeout=0.2):
        i = call_count["n"]
        call_count["n"] += 1
        if i == 1:
            # Coup "en vrai" injecté juste avant que cette itération ne
            # traite la file des coups virtuels — simule un coup joué
            # pendant que la lecture tournait en arrière-plan.
            vb_holder["vb"]._move_queue.put("e2e4")
        return actions[i] if i < len(actions) else None

    def fake_set_virtual_board(vb):
        vb_holder["vb"] = vb

    class FakeWebServer:
        _app_state = "retranscription"

    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        fake_send_event, fake_get_action, fake_set_virtual_board, FakeWebServer(),
    )
    # Le résultat de la lecture n'a jamais été appliqué ni même signalé.
    assert _physical_events(events) == []
    assert len(_inits(events)) == 1
    # Le coup, lui, a bien été joué normalement.
    moves = [d for (n, d) in events if n == "retranscription_move"]
    assert [d["san"] for d in moves] == ["e4"]
    session = json.loads((tmp_path / "retranscription_en_cours.json").read_text(encoding="utf-8"))
    assert session["moves"] == ["e2e4"]
    assert session["start_fen"] is None  # jamais remplacé par la position annulée


def test_reprise_de_session_apres_changement_de_position(tmp_path, monkeypatch):
    _isoler_sessions(monkeypatch, tmp_path)
    nouveau_fen = "8/8/8/4k3/8/8/4K3/8 b - - 0 1"
    monkeypatch.setattr(retr, "read_physical_board_position",
                         lambda turn="w": {"ok": True, "fen": nouveau_fen})

    # Session n°1 : un coup, puis changement de position, puis sortie.
    events1, send1, get1, setvb1, ws1 = _fake_queues(
        [None,  # e2e4
         {"type": "retranscription_read_physical", "turn": "b"},
         None,
         {"type": "back_menu"}],
        moves_to_play=["e2e4"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        send1, get1, setvb1, ws1,
    )

    # Session n°2 : reprise — doit repartir de la NOUVELLE position, sans
    # le coup effacé par le changement de position de la session n°1.
    events2, send2, get2, setvb2, ws2 = _fake_queues([{"type": "back_menu"}])
    retr.run_retranscription({"resume": True}, send2, get2, setvb2, ws2)

    inits2 = _inits(events2)
    assert inits2[0]["fen"] == nouveau_fen
    assert inits2[0]["moves"] == []
    assert inits2[0]["white"] == "Alice" and inits2[0]["black"] == "Bob"

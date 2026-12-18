"""
nicsoft/tests/test_issue428_retrans_cadence_clocks.py — AlChess

Issue #428 : cadence/cotes facultatives (en-têtes PGN TimeControl/WhiteElo/
BlackElo) et temps restants par coup ("[%clk H:MM:SS]", convention Lichess
— temps du joueur APRÈS son coup) sur l'écran de retranscription. Règle
absolue vérifiée partout ici : jamais de temps interpolé/deviné — seul un
temps explicitement saisi est écrit, exactement sur le coup concerné.

Round-trip serveur réel (pas de socket) via `run_retranscription()`, même
motif que test_issue406_retrans_end_screen.py : actions/coups scriptés,
`send_event`/`get_action`/`set_virtual_board` remplacés par de simples
fonctions traçantes.
"""
import io
import pathlib

import chess
import chess.pgn
import pytest

from nicsoft.modes.retranscription.retranscription import (
    export_partie, parse_cadence, parse_clock_time, run_retranscription,
    _parse_elo,
)


# ── parse_cadence() ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("raw, attendu", [
    ("1800+0", "1800+0"),       # déjà au format PGN (secondes) -> inchangé
    ("30 min", "1800+0"),       # minutes -> secondes
    ("30min", "1800+0"),
    ("30m", "1800+0"),
    ("30+0", "1800+0"),         # raccourci minutes+incrément
    ("90+30", "5400+30"),
    ("120", "7200+0"),          # minutes seules, sans incrément
])
def test_parse_cadence_formats_acceptes(raw, attendu):
    valeur, erreur = parse_cadence(raw)
    assert erreur is None
    assert valeur == attendu


@pytest.mark.parametrize("raw", ["", None, "   "])
def test_parse_cadence_vide_facultatif_pas_d_erreur(raw):
    assert parse_cadence(raw) == (None, None)


@pytest.mark.parametrize("raw", ["abc", "trente minutes", "30++0", "-30"])
def test_parse_cadence_illisible(raw):
    valeur, erreur = parse_cadence(raw)
    assert valeur is None
    assert erreur == "illisible"


# ── _parse_elo() ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("raw, attendu", [("1850", "1850"), (1850, "1850")])
def test_parse_elo_valide(raw, attendu):
    assert _parse_elo(raw) == attendu


@pytest.mark.parametrize("raw", [None, "", "abc", "-5", "0"])
def test_parse_elo_facultatif_ou_invalide_ignore(raw):
    assert _parse_elo(raw) is None


# ── parse_clock_time() ───────────────────────────────────────────────────────

@pytest.mark.parametrize("raw, attendu", [
    ("12:30", "0:12:30"),
    ("1:12:30", "1:12:30"),
    ("0:12:30", "0:12:30"),
    ("12.30", "0:12:30"),
    ("0:00", "0:00:00"),
])
def test_parse_clock_time_formats_acceptes(raw, attendu):
    valeur, erreur = parse_clock_time(raw)
    assert erreur is None
    assert valeur == attendu


@pytest.mark.parametrize("raw", ["", None, "   "])
def test_parse_clock_time_vide_temps_inconnu_pas_d_erreur(raw):
    assert parse_clock_time(raw) == (None, None)


@pytest.mark.parametrize("raw", ["abc", "-12:30", "12:30:30:30", "douze:trente"])
def test_parse_clock_time_illisible(raw):
    valeur, erreur = parse_clock_time(raw)
    assert valeur is None
    assert erreur == "illisible"


@pytest.mark.parametrize("raw", ["12:99", "99:30", "1:12:99"])
def test_parse_clock_time_invalide(raw):
    valeur, erreur = parse_clock_time(raw)
    assert valeur is None
    assert erreur == "invalide"


# ── export_partie() : en-têtes facultatifs ───────────────────────────────────

def _read(pgn_text):
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    assert game is not None
    return game


def test_export_partie_sans_cadence_ni_cotes_aucun_en_tete_ajoute(_isolate_games_dir):
    filepath = export_partie(["e2e4"], "Alice", "Bob", "2026.12.17", "Club", "*")
    pgn_text = pathlib.Path(filepath).read_text(encoding="utf-8")
    assert "TimeControl" not in pgn_text
    assert "WhiteElo" not in pgn_text
    assert "BlackElo" not in pgn_text


def test_export_partie_avec_cadence_et_cotes(_isolate_games_dir):
    filepath = export_partie(
        ["e2e4"], "Alice", "Bob", "2026.12.17", "Club", "*",
        time_control="1800+0", white_elo="1850", black_elo="1700",
    )
    game = _read(pathlib.Path(filepath).read_text(encoding="utf-8"))
    assert game.headers["TimeControl"] == "1800+0"
    assert game.headers["WhiteElo"] == "1850"
    assert game.headers["BlackElo"] == "1700"


# ── run_retranscription() de bout en bout ────────────────────────────────────

def _fake_queues(actions, moves_to_play=None):
    """Même motif que test_issue406_retrans_end_screen.py, avec en plus la
    possibilité de préremplir la file de coups virtuels (vb._move_queue)
    dès la création du plateau virtuel — un seul coup est dépilé par
    itération de la boucle, comme dans run_retranscription lui-même."""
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


def _saved_pgn(events):
    saved = [d for (n, d) in events if n == "retranscription_saved"]
    assert saved, "retranscription_saved jamais envoyé"
    data = saved[0]
    return data, _read(pathlib.Path(data["path"]).read_text(encoding="utf-8"))


def test_cadence_et_cotes_renseignees_ecrites_dans_les_en_tetes(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [{"type": "retranscription_end", "result": "*"}],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob",
         "cadence": "30 min", "cote_blancs": "1850", "cote_noirs": "1700"},
        send_event, get_action, set_vb, web_server,
    )
    data, game = _saved_pgn(events)
    assert game.headers["TimeControl"] == "1800+0"
    assert game.headers["WhiteElo"] == "1850"
    assert game.headers["BlackElo"] == "1700"
    # Reprises dans le payload pour "Nouvelle retranscription" (app.js)
    assert data["cadence"] == "30 min"
    assert data["cote_blancs"] == "1850"
    assert data["cote_noirs"] == "1700"


def test_aucun_champ_facultatif_renseigne_pgn_inchange(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [{"type": "retranscription_end", "result": "*"}],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        send_event, get_action, set_vb, web_server,
    )
    _, game = _saved_pgn(events)
    assert "TimeControl" not in game.headers
    assert "WhiteElo" not in game.headers
    assert "BlackElo" not in game.headers


def test_cadence_illisible_signalee_sans_bloquer(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [{"type": "retranscription_end", "result": "*"}],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob", "cadence": "trente minutes"},
        send_event, get_action, set_vb, web_server,
    )
    inits = [d for (n, d) in events if n == "retranscription_init"]
    assert inits[0]["cadence_error"] == "illisible"
    _, game = _saved_pgn(events)
    assert "TimeControl" not in game.headers  # jamais bloquant, simplement omis


def test_temps_saisi_uniquement_sur_le_coup_concerne(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None, None,  # laisse les deux coups se jouer
         {"type": "retranscription_set_clock", "move_index": 0, "value": "12:30"},
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4", "e7e5"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        send_event, get_action, set_vb, web_server,
    )
    clk_events = [d for (n, d) in events if n == "retranscription_clock_set"]
    assert clk_events[0] == {"ok": True, "move_index": 0, "value": "0:12:30", "warning": None}

    _, game = _saved_pgn(events)
    node = game.next()
    assert node.clock() == 750.0  # 12*60+30, jamais sur le second coup
    node = node.next()
    assert node.clock() is None


def test_temps_invalide_refuse_et_non_ecrit(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None,
         {"type": "retranscription_set_clock", "move_index": 0, "value": "99:99"},
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        send_event, get_action, set_vb, web_server,
    )
    clk_events = [d for (n, d) in events if n == "retranscription_clock_set"]
    assert clk_events[0] == {"ok": False, "move_index": 0, "error": "invalide"}
    _, game = _saved_pgn(events)
    assert game.next().clock() is None


def test_effacement_d_un_temps_deja_saisi(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None,
         {"type": "retranscription_set_clock", "move_index": 0, "value": "12:30"},
         {"type": "retranscription_set_clock", "move_index": 0, "value": ""},
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        send_event, get_action, set_vb, web_server,
    )
    clk_events = [d for (n, d) in events if n == "retranscription_clock_set"]
    assert clk_events[-1] == {"ok": True, "move_index": 0, "value": None, "warning": None}
    _, game = _saved_pgn(events)
    assert game.next().clock() is None


def test_index_hors_limites_refuse(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [{"type": "retranscription_set_clock", "move_index": 3, "value": "12:30"},
         {"type": "retranscription_end", "result": "*"}],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        send_event, get_action, set_vb, web_server,
    )
    clk_events = [d for (n, d) in events if n == "retranscription_clock_set"]
    assert clk_events[0]["ok"] is False


def test_undo_efface_le_temps_sans_le_transmettre_au_nouveau_coup_au_meme_index(tmp_path, monkeypatch):
    """Un temps saisi sur un coup annulé ne doit JAMAIS réapparaître sur le
    coup différent qui prend le même index après l'annulation — sinon un
    temps s'appliquerait à un coup pour lequel il n'a jamais été noté."""
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events = []

    def fake_send_event(name, data):
        events.append((name, data))

    captured = {}

    def fake_set_virtual_board(vb):
        captured["vb"] = vb
        if vb is not None:
            vb._move_queue.put("e2e4")

    script = [
        None,  # laisse "e2e4" se jouer
        {"type": "retranscription_set_clock", "move_index": 0, "value": "12:30"},
        {"type": "retranscription_undo"},
        "PLAY:d2d4",  # pousse un second coup DIFFÉRENT, après l'annulation
        None,  # laisse "d2d4" se jouer
        {"type": "retranscription_end", "result": "*"},
    ]
    it = iter(script)

    def fake_get_action(timeout=0.2):
        item = next(it, None)
        if isinstance(item, str) and item.startswith("PLAY:"):
            captured["vb"]._move_queue.put(item.split(":", 1)[1])
            return None
        return item

    class FakeWebServer:
        _app_state = "retranscription"

    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        fake_send_event, fake_get_action, fake_set_virtual_board, FakeWebServer(),
    )

    _, game = _saved_pgn(events)
    node = game.next()
    assert node.move.uci() == "d2d4"
    assert node.clock() is None  # le temps de "e2e4" ne doit pas être hérité


def test_resume_conserve_cadence_cotes_et_temps(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    # Première session : un coup, un temps, puis retour menu (sauvegarde).
    events1, send1, get1, set_vb1, ws1 = _fake_queues(
        [None, {"type": "retranscription_set_clock", "move_index": 0, "value": "12:30"},
         {"type": "back_menu"}],
        moves_to_play=["e2e4"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob",
         "cadence": "30 min", "cote_blancs": "1850", "cote_noirs": "1700"},
        send1, get1, set_vb1, ws1,
    )
    assert retr.SAVE_PATH.exists()

    # Reprise : les champs facultatifs et le temps déjà saisi doivent
    # réapparaître tels quels (jamais redemandés, jamais perdus).
    events2, send2, get2, set_vb2, ws2 = _fake_queues(
        [{"type": "retranscription_end", "result": "*"}],
    )
    retr.run_retranscription(
        {"mode": "partie", "resume": True},
        send2, get2, set_vb2, ws2,
    )
    inits = [d for (n, d) in events2 if n == "retranscription_init"]
    assert inits[0]["move_clocks"] == {"0": "0:12:30"}
    assert inits[0]["cadence_error"] is None

    data, game = _saved_pgn(events2)
    assert game.headers["TimeControl"] == "1800+0"
    assert game.headers["WhiteElo"] == "1850"
    assert game.headers["BlackElo"] == "1700"
    assert game.next().clock() == 750.0
    assert data["cadence"] == "30 min"

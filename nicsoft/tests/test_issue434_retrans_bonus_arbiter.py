"""
nicsoft/tests/test_issue434_retrans_bonus_arbiter.py — AlChess

Issue #434 : deux ajouts à la retranscription, au-delà de la cadence simple
(issue #428) et de l'avertissement de pendule impossible (issue #433).

1. Temps ajouté après un coup donné (typiquement 40, modifiable) — écrit
   dans TimeControl au format à étapes de la norme PGN ("<coup>/<base>:
   <bonus>[+<incrément>]", voir build_time_control()) : l'incrément ne
   peut pas se combiner avec une étape "coups/secondes" (grammaire du tag
   TimeControl), donc il ne reste que sur l'étape finale — solution la
   plus simple et la plus compatible, conforme à l'exemple officiel
   "40/7200:3600+60".
2. Minutes ajoutées par un arbitre, sur un coup donné et pour le joueur
   concerné — notées en texte lisible SANS PARENTHÈSES dans le commentaire
   du coup (format_arbiter_note()), reconnu par _qualiteDeltaFromCommentText
   (app.js, testé côté e2e dans test_issue434_retrans_arbiter_reopen_e2e.py).
3. clock_plausible()/clock_warning() (issue #433) adaptées pour ne plus
   signaler à tort une pendule plausible grâce au bonus après coup N et/ou
   aux minutes d'arbitre.
"""
import io
import pathlib

import chess
import chess.pgn
import pytest

from nicsoft.modes.retranscription.retranscription import (
    build_time_control, clock_plausible, clock_warning, export_partie,
    format_arbiter_note, parse_bonus_minutes, parse_bonus_move,
    run_retranscription,
)
from nicsoft.engine.pgn_manager import build_review_pgn


# ── parse_bonus_move()/parse_bonus_minutes() ────────────────────────────────

@pytest.mark.parametrize("raw, attendu", [("40", 40), (40, 40), ("1", 1)])
def test_parse_bonus_move_valide(raw, attendu):
    assert parse_bonus_move(raw) == (attendu, None)


@pytest.mark.parametrize("raw", ["", None, "   "])
def test_parse_bonus_move_vide_facultatif_pas_d_erreur(raw):
    assert parse_bonus_move(raw) == (None, None)


@pytest.mark.parametrize("raw", ["abc", "-5", "0", "4.5"])
def test_parse_bonus_move_illisible(raw):
    valeur, erreur = parse_bonus_move(raw)
    assert valeur is None
    assert erreur == "illisible"


def test_parse_bonus_minutes_meme_contrat_que_parse_bonus_move():
    assert parse_bonus_minutes("30") == (30, None)
    assert parse_bonus_minutes("") == (None, None)
    assert parse_bonus_minutes("abc") == (None, "illisible")


# ── build_time_control() : étiquette PGN TimeControl à étapes ──────────────

def test_build_time_control_sans_bonus_inchange():
    assert build_time_control("1800+0", None, None) is None or build_time_control("1800+0", None, None) == "1800+0"
    assert build_time_control(None, 40, 30) is None
    assert build_time_control("1800+0", 40, None) == "1800+0"
    assert build_time_control("1800+0", None, 30) == "1800+0"


def test_build_time_control_avec_increment_reste_sur_etape_finale():
    # 90+30 (5400+30) avec +30 min après le coup 40 -> "40/5400:1800+30",
    # exactement la forme de l'exemple officiel "40/7200:3600+60".
    assert build_time_control("5400+30", 40, 30) == "40/5400:1800+30"


def test_build_time_control_sans_increment_omet_le_plus_zero():
    # Reprend l'exemple officiel "40/7200:3600" (pas de "+0" superflu).
    assert build_time_control("7200+0", 40, 60) == "40/7200:3600"


def test_build_time_control_coup_modifiable():
    assert build_time_control("1800+0", 60, 15) == "60/1800:900"


def test_time_control_a_etapes_relu_sans_erreur_par_python_chess():
    """Contrainte de l'issue : relecture/import/analyse d'un PGN portant
    cette étiquette ne doivent produire aucune erreur ni changer de
    comportement — python-chess se contente de la stocker telle quelle."""
    pgn_text = (
        '[Event "?"]\n[White "A"]\n[Black "B"]\n[Result "*"]\n'
        '[TimeControl "40/5400:1800+30"]\n\n1. e4 *\n'
    )
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    assert game is not None
    assert game.headers["TimeControl"] == "40/5400:1800+30"
    assert game.next().move == chess.Move.from_uci("e2e4")


# ── format_arbiter_note() : texte lisible, sans parenthèses ─────────────────

def test_format_arbiter_note_texte_exact():
    assert format_arbiter_note(5, "white") == "Arbitre +5 min Blancs"
    assert format_arbiter_note(12, "black") == "Arbitre +12 min Noirs"


def test_format_arbiter_note_jamais_de_parenthese():
    for minutes, color in [(5, "white"), (1, "black"), (120, "white")]:
        assert "(" not in format_arbiter_note(minutes, color)
        assert ")" not in format_arbiter_note(minutes, color)


# ── clock_plausible()/clock_warning() : bonus après un coup + arbitre ──────

def test_clock_plausible_bonus_seconds_relève_le_plafond():
    assert clock_plausible(1800 + 300, 1800, 0, 1, bonus_seconds=0) is False
    assert clock_plausible(1800 + 300, 1800, 0, 1, bonus_seconds=300) is True


def test_clock_warning_bonus_applique_une_seule_fois_au_franchissement():
    # Cadence 30 min, bonus +5 min au coup 2. 1ère pendule des Blancs (coup
    # 1, idx 0) : pas encore franchi le coup 2 -> pas de bonus.
    assert clock_warning({}, 0, 1800, 1800, 0, bonus_move=2, bonus_seconds=300) is False
    assert clock_warning({}, 0, 1800 + 300, 1800, 0, bonus_move=2, bonus_seconds=300) is True
    # 2e pendule des Blancs (coup 2, idx 2) : a franchi le coup 2 -> bonus
    # ajouté UNE fois au plafond.
    move_clocks = {"0": "0:30:00"}
    assert clock_warning(move_clocks, 2, 1800 + 300, 1800, 0, bonus_move=2, bonus_seconds=300) is False
    assert clock_warning(move_clocks, 2, 1800 + 301, 1800, 0, bonus_move=2, bonus_seconds=300) is True
    # 3e pendule (coup 3, idx 4) : bonus déjà compté à l'étape précédente,
    # ne doit pas être compté une 2e fois.
    move_clocks2 = {"0": "0:30:00", "2": "0:35:00"}
    assert clock_warning(move_clocks2, 4, 1800 + 300, 1800, 0, bonus_move=2, bonus_seconds=300) is False
    assert clock_warning(move_clocks2, 4, 1800 + 301, 1800, 0, bonus_move=2, bonus_seconds=300) is True


def test_clock_warning_arbiter_addition_relève_le_plafond_pour_le_bon_joueur():
    # +5 min arbitre notées au coup 2 (idx 1, demi-coup des Noirs) pour les
    # Blancs -> leur plafond à idx 2 (leur coup suivant) est relevé
    # d'autant — l'ajout concerne un joueur indépendamment du demi-coup où
    # il est noté.
    additions = {"1": {"color": "white", "minutes": 5}}
    move_clocks = {"0": "0:30:00"}
    assert clock_warning(move_clocks, 2, 1800 + 300, 1800, 0,
                          arbiter_additions=additions) is False
    assert clock_warning(move_clocks, 2, 1800 + 301, 1800, 0,
                          arbiter_additions=additions) is True


def test_clock_warning_arbiter_addition_ignore_l_autre_joueur():
    additions = {"1": {"color": "black", "minutes": 5}}
    move_clocks = {"0": "0:30:00"}
    # Même ajout, mais pour les Noirs -> aucun effet sur le plafond des Blancs.
    assert clock_warning(move_clocks, 2, 1800 + 1, 1800, 0,
                          arbiter_additions=additions) is True


def test_clock_warning_arbiter_addition_pas_comptee_deux_fois():
    additions = {"1": {"color": "white", "minutes": 5}}
    # La pendule de idx=2 ("0:35:00") inclut déjà le bonus -> ne doit pas
    # relever à nouveau le plafond pour idx=4.
    move_clocks = {"0": "0:30:00", "2": "0:35:00"}
    assert clock_warning(move_clocks, 4, 1800 + 300, 1800, 0,
                          arbiter_additions=additions) is False
    assert clock_warning(move_clocks, 4, 1800 + 301, 1800, 0,
                          arbiter_additions=additions) is True


# ── build_review_pgn() : note arbitre après le texte de qualité ────────────

def test_build_review_pgn_arbiter_text_apres_quality_text():
    headers = {"Event": "?"}
    moves = [{
        "uci": "e2e4", "eval_cp": 20, "eval_mate": None, "clk": "0:14:58",
        "quality_text": "✓ 0cp", "delta_cp": 0, "fen_avant_coup": None,
        "lines": None, "arbiter_text": "Arbitre +5 min Noirs",
    }]
    pgn_text = build_review_pgn(headers, moves, "*")
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    comment = game.next().comment
    assert comment == "[%eval 0.20] [%clk 0:14:58] ✓ 0cp Arbitre +5 min Noirs"
    assert "(" not in comment and ")" not in comment


def test_build_review_pgn_sans_arbiter_text_inchange():
    headers = {"Event": "?"}
    moves = [{
        "uci": "e2e4", "eval_cp": 20, "eval_mate": None, "clk": None,
        "quality_text": "✓ 0cp", "delta_cp": 0, "fen_avant_coup": None,
        "lines": None, "arbiter_text": None,
    }]
    pgn_text = build_review_pgn(headers, moves, "*")
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    assert game.next().comment == "[%eval 0.20] ✓ 0cp"


# ── run_retranscription() de bout en bout ───────────────────────────────────

def _fake_queues(actions, moves_to_play=None):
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
    game = chess.pgn.read_game(io.StringIO(pathlib.Path(data["path"]).read_text(encoding="utf-8")))
    return data, game


def test_bonus_renseigne_combine_avec_la_cadence_dans_timecontrol(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [{"type": "retranscription_end", "result": "*"}],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob",
         "cadence": "90+30", "bonus_move": "40", "bonus_minutes": "30"},
        send_event, get_action, set_vb, web_server,
    )
    data, game = _saved_pgn(events)
    assert game.headers["TimeControl"] == "40/5400:1800+30"
    assert data["bonus_move"] == "40"
    assert data["bonus_minutes"] == "30"


def test_bonus_a_moitie_renseigne_ignore_sans_bloquer(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [{"type": "retranscription_end", "result": "*"}],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob",
         "cadence": "90+30", "bonus_move": "40"},  # bonus_minutes absent
        send_event, get_action, set_vb, web_server,
    )
    _, game = _saved_pgn(events)
    assert game.headers["TimeControl"] == "5400+30"  # cadence simple, inchangée


def test_bonus_illisible_signale_sans_bloquer(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [{"type": "retranscription_end", "result": "*"}],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob",
         "cadence": "90+30", "bonus_move": "abc", "bonus_minutes": "30"},
        send_event, get_action, set_vb, web_server,
    )
    inits = [d for (n, d) in events if n == "retranscription_init"]
    assert inits[0]["bonus_error"] == "illisible"
    _, game = _saved_pgn(events)
    assert game.headers["TimeControl"] == "5400+30"  # jamais bloquant


def test_aucun_bonus_timecontrol_inchange(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [{"type": "retranscription_end", "result": "*"}],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob", "cadence": "30 min"},
        send_event, get_action, set_vb, web_server,
    )
    inits = [d for (n, d) in events if n == "retranscription_init"]
    assert inits[0]["bonus_error"] is None
    _, game = _saved_pgn(events)
    assert game.headers["TimeControl"] == "1800+0"


def test_note_arbitre_ecrite_dans_le_pgn_combinee_au_clk(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None,
         {"type": "retranscription_set_clock", "move_index": 0, "value": "12:30"},
         {"type": "retranscription_set_arbiter", "move_index": 0, "color": "black", "value": "5"},
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        send_event, get_action, set_vb, web_server,
    )
    arb_events = [d for (n, d) in events if n == "retranscription_arbiter_set"]
    assert arb_events[0] == {"ok": True, "move_index": 0, "color": "black", "value": 5}
    _, game = _saved_pgn(events)
    node = game.next()
    assert node.comment == "[%clk 0:12:30] Arbitre +5 min Noirs"


def test_note_arbitre_seule_sans_horloge(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None,
         {"type": "retranscription_set_arbiter", "move_index": 0, "color": "white", "value": "2"},
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        send_event, get_action, set_vb, web_server,
    )
    _, game = _saved_pgn(events)
    assert game.next().comment == "Arbitre +2 min Blancs"


def test_note_arbitre_index_hors_limites_refuse(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [{"type": "retranscription_set_arbiter", "move_index": 0, "color": "white", "value": "2"},
         {"type": "retranscription_end", "result": "*"}],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        send_event, get_action, set_vb, web_server,
    )
    arb_events = [d for (n, d) in events if n == "retranscription_arbiter_set"]
    assert arb_events[0]["ok"] is False
    assert arb_events[0]["error"] == "illisible"


def test_note_arbitre_couleur_invalide_refusee(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None,
         {"type": "retranscription_set_arbiter", "move_index": 0, "color": "rouge", "value": "2"},
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        send_event, get_action, set_vb, web_server,
    )
    arb_events = [d for (n, d) in events if n == "retranscription_arbiter_set"]
    assert arb_events[0]["ok"] is False


def test_note_arbitre_minutes_illisibles_refusee_et_non_ecrite(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None,
         {"type": "retranscription_set_arbiter", "move_index": 0, "color": "white", "value": "abc"},
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        send_event, get_action, set_vb, web_server,
    )
    arb_events = [d for (n, d) in events if n == "retranscription_arbiter_set"]
    assert arb_events[0] == {"ok": False, "move_index": 0, "error": "illisible"}
    _, game = _saved_pgn(events)
    assert game.next().comment == ""


def test_note_arbitre_effacement(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None,
         {"type": "retranscription_set_arbiter", "move_index": 0, "color": "white", "value": "5"},
         {"type": "retranscription_set_arbiter", "move_index": 0, "color": "white", "value": ""},
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        send_event, get_action, set_vb, web_server,
    )
    arb_events = [d for (n, d) in events if n == "retranscription_arbiter_set"]
    assert arb_events[-1] == {"ok": True, "move_index": 0, "color": "white", "value": None}
    _, game = _saved_pgn(events)
    assert game.next().comment == ""


def test_undo_efface_la_note_arbitre_du_coup_annule(tmp_path, monkeypatch):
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
        {"type": "retranscription_set_arbiter", "move_index": 0, "color": "white", "value": "5"},
        {"type": "retranscription_undo"},
        "PLAY:d2d4",
        None,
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
    assert node.comment == ""  # la note du coup annulé ne doit pas être héritée


def test_resume_conserve_bonus_et_notes_arbitre(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events1, send1, get1, set_vb1, ws1 = _fake_queues(
        [None,
         {"type": "retranscription_set_arbiter", "move_index": 0, "color": "black", "value": "5"},
         {"type": "back_menu"}],
        moves_to_play=["e2e4"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob",
         "cadence": "90+30", "bonus_move": "40", "bonus_minutes": "30"},
        send1, get1, set_vb1, ws1,
    )
    assert retr.SAVE_PATH.exists()

    events2, send2, get2, set_vb2, ws2 = _fake_queues(
        [{"type": "retranscription_end", "result": "*"}],
    )
    retr.run_retranscription({"mode": "partie", "resume": True}, send2, get2, set_vb2, ws2)
    inits = [d for (n, d) in events2 if n == "retranscription_init"]
    assert inits[0]["arbiter_additions"] == {"0": {"color": "black", "minutes": 5}}
    assert inits[0]["bonus_error"] is None

    data, game = _saved_pgn(events2)
    assert game.headers["TimeControl"] == "40/5400:1800+30"
    assert game.next().comment == "Arbitre +5 min Noirs"
    assert data["bonus_move"] == "40"
    assert data["bonus_minutes"] == "30"


# ── Régression #435 : la cadence simple reste la base de comparaison même
# quand un bonus après coup transforme l'étiquette TimeControl écrite dans
# le PGN en forme à étapes (ex. "40/5400:1800+30") — avant la correction,
# clock_warning() lisait le temps initial/incrément sur CETTE forme (après
# transformation), échec silencieux de parsing -> plus aucune base de
# comparaison, donc plus aucun avertissement possible, quelle que soit la
# pendule saisie. Le test qui suivait ("sans bonus devient plausible avec
# bonus") passait alors à tort pour cette raison, pas pour celle testée :
# remplacé par les quatre cas ci-dessous, qui prouvent chacun un angle du
# comportement attendu.

def test_cadence_avec_increment_et_bonus_declare_reste_la_base(tmp_path, monkeypatch):
    """Cadence à incrément ET bonus après coup déclaré ensemble : la 2e
    pendule des Blancs doit pouvoir monter de l'incrément ET du bonus
    (franchi entre les deux pendules des Blancs) par rapport à la 1ère —
    714s = 590 (pendule précédente) + 5 (incrément, 1 coup) + 120 (bonus
    2 min, franchi au coup 2). Avant le correctif, l'incrément lu valait
    toujours 0 (parsing silencieusement en échec sur l'étiquette déjà
    transformée en forme à étapes) : le plafond retombait à 710s et cette
    pendule pourtant plausible était signalée à tort."""
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None, None,  # laisse "e2e4" puis "e7e5" se jouer
         {"type": "retranscription_set_clock", "move_index": 0, "value": "0:09:50"},
         None,  # laisse "g1f3" (2e coup des Blancs) se jouer
         {"type": "retranscription_set_clock", "move_index": 2, "value": "0:11:54"},
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4", "e7e5", "g1f3"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob",
         "cadence": "10+5", "bonus_move": "2", "bonus_minutes": "2"},
        send_event, get_action, set_vb, web_server,
    )
    clk_events = [d for (n, d) in events if n == "retranscription_clock_set"]
    assert clk_events[0]["warning"] is None  # 590s <= 600s (1ère pendule, temps initial)
    assert clk_events[1]["warning"] is None  # 714s <= 590 + 5 + 120 = 715s
    _, game = _saved_pgn(events)
    assert game.headers["TimeControl"] == "2/600:120+5"


def test_pendule_qui_remonte_du_seul_increment_pas_signalee(tmp_path, monkeypatch):
    """Une pendule qui remonte légitimement du seul incrément de la
    cadence n'est pas signalée, même avec un bonus après coup déclaré
    (coup 40, pas encore franchi ici) — c'est la présence même d'un
    bonus déclaré qui déclenchait le bug de lecture de la cadence."""
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None, None,  # laisse "e2e4" puis "e7e5" se jouer
         {"type": "retranscription_set_clock", "move_index": 0, "value": "0:09:55"},
         None,  # laisse "g1f3" (2e coup des Blancs) se jouer
         {"type": "retranscription_set_clock", "move_index": 2, "value": "0:10:00"},
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4", "e7e5", "g1f3"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob",
         "cadence": "10+5", "bonus_move": "40", "bonus_minutes": "5"},
        send_event, get_action, set_vb, web_server,
    )
    clk_events = [d for (n, d) in events if n == "retranscription_clock_set"]
    assert clk_events[0]["warning"] is None
    # 595s (pendule précédente des Blancs) + 5s (1 coup, incrément) = 600s
    # -> toujours plausible, malgré la hausse. Avant le correctif,
    # l'incrément valait 0 -> plafond retombé à 595s -> signalée à tort.
    assert clk_events[1]["warning"] is None


def test_pendule_au_dela_de_cadence_increment_et_bonus_signalee(tmp_path, monkeypatch):
    """Une pendule au-dessus de ce que permettent le temps initial,
    l'incrément ET le bonus déclaré reste signalée — le plafond demeure
    strict, il n'est pas simplement désactivé."""
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None,
         {"type": "retranscription_set_clock", "move_index": 0, "value": "0:12:06"},
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob",
         "cadence": "10+5", "bonus_move": "1", "bonus_minutes": "2"},
        send_event, get_action, set_vb, web_server,
    )
    clk_events = [d for (n, d) in events if n == "retranscription_clock_set"]
    # Plafond : 600 + 5 + 120 = 725s = 0:12:05 ; 0:12:06 le dépasse.
    assert clk_events[0]["warning"] == "implausible"


def test_premiere_pendule_comparee_au_temps_initial_malgre_bonus_declare(tmp_path, monkeypatch):
    """La première pendule d'un joueur reste comparée au temps initial de
    la cadence, même quand un bonus après coup est déclaré (pas encore
    franchi ici) — c'est exactement la lecture que le bug #435 cassait
    silencieusement dès qu'un bonus transformait l'étiquette TimeControl."""
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None,
         {"type": "retranscription_set_clock", "move_index": 0, "value": "0:10:01"},
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob",
         "cadence": "10+0", "bonus_move": "40", "bonus_minutes": "5"},
        send_event, get_action, set_vb, web_server,
    )
    clk_events = [d for (n, d) in events if n == "retranscription_clock_set"]
    # Bonus pas encore franchi (coup 40 non atteint) -> plafond = 600s
    # (temps initial seul) ; 601s (0:10:01) le dépasse -> signalé. Avant le
    # correctif, initial_seconds valait toujours None dès qu'un bonus était
    # déclaré -> aucune base -> jamais signalé, quelle que soit la pendule.
    assert clk_events[0]["warning"] == "implausible"


def test_pendule_implausible_sans_note_arbitre_devient_plausible_avec_note(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None, None,  # laisse "e2e4" puis "e7e5" se jouer
         {"type": "retranscription_set_arbiter", "move_index": 1, "color": "white", "value": "5"},
         None,  # laisse "g1f3" (2e coup des Blancs) se jouer
         {"type": "retranscription_set_clock", "move_index": 2, "value": "35:00"},
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4", "e7e5", "g1f3"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob", "cadence": "30 min"},
        send_event, get_action, set_vb, web_server,
    )
    clk_events = [d for (n, d) in events if n == "retranscription_clock_set"]
    # 1ère pendule des Blancs jamais saisie -> clock_warning compare au
    # temps initial (30 min) + la note arbitre (+5 min, notée au coup 1
    # des Noirs, donc avant le 2e coup des Blancs) -> 35:00 reste plausible.
    assert clk_events[0]["warning"] is None

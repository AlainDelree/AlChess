"""
nicsoft/tests/test_issue433_retrans_cote_spinner_clock_warning.py — AlChess

Issue #433 : deux petits défauts de l'écran de retranscription.

1. Les champs "Cote Blancs"/"Cote Noirs" (<input type="number">) affichaient
   un spinner haut/bas inutile (une cote vaut en général >1000) — retiré en
   CSS seulement (classe `.retrans-cote-input`), aucun autre champ numérique
   de l'appli n'est touché.
2. Une pendule saisie "impossible" (dépasse ce que l'incrément de la
   cadence peut expliquer depuis la pendule précédente du même joueur, ou
   depuis le temps initial pour sa première pendule saisie) est maintenant
   signalée par un avertissement NON bloquant — la valeur reste acceptée et
   écrite telle quelle dans le PGN (`clock_warning`/`clock_plausible`,
   isolées et testables, voir retranscription.py). 0:00:00 ne déclenche
   jamais d'avertissement ; "25" seul reste "illisible" (comportement
   inchangé, #433 point 3) — déjà couvert par
   test_issue428_retrans_cadence_clocks.py.
"""
import pathlib

import chess.pgn
import pytest

from nicsoft.modes.retranscription.retranscription import (
    clock_plausible, clock_warning, run_retranscription,
)

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
HTML_PATH = REPO_ROOT / "nicsoft" / "web" / "templates" / "index.html"
CSS_PATH = REPO_ROOT / "nicsoft" / "web" / "static" / "css" / "main.css"


# ── Point 1 : spinner retiré des deux champs de cote, rien d'autre ─────────

def test_les_deux_champs_cote_portent_la_classe_sans_spinner():
    html = HTML_PATH.read_text(encoding="utf-8")
    assert (
        'id="retrans-cote-blancs" class="cfg-input retrans-cote-input" '
        'type="number" min="0" step="1"'
    ) in html
    assert (
        'id="retrans-cote-noirs" class="cfg-input retrans-cote-input" '
        'type="number" min="0" step="1"'
    ) in html
    # La saisie/validation (min/step/type) ne change pas (contrainte issue) :
    # seule la classe CSS supplémentaire a été ajoutée.
    assert html.count("retrans-cote-input") == 2


def test_css_retire_bien_le_spinner_pour_cette_classe_seulement():
    css = CSS_PATH.read_text(encoding="utf-8")
    assert ".retrans-cote-input" in css
    assert "-webkit-appearance: none" in css
    assert "::-webkit-outer-spin-button" in css
    assert "::-webkit-inner-spin-button" in css


# ── clock_plausible() : règle isolée ────────────────────────────────────────

@pytest.mark.parametrize("new_seconds, base_seconds, increment, n_moves", [
    (1800, 1800, 0, 1),     # exactement au plafond -> plausible
    (1700, 1800, 0, 3),     # en dessous -> plausible (pendule qui descend)
    (1830, 1800, 10, 3),    # plafond relevé par l'incrément (1800+10*3=1830)
    (0, 1800, 0, 1),        # 0 toujours plausible, quel que soit le plafond
])
def test_clock_plausible_cas_acceptes(new_seconds, base_seconds, increment, n_moves):
    assert clock_plausible(new_seconds, base_seconds, increment, n_moves) is True


@pytest.mark.parametrize("new_seconds, base_seconds, increment, n_moves", [
    (3595, 1800, 0, 1),     # 0:59:55 dans une partie à 30 min sans incrément
    (1831, 1800, 10, 3),    # juste au-dessus du plafond avec incrément
])
def test_clock_plausible_cas_refuses(new_seconds, base_seconds, increment, n_moves):
    assert clock_plausible(new_seconds, base_seconds, increment, n_moves) is False


# ── clock_warning() : calcul du plafond à partir de l'historique saisi ─────

def test_clock_warning_premiere_pendule_du_joueur_utilise_le_temps_initial():
    # 1er coup des Blancs (idx 0) : plafond = temps initial + incrément*1.
    assert clock_warning({}, 0, 1800, 1800, 0) is False
    assert clock_warning({}, 0, 1801, 1800, 0) is True


def test_clock_warning_sans_cadence_connue_et_sans_pendule_precedente_aucun_avertissement():
    # Aucune base de comparaison (ni cadence, ni pendule précédente du
    # joueur) -> pas d'avertissement, même pour une valeur très élevée.
    assert clock_warning({}, 0, 999999, None, 0) is False


def test_clock_warning_saisie_eparse_remonte_a_la_derniere_pendule_du_meme_joueur():
    # Pendule des Blancs saisie seulement tous les 3 coups (idx 0, puis 6) —
    # la "pendule précédente" de #6 est bien celle de #0 (même joueur),
    # jamais celle du coup juste avant (#5, l'autre joueur).
    move_clocks = {"0": "0:30:00", "5": "0:10:00"}
    # 3 coups joués par les Blancs entre #0 et #6 -> plafond = 1800+10*3.
    assert clock_warning(move_clocks, 6, 1800 + 10 * 3, None, 10) is False
    assert clock_warning(move_clocks, 6, 1800 + 10 * 3 + 1, None, 10) is True


def test_clock_warning_zero_jamais_signale():
    assert clock_warning({"0": "1:00:00"}, 2, 0, 1800, 0) is False


def test_clock_warning_ignore_les_entrees_du_joueur_adverse():
    # Pendule des Noirs (idx 1) ne doit jamais servir de base à un calcul
    # pour les Blancs (idx 2).
    move_clocks = {"1": "0:00:05"}  # Noirs presque à zéro
    assert clock_warning(move_clocks, 2, 1800, 1800, 0) is False


# ── Intégration via run_retranscription() : avertissement non bloquant ─────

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
    data = saved[0]
    game = chess.pgn.read_game(
        __import__("io").StringIO(pathlib.Path(data["path"]).read_text(encoding="utf-8"))
    )
    return data, game


def test_pendule_impossible_signalee_mais_ecrite_telle_quelle(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None,  # laisse "e2e4" se jouer
         {"type": "retranscription_set_clock", "move_index": 0, "value": "59:55"},
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob", "cadence": "30 min"},
        send_event, get_action, set_vb, web_server,
    )
    clk_events = [d for (n, d) in events if n == "retranscription_clock_set"]
    assert clk_events[0] == {
        "ok": True, "move_index": 0, "value": "0:59:55", "warning": "implausible",
    }
    # Non bloquant : la valeur saisie est bien écrite dans le PGN.
    _, game = _saved_pgn(events)
    assert game.next().clock() == 59 * 60 + 55


def test_pendule_plausible_aucun_avertissement(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None,
         {"type": "retranscription_set_clock", "move_index": 0, "value": "29:00"},
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob", "cadence": "30 min"},
        send_event, get_action, set_vb, web_server,
    )
    clk_events = [d for (n, d) in events if n == "retranscription_clock_set"]
    assert clk_events[0] == {
        "ok": True, "move_index": 0, "value": "0:29:00", "warning": None,
    }


def test_pendule_a_zero_jamais_signalee(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None,
         {"type": "retranscription_set_clock", "move_index": 0, "value": "0:00"},
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob", "cadence": "30 min"},
        send_event, get_action, set_vb, web_server,
    )
    clk_events = [d for (n, d) in events if n == "retranscription_clock_set"]
    assert clk_events[0] == {
        "ok": True, "move_index": 0, "value": "0:00:00", "warning": None,
    }


def test_pendule_remontee_entre_deux_coups_du_meme_joueur_signalee(tmp_path, monkeypatch):
    """Cas explicitement testé par Alain : une pendule qui remonte de
    plusieurs minutes entre deux coups du MÊME joueur, sans cadence
    renseignée (donc sans base pour la première saisie, mais détectable
    dès la deuxième grâce à la pendule précédente de ce joueur)."""
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, set_vb, web_server = _fake_queues(
        [None, None,  # laisse "e2e4" puis "e7e5" se jouer
         {"type": "retranscription_set_clock", "move_index": 0, "value": "10:00"},
         None,  # laisse "g1f3" (2e coup des Blancs) se jouer
         {"type": "retranscription_set_clock", "move_index": 2, "value": "15:00"},
         {"type": "retranscription_end", "result": "*"}],
        moves_to_play=["e2e4", "e7e5", "g1f3"],
    )
    retr.run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},  # pas de cadence
        send_event, get_action, set_vb, web_server,
    )
    clk_events = [d for (n, d) in events if n == "retranscription_clock_set"]
    # 1ère pendule des Blancs : aucune base (pas de cadence) -> pas d'avertissement.
    assert clk_events[0]["warning"] is None
    # 2e pendule des Blancs : remonte de 10:00 à 15:00 sans incrément connu -> signalée.
    assert clk_events[1]["warning"] == "implausible"
    # Non bloquant malgré tout : le PGN garde bien les deux valeurs saisies.
    _, game = _saved_pgn(events)
    node = game.next()  # e2e4 (Blancs)
    assert node.clock() == 10 * 60
    node = node.next()  # e7e5 (Noirs, pas de temps saisi)
    assert node.clock() is None
    node = node.next()  # g1f3 (Blancs)
    assert node.clock() == 15 * 60

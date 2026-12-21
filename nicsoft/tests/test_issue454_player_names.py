"""
nicsoft/tests/test_issue454_player_names.py — AlChess

Issue #454 : Paramètres → « Mes noms de joueur » — enregistré localement
(data/config.json, même mécanisme que lichess_token/show_review_arrows),
rechargé au démarrage, utilisé en plus des identités apprises en session
(#451) pour orienter l'échiquier d'analyse sans jamais passer par Lichess
ni le formulaire Pédagogique après un redémarrage.

Couvre :
  (1) config_manager : défaut [], normalize_player_names (trim/dédoublonnage
      insensible casse+espaces), parse_player_names_input (champ "a, b, a "),
      add_player_name (ajout sans doublon, enregistré sur disque).
  (2) server.py::on_config_save : "player_names" reçu comme chaîne brute du
      champ Paramètres, normalisé avant écriture.
  (3) server.py::on_lichess_test_connection : pseudo confirmé (status="ok")
      ajouté sans doublon, liste à jour renvoyée dans le résultat — jamais
      pour un statut différent de "ok" (aucun appel réseau réel ici, jeton
      Lichess test_token() mocké comme test_issue306).
  (4) game.py::LichessGame._apply_game_full : pseudo réel (#431) persisté
      dès qu'il est connu, sans doublon à une reprise/reconnexion (nouvel
      appel avec le même pseudo).

Entièrement sans réseau ni matériel, data/config.json redirigé vers un
fichier temporaire (jamais le vrai fichier d'Alain).
"""
import pytest

import nicsoft.web.server as server
from nicsoft.core import config_manager as cm
from nicsoft.modes.lichess.game import LichessGame
from nicsoft.modes.lichess.game_client import GameClient
from nicsoft.tests.test_issue309_lichess_l2a import FakeBoard, FakeTransport, _make_recorder


@pytest.fixture
def isolated_config(tmp_path, monkeypatch):
    """Redirige config.json vers un fichier temporaire — jamais la vraie
    data/config.json d'Alain pendant les tests (même fixture que #306)."""
    cfg_file = tmp_path / "config.json"
    monkeypatch.setattr(cm, "CONFIG_FILE", cfg_file)
    return cfg_file


# ── config_manager : valeurs par défaut et fonctions pures ─────────────────

def test_default_config_player_names_vide():
    assert cm.DEFAULT_CONFIG["player_names"] == []


def test_normalize_player_names_trim_et_dedoublonne_insensible_casse():
    result = cm.normalize_player_names([" Alain ", "athanatos123", "ALAIN", "", "  ", "Athanatos123"])
    assert result == ["Alain", "athanatos123"]


def test_normalize_player_names_liste_vide():
    assert cm.normalize_player_names([]) == []
    assert cm.normalize_player_names(None) == []


def test_parse_player_names_input_virgules():
    result = cm.parse_player_names_input(" Alain ,athanatos123 , , Alain")
    assert result == ["Alain", "athanatos123"]


def test_parse_player_names_input_vide():
    assert cm.parse_player_names_input("") == []
    assert cm.parse_player_names_input(None) == []


def test_add_player_name_ajoute_et_enregistre(isolated_config):
    result = cm.add_player_name("Alain")
    assert result == ["Alain"]
    assert cm.load_config()["player_names"] == ["Alain"]


def test_add_player_name_aucun_doublon_casse_espaces(isolated_config):
    cm.save_config({"player_names": ["Alain"]})
    result = cm.add_player_name("  alain  ")
    assert result == ["Alain"]
    assert cm.load_config()["player_names"] == ["Alain"]


def test_add_player_name_ajoute_un_second_nom(isolated_config):
    cm.save_config({"player_names": ["Alain"]})
    result = cm.add_player_name("athanatos123")
    assert result == ["Alain", "athanatos123"]


def test_add_player_name_nom_vide_ne_change_rien(isolated_config):
    cm.save_config({"player_names": ["Alain"]})
    result = cm.add_player_name("   ")
    assert result == ["Alain"]
    assert cm.load_config()["player_names"] == ["Alain"]


# ── server.py::on_config_save ───────────────────────────────────────────────

def test_config_save_player_names_chaine_brute_normalisee(isolated_config, monkeypatch):
    monkeypatch.setattr(server, "emit", lambda *a, **k: None)
    server.on_config_save({"player_names": " Alain , athanatos123 , ALAIN "})
    assert cm.load_config()["player_names"] == ["Alain", "athanatos123"]


def test_config_save_player_names_remplace_la_liste_precedente(isolated_config, monkeypatch):
    monkeypatch.setattr(server, "emit", lambda *a, **k: None)
    cm.save_config({"player_names": ["Ancien"]})
    server.on_config_save({"player_names": "Nouveau"})
    assert cm.load_config()["player_names"] == ["Nouveau"]


def test_config_save_player_names_vide_vide_la_liste(isolated_config, monkeypatch):
    monkeypatch.setattr(server, "emit", lambda *a, **k: None)
    cm.save_config({"player_names": ["Alain"]})
    server.on_config_save({"player_names": ""})
    assert cm.load_config()["player_names"] == []


def test_config_save_sans_player_names_conserve_la_liste(isolated_config, monkeypatch):
    """Champ absent du payload (ex. un autre bouton Enregistrer) : ne doit
    jamais effacer la liste déjà enregistrée — même logique que les champs
    clé API/jeton Lichess (issues #304/#306)."""
    monkeypatch.setattr(server, "emit", lambda *a, **k: None)
    cm.save_config({"player_names": ["Alain"]})
    server.on_config_save({"llm_model": "x"})
    assert cm.load_config()["player_names"] == ["Alain"]


def test_config_get_renvoie_la_liste_enregistree(isolated_config, monkeypatch):
    cm.save_config({"player_names": ["Alain", "athanatos123"]})
    captured = {}
    monkeypatch.setattr(server, "emit", lambda event, data: captured.update(event=event, data=data))
    server.on_config_get({})
    assert captured["data"]["player_names"] == ["Alain", "athanatos123"]


# ── server.py::on_lichess_test_connection — ajout automatique du pseudo ────

class _FakeRequest:
    def __init__(self, sid):
        self.sid = sid


class _FakeSocketIO:
    def __init__(self):
        self.emitted = []

    def emit(self, event, data, to=None):
        self.emitted.append((event, data, to))


def _wait_emitted(fake_sio):
    import time
    for _ in range(50):
        if fake_sio.emitted:
            return
        time.sleep(0.02)


def test_lichess_test_connection_ok_ajoute_le_pseudo_sans_doublon(isolated_config, monkeypatch):
    cm.save_config({"player_names": ["Alain"]})
    monkeypatch.setattr(cm, "load_config", cm.load_config)  # réel, données isolées
    monkeypatch.setattr(server, "request", _FakeRequest("sid-1"))
    fake_sio = _FakeSocketIO()
    monkeypatch.setattr(server, "socketio", fake_sio)

    def fake_test_token(token):
        return {"status": "ok", "account": "athanatos123", "scopes": ["board:play"], "has_board_play": True}

    from nicsoft.modes.lichess import client as lichess_client
    monkeypatch.setattr(lichess_client, "test_token", fake_test_token)

    server.on_lichess_test_connection({"token": "lip_quelconque_1234567890"})
    _wait_emitted(fake_sio)

    assert len(fake_sio.emitted) == 1
    event, data, to = fake_sio.emitted[0]
    assert event == "lichess_test_result"
    assert to == "sid-1"
    assert data["player_names"] == ["Alain", "athanatos123"]
    assert cm.load_config()["player_names"] == ["Alain", "athanatos123"]


def test_lichess_test_connection_ok_pseudo_deja_connu_pas_de_doublon(isolated_config, monkeypatch):
    cm.save_config({"player_names": ["Athanatos123"]})
    monkeypatch.setattr(server, "request", _FakeRequest("sid-1"))
    fake_sio = _FakeSocketIO()
    monkeypatch.setattr(server, "socketio", fake_sio)

    def fake_test_token(token):
        return {"status": "ok", "account": "athanatos123", "scopes": [], "has_board_play": False}

    from nicsoft.modes.lichess import client as lichess_client
    monkeypatch.setattr(lichess_client, "test_token", fake_test_token)

    server.on_lichess_test_connection({"token": "lip_quelconque_1234567890"})
    _wait_emitted(fake_sio)

    _, data, _ = fake_sio.emitted[0]
    assert data["player_names"] == ["Athanatos123"]
    assert cm.load_config()["player_names"] == ["Athanatos123"]


def test_lichess_test_connection_invalide_ne_touche_pas_la_liste(isolated_config, monkeypatch):
    cm.save_config({"player_names": ["Alain"]})
    monkeypatch.setattr(server, "request", _FakeRequest("sid-1"))
    fake_sio = _FakeSocketIO()
    monkeypatch.setattr(server, "socketio", fake_sio)

    def fake_test_token(token):
        return {"status": "invalid"}

    from nicsoft.modes.lichess import client as lichess_client
    monkeypatch.setattr(lichess_client, "test_token", fake_test_token)

    server.on_lichess_test_connection({"token": "lip_quelconque_1234567890"})
    _wait_emitted(fake_sio)

    _, data, _ = fake_sio.emitted[0]
    assert "player_names" not in data
    assert cm.load_config()["player_names"] == ["Alain"]


# ── game.py::LichessGame._apply_game_full — pseudo réel persisté ───────────

def test_apply_game_full_persiste_le_pseudo_reel(isolated_config, monkeypatch):
    events, _, _ = _make_recorder(monkeypatch)
    board = FakeBoard()
    client = GameClient("lip_test", transport=FakeTransport())
    game = LichessGame(board, client, "gid_454", level=1, player_name="Vous",
                        clock_limit_s=900, clock_increment_s=10)

    game._apply_game_full({
        "white": {"id": "alain", "name": "Alain"}, "black": {"aiLevel": 1},
        "state": {"status": "started", "moves": ""},
    })

    assert game.player_name == "Alain"
    assert cm.load_config()["player_names"] == ["Alain"]


def test_apply_game_full_reconnexion_meme_pseudo_pas_de_doublon(isolated_config, monkeypatch):
    events, _, _ = _make_recorder(monkeypatch)
    board = FakeBoard()
    client = GameClient("lip_test", transport=FakeTransport())
    game = LichessGame(board, client, "gid_454b", level=1, player_name="Vous",
                        clock_limit_s=900, clock_increment_s=10)

    full_event = {
        "white": {"id": "alain", "name": "Alain"}, "black": {"aiLevel": 1},
        "state": {"status": "started", "moves": ""},
    }
    game._apply_game_full(full_event)
    game._apply_game_full(full_event)  # resynchronisation/reconnexion

    assert cm.load_config()["player_names"] == ["Alain"]

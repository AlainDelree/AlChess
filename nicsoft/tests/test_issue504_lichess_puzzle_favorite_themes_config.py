"""
nicsoft/tests/test_issue504_lichess_puzzle_favorite_themes_config.py —
AlChess

Issue #504, point 5 : favoris des thèmes des problèmes Lichess — mémorisés
dans data/config.json (`lichess_puzzle_favorite_themes`), même voie que
`lichess_puzzle_theme`, jamais localStorage. Le serveur ne garde que des
clés connues de `puzzle_themes.PUZZLE_THEME_KEYS`, sans doublon ; une
valeur abîmée ou absente (pas une liste, clé inconnue, None) donne une
liste vide, sans erreur — ni à l'écriture (`on_config_save`) ni à la
lecture (`on_config_get`, pour une valeur déjà mal formée directement dans
config.json, ex. éditée à la main ou écrite par une version antérieure).

Entièrement sans réseau ni matériel, data/config.json redirigé vers un
fichier temporaire (même fixture que test_issue454_player_names.py)."""
import json

import pytest

import nicsoft.web.server as server
from nicsoft.core import config_manager as cm
from nicsoft.modes.lichess.puzzle_themes import PUZZLE_THEME_KEYS


@pytest.fixture
def isolated_config(tmp_path, monkeypatch):
    cfg_file = tmp_path / "config.json"
    monkeypatch.setattr(cm, "CONFIG_FILE", cfg_file)
    return cfg_file


# ── config_manager : valeur par défaut et fonction pure ─────────────────────

def test_default_config_favorite_themes_vide():
    assert cm.DEFAULT_CONFIG["lichess_puzzle_favorite_themes"] == []


def test_normalize_favorite_puzzle_themes_filtre_cles_inconnues_et_dedoublonne():
    result = cm.normalize_favorite_puzzle_themes(["fork", "inventee", "pin", "fork", "skewer"])
    assert result == ["fork", "pin", "skewer"]


def test_normalize_favorite_puzzle_themes_garde_lordre_recu():
    result = cm.normalize_favorite_puzzle_themes(["skewer", "fork"])
    assert result == ["skewer", "fork"]


@pytest.mark.parametrize("raw", [None, "fork", 42, {"fork": True}, True])
def test_normalize_favorite_puzzle_themes_valeur_abimee_donne_liste_vide(raw):
    assert cm.normalize_favorite_puzzle_themes(raw) == []


def test_normalize_favorite_puzzle_themes_toutes_les_cles_connues_acceptees():
    result = cm.normalize_favorite_puzzle_themes(list(PUZZLE_THEME_KEYS))
    assert result == list(PUZZLE_THEME_KEYS)


# ── server.py::on_config_save — écriture ────────────────────────────────────

def test_config_save_favorite_themes_filtre_et_dedoublonne(isolated_config, monkeypatch):
    monkeypatch.setattr(server, "emit", lambda *a, **k: None)
    server.on_config_save({"lichess_puzzle_favorite_themes": ["fork", "pas_un_theme", "fork", "pin"]})
    assert cm.load_config()["lichess_puzzle_favorite_themes"] == ["fork", "pin"]


def test_config_save_favorite_themes_valeur_abimee_donne_liste_vide(isolated_config, monkeypatch):
    monkeypatch.setattr(server, "emit", lambda *a, **k: None)
    server.on_config_save({"lichess_puzzle_favorite_themes": "fork"})
    assert cm.load_config()["lichess_puzzle_favorite_themes"] == []


def test_config_save_favorite_themes_remplace_la_liste_precedente(isolated_config, monkeypatch):
    monkeypatch.setattr(server, "emit", lambda *a, **k: None)
    cm.save_config({"lichess_puzzle_favorite_themes": ["fork"]})
    server.on_config_save({"lichess_puzzle_favorite_themes": ["pin", "skewer"]})
    assert cm.load_config()["lichess_puzzle_favorite_themes"] == ["pin", "skewer"]


def test_config_save_sans_le_champ_ne_touche_pas_les_favoris(isolated_config, monkeypatch):
    monkeypatch.setattr(server, "emit", lambda *a, **k: None)
    cm.save_config({"lichess_puzzle_favorite_themes": ["fork"]})
    server.on_config_save({"lichess_puzzle_theme": "pin"})
    assert cm.load_config()["lichess_puzzle_favorite_themes"] == ["fork"]


# ── server.py::on_config_get — lecture (réparation d'une valeur abîmée déjà
#    présente sur disque, ex. éditée à la main) ─────────────────────────────

def _captured_config_data(monkeypatch):
    captured = {}

    def fake_emit(event, data=None, **kwargs):
        if event == "config_data":
            captured["data"] = data

    monkeypatch.setattr(server, "emit", fake_emit)
    return captured


def test_config_get_reparation_valeur_abimee_sur_disque(isolated_config, monkeypatch):
    isolated_config.write_text(
        json.dumps({"lichess_puzzle_favorite_themes": "pas-une-liste"}), encoding="utf-8",
    )
    captured = _captured_config_data(monkeypatch)
    server.on_config_get({})
    assert captured["data"]["lichess_puzzle_favorite_themes"] == []


def test_config_get_filtre_cles_inconnues_sur_disque(isolated_config, monkeypatch):
    isolated_config.write_text(
        json.dumps({"lichess_puzzle_favorite_themes": ["fork", "inventee", "fork"]}), encoding="utf-8",
    )
    captured = _captured_config_data(monkeypatch)
    server.on_config_get({})
    assert captured["data"]["lichess_puzzle_favorite_themes"] == ["fork"]


def test_config_get_absent_du_fichier_donne_liste_vide(isolated_config, monkeypatch):
    isolated_config.write_text(json.dumps({}), encoding="utf-8")
    captured = _captured_config_data(monkeypatch)
    server.on_config_get({})
    assert captured["data"]["lichess_puzzle_favorite_themes"] == []

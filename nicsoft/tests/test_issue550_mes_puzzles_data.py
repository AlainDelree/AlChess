"""
nicsoft/tests/test_issue550_mes_puzzles_data.py — AlChess (issue #550)

Tests directs de nicsoft/modes/puzzles_perso/mes_puzzles_data.py — CRUD,
écriture atomique avec sauvegarde, et garde contre un fichier abîmé (jamais
écrasé, voir docstring du module). Chemin de données entièrement temporaire
(config.MES_PUZZLES_PATH redirigé vers tmp_path) — aucun fichier personnel
d'Alain n'est lu ni écrit.
"""

import json

import chess
import pytest

from nicsoft import config
from nicsoft.modes.puzzles_perso import mes_puzzles_data as d

_FEN_DEPART = chess.Board().fen()


@pytest.fixture(autouse=True)
def _mes_puzzles_path_isolee(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MES_PUZZLES_PATH", tmp_path / "mes_puzzles" / "mes_puzzles.json")


def _ajouter_defaut(**overrides):
    base = dict(
        nom="Punir la gaffe", adversaire="Dupont", type_="fautes", fen=_FEN_DEPART,
        camp_alain="blancs", solution_sans=["e4"],
    )
    base.update(overrides)
    return d.ajouter(**base)


def test_lister_vide_si_fichier_absent():
    assert d.lister() == []
    assert d.est_corrompu() is False


def test_ajouter_puis_lister():
    entree = _ajouter_defaut()
    assert entree is not None
    assert entree["id"] == "punir_la_gaffe"
    assert entree["essais"] == []
    assert entree["solution_uci"] == []
    liste = d.lister()
    assert len(liste) == 1
    assert liste[0]["nom"] == "Punir la gaffe"


def test_ajouter_ecriture_atomique_et_contenu_disque(tmp_path):
    _ajouter_defaut()
    disque = json.loads(config.MES_PUZZLES_PATH.read_text(encoding="utf-8"))
    assert len(disque) == 1
    assert disque[0]["adversaire"] == "Dupont"
    # Aucun fichier temporaire résiduel après une écriture réussie.
    assert list(config.MES_PUZZLES_PATH.parent.glob("*.tmp")) == []


@pytest.mark.parametrize("champ,valeur", [
    ("nom", ""), ("adversaire", ""), ("type_", "autre"), ("solution_sans", []),
])
def test_ajouter_refuse_si_champ_obligatoire_invalide(champ, valeur):
    kwargs = dict(
        nom="X", adversaire="Y", type_="fautes", fen=_FEN_DEPART,
        camp_alain="blancs", solution_sans=["e4"],
    )
    kwargs[champ] = valeur
    assert d.ajouter(**kwargs) is None
    assert d.lister() == []


def test_ajouter_refuse_si_fen_illegale():
    assert _ajouter_defaut(fen="pas une fen") is None


def test_ajouter_suffixe_id_sur_collision():
    e1 = _ajouter_defaut()
    e2 = _ajouter_defaut(adversaire="Martin")
    assert e1["id"] == "punir_la_gaffe"
    assert e2["id"] == "punir_la_gaffe_2"


def test_modifier_change_seulement_les_champs_fournis():
    e = _ajouter_defaut()
    e2 = d.modifier(e["id"], nom="Nouveau nom")
    assert e2["nom"] == "Nouveau nom"
    assert e2["adversaire"] == "Dupont"
    assert e2["id"] == e["id"]


def test_modifier_sauvegarde_datee_avant_ecriture(tmp_path):
    e = _ajouter_defaut()
    assert list(config.MES_PUZZLES_PATH.parent.glob("*.backup_*")) == []
    d.modifier(e["id"], nom="Autre nom")
    assert len(list(config.MES_PUZZLES_PATH.parent.glob("*.backup_*"))) == 1


def test_modifier_id_inconnu_renvoie_none():
    assert d.modifier("inconnu", nom="X") is None


def test_modifier_refuse_si_resultat_invalide():
    e = _ajouter_defaut()
    assert d.modifier(e["id"], solution_sans=[]) is None
    # Rien n'a changé sur le disque.
    assert d.get_by_id(e["id"])["solution_sans"] == ["e4"]


def test_supprimer():
    e = _ajouter_defaut()
    assert d.supprimer(e["id"]) is True
    assert d.lister() == []


def test_supprimer_id_inconnu():
    assert d.supprimer("inconnu") is False


def test_get_by_id():
    e = _ajouter_defaut()
    assert d.get_by_id(e["id"])["nom"] == "Punir la gaffe"
    assert d.get_by_id("inconnu") is None


def test_lister_adversaires_tries_sans_doublon():
    _ajouter_defaut(nom="A", adversaire="Zorro")
    _ajouter_defaut(nom="B", adversaire="Albert")
    _ajouter_defaut(nom="C", adversaire="Zorro")
    assert d.lister_adversaires() == ["Albert", "Zorro"]


def test_trouver_doublon_meme_adversaire_meme_position():
    _ajouter_defaut()
    assert d.trouver_doublon("Dupont", _FEN_DEPART) is not None
    assert d.trouver_doublon("dupont", _FEN_DEPART) is not None  # insensible à la casse


def test_trouver_doublon_absent_si_adversaire_different():
    _ajouter_defaut()
    assert d.trouver_doublon("Martin", _FEN_DEPART) is None


def test_trouver_doublon_absent_si_exclude_id():
    e = _ajouter_defaut()
    assert d.trouver_doublon("Dupont", _FEN_DEPART, exclude_id=e["id"]) is None


def test_fichier_corrompu_ne_plante_jamais_et_nest_jamais_ecrase():
    config.MES_PUZZLES_PATH.parent.mkdir(parents=True, exist_ok=True)
    config.MES_PUZZLES_PATH.write_text("{ceci n'est pas du json", encoding="utf-8")

    assert d.est_corrompu() is True
    assert d.lister() == []
    assert d.lister_adversaires() == []
    assert d.get_by_id("quoi_que_ce_soit") is None

    assert _ajouter_defaut() is None
    assert d.modifier("x", nom="y") is None
    assert d.supprimer("x") is False

    # Le fichier abîmé n'a jamais été touché.
    assert config.MES_PUZZLES_PATH.read_text(encoding="utf-8") == "{ceci n'est pas du json"


def test_fichier_avec_entree_invalide_ecarte_silencieusement(tmp_path):
    config.MES_PUZZLES_PATH.parent.mkdir(parents=True, exist_ok=True)
    config.MES_PUZZLES_PATH.write_text(json.dumps([
        {"nom": "ok", "adversaire": "A", "type": "fautes", "fen": _FEN_DEPART,
         "camp_alain": "blancs", "solution_sans": ["e4"]},
        {"nom": "sans adversaire", "adversaire": "", "type": "fautes", "fen": _FEN_DEPART,
         "camp_alain": "blancs", "solution_sans": ["e4"]},
    ]), encoding="utf-8")
    liste = d.lister()
    assert len(liste) == 1
    assert liste[0]["nom"] == "ok"
    assert d.est_corrompu() is False

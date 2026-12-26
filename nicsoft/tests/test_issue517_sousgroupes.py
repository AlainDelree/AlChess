"""
nicsoft/tests/test_issue517_sousgroupes.py — NicLink

Tests issue #517 : rangement des lignes personnelles de « Mes lignes » en
sous-groupes (nicsoft/modes/exercices/sousgroupes.py), et nom facultatif
d'une ligne (champ "titre", import_lignes.py + stats.py::_line_label).

Aucun test n'écrit dans un vrai fichier de l'utilisateur : SOUSGROUPES_JSON
et MES_LIGNES_JSON sont systématiquement redirigés vers tmp_path.
"""
import json
import logging

import pytest

from nicsoft.modes.exercices import exercices as ex_module
from nicsoft.modes.exercices import import_lignes
from nicsoft.modes.exercices import sousgroupes as sg
from nicsoft.modes.exercices import stats as ex_stats


@pytest.fixture
def isole_sousgroupes(tmp_path, monkeypatch):
    path = tmp_path / "mes_lignes_sousgroupes.json"
    monkeypatch.setattr(sg, "SOUSGROUPES_JSON", path)
    return path


def _ligne(id_, nom, source=None):
    return {"id": id_, "nom": nom, "source": source or f"{id_}.pgn", "line": ["e2e4"]}


# ── validate_nom ─────────────────────────────────────────────────────────────

def test_validate_nom_vide_ou_espaces_refuse():
    assert sg.validate_nom("") is None
    assert sg.validate_nom("   ") is None
    assert sg.validate_nom(None) is None
    assert sg.validate_nom(123) is None


def test_validate_nom_trop_long_refuse():
    assert sg.validate_nom("a" * 61) is None
    assert sg.validate_nom("a" * 60) == "a" * 60


def test_validate_nom_retire_espaces_de_bord():
    assert sg.validate_nom("  Variante italienne  ") == "Variante italienne"


def test_validate_nom_non_rangees_pas_reserve():
    """Point 8 de l'issue : "Non rangées" n'est pas un nom réservé."""
    assert sg.validate_nom("Non rangées") == "Non rangées"


def test_validate_nom_accents_guillemets_balises():
    nom = "Slave d'échange <b>test</b> « citation »"
    assert sg.validate_nom(nom) == nom


# ── set_sousgroupe / apply_sousgroupes — rangement de base ──────────────────

def test_ranger_puis_lire(isole_sousgroupes):
    lignes = [_ligne("a", "Groupe"), _ligne("b", "Groupe")]
    assert sg.set_sousgroupe(lignes, ["a"], "Italienne") is True
    sg.apply_sousgroupes(lignes)
    assert lignes[0]["sousgroupe"] == "Italienne"
    assert lignes[1]["sousgroupe"] is None


def test_retirer_du_sousgroupe(isole_sousgroupes):
    lignes = [_ligne("a", "Groupe")]
    sg.set_sousgroupe(lignes, ["a"], "Italienne")
    assert sg.set_sousgroupe(lignes, ["a"], None) is True
    sg.apply_sousgroupes(lignes)
    assert lignes[0]["sousgroupe"] is None


def test_renommer_sousgroupe_reassigne_toutes_ses_lignes(isole_sousgroupes):
    """Renommer = ranger les lignes déjà dans ce sous-groupe vers un nouveau
    nom — l'ancien disparaît tout seul (plus aucune ligne n'y pointe)."""
    lignes = [_ligne("a", "Groupe"), _ligne("b", "Groupe"), _ligne("c", "Groupe")]
    sg.set_sousgroupe(lignes, ["a", "b"], "Ancien nom")
    sg.set_sousgroupe(lignes, ["a", "b"], "Nouveau nom")
    sg.apply_sousgroupes(lignes)
    assert lignes[0]["sousgroupe"] == "Nouveau nom"
    assert lignes[1]["sousgroupe"] == "Nouveau nom"
    assert lignes[2]["sousgroupe"] is None
    data = json.loads(isole_sousgroupes.read_text())
    noms = {v["sousgroupe"] for v in data["lignes"].values()}
    assert noms == {"Nouveau nom"}


def test_selection_vide_ne_fait_rien(isole_sousgroupes):
    lignes = [_ligne("a", "Groupe")]
    assert sg.set_sousgroupe(lignes, [], "Italienne") is False
    assert sg.set_sousgroupe(lignes, ["id_inconnu"], "Italienne") is False
    assert not isole_sousgroupes.exists()


def test_selection_plusieurs_groupes_refusee(isole_sousgroupes):
    lignes = [_ligne("a", "Groupe1"), _ligne("b", "Groupe2")]
    assert sg.set_sousgroupe(lignes, ["a", "b"], "Italienne") is False
    assert not isole_sousgroupes.exists()


def test_ligne_sans_source_ignoree(isole_sousgroupes):
    lignes = [{"id": "a", "nom": "Groupe", "line": ["e2e4"]}]  # pas de "source"
    # La sélection est bien du même groupe (valide), mais rien n'a de
    # "source" à enregistrer — ne doit jamais lever d'exception.
    assert sg.set_sousgroupe(lignes, ["a"], "Italienne") is True
    sg.apply_sousgroupes(lignes)
    assert lignes[0].get("sousgroupe") is None


# ── Fichier séparé de mes_lignes.json, indexé par "source" ──────────────────

def test_reimport_garde_le_rangement(isole_sousgroupes):
    """Réimporter les mêmes fichiers (même "source") garde le rangement."""
    lignes = [_ligne("a", "Groupe", source="ruy_lopez.pgn")]
    sg.set_sousgroupe(lignes, ["a"], "Italienne")
    # Simule un réimport : nouvelle liste d'objets, mêmes "source".
    lignes_reimportees = [_ligne("a2", "Groupe", source="ruy_lopez.pgn")]
    sg.apply_sousgroupes(lignes_reimportees)
    assert lignes_reimportees[0]["sousgroupe"] == "Italienne"


def test_ligne_disparue_puis_revenue(isole_sousgroupes):
    """Une ligne absente de l'import garde son rangement en réserve, sans
    rien afficher ; si elle revient (même "source"), le rangement
    réapparaît."""
    lignes = [_ligne("a", "Groupe", source="x.pgn"), _ligne("b", "Groupe", source="y.pgn")]
    sg.set_sousgroupe(lignes, ["a", "b"], "Italienne")

    # "x.pgn" disparaît de l'import suivant.
    lignes_sans_x = [_ligne("b2", "Groupe", source="y.pgn")]
    sg.apply_sousgroupes(lignes_sans_x)
    assert lignes_sans_x[0]["sousgroupe"] == "Italienne"
    # Le rangement de "x.pgn" reste en réserve dans le fichier.
    data = json.loads(isole_sousgroupes.read_text())
    assert "x.pgn" in data["lignes"]

    # "x.pgn" revient (même source) : son rangement réapparaît.
    lignes_retour = [_ligne("a3", "Groupe", source="x.pgn")]
    sg.apply_sousgroupes(lignes_retour)
    assert lignes_retour[0]["sousgroupe"] == "Italienne"


def test_changement_de_groupe_invalide_le_rangement(isole_sousgroupes):
    """Si une ligne change de groupe, son ancien rangement ne s'applique
    plus dans le nouveau groupe (reste en réserve, inchangé)."""
    lignes = [_ligne("a", "Groupe Un", source="x.pgn")]
    sg.set_sousgroupe(lignes, ["a"], "Italienne")

    lignes_nouveau_groupe = [_ligne("a2", "Groupe Deux", source="x.pgn")]
    sg.apply_sousgroupes(lignes_nouveau_groupe)
    assert lignes_nouveau_groupe[0]["sousgroupe"] is None

    # Mais si la ligne revient dans son groupe d'origine, le rangement
    # réapparaît (jamais perdu, seulement "en réserve").
    lignes_retour = [_ligne("a3", "Groupe Un", source="x.pgn")]
    sg.apply_sousgroupes(lignes_retour)
    assert lignes_retour[0]["sousgroupe"] == "Italienne"


# ── Entrée abîmée dans "lignes" (issue #518, point 8) ───────────────────────

def test_entree_abimee_texte_ignoree_autres_lignes_ok(isole_sousgroupes, caplog):
    """Une seule entrée abîmée (un texte au lieu d'un objet) ne doit plus
    faire planter apply_sousgroupes ni empêcher le chargement des autres
    lignes — elle retombe sur "non rangée", avec un avertissement."""
    sg.set_sousgroupe([_ligne("a", "Groupe", source="bonne.pgn")], ["a"], "Italienne")
    data = sg.load_sousgroupes()
    data["lignes"]["abimee.pgn"] = "pas un objet"
    sg.save_sousgroupes(data)

    lignes = [_ligne("a", "Groupe", source="bonne.pgn"), _ligne("b", "Groupe", source="abimee.pgn")]
    with caplog.at_level(logging.WARNING, logger="NL exercices.sousgroupes"):
        sg.apply_sousgroupes(lignes)
    assert lignes[0]["sousgroupe"] == "Italienne"
    assert lignes[1]["sousgroupe"] is None
    assert any("abîmée" in r.message for r in caplog.records)


def test_entree_abimee_liste_ignoree(isole_sousgroupes):
    data = sg.load_sousgroupes()
    data["lignes"]["abimee.pgn"] = ["pas", "un", "objet"]
    sg.save_sousgroupes(data)
    lignes = [_ligne("a", "Groupe", source="abimee.pgn")]
    sg.apply_sousgroupes(lignes)  # ne lève pas
    assert lignes[0]["sousgroupe"] is None


def test_sousgroupe_abime_pas_un_texte_ignore(isole_sousgroupes, caplog):
    """"sousgroupe" lui-même abîmé (une liste au lieu d'un texte) : même
    traitement — ligne ignorée (non rangée), avertissement, rien ne plante."""
    data = sg.load_sousgroupes()
    data["lignes"]["x.pgn"] = {"groupe": "Groupe", "sousgroupe": ["pas", "un", "texte"]}
    sg.save_sousgroupes(data)
    lignes = [_ligne("a", "Groupe", source="x.pgn")]
    with caplog.at_level(logging.WARNING, logger="NL exercices.sousgroupes"):
        sg.apply_sousgroupes(lignes)
    assert lignes[0]["sousgroupe"] is None
    assert any("abîmé" in r.message for r in caplog.records)


def test_entree_abimee_et_sousgroupe_abime_melanges_avec_entrees_valides(isole_sousgroupes):
    """Plusieurs entrées abîmées de natures différentes, mélangées à des
    entrées valides dans le même fichier : seules les valides survivent."""
    sg.set_sousgroupe([_ligne("a", "Groupe", source="bonne.pgn")], ["a"], "Italienne")
    data = sg.load_sousgroupes()
    data["lignes"]["abimee1.pgn"] = "texte"
    data["lignes"]["abimee2.pgn"] = {"groupe": "Groupe", "sousgroupe": 42}
    sg.save_sousgroupes(data)

    lignes = [
        _ligne("a", "Groupe", source="bonne.pgn"),
        _ligne("b", "Groupe", source="abimee1.pgn"),
        _ligne("c", "Groupe", source="abimee2.pgn"),
    ]
    sg.apply_sousgroupes(lignes)  # ne lève pas
    assert lignes[0]["sousgroupe"] == "Italienne"
    assert lignes[1]["sousgroupe"] is None
    assert lignes[2]["sousgroupe"] is None


# ── Fichier absent ou abîmé ──────────────────────────────────────────────────

def test_fichier_absent_aucun_sousgroupe(isole_sousgroupes):
    assert not isole_sousgroupes.exists()
    data = sg.load_sousgroupes()
    assert data == {"lignes": {}}


def test_fichier_abime_log_et_copie_de_sauvegarde(isole_sousgroupes, caplog):
    isole_sousgroupes.write_text("{ceci n'est pas du json", encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger="NL exercices.sousgroupes"):
        data = sg.load_sousgroupes()
    assert data == {"lignes": {}}
    assert any("abîmé" in r.message for r in caplog.records)
    backup = isole_sousgroupes.with_suffix(isole_sousgroupes.suffix + ".bak")
    assert backup.exists()
    assert backup.read_text(encoding="utf-8") == "{ceci n'est pas du json"


def test_fichier_abime_jamais_ecrase_sans_copie(isole_sousgroupes):
    """load_sousgroupes() (toujours appelé avant toute écriture, voir
    set_sousgroupe) copie le fichier abîmé AVANT que save_sousgroupes() ne
    le remplace par des données neuves."""
    isole_sousgroupes.write_text("[1, 2, 3]", encoding="utf-8")  # JSON valide, mais pas un objet "lignes"
    lignes = [_ligne("a", "Groupe")]
    assert sg.set_sousgroupe(lignes, ["a"], "Italienne") is True
    backup = isole_sousgroupes.with_suffix(isole_sousgroupes.suffix + ".bak")
    assert backup.exists()
    assert backup.read_text(encoding="utf-8") == "[1, 2, 3]"
    # Le fichier principal porte maintenant le nouveau rangement.
    data = json.loads(isole_sousgroupes.read_text())
    assert data["lignes"]


def test_ecriture_atomique_fichier_temporaire_absent_apres(isole_sousgroupes):
    lignes = [_ligne("a", "Groupe")]
    sg.set_sousgroupe(lignes, ["a"], "Italienne")
    tmp = isole_sousgroupes.with_suffix(isole_sousgroupes.suffix + ".tmp")
    assert not tmp.exists()
    assert isole_sousgroupes.exists()


# ── get_mes_lignes() pose le champ "sousgroupe" ─────────────────────────────

def test_get_mes_lignes_pose_sousgroupe(tmp_path, monkeypatch, isole_sousgroupes):
    mlj = tmp_path / "mes_lignes.json"
    mlj.write_text(json.dumps([_ligne("a", "Groupe", source="x.pgn")]), encoding="utf-8")
    monkeypatch.setattr(ex_module, "MES_LIGNES_JSON", mlj)
    lignes = [_ligne("a", "Groupe", source="x.pgn")]
    sg.set_sousgroupe(lignes, ["a"], "Italienne")

    result = ex_module.get_mes_lignes()
    assert result[0]["sousgroupe"] == "Italienne"


def test_get_mes_lignes_sans_rangement_sousgroupe_none(tmp_path, monkeypatch, isole_sousgroupes):
    mlj = tmp_path / "mes_lignes.json"
    mlj.write_text(json.dumps([_ligne("a", "Groupe", source="x.pgn")]), encoding="utf-8")
    monkeypatch.setattr(ex_module, "MES_LIGNES_JSON", mlj)

    result = ex_module.get_mes_lignes()
    assert result[0]["sousgroupe"] is None


# ── drill_sousgroupe_unique ──────────────────────────────────────────────────

def test_drill_sousgroupe_unique_toutes_pareilles():
    lignes = [
        {"nom": "Groupe", "sousgroupe": "Italienne"},
        {"nom": "Groupe", "sousgroupe": "Italienne"},
    ]
    assert ex_module.drill_sousgroupe_unique(lignes) == "Italienne"


def test_drill_sousgroupe_unique_melangees():
    lignes = [
        {"nom": "Groupe", "sousgroupe": "Italienne"},
        {"nom": "Groupe", "sousgroupe": "Espagnole"},
    ]
    assert ex_module.drill_sousgroupe_unique(lignes) is None


def test_drill_sousgroupe_unique_sans_groupe_commun():
    """Pas de sens d'afficher un sous-groupe sans groupe commun."""
    lignes = [
        {"nom": "Groupe1", "sousgroupe": "Italienne"},
        {"nom": "Groupe2", "sousgroupe": "Italienne"},
    ]
    assert ex_module.drill_sousgroupe_unique(lignes) is None


def test_drill_sousgroupe_unique_non_rangees():
    lignes = [{"nom": "Groupe", "sousgroupe": None}, {"nom": "Groupe", "sousgroupe": None}]
    assert ex_module.drill_sousgroupe_unique(lignes) is None


# ── Partie D : nom de ligne (champ "titre") ─────────────────────────────────

_PGN_AVEC_VARIATION = """[Event "Test"]
[Variation "Slave d'échange"]
[White "Blancs"]
[Black "Noirs"]

1. d4 d5 2. c4 c6 *
"""

_PGN_SANS_VARIATION = """[Event "Test"]
[White "Blancs"]
[Black "Noirs"]

1. d4 d5 *
"""

_PGN_VARIATION_POINT_INTERROGATION = """[Event "Test"]
[Variation "?"]
[White "Blancs"]
[Black "Noirs"]

1. d4 d5 *
"""


def test_import_lit_titre_depuis_variation():
    entry, err = import_lignes._parse_pgn_content("slave.pgn", _PGN_AVEC_VARIATION)
    assert err == ""
    assert entry["titre"] == "Slave d'échange"


def test_import_sans_variation_pas_de_titre():
    entry, err = import_lignes._parse_pgn_content("x.pgn", _PGN_SANS_VARIATION)
    assert err == ""
    assert "titre" not in entry


def test_import_variation_point_interrogation_pas_de_titre():
    entry, err = import_lignes._parse_pgn_content("x.pgn", _PGN_VARIATION_POINT_INTERROGATION)
    assert err == ""
    assert "titre" not in entry


def test_import_from_web_meme_parsing(tmp_path, monkeypatch):
    """import_from_web/preview_from_web réutilisent _parse_pgn_content —
    même lecture du titre (point 9 : import page web ET ligne de commande).
    MES_LIGNES_JSON redirigé vers tmp_path : jamais le vrai fichier."""
    mlj = tmp_path / "mes_lignes.json"
    monkeypatch.setattr(import_lignes, "MES_LIGNES_JSON", mlj)
    result = import_lignes.import_from_web([{"name": "slave.pgn", "content": _PGN_AVEC_VARIATION}])
    assert result["ok"] is True
    saved = json.loads(mlj.read_text(encoding="utf-8"))
    assert saved[0]["titre"] == "Slave d'échange"


# ── _line_label (stats.py) : nom d'abord, puis le texte actuel ─────────────

def test_line_label_avec_titre_et_desc():
    ligne = {"titre": "Slave d'échange", "desc": "Une belle ligne", "nom": "Groupe"}
    assert ex_stats._line_label(ligne) == "Slave d'échange — Une belle ligne"


def test_line_label_avec_titre_sans_desc_utilise_les_coups():
    ligne = {"titre": "Slave d'échange", "line": ["d2d4", "d7d5", "c2c4", "c7c6"], "nom": "Groupe"}
    label = ex_stats._line_label(ligne)
    assert label.startswith("Slave d'échange — ")
    assert "1.d4" in label or "1. d4" in label or "d4" in label


def test_line_label_sans_titre_inchange():
    ligne = {"desc": "Une belle ligne", "nom": "Groupe"}
    assert ex_stats._line_label(ligne) == "Une belle ligne"


def test_line_label_titre_vide_ignore():
    ligne = {"titre": "   ", "desc": "Une belle ligne", "nom": "Groupe"}
    assert ex_stats._line_label(ligne) == "Une belle ligne"

"""
nicsoft/tests/test_issue464_finale_finales.py — AlChess (issue #464, socle B bis)

Socle du mode Finales (portage ChessCoach, voir docs/contexte/finales.md) :
bibliothèque JSON de positions-types et mats fournis
(nicsoft/modes/finales/finales.py) — inspiré de test_issue157_finales_categories.py
et test_issue157_mats_fournis.py de ChessCoach, SANS les parties qui
lancent un vrai Stockfish (interdit par la consigne de cette issue) : la
légalité des mats fournis est vérifiée uniquement avec python-chess.

Chemin de données entièrement temporaire (config.FINALES_PATH redirigé vers
tmp_path) — aucun fichier personnel d'Alain n'est lu ni écrit.
"""

import json

import chess
import pytest

from nicsoft import config
from nicsoft.modes.finales import finales


@pytest.fixture(autouse=True)
def _finales_path_isolee(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FINALES_PATH", tmp_path / "finales.json")
    yield


# ── Compatibilité : lecture/écriture avec et sans champ "categorie" ─────────

def test_entree_sans_categorie_lue_comme_finale():
    entries = finales.get_finales()
    assert len(entries) == 1  # amorce _SEED_FINALES
    assert entries[0]["categorie"] == "finale"
    # Le fichier amorcé sur disque ne porte PAS le champ "categorie" :
    # get_finales() ne l'a pas réécrit.
    disque = json.loads(config.FINALES_PATH.read_text())
    assert "categorie" not in disque[0]


def test_categorie_inconnue_lue_traitee_comme_finale_sans_reecriture():
    finales._load()  # amorce le fichier
    disque = json.loads(config.FINALES_PATH.read_text())
    disque.append({
        "id": "bidule", "nom": "Bidule",
        "fen": "8/8/8/8/8/8/8/K6k w - - 0 1",
        "camp_alain": "blancs", "description": "x",
        "categorie": "pas_une_vraie_categorie",
    })
    config.FINALES_PATH.write_text(json.dumps(disque))

    entries = finales.get_finales()
    bidule = next(e for e in entries if e["id"] == "bidule")
    assert bidule["categorie"] == "finale"

    # Toujours pas réécrit sur disque (valeur d'origine préservée).
    disque_apres = json.loads(config.FINALES_PATH.read_text())
    bidule_disque = next(e for e in disque_apres if e["id"] == "bidule")
    assert bidule_disque["categorie"] == "pas_une_vraie_categorie"


# ── Filtrage par catégorie ───────────────────────────────────────────────

def test_filtrage_par_categorie():
    finales.add_finale("8/8/8/8/8/8/8/K6k w - - 0 1", "blancs", "F1", "d")
    finales.add_finale("8/8/8/8/8/8/8/K6k w - - 0 1", "blancs", "M1", "d", categorie="mat")

    assert len(finales.get_finales()) == 3  # seed + F1 + M1
    finales_seules = finales.get_finales("finale")
    mats_seuls = finales.get_finales("mat")
    assert {e["nom"] for e in finales_seules} == {
        "Roi et pion contre roi (colonne e) — opposition et case clé", "F1",
    }
    assert {e["nom"] for e in mats_seuls} == {"M1"}


# ── Ajout : catégorie par défaut, explicite, invalide ───────────────────────

def test_add_finale_categorie_par_defaut():
    entry = finales.add_finale("8/8/8/8/8/8/8/K6k w - - 0 1", "blancs", "Sans categorie", "d")
    assert entry["categorie"] == "finale"


def test_add_finale_categorie_explicite_mat():
    entry = finales.add_finale("8/8/8/8/8/8/8/K6k w - - 0 1", "blancs", "Avec categorie", "d", categorie="mat")
    assert entry["categorie"] == "mat"


def test_add_finale_categorie_invalide_refusee():
    with pytest.raises(ValueError):
        finales.add_finale(
            "8/8/8/8/8/8/8/K6k w - - 0 1", "blancs", "Categorie invalide", "d",
            categorie="pas_une_categorie",
        )
    # Rien n'a été écrit (aucune entrée ajoutée).
    assert len(finales.get_finales()) == 1  # juste l'amorce


# ── Fusion idempotente des positions fournies ───────────────────────────────

def test_fusion_ajoute_puis_devient_idempotente(monkeypatch):
    monkeypatch.setattr(finales, "_MATS_FOURNIS", [
        {"id": "mat_test_a", "nom": "Mat test A", "fen": "8/8/8/8/8/8/8/K6k w - - 0 1",
         "camp_alain": "blancs", "description": "d", "categorie": "mat"},
        {"id": "mat_test_b", "nom": "Mat test B", "fen": "8/8/8/8/8/8/8/K6k w - - 0 1",
         "camp_alain": "blancs", "description": "d", "categorie": "mat"},
    ])
    ajoutes = finales.fusionner_mats_fournis()
    assert {e["id"] for e in ajoutes} == {"mat_test_a", "mat_test_b"}
    assert len(finales.get_finales()) == 3  # seed + les deux mats

    # Deuxième appel : rien à ajouter, aucune entrée dupliquée.
    ajoutes2 = finales.fusionner_mats_fournis()
    assert ajoutes2 == []
    assert len(finales.get_finales()) == 3


def test_fusion_ne_touche_jamais_une_entree_existante_meme_nom(monkeypatch):
    # Entrée ajoutée par Alain, même nom qu'une position fournie mais un id
    # différent (comme le produirait add_finale en cas de collision de
    # slug) — la fusion matche par id, jamais par nom.
    finales.add_finale("8/8/8/8/8/8/8/K6k b - - 0 1", "noirs", "Mat de Legal", "description perso d'Alain")
    entries_avant = {e["id"]: dict(e) for e in finales.get_finales()}

    monkeypatch.setattr(finales, "_MATS_FOURNIS", [
        {"id": "mat_legal", "nom": "Mat de Legal", "fen": "8/8/8/8/8/8/8/K6k w - - 0 1",
         "camp_alain": "blancs", "description": "d fournie", "categorie": "mat"},
    ])
    finales.fusionner_mats_fournis()

    entries_apres = {e["id"]: dict(e) for e in finales.get_finales()}
    # L'entrée perso d'Alain existe toujours, strictement inchangée.
    for id_, avant in entries_avant.items():
        assert entries_apres[id_] == avant
    # La position fournie a bien été ajoutée à côté, sous son propre id.
    assert "mat_legal" in entries_apres
    assert entries_apres["mat_legal"]["description"] == "d fournie"


def test_fusion_sauvegarde_le_fichier_avant_la_premiere_ecriture_effective(tmp_path, monkeypatch):
    finales._load()  # le fichier existe déjà (amorcé)
    monkeypatch.setattr(finales, "_MATS_FOURNIS", [
        {"id": "mat_test_c", "nom": "Mat test C", "fen": "8/8/8/8/8/8/8/K6k w - - 0 1",
         "camp_alain": "blancs", "description": "d", "categorie": "mat"},
    ])
    assert list(tmp_path.glob("*.backup_*")) == []
    finales.fusionner_mats_fournis()
    sauvegardes = list(tmp_path.glob("*.backup_*"))
    assert len(sauvegardes) == 1

    # Rien de nouveau à fusionner ensuite : aucune sauvegarde supplémentaire.
    finales.fusionner_mats_fournis()
    assert len(list(tmp_path.glob("*.backup_*"))) == 1


def test_fusion_ignore_une_position_fournie_invalide(monkeypatch):
    # Garde-fou défensif : une entrée de _MATS_FOURNIS malformée (ne devrait
    # jamais arriver en pratique, chaque position étant vérifiée avant
    # d'être ajoutée au module) n'est jamais fusionnée.
    monkeypatch.setattr(finales, "_MATS_FOURNIS", [
        {"id": "mat_invalide", "nom": "Invalide", "fen": "fen pas du tout valide",
         "camp_alain": "blancs", "description": "d", "categorie": "mat"},
    ])
    ajoutes = finales.fusionner_mats_fournis()
    assert ajoutes == []
    assert "mat_invalide" not in {e["id"] for e in finales.get_finales()}


# ── _MATS_FOURNIS lui-même : bien formé, les 9 mats classiques ─────────────

def test_mats_fournis_neuf_mats_classiques():
    assert len(finales._MATS_FOURNIS) == 9
    ids = [e["id"] for e in finales._MATS_FOURNIS]
    assert len(ids) == len(set(ids)), "identifiants dupliqués dans _MATS_FOURNIS"
    assert set(ids) == {
        "mat_anastasie", "mat_legal", "mat_philidor_etouffe", "mat_boden",
        "mat_greco", "mat_opera", "mat_morphy", "mat_berger_attaque",
        "mat_berger_defense",
    }


@pytest.mark.parametrize("entry", finales._MATS_FOURNIS, ids=lambda e: e["id"])
def test_mat_fourni_bien_forme_et_legal(entry):
    """Vérifié uniquement avec python-chess (jamais un vrai moteur,
    conformément à la consigne de cette issue) : FEN légale, camp_alain
    reconnu et conforme au trait de la position, catégorie "mat", nom et
    description non vides."""
    assert entry["categorie"] == "mat"
    assert entry["camp_alain"] in ("blancs", "noirs")
    board = chess.Board(entry["fen"])
    assert board.is_valid(), f"FEN invalide pour {entry['id']}"
    camp_color = chess.WHITE if entry["camp_alain"] == "blancs" else chess.BLACK
    assert board.turn == camp_color, (
        f"{entry['id']} : le trait de la position de départ ne correspond pas à camp_alain"
    )
    assert entry["nom"].strip()
    assert entry["description"].strip()

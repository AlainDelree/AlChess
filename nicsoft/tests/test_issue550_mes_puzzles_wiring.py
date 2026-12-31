"""
nicsoft/tests/test_issue550_mes_puzzles_wiring.py — AlChess (issue #550)

Tests de câblage de nicsoft/core/game_manager_modes/mes_puzzles.py et
mes_puzzles_edit.py — mêmes principes que test_issue505_finale_np.py
(_FakeBackend substitué à ihm_port._backend, aucun thread/réseau/moteur
nécessaire ici : tout est synchrone, « Mes puzzles » ne touche jamais à un
moteur). Vérifie aussi, comme demandé par le piège documenté dans le
rapport de clôture de l'issue #518, que la façade core/game_manager.py
réexporte bien CHAQUE fonction appelée par alchess.py (un oubli y produit
un AttributeError invisible à tout test qui appellerait le module
directement sans passer par la façade)."""

import queue as _queue

import chess
import pytest

import nicsoft.core.game_manager as gm
import nicsoft.core.game_manager_modes.mes_puzzles as mp_mod
import nicsoft.core.game_manager_modes.mes_puzzles_edit as mpe_mod
import nicsoft.core.ihm_port as ihm_port
from nicsoft import config
from nicsoft.modes.puzzles_perso import mes_puzzles_data as data_mod

FEN_DEPART = chess.STARTING_FEN


class _FakeBackend(ihm_port._NullBackend):
    def __init__(self):
        super().__init__()
        self.events = []
        self.app_states = []

    def get_action(self, timeout=0.0):
        try:
            return self.action_queue.get(timeout=timeout)
        except _queue.Empty:
            return None

    def send_event(self, event_type, data):
        self.events.append((event_type, data))

    def set_app_state(self, state, data=None):
        self._app_state = state
        self.app_states.append((state, data or {}))


def _evenements(backend, event_type):
    return [data for et, data in backend.events if et == event_type]


def _dernier_etat(backend, state):
    for s, data in reversed(backend.app_states):
        if s == state:
            return data
    return None


@pytest.fixture(autouse=True)
def _mes_puzzles_isolee(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MES_PUZZLES_PATH", tmp_path / "mes_puzzles" / "mes_puzzles.json")
    old_backend = ihm_port._backend
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    mpe_mod._mp.clear()
    mpe_mod._mp.update(mpe_mod._etat_initial())
    mp_mod._mpv_id = None
    yield backend
    mpe_mod._mp.clear()
    mpe_mod._mp.update(mpe_mod._etat_initial())
    mp_mod._mpv_id = None
    ihm_port.register_backend(old_backend)


# ── Façade core/game_manager.py : chaque fonction appelée par alchess.py
# via "gm." doit être réexportée (piège #518). ────────────────────────────

@pytest.mark.parametrize("nom", [
    "launch_mes_puzzles", "mes_puzzles_supprimer",
    "mes_puzzles_voir", "mes_puzzles_voir_retour",
    "mes_puzzles_editer", "mes_puzzles_edit_retour", "mes_puzzles_edit_poser_fen",
    "mes_puzzles_edit_import_texte", "mes_puzzles_edit_importer_lot",
    "mes_puzzles_edit_choisir_partie", "mes_puzzles_edit_naviguer",
    "mes_puzzles_edit_solution_valider", "mes_puzzles_edit_solution_effacer", "mes_puzzles_edit_enregistrer",
])
def test_facade_reexporte_la_fonction(nom):
    assert hasattr(gm, nom), f"core/game_manager.py n'expose pas {nom!r} (piège #518)"
    assert nom in gm.__all__


# ── Écran liste ────────────────────────────────────────────────────────────

def test_launch_mes_puzzles_liste_vide(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    mp_mod.launch_mes_puzzles()
    etat = _dernier_etat(backend, "mes_puzzles")
    assert etat == {
        "puzzles": [], "adversaires": [], "corrompu": False, "dernier_import_lot": None,
    }


def test_mes_puzzles_supprimer(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    entree = data_mod.ajouter(
        nom="P1", adversaire="Dupont", type_="fautes", fen=FEN_DEPART,
        camp_alain="blancs", solution_sans=["e4"],
    )
    mp_mod.mes_puzzles_supprimer({"id": entree["id"]})
    etat = _dernier_etat(backend, "mes_puzzles")
    assert etat["puzzles"] == []


def test_mes_puzzles_supprimer_id_inconnu_envoie_erreur(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    mp_mod.mes_puzzles_supprimer({"id": "inconnu"})
    erreurs = _evenements(backend, "mes_puzzles_erreur")
    assert len(erreurs) == 1


# ── « Voir » (issue #554) ────────────────────────────────────────────────

def test_mes_puzzles_voir_puzzle_connu(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    entree = data_mod.ajouter(
        nom="P1", adversaire="Dupont", type_="fautes", fen=FEN_DEPART,
        camp_alain="blancs", solution_sans=["e4"],
    )
    mp_mod.mes_puzzles_voir({"id": entree["id"]})
    etat = _dernier_etat(backend, "mes_puzzles_voir")
    assert etat == {
        "nom": "P1", "adversaire": "Dupont", "fen": FEN_DEPART, "camp_alain": "blancs",
        "dernier_coup_uci": None,  # issue #556 — absent de cet ajout manuel
    }


def test_mes_puzzles_voir_id_inconnu_retombe_sur_liste(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    mp_mod.mes_puzzles_voir({"id": "inconnu"})
    assert _dernier_etat(backend, "mes_puzzles_voir") is None
    assert _dernier_etat(backend, "mes_puzzles") is not None


def test_mes_puzzles_voir_retour_navigue_vers_liste(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    entree = data_mod.ajouter(
        nom="P1", adversaire="Dupont", type_="fautes", fen=FEN_DEPART,
        camp_alain="blancs", solution_sans=["e4"],
    )
    mp_mod.mes_puzzles_voir({"id": entree["id"]})
    mp_mod.mes_puzzles_voir_retour()
    assert _dernier_etat(backend, "mes_puzzles") is not None


def test_mes_puzzles_voir_etat_oublie_apres_retour_a_la_liste(_mes_puzzles_isolee):
    """Bug #554 : revenir sur « Mes puzzles » doit toujours retomber sur la
    liste, jamais sur une vue restée ouverte — `launch_mes_puzzles()` doit
    donc oublier `_mpv_id`, y compris appelée depuis un autre chemin que
    `mes_puzzles_voir_retour` (ex. retour depuis le formulaire d'édition)."""
    entree = data_mod.ajouter(
        nom="P1", adversaire="Dupont", type_="fautes", fen=FEN_DEPART,
        camp_alain="blancs", solution_sans=["e4"],
    )
    mp_mod.mes_puzzles_voir({"id": entree["id"]})
    mp_mod.launch_mes_puzzles()
    assert mp_mod.voir_etat_ecran() == {}


def test_importer_lot_ajoute_retourne_seul_a_la_liste(_mes_puzzles_isolee):
    # Issue #559 : un lot TRAITÉ (≥1 ajouté) ramène désormais seul à la
    # liste (launch_mes_puzzles(resultat)), compte rendu affiché là —
    # jamais plus l'événement "mes_puzzles_edit_import_lot_resultat"
    # (réservé au lot refusé en bloc, voir test ci-dessous).
    backend = _mes_puzzles_isolee
    pgn = (
        '[Event "P1"]\n[White "Alain"]\n[Black "Dupont"]\n[SetUp "1"]\n'
        f'[FEN "{FEN_DEPART}"]\n\n1. e4 *\n'
    )
    mpe_mod.mes_puzzles_edit_importer_lot({
        "texte": pgn, "adversaire": "Dupont", "noms_adversaire": "Dupont, D. le Terrible",
    })
    assert _evenements(backend, "mes_puzzles_edit_import_lot_resultat") == []
    etat = _dernier_etat(backend, "mes_puzzles")
    assert etat["dernier_import_lot"]["ajoutes"] == [{"titre": "P1"}]
    assert len(etat["puzzles"]) == 1
    assert len(data_mod.lister()) == 1


def test_importer_lot_refuse_en_bloc_reste_sur_lecran(_mes_puzzles_isolee):
    # Issue #559 : un lot refusé EN BLOC (rien ajouté) reste sur l'écran
    # d'ajout, comportement inchangé depuis #557 — jamais de retour
    # automatique à la liste dans ce cas.
    backend = _mes_puzzles_isolee
    pgn = (
        '[Event "P1"]\n[White "Alain"]\n[Black "Dupont"]\n[SetUp "1"]\n'
        f'[FEN "{FEN_DEPART}"]\n\n1. e5 *\n'
    )
    mpe_mod.mes_puzzles_edit_importer_lot({"texte": pgn, "adversaire": "Dupont"})
    resultats = _evenements(backend, "mes_puzzles_edit_import_lot_resultat")
    assert resultats[-1]["ajoutes"] == []
    assert len(resultats[-1]["refuses"]) == 1
    assert _dernier_etat(backend, "mes_puzzles") is None
    assert len(data_mod.lister()) == 0


def test_importer_lot_sans_adversaire_erreur(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    mpe_mod.mes_puzzles_edit_importer_lot({"texte": "quoi que ce soit", "adversaire": "  "})
    erreurs = _evenements(backend, "mes_puzzles_edit_erreur")
    assert len(erreurs) == 1


def test_importer_lot_refuse_en_modification(_mes_puzzles_isolee):
    # Défense en profondeur : jamais d'import en lot en modification d'un
    # puzzle existant (le client ne doit structurellement jamais montrer ce
    # chemin dans ce cas) — ignoré silencieusement si atteint quand même.
    backend = _mes_puzzles_isolee
    entree = data_mod.ajouter(
        nom="P1", adversaire="Dupont", type_="fautes", fen=FEN_DEPART,
        camp_alain="blancs", solution_sans=["e4"],
    )
    mpe_mod.mes_puzzles_editer({"id": entree["id"]})
    pgn = (
        '[Event "P2"]\n[White "Alain"]\n[Black "Dupont"]\n[SetUp "1"]\n'
        f'[FEN "{FEN_DEPART}"]\n\n1. d4 *\n'
    )
    mpe_mod.mes_puzzles_edit_importer_lot({"texte": pgn, "adversaire": "Dupont"})
    assert len(_evenements(backend, "mes_puzzles_edit_import_lot_resultat")) == 0
    assert len(data_mod.lister()) == 1


# ── Écran formulaire ─────────────────────────────────────────────────────

def test_editer_nouveau_puzzle_etat_vide(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    mpe_mod.mes_puzzles_editer({})
    etat = _dernier_etat(backend, "mes_puzzles_edit")
    assert etat["edit_id"] is None
    assert etat["fen"] is None
    assert etat["solution_sans"] == []


def test_editer_puzzle_existant_prerempli(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    entree = data_mod.ajouter(
        nom="P1", adversaire="Dupont", type_="fautes", fen=FEN_DEPART,
        camp_alain="blancs", solution_sans=["e4"], contexte="ctx", indice="ind",
    )
    mpe_mod.mes_puzzles_editer({"id": entree["id"]})
    etat = _dernier_etat(backend, "mes_puzzles_edit")
    assert etat["edit_id"] == entree["id"]
    assert etat["fen"] == FEN_DEPART
    assert etat["solution_sans"] == ["e4"]
    assert etat["nom"] == "P1"
    assert etat["contexte"] == "ctx"


def test_editer_id_inconnu_envoie_erreur(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    mpe_mod.mes_puzzles_editer({"id": "inconnu"})
    assert len(_evenements(backend, "mes_puzzles_edit_erreur")) == 1


def test_poser_fen_derive_le_camp_alain_du_trait(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    fen_noirs = "8/8/8/4k3/8/8/4K3/4R3 b - - 0 1"
    mpe_mod.mes_puzzles_edit_poser_fen({"fen": fen_noirs})
    etat = _dernier_etat(backend, "mes_puzzles_edit")
    assert etat["fen"] == fen_noirs
    assert etat["camp_alain"] == "noirs"
    assert etat["trait"] == "noirs"


def test_poser_fen_invalide_erreur(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    mpe_mod.mes_puzzles_edit_poser_fen({"fen": "pas une fen"})
    assert len(_evenements(backend, "mes_puzzles_edit_erreur")) == 1


def test_poser_fen_efface_solution_precedente(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    mpe_mod.mes_puzzles_edit_poser_fen({"fen": FEN_DEPART})
    mpe_mod.mes_puzzles_edit_solution_valider({"moves": ["e2e4"]})
    assert _dernier_etat(backend, "mes_puzzles_edit")["solution_sans"] == ["e4"]
    mpe_mod.mes_puzzles_edit_poser_fen({"fen": "8/8/8/4k3/8/8/4K3/4R3 w - - 0 1"})
    assert _dernier_etat(backend, "mes_puzzles_edit")["solution_sans"] == []


def test_solution_valider_coup_illegal_refuse(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    mpe_mod.mes_puzzles_edit_poser_fen({"fen": FEN_DEPART})
    mpe_mod.mes_puzzles_edit_solution_valider({"moves": ["e2e5"]})
    assert len(_evenements(backend, "mes_puzzles_edit_erreur")) == 1
    assert _dernier_etat(backend, "mes_puzzles_edit")["solution_sans"] == []


def test_solution_valider_plusieurs_coups_san_ep(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    mpe_mod.mes_puzzles_edit_poser_fen({"fen": FEN_DEPART})
    mpe_mod.mes_puzzles_edit_solution_valider({"moves": ["e2e4", "e7e5", "g1f3"]})
    etat = _dernier_etat(backend, "mes_puzzles_edit")
    assert etat["solution_sans"] == ["e4", "e5", "Nf3"]
    assert etat["solution_uci"] == ["e2e4", "e7e5", "g1f3"]


def test_solution_effacer(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    mpe_mod.mes_puzzles_edit_poser_fen({"fen": FEN_DEPART})
    mpe_mod.mes_puzzles_edit_solution_valider({"moves": ["e2e4"]})
    mpe_mod.mes_puzzles_edit_solution_effacer({})
    assert _dernier_etat(backend, "mes_puzzles_edit")["solution_sans"] == []


def test_enregistrer_nouveau_puzzle(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    mpe_mod.mes_puzzles_editer({})
    mpe_mod.mes_puzzles_edit_poser_fen({"fen": FEN_DEPART})
    mpe_mod.mes_puzzles_edit_solution_valider({"moves": ["e2e4"]})
    mpe_mod.mes_puzzles_edit_enregistrer({
        "nom": "Mon puzzle", "adversaire": "Dupont", "puzzle_type": "fautes",
        "contexte": "", "indice": "", "explication": "", "lien": "",
    })
    assert len(_evenements(backend, "mes_puzzles_edit_erreur")) == 0
    liste = data_mod.lister()
    assert len(liste) == 1
    assert liste[0]["nom"] == "Mon puzzle"
    assert liste[0]["camp_alain"] == "blancs"
    # Retour à la liste après enregistrement.
    assert _dernier_etat(backend, "mes_puzzles") is not None


def test_enregistrer_modifie_puzzle_existant(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    entree = data_mod.ajouter(
        nom="P1", adversaire="Dupont", type_="fautes", fen=FEN_DEPART,
        camp_alain="blancs", solution_sans=["e4"],
    )
    mpe_mod.mes_puzzles_editer({"id": entree["id"]})
    mpe_mod.mes_puzzles_edit_enregistrer({
        "nom": "P1 renommé", "adversaire": "Dupont", "puzzle_type": "craintes",
    })
    liste = data_mod.lister()
    assert len(liste) == 1
    assert liste[0]["id"] == entree["id"]
    assert liste[0]["nom"] == "P1 renommé"
    assert liste[0]["type"] == "craintes"


def test_enregistrer_sans_position_refuse(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    mpe_mod.mes_puzzles_editer({})
    mpe_mod.mes_puzzles_edit_enregistrer({"nom": "X", "adversaire": "Y", "puzzle_type": "fautes"})
    assert len(_evenements(backend, "mes_puzzles_edit_erreur")) == 1
    assert data_mod.lister() == []


def test_enregistrer_sans_solution_refuse(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    mpe_mod.mes_puzzles_edit_poser_fen({"fen": FEN_DEPART})
    mpe_mod.mes_puzzles_edit_enregistrer({"nom": "X", "adversaire": "Y", "puzzle_type": "fautes"})
    assert len(_evenements(backend, "mes_puzzles_edit_erreur")) == 1
    assert data_mod.lister() == []


def test_enregistrer_champs_requis_manquants_refuse(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    mpe_mod.mes_puzzles_edit_poser_fen({"fen": FEN_DEPART})
    mpe_mod.mes_puzzles_edit_solution_valider({"moves": ["e2e4"]})
    mpe_mod.mes_puzzles_edit_enregistrer({"nom": "", "adversaire": "Y", "puzzle_type": "fautes"})
    assert len(_evenements(backend, "mes_puzzles_edit_erreur")) == 1
    assert data_mod.lister() == []


def test_edit_retour_navigue_vers_liste(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    mpe_mod.mes_puzzles_edit_retour()
    assert _dernier_etat(backend, "mes_puzzles") is not None


# ── Import PGN générique (choix de position) — finale_pgn_import réutilisé
# tel quel, voir docstring de mes_puzzles_edit.py. ─────────────────────────

def test_import_pgn_generique_puis_choisir_partie_et_naviguer(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    pgn = '[Event "Partie"]\n[White "A"]\n[Black "B"]\n\n1. e4 e5 2. Nf3 Nc6 *\n'
    mpe_mod.mes_puzzles_edit_import_texte({"texte": pgn})
    etat = _dernier_etat(backend, "mes_puzzles_edit")
    assert len(etat["parties"]) == 1
    assert etat["fen"] is None

    mpe_mod.mes_puzzles_edit_choisir_partie({"index": 0})
    etat = _dernier_etat(backend, "mes_puzzles_edit")
    # Partie standard (pas de position de départ propre) : positionnée à la
    # FIN, même règle que l'écran "Nouvelle position" des Finales (#507).
    assert etat["ply"] == 4
    fen_fin = etat["fen"]

    mpe_mod.mes_puzzles_edit_naviguer({"cmd": "debut"})
    etat = _dernier_etat(backend, "mes_puzzles_edit")
    assert etat["ply"] == 0
    assert etat["fen"] != fen_fin

    mpe_mod.mes_puzzles_edit_naviguer({"ply": 2})
    etat = _dernier_etat(backend, "mes_puzzles_edit")
    assert etat["ply"] == 2


def test_import_pgn_generique_aucune_partie_erreur(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    mpe_mod.mes_puzzles_edit_import_texte({"texte": "ceci n'est pas du pgn du tout"})
    assert len(_evenements(backend, "mes_puzzles_edit_erreur")) == 1

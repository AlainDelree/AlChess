"""
nicsoft/tests/test_issue552_mes_puzzles_jouer.py — AlChess (issue #552)

Tests de câblage de nicsoft/core/game_manager_modes/mes_puzzles_jouer.py —
mêmes principes que test_issue550_mes_puzzles_wiring.py (_FakeBackend
substitué à ihm_port._backend, aucun thread/réseau/moteur : tout est
synchrone, « Mes puzzles » ne touche jamais à un moteur). Couvre aussi
mes_puzzles_data.ajouter_essai() (nouveau, issue #552)."""

import queue as _queue

import chess
import pytest

import nicsoft.core.game_manager as gm
import nicsoft.core.game_manager_modes.mes_puzzles_jouer as mpj_mod
import nicsoft.core.ihm_port as ihm_port
from nicsoft import config
from nicsoft.modes.puzzles_perso import mes_puzzles_data as data_mod

FEN_DEPART = chess.STARTING_FEN
# Position de mat en 1 (Re1-e8#) — utilisée pour vérifier qu'un coup qui
# mate immédiatement est accepté même hors solution officielle (ici
# volontairement différente : "h2h3").
FEN_MAT_EN_1 = "6k1/5ppp/8/8/8/8/5PPP/4R1K1 w - - 0 1"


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
def _mes_puzzles_jouer_isolee(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MES_PUZZLES_PATH", tmp_path / "mes_puzzles" / "mes_puzzles.json")
    old_backend = ihm_port._backend
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    mpj_mod._reset_session()
    yield backend
    mpj_mod._reset_session()
    ihm_port.register_backend(old_backend)


def _ajouter(nom="P1", adversaire="Dupont", type_="fautes", fen=FEN_DEPART,
             camp_alain="blancs", solution_sans=None, solution_uci=None, **kw):
    return data_mod.ajouter(
        nom=nom, adversaire=adversaire, type_=type_, fen=fen, camp_alain=camp_alain,
        solution_sans=solution_sans or ["e4", "e5", "Nf3"],
        solution_uci=solution_uci or ["e2e4", "e7e5", "g1f3"],
        **kw,
    )


# ── Façade core/game_manager.py (piège #518) ────────────────────────────────

@pytest.mark.parametrize("nom", [
    "mes_puzzles_jouer_lancer", "mes_puzzles_jouer_lancer_un", "mes_puzzles_jouer_coup",
    "mes_puzzles_jouer_indice",
    "mes_puzzles_jouer_voir_solution", "mes_puzzles_jouer_recommencer", "mes_puzzles_jouer_suivant",
    "mes_puzzles_jouer_retour", "mes_puzzles_jouer_bilan_retour",
])
def test_facade_reexporte_la_fonction(nom):
    assert hasattr(gm, nom), f"core/game_manager.py n'expose pas {nom!r} (piège #518)"
    assert nom in gm.__all__


# ── mes_puzzles_data.ajouter_essai ───────────────────────────────────────────

def test_ajouter_essai_sans_sauvegarde_datee(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MES_PUZZLES_PATH", tmp_path / "mes_puzzles" / "mes_puzzles.json")
    entree = _ajouter()
    dossier = (tmp_path / "mes_puzzles")
    avant = list(dossier.glob("*.backup_*"))
    assert data_mod.ajouter_essai(entree["id"], True, None) is True
    apres = list(dossier.glob("*.backup_*"))
    assert len(apres) == len(avant) == 0, "ajouter_essai ne doit jamais créer de sauvegarde datée"
    assert len(data_mod.get_by_id(entree["id"])["essais"]) == 1


def test_ajouter_essai_id_inconnu_renvoie_false(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MES_PUZZLES_PATH", tmp_path / "mes_puzzles" / "mes_puzzles.json")
    assert data_mod.ajouter_essai("inconnu", True) is False


def test_modifier_garde_les_essais(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MES_PUZZLES_PATH", tmp_path / "mes_puzzles" / "mes_puzzles.json")
    entree = _ajouter()
    data_mod.ajouter_essai(entree["id"], True, None)
    data_mod.ajouter_essai(entree["id"], False, "d4")
    data_mod.modifier(entree["id"], nom="Renommé")
    relue = data_mod.get_by_id(entree["id"])
    assert relue["nom"] == "Renommé"
    assert len(relue["essais"]) == 2


# ── Ordre de la séance (jamais joués / ratés / autres) ──────────────────────

def test_grouper_et_melanger_ordre_des_groupes():
    jamais = {"id": "a", "essais": []}
    rate = {"id": "b", "essais": [{"reussi": True}, {"reussi": False}]}
    reussi = {"id": "c", "essais": [{"reussi": False}, {"reussi": True}]}
    ordre = mpj_mod._grouper_et_melanger([reussi, rate, jamais])
    ids = [p["id"] for p in ordre]
    assert ids.index("a") < ids.index("b") < ids.index("c")


# ── Lancement ────────────────────────────────────────────────────────────

def test_lancer_sans_puzzle_correspondant_envoie_erreur(_mes_puzzles_jouer_isolee):
    backend = _mes_puzzles_jouer_isolee
    mpj_mod.mes_puzzles_jouer_lancer({"adversaire": "Personne"})
    assert len(_evenements(backend, "mes_puzzles_erreur")) == 1
    assert _dernier_etat(backend, "mes_puzzles_jouer") is None


def test_lancer_filtre_par_adversaire_type_couleur(_mes_puzzles_jouer_isolee):
    backend = _mes_puzzles_jouer_isolee
    cible = _ajouter(nom="Cible", adversaire="Dupont", type_="fautes", camp_alain="blancs")
    _ajouter(nom="AutreAdv", adversaire="Martin", type_="fautes", camp_alain="blancs")
    _ajouter(nom="AutreType", adversaire="Dupont", type_="craintes", camp_alain="blancs")
    _ajouter(nom="AutreCouleur", adversaire="Dupont", type_="fautes", camp_alain="noirs",
              fen="8/8/8/4k3/8/8/4K3/4R3 b - - 0 1")
    mpj_mod.mes_puzzles_jouer_lancer({"adversaire": "Dupont", "puzzle_type": "fautes", "couleur": "blancs"})
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["nom"] == "Cible"
    assert etat["puzzle_total"] == 1
    assert etat["termine"] is False
    assert "solution_sans" not in etat  # jamais la solution avant la fin


def test_lancer_sans_filtre_prend_tout(_mes_puzzles_jouer_isolee):
    backend = _mes_puzzles_jouer_isolee
    _ajouter(nom="P1")
    _ajouter(nom="P2", adversaire="Martin")
    mpj_mod.mes_puzzles_jouer_lancer({})
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["puzzle_total"] == 2


# ── Résolution d'un coup ─────────────────────────────────────────────────

def test_coup_correct_puis_reponse_forcee(_mes_puzzles_jouer_isolee):
    backend = _mes_puzzles_jouer_isolee
    _ajouter()
    mpj_mod.mes_puzzles_jouer_lancer({})
    mpj_mod.mes_puzzles_jouer_coup({"uci": "e2e4"})
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["termine"] is False
    board = chess.Board(etat["fen"])
    # e2e4 (Alain) + e7e5 (réponse forcée) déjà joués.
    assert board.piece_at(chess.E4) is not None
    assert board.piece_at(chess.E5) is not None
    assert board.turn == chess.WHITE


def test_coup_complet_reussit_et_enregistre_essai(_mes_puzzles_jouer_isolee):
    backend = _mes_puzzles_jouer_isolee
    entree = _ajouter()
    mpj_mod.mes_puzzles_jouer_lancer({})
    mpj_mod.mes_puzzles_jouer_coup({"uci": "e2e4"})
    mpj_mod.mes_puzzles_jouer_coup({"uci": "g1f3"})
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["termine"] is True
    assert etat["reussi"] is True
    assert etat["solution_sans"] == ["e4", "e5", "Nf3"]
    # Dernier coup joué (Nf3, d'Alain — il termine le puzzle, pas de réponse
    # de l'adversaire derrière) : surligné comme sur l'écran Lichess (#554).
    assert etat["last_move_uci"] == "g1f3"
    relue = data_mod.get_by_id(entree["id"])
    assert len(relue["essais"]) == 1
    assert relue["essais"][0]["reussi"] is True


def test_coup_correct_non_final_surligne_la_reponse_adverse(_mes_puzzles_jouer_isolee):
    """#554 : après un coup correct qui n'achève pas le puzzle, c'est la
    réponse de l'adversaire jouée automatiquement qui doit être surlignée,
    pas le coup d'Alain."""
    backend = _mes_puzzles_jouer_isolee
    _ajouter()
    mpj_mod.mes_puzzles_jouer_lancer({})
    mpj_mod.mes_puzzles_jouer_coup({"uci": "e2e4"})
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["termine"] is False
    assert etat["last_move_uci"] == "e7e5"


def test_mat_immediat_accepte_hors_solution(_mes_puzzles_jouer_isolee):
    backend = _mes_puzzles_jouer_isolee
    entree = _ajouter(
        nom="Mat", fen=FEN_MAT_EN_1, camp_alain="blancs",
        solution_sans=["h3"], solution_uci=["h2h3"],
    )
    mpj_mod.mes_puzzles_jouer_lancer({})
    mpj_mod.mes_puzzles_jouer_coup({"uci": "e1e8"})  # Re8# — pas le coup "attendu" h2h3
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["termine"] is True
    assert etat["reussi"] is True
    assert etat["last_move_uci"] == "e1e8"
    relue = data_mod.get_by_id(entree["id"])
    assert relue["essais"][0]["reussi"] is True


def test_coup_faux_ne_termine_pas_le_puzzle(_mes_puzzles_jouer_isolee):
    backend = _mes_puzzles_jouer_isolee
    entree = _ajouter()
    mpj_mod.mes_puzzles_jouer_lancer({})
    mpj_mod.mes_puzzles_jouer_coup({"uci": "d2d4"})  # coup légal, mais pas la solution
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    # "Le coup est repris" : FEN inchangée, termine reste faux (continuer à chercher)
    assert etat["fen"] == FEN_DEPART
    assert etat["termine"] is False
    assert "solution_sans" not in etat
    relue = data_mod.get_by_id(entree["id"])
    assert len(relue["essais"]) == 1
    assert relue["essais"][0]["reussi"] is False
    assert relue["essais"][0]["coup"] == "d4"
    rates = _evenements(backend, "mes_puzzles_jouer_coup_rate")
    assert rates and rates[-1]["coup"] == "d4"


def test_continuer_a_chercher_apres_rate_reussit_sans_doubler_essai(_mes_puzzles_jouer_isolee):
    backend = _mes_puzzles_jouer_isolee
    entree = _ajouter()
    mpj_mod.mes_puzzles_jouer_lancer({})
    mpj_mod.mes_puzzles_jouer_coup({"uci": "d2d4"})  # raté, compté
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["termine"] is False
    mpj_mod.mes_puzzles_jouer_coup({"uci": "e2e4"})  # continue à chercher, trouve le bon coup
    mpj_mod.mes_puzzles_jouer_coup({"uci": "g1f3"})
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["termine"] is True
    relue = data_mod.get_by_id(entree["id"])
    # Un seul essai, toujours "raté" (le premier coup faux, jamais reconsidéré)
    assert len(relue["essais"]) == 1
    assert relue["essais"][0]["reussi"] is False


def test_coup_illegal_envoie_erreur_sans_rien_changer(_mes_puzzles_jouer_isolee):
    backend = _mes_puzzles_jouer_isolee
    _ajouter()
    mpj_mod.mes_puzzles_jouer_lancer({})
    mpj_mod.mes_puzzles_jouer_coup({"uci": "e2e5"})
    assert len(_evenements(backend, "mes_puzzles_erreur")) == 1
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["fen"] == FEN_DEPART


# ── Indice ───────────────────────────────────────────────────────────────

def test_indice_affiche_sans_compter_comme_rate(_mes_puzzles_jouer_isolee):
    backend = _mes_puzzles_jouer_isolee
    entree = _ajouter(indice="Regardez la colonne e.")
    mpj_mod.mes_puzzles_jouer_lancer({})
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["has_indice"] is True
    assert etat["indice"] is None  # pas encore demandé
    mpj_mod.mes_puzzles_jouer_indice()
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["indice"] == "Regardez la colonne e."
    assert data_mod.get_by_id(entree["id"])["essais"] == []


# ── Voir la solution ─────────────────────────────────────────────────────

def test_voir_solution_avant_tout_coup_compte_comme_rate(_mes_puzzles_jouer_isolee):
    backend = _mes_puzzles_jouer_isolee
    entree = _ajouter()
    mpj_mod.mes_puzzles_jouer_lancer({})
    mpj_mod.mes_puzzles_jouer_voir_solution()
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["termine"] is True
    assert etat["reussi"] is False
    assert etat["solution_sans"] == ["e4", "e5", "Nf3"]
    relue = data_mod.get_by_id(entree["id"])
    assert len(relue["essais"]) == 1
    assert relue["essais"][0]["reussi"] is False
    assert relue["essais"][0]["coup"] is None


def test_voir_solution_apres_rate_deja_acquis_ne_double_pas(_mes_puzzles_jouer_isolee):
    backend = _mes_puzzles_jouer_isolee
    entree = _ajouter()
    mpj_mod.mes_puzzles_jouer_lancer({})
    mpj_mod.mes_puzzles_jouer_coup({"uci": "d2d4"})  # raté, compté
    mpj_mod.mes_puzzles_jouer_voir_solution()
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["termine"] is True
    relue = data_mod.get_by_id(entree["id"])
    assert len(relue["essais"]) == 1
    assert relue["essais"][0]["coup"] == "d4"  # le vrai coup fautif, pas écrasé


# ── Recommencer ──────────────────────────────────────────────────────────

def test_recommencer_rejoue_sans_recompter(_mes_puzzles_jouer_isolee):
    backend = _mes_puzzles_jouer_isolee
    entree = _ajouter()
    mpj_mod.mes_puzzles_jouer_lancer({})
    mpj_mod.mes_puzzles_jouer_coup({"uci": "d2d4"})  # raté, compté
    mpj_mod.mes_puzzles_jouer_recommencer()
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["fen"] == FEN_DEPART
    assert etat["termine"] is False
    assert etat["last_move_uci"] is None  # #554 : pas de coup à surligner après recommencer
    mpj_mod.mes_puzzles_jouer_coup({"uci": "d2d4"})  # raté une seconde fois
    relue = data_mod.get_by_id(entree["id"])
    assert len(relue["essais"]) == 1  # jamais un second essai


# ── Puzzle suivant / bilan / retour ──────────────────────────────────────

def test_suivant_avance_puis_bilan_au_dernier(_mes_puzzles_jouer_isolee):
    backend = _mes_puzzles_jouer_isolee
    _ajouter(nom="P1")
    _ajouter(nom="P2", adversaire="Martin")
    mpj_mod.mes_puzzles_jouer_lancer({})
    premier = _dernier_etat(backend, "mes_puzzles_jouer")["nom"]
    mpj_mod.mes_puzzles_jouer_voir_solution()
    mpj_mod.mes_puzzles_jouer_suivant()
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["nom"] != premier
    assert etat["termine"] is False

    mpj_mod.mes_puzzles_jouer_voir_solution()
    mpj_mod.mes_puzzles_jouer_suivant()
    bilan = _dernier_etat(backend, "mes_puzzles_jouer_bilan")
    assert bilan is not None
    assert bilan["solved"] == 0
    assert bilan["failed"] == 2
    assert len(bilan["rates"]) == 2


def test_retour_sans_essai_va_direct_a_la_liste(_mes_puzzles_jouer_isolee):
    backend = _mes_puzzles_jouer_isolee
    _ajouter()
    mpj_mod.mes_puzzles_jouer_lancer({})
    mpj_mod.mes_puzzles_jouer_retour()
    assert _dernier_etat(backend, "mes_puzzles_jouer_bilan") is None
    assert _dernier_etat(backend, "mes_puzzles") is not None


def test_retour_avec_essai_affiche_le_bilan(_mes_puzzles_jouer_isolee):
    backend = _mes_puzzles_jouer_isolee
    _ajouter()
    mpj_mod.mes_puzzles_jouer_lancer({})
    mpj_mod.mes_puzzles_jouer_coup({"uci": "d2d4"})  # un essai raté
    mpj_mod.mes_puzzles_jouer_retour()
    bilan = _dernier_etat(backend, "mes_puzzles_jouer_bilan")
    assert bilan is not None
    assert bilan["failed"] == 1


def test_bilan_retour_va_a_la_liste(_mes_puzzles_jouer_isolee):
    backend = _mes_puzzles_jouer_isolee
    _ajouter()
    mpj_mod.mes_puzzles_jouer_lancer({})
    mpj_mod.mes_puzzles_jouer_coup({"uci": "d2d4"})
    mpj_mod.mes_puzzles_jouer_retour()
    mpj_mod.mes_puzzles_jouer_bilan_retour()
    assert _dernier_etat(backend, "mes_puzzles") is not None


def test_action_ignoree_si_aucune_seance_active(_mes_puzzles_jouer_isolee):
    backend = _mes_puzzles_jouer_isolee
    mpj_mod.mes_puzzles_jouer_coup({"uci": "e2e4"})
    mpj_mod.mes_puzzles_jouer_indice()
    mpj_mod.mes_puzzles_jouer_voir_solution()
    mpj_mod.mes_puzzles_jouer_recommencer()
    mpj_mod.mes_puzzles_jouer_suivant()
    assert _dernier_etat(backend, "mes_puzzles_jouer") is None

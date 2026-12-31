"""
nicsoft/tests/test_issue556_mes_puzzles.py — AlChess (issue #556)

Tests directs des ajouts de l'issue #556 : « Jouer » d'un seul puzzle,
dernier coup adverse avant la position de départ (en-tête d'import
`DernierCoup`, mémorisation ply par ply dans mes_puzzles_edit.py,
complétion des doublons), et numéro du coup d'Alain où l'erreur a eu lieu
(bilan de séance). Mêmes principes que les fichiers de tests #550/#552 déjà
en place (chemin de données isolé, _FakeBackend substitué à ihm_port._backend,
aucun thread/réseau/moteur)."""

import queue as _queue

import chess
import pytest

import nicsoft.core.game_manager_modes.mes_puzzles as mp_mod
import nicsoft.core.game_manager_modes.mes_puzzles_edit as mpe_mod
import nicsoft.core.game_manager_modes.mes_puzzles_jouer as mpj_mod
import nicsoft.core.ihm_port as ihm_port
from nicsoft import config
from nicsoft.modes.puzzles_perso import mes_puzzles_data as data_mod
from nicsoft.modes.puzzles_perso import puzzles_import as pi

FEN_DEPART = chess.STARTING_FEN
# Position après 1. g4 (Noirs au trait) — case de départ g2 vide, case
# d'arrivée g4 occupée par un pion Blanc (le camp qui vient de jouer).
FEN_APRES_G4 = "rnbqkbnr/pppppppp/8/8/6P1/8/PPPPPP1P/RNBQKBNR b KQkq - 0 1"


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


# ── puzzles_import — en-tête "DernierCoup" ─────────────────────────────────

def _pgn(extra_headers="", event="Puzzle DernierCoup"):
    return f'''
[Event "{event}"]
[White "Alain"]
[Black "Dupont"]
[SetUp "1"]
[FEN "{FEN_APRES_G4}"]
{extra_headers}
1... e5 *
'''


def test_dernier_coup_valide_memorise():
    pgn = _pgn('[DernierCoup "g2g4"]')
    parties, _ = pi.lister_parties_brutes(pgn)
    p = pi.analyser_partie(parties[0], 0, {"dupont"})
    assert p.valide
    assert p.dernier_coup_uci == "g2g4"


def test_dernier_coup_absent_reste_none():
    parties, _ = pi.lister_parties_brutes(_pgn())
    p = pi.analyser_partie(parties[0], 0, {"dupont"})
    assert p.valide
    assert p.dernier_coup_uci is None


def test_dernier_coup_case_depart_encore_occupee_ignore():
    # g1f3 : g1 est encore occupé (le Cavalier n'a pas bougé dans cette
    # position) — en-tête incohérent, jamais un rejet de la partie.
    pgn = _pgn('[DernierCoup "g1f3"]')
    parties, _ = pi.lister_parties_brutes(pgn)
    p = pi.analyser_partie(parties[0], 0, {"dupont"})
    assert p.valide
    assert p.dernier_coup_uci is None


def test_dernier_coup_case_arrivee_sans_piece_du_camp_qui_vient_de_jouer_ignore():
    # g2g3 : g3 est vide (aucune pièce) dans cette position.
    pgn = _pgn('[DernierCoup "g2g3"]')
    parties, _ = pi.lister_parties_brutes(pgn)
    p = pi.analyser_partie(parties[0], 0, {"dupont"})
    assert p.valide
    assert p.dernier_coup_uci is None


def test_dernier_coup_mal_forme_ignore():
    pgn = _pgn('[DernierCoup "pas un coup"]')
    parties, _ = pi.lister_parties_brutes(pgn)
    p = pi.analyser_partie(parties[0], 0, {"dupont"})
    assert p.valide
    assert p.dernier_coup_uci is None


def test_importer_puzzles_stocke_le_dernier_coup():
    resultat = pi.importer_puzzles(_pgn('[DernierCoup "g2g4"]'), "Dupont")
    assert resultat["ajoutes"] == [{"titre": "Puzzle DernierCoup"}]
    entrees = data_mod.lister()
    assert entrees[0]["dernier_coup_uci"] == "g2g4"


def test_importer_puzzles_complete_un_doublon_sans_dernier_coup():
    pi.importer_puzzles(_pgn(), "Dupont")  # sans DernierCoup
    assert data_mod.lister()[0]["dernier_coup_uci"] is None

    resultat = pi.importer_puzzles(_pgn('[DernierCoup "g2g4"]', event="Autre titre"), "Dupont")
    assert resultat["ajoutes"] == []
    assert resultat["ignores"] == [{"titre": "Autre titre", "coup_complete": True}]
    entrees = data_mod.lister()
    assert len(entrees) == 1  # toujours un seul puzzle, jamais un doublon ajouté
    assert entrees[0]["dernier_coup_uci"] == "g2g4"


def test_importer_puzzles_doublon_deja_complet_pas_recomplete():
    pi.importer_puzzles(_pgn('[DernierCoup "g2g4"]'), "Dupont")
    resultat = pi.importer_puzzles(_pgn('[DernierCoup "g2g4"]', event="Autre titre"), "Dupont")
    assert resultat["ignores"] == [{"titre": "Autre titre"}]  # déjà complet : rien signalé


def test_importer_puzzles_doublon_sans_entete_ne_change_rien():
    # Non-régression : le comportement #550 (sans DernierCoup du tout) reste
    # exactement le même — pas de clé "coup_complete" ajoutée.
    pi.importer_puzzles(_pgn(), "Dupont")
    resultat = pi.importer_puzzles(_pgn(event="Autre titre"), "Dupont")
    assert resultat["ignores"] == [{"titre": "Autre titre"}]


# ── mes_puzzles_edit — mémorisation ply par ply ────────────────────────────

def test_choisir_partie_et_naviguer_memorise_le_dernier_coup(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    pgn = '[Event "Partie"]\n[White "A"]\n[Black "B"]\n\n1. e4 e5 2. Nf3 Nc6 *\n'
    mpe_mod.mes_puzzles_edit_import_texte({"texte": pgn})
    mpe_mod.mes_puzzles_edit_choisir_partie({"index": 0})
    etat = _dernier_etat(backend, "mes_puzzles_edit")
    assert etat["ply"] == 4
    assert etat["dernier_coup_uci"] == "b8c6"  # Nc6, dernier coup de la partie

    mpe_mod.mes_puzzles_edit_naviguer({"cmd": "debut"})
    etat = _dernier_etat(backend, "mes_puzzles_edit")
    assert etat["ply"] == 0
    assert etat["dernier_coup_uci"] is None  # rien avant le tout début

    mpe_mod.mes_puzzles_edit_naviguer({"ply": 2})
    etat = _dernier_etat(backend, "mes_puzzles_edit")
    assert etat["dernier_coup_uci"] == "e7e5"


def test_poser_fen_efface_le_dernier_coup_memorise(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    pgn = '[Event "Partie"]\n[White "A"]\n[Black "B"]\n\n1. e4 e5 *\n'
    mpe_mod.mes_puzzles_edit_import_texte({"texte": pgn})
    mpe_mod.mes_puzzles_edit_choisir_partie({"index": 0})
    assert _dernier_etat(backend, "mes_puzzles_edit")["dernier_coup_uci"] == "e7e5"

    mpe_mod.mes_puzzles_edit_poser_fen({"fen": FEN_DEPART})
    etat = _dernier_etat(backend, "mes_puzzles_edit")
    assert etat["dernier_coup_uci"] is None


def test_enregistrer_puzzle_garde_le_dernier_coup_memorise(_mes_puzzles_isolee):
    pgn = '[Event "Partie"]\n[White "A"]\n[Black "B"]\n\n1. e4 e5 *\n'
    mpe_mod.mes_puzzles_edit_import_texte({"texte": pgn})
    mpe_mod.mes_puzzles_edit_choisir_partie({"index": 0})
    mpe_mod.mes_puzzles_edit_solution_valider({"moves": ["b1c3"]})
    mpe_mod.mes_puzzles_edit_enregistrer({"nom": "X", "adversaire": "Y", "puzzle_type": "fautes"})
    entree = data_mod.lister()[0]
    assert entree["dernier_coup_uci"] == "e7e5"


# ── mes_puzzles.py — "Voir" ──────────────────────────────────────────────

def test_voir_etat_ecran_expose_le_dernier_coup(_mes_puzzles_isolee):
    entree = _ajouter(dernier_coup_uci="e7e5")
    mp_mod.mes_puzzles_voir({"id": entree["id"]})
    assert mp_mod.voir_etat_ecran()["dernier_coup_uci"] == "e7e5"


# ── mes_puzzles_jouer.py — "Jouer" d'un seul puzzle ────────────────────────

def test_lancer_un_id_inconnu_envoie_erreur(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    mpj_mod.mes_puzzles_jouer_lancer_un({"id": "inconnu"})
    assert len(_evenements(backend, "mes_puzzles_erreur")) == 1
    assert _dernier_etat(backend, "mes_puzzles_jouer") is None


def test_lancer_un_limite_la_seance_a_ce_seul_puzzle(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    _ajouter(nom="Cible")
    _ajouter(nom="Autre", adversaire="Martin")
    cible = data_mod.lister()
    cible_id = next(p["id"] for p in cible if p["nom"] == "Cible")

    mpj_mod.mes_puzzles_jouer_lancer_un({"id": cible_id})
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["nom"] == "Cible"
    assert etat["puzzle_total"] == 1
    assert etat["dernier"] is True  # un seul puzzle : déjà le dernier


def test_lancer_un_meme_deroulement_et_comptage_que_la_file_filtree(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    entree = _ajouter()
    mpj_mod.mes_puzzles_jouer_lancer_un({"id": entree["id"]})
    mpj_mod.mes_puzzles_jouer_coup({"uci": "e2e4"})
    mpj_mod.mes_puzzles_jouer_coup({"uci": "g1f3"})
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["termine"] is True
    assert etat["reussi"] is True
    relue = data_mod.get_by_id(entree["id"])
    assert len(relue["essais"]) == 1
    assert relue["essais"][0]["reussi"] is True


def test_lancer_un_retour_va_a_la_liste(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    entree = _ajouter()
    mpj_mod.mes_puzzles_jouer_lancer_un({"id": entree["id"]})
    mpj_mod.mes_puzzles_jouer_retour()
    assert _dernier_etat(backend, "mes_puzzles") is not None


# ── mes_puzzles_jouer.py — coup à surligner avant tout coup joué ──────────

def test_etat_ecran_expose_le_dernier_coup_avant_depart(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    entree = _ajouter(dernier_coup_uci="e7e5")
    mpj_mod.mes_puzzles_jouer_lancer({})
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["dernier_coup_avant_uci"] == "e7e5"
    assert etat["last_move_uci"] is None  # aucun coup joué cette fois-ci

    mpj_mod.mes_puzzles_jouer_coup({"uci": "e2e4"})
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    # Une fois un coup joué, "last_move_uci" prend le relais (surlignage à
    # 2 cases, voir app_mes_puzzles_jouer.js) — "dernier_coup_avant_uci"
    # reste transmis (constant), mais n'est alors plus utilisé côté client.
    assert etat["last_move_uci"] == "e7e5"
    assert etat["dernier_coup_avant_uci"] == "e7e5"

    mpj_mod.mes_puzzles_jouer_recommencer()
    etat = _dernier_etat(backend, "mes_puzzles_jouer")
    assert etat["last_move_uci"] is None  # #554 : inchangé après "Recommencer"
    assert etat["dernier_coup_avant_uci"] == "e7e5"


# ── mes_puzzles_jouer.py — bilan : quel coup d'Alain, sur combien ─────────

_SOLUTION_3_COUPS_ALAIN = dict(
    solution_sans=["e4", "e5", "Nf3", "Nc6", "Bb5"],
    solution_uci=["e2e4", "e7e5", "g1f3", "b8c6", "f1b5"],
)


def test_bilan_numero_coup_sur_un_coup_faux(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    _ajouter(**_SOLUTION_3_COUPS_ALAIN)
    mpj_mod.mes_puzzles_jouer_lancer({})
    mpj_mod.mes_puzzles_jouer_coup({"uci": "e2e4"})  # 1er coup d'Alain, correct
    mpj_mod.mes_puzzles_jouer_coup({"uci": "d2d4"})  # 2e coup d'Alain, FAUX (attendu Nf3)
    mpj_mod.mes_puzzles_jouer_retour()
    bilan = _dernier_etat(backend, "mes_puzzles_jouer_bilan")
    assert bilan["failed"] == 1
    rate = bilan["rates"][0]
    assert rate["numero_coup"] == 2
    assert rate["total_coups"] == 3
    assert rate["coup"] == "d4"


def test_bilan_numero_coup_sur_voir_solution_sans_coup_faux(_mes_puzzles_isolee):
    backend = _mes_puzzles_isolee
    _ajouter(**_SOLUTION_3_COUPS_ALAIN)
    mpj_mod.mes_puzzles_jouer_lancer({})
    mpj_mod.mes_puzzles_jouer_voir_solution()  # arrêté avant le 1er coup
    mpj_mod.mes_puzzles_jouer_retour()
    bilan = _dernier_etat(backend, "mes_puzzles_jouer_bilan")
    rate = bilan["rates"][0]
    assert rate["numero_coup"] == 1
    assert rate["total_coups"] == 3
    assert rate["coup"] is None


def test_bilan_numero_coup_absent_quand_reussi(_mes_puzzles_isolee):
    _ajouter()
    mpj_mod.mes_puzzles_jouer_lancer({})
    mpj_mod.mes_puzzles_jouer_coup({"uci": "e2e4"})
    mpj_mod.mes_puzzles_jouer_coup({"uci": "g1f3"})
    assert mpj_mod._mpj["resultats_session"][0]["numero_coup"] is None

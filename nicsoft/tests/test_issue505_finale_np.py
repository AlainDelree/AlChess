"""
nicsoft/tests/test_issue505_finale_np.py — AlChess (issue #505, étape 5a du
portage ChessCoach : « Nouvelle position »)

Tests directs de nicsoft/core/game_manager_modes/finale_np.py et de
nicsoft/modes/finales/finale_verdict_estime.py — même harnais que
test_issue500_finale_repetition_wiring.py (_FakeBackend, `_build_jouer_fn`
substitué pour l'intégration « Jouer cette position », jamais de vrai
moteur/réseau : `ALCHESS_FINALES_FAKE_ENGINE=1` pour le verdict informatif,
`_fake_build_jouer_fn` pour la partie éventuellement lancée).
"""

import queue as _queue
import time

import chess
import pytest

import nicsoft.core.game_manager_modes.finale_np as np_mod
import nicsoft.core.game_manager_modes.finales as finales_launcher
import nicsoft.core.ihm_port as ihm_port
from nicsoft import config
from nicsoft.core.config_manager import load_config, save_config
from nicsoft.core.game_manager_modes.state import set_virtual_mode
from nicsoft.modes.finales import finales as finales_lib
from nicsoft.modes.finales import finale_verdict_estime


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


def _attendre(predicat, timeout=5.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if predicat():
            return True
        time.sleep(0.02)
    return False


def _evenements(backend, event_type):
    return [data for et, data in backend.events if et == event_type]


def _dernier_etat_np(backend):
    for state, data in reversed(backend.app_states):
        if state == "finale_np":
            return data
    return None


def _dernier_app_state(backend):
    return backend.app_states[-1] if backend.app_states else None


def _fake_build_jouer_fn(jouer_fn=None):
    class _FakeEngine:
        def quit(self):
            pass

    def _premier_coup_legal(board):
        moves = list(board.legal_moves)
        return moves[0] if moves else None

    fn = jouer_fn or _premier_coup_legal

    def _build(engine_holder):
        engine_holder.append(_FakeEngine())
        return fn

    return _build


@pytest.fixture(autouse=True)
def _np_state_isolee(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FINALES_PATH", tmp_path / "finales.json")
    demos_dir = tmp_path / "demos"
    demos_dir.mkdir()
    monkeypatch.setattr(config, "FINALE_DEMOS_DIR", demos_dir)
    monkeypatch.setenv("ALCHESS_FINALES_FAKE_ENGINE", "1")
    # Verdict informatif (point 7/8) : jamais la vraie table Lichess ici —
    # certaines positions utilisées ci-dessous ont <= 7 pièces (ex. la
    # partie « FEN seule » de PGN_TROIS_PARTIES), ce qui déclencherait sinon
    # une authentique requête réseau en arrière-plan (interdit en test,
    # voir le garde-fou réseau d'issue #327 dans conftest.py). Les tests de
    # finale_verdict_estime.py ci-dessous, eux, substituent cette même
    # fonction directement selon leurs propres besoins.
    monkeypatch.setattr(
        finale_verdict_estime.finale_tablebase, "verdict_pour_alain", lambda fen, camp: None,
    )
    old_backend = ihm_port._backend
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    set_virtual_mode(False)
    finales_launcher._finale_thread = None
    np_mod._np.clear()
    np_mod._np.update(np_mod._etat_initial())
    yield backend
    thread = finales_launcher._finale_thread
    if thread is not None and thread.is_alive():
        backend.action_queue.put({"type": "back_menu"})
        thread.join(timeout=3.0)
    set_virtual_mode(False)
    finales_launcher._finale_thread = None
    np_mod._np.clear()
    np_mod._np.update(np_mod._etat_initial())
    ihm_port.register_backend(old_backend)


FEN_DEPART = chess.STARTING_FEN
# Partie valide (2 coups), un en-tête FEN seul (0 coup), une illisible
# (« Nf6 » : syntaxe SAN correcte, mais aucun coup légal du cavalier blanc
# ne peut atteindre f6 depuis la position de départ au 2e coup — un coup
# bien formé mais ILLÉGAL, contrairement à du texte qui ne parserait même
# pas comme un coup, pour forcer `game.errors` côté python-chess, voir
# finale_pgn_import.py::_lire_une_partie).
PGN_TROIS_PARTIES = (
    '[Event "Partie valide"]\n[White "A"]\n[Black "B"]\n\n1. e4 e5 2. Nf3 Nc6 *\n\n'
    '[Event "Position seule"]\n[SetUp "1"]\n'
    '[FEN "8/8/8/4k3/8/8/4K3/4R3 w - - 0 1"]\n\n*\n\n'
    '[Event "Partie illisible"]\n\n1. e4 e5 2. Nf6 *\n'
)


# ── Écran vide ───────────────────────────────────────────────────────────

def test_etat_initial_ecran_vide(_np_state_isolee):
    etat = np_mod.etat_ecran()
    assert etat["source"] is None
    assert etat["fen"] is None
    assert etat["parties"] == []
    assert etat["probleme"] is None


# ── Placer les pièces (point 3) ──────────────────────────────────────────

def test_poser_fen_valide_trait_suit_camp_alain_par_defaut(_np_state_isolee):
    backend = _np_state_isolee
    fen_noir_au_trait = FEN_DEPART.replace(" w ", " b ")
    np_mod.finale_np_poser_fen({"fen": fen_noir_au_trait})
    etat = _dernier_etat_np(backend)
    assert etat["source"] == "placee"
    assert etat["trait_modifiable"] is True
    assert etat["trait"] == "blancs"  # camp_alain par défaut = "blancs" (point 6)
    assert chess.Board(etat["fen"]).turn == chess.WHITE

    # Verdict informatif envoyé en arrière-plan, jamais bloquant (point 7/8).
    assert _attendre(lambda: _evenements(backend, "finale_np_verdict"))
    verdict = _evenements(backend, "finale_np_verdict")[-1]["verdict"]
    assert verdict["type"] == finale_verdict_estime.TYPE_ESTIME
    assert verdict["resultat"] == "equilibre"  # faux moteur : cp=0 (ALCHESS_FINALES_FAKE_ENGINE)


def test_poser_fen_invalide_erreur_et_etat_inchange(_np_state_isolee):
    backend = _np_state_isolee
    np_mod.finale_np_poser_fen({"fen": "ceci n'est pas un fen"})
    assert _evenements(backend, "finale_np_erreur")[-1]["message_key"] == "finales.np.erreur.fen_invalide"
    assert np_mod.etat_ecran()["source"] is None  # jamais modifié par une valeur invalide


# ── « Je joue »/« Trait » (point 6) ──────────────────────────────────────

def test_camp_alain_entraine_toujours_le_trait(_np_state_isolee):
    """Issue #512, point 4 : « Je joue » entraîne TOUJOURS « Trait » avec
    lui, même si Alain avait déjà choisi le trait lui-même au préalable —
    jamais l'inverse (voir test_trait_ne_change_jamais_je_joue)."""
    backend = _np_state_isolee
    np_mod.finale_np_poser_fen({"fen": FEN_DEPART})

    np_mod.finale_np_set_camp_alain({"camp": "blancs"})
    assert _dernier_etat_np(backend)["trait"] == "blancs"

    np_mod.finale_np_set_trait({"trait": "noirs"})
    assert _dernier_etat_np(backend)["trait"] == "noirs"

    # « Je joue » reste prioritaire : le trait suit À CHAQUE changement de
    # camp, même après qu'Alain l'a lui-même modifié juste avant.
    np_mod.finale_np_set_camp_alain({"camp": "noirs"})
    assert _dernier_etat_np(backend)["trait"] == "noirs"
    np_mod.finale_np_set_camp_alain({"camp": "blancs"})
    assert _dernier_etat_np(backend)["trait"] == "blancs"


def test_trait_ne_change_jamais_je_joue(_np_state_isolee):
    """Issue #512, point 4 : « Trait » ne modifie jamais « Je joue »."""
    backend = _np_state_isolee
    np_mod.finale_np_poser_fen({"fen": FEN_DEPART})
    np_mod.finale_np_set_camp_alain({"camp": "blancs"})

    np_mod.finale_np_set_trait({"trait": "noirs"})
    etat = _dernier_etat_np(backend)
    assert etat["trait"] == "noirs"
    assert etat["camp_alain"] == "blancs"


def test_trait_sans_effet_pour_une_position_importee(_np_state_isolee):
    backend = _np_state_isolee
    np_mod.finale_np_import_texte({"texte": PGN_TROIS_PARTIES})
    np_mod.finale_np_choisir_partie({"index": 0})
    etat_avant = _dernier_etat_np(backend)
    assert etat_avant["trait_modifiable"] is False

    np_mod.finale_np_set_trait({"trait": "noirs"})
    # Aucun nouvel état renvoyé (ignoré en silence, voir docstring) : le
    # trait de la position importée reste celui de la partie.
    assert _dernier_etat_np(backend) == etat_avant


# ── Importer un PGN (points 4/5) ─────────────────────────────────────────

def test_import_texte_trois_parties_valide_vide_invalide(_np_state_isolee):
    backend = _np_state_isolee
    np_mod.finale_np_import_texte({"texte": PGN_TROIS_PARTIES})
    etat = _dernier_etat_np(backend)
    parties = etat["parties"]
    assert len(parties) == 3
    assert parties[0]["valide"] is True and parties[0]["nb_coups"] == 4
    assert parties[1]["valide"] is True and parties[1]["nb_coups"] == 0  # FEN seule, 0 coup (point 5)
    assert parties[2]["valide"] is False
    assert etat["tronque"] is False


def test_import_texte_aucune_partie_reconnue_erreur(_np_state_isolee):
    backend = _np_state_isolee
    np_mod.finale_np_import_texte({"texte": "ceci n'est pas du PGN du tout"})
    assert _evenements(backend, "finale_np_erreur")[-1]["message_key"] == "finales.np.erreur.pgn_aucune_partie"
    assert np_mod.etat_ecran()["parties"] == []


def test_import_texte_trop_grand_signale_sans_planter(_np_state_isolee, monkeypatch):
    backend = _np_state_isolee
    monkeypatch.setattr(np_mod.finale_pgn_import, "MAX_TAILLE_OCTETS", 10)
    np_mod.finale_np_import_texte({"texte": PGN_TROIS_PARTIES})
    assert _evenements(backend, "finale_np_erreur")[-1]["message_key"] == "finales.np.erreur.pgn_trop_grand"
    assert np_mod.etat_ecran()["parties"] == []


def test_choisir_partie_position_de_fin_par_defaut_trait_non_modifiable(_np_state_isolee):
    backend = _np_state_isolee
    np_mod.finale_np_import_texte({"texte": PGN_TROIS_PARTIES})
    np_mod.finale_np_choisir_partie({"index": 0})
    etat = _dernier_etat_np(backend)
    assert etat["source"] == "importee"
    assert etat["ply"] == etat["nb_ply"] == 4  # choix CCL : position de FIN par défaut (point 4)
    assert etat["trait_modifiable"] is False
    assert etat["sans"] == ["e4", "e5", "Nf3", "Nc6"]


def test_choisir_partie_fen_seule_sans_aucun_coup_acceptee(_np_state_isolee):
    """Point 5 : un PGN réduit à un en-tête FEN, sans aucun coup, est
    accepté comme point de départ."""
    backend = _np_state_isolee
    np_mod.finale_np_import_texte({"texte": PGN_TROIS_PARTIES})
    np_mod.finale_np_choisir_partie({"index": 1})
    etat = _dernier_etat_np(backend)
    assert etat["source"] == "importee"
    assert etat["ply"] == 0 and etat["nb_ply"] == 0
    assert chess.Board(etat["fen"]) == chess.Board("8/8/8/4k3/8/8/4K3/4R3 w - - 0 1")


def test_choisir_partie_invalide_refusee_sans_changer_la_source(_np_state_isolee):
    backend = _np_state_isolee
    np_mod.finale_np_import_texte({"texte": PGN_TROIS_PARTIES})
    np_mod.finale_np_choisir_partie({"index": 2})  # la partie illisible
    assert _evenements(backend, "finale_np_erreur")[-1]["message_key"] == "finales.np.erreur.partie_invalide"
    assert np_mod.etat_ecran()["source"] is None  # aucune sélection n'a eu lieu


def test_naviguer_debut_avancer_reculer_fin_et_clic_sur_un_coup(_np_state_isolee):
    backend = _np_state_isolee
    np_mod.finale_np_import_texte({"texte": PGN_TROIS_PARTIES})
    np_mod.finale_np_choisir_partie({"index": 0})
    assert _dernier_etat_np(backend)["ply"] == 4

    np_mod.finale_np_naviguer({"cmd": "debut"})
    assert _dernier_etat_np(backend)["ply"] == 0
    np_mod.finale_np_naviguer({"cmd": "avancer"})
    assert _dernier_etat_np(backend)["ply"] == 1
    np_mod.finale_np_naviguer({"cmd": "reculer"})
    assert _dernier_etat_np(backend)["ply"] == 0
    np_mod.finale_np_naviguer({"ply": 3})  # clic direct sur le 3e coup
    assert _dernier_etat_np(backend)["ply"] == 3
    np_mod.finale_np_naviguer({"cmd": "fin"})
    assert _dernier_etat_np(backend)["ply"] == 4
    # Toujours revalidé contre la longueur réelle — jamais de dépassement.
    np_mod.finale_np_naviguer({"ply": 99})
    assert _dernier_etat_np(backend)["ply"] == 4


# ── Position illégale/déjà terminée (point 9) ────────────────────────────

def test_jouer_position_illegale_refuse_sans_rien_lancer(_np_state_isolee):
    backend = _np_state_isolee
    set_virtual_mode(True)
    np_mod.finale_np_poser_fen({"fen": "8/8/8/4k3/4K3/8/8/8 w - - 0 1"})  # rois adjacents
    assert _dernier_etat_np(backend)["probleme"] == "illegale"

    np_mod.finale_np_jouer()
    assert _evenements(backend, "finale_np_erreur")[-1]["message_key"] == "finales.np.erreur.position_illegale"
    assert _dernier_app_state(backend)[0] != "finale_playing"


def test_jouer_et_enregistrer_position_deja_terminee_refuses(_np_state_isolee):
    backend = _np_state_isolee
    set_virtual_mode(True)
    fen_mat = "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3"  # mat du berger (fou)
    np_mod.finale_np_poser_fen({"fen": fen_mat})
    assert chess.Board(fen_mat).is_checkmate()
    assert _dernier_etat_np(backend)["probleme"] == "terminee"

    np_mod.finale_np_jouer()
    assert _evenements(backend, "finale_np_erreur")[-1]["message_key"] == "finales.np.erreur.position_terminee"
    assert _dernier_app_state(backend)[0] != "finale_playing"

    nb_avant = len(finales_lib.get_finales("finale"))  # inclut l'amorce _SEED_FINALES
    np_mod.finale_np_enregistrer({"nom": "Peu importe", "liste": "finales"})
    assert _evenements(backend, "finale_np_erreur")[-1]["message_key"] == "finales.np.erreur.position_terminee"
    assert len(finales_lib.get_finales("finale")) == nb_avant


def test_enregistrer_sans_position_refuse(_np_state_isolee):
    backend = _np_state_isolee
    np_mod.finale_np_enregistrer({"nom": "X", "liste": "finales"})
    assert _evenements(backend, "finale_np_erreur")[-1]["message_key"] == "finales.np.erreur.aucune_position"


# ── Jouer cette position (points 10/11), Alain Blancs/Noirs ─────────────

@pytest.mark.parametrize("camp_alain, trait_fen", [("blancs", " w "), ("noirs", " b ")])
def test_jouer_lance_partie_sans_enregistrer_et_ignore_camps_inverses(
    _np_state_isolee, monkeypatch, camp_alain, trait_fen,
):
    """Point 10/11 : lancée SANS être enregistrée dans la bibliothèque, nom
    "Position posée" (nom_key, jamais data.nom), et « Camps inversés »
    mémorisé à True n'a aucun effet sur ce lancement — sa valeur en
    mémoire n'est pas non plus modifiée. Couvre Alain Blancs (trait direct)
    et Alain Noirs (l'adversaire a le trait de départ)."""
    backend = _np_state_isolee
    save_config({"finales_camps_inverses": True})
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn())
    set_virtual_mode(True)

    fen = FEN_DEPART.replace(" w ", trait_fen)
    np_mod.finale_np_poser_fen({"fen": fen})
    np_mod.finale_np_set_camp_alain({"camp": camp_alain})
    assert np_mod.etat_ecran()["probleme"] is None

    nb_avant = len(finales_lib.get_finales("finale"))  # inclut l'amorce _SEED_FINALES
    np_mod.finale_np_jouer()
    assert _attendre(lambda: _dernier_app_state(backend)[0] == "finale_playing")
    state, payload = _dernier_app_state(backend)
    assert payload["nom_key"] == "finales.np.nom_posee"
    assert payload["nom"] == ""  # jamais le nom par défaut d'une entrée de bibliothèque

    # Bibliothèque strictement inchangée (point F : "sans l'enregistrer").
    assert len(finales_lib.get_finales("finale")) == nb_avant
    # Le réglage mémorisé n'est ni lu, ni modifié par ce lancement (point 11).
    assert load_config()["finales_camps_inverses"] is True


def test_jouer_partie_importee_nom_key_position_importee(_np_state_isolee, monkeypatch):
    backend = _np_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn())
    set_virtual_mode(True)
    np_mod.finale_np_import_texte({"texte": PGN_TROIS_PARTIES})
    np_mod.finale_np_choisir_partie({"index": 0})

    np_mod.finale_np_jouer()
    assert _attendre(lambda: _dernier_app_state(backend)[0] == "finale_playing")
    assert _dernier_app_state(backend)[1]["nom_key"] == "finales.np.nom_importee"


# ── Enregistrer dans une liste (point 13) ────────────────────────────────

def test_enregistrer_nom_requis(_np_state_isolee):
    backend = _np_state_isolee
    nb_avant = len(finales_lib.get_finales("finale"))  # inclut l'amorce _SEED_FINALES
    np_mod.finale_np_poser_fen({"fen": FEN_DEPART})
    np_mod.finale_np_enregistrer({"nom": "   ", "liste": "finales"})
    assert _evenements(backend, "finale_np_erreur")[-1]["message_key"] == "finales.np.erreur.nom_requis"
    assert len(finales_lib.get_finales("finale")) == nb_avant


def test_enregistrer_cree_une_entree_dans_la_bonne_liste_avec_sauvegarde_datee(_np_state_isolee, tmp_path):
    backend = _np_state_isolee
    np_mod.finale_np_poser_fen({"fen": FEN_DEPART})

    np_mod.finale_np_enregistrer({"nom": "Ma position", "description": "d", "liste": "mats"})
    evt = _evenements(backend, "finale_np_enregistre")[-1]
    assert evt["categorie"] == "mat"
    entries = finales_lib.get_finales("mat")
    assert len(entries) == 1 and entries[0]["nom"] == "Ma position"
    # Sauvegarde datée du fichier de bibliothèque avant écriture (point 13,
    # finales.add_finale -> _sauvegarder_avant_ecriture déjà en place).
    sauvegardes = list(tmp_path.glob("finales.json.*.bak")) + list(tmp_path.glob("*finales*.bak*"))
    # Le format exact du nom de sauvegarde appartient à finales.py (déjà
    # testé ailleurs) — ici, seule compte la présence d'AU MOINS un fichier
    # supplémentaire à côté de finales.json après enregistrement.
    autres_fichiers = [p for p in tmp_path.iterdir() if p.name != "demos" and p.name != "finales.json"]
    assert autres_fichiers, "aucune sauvegarde créée avant l'écriture de la bibliothèque"


def test_enregistrer_doublon_signale_puis_accepte_en_force(_np_state_isolee):
    backend = _np_state_isolee
    nb_avant = len(finales_lib.get_finales("finale"))  # inclut l'amorce _SEED_FINALES
    np_mod.finale_np_poser_fen({"fen": FEN_DEPART})
    np_mod.finale_np_enregistrer({"nom": "Première", "liste": "finales"})
    assert _evenements(backend, "finale_np_enregistre")
    assert len(finales_lib.get_finales("finale")) == nb_avant + 1

    # Même position, même liste : signalée AVANT toute écriture.
    np_mod.finale_np_enregistrer({"nom": "Doublon", "liste": "finales"})
    assert _evenements(backend, "finale_np_doublon")[-1]["nom"] == "Première"
    assert len(finales_lib.get_finales("finale")) == nb_avant + 1  # pas encore écrite

    # Confirmée explicitement (force=True) : ajoutée, jamais un écrasement.
    np_mod.finale_np_enregistrer({"nom": "Doublon", "liste": "finales", "force": True})
    assert _evenements(backend, "finale_np_enregistre")[-1]["nom"] == "Doublon"
    noms = {e["nom"] for e in finales_lib.get_finales("finale")}
    assert {"Première", "Doublon"} <= noms
    assert len(finales_lib.get_finales("finale")) == nb_avant + 2


# ── finale_verdict_estime.py (logique pure) ──────────────────────────────

def test_position_illegale_ou_terminee():
    assert finale_verdict_estime.position_illegale_ou_terminee(FEN_DEPART) is None
    assert finale_verdict_estime.position_illegale_ou_terminee("pas un fen") == "illegale"
    assert finale_verdict_estime.position_illegale_ou_terminee(
        "8/8/8/4k3/4K3/8/8/8 w - - 0 1"
    ) == "illegale"
    assert finale_verdict_estime.position_illegale_ou_terminee(
        "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3"
    ) == "terminee"


def test_verdict_estime_sur_via_tablebase_jamais_le_moteur(monkeypatch):
    appele = []
    monkeypatch.setattr(
        finale_verdict_estime.finale_tablebase, "verdict_pour_alain",
        lambda fen, camp: {"resultat": "gagnant", "source": "syzygy"},
    )

    def _evaluer_jamais_appele(board):
        appele.append(board)
        return {"cp": 0, "mate": None}

    verdict = finale_verdict_estime.verdict_estime_pour_alain(FEN_DEPART, "blancs", _evaluer_jamais_appele)
    assert verdict == {
        "type": finale_verdict_estime.TYPE_SUR, "resultat": "gagnant", "cp": None, "source": "syzygy",
    }
    assert appele == []  # jamais appelé si les tables donnent déjà un verdict sûr


def test_verdict_estime_mate_annonce_gagnant_ou_perdant_selon_orientation(monkeypatch):
    monkeypatch.setattr(
        finale_verdict_estime.finale_tablebase, "verdict_pour_alain", lambda fen, camp: None,
    )
    # Mate positif du point de vue du joueur au trait (ici les Blancs, au
    # trait) = gagnant pour Alain-Blancs, perdant pour Alain-Noirs.
    evaluer = lambda board: {"cp": None, "mate": 3}
    assert finale_verdict_estime.verdict_estime_pour_alain(FEN_DEPART, "blancs", evaluer)["resultat"] == "gagnant"
    assert finale_verdict_estime.verdict_estime_pour_alain(FEN_DEPART, "noirs", evaluer)["resultat"] == "perdant"


def test_verdict_estime_equilibre_sous_le_seuil_jamais_nulle(monkeypatch):
    monkeypatch.setattr(
        finale_verdict_estime.finale_tablebase, "verdict_pour_alain", lambda fen, camp: None,
    )
    evaluer = lambda board: {"cp": config.FINALE_IMPORT_SEUIL_NULLE_CP - 1, "mate": None}
    verdict = finale_verdict_estime.verdict_estime_pour_alain(FEN_DEPART, "blancs", evaluer)
    assert verdict["resultat"] == "equilibre"
    assert verdict["type"] == finale_verdict_estime.TYPE_ESTIME  # jamais "nulle" (pas une certitude)


def test_verdict_estime_inconnu_si_moteur_indisponible(monkeypatch):
    monkeypatch.setattr(
        finale_verdict_estime.finale_tablebase, "verdict_pour_alain", lambda fen, camp: None,
    )
    verdict = finale_verdict_estime.verdict_estime_pour_alain(FEN_DEPART, "blancs", None)
    assert verdict == {
        "type": finale_verdict_estime.TYPE_INCONNU, "resultat": None, "cp": None, "source": None,
    }

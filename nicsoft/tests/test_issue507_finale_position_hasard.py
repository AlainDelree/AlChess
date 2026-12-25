"""
nicsoft/tests/test_issue507_finale_position_hasard.py — AlChess (issue
#507, étape 5b 1/2, partie B : étape d'entraînement « Position au hasard »)

Câblage serveur de la nouvelle étape (nicsoft/core/game_manager_modes/
finales.py::_lancer_hasard/_demarrer_tirage_hasard/_handle_finale_action)
— même harnais que test_issue496_finales_etapes.py (_FakeBackend,
`_build_jouer_fn` substitué, jamais de vrai moteur/réseau). L'algorithme de
tirage lui-même (nicsoft/modes/finales/finale_hasard.py) est testé en
isolation par test_issue458_finale_hasard.py — ce fichier-ci vérifie
seulement le CÂBLAGE : disponibilité/refus, conservation matériel/camp/
trait/résultat, absence d'appel réseau, non-perte de la partie en cours en
cas d'échec, effet nul d'un retour au menu pendant un tirage en vol, les
boutons « Autre position au hasard »/« Rejouer cette position », et le
grisage de « Camps inversés » à cette étape.

Aucun appel réseau réel possible ici : `_verifier_position_hasard`
(finales.py) ne sonde jamais le service Lichess (voir sa docstring) — le
garde-fou réseau global d'issue #327 (conftest.py) ferait de toute façon
échouer tout test ci-dessous si c'était le cas, le tirage pouvant faire
jusqu'à 200 essais."""

import queue as _queue
import random
import threading
import time

import chess
import pytest

import nicsoft.core.game_manager_modes.finales as finales_launcher
import nicsoft.core.ihm_port as ihm_port
from nicsoft import config
from nicsoft.core.config_manager import load_config, save_config
from nicsoft.core.game_manager_modes.state import set_virtual_mode
from nicsoft.modes.finales import finales as finales_lib


class _FakeBackend(ihm_port._NullBackend):
    def __init__(self):
        super().__init__()
        self.events = []
        self.app_states = []
        self.virtual_boards = []

    def get_action(self, timeout=0.0):
        try:
            return self.action_queue.get(timeout=timeout)
        except _queue.Empty:
            return None

    def send_event(self, event_type, data):
        self.events.append((event_type, data))

    def set_virtual_board(self, vb):
        self.virtual_boards.append(vb)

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


def _premier_coup_legal(board):
    moves = list(board.legal_moves)
    return moves[0] if moves else None


class _FakeEngineHasard:
    """Décisif du point de vue du joueur AU TRAIT, quelle que soit la
    position (le matériel tiré reste toujours le même : roi+dame contre roi
    seul, voir FEN_FINALE) — seul comportement nécessaire ici, le tirage
    lui-même étant déjà testé en isolation (test_issue458_finale_hasard.py)."""

    def __init__(self, wdl=(950, 30, 20)):
        self._wdl = wdl

    def quit(self):
        pass

    def evaluate(self, board, depth=8):
        return {"wdl": self._wdl}

    def evaluate_move(self, board, move, depth=8, n_lines=3):
        return "bon", 0, None

    def get_multipv(self, board):
        return []


def _fake_build_jouer_fn_hasard(jouer_fn=None, wdl=(950, 30, 20)):
    fn = jouer_fn or _premier_coup_legal

    def _build(engine_holder):
        engine_holder.append(_FakeEngineHasard(wdl))
        return fn

    return _build


def _dernier_etat(backend):
    for event_type, data in reversed(backend.events):
        if event_type == "finale_etat":
            return data
    return None


def _tous_les_etats(backend):
    return [data for event_type, data in backend.events if event_type == "finale_etat"]


def _evenements(backend, event_type):
    return [data for et, data in backend.events if et == event_type]


def _arreter_finale():
    ihm_port.get_action_queue().put({"type": "back_menu"})
    _attendre(
        lambda: finales_launcher._finale_thread is not None and not finales_launcher._finale_thread.is_alive()
    )


@pytest.fixture
def _finales_state_isolee(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FINALES_PATH", tmp_path / "finales.json")
    demos_dir = tmp_path / "demos"
    demos_dir.mkdir()
    monkeypatch.setattr(config, "FINALE_DEMOS_DIR", demos_dir)
    old_backend = ihm_port._backend
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    set_virtual_mode(False)
    finales_launcher._finale_thread = None
    yield backend
    thread = finales_launcher._finale_thread
    if thread is not None and thread.is_alive():
        backend.action_queue.put({"type": "back_menu"})
        thread.join(timeout=3.0)
    set_virtual_mode(False)
    finales_launcher._finale_thread = None
    ihm_port.register_backend(old_backend)


# Roi+Dame (Alain) contre roi isolé — aucune recette dans le dossier de
# démonstrations isolé/vide ci-dessus : démarre toujours en partie libre.
FEN_FINALE = "6k1/8/6K1/8/8/8/8/Q7 w - - 0 1"


# ── Disponibilité (point 9) ──────────────────────────────────────────────

def test_hasard_refuse_pour_position_posee(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn_hasard())
    set_virtual_mode(True)
    finales_launcher.launch_finale_posee(FEN_FINALE, "blancs", "finales.np.nom_posee")
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    assert _dernier_etat(backend)["etape"] == "partie_libre"

    ihm_port.get_action_queue().put({"type": "finale_etape_choisir", "etape": "position_hasard"})
    assert _attendre(lambda: _evenements(backend, "finale_erreur"))
    assert _evenements(backend, "finale_erreur")[-1]["message_key"] == "finales.erreur.hasard_indisponible"
    assert _dernier_etat(backend)["etape"] == "partie_libre"  # session inchangée
    _arreter_finale()


def test_hasard_refuse_pour_un_mat(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn_hasard())
    entry = finales_lib.add_finale(
        fen=FEN_FINALE, camp_alain="blancs", nom="Mat test", description="d", categorie="mat",
    )
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    ihm_port.get_action_queue().put({"type": "finale_etape_choisir", "etape": "position_hasard"})
    assert _attendre(lambda: _evenements(backend, "finale_erreur"))
    assert _evenements(backend, "finale_erreur")[-1]["message_key"] == "finales.erreur.hasard_indisponible"
    _arreter_finale()


# ── Matériel/camp/trait/résultat conservés (points 8/13), les deux camps ─

@pytest.mark.parametrize("camp_alain", ["blancs", "noirs"])
def test_tirage_conserve_materiel_camp_trait(_finales_state_isolee, monkeypatch, camp_alain):
    """Couvre explicitement « Alain avec les Noirs » / « adversaire au
    trait » (camp_alain="noirs" : l'adversaire, qui a toujours la dame ici,
    joue seul son premier coup avant même qu'Alain ne voie la position —
    voir PartieFinale.__init__)."""
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn_hasard())
    entry = finales_lib.add_finale(fen=FEN_FINALE, camp_alain=camp_alain, nom="Dame et roi", description="d")
    set_virtual_mode(True)
    random.seed(1234)

    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    assert _dernier_etat(backend)["etape"] == "partie_libre"

    materiel_avant = chess.Board(FEN_FINALE).piece_map()

    ihm_port.get_action_queue().put({"type": "finale_etape_choisir", "etape": "position_hasard"})
    assert _attendre(lambda: _dernier_etat(backend).get("etape") == "position_hasard", timeout=10.0)
    etat = _dernier_etat(backend)
    board_tire = chess.Board(etat["fen"])
    pieces_tirees = board_tire.piece_map()

    assert sorted(p.piece_type for p in pieces_tirees.values()) == \
        sorted(p.piece_type for p in materiel_avant.values())
    assert sum(1 for p in pieces_tirees.values() if p.color == chess.WHITE) == \
        sum(1 for p in materiel_avant.values() if p.color == chess.WHITE)
    assert sum(1 for p in pieces_tirees.values() if p.color == chess.BLACK) == \
        sum(1 for p in materiel_avant.values() if p.color == chess.BLACK)

    assert etat["camp_alain"] == camp_alain
    # Toujours le trait d'Alain une fois la position affichée (l'adversaire,
    # s'il avait le trait sur la position tirée, a déjà joué — même règle
    # qu'au lancement normal d'une finale, voir PartieFinale.__init__).
    assert etat["trait"] == camp_alain
    if camp_alain == "noirs":
        assert len(etat["coups"]) == 1  # l'ouverture jouée seule par l'adversaire
    _arreter_finale()


# ── Échec du tirage : partie en cours jamais perdue (points 15/16) ──────

def test_echec_du_tirage_ne_perd_pas_la_partie_en_cours(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn_hasard())
    entry = finales_lib.add_finale(fen=FEN_FINALE, camp_alain="blancs", nom="Dame et roi", description="d")
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    etat_avant = _dernier_etat(backend)
    assert etat_avant["etape"] == "partie_libre"

    monkeypatch.setattr(
        finales_launcher.finale_hasard, "generer_position_hasard",
        lambda *a, **k: {"erreur": "impossible", "essais": 200},
    )
    ihm_port.get_action_queue().put({"type": "finale_etape_choisir", "etape": "position_hasard"})
    assert _attendre(lambda: _evenements(backend, "finale_erreur"))
    assert _evenements(backend, "finale_erreur")[-1]["message_key"] == "finales.erreur.hasard_echec"
    etat_apres = _dernier_etat(backend)
    assert etat_apres["etape"] == "partie_libre"
    assert etat_apres["fen"] == etat_avant["fen"]
    _arreter_finale()


# ── Retour au menu pendant un tirage en vol (point 16) ──────────────────

def test_retour_menu_pendant_tirage_ne_laisse_rien_apres(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn_hasard())
    entry = finales_lib.add_finale(fen=FEN_FINALE, camp_alain="blancs", nom="Dame et roi", description="d")
    set_virtual_mode(True)

    reel_generer = finales_launcher.finale_hasard.generer_position_hasard

    def _tirage_lent(*a, **k):
        time.sleep(0.5)
        return reel_generer(*a, **k)

    monkeypatch.setattr(finales_launcher.finale_hasard, "generer_position_hasard", _tirage_lent)

    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    ihm_port.get_action_queue().put({"type": "finale_etape_choisir", "etape": "position_hasard"})
    assert _attendre(lambda: _dernier_etat(backend).get("hasard_en_cours") is True)

    ihm_port.get_action_queue().put({"type": "back_menu"})
    assert _attendre(
        lambda: finales_launcher._finale_thread is not None and not finales_launcher._finale_thread.is_alive()
    )
    nb_evenements_avant = len(backend.events)
    nb_app_states_avant = len(backend.app_states)
    time.sleep(1.0)  # laisse le tirage (ralenti) se terminer APRÈS la fin de la session
    assert len(backend.events) == nb_evenements_avant
    assert len(backend.app_states) == nb_app_states_avant


# ── « Autre position au hasard » / « Rejouer cette position » (point 11) ─

def test_autre_position_et_rejouer_cette_position(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn_hasard())
    entry = finales_lib.add_finale(fen=FEN_FINALE, camp_alain="blancs", nom="Dame et roi", description="d")
    set_virtual_mode(True)
    random.seed(42)

    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    ihm_port.get_action_queue().put({"type": "finale_etape_choisir", "etape": "position_hasard"})
    assert _attendre(lambda: _dernier_etat(backend).get("etape") == "position_hasard", timeout=10.0)
    fen_1 = _dernier_etat(backend)["fen"]

    ihm_port.get_action_queue().put({"type": "finale_hasard_autre"})
    assert _attendre(
        lambda: (_dernier_etat(backend) or {}).get("fen") not in (None, fen_1)
        and _dernier_etat(backend).get("etape") == "position_hasard",
        timeout=10.0,
    )
    fen_2 = _dernier_etat(backend)["fen"]
    assert fen_2 != fen_1

    ihm_port.get_action_queue().put({"type": "finale_hasard_rejouer"})
    assert _attendre(lambda: _dernier_etat(backend).get("etape") == "position_hasard", timeout=10.0)
    # "Rejouer cette position" : reprend la DERNIÈRE position tirée, jamais
    # un nouveau tirage.
    assert _dernier_etat(backend)["fen"] == fen_2
    _arreter_finale()


# ── « Camps inversés » grisé sans effet à cette étape (point 12) ────────

def test_camps_inverses_sans_effet_a_l_etape_hasard(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn_hasard())
    entry = finales_lib.add_finale(fen=FEN_FINALE, camp_alain="blancs", nom="Dame et roi", description="d")
    set_virtual_mode(True)
    save_config({"finales_camps_inverses": False})

    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    ihm_port.get_action_queue().put({"type": "finale_etape_choisir", "etape": "position_hasard"})
    assert _attendre(lambda: _dernier_etat(backend).get("etape") == "position_hasard", timeout=10.0)

    nb_avant = len(_tous_les_etats(backend))
    ihm_port.get_action_queue().put({"type": "finale_camps_inverses", "value": True})
    time.sleep(0.3)
    assert len(_tous_les_etats(backend)) == nb_avant  # ignoré : aucun nouvel état envoyé
    assert load_config()["finales_camps_inverses"] is False  # jamais modifié
    _arreter_finale()


# ── Issue #513, point 5 : coup/autre étape pendant la recherche (silence) ─

def test_coup_joue_pendant_tirage_hasard_n_annule_rien_et_est_garde(_finales_state_isolee, monkeypatch):
    """Un coup joué par Alain PENDANT la recherche de « Position au hasard »
    n'annule rien côté tirage (jeton inchangé) — la recherche, elle, doit
    s'annuler en SILENCE, et ce qu'Alain vient de jouer doit être gardé,
    jamais remplacé par la position tirée qui arrive ensuite, en retard."""
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn_hasard())
    entry = finales_lib.add_finale(fen=FEN_FINALE, camp_alain="blancs", nom="Dame et roi", description="d")
    set_virtual_mode(True)

    debloquer = threading.Event()

    def _tirage_lent(*a, **k):
        debloquer.wait(timeout=5.0)
        return {"fen": FEN_FINALE, "essais": 1, "verdict": "gagnant", "verdict_source": "local"}

    monkeypatch.setattr(finales_launcher.finale_hasard, "generer_position_hasard", _tirage_lent)

    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    fen_avant = _dernier_etat(backend)["fen"]
    vb = backend.virtual_boards[-1]

    ihm_port.get_action_queue().put({"type": "finale_etape_choisir", "etape": "position_hasard"})
    assert _attendre(lambda: _dernier_etat(backend).get("hasard_en_cours") is True)

    coup = next(iter(chess.Board(fen_avant).legal_moves))
    vb.post_move(coup.uci())
    assert _attendre(
        lambda: _dernier_etat(backend)["fen"] != fen_avant and not _dernier_etat(backend)["reflexion"]
    )
    etape_apres_coup = _dernier_etat(backend)["etape"]
    fen_apres_coup = _dernier_etat(backend)["fen"]
    assert etape_apres_coup == "partie_libre"  # jamais "position_hasard"

    debloquer.set()  # le tirage se termine ENFIN, en retard
    time.sleep(0.3)
    # Annulation silencieuse : rien n'écrase ce qu'Alain vient de jouer.
    assert _dernier_etat(backend)["etape"] == "partie_libre"
    assert _dernier_etat(backend)["fen"] == fen_apres_coup
    # "hasard_en_cours" n'est transmis que par les évènements de ce tirage
    # lui-même (jamais mémorisé dans l'état, voir _augmenter) : son absence
    # du dernier "finale_etat" réel (celui du coup d'Alain) est donc tout
    # aussi probante qu'un "False" explicite — même lecture que
    # app_finales.js ("!!data.hasard_en_cours").
    assert not _dernier_etat(backend).get("hasard_en_cours")
    _arreter_finale()


def test_autre_etape_pendant_tirage_hasard_n_annule_rien_et_est_gardee(_finales_state_isolee, monkeypatch):
    """Choisir une AUTRE étape (démonstration) PENDANT la recherche de
    « Position au hasard » : même règle — la recherche s'annule en
    silence, l'étape choisie par Alain n'est jamais remplacée par la
    position tirée qui arrive ensuite."""
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn_hasard())
    entry = finales_lib.add_finale(fen=FEN_FINALE, camp_alain="blancs", nom="Dame et roi", description="d")
    set_virtual_mode(True)

    debloquer = threading.Event()

    def _tirage_lent(*a, **k):
        debloquer.wait(timeout=5.0)
        return {"fen": FEN_FINALE, "essais": 1, "verdict": "gagnant", "verdict_source": "local"}

    monkeypatch.setattr(finales_launcher.finale_hasard, "generer_position_hasard", _tirage_lent)

    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    ihm_port.get_action_queue().put({"type": "finale_etape_choisir", "etape": "position_hasard"})
    assert _attendre(lambda: _dernier_etat(backend).get("hasard_en_cours") is True)

    ihm_port.get_action_queue().put({"type": "finale_etape_choisir", "etape": "demonstration"})
    assert _attendre(lambda: _dernier_etat(backend).get("etape") == "demonstration")

    debloquer.set()  # le tirage se termine ENFIN, en retard
    time.sleep(0.3)
    assert _dernier_etat(backend)["etape"] == "demonstration"  # jamais "position_hasard"
    _arreter_finale()


# ── Issue #513, point 6 : exception traitée comme un échec normal ───────

def test_exception_pendant_tirage_hasard_traitee_comme_echec_normal(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn_hasard())
    entry = finales_lib.add_finale(fen=FEN_FINALE, camp_alain="blancs", nom="Dame et roi", description="d")
    set_virtual_mode(True)

    def _tirage_exception(*a, **k):
        raise RuntimeError("panne simulée")

    monkeypatch.setattr(finales_launcher.finale_hasard, "generer_position_hasard", _tirage_exception)

    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    etat_avant = _dernier_etat(backend)

    ihm_port.get_action_queue().put({"type": "finale_etape_choisir", "etape": "position_hasard"})
    assert _attendre(lambda: _evenements(backend, "finale_erreur"))
    assert _evenements(backend, "finale_erreur")[-1]["message_key"] == "finales.erreur.hasard_echec"
    assert _attendre(lambda: _dernier_etat(backend).get("hasard_en_cours") is False)
    etat_apres = _dernier_etat(backend)
    assert etat_apres["etape"] == "partie_libre"
    assert etat_apres["fen"] == etat_avant["fen"]
    _arreter_finale()

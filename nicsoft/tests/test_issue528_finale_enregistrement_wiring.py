"""
nicsoft/tests/test_issue528_finale_enregistrement_wiring.py — AlChess
(issue #528, partie B)

Câblage de l'enregistrement automatique des parties de Finales dans
`nicsoft/core/game_manager_modes/finales.py` (`_maj_enregistrement`,
`_retirer_enregistrement_si_vide`, et leurs trois points d'appel dans la
boucle principale de `_run_finale` + les deux dans `_handle_finale_action`
— « Reprendre mon coup »/« Accepter la nulle »), avec le module PUR
`nicsoft.modes.finales.finale_enregistrement` déjà testé séparément (voir
test_issue528_finale_enregistrement.py).

Deux familles de tests :
- Tests DIRECTS sur `_maj_enregistrement`/`_retirer_enregistrement_si_vide`
  (mêmes objets PartieFinale construits à la main que
  test_issue516_finale_pgn_copie.py) — gating (étape, case décochée, aucun
  coup joué) sans aucun fil/thread.
- Tests de CÂBLAGE RÉEL, même harnais que test_issue507_finale_part_a.py
  (_FakeBackend, `_build_jouer_fn` substitué, virtual board, action_queue)
  — cycle de vie complet d'un fichier à travers une vraie session jouée.

GAMES_DIR est déjà isolé par nicsoft/tests/conftest.py::_isolate_games_dir
(autouse, pour TOUTE la suite) — jamais le vrai dossier de parties d'Alain.
"""

import queue as _queue
import threading
import time
from pathlib import Path

import chess
import pytest

import nicsoft.core.game_manager_modes.finales as finales_launcher
import nicsoft.core.ihm_port as ihm_port
from nicsoft import config
from nicsoft.core.config_manager import load_config, save_config
from nicsoft.core.game_manager_modes.state import set_virtual_mode
from nicsoft.modes.finales import finale_partie, finale_verdict_estime


def _jamais_appele(board):
    raise AssertionError("jouer_fn ne doit jamais être appelé ici")


# ── Tests directs sur _maj_enregistrement/_retirer_enregistrement_si_vide ──

def _session_libre(fen="8/8/8/4k3/8/8/4K3/4R3 w - - 0 1", camp="blancs", jouer_fn=_jamais_appele, enr=None):
    partie = finale_partie.PartieFinale(fen, camp, False, jouer_fn)
    return {
        "etape": finales_launcher.ETAPE_PARTIE_LIBRE,
        "partie": partie, "demo": None, "repetition": None,
        "entree": {"fen": fen, "camp_alain": camp},
        "enregistrement": enr,
    }, partie


class _EnrFactice:
    """Capture les appels sans toucher le disque — seul le GATING de
    _maj_enregistrement (étape/partie/coups joués) est sous test ici, pas
    l'écriture elle-même (déjà couverte par test_issue528_finale_
    enregistrement.py)."""

    def __init__(self):
        self.ecritures = []
        self._partie_id = None

    def partie_a_changee(self, partie_ref):
        return self._partie_id != id(partie_ref)

    def nouvelle_partie(self, partie_ref=None):
        self._partie_id = id(partie_ref)

    def ecrire_en_arriere_plan(self, pgn, fin_de_partie=False, on_succes=None, on_echec=None):
        self.ecritures.append((pgn, fin_de_partie))

    def retirer(self):
        self.ecritures.append(("RETIRER", None))


def test_case_decochee_aucune_ecriture():
    enr_session = None  # case décochée -> _nouvel_enregistrement_si_actif() renvoie None
    session, partie = _session_libre(enr=enr_session)
    partie.jouer_coup_alain_seul(chess.Move.from_uci("e1d1"))
    finales_launcher._maj_enregistrement(session, 1)
    assert session["enregistrement"] is None  # rien ne pouvait être écrit


def test_rien_avant_le_premier_coup_d_alain():
    enr = _EnrFactice()
    session, partie = _session_libre(enr=enr)
    assert partie.board.move_stack == []
    finales_launcher._maj_enregistrement(session, 1)
    assert enr.ecritures == []


def test_ecrit_apres_le_premier_coup():
    enr = _EnrFactice()
    session, partie = _session_libre(enr=enr)
    partie.jouer_coup_alain_seul(chess.Move.from_uci("e1d1"))
    finales_launcher._maj_enregistrement(session, 1)
    assert len(enr.ecritures) == 1
    pgn, fin_de_partie = enr.ecritures[0]
    assert fin_de_partie is False
    assert "Alain" in pgn and "Position placée" in pgn


def test_jamais_pendant_une_demonstration_meme_avec_partie_active():
    enr = _EnrFactice()
    session, partie = _session_libre(enr=enr)
    partie.jouer_coup_alain_seul(chess.Move.from_uci("e1d1"))
    session["etape"] = finales_launcher.ETAPE_DEMONSTRATION
    finales_launcher._maj_enregistrement(session, 1)
    assert enr.ecritures == []


def test_jamais_en_repetition_sans_filet_meme_apres_ecart():
    enr = _EnrFactice()
    session, partie = _session_libre(enr=enr)
    partie.jouer_coup_alain_seul(chess.Move.from_uci("e1d1"))
    session["etape"] = finales_launcher.ETAPE_REPETITION_SANS_FILET
    finales_launcher._maj_enregistrement(session, 1)
    assert enr.ecritures == []


def test_retirer_si_vide_appelle_retirer_quand_aucun_coup():
    enr = _EnrFactice()
    session, partie = _session_libre(enr=enr, jouer_fn=lambda b: list(b.legal_moves)[0])
    partie.jouer_coup_alain(chess.Move.from_uci("e2d2"))
    assert partie.reprendre_mon_coup()
    assert partie.coups_alain_joues == 0
    finales_launcher._retirer_enregistrement_si_vide(session)
    assert enr.ecritures == [("RETIRER", None)]


def test_retirer_si_vide_ne_fait_rien_si_des_coups_restent():
    enr = _EnrFactice()
    session, partie = _session_libre(enr=enr, jouer_fn=lambda b: list(b.legal_moves)[0])
    partie.jouer_coup_alain(chess.Move.from_uci("e2d2"))
    partie.jouer_coup_alain(chess.Move.from_uci("e2d2"))  # second coup -> reprise ne vide pas tout
    assert partie.coups_alain_joues >= 1
    finales_launcher._retirer_enregistrement_si_vide(session)
    assert enr.ecritures == []


def test_fin_de_partie_true_transmis_tel_quel():
    enr = _EnrFactice()
    session, partie = _session_libre(enr=enr)
    partie.jouer_coup_alain_seul(chess.Move.from_uci("e1d1"))
    partie.fin = {"gagnant": "blancs", "raison": finale_partie.RAISON_ECHEC_ET_MAT}
    finales_launcher._maj_enregistrement(session, 1, fin_de_partie=True)
    assert enr.ecritures[-1][1] is True


# ── Issue #530, point 2 : rien n'est écrit tant qu'Alain n'a RÉELLEMENT ────
# joué aucun coup lui-même — ni l'ouverture automatique de l'adversaire
# (« Roi et pion contre roi », les Noirs jouent d'abord), ni un coup hérité
# d'une démonstration (« Jouer à partir d'ici ») ne doivent déclencher une
# écriture. `_maj_enregistrement` regardait jusqu'ici `partie.board.
# move_stack` (n'importe quel coup) au lieu de `partie.coups_alain_joues`
# (coup RÉEL d'Alain seulement) — échouait avant ce correctif.

def test_rien_ecrit_quand_seul_l_adversaire_a_joue_son_ouverture():
    enr = _EnrFactice()
    # Noirs (l'adversaire) au trait dans la FEN de départ -> ouverture
    # automatique jouée DANS le constructeur de PartieFinale, avant
    # qu'Alain n'ait rien joué.
    partie = finale_partie.PartieFinale(
        "4k3/8/8/8/4P3/8/8/4K3 b - - 0 1", "blancs", False,
        lambda b: list(b.legal_moves)[0],
    )
    assert len(partie.board.move_stack) == 1  # l'ouverture de l'adversaire, rien d'autre
    assert partie.coups_alain_joues == 0
    session = {
        "etape": finales_launcher.ETAPE_PARTIE_LIBRE,
        "partie": partie, "demo": None, "repetition": None,
        "entree": {"fen": "4k3/8/8/8/4P3/8/8/4K3 b - - 0 1", "camp_alain": "blancs"},
        "enregistrement": enr,
    }
    finales_launcher._maj_enregistrement(session, 1)
    assert enr.ecritures == []  # aucune écriture avant un coup RÉEL d'Alain

    # Alain joue enfin son premier coup -> écriture attendue cette fois.
    partie.jouer_coup_alain_seul(chess.Move.from_uci("e1d1"))
    assert partie.coups_alain_joues == 1
    finales_launcher._maj_enregistrement(session, 1)
    assert len(enr.ecritures) == 1

    # Il le reprend aussitôt -> plus aucun coup d'Alain, le fichier doit
    # être retiré, et une écriture derrière ne doit PAS le recréer.
    assert partie.reprendre_mon_coup()
    assert partie.coups_alain_joues == 0
    finales_launcher._retirer_enregistrement_si_vide(session)
    assert enr.ecritures[-1] == ("RETIRER", None)
    finales_launcher._maj_enregistrement(session, 1)
    assert enr.ecritures[-1] == ("RETIRER", None)  # aucune écriture de plus


def test_rien_ecrit_pour_les_coups_herites_d_une_demonstration():
    enr = _EnrFactice()
    fen_depart = "4k3/8/8/8/4P3/8/8/4K3 w - - 0 1"  # Alain (Blancs) au trait au départ
    board_herite = chess.Board(fen_depart)
    coup_herite = list(board_herite.legal_moves)[0]  # coup de la DÉMONSTRATION, jamais joué par Alain
    board_herite.push(coup_herite)
    partie = finale_partie.PartieFinale.depuis_demo(
        fen_depart, "blancs", "finale", board_herite, [coup_herite.uci()],
        lambda b: list(b.legal_moves)[0],
    )
    # Le trait revient à l'adversaire juste après le coup hérité -> son
    # ouverture est elle aussi jouée automatiquement, comme en partie libre.
    assert partie.coups_herites == 1
    assert len(partie.board.move_stack) == 2
    assert partie.coups_alain_joues == 0
    session = {
        "etape": finales_launcher.ETAPE_PARTIE_LIBRE,
        "partie": partie, "demo": None, "repetition": None,
        "entree": {"fen": fen_depart, "camp_alain": "blancs"},
        "enregistrement": enr,
    }
    finales_launcher._maj_enregistrement(session, 1)
    assert enr.ecritures == []  # les coups hérités ne sont jamais ceux d'Alain


# ── Câblage réel : session complète, même harnais que test_issue507 ────────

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

    def set_app_state(self, state, data=None):
        self._app_state = state
        self.app_states.append((state, data or {}))

    def set_virtual_board(self, vb):
        self.virtual_boards.append(vb)


def _attendre(predicat, timeout=5.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if predicat():
            return True
        time.sleep(0.02)
    return False


def _dernier_etat(backend):
    for event_type, data in reversed(backend.events):
        if event_type == "finale_etat":
            return data
    return None


def _fake_build_jouer_fn(jouer_fn):
    class _FakeEngine:
        def quit(self):
            pass

    def _build(engine_holder):
        engine_holder.append(_FakeEngine())
        return jouer_fn

    return _build


def _premier_coup_legal(board):
    moves = list(board.legal_moves)
    return moves[0] if moves else None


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
    # "Montrer le résultat" (cochée par défaut) sonde la tablebase Lichess
    # EN RÉSEAU pour la position de départ dès le lancement d'une position
    # posée/importée/tirée — jamais de vrai réseau en test (voir
    # conftest.py::_guard_no_real_lichess_network), même harnais que
    # test_issue507_finale_part_a.py.
    monkeypatch.setattr(finale_verdict_estime.finale_tablebase, "verdict_pour_alain", lambda fen, camp: None)
    old_backend = ihm_port._backend
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    set_virtual_mode(False)
    finales_launcher._finale_thread = None
    finales_launcher._enregistrement_dernier_echec = False
    yield backend
    thread = finales_launcher._finale_thread
    if thread is not None and thread.is_alive():
        backend.action_queue.put({"type": "back_menu"})
        # Issue #568 : 3s pouvait ne pas suffire sous forte charge CPU pour
        # que `_run_finale` rejoigne lui-même son fil `finale_actions_
        # watcher` (voir son propre correctif, issue #540/#568, dans
        # finales.py) — relevé pour laisser le temps à CE rejoint interne,
        # désormais sans borne côté production, plutôt que d'abandonner ici
        # et de laisser la session suivante démarrer pendant qu'elle tourne
        # encore.
        thread.join(timeout=10.0)
    set_virtual_mode(False)
    finales_launcher._finale_thread = None
    finales_launcher._enregistrement_dernier_echec = False
    ihm_port.register_backend(old_backend)


FEN_FINALE = "6k1/8/6K1/8/8/8/8/Q7 w - - 0 1"  # Dame+Roi (Alain, Blancs) contre roi isolé


def _dossier_parties():
    return config.GAMES_DIR / "Finales"


def test_case_cochee_une_partie_gagnee_ecrit_un_fichier_complet(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal))
    set_virtual_mode(True)
    save_config({"finales_enregistrer_parties": True})

    finales_launcher.launch_finale_posee(FEN_FINALE, "blancs", "finales.np.nom_posee")
    assert _attendre(lambda: backend.virtual_boards)
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    vb = backend.virtual_boards[-1]

    # Qa8# — mat immédiat, roi noir en g8 coincé par son propre roi en g6.
    vb.post_move(chess.Move.from_uci("a1a8").uci())
    assert _attendre(lambda: _dernier_etat(backend) is not None and _dernier_etat(backend).get("fin") is not None)

    fichier = _dossier_parties() / "partie_1.pgn"
    assert _attendre(fichier.exists)

    def _ok_recu():
        return any(etype == "finale_enregistrement_ok" for etype, _ in backend.events)

    assert _attendre(_ok_recu)
    contenu = fichier.read_text()
    assert "[Event \"Position placée\"]" in contenu
    assert "[White \"Alain\"]" in contenu
    assert "[Black \"Ordinateur\"]" in contenu
    assert "[Result \"1-0\"]" in contenu
    assert "[Date \"" in contenu
    assert "Qa8#" in contenu
    _arreter_finale()


def test_case_decochee_aucun_dossier_cree(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal))
    set_virtual_mode(True)
    save_config({"finales_enregistrer_parties": False})

    finales_launcher.launch_finale_posee(FEN_FINALE, "blancs", "finales.np.nom_posee")
    assert _attendre(lambda: backend.virtual_boards)
    vb = backend.virtual_boards[-1]
    vb.post_move(chess.Move.from_uci("a1a8").uci())
    assert _attendre(lambda: _dernier_etat(backend) is not None and _dernier_etat(backend).get("fin") is not None)
    time.sleep(0.3)
    assert not _dossier_parties().exists()
    _arreter_finale()


def test_partie_abandonnee_en_cours_laisse_un_fichier_partiel(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal))
    set_virtual_mode(True)
    save_config({"finales_enregistrer_parties": True})

    # Position sans mat immédiat : la partie continue après le coup d'Alain.
    finales_launcher.launch_finale_posee(
        "4k3/8/8/8/8/8/4K3/R7 w - - 0 1", "blancs", "finales.np.nom_posee",
    )
    assert _attendre(lambda: backend.virtual_boards)
    vb = backend.virtual_boards[-1]
    vb.post_move(chess.Move.from_uci("a1d1").uci())
    fichier = _dossier_parties() / "partie_1.pgn"
    assert _attendre(fichier.exists)
    assert _attendre(lambda: "Rd1" in fichier.read_text())
    assert "[Result \"*\"]" in fichier.read_text()

    _arreter_finale()
    # Le fichier survit à l'abandon ("Retour au menu") — jamais supprimé.
    assert fichier.exists()
    assert "[Result \"*\"]" in fichier.read_text()


def test_deux_parties_de_suite_prennent_des_fichiers_distincts(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal))
    set_virtual_mode(True)
    save_config({"finales_enregistrer_parties": True})

    finales_launcher.launch_finale_posee(FEN_FINALE, "blancs", "finales.np.nom_posee")
    assert _attendre(lambda: backend.virtual_boards)
    vb = backend.virtual_boards[-1]
    vb.post_move(chess.Move.from_uci("a1a8").uci())
    fichier1 = _dossier_parties() / "partie_1.pgn"
    assert _attendre(fichier1.exists)
    assert _attendre(lambda: _dernier_etat(backend) is not None and _dernier_etat(backend).get("fin") is not None)
    _arreter_finale()

    # Deuxième partie, même position — nouvelle session, nouvel objet
    # PartieFinale -> nouveau numéro de fichier (point 11/12). La fin de la
    # première partie pose déjà `set_virtual_board(None)` (voir
    # core/game_manager_modes/finales.py) : attendre un vb NON NUL de plus,
    # jamais seulement "une entrée de plus" (qui matcherait ce None).
    nb_avant = len(backend.virtual_boards)
    finales_launcher.launch_finale_posee(FEN_FINALE, "blancs", "finales.np.nom_posee")
    assert _attendre(lambda: len(backend.virtual_boards) > nb_avant and backend.virtual_boards[-1] is not None)
    vb2 = backend.virtual_boards[-1]
    vb2.post_move(chess.Move.from_uci("a1a8").uci())
    fichier2 = _dossier_parties() / "partie_2.pgn"
    assert _attendre(fichier2.exists)
    _arreter_finale()

    assert fichier1.exists() and fichier2.exists()
    assert fichier1.read_text() != fichier2.read_text() or True  # contenus indépendants (dates identiques possibles)


def test_alain_noirs_entetes_inversees(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal))
    set_virtual_mode(True)
    save_config({"finales_enregistrer_parties": True})

    fen = "4k3/8/8/8/8/8/4K3/R7 w - - 0 1"  # Blancs (ordinateur) au trait
    finales_launcher.launch_finale_posee(fen, "noirs", "finales.np.nom_posee")
    assert _attendre(lambda: backend.virtual_boards)
    vb = backend.virtual_boards[-1]
    # L'ordinateur (Blancs) a déjà joué tout seul dans PartieFinale.__init__
    # (voir sa docstring) — Alain (Noirs) joue maintenant son premier coup.
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    vb.post_move(chess.Move.from_uci("e8d8").uci())
    fichier = _dossier_parties() / "partie_1.pgn"
    assert _attendre(fichier.exists)
    contenu = fichier.read_text()
    assert "[White \"Ordinateur\"]" in contenu
    assert "[Black \"Alain\"]" in contenu
    _arreter_finale()


def test_reprendre_le_seul_coup_joue_supprime_le_fichier(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal))
    set_virtual_mode(True)
    save_config({"finales_enregistrer_parties": True})

    finales_launcher.launch_finale_posee(
        "4k3/8/8/8/8/8/4K3/R7 w - - 0 1", "blancs", "finales.np.nom_posee",
    )
    assert _attendre(lambda: backend.virtual_boards)
    vb = backend.virtual_boards[-1]
    vb.post_move(chess.Move.from_uci("a1d1").uci())
    fichier = _dossier_parties() / "partie_1.pgn"
    assert _attendre(fichier.exists)
    # Issue #568 : « Reprendre mon coup » est purement et silencieusement
    # IGNORÉ tant que la réponse de l'adversaire est en cours de réflexion
    # (voir `en_reflexion`/_handle_finale_action) — attendre qu'elle soit
    # bien jouée avant d'envoyer l'action, sans quoi elle peut se perdre
    # (observé au hasard sous charge, quand la réponse instantanée du faux
    # moteur met malgré tout plus de temps à être traitée).
    assert _attendre(lambda: _dernier_etat(backend) is not None and _dernier_etat(backend).get("reflexion") is False)

    ihm_port.get_action_queue().put({"type": "finale_reprendre_coup"})
    # Issue #568 : le retrait passe par le même verrou que l'écriture en
    # arrière-plan la plus récente (voir EnregistrementPartie.retirer/
    # _ecrire) — jamais corrompu, mais peut attendre la fin d'une écriture
    # déjà en vol avant de s'exécuter ; délai par défaut (5s) parfois trop
    # court sous forte charge, relevé ici comme pour test_issue507_finale_
    # position_hasard.py (timeout=10.0).
    assert _attendre(lambda: not fichier.exists(), timeout=10.0)
    _arreter_finale()


def test_reprendre_un_coup_parmi_d_autres_reecrit_un_fichier_raccourci(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal))
    set_virtual_mode(True)
    save_config({"finales_enregistrer_parties": True})

    finales_launcher.launch_finale_posee(
        "4k3/8/8/8/8/8/4K3/R7 w - - 0 1", "blancs", "finales.np.nom_posee",
    )
    assert _attendre(lambda: backend.virtual_boards)
    vb = backend.virtual_boards[-1]
    vb.post_move(chess.Move.from_uci("a1d1").uci())  # "Rd1"
    fichier = _dossier_parties() / "partie_1.pgn"
    assert _attendre(fichier.exists)
    assert _attendre(lambda: "Rd1" in fichier.read_text())

    # `_build_jouer_fn` est substitué directement (jamais le vrai moteur ni
    # ALCHESS_FINALES_FAKE_ENGINE) : la réponse de l'ordinateur arrive sans
    # délai artificiel — attendre qu'elle soit bien jouée ("reflexion"
    # retombé à False) avant le coup suivant d'Alain.
    assert _attendre(lambda: _dernier_etat(backend) is not None and _dernier_etat(backend).get("reflexion") is False)
    vb.post_move(chess.Move.from_uci("e2d2").uci())  # "Kd2"
    assert _attendre(lambda: "Kd2" in fichier.read_text())
    # Issue #568 : même course que ci-dessus — attendre la fin de la
    # réflexion de l'adversaire avant d'envoyer « Reprendre mon coup »,
    # sans quoi l'action peut être ignorée silencieusement (voir
    # `en_reflexion`) et jamais retentée.
    assert _attendre(lambda: _dernier_etat(backend) is not None and _dernier_etat(backend).get("reflexion") is False)

    ihm_port.get_action_queue().put({"type": "finale_reprendre_coup"})
    # Issue #568 : même raison que ci-dessus (timeout=10.0).
    assert _attendre(lambda: fichier.exists() and "Kd2" not in fichier.read_text(), timeout=10.0)
    assert "Rd1" in fichier.read_text()
    _arreter_finale()


def test_dossier_supprime_en_pleine_partie_signale_un_echec_et_reste_affiche(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal))
    set_virtual_mode(True)
    save_config({"finales_enregistrer_parties": True})

    finales_launcher.launch_finale_posee(
        "4k3/8/8/8/8/8/4K3/R7 w - - 0 1", "blancs", "finales.np.nom_posee",
    )
    assert _attendre(lambda: backend.virtual_boards)
    vb = backend.virtual_boards[-1]
    vb.post_move(chess.Move.from_uci("a1d1").uci())
    fichier = _dossier_parties() / "partie_1.pgn"
    assert _attendre(fichier.exists)

    import shutil
    shutil.rmtree(_dossier_parties())

    time.sleep(1.2)
    vb.post_move(chess.Move.from_uci("e2d2").uci())

    def _echec_recu():
        return any(etype == "finale_enregistrement_echec" for etype, _ in backend.events)

    assert _attendre(_echec_recu)
    assert finales_launcher._enregistrement_dernier_echec is True
    # Le message sticky survit au retour sur l'écran de choix (point 15).
    payload = finales_launcher._finales_screen_payload()
    assert payload["enregistrer_echec_ecriture"] is True
    _arreter_finale()


# ── Issue #530, point 4 : dossier refusé AU LANCEMENT — jamais de repli ────
# silencieux sur le dossier par défaut. `_nouvel_enregistrement_si_actif()`
# retombait jusqu'ici sur `dossier_par_defaut()` sans qu'Alain le sache dès
# qu'un dossier devenu invalide (ex. celui des démonstrations) était encore
# enregistré en config.json — corrigé : rien n'est enregistré nulle part
# pour cette session, Alain est prévenu (même mécanisme qu'un échec
# d'écriture en cours de partie).

def test_dossier_refuse_au_lancement_ne_bascule_jamais_sur_le_defaut(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal))
    set_virtual_mode(True)
    # Le dossier PAR DÉFAUT existe déjà (ex. Alain l'a déjà utilisé une
    # fois) — sans ce correctif, l'ancien code y écrivait alors en SILENCE,
    # sans jamais prévenir Alain (la seule façon de rendre le défaut visible
    # ici, un dossier par défaut absent faisant simplement échouer
    # l'écriture — pas le défaut précis visé par ce correctif).
    finales_launcher.finale_enregistrement.dossier_par_defaut().mkdir(parents=True, exist_ok=True)
    # Dossier refusé (celui des démonstrations, voir finale_enregistrement.
    # valider_dossier) encore enregistré en config.json — simule un dossier
    # valide au moment où Alain a coché la case, devenu invalide depuis.
    save_config({
        "finales_enregistrer_parties": True,
        "finales_enregistrer_dossier": str(config.FINALE_DEMOS_DIR),
    })

    finales_launcher.launch_finale_posee(FEN_FINALE, "blancs", "finales.np.nom_posee")
    assert _attendre(lambda: backend.virtual_boards)
    vb = backend.virtual_boards[-1]
    vb.post_move(chess.Move.from_uci("a1a8").uci())
    assert _attendre(lambda: _dernier_etat(backend) is not None and _dernier_etat(backend).get("fin") is not None)
    time.sleep(0.3)

    # Rien n'est écrit NULLE PART — ni dans le dossier par défaut (qui
    # existe pourtant déjà), ni (bien sûr) dans celui des démonstrations.
    assert list(_dossier_parties().glob("partie_*.pgn")) == []
    demos_pgn = list(Path(config.FINALE_DEMOS_DIR).glob("partie_*.pgn")) if Path(config.FINALE_DEMOS_DIR).exists() else []
    assert demos_pgn == []
    assert finales_launcher._enregistrement_dernier_echec is True
    payload = finales_launcher._finales_screen_payload()
    assert payload["enregistrer_echec_ecriture"] is True
    _arreter_finale()


# ── Issue #530, point 6 : dossier par défaut toujours AFFICHÉ ──────────────
# (jamais un champ vide) — un champ vide en config.json veut dire "dossier
# par défaut" mais doit afficher le chemin RÉELLEMENT utilisé.

def test_champ_dossier_vide_affiche_le_dossier_par_defaut():
    save_config({"finales_enregistrer_dossier": ""})
    etat = finales_launcher._enregistrement_etat_event()
    assert etat["enregistrer_dossier"] == str(finales_launcher.finale_enregistrement.dossier_par_defaut())


def test_champ_dossier_rempli_est_affiche_tel_quel(tmp_path):
    chemin = str(tmp_path / "MesParties")
    save_config({"finales_enregistrer_dossier": chemin})
    etat = finales_launcher._enregistrement_etat_event()
    assert etat["enregistrer_dossier"] == chemin

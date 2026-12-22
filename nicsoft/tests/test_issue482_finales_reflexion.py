"""
nicsoft/tests/test_issue482_finales_reflexion.py — AlChess (issue #482)

Correctifs après #481 (voir docs/contexte/finales.md) :
- A. Coup d'Alain affiché AVANT la réponse de l'ordinateur (jamais les deux
  ensemble) ; aucun autre coup ne peut partir de l'échiquier Finales pendant
  cette réflexion (ignoré en silence, jamais rejoué ni signalé illégal) ;
  "Reprendre mon coup"/"Accepter la nulle" inactifs pendant ce temps,
  ignorés si la demande arrive quand même ; "Retour au menu" reste possible
  à tout moment ; fin de partie directe (sans indication de réflexion) si
  le coup d'Alain termine la partie.
- C (numérotation) : camp_depart/fullmove_depart de PartieFinale.etat().

Même procédé que test_issue481_finales_wiring.py (_FakeBackend, aucun vrai
Stockfish) — faux moteur VOLONTAIREMENT bloqué (threading.Event) pour tester
la fenêtre de réflexion de façon déterministe, sans dépendre d'un délai fixe.
"""

import queue as _queue
import threading
import time

import chess
import pytest

import nicsoft.core.game_manager_modes.finales as finales_launcher
import nicsoft.core.ihm_port as ihm_port
from nicsoft import config
from nicsoft.core.game_manager_modes.state import set_virtual_mode
from nicsoft.modes.finales import finale_partie as fp
from nicsoft.modes.finales import finales as finales_lib
from nicsoft.niclink.virtual_board import VirtualBoard


class _FakeBackend(ihm_port._NullBackend):
    """Même procédé que test_issue481_finales_wiring.py::_FakeBackend."""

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


def _tous_les_etats(backend):
    return [data for event_type, data in backend.events if event_type == "finale_etat"]


def _premier_coup_legal(board):
    moves = list(board.legal_moves)
    return moves[0] if moves else None


def _bloque_jusqua(release: threading.Event, appels: list):
    """jouer_fn VOLONTAIREMENT bloqué : attend `release` avant de répondre —
    donne une fenêtre déterministe (jamais un délai fixe, voir
    docs/contexte/architecture.md) pour observer l'état "réflexion"."""
    def jouer_fn(board):
        appels.append(board.fen())
        release.wait(timeout=5.0)
        moves = list(board.legal_moves)
        return moves[0] if moves else None
    return jouer_fn


def _fake_build_jouer_fn(jouer_fn):
    class _FakeEngine:
        def quit(self):
            pass

    def _build(engine_holder):
        engine_holder.append(_FakeEngine())
        return jouer_fn

    return _build


@pytest.fixture(autouse=True)
def _finales_state_isolee(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FINALES_PATH", tmp_path / "finales.json")
    old_backend = ihm_port._backend
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    set_virtual_mode(False)
    finales_launcher._finale_thread = None
    yield backend
    # Un fil de partie encore actif à la fin du test continuerait à lire
    # ihm_port.get_action_queue() — donc celle du PROCHAIN test, qui
    # réassigne ihm_port._backend juste après ce teardown — et volerait ses
    # actions (pollution croisée entre tests constatée lors de l'écriture
    # des tests #484).
    thread = finales_launcher._finale_thread
    if thread is not None and thread.is_alive():
        backend.action_queue.put({"type": "back_menu"})
        thread.join(timeout=3.0)
    set_virtual_mode(False)
    finales_launcher._finale_thread = None
    ihm_port.register_backend(old_backend)


# ── A. Coup d'Alain affiché avant la réponse, blocage pendant la réflexion ──

def test_coup_alain_affiche_avant_reponse_moteur_bloque(_finales_state_isolee, monkeypatch):
    """Le faux moteur reste bloqué tant que le test ne le libère pas : le
    coup d'Alain doit déjà être affiché (reflexion=True) AVANT toute
    réponse — jamais les deux coups envoyés ensemble comme avant #482."""
    backend = _finales_state_isolee
    release = threading.Event()
    appels = []
    monkeypatch.setattr(
        finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_bloque_jusqua(release, appels)),
    )
    entry = finales_lib.add_finale(
        fen="8/4k3/8/3K4/4P3/8/8/8 w - - 0 1", camp_alain="blancs",
        nom="Finale test", description="d",
    )
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"], "camps_inverses": False})
    assert _attendre(lambda: backend.virtual_boards)
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    vb = backend.virtual_boards[-1]
    etat_initial = _dernier_etat(backend)
    nb_avant = len(etat_initial["coups"])
    coup = list(chess.Board(etat_initial["fen"]).legal_moves)[0]
    vb.post_move(coup.uci())

    # Le coup d'Alain doit apparaître, seul, AVANT que le moteur ne réponde
    # (toujours bloqué ici — jamais appelé avant que le coup d'Alain ne soit
    # déjà affiché, voir assert len(appels) ci-dessous).
    assert _attendre(lambda: len(_dernier_etat(backend)["coups"]) == nb_avant + 1)
    etat_apres_alain = _dernier_etat(backend)
    assert etat_apres_alain["reflexion"] is True
    assert etat_apres_alain["fin"] is None
    assert _attendre(lambda: len(appels) == 1)  # le moteur a bien été appelé, mais reste bloqué

    release.set()
    assert _attendre(lambda: len(_dernier_etat(backend)["coups"]) == nb_avant + 2)
    etat_final = _dernier_etat(backend)
    assert etat_final["reflexion"] is False


def test_second_coup_pendant_reflexion_ignore_jamais_rejoue_ni_signale(_finales_state_isolee, monkeypatch):
    """Un second coup envoyé pendant la réflexion (même après libération du
    moteur bloqué, puisque discard_pending_moves() ne vide la file qu'à ce
    moment-là) ne doit JAMAIS être joué ni signalé illégal — c'est le
    défaut original rapporté (#482) : le second envoi de "e5d5" devenait
    illégal après la réponse de l'ordinateur."""
    backend = _finales_state_isolee
    release = threading.Event()
    appels = []
    monkeypatch.setattr(
        finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_bloque_jusqua(release, appels)),
    )
    entry = finales_lib.add_finale(
        fen="8/4k3/8/3K4/4P3/8/8/8 w - - 0 1", camp_alain="blancs",
        nom="Finale test", description="d",
    )
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"], "camps_inverses": False})
    assert _attendre(lambda: backend.virtual_boards)
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    vb = backend.virtual_boards[-1]
    etat_initial = _dernier_etat(backend)
    nb_avant = len(etat_initial["coups"])
    coup = list(chess.Board(etat_initial["fen"]).legal_moves)[0]
    vb.post_move(coup.uci())
    assert _attendre(lambda: len(_dernier_etat(backend)["coups"]) == nb_avant + 1)

    # Second envoi — même coup, pendant la réflexion (moteur toujours
    # bloqué) : ne doit produire NI un nouveau "finale_etat" (coup rejoué),
    # NI un "virtual_move_illegal" (signalé illégal après coup).
    n_events_avant = len(backend.events)
    vb.post_move(coup.uci())
    time.sleep(0.2)
    assert len(backend.events) == n_events_avant, (
        "un coup reçu pendant la réflexion n'aurait dû produire aucun évènement"
    )

    release.set()
    assert _attendre(lambda: len(_dernier_etat(backend)["coups"]) == nb_avant + 2)
    # Aucune fuite différée du second coup ignoré ci-dessus.
    time.sleep(0.2)
    assert len(_dernier_etat(backend)["coups"]) == nb_avant + 2
    assert not any(etype == "virtual_move_illegal" for etype, _ in backend.events)


def test_reprendre_coup_pendant_reflexion_ignore(_finales_state_isolee, monkeypatch):
    """"Reprendre mon coup" arrivant pendant la réflexion doit rester sans
    effet (le serveur l'ignore), même si le bouton a été contourné côté
    navigateur — jamais de board.pop() concurrent au coup du moteur en
    cours."""
    backend = _finales_state_isolee
    release = threading.Event()
    appels = []
    monkeypatch.setattr(
        finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_bloque_jusqua(release, appels)),
    )
    entry = finales_lib.add_finale(
        fen="8/4k3/8/3K4/4P3/8/8/8 w - - 0 1", camp_alain="blancs",
        nom="Finale test", description="d",
    )
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"], "camps_inverses": False})
    assert _attendre(lambda: backend.virtual_boards)
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    vb = backend.virtual_boards[-1]
    etat_initial = _dernier_etat(backend)
    nb_avant = len(etat_initial["coups"])
    coup = list(chess.Board(etat_initial["fen"]).legal_moves)[0]
    vb.post_move(coup.uci())
    assert _attendre(lambda: len(_dernier_etat(backend)["coups"]) == nb_avant + 1)

    ihm_port.get_action_queue().put({"type": "finale_reprendre_coup"})
    time.sleep(0.3)
    assert len(_dernier_etat(backend)["coups"]) == nb_avant + 1, (
        "\"Reprendre mon coup\" pendant la réflexion n'aurait dû avoir aucun effet"
    )

    release.set()
    assert _attendre(lambda: len(_dernier_etat(backend)["coups"]) == nb_avant + 2)

    # Une fois le trait revenu à Alain, "Reprendre mon coup" fonctionne de
    # nouveau normalement.
    ihm_port.get_action_queue().put({"type": "finale_reprendre_coup"})
    assert _attendre(lambda: len(_dernier_etat(backend)["coups"]) == nb_avant)


def test_back_menu_pendant_reflexion_fonctionne(_finales_state_isolee, monkeypatch):
    """"Retour au menu" reste possible à tout moment, y compris pendant la
    réflexion (le moteur reste bloqué ici : le fil ne peut nettoyer qu'une
    fois `release` posé, mais la demande est bien prise en compte dès que
    possible, sans jamais être ignorée)."""
    backend = _finales_state_isolee
    release = threading.Event()
    appels = []
    monkeypatch.setattr(
        finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_bloque_jusqua(release, appels)),
    )
    entry = finales_lib.add_finale(
        fen="8/4k3/8/3K4/4P3/8/8/8 w - - 0 1", camp_alain="blancs",
        nom="Finale test", description="d",
    )
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"], "camps_inverses": False})
    assert _attendre(lambda: backend.virtual_boards)
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    vb = backend.virtual_boards[-1]
    etat_initial = _dernier_etat(backend)
    coup = list(chess.Board(etat_initial["fen"]).legal_moves)[0]
    vb.post_move(coup.uci())
    assert _attendre(lambda: _dernier_etat(backend)["reflexion"] is True)

    # Même geste que server.py::on_action pour "back_menu" : l'état "menu"
    # est affiché immédiatement (synchrone), AVANT même que ce fil n'ait pu
    # constater la demande — seul le réveil du fil passe par action_queue.
    backend.set_app_state("menu")
    ihm_port.get_action_queue().put({"type": "back_menu"})
    assert backend._app_state == "menu"  # jamais ignoré, affiché sans attendre le fil
    release.set()  # débloque le moteur pour que le fil puisse se terminer proprement

    # Le fil ne doit PAS réafficher "menu" une seconde fois une fois libéré
    # (génération déjà changée par back_menu — voir _handle_finale_action) :
    # sans quoi une relance immédiate d'un autre mode pourrait être écrasée
    # par cette seconde émission tardive (#482).
    assert _attendre(
        lambda: finales_launcher._finale_thread is not None and not finales_launcher._finale_thread.is_alive()
    )
    assert backend._app_state == "menu"
    assert backend.app_states.count(("menu", {})) == 1


def test_finale_autre_finale_pendant_reflexion_puis_relance_immediate(_finales_state_isolee, monkeypatch):
    """Issue #484 : "Choisir une autre finale" reste possible pendant la
    réflexion (comme "back_menu", #482) — mais contrairement à lui,
    n'affiche PAS l'écran de choix tout de suite : seulement une fois la
    partie proprement arrêtée (fils et moteur fermés). Lancer aussitôt une
    autre finale doit ensuite fonctionner, sans que la session qui vient de
    se fermer en retard ne change l'écran (même garde de génération que
    #482)."""
    backend = _finales_state_isolee
    release = threading.Event()
    appels = []
    monkeypatch.setattr(
        finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_bloque_jusqua(release, appels)),
    )
    entry = finales_lib.add_finale(
        fen="8/4k3/8/3K4/4P3/8/8/8 w - - 0 1", camp_alain="blancs",
        nom="Finale test", description="d",
    )
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"], "camps_inverses": False})
    assert _attendre(lambda: backend.virtual_boards)
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    vb = backend.virtual_boards[-1]
    etat_initial = _dernier_etat(backend)
    coup = list(chess.Board(etat_initial["fen"]).legal_moves)[0]
    vb.post_move(coup.uci())
    assert _attendre(lambda: _dernier_etat(backend)["reflexion"] is True)

    ihm_port.get_action_queue().put({"type": "finale_autre_finale"})
    time.sleep(0.2)
    assert backend._app_state == "finale_playing"  # pas encore affiché, moteur toujours bloqué

    release.set()  # débloque le moteur pour que le fil puisse se terminer proprement
    assert _attendre(lambda: backend._app_state == "finales")

    entry2 = finales_lib.add_finale(
        fen="7k/8/6K1/8/8/8/8/1Q6 w - - 0 1", camp_alain="blancs",
        nom="Finale 2", description="d",
    )
    monkeypatch.setattr(
        finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal),
    )
    finales_launcher.launch_finale({"id": entry2["id"], "camps_inverses": False})
    assert _attendre(lambda: backend._app_state == "finale_playing")
    # Pas de réémission tardive de "finales" par la session précédente,
    # déjà terminée, par-dessus cette nouvelle partie.
    time.sleep(0.3)
    assert backend._app_state == "finale_playing"

    # Fil de la 2e partie terminé proprement avant la fin du test — sinon
    # son watcher reste vivant et vole les actions du PROCHAIN test (sa
    # file lue est celle, réassignée, du prochain `ihm_port._backend`).
    ihm_port.get_action_queue().put({"type": "back_menu"})
    assert _attendre(
        lambda: finales_launcher._finale_thread is not None and not finales_launcher._finale_thread.is_alive()
    )


def test_fin_directe_sans_reflexion_si_coup_d_alain_mate(_finales_state_isolee, monkeypatch):
    """Si le coup d'Alain termine la partie, la fin s'affiche directement :
    un seul évènement "finale_etat" (fin != None, reflexion=False), et le
    moteur n'est JAMAIS appelé."""
    backend = _finales_state_isolee
    appels = []

    def _moteur_espion(board):
        """Enregistre chaque appel — on vérifie ensuite qu'il n'y en a eu
        AUCUN, la partie étant déjà terminée par le coup d'Alain."""
        appels.append(board.fen())
        return _premier_coup_legal(board)

    monkeypatch.setattr(
        finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_moteur_espion),
    )
    entry = finales_lib.add_finale(
        fen="7k/8/6K1/8/8/8/8/1Q6 w - - 0 1", camp_alain="blancs",
        nom="Mat en un", description="d",
    )
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"], "camps_inverses": False})
    assert _attendre(lambda: backend.virtual_boards)
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    vb = backend.virtual_boards[-1]
    vb.post_move("b1b8")  # Qb8# — voir test_issue466_finale_partie.py::test_echec_et_mat

    def _mat_affiche():
        etat = _dernier_etat(backend)
        return etat is not None and etat.get("fin") is not None
    assert _attendre(_mat_affiche)

    etat_final = _dernier_etat(backend)
    assert etat_final["fin"]["raison"] == fp.RAISON_ECHEC_ET_MAT
    assert etat_final["reflexion"] is False
    # Un seul évènement finale_etat pour ce coup (jamais un "reflexion=True"
    # intermédiaire) et le moteur jamais appelé (partie déjà terminée).
    etats = _tous_les_etats(backend)
    assert len(etats) == 2  # état initial + ce coup
    assert appels == []


# ── C. Numérotation : camp/numéro de départ (PartieFinale.etat()) ──────────

def test_etat_camp_depart_blancs_si_les_blancs_ouvrent():
    partie = fp.PartieFinale(
        "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1", "blancs", False, lambda b: None,
    )
    etat = partie.etat()
    assert etat["camp_depart"] == "blancs"
    assert etat["fullmove_depart"] == 1


def test_etat_camp_depart_noirs_si_les_noirs_ouvrent():
    """L'adversaire (Noirs) a le trait dans la FEN de départ : il joue avant
    qu'Alain ne voie la position — camp_depart doit rester "noirs" (le
    camp qui a joué le PREMIER demi-coup), pas le trait courant après coup."""
    partie = fp.PartieFinale(
        "8/4k3/8/4K3/4P3/8/8/8 b - - 0 1", "blancs", False, _premier_coup_legal,
    )
    assert len(partie.coups_san) == 1  # l'adversaire a déjà ouvert
    etat = partie.etat()
    assert etat["camp_depart"] == "noirs"
    assert etat["fullmove_depart"] == 1


def test_etat_fullmove_depart_reprend_le_numero_de_la_fen():
    """fullmove_depart vient de la FEN fournie, pas toujours 1."""
    partie = fp.PartieFinale(
        "7k/8/6K1/8/8/8/8/1Q6 w - - 0 12", "blancs", False, lambda b: None,
    )
    assert partie.etat()["fullmove_depart"] == 12


# ── VirtualBoard.discard_pending_moves() ────────────────────────────────────

def test_virtual_board_discard_pending_moves_vide_la_file_sans_effet():
    vb = VirtualBoard()
    vb.post_move("e2e4")
    vb.post_move("d2d4")
    vb.discard_pending_moves()
    assert vb._move_queue.empty()


def test_virtual_board_discard_pending_moves_file_deja_vide_ne_bloque_pas():
    vb = VirtualBoard()
    vb.discard_pending_moves()  # ne doit jamais bloquer ni lever d'exception
    assert vb._move_queue.empty()


# ── B. Message de coup illégal — garde contre une régression "showToast" ───

def test_virtual_move_illegal_n_appelle_plus_jamais_showToast():
    """Garde-fou de régression : "showToast" n'a jamais existé dans le code
    (seule la fonction réelle "afficherToast" existe) — ce gestionnaire,
    commun à TOUS les modes virtuels, doit rester sur "afficherToast" avec
    la clé i18n dédiée, jamais un texte français en dur."""
    from nicsoft.tests.js_source import app_scripts_text
    texte = app_scripts_text()
    assert "showToast(" not in texte
    assert 'afficherToast(t("toast.coup_illegal"' in texte

"""
nicsoft/tests/test_issue507_finale_part_a.py — AlChess (issue #507, étape
5b 1/2, partie A : correctifs de l'écran « Nouvelle position »)

Un test par point corrigé qui ÉCHOUERAIT sans le correctif correspondant :

- Point 1 : « Camps inversés » n'a jamais d'effet pour une position posée/
  importée, quelle que soit la façon de relancer la partie libre (« Jouer
  cette position », « Recommencer l'étape ») — même harnais que
  test_issue496_finales_etapes.py (_FakeBackend, `_build_jouer_fn`
  substitué, jamais de vrai moteur).
- Points 2/6 : verdict informatif et titre de la partie mémorisés et
  renvoyés à la reconnexion — tests DIRECTS sur nicsoft/web/server.py, même
  harnais que test_app_state.py (patch.object(server.socketio, "emit"),
  jamais de vrai socket.io).
- Point 3 : un moteur Stockfish indisponible ne bloque plus le verdict
  informatif — test direct sur nicsoft/core/game_manager_modes/finale_np.py,
  même harnais que test_issue505_finale_np.py.
- Point 7 : une partie importée dont la position de départ est personnalisée
  (étiquettes SetUp/FEN, différente de la position initiale normale) ouvre
  au DÉBUT, jamais à la fin.

Points 4 (fermeture du panneau d'import après avoir placé les pièces) et 5
(formulaire d'enregistrement vidé après un succès) sont purement côté
client (nicsoft/web/static/app_finale_np.js) : aucun test Python possible
sans navigateur — vérifiés par relecture de code et `node --check`
seulement (voir le rapport de clôture)."""

import queue as _queue
import time
from unittest.mock import patch

import chess
import pytest

import nicsoft.core.game_manager_modes.finale_np as np_mod
import nicsoft.core.game_manager_modes.finales as finales_launcher
import nicsoft.core.ihm_port as ihm_port
import nicsoft.web.server as server
from nicsoft import config
from nicsoft.core.config_manager import load_config, save_config
from nicsoft.core.game_manager_modes.state import set_virtual_mode
from nicsoft.modes.finales import finale_verdict_estime


# ── Harnais commun (point 1) — même procédé que test_issue496_finales_etapes.py ──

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


def _dernier_etat(backend):
    for event_type, data in reversed(backend.events):
        if event_type == "finale_etat":
            return data
    return None


def _tous_les_etats(backend):
    return [data for event_type, data in backend.events if event_type == "finale_etat"]


def _dernier_app_state(backend):
    return backend.app_states[-1] if backend.app_states else None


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


# Roi+Dame (Alain, Blancs) contre roi isolé — aucune recette associée dans
# le dossier de démonstrations isolé/vide ci-dessus : démarre toujours
# directement en partie libre.
FEN_FINALE = "6k1/8/6K1/8/8/8/8/Q7 w - - 0 1"


# ── Point 1 ──────────────────────────────────────────────────────────────

def test_point1_camps_inverses_jamais_pour_position_posee(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal))
    set_virtual_mode(True)
    save_config({"finales_camps_inverses": True})

    finales_launcher.launch_finale_posee(FEN_FINALE, "blancs", "finales.np.nom_posee")
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    etat = _dernier_etat(backend)
    assert etat["etape"] == "partie_libre"
    assert etat["camps_inverses"] is False  # jamais le réglage mémorisé (True) ici

    payload_lancement = _dernier_app_state(backend)[1]
    assert payload_lancement["camps_inverses_dispo"] is False  # case grisée côté écran

    # « Recommencer l'étape » : camps_inverses reste False, réglage
    # mémorisé NI lu NI modifié (sans le correctif, _lancer_etape relisait
    # inconditionnellement config.json et serait passé à True ici).
    ihm_port.get_action_queue().put({"type": "finale_etape_recommencer"})
    assert _attendre(lambda: len(_tous_les_etats(backend)) >= 2)
    etat2 = _dernier_etat(backend)
    assert etat2["camps_inverses"] is False
    assert load_config()["finales_camps_inverses"] is True

    # Un client en décalage envoie quand même "finale_camps_inverses" :
    # sans effet (défense serveur, `and "id" in entree` dans
    # _handle_finale_action).
    nb_avant = len(_tous_les_etats(backend))
    ihm_port.get_action_queue().put({"type": "finale_camps_inverses", "value": True})
    time.sleep(0.3)
    assert len(_tous_les_etats(backend)) == nb_avant  # aucun nouvel état envoyé
    assert _dernier_etat(backend)["camps_inverses"] is False
    _arreter_finale()


# ── Points 2/6 — tests directs sur nicsoft/web/server.py ────────────────

@pytest.fixture(autouse=True)
def _server_state_isolee():
    server._app_state = "menu"
    server._game_state = {}
    yield
    server._app_state = "menu"
    server._game_state = {}


def _on_connect_sans_effets_de_bord(mock_emit=None):
    """Appelle server.on_connect() en évitant toute vérification réelle de
    moteur/disque (jamais demandée par ce test — seules les mémorisations
    finale_np_verdict/finale_init_payload sont visées ici)."""
    with patch.object(server, "_get_game_folders", return_value=[]), \
         patch.object(server, "_get_stockfish_available", return_value=False), \
         patch.object(server, "_get_maia_available", return_value=False), \
         patch.object(server, "_get_rodent_available", return_value=False):
        server.on_connect()


def test_point2_verdict_memorise_et_renvoye_a_la_reconnexion():
    server._app_state = "finale_np"
    verdict_payload = {"verdict": {"type": finale_verdict_estime.TYPE_ESTIME, "resultat": "equilibre"}}
    with patch.object(server.socketio, "emit"):
        server.send_event("finale_np_verdict", verdict_payload)
    assert server._game_state["finale_np_verdict"] == verdict_payload

    with patch.object(server.socketio, "emit") as mock_emit, \
         patch("nicsoft.core.game_manager_modes.finale_np.etat_ecran", return_value={}):
        _on_connect_sans_effets_de_bord()
        appels = [c for c in mock_emit.call_args_list if c.args[0] == "finale_np_verdict"]
    # Sans le correctif (point 2), on_connect ne renvoyait jamais cet
    # évènement : l'écran restait bloqué sur "Calcul du verdict…" après un
    # rechargement de page.
    assert appels and appels[-1].args[1] == verdict_payload


def test_point2_verdict_efface_en_quittant_finale_np():
    server._app_state = "finale_np"
    with patch.object(server.socketio, "emit"):
        server.send_event("finale_np_verdict", {"verdict": None})
    assert "finale_np_verdict" in server._game_state

    with patch.object(server.socketio, "emit"):
        server.set_app_state("menu")
    assert "finale_np_verdict" not in server._game_state  # jamais resservi hors "finale_np"


def test_point6_titre_memorise_et_renvoye_a_la_reconnexion():
    payload_lancement = {
        "nom": "", "nom_key": "finales.np.nom_posee", "categorie": "finale",
        "hachures_pref": True, "indice_pref": False, "coup_du_pref": True,
        "adversaire_varie_pref": True, "camps_inverses_dispo": False,
        "hasard_dispo": False, "hasard_raison": "posee",
    }
    with patch.object(server.socketio, "emit"):
        server.set_app_state("finale_playing", payload_lancement)
    with patch.object(server.socketio, "emit"):
        server.send_event("finale_etat", {"fen": "x"})

    with patch.object(server.socketio, "emit") as mock_emit:
        _on_connect_sans_effets_de_bord()
        appels_app_state = [c for c in mock_emit.call_args_list if c.args[0] == "app_state"]

    # Sans le correctif (point 6), ce payload n'était jamais mémorisé :
    # "nom_key"/"hasard_raison" (donc le titre affiché) disparaissaient
    # après un rechargement de page en pleine partie de finale.
    payload_recu = appels_app_state[-1].args[1]
    assert payload_recu["nom_key"] == "finales.np.nom_posee"
    assert payload_recu["hasard_raison"] == "posee"
    assert payload_recu["hachures_pref"] is True  # réglages toujours relus FRAIS (inchangé)


def test_point6_payload_efface_en_quittant_finale_playing():
    with patch.object(server.socketio, "emit"):
        server.set_app_state("finale_playing", {"nom_key": "x"})
    assert "finale_init_payload" in server._game_state
    with patch.object(server.socketio, "emit"):
        server.set_app_state("menu")
    assert "finale_init_payload" not in server._game_state


# ── Point 3 — test direct sur finale_np.py ───────────────────────────────

class _FakeBackendNp(ihm_port._NullBackend):
    def __init__(self):
        super().__init__()
        self.events = []

    def send_event(self, event_type, data):
        self.events.append((event_type, data))

    def set_app_state(self, state, data=None):
        self._app_state = state


def _evenements_np(backend, event_type):
    return [data for et, data in backend.events if et == event_type]


@pytest.fixture
def _np_state_isolee(monkeypatch):
    # Même garde que test_issue505_finale_np.py::_np_state_isolee : TOUTE
    # action de cet écran relance un verdict en arrière-plan
    # (_apres_changement_position -> _NpVerdictCoordinator.notifier), y
    # compris finale_np_choisir_partie (point 7, testé ci-dessous) — sans
    # cette garde, un fil non maîtrisé par le test appellerait le vrai
    # Stockfish/la vraie table Lichess en ligne (interdit en test).
    monkeypatch.setenv("ALCHESS_FINALES_FAKE_ENGINE", "1")
    monkeypatch.setattr(
        finale_verdict_estime.finale_tablebase, "verdict_pour_alain", lambda fen, camp: None,
    )
    old_backend = ihm_port._backend
    backend = _FakeBackendNp()
    ihm_port.register_backend(backend)
    np_mod._np.clear()
    np_mod._np.update(np_mod._etat_initial())
    yield backend
    np_mod._np.clear()
    np_mod._np.update(np_mod._etat_initial())
    ihm_port.register_backend(old_backend)


def test_point3_moteur_indisponible_verdict_inconnu_quand_meme(_np_state_isolee, monkeypatch):
    backend = _np_state_isolee
    monkeypatch.setattr(
        finale_verdict_estime.finale_tablebase, "verdict_pour_alain", lambda fen, camp: None,
    )

    def _construction_echoue():
        raise RuntimeError("Stockfish introuvable")

    monkeypatch.setattr(np_mod, "_build_evaluer_fn", _construction_echoue)

    # Sans le correctif (point 3), cette exception plante le fil
    # d'arrière-plan AVANT tout envoi : aucun "finale_np_verdict" ne
    # part jamais, l'écran reste bloqué sur "Calcul du verdict…".
    np_mod.finale_np_poser_fen({"fen": chess.STARTING_FEN})
    assert _attendre(lambda: _evenements_np(backend, "finale_np_verdict"))
    verdict = _evenements_np(backend, "finale_np_verdict")[-1]["verdict"]
    assert verdict["type"] == finale_verdict_estime.TYPE_INCONNU


def test_point3_moteur_indisponible_mais_tables_suffisent(_np_state_isolee, monkeypatch):
    backend = _np_state_isolee
    monkeypatch.setattr(np_mod, "_build_evaluer_fn", lambda: (_ for _ in ()).throw(RuntimeError("x")))
    monkeypatch.setattr(
        finale_verdict_estime.finale_tablebase, "verdict_pour_alain",
        lambda fen, camp: {"resultat": "gagnant", "source": "syzygy"},
    )

    np_mod.finale_np_poser_fen({"fen": chess.STARTING_FEN})
    assert _attendre(lambda: _evenements_np(backend, "finale_np_verdict"))
    verdict = _evenements_np(backend, "finale_np_verdict")[-1]["verdict"]
    assert verdict["type"] == finale_verdict_estime.TYPE_SUR
    assert verdict["resultat"] == "gagnant"


# ── Point 7 — test direct sur finale_np.py ───────────────────────────────

PGN_DEPART_PERSONNALISE = (
    '[Event "Partie depart custom"]\n[SetUp "1"]\n'
    '[FEN "8/8/8/4k3/8/8/4K3/4R3 w - - 0 1"]\n\n'
    '1. Kd3 Kd5 *\n'
)


def test_point7_depart_personnalise_ouvre_au_debut(_np_state_isolee):
    backend = _np_state_isolee
    np_mod.finale_np_import_texte({"texte": PGN_DEPART_PERSONNALISE})
    np_mod.finale_np_choisir_partie({"index": 0})
    etat = np_mod.etat_ecran()
    assert etat["nb_ply"] == 2
    # Sans le correctif (point 7), ply valait toujours nb_ply (la FIN) —
    # ici la position de départ (SetUp/FEN) est différente de la position
    # initiale normale : c'est elle qui doit s'afficher d'abord.
    assert etat["ply"] == 0
    assert chess.Board(etat["fen"]) == chess.Board("8/8/8/4k3/8/8/4K3/4R3 w - - 0 1")

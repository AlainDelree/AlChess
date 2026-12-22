"""
nicsoft/tests/test_issue481_finales_wiring.py — AlChess (issue #481, étape 2b)

Câblage serveur du mode Finales (nicsoft/core/game_manager_modes/finales.py) :
lanceur, actions, évènements, règle des 50 coups (acceptation/refus) et
réglage « Hachures » (config.json). Aucun vrai Stockfish : `_build_jouer_fn`
est substitué (même procédé que `_make_labo_session` dans
test_issue402_labo_connecting_apres_virtuel.py). Aucune donnée personnelle
touchée : `config.FINALES_PATH` redirigé vers tmp_path (même fixture que
test_issue464_finale_finales.py) ; `config.json` déjà isolé globalement par
nicsoft/tests/conftest.py.
"""

import queue as _queue
import time

import chess
import pytest

import nicsoft.core.game_manager_modes.finales as finales_launcher
import nicsoft.core.ihm_port as ihm_port
from nicsoft import config
from nicsoft.core.config_manager import save_config
from nicsoft.core.game_manager_modes.state import set_virtual_mode
from nicsoft.modes.finales import finales as finales_lib


class _FakeBackend(ihm_port._NullBackend):
    """Même procédé que test_issue402_labo_connecting_apres_virtuel.py ::
    _FakeBackend — _NullBackend répond toujours None à get_action() sans
    consulter action_queue, insuffisant ici où le test pilote la session
    via de vraies actions (finale_reprendre_coup, finale_accepter_nulle,
    back_menu)."""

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


def _arreter_finale():
    """Termine proprement le fil de partie encore actif (back_menu) avant
    la fin du test — un fil laissé vivant continuerait à lire
    `ihm_port.get_action_queue()` (donc celle du PROCHAIN test, qui
    réassigne `ihm_port._backend`) et volerait ses actions (pollution
    croisée entre tests constatée lors de l'écriture des tests #484 sur
    "Camps inversés"/"Choisir une autre finale" ci-dessous, qui lancent
    plusieurs parties sans jamais les laisser se terminer d'elles-mêmes)."""
    ihm_port.get_action_queue().put({"type": "back_menu"})
    _attendre(
        lambda: finales_launcher._finale_thread is not None and not finales_launcher._finale_thread.is_alive()
    )


def _fake_build_jouer_fn(jouer_fn):
    """Remplace finales_launcher._build_jouer_fn — jamais de vrai moteur
    (interdit par la consigne de cette issue) : l'adversaire joue selon
    `jouer_fn` (fourni par le test), l'instance factice n'a qu'un .quit()
    (appelé par _run_finale à la fin de la partie)."""
    class _FakeEngine:
        def quit(self):
            pass

    def _build(engine_holder):
        engine_holder.append(_FakeEngine())
        return jouer_fn

    return _build


def _premier_coup_legal(board):
    """jouer_fn déterministe minimal — pas de vrai moteur, voir ci-dessus :
    il ne s'agit que de vérifier le câblage, jamais la force de jeu."""
    moves = list(board.legal_moves)
    return moves[0] if moves else None


def _dernier_etat(backend):
    for event_type, data in reversed(backend.events):
        if event_type == "finale_etat":
            return data
    return None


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
    # des tests #484, plusieurs lancements sans toujours laisser la partie
    # se terminer d'elle-même).
    thread = finales_launcher._finale_thread
    if thread is not None and thread.is_alive():
        backend.action_queue.put({"type": "back_menu"})
        thread.join(timeout=3.0)
    set_virtual_mode(False)
    finales_launcher._finale_thread = None
    ihm_port.register_backend(old_backend)


# ── Lanceur de l'écran de choix ──────────────────────────────────────────────

def test_launch_finales_menu_envoie_les_deux_listes_seulement(_finales_state_isolee):
    """Issue #484 : « Hachures »/« Camps inversés » ont déménagé dans
    l'écran de la partie — l'écran de choix ne reçoit plus que les deux
    listes (voir test_launch_finale_lit_hachures_et_camps_inverses_depuis_config
    ci-dessous pour leur lecture)."""
    backend = _finales_state_isolee
    finales_lib.add_finale(
        fen="8/4k3/8/4K3/4P3/8/8/8 b - - 0 1", camp_alain="blancs",
        nom="Finale test", description="d", categorie="finale",
    )
    finales_lib.add_finale(
        fen="6k1/8/6K1/8/8/8/8/R7 w - - 0 1", camp_alain="blancs",
        nom="Mat test", description="d", categorie="mat",
    )

    finales_launcher.launch_finales_menu()

    assert backend._app_state == "finales"
    state, data = backend.app_states[-1]
    assert state == "finales"
    # get_finales() amorce aussi _SEED_FINALES ("roi_pion_colonne_e") au
    # premier chargement — on vérifie seulement que nos deux ajouts y sont.
    assert any(e["nom"] == "Finale test" for e in data["finales"])
    assert any(e["nom"] == "Mat test" for e in data["mats"])
    assert "hachures" not in data
    assert "camps_inverses" not in data


# ── Garde-fou mode virtuel (#481) ────────────────────────────────────────────

def test_launch_finale_refuse_en_mode_physique_et_ne_lance_rien(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    appele = []
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", lambda engine_holder: appele.append(1))
    entry = finales_lib.add_finale(
        fen="8/4k3/8/4K3/4P3/8/8/8 b - - 0 1", camp_alain="blancs",
        nom="Finale test", description="d",
    )
    set_virtual_mode(False)

    finales_launcher.launch_finale({"id": entry["id"]})

    assert not appele, "le moteur n'aurait jamais dû être construit (échiquier physique)"
    assert not backend.virtual_boards, "aucun VirtualBoard ne devait être créé"
    assert ("finale_erreur", {"message_key": "finales.erreur.echiquier_physique"}) in backend.events
    assert backend._app_state != "finale_playing"


def test_launch_finale_id_introuvable(_finales_state_isolee):
    backend = _finales_state_isolee
    set_virtual_mode(True)

    finales_launcher.launch_finale({"id": "n_existe_pas"})

    assert ("finale_erreur", {"message_key": "finales.erreur.introuvable"}) in backend.events
    assert backend._app_state != "finale_playing"


# ── « Hachures »/« Camps inversés » lus dans config.json au lancement (#484) ─

def test_launch_finale_lit_hachures_et_camps_inverses_depuis_config(_finales_state_isolee, monkeypatch):
    """Les deux réglages ne sont plus transmis par le navigateur (voir
    app_finales.js::finaleSelectEntry) : lus dans config.json, jamais
    localStorage — "hachures_pref" est renvoyé à l'écran de la partie,
    "camps_inverses" gouverne la position de départ (PartieFinale)."""
    backend = _finales_state_isolee
    monkeypatch.setattr(
        finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal),
    )
    entry = finales_lib.add_finale(
        fen="8/4k3/8/4K3/4P3/8/8/8 b - - 0 1", camp_alain="blancs",
        nom="Finale test", description="d",
    )
    save_config({"finales_hachures": False, "finales_camps_inverses": True})
    set_virtual_mode(True)

    finales_launcher.launch_finale({"id": entry["id"]})

    _, data = backend.app_states[-1]
    assert data["hachures_pref"] is False
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    assert _dernier_etat(backend)["camps_inverses"] is True
    _arreter_finale()


def test_launch_finale_hachures_cochee_et_camps_inverses_decochee_par_defaut(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(
        finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal),
    )
    entry = finales_lib.add_finale(
        fen="8/4k3/8/4K3/4P3/8/8/8 b - - 0 1", camp_alain="blancs",
        nom="Finale test", description="d",
    )
    set_virtual_mode(True)

    finales_launcher.launch_finale({"id": entry["id"]})

    _, data = backend.app_states[-1]
    assert data["hachures_pref"] is True
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    assert _dernier_etat(backend)["camps_inverses"] is False
    _arreter_finale()


# ── Partie virtuelle : coups, évènements, reprendre ─────────────────────────

def test_partie_virtuelle_coup_alain_et_reponse_adversaire(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(
        finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal),
    )
    entry = finales_lib.add_finale(
        fen="8/4k3/8/4K3/4P3/8/8/8 b - - 0 1", camp_alain="blancs",
        nom="Finale test", description="d",
    )
    set_virtual_mode(True)

    finales_launcher.launch_finale({"id": entry["id"], "camps_inverses": False})

    assert _attendre(lambda: backend._app_state == "finale_playing")
    assert _attendre(lambda: backend.virtual_boards)
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    etat_initial = _dernier_etat(backend)
    # L'adversaire (noirs) avait le trait dans la FEN de départ : il a déjà
    # joué avant qu'Alain ne voie la position (voir finale_partie.py).
    assert len(etat_initial["coups"]) == 1
    assert etat_initial["trait"] == "blancs"

    vb = backend.virtual_boards[-1]
    board = chess.Board(etat_initial["fen"])
    coup = list(board.legal_moves)[0]
    vb.post_move(coup.uci())

    assert _attendre(lambda: len(_dernier_etat(backend)["coups"]) >= 3 or _dernier_etat(backend)["fin"] is not None)


def test_finale_reprendre_coup_annule_coup_alain_et_reponse(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(
        finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal),
    )
    entry = finales_lib.add_finale(
        fen="8/4k3/8/4K3/4P3/8/8/8 b - - 0 1", camp_alain="blancs",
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
    assert _attendre(lambda: len(_dernier_etat(backend)["coups"]) > nb_avant)

    ihm_port.get_action_queue().put({"type": "finale_reprendre_coup"})
    assert _attendre(lambda: len(_dernier_etat(backend)["coups"]) == nb_avant)


# ── Règle des 50 coups ───────────────────────────────────────────────────────

def test_cinquante_coups_proposition_ordinateur_acceptation(_finales_state_isolee, monkeypatch):
    """L'ordinateur (camp perdant = roi seul, noirs) défend : sa proposition
    de nulle apparaît au 50e coup ; Alain l'accepte -> fin de partie décidée
    par le serveur (jamais chess.js), raison "nulle_cinquante_acceptee"."""
    backend = _finales_state_isolee
    monkeypatch.setattr(
        finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal),
    )
    # halfmove_clock=99, Blancs (Alain) au trait : un coup de tour (sans
    # prise ni coup de pion) fait passer le compteur à 100.
    entry = finales_lib.add_finale(
        fen="7k/8/8/8/8/8/4R3/4K3 w - - 99 60", camp_alain="blancs",
        nom="Finale 50 coups", description="d",
    )
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"], "camps_inverses": False})
    assert _attendre(lambda: backend.virtual_boards)
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    vb = backend.virtual_boards[-1]
    etat_initial = _dernier_etat(backend)
    assert etat_initial["cinquante_coups"] is None
    coup = chess.Move.from_uci("e2e3")  # tour e2-e3 : ni prise ni coup de pion
    assert coup in chess.Board(etat_initial["fen"]).legal_moves
    vb.post_move(coup.uci())

    def _cinquante_propose():
        etat = _dernier_etat(backend)
        return etat is not None and etat.get("cinquante_coups") == {
            "qui_defend": "ordinateur", "type": "proposition",
        }
    assert _attendre(_cinquante_propose)

    ihm_port.get_action_queue().put({"type": "finale_accepter_nulle"})

    def _nulle_acceptee():
        etat = _dernier_etat(backend)
        return etat is not None and etat.get("fin") == {
            "gagnant": None, "raison": "nulle_cinquante_acceptee",
        }
    assert _attendre(_nulle_acceptee)


def test_cinquante_coups_rappel_cote_alain_jamais_automatique(_finales_state_isolee, monkeypatch):
    """Alain défend (camp perdant = camp d'Alain) : simple rappel — jamais
    réclamable par lui, jamais automatique : sans action explicite, la
    partie continue normalement (fin reste None)."""
    backend = _finales_state_isolee
    monkeypatch.setattr(
        finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal),
    )
    # Alain (noirs) n'a que son roi ; Blancs (ordinateur) ont K+R.
    entry = finales_lib.add_finale(
        fen="4k3/8/8/8/8/8/4R3/4K3 b - - 99 60", camp_alain="noirs",
        nom="Finale 50 coups Alain défend", description="d",
    )
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"], "camps_inverses": False})
    assert _attendre(lambda: backend.virtual_boards)
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    vb = backend.virtual_boards[-1]
    etat_initial = _dernier_etat(backend)
    coup = list(chess.Board(etat_initial["fen"]).legal_moves)[0]
    vb.post_move(coup.uci())

    def _rappel_affiche():
        etat = _dernier_etat(backend)
        return etat is not None and etat.get("cinquante_coups") == {
            "qui_defend": "alain", "type": "rappel",
        }
    assert _attendre(_rappel_affiche)

    etat = _dernier_etat(backend)
    assert etat["fin"] is None  # jamais décidée automatiquement


# ── « Camps inversés » en cours de partie (#484) ─────────────────────────────

def test_finale_camps_inverses_avant_premier_coup_relance_la_finale(_finales_state_isolee, monkeypatch):
    """Avant tout coup d'Alain, le changement est accepté : la finale
    repart de sa position de départ, camps échangés — ici l'adversaire
    (désormais noirs) a le trait de départ une fois l'échange fait, et
    rejoue donc son ouverture."""
    backend = _finales_state_isolee
    monkeypatch.setattr(
        finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal),
    )
    entry = finales_lib.add_finale(
        fen="6k1/8/6K1/8/8/8/Q7/8 b - - 0 1", camp_alain="noirs",
        nom="Finale test", description="d",
    )
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    etat_initial = _dernier_etat(backend)
    assert etat_initial["coups"] == []
    assert etat_initial["camps_inverses"] is False
    assert etat_initial["camps_inverses_modifiable"] is True

    ihm_port.get_action_queue().put({"type": "finale_camps_inverses", "value": True})

    def _inverse():
        etat = _dernier_etat(backend)
        return etat is not None and etat.get("camps_inverses") is True
    assert _attendre(_inverse)
    etat_final = _dernier_etat(backend)
    assert len(etat_final["coups"]) == 1  # l'adversaire rejoue son ouverture
    from nicsoft.core.config_manager import load_config
    assert load_config()["finales_camps_inverses"] is True
    _arreter_finale()


def test_finale_camps_inverses_refuse_apres_coup_d_alain_et_reprend_etat_reel(_finales_state_isolee, monkeypatch):
    """Le serveur vérifie lui-même qu'Alain n'a joué aucun coup — une
    demande tardive est ignorée et l'état réel (jamais celui demandé) est
    renvoyé, pour que la case reprenne sa valeur effective (issue #484)."""
    backend = _finales_state_isolee
    monkeypatch.setattr(
        finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal),
    )
    entry = finales_lib.add_finale(
        fen="7k/8/6K1/8/8/8/8/1Q6 w - - 0 1", camp_alain="blancs",
        nom="Finale test", description="d",
    )
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: backend.virtual_boards)
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    vb = backend.virtual_boards[-1]
    vb.post_move("b1b2")
    assert _attendre(
        lambda: len(_dernier_etat(backend)["coups"]) >= 2 or _dernier_etat(backend)["fin"] is not None
    )

    ihm_port.get_action_queue().put({"type": "finale_camps_inverses", "value": True})
    time.sleep(0.3)
    etat = _dernier_etat(backend)
    assert etat["camps_inverses"] is False  # demande tardive ignorée
    assert etat["camps_inverses_modifiable"] is False
    _arreter_finale()


def test_finale_camps_inverses_redevient_actif_apres_reprise_a_zero_coup(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(
        finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal),
    )
    entry = finales_lib.add_finale(
        fen="7k/8/6K1/8/8/8/8/1Q6 w - - 0 1", camp_alain="blancs",
        nom="Finale test", description="d",
    )
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: backend.virtual_boards)
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    vb = backend.virtual_boards[-1]
    vb.post_move("b1b2")
    assert _attendre(
        lambda: len(_dernier_etat(backend)["coups"]) >= 2 or _dernier_etat(backend)["fin"] is not None
    )

    ihm_port.get_action_queue().put({"type": "finale_reprendre_coup"})
    assert _attendre(lambda: len(_dernier_etat(backend)["coups"]) == 0)
    assert _dernier_etat(backend)["camps_inverses_modifiable"] is True

    ihm_port.get_action_queue().put({"type": "finale_camps_inverses", "value": True})

    def _inverse():
        etat = _dernier_etat(backend)
        return etat is not None and etat.get("camps_inverses") is True
    assert _attendre(_inverse)
    _arreter_finale()

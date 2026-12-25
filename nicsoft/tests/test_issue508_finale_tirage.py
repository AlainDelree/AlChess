"""
nicsoft/tests/test_issue508_finale_tirage.py — AlChess (issue #508, étape
5b (2/2) du portage ChessCoach : « Tirer au hasard » avec les tables ou
avec Stockfish)

Deux harnais, comme les issues précédentes de ce mode :
  - core/game_manager_modes/finale_np.py (réglages du tirage, tirage en
    arrière-plan, annulation) — appels directs, aucun socket ;
  - core/game_manager_modes/finales.py (câblage du jeu une fois la partie
    lancée depuis une position tirée : launch_finale_tirage, adversaire
    « tables », « Autre position »/« Réglages du tirage »/« Enregistrer »)
    — même harnais _FakeBackend que test_issue507_finale_position_hasard.py.

Aucun appel réseau ni moteur réel : finale_tablebase.generer_position/
finale_stockfish_hasard.generer_position sont soit testées avec un faux
`_requete_lichess`/`syzygy_tables.probe_dtz` (déjà couvert par
test_issue458_finale_tablebase.py), soit directement monkeypatchées ici
pour isoler le câblage (jamais le tirage lui-même, déjà testé ailleurs).
"""

import queue as _queue
import threading
import time

import chess
import pytest

import nicsoft.core.game_manager_modes.finale_np as np_mod
import nicsoft.core.game_manager_modes.finales as finales_launcher
import nicsoft.core.ihm_port as ihm_port
from nicsoft import config
from nicsoft.core.game_manager_modes.state import set_virtual_mode
from nicsoft.modes.finales import finales as finales_lib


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


def _dernier_etat(backend):
    for event_type, data in reversed(backend.events):
        if event_type == "finale_etat":
            return data
    return None


def _dernier_app_state(backend):
    return backend.app_states[-1] if backend.app_states else None


def _premier_coup_legal(board):
    moves = list(board.legal_moves)
    return moves[0] if moves else None


class _FakeEngine:
    def quit(self):
        pass

    def evaluate(self, board, depth=8, movetime=None):
        return {"wdl": (350, 300, 350)}

    def evaluate_move(self, board, move, depth=8, n_lines=3):
        return "bon", 0, None

    def get_multipv(self, board):
        return []

    def get_move_full_strength(self, board, think_time=1.0):
        return _premier_coup_legal(board)


def _fake_build_jouer_fn(jouer_fn=None):
    fn = jouer_fn or _premier_coup_legal

    def _build(engine_holder):
        engine_holder.append(_FakeEngine())
        return fn
    return _build


def _arreter_finale():
    ihm_port.get_action_queue().put({"type": "back_menu"})
    _attendre(
        lambda: finales_launcher._finale_thread is not None and not finales_launcher._finale_thread.is_alive()
    )


@pytest.fixture
def _np_state_isolee(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FINALES_PATH", tmp_path / "finales.json")
    demos_dir = tmp_path / "demos"
    demos_dir.mkdir()
    monkeypatch.setattr(config, "FINALE_DEMOS_DIR", demos_dir)
    old_backend = ihm_port._backend
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    set_virtual_mode(False)
    finales_launcher._finale_thread = None
    np_mod._np.clear()
    np_mod._np.update(np_mod._etat_initial())
    np_mod._tirage.clear()
    np_mod._tirage.update(np_mod._tirage_etat_initial())
    yield backend
    thread = finales_launcher._finale_thread
    if thread is not None and thread.is_alive():
        backend.action_queue.put({"type": "back_menu"})
        thread.join(timeout=3.0)
    set_virtual_mode(False)
    finales_launcher._finale_thread = None
    np_mod._np.clear()
    np_mod._np.update(np_mod._etat_initial())
    np_mod._tirage.clear()
    np_mod._tirage.update(np_mod._tirage_etat_initial())
    ihm_port.register_backend(old_backend)


# ── Réglages (points 1/2/4/6) ────────────────────────────────────────────

def test_reglages_par_defaut_une_tour_blanche_pour_les_deux_methodes(_np_state_isolee):
    etat = np_mod.tirage_etat()
    assert etat["methode"] == "tables"
    assert etat["tables"]["materiel"] == {"tour": {"blancs": 1, "noirs": 0}}
    assert etat["stockfish"]["materiel"] == {"tour": {"blancs": 1, "noirs": 0}}
    assert etat["en_cours"] is False


def test_maj_garde_un_materiel_propre_par_methode(_np_state_isolee):
    np_mod.finale_np_tirage_maj({
        "methode": "tables", "materiel": {"dame": {"blancs": 1, "noirs": 0}},
        "camp_alain_pref": "noirs", "trait_pref": "camp", "resultat_voulu": "gagnant",
        "un_seul_coup": True, "mat_pas_avant_coups": 3,
    })
    np_mod.finale_np_tirage_maj({
        "methode": "stockfish", "materiel": {"cavalier": {"blancs": 2, "noirs": 0}},
        "camp_alain_pref": "blancs", "trait_pref": "camp", "resultat_voulu": "avantage",
    })
    etat = np_mod.tirage_etat()
    assert etat["tables"]["materiel"] == {"dame": {"blancs": 1, "noirs": 0}}
    assert etat["tables"]["camp_alain_pref"] == "noirs"
    assert etat["tables"]["un_seul_coup"] is True
    assert etat["tables"]["mat_pas_avant_coups"] == 3
    # Le matériel "tables" n'a pas touché celui de "stockfish" (point 2).
    assert etat["stockfish"]["materiel"] == {"cavalier": {"blancs": 2, "noirs": 0}}
    assert etat["methode"] == "stockfish"  # dernier choisi


def test_maj_materiel_mal_forme_rejetee_message_clair(_np_state_isolee):
    # Issue #508, point 11 : un nombre à la place du détail par camp ne
    # doit jamais planter la validation.
    np_mod.finale_np_tirage_maj({
        "methode": "tables", "materiel": {"dame": 3},
        "camp_alain_pref": "blancs", "trait_pref": "camp", "resultat_voulu": "hasard",
        "un_seul_coup": False, "mat_pas_avant_coups": 0,
    })
    backend = ihm_port._backend
    erreurs = _evenements(backend, "finale_np_erreur")
    assert erreurs and erreurs[-1]["message_key"] == "finales.np.tirage.erreur.materiel_invalide"
    # Réglages inchangés (toujours ceux par défaut).
    assert np_mod.tirage_etat()["tables"]["materiel"] == {"tour": {"blancs": 1, "noirs": 0}}


def test_maj_camp_ou_resultat_invalide_rejetee(_np_state_isolee):
    np_mod.finale_np_tirage_maj({
        "methode": "tables", "materiel": {"dame": {"blancs": 1, "noirs": 0}},
        "camp_alain_pref": "orange", "trait_pref": "camp", "resultat_voulu": "hasard",
        "un_seul_coup": False, "mat_pas_avant_coups": 0,
    })
    backend = ihm_port._backend
    assert _evenements(backend, "finale_np_erreur")[-1]["message_key"] == "finales.np.tirage.erreur.reglages_invalides"


# ── Tirage en arrière-plan : succès/échec (points 1/5/7) ─────────────────

def test_tirage_tables_succes_lance_directement_la_partie(_np_state_isolee, monkeypatch):
    backend = _np_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn())
    set_virtual_mode(True)

    resultat = {"fen": chess.STARTING_FEN, "camp_alain": "blancs", "resultat": "gagnant", "essais": 1}
    monkeypatch.setattr(np_mod.finale_tablebase, "generer_position", lambda *a, **k: resultat)

    np_mod.finale_np_tirage_lancer()
    assert _attendre(lambda: _dernier_app_state(backend) is not None and _dernier_app_state(backend)[0] == "finale_playing")
    payload = _dernier_app_state(backend)[1]
    assert payload["origine"] == "tirage"
    assert payload["tirage_methode"] == "tables"
    assert payload["tirage_resultat"] == "gagnant"
    assert payload["camps_inverses_dispo"] is False
    assert payload["hasard_dispo"] is False
    assert payload["adversaire_varie_dispo"] is False
    _arreter_finale()


def test_tirage_stockfish_succes_adversaire_varie_disponible(_np_state_isolee, monkeypatch):
    backend = _np_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn())
    set_virtual_mode(True)
    monkeypatch.setenv("ALCHESS_FINALES_FAKE_ENGINE", "1")

    np_mod.finale_np_tirage_maj({
        "methode": "stockfish", "materiel": {"tour": {"blancs": 1, "noirs": 0}},
        "camp_alain_pref": "blancs", "trait_pref": "camp", "resultat_voulu": "hasard",
    })
    resultat = {
        "fen": chess.STARTING_FEN, "camp_alain": "blancs", "resultat": "nulle",
        "wdl": {"gain": 100, "nulle": 800, "perte": 100}, "essais": 1,
    }
    monkeypatch.setattr(np_mod.finale_stockfish_hasard, "generer_position", lambda *a, **k: resultat)

    np_mod.finale_np_tirage_lancer()
    assert _attendre(lambda: _dernier_app_state(backend) is not None and _dernier_app_state(backend)[0] == "finale_playing")
    payload = _dernier_app_state(backend)[1]
    assert payload["tirage_methode"] == "stockfish"
    assert payload["tirage_resultat"] == "nulle"
    assert payload["adversaire_varie_dispo"] is True
    _arreter_finale()


def test_tirage_echec_message_fixe_jamais_un_toast(_np_state_isolee, monkeypatch):
    """Issue #512, point 6 : l'échec d'un tirage se traduit par un message
    FIXE (`tirage_etat()["erreur"]`), jamais par le toast "finale_np_erreur"
    d'avant (qui pouvait disparaître avant qu'Alain ne revienne sur
    l'onglet après un tirage long)."""
    backend = _np_state_isolee
    monkeypatch.setattr(
        np_mod.finale_tablebase, "generer_position",
        lambda *a, **k: {"erreur": "temps_depasse", "message": "trop long"},
    )
    np_mod.finale_np_tirage_lancer()
    assert _attendre(lambda: np_mod.tirage_etat()["erreur"] is not None)
    assert np_mod.tirage_etat()["en_cours"] is False
    assert np_mod.tirage_etat()["erreur"]["code"] == "temps_depasse"
    assert not _evenements(backend, "finale_np_erreur")


def test_tirage_echec_nomme_les_reglages_actifs_assouplissables(_np_state_isolee, monkeypatch):
    """Issue #512, point 6 : le message fixe nomme les réglages de
    filtrage ACTIFS (point 5/« Mat pas avant ») qu'Alain pourrait
    assouplir — jamais pour la méthode Stockfish, qui n'en a aucun."""
    np_mod.finale_np_tirage_maj({
        "methode": "tables", "materiel": {"tour": {"blancs": 1, "noirs": 0}},
        "camp_alain_pref": "blancs", "trait_pref": "camp", "resultat_voulu": "nulle",
        "un_seul_coup": True, "mat_pas_avant_coups": 5,
    })
    monkeypatch.setattr(np_mod.finale_tablebase, "generer_position", lambda *a, **k: {"erreur": "impossible"})
    np_mod.finale_np_tirage_lancer()
    assert _attendre(lambda: np_mod.tirage_etat()["erreur"] is not None)
    erreur = np_mod.tirage_etat()["erreur"]
    assert erreur["code"] == "impossible"
    assert erreur["reglages_actifs"] == ["un_seul_coup_nulle", "mat_pas_avant"]


def test_tirage_echec_stockfish_sans_reglages_actifs(_np_state_isolee, monkeypatch):
    np_mod.finale_np_tirage_maj({
        "methode": "stockfish", "materiel": {"tour": {"blancs": 1, "noirs": 0}},
        "camp_alain_pref": "blancs", "trait_pref": "camp", "resultat_voulu": "hasard",
    })
    monkeypatch.setattr(np_mod.finale_stockfish_hasard, "generer_position", lambda *a, **k: {"erreur": "stockfish_indisponible"})
    np_mod.finale_np_tirage_lancer()
    assert _attendre(lambda: np_mod.tirage_etat()["erreur"] is not None)
    assert np_mod.tirage_etat()["erreur"]["reglages_actifs"] == []


def test_changer_un_reglage_efface_le_message_d_echec(_np_state_isolee, monkeypatch):
    monkeypatch.setattr(np_mod.finale_tablebase, "generer_position", lambda *a, **k: {"erreur": "impossible"})
    np_mod.finale_np_tirage_lancer()
    assert _attendre(lambda: np_mod.tirage_etat()["erreur"] is not None)

    np_mod.finale_np_tirage_maj({
        "methode": "tables", "materiel": {"tour": {"blancs": 2, "noirs": 0}},
        "camp_alain_pref": "blancs", "trait_pref": "camp", "resultat_voulu": "hasard",
        "un_seul_coup": False, "mat_pas_avant_coups": 0,
    })
    assert np_mod.tirage_etat()["erreur"] is None


def test_relancer_un_tirage_efface_le_message_d_echec(_np_state_isolee, monkeypatch):
    monkeypatch.setattr(np_mod.finale_tablebase, "generer_position", lambda *a, **k: {"erreur": "impossible"})
    np_mod.finale_np_tirage_lancer()
    assert _attendre(lambda: np_mod.tirage_etat()["erreur"] is not None)

    debloquer = threading.Event()
    monkeypatch.setattr(
        np_mod.finale_tablebase, "generer_position",
        lambda *a, **k: (debloquer.wait(timeout=2.0), {"erreur": "impossible"})[1],
    )
    np_mod.finale_np_tirage_lancer()
    assert _attendre(lambda: np_mod.tirage_etat()["en_cours"] is True)
    assert np_mod.tirage_etat()["erreur"] is None
    debloquer.set()


# ── « Remettre à zéro » (issue #512, point 7) ────────────────────────────

def test_remettre_a_zero_restaure_les_deux_methodes(_np_state_isolee):
    np_mod.finale_np_tirage_maj({
        "methode": "tables", "materiel": {"dame": {"blancs": 1, "noirs": 0}},
        "camp_alain_pref": "noirs", "trait_pref": "camp", "resultat_voulu": "nulle",
        "un_seul_coup": True, "mat_pas_avant_coups": 12,
    })
    np_mod.finale_np_tirage_maj({
        "methode": "stockfish", "materiel": {"cavalier": {"blancs": 2, "noirs": 0}},
        "camp_alain_pref": "noirs", "trait_pref": "camp", "resultat_voulu": "equilibre",
    })
    np_mod.finale_np_tirage_remettre_zero()
    etat = np_mod.tirage_etat()
    assert etat["tables"] == np_mod._tirage_reglages_defaut("tables")
    assert etat["stockfish"] == np_mod._tirage_reglages_defaut("stockfish")
    assert etat["erreur"] is None
    # La méthode active elle-même n'est pas concernée (non demandé).
    assert etat["methode"] == "stockfish"


def test_remettre_a_zero_ignoree_si_tirage_en_cours(_np_state_isolee, monkeypatch):
    debloquer = threading.Event()
    monkeypatch.setattr(
        np_mod.finale_tablebase, "generer_position",
        lambda *a, **k: (debloquer.wait(timeout=2.0), {"erreur": "impossible"})[1],
    )
    np_mod.finale_np_tirage_maj({
        "methode": "tables", "materiel": {"dame": {"blancs": 1, "noirs": 0}},
        "camp_alain_pref": "noirs", "trait_pref": "camp", "resultat_voulu": "nulle",
        "un_seul_coup": True, "mat_pas_avant_coups": 12,
    })
    np_mod.finale_np_tirage_lancer()
    assert _attendre(lambda: np_mod.tirage_etat()["en_cours"] is True)

    np_mod.finale_np_tirage_remettre_zero()
    assert np_mod.tirage_etat()["tables"]["resultat_voulu"] == "nulle"  # inchangé, ignoré en silence

    debloquer.set()
    assert _attendre(lambda: np_mod.tirage_etat()["en_cours"] is False)


def test_remettre_a_zero_jamais_dans_config_json(_np_state_isolee, monkeypatch, tmp_path):
    """Issue #512, point 7 : les réglages de tirage sont mémorisés en
    mémoire de PROCESS uniquement (`_tirage`, voir docstring de module) —
    ni leur modification ni leur remise à zéro n'écrivent jamais dans
    data/config.json (contrairement à d'autres préférences, ex.
    finales_hachures, voir config_manager.py)."""
    from nicsoft.core import config_manager
    config_file = tmp_path / "config_test_issue512.json"
    monkeypatch.setattr(config_manager, "CONFIG_FILE", config_file)

    np_mod.finale_np_tirage_maj({
        "methode": "tables", "materiel": {"dame": {"blancs": 1, "noirs": 0}},
        "camp_alain_pref": "noirs", "trait_pref": "camp", "resultat_voulu": "nulle",
        "un_seul_coup": True, "mat_pas_avant_coups": 12,
    })
    np_mod.finale_np_tirage_remettre_zero()

    assert not config_file.exists()


def test_un_seul_tirage_a_la_fois(_np_state_isolee, monkeypatch):
    appels = {"n": 0}
    debloquer = threading.Event()

    def generer_lent(*a, **k):
        appels["n"] += 1
        debloquer.wait(timeout=2.0)
        return {"erreur": "impossible"}

    monkeypatch.setattr(np_mod.finale_tablebase, "generer_position", generer_lent)
    np_mod.finale_np_tirage_lancer()
    assert _attendre(lambda: np_mod.tirage_etat()["en_cours"] is True)
    np_mod.finale_np_tirage_lancer()  # ignoré : un tirage est déjà en cours
    debloquer.set()
    assert _attendre(lambda: np_mod.tirage_etat()["en_cours"] is False)
    assert appels["n"] == 1


# ── Annulation (point 7) ──────────────────────────────────────────────────

def test_placer_une_piece_pendant_le_tirage_annule_le_resultat(_np_state_isolee, monkeypatch):
    backend = _np_state_isolee
    debloquer = threading.Event()
    appele = {"lance": False}

    def generer_lent(*a, **k):
        debloquer.wait(timeout=2.0)
        return {"fen": chess.STARTING_FEN, "camp_alain": "blancs", "resultat": "gagnant", "essais": 1}

    def fake_launch(*a, **k):
        appele["lance"] = True

    monkeypatch.setattr(np_mod.finale_tablebase, "generer_position", generer_lent)
    monkeypatch.setattr(finales_launcher, "launch_finale_tirage", fake_launch)

    np_mod.finale_np_tirage_lancer()
    assert _attendre(lambda: np_mod.tirage_etat()["en_cours"] is True)
    np_mod.finale_np_poser_fen({"fen": chess.STARTING_FEN})  # point 7 : annule le tirage en vol
    debloquer.set()
    time.sleep(0.2)
    assert appele["lance"] is False


def test_quitter_ecran_pendant_le_tirage_annule_le_resultat(_np_state_isolee, monkeypatch):
    debloquer = threading.Event()
    appele = {"lance": False}

    def generer_lent(*a, **k):
        debloquer.wait(timeout=2.0)
        return {"fen": chess.STARTING_FEN, "camp_alain": "blancs", "resultat": "gagnant", "essais": 1}

    def fake_launch(*a, **k):
        appele["lance"] = True

    monkeypatch.setattr(np_mod.finale_tablebase, "generer_position", generer_lent)
    monkeypatch.setattr(finales_launcher, "launch_finale_tirage", fake_launch)

    np_mod.finale_np_tirage_lancer()
    assert _attendre(lambda: np_mod.tirage_etat()["en_cours"] is True)
    ihm_port.set_app_state("menu")  # Alain a quitté l'écran « Nouvelle position »
    debloquer.set()
    time.sleep(0.2)
    assert appele["lance"] is False


# ── Jeu depuis une position tirée avec les TABLES (points 12/15) ────────

FEN_KQ_VS_K = "6k1/8/6K1/8/8/8/8/Q7 w - - 0 1"


def test_adversaire_tables_joue_le_meilleur_coup_des_tables(_np_state_isolee, monkeypatch):
    backend = _np_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn())
    set_virtual_mode(True)

    coup_table = {"uci": None}

    def fake_meilleur_coup(fen):
        board = chess.Board(fen)
        mv = next(iter(board.legal_moves))
        coup_table["uci"] = mv.uci()
        return mv.uci()

    monkeypatch.setattr(finales_launcher.finale_tablebase, "meilleur_coup_pour_adversaire", fake_meilleur_coup)

    resultat = {"fen": FEN_KQ_VS_K.replace(" w ", " b "), "camp_alain": "blancs",
                "resultat": "gagnant", "essais": 1}
    finales_launcher.launch_finale_tirage(resultat, "tables", {})
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    payload = _dernier_app_state(backend)[1]
    assert payload["adversaire_varie_dispo"] is False
    # L'adversaire (Noirs ici, puisque la position tirée lui donnait le
    # trait) a bien joué le coup renvoyé par meilleur_coup_pour_adversaire.
    assert coup_table["uci"] is not None
    _arreter_finale()


def test_adversaire_tables_replie_sur_adversaire_normal_si_aucune_table(_np_state_isolee, monkeypatch):
    backend = _np_state_isolee
    repli = {"appele": False}

    def jouer_fn_normal(board):
        repli["appele"] = True
        return _premier_coup_legal(board)

    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(jouer_fn_normal))
    monkeypatch.setattr(finales_launcher.finale_tablebase, "meilleur_coup_pour_adversaire", lambda fen: None)
    set_virtual_mode(True)

    resultat = {"fen": FEN_KQ_VS_K.replace(" w ", " b "), "camp_alain": "blancs",
                "resultat": "gagnant", "essais": 1}
    finales_launcher.launch_finale_tirage(resultat, "tables", {})
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    assert repli["appele"] is True  # adversaire normal à pleine force, partie non bloquée
    _arreter_finale()


def test_tirage_premier_coup_force_apparait_dans_lhistorique(_np_state_isolee, monkeypatch):
    """Issue #512, point 9 : une position tirée où le trait de départ
    revenait à l'adversaire bakait ce premier coup DIRECTEMENT dans la FEN
    renvoyée (voir finale_tablebase.py::generer_position, "jamais un coup à
    pousser côté client") — invisible pour Alain, dont la liste commençait
    à tort à "2. ..." plutôt qu'à "1... ...". `premier_coup_force_uci`/
    `fen_avant_premier_coup_force` (nouveaux champs du résultat de tirage)
    permettent de le rejouer dans l'historique affiché, sans qu'il compte
    comme un coup d'Alain ni soit annulable."""
    backend = _np_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn())
    set_virtual_mode(True)

    fen_avant = "7k/8/6K1/8/8/8/8/1Q6 b - - 0 1"  # trait aux Noirs (adversaire de "blancs")
    board_avant = chess.Board(fen_avant)
    coup_force = chess.Move.from_uci("h8g8")
    board_apres = board_avant.copy()
    board_apres.push(coup_force)
    resultat = {
        "fen": board_apres.fen(), "camp_alain": "blancs", "resultat": "gagnant", "essais": 1,
        "premier_coup_force_uci": "h8g8", "fen_avant_premier_coup_force": fen_avant,
    }
    finales_launcher.launch_finale_tirage(resultat, "tables", {})
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    etat = _dernier_etat(backend)

    assert etat["coups"] == ["Kg8"]
    assert etat["dernier_coup_uci"] == "h8g8"
    assert etat["fen"] == board_apres.fen()
    assert etat["trait"] == "blancs"  # Alain a bien la main tout de suite
    # Jamais compté comme un coup d'Alain : pas de confirmation "Autre
    # position" tant qu'il n'a pas réellement joué (voir app_finales.js::
    # _finaleEtapeEnCoursNonTerminee, qui lit exactement ce compteur).
    assert etat["coups_alain_joues"] == 0
    _arreter_finale()


def test_tirage_sans_premier_coup_force_comportement_inchange(_np_state_isolee, monkeypatch):
    """Un résultat de tirage SANS les nouveaux champs (bibliothèque, écran
    « Nouvelle position » posée/importée, ou ancien format) garde le
    comportement précédent : `PartieFinale.__init__` auto-joue l'ouverture
    de l'adversaire lui-même si besoin — jamais `_nouvelle_partie_pour_entree`."""
    backend = _np_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn())
    monkeypatch.setattr(
        finales_launcher.finale_tablebase, "meilleur_coup_pour_adversaire",
        lambda fen: next(iter(chess.Board(fen).legal_moves)).uci(),
    )
    set_virtual_mode(True)
    resultat = {"fen": FEN_KQ_VS_K.replace(" w ", " b "), "camp_alain": "blancs",
                "resultat": "gagnant", "essais": 1}
    finales_launcher.launch_finale_tirage(resultat, "tables", {})
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    etat = _dernier_etat(backend)
    assert len(etat["coups"]) == 1  # l'adversaire a joué son coup d'ouverture
    assert etat["trait"] == "blancs"
    _arreter_finale()


def test_position_tiree_jamais_camps_inverses_ni_position_hasard(_np_state_isolee, monkeypatch):
    backend = _np_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn())
    set_virtual_mode(True)
    resultat = {"fen": chess.STARTING_FEN, "camp_alain": "blancs", "resultat": "nulle", "essais": 1}
    finales_launcher.launch_finale_tirage(resultat, "stockfish", {})
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    payload = _dernier_app_state(backend)[1]
    assert payload["camps_inverses_dispo"] is False
    assert payload["hasard_dispo"] is False
    _arreter_finale()


# ── « Autre position »/« Réglages du tirage »/« Enregistrer » (point 14) ─

def test_autre_position_mauvais_tirage_ne_perd_pas_la_partie(_np_state_isolee, monkeypatch):
    backend = _np_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn())
    set_virtual_mode(True)
    resultat = {"fen": chess.STARTING_FEN, "camp_alain": "blancs", "resultat": "gagnant", "essais": 1}
    reglages = {"materiel": {"dame": {"blancs": 1, "noirs": 0}}, "camp_alain_pref": "blancs",
                "trait_pref": "camp", "resultat_voulu": "hasard", "un_seul_coup": False,
                "mat_pas_avant_coups": 0}
    finales_launcher.launch_finale_tirage(resultat, "tables", reglages)
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    fen_avant = _dernier_etat(backend)["fen"]

    monkeypatch.setattr(
        finales_launcher.finale_tablebase, "generer_position",
        lambda *a, **k: {"erreur": "impossible"},
    )
    ihm_port.get_action_queue().put({"type": "finale_tirage_autre"})
    # Issue #512, point 6 : message FIXE porté par "finale_etat"
    # (`tirage_erreur`), jamais un toast — la partie en cours est intacte.
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("tirage_erreur") is not None)
    assert _dernier_etat(backend)["tirage_erreur"]["code"] == "impossible"
    assert not _evenements(backend, "finale_erreur")
    assert _dernier_etat(backend)["fen"] == fen_avant  # partie en cours intacte
    _arreter_finale()


def test_autre_position_mauvais_tirage_nomme_les_reglages_actifs(_np_state_isolee, monkeypatch):
    """Issue #512, point 6 : même règle de composition du message qu'à
    l'écran « Nouvelle position » (reglages_tables_actifs), réutilisée pour
    « Autre position » en cours de partie."""
    backend = _np_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn())
    set_virtual_mode(True)
    resultat = {"fen": chess.STARTING_FEN, "camp_alain": "blancs", "resultat": "gagnant", "essais": 1}
    reglages = {"materiel": {"dame": {"blancs": 1, "noirs": 0}}, "camp_alain_pref": "blancs",
                "trait_pref": "camp", "resultat_voulu": "gagnant", "un_seul_coup": True,
                "mat_pas_avant_coups": 7}
    finales_launcher.launch_finale_tirage(resultat, "tables", reglages)
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    monkeypatch.setattr(
        finales_launcher.finale_tablebase, "generer_position",
        lambda *a, **k: {"erreur": "impossible"},
    )
    ihm_port.get_action_queue().put({"type": "finale_tirage_autre"})
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("tirage_erreur") is not None)
    assert _dernier_etat(backend)["tirage_erreur"]["reglages_actifs"] == ["un_seul_coup_gagnant", "mat_pas_avant"]
    _arreter_finale()


def test_autre_position_succes_efface_le_message_d_echec_precedent(_np_state_isolee, monkeypatch):
    backend = _np_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn())
    set_virtual_mode(True)
    resultat = {"fen": chess.STARTING_FEN, "camp_alain": "blancs", "resultat": "gagnant", "essais": 1}
    reglages = {"materiel": {"dame": {"blancs": 1, "noirs": 0}}, "camp_alain_pref": "blancs",
                "trait_pref": "camp", "resultat_voulu": "hasard", "un_seul_coup": False,
                "mat_pas_avant_coups": 0}
    finales_launcher.launch_finale_tirage(resultat, "tables", reglages)
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    monkeypatch.setattr(
        finales_launcher.finale_tablebase, "generer_position",
        lambda *a, **k: {"erreur": "impossible"},
    )
    ihm_port.get_action_queue().put({"type": "finale_tirage_autre"})
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("tirage_erreur") is not None)

    autre_fen = "4k3/8/8/8/8/8/8/R3K3 w - - 0 1"
    nouveau = {"fen": autre_fen, "camp_alain": "blancs", "resultat": "gagnant", "essais": 1}
    monkeypatch.setattr(finales_launcher.finale_tablebase, "generer_position", lambda *a, **k: nouveau)
    ihm_port.get_action_queue().put({"type": "finale_tirage_autre"})
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("fen") == autre_fen)
    assert _dernier_etat(backend)["tirage_erreur"] is None
    _arreter_finale()


def test_autre_position_succes_remplace_la_position(_np_state_isolee, monkeypatch):
    backend = _np_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn())
    set_virtual_mode(True)
    resultat = {"fen": chess.STARTING_FEN, "camp_alain": "blancs", "resultat": "gagnant", "essais": 1}
    reglages = {"materiel": {"dame": {"blancs": 1, "noirs": 0}}, "camp_alain_pref": "blancs",
                "trait_pref": "camp", "resultat_voulu": "hasard", "un_seul_coup": False,
                "mat_pas_avant_coups": 0}
    finales_launcher.launch_finale_tirage(resultat, "tables", reglages)
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    nouvelle_fen = FEN_KQ_VS_K
    monkeypatch.setattr(
        finales_launcher.finale_tablebase, "generer_position",
        lambda *a, **k: {"fen": nouvelle_fen, "camp_alain": "blancs", "resultat": "gagnant", "essais": 1},
    )
    ihm_port.get_action_queue().put({"type": "finale_tirage_autre"})
    assert _attendre(lambda: _dernier_etat(backend)["fen"] == nouvelle_fen)
    assert _dernier_etat(backend)["etape"] == "partie_libre"
    _arreter_finale()


def test_reglages_du_tirage_renvoie_a_l_ecran_nouvelle_position(_np_state_isolee, monkeypatch):
    backend = _np_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn())
    set_virtual_mode(True)
    resultat = {"fen": chess.STARTING_FEN, "camp_alain": "blancs", "resultat": "gagnant", "essais": 1}
    finales_launcher.launch_finale_tirage(resultat, "tables", {})
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    ihm_port.get_action_queue().put({"type": "finale_tirage_reglages"})
    assert _attendre(lambda: _dernier_app_state(backend)[0] == "finale_np")
    assert _attendre(
        lambda: finales_launcher._finale_thread is None or not finales_launcher._finale_thread.is_alive()
    )


def test_enregistrer_sauvegarde_la_position_de_depart_partie_continue(_np_state_isolee, monkeypatch):
    backend = _np_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn())
    set_virtual_mode(True)
    resultat = {"fen": FEN_KQ_VS_K, "camp_alain": "blancs", "resultat": "gagnant", "essais": 1}
    finales_launcher.launch_finale_tirage(resultat, "tables", {})
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    fen_depart = _dernier_etat(backend)["fen"]

    ihm_port.get_action_queue().put({
        "type": "finale_tirage_enregistrer", "nom": "Dame et roi tirée", "description": "", "liste": "mats",
    })
    assert _attendre(lambda: _evenements(backend, "finale_np_enregistre"))
    entries = finales_lib.get_finales("mat")
    assert len(entries) == 1
    assert entries[0]["fen"] == fen_depart
    # La partie en cours continue (session toujours vivante, aucun "finale_erreur").
    assert not _evenements(backend, "finale_erreur")
    assert finales_launcher._finale_thread is not None and finales_launcher._finale_thread.is_alive()
    _arreter_finale()

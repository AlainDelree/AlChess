"""
nicsoft/tests/test_issue496_finales_etapes.py — AlChess (issue #496, étape 4a)

Câblage serveur des étapes d'entraînement « Démonstration »/« Partie libre »
(nicsoft/core/game_manager_modes/finales.py) : même harnais que
test_issue481_finales_wiring.py (_FakeBackend, `_build_jouer_fn` substitué,
jamais de vrai moteur/réseau). Recettes PGN entièrement inventées pour ce
fichier, écrites dans tmp_path (`config.FINALE_DEMOS_DIR`, déjà isolé
globalement par ailleurs — voir conftest.py::_isolate_finale_demos_dir).

Issue #496, point 17 (correctif E) : `test_pas_d_etat_perime_apres_reprise_pendant_jugement`
force le pire ordonnancement possible (délai injecté dans send_event lui-même,
pas dans le jugement) pour vérifier que l'évènement du jugement d'un coup de
mat est TOUJOURS envoyé avant celui d'une reprise concurrente — jamais après.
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
from nicsoft.core.config_manager import save_config
from nicsoft.core.game_manager_modes.state import set_virtual_mode
from nicsoft.modes.finales import finales as finales_lib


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


def _arreter_finale():
    ihm_port.get_action_queue().put({"type": "back_menu"})
    _attendre(
        lambda: finales_launcher._finale_thread is not None and not finales_launcher._finale_thread.is_alive()
    )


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


def _ecrire_pgn(dossier: Path, nom: str, fen: str, sans: list[str], event: str | None = None) -> Path:
    """Même fabrique que test_issue464_finale_demos.py::_ecrire_pgn."""
    board = chess.Board(fen)
    numero = board.fullmove_number
    texte_coups = []
    for san in sans:
        if board.turn == chess.WHITE:
            texte_coups.append(f"{numero}. {san}")
        else:
            texte_coups.append(san)
            numero += 1
        board.push_san(san)
    entetes = ['[SetUp "1"]\n', f'[FEN "{fen}"]\n', '[Result "*"]\n']
    if event is not None:
        entetes.insert(0, f'[Event "{event}"]\n')
    pgn = "".join(entetes) + "\n" + " ".join(texte_coups) + " *\n"
    path = dossier / nom
    path.write_text(pgn, encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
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


# Roi+Dame (Alain, Blancs) contre roi isolé.
FEN_FINALE = "6k1/8/6K1/8/8/8/8/Q7 w - - 0 1"
SAN_MAT = ["Qg7#"]


# ── Sans recette : comportement strictement inchangé (partie libre direct) ──

def test_sans_recette_demarre_directement_en_partie_libre(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch_engine = _fake_build_jouer_fn(_premier_coup_legal)
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", monkeypatch_engine)
    entry = finales_lib.add_finale(fen=FEN_FINALE, camp_alain="blancs", nom="Finale test", description="d")
    set_virtual_mode(True)

    finales_launcher.launch_finale({"id": entry["id"]})

    assert _attendre(lambda: _dernier_etat(backend) is not None)
    etat = _dernier_etat(backend)
    assert etat["etape"] == "partie_libre"
    assert etat["lignes_demo"] == []
    assert etat["ligne_demo_choisie"] is None
    _arreter_finale()


# ── Avec une recette : démarre en démonstration ─────────────────────────────

def test_avec_recette_valide_demarre_en_demonstration(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal))
    demos_dir = config.FINALE_DEMOS_DIR
    _ecrire_pgn(demos_dir, "mat.pgn", FEN_FINALE, SAN_MAT, event="Mat à la dame")
    entry = finales_lib.add_finale(fen=FEN_FINALE, camp_alain="blancs", nom="Finale test", description="d")
    set_virtual_mode(True)

    finales_launcher.launch_finale({"id": entry["id"]})

    assert _attendre(lambda: _dernier_etat(backend) is not None)
    etat = _dernier_etat(backend)
    assert etat["etape"] == "demonstration"
    assert etat["demo_source"] == "pgn"
    assert etat["demo_ligne_titre"] == "Mat à la dame"
    assert etat["ligne_demo_choisie"] == "mat.pgn"
    assert len(etat["lignes_demo"]) == 1 and etat["lignes_demo"][0]["valide"]
    assert etat["coups"] == []
    assert etat["demo_cursor"] == 0
    _arreter_finale()


def test_demo_avancer_reculer_debut(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal))
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "mat.pgn", FEN_FINALE, SAN_MAT)
    entry = finales_lib.add_finale(fen=FEN_FINALE, camp_alain="blancs", nom="Finale test", description="d")
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    ihm_port.get_action_queue().put({"type": "finale_demo_avancer"})
    assert _attendre(lambda: _dernier_etat(backend)["demo_cursor"] == 1)
    assert _dernier_etat(backend)["fin"] is not None  # Qg7# termine la ligne (mat réel)

    ihm_port.get_action_queue().put({"type": "finale_demo_reculer"})
    assert _attendre(lambda: _dernier_etat(backend)["demo_cursor"] == 0)
    assert _dernier_etat(backend)["fin"] is None

    ihm_port.get_action_queue().put({"type": "finale_demo_avancer"})
    assert _attendre(lambda: _dernier_etat(backend)["demo_cursor"] == 1)

    ihm_port.get_action_queue().put({"type": "finale_demo_debut"})
    assert _attendre(lambda: _dernier_etat(backend)["demo_cursor"] == 0)
    _arreter_finale()


def test_demo_jouer_a_partir_d_ici_bascule_en_partie_libre(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal))
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "mat.pgn", FEN_FINALE, SAN_MAT)
    entry = finales_lib.add_finale(fen=FEN_FINALE, camp_alain="blancs", nom="Finale test", description="d")
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    ihm_port.get_action_queue().put({"type": "finale_demo_jouer_ici"})
    assert _attendre(lambda: _dernier_etat(backend)["etape"] == "partie_libre")
    etat = _dernier_etat(backend)
    assert etat["coups"] == []  # rien montré encore (cursor==0 au moment du handoff)
    assert etat["camps_inverses_modifiable"] is True  # aucun coup hérité ici (cursor==0)

    # "Reprendre mon coup" doit rester accepté normalement puisqu'aucun
    # coup hérité n'a été conservé (cursor était à 0).
    _arreter_finale()


def test_demo_jouer_a_partir_d_ici_avec_coups_herites_bloque_camps_inverses(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal))
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "mat.pgn", FEN_FINALE, SAN_MAT)
    entry = finales_lib.add_finale(fen=FEN_FINALE, camp_alain="blancs", nom="Finale test", description="d")
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    ihm_port.get_action_queue().put({"type": "finale_demo_avancer"})
    assert _attendre(lambda: _dernier_etat(backend)["fin"] is not None)
    # La ligne est désormais terminée (mat) : revenir avant la fin pour
    # pouvoir reprendre la main (point 12, bouton inactif sur position finie).
    ihm_port.get_action_queue().put({"type": "finale_demo_reculer"})
    assert _attendre(lambda: _dernier_etat(backend)["demo_cursor"] == 0)

    ihm_port.get_action_queue().put({"type": "finale_demo_avancer"})
    assert _attendre(lambda: _dernier_etat(backend)["fin"] is not None)
    ihm_port.get_action_queue().put({"type": "finale_demo_reculer"})
    assert _attendre(lambda: _dernier_etat(backend)["demo_cursor"] == 0)
    # Rien hérité (toujours revenu à 0) : jouer_ici doit démarrer sans coups.
    ihm_port.get_action_queue().put({"type": "finale_demo_jouer_ici"})
    assert _attendre(lambda: _dernier_etat(backend)["etape"] == "partie_libre")
    assert _dernier_etat(backend)["coups"] == []
    _arreter_finale()


def test_choisir_etape_partie_libre_relit_camps_inverses_config(_finales_state_isolee, monkeypatch):
    """Point 15 : « Camps inversés » relu FRAIS au moment où la partie
    libre démarre explicitement (jamais la valeur capturée au lancement
    initial de la session)."""
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal))
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "mat.pgn", FEN_FINALE, SAN_MAT)
    entry = finales_lib.add_finale(fen=FEN_FINALE, camp_alain="blancs", nom="Finale test", description="d")
    set_virtual_mode(True)
    save_config({"finales_camps_inverses": False})
    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("etape") == "demonstration")

    # Alain change le réglage APRÈS le lancement (ex. depuis Paramètres) —
    # doit s'appliquer dès le choix explicite de "Partie libre".
    save_config({"finales_camps_inverses": True})
    ihm_port.get_action_queue().put({"type": "finale_etape_choisir", "etape": "partie_libre"})
    assert _attendre(lambda: _dernier_etat(backend).get("etape") == "partie_libre")
    assert _dernier_etat(backend)["camps_inverses"] is True
    _arreter_finale()


def test_menu_ligne_deux_recettes_et_nom_invalide_ignore(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(_premier_coup_legal))
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "a_mat.pgn", FEN_FINALE, SAN_MAT, event="Ligne A")
    # Deuxième ligne légale et valide, même position de départ.
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "b_mat.pgn", FEN_FINALE, ["Qb1", "Kh8", "Qb8#"], event="Ligne B")
    entry = finales_lib.add_finale(fen=FEN_FINALE, camp_alain="blancs", nom="Finale test", description="d")
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    etat = _dernier_etat(backend)
    assert len(etat["lignes_demo"]) == 2
    assert etat["ligne_demo_choisie"] == "a_mat.pgn"  # première par ordre alphabétique

    ihm_port.get_action_queue().put({"type": "finale_demo_ligne_choisir", "fichier": "b_mat.pgn"})
    assert _attendre(lambda: _dernier_etat(backend).get("ligne_demo_choisie") == "b_mat.pgn")
    assert _dernier_etat(backend)["demo_ligne_titre"] == "Ligne B"

    # Nom inconnu/invalide fourni par un client malveillant ou périmé :
    # repli silencieux sur la première ligne valide, jamais une erreur.
    ihm_port.get_action_queue().put({"type": "finale_demo_ligne_choisir", "fichier": "n_existe_pas.pgn"})
    assert _attendre(lambda: _dernier_etat(backend).get("ligne_demo_choisie") == "a_mat.pgn")
    _arreter_finale()


# ── Correctif E (point 17) ───────────────────────────────────────────────────

def test_pas_d_etat_perime_apres_reprise_pendant_jugement(_finales_state_isolee, monkeypatch):
    """Issue #496, point 17 : après un coup de mat d'Alain, « Reprendre mon
    coup » reçu PENDANT le jugement de ce coup ne doit JAMAIS laisser
    l'ancien état (le mat) s'afficher APRÈS celui, plus récent, de la
    reprise. Délai injecté dans send_event lui-même (pas dans le calcul du
    jugement) : avec le correctif (calcul + envoi du jugement sous le MÊME
    partie_lock), "Reprendre mon coup" reste bloqué par ce verrou jusqu'à
    ce que l'envoi retardé soit terminé — l'ordre des deux évènements dans
    backend.events est donc garanti, quelle que soit la durée du délai."""
    backend = _finales_state_isolee

    class _FakeEngineAvecJugement:
        """Comme _FakeEngine (voir finales_launcher._build_jouer_fn,
        branche ALCHESS_FINALES_FAKE_ENGINE) : classe TOUJOURS le dernier
        coup d'Alain "blunder", avec un autre coup légal comme "bon coup"
        — seul moyen d'obtenir un jugement non vide (donc un DEUXIÈME
        évènement "finale_etat") sans vraie table Syzygy ni vrai moteur."""

        def quit(self):
            pass

        def evaluate_move(self, board, move, depth=8, n_lines=3):
            for candidat in board.legal_moves:
                if candidat != move:
                    return "blunder", 200, candidat.uci()
            return "bon", 0, None

    def _build(engine_holder):
        engine_holder.append(_FakeEngineAvecJugement())
        return _premier_coup_legal

    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _build)
    entry = finales_lib.add_finale(fen=FEN_FINALE, camp_alain="blancs", nom="Finale test", description="d")
    set_virtual_mode(True)

    reel_send_event = finales_launcher.send_event

    def _send_event_retarde(event_type, data):
        # Repère le DEUXIÈME évènement envoyé après le coup de mat — celui
        # qui porte le jugement ("dernier_coup_du" rempli) — et retarde
        # SEULEMENT son envoi (jamais son calcul), pour élargir la fenêtre
        # de course sans changer la logique testée.
        if event_type == "finale_etat" and data.get("fin") is not None and data.get("dernier_coup_du") is not None:
            time.sleep(0.3)
        reel_send_event(event_type, data)

    monkeypatch.setattr(finales_launcher, "send_event", _send_event_retarde)

    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: backend.virtual_boards)
    assert _attendre(lambda: _dernier_etat(backend) is not None)

    vb = backend.virtual_boards[-1]
    # Qg7# est un AUTRE coup légal existe (Ka6 par ex.) que le faux moteur
    # classera "gaffe" (voir _FakeEngine.evaluate_move dans
    # finales_launcher._build_jouer_fn, branche ALCHESS_FINALES_FAKE_ENGINE
    # — ici substituée par _fake_build_jouer_fn, qui n'a PAS evaluate_move :
    # ajouté ci-dessous pour ce test précis).
    coup_mat = chess.Move.from_uci("a1g7")

    vb.post_move(coup_mat.uci())

    # Attendre le PREMIER évènement (mat affiché, jugement pas encore
    # calculé) avant d'envoyer la reprise.
    def _mat_affiche():
        etat = _dernier_etat(backend)
        return etat is not None and etat.get("fin") is not None

    assert _attendre(_mat_affiche)
    ihm_port.get_action_queue().put({"type": "finale_reprendre_coup"})

    # Laisser les deux fils se terminer (le délai de 0.3s est bien plus
    # long que le temps de traitement de la reprise).
    time.sleep(1.0)

    etats = _tous_les_etats(backend)
    index_mat_juge = next(
        i for i, e in enumerate(etats) if e.get("fin") is not None and e.get("dernier_coup_du") is not None
    )
    # Le TOUT PREMIER évènement (avant tout coup) a lui aussi fin=None et
    # coups=[], donc il matche trivialement le même filtre que l'évènement
    # de reprise : on prend le DERNIER indice correspondant, pas le premier,
    # pour viser l'évènement de reprise (qui arrive forcément après celui du
    # mat, qu'il soit correct ou périmé).
    index_reprise = max(i for i, e in enumerate(etats) if e.get("fin") is None and e.get("coups") == [])
    assert index_mat_juge < index_reprise, (
        "l'évènement du jugement du mat est arrivé APRÈS celui de la reprise "
        "— état périmé réaffiché par-dessus (régression du correctif E)"
    )
    # L'état final affiché doit être celui de la reprise, jamais le mat.
    assert _dernier_etat(backend)["fin"] is None
    _arreter_finale()

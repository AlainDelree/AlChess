"""
nicsoft/core/game_manager_modes/finales.py — AlChess (issue #481, étape 2b)
Lanceur du mode Finales : écran de choix (deux listes "Finales"/"Mats",
nicsoft.modes.finales.finales.get_finales) et déroulement d'une partie
(PartieFinale, nicsoft/modes/finales/finale_partie.py — étape 2a, #466)
contre Stockfish pleine force, tables Syzygy comprises
(engine.uci_engine.finale_engine_options(), voir docs/contexte/finales.md).

Mode virtuel UNIQUEMENT pour l'instant (dossier de portage, point 7 du plan
de portage — l'échiquier physique vient en dernier) : launch_finale()
refuse de démarrer si le mode virtuel n'est pas actif, le dit clairement au
navigateur, et ne touche alors ni à PartieFinale ni au moteur.

Les coups d'Alain arrivent par le même chemin que les autres modes virtuels
(évènement SocketIO "virtual_move" -> VirtualBoard.post_move(), déjà câblé
de façon générique dans nicsoft/web/server.py::on_virtual_move — rien à
ajouter côté serveur pour ça) : ce module se contente d'attendre un coup
via VirtualBoard.await_move(), exactement comme
modes/exercices/exercices.py::_wait_human_move.
"""

import queue as _queue
import threading
import time

import chess

from nicsoft.core.ihm_port import (
    send_event, set_app_state, get_action, set_virtual_board,
    app_state_proxy as web_server,
)
from nicsoft.core.game_manager_modes.state import logger, get_virtual_mode, set_nl_inst_ref
from nicsoft.modes.finales.finales import get_finales, get_finale_by_id, fusionner_mats_fournis
from nicsoft.modes.finales.finale_partie import nouvelle_partie
from nicsoft.niclink.nl_exceptions import ExitNicLink

# Raison de fin propre à ce lanceur — jamais produite par
# finale_partie.etat_fin_partie() (qui ne décide que des fins "dures" :
# mat/pat/matériel insuffisant/répétition/75 coups) : Alain a accepté la
# nulle proposée par l'ordinateur au titre de la règle des 50 coups, jamais
# automatique ni réclamable par lui (voir finale_partie.py).
RAISON_NULLE_CINQUANTE_ACCEPTEE = "nulle_cinquante_acceptee"

# Fil de la partie de finale en cours — conservé pour que launch_finale()
# puisse toujours attendre l'arrêt complet de la précédente avant d'en
# démarrer une nouvelle (même procédé que labo.py::launch_labo).
_finale_thread = None
_finale_launch_lock = threading.Lock()

# Génération de session (même rôle que labo_session._labo_generation,
# #402) : une session qui termine en retard ne doit jamais écraser l'état
# d'une session plus récente déjà démarrée.
_finale_generation = 0
_finale_generation_lock = threading.Lock()


def _bump_finale_generation() -> int:
    global _finale_generation
    with _finale_generation_lock:
        _finale_generation += 1
        return _finale_generation


def _current_finale_generation() -> int:
    return _finale_generation


def launch_finales_menu() -> None:
    """Écran de choix (deux listes) — jamais de garde virtuel ici, simple
    consultation (même principe que "ouvertures"). fusionner_mats_fournis()
    (idempotent) n'avait jamais été branché avant cette issue : premier
    point d'entrée réel du mode Finales, voir dossier de portage."""
    from nicsoft.core.config_manager import load_config
    fusionner_mats_fournis()
    cfg = load_config()
    set_app_state("finales", {
        "finales": get_finales("finale"),
        "mats": get_finales("mat"),
        "hachures": cfg.get("finales_hachures", True),
    })


def _build_jouer_fn(engine_holder: list):
    """Construit jouer_fn(board) -> chess.Move|None à partir d'un moteur
    EngineManager pleine force (tables Syzygy comprises). `engine_holder`
    (liste à un seul élément) reçoit l'instance pour que l'appelant puisse
    la fermer à la fin de la partie. Fonction à part pour que les tests
    Python (nicsoft.tests.test_issue481_finales_wiring) la substituent et
    évitent de démarrer un vrai Stockfish.

    `ALCHESS_FINALES_FAKE_ENGINE=1` (même famille que ALCHESS_SKIP_BOARD/
    ALCHESS_SKIP_AUTO_ANALYSE, server.py/conftest.py) : utilisé par le seul
    test e2e de cette issue (nicsoft.tests.e2e.test_issue459_..., lancé en
    subprocess — un monkeypatch direct y est impossible) pour éviter de
    dépendre d'un vrai Stockfish installé sur la machine de test. Jamais
    positionnée hors tests."""
    import os
    if os.environ.get("ALCHESS_FINALES_FAKE_ENGINE") == "1":
        class _FakeEngine:
            def quit(self):
                pass
        engine_holder.append(_FakeEngine())

        def jouer_fn(board):
            moves = list(board.legal_moves)
            return moves[0] if moves else None
        return jouer_fn

    from nicsoft.engine.engine_manager import EngineManager, find_stockfish
    from nicsoft.engine.uci_engine import finale_engine_options
    from nicsoft.core.config_manager import validated_engine_path, load_config

    engine_path = validated_engine_path(load_config()) or find_stockfish() or "stockfish"
    engine = EngineManager(engine_path, analyse_active=False, engine_options=finale_engine_options())
    engine_holder.append(engine)

    def jouer_fn(board):
        return engine.get_move_full_strength(board, think_time=1.0)

    return jouer_fn


def launch_finale(action: dict) -> None:
    """Démarre une partie de finale — action = {"id": ..., "camps_inverses": bool}.
    Garde-fou (#481) : refuse de lancer quoi que ce soit (ni PartieFinale,
    ni moteur) si le mode virtuel n'est pas actif, et le dit clairement au
    navigateur — l'échiquier physique n'est pas encore pris en charge
    (voir docstring de module et docs/contexte/finales.md)."""
    global _finale_thread
    with _finale_launch_lock:
        if not get_virtual_mode():
            logger.warning(
                "[FINALES] Lancement refusé : mode virtuel requis (échiquier "
                "physique pas encore pris en charge par ce mode)."
            )
            send_event("finale_erreur", {"message_key": "finales.erreur.echiquier_physique"})
            return

        entree = get_finale_by_id(action.get("id", ""))
        if entree is None:
            send_event("finale_erreur", {"message_key": "finales.erreur.introuvable"})
            return

        while True:
            try:
                web_server.action_queue.get_nowait()
            except _queue.Empty:
                break  # queue vidée — fin normale du drain avant de démarrer la session

        if _finale_thread is not None and _finale_thread.is_alive():
            _finale_thread.join(timeout=3.0)

        generation = _bump_finale_generation()
        logger.info("[FINALES] Démarrage demandé (id=%s, génération=%d)", entree.get("id"), generation)

        set_app_state("finale_playing", {
            "nom":       entree.get("nom", ""),
            "categorie": entree.get("categorie", "finale"),
        })
        _finale_thread = threading.Thread(
            target=_run_finale,
            args=(entree, bool(action.get("camps_inverses", False)), generation),
            daemon=True, name="finale_session",
        )
        _finale_thread.start()


def _handle_finale_action(partie, vb, action: dict, back_requested: threading.Event) -> None:
    """Traite une action reçue pendant l'attente du coup d'Alain (fil
    `_actions_watcher` ci-dessous) — toujours suivie d'un réveil de
    `vb.await_move()` via `kill_switch` pour que la boucle principale
    relise l'état à jour sans délai."""
    atype = action.get("type", "")
    if atype == "back_menu":
        back_requested.set()
    elif atype == "finale_reprendre_coup":
        if partie.reprendre_mon_coup():
            send_event("finale_etat", partie.etat())
    elif atype == "finale_accepter_nulle":
        # Jamais automatique ni réclamable par Alain (voir finale_partie.py) :
        # seulement si l'ordinateur est bien le camp qui défend ET propose
        # actuellement la nulle — un clic tardif (signal déjà retombé, ex.
        # après "Reprendre mon coup") reste sans effet.
        if partie.cinquante_coups and partie.cinquante_coups.get("qui_defend") == "ordinateur":
            partie.fin = {"gagnant": None, "raison": RAISON_NULLE_CINQUANTE_ACCEPTEE}
            send_event("finale_etat", partie.etat())
    vb.kill_switch.set()


def _run_finale(entree: dict, camps_inverses: bool, generation: int) -> None:
    from nicsoft.niclink.virtual_board import VirtualBoard

    engine_holder: list = []
    try:
        jouer_fn = _build_jouer_fn(engine_holder)
    except Exception as e:
        logger.error("[FINALES] Moteur indisponible : %s", e)
        send_event("finale_erreur", {"message_key": "finales.erreur.moteur"})
        if generation == _current_finale_generation():
            web_server._app_state = "menu"
            set_app_state("menu")
        return

    partie = nouvelle_partie(entree, camps_inverses, jouer_fn)
    vb = VirtualBoard()
    set_virtual_board(vb)
    set_nl_inst_ref(vb)

    send_event("finale_etat", partie.etat())

    back_requested = threading.Event()

    def _actions_watcher():
        while not back_requested.is_set():
            action = get_action(timeout=0.3)
            if action is None:
                continue
            _handle_finale_action(partie, vb, action, back_requested)

    watcher = threading.Thread(target=_actions_watcher, daemon=True, name="finale_actions_watcher")
    watcher.start()

    while not back_requested.is_set() and generation == _current_finale_generation():
        if partie.fin is not None:
            # Fin de partie affichée côté écran — plus rien à attendre que
            # le retour au menu (traité par _actions_watcher ci-dessus).
            time.sleep(0.1)
            continue
        vb.game_board = partie.board.copy()
        vb.kill_switch.clear()
        try:
            uci = vb.await_move()
        except ExitNicLink:
            continue  # réveillé par _actions_watcher (reprendre/nulle/back_menu)
        if back_requested.is_set():
            break
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            continue
        if move not in partie.board.legal_moves:
            continue
        partie.jouer_coup_alain(move)
        send_event("finale_etat", partie.etat())

    back_requested.set()
    vb.kill_switch.set()
    watcher.join(timeout=1.0)

    if engine_holder:
        try:
            engine_holder[0].quit()
        except Exception as e:
            logger.warning("[FINALES] Fermeture moteur échouée : %s", e)
    set_virtual_board(None)
    set_nl_inst_ref(None)

    if generation == _current_finale_generation():
        web_server._app_state = "menu"
        set_app_state("menu")
        logger.info("[FINALES] Session terminée (génération=%d)", generation)
    else:
        logger.info(
            "[FINALES] Session terminée en retard, supplantée par une "
            "génération plus récente — état laissé intact (génération=%d)", generation,
        )

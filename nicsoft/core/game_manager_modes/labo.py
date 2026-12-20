"""
nicsoft/core/game_manager_modes/labo.py — NicLink
Lanceur du mode labo (analyse libre Stockfish), extrait de l'ancien
nicsoft/core/game_manager.py (issue #278). La boucle d'actions de la
session elle-même vit dans labo_session.py (module voisin) — ce fichier-ci
se limite au démarrage (connexion échiquier, poll FEN hors session) et à
la construction d'une LaboSession.
"""

import time
import threading
import queue as _queue

from nicsoft.config import DATA_DIR
from nicsoft.core.config_manager import validated_engine_path
from nicsoft.engine.engine_manager import RODENT_ELO_DEFAUT, RODENT_PERSONALITY_DEFAUT
from nicsoft.core.board_adapter import create_board
from nicsoft.core.ihm_port import (
    send_event, set_app_state, set_virtual_board, app_state_proxy as web_server,
)
from nicsoft.core.game_manager_modes.state import logger, get_virtual_mode, set_nl_inst_ref
from nicsoft.core.game_manager_modes.labo_session import (
    _run_labo_session, _copy_cancel, _bump_labo_generation,
)

# Fils de la session labo en cours (issue #402) : conservés pour que
# launch_labo() puisse TOUJOURS attendre l'arrêt complet de la session
# précédente avant de démarrer la suivante (même procédé que
# exercices.py::start_exercice/start_drill) — sans cette attente, le
# nouveau _run_labo_session pouvait récupérer la référence d'échiquier
# laissée par l'ancienne session (déjà déconnectée) au lieu du nouveau
# plateau, le temps que celui-ci se connecte réellement.
_labo_session_thread = None
_labo_poll_thread    = None
_labo_launch_lock     = threading.Lock()


# ── Labo ───────────────────────────────────────────────────────────────────────
def launch_labo():
    global _labo_session_thread, _labo_poll_thread
    with _labo_launch_lock:
        _copy_cancel.set()
        while True:
            try:
                web_server.action_queue.get_nowait()
            except _queue.Empty:
                break  # queue vidée — fin normale du drain avant de démarrer la session

        for t in (_labo_session_thread, _labo_poll_thread):
            if t is not None and t.is_alive():
                t.join(timeout=3.0)
                if t.is_alive():
                    logger.warning(
                        "[LABO] Session précédente (%s) encore active après 3s — "
                        "démarrage de la nouvelle session quand même", t.name,
                    )
        # Défensif : garantit un état propre même si l'ancienne session n'a
        # pas eu le temps de nettoyer elle-même _nl_inst_ref ci-dessus
        # (délai dépassé) — immédiatement réécrit ci-dessous (virtuel) ou
        # par _poll_board_fen_labo une fois le plateau physique connecté.
        set_nl_inst_ref(None)

        virtual    = get_virtual_mode()
        generation = _bump_labo_generation()
        logger.info("[LABO] Démarrage demandé (virtuel=%s, génération=%d)", virtual, generation)

        web_server._app_state = "labo"
        set_app_state("labo")
        if virtual:
            from nicsoft.niclink.virtual_board import VirtualBoard
            vb = VirtualBoard()
            set_virtual_board(vb)
            set_nl_inst_ref(vb)
            _labo_poll_thread    = None
            _labo_session_thread = threading.Thread(
                target=_run_labo_session, args=(generation,), daemon=True, name="labo_session")
            _labo_session_thread.start()
        else:
            _labo_poll_thread = threading.Thread(
                target=_poll_board_fen_labo, daemon=True, name="labo_poll")
            _labo_poll_thread.start()
            _labo_session_thread = threading.Thread(
                target=_run_labo_session, args=(generation,), daemon=True, name="labo_session")
            _labo_session_thread.start()


def _poll_board_fen_labo():
    nl = None
    t_start = time.time()
    try:
        nl = create_board(virtual=False, logger_name="NL_labo_poll")
        set_nl_inst_ref(nl)
        logger.info("[LABO POLL] Échiquier physique connecté")
        while web_server._app_state == "labo":
            try:
                raw = nl.get_fen()
                fen = raw.strip().split()[0] if raw else ""
                if fen:
                    send_event("board_fen_update", {"fen": fen})
            except Exception as e:
                logger.debug(f"[LABO POLL] Lecture FEN échouée : {e}")
            time.sleep(0.3)
    except SystemExit as e:
        # create_board(virtual=False) lève SystemExit (driver.py) en cas
        # d'échec de connexion — pas une Exception normale (issue #446) :
        # sans cette branche dédiée, le fil mourrait sans journalisation
        # cohérente avec le cas Exception ci-dessous. `nl` reste None,
        # donc _run_labo_session (labo_session.py) détecte l'absence après
        # son délai d'attente et affiche déjà son propre message à
        # l'utilisateur — rien d'autre à faire ici.
        logger.error(f"[LABO POLL] Erreur : {e}")
    except Exception as e:
        logger.error(f"[LABO POLL] Erreur : {e}")
    finally:
        if nl:
            # Filet de sécurité : _run_labo_session (labo_session.py) ferme déjà nl
            # à la fin normale d'une session (retour menu ou abandon) — disconnect()
            # est sans effet si déjà appelé. Reste nécessaire si la session n'a
            # jamais démarré (ex. échec de _make_labo_session) : sans ce filet, le
            # fil de lecture USB resterait orphelin pour la session suivante.
            try: nl.disconnect()
            except Exception as e:
                logger.warning(f"[LABO POLL] Déconnexion échiquier échouée : {e}")
        logger.info("[LABO POLL] Fil de lecture terminé (durée=%.2fs)", time.time() - t_start)


def _make_labo_session(nl_inst, config: dict):
    from nicsoft.modes.labo.labo import LaboSession
    from nicsoft.engine.engine_manager import find_stockfish
    engine_path = ""
    try:
        import json
        cfg_path = DATA_DIR / "config.json"
        if cfg_path.exists():
            with open(cfg_path) as f:
                cfg = json.load(f)
            engine_path = validated_engine_path(cfg)
    except Exception as e:
        logger.debug(f"[LABO] Lecture config.json échouée, fallback find_stockfish() : {e}")
    if not engine_path:
        engine_path = find_stockfish() or "stockfish"

    human        = config.get("human_color", "white")
    engine_color = "black" if human == "white" else "white"

    return LaboSession(
        nl_inst,
        engine_color   = engine_color,
        engine_elo     = config.get("engine_elo", 1500),
        analyse_active = config.get("analyse", True),
        engine_path    = engine_path,
        engine_type    = config.get("engine_type", "stockfish"),
        maia_elo       = config.get("maia_elo", 1500),
        rodent_elo     = config.get("rodent_elo", RODENT_ELO_DEFAUT),
        rodent_personality = config.get("rodent_personality", RODENT_PERSONALITY_DEFAUT),
    )

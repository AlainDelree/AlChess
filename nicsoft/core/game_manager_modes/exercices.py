"""
nicsoft/core/game_manager_modes/exercices.py — NicLink
Lanceurs des modes exercices et drill (entraînement ouvertures), extraits
de l'ancien nicsoft/core/game_manager.py (issue #278).

L'état de session (_exercice_running, _ex_thread, _exercice_session,
_exercice_lock) est propre à ce mode et ne quitte jamais ce module.
"""

import threading

from nicsoft.config import DATA_DIR
from nicsoft.core.config_manager import validated_engine_path
from nicsoft.engine.engine_manager import RODENT_ELO_DEFAUT, RODENT_PERSONALITY_DEFAUT
from nicsoft.core.board_adapter import create_board
from nicsoft.core.ihm_port import (
    send_event, set_app_state, set_virtual_board, app_state_proxy as web_server,
)
from nicsoft.core.game_manager_modes.state import logger, get_virtual_mode, set_nl_inst_ref

# ── État propre au mode exercices/drill ─────────────────────────────────────────
_exercice_running = False
_ex_thread        = None
_exercice_session = 0
_exercice_lock    = threading.Lock()

# Courbe des erreurs de la séance de Drill en cours (ou de la dernière
# terminée, issue #541) — UNIQUEMENT en mémoire, jamais écrite sur disque :
# remise à zéro au lancement du Drill suivant (_run_drill ci-dessous),
# alimentée en direct par DrillSession via le callback on_curve_point (suit
# donc la séance en cours sans relecture), lue par server.py (on_exercice_
# drill_curve_get) pour l'écran Drill en cours ET « Mes statistiques ».
_drill_curve: list[dict] = []


def _record_drill_curve_point(point: dict) -> None:
    _drill_curve.append(point)


def get_drill_curve() -> list[dict]:
    return list(_drill_curve)


# Détail par ligne de la même séance (issue #542) — même durée de vie et
# même remise à zéro que _drill_curve ci-dessus (à CHAQUE lancement de
# Drill, voir _run_drill), mais accumulée à part : un point par ligne
# COMPTÉE terminée, {"key": source de la ligne, "flawless": bool}, dans
# l'ordre réel des passages de la séance — jamais la ligne en cours. Permet
# de reconstituer, par ligne, à quels passages (numérotés DANS cette ligne)
# elle a été ratée, sans changer la courbe elle-même.
_drill_line_points: list[dict] = []


def _record_drill_line_point(point: dict) -> None:
    _drill_line_points.append(point)


def get_drill_line_points() -> list[dict]:
    return list(_drill_line_points)


# ── Mode exercices ─────────────────────────────────────────────────────────────
def _exercices_menu_payload() -> dict:
    """Payload envoyé à chaque (ré)affichage de l'écran de sélection
    Exercices — inclut les statistiques déjà enregistrées (issue #442),
    pour les indications sur les cartes de l'onglet ★ Mes lignes, ainsi
    que les 2 réglages de priorité du Drill (drill_prioritize_missed/_new,
    data/config.json, issue #478 — remplacent l'ancien localStorage, lié
    au port qui peut changer d'un lancement d'AlChess à l'autre)."""
    from nicsoft.core.config_manager import load_config
    from nicsoft.modes.exercices.exercices import get_ouvertures, get_mes_lignes
    from nicsoft.modes.exercices import stats as ex_stats
    mes_lignes = get_mes_lignes()
    cfg = load_config()
    return {
        "ouvertures":  get_ouvertures(),
        "mes_lignes":  mes_lignes,
        "ligne_stats": ex_stats.lignes_summary_map(mes_lignes),
        "drill_prioritize_missed": bool(cfg.get("drill_prioritize_missed", False)),
        "drill_prioritize_new":    bool(cfg.get("drill_prioritize_new", False)),
    }


def launch_exercices():
    web_server._app_state = "exercices"
    set_app_state("exercices", _exercices_menu_payload())


def start_exercice(config: dict) -> None:
    global _ex_thread, _exercice_running
    if _ex_thread and _ex_thread.is_alive():
        _ex_thread.join(timeout=3.0)
        if _ex_thread.is_alive():
            logger.warning("[EXERCICE] Thread précédent encore vivant après join — force reset")
            _exercice_running = False
    _ex_thread = threading.Thread(target=_run_exercice, args=(config,), daemon=True)
    _ex_thread.start()


def start_drill(config: dict) -> None:
    global _ex_thread
    if _ex_thread and _ex_thread.is_alive():
        _ex_thread.join(timeout=3.0)
    _ex_thread = threading.Thread(target=_run_drill, args=(config,), daemon=True)
    _ex_thread.start()


def _run_exercice(config: dict) -> None:
    global _exercice_running, _exercice_session
    with _exercice_lock:
        if _exercice_running:
            return
        _exercice_running = True
        _exercice_session += 1
        my_session = _exercice_session

    from nicsoft.modes.exercices.exercices import ExerciceSession, OUVERTURES, get_mes_lignes

    ouverture_id = config.get("ouverture_id", "")
    ouverture = next((o for o in OUVERTURES if o["id"] == ouverture_id), None)
    if ouverture is None:
        ouverture = next((o for o in get_mes_lignes() if o["id"] == ouverture_id), None)
    if not ouverture:
        send_event("board_error", {"message": f"Ouverture '{ouverture_id}' introuvable."})
        _exercice_running = False
        return

    human_color = config.get("human_color", "white")
    variete     = int(config.get("variete", 3))
    nl_inst     = None
    engine      = None

    try:
        virtual_mode = get_virtual_mode()
        try:
            nl_inst = create_board(virtual=virtual_mode, logger_name="NicLink_exercice")
        except (Exception, SystemExit) as e:
            # Même garde-fou que labo.py (issue #400) : jamais de SystemExit
            # (driver.py, échec de connexion physique) qui remonte non
            # intercepté — bascule automatique en virtuel, que virtual_mode
            # ait été correctement positionné ou non (issue #446).
            logger.info(f"[EXERCICE] Échiquier physique indisponible, bascule en mode virtuel : {e}")
            nl_inst = create_board(virtual=True, logger_name="NicLink_exercice")
            virtual_mode = True
        if virtual_mode:
            set_virtual_board(nl_inst)
            logger.info("VirtualBoard OK — Exercice")
        else:
            logger.info("NicLink OK — Exercice ouverture")

        set_nl_inst_ref(nl_inst)

        web_server._app_state = "exercice_running"
        set_app_state("exercice_running")

        send_event("exercice_init", {
            "ouverture":   ouverture,
            "human_color": human_color,
            "variete":     variete,
        })

        session = ExerciceSession(nl_inst, ouverture, human_color, variete)

        try:
            from nicsoft.engine.engine_manager import EngineManager, find_stockfish
            import json
            cfg_path    = DATA_DIR / "config.json"
            engine_elo  = 1500
            engine_path = ""
            if cfg_path.exists():
                with open(cfg_path, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                engine_elo  = cfg.get("engine_elo", 1500)
                engine_path = validated_engine_path(cfg)
            if not engine_path:
                engine_path = find_stockfish() or "stockfish"
            engine = EngineManager(engine_path, engine_elo=engine_elo, analyse_active=False)
            session._engine = engine
        except Exception as e:
            logger.warning(f"[EXERCICE] Moteur non disponible pour mode libre : {e}")

        if virtual_mode:
            nl_inst.game_board = session.board.copy()

        session.run()

    except Exception as e:
        logger.error(f"[EXERCICE] Erreur : {e}")
        import traceback; traceback.print_exc()
        send_event("board_error", {"message": "Échiquier non détecté."})
    finally:
        with _exercice_lock:
            _exercice_running = False
        set_virtual_board(None)
        if engine:
            try: engine.quit()
            except Exception as e:
                logger.warning(f"[EXERCICE] Fermeture du moteur échouée (processus potentiellement orphelin) : {e}")
        if nl_inst:
            try: nl_inst.turn_off_all_leds()
            except ValueError: pass  # extinction LED best-effort — task_done() de la queue LED
            # peut être appelé en trop par une course avec le worker LED (driver.py), sans
            # conséquence fonctionnelle (voir Queue.task_done())
            try: nl_inst.disconnect()
            except Exception as e:
                logger.warning(f"[EXERCICE] Déconnexion échiquier échouée : {e}")
            # Libère la référence globale (issue #402) — un mode suivant
            # (ex. labo, qui l'utilise comme signal d'échiquier prêt) ne doit
            # jamais la trouver pointée sur un échiquier déjà déconnecté.
            set_nl_inst_ref(None)
        if my_session == _exercice_session and web_server._app_state not in ("menu", "exercices"):
            web_server._app_state = "exercices"
            set_app_state("exercices", _exercices_menu_payload())


def _run_drill(config: dict) -> None:
    global _exercice_running, _exercice_session, _drill_curve, _drill_line_points
    with _exercice_lock:
        if _exercice_running:
            return
        _exercice_running = True
        _exercice_session += 1
        my_session = _exercice_session

    from nicsoft.modes.exercices.exercices import DrillSession, get_mes_lignes

    ligne_ids   = config.get("ligne_ids", [])
    human_color = config.get("human_color", "white")
    prioritize_missed = bool(config.get("prioritize_missed", False))
    prioritize_new    = bool(config.get("prioritize_new", False))
    lignes      = [l for l in get_mes_lignes() if l["id"] in ligne_ids]

    if not lignes:
        send_event("board_error", {"message": "Aucune ligne sélectionnée."})
        _exercice_running = False
        return

    nl_inst = None
    engine  = None

    try:
        virtual_mode = get_virtual_mode()
        try:
            nl_inst = create_board(virtual=virtual_mode, logger_name="NicLink_drill")
        except (Exception, SystemExit) as e:
            # Même garde-fou que labo.py (issue #400) : jamais de SystemExit
            # (driver.py, échec de connexion physique) qui remonte non
            # intercepté — bascule automatique en virtuel, que virtual_mode
            # ait été correctement positionné ou non (issue #446).
            logger.info(f"[DRILL] Échiquier physique indisponible, bascule en mode virtuel : {e}")
            nl_inst = create_board(virtual=True, logger_name="NicLink_drill")
            virtual_mode = True
        if virtual_mode:
            set_virtual_board(nl_inst)

        set_nl_inst_ref(nl_inst)

        web_server._app_state = "exercice_running"
        set_app_state("exercice_running")

        from nicsoft.modes.exercices.exercices import (
            common_init_moves, drill_groupe_unique, drill_sousgroupe_unique,
        )
        init = common_init_moves(lignes)

        # Issue #541 : nouvelle séance de Drill → la courbe des erreurs
        # précédente (consultable jusqu'ici) est remplacée, jamais fusionnée.
        # Issue #542 : le détail par ligne suit la même règle.
        _drill_curve = []
        _drill_line_points = []
        session = DrillSession(nl_inst, lignes, human_color,
                                prioritize_missed=prioritize_missed, prioritize_new=prioritize_new,
                                on_curve_point=_record_drill_curve_point,
                                on_line_point=_record_drill_line_point)
        # Issue #499 : tire la toute première ligne et pose son camp
        # MAINTENANT, AVANT "exercice_init" — sinon cet évènement annoncerait
        # le camp par défaut, corrigé une fraction de seconde plus tard par
        # "exercice_wait_position" (flash de l'ancien sens de l'échiquier).
        session.prime_first_line()

        ouverture_synth = {
            "id": "drill_multi", "nom": f"Drill ({len(lignes)} lignes)",
            "init": init, "camp_suggere": session.human_color_str,
            # Issue #441 : champs structurés pour que le client construise un
            # titre traduit (fr/en/de) — jamais le français codé en dur ci-dessus.
            "drill_lignes": len(lignes), "drill_groupe": drill_groupe_unique(lignes),
            # Issue #517 : nom du sous-groupe commun (None si absent/mélangé),
            # ajouté par le client après celui du groupe dans le titre du Drill.
            "drill_sousgroupe": drill_sousgroupe_unique(lignes),
        }

        send_event("exercice_init", {
            "ouverture":   ouverture_synth,
            # Issue #499 : camp de la ligne tirée par prime_first_line()
            # ci-dessus — plus le camp par défaut unique de toute la session
            # (une sélection mixte Blancs/Noirs n'en a plus un seul).
            "human_color": session.human_color_str,
            "variete":     len(lignes),
            # Compteurs du Drill (issue #519) — à zéro au tout début, mis à
            # jour ensuite par exercice_end_of_line (DrillSession._drill_progress).
            "drill_progress": session._drill_progress(),
        })

        try:
            from nicsoft.engine.engine_manager import EngineManager, find_stockfish
            import json
            cfg_path    = DATA_DIR / "config.json"
            engine_elo  = 1500
            engine_path = find_stockfish() or "stockfish"
            if cfg_path.exists():
                cfg = json.loads(cfg_path.read_text())
                engine_path = validated_engine_path(cfg, default=engine_path)
                engine_elo  = cfg.get("engine_elo", engine_elo)
            engine = EngineManager(engine_path, engine_elo=engine_elo, analyse_active=False)
            session._engine = engine
        except Exception as e:
            logger.warning(f"[DRILL] Moteur non chargé : {e}")

        nl_inst.game_board = session.board.copy()
        session.run()

    except Exception as e:
        logger.error(f"[DRILL] Erreur : {e}")
        send_event("board_error", {"message": "Échiquier non détecté."})
    finally:
        with _exercice_lock:
            _exercice_running = False
        set_virtual_board(None)
        if engine:
            try: engine.quit()
            except Exception as e:
                logger.warning(f"[DRILL] Fermeture du moteur échouée (processus potentiellement orphelin) : {e}")
        if nl_inst:
            try: nl_inst.turn_off_all_leds()
            except ValueError: pass  # extinction LED best-effort — task_done() de la queue LED
            # peut être appelé en trop par une course avec le worker LED (driver.py), sans
            # conséquence fonctionnelle (voir Queue.task_done())
            try: nl_inst.disconnect()
            except Exception as e:
                logger.warning(f"[DRILL] Déconnexion échiquier échouée : {e}")
            # Libère la référence globale (issue #402) — un mode suivant
            # (ex. labo, qui l'utilise comme signal d'échiquier prêt) ne doit
            # jamais la trouver pointée sur un échiquier déjà déconnecté.
            set_nl_inst_ref(None)
        if my_session == _exercice_session and web_server._app_state not in ("menu", "exercices"):
            web_server._app_state = "exercices"
            set_app_state("exercices", _exercices_menu_payload())

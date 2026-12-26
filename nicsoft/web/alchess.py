"""
nicsoft/web/__main__.py — Point d'entrée principal NicLink.
"""
import os
import time
import sys
import subprocess
import threading
import webbrowser
import socket
import signal
import atexit
import logging
from datetime import datetime
from nicsoft.config import APP_DIR, LOGS_DIR
from nicsoft.platform_utils import stop_modem_manager, start_modem_manager
from nicsoft.web.server import start_server, set_app_state, get_menu_action, send_event, set_virtual_board
from nicsoft.web import server as web_server
from nicsoft.web import single_instance
import nicsoft.core.game_manager as gm
from nicsoft.core.board_adapter import create_board
from nicsoft.core import ihm_port
from nicsoft.engine.board_utils import pgn_moves_played


class _WebBackend:
    """
    Implémentation concrète du port neutre nicsoft.core.ihm_port, branchée
    sur le serveur Flask-SocketIO (règle ARC-001 — voir ihm_port.py).
    _check_board_at_startup est résolu par son nom au moment de l'appel :
    il n'est défini qu'au bas de ce module, après cette classe.
    """

    def send_event(self, event_type, data):
        web_server.send_event(event_type, data)

    def emit(self, event_type, data):
        web_server.socketio.emit(event_type, data)

    def set_history(self, history, history_fen):
        web_server.set_history(history, history_fen)

    def get_history(self):
        return web_server.get_history()

    def get_init_data(self):
        return web_server.get_init_data()

    def get_action(self, timeout=0.0):
        return web_server.get_action(timeout)

    def set_app_state(self, state, data=None):
        web_server.set_app_state(state, data)

    def get_menu_action(self, timeout=1.0):
        return web_server.get_menu_action(timeout)

    def set_virtual_board(self, vb):
        web_server.set_virtual_board(vb)

    @property
    def action_queue(self):
        return web_server.action_queue

    def get_app_state(self):
        return web_server._app_state

    def set_raw_app_state(self, state):
        web_server._app_state = state

    def check_board_at_startup(self):
        _check_board_at_startup()

    def check_board_presence_silent(self):
        _check_board_presence_silent()


ihm_port.register_backend(_WebBackend())

# ── Logger timing ─────────────────────────────────────────────────────────────
# Activer avec : NICLINK_LOG=DEBUG python -m nicsoft.web
_timing_logger = logging.getLogger("niclink.timing")
logger = logging.getLogger("niclink")

LOG_FILE = LOGS_DIR / "niclink.log"

def _setup_logging():
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

    from logging.handlers import RotatingFileHandler
    file_handler = RotatingFileHandler(
        str(LOG_FILE), maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setLevel(logging.WARNING)
    file_handler.setFormatter(logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    ))

    root_logger = logging.getLogger()
    root_logger.addHandler(file_handler)
    root_logger.setLevel(logging.WARNING)

    # python-chess relaie la sortie stderr des moteurs UCI (lc0/Maia, Stockfish...)
    # en WARNING sur le logger "chess.engine" — ce sont des bannières de démarrage
    # normales (version, backend, poids chargés...), pas de vrais avertissements.
    # Les échecs réels de démarrage/arrêt des moteurs sont déjà journalisés par
    # engine_manager.py via le logger "niclink" (cf. issue #265).
    logging.getLogger("chess.engine").setLevel(logging.ERROR)

    # Lignes d'information du mode Lichess (lancement, position confirmée,
    # partie créée, coups envoyés/reçus, nulle, fin, PGN, échiquier libéré)
    # visibles dans le journal sans activer NICLINK_LOG=DEBUG (issue #311,
    # point 5) — jamais le jeton, qui n'est de toute façon jamais journalisé
    # (voir modes/lichess/errors.py). Les autres loggers restent au niveau
    # WARNING du root_logger ci-dessus : seul "niclink.lichess" reçoit un
    # niveau explicite, donc seul lui franchit le file_handler abaissé.
    logging.getLogger("niclink.lichess").setLevel(logging.INFO)
    # Détail de chaque ouverture/fermeture USB (heure, appelant, succès ou
    # échec) — déjà journalisé en INFO par hid_backend.py mais invisible
    # jusqu'ici car ce logger restait au niveau WARNING du root. Nécessaire
    # pour diagnostiquer un échec "échiquier non détecté" lors d'une relance
    # rapide après un retour au menu (issue #317, point 2).
    logging.getLogger("nicsoft.niclink.hid_backend").setLevel(logging.INFO)
    file_handler.setLevel(logging.INFO)

    # Effet de bord introduit par l'abaissement ci-dessus (issue #312) :
    # Werkzeug (werkzeug._internal._log) n'ajoute son propre handler console
    # que s'il ne trouve, en remontant de son logger "werkzeug" vers ses
    # parents, AUCUN handler dont l'attribut .level numérique couvre déjà son
    # niveau — un test purement numérique, sans simulation des filtres. Le
    # file_handler du root logger étant désormais à INFO, ce test est
    # satisfait à tort et Werkzeug n'affiche plus "Running on http://...",
    # l'avertissement serveur de développement ni "Press CTRL+C to quit" —
    # déjà en usage interactif (pas seulement en sortie redirigée, confirmé
    # par un test sous pseudo-terminal). On attache donc explicitement un
    # handler console à "werkzeug" pour garantir ces lignes quel que soit
    # l'état des autres handlers.
    werkzeug_logger = logging.getLogger("werkzeug")
    werkzeug_console = logging.StreamHandler()
    werkzeug_console.setFormatter(logging.Formatter("%(message)s"))
    werkzeug_logger.addHandler(werkzeug_console)
    werkzeug_logger.setLevel(logging.INFO)

    import sys, traceback
    def _excepthook(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logging.getLogger("niclink.crash").critical(
            "Exception non gérée",
            exc_info=(exc_type, exc_value, exc_tb)
        )
        sys.__excepthook__(exc_type, exc_value, exc_tb)
    sys.excepthook = _excepthook

    def _thread_excepthook(args):
        """Filet de sécurité générique (issue #445) — dernier recours pour
        toute exception non prévue qui s'échappe d'un fil daemon (boucle
        d'actions d'un mode de jeu, ex. game_manager_modes/labo_session.py
        ::_run_labo_session() dont la boucle d'actions n'a, elle, aucun
        try/except englobant) sans avoir été interceptée par le try/except
        de plus haut niveau de ce mode. Sans ce filet, threading.excepthook
        par défaut l'affiche sur stderr puis laisse le fil mourir en
        silence côté UI — l'écran reste figé sans explication. SystemExit
        exclu : signal de contrôle de flux délibéré (driver.py, "board
        connection error"), pas un crash — comportement par défaut de
        threading.excepthook déjà préservé pour lui (voir
        docs/contexte/architecture.md)."""
        if args.exc_type is SystemExit:
            return
        logging.getLogger("niclink.crash").critical(
            "Exception non gérée dans le fil \"%s\"",
            args.thread.name if args.thread else "?",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
        )
        try:
            web_server.send_event("unexpected_error", {"message_key": "toast.erreur_inattendue"})
        except Exception:
            pass  # best-effort — ne jamais faire planter le hook lui-même
    threading.excepthook = _thread_excepthook

    level = os.environ.get("NICLINK_LOG", "").upper()
    if level == "DEBUG":
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        _timing_logger.addHandler(handler)
        _timing_logger.setLevel(logging.DEBUG)
        _timing_logger.propagate = False
        print("[LOG] Mode DEBUG activé — timings visibles")
    else:
        _timing_logger.setLevel(logging.CRITICAL)

    debug_tag = " [DEBUG]" if level == "DEBUG" else ""
    marker = f"\n{'='*60}\n=== DÉMARRAGE{debug_tag} — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ===\n{'='*60}\n"
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(marker)
    logging.getLogger("niclink").info(f"NicLink démarré — log: {LOG_FILE}")


def _stop_modem_manager():
    """N'arrête jamais ModemManager lors d'un lancement sans échiquier
    (ALCHESS_SKIP_BOARD=1, ex. tests de bout en bout) — un tel lancement n'a
    aucune raison de toucher à un service système."""
    if os.environ.get("ALCHESS_SKIP_BOARD") == "1":
        return
    stop_modem_manager()


def _start_modem_manager():
    """Symétrique de _stop_modem_manager : ne relance pas non plus
    ModemManager en l'absence d'échiquier, puisqu'il n'a jamais été arrêté."""
    if os.environ.get("ALCHESS_SKIP_BOARD") == "1":
        return
    start_modem_manager()


_modem_restart_lock = threading.Lock()
_modem_restarted = False


def _ensure_modem_manager_restarted():
    """Relance ModemManager une seule fois, quel que soit le chemin de
    sortie du processus (quitter, Ctrl+C, signal de terminaison, arrêt
    normal de l'interpréteur) — le verrou+drapeau évite une double relance
    quand plusieurs de ces chemins s'exécutent pour la même sortie (ex. le
    sys.exit() d'un handler de signal déclenche aussi les callbacks atexit).
    Limite connue, non contournable : un arrêt brutal (SIGKILL/kill -9,
    coupure d'alimentation) ne peut être intercepté par aucun code Python —
    le service reste alors arrêté jusqu'au prochain lancement normal de
    l'application."""
    global _modem_restarted
    with _modem_restart_lock:
        if _modem_restarted:
            return
        _modem_restarted = True
    _start_modem_manager()


_exit_lock = threading.Lock()
_exit_in_progress = False

# Marge large par rapport au coût réel du nettoyage (ModemManager est déjà
# borné à 5s côté subprocess, voir platform_utils.py) — ce filet ne sert
# qu'à garantir la fermeture si un callback atexit futur, inconnu
# aujourd'hui, venait un jour à bloquer.
_FORCE_EXIT_TIMEOUT_S = 15.0


def _arm_force_exit_watchdog(exit_code):
    """Filet d'arrière-plan (#494) : force la sortie après
    _FORCE_EXIT_TIMEOUT_S si jamais un callback de nettoyage restait
    bloqué. Fonction séparée (plutôt qu'inline dans _finalize_and_exit)
    pour pouvoir être neutralisée par les tests sans jamais laisser un vrai
    fil tourner en arrière-plan au-delà de la durée du test."""
    def _watchdog():
        time.sleep(_FORCE_EXIT_TIMEOUT_S)
        os._exit(exit_code)
    threading.Thread(target=_watchdog, daemon=True).start()


def _finalize_and_exit(exit_code, turn_off_leds=False):
    """Point de sortie unique d'un arrêt NORMAL du programme (SIGTERM,
    SIGHUP, Ctrl+C, fermeture 30s après la dernière page — cette dernière
    passant par un SIGTERM à soi-même, voir server.py::on_disconnect — et
    action menu "quit") — issue #494.

    Exécute tout le nettoyage actuel une seule fois (LEDs si demandé, puis
    tout callback atexit déjà enregistré : relance ModemManager, marqueur
    d'instance unique...), vide les tampons journal/sortie standard, PUIS
    quitte le processus par os._exit() — sans jamais repasser par la
    fermeture normale de l'interpréteur. Hypothèse NON PROUVÉE (#337, #494) :
    un fil daemon (ex. threads OpenBLAS/numpy) qui disparaît pendant cette
    fermeture d'interpréteur peut détenir le verrou d'un flux (sortie
    standard, fichier journal) et provoquer l'auto-arrêt SIGABRT de Python
    3.12 constaté par endroits. os._exit() n'est appelé qu'ici, en tout
    dernier, depuis le fil principal, après le nettoyage — jamais depuis un
    fil daemon (ce que #337 avait justement retiré).

    Protégé par verrou+drapeau : un second signal reçu pendant le nettoyage
    ne relance pas un second nettoyage concurrent — il voit le drapeau déjà
    posé et revient aussitôt, laissant le nettoyage en cours aller jusqu'au
    bout. Une erreur dans un callback atexit est journalisée puis ignorée
    (le nettoyage suivant continue) ; un filet d'arrière-plan force la
    sortie après _FORCE_EXIT_TIMEOUT_S si jamais un callback restait bloqué,
    pour qu'un blocage de nettoyage n'empêche jamais la fermeture.

    Une vraie exception non gérée, elle, ne passe PAS par ici : elle
    continue de traverser normalement (sys.excepthook, code de sortie
    d'erreur), jamais masquée par cet arrêt."""
    global _exit_in_progress
    with _exit_lock:
        if _exit_in_progress:
            return
        _exit_in_progress = True

    _arm_force_exit_watchdog(exit_code)

    if turn_off_leds:
        nl = gm.get_nl_inst_ref()
        if nl is not None:
            try:
                nl.turn_off_all_leds()
            except ValueError as e:
                # nettoyage best-effort en fin de programme — ValueError : course possible
                # entre ce vidage de _led_queue et le thread _led_worker_loop qui consomme
                # la même queue (task_done() appelé en double, cf. driver.py ~l.234).
                logger.debug("extinction des LEDs best-effort échouée : %s", e)

    try:
        atexit._run_exitfuncs()
    except Exception:
        logging.getLogger("niclink").exception(
            "Erreur pendant le nettoyage de fin de programme (ignorée — la fermeture continue)"
        )

    try:
        logging.shutdown()
    except Exception:
        pass
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except Exception:
            pass

    os._exit(exit_code)


def _handle_termination_signal(signum, frame):
    """SIGTERM (arrêt du processus) / SIGHUP (fermeture du terminal) :
    relance ModemManager (via atexit, dans _finalize_and_exit) puis termine
    proprement. Enregistré uniquement dans main() — jamais à l'import de ce
    module (ex. tests, sous-process d'un autre outil)."""
    logging.getLogger("niclink").info(
        f"Signal de terminaison reçu ({signum}) — relance ModemManager puis arrêt."
    )
    _finalize_and_exit(0)


def _register_modem_manager_shutdown_handlers():
    """Garantit la relance de ModemManager à toute sortie normale du
    processus (hors arrêt brutal — voir _ensure_modem_manager_restarted) :
    atexit couvre l'arrêt normal de l'interpréteur (fin de main(), exception
    non gérée...), les handlers de signal couvrent SIGTERM et SIGHUP."""
    atexit.register(_ensure_modem_manager_restarted)
    signal.signal(signal.SIGTERM, _handle_termination_signal)
    if hasattr(signal, "SIGHUP"):
        signal.signal(signal.SIGHUP, _handle_termination_signal)


_board_check_lock = threading.Lock()


def _find_free_port(start=5000):
    """Trouve le premier port libre à partir de start."""
    port = start
    while port < 5100:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                port += 1  # port déjà occupé, on tente le suivant
    return start  # fallback


def _run_detect_chessnut():
    """Best-effort, non bloquant : toute erreur est journalisée et ignorée."""
    logger = logging.getLogger("niclink")
    detect_script = APP_DIR / "scripts" / "detect_chessnut.py"
    if not detect_script.exists():
        return
    try:
        # Interpréteur courant et chemin de script fixes, aucune entrée externe
        result = subprocess.run(  # noqa: S603  # nosec B603
            [sys.executable, str(detect_script)], capture_output=True, text=True, timeout=15
        )
        if result.returncode == 1:
            logger.info("Nouveau modèle Chessnut enregistré. Relancez l'application.")
        elif result.returncode == 0:
            logger.info("Aucun échiquier Chessnut reconnu branché au démarrage.")
        else:
            logger.info(f"detect_chessnut.py — code retour {result.returncode} : {result.stderr.strip()}")
    except Exception as e:
        logger.info(f"detect_chessnut.py — appel best-effort échoué : {e}")


def _maybe_open_browser(url):
    """Ouvre `url` dans le navigateur par défaut, sauf lancement sans
    utilisateur (ALCHESS_SKIP_BOARD=1) ou vérification explicite demandant
    l'absence de navigateur (ALCHESS_NO_BROWSER=1)."""
    if os.environ.get("ALCHESS_SKIP_BOARD") == "1" or os.environ.get("ALCHESS_NO_BROWSER") == "1":
        return
    webbrowser.open(url)


def _check_board_at_startup():
    if os.environ.get("ALCHESS_SKIP_BOARD") == "1":
        return  # tests e2e — pas d'échiquier physique à solliciter
    if not _board_check_lock.acquire(blocking=False):
        return  # une vérification est déjà en cours
    try:
        for _ in range(100):
            time.sleep(0.1)
            if web_server._app_state == "menu":
                break
        time.sleep(1.0)
        if web_server._app_state != "menu":
            return  # l'utilisateur a navigué ailleurs
        for attempt in range(4):
            if attempt > 0:
                time.sleep(1.0)
            try:
                nl = create_board(virtual=False, logger_name="NicLink_startup")
                try:
                    nl._fen_reader_stop.set()
                except Exception as e:
                    # arrêt best-effort du lecteur du plateau temporaire : un échec est sans conséquence
                    # (threading.Event.set() ne documente aucune exception en usage normal — ce log
                    # est purement diagnostique si l'attribut venait à manquer dans un cas inattendu)
                    logger.debug("arrêt best-effort du lecteur temporaire échoué : %s", e)
                send_event("board_ok", {})
                return  # succès
            except SystemExit as e:
                if "board connection error" not in str(e):
                    _run_detect_chessnut()
                    send_event("board_error", {"message": "Échiquier non détecté — vérifiez l'USB et allumez le plateau."})
                    return
                # board pas encore prêt — réessayer
            except Exception as e:
                # réessayer — échec d'ouverture HID (OSError/IOError, cf. hid.device.open_path()
                # dans hidapi) ou de démarrage d'un thread interne (RuntimeError) ; boucle lente
                # (1 tentative/s, 4 tentatives max) donc une trace de diagnostic est utile ici.
                logger.debug("tentative de connexion au plateau (essai %d/4) échouée : %s", attempt + 1, e)
        _run_detect_chessnut()
        send_event("board_error", {"message": "Échiquier non détecté — vérifiez l'USB et allumez le plateau."})
    finally:
        _board_check_lock.release()


def _check_board_presence_silent():
    """Vérification silencieuse de présence physique du plateau — ni
    connexion, ni bip (contrairement à _check_board_at_startup, qui crée un
    NicLinkManager). Depuis #295, la présence physique se lit directement
    par énumération des périphériques USB (hid_backend.check_physically_present),
    indépendamment de toute connexion. Utilisée au retour menu depuis
    Humain contre Humain (issue #299) pour éviter que l'ancienne
    vérification complète ne fasse bipper le plateau 2-3s après ce retour."""
    if os.environ.get("ALCHESS_SKIP_BOARD") == "1":
        return
    from nicsoft.niclink import hid_backend
    if hid_backend.check_physically_present():
        send_event("board_ok", {})
    else:
        send_event("board_error", {
            "message": "Échiquier déconnecté — vérifiez l'USB et reconnectez le plateau.",
            "message_key": "error.board.deconnecte",
        })


def _board_menu_watcher():
    """
    Surveille la connexion physique du plateau tant que l'app est au menu.
    Ne fait rien en cours de partie (surveillance déjà assurée par
    _fen_reader_loop côté driver.py) — couvre uniquement la déconnexion
    détectée alors que l'utilisateur est resté sur l'écran menu.
    """
    from nicsoft.niclink import hid_backend
    _already_notified = False
    while True:
        time.sleep(3.0)
        if web_server._app_state != "menu":
            _already_notified = False
            continue
        try:
            if not hid_backend.check_physically_present():
                if web_server._board_status == "ok" and not _already_notified:
                    send_event("board_error", {
                        "message": "Échiquier déconnecté — vérifiez l'USB et reconnectez le plateau.",
                        "message_key": "error.board.deconnecte",
                    })
                    _already_notified = True
            else:
                _already_notified = False  # plateau reconnecté
        except Exception as e:
            logger.debug(f"[WATCHER] Vérification présence plateau échouée : {e}")


def _check_retranscription_session():
    """Relit la session de retranscription sauvegardée et notifie le
    navigateur si elle existe. Appelée à chaque ouverture de l'écran
    retranscription (pas seulement au démarrage du programme) pour que le
    bandeau de reprise soit proposé même en cas de retour après un premier
    passage par ce mode au cours de la même exécution."""
    from nicsoft.modes.retranscription.retranscription import load_session
    saved = load_session()
    if not saved:
        return  # pas de session en attente — le frontend masque le bandeau par défaut
    nb_demi_coups = len(saved.get("moves", []))
    send_event("retranscription_en_cours", {
        "white": saved.get("white", "?"),
        "black": saved.get("black", "?"),
        "moves": pgn_moves_played(nb_demi_coups),
    })


def _read_physical_fen_once():
    """Lecture ponctuelle de la position physique pour l'écran de choix de
    la retranscription (issue #401, point 2 — option "Échiquier physique").

    Lecture seule : ouvre une connexion temporaire (même schéma que
    _check_board_at_startup), lit current_fen une fois stabilisé, puis
    referme proprement — jamais deux accès USB ouverts en même temps, et
    rien n'est écrit sur le plateau (aucune LED, aucun bip de confirmation
    au-delà de celui de la connexion elle-même).

    Cause PRINCIPALE du blocage signalé (issue #404) : app.js appelait
    socket.emit en direct sur ce nom d'évènement, côté client -> serveur,
    sans AUCUN handler socketio.on() pour l'écouter — la requête n'atteignait
    donc jamais menu_queue, cette fonction n'était jamais appelée, et
    n'avait donc pas la main pour envoyer quoi que ce soit : l'écran
    restait bloqué indéfiniment sur "Lecture de l'échiquier…", quel que
    soit l'état de l'échiquier. Corrigé côté client : retransSetPosSource
    ('physical') passe désormais par sendAction (canal "action" ->
    on_action -> menu_queue), déjà écouté ici par ce même nom de type
    d'action, dans la boucle menu de main().

    Cause secondaire, latente une fois le déclenchement corrigé :
    NicLinkManager.__init__ (driver.py) appelle sys.exit() — pas une
    exception normale — quand la connexion échoue (plateau détecté sur le
    bus mais FEN jamais stabilisé, ex. juste après une autre session).
    `except Exception` ne l'intercepte PAS (SystemExit hérite de
    BaseException) : sans le `except SystemExit` ci-dessous, le fil serait
    mort en silence sans jamais envoyer retrans_physical_fen, laissant de
    nouveau l'écran bloqué malgré un échiquier physiquement présent.
    _check_board_at_startup intercepte déjà ce même cas plus haut dans ce
    fichier — appliqué ici aussi. Sans lien avec le défaut du laboratoire
    (#402, _nl_inst_ref) : cette fonction ouvre et referme sa propre
    connexion, sans jamais passer par cette référence globale.

    La position lue est validée comme toute position de départ (un roi par
    camp, etc. — nicsoft.engine.position_editor.validate_position, même
    règle que l'éditeur/le FEN collé) avant d'être renvoyée comme valide."""
    logger.info("retrans_read_physical_fen : lecture démarrée")
    if os.environ.get("ALCHESS_SKIP_BOARD") == "1":
        logger.info("retrans_read_physical_fen : échec (ALCHESS_SKIP_BOARD actif)")
        send_event("retrans_physical_fen", {"ok": False})
        return
    from nicsoft.niclink import hid_backend
    if not hid_backend.check_physically_present():
        logger.info("retrans_read_physical_fen : échec (échiquier absent)")
        send_event("retrans_physical_fen", {"ok": False})
        return
    nl = None
    try:
        nl = create_board(virtual=False, logger_name="NicLink_retrans_read")
        fen = ""
        for _ in range(20):
            fen = nl.current_fen
            if fen:
                break
            time.sleep(0.1)
        if not fen:
            logger.info("retrans_read_physical_fen : échec (aucun FEN reçu après connexion)")
            send_event("retrans_physical_fen", {"ok": False})
            return
        placement = fen.strip().split()[0]
        full_fen = f"{placement} w - - 0 1"
        from nicsoft.engine.position_editor import validate_position
        ok, message_key, variables = validate_position(full_fen)
        if ok:
            logger.info("retrans_read_physical_fen : lecture terminée (position valide)")
            send_event("retrans_physical_fen", {"ok": True, "fen": full_fen})
        else:
            logger.info("retrans_read_physical_fen : échec (position invalide : %s)", message_key)
            send_event("retrans_physical_fen", {
                "ok": False, "invalid": True,
                "message_key": message_key, "vars": variables,
            })
    except SystemExit as e:
        logger.info("retrans_read_physical_fen : échec (connexion impossible : %s)", e)
        send_event("retrans_physical_fen", {"ok": False})
    except Exception as e:
        logger.info("retrans_read_physical_fen : échec (%s)", e)
        send_event("retrans_physical_fen", {"ok": False})
    finally:
        if nl is not None:
            try:
                nl.disconnect()
            except Exception as e:
                logger.debug(f"_read_physical_fen_once : déconnexion échouée : {e}")


def _handle_menu_action(action):
    """Dispatche une action du menu — extrait du corps de main() (issue #445)
    pour pouvoir l'entourer d'un seul filet de sécurité générique depuis
    l'appelant, sans dupliquer la liste des atype."""
    atype = action.get("type", "")

    if atype == "mode" and action.get("value") == "pedagogique":
        # Garde-fou serveur (#400) : sans échiquier réellement connecté,
        # ignorer un virtual=False reçu du client (menu normalement
        # verrouillé côté UI, mais page restée ouverte avant une
        # déconnexion, ou appel direct) — jamais démarrer une partie
        # qui attendrait un échiquier absent. Même garde déjà en place
        # pour l'explorateur d'ouvertures (voir plus bas).
        virtual = action.get("virtual", False) or (web_server._board_status != "ok")
        gm.set_virtual_mode(virtual)
        set_app_state("config")
    elif atype == "mode" and action.get("value") == "humain":
        set_app_state("config_humain")
    elif atype == "mode" and action.get("value") == "lichess":
        set_app_state("config_lichess")
        # Détection de partie en cours (issue #323, point 1) — une
        # seule fois à l'ouverture de ce menu, jamais en boucle ;
        # en arrière-plan pour ne jamais retarder l'affichage.
        threading.Thread(target=gm.check_lichess_resumable, daemon=True).start()
        # Disponibilité du réseau (issue #368, partie 1) — vérifiée à
        # l'ouverture de l'écran ; les revérifications suivantes
        # (minuterie, évènements de connexion du navigateur) passent
        # par "lichess_network_check" ci-dessous.
        threading.Thread(target=gm.check_lichess_network_status, daemon=True).start()
        # Tableau de bord des problèmes par thème (issue #388, point 2)
        # — une seule fois à l'ouverture de cet écran, comme
        # check_lichess_resumable ci-dessus, jamais en boucle.
        threading.Thread(target=gm.check_lichess_puzzle_dashboard, daemon=True).start()
        # Compteur du jour par type de série (issue #390, point 2) —
        # purement local (historique local, aucun réseau) mais lancé
        # de la même façon (fil dédié, une seule fois à l'ouverture).
        threading.Thread(target=gm.check_lichess_puzzle_daily_counts, daemon=True).start()
    elif atype == "lichess_menu_check":
        # Bandeau du menu principal (issue #333, point 3) — même
        # détection que ci-dessus, déclenchée une seule fois par le
        # navigateur à chaque arrivée réelle sur le menu principal
        # (pas seulement le mode Lichess) ; réutilise
        # check_lichess_resumable() tel quel (même évènement
        # "lichess_resumable", jamais de message si jeton absent ou
        # réseau indisponible) — en arrière-plan, jamais bloquant
        # pour les autres modes.
        threading.Thread(target=gm.check_lichess_resumable, daemon=True).start()
    elif atype == "lichess_network_check":
        # Revérification du réseau Lichess (issue #368, partie 1) —
        # déclenchée par le navigateur à intervalle raisonnable tant
        # que l'écran Lichess reste ouvert, et sur les évènements
        # online/offline du navigateur ; une seule vérification à la
        # fois (verrou non bloquant dans check_lichess_network_status
        # lui-même), jamais de requêtes en rafale.
        threading.Thread(target=gm.check_lichess_network_status, daemon=True).start()
    elif atype == "mode" and action.get("value") == "retranscription":
        set_app_state("retranscription")
        _check_retranscription_session()
    elif atype == "retrans_read_physical_fen":
        threading.Thread(target=_read_physical_fen_once, daemon=True).start()
    elif atype == "retrans_end_rename":
        # Renommage du fichier PGN depuis l'écran de fin (issue
        # #408) — opération locale rapide (pas d'USB/réseau),
        # traitée directement, sans thread dédié.
        from nicsoft.modes.retranscription.retranscription import rename_file
        result = rename_file(action.get("old_path", ""), action.get("name", ""))
        send_event("retrans_end_renamed", result)
    elif atype == "set_virtual_mode":
        gm.set_virtual_mode(action.get("virtual", False))
        print(f"[MENU] Mode virtuel : {gm.get_virtual_mode()}")
        if gm.get_virtual_mode():
            web_server._board_status = "virtual"
            send_event("virtual_mode_active", {})
        else:
            threading.Thread(target=_check_board_at_startup, daemon=True).start()
    elif atype == "mode" and action.get("value") == "analyse":
        set_app_state("game_over", {
            "title_key":    "analyse.titre",
            "result_key":   "analyse.importer_pgn",
            "history_fen":  [],
            "history_moves": [],
            "init":         {},
            "mode":         "analyse",
        })
    elif atype == "mode" and action.get("value") == "labo":
        # Garde-fou serveur (#400) : voir commentaire pédagogique ci-dessus.
        virtual = action.get("virtual", False) or (web_server._board_status != "ok")
        gm.set_virtual_mode(virtual)
        gm.launch_labo()
    elif atype == "mode" and action.get("value") == "exercices":
        # Garde-fou serveur (#400) : voir commentaire pédagogique ci-dessus.
        virtual = action.get("virtual", False) or (web_server._board_status != "ok")
        gm.set_virtual_mode(virtual)
        gm.launch_exercices()
    elif atype == "mode" and action.get("value") == "ouvertures":
        set_app_state("ouvertures")
    elif atype == "mode" and action.get("value") == "outils_exercices":
        set_app_state("outils_exercices")
    elif atype == "mode" and action.get("value") == "parametres":
        set_app_state("parametres")
    elif atype == "mode" and action.get("value") == "opening_explorer":
        virtual = action.get("virtual", False) or (web_server._board_status != "ok")
        gm.set_virtual_mode(virtual)
        set_app_state("opening_explorer")
    elif atype == "mode" and action.get("value") == "finales":
        # Garde-fou serveur (#400) : voir commentaire pédagogique ci-dessus.
        # Mode virtuel UNIQUEMENT pour l'instant (#481) — launch_finale()
        # refuse de démarrer une partie si ce n'est pas le cas.
        virtual = action.get("virtual", False) or (web_server._board_status != "ok")
        gm.set_virtual_mode(virtual)
        gm.launch_finales_menu()
    elif atype == "start_finale":
        gm.launch_finale(action)
    elif atype == "finale_renommer":
        gm.finale_renommer(action)
    elif atype == "finale_supprimer":
        gm.finale_supprimer(action)
    elif atype == "mode" and action.get("value") == "finale_np":
        # Garde-fou serveur (#400) : même principe que pour "finales" —
        # le lancement RÉEL d'une partie (finale_np_jouer) revérifie lui
        # aussi le mode virtuel (voir finales.py::launch_finale_posee),
        # mais la simple ouverture de l'écran n'en a pas besoin.
        virtual = action.get("virtual", False) or (web_server._board_status != "ok")
        gm.set_virtual_mode(virtual)
        gm.launch_finale_np()
    elif atype == "finale_np_retour":
        gm.launch_finales_menu()
    elif atype == "finale_np_poser_fen":
        gm.finale_np_poser_fen(action)
    elif atype == "finale_np_set_camp_alain":
        gm.finale_np_set_camp_alain(action)
    elif atype == "finale_np_set_trait":
        gm.finale_np_set_trait(action)
    elif atype == "finale_np_import_texte":
        gm.finale_np_import_texte(action)
    elif atype == "finale_np_choisir_partie":
        gm.finale_np_choisir_partie(action)
    elif atype == "finale_np_naviguer":
        gm.finale_np_naviguer(action)
    elif atype == "finale_np_jouer":
        gm.finale_np_jouer(action)
    elif atype == "finale_np_enregistrer":
        gm.finale_np_enregistrer(action)
    elif atype == "finale_np_tirage_maj":
        gm.finale_np_tirage_maj(action)
    elif atype == "finale_np_tirage_lancer":
        gm.finale_np_tirage_lancer(action)
    elif atype == "finale_np_tirage_remettre_zero":
        gm.finale_np_tirage_remettre_zero(action)
    elif atype == "finale_np_tirage_annuler":
        gm.finale_np_tirage_annuler(action)
    elif atype == "start_exercice":
        gm.start_exercice(action)
    elif atype == "start_drill":
        gm.start_drill(action)
    elif atype in ("exercice_back",):
        # Chiffres à jour tout de suite dans la liste (issue #497) — même
        # payload que server.py::on_action pour "exercice_back" en
        # exercice_running (même source unique _exercices_menu_payload()).
        from nicsoft.core.game_manager_modes.exercices import _exercices_menu_payload
        set_app_state("exercices", _exercices_menu_payload())
        send_event("exercice_back", {})
    elif atype == "back":
        set_app_state("menu")
    elif atype == "start":
        gm.launch_pedagogique(action)
    elif atype == "start_humain":
        gm.launch_humain(action)
    elif atype == "start_lichess":
        gm.launch_lichess(action)
    elif atype == "start_lichess_puzzle":
        gm.launch_lichess_puzzle(action)
    elif atype == "start_lichess_resume":
        gm.launch_lichess_resume(action)
    elif atype == "lichess_abandon_ongoing":
        # Depuis la liste des parties en cours (issue #325, point 3)
        # — en arrière-plan, comme check_lichess_resumable ci-dessus,
        # pour ne jamais bloquer le traitement des autres actions
        # menu pendant l'appel réseau (abort()/resign()).
        threading.Thread(target=gm.abandon_lichess_game, args=(action,), daemon=True).start()
    elif atype == "start_retranscription":
        gm.launch_retranscription(action)
    elif atype == "back_menu":
        set_app_state("menu")
    elif atype == "quit":
        print("\nAu revoir !")
        _finalize_and_exit(0, turn_off_leds=True)


def main():
    _setup_logging()
    can_start, abort_message = single_instance.resolve_startup()
    if not can_start:
        print(abort_message, flush=True)
        logging.getLogger("niclink").warning(abort_message)
        return
    _register_modem_manager_shutdown_handlers()
    _stop_modem_manager()
    print("=== NicLink ===")
    _port = _find_free_port(5000)
    _pid = os.getpid()
    single_instance.write_marker(_pid, _port, datetime.now().isoformat())
    atexit.register(single_instance.remove_marker, _pid)
    print(f"[NicLink] PID {_pid} — port {_port}", flush=True)
    logging.getLogger("niclink").info(f"[NicLink] PID {_pid} — port {_port}")
    threading.Thread(target=start_server, kwargs={"host": "127.0.0.1", "port": _port}, daemon=True).start()
    time.sleep(0.5)  # laisser Flask démarrer
    _maybe_open_browser(f"http://127.0.0.1:{_port}")
    time.sleep(1.5)  # laisser la page charger avant d'envoyer app_state
    set_app_state("menu")
    if os.environ.get("ALCHESS_SKIP_BOARD") != "1":
        threading.Thread(target=_check_board_at_startup, daemon=True).start()
        threading.Thread(target=_board_menu_watcher, daemon=True).start()
    try:
        while True:
            action = get_menu_action(timeout=1.0)
            if action is None:
                continue
            atype = action.get("type", "")
            try:
                _handle_menu_action(action)
            except Exception as e:
                logger.error(
                    "Exception non gérée dans le traitement d'une action menu (%s) : %s",
                    atype, e, exc_info=True,
                )
                send_event("unexpected_error", {"message_key": "toast.erreur_inattendue"})
    except KeyboardInterrupt:
        print("\nAu revoir !")
        _finalize_and_exit(0, turn_off_leds=True)


if __name__ == "__main__":
    main()

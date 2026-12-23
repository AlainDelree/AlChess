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
from nicsoft.modes.finales import finale_coup_du, finale_indice, finale_tablebase
from nicsoft.modes.finales.finale_adversaire_varie import choisir_coup_adversaire_varie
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


def _finales_screen_payload() -> dict:
    """Données de l'écran de choix (deux listes seulement, issue #484 —
    « Hachures »/« Camps inversés » ont déménagé dans l'écran de la partie,
    voir docs/contexte/finales.md)."""
    fusionner_mats_fournis()
    return {
        "finales": get_finales("finale"),
        "mats": get_finales("mat"),
    }


def launch_finales_menu() -> None:
    """Écran de choix (deux listes) — jamais de garde virtuel ici, simple
    consultation (même principe que "ouvertures"). fusionner_mats_fournis()
    (idempotent) n'avait jamais été branché avant cette issue : premier
    point d'entrée réel du mode Finales, voir dossier de portage."""
    # "Retour au menu" (server.py::on_action) bascule _app_state sur "menu"
    # immédiatement, mais le fil _run_finale d'une partie encore active ne le
    # constate qu'ensuite (via action_queue) et refait lui-même set_app_state
    # ("menu") en toute fin de nettoyage — sans cette jointure, revenir très
    # vite sur l'écran Finales pourrait voir cet appel tardif écraser l'état
    # "finales" fraîchement posé ci-dessous (même garde que launch_finale(),
    # architecture.md : "joindre tout thread de l'ancien mode avant d'en
    # démarrer/afficher un nouveau" — issue #482).
    if _finale_thread is not None and _finale_thread.is_alive():
        _finale_thread.join(timeout=3.0)

    set_app_state("finales", _finales_screen_payload())


def _build_jouer_fn(engine_holder: list):
    """Construit jouer_fn(board) -> chess.Move|None à partir d'un moteur
    EngineManager pleine force (tables Syzygy comprises). `engine_holder`
    (liste à un seul élément) reçoit l'instance pour que l'appelant puisse
    la fermer à la fin de la partie. Fonction à part pour que les tests
    Python (nicsoft.tests.test_issue481_finales_wiring) la substituent et
    évitent de démarrer un vrai Stockfish.

    `ALCHESS_FINALES_FAKE_ENGINE=1` (même famille que ALCHESS_SKIP_BOARD/
    ALCHESS_SKIP_AUTO_ANALYSE, server.py/conftest.py) : utilisé par les tests
    e2e (nicsoft.tests.e2e.test_issue459_..., lancé en subprocess — un
    monkeypatch direct y est impossible) pour éviter de dépendre d'un vrai
    Stockfish installé sur la machine de test. Jamais positionnée hors
    tests. `ALCHESS_FINALES_FAKE_ENGINE_DELAY_S` (optionnel, défaut 0) :
    délai avant de répondre — donne à un test e2e une fenêtre fiable pour
    observer l'état "réflexion" entre le coup d'Alain et la réponse (#482),
    sans quoi le faux moteur répond en pratique instantanément."""
    import os
    if os.environ.get("ALCHESS_FINALES_FAKE_ENGINE") == "1":
        delay_s = float(os.environ.get("ALCHESS_FINALES_FAKE_ENGINE_DELAY_S", "0") or 0)

        class _FakeEngine:
            def quit(self):
                pass

            def evaluate_move(self, board, move, depth=8, n_lines=3):
                """Faux `evaluate_move` (issue #490, e2e
                test_issue459_exercices_js_console_e2e.py::
                _open_finales_onglets) : classe TOUJOURS "blunder", avec
                un AUTRE coup légal comme "bon coup" — seul moyen de
                rendre « Montrer le coup que j'aurais dû jouer »
                vérifiable en e2e sans dépendre de vraies tables Syzygy
                (absentes du dossier isolé de ce test) ni d'un vrai
                moteur. "bon"/None si `move` est le seul coup légal
                (jamais un "bon coup" inventé)."""
                for candidat in board.legal_moves:
                    if candidat != move:
                        return "blunder", 200, candidat.uci()
                return "bon", 0, None
        engine_holder.append(_FakeEngine())

        def jouer_fn(board):
            if delay_s:
                time.sleep(delay_s)
            moves = list(board.legal_moves)
            return moves[0] if moves else None
        return jouer_fn

    from nicsoft.engine.engine_manager import EngineManager, find_stockfish
    from nicsoft.engine.uci_engine import finale_engine_options
    from nicsoft.core.config_manager import validated_engine_path, load_config

    engine_path = validated_engine_path(load_config()) or find_stockfish() or "stockfish"
    # analyse_active=True (issue #489, auparavant False : aucun besoin
    # jusqu'ici) — requis par evaluate_move(), seule source de la
    # classification imprécision/erreur/gaffe hors périmètre des tables
    # (voir finale_coup_du.py) ; get_move_full_strength()/get_multipv()
    # (adversaire, Indice, Adversaire varié) n'en dépendaient déjà pas.
    engine = EngineManager(engine_path, analyse_active=True, engine_options=finale_engine_options())
    engine_holder.append(engine)

    def jouer_fn(board):
        return engine.get_move_full_strength(board, think_time=1.0)

    return jouer_fn


def launch_finale(action: dict) -> None:
    """Démarre une partie de finale — action = {"id": ...}. « Camps inversés »
    (issue #484) n'est plus transmis par le navigateur : lu dans config.json
    (`finales_camps_inverses`, jamais localStorage — voir docs/contexte/
    finales.md), comme « Hachures » (`finales_hachures`). Garde-fou (#481) :
    refuse de lancer quoi que ce soit (ni PartieFinale, ni moteur) si le
    mode virtuel n'est pas actif, et le dit clairement au navigateur —
    l'échiquier physique n'est pas encore pris en charge (voir docstring de
    module et docs/contexte/finales.md)."""
    from nicsoft.core.config_manager import load_config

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

        cfg = load_config()
        hachures_pref = bool(cfg.get("finales_hachures", True))
        camps_inverses = bool(cfg.get("finales_camps_inverses", False))
        indice_pref = bool(cfg.get("finales_indice", False))
        coup_du_pref = bool(cfg.get("finales_coup_du", True))
        adversaire_varie_pref = bool(cfg.get("finales_adversaire_varie", True))
        set_app_state("finale_playing", {
            "nom":                    entree.get("nom", ""),
            "categorie":              entree.get("categorie", "finale"),
            "hachures_pref":          hachures_pref,
            "indice_pref":            indice_pref,
            "coup_du_pref":           coup_du_pref,
            "adversaire_varie_pref":  adversaire_varie_pref,
        })
        _finale_thread = threading.Thread(
            target=_run_finale,
            args=(entree, camps_inverses, generation, indice_pref),
            daemon=True, name="finale_session",
        )
        _finale_thread.start()


class _IndiceCoordinator:
    """Calcule l'indice (case « Indice : coup à jouer », issue #487) en
    arrière-plan — jamais dans le fil appelant, pour ne jamais bloquer ni
    le coup d'Alain ni le retour au menu (docs/contexte/finales.md).
    `jouer_fn` : repli moteur pleine force, LE MÊME que celui utilisé pour
    le coup déterministe de l'adversaire (voir _run_finale) — jamais un
    second moteur ; la sérialisation des accès concurrents au même moteur
    est déjà assurée par EngineAnalysisMixin._lock_eval.

    Jeton de génération propre (distinct de _finale_generation, qui ne
    concerne que les sessions, pas les positions à l'intérieur d'une même
    session) : incrémenté à CHAQUE position nouvelle (notifier()), pour
    qu'un calcul encore en cours pour une position dépassée (coup joué,
    coup repris, camps inversés, fin de partie) ne soit jamais envoyé au
    navigateur, même s'il se termine après coup."""

    def __init__(self, jouer_fn, enabled: bool) -> None:
        self._jouer_fn = jouer_fn
        self._lock = threading.Lock()
        self._enabled = bool(enabled)
        self._token = 0

    def set_enabled(self, valeur: bool) -> None:
        with self._lock:
            self._enabled = bool(valeur)

    def notifier(self, partie, partie_lock: threading.Lock) -> None:
        """À appeler après CHAQUE évènement "finale_etat" envoyé (nouvelle
        position, pertinente ou non pour l'indice) — invalide d'abord tout
        calcul en cours, puis n'en relance un nouveau que si c'est au
        trait d'Alain, la partie continue, et la case est cochée. Ne
        calcule ni n'envoie jamais rien si la case est décochée."""
        with partie_lock:
            pertinent = partie.fin is None and partie.board.turn == partie.camp_alain
            board_copie = partie.board.copy() if pertinent else None
        with self._lock:
            self._token += 1
            token = self._token
            enabled = self._enabled
        if not (pertinent and enabled):
            return

        def _calculer():
            coup = finale_indice.meilleur_coup_alain(board_copie, self._jouer_fn)
            with self._lock:
                valide = self._enabled and self._token == token
            if valide and coup is not None:
                send_event("finale_indice", {"move": coup.uci()})

        threading.Thread(target=_calculer, daemon=True, name="finale_indice_worker").start()


def _handle_finale_action(
    partie, vb, action: dict, back_requested: threading.Event,
    en_reflexion: threading.Event, partie_lock: threading.Lock,
    autre_finale_requested: threading.Event, indice: "_IndiceCoordinator",
) -> None:
    """Traite une action reçue pendant l'attente du coup d'Alain (fil
    `_actions_watcher` ci-dessous) — toujours suivie d'un réveil de
    `vb.await_move()` via `kill_switch` pour que la boucle principale
    relise l'état à jour sans délai.

    "Reprendre mon coup"/"Accepter la nulle"/"Camps inversés" modifient
    `partie` — la même partie que la boucle principale (`_run_finale`) peut
    être en train de faire avancer (coup d'Alain puis réponse du moteur,
    ~1s) sur ce même fil `_actions_watcher`, donc en parallèle. `partie_lock`
    sérialise ces deux accès (jamais un `board.push`/`pop` concurrent, qui
    corromprait l'historique) ; `en_reflexion` (posé par la boucle
    principale pendant cette fenêtre, ET par cette fonction elle-même
    pendant le recalcul "Camps inversés" ci-dessous, qui peut aussi
    appeler le moteur) fait en plus ignorer PUREMENT la demande si elle
    arrive pendant la réflexion — comportement demandé explicitement par
    #482, pas seulement une protection technique : Alain ne doit pas
    pouvoir agir sur une partie dont il n'a pas encore vu la réponse de
    l'ordinateur.
    "Retour au menu" ne modifie pas `partie` non plus, mais déclenche quand
    même un changement de génération : `server.py::on_action` affiche
    "menu" immédiatement (synchrone), AVANT que ce fil n'ait eu la main pour
    constater `back_requested`, nettoyer, puis — en toute fin de
    `_run_finale` — réaffirmer lui-même "menu" une seconde fois. Sans ce
    changement de génération, cette seconde émission, arrivée en retard,
    peut écraser l'écran "finales"/"finale_playing" d'une relance immédiate
    du mode (issue #482, constaté par le scénario e2e qui revient au menu
    puis relance aussitôt une autre finale). "Choisir une autre finale"
    (issue #484) n'a PAS cette particularité : rien n'affiche l'écran de
    choix avant la toute fin de `_run_finale`, donc aucun changement de
    génération ici (voir son propre commentaire ci-dessous)."""
    atype = action.get("type", "")
    if atype == "back_menu":
        back_requested.set()
        _bump_finale_generation()
    elif atype == "finale_autre_finale":
        # Contrairement à "back_menu", aucun changement de génération ici :
        # l'écran de choix n'est affiché qu'à la toute fin de _run_finale
        # (jamais avant, voir sa docstring) — le code qui l'affiche EST la
        # garde de génération (`generation == _current_finale_generation()`),
        # qu'un bump ici invaliderait pour ce thread lui-même avant qu'il
        # n'ait eu la chance de s'en servir. Une éventuelle relance
        # immédiate (launch_finale()) bascule de toute façon déjà la
        # génération de son côté.
        back_requested.set()
        autre_finale_requested.set()
    elif atype == "finale_reprendre_coup":
        if not en_reflexion.is_set():
            with partie_lock:
                repris = partie.reprendre_mon_coup()
                etat = partie.etat() if repris else None
            if repris:
                send_event("finale_etat", {**etat, "reflexion": False})
                indice.notifier(partie, partie_lock)
    elif atype == "finale_indice_toggle":
        # Case « Indice : coup à jouer » (issue #487) : active à tout
        # moment, effet immédiat — jamais via config_save seul (qui ne
        # fait que persister la valeur dans config.json, lu par ailleurs
        # au prochain lancement), un calcul est relancé tout de suite si
        # c'est déjà au trait d'Alain. Jamais bloquée par en_reflexion :
        # ce changement ne touche ni board ni partie.
        indice.set_enabled(bool(action.get("value")))
        indice.notifier(partie, partie_lock)
    elif atype == "finale_accepter_nulle":
        # Jamais automatique ni réclamable par Alain (voir finale_partie.py) :
        # seulement si l'ordinateur est bien le camp qui défend ET propose
        # actuellement la nulle — un clic tardif (signal déjà retombé, ex.
        # après "Reprendre mon coup") reste sans effet.
        if not en_reflexion.is_set():
            with partie_lock:
                accepte = bool(
                    partie.cinquante_coups
                    and partie.cinquante_coups.get("qui_defend") == "ordinateur"
                )
                if accepte:
                    partie.fin = {"gagnant": None, "raison": RAISON_NULLE_CINQUANTE_ACCEPTEE}
                etat = partie.etat() if accepte else None
            if accepte:
                send_event("finale_etat", {**etat, "reflexion": False})
                indice.notifier(partie, partie_lock)
    elif atype == "finale_camps_inverses":
        # Le serveur vérifie lui-même qu'Alain n'a joué aucun coup
        # (PartieFinale.changer_camps_inverses) : une demande tardive (ou
        # reçue pendant la réflexion) est ignorée, et l'état réel est
        # renvoyé pour que la case reprenne sa valeur effective côté
        # navigateur (issue #484). `en_reflexion` protège aussi le
        # recalcul ci-dessous (peut rappeler le moteur pour l'ouverture de
        # l'adversaire après l'échange) des mêmes actions concurrentes que
        # la réflexion normale.
        if not en_reflexion.is_set():
            en_reflexion.set()
            with partie_lock:
                applique = partie.changer_camps_inverses(bool(action.get("value")))
                etat = partie.etat()
            en_reflexion.clear()
            send_event("finale_etat", {**etat, "reflexion": False})
            indice.notifier(partie, partie_lock)
            if applique:
                from nicsoft.core.config_manager import save_config
                save_config({"finales_camps_inverses": etat["camps_inverses"]})
    vb.kill_switch.set()


def _run_finale(entree: dict, camps_inverses: bool, generation: int, indice_pref: bool = False) -> None:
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

    engine = engine_holder[0] if engine_holder else None

    def jouer_fn_adversaire(board: chess.Board):
        """Coup de l'adversaire — enveloppe `jouer_fn` avec la case
        « Défenses variées de l'adversaire » (issue #487, voir
        finale_adversaire_varie.py), branchée sur `engine.get_multipv`
        comme source hors tables (jamais un second moteur).
        config.json::finales_adversaire_varie est relu FRAIS à CHAQUE
        coup, jamais mémorisé au lancement : le changement s'applique dès
        le prochain coup de l'ordinateur — y compris son éventuel coup
        d'ouverture, cette fonction étant déjà le jouer_fn passé à
        nouvelle_partie() ci-dessous. Case décochée, ou module sans
        réponse (choisir_coup_adversaire_varie retourne None) : repli sur
        `jouer_fn` tel quel, comme avant cette issue."""
        from nicsoft.core.config_manager import load_config
        if load_config().get("finales_adversaire_varie", True):
            def _top_coups_moteur():
                if engine is None or not hasattr(engine, "get_multipv"):
                    return []
                return engine.get_multipv(board)
            resultat = choisir_coup_adversaire_varie(board, _top_coups_moteur)
            if resultat is not None:
                return resultat["move"]
        return jouer_fn(board)

    def juger_coup_fn(fen_avant: str, move: chess.Move):
        """« Montrer le coup que j'aurais dû jouer » (issue #489) : lu FRAIS
        à chaque coup d'Alain (même principe que finales_adversaire_varie
        ci-dessus) — case décochée : aucun calcul (ni tables ni moteur),
        retourne None immédiatement. `jouer_fn` : même repli moteur pleine
        force que l'adversaire/l'indice (jamais un second moteur).
        `evaluer_coup_fn` = `engine.evaluate_move` telle quelle (même
        signature, voir finale_coup_du.py) — jamais appelée si les tables
        couvrent déjà la position."""
        from nicsoft.core.config_manager import load_config
        if not load_config().get("finales_coup_du", True):
            return None

        def _evaluer_coup_fn(board, mv):
            if engine is None or not hasattr(engine, "evaluate_move"):
                return "bon", 0, None
            return engine.evaluate_move(board, mv, depth=8)

        # Issue #490 : vraie distance au mat (service Lichess) pour le
        # verdict "gagnant mais inutile" — finale_coup_du.py ne l'appelle
        # QUE si le coup garde déjà un gain couvert par les tables locales
        # (jamais pour une faute, jamais hors tables) ; absence/lenteur/
        # DTM manquante -> repli silencieux sur la règle locale (#489),
        # géré entièrement par finale_tablebase.distances_dtm_coups (délai
        # et pause propres à cet appel, voir docs/contexte/finales.md).
        return finale_coup_du.juger_coup_alain(
            fen_avant, move, jouer_fn, _evaluer_coup_fn, dtm_fn=finale_tablebase.distances_dtm_coups,
        )

    indice = _IndiceCoordinator(jouer_fn, indice_pref)

    partie = nouvelle_partie(entree, camps_inverses, jouer_fn_adversaire, juger_coup_fn)
    vb = VirtualBoard()
    set_virtual_board(vb)
    set_nl_inst_ref(vb)
    partie_lock = threading.Lock()

    send_event("finale_etat", {**partie.etat(), "reflexion": False})
    indice.notifier(partie, partie_lock)

    back_requested = threading.Event()
    # Posé entre l'acceptation du coup d'Alain et le retour du trait (coup
    # de l'ordinateur joué, ou fin de partie directe) — voir
    # _handle_finale_action ci-dessus et docs/contexte/finales.md (#482).
    en_reflexion = threading.Event()
    # "Choisir une autre finale" (issue #484) : distingue ce retour de
    # "back_menu" à la toute fin de la fonction, pour afficher l'écran de
    # choix plutôt que le menu principal (jamais les deux à la fois,
    # back_requested suffit à sortir de la boucle ci-dessous).
    autre_finale_requested = threading.Event()

    def _actions_watcher():
        while not back_requested.is_set():
            action = get_action(timeout=0.3)
            if action is None:
                continue
            _handle_finale_action(
                partie, vb, action, back_requested, en_reflexion, partie_lock, autre_finale_requested, indice,
            )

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

        # Coup accepté : affiché tout de suite, AVANT la réflexion de
        # l'ordinateur (#482, point A) — et plus aucun autre coup ne peut
        # partir de l'échiquier Finales tant que le trait n'est pas revenu
        # à Alain (en_reflexion, vérifié par _handle_finale_action ;
        # discard_pending_moves ci-dessous pour les coups reçus entre-temps).
        en_reflexion.set()
        with partie_lock:
            etat_alain = partie.jouer_coup_alain_seul(move)
        if "erreur" in etat_alain:
            # Défensif seulement : le coup vient d'être vérifié légal
            # ci-dessus ; ne peut arriver qu'à la suite d'un "Reprendre mon
            # coup" glissé dans la fraction de seconde précédente.
            en_reflexion.clear()
            vb.discard_pending_moves()
            continue
        if partie.fin is not None:
            # Le coup d'Alain termine la partie directement : la fin
            # s'affiche sans aucune indication de réflexion (#482, point A)
            # — AVANT le jugement du coup (issue #489, ci-dessous), qui ne
            # doit jamais la retarder, même si ce coup est lui aussi jugé
            # (ex. pat donné dans une position gagnée).
            en_reflexion.clear()
            vb.discard_pending_moves()
            send_event("finale_etat", {**etat_alain, "reflexion": False})
            indice.notifier(partie, partie_lock)
            with partie_lock:
                jugement = partie.juger_dernier_coup_alain()
                etat_juge = partie.etat() if jugement is not None else None
            # Un second évènement seulement s'il y a effectivement quelque
            # chose de nouveau à montrer (jamais un envoi vide/redondant) —
            # la position reste la même, inutile de réémettre si None.
            if etat_juge is not None:
                send_event("finale_etat", {**etat_juge, "reflexion": False})
            continue
        send_event("finale_etat", {**etat_alain, "reflexion": True})
        # Alain vient de jouer : tout indice affiché pour la position
        # d'avant son coup est désormais périmé — invalidé tout de suite
        # (jamais affiché), avant même la réflexion de l'ordinateur.
        indice.notifier(partie, partie_lock)
        with partie_lock:
            # Issue #489 : jugement du coup d'Alain calculé ICI (jamais
            # avant l'envoi de son coup ci-dessus) — reste du budget
            # "~1 seconde" déjà accordé à la réflexion de l'ordinateur
            # (jouer_coup_adversaire, juste après, même verrou/même
            # réflexion visible côté écran), jamais un second délai visible.
            partie.juger_dernier_coup_alain()
            etat_final = partie.jouer_coup_adversaire()
        en_reflexion.clear()
        # Tout coup arrivé pendant la réflexion (ex. second clic) est
        # ignoré en silence ici — jamais relu plus tard contre une position
        # différente (cause du défaut #482 : coup reçu deux fois, rejeté
        # comme illégal après coup).
        vb.discard_pending_moves()
        send_event("finale_etat", {**etat_final, "reflexion": False})
        indice.notifier(partie, partie_lock)

    back_requested.set()
    # Session terminée — un calcul d'indice encore en vol (fil démon,
    # jamais joint : voir _IndiceCoordinator, "ni retour au menu ralenti")
    # ne doit plus jamais rien envoyer, même s'il se termine après coup.
    indice.set_enabled(False)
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
        if autre_finale_requested.is_set():
            # "Choisir une autre finale" (issue #484) : affiche l'écran de
            # choix directement, sans passage visible par le menu principal
            # — jamais launch_finales_menu() ici, qui ferait un join() sur
            # CE thread lui-même (RuntimeError, voir sa docstring) puisqu'il
            # n'est pas encore terminé tant que cette fonction n'a pas
            # fini de s'exécuter.
            web_server._app_state = "finales"
            set_app_state("finales", _finales_screen_payload())
            logger.info("[FINALES] Session terminée -> écran de choix (génération=%d)", generation)
        else:
            web_server._app_state = "menu"
            set_app_state("menu")
            logger.info("[FINALES] Session terminée (génération=%d)", generation)
    else:
        logger.info(
            "[FINALES] Session terminée en retard, supplantée par une "
            "génération plus récente — état laissé intact (génération=%d)", generation,
        )

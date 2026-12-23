"""
nicsoft/core/game_manager_modes/finales.py — AlChess (issue #481, étape 2b ;
issue #496, étape 4a : étapes d'entraînement « Démonstration »/« Partie
libre »)
Lanceur du mode Finales : écran de choix (deux listes "Finales"/"Mats",
nicsoft.modes.finales.finales.get_finales) et déroulement d'une session —
partie contre Stockfish pleine force (PartieFinale, nicsoft/modes/finales/
finale_partie.py — étape 2a, #466) ou démonstration (SessionDemo, nicsoft/
modes/finales/finale_demo_session.py — étape 4a, #496), tables Syzygy
comprises (engine.uci_engine.finale_engine_options(), voir docs/contexte/
finales.md).

Mode virtuel UNIQUEMENT pour l'instant (dossier de portage, point 7 du plan
de portage — l'échiquier physique vient en dernier) : launch_finale()
refuse de démarrer si le mode virtuel n'est pas actif, le dit clairement au
navigateur, et ne touche alors ni à PartieFinale ni au moteur.

Les coups d'Alain arrivent par le même chemin que les autres modes virtuels
(évènement SocketIO "virtual_move" -> VirtualBoard.post_move(), déjà câblé
de façon générique dans nicsoft/web/server.py::on_virtual_move — rien à
ajouter côté serveur pour ça) : ce module se contente d'attendre un coup
via VirtualBoard.await_move(), exactement comme
modes/exercices/exercices.py::_wait_human_move — UNIQUEMENT pendant
l'étape "partie_libre" (issue #496) : l'échiquier ne répond jamais aux
clics pendant une démonstration (voir la boucle principale de _run_finale).

Issue #496, étape 4a : une session de finale a désormais une "étape"
d'entraînement (`session["etape"]`, "demonstration" ou "partie_libre",
`session["partie"]`/`session["demo"]` — l'un des deux vaut None selon
l'étape active) — voir _lancer_etape/_etat_unifie ci-dessous. Un seul
évènement "finale_etat" pour les deux étapes (champs communs : "etape",
"lignes_demo", "ligne_demo_choisie"), mémorisé par server.py::send_event
comme avant (#484) : un rafraîchissement de page redonne donc la même
étape/position/commentaire/ligne choisie SANS plomberie supplémentaire
(point 16). La confirmation « partie non terminée, changer d'étape
l'abandonne » est entièrement côté client (app_finales.js) : le serveur
exécute toujours la demande telle quelle, jamais de second aller-retour de
confirmation ici.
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
from nicsoft.modes.finales import finale_coup_du, finale_demo_session, finale_indice, finale_tablebase
from nicsoft.modes.finales.finale_adversaire_varie import choisir_coup_adversaire_varie
from nicsoft.modes.finales.finales import get_finales, get_finale_by_id, fusionner_mats_fournis
from nicsoft.modes.finales.finale_partie import PartieFinale, nouvelle_partie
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
    module et docs/contexte/finales.md).

    Issue #496 : la valeur de `camps_inverses` lue ici ne sert plus qu'au
    cas où la session démarre D'EMBLÉE en partie libre (aucune recette de
    démonstration pour cette position, voir _run_finale) — un choix
    ultérieur explicite de l'étape "partie_libre" relit ce réglage FRAIS
    depuis config.json (point 15, voir _lancer_etape), jamais la valeur
    capturée ici."""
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

    def invalider(self) -> None:
        """Issue #496 : invalide tout calcul en cours SANS en relancer un
        nouveau — utilisé au passage à l'étape "démonstration", où
        l'indice n'a aucun sens (pas de "coup d'Alain" à suggérer)."""
        with self._lock:
            self._token += 1


def _augmenter(etat_partie: dict, session: dict, lignes_demo: list, ligne_pref: list) -> dict:
    """Ajoute à un état déjà produit par PartieFinale.etat() les champs
    communs aux deux étapes d'entraînement (issue #496) : étape active,
    lignes de démonstration disponibles pour cette finale et nom de la
    ligne actuellement retenue (menu « Ligne », points 5/13/16). Utilisé
    par la boucle principale de la partie libre ci-dessous, qui a déjà
    l'état sous la main sans avoir besoin de le recalculer via
    _etat_unifie."""
    return {
        **etat_partie,
        "etape": session["etape"],
        "lignes_demo": lignes_demo,
        "ligne_demo_choisie": ligne_pref[0],
    }


def _etat_unifie(session: dict, lignes_demo: list, ligne_pref: list) -> dict:
    """Construit l'état COMPLET de l'étape ACTIVE (partie libre ou
    démonstration) fusionné avec les champs communs aux deux (issue #496)
    — un seul évènement "finale_etat" pour les deux étapes, mémorisé par
    server.py comme avant (#484) : un rafraîchissement de page redonne
    donc toujours la bonne étape/position/commentaire/ligne choisie, sans
    plomberie supplémentaire (point 16). Met aussi à jour `ligne_pref[0]`
    depuis la démonstration active, pour qu'un futur changement d'étape
    sans ligne explicite (choisir à nouveau "Démonstration",
    "Recommencer l'étape") reprenne la MÊME ligne."""
    if session["etape"] == "partie_libre":
        base = session["partie"].etat()
    else:
        base = session["demo"].etat()
        if base.get("demo_ligne_fichier"):
            ligne_pref[0] = base["demo_ligne_fichier"]
    return _augmenter(base, session, lignes_demo, ligne_pref)


def _lancer_etape(
    session: dict, etape: str, entree: dict, jouer_fn_adversaire, juger_coup_fn, ligne_demo: str | None = None,
) -> None:
    """(Re)lance l'étape demandée TOUJOURS depuis la position de DÉPART de
    la finale (issue #496, points 6/7/14) — jamais depuis la position
    atteinte par l'étape précédente. Appelé sous `en_reflexion` par
    l'appelant (_handle_finale_action, qui envoie l'évènement résultant) :
    peut relancer l'ouverture de l'adversaire en partie libre (appel
    moteur, comme changer_camps_inverses) ; une démonstration ne calcule
    jamais de coup ici (seul "avancer" le fait)."""
    if etape == "partie_libre":
        from nicsoft.core.config_manager import load_config
        # Issue #496, point 15 : « Camps inversés » relu FRAIS ici, jamais
        # mémorisé depuis le lancement initial de la session — ce réglage
        # ne reprend effet qu'au lancement explicite d'une partie libre
        # (jamais pour « Jouer à partir d'ici », voir finale_demo_jouer_ici
        # dans _handle_finale_action, qui construit directement via
        # PartieFinale.depuis_demo, toujours côté normal).
        camps_inverses = bool(load_config().get("finales_camps_inverses", False))
        session["partie"] = nouvelle_partie(entree, camps_inverses, jouer_fn_adversaire, juger_coup_fn)
        session["demo"] = None
    else:
        session["demo"] = finale_demo_session.demarrer_demo(
            entree["fen"], entree["camp_alain"], entree.get("categorie", "finale"), ligne_demo,
        )
        session["partie"] = None
    session["etape"] = etape


def _handle_finale_action(
    ctx: dict, action: dict, back_requested: threading.Event,
    en_reflexion: threading.Event, autre_finale_requested: threading.Event,
) -> None:
    """Traite une action reçue pendant l'attente du coup d'Alain (fil
    `_actions_watcher`, voir _run_finale) — toujours suivie d'un réveil de
    `vb.await_move()` via `kill_switch` pour que la boucle principale
    relise l'état à jour sans délai. `ctx` (dict construit une seule fois
    par _run_finale) porte tout le contexte partagé : `session` (étape
    active, voir _lancer_etape/_etat_unifie), `partie_lock`, `vb`,
    `indice`, `entree`, `jouer_fn`/`jouer_fn_adversaire`/`juger_coup_fn`,
    `lignes_demo`/`ligne_pref` (issue #496).

    Les actions qui modifient `session["partie"]` (partie libre) peuvent
    s'exécuter EN PARALLÈLE de la boucle principale de _run_finale, qui
    avance la même partie (coup d'Alain puis réponse du moteur, ~1s) sur
    un fil séparé ; `partie_lock` sérialise ces deux accès. `en_reflexion`
    (posé par la boucle principale pendant cette fenêtre) fait en plus
    ignorer PUREMENT la demande si elle arrive pendant la réflexion —
    comportement demandé explicitement par #482, pas seulement une
    protection technique. Les actions propres à la démonstration
    n'ont, elles, jamais de concurrence avec la boucle principale (qui ne
    touche `session["demo"]` sous aucun prétexte, voir sa docstring) —
    `en_reflexion` n'y sert que d'indicateur visuel cohérent avec le reste
    de l'écran pendant un calcul Stockfish (point 9).

    "Retour au menu"/"Choisir une autre finale" : inchangés depuis #482/
    #484 (voir leurs commentaires détaillés dans les versions précédentes
    de ce fichier, docs/contexte/finales.md)."""
    session       = ctx["session"]
    partie_lock   = ctx["partie_lock"]
    vb            = ctx["vb"]
    indice        = ctx["indice"]
    entree        = ctx["entree"]
    jouer_fn      = ctx["jouer_fn"]
    jouer_fn_adv  = ctx["jouer_fn_adversaire"]
    juger_coup_fn = ctx["juger_coup_fn"]
    lignes_demo   = ctx["lignes_demo"]
    ligne_pref    = ctx["ligne_pref"]

    atype = action.get("type", "")
    if atype == "back_menu":
        back_requested.set()
        _bump_finale_generation()
    elif atype == "finale_autre_finale":
        back_requested.set()
        autre_finale_requested.set()
    elif atype == "finale_reprendre_coup":
        if not en_reflexion.is_set() and session["etape"] == "partie_libre":
            with partie_lock:
                repris = session["partie"].reprendre_mon_coup()
                etat = _etat_unifie(session, lignes_demo, ligne_pref) if repris else None
            if repris:
                send_event("finale_etat", {**etat, "reflexion": False})
                indice.notifier(session["partie"], partie_lock)
    elif atype == "finale_indice_toggle":
        # Case « Indice : coup à jouer » (issue #487) : sans effet hors
        # partie libre (démonstration, point 15 — grisée côté écran).
        if session["etape"] == "partie_libre":
            indice.set_enabled(bool(action.get("value")))
            indice.notifier(session["partie"], partie_lock)
    elif atype == "finale_accepter_nulle":
        if not en_reflexion.is_set() and session["etape"] == "partie_libre":
            with partie_lock:
                partie = session["partie"]
                accepte = bool(
                    partie.cinquante_coups
                    and partie.cinquante_coups.get("qui_defend") == "ordinateur"
                )
                if accepte:
                    partie.fin = {"gagnant": None, "raison": RAISON_NULLE_CINQUANTE_ACCEPTEE}
                etat = _etat_unifie(session, lignes_demo, ligne_pref) if accepte else None
            if accepte:
                send_event("finale_etat", {**etat, "reflexion": False})
                indice.notifier(session["partie"], partie_lock)
    elif atype == "finale_camps_inverses":
        # Sans effet hors partie libre (issue #496, point 15 — grisée côté
        # écran pendant une démonstration).
        if not en_reflexion.is_set() and session["etape"] == "partie_libre":
            en_reflexion.set()
            with partie_lock:
                applique = session["partie"].changer_camps_inverses(bool(action.get("value")))
                etat = _etat_unifie(session, lignes_demo, ligne_pref)
            en_reflexion.clear()
            send_event("finale_etat", {**etat, "reflexion": False})
            indice.notifier(session["partie"], partie_lock)
            if applique:
                from nicsoft.core.config_manager import save_config
                save_config({"finales_camps_inverses": etat["camps_inverses"]})
    elif atype in ("finale_etape_choisir", "finale_etape_recommencer", "finale_demo_ligne_choisir"):
        # Issue #496, points 6/7/13 : choisir une étape, "Recommencer
        # l'étape" (la même étape, depuis le début) ou une ligne du menu
        # "Ligne" (relance TOUJOURS la démonstration) — la confirmation
        # côté écran ("partie non terminée, continuer ?") a déjà eu lieu
        # avant l'envoi de cette action ; le serveur l'exécute telle
        # quelle, sans jamais la redemander.
        if not en_reflexion.is_set():
            if atype == "finale_etape_recommencer":
                etape_cible = session["etape"]
            elif atype == "finale_demo_ligne_choisir":
                etape_cible = "demonstration"
            else:
                demandee = action.get("etape")
                etape_cible = demandee if demandee in ("demonstration", "partie_libre") else session["etape"]
            if atype == "finale_demo_ligne_choisir":
                ligne_demandee = action.get("fichier")
            elif etape_cible == "demonstration":
                ligne_demandee = ligne_pref[0]
            else:
                ligne_demandee = None
            en_reflexion.set()
            with partie_lock:
                _lancer_etape(session, etape_cible, entree, jouer_fn_adv, juger_coup_fn, ligne_demandee)
                etat = _etat_unifie(session, lignes_demo, ligne_pref)
            en_reflexion.clear()
            send_event("finale_etat", {**etat, "reflexion": False})
            if etape_cible == "partie_libre":
                indice.notifier(session["partie"], partie_lock)
            else:
                indice.invalider()
            vb.discard_pending_moves()
    elif atype == "finale_demo_avancer":
        if not en_reflexion.is_set() and session["etape"] == "demonstration":
            with partie_lock:
                demo = session["demo"]
                calcul_moteur = (
                    demo.fin is None and demo.cursor >= len(demo.moves) and demo.source == "stockfish"
                )
                etat_avant = _etat_unifie(session, lignes_demo, ligne_pref)
            if calcul_moteur:
                # Issue #496, point 9 : l'écran reste utilisable pendant le
                # calcul (back_menu n'est jamais bloqué par en_reflexion,
                # voir son branch ci-dessus) — indicateur "réflexion"
                # réutilisé tel quel (même esprit que la réponse de
                # l'adversaire en partie libre, #482).
                en_reflexion.set()
                send_event("finale_etat", {**etat_avant, "reflexion": True})
            with partie_lock:
                session["demo"].avancer(jouer_fn)
                etat = _etat_unifie(session, lignes_demo, ligne_pref)
            if calcul_moteur:
                en_reflexion.clear()
            send_event("finale_etat", {**etat, "reflexion": False})
    elif atype == "finale_demo_reculer":
        if not en_reflexion.is_set() and session["etape"] == "demonstration":
            with partie_lock:
                session["demo"].reculer()
                etat = _etat_unifie(session, lignes_demo, ligne_pref)
            send_event("finale_etat", {**etat, "reflexion": False})
    elif atype == "finale_demo_debut":
        if not en_reflexion.is_set() and session["etape"] == "demonstration":
            with partie_lock:
                session["demo"].debut()
                etat = _etat_unifie(session, lignes_demo, ligne_pref)
            send_event("finale_etat", {**etat, "reflexion": False})
    elif atype == "finale_demo_jouer_ici":
        # « Jouer à partir d'ici » (issue #496, point 12) : bascule la
        # session en partie libre depuis la position ATTEINTE par la
        # démonstration (jamais depuis la position de départ) — ignoré si
        # la position affichée est déjà terminée (bouton inactif côté
        # écran ; défensif ici aussi).
        if not en_reflexion.is_set() and session["etape"] == "demonstration":
            en_reflexion.set()
            with partie_lock:
                demo = session["demo"]
                if demo.fin is None:
                    board_actuel, coups_herites = demo.jouer_a_partir_d_ici()
                    session["partie"] = PartieFinale.depuis_demo(
                        entree["fen"], entree["camp_alain"], entree.get("categorie", "finale"),
                        board_actuel, coups_herites, jouer_fn_adv, juger_coup_fn,
                    )
                    session["demo"] = None
                    session["etape"] = "partie_libre"
                etat = _etat_unifie(session, lignes_demo, ligne_pref)
            en_reflexion.clear()
            send_event("finale_etat", {**etat, "reflexion": False})
            if session["etape"] == "partie_libre":
                indice.notifier(session["partie"], partie_lock)
                # Aucun clic n'est censé avoir pu atteindre l'échiquier
                # pendant la démonstration (point 11) — vidage défensif
                # seulement, avant que la boucle principale ne reprenne
                # l'attente d'un coup sur cette toute nouvelle partie.
                vb.discard_pending_moves()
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

    # Issue #496, étape 4a : lignes de démonstration de la position de
    # DÉPART — calculées UNE SEULE FOIS par session (jamais recalculées à
    # chaque coup/changement d'étape, point 14), incluses dans CHAQUE
    # "finale_etat" (menu "Ligne", points 5/13). L'étape initiale suit le
    # point 5 : "Démonstration" s'il existe au moins une ligne VALIDE pour
    # cette position, sinon "Partie libre" (comportement strictement
    # inchangé depuis #481 quand aucune recette n'existe).
    lignes_demo = finale_demo_session.lignes_demo_disponibles(entree["fen"])
    ligne_pref = [None]
    partie_lock = threading.Lock()
    session = {"etape": None, "partie": None, "demo": None}
    if any(l["valide"] for l in lignes_demo):
        session["demo"] = finale_demo_session.demarrer_demo(
            entree["fen"], entree["camp_alain"], entree.get("categorie", "finale"), None,
        )
        session["etape"] = "demonstration"
        ligne_pref[0] = session["demo"].ligne_fichier
    else:
        session["partie"] = nouvelle_partie(entree, camps_inverses, jouer_fn_adversaire, juger_coup_fn)
        session["etape"] = "partie_libre"

    vb = VirtualBoard()
    set_virtual_board(vb)
    set_nl_inst_ref(vb)

    send_event("finale_etat", {**_etat_unifie(session, lignes_demo, ligne_pref), "reflexion": False})
    if session["etape"] == "partie_libre":
        indice.notifier(session["partie"], partie_lock)

    back_requested = threading.Event()
    # Posé entre l'acceptation du coup d'Alain et le retour du trait (coup
    # de l'ordinateur joué, ou fin de partie directe) — voir
    # _handle_finale_action ci-dessus et docs/contexte/finales.md (#482).
    # Réutilisé tel quel pendant un calcul Stockfish de démonstration (#496).
    en_reflexion = threading.Event()
    # "Choisir une autre finale" (issue #484) : distingue ce retour de
    # "back_menu" à la toute fin de la fonction, pour afficher l'écran de
    # choix plutôt que le menu principal (jamais les deux à la fois,
    # back_requested suffit à sortir de la boucle ci-dessous).
    autre_finale_requested = threading.Event()

    ctx = {
        "session": session, "partie_lock": partie_lock, "vb": vb, "indice": indice,
        "entree": entree, "jouer_fn": jouer_fn, "jouer_fn_adversaire": jouer_fn_adversaire,
        "juger_coup_fn": juger_coup_fn, "lignes_demo": lignes_demo, "ligne_pref": ligne_pref,
    }

    def _actions_watcher():
        while not back_requested.is_set():
            action = get_action(timeout=0.3)
            if action is None:
                continue
            _handle_finale_action(ctx, action, back_requested, en_reflexion, autre_finale_requested)

    watcher = threading.Thread(target=_actions_watcher, daemon=True, name="finale_actions_watcher")
    watcher.start()

    while not back_requested.is_set() and generation == _current_finale_generation():
        with partie_lock:
            etape_actuelle = session["etape"]
            partie = session["partie"]
        if etape_actuelle != "partie_libre" or partie is None:
            # Démonstration en cours (issue #496) : navigation entièrement
            # gérée par _actions_watcher ci-dessus — rien à attendre ici,
            # juste un réveil périodique pour constater un changement
            # d'étape ou un retour au menu.
            time.sleep(0.1)
            continue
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
            continue  # réveillé par _actions_watcher (reprendre/nulle/back_menu/changement d'étape)
        if back_requested.is_set():
            break
        with partie_lock:
            if session["etape"] != "partie_libre" or session["partie"] is not partie:
                # L'étape (ou la partie libre elle-même — "Jouer à partir
                # d'ici"/"Recommencer l'étape") a changé pendant l'attente
                # de ce coup (issue #496) : il concernait une position
                # désormais abandonnée, jamais rejoué contre la nouvelle.
                continue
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
            send_event("finale_etat", {**_augmenter(etat_alain, session, lignes_demo, ligne_pref), "reflexion": False})
            indice.notifier(partie, partie_lock)
            with partie_lock:
                # Issue #496 (correctif E, point 17) : jugement calculé ET
                # ENVOYÉ sous le MÊME partie_lock — jamais séparément,
                # sinon un "Reprendre mon coup" reçu entre les deux (non
                # bloqué par en_reflexion, déjà retombé juste au-dessus)
                # peut modifier `partie` après la lecture de l'état mais
                # AVANT son envoi, qui réafficherait alors un instant
                # cette position déjà périmée par-dessus celle, plus
                # récente, de la reprise. En gardant tout sous le même
                # verrou, l'éventuelle reprise concurrente (elle aussi sous
                # partie_lock, voir finale_reprendre_coup ci-dessus)
                # attend que ce bloc se termine, donc n'envoie SON propre
                # état qu'après — jamais l'inverse.
                jugement = partie.juger_dernier_coup_alain()
                if jugement is not None:
                    send_event(
                        "finale_etat",
                        {**_augmenter(partie.etat(), session, lignes_demo, ligne_pref), "reflexion": False},
                    )
            continue
        send_event("finale_etat", {**_augmenter(etat_alain, session, lignes_demo, ligne_pref), "reflexion": True})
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
        send_event("finale_etat", {**_augmenter(etat_final, session, lignes_demo, ligne_pref), "reflexion": False})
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

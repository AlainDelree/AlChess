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
from pathlib import Path

import chess

from nicsoft import config
from nicsoft.core.ihm_port import (
    send_event, set_app_state, get_action, get_app_state, set_virtual_board,
    is_board_connected, app_state_proxy as web_server,
)
from nicsoft.core.game_manager_modes.state import logger, get_virtual_mode, set_nl_inst_ref, set_virtual_mode
from nicsoft.engine.board_utils import san_ep
from nicsoft.modes.finales import (
    finale_coup_du, finale_demo_add, finale_demo_session, finale_demos, finale_enregistrement, finale_hasard,
    finale_indice, finale_pgn_import, finale_repetition, finale_signaler_erreurs, finale_stockfish_hasard,
    finale_tablebase, finale_verdict_estime, syzygy_tables,
)
from nicsoft.modes.finales.finale_adversaire_varie import choisir_coup_adversaire_varie
from nicsoft.modes.finales.finales import (
    add_finale, get_finales, get_finale_by_id, fusionner_mats_fournis,
    est_fournie, renommer_finale, supprimer_finale, nom_deja_utilise,
)
from nicsoft.modes.finales.finale_partie import (
    PartieFinale, etat_fin_partie, nouvelle_partie, camp_vers_str,
    RAISON_ECHEC_ET_MAT, RAISON_PAT, RAISON_MATERIEL_INSUFFISANT,
    RAISON_TRIPLE_REPETITION, RAISON_75_COUPS, RAISON_PROMOTION,
)
from nicsoft.niclink.nl_exceptions import ExitNicLink

# Étapes d'entraînement (issue #496 pour les deux premières, #500 pour les
# deux suivantes, #507 pour la dernière) — voir docs/contexte/finales.md.
# "repetition_guidee"/"repetition_sans_filet" réutilisent les MÊMES recettes
# PGN que "demonstration" (finale_demos.py) : c'est toujours la recette qui
# dit le coup à jouer tant qu'on la suit, jamais les tables/Stockfish
# (issue #500). "position_hasard" (issue #507) n'a jamais de recette ni de
# menu "Ligne" (voir ETAPES_AVEC_LIGNE, inchangé) : jamais ajoutée là.
ETAPE_DEMONSTRATION = "demonstration"
ETAPE_PARTIE_LIBRE = "partie_libre"
ETAPE_REPETITION_GUIDEE = "repetition_guidee"
ETAPE_REPETITION_SANS_FILET = "repetition_sans_filet"
ETAPE_POSITION_HASARD = "position_hasard"
ETAPES_REPETITION = (ETAPE_REPETITION_GUIDEE, ETAPE_REPETITION_SANS_FILET)
ETAPES_AVEC_LIGNE = (ETAPE_DEMONSTRATION,) + ETAPES_REPETITION
# Étapes qui se jouent comme la partie libre (issue #507, point 10 :
# hachures/indice/coup_du/adversaire varié/reprendre mon coup/50 coups) —
# réutilisé par _etape_libre_active/_etat_unifie/la boucle principale de
# _run_finale, jamais trois listes différentes à tenir synchronisées.
ETAPES_PARTIE_PURE = (ETAPE_PARTIE_LIBRE, ETAPE_POSITION_HASARD)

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


def _nouvelle_partie_pour_entree(entree: dict, camps_inverses: bool, jouer_fn_adversaire, juger_coup_fn) -> PartieFinale:
    """Construit la PartieFinale de départ pour `entree` (issue #512, point
    9) : une position tirée (« Tirer au hasard », écran « Nouvelle
    position ») dont le trait de départ revenait à l'adversaire a ce
    premier coup intégré DIRECTEMENT dans sa FEN (voir finale_tablebase.py/
    finale_stockfish_hasard.py::generer_position, "jamais un coup à
    pousser côté client") — invisible pour Alain, qui ne voyait jamais ce
    coup dans sa liste ("2. Re5+" au lieu de "1... Ba4 2. Re5+"). Rejoué ici
    dans l'historique affiché via `PartieFinale.depuis_demo` (même
    mécanique que « Jouer à partir d'ici », #496) : jamais annulable par
    « Reprendre mon coup », jamais compté comme un coup d'Alain — mêmes
    garanties qu'un coup hérité d'une démonstration. `entree` sans
    "fen_avant_premier_coup_force"/"premier_coup_force_uci" (bibliothèque,
    position posée/importée, ou tirage dont le trait revenait déjà à
    Alain) : comportement STRICTEMENT inchangé (nouvelle_partie())."""
    fen_avant = entree.get("fen_avant_premier_coup_force")
    coup_uci = entree.get("premier_coup_force_uci")
    if fen_avant and coup_uci:
        try:
            board_avant = chess.Board(fen_avant)
            move_force = chess.Move.from_uci(coup_uci)
        except ValueError:
            move_force = None
        if move_force is not None and move_force in board_avant.legal_moves:
            san_force = san_ep(board_avant, move_force)
            board_apres = board_avant.copy()
            board_apres.push(move_force)
            return PartieFinale.depuis_demo(
                fen_avant, entree["camp_alain"], entree.get("categorie", "finale"),
                board_apres, [san_force], jouer_fn_adversaire, juger_coup_fn,
            )
    return nouvelle_partie(entree, camps_inverses, jouer_fn_adversaire, juger_coup_fn)


def _avec_fournie_et_recettes(entries: list[dict], compteur: dict) -> list[dict]:
    """Ajoute à chaque entrée le champ "fournie" (issue #518, partie B,
    point 4) — SEULE la bibliothèque livrée avec AlChess (finales.est_fournie)
    l'a à True ; le client n'y affiche alors jamais les boutons renommer/
    supprimer, et le serveur les refuse de toute façon (voir
    finale_renommer/finale_supprimer) — et "recettes" (issue #526, point
    A.1/A.4) : nombre de recettes VALIDES pour cette position, lu dans
    `compteur` (finale_demos.compter_recettes_valides_par_position(),
    calculé UNE SEULE FOIS par l'appelant pour TOUTE la liste, jamais
    relu par finale ici — voir _finales_screen_payload)."""
    out = []
    for e in entries:
        entry = dict(e)
        entry["fournie"] = est_fournie(entry.get("id", ""))
        try:
            cle = finale_demos.position_cle(chess.Board(entry.get("fen", "")))
        except Exception:
            cle = None
        entry["recettes"] = compteur.get(cle, 0) if cle is not None else 0
        out.append(entry)
    return out


def _finales_screen_payload() -> dict:
    """Données de l'écran de choix (deux listes seulement, issue #484 —
    « Hachures »/« Camps inversés » ont déménagé dans l'écran de la partie,
    voir docs/contexte/finales.md). Issue #526, point A.4 : le dossier des
    recettes n'est parcouru qu'UNE SEULE FOIS pour toute la liste
    (compter_recettes_valides_par_position), pas une fois par entrée.
    Issue #528, partie B : case/champ « Enregistrer mes parties » — valeurs
    courantes de config.json (jamais localStorage) + indicateur d'un échec
    d'écriture survenu PENDANT une partie (persistant au niveau du
    PROCESS, voir _enregistrement_dernier_echec, jusqu'à la prochaine
    revalidation explicite du dossier, point 15)."""
    fusionner_mats_fournis()
    compteur = finale_demos.compter_recettes_valides_par_position()
    return {
        "finales": _avec_fournie_et_recettes(get_finales("finale"), compteur),
        "mats": _avec_fournie_et_recettes(get_finales("mat"), compteur),
        **_enregistrement_etat_event(),
        "enregistrer_echec_ecriture": _enregistrement_dernier_echec,
    }


# Issue #528, partie B — état transverse au PROCESS (jamais localStorage,
# jamais par session de partie) : un échec d'écriture survenu PENDANT une
# partie doit rester visible au RETOUR sur l'écran de choix (point 15),
# remis à zéro seulement par une action explicite d'Alain sur la case/le
# champ (voir finale_enregistrer_toggle/finale_enregistrer_dossier).
_enregistrement_dernier_echec = False


def _enregistrement_etat_event() -> dict:
    """Valeurs courantes de config.json pour la case/le champ — relues
    FRAIS à chaque appel, jamais mémorisées ailleurs (point 7). Issue #530,
    point 6 : un champ vide en config.json veut dire "dossier par défaut"
    mais ne doit jamais être affiché vide à Alain, qui ne saurait alors pas
    où sont enregistrées ses parties — le chemin complet RÉELLEMENT utilisé
    (`dossier_par_defaut()`) est affiché à sa place ; vider le champ
    revient donc à cet affichage (voir finale_enregistrer_dossier)."""
    from nicsoft.core.config_manager import load_config
    cfg = load_config()
    brut = cfg.get("finales_enregistrer_dossier", "") or ""
    return {
        "enregistrer_parties": bool(cfg.get("finales_enregistrer_parties", False)),
        "enregistrer_dossier": brut or str(finale_enregistrement.dossier_par_defaut()),
    }


def finale_enregistrer_toggle(action: dict) -> None:
    """Case « Enregistrer mes parties » (issue #528, point 8) — cocher
    revalide IMMÉDIATEMENT le dossier déjà enregistré (il peut être devenu
    invalide depuis la dernière fois, ex. supprimé) : refusé -> la case
    reste décochée, code d'erreur renvoyé (traduit côté écran, jamais de
    texte français brut). Décocher est toujours accepté (rien à valider).
    Écran de choix SEULEMENT (get_app_state() == "finales") — la case n'a
    de sens nulle part ailleurs."""
    global _enregistrement_dernier_echec
    if get_app_state() != "finales":
        return
    from nicsoft.core.config_manager import load_config, save_config
    _enregistrement_dernier_echec = False
    value = bool(action.get("value"))
    code = None
    if value:
        cfg = load_config()
        try:
            finale_enregistrement.valider_dossier(cfg.get("finales_enregistrer_dossier", ""))
        except finale_enregistrement.DossierRefuse as exc:
            code, value = exc.code, False
    save_config({"finales_enregistrer_parties": value})
    send_event("finale_enregistrer_etat", {**_enregistrement_etat_event(), "erreur_code": code})


def _nouvel_enregistrement_si_actif():
    """Issue #528, point 14 : lu UNE SEULE FOIS au lancement d'une session
    (`_run_finale`) — None si la case est décochée, sinon un
    EnregistrementPartie tout neuf sur le dossier déjà validé en
    config.json (jamais revalidé ici : la case vit sur l'écran de choix,
    où toute valeur acceptée a déjà été validée à l'écriture, voir
    finale_enregistrer_toggle/finale_enregistrer_dossier). Issue #530,
    point 4 : un dossier devenu invalide depuis (ex. supprimé/démonté
    pendant que la case était cochée) ne fait JAMAIS basculer silencieusement
    sur le dossier par défaut — rien n'est enregistré nulle part pour cette
    session (`None`, comme la case décochée), Alain est prévenu une fois
    (`_enregistrement_dernier_echec`, même mécanisme qu'un échec d'écriture
    en cours de partie) et le message fixe réapparaît à côté du champ
    « Dossier » au retour sur l'écran de choix."""
    from nicsoft.core.config_manager import load_config
    cfg = load_config()
    if not bool(cfg.get("finales_enregistrer_parties", False)):
        return None
    try:
        dossier = finale_enregistrement.valider_dossier(cfg.get("finales_enregistrer_dossier", ""))
    except finale_enregistrement.DossierRefuse:
        global _enregistrement_dernier_echec
        _enregistrement_dernier_echec = True
        return None
    return finale_enregistrement.EnregistrementPartie(dossier)


def finale_enregistrer_dossier(action: dict) -> None:
    """Champ « Dossier » (issue #528, point 8) — valide/crée immédiatement
    le chemin reçu ("~" accepté, vide -> dossier par défaut) ; refusé ->
    ancien réglage gardé tel quel (rien n'est écrit dans config.json), code
    d'erreur renvoyé. Écran de choix SEULEMENT."""
    global _enregistrement_dernier_echec
    if get_app_state() != "finales":
        return
    from nicsoft.core.config_manager import save_config
    _enregistrement_dernier_echec = False
    brut = (action.get("value") or "").strip()
    code = None
    try:
        finale_enregistrement.valider_dossier(brut)
    except finale_enregistrement.DossierRefuse as exc:
        code = exc.code
    else:
        save_config({"finales_enregistrer_dossier": brut})
    send_event("finale_enregistrer_etat", {**_enregistrement_etat_event(), "erreur_code": code})


def finale_renommer(action: dict) -> None:
    """« Renommer » une entrée D'ALAIN depuis l'écran de choix (issue
    #518, partie B, point 5) — même formulaire/vérifications
    qu'« Enregistrer » (nom obligatoire, avertissement si le nom existe
    déjà dans la même liste, accepté seulement si confirmé explicitement
    via `action["force"]`, même mécanique que finale_np_doublon) ;
    l'identifiant, la position (FEN) et le camp ne changent jamais. Refusée
    pour une position FOURNIE, inconnue, ou si la bibliothèque est
    illisible (get_finale_by_id renvoie alors None dans tous ces cas —
    message générique, jamais rien écrit)."""
    finale_id = action.get("id", "")
    entree = get_finale_by_id(finale_id)
    if entree is None or est_fournie(finale_id):
        send_event("finale_gestion_erreur", {"message_key": "finales.gestion.erreur.refuse"})
        return

    nom = (action.get("nom") or "").strip()
    if not nom:
        send_event("finale_gestion_erreur", {"message_key": "finales.gestion.erreur.nom_requis"})
        return
    description = (action.get("description") or "").strip()
    categorie = entree.get("categorie", "finale")

    if not action.get("force"):
        doublon = nom_deja_utilise(nom, categorie, exclude_id=finale_id)
        if doublon is not None:
            send_event("finale_gestion_doublon", {
                "id": finale_id, "nom": doublon.get("nom", ""),
                "nom_demande": nom, "description_demandee": description,
            })
            return

    renomme = renommer_finale(finale_id, nom, description)
    if renomme is None:
        send_event("finale_gestion_erreur", {"message_key": "finales.gestion.erreur.echec"})
        return
    logger.info("[FINALES] Entrée %r renommée : %r.", finale_id, nom)
    set_app_state("finales", _finales_screen_payload())


def finale_supprimer(action: dict) -> None:
    """« Supprimer » une entrée D'ALAIN depuis l'écran de choix (issue
    #518, partie B, point 6) — la confirmation (nom affiché, « Annuler »
    par défaut) est entièrement côté client ; cette fonction exécute
    directement la demande reçue, sans second aller-retour. Refusée pour
    une position FOURNIE, inconnue, ou bibliothèque illisible (même garde
    que finale_renommer)."""
    finale_id = action.get("id", "")
    if est_fournie(finale_id) or get_finale_by_id(finale_id) is None:
        send_event("finale_gestion_erreur", {"message_key": "finales.gestion.erreur.refuse"})
        return
    if not supprimer_finale(finale_id):
        send_event("finale_gestion_erreur", {"message_key": "finales.gestion.erreur.echec"})
        return
    logger.info("[FINALES] Entrée %r supprimée de la bibliothèque.", finale_id)
    set_app_state("finales", _finales_screen_payload())


# =============================================================================
# Issue #526 — « Garder une trace », étape 6 (1/2) : panneau « Recettes » de
# l'écran de choix (ajouter/lister/supprimer une recette PGN). Point 16 :
# ces trois actions ne sont acceptées QUE sur l'écran de choix des finales
# ("finales") — une demande reçue d'un autre écran (changement d'écran en
# vol côté client, ou action rejouée) est refusée sans rien écrire, jamais
# une confiance dans ce que le client affiche.
# =============================================================================

def _autres_finales_meme_position(finale_id: str, board: chess.Board) -> list[str]:
    """Noms des AUTRES entrées de la bibliothèque (toute catégorie) qui
    partagent la même position de départ que `board` (issue #526, point
    C.11) — pour que la confirmation de suppression d'une recette signale
    qu'une autre finale la perd aussi (une recette est associée par
    position, jamais par id, voir finale_demos.py)."""
    cible = finale_demos.position_cle(board)
    noms = []
    for e in get_finales():
        if e.get("id") == finale_id:
            continue
        try:
            if finale_demos.position_cle(chess.Board(e.get("fen", ""))) == cible:
                noms.append(e.get("nom", e.get("id", "")))
        except Exception:
            continue
    return noms


def _recettes_etat_payload(finale_id: str, entree: dict, board: chess.Board) -> dict:
    """Charge commune des 3 points d'émission de "finale_recettes_etat"
    (ouvrir/ajouter/supprimer) — "fen"/"camp_alain" ajoutés par l'issue
    #527 (partie B) : l'écran de saisie "Jouer les coups" (point 7) en a
    besoin pour afficher la position de départ ET l'orienter du bon côté,
    sans aucun aller-retour serveur supplémentaire à l'ouverture."""
    return {
        "id": finale_id,
        "nom": entree.get("nom", finale_id),
        "fen": entree["fen"],
        "camp_alain": entree.get("camp_alain", "blancs"),
        "recettes": finale_demo_add.lister_recettes_pour_gestion(board),
        "autres_finales": _autres_finales_meme_position(finale_id, board),
    }


def finale_recettes_ouvrir(action: dict) -> None:
    """Ouvre le panneau « Recettes » d'une finale (issue #526, point A.2/
    A.3) — jamais mémorisé côté serveur (set_app_state), un rechargement de
    page ramène simplement aux deux listes (voir docs/contexte/finales.md) :
    `send_event` suffit, sans ajouter de branche de mémorisation."""
    if get_app_state() != "finales":
        send_event("finale_recette_erreur", {"message_key": "finales.recettes.erreur.ecran"})
        return
    finale_id = action.get("id", "")
    entree = get_finale_by_id(finale_id)
    if entree is None:
        send_event("finale_recette_erreur", {"message_key": "finales.recettes.erreur.finale_inconnue"})
        return
    board = chess.Board(entree["fen"])
    send_event("finale_recettes_etat", _recettes_etat_payload(finale_id, entree, board))


def finale_recette_ajouter(action: dict) -> None:
    """Ajoute, en une fois, toutes les parties légales du texte PGN fourni
    qui partent de la position de `id` (issue #526, points B.5 à B.9) —
    texte déjà lu CÔTÉ NAVIGATEUR (fichier choisi ou collé, jamais un
    chemin transmis), mêmes limites que l'écran « Nouvelle position »
    (finale_pgn_import.MAX_TAILLE_OCTETS/MAX_PARTIES — config.
    FINALE_DEMO_AJOUT_MAX_OCTETS, propre à l'ancien module jamais branché,
    est retiré par cette même issue)."""
    if get_app_state() != "finales":
        send_event("finale_recette_erreur", {"message_key": "finales.recettes.erreur.ecran"})
        return
    finale_id = action.get("id", "")
    entree = get_finale_by_id(finale_id)
    if entree is None:
        send_event("finale_recette_erreur", {"message_key": "finales.recettes.erreur.finale_inconnue"})
        return
    texte = action.get("texte") or ""
    if len(texte.encode("utf-8")) > finale_pgn_import.MAX_TAILLE_OCTETS:
        send_event("finale_recette_erreur", {"message_key": "finales.np.erreur.pgn_trop_grand"})
        return
    board = chess.Board(entree["fen"])
    resultat = finale_demo_add.ajouter_recettes(entree.get("nom", finale_id), board, texte)
    send_event("finale_recette_resultat", resultat)
    send_event("finale_recettes_etat", _recettes_etat_payload(finale_id, entree, board))
    if resultat["ajoutees"]:
        logger.info(
            "[FINALES] %d recette(s) ajoutée(s) à %r.", len(resultat["ajoutees"]), finale_id,
        )
        set_app_state("finales", _finales_screen_payload())


def finale_recette_supprimer(action: dict) -> None:
    """Supprime (déplace vers le sous-dossier "supprimees") une recette de
    `id` (issue #526, points C.11 à C.14) — `fichier` doit être le nom
    EXACT d'une recette de CETTE finale (revérifié par
    finale_demo_add.supprimer_recette, jamais une confiance dans ce que le
    client envoie)."""
    if get_app_state() != "finales":
        send_event("finale_recette_erreur", {"message_key": "finales.recettes.erreur.ecran"})
        return
    finale_id = action.get("id", "")
    entree = get_finale_by_id(finale_id)
    if entree is None:
        send_event("finale_recette_erreur", {"message_key": "finales.recettes.erreur.finale_inconnue"})
        return
    board = chess.Board(entree["fen"])
    fichier = action.get("fichier", "")
    if not finale_demo_add.supprimer_recette(board, fichier):
        send_event("finale_recette_erreur", {"message_key": "finales.recettes.erreur.supprimer"})
        return
    logger.info("[FINALES] Recette %r supprimée (%r).", fichier, finale_id)
    send_event("finale_recettes_etat", _recettes_etat_payload(finale_id, entree, board))
    set_app_state("finales", _finales_screen_payload())


def _hasard_disponible(entree: dict) -> bool:
    """Issue #507, point 9 : « Position au hasard » seulement pour une
    finale de la BIBLIOTHÈQUE — "id" présent (jamais une position posée/
    importée : core/game_manager_modes/finale_np.py::launch_finale_posee
    construit toujours une entrée AD HOC sans "id") et jamais pour un mat
    (categorie == "mat" : le but y est le mat avec un matériel souvent
    minimal, pas la préservation d'un "résultat" au sens de
    finale_hasard.py). Revérifié côté serveur (_handle_finale_action),
    jamais une confiance dans le grisage côté écran."""
    return "id" in entree and entree.get("categorie", "finale") != "mat"


def _hasard_raison(entree: dict) -> str | None:
    """Raison affichée sous le choix grisé (issue #507, point 9) — None si
    disponible."""
    if "id" not in entree:
        return "posee"
    if entree.get("categorie", "finale") == "mat":
        return "mat"
    return None


def _verifier_position_hasard(board: chess.Board, camp_alain: str, evaluer_fn) -> dict:
    """`verifier_position(board, camp_alain) -> {"game_over_info","verdict",
    "verdict_source"}` injecté dans finale_hasard.generer_position_hasard
    (issue #507, points 8/14) : tables Syzygy LOCALES d'abord (verdict SÛR,
    "verdict_source": "local" — MÊME NOM que finale_tablebase.py, voir le
    piège documenté dans finale_hasard.py), JAMAIS le service Lichess en
    ligne (un tirage peut faire jusqu'à config.FINALE_HASARD_MAX_ESSAIS
    essais) — repli estimation Stockfish (finale_stockfish_hasard.
    info_pour_alain, "verdict_source": "stockfish") SEULEMENT si les tables
    locales ne couvrent pas la position. `evaluer_fn(board) -> (int,int,int)
    | None` : probabilités WDL (victoire, nulle, défaite) /1000 du point de
    vue du camp au trait, même convention que EngineManager.evaluate()
    ["wdl"] (voir finale_stockfish_hasard.py)."""
    game_over_info = etat_fin_partie(board)
    camp_alain_color = chess.WHITE if camp_alain == "blancs" else chess.BLACK
    dtz = syzygy_tables.probe_dtz(board)
    if dtz is not None:
        if dtz == 0:
            verdict = "nulle"
        else:
            gagnant_color = board.turn if dtz > 0 else (not board.turn)
            verdict = "gagnant" if gagnant_color == camp_alain_color else "perdant"
        return {"game_over_info": game_over_info, "verdict": verdict, "verdict_source": "local"}
    info = finale_stockfish_hasard.info_pour_alain(board, camp_alain_color, evaluer_fn)
    return {
        "game_over_info": game_over_info,
        "verdict": info["categorie"] if info else None,
        "verdict_source": "stockfish" if info else None,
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


def _demarrer_session_finale(entree: dict, camps_inverses: bool, nom_key: str | None = None) -> None:
    """Partie commune à launch_finale()/launch_finale_posee() ci-dessous
    (issue #505) — appelée avec _finale_launch_lock déjà tenu par
    l'appelant : joint l'éventuel fil encore actif de la session
    précédente, vide l'action_queue, bascule la génération, lit les
    réglages d'aide FRAIS depuis config.json (jamais `camps_inverses`,
    toujours résolu par l'appelant — voir launch_finale_posee, point 11)
    et démarre le fil de jeu. `nom_key` : clé i18n du nom affiché à la
    place de `entree["nom"]` — vide pour une position posée/importée, qui
    n'est jamais dans la bibliothèque (voir core/game_manager_modes/
    finale_np.py). Issue #528, point 13 : `nom_key` est aussi posé sur
    `entree` lui-même (jamais transmis à _run_finale autrement) — seul
    moyen pour _titre_enregistrement() de distinguer une position placée
    d'une position importée, qu'elle ne voit sinon jamais différemment
    (entree["source"] n'existe que côté finale_np.py, jamais recopié ici).

    Issue #538 : le join() de l'ancien fil doit passer AVANT le drain de
    l'action_queue, jamais après (ordre inverse d'avant cette issue) — si
    un "back_menu" destiné à CETTE ancienne session est encore dans la
    queue au moment de ce lancement (son propre fil _actions_watcher pas
    encore programmé pour le lire, ex. sous forte charge), le drain le
    supprimait AVANT qu'il ait pu être délivré : l'ancien fil restait
    alors bloqué pour toujours dans vb.await_move() (plus personne ne
    pose jamais plus rien sur CET ancien plateau), avec son propre
    _actions_watcher toujours vivant et toujours en train de lire dans la
    MÊME queue partagée — capable de voler à tort une action destinée à
    la session suivante (cause réelle de #534/#537, reproduite de façon
    déterministe : la nouvelle session affichait alors la position/le
    résultat PÉRIMÉS de l'ancienne). En attendant d'abord ici, le
    "back_menu" déjà envoyé (par l'appelant, avant ce lancement) a une
    vraie chance d'être lu par l'ancien fil avant que la queue ne soit
    vidée, qui ne reste alors nécessaire que pour les restes qu'il laisse
    lui-même derrière lui une fois réellement terminé."""
    global _finale_thread
    from nicsoft.core.config_manager import load_config

    entree["nom_key"] = nom_key

    if _finale_thread is not None and _finale_thread.is_alive():
        _finale_thread.join(timeout=3.0)

    while True:
        try:
            web_server.action_queue.get_nowait()
        except _queue.Empty:
            break  # queue vidée — fin normale du drain avant de démarrer la session

    generation = _bump_finale_generation()
    logger.info("[FINALES] Démarrage demandé (id=%s, génération=%d)", entree.get("id"), generation)

    cfg = load_config()
    hachures_pref = bool(cfg.get("finales_hachures", True))
    indice_pref = bool(cfg.get("finales_indice", False))
    coup_du_pref = bool(cfg.get("finales_coup_du", True))
    adversaire_varie_pref = bool(cfg.get("finales_adversaire_varie", True))
    montrer_resultat_pref = bool(cfg.get("finales_montrer_resultat", True))
    signaler_erreurs_pref = bool(cfg.get("finales_signaler_erreurs", False))
    payload = {
        "nom":                    "" if nom_key else entree.get("nom", ""),
        "categorie":              entree.get("categorie", "finale"),
        "hachures_pref":          hachures_pref,
        "indice_pref":            indice_pref,
        "coup_du_pref":           coup_du_pref,
        "adversaire_varie_pref":  adversaire_varie_pref,
        "montrer_resultat_pref":  montrer_resultat_pref,
        "signaler_erreurs_pref":  signaler_erreurs_pref,
        # Issue #518, partie A, point 3 : les deux cases ci-dessus
        # n'existent QUE pour une position placée/importée/tirée ("id"
        # absent de `entree`) — jamais pour une finale de la BIBLIOTHÈQUE,
        # fixé pour toute la session comme "camps_inverses_dispo" ci-dessous.
        "aides_resultat_dispo":   "id" not in entree,
        # Issue #507, point 1 : une position posée/importée ("id" absent de
        # `entree`) garde TOUJOURS la couleur choisie par Alain — la case
        # « Camps inversés » reste grisée pendant TOUTE la session, quelle
        # que soit la façon de relancer (voir _lancer_etape ci-dessous).
        "camps_inverses_dispo":  "id" in entree,
        # Issue #507, point 9 : disponibilité de l'étape « Position au
        # hasard », fixée pour toute la session (jamais recalculée à la
        # volée) — jamais pour un mat ni une position posée/importée.
        "hasard_dispo":           _hasard_disponible(entree),
        "hasard_raison":          _hasard_raison(entree),
        # Issue #508, point 15 : une position TIRÉE au hasard (écran
        # « Nouvelle position ») — "origine"/"tirage_methode"/
        # "tirage_resultat" permettent à l'écran de montrer le bon titre et
        # les bons boutons (point 14), et à cette fonction (voir
        # jouer_fn_adversaire ci-dessous) de reconnaître une position tirée
        # avec les TABLES, seul cas où l'adversaire doit jouer le meilleur
        # coup des tables plutôt que l'adversaire normal (point 12).
        "origine":                entree.get("origine"),
        "tirage_methode":         entree.get("tirage_methode"),
        "tirage_resultat":        entree.get("tirage_resultat"),
        # Point 12 : grisée (sans modifier le réglage mémorisé) pour une
        # position tirée avec les tables — l'adversaire y joue TOUJOURS le
        # meilleur coup des tables, jamais une défense variée.
        "adversaire_varie_dispo": not (entree.get("origine") == "tirage" and entree.get("tirage_methode") == "tables"),
    }
    if nom_key:
        payload["nom_key"] = nom_key
    set_app_state("finale_playing", payload)
    _finale_thread = threading.Thread(
        target=_run_finale,
        args=(entree, camps_inverses, generation, indice_pref),
        daemon=True, name="finale_session",
    )
    _finale_thread.start()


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

        from nicsoft.core.config_manager import load_config
        camps_inverses = bool(load_config().get("finales_camps_inverses", False))
        _demarrer_session_finale(entree, camps_inverses)


def launch_finale_posee(fen: str, camp_alain: str, nom_key: str) -> None:
    """Lance directement une partie de finale depuis une position POSÉE ou
    IMPORTÉE (écran « Nouvelle position », issue #505, point 10) — entrée
    ad hoc sans "id" (jamais dans la bibliothèque) : les éventuelles
    recettes de démonstration associées à cette position sont malgré tout
    trouvées normalement, l'association se faisant par disposition des
    pièces + trait (voir finale_demos.py), jamais par id. Point 11 :
    `camps_inverses` TOUJOURS False ici — jamais le réglage mémorisé dans
    config.json, dont la valeur n'est ni lue ni modifiée par ce
    lancement : Alain joue exactement la couleur qu'il vient de choisir
    sur l'écran « Nouvelle position ». Même garde-fou mode virtuel que
    launch_finale() ci-dessus."""
    global _finale_thread
    with _finale_launch_lock:
        if not get_virtual_mode():
            logger.warning(
                "[FINALES] Lancement (position posée/importée) refusé : mode "
                "virtuel requis (échiquier physique pas encore pris en charge)."
            )
            send_event("finale_erreur", {"message_key": "finales.erreur.echiquier_physique"})
            return
        entree = {"fen": fen, "camp_alain": camp_alain, "categorie": "finale"}
        _demarrer_session_finale(entree, camps_inverses=False, nom_key=nom_key)


def launch_finale_tirage(resultat: dict, methode: str, reglages: dict) -> bool:
    """Lance directement une partie depuis une position TIRÉE au hasard
    (écran « Nouvelle position », « Tirer au hasard » — issue #508) —
    entrée ad hoc sans "id" (jamais dans la bibliothèque, mêmes garanties
    que launch_finale_posee : « Camps inversés »/« Position au hasard »
    toujours indisponibles, point 15, puisque `_hasard_disponible`/le
    garde-fou `finale_camps_inverses` ne regardent que `"id" in entree`).
    `methode` ("tables"/"stockfish") conditionne le comportement de
    l'adversaire (point 12/13, voir jouer_fn_adversaire dans _run_finale) ;
    `reglages` (mêmes clés que core/game_manager_modes/finale_np.py::
    _tirage[methode]) sont conservés pour « Autre position » (point 14,
    voir finale_tirage_autre dans _handle_finale_action). Même garde-fou
    mode virtuel que launch_finale()/launch_finale_posee.

    Retourne False (session NON démarrée, message d'erreur déjà envoyé) si
    le mode virtuel n'est pas actif — issue #513, point 2 : l'appelant
    (finale_np.py::finale_np_tirage_lancer) redessine alors lui-même
    l'écran « Nouvelle position », resté sinon figé sur « Tirage en
    cours… » (son indicateur `en_cours`, déjà remis à faux, n'était jamais
    réémis au navigateur faute d'un nouvel état)."""
    global _finale_thread
    with _finale_launch_lock:
        if not get_virtual_mode():
            logger.warning(
                "[FINALES] Lancement (position tirée au hasard) refusé : mode "
                "virtuel requis (échiquier physique pas encore pris en charge)."
            )
            send_event("finale_erreur", {"message_key": "finales.erreur.echiquier_physique"})
            return False
        entree = {
            "fen": resultat["fen"], "camp_alain": resultat["camp_alain"], "categorie": "finale",
            "origine": "tirage", "tirage_methode": methode, "tirage_resultat": resultat.get("resultat"),
            "tirage_reglages": reglages,
            # Issue #512, point 9 : voir _nouvelle_partie_pour_entree.
            "premier_coup_force_uci": resultat.get("premier_coup_force_uci"),
            "fen_avant_premier_coup_force": resultat.get("fen_avant_premier_coup_force"),
            # Issue #513, point 9 : voir _augmenter — l'affichage de la
            # mention "distance au mat non vérifiée" suit l'entrée, jamais
            # recalculé, jusqu'à la prochaine position (« Autre position »).
            "mat_pas_avant_ignore": bool(resultat.get("mat_pas_avant_ignore")),
        }
        nom_key = "finales.np.tirage.nom_tables" if methode == "tables" else "finales.np.tirage.nom_stockfish"
        _demarrer_session_finale(entree, camps_inverses=False, nom_key=nom_key)
        return True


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


class _ErreurCoordinator:
    """Calcule « Signaler mes erreurs » (issue #518, partie A, point 2) en
    arrière-plan — jamais dans le fil appelant, pour que l'aide n'ajoute
    AUCUN délai perceptible à la réponse de l'ordinateur (voir
    finale_signaler_erreurs.py pour la comparaison elle-même). Jeton de
    génération propre (même principe que _IndiceCoordinator ci-dessus) :
    un jugement dont le coup a été repris, ou dont la session a changé
    entre-temps, est ignoré, jamais affiché ni compté, même terminé après
    coup."""

    def __init__(self, evaluer_fn) -> None:
        self._evaluer_fn = evaluer_fn
        self._lock = threading.Lock()
        self._token = 0

    def nouveau_jeton(self) -> int:
        with self._lock:
            self._token += 1
            return self._token

    def invalider(self) -> None:
        with self._lock:
            self._token += 1

    def calculer_en_arriere_plan(
        self, token: int, fen_avant: str, board_apres, camp_alain_color: bool,
        session: dict, partie_lock: threading.Lock, partie_ref, lignes_demo: list, ligne_pref: list,
    ) -> None:
        def _calculer():
            try:
                board_avant = chess.Board(fen_avant)
                jugement = finale_signaler_erreurs.juger_erreur_alain(
                    board_avant, board_apres, camp_alain_color, self._evaluer_fn,
                )
            except Exception:
                jugement = None
            with self._lock:
                valide = self._token == token
            if not valide:
                return
            with partie_lock:
                if session.get("partie") is not partie_ref:
                    return
                session["erreur_signalee"] = jugement
                etat = _etat_unifie(session, lignes_demo, ligne_pref)
            send_event("finale_etat", {**etat, "reflexion": False})

        threading.Thread(target=_calculer, daemon=True, name="finale_erreur_worker").start()


class _ResultatActuelCoordinator:
    """Calcule en arrière-plan le verdict de la position ACTUELLE (issue
    #558) — jamais dans le fil appelant, pour ne jamais retarder un coup ni
    perturber l'adversaire/les autres aides (même principe que les
    coordinateurs ci-dessus). Réutilise TEL QUEL `finale_verdict_estime.
    verdict_estime_pour_alain` — la MÊME fonction que le verdict de la
    position de DÉPART (#518) et l'écran « Nouvelle position » (#505) —
    jamais une seconde logique de verdict.

    Jamais pour une finale de la BIBLIOTHÈQUE ("id" in entree, où ce
    verdict n'a aucun sens pédagogique — même garde que la position de
    départ) ; jamais si « Montrer le résultat » est décochée (config.json,
    relu FRAIS à CHAQUE appel, jamais mémorisé) — AUCUN calcul (ni tables
    ni moteur) dans ces deux cas, choix le plus simple pour le point 3 de
    l'issue (« case décochée : ... et aucun calcul »). Jeton de génération
    propre (même principe que _IndiceCoordinator) : un calcul encore en vol
    pour une position dépassée (coup suivant, « Reprendre mon coup »,
    « Autre position », changement d'étape, retour au menu) n'est jamais
    envoyé, même terminé après coup."""

    def __init__(self, evaluer_fn) -> None:
        self._evaluer_fn = evaluer_fn
        self._lock = threading.Lock()
        self._token = 0

    def invalider(self) -> None:
        with self._lock:
            self._token += 1

    def notifier(self, partie, partie_lock: threading.Lock, entree: dict) -> None:
        """À appeler après CHAQUE "finale_etat" envoyé pour une partie
        libre (ou une répétition sans filet après écart) dont la position a
        pu changer — jamais pour une démonstration/répétition encore sur sa
        recette (`partie` vaut alors None, voir leurs appelants) : invalide
        TOUJOURS d'abord tout calcul en cours, pour qu'un résultat tardif
        concernant la position d'avant ne soit jamais affiché."""
        with self._lock:
            self._token += 1
            token = self._token
        if partie is None or "id" in entree:
            return
        from nicsoft.core.config_manager import load_config
        if not load_config().get("finales_montrer_resultat", True):
            return
        with partie_lock:
            fen = partie.board.fen()
            camp_alain = camp_vers_str(partie.camp_alain)

        def _calculer():
            try:
                verdict = finale_verdict_estime.verdict_estime_pour_alain(fen, camp_alain, self._evaluer_fn)
            except Exception:
                logger.warning(
                    "[FINALES] Verdict de la position actuelle indisponible", exc_info=True,
                )
                verdict = None
            with self._lock:
                valide = self._token == token
            if valide:
                send_event("finale_resultat_actuel", {"resultat_actuel": verdict})

        threading.Thread(target=_calculer, daemon=True, name="finale_resultat_actuel_worker").start()


class _RepetitionVerdictCoordinator:
    """Calcule en arrière-plan le verdict ("aussi_valable"/"moins_bon") d'un
    coup refusé en répétition guidée (issue #500, point 10 ; comptage
    corrigé #502, point 1). DEUX niveaux de péremption, jamais confondus :

    - Session (jeton implicite = identité de `rep`, voir `nouveau_jeton`
      dans `_lancer_etape`/`finale_reprendre_coup`/"Recommencer" qui
      construisent toujours un NOUVEL objet `SessionRepetition`) : un
      verdict dont la session a changé (ligne/étape changée, « Recommencer
      l'étape », retour au menu) est ENTIÈREMENT ignoré — ni compté, ni
      affiché (`session.get("repetition") is not rep` ci-dessous).
    - Essai (`self._token`, bumpé par `nouveau_jeton()` à CHAQUE nouvel
      essai d'Alain sur la MÊME session) : un verdict périmé à ce niveau
      (essai suivant déjà arrivé) n'est JAMAIS affiché (pas de
      "finale_repetition_verdict"), mais compte quand même dans les
      compteurs de `rep` tant que la session elle-même n'a pas changé —
      c'est ce qui permet au résumé de fin de ligne de rester juste même
      quand Alain rejoue plus vite que le temps de calcul du verdict
      (issue #502 : jusque-là, un verdict périmé à ce niveau était jeté en
      entier, perdant l'erreur qu'il aurait dû compter). `finale_etat` est
      donc toujours renvoyé (compteurs/résumé à jour), avec le véritable
      état de réflexion courant (jamais un "False" figé qui effacerait à
      tort l'indicateur si un nouveau coup est en cours de traitement) —
      jamais le commentaire/l'indice affichés, qui restent ceux de
      `_etat_unifie`, donc toujours ceux de la position COURANTE, jamais
      écrasés par des données périmées.

    Jamais dans le fil appelant : l'annulation du coup refusé (revert
    visuel, même fen renvoyée) et le nouvel essai d'Alain ne doivent JAMAIS
    attendre ce calcul (point 11)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._token = 0

    def nouveau_jeton(self) -> int:
        """À appeler pour CHAQUE évènement qui rend périmé l'AFFICHAGE d'un
        verdict en vol : un nouvel essai (accepté ou refusé), un
        changement d'étape/de ligne, "Recommencer l'étape", ou la fin de la
        session."""
        with self._lock:
            self._token += 1
            return self._token

    def calculer_en_arriere_plan(
        self, token: int, fen_avant: str, move_joue: chess.Move, move_recette: chess.Move,
        evaluer_apres_fn, dtm_fn, rep: "finale_repetition.SessionRepetition", session: dict,
        partie_lock: threading.Lock, lignes_demo: list, ligne_pref: list, en_reflexion: threading.Event,
    ) -> None:
        def _calculer():
            verdict = finale_repetition.evaluer_coup_hors_recette(
                fen_avant, move_joue, move_recette, evaluer_apres_fn, dtm_fn,
            )
            with self._lock:
                affichable = self._token == token
            with partie_lock:
                if session.get("repetition") is not rep:
                    return  # session changée (ligne/étape/Recommencer) : entièrement ignoré
                rep.enregistrer_verdict(verdict)
                etat = _etat_unifie(session, lignes_demo, ligne_pref)
            send_event("finale_etat", {**etat, "reflexion": en_reflexion.is_set()})
            if affichable:
                send_event("finale_repetition_verdict", {"verdict": verdict})

        threading.Thread(target=_calculer, daemon=True, name="finale_repetition_verdict_worker").start()


def _augmenter(etat_partie: dict, session: dict, lignes_demo: list, ligne_pref: list) -> dict:
    """Ajoute à un état déjà produit par PartieFinale.etat() les champs
    communs aux quatre étapes d'entraînement (issue #496, étendu #500) :
    étape active, lignes de démonstration disponibles pour cette finale et
    nom de la ligne actuellement retenue (menu « Ligne », points 5/13/16,
    réutilisé par les deux répétitions depuis #500 point 4). Utilisé par la
    boucle principale de la partie libre/répétition sans filet après
    l'écart, qui a déjà l'état sous la main sans avoir besoin de le
    recalculer via _etat_unifie."""
    entree = session.get("entree") or {}
    return {
        **etat_partie,
        "etape": session["etape"],
        "lignes_demo": lignes_demo,
        "ligne_demo_choisie": ligne_pref[0],
        # Issue #512, point 6 : dernier échec de "Autre position" ({"code",
        # "reglages_actifs"} ou None) — message FIXE près du bouton (jamais
        # un toast), porté par CHAQUE évènement "finale_etat" (pas seulement
        # celui envoyé au moment de l'échec) pour qu'il survive à toute
        # action sans rapport (ex. un coup joué entre-temps).
        "tirage_erreur": session.get("tirage_erreur"),
        # Issue #513, point 7 : "origine"/"tirage_methode"/"tirage_resultat"
        # portés par CHAQUE "finale_etat" (pas seulement l'état de lancement
        # "finale_playing", figé une fois pour toutes) — le titre d'une
        # position tirée (app_finales.js) doit suivre LA POSITION AFFICHÉE,
        # y compris après « Autre position » (qui change entree["tirage_
        # resultat"] en place, voir _lancer_tirage_autre) et après un
        # rechargement de page (ce champ survit comme le reste de l'état,
        # mémorisé par server.py::send_event). `entree` partagé par
        # référence depuis _run_finale (session["entree"] = entree) : ses
        # mutations ultérieures sont donc visibles ici sans rien de plus.
        "origine": entree.get("origine"),
        "tirage_methode": entree.get("tirage_methode"),
        "tirage_resultat": entree.get("tirage_resultat"),
        # Issue #513, point 9 : voir finale_tablebase.py::generer_position
        # ("mat_pas_avant_ignore") — suit la même entrée, donc la même
        # position affichée, jamais recalculé ici.
        "mat_pas_avant_ignore": bool(entree.get("mat_pas_avant_ignore")),
        # Issue #518, partie A, point 2 : jugement courant de « Signaler
        # mes erreurs » ({"avant","apres","estimation"} ou None) — persiste
        # jusqu'au coup SUIVANT d'Alain ou « Reprendre mon coup » (voir
        # _run_finale/_handle_finale_action, jamais ici).
        "erreur_signalee": session.get("erreur_signalee"),
    }


def _rep_overlay_libre(rep: "finale_repetition.SessionRepetition", partie: PartieFinale) -> dict:
    """Issue #500, point 15 : champs répétition à fusionner PAR-DESSUS
    PartieFinale.etat() une fois qu'une répétition sans filet a divergé
    (voir SessionRepetition.diverged) — la partie continue "comme une
    partie libre" mais reste identifiée comme une répétition (étape
    inchangée, jamais "partie_libre", pour que le rechargement de page et
    le résumé final restent cohérents, point 20). `rep_resume` n'est
    rempli que lorsque PartieFinale.fin est atteint (point 17, "ou de la
    partie après un écart") — jamais avant."""
    resume = None
    if partie.fin is not None:
        resume = {
            "ligne_titre": rep.ligne_titre,
            "nb_coups": rep.coups_alain_joues + max(0, partie.etat()["coups_alain_joues"] - 1),
            "erreurs": rep.erreurs,
            "aides": rep.aides,
            "aussi_valables": None,
        }
    return {
        "rep_mode": rep.mode,
        "rep_erreurs": rep.erreurs,
        "rep_aides": rep.aides,
        "rep_aussi_valables": None,
        "rep_diverged": True,
        "rep_hint_dispo": False,
        "rep_hint_deja_utilise": False,
        "rep_commentaire": None,
        "rep_commentaire_coup": None,
        "ligne_titre": rep.ligne_titre,
        "ligne_fichier": rep.ligne_fichier,
        "rep_resume": resume,
    }


def _etat_unifie(session: dict, lignes_demo: list, ligne_pref: list) -> dict:
    """Construit l'état COMPLET de l'étape ACTIVE (partie libre,
    démonstration ou l'une des deux répétitions, issue #500) fusionné avec
    les champs communs à toutes (issue #496) — un seul évènement
    "finale_etat" pour les quatre étapes, mémorisé par server.py comme
    avant (#484) : un rafraîchissement de page redonne donc toujours la
    bonne étape/position/commentaire/ligne/compteurs/résumé choisis, sans
    plomberie supplémentaire (point 16, étendu point 20). Met aussi à jour
    `ligne_pref[0]` depuis la démonstration/répétition active, pour qu'un
    futur changement d'étape sans ligne explicite (choisir à nouveau la
    même étape, "Recommencer l'étape") reprenne la MÊME ligne (point 4)."""
    etape = session["etape"]
    if etape in ETAPES_PARTIE_PURE:
        base = session["partie"].etat()
    elif etape == ETAPE_DEMONSTRATION:
        base = session["demo"].etat()
        if base.get("demo_ligne_fichier"):
            ligne_pref[0] = base["demo_ligne_fichier"]
    else:
        rep = session["repetition"]
        if etape == ETAPE_REPETITION_SANS_FILET and rep.diverged:
            base = {**session["partie"].etat(), **_rep_overlay_libre(rep, session["partie"])}
        else:
            base = rep.etat()
        if rep.ligne_fichier:
            ligne_pref[0] = rep.ligne_fichier
    return _augmenter(base, session, lignes_demo, ligne_pref)


def _etape_libre_active(session: dict) -> bool:
    """True si l'étape active accepte les réglages de partie libre (Indice,
    « Montrer le coup que j'aurais dû jouer », Défenses variées, règle des
    50 coups) — la partie libre elle-même, « Position au hasard » (issue
    #507, point 10, même traitement qu'une partie libre de bout en bout),
    ou une répétition sans filet APRÈS un écart (issue #500, point 15 :
    "mêmes aides" dès cet instant, SAUF « Camps inversés », qui reste
    grisé même alors — voir docs/contexte/finales.md et PartieFinale.
    coups_herites, toujours > 0 dans ce cas)."""
    if session["etape"] in ETAPES_PARTIE_PURE:
        return True
    rep = session.get("repetition")
    return (
        session["etape"] == ETAPE_REPETITION_SANS_FILET
        and rep is not None and rep.diverged and session.get("partie") is not None
    )


def _demarrer_repetition(entree: dict, mode: str, ligne_demo: str | None) -> "finale_repetition.SessionRepetition | None":
    """Construit une SessionRepetition pour la position de DÉPART de
    `entree` (jamais la position atteinte par une étape précédente, point
    6) — None si aucune recette VALIDE n'existe pour cette position (point
    3, grisage côté écran — défensif ici aussi si un client en décalage le
    demande quand même) ou si la ligne demandée a été invalidée entre temps
    (fichier modifié/supprimé sur disque, même défense que
    finale_demo_session.demarrer_demo)."""
    board_depart = chess.Board(entree["fen"])
    lignes = finale_demos.lister_lignes_demo(board_depart)
    ligne_choisie = finale_demos.choisir_ligne_demo(lignes, ligne_demo)
    if ligne_choisie is None:
        return None
    pgn_path = Path(config.FINALE_DEMOS_DIR) / ligne_choisie["fichier"]
    pgn_moves = finale_demos.charger_ligne_demo(pgn_path, board_depart)
    if pgn_moves is None:
        return None
    intro, comments = finale_demos.charger_commentaires_demo(pgn_path, len(pgn_moves))
    return finale_repetition.SessionRepetition(
        board_depart, entree["camp_alain"], entree.get("categorie", "finale"), mode,
        pgn_moves, comments, intro, ligne_choisie["titre"], ligne_choisie["fichier"],
    )


def _lancer_etape(
    session: dict, etape: str, entree: dict, jouer_fn_adversaire, juger_coup_fn, ligne_demo: str | None = None,
) -> bool:
    """(Re)lance l'étape demandée TOUJOURS depuis la position de DÉPART de
    la finale (issue #496, points 6/7/14 ; étendu #500 point 4 aux deux
    répétitions) — jamais depuis la position atteinte par l'étape
    précédente. Appelé sous `en_reflexion` par l'appelant
    (_handle_finale_action, qui envoie l'évènement résultant) : peut
    relancer l'ouverture de l'adversaire en partie libre (appel moteur,
    comme changer_camps_inverses) ; une démonstration ne calcule jamais de
    coup ici (seul "avancer" le fait) ; une répétition ne joue PAS non plus
    ici l'éventuelle ouverture de l'adversaire (point 6, "avec une courte
    pause pour que le coup se voie") — c'est à l'appelant de le faire
    ENSUITE, après avoir envoyé l'état de lancement (voir
    _repetition_ouverture_adversaire).

    Retourne False (session laissée STRICTEMENT inchangée) si la répétition
    demandée n'a aucune recette valide pour cette position — l'appelant
    doit alors signaler l'erreur sans toucher à `session["etape"]` (point
    3, défense contre un client en décalage malgré le grisage côté
    écran)."""
    if etape == ETAPE_PARTIE_LIBRE:
        # Issue #507, point 1 : une position posée/importée ("id" absent de
        # `entree`) garde TOUJOURS la couleur choisie par Alain sur l'écran
        # « Nouvelle position », quelle que soit la façon de relancer la
        # partie libre (« Recommencer l'étape », ou changer d'étape puis
        # revenir) — le réglage mémorisé n'est alors NI lu NI modifié
        # (même règle qu'au lancement initial, voir finale_np.py::
        # launch_finale_posee). Pour une finale de la bibliothèque,
        # inchangé depuis #496, point 15 : relu FRAIS ici, jamais mémorisé
        # depuis le lancement initial de la session (ce réglage ne reprend
        # effet qu'au lancement explicite d'une partie libre — jamais pour
        # « Jouer à partir d'ici », voir finale_demo_jouer_ici ci-dessous,
        # qui construit directement via PartieFinale.depuis_demo, toujours
        # côté normal).
        if "id" in entree:
            from nicsoft.core.config_manager import load_config
            camps_inverses = bool(load_config().get("finales_camps_inverses", False))
        else:
            camps_inverses = False
        session["partie"] = _nouvelle_partie_pour_entree(entree, camps_inverses, jouer_fn_adversaire, juger_coup_fn)
        session["demo"] = None
        session["repetition"] = None
    elif etape == ETAPE_DEMONSTRATION:
        session["demo"] = finale_demo_session.demarrer_demo(
            entree["fen"], entree["camp_alain"], entree.get("categorie", "finale"), ligne_demo,
        )
        session["partie"] = None
        session["repetition"] = None
    else:
        mode = finale_repetition.MODE_GUIDEE if etape == ETAPE_REPETITION_GUIDEE else finale_repetition.MODE_SANS_FILET
        rep = _demarrer_repetition(entree, mode, ligne_demo)
        if rep is None:
            return False
        session["repetition"] = rep
        session["partie"] = None
        session["demo"] = None
    session["etape"] = etape
    return True


def _repetition_ouverture_adversaire(ctx: dict, rep: "finale_repetition.SessionRepetition") -> None:
    """Issue #500, point 6 : si la position de DÉPART de la répétition
    donne le trait à l'adversaire, il joue tout seul ce premier coup de la
    recette — MAIS avec la même courte pause visible que n'importe quel
    autre coup de l'adversaire pendant cette étape (jamais joué
    silencieusement dans SessionRepetition.__init__, contrairement à
    PartieFinale/SessionDemo). Appelé par _handle_finale_action juste après
    avoir envoyé l'état de lancement de l'étape — ne fait rien si c'est
    déjà le trait d'Alain ou si la ligne est déjà terminée (position de
    départ déjà un mat, cas limite défensif)."""
    session = ctx["session"]
    partie_lock = ctx["partie_lock"]
    lignes_demo = ctx["lignes_demo"]
    ligne_pref = ctx["ligne_pref"]
    en_reflexion = ctx["en_reflexion"]
    if rep.trait_est_alain() or rep.fin is not None:
        return
    en_reflexion.set()
    send_event("finale_etat", {**_etat_unifie(session, lignes_demo, ligne_pref), "reflexion": True})
    time.sleep(config.FINALE_REPETITION_PAUSE_S)
    with partie_lock:
        if session.get("repetition") is not rep:
            # L'étape a de nouveau changé pendant la pause (scénario
            # "changer d'étape ou de ligne pendant la pause de
            # l'adversaire") — ce coup d'ouverture ne concerne plus la
            # session active, jamais appliqué ni affiché par-dessus.
            en_reflexion.clear()
            return
        rep.jouer_coup_adversaire_recette()
        etat = _etat_unifie(session, lignes_demo, ligne_pref)
    en_reflexion.clear()
    send_event("finale_etat", {**etat, "reflexion": False})


def _traiter_coup_repetition(ctx: dict, rep: "finale_repetition.SessionRepetition", move: chess.Move) -> None:
    """Coup d'Alain pendant une répétition (guidée ou sans filet, TANT
    QU'ELLE SUIT ENCORE LA RECETTE — voir boucle principale de _run_finale,
    qui route déjà un coup après divergence vers le traitement de partie
    libre ordinaire). `move` déjà vérifié légal sur `rep.board` par
    l'appelant."""
    session       = ctx["session"]
    partie_lock   = ctx["partie_lock"]
    vb            = ctx["vb"]
    indice        = ctx["indice"]
    resultat_coord = ctx["resultat_coord"]
    entree        = ctx["entree"]
    jouer_fn_adv  = ctx["jouer_fn_adversaire"]
    juger_coup_fn = ctx["juger_coup_fn"]
    lignes_demo   = ctx["lignes_demo"]
    ligne_pref    = ctx["ligne_pref"]
    en_reflexion  = ctx["en_reflexion"]
    verdict_coord = ctx["verdict_coord"]
    evaluer_apres_fn = ctx["evaluer_apres_fn"]
    dtm_fn        = ctx["dtm_fn"]

    en_reflexion.set()
    with partie_lock:
        fen_avant = rep.board.fen()
        coup_recette = rep.coup_attendu()
        resultat = rep.jouer_coup_alain(move)
        # Issue #500, point 11 : tout verdict en vol pour un essai PRÉCÉDENT
        # à cette même position devient périmé dès ce nouvel essai, qu'il
        # soit lui-même accepté, refusé ou divergent.
        verdict_coord.nouveau_jeton()
        # "diverge" : `session["partie"]` n'existe pas encore à cet instant
        # précis (construit juste après, branche "diverge" ci-dessous) —
        # `_etat_unifie` y planterait sur `rep.diverged` déjà True. Son
        # propre état y est recalculé une fois `session["partie"]` posé.
        etat = _etat_unifie(session, lignes_demo, ligne_pref) if resultat != "diverge" else None

    if resultat == "refuse":
        # Point 9/11 : annulation (même fen renvoyée, le coup n'a jamais
        # été poussé) ET nouvel essai possible IMMÉDIATEMENT — le verdict
        # (point 10) est calculé APRÈS, en arrière-plan, jamais avant ces
        # deux choses.
        en_reflexion.clear()
        vb.discard_pending_moves()
        send_event("finale_etat", {**etat, "reflexion": False})
        send_event("finale_repetition_refus", {})
        token = verdict_coord.nouveau_jeton()
        verdict_coord.calculer_en_arriere_plan(
            token, fen_avant, move, coup_recette, evaluer_apres_fn, dtm_fn,
            rep, session, partie_lock, lignes_demo, ligne_pref, en_reflexion,
        )
        return

    if resultat == "diverge":
        # Issue #500, point 15 : accepté, compté comme une erreur tout de
        # suite (déjà fait par SessionRepetition.jouer_coup_alain ci-dessus)
        # — la partie continue ENSUITE comme une partie libre depuis cette
        # position, via PartieFinale.depuis_demo (même mécanique que
        # « Jouer à partir d'ici », #496) : les coups de la recette suivis
        # jusqu'ici deviennent `coups_herites` (jamais annulables, jamais
        # repris par « Camps inversés » — voir finale_partie.py).
        # Issue #500, point 15 : le message qui annonce l'écart doit montrer
        # le coup de la recette qu'il fallait jouer — SAN calculé ICI, sur
        # `fen_avant` (position AVANT ce coup, encore intacte), jamais
        # recalculable après coup (coup_attendu() de `rep` vaut déjà None
        # une fois `diverged` posé par jouer_coup_alain ci-dessus).
        if coup_recette is not None:
            send_event("finale_repetition_ecart", {"attendu_san": san_ep(chess.Board(fen_avant), coup_recette)})
        with partie_lock:
            board_avant_divergence = rep.board.copy()
            coups_herites = list(rep.coups_san)
            session["partie"] = PartieFinale.depuis_demo(
                entree["fen"], entree["camp_alain"], entree.get("categorie", "finale"),
                board_avant_divergence, coups_herites, jouer_fn_adv, juger_coup_fn,
            )
            etat_alain = session["partie"].jouer_coup_alain_seul(move)
        if "erreur" in etat_alain:
            # Défensif seulement — ne devrait jamais arriver (move déjà
            # vérifié légal par l'appelant sur rep.board == board_avant_divergence).
            en_reflexion.clear()
            vb.discard_pending_moves()
            return
        with partie_lock:
            etat = _etat_unifie(session, lignes_demo, ligne_pref)
        if session["partie"].fin is not None:
            en_reflexion.clear()
            vb.discard_pending_moves()
            send_event("finale_etat", {**etat, "reflexion": False})
            indice.notifier(session["partie"], partie_lock)
            resultat_coord.notifier(session["partie"], partie_lock, entree)
            with partie_lock:
                jugement = session["partie"].juger_dernier_coup_alain()
                if jugement is not None:
                    send_event("finale_etat", {**_etat_unifie(session, lignes_demo, ligne_pref), "reflexion": False})
            return
        send_event("finale_etat", {**etat, "reflexion": True})
        indice.notifier(session["partie"], partie_lock)
        resultat_coord.notifier(session["partie"], partie_lock, entree)
        with partie_lock:
            session["partie"].juger_dernier_coup_alain()
            session["partie"].jouer_coup_adversaire()
        en_reflexion.clear()
        vb.discard_pending_moves()
        with partie_lock:
            etat_final = _etat_unifie(session, lignes_demo, ligne_pref)
        send_event("finale_etat", {**etat_final, "reflexion": False})
        indice.notifier(session["partie"], partie_lock)
        resultat_coord.notifier(session["partie"], partie_lock, entree)
        return

    # resultat == "accepte" : coup de la recette, poussé — la ligne décide
    # seule de la suite (point 6/7). Affiché AVANT la pause/réponse de
    # l'adversaire, comme le coup d'Alain en partie libre (#482).
    send_event("finale_etat", {**etat, "reflexion": rep.fin is None})
    if rep.fin is not None:
        en_reflexion.clear()
        vb.discard_pending_moves()
        return
    vb.discard_pending_moves()
    time.sleep(config.FINALE_REPETITION_PAUSE_S)
    with partie_lock:
        if session.get("repetition") is not rep:
            # Changement d'étape/de ligne reçu PENDANT la pause (back_menu
            # excepté, jamais bloqué — voir _handle_finale_action) : ce coup
            # d'ouverture concerne une session déjà abandonnée.
            en_reflexion.clear()
            return
        rep.jouer_coup_adversaire_recette()
        etat2 = _etat_unifie(session, lignes_demo, ligne_pref)
    en_reflexion.clear()
    send_event("finale_etat", {**etat2, "reflexion": False})


def _lancer_hasard(ctx: dict, rejouer: bool) -> None:
    """« Position au hasard » (issue #507, points 8-17) : lance un tirage en
    ARRIÈRE-PLAN (jamais dans ce fil, `_actions_watcher` — un tirage peut
    faire jusqu'à config.FINALE_HASARD_MAX_ESSAIS essais, point 16) à
    partir de la position de DÉPART de la finale D'ORIGINE
    (`entree["fen"]`/`entree["camp_alain"]`, jamais la position atteinte
    par une autre étape — point 13, "choisir une autre étape ramène à la
    position d'origine"). `rejouer` : réutilise la DERNIÈRE position tirée
    pour cette session (`session["hasard_fen"]`, point 17) sans relancer un
    tirage — une position fraîche est tirée si aucune n'existe encore
    (première sélection de l'étape, "Rejouer" n'a alors aucun sens).

    Jeton dédié (`session["hasard_jeton"]`, bumpé à CHAQUE appel) +
    `back_requested` : un tirage qui se termine après une demande plus
    récente (nouveau tirage, autre étape) ou après la fin de la session
    (retour au menu/autre finale, point 16, "ne doit rien laisser arriver
    ensuite") n'est NI appliqué NI envoyé — voir _demarrer_tirage_hasard
    ci-dessous.

    Issue #513, point 5 : « hasard_jeton » seul ne suffit PAS à détecter un
    coup joué par Alain ou le choix d'une AUTRE étape pendant la
    recherche — ni l'un ni l'autre ne le modifie. L'étape/l'objet actifs
    (et, pour une partie, son nombre de coups) sont donc aussi capturés ICI
    et revérifiés au moment d'appliquer le résultat (même principe que
    « Autre position », _lancer_tirage_autre) : annulation SILENCIEUSE si
    quoi que ce soit a changé, jamais un écrasement de ce qu'Alain vient de
    faire."""
    session = ctx["session"]
    partie_lock = ctx["partie_lock"]
    lignes_demo = ctx["lignes_demo"]
    ligne_pref = ctx["ligne_pref"]

    with partie_lock:
        jeton = session["hasard_jeton"] + 1
        session["hasard_jeton"] = jeton
        session["hasard_en_cours"] = True
        etape_avant = session["etape"]
        partie_avant = session.get("partie")
        demo_avant = session.get("demo")
        repetition_avant = session.get("repetition")
        nb_coups_avant = len(partie_avant.board.move_stack) if partie_avant else 0
        etat_en_cours = _etat_unifie(session, lignes_demo, ligne_pref)
    send_event("finale_etat", {**etat_en_cours, "reflexion": False, "hasard_en_cours": True})

    fen_rejouee = session.get("hasard_fen") if rejouer else None
    _demarrer_tirage_hasard(
        ctx, jeton, fen_rejouee, etape_avant, partie_avant, demo_avant, repetition_avant, nb_coups_avant,
    )


def _demarrer_tirage_hasard(
    ctx: dict, jeton: int, fen_rejouee: str | None, etape_avant: str,
    partie_avant: "PartieFinale | None", demo_avant, repetition_avant, nb_coups_avant: int,
) -> None:
    session        = ctx["session"]
    partie_lock    = ctx["partie_lock"]
    entree         = ctx["entree"]
    jouer_fn_adv   = ctx["jouer_fn_adversaire"]
    juger_coup_fn  = ctx["juger_coup_fn"]
    lignes_demo    = ctx["lignes_demo"]
    ligne_pref     = ctx["ligne_pref"]
    indice         = ctx["indice"]
    engine         = ctx["engine"]
    back_requested = ctx["back_requested"]
    vb             = ctx["vb"]

    def _calculer():
        try:
            if fen_rejouee is not None:
                resultat = {"fen": fen_rejouee, "essais": 0, "verdict": None, "verdict_source": None}
            else:
                def evaluer_fn(board):
                    if engine is None or not hasattr(engine, "evaluate"):
                        return None
                    return engine.evaluate(board, depth=8).get("wdl")

                def verifier_position(board, camp_alain):
                    return _verifier_position_hasard(board, camp_alain, evaluer_fn)

                resultat = finale_hasard.generer_position_hasard(
                    entree["fen"], entree["camp_alain"], verifier_position,
                )
        except Exception:
            # Issue #513, point 6 : une exception arrêtait le fil tout
            # entier, laissant "Tirage en cours…" affiché pour toujours —
            # traitée désormais comme un échec normal, même message que
            # l'échec habituel (point 16 inchangé : la partie/l'étape en
            # cours n'est jamais perdue).
            logger.warning("[FINALES] « Position au hasard » interrompu par une exception", exc_info=True)
            resultat = {"erreur": "impossible"}

        with partie_lock:
            valide = session.get("hasard_jeton") == jeton and not back_requested.is_set()
            if not valide:
                return  # périmé (nouveau tirage/retour au menu/fin de session, point 16)
            # Issue #513, point 5 : un coup joué par Alain (même partie,
            # mais nombre de coups différent) ou le choix d'une autre étape
            # (étape ou objet actif différent) pendant la recherche —
            # annulation SILENCIEUSE, jamais appliquée ni affichée, voir
            # docstring de _lancer_hasard.
            session_inchangee = (
                session.get("etape") == etape_avant
                and session.get("partie") is partie_avant
                and session.get("demo") is demo_avant
                and session.get("repetition") is repetition_avant
                and (partie_avant is None or len(session["partie"].board.move_stack) == nb_coups_avant)
            )
            session["hasard_en_cours"] = False
            if not session_inchangee:
                return
            if "erreur" in resultat:
                etat = _etat_unifie(session, lignes_demo, ligne_pref)
                send_event("finale_etat", {**etat, "reflexion": False, "hasard_en_cours": False})
                send_event("finale_erreur", {"message_key": "finales.erreur.hasard_echec"})
                return
            session["hasard_fen"] = resultat["fen"]
            # Issue #522, point 5 : nouvelle partie tirée — tout message de
            # « Signaler mes erreurs » affiché concernait l'ancienne.
            session["erreur_signalee"] = None
            session["partie"] = PartieFinale(
                resultat["fen"], entree["camp_alain"], False, jouer_fn_adv, juger_coup_fn,
                categorie=entree.get("categorie", "finale"),
            )
            session["demo"] = None
            session["repetition"] = None
            session["etape"] = ETAPE_POSITION_HASARD
            etat = _etat_unifie(session, lignes_demo, ligne_pref)
        send_event("finale_etat", {**etat, "reflexion": False, "hasard_en_cours": False})
        indice.notifier(session["partie"], partie_lock)
        # Comme tout autre changement d'étape (voir _handle_finale_action,
        # branche "finale_etape_choisir") : un coup déjà posté par Alain
        # sur l'ANCIEN plateau (fenêtre entre la fin du tirage et la mise à
        # jour de session["partie"] ci-dessus) ne doit jamais être rejoué
        # contre la nouvelle position ; kill_switch réveille sans délai la
        # boucle principale, encore en attente sur l'ancien plateau.
        vb.discard_pending_moves()
        vb.kill_switch.set()

    threading.Thread(target=_calculer, daemon=True, name="finale_hasard_worker").start()


def _lancer_tirage_autre(ctx: dict) -> None:
    """« Autre position » (issue #508, point 14) : nouveau tirage, avec les
    MÊMES réglages que celui qui a lancé la session (`entree["tirage_methode"]`/
    `["tirage_reglages"]`, voir finale_np.py) — en ARRIÈRE-PLAN (l'ancienne
    position reste affichée pendant la recherche, jamais d'écran
    intermédiaire, point 14) ; un seul tirage à la fois (ignoré si déjà en
    cours, point 7). Annulé (`should_continue`) si Alain joue un coup
    pendant la recherche (le nombre de coups de `session["partie"]` a
    changé) ou si la session se termine (retour au menu/autre finale) — la
    partie en cours n'est JAMAIS perdue si le tirage échoue.

    Issue #513, point 4 : une annulation causée par un coup joué par Alain
    reste SILENCIEUSE (jamais le message d'échec « Impossible de tirer une
    autre position », réservé aux vrais échecs) — revérifiée une seconde
    fois ICI, au moment d'appliquer le résultat (pas seulement par
    `should_continue` pendant la recherche, qui ne protège pas le TOUT
    DERNIER essai : un coup joué pendant son calcul n'est revu qu'après
    coup, une fois `resultat` déjà obtenu)."""
    session = ctx["session"]
    partie_lock = ctx["partie_lock"]
    entree = ctx["entree"]
    jouer_fn_adv = ctx["jouer_fn_adversaire"]
    juger_coup_fn = ctx["juger_coup_fn"]
    lignes_demo = ctx["lignes_demo"]
    ligne_pref = ctx["ligne_pref"]
    indice = ctx["indice"]
    resultat_coord = ctx["resultat_coord"]
    back_requested = ctx["back_requested"]
    vb = ctx["vb"]
    # Issue #560 : ABSENT des `ctx` construits à la main par les tests de
    # câblage existants antérieurs à cette issue — None se comporte comme
    # "aucun verdict calculable", jamais une KeyError ici (même garde que
    # "generation"/"resultat_coord" dans _handle_finale_action).
    resultat_evaluer_fn = ctx.get("resultat_evaluer_fn")

    with partie_lock:
        if session.get("tirage_en_cours"):
            return
        session["tirage_jeton"] = session.get("tirage_jeton", 0) + 1
        jeton = session["tirage_jeton"]
        session["tirage_en_cours"] = True
        session["tirage_erreur"] = None
        partie_avant = session.get("partie")
        nb_coups_avant = len(partie_avant.board.move_stack) if partie_avant else 0
        etat_en_cours = _etat_unifie(session, lignes_demo, ligne_pref)
    send_event("finale_etat", {**etat_en_cours, "reflexion": False, "tirage_en_cours": True})

    methode = entree.get("tirage_methode")
    reglages = entree.get("tirage_reglages") or {}

    def should_continue() -> bool:
        with partie_lock:
            if session.get("tirage_jeton") != jeton or back_requested.is_set():
                return False
            partie = session.get("partie")
            return partie is not None and len(partie.board.move_stack) == nb_coups_avant

    def _calculer():
        engine = None
        resultat = None
        try:
            if methode == "tables":
                resultat = finale_tablebase.generer_position(
                    reglages.get("materiel") or {}, reglages.get("camp_alain_pref", "blancs"),
                    reglages.get("resultat_voulu", "hasard"), reglages.get("mat_pas_avant_coups", 0),
                    bool(reglages.get("un_seul_coup")), trait_pref=reglages.get("trait_pref", "camp"),
                    should_continue=should_continue,
                )
            else:
                from nicsoft.core.game_manager_modes.finale_np import _build_tirage_engine
                # Issue #513, point 3 : un Stockfish introuvable/invalide
                # donnait le même message générique "impossible" que
                # n'importe quel échec — distingué ici, même correctif que
                # finale_np.py::finale_np_tirage_lancer.
                try:
                    engine = _build_tirage_engine()
                except Exception:
                    logger.warning("[FINALES] Stockfish indisponible pour « Autre position »", exc_info=True)
                    resultat = {"erreur": "stockfish_indisponible"}
                else:
                    def evaluer_fn(board):
                        if not hasattr(engine, "evaluate"):
                            return None
                        info = engine.evaluate(board, movetime=config.FINALE_STOCKFISH_GENERATION_TEMPS_S)
                        return info.get("wdl") if info else None

                    def jouer_fn_tirage(board):
                        if not hasattr(engine, "get_move_full_strength"):
                            return None
                        return engine.get_move_full_strength(board)

                    resultat = finale_stockfish_hasard.generer_position(
                        reglages.get("materiel") or {}, reglages.get("camp_alain_pref", "blancs"),
                        reglages.get("resultat_voulu", "hasard"), reglages.get("trait_pref", "camp"),
                        evaluer_fn, jouer_fn_tirage, should_continue=should_continue,
                    )
        except Exception:
            logger.warning("[FINALES] « Autre position » interrompu par une exception", exc_info=True)
            resultat = {"erreur": "impossible"}
        finally:
            if engine is not None:
                try:
                    engine.quit()
                except Exception:
                    pass

        with partie_lock:
            valide = session.get("tirage_jeton") == jeton and not back_requested.is_set()
            if not valide:
                return  # périmé (nouvelle demande/retour au menu/fin de session)
            partie_actuelle = session.get("partie")
            # Issue #513, point 4 : revérifié ICI (pas seulement par
            # should_continue pendant la recherche, voir docstring) — un coup
            # joué par Alain, même pendant le tout dernier essai, annule
            # SILENCIEUSEMENT (la boucle principale de _run_finale a déjà son
            # propre "finale_etat" pour ce coup/la réponse de l'ordinateur,
            # jamais écrasés par un évènement tardif de cette recherche).
            coup_joue_pendant_recherche = (
                partie_actuelle is None or len(partie_actuelle.board.move_stack) != nb_coups_avant
            )
            session["tirage_en_cours"] = False
            if coup_joue_pendant_recherche:
                # Issue #568 : annulation SILENCIEUSE (jamais de message
                # d'échec, voir docstring) mais pas MUETTE — sans ce
                # "finale_etat", l'écran restait figé sur "Tirage en
                # cours…" pour toujours (le coup d'Alain a déjà son propre
                # évènement, envoyé par la boucle principale AVANT que ce
                # calcul ne revienne, avec tirage_en_cours encore à True à
                # ce moment-là) tant qu'aucun autre évènement ne venait le
                # redessiner.
                etat = _etat_unifie(session, lignes_demo, ligne_pref)
                send_event("finale_etat", {**etat, "reflexion": False, "tirage_en_cours": False})
                return
            if resultat is None or "erreur" in resultat:
                # Issue #512, point 6 : message FIXE près du bouton « Autre
                # position » (jamais un toast) — la partie en cours continue
                # d'être affichée et jouable, voir _augmenter.
                from nicsoft.core.game_manager_modes.finale_np import _TIRAGE_ERREUR_CODES
                code = (resultat or {}).get("erreur") or "impossible"
                if code not in _TIRAGE_ERREUR_CODES:
                    code = "impossible"
                reglages_actifs = finale_tablebase.reglages_tables_actifs(reglages) if methode == "tables" else []
                session["tirage_erreur"] = {"code": code, "reglages_actifs": reglages_actifs}
                etat_err = _etat_unifie(session, lignes_demo, ligne_pref)
                send_event("finale_etat", {**etat_err, "reflexion": False, "tirage_en_cours": False})
                return
            # Issue #560 : clôt le bilan de la tentative abandonnée AVANT
            # toute mutation de `entree`/`session["partie"]` (lit donc
            # encore l'ancienne position) — aucun effet si Alain n'y a
            # jamais joué le moindre coup.
            _bilan_finaliser(session, entree, resultat_evaluer_fn)
            entree["fen"] = resultat["fen"]
            entree["camp_alain"] = resultat["camp_alain"]
            entree["tirage_resultat"] = resultat.get("resultat")
            # Issue #512, point 9 : voir _nouvelle_partie_pour_entree.
            entree["premier_coup_force_uci"] = resultat.get("premier_coup_force_uci")
            entree["fen_avant_premier_coup_force"] = resultat.get("fen_avant_premier_coup_force")
            # Issue #513, point 9 : voir _augmenter — suit la position
            # affichée (disparaît ici si CETTE nouvelle position a, elle, pu
            # être vérifiée en ligne).
            entree["mat_pas_avant_ignore"] = bool(resultat.get("mat_pas_avant_ignore"))
            # Issue #522, point 5 : nouvelle partie tirée — tout message de
            # « Signaler mes erreurs » affiché concernait l'ancienne.
            session["erreur_signalee"] = None
            session["partie"] = _nouvelle_partie_pour_entree(entree, False, jouer_fn_adv, juger_coup_fn)
            session["demo"] = None
            session["repetition"] = None
            session["etape"] = ETAPE_PARTIE_LIBRE
            # Issue #560 : suivi du bilan reparti à zéro pour CETTE toute
            # nouvelle position (voir _bilan_nouvelle_entree).
            _bilan_nouvelle_entree(session)
            etat = _etat_unifie(session, lignes_demo, ligne_pref)
        send_event("finale_etat", {**etat, "reflexion": False, "tirage_en_cours": False})
        indice.notifier(session["partie"], partie_lock)
        # Issue #558 : nouvelle position tirée -> nouveau verdict ACTUEL,
        # qui vaut alors celui de la nouvelle position de DÉPART.
        resultat_coord.notifier(session["partie"], partie_lock, entree)
        vb.discard_pending_moves()
        vb.kill_switch.set()

    threading.Thread(target=_calculer, daemon=True, name="finale_tirage_worker").start()


# ── Issue #516, partie A : bouton « Copier » (PGN complet de la partie en
# cours) ──────────────────────────────────────────────────────────────────

# Libellés FRANÇAIS des raisons de "coup_du" (PartieFinale.coup_du, voir
# finale_coup_du.py) — même mots que l'infobulle déjà affichée à l'écran
# (_finaleRaisonCoupDuKey/feedback.*/finales.coup_du.raison.*,
# app_finales.js), copiés ici tels quels plutôt que traduits dans les 3
# langues : un commentaire PGN est un texte unique, pas une étiquette
# d'interface (règle i18n — data-i18n/t() — qui ne s'applique qu'à ce qui
# est affiché à l'écran, jamais au contenu d'un fichier exporté). Choix
# CCL, le plus simple en cas de doute (voir rapport de clôture).
_RAISON_COUP_DU_FR = {
    "imprecision": "imprécision",
    "erreur": "erreur",
    "gaffe": "gaffe",
    "gagnant_mais_inutile": "gagnant mais inutile",
}

# Raisons de fin qui correspondent à une VRAIE conclusion de partie (voir
# _pgn_resultat ci-dessous) — RAISON_FIN_LIGNE (démonstration/répétition,
# finale_demo_session.py/finale_repetition.py : la recette s'arrête sans
# qu'aucune de ces raisons ne soit jamais produite) n'y figure JAMAIS : la
# ligne qui s'arrête ne conclut pas la partie d'échecs elle-même, contrairement
# à "fin" posé par PartieFinale pour les raisons listées ici — Résultat PGN
# "*" dans ce cas, comme une partie réellement non terminée.
_RAISONS_FIN_REELLES = frozenset({
    RAISON_ECHEC_ET_MAT, RAISON_PAT, RAISON_MATERIEL_INSUFFISANT,
    RAISON_TRIPLE_REPETITION, RAISON_75_COUPS, RAISON_PROMOTION,
    RAISON_NULLE_CINQUANTE_ACCEPTEE,
})


def _titre_enregistrement(session: dict) -> str:
    """Event de l'enregistrement automatique des parties (issue #528,
    point 13) — EN FRANÇAIS, construit par le serveur SEUL, jamais attendu
    du navigateur (contrairement à `titre` de _construire_pgn_copie, texte
    déjà traduit côté écran pour "Copier") : le nom de la finale pour une
    entrée de BIBLIOTHÈQUE ("id" in entree) — suivi de "(position au
    hasard)" si l'étape active est ETAPE_POSITION_HASARD ; sinon "Position
    tirée au hasard" (entree["origine"] == "tirage"), "Position importée"
    (entree["nom_key"] == "finales.np.nom_importee", posé par
    _demarrer_session_finale) ou "Position placée" (tout le reste —
    position posée à la main, choix par défaut en cas de doute)."""
    entree = session.get("entree") or {}
    if "id" in entree:
        nom = entree.get("nom") or "Finale"
        if session.get("etape") == ETAPE_POSITION_HASARD:
            return f"{nom} (position au hasard)"
        return nom
    if entree.get("origine") == "tirage":
        return "Position tirée au hasard"
    if entree.get("nom_key") == "finales.np.nom_importee":
        return "Position importée"
    return "Position placée"


def _pgn_resultat(fin: dict | None) -> str:
    """Étiquette PGN "Result" — "*" si la partie n'est pas finie OU si
    `fin` ne vient que d'une fin de LIGNE (voir _RAISONS_FIN_REELLES
    ci-dessus), sinon "1-0"/"0-1"/"1/2-1/2" selon "gagnant" (None = nulle,
    y compris la nulle des 50 coups acceptée et toute fin "dure" sans
    vainqueur — mat/pat/matériel insuffisant/triple répétition/75 coups)."""
    if not fin or fin.get("raison") not in _RAISONS_FIN_REELLES:
        return "*"
    gagnant = fin.get("gagnant")
    if gagnant == "blancs":
        return "1-0"
    if gagnant == "noirs":
        return "0-1"
    return "1/2-1/2"


def _pgn_source_active(session: dict):
    """Objet actif de la session — jamais plus d'un des trois à la fois
    (voir docstring de module) : "partie" couvre aussi bien la partie
    libre que « Position au hasard » qu'une position tirée ET la
    répétition sans filet APRÈS son écart (_rep_overlay_libre, voir
    _etat_unifie) — tous construits sur une vraie PartieFinale. Retourne
    (fen_depart, board, camp_alain, fin, coup_du) — `coup_du`, de même
    longueur que `board.move_stack`, vaut toujours une liste de None pour
    une démonstration/une répétition (aucun jugement "coup que j'aurais dû
    jouer" n'y existe, voir finale_coup_du.py, propre à la partie libre)."""
    partie = session.get("partie")
    if partie is not None:
        return partie.fen_depart, partie.board, partie.camp_alain, partie.fin, partie.coup_du
    rep = session.get("repetition")
    if rep is not None:
        coup_du = [None] * len(rep.board.move_stack)
        return rep.board_depart.fen(), rep.board, rep.camp_alain, rep.fin, coup_du
    demo = session.get("demo")
    if demo is not None:
        coup_du = [None] * len(demo.board.move_stack)
        return demo.board_depart.fen(), demo.board, demo.camp_alain, demo.fin, coup_du
    return None


def _construire_pgn_copie(session: dict, titre: str, date_str: str | None = None) -> str | None:
    """PGN complet de la partie EN COURS (issue #516, partie A) —
    construit avec python-chess SEUL (`nicsoft.engine.pgn_manager`, même
    fonctions que Labo/retranscription, jamais le texte affiché à l'écran,
    qui porte des marques non-PGN comme « e.p. », voir san_ep()) : position
    de départ (SetUp/FEN, gérés par `chess.pgn.Game.setup()` — absents si
    cette position est la position initiale normale), TOUS les coups
    réellement joués (`board.move_stack`, y compris un coup hérité d'une
    démonstration/d'un tirage, jamais ceux abandonnés par un retour en
    arrière ou un essai refusé/annulé — voir docstring de PartieFinale/
    SessionDemo/SessionRepetition), et, en commentaire après un coup fautif
    de la partie libre, le "bon coup" et la raison déjà calculés par
    finale_coup_du.py (`coup_du`, aucun nouveau calcul ici). `titre` : texte
    déjà construit et traduit CÔTÉ ÉCRAN (app_finales.js, `_finaleNomOrigine`
    — nom de la finale ou titre de la position tirée avec son objectif,
    déjà dans la bonne langue), jamais recalculé ici : ce texte n'est pas
    une étiquette d'interface mais une donnée métier (nom de la finale)
    déjà résolue, qu'il serait absurde de retraduire côté serveur sans
    connaître la langue active (choix CCL, voir rapport de clôture).
    None si aucune des trois sessions n'est active (défensif — ne devrait
    pas arriver, le bouton est grisé côté écran tant qu'aucun coup n'a été
    joué). `date_str` (issue #528, partie B, point 13) : étiquette "Date"
    ("AAAA.MM.JJ"), utilisée par l'enregistrement automatique des parties
    SEULEMENT — None (défaut) laisse la valeur "????.??.??" posée par
    python-chess, comportement du bouton "Copier" strictement inchangé."""
    source = _pgn_source_active(session)
    if source is None:
        return None
    fen_depart, board, camp_alain, fin, coup_du = source
    moves = list(board.move_stack)
    if not moves:
        return None
    comments: list[str | None] = []
    for i in range(len(moves)):
        jugement = coup_du[i] if i < len(coup_du) else None
        if jugement and jugement.get("coup_san"):
            label = _RAISON_COUP_DU_FR.get(jugement.get("raison"), jugement.get("raison") or "")
            comments.append(f"Il fallait {jugement['coup_san']} ({label})")
        else:
            comments.append(None)

    # Étiquette "Event" : jamais de guillemet/retour à la ligne, qui
    # casserait la syntaxe PGN (`[Event "..."]`) — défensif seulement,
    # `titre` vient toujours d'un texte i18n/nom de finale, jamais d'une
    # saisie libre d'Alain.
    titre_sain = (titre or "Finale").replace('"', "'").replace("\n", " ").replace("\r", " ").strip() or "Finale"
    blancs, noirs = ("Alain", "Ordinateur") if camp_alain == chess.WHITE else ("Ordinateur", "Alain")
    headers = {
        "Event": titre_sain,
        "White": blancs,
        "Black": noirs,
        "Result": _pgn_resultat(fin),
    }
    if date_str:
        headers["Date"] = date_str

    from nicsoft.engine.pgn_manager import build_game_from_moves, game_to_pgn_string
    game = build_game_from_moves(headers=headers, moves=moves, comments=comments, start_fen=fen_depart)
    return game_to_pgn_string(game)


# ── Issue #560 : bilan de séance des positions TIRÉES ("Nouvelle position",
# « Tirer au hasard » SEULEMENT — jamais une finale de bibliothèque ni une
# position posée/importée), jouées en PARTIE LIBRE ─────────────────────────
#
# État PROCESS seul (jamais sur disque, jamais dans config.json) : une
# entrée par position RÉELLEMENT jouée (Alain y a joué au moins un coup,
# même si tout a ensuite été repris), accumulée d'« Autre position » en
# « Autre position » (_lancer_tirage_autre ci-dessous) et à la fin de la
# session (_run_finale — retour au menu/« Choisir une autre finale »/
# « Réglages du tirage ») — survit donc au retour au menu, à un nouveau
# tirage et à un rechargement de page (RAM du process, jamais un simple
# "finale_etat" mémorisé), disparaît à la fermeture d'AlChess. Vidée
# SEULEMENT par finale_bilan_vider() (bouton dédié, confirmation côté écran).
_bilan: list[dict] = []


def _bilan_variantes(moves_principal: list[str], snapshots: list[list[str]]) -> list[tuple[int, list[str]]]:
    """Calcule les variantes PGN (issue #560, point 2) à partir des
    instantanés de coups (UCI, depuis la position de départ de CETTE
    tentative) pris juste AVANT chaque « Reprendre mon coup »/« Recommencer
    l'étape » (voir _handle_finale_action ci-dessous) — comparés à la ligne
    PRINCIPALE (`moves_principal`, celle qui a terminé la finale, ou la
    dernière jouée). Un instantané qui s'avère être un pur préfixe de la
    ligne principale (Alain a rejoué EXACTEMENT la même suite après avoir
    repris) n'apporte rien de nouveau, jamais gardé. Retourne une liste de
    (index de divergence, coups UCI à partir de cet index) dédoublonnée :
    un instantané inclus dans un autre (même point de divergence, suite plus
    courte mais identique au début) ne garde que le plus long ; deux
    instantanés strictement identiques ne comptent qu'une fois."""
    brutes: list[tuple[int, list[str]]] = []
    for snap in snapshots:
        d = 0
        while d < len(snap) and d < len(moves_principal) and snap[d] == moves_principal[d]:
            d += 1
        if d >= len(snap):
            continue  # entièrement un préfixe de la ligne principale
        brutes.append((d, snap[d:]))
    uniques: list[tuple[int, list[str]]] = []
    for d, tail in sorted(brutes, key=lambda v: (v[0], -len(v[1]))):
        if any(d2 == d and tail2[:len(tail)] == tail for d2, tail2 in uniques):
            continue
        uniques.append((d, tail))
    return uniques


def _bilan_nouvelle_entree(session: dict) -> None:
    """Réinitialise le suivi du bilan (issue #560) pour une toute NOUVELLE
    position — appelé au lancement d'une session (_run_finale) ET juste
    après chaque « Autre position » réussie (_lancer_tirage_autre), jamais
    ailleurs. Sans effet pour une finale de bibliothèque/posée/importée
    (_bilan_finaliser les ignore de toute façon), mais initialiser ces
    clés ici, toujours, évite tout KeyError si _handle_finale_action les lit
    avant le premier coup d'Alain."""
    session["bilan_a_joue"] = False
    session["bilan_reprises"] = 0
    session["bilan_snapshots"] = []


def _bilan_calculer_verdict_async(entry: dict, fen: str, camp_alain_str: str, resultat_evaluer_fn) -> None:
    """Calcule le verdict d'une entrée de bilan déjà ajoutée à `_bilan`
    (issue #560) — en ARRIÈRE-PLAN, jamais sous `partie_lock` : une vraie
    table Lichess/un vrai Stockfish peuvent prendre plusieurs secondes
    (réseau), ce qui bloquerait sinon « Autre position »/la fin de session
    (voir _bilan_finaliser, appelé LUI sous le verrou). `entry` est le MÊME
    dict déjà présent dans `_bilan` : le muter ici suffit, jamais besoin de
    le retrouver par recherche."""
    try:
        verdict = finale_verdict_estime.verdict_estime_pour_alain(fen, camp_alain_str, resultat_evaluer_fn)
    except Exception:
        logger.warning("[FINALES] Verdict du bilan indisponible", exc_info=True)
        verdict = None
    entry["verdict"] = verdict


def _bilan_finaliser(session: dict, entree: dict, resultat_evaluer_fn) -> None:
    """Clôt l'entrée de bilan (issue #560) en cours pour une position TIRÉE
    (`entree["origine"] == "tirage"`) jouée en partie libre — ignore
    silencieusement toute autre origine (bibliothèque, posée, importée) ou
    une position où Alain n'a JAMAIS joué le moindre coup
    (`session["bilan_a_joue"]`, jamais déduit de `coups_alain_joues`, qui
    peut être revenu à 0 après des reprises). À appeler SOUS `partie_lock`
    déjà tenu par l'appelant, AVANT toute mutation de `entree`/
    `session["partie"]` (voir _lancer_tirage_autre/_run_finale).

    Le verdict de la DERNIÈRE position est TOUJOURS recalculé — même si
    « Montrer le résultat » était décochée pendant la partie (point 3 de
    l'issue : « L'objectif et les verdicts figurent dans le bilan même si
    "Montrer le résultat" est décochée ») : jamais le dernier verdict
    envoyé à l'écran par _ResultatActuelCoordinator, qui lui ne calcule
    RIEN dans ce cas. Ce calcul peut interroger une vraie table Lichess
    (réseau) : l'entrée est ajoutée tout de suite avec `verdict=None`, puis
    complétée par un fil séparé (_bilan_calculer_verdict_async) UNE FOIS
    CETTE fonction revenue — jamais pendant qu'elle tient encore le verrou
    (sans quoi « Autre position » resterait bloqué plusieurs secondes à
    chaque fois qu'Alain a joué un coup, voir son appelant)."""
    if entree.get("origine") != "tirage" or not session.get("bilan_a_joue"):
        return
    partie = session.get("partie")
    if partie is None:
        return
    moves_principal = [m.uci() for m in partie.board.move_stack]
    variantes = _bilan_variantes(moves_principal, session.get("bilan_snapshots") or [])
    fin = partie.fin
    camp_alain_str = camp_vers_str(partie.camp_alain)
    if fin is not None and fin.get("raison") in _RAISONS_FIN_REELLES:
        gagnant = fin.get("gagnant")
        if gagnant is None:
            issue = "nulle"
        elif gagnant == camp_alain_str:
            issue = "gagnee"
        else:
            issue = "perdue"
    else:
        issue = "inachevee"
    entry = {
        "fen_depart": partie.fen_depart,
        "camp_alain": camp_alain_str,
        "tirage_methode": entree.get("tirage_methode"),
        "tirage_objectif": entree.get("tirage_resultat"),
        "issue": issue,
        "verdict": None,
        "reprises": session.get("bilan_reprises", 0),
        "moves": moves_principal,
        "variantes": variantes,
    }
    _bilan.append(entry)
    fen_actuelle = partie.board.fen()
    threading.Thread(
        target=_bilan_calculer_verdict_async, args=(entry, fen_actuelle, camp_alain_str, resultat_evaluer_fn),
        daemon=True, name="finale_bilan_verdict_worker",
    ).start()


_VERDICT_LABEL_FR = {
    "gagnant": "gagnante", "perdant": "perdante", "nulle": "nulle", "equilibre": "équilibrée",
}


def _verdict_texte_bilan(verdict: dict | None) -> str:
    """Texte FRANÇAIS du verdict pour le bilan copié (issue #560, point 3)
    — même choix que `_RAISON_COUP_DU_FR` ci-dessus : donnée exportée, pas
    un libellé d'interface, donc hors règle i18n (voir sa docstring)."""
    if not verdict or not verdict.get("resultat"):
        return "inconnu"
    base = _VERDICT_LABEL_FR.get(verdict["resultat"], verdict["resultat"])
    return f"estimation {base}" if verdict.get("type") == finale_verdict_estime.TYPE_ESTIME else f"sûr : {base}"


def _pgn_resultat_bilan(issue: str, camp_alain: str) -> str:
    """Étiquette PGN "Result" pour une entrée du bilan — "*" pour une
    tentative INACHEVÉE (jamais confondue avec une vraie nulle, même
    convention que _pgn_resultat ci-dessus)."""
    if issue == "nulle":
        return "1/2-1/2"
    if issue == "inachevee":
        return "*"
    alain_blancs = camp_alain == "blancs"
    gagnee = issue == "gagnee"
    if gagnee == alain_blancs:
        return "1-0"
    return "0-1"


def _pgn_une_entree_bilan(entree_bilan: dict, numero: int) -> str:
    """PGN d'UNE entrée du bilan (issue #560, point 3), avec ses variantes
    éventuelles greffées à leur point de divergence — python-chess SEUL
    (comme _construire_pgn_copie), jamais le texte affiché à l'écran. Les
    champs demandés par l'issue (méthode/objectif du tirage, camp d'Alain,
    issue, verdict de la DERNIÈRE position, nombre de reprises) sont posés
    en en-têtes PGN supplémentaires — hors nomenclature standard, mais des
    tags PGN valides comme un autre, relus sans erreur par `chess.pgn`."""
    import chess.pgn
    from nicsoft.engine.pgn_manager import game_to_pgn_string

    game = chess.pgn.Game()
    start_board = chess.Board(entree_bilan["fen_depart"])
    game.setup(start_board)
    camp_alain = entree_bilan["camp_alain"]
    blancs, noirs = ("Alain", "Ordinateur") if camp_alain == "blancs" else ("Ordinateur", "Alain")
    game.headers["Event"] = f"Bilan de séance — position {numero}"
    game.headers["White"] = blancs
    game.headers["Black"] = noirs
    game.headers["Result"] = _pgn_resultat_bilan(entree_bilan["issue"], camp_alain)
    game.headers["Methode"] = entree_bilan.get("tirage_methode") or "?"
    game.headers["Objectif"] = entree_bilan.get("tirage_objectif") or "?"
    game.headers["CampAlain"] = camp_alain
    game.headers["Issue"] = entree_bilan["issue"]
    game.headers["Verdict"] = _verdict_texte_bilan(entree_bilan.get("verdict"))
    game.headers["Reprises"] = str(entree_bilan.get("reprises", 0))

    nodes_avant = [game]
    node = game
    for mv_uci in entree_bilan["moves"]:
        node = node.add_variation(chess.Move.from_uci(mv_uci))
        nodes_avant.append(node)
    for div_index, tail in entree_bilan.get("variantes") or []:
        parent = nodes_avant[div_index]
        vnode = parent.add_variation(chess.Move.from_uci(tail[0]))
        for mv_uci in tail[1:]:
            vnode = vnode.add_variation(chess.Move.from_uci(mv_uci))
    return game_to_pgn_string(game).strip()


def _construire_pgn_bilan() -> str | None:
    """Texte PGN complet du bilan de séance (issue #560, point 3) — toutes
    les entrées concaténées (plusieurs parties dans un seul texte PGN,
    syntaxe standard, relue sans erreur par `chess.pgn.read_game()` appelé
    en boucle) ; None si le bilan est vide (bouton grisé/absent côté écran,
    défensif ici aussi)."""
    if not _bilan:
        return None
    return "\n\n".join(
        _pgn_une_entree_bilan(entree_bilan, i) for i, entree_bilan in enumerate(_bilan, start=1)
    ) + "\n"


def finale_bilan_compte() -> int:
    """Nombre d'entrées du bilan de séance (issue #560) — lu par l'écran
    « Nouvelle position » (finale_np.py::etat_ecran), toujours le même
    compteur process, jamais dupliqué."""
    return len(_bilan)


def finale_bilan_copier(action: dict) -> None:
    """Bouton « Copier le bilan (N) » (issue #560) : la copie presse-
    papiers elle-même reste CÔTÉ ÉCRAN (même mécanisme que « Copier »,
    #516) — ce serveur ne fait que construire le texte PGN et l'envoyer."""
    pgn = _construire_pgn_bilan()
    if pgn:
        send_event("finale_bilan_copie", {"pgn": pgn})


def finale_bilan_vider(action: dict) -> None:
    """« Vider le bilan » (issue #560) : confirmation déjà faite CÔTÉ ÉCRAN
    (`confirm()`, même convention que « Recommencer l'étape » etc.) — le
    serveur exécute la demande telle quelle, sans re-confirmer. Le bouton
    n'est envoyé que depuis l'écran « Nouvelle position » (même convention
    que les autres actions `finale_np_*`, gardées côté client) — son
    `app_state` mémorisé est donc réécrit ici (import LOCAL, comme
    _lancer_tirage_autre ci-dessus, jamais au sommet du fichier, pour éviter
    un import circulaire avec finale_np.py) pour qu'un rechargement de page
    juste après ne réaffiche pas l'ancien compteur."""
    _bilan.clear()
    send_event("finale_bilan_vide", {"bilan_n": 0})
    from nicsoft.core.game_manager_modes.finale_np import etat_ecran
    set_app_state("finale_np", etat_ecran())


def _maj_enregistrement(session: dict, generation: int, fin_de_partie: bool = False) -> None:
    """Issue #528, partie B — écrit/retire `partie_N.pgn` pour la partie EN
    COURS, si l'enregistrement est actif pour cette SESSION
    (`session["enregistrement"]`, objet EnregistrementPartie posé une fois
    au lancement, None si la case était décochée) ET que l'étape active
    est bien une partie libre/« Position au hasard » (point 9 — jamais une
    démonstration/répétition, même la continuation libre d'une répétition
    sans filet APRÈS un écart, qui reste "repetition_sans_filet" dans
    session["etape"], voir _etat_unifie — jamais ETAPES_PARTIE_PURE).

    Point 10 : rien avant le PREMIER coup d'Alain (`move_stack` vide).
    Point 11 : nouvelle partie (objet PartieFinale différent du précédent,
    `EnregistrementPartie.partie_a_changee`) -> nouveau numéro de fichier.
    Appeler SOUS `partie_lock` déjà tenu par l'appelant (même convention
    que les `send_event("finale_etat", ...)` voisins) : le PGN est
    construit ICI, synchrone (python-chess pur, rapide) — seule l'écriture
    disque proprement dite part en arrière-plan (point 16, voir
    EnregistrementPartie.ecrire_en_arriere_plan), jamais de blocage de
    l'échiquier ni de retard de l'affichage d'un coup."""
    enr = session.get("enregistrement")
    if enr is None or session.get("etape") not in ETAPES_PARTIE_PURE:
        return
    partie = session.get("partie")
    # Issue #530, point 2 : `partie.board.move_stack` compte aussi bien
    # l'ouverture automatique de l'adversaire (ex. « Roi et pion contre
    # roi », les Noirs jouent d'abord) que les coups hérités d'une
    # démonstration (« Jouer à partir d'ici ») — ni l'un ni l'autre n'est
    # un coup d'Alain. `coups_alain_joues` (déjà utilisé par
    # `_retirer_enregistrement_si_vide` ci-dessous) ne compte jamais ces
    # deux cas : sans coup RÉEL d'Alain, rien n'est écrit — un coup aussitôt
    # repris ne laisse alors plus aucun fichier à retirer.
    if partie is None or partie.coups_alain_joues == 0:
        return
    if enr.partie_a_changee(partie):
        enr.nouvelle_partie(partie)
    titre = _titre_enregistrement(session)
    from datetime import date
    pgn = _construire_pgn_copie(session, titre, date_str=date.today().strftime("%Y.%m.%d"))
    if pgn is None:
        return

    def _on_echec():
        global _enregistrement_dernier_echec
        _enregistrement_dernier_echec = True
        if generation == _current_finale_generation():
            send_event("finale_enregistrement_echec", {})

    def _on_succes(nom_fichier):
        if generation == _current_finale_generation():
            send_event("finale_enregistrement_ok", {"fichier": nom_fichier})

    enr.ecrire_en_arriere_plan(pgn, fin_de_partie=fin_de_partie, on_succes=_on_succes, on_echec=_on_echec)


def _retirer_enregistrement_si_vide(session: dict) -> None:
    """Issue #528, point 11, suite : « Reprendre mon coup » ne laisse plus
    AUCUN coup d'Alain — le fichier de cette partie est retiré (jamais
    réécrit avec une liste de coups vide). Appeler SOUS `partie_lock`,
    juste après un `reprendre_mon_coup()` réussi."""
    enr = session.get("enregistrement")
    partie = session.get("partie")
    if enr is None or partie is None:
        return
    if partie.coups_alain_joues == 0:
        enr.retirer()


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
    verdict_coord = ctx["verdict_coord"]
    erreur_coord  = ctx["erreur_coord"]
    # Issue #528, partie B : clé ABSENTE de tous les `ctx` construits à la
    # main par les tests de câblage existants (test_issue500_finale_
    # repetition_wiring.py et consorts) — jamais une KeyError ici, un
    # défaut qui correspond toujours à la génération courante (donc aucun
    # écrit jamais ignoré comme périmé par _maj_enregistrement) préserve
    # leur comportement inchangé.
    generation    = ctx.get("generation", _current_finale_generation())
    # Issue #558 : même garde que "generation" ci-dessus — ABSENTE des
    # `ctx` construits à la main par les tests de câblage existants
    # (test_issue522_finales_erreurs_wiring.py et consorts), jamais une
    # KeyError ici ; None se comporte comme "rien à notifier/invalider"
    # (voir les sites d'appel ci-dessous).
    resultat_coord = ctx.get("resultat_coord")

    atype = action.get("type", "")
    if atype == "back_menu":
        back_requested.set()
        _bump_finale_generation()
    elif atype == "finale_autre_finale":
        back_requested.set()
        autre_finale_requested.set()
    elif atype == "finale_reprendre_coup":
        # Issue #500, point 16 : disponible aussi en répétition sans filet
        # APRÈS un écart (jamais avant — point 14/15, et jamais en
        # répétition guidée, point 13 : bouton non affiché côté écran).
        if not en_reflexion.is_set() and _etape_libre_active(session):
            with partie_lock:
                partie = session["partie"]
                # Issue #560 : instantané AVANT la reprise — seulement pour
                # une position TIRÉE en partie libre (jamais la
                # continuation libre d'une répétition sans filet après
                # écart, hors périmètre du bilan) où Alain a déjà joué au
                # moins un coup (sinon rien à perdre, snapshot inutile).
                bilan_snapshot = None
                if (
                    entree.get("origine") == "tirage" and session.get("etape") == ETAPE_PARTIE_LIBRE
                    and partie.coups_alain_joues > 0
                ):
                    bilan_snapshot = [m.uci() for m in partie.board.move_stack]
                repris = partie.reprendre_mon_coup()
                if repris and bilan_snapshot is not None:
                    session.setdefault("bilan_snapshots", []).append(bilan_snapshot)
                    session["bilan_reprises"] = session.get("bilan_reprises", 0) + 1
                rep = session.get("repetition")
                if repris and session["etape"] == ETAPE_REPETITION_SANS_FILET and rep is not None:
                    # « Reprendre mon coup » compte comme une AIDE en
                    # répétition sans filet (point 16) — jamais en partie
                    # libre normale.
                    rep.aides += 1
                    if len(partie.board.move_stack) == partie.coups_herites:
                        # « Revenir avant l'écart remet Alain sur la
                        # recette » (point 16) — l'erreur déjà comptée
                        # reste comptée (jamais décrémentée). Issue #502 :
                        # le coup de l'écart lui-même n'est alors plus un
                        # coup réellement joué par Alain (voir docstring
                        # de reprise_atteint_frontiere).
                        rep.reprise_atteint_frontiere()
                        session["partie"] = None
                if repris:
                    # Issue #518, partie A, point 2 : « Reprendre mon
                    # coup » efface tout de suite le message de « Signaler
                    # mes erreurs » affiché (même règle que coup_du, voir
                    # finale_partie.py) — jamais un jugement resté en vol
                    # pour le coup annulé, invalidé ici.
                    session["erreur_signalee"] = None
                    erreur_coord.invalider()
                    # Issue #528, partie B, point 11 : plus aucun coup
                    # d'Alain -> le fichier de cette partie est retiré ;
                    # sinon réécrit avec la liste de coups raccourcie
                    # (jamais de retard ni de blocage, voir leurs
                    # docstrings).
                    if session.get("partie") is not None:
                        _retirer_enregistrement_si_vide(session)
                        _maj_enregistrement(session, generation)
                etat = _etat_unifie(session, lignes_demo, ligne_pref) if repris else None
            if repris:
                send_event("finale_etat", {**etat, "reflexion": False})
                if session.get("partie") is not None:
                    indice.notifier(session["partie"], partie_lock)
                    if resultat_coord is not None:
                        resultat_coord.notifier(session["partie"], partie_lock, entree)
    elif atype == "finale_indice_toggle":
        # Case « Indice : coup à jouer » (issue #487, étendu #500 point 15
        # à la répétition sans filet APRÈS un écart) : sans effet hors
        # partie libre active (démonstration/répétition en cours de
        # recette, point 8/15 — grisée côté écran).
        if _etape_libre_active(session):
            indice.set_enabled(bool(action.get("value")))
            indice.notifier(session["partie"], partie_lock)
    elif atype == "finale_signaler_erreurs_toggle":
        # « Signaler mes erreurs » décochée (issue #522, point 5 ; corrigé
        # #525) : annule TOUJOURS un calcul encore en vol (jeton bumpé, voir
        # _ErreurCoordinator.invalider), MÊME si aucun message n'est encore
        # affiché — un calcul lancé juste après le coup d'Alain peut encore
        # tourner au moment où la case est décochée ; sans cette
        # invalidation inconditionnelle, son retour tardif affichait quand
        # même le message (défaut #525, non couvert par #522 qui ne
        # l'annulait que si "erreur_signalee" était déjà non vide). Un
        # jugement déjà invalidé n'écrit jamais "session[erreur_signalee]",
        # donc un rechargement de page (qui rejoue le dernier "finale_etat"
        # mémorisé par server.py) ne peut pas non plus le faire réapparaître.
        # Le message déjà affiché n'est, lui, effacé/renvoyé que s'il existe
        # réellement (évite un "finale_etat" inutile sinon). Cochée : rien à
        # faire ici, la préférence relue FRAIS (config.json) suffit à
        # réactiver le calcul au prochain coup d'Alain.
        if not bool(action.get("value")):
            erreur_coord.invalider()
            if session.get("erreur_signalee") is not None:
                with partie_lock:
                    session["erreur_signalee"] = None
                    etat = _etat_unifie(session, lignes_demo, ligne_pref)
                send_event("finale_etat", {**etat, "reflexion": en_reflexion.is_set()})
    elif atype == "finale_montrer_resultat_toggle":
        # « Montrer le résultat » décochée (issue #558) : annule tout de
        # suite un calcul "actuel" encore en vol (même principe que
        # finale_signaler_erreurs_toggle ci-dessus) — jamais affiché après
        # coup. Rien à écrire/effacer côté session (ce verdict n'y est
        # jamais mémorisé, contrairement à "erreur_signalee" — un évènement
        # "finale_resultat_actuel" tardif resterait sans effet, le client
        # ayant déjà masqué la ligne de son côté, voir app_finales.js::
        # finaleToggleMontrerResultat). Cochée : rien à faire, le prochain
        # coup relit config.json FRAIS (_ResultatActuelCoordinator.notifier).
        if not bool(action.get("value")) and resultat_coord is not None:
            resultat_coord.invalider()
    elif atype == "finale_accepter_nulle":
        if not en_reflexion.is_set() and _etape_libre_active(session):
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
                    # Issue #528, partie B, point 10 : la nulle acceptée
                    # ici fixe directement partie.fin sans repasser par la
                    # boucle principale -> le fichier doit être réécrit ici
                    # même chose.
                    _maj_enregistrement(session, generation, fin_de_partie=True)
            if accepte:
                send_event("finale_etat", {**etat, "reflexion": False})
                indice.notifier(session["partie"], partie_lock)
                if resultat_coord is not None:
                    resultat_coord.notifier(session["partie"], partie_lock, entree)
    elif atype == "finale_repetition_voir_coup":
        # « Voir le coup » (issue #500, point 12) : répétition GUIDÉE
        # seulement, tant qu'on suit encore la recette (jamais en sans
        # filet, point 14 — bouton non affiché côté écran). Compte comme
        # une aide une seule fois par coup (SessionRepetition.voir_le_coup).
        if (
            not en_reflexion.is_set() and session["etape"] == ETAPE_REPETITION_GUIDEE
            and session.get("repetition") is not None
        ):
            with partie_lock:
                rep = session["repetition"]
                coup = rep.voir_le_coup()
                etat = _etat_unifie(session, lignes_demo, ligne_pref)
            if coup is not None:
                send_event("finale_etat", {**etat, "reflexion": False})
                send_event("finale_repetition_coup_recette", {"move": coup.uci()})
    elif atype == "finale_camps_inverses":
        # Sans effet hors partie libre (issue #496, point 15 — grisée côté
        # écran pendant une démonstration) NI pour une position posée/
        # importée (issue #507, point 1 — grisée côté écran, réglage
        # mémorisé ni lu ni modifié dans ce cas, voir le garde-fou "id" in
        # entree dans _lancer_etape et save_config ci-dessous).
        if not en_reflexion.is_set() and session["etape"] == "partie_libre" and "id" in entree:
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
        # Issue #496, points 6/7/13 (étendu #500, points 3/4/5 aux deux
        # répétitions) : choisir une étape, "Recommencer l'étape" (la même
        # étape, depuis le début — compteurs d'erreurs/aides repartis à
        # zéro, nouvelle SessionRepetition) ou une ligne du menu "Ligne"
        # (relance TOUJOURS l'étape ACTIVE — démonstration OU l'une des
        # deux répétitions, point 4, jamais figée sur "démonstration"
        # depuis #500) — la confirmation côté écran ("partie non terminée,
        # continuer ?") a déjà eu lieu avant l'envoi de cette action ; le
        # serveur l'exécute telle quelle, sans jamais la redemander.
        if not en_reflexion.is_set():
            etapes_valides = (ETAPE_DEMONSTRATION, ETAPE_PARTIE_LIBRE, ETAPE_POSITION_HASARD) + ETAPES_REPETITION
            if atype == "finale_etape_recommencer":
                etape_cible = session["etape"]
            elif atype == "finale_demo_ligne_choisir":
                etape_cible = session["etape"] if session["etape"] in ETAPES_AVEC_LIGNE else ETAPE_DEMONSTRATION
            else:
                demandee = action.get("etape")
                etape_cible = demandee if demandee in etapes_valides else session["etape"]

            if etape_cible == ETAPE_POSITION_HASARD:
                # Issue #507, points 9/11 : choisir cette étape (sélecteur,
                # ou "Recommencer l'étape" si elle était déjà active) tire
                # TOUJOURS une position FRAÎCHE (même comportement que le
                # bouton dédié « Autre position au hasard » — "Rejouer
                # cette position" a sa propre action, voir ci-dessous).
                # Jamais via _lancer_etape (synchrone) : un tirage peut
                # prendre du temps, voir _lancer_hasard.
                if not _hasard_disponible(entree):
                    send_event("finale_erreur", {"message_key": "finales.erreur.hasard_indisponible"})
                    vb.kill_switch.set()
                    return
                _lancer_hasard(ctx, rejouer=False)
                vb.kill_switch.set()
                return
            if atype == "finale_demo_ligne_choisir":
                ligne_demandee = action.get("fichier")
            elif etape_cible in ETAPES_AVEC_LIGNE:
                # Point 4 : la ligne choisie est gardée d'une étape à
                # l'autre (démonstration <-> répétitions) tant qu'aucune
                # ligne explicite n'est fournie.
                ligne_demandee = ligne_pref[0]
            else:
                ligne_demandee = None
            en_reflexion.set()
            with partie_lock:
                # Issue #560, point 2 : « Recommencer l'étape » rejoue une
                # position TIRÉE depuis le tout début — instantané de la
                # tentative abandonnée AVANT que _lancer_etape ne construise
                # la nouvelle PartieFinale (jamais pour un simple
                # changement d'étape/de ligne, qui n'abandonne rien en
                # partie libre : l'étape/ligne cible diffère alors de
                # l'étape courante ou la partie libre reste `session["partie"]`
                # inchangée — seul "Recommencer l'étape" relance la MÊME
                # étape depuis zéro).
                if (
                    atype == "finale_etape_recommencer" and etape_cible == ETAPE_PARTIE_LIBRE
                    and entree.get("origine") == "tirage" and session.get("partie") is not None
                    and session["partie"].coups_alain_joues > 0
                ):
                    session.setdefault("bilan_snapshots", []).append(
                        [m.uci() for m in session["partie"].board.move_stack]
                    )
                    session["bilan_reprises"] = session.get("bilan_reprises", 0) + 1
                ok = _lancer_etape(session, etape_cible, entree, jouer_fn_adv, juger_coup_fn, ligne_demandee)
                if ok:
                    # Issue #522, point 5 : la partie vient d'être remplacée
                    # (_lancer_etape construit toujours un nouvel objet) —
                    # tout message de « Signaler mes erreurs » concernait
                    # l'ancienne, jamais affiché pour celle-ci. Un calcul
                    # encore en vol pour l'ancienne partie est déjà ignoré
                    # par _ErreurCoordinator (comparaison d'identité avec
                    # `partie_ref`), sans rien de plus ici.
                    session["erreur_signalee"] = None
                etat = _etat_unifie(session, lignes_demo, ligne_pref) if ok else None
            en_reflexion.clear()
            if not ok:
                # Issue #500, point 3 : aucune recette valide pour cette
                # répétition (client en décalage par rapport au grisage —
                # session laissée STRICTEMENT inchangée par _lancer_etape).
                send_event("finale_erreur", {"message_key": "finales.erreur.repetition_sans_ligne"})
                vb.kill_switch.set()
                return
            send_event("finale_etat", {**etat, "reflexion": False})
            if etape_cible == ETAPE_PARTIE_LIBRE:
                indice.notifier(session["partie"], partie_lock)
                if resultat_coord is not None:
                    resultat_coord.notifier(session["partie"], partie_lock, entree)
            else:
                indice.invalider()
                if resultat_coord is not None:
                    resultat_coord.invalider()
            verdict_coord.nouveau_jeton()
            vb.discard_pending_moves()
            if etape_cible in ETAPES_REPETITION:
                # Point 6 : l'éventuelle ouverture de l'adversaire (recette)
                # se joue APRÈS cet état de lancement, avec sa pause visible
                # — jamais dans _lancer_etape (voir sa docstring).
                _repetition_ouverture_adversaire(ctx, session["repetition"])
    elif atype in ("finale_hasard_autre", "finale_hasard_rejouer"):
        # Issue #507, point 11 : remplacent « Recommencer l'étape » une
        # fois dans l'étape « Position au hasard » — "autre" tire une
        # NOUVELLE position, "rejouer" reprend la DERNIÈRE tirée
        # (session["hasard_fen"]) depuis son début. Jamais bloqués par une
        # partie déjà terminée (point 11, "aussi possibles une fois la
        # partie terminée") — seule la réflexion de l'ordinateur les
        # bloque, comme les autres changements d'étape.
        if not en_reflexion.is_set() and _hasard_disponible(entree):
            _lancer_hasard(ctx, rejouer=(atype == "finale_hasard_rejouer"))
    elif atype == "finale_tirage_autre":
        # Issue #508, point 14 : nouveau tirage, mêmes réglages — seulement
        # pour une partie issue d'un tirage (bouton absent côté écran sinon).
        if not en_reflexion.is_set() and entree.get("origine") == "tirage":
            _lancer_tirage_autre(ctx)
    elif atype == "finale_tirage_reglages":
        # « Réglages du tirage » (point 14) : retour à l'écran « Nouvelle
        # position », réglages laissés tels qu'Alain les a laissés (jamais
        # modifiés par la partie — voir core/game_manager_modes/
        # finale_np.py::_tirage) — la confirmation (coup déjà joué ou non)
        # est entièrement côté client, le serveur exécute la demande telle
        # quelle, comme "back_menu"/"finale_autre_finale".
        if entree.get("origine") == "tirage":
            back_requested.set()
            ctx["tirage_reglages_requested"].set()
    elif atype == "finale_tirage_enregistrer":
        # « Enregistrer » (point 14) : la position de DÉPART tirée
        # (entree["fen"]/["camp_alain"] — JAMAIS la position atteinte),
        # même contrôle de doublon que l'écran « Nouvelle position »
        # (finale_pgn_import.trouver_doublon) — la partie en cours continue
        # ensuite, inchangée.
        if entree.get("origine") == "tirage":
            nom = (action.get("nom") or "").strip()
            if not nom:
                send_event("finale_np_erreur", {"message_key": "finales.np.erreur.nom_requis"})
            else:
                description = (action.get("description") or "").strip()
                categorie = "mat" if action.get("liste") == "mats" else "finale"
                doublon = None
                if not action.get("force"):
                    doublon = finale_pgn_import.trouver_doublon(entree["fen"], categorie, get_finales())
                if doublon is not None:
                    send_event("finale_np_doublon", {"nom": doublon.get("nom", "")})
                else:
                    entree_sauvee = add_finale(
                        entree["fen"], entree["camp_alain"], nom, description, categorie=categorie,
                    )
                    if entree_sauvee is None:
                        send_event("finale_np_erreur", {"message_key": "finales.np.erreur.enregistrement_echec"})
                    else:
                        send_event(
                            "finale_np_enregistre",
                            {"id": entree_sauvee["id"], "categorie": categorie, "nom": entree_sauvee["nom"]},
                        )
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
                    # Issue #522, point 5 : nouvelle partie — jamais de
                    # message hérité d'une session précédente.
                    session["erreur_signalee"] = None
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
                if resultat_coord is not None:
                    resultat_coord.notifier(session["partie"], partie_lock, entree)
                # Aucun clic n'est censé avoir pu atteindre l'échiquier
                # pendant la démonstration (point 11) — vidage défensif
                # seulement, avant que la boucle principale ne reprenne
                # l'attente d'un coup sur cette toute nouvelle partie.
                vb.discard_pending_moves()
    elif atype == "finale_copier_pgn":
        # Bouton « Copier » (issue #516, partie A) : disponible dans toutes
        # les étapes dès qu'au moins un coup est joué — jamais de condition
        # sur en_reflexion/l'étape ici (lecture seule, aucun état modifié,
        # contrairement à toutes les autres branches ci-dessus). `titre`
        # absent/non une chaîne (défensif) : _construire_pgn_copie() retombe
        # sur "Finale" plutôt que de planter.
        with partie_lock:
            pgn = _construire_pgn_copie(session, action.get("titre"))
        if pgn:
            send_event("finale_pgn_copie", {"pgn": pgn})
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
            # Issue #535 : même réalignement que la fin normale de session
            # ci-dessous — ce retour direct au menu n'est jamais passé par
            # "back_menu" générique.
            set_virtual_mode(not is_board_connected())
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
        `jouer_fn` tel quel, comme avant cette issue.

        Issue #508, point 12 : une position tirée avec les TABLES joue
        TOUJOURS le meilleur coup des tables (jamais une défense variée,
        case grisée côté écran sans modifier le réglage mémorisé — voir
        "adversaire_varie_dispo" dans _demarrer_session_finale) — repli sur
        l'adversaire normal à pleine force si aucune table ne répond,
        SANS jamais bloquer la partie."""
        if entree.get("origine") == "tirage" and entree.get("tirage_methode") == "tables":
            coup_uci = finale_tablebase.meilleur_coup_pour_adversaire(board.fen())
            if coup_uci:
                try:
                    mv = chess.Move.from_uci(coup_uci)
                except ValueError:
                    mv = None
                if mv is not None and mv in board.legal_moves:
                    return mv
            return jouer_fn(board)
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

    def _erreur_evaluer_fn(board: chess.Board):
        """« Signaler mes erreurs » (issue #518, partie A, point 2) — même
        moteur pleine force que l'adversaire/l'indice (jamais un second
        moteur), WDL du camp au trait (même convention que info_pour_alain
        ci-dessus)."""
        if engine is None or not hasattr(engine, "evaluate"):
            return None
        return engine.evaluate(board).get("wdl")

    erreur_coord = _ErreurCoordinator(_erreur_evaluer_fn)

    def _resultat_evaluer_fn(board: chess.Board):
        """Issue #558 — même moteur pleine force que l'adversaire/l'indice
        (jamais un second moteur), même signature que `_evaluer_fn` de
        `_calculer_resultat_depart` ci-dessous (clés "cp"/"mate", voir
        finale_verdict_estime.verdict_estime_pour_alain)."""
        if engine is None or not hasattr(engine, "evaluate"):
            return None
        return engine.evaluate(board)

    resultat_coord = _ResultatActuelCoordinator(_resultat_evaluer_fn)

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
    # Issue #500 : "repetition" (SessionRepetition) rejoint "partie"/"demo"
    # — un seul des trois vaut autre chose que None à la fois, SAUF
    # pendant une répétition sans filet APRÈS un écart, où "repetition"
    # (compteurs/ligne) ET "partie" (PartieFinale de continuation libre)
    # coexistent (voir SessionRepetition.diverged, _etat_unifie).
    session = {
        "etape": None, "partie": None, "demo": None, "repetition": None,
        # Issue #513, point 7 : référence PARTAGÉE vers `entree` (même objet
        # que ctx["entree"] ci-dessous, jamais une copie) — ses mutations
        # ultérieures (ex. "tirage_resultat" après « Autre position », voir
        # _lancer_tirage_autre) restent visibles ici sans rien de plus, pour
        # que _augmenter puisse toujours lire les champs "origine"/
        # "tirage_methode"/"tirage_resultat"/"mat_pas_avant_ignore" à jour.
        "entree": entree,
        # Issue #507, points 8-17 : jeton/position tirée/indicateur de
        # calcul propres à l'étape « Position au hasard » — voir
        # _lancer_hasard/_demarrer_tirage_hasard ci-dessus.
        "hasard_jeton": 0, "hasard_fen": None, "hasard_en_cours": False,
        # Issue #508, point 14 : jeton/indicateur propres à « Autre
        # position » d'une partie issue d'un tirage (écran « Nouvelle
        # position ») — voir _lancer_tirage_autre ci-dessous. Non
        # pertinent (jamais lus) pour une finale de la bibliothèque.
        # Issue #512, point 6 : dernier échec de « Autre position »
        # ({"code", "reglages_actifs"} ou None) — voir _augmenter.
        "tirage_jeton": 0, "tirage_en_cours": False, "tirage_erreur": None,
        # Issue #518, partie A, point 2 : voir _augmenter/_ErreurCoordinator.
        "erreur_signalee": None,
        # Issue #528, partie B, point 14 : « Enregistrer mes parties » est lu
        # UNE SEULE FOIS ici, au lancement de CETTE session (jamais pendant,
        # la case ne vivant que sur l'écran de choix) — None si décochée,
        # sinon un EnregistrementPartie neuf (un seul par session, réutilisé
        # pour toutes les parties enregistrables qui s'y succèdent, voir
        # _maj_enregistrement/EnregistrementPartie.nouvelle_partie).
        "enregistrement": _nouvel_enregistrement_si_actif(),
    }
    # Issue #560 : suivi du bilan de séance — voir _bilan_nouvelle_entree.
    _bilan_nouvelle_entree(session)
    if any(l["valide"] for l in lignes_demo):
        session["demo"] = finale_demo_session.demarrer_demo(
            entree["fen"], entree["camp_alain"], entree.get("categorie", "finale"), None,
        )
        session["etape"] = ETAPE_DEMONSTRATION
        ligne_pref[0] = session["demo"].ligne_fichier
    else:
        session["partie"] = _nouvelle_partie_pour_entree(entree, camps_inverses, jouer_fn_adversaire, juger_coup_fn)
        session["etape"] = ETAPE_PARTIE_LIBRE

    # Issue #518, partie A, point 1 : « Montrer le résultat » — verdict de
    # la position de DÉPART pour Alain (entree["fen"]/entree["camp_alain"],
    # réutilise finale_verdict_estime.py, écran « Nouvelle position »),
    # calculé en ARRIÈRE-PLAN (jamais dans ce fil) pour ne jamais retarder
    # le lancement de la partie — jamais pour une finale de la
    # BIBLIOTHÈQUE ("id" in entree), là où le résultat n'a aucun sens
    # pédagogique. Mémorisé par send_event() (voir server.py) : un
    # rechargement de page pendant ou après ce calcul le redonne sans
    # jamais le relancer. Jeton de session (`generation`, déjà utilisé
    # partout ailleurs dans cette fonction) : un calcul en retard sur une
    # session déjà abandonnée (« Autre position »/retour au menu) n'est
    # jamais envoyé. Jamais pour une position TIRÉE (écran « Nouvelle
    # position », "Tirer au hasard") : son résultat est déjà connu, sûr,
    # SANS calcul supplémentaire (entree["tirage_resultat"], voir
    # app_finales.js::_finaleTirageTitre, elle-même déjà gouvernée par
    # « Montrer le résultat »).
    # Issue #558, point 3 : « Montrer le résultat » décochée -> AUCUN calcul,
    # ni pour la position de départ ni pour la position actuelle (relu
    # FRAIS, jamais mémorisé — même garde que _ResultatActuelCoordinator).
    from nicsoft.core.config_manager import load_config as _load_config_resultat
    if (
        "id" not in entree and entree.get("origine") != "tirage"
        and _load_config_resultat().get("finales_montrer_resultat", True)
    ):
        def _calculer_resultat_depart():
            # Jamais laissé crasher ce fil (même principe que
            # _NpVerdictCoordinator._calculer, finale_np.py) : un échec
            # imprévu (réseau, tables, moteur) doit se traduire par "aucun
            # résultat affiché", jamais par un message d'erreur ni un fil
            # mort qui n'enverrait jamais "finale_resultat_depart".
            try:
                verdict = finale_verdict_estime.verdict_estime_pour_alain(
                    entree["fen"], entree["camp_alain"], _resultat_evaluer_fn,
                )
            except Exception:
                logger.warning(
                    "[FINALES] Verdict de la position de départ indisponible", exc_info=True,
                )
                verdict = None
            if generation == _current_finale_generation():
                send_event("finale_resultat_depart", {"resultat_depart": verdict})

        threading.Thread(
            target=_calculer_resultat_depart, daemon=True, name="finale_resultat_depart_worker",
        ).start()

    # Issue #500, point 10 : verdict "aussi_valable"/"moins_bon" Stockfish
    # (hors tables, repli) — point de vue du camp qui vient de jouer,
    # sentinelle mat/cp unifiée (même principe que engine_analysis.py),
    # PAS un second moteur. dtm_fn = même fonction que juger_coup_fn
    # ci-dessus (finale_tablebase.distances_dtm_coups), pour la vraie
    # distance au mat en priorité sur la distance corrigée.
    def evaluer_apres_fn(board_apres: chess.Board, camp_color: bool):
        if engine is None or not hasattr(engine, "evaluate"):
            return None
        info = engine.evaluate(board_apres, depth=8)
        mate, cp = info.get("mate"), info.get("cp")
        sign = -1 if board_apres.turn != camp_color else 1
        if mate is not None:
            valeur = (100_000 - mate) if mate > 0 else (-100_000 - mate)
            return sign * valeur
        if cp is not None:
            return sign * cp
        return None

    verdict_coord = _RepetitionVerdictCoordinator()

    vb = VirtualBoard()
    set_virtual_board(vb)
    set_nl_inst_ref(vb)

    send_event("finale_etat", {**_etat_unifie(session, lignes_demo, ligne_pref), "reflexion": False})
    if session["etape"] == "partie_libre":
        indice.notifier(session["partie"], partie_lock)
        resultat_coord.notifier(session["partie"], partie_lock, entree)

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
    # Issue #508, point 14 : « Réglages du tirage » (position issue d'un
    # tirage uniquement) — même rôle qu'autre_finale_requested ci-dessus,
    # affiche l'écran « Nouvelle position » plutôt que le menu/l'écran de
    # choix à la toute fin de cette fonction.
    tirage_reglages_requested = threading.Event()

    ctx = {
        "session": session, "partie_lock": partie_lock, "vb": vb, "indice": indice,
        "entree": entree, "jouer_fn": jouer_fn, "jouer_fn_adversaire": jouer_fn_adversaire,
        "juger_coup_fn": juger_coup_fn, "lignes_demo": lignes_demo, "ligne_pref": ligne_pref,
        "verdict_coord": verdict_coord, "evaluer_apres_fn": evaluer_apres_fn, "erreur_coord": erreur_coord,
        "resultat_coord": resultat_coord,
        # Issue #560 : même fonction que resultat_coord (moteur pleine
        # force, jamais un second) — voir _lancer_tirage_autre/_bilan_finaliser.
        "resultat_evaluer_fn": _resultat_evaluer_fn,
        "dtm_fn": finale_tablebase.distances_dtm_coups, "en_reflexion": en_reflexion,
        # Issue #507, point 16 : "engine" (même instance pleine force que
        # l'adversaire/l'indice, jamais un second moteur) et
        # "back_requested" pour _lancer_hasard/_demarrer_tirage_hasard —
        # back_requested y sert à détecter qu'un tirage en vol concerne une
        # session déjà abandonnée (retour au menu/autre finale) AVANT de
        # l'appliquer.
        "engine": engine, "back_requested": back_requested,
        "tirage_reglages_requested": tirage_reglages_requested,
        # Issue #528, partie B : jeton de session, pour que les callbacks
        # d'écriture de _maj_enregistrement (voir finale_reprendre_coup/
        # finale_accepter_nulle ci-dessous) n'envoient jamais rien pour une
        # session déjà abandonnée (même garde que partout ailleurs).
        "generation": generation,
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
            repetition = session["repetition"]
        # Issue #500 : une répétition encore sur sa recette (`repetition`
        # non divergée) a son propre plateau (`repetition.board`) — un coup
        # d'Alain y est traité par _traiter_coup_repetition (voir plus
        # bas), jamais ici. "partie_libre", OU une répétition sans filet
        # APRÈS un écart (`repetition.diverged`), utilisent le plateau
        # ordinaire d'une PartieFinale — code INCHANGÉ depuis #489/#492
        # pour cette branche, seul `_etat_unifie` (ci-dessous) sait ajouter
        # les champs de répétition par-dessus quand c'est le cas.
        repetition_sur_recette = (
            etape_actuelle in ETAPES_REPETITION and repetition is not None and not repetition.diverged
        )
        actif = repetition if repetition_sur_recette else (
            partie if etape_actuelle in (ETAPE_PARTIE_LIBRE, ETAPE_REPETITION_SANS_FILET, ETAPE_POSITION_HASARD)
            else None
        )
        if actif is None:
            # Démonstration en cours (issue #496) : navigation entièrement
            # gérée par _actions_watcher ci-dessus — rien à attendre ici,
            # juste un réveil périodique pour constater un changement
            # d'étape ou un retour au menu.
            time.sleep(0.1)
            continue
        if actif.fin is not None:
            # Fin de partie/de ligne affichée côté écran — plus rien à
            # attendre que le retour au menu (traité par _actions_watcher).
            time.sleep(0.1)
            continue
        vb.game_board = actif.board.copy()
        vb.kill_switch.clear()
        try:
            uci = vb.await_move()
        except ExitNicLink:
            continue  # réveillé par _actions_watcher (reprendre/nulle/back_menu/changement d'étape)
        if back_requested.is_set():
            break
        with partie_lock:
            if session["etape"] != etape_actuelle or session["partie"] is not partie or session["repetition"] is not repetition:
                # L'étape (ou l'objet qu'elle pilote — "Jouer à partir
                # d'ici"/"Recommencer l'étape"/divergence sans filet) a
                # changé pendant l'attente de ce coup (issue #496, étendu
                # #500) : il concernait une position désormais abandonnée,
                # jamais rejoué contre la nouvelle.
                continue
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            continue
        if move not in actif.board.legal_moves:
            continue

        if repetition_sur_recette:
            _traiter_coup_repetition(ctx, repetition, move)
            continue

        # Coup accepté : affiché tout de suite, AVANT la réflexion de
        # l'ordinateur (#482, point A) — et plus aucun autre coup ne peut
        # partir de l'échiquier Finales tant que le trait n'est pas revenu
        # à Alain (en_reflexion, vérifié par _handle_finale_action ;
        # discard_pending_moves ci-dessous pour les coups reçus entre-temps).
        en_reflexion.set()
        with partie_lock:
            # Issue #518, partie A, point 2 : position AVANT le coup
            # d'Alain, capturée ICI (board pas encore poussé) — comparée
            # ensuite à la position d'après, en arrière-plan. Le jugement
            # affiché pour le coup PRÉCÉDENT disparaît dès maintenant
            # (coup suivant d'Alain), avant même que le nouveau ne soit
            # prêt — même principe que coup_du (finale_partie.py).
            fen_avant_erreur = partie.board.fen()
            session["erreur_signalee"] = None
            etat_alain = partie.jouer_coup_alain_seul(move)
            etat_alain_complet = _etat_unifie(session, lignes_demo, ligne_pref) if "erreur" not in etat_alain else None
            if "erreur" not in etat_alain:
                # Issue #528, partie B, point 10 : fichier créé/réécrit dès
                # le premier coup d'Alain, puis après chacun des siens —
                # jamais un retard perceptible, l'écriture disque elle-même
                # étant toujours en arrière-plan (voir _maj_enregistrement).
                _maj_enregistrement(session, generation)
                # Issue #560 : au moins un coup joué par Alain sur cette
                # position TIRÉE -> une entrée de bilan sera créée quand
                # cette tentative se clôt (_bilan_finaliser) — jamais remis
                # à False ensuite, même si « Reprendre mon coup » annule
                # ensuite ce coup (voir sa docstring).
                if entree.get("origine") == "tirage" and session.get("etape") == ETAPE_PARTIE_LIBRE:
                    session["bilan_a_joue"] = True
        if "erreur" in etat_alain:
            # Défensif seulement : le coup vient d'être vérifié légal
            # ci-dessus ; ne peut arriver qu'à la suite d'un "Reprendre mon
            # coup" glissé dans la fraction de seconde précédente.
            en_reflexion.clear()
            vb.discard_pending_moves()
            continue
        # Issue #518, partie A, point 2 : « Signaler mes erreurs » — jamais
        # pour une finale de la BIBLIOTHÈQUE ("id" in entree), relue FRAIS
        # (comme finales_coup_du/finales_adversaire_varie) : case décochée,
        # AUCUN calcul (ni tables ni moteur). Lancé en ARRIÈRE-PLAN (jamais
        # dans ce fil), pour n'ajouter aucun délai perceptible à la réponse
        # de l'ordinateur — token toujours renouvelé (même case décochée),
        # pour invalider un calcul resté en vol d'un coup précédent.
        erreur_token = erreur_coord.nouveau_jeton()
        if "id" not in entree:
            from nicsoft.core.config_manager import load_config as _load_config_erreur
            if _load_config_erreur().get("finales_signaler_erreurs", False):
                erreur_coord.calculer_en_arriere_plan(
                    erreur_token, fen_avant_erreur, partie.board.copy(), partie.camp_alain,
                    session, partie_lock, partie, lignes_demo, ligne_pref,
                )
        if partie.fin is not None:
            # Le coup d'Alain termine la partie directement : la fin
            # s'affiche sans aucune indication de réflexion (#482, point A)
            # — AVANT le jugement du coup (issue #489, ci-dessous), qui ne
            # doit jamais la retarder, même si ce coup est lui aussi jugé
            # (ex. pat donné dans une position gagnée).
            en_reflexion.clear()
            vb.discard_pending_moves()
            send_event("finale_etat", {**etat_alain_complet, "reflexion": False})
            indice.notifier(partie, partie_lock)
            resultat_coord.notifier(partie, partie_lock, entree)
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
                # Issue #528, partie B, point 10 : la partie se termine
                # directement sur le coup d'Alain -> fichier réécrit avec le
                # résultat final et le commentaire "Il fallait…" éventuel,
                # TOUJOURS (pas seulement si jugement n'est pas None).
                _maj_enregistrement(session, generation, fin_de_partie=True)
                if jugement is not None:
                    send_event(
                        "finale_etat",
                        {**_etat_unifie(session, lignes_demo, ligne_pref), "reflexion": False},
                    )
            continue
        send_event("finale_etat", {**etat_alain_complet, "reflexion": True})
        # Alain vient de jouer : tout indice affiché pour la position
        # d'avant son coup est désormais périmé — invalidé tout de suite
        # (jamais affiché), avant même la réflexion de l'ordinateur.
        indice.notifier(partie, partie_lock)
        resultat_coord.notifier(partie, partie_lock, entree)
        with partie_lock:
            # Issue #489 : jugement du coup d'Alain calculé ICI (jamais
            # avant l'envoi de son coup ci-dessus) — reste du budget
            # "~1 seconde" déjà accordé à la réflexion de l'ordinateur
            # (jouer_coup_adversaire, juste après, même verrou/même
            # réflexion visible côté écran), jamais un second délai visible.
            partie.juger_dernier_coup_alain()
            partie.jouer_coup_adversaire()
            etat_final_complet = _etat_unifie(session, lignes_demo, ligne_pref)
            # Issue #528, partie B, point 10 : réécrit après la réponse de
            # l'ordinateur — fin_de_partie si son coup termine la partie
            # (mat/pat/nulle donnés par l'ordinateur).
            _maj_enregistrement(session, generation, fin_de_partie=(partie.fin is not None))
        en_reflexion.clear()
        # Tout coup arrivé pendant la réflexion (ex. second clic) est
        # ignoré en silence ici — jamais relu plus tard contre une position
        # différente (cause du défaut #482 : coup reçu deux fois, rejeté
        # comme illégal après coup).
        vb.discard_pending_moves()
        send_event("finale_etat", {**etat_final_complet, "reflexion": False})
        indice.notifier(partie, partie_lock)
        resultat_coord.notifier(partie, partie_lock, entree)

    back_requested.set()
    # Session terminée — un calcul d'indice encore en vol (fil démon,
    # jamais joint : voir _IndiceCoordinator, "ni retour au menu ralenti")
    # ne doit plus jamais rien envoyer, même s'il se termine après coup.
    indice.set_enabled(False)
    resultat_coord.invalider()
    vb.kill_switch.set()
    watcher.join(timeout=1.0)
    if watcher.is_alive():
        # Issue #540 : sous forte charge CPU (ex. suite de tests pytest-xdist
        # -n 8), 1s ne suffit pas toujours à réveiller `watcher` (fil
        # `finale_actions_watcher`) une fois `back_requested` posé — reproduit
        # de façon déterministe avec une charge CPU artificielle (16 process
        # `yes` sur 8 coeurs, voir rapport de clôture). Tant que ce fil reste
        # vivant, il continue de lire `ihm_port.get_action_queue()` (file
        # GLOBALE, partagée avec la session SUIVANTE) : il peut y voler une
        # action qui lui était destinée (l'action disparaît pour elle) et
        # émettre un `finale_etat`/`finale_erreur` PÉRIMÉ (position de
        # départ de CETTE session) vers le backend déjà réaffecté à la
        # session suivante au moment où ce fil se réveille enfin — cause
        # réelle de l'échec intermittent #534/#537/#538/#540 (`_finale_thread`
        # rapportait la session "terminée" alors que `watcher` vivait
        # encore). Deuxième attente, bornée mais plus généreuse, avant
        # d'abandonner en le signalant clairement (jamais silencieux) —
        # n'allonge la fin de session que dans ce cas pathologique, jamais
        # dans le cas normal (watcher sort de sa boucle en quelques ms).
        watcher.join(timeout=4.0)
        if watcher.is_alive():
            logger.warning(
                "[FINALES] fil _actions_watcher (génération %d) encore actif "
                "après 5s à la fin de la session — attente prolongée, SANS "
                "BORNE CETTE FOIS, avant de rendre la main (issue #568). Ce "
                "fil ne bloque jamais (sa seule attente interne est le "
                "get_action(timeout=0.3) ci-dessus, et `back_requested` est "
                "déjà posé) : un simple retard d'ordonnancement CPU finit "
                "toujours par se résorber. Mais `_finale_thread` ne doit "
                "JAMAIS se signaler terminé tant qu'il lit encore la file "
                "d'actions GLOBALE, partagée avec la session SUIVANTE — "
                "sinon il peut lui voler une action ou lui envoyer un "
                "évènement périmé (cause réelle de l'échec intermittent "
                "#534/#537/#538/#540, reproduit ici sous -n 8 sans même "
                "charge artificielle supplémentaire).",
                generation,
            )
            watcher.join()

    # Issue #560 : clôt le bilan de la tentative en cours — « Retour au
    # menu »/« Choisir une autre finale »/« Réglages du tirage » (les trois
    # seuls chemins qui mènent ici, voir la fin de cette fonction) quittent
    # tous la session de cette position TIRÉE ; `watcher` déjà arrêté
    # ci-dessus, plus aucune action concurrente ne touche `session`/`entree`.
    with partie_lock:
        _bilan_finaliser(session, entree, _resultat_evaluer_fn)

    if engine_holder:
        try:
            engine_holder[0].quit()
        except Exception as e:
            logger.warning("[FINALES] Fermeture moteur échouée : %s", e)
    set_virtual_board(None)
    set_nl_inst_ref(None)

    if generation == _current_finale_generation():
        if tirage_reglages_requested.is_set():
            # « Réglages du tirage » (issue #508, point 14) : affiche
            # l'écran « Nouvelle position » directement — jamais
            # launch_finale_np() en l'important ici au sommet du fichier
            # (import circulaire, finale_np.py important déjà ce module) ;
            # même raison que pour "autre_finale_requested" ci-dessous de
            # ne jamais joindre CE thread lui-même.
            from nicsoft.core.game_manager_modes.finale_np import launch_finale_np
            web_server._app_state = "finale_np"
            launch_finale_np()
            logger.info("[FINALES] Session terminée -> réglages du tirage (génération=%d)", generation)
        elif autre_finale_requested.is_set():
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
            # Issue #535 : même réalignement que le "back_menu" générique
            # de alchess.py — « Retour au menu » cliqué PENDANT une partie
            # passe par ce chemin-ci (action_queue, jamais _handle_menu_
            # action), qui doit donc faire le même réalignement lui-même.
            set_virtual_mode(not is_board_connected())
            web_server._app_state = "menu"
            set_app_state("menu")
            logger.info("[FINALES] Session terminée (génération=%d)", generation)
    else:
        logger.info(
            "[FINALES] Session terminée en retard, supplantée par une "
            "génération plus récente — état laissé intact (génération=%d)", generation,
        )

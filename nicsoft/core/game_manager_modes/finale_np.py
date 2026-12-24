"""
nicsoft/core/game_manager_modes/finale_np.py — AlChess (issue #505, étape 5a
du portage ChessCoach : « Nouvelle position »)

Écran « Nouvelle position » : poser une position à la main (éditeur
partagé, app_position_editor.js, inchangé — voir docs/contexte/
interface.md) ou importer un PGN (nicsoft.modes.finales.finale_pgn_import,
module déjà générique, réutilisé TEL QUEL : aucune notion de verdict ni de
bibliothèque n'y est ajoutée, pour qu'un futur écran « Mes puzzles » puisse
réutiliser le même import/la même navigation sans en hériter) — choisir les
réglages (couleur jouée par Alain, trait), un verdict informatif (sûr ou
estimé, voir finale_verdict_estime.py), puis jouer tout de suite (SANS
l'enregistrer, nom "Position posée"/"Position importée", camps_inverses
TOUJOURS False — voir finales.py::launch_finale_posee) ou l'enregistrer
dans la bibliothèque (finales.add_finale, copie de sauvegarde déjà faite
par cette fonction).

État de la dernière position/des derniers réglages conservé en MÉMOIRE
PROCESS (`_np` ci-dessous, "même session" au sens de l'issue — jamais
persisté sur disque, jamais partagé avec une autre connexion : serveur
mono-utilisateur, comme le reste d'AlChess).

Le serveur revérifie tout ce qui vient du navigateur (position, couleur,
trait, nom, liste, partie/numéro de coup choisis) — jamais de confiance
dans une valeur déjà validée côté client une première fois."""

import logging
import threading

import chess

from nicsoft.core.ihm_port import send_event, set_app_state
from nicsoft.core.game_manager_modes.finales import launch_finale_posee
from nicsoft.modes.finales import finale_pgn_import, finale_verdict_estime
from nicsoft.modes.finales.finales import add_finale, get_finales

logger = logging.getLogger("FinaleNouvellePosition")


def _etat_initial() -> dict:
    return {
        "source":       None,   # None / "placee" / "importee"
        "fen":          None,
        "camp_alain":   "blancs",
        "trait_touche": False,   # point 6 — "placee" seulement
        "pgn_texte":    None,
        "parties":      [],      # résumés (PartieImportee.resume())
        "partie_index": None,
        "ply":          0,
        "tronque":      False,
    }


# État de PROCESS (voir docstring de module) — un seul verrou simple, cet
# écran n'étant jamais actif pour plus d'une connexion à la fois (serveur
# mono-utilisateur).
_np: dict = _etat_initial()
_np_lock = threading.Lock()


def _set_fen_trait_locked(trait_blancs: bool) -> None:
    """Change seulement le camp au trait de `_np["fen"]` (appelant déjà
    sous _np_lock) — ne valide rien ici (une position ainsi obtenue peut
    devenir illégale, ex. l'autre roi se retrouverait en échec : détecté
    par position_illegale_ou_terminee() au moment de jouer/enregistrer,
    point 9)."""
    if not _np["fen"]:
        return
    board = chess.Board(_np["fen"])
    board.turn = trait_blancs
    _np["fen"] = board.fen()


class _NpVerdictCoordinator:
    """Calcule le verdict informatif (finale_verdict_estime.py) en
    arrière-plan — jamais dans le fil appelant (l'écran doit rester
    utilisable pendant le calcul, point 8). Jeton de génération, bumpé à
    CHAQUE changement de position/couleur/trait : un verdict qui arrive
    après un tel changement n'est jamais envoyé (même principe que
    _IndiceCoordinator, voir finales.py)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._token = 0

    def notifier(self, fen: str, camp_alain: str) -> None:
        with self._lock:
            self._token += 1
            token = self._token

        if finale_verdict_estime.position_illegale_ou_terminee(fen) is not None:
            send_event("finale_np_verdict", {"verdict": None})
            return

        def _calculer():
            # Issue #507, point 3 : la construction du moteur (sous-processus
            # Stockfish) peut lever si l'exécutable est introuvable/invalide —
            # jamais laissé crasher ce fil (plus aucun verdict n'aurait alors
            # été envoyé, écran bloqué sur "calcul en cours"). Repli
            # evaluer_fn=None : verdict_estime_pour_alain() essaie malgré tout
            # d'abord les tables (verdict SÛR si elles suffisent, voir sa
            # docstring), et ne tombe sur TYPE_INCONNU que si elles ne
            # couvrent pas non plus la position.
            try:
                evaluer_fn, engine = _build_evaluer_fn()
            except Exception:
                logger.warning("[FINALES-NP] Moteur indisponible pour le verdict informatif", exc_info=True)
                evaluer_fn, engine = None, None
            try:
                verdict = finale_verdict_estime.verdict_estime_pour_alain(fen, camp_alain, evaluer_fn)
            finally:
                if engine is not None:
                    try:
                        engine.quit()
                    except Exception:
                        pass
            with self._lock:
                if self._token != token:
                    return  # périmé (position/couleur/trait déjà changés, point 8)
            send_event("finale_np_verdict", {"verdict": verdict})

        threading.Thread(target=_calculer, daemon=True, name="finale_np_verdict_worker").start()


_verdict_coord = _NpVerdictCoordinator()


def _build_evaluer_fn():
    """evaluer_fn(board) -> {"cp","mate"} | None, via Stockfish (évaluation
    seule, jamais un coup joué) — retourne aussi l'instance EngineManager
    (None en mode faux moteur) pour que l'appelant la ferme après usage.
    `ALCHESS_FINALES_FAKE_ENGINE=1` : même garde de test que
    finales.py::_build_jouer_fn, jamais positionnée hors tests (évite de
    dépendre d'un vrai Stockfish installé pour les tests e2e)."""
    import os
    if os.environ.get("ALCHESS_FINALES_FAKE_ENGINE") == "1":
        def evaluer_fn(board):
            return {"cp": 0, "mate": None}
        return evaluer_fn, None

    from nicsoft.engine.engine_manager import EngineManager, find_stockfish
    from nicsoft.core.config_manager import validated_engine_path, load_config

    engine_path = validated_engine_path(load_config()) or find_stockfish() or "stockfish"
    engine = EngineManager(engine_path, analyse_active=True)

    def evaluer_fn(board):
        return engine.evaluate(board, depth=8)

    return evaluer_fn, engine


def _partie_courante_locked():
    """PartieImportee courante (relue depuis le texte PGN mémorisé, jamais
    mise en cache — le texte est petit, relire est bon marché, voir
    finale_pgn_import.py) — None si aucune partie importée n'est choisie."""
    texte = _np.get("pgn_texte")
    index = _np.get("partie_index")
    if texte is None or index is None:
        return None
    return finale_pgn_import.charger_partie(texte, index)


def etat_ecran() -> dict:
    """Donnée complète de l'écran (hors verdict, envoyé séparément — voir
    _NpVerdictCoordinator) : position courante, réglages, et navigation
    dans la partie importée le cas échéant."""
    with _np_lock:
        fen          = _np.get("fen")
        source       = _np.get("source")
        camp_alain   = _np.get("camp_alain", "blancs")
        parties      = list(_np.get("parties", []))
        partie_index = _np.get("partie_index")
        ply          = _np.get("ply", 0)
        tronque      = _np.get("tronque", False)
        partie = _partie_courante_locked()

    trait = None
    if fen:
        try:
            trait = "blancs" if chess.Board(fen).turn else "noirs"
        except ValueError:
            trait = None

    nb_ply, sans = 0, []
    if partie is not None and partie.valide:
        nb_ply = len(partie.ucis)
        sans = list(partie.sans)

    probleme = finale_verdict_estime.position_illegale_ou_terminee(fen) if fen else None

    return {
        "source":          source,
        "fen":             fen,
        "camp_alain":      camp_alain,
        "trait":           trait,
        "trait_modifiable": source == "placee",
        "parties":         parties,
        "partie_index":    partie_index,
        "ply":             ply,
        "nb_ply":          nb_ply,
        "sans":            sans,
        "tronque":         tronque,
        "probleme":        probleme,
    }


def _apres_changement_position() -> None:
    set_app_state("finale_np", etat_ecran())
    with _np_lock:
        fen, camp_alain = _np.get("fen"), _np.get("camp_alain", "blancs")
    if fen:
        _verdict_coord.notifier(fen, camp_alain)


def launch_finale_np() -> None:
    """Ouvre l'écran « Nouvelle position » — jamais de garde de mode
    virtuel ici (simple consultation/préparation, comme
    launch_finales_menu() ; la garde s'applique seulement au lancement
    réel d'une partie, voir finale_np_jouer ci-dessous)."""
    _apres_changement_position()


def finale_np_poser_fen(action: dict) -> None:
    """« Placer les pièces » : FEN validée transmise par l'éditeur de
    position partagé (callback peOpen -> pe_apply, déjà revalidée côté
    serveur par la route "validate_position" AVANT l'appel du callback
    client — revalidée une seconde fois ici, jamais de confiance aveugle
    dans ce qui vient du navigateur). Remet à zéro tout import en cours.
    Point 6 : le trait est remis à suivre `camp_alain` (comme à l'arrivée
    sur une position neuve), jusqu'à ce qu'Alain le change lui-même sur
    CET écran (voir finale_np_set_trait)."""
    fen = (action.get("fen") or "").strip()
    try:
        chess.Board(fen)
    except ValueError:
        send_event("finale_np_erreur", {"message_key": "finales.np.erreur.fen_invalide"})
        return
    with _np_lock:
        _np["source"]       = "placee"
        _np["fen"]          = fen
        _np["trait_touche"] = False
        _set_fen_trait_locked(_np.get("camp_alain", "blancs") == "blancs")
        _np["pgn_texte"]    = None
        _np["parties"]      = []
        _np["partie_index"] = None
        _np["ply"]          = 0
        _np["tronque"]      = False
    _apres_changement_position()


def finale_np_set_camp_alain(action: dict) -> None:
    """« Je joue » : Blancs/Noirs. Pour une position placée à la main dont
    le trait n'a pas encore été touché sur cet écran (point 6), le trait
    suit automatiquement — pour une position importée, le trait ne change
    jamais ici (vient de la partie, voir finale_np_set_trait)."""
    camp = action.get("camp")
    if camp not in ("blancs", "noirs"):
        return
    with _np_lock:
        if not _np.get("fen"):
            return
        _np["camp_alain"] = camp
        if _np.get("source") == "placee" and not _np.get("trait_touche"):
            _set_fen_trait_locked(camp == "blancs")
    _apres_changement_position()


def finale_np_set_trait(action: dict) -> None:
    """« Trait » — modifiable seulement pour une position PLACÉE (point 6) ;
    sans effet pour une position importée (ignoré en silence, le client ne
    propose d'ailleurs pas ce contrôle dans ce cas, voir etat_ecran()
    ["trait_modifiable"]). Peut rendre la position illégale (ex. l'autre
    roi se retrouve en échec) — détecté seulement au moment de jouer/
    enregistrer (point 9), jamais bloqué ici : Alain doit pouvoir continuer
    à ajuster la position."""
    trait = action.get("trait")
    if trait not in ("blancs", "noirs"):
        return
    with _np_lock:
        if _np.get("source") != "placee" or not _np.get("fen"):
            return
        _np["trait_touche"] = True
        _set_fen_trait_locked(trait == "blancs")
    _apres_changement_position()


def finale_np_import_texte(action: dict) -> None:
    """« Importer un PGN » : texte déjà lu côté navigateur (fichier choisi
    via FileReader, ou collé — jamais un chemin transmis au serveur, voir
    contraintes de l'issue). Limites de taille/nombre déjà appliquées par
    finale_pgn_import (MAX_TAILLE_OCTETS/MAX_PARTIES) — signalées
    clairement plutôt que silencieusement tronquées sans le dire."""
    texte = action.get("texte") or ""
    if len(texte.encode("utf-8")) > finale_pgn_import.MAX_TAILLE_OCTETS:
        send_event("finale_np_erreur", {"message_key": "finales.np.erreur.pgn_trop_grand"})
        return
    parties, tronque = finale_pgn_import.lister_parties(texte)
    if not parties:
        send_event("finale_np_erreur", {"message_key": "finales.np.erreur.pgn_aucune_partie"})
        return
    with _np_lock:
        _np["source"]       = None
        _np["fen"]          = None
        _np["pgn_texte"]    = texte
        _np["parties"]      = [p.resume() for p in parties]
        _np["partie_index"] = None
        _np["ply"]          = 0
        _np["tronque"]      = tronque
    set_app_state("finale_np", etat_ecran())
    if tronque:
        send_event("finale_np_erreur", {"message_key": "finales.np.erreur.pgn_tronque"})


def finale_np_choisir_partie(action: dict) -> None:
    """Choix d'une partie dans la liste du dernier import (point 4) —
    l'index est revérifié contre le texte PGN mémorisé (jamais la liste
    envoyée par le client, qui ne sert qu'à l'affichage). Position de
    départ (issue #507, point 7, remplace le choix "toujours la FIN" de
    #505) : au DÉBUT si le PGN porte sa propre position de départ
    (étiquettes SetUp/FEN, différente de la position initiale normale —
    c'est alors elle, et non la fin de partie, qui intéresse Alain), à la
    FIN sinon (partie standard : la position de finale étudiée est le plus
    souvent celle atteinte en fin de partie, pas son tout premier coup).
    Alain peut ensuite naviguer librement dans l'historique dans les deux
    cas (point 5)."""
    try:
        index = int(action.get("index"))
    except (TypeError, ValueError):
        return
    with _np_lock:
        texte = _np.get("pgn_texte")
    if texte is None:
        return
    partie = finale_pgn_import.charger_partie(texte, index)
    if partie is None or not partie.valide:
        send_event("finale_np_erreur", {"message_key": "finales.np.erreur.partie_invalide"})
        return
    depart_propre = partie.fen_depart != chess.STARTING_FEN
    with _np_lock:
        _np["partie_index"] = index
        _np["source"]       = "importee"
        _np["ply"]          = 0 if depart_propre else len(partie.ucis)
        _np["fen"]          = partie.fens[_np["ply"]]
        _np["trait_touche"] = True  # sans effet ici (import) — cohérence interne seulement
    _apres_changement_position()


def finale_np_naviguer(action: dict) -> None:
    """Navigation dans la partie importée choisie (point 5) :
    "debut"/"reculer"/"avancer"/"fin", ou `ply` explicite (clic sur un coup
    de la liste) — toujours revalidé contre le nombre réel de coups de la
    partie."""
    with _np_lock:
        texte, index = _np.get("pgn_texte"), _np.get("partie_index")
    if texte is None or index is None:
        return
    partie = finale_pgn_import.charger_partie(texte, index)
    if partie is None or not partie.valide:
        return
    nb = len(partie.ucis)

    cible = action.get("ply")
    cmd = action.get("cmd")
    with _np_lock:
        ply = _np.get("ply", 0)
        if cible is not None:
            try:
                ply = int(cible)
            except (TypeError, ValueError):
                return
        elif cmd == "debut":
            ply = 0
        elif cmd == "fin":
            ply = nb
        elif cmd == "reculer":
            ply = max(0, ply - 1)
        elif cmd == "avancer":
            ply = min(nb, ply + 1)
        else:
            return
        ply = max(0, min(nb, ply))
        _np["ply"] = ply
        _np["fen"] = partie.fens[ply]
    _apres_changement_position()


def finale_np_jouer(action: dict | None = None) -> None:
    """« Jouer cette position » (point 10) : lance la partie SANS
    l'enregistrer, "Position posée"/"Position importée" selon la source.
    Position illégale/déjà terminée (point 9) : refusé, message clair."""
    with _np_lock:
        fen, camp_alain, source = _np.get("fen"), _np.get("camp_alain", "blancs"), _np.get("source")
    if not fen:
        send_event("finale_np_erreur", {"message_key": "finales.np.erreur.aucune_position"})
        return
    probleme = finale_verdict_estime.position_illegale_ou_terminee(fen)
    if probleme:
        send_event("finale_np_erreur", {"message_key": f"finales.np.erreur.position_{probleme}"})
        return
    nom_key = "finales.np.nom_importee" if source == "importee" else "finales.np.nom_posee"
    launch_finale_posee(fen, camp_alain, nom_key)


def finale_np_enregistrer(action: dict) -> None:
    """« Enregistrer » dans une liste (point 13) : nom obligatoire,
    description facultative, liste "finales" ou "mats" (mêmes catégories
    que la bibliothèque, voir finales.py::CATEGORIES). Doublon détecté par
    position (finale_pgn_import.trouver_doublon, position + trait, mêmes
    règles que l'association d'une recette) : signalé une première fois
    (`finale_np_doublon`) sans écrire, puis accepté si le client confirme
    explicitement (`action["force"]`) — jamais un écrasement, add_finale()
    ajoute toujours une NOUVELLE entrée (suffixe numérique en cas de
    collision d'id). Sauvegarde datée + écriture atomique déjà assurées
    par add_finale() (issue #505, point 13)."""
    with _np_lock:
        fen, camp_alain = _np.get("fen"), _np.get("camp_alain", "blancs")
    if not fen:
        send_event("finale_np_erreur", {"message_key": "finales.np.erreur.aucune_position"})
        return
    probleme = finale_verdict_estime.position_illegale_ou_terminee(fen)
    if probleme:
        send_event("finale_np_erreur", {"message_key": f"finales.np.erreur.position_{probleme}"})
        return

    nom = (action.get("nom") or "").strip()
    if not nom:
        send_event("finale_np_erreur", {"message_key": "finales.np.erreur.nom_requis"})
        return
    description = (action.get("description") or "").strip()
    categorie = "mat" if action.get("liste") == "mats" else "finale"

    if not action.get("force"):
        doublon = finale_pgn_import.trouver_doublon(fen, categorie, get_finales())
        if doublon is not None:
            send_event("finale_np_doublon", {"nom": doublon.get("nom", "")})
            return

    entree = add_finale(fen, camp_alain, nom, description, categorie=categorie)
    if entree is None:
        send_event("finale_np_erreur", {"message_key": "finales.np.erreur.enregistrement_echec"})
        return
    logger.info("[FINALES] Nouvelle position enregistrée dans la bibliothèque : id=%s", entree["id"])
    send_event("finale_np_enregistre", {"id": entree["id"], "categorie": categorie, "nom": entree["nom"]})

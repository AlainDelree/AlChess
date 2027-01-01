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

from nicsoft import config
from nicsoft.core.ihm_port import get_app_state, send_event, set_app_state
from nicsoft.core.game_manager_modes.finales import launch_finale_posee, finale_bilan_compte
from nicsoft.modes.finales import finale_pgn_import, finale_stockfish_hasard, finale_tablebase, finale_verdict_estime
from nicsoft.modes.finales.finales import add_finale, get_finales

logger = logging.getLogger("FinaleNouvellePosition")


def _etat_initial() -> dict:
    return {
        "source":       None,   # None / "placee" / "importee"
        "fen":          None,
        "camp_alain":   "blancs",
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


# ── Issue #508, étape 5b (2/2) : « Tirer au hasard » ────────────────────
#
# Troisième source de l'écran « Nouvelle position » (point 1), en plus de
# « Placer les pièces »/« Importer un PGN » — ne touche JAMAIS à `_np`
# ci-dessus (point 6 : un tirage n'efface pas la position posée/importée
# que l'écran avait en mémoire) : état de PROCESS À PART, mémorisé tant que
# le programme tourne, y compris après un rechargement de page (même
# principe que `_np`). Chaque méthode (tables/stockfish) garde son propre
# matériel/réglages (point 2) ; `_tirage["jeton"]` + la vérification de
# `_app_state` (voir `_tirage_valide` ci-dessous) garantissent qu'un
# résultat arrivé après qu'Alain a quitté l'écran, placé des pièces ou
# importé un PGN est ignoré (point 7).
_MATERIEL_DEFAUT_TABLES = {"tour": {"blancs": 1, "noirs": 0}}  # une tour pour les Blancs
# Issue #514, point 2 : une tour seule (camp le plus faible réduit au roi
# seul) échoue toujours avec Stockfish — l'estimation donne 1000/1000 pour
# Alain et le tirage écarte volontairement les positions écrasantes (seuil
# config.FINALE_STOCKFISH_SEUIL_ECRASANT). Matériel de départ dédié,
# tour+pion contre tour (mesuré : réussite systématique) — les tables
# gardent la tour seule ci-dessus, inchangée.
_MATERIEL_DEFAUT_STOCKFISH = {"tour": {"blancs": 1, "noirs": 1}, "pion": {"blancs": 1, "noirs": 0}}
_CAMP_PREF = ("blancs", "noirs", "hasard")
_TRAIT_PREF = ("camp", "blancs", "noirs", "hasard")
_RESULTAT_VOULU = {"tables": ("gagnant", "nulle", "hasard"), "stockfish": ("avantage", "equilibre", "hasard")}
_TIRAGE_ERREUR_CODES = (
    "materiel_invalide", "materiel_insuffisant", "impossible",
    "hors_connexion_trop_de_pieces", "service_indisponible",
    "temps_depasse", "annule", "stockfish_indisponible",
    "trop_desequilibre",  # issue #514, point 2 — Stockfish seulement
)


def _tirage_reglages_defaut(methode: str) -> dict:
    defaut = _MATERIEL_DEFAUT_STOCKFISH if methode == "stockfish" else _MATERIEL_DEFAUT_TABLES
    return {
        "materiel": {k: dict(v) for k, v in defaut.items()},
        "camp_alain_pref": "blancs",
        "trait_pref": "camp",
        "resultat_voulu": "hasard",
        "un_seul_coup": False,
        "mat_pas_avant_coups": config.FINALE_TABLEBASE_MAT_PAS_AVANT_DEFAUT if methode == "tables" else 0,
    }


def _tirage_etat_initial() -> dict:
    return {
        "methode": "tables",
        "tables": _tirage_reglages_defaut("tables"),
        "stockfish": _tirage_reglages_defaut("stockfish"),
        "en_cours": False,
        "jeton": 0,
        # Issue #512, point 6 : dernier échec de tirage ({"code",
        # "reglages_actifs"} ou None) — message FIXE dans le formulaire
        # (jamais un toast, qui pouvait disparaître avant qu'Alain ne
        # revienne sur l'onglet après un tirage long), effacé seulement par
        # un changement de réglage ou un nouveau tirage lancé (jamais par un
        # simple rendu).
        "erreur": None,
    }


_tirage: dict = _tirage_etat_initial()


def _valider_reglages_tirage(methode: str, data: dict) -> tuple[dict | None, str | None]:
    """Revérifie tout ce qui vient du navigateur (issue #508, point 11) —
    jamais d'exception même sur des données mal formées (ex. un nombre à
    la place du détail de matériel par camp, déjà couvert par
    `valider_materiel`). Retourne (réglages normalisés, None) si valide,
    (None, clé i18n du message d'erreur) sinon."""
    if not isinstance(data, dict):
        return None, "finales.np.tirage.erreur.reglages_invalides"
    materiel = data.get("materiel")
    mod = finale_tablebase if methode == "tables" else finale_stockfish_hasard
    ok, _msg = mod.valider_materiel(materiel if isinstance(materiel, dict) else None)
    if not ok:
        return None, "finales.np.tirage.erreur.materiel_invalide"
    camp_alain_pref = data.get("camp_alain_pref")
    trait_pref = data.get("trait_pref")
    resultat_voulu = data.get("resultat_voulu")
    if camp_alain_pref not in _CAMP_PREF or trait_pref not in _TRAIT_PREF:
        return None, "finales.np.tirage.erreur.reglages_invalides"
    if resultat_voulu not in _RESULTAT_VOULU[methode]:
        return None, "finales.np.tirage.erreur.reglages_invalides"
    reglages = {
        "materiel": materiel, "camp_alain_pref": camp_alain_pref,
        "trait_pref": trait_pref, "resultat_voulu": resultat_voulu,
    }
    if methode == "tables":
        reglages["un_seul_coup"] = bool(data.get("un_seul_coup"))
        try:
            mat_pas_avant = int(data.get("mat_pas_avant_coups") or 0)
        except (TypeError, ValueError):
            return None, "finales.np.tirage.erreur.reglages_invalides"
        reglages["mat_pas_avant_coups"] = max(0, mat_pas_avant)
    return reglages, None


def _tirage_annuler_locked() -> None:
    """Invalide tout tirage en vol (appelant déjà sous `_np_lock`) — point 7 :
    placer une pièce ou importer un PGN pendant un tirage le rend périmé,
    jamais appliqué/affiché ensuite. Issue #512, point 6 : efface aussi le
    message d'échec fixe du tirage précédent, devenu sans objet.

    Issue #513, point 1 : remet aussi `en_cours` à faux — le fil annulé
    (jeton différent à son retour, voir finale_np_tirage_lancer) ne le fait
    plus lui-même (il se contente de constater qu'il est périmé et de ne
    rien faire d'autre), sans quoi un second tirage restait bloqué
    (« Tirage en cours… » affiché pour toujours) jusqu'au redémarrage
    d'AlChess."""
    _tirage["jeton"] += 1
    _tirage["erreur"] = None
    _tirage["en_cours"] = False


def tirage_etat() -> dict:
    with _np_lock:
        return {
            "methode": _tirage["methode"],
            "tables": dict(_tirage["tables"]),
            "stockfish": dict(_tirage["stockfish"]),
            "en_cours": _tirage["en_cours"],
            "erreur": _tirage["erreur"],
        }


def finale_np_tirage_maj(action: dict) -> None:
    """Change la méthode active et/ou les réglages de tirage de CETTE
    méthode (point 1/2/4) — chaque méthode garde les siens. Mémorisé tant
    que le programme tourne (même état de PROCESS que `_np`, point 6) ;
    sans aucun effet sur la position posée/importée en mémoire. Issue #512,
    point 6 : tout changement de réglage efface le message d'échec fixe du
    dernier tirage (devenu sans objet, règle explicite de l'issue)."""
    methode = action.get("methode")
    if methode not in ("tables", "stockfish"):
        send_event("finale_np_erreur", {"message_key": "finales.np.tirage.erreur.reglages_invalides"})
        return
    reglages, erreur = _valider_reglages_tirage(methode, action)
    if erreur:
        send_event("finale_np_erreur", {"message_key": erreur})
        return
    with _np_lock:
        _tirage["methode"] = methode
        _tirage[methode] = reglages
        _tirage["erreur"] = None
    set_app_state("finale_np", etat_ecran())


def finale_np_tirage_annuler(action: dict | None = None) -> None:
    """« Annuler » (bouton du panneau de tirage), ou l'ouverture d'un autre
    panneau de cet écran (éditeur, import) pendant une recherche en cours
    (issue #514, point 1) — réutilise tel quel le mécanisme d'annulation de
    #513 (`_tirage_annuler_locked`, déjà écrit pour les DEUX méthodes
    tables/Stockfish, voir finale_np_poser_fen/finale_np_import_texte) :
    jeton bumpé, `en_cours`/`erreur` remis à zéro, réglages jamais touchés.
    Un calcul déjà en vol constate alors, à son retour, un jeton périmé et
    n'affiche ni n'applique jamais son résultat (ni message d'échec, ni
    partie lancée) — « Tirer au hasard » redevient utilisable tout de suite
    (`en_cours` remis à faux ici même si le fil en vol ne revient jamais)."""
    with _np_lock:
        _tirage_annuler_locked()
    set_app_state("finale_np", etat_ecran())


def finale_np_tirage_remettre_zero(action: dict | None = None) -> None:
    """« Remettre à zéro » (issue #512, point 7) : les réglages des DEUX
    méthodes (tables ET Stockfish) reviennent à leur valeur de départ —
    jamais la méthode active elle-même (non demandé), ni un tirage en
    cours (ignoré en silence si déjà en cours, même garde que
    finale_np_tirage_lancer). Mémoire PROCESS uniquement (voir docstring de
    module) : rien n'est jamais écrit dans config.json par cet écran."""
    with _np_lock:
        if _tirage["en_cours"]:
            return
        _tirage["tables"] = _tirage_reglages_defaut("tables")
        _tirage["stockfish"] = _tirage_reglages_defaut("stockfish")
        _tirage["erreur"] = None
    set_app_state("finale_np", etat_ecran())


def _build_tirage_engine():
    """Un seul moteur pleine force pour tout un tirage Stockfish (points
    10/16) — fermé par l'appelant dans tous les cas (`finally`), jamais un
    second moteur. `ALCHESS_FINALES_FAKE_ENGINE=1` : même garde de test que
    core/game_manager_modes/finales.py::_build_jouer_fn (jamais positionnée
    hors tests)."""
    import os
    if os.environ.get("ALCHESS_FINALES_FAKE_ENGINE") == "1":
        class _FakeTirageEngine:
            def quit(self):
                pass

            def evaluate(self, board, depth=8, movetime=None):
                # Point de vue du camp au trait, délibérément équilibré —
                # suffisant pour que les tests exercent "hasard"/"equilibre"
                # sans dépendre d'un vrai moteur.
                return {"wdl": (350, 300, 350)}

            def get_move_full_strength(self, board, think_time=1.0):
                moves = list(board.legal_moves)
                return moves[0] if moves else None
        return _FakeTirageEngine()

    from nicsoft.engine.engine_manager import EngineManager, find_stockfish
    from nicsoft.core.config_manager import validated_engine_path, load_config

    engine_path = validated_engine_path(load_config()) or find_stockfish() or "stockfish"
    return EngineManager(engine_path, analyse_active=True)


def finale_np_tirage_lancer(action: dict | None = None) -> None:
    """« Tirer au hasard » (points 1/5/7) : lance un tirage en ARRIÈRE-PLAN
    avec les réglages actuellement mémorisés pour la méthode active — un
    seul tirage à la fois (ignoré en silence si déjà en cours, point 7).
    Succès : la partie démarre directement (point 5, voir
    finales.py::launch_finale_tirage) — aucun second calcul de verdict, le
    résultat du tirage est réutilisé tel quel. Échec : message clair,
    écran « Nouvelle position » laissé inchangé."""
    with _np_lock:
        if _tirage["en_cours"]:
            return
        methode = _tirage["methode"]
        reglages = dict(_tirage[methode])
        _tirage["jeton"] += 1
        jeton = _tirage["jeton"]
        _tirage["en_cours"] = True
        _tirage["erreur"] = None
    set_app_state("finale_np", etat_ecran())

    def _calculer():
        def should_continue():
            with _np_lock:
                return _tirage["jeton"] == jeton

        resultat = None
        engine = None
        try:
            if methode == "tables":
                resultat = finale_tablebase.generer_position(
                    reglages["materiel"], reglages["camp_alain_pref"], reglages["resultat_voulu"],
                    reglages["mat_pas_avant_coups"], reglages["un_seul_coup"],
                    trait_pref=reglages["trait_pref"], should_continue=should_continue,
                )
            else:
                # Issue #513, point 3 : un Stockfish introuvable/invalide
                # donnait le message générique "impossible" (qui pousse à
                # tort à changer des réglages corrects) — distingué ici du
                # message dédié "stockfish_indisponible", qui existe déjà.
                try:
                    engine = _build_tirage_engine()
                except Exception:
                    logger.warning("[FINALES-NP] Stockfish indisponible pour le tirage", exc_info=True)
                    resultat = {"erreur": "stockfish_indisponible"}
                else:
                    def evaluer_fn(board):
                        if not hasattr(engine, "evaluate"):
                            return None
                        info = engine.evaluate(board, movetime=config.FINALE_STOCKFISH_GENERATION_TEMPS_S)
                        return info.get("wdl") if info else None

                    def jouer_fn(board):
                        if not hasattr(engine, "get_move_full_strength"):
                            return None
                        return engine.get_move_full_strength(board)

                    resultat = finale_stockfish_hasard.generer_position(
                        reglages["materiel"], reglages["camp_alain_pref"], reglages["resultat_voulu"],
                        reglages["trait_pref"], evaluer_fn, jouer_fn, should_continue=should_continue,
                    )
        except Exception:
            logger.warning("[FINALES-NP] Tirage « %s » interrompu par une exception", methode, exc_info=True)
            resultat = {"erreur": "impossible"}
        finally:
            if engine is not None:
                try:
                    engine.quit()
                except Exception:
                    pass

        with _np_lock:
            if _tirage["jeton"] != jeton:
                return  # périmé (point 7 : nouveau tirage/position posée/importée entre-temps)
            _tirage["en_cours"] = False
        if get_app_state() != "finale_np":
            return  # périmé (point 7 : Alain a quitté l'écran pendant le calcul)

        if resultat is None or "erreur" in resultat:
            code = (resultat or {}).get("erreur") or "impossible"
            if code not in _TIRAGE_ERREUR_CODES:
                code = "impossible"
            # Issue #512, point 6 : message FIXE dans le formulaire (jamais un
            # toast, qui pouvait disparaître avant qu'Alain ne revienne sur
            # l'onglet après un tirage long) — reste affiché jusqu'à un
            # changement de réglage ou un nouveau tirage lancé.
            reglages_actifs = finale_tablebase.reglages_tables_actifs(reglages) if methode == "tables" else []
            with _np_lock:
                _tirage["erreur"] = {"code": code, "reglages_actifs": reglages_actifs}
            set_app_state("finale_np", etat_ecran())
            return

        from nicsoft.core.game_manager_modes.finales import launch_finale_tirage
        lancee = launch_finale_tirage(resultat, methode, reglages)
        if not lancee:
            # Issue #513, point 2 : le tirage a réussi mais le lancement de
            # la partie a été refusé (mode virtuel non actif) — le message
            # d'erreur est déjà parti (launch_finale_tirage), mais l'écran
            # « Nouvelle position » restait figé sur « Tirage en cours… »
            # (en_cours déjà remis à faux ci-dessus, mais jamais réémis au
            # navigateur faute d'un nouvel état). Redessiné ici.
            set_app_state("finale_np", etat_ecran())

    threading.Thread(target=_calculer, daemon=True, name="finale_np_tirage_worker").start()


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
        tirage_snapshot = {
            "methode": _tirage["methode"],
            "tables": dict(_tirage["tables"]),
            "stockfish": dict(_tirage["stockfish"]),
            "en_cours": _tirage["en_cours"],
            "erreur": _tirage["erreur"],
        }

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
        "tirage":          tirage_snapshot,
        # Issue #560 : nombre d'entrées du bilan de séance des positions
        # tirées, pour le bouton « Copier le bilan (N) » de ce panneau —
        # jamais recalculé ici, voir finales.py::_bilan.
        "bilan_n":         finale_bilan_compte(),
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
    réel d'une partie, voir finale_np_jouer ci-dessous). Issue #508, point
    7 : (ré)entrer sur cet écran invalide tout tirage resté en vol d'une
    visite précédente (ex. retour sur cet écran après « Retour » puis de
    nouveau « Nouvelle position »)."""
    with _np_lock:
        _tirage_annuler_locked()
    _apres_changement_position()


def finale_np_poser_fen(action: dict) -> None:
    """« Placer les pièces » : FEN validée transmise par l'éditeur de
    position partagé (callback peOpen -> pe_apply, déjà revalidée côté
    serveur par la route "validate_position" AVANT l'appel du callback
    client — revalidée une seconde fois ici, jamais de confiance aveugle
    dans ce qui vient du navigateur). Remet à zéro tout import en cours.
    Point 6 : le trait est remis à suivre `camp_alain` (comme à l'arrivée
    sur une position neuve) — reste synchronisé tant qu'Alain reste sur
    cet écran (issue #512, point 4 : « Je joue » gagne toujours, voir
    finale_np_set_camp_alain)."""
    fen = (action.get("fen") or "").strip()
    try:
        chess.Board(fen)
    except ValueError:
        send_event("finale_np_erreur", {"message_key": "finales.np.erreur.fen_invalide"})
        return
    with _np_lock:
        _tirage_annuler_locked()  # issue #508, point 7
        _np["source"]       = "placee"
        _np["fen"]          = fen
        _set_fen_trait_locked(_np.get("camp_alain", "blancs") == "blancs")
        _np["pgn_texte"]    = None
        _np["parties"]      = []
        _np["partie_index"] = None
        _np["ply"]          = 0
        _np["tronque"]      = False
    _apres_changement_position()


def finale_np_set_camp_alain(action: dict) -> None:
    """« Je joue » : Blancs/Noirs. Pour une position placée à la main, le
    trait suit TOUJOURS (issue #512, point 4 : même si Alain avait choisi
    le trait lui-même sur cet écran — « Je joue » gagne toujours) ; pour
    une position importée, le trait ne change jamais ici (vient de la
    partie, voir finale_np_set_trait)."""
    camp = action.get("camp")
    if camp not in ("blancs", "noirs"):
        return
    with _np_lock:
        if not _np.get("fen"):
            return
        _np["camp_alain"] = camp
        if _np.get("source") == "placee":
            _set_fen_trait_locked(camp == "blancs")
    _apres_changement_position()


def finale_np_set_trait(action: dict) -> None:
    """« Trait » — modifiable seulement pour une position PLACÉE (point 6) ;
    sans effet pour une position importée (ignoré en silence, le client ne
    propose d'ailleurs pas ce contrôle dans ce cas, voir etat_ecran()
    ["trait_modifiable"]). Ne change jamais « Je joue » (issue #512, point
    4 — seul « Je joue » entraîne « Trait », jamais l'inverse). Peut rendre
    la position illégale (ex. l'autre roi se retrouve en échec) — détecté
    seulement au moment de jouer/enregistrer (point 9), jamais bloqué ici :
    Alain doit pouvoir continuer à ajuster la position."""
    trait = action.get("trait")
    if trait not in ("blancs", "noirs"):
        return
    with _np_lock:
        if _np.get("source") != "placee" or not _np.get("fen"):
            return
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
        _tirage_annuler_locked()  # issue #508, point 7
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

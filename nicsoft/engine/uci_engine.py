"""
nicsoft/engine/uci_engine.py — NicLink
Gestionnaire générique d'un moteur UCI (Stockfish et compatibles), via
python-chess. MaiaEngine et RodentEngine (nicsoft/engine/maia_engine.py,
nicsoft/engine/rodent_engine.py) en héritent pour leurs spécificités.
"""

import os
import chess
import chess.engine
import threading
import logging

from nicsoft.config import SYZYGY_PATH
from nicsoft.engine.engine_analysis import EngineAnalysisMixin
from nicsoft.platform_utils import available_memory_bytes

logger = logging.getLogger("EngineManager")

# Plage Elo supportée par Stockfish via UCI_Elo
ELO_MIN = 1320
ELO_MAX = 3190
ELO_DEFAUT = 1500

# ── Issue #423 : Threads/Hash de l'instance moteur d'analyse après partie
# (post-partie uniquement — jamais le moteur de jeu, voir
# analysis_engine_options() et EngineManager._apply_engine_options
# ci-dessous). 8 Gio, seuil à partir duquel la table de hachage passe de
# 256 à 512 Mo.
ANALYSIS_HASH_MB_DEFAUT = 256
ANALYSIS_HASH_MB_LARGE  = 512
ANALYSIS_HASH_SEUIL_MEM_OCTETS = 8 * 1024 ** 3


def analysis_engine_options() -> dict:
    """Réglages Threads/Hash à appliquer UNIQUEMENT à l'instance moteur de
    l'analyse après partie (écran de revue, issue #423) — jamais au moteur
    de jeu, dont la force ne doit pas changer. Threads = nombre de cœurs
    logiques moins un (minimum 1, pour laisser un cœur au reste de
    l'application) ; Hash = 256 Mo, porté à 512 si au moins 8 Go de mémoire
    sont disponibles sur la machine. Appliqués seulement si le moteur
    supporte ces options (voir EngineManager._apply_engine_options) — un
    moteur qui ne les a pas (Maia, Rodent) ne reçoit rien."""
    cpu_count = os.cpu_count() or 2
    threads = max(1, cpu_count - 1)
    mem_dispo = available_memory_bytes()
    hash_mb = (
        ANALYSIS_HASH_MB_LARGE
        if mem_dispo is not None and mem_dispo >= ANALYSIS_HASH_SEUIL_MEM_OCTETS
        else ANALYSIS_HASH_MB_DEFAUT
    )
    return {"Threads": threads, "Hash": hash_mb}


def finale_engine_options() -> dict:
    """Réglages de l'instance moteur du futur mode Finales (issue #458,
    socle A) : Threads/Hash (voir analysis_engine_options ci-dessus) +
    option UCI SyzygyPath si config.SYZYGY_PATH existe et contient au
    moins un fichier. Jamais pour le moteur pédagogique/Maia/Rodent
    (comportement inchangé) — seul un futur appelant du mode Finales
    passera ce dict en `engine_options`, appliqué comme toujours
    uniquement à `_engine_eval` et seulement si le moteur déclare
    l'option (_apply_engine_options).

    Dossier absent, illisible ou vide (ex. Windows sans tables copiées) :
    aucune option SyzygyPath ajoutée, avec un avertissement journalisé —
    jamais une exception. L'appelant (nicsoft.modes.finales) se replie
    alors sur le service en ligne puis sur Stockfish seul, voir
    docs/contexte/finales.md."""
    options = analysis_engine_options()
    try:
        a_des_fichiers = SYZYGY_PATH.is_dir() and any(SYZYGY_PATH.iterdir())
    except OSError:
        a_des_fichiers = False
        logger.warning("Tables Syzygy illisibles (%s) : moteur Finales sans tables.", SYZYGY_PATH, exc_info=True)
    if a_des_fichiers:
        options["SyzygyPath"] = str(SYZYGY_PATH)
    else:
        logger.warning("Tables Syzygy absentes/vides (%s) : moteur Finales sans tables.", SYZYGY_PATH)
    return options


class EngineManager(EngineAnalysisMixin):
    """
    Gestionnaire universel de moteur UCI.

    Utilise python-chess pour communiquer avec n'importe quel moteur UCI.
    Deux instances internes :
      - _engine_play  : pour calculer les coups (Elo limité)
      - _engine_eval  : pour évaluer les positions (pleine force, rapide)
    """

    def __init__(self, engine_path: str, engine_elo: int = ELO_DEFAUT,
                 analyse_active: bool = True,
                 engine_options: dict | None = None) -> None:
        self._engine_path   = engine_path
        self._engine_elo    = max(ELO_MIN, min(ELO_MAX, engine_elo))
        self._analyse_active = analyse_active
        # Issue #423 : réglages Threads/Hash éventuels de l'instance
        # d'analyse — None pour tout appelant existant (mode Pédagogique,
        # Labo...) : comportement et force du moteur de jeu inchangés,
        # seul `_engine_eval` (jamais `_engine_play`) reçoit ces options, et
        # seulement celles que le moteur supporte réellement (voir
        # _apply_engine_options ci-dessous).
        self._engine_options = engine_options or {}
        self._lock_play     = threading.Lock()
        self._lock_eval     = threading.Lock()

        self._engine_play: chess.engine.SimpleEngine | None = None
        self._engine_eval: chess.engine.SimpleEngine | None = None

        self._supports_wdl     = False
        self._supports_elo_limit = False
        self._engine_name      = "Moteur UCI"

        self._init_engines()

    # ── Initialisation ────────────────────────────────────────────────────────

    def _init_engines(self) -> None:
        """Lance les deux instances du moteur et détecte les capacités."""
        try:
            self._engine_play = chess.engine.SimpleEngine.popen_uci(self._engine_path)
            self._engine_eval = chess.engine.SimpleEngine.popen_uci(self._engine_path)
            self._engine_name = self._engine_play.id.get("name", "Moteur UCI")

            # Détecter les options supportées
            options = self._engine_play.options
            self._supports_elo_limit = (
                "UCI_LimitStrength" in options and "UCI_Elo" in options
            )
            self._supports_wdl = "UCI_ShowWDL" in options

            # Configurer le moteur de jeu (Elo limité)
            self._apply_elo(self._engine_play)

            # Configurer le moteur d'évaluation (pleine force, rapide)
            if self._supports_wdl:
                self._engine_eval.configure({"UCI_ShowWDL": True})

            # Issue #423 : Threads/Hash — jamais sur _engine_play (force de
            # jeu inchangée), et seulement les options que ce moteur
            # supporte réellement (Stockfish ; jamais Maia/Rodent, qui ne
            # les déclarent pas).
            if self._engine_options:
                self._apply_engine_options(self._engine_eval, self._engine_options)

            logger.info(f"Moteur : {self._engine_name}")
            logger.info(f"Elo limité : {self._supports_elo_limit} | WDL : {self._supports_wdl}")

        except Exception as e:
            logger.error(f"Impossible de lancer le moteur : {e}")
            raise

    def _apply_engine_options(self, engine: chess.engine.SimpleEngine, options: dict) -> None:
        """Envoie uniquement les options réellement déclarées par ce
        moteur (issue #423) — un moteur qui n'a pas "Threads"/"Hash"
        (Maia, Rodent) n'en reçoit aucune, jamais une tentative silencieuse
        qui échouerait au niveau du protocole UCI."""
        supportees = {name: value for name, value in options.items() if name in engine.options}
        if not supportees:
            return
        try:
            engine.configure(supportees)
        except Exception as e:
            logger.warning(f"{self._engine_name} : configuration {list(supportees)} ignorée ({e})")

    def _apply_elo(self, engine: chess.engine.SimpleEngine) -> None:
        """Applique la limitation de force Elo sur une instance du moteur."""
        if self._supports_elo_limit:
            engine.configure({
                "UCI_LimitStrength": True,
                "UCI_Elo": self._engine_elo,
            })
            if self._supports_wdl:
                engine.configure({"UCI_ShowWDL": True})
        else:
            # Fallback : moteur sans UCI_Elo → pas de limitation de force
            logger.warning(f"{self._engine_name} ne supporte pas UCI_Elo.")

    # ── API publique ──────────────────────────────────────────────────────────

    @property
    def engine_name(self) -> str:
        return self._engine_name

    @property
    def engine_elo(self) -> int:
        return self._engine_elo

    @property
    def analyse_active(self) -> bool:
        return self._analyse_active

    @analyse_active.setter
    def analyse_active(self, value: bool) -> None:
        self._analyse_active = value

    def set_elo(self, elo: int) -> None:
        """Change le niveau Elo du moteur de jeu à chaud."""
        self._engine_elo = max(ELO_MIN, min(ELO_MAX, elo))
        with self._lock_play:
            if self._engine_play:
                self._apply_elo(self._engine_play)

    def get_move(self, board: chess.Board, think_time: float = 1.0) -> chess.Move | None:
        """
        Demande le meilleur coup au moteur de jeu (Elo limité).

        Paramètres :
          board      : position actuelle
          think_time : temps de réflexion en secondes

        Retourne le coup ou None en cas d'erreur.
        """
        with self._lock_play:
            if not self._engine_play:
                return None
            try:
                result = self._engine_play.play(
                    board,
                    chess.engine.Limit(time=think_time),
                )
                return result.move
            except Exception as e:
                logger.error(f"Erreur get_move : {e}")
                return None

    def quit(self) -> None:
        """Arrête proprement les deux instances du moteur.

        Issue #489 : acquiert `_lock_play`/`_lock_eval` avant de fermer
        chaque instance — un appel `play()`/`analyse()` encore en vol sur
        un autre fil (ex. `_IndiceCoordinator` du mode Finales, ou
        désormais le jugement du coup manqué, tous deux dans un fil démon
        jamais joint) tenait déjà ce verrou pendant toute sa durée, mais
        `quit()` fermait directement la même instance SANS le prendre :
        `chess.engine.SimpleEngine` n'est pas documenté thread-safe pour un
        tel croisement, repéré (jamais corrigé) par le rapport de clôture
        de l'issue #487. Un appel encore en vol fait maintenant simplement
        attendre `quit()` jusqu'à sa fin (toujours bornée dans le temps —
        `chess.engine.Limit`, jamais une attente indéfinie), plutôt que de
        fermer le process UCI sous lui."""
        with self._lock_play:
            if self._engine_play:
                try:
                    self._engine_play.quit()
                except Exception:
                    # nettoyage best-effort en fin de vie : le moteur peut déjà
                    # être arrêté/mort (EngineTerminatedError), ne pas répondre
                    # à temps (TimeoutError) ou échouer pour une raison OS
                    # diverse — sans conséquence fonctionnelle ici, mais tracé
                    # pour le debug.
                    logger.debug("Échec quit() sur moteur UCI (jeu)", exc_info=True)
                self._engine_play = None
        with self._lock_eval:
            if self._engine_eval:
                try:
                    self._engine_eval.quit()
                except Exception:
                    logger.debug("Échec quit() sur moteur UCI (évaluation)", exc_info=True)
                self._engine_eval = None

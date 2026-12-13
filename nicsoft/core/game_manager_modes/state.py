"""
nicsoft/core/game_manager_modes/state.py — NicLink
État partagé entre plusieurs lanceurs de mode (échiquier courant, mode
virtuel) et utilitaires communs (attente de position, toasts d'erreur,
lecture config moteur). Vit à un seul endroit : les autres modules de
game_manager_modes lisent/écrivent cet état exclusivement via les
fonctions ci-dessous — jamais par "from state import _nl_inst_ref" ou
"from state import _virtual_mode", qui figerait une copie périmée à
l'import.

L'état propre à un seul mode (session d'exercice, drapeau d'annulation de
copie labo, session Opening Explorer...) reste local au module de ce mode.
"""

import json
import logging
import time

import chess

from nicsoft.config import DATA_DIR
from nicsoft.core.config_manager import validated_engine_path
from nicsoft.core.ihm_port import send_event, set_app_state

logger = logging.getLogger("niclink.game_manager")

# ── État global ────────────────────────────────────────────────────────────────
_nl_inst_ref  = None   # échiquier courant (pour éteindre LEDs au quit)
_virtual_mode = False  # True si mode sans échiquier physique
# Issue #395, point 1 : vrai tant qu'un fil de lanceur Lichess attend
# l'acquittement de l'écran de fin de partie causée par l'adversaire
# (LichessGame._wait_for_game_over_ack, jamais bornée depuis #331) — lu par
# _join_lichess_launcher_thread (game_manager_modes/lichess.py) comme une
# attente active au même titre que _LICHESS_ACTIVE_STATES, pour ne jamais
# armer à tort le compte à rebours de 15s de #383 pendant cette attente
# légitime (le défaut initial posait le piège : "game_over" seul suffisait
# à armer le compte à rebours, qu'il s'agisse d'une vraie sortie ou de
# cette attente). Posé par LichessGame AVANT même que _app_state ne passe
# à "game_over" (élimine toute fenêtre de course avec le fil qui surveille
# cet état), retiré juste après le retour de l'attente.
_game_over_ack_pending = False


def get_nl_inst_ref():
    return _nl_inst_ref


def set_nl_inst_ref(nl_inst) -> None:
    global _nl_inst_ref
    _nl_inst_ref = nl_inst


def get_virtual_mode() -> bool:
    return _virtual_mode


def set_virtual_mode(val: bool) -> None:
    global _virtual_mode
    _virtual_mode = val


def get_game_over_ack_pending() -> bool:
    return _game_over_ack_pending


def set_game_over_ack_pending(val: bool) -> None:
    global _game_over_ack_pending
    _game_over_ack_pending = val


def _read_engine_elo_and_path() -> tuple:
    """Lit engine_elo/engine_path depuis data/config.json (defaults si absent/invalide)."""
    cfg_path    = DATA_DIR / "config.json"
    engine_elo  = 1500
    engine_path = ""
    if cfg_path.exists():
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            engine_elo  = cfg.get("engine_elo", 1500)
            engine_path = validated_engine_path(cfg)
        except Exception as e:
            logger.debug(f"Lecture config.json échouée, valeurs par défaut conservées : {e}")
    return engine_elo, engine_path


# ── Toasts d'erreur au retour menu ───────────────────────────────────────────────
_TOAST_MESSAGES = {
    "toast.board_not_found":  "Échiquier non détecté au démarrage.",
    "toast.position_timeout": "Position initiale non atteinte (timeout).",
    "toast.engine_error":     "Moteur d'échecs indisponible.",
    "toast.lichess_no_token":       "Aucun jeton Lichess enregistré — configurez-le dans Paramètres.",
    "toast.lichess_invalid_token":  "Jeton Lichess refusé — vérifiez-le dans Paramètres.",
    "toast.lichess_missing_scope":  "Le jeton Lichess n'a pas le droit de jouer (board:play).",
    "toast.lichess_rate_limited":   "Limite de requêtes Lichess atteinte — réessayez dans un instant.",
    "toast.lichess_network_error":  "Connexion à Lichess impossible — vérifiez le réseau.",
    "toast.lichess_error":          "Une erreur est survenue avec Lichess.",
    "toast.lichess_seek_sans_adversaire":    "La recherche s'est arrêtée sans adversaire.",
    "toast.lichess_seek_partie_non_ouverte": (
        "Un adversaire a été trouvé, mais la partie n'a pas pu s'ouvrir normalement."
    ),
    "toast.lichess_jeton_refuse":         "Lichess : jeton refusé ou droit manquant — vérifiez-le dans Paramètres.",
    "toast.lichess_404":                  "Lichess : requête invalide (ressource introuvable).",
    "toast.lichess_refus_requete":        "Lichess a refusé la requête.",
    "toast.lichess_refus_equilibre_couleur": (
        "Lichess a refusé la requête — Lichess demande d'équilibrer les couleurs : "
        "choisissez l'autre couleur, ou « Aléatoire » pour quelques parties, puis réessayez."
    ),
    "toast.lichess_indisponible":         "Lichess est indisponible pour le moment — réessayez plus tard.",
    "toast.lichess_rate_limited_detail":  "Lichess limite les demandes — réessayez dans un instant.",
    "toast.lichess_arret_bloque": (
        "Lichess : l'arrêt de la session a pris trop de temps — retour au menu forcé. "
        "Si le problème persiste, redémarrez l'application."
    ),
    "toast.lichess_seek_prelaunch_network_error": (
        "Impossible de lancer la recherche : aucune connexion à Lichess. Vérifiez votre "
        "réseau, puis réessayez."
    ),
    "toast.lichess_seek_coupure": (
        "Connexion perdue pendant la recherche d'adversaire — relancez-la une fois le "
        "réseau rétabli."
    ),
}


def _menu_toast_data(toast_key: str, vars: dict | None = None, persistent: bool = False) -> dict:
    """Construit le payload set_app_state("menu"/"config_lichess", ...) pour
    un retour forcé par une erreur. `vars` (issue #329) : substitutions
    pour le message traduit côté frontend (ex. {"seconds": 30}) — sans
    effet sur le texte français de repli ci-dessous (_TOAST_MESSAGES),
    jamais affiché quand toast_message_key est reconnu par i18n.js.
    `persistent` : le message reste affiché jusqu'à dismissal manuel ou
    nouvel essai plutôt que de disparaître après quelques secondes (issue
    #329, point 2 — ex. refus HTTP de l'ouverture de la recherche
    d'adversaire, jamais un simple toast éphémère)."""
    return {
        "toast_message_key": toast_key,
        "toast_message":     _TOAST_MESSAGES.get(toast_key, "Une erreur est survenue."),
        "toast_type":        "warning",
        "toast_vars":        vars or {},
        "toast_persistent":  persistent,
    }


# ── Attente position ───────────────────────────────────────────────────────────
def _wait_initial_position_web(nl_inst, timeout: float = 300.0):
    INITIAL_FEN = chess.Board().board_fen()
    first_check = True
    consecutive_errors = 0
    t_start = time.time()
    while True:
        try:
            raw_fen = nl_inst.get_fen()
            consecutive_errors = 0
        except Exception:
            consecutive_errors += 1
            if consecutive_errors >= 5 or (time.time() - t_start) >= timeout:
                raise ConnectionError("Échiquier non détecté.")
            time.sleep(0.2)
            continue
        board_fen = raw_fen.strip().split()[0] if raw_fen else ""
        if not board_fen:
            consecutive_errors += 1
            if consecutive_errors >= 5 or (time.time() - t_start) >= timeout:
                raise ConnectionError("Échiquier non détecté.")
            time.sleep(0.2)
            continue
        if board_fen == INITIAL_FEN:
            nl_inst.turn_off_all_leds()
            set_app_state("connecting")
            time.sleep(0.3)
            return
        if first_check:
            first_check = False
            try: nl_inst.signal_lights(1)
            except Exception as e:
                # signal LED cosmétique — best-effort : aucune exception précise n'est
                # documentée pour cet appel (file d'attente non bornée + construction
                # numpy), deviner une liste serait arbitraire. On trace en debug pour
                # garder une visibilité en cas d'échec imprévu ; appelé une seule fois
                # par cycle d'attente (first_check), donc pas de risque de spam.
                logger.debug("signal_lights cosmétique a échoué : %s", e)
        set_app_state("position_initiale", {"fen": board_fen})
        time.sleep(0.5)


def _wait_position_web(nl_inst, target_fen: str, timeout: float = 300.0):
    """Attend que le plateau physique corresponde au FEN cible."""
    target = target_fen.strip().split()[0] if " " in target_fen else target_fen
    t_start = time.time()
    first_check = True
    while True:
        try:
            raw = nl_inst.get_fen()
            board_fen = raw.strip().split()[0] if raw else ""
        except Exception:
            # lecture FEN momentanément indisponible — boucle rapide (0.2s), on retente sans tracer à chaque itération
            time.sleep(0.2)
            continue
        if board_fen == target:
            nl_inst.turn_off_all_leds()
            return
        if first_check:
            first_check = False
        send_event("position_error", {
            "expected_fen": target,
            "physical_fen": board_fen,
        })
        if (time.time() - t_start) >= timeout:
            raise ConnectionError("Timeout — position non atteinte.")
        time.sleep(0.5)

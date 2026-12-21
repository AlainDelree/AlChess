"""
nicsoft/modes/finales/syzygy_tables.py — AlChess (issue #458, socle A)
Portage quasi à l'identique de syzygy_tables.py (ChessCoach, issue #161) —
sondage DIRECT des tables de finales Syzygy via python-chess
(chess.syzygy), distinct de l'option UCI SyzygyPath du moteur (configurée
côté engine_manager, voir docs/contexte/finales.md) : un sondage direct des
fichiers .rtbw/.rtbz, jamais une recherche moteur. Lit nicsoft.config.
SYZYGY_PATH (déposé manuellement par Alain, jamais dans le dépôt).

Convention de signe DTZ de python-chess (chess.syzygy.Tablebase.probe_dtz) :
point de vue du camp AU TRAIT dans le board sondé — positif si ce camp
gagne, négatif s'il perd, 0 si nulle. La magnitude est une distance en
DEMI-COUPS jusqu'à un coup qui remet le compteur des 50 coups à zéro
(capture ou poussée de pion) sous jeu optimal des deux côtés.

Périmètre : positions de MAX_PIECES pièces ou moins (rois compris) ET
tables effectivement présentes/lisibles pour la combinaison de matériel
exacte. Repli SILENCIEUX sans exception sur toute erreur (dossier Syzygy
absent/vide, combinaison non couverte, fichier corrompu, etc.) — jamais
d'heuristique inventée en remplacement : l'appelant doit alors se comporter
comme si aucune information Syzygy n'était disponible.
"""

import logging
import threading

import chess
import chess.syzygy

from nicsoft.config import SYZYGY_PATH

logger = logging.getLogger("FinalesSyzygyTables")

# Au-delà de 5 pièces (rois compris), aucune table Syzygy standard 3-4-5
# n'est disponible.
MAX_PIECES = 5

_tablebase = None  # singleton paresseux ; sentinelle _INDISPONIBLE si l'ouverture a échoué
_INDISPONIBLE = object()
_lock = threading.Lock()


def _get_tablebase():
    """Ouvre les tables Syzygy une seule fois par process (l'ouverture scanne
    le dossier — non négligeable pour ~1 Go de fichiers — mais les probes
    suivants sont rapides). Verrouillé pour éviter une double ouverture si
    deux requêtes arrivent avant la première initialisation. Retourne None
    si indisponible (dossier absent/vide ou toute autre erreur à
    l'ouverture) — jamais d'exception propagée."""
    global _tablebase
    if _tablebase is None:
        with _lock:
            if _tablebase is None:
                try:
                    _tablebase = chess.syzygy.open_tablebase(str(SYZYGY_PATH))
                except Exception:
                    logger.info(
                        "syzygy_tables : tables indisponibles (%s)", SYZYGY_PATH, exc_info=True
                    )
                    _tablebase = _INDISPONIBLE
    return None if _tablebase is _INDISPONIBLE else _tablebase


def dans_le_perimetre(board: chess.Board) -> bool:
    """True si la position a MAX_PIECES pièces ou moins (rois compris) —
    condition nécessaire mais pas suffisante (il faut aussi que la table de
    la combinaison exacte de matériel soit présente, vérifié au moment de
    la sonde, pas ici)."""
    return chess.popcount(board.occupied) <= MAX_PIECES


def probe_dtz(board: chess.Board) -> int | None:
    """Distance DTZ signée (point de vue du camp AU TRAIT dans `board`, voir
    convention en tête de fichier) — None si indisponible pour cette
    position précise (hors périmètre, tables absentes, combinaison de
    matériel non couverte...), jamais d'exception."""
    if not dans_le_perimetre(board):
        return None
    tablebase = _get_tablebase()
    if tablebase is None:
        return None
    try:
        return tablebase.probe_dtz(board)
    except Exception:
        logger.debug(
            "syzygy_tables.probe_dtz : sonde indisponible pour cette position", exc_info=True
        )
        return None


def distances_dtz_coups_gagnants(board: chess.Board) -> dict[str, int] | None:
    """Sonde DTZ pour CHAQUE coup légal de `board` (camp au trait) qui
    conserve la victoire de ce camp. Retourne {uci_du_coup: distance_en_demi_coups},
    limité aux coups qui restent gagnants (jamais un coup nul ou perdant).

    Retourne None (repli total, jamais une liste partielle) si :
      - la position de départ est hors périmètre ou sans table disponible ;
      - la position de départ n'est pas déjà gagnante pour le camp au trait
        (DTZ nul ou négatif) ;
      - UNE SEULE sonde échoue, sur la position de départ ou sur n'importe
        quel coup candidat — on ne construit jamais un "meilleur coup"
        approximatif à partir d'une liste incomplète.
    """
    dtz_avant = probe_dtz(board)
    if dtz_avant is None or dtz_avant <= 0:
        return None
    distances: dict[str, int] = {}
    for move in board.legal_moves:
        board.push(move)
        d = probe_dtz(board)
        board.pop()
        if d is None:
            return None
        if d < 0:
            distances[move.uci()] = -d
    return distances if distances else None


def distances_dtz_coups_preservant_resultat(board: chess.Board) -> dict | None:
    """Sonde DTZ pour CHAQUE coup légal de `board` (camp au trait) qui
    PRÉSERVE le résultat théorique actuel de ce camp (gagnant reste gagnant,
    nul reste nul, perdant reste perdant) — généralisation de
    distances_dtz_coups_gagnants (qui ne couvre que le cas gagnant),
    utilisée par finale_adversaire_varie.py (case "Adversaire varié") :
    l'adversaire automatique ne doit jamais changer le résultat de la
    finale, qu'il soit en train de gagner, de tenir la nulle ou de perdre.

    Retourne {"resultat": 1 | 0 | -1, "distances": {uci_du_coup: distance_en_demi_coups}}
    — `resultat` du point de vue du camp au trait AVANT le coup (1 gagnant,
    0 nul, -1 perdant), `distances` limité aux coups qui restent dans cette
    même catégorie (jamais un coup qui fait basculer vers une autre).

    Retourne None (repli total, jamais une liste partielle) si la position
    de départ est hors périmètre/sans table disponible, si UNE SEULE sonde
    échoue (position de départ ou n'importe quel coup candidat), ou si
    aucun coup ne préserve le résultat (position déjà terminale — mat/pat,
    laissé à l'appelant, qui ne doit normalement jamais arriver ici dans ce
    cas précis)."""
    dtz_avant = probe_dtz(board)
    if dtz_avant is None:
        return None
    resultat = (dtz_avant > 0) - (dtz_avant < 0)
    distances: dict[str, int] = {}
    for move in board.legal_moves:
        board.push(move)
        d = probe_dtz(board)
        board.pop()
        if d is None:
            return None
        v = -d
        if (v > 0) - (v < 0) == resultat:
            distances[move.uci()] = abs(v)
    if not distances:
        return None
    return {"resultat": resultat, "distances": distances}


def coup_le_plus_rapide(
    distances: dict[str, int], coup_moteur_uci: str | None = None
) -> tuple[str, int]:
    """Départage `distances` (telles que rendues par distances_dtz_coups_gagnants)
    vers un unique (uci, distance) minimal. En cas d'égalité de distance
    entre plusieurs coups, retient `coup_moteur_uci` s'il en fait partie,
    sinon le premier par ordre alphabétique UCI (déterministe, indépendant
    de l'ordre interne de génération de coups de python-chess)."""
    minimum = min(distances.values())
    candidats = sorted(uci for uci, d in distances.items() if d == minimum)
    if coup_moteur_uci and coup_moteur_uci in candidats:
        return coup_moteur_uci, minimum
    return candidats[0], minimum


def coup_le_plus_lent(distances: dict[str, int]) -> tuple[str, int]:
    """Symétrique de coup_le_plus_rapide, pour le camp qui PERD : départage
    `distances` (telles que rendues par distances_dtz_coups_preservant_resultat
    pour un résultat perdant) vers un unique (uci, distance) MAXIMAL — le
    coup qui résiste le plus longtemps. En cas d'égalité, le premier par
    ordre alphabétique UCI (même convention déterministe que
    coup_le_plus_rapide)."""
    maximum = max(distances.values())
    candidats = sorted(uci for uci, d in distances.items() if d == maximum)
    return candidats[0], maximum

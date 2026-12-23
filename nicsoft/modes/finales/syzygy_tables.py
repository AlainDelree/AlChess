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

Distance d'UN COUP précis (issue #488, voir distance_corrigee) : la DTZ de
la position obtenue par ce coup n'est PAS la distance de ce coup quand il
remet lui-même le compteur à zéro (capture, poussée de pion) ou met échec
et mat — elle mesure alors une phase toute NOUVELLE (ex. le nombre de
coups pour mater avec la pièce fraîchement promue), pas ce coup. Pour le
camp qui GAGNE, un tel coup compte pour une distance de 1 (il garde le
gain immédiatement) ; la DTZ de la position obtenue ne sert plus alors
qu'à départager deux coups de ce type entre eux (dame plutôt que tour).
Comportement INCHANGÉ pour le camp qui perd ou qui tient la nulle (la
distance reste celle, classique, de la position obtenue).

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


def distance_corrigee(v: int, zeroing: bool, mat: bool) -> tuple[int, int]:
    """Distance CORRIGÉE (issue #488) pour un coup du camp qui GAGNE, qui
    garde ce gain — `v` : distance DTZ classique de ce coup (= |DTZ de la
    position obtenue|, déjà positive). Un coup de pion ou une prise
    (`zeroing`, voir `chess.Board.is_zeroing`) remet le compteur des 50
    coups à zéro : la DTZ de la position obtenue ne mesure alors plus CE
    coup mais une phase toute NOUVELLE (ex. mater avec une dame fraîchement
    promue peut demander 14 demi-coups de plus, mais le coup de promotion
    lui-même n'en vaut qu'UN pour la conversion du gain) — un échec et mat
    immédiat (`mat`) est l'autre cas de rupture de phase (la partie est
    terminée, jamais sondée, voir les appelants). Dans les deux cas, ce
    coup précis compte donc pour une distance de 1, jamais la DTZ brute de
    l'enfant (cause du défaut original : un coup de pion/une prise semblait
    plus lent qu'un simple coup de roi, alors qu'il gagne immédiatement).

    Retourne (distance, distance_phase_suivante) : `distance_phase_suivante`
    vaut toujours `v` — sert UNIQUEMENT à départager deux coups de pion/
    prises à `distance` corrigée égale (ex. promotion dame plutôt que tour,
    qui mate plus vite) ; identique à `distance` pour tout autre coup (ni
    mat, ni coup de pion/une prise) — v inchangé dans ce cas, comportement
    IDENTIQUE à avant cette issue."""
    if mat or zeroing:
        return 1, v
    return v, v


def distances_dtz_coups_gagnants(board: chess.Board) -> dict[str, int] | None:
    """Sonde DTZ pour CHAQUE coup légal de `board` (camp au trait) qui
    conserve la victoire de ce camp. Retourne {uci_du_coup: distance_en_demi_coups},
    limité aux coups qui restent gagnants (jamais un coup nul ou perdant) —
    distance CORRIGÉE (voir distance_corrigee) : un coup de pion ou une
    prise qui garde le gain, ou un échec et mat immédiat, compte pour 1,
    jamais la DTZ brute de la position obtenue (qui mesure alors une phase
    suivante, voir distance_corrigee).

    Retourne None (repli total, jamais une liste partielle) si :
      - la position de départ est hors périmètre ou sans table disponible ;
      - la position de départ n'est pas déjà gagnante pour le camp au trait
        (DTZ nul ou négatif) ;
      - UNE SEULE sonde échoue, sur la position de départ ou sur n'importe
        quel coup candidat qui n'est pas lui-même un mat (jamais sondé,
        voir distance_corrigee) — on ne construit jamais un "meilleur coup"
        approximatif à partir d'une liste incomplète.
    """
    dtz_avant = probe_dtz(board)
    if dtz_avant is None or dtz_avant <= 0:
        return None
    distances: dict[str, int] = {}
    for move in board.legal_moves:
        zeroing = board.is_zeroing(move)
        board.push(move)
        mat = board.is_checkmate()
        d = None if mat else probe_dtz(board)
        board.pop()
        if mat:
            distances[move.uci()] = 1
            continue
        if d is None:
            return None
        if d < 0:
            distance, _ = distance_corrigee(-d, zeroing, False)
            distances[move.uci()] = distance
    return distances if distances else None


def distances_dtz_coups_preservant_resultat(board: chess.Board) -> dict | None:
    """Sonde DTZ pour CHAQUE coup légal de `board` (camp au trait) qui
    PRÉSERVE le résultat théorique actuel de ce camp (gagnant reste gagnant,
    nul reste nul, perdant reste perdant) — généralisation de
    distances_dtz_coups_gagnants (qui ne couvre que le cas gagnant),
    utilisée par finale_adversaire_varie.py (case "Adversaire varié") et
    finale_indice.py (case "Indice") : l'adversaire automatique/l'indice ne
    doivent jamais changer le résultat de la finale, qu'elle soit en train
    de gagner, de tenir la nulle ou de perdre.

    Retourne {"resultat": 1 | 0 | -1, "distances": {uci_du_coup: distance_en_demi_coups}}
    — `resultat` du point de vue du camp au trait AVANT le coup (1 gagnant,
    0 nul, -1 perdant), `distances` limité aux coups qui restent dans cette
    même catégorie (jamais un coup qui fait basculer vers une autre).

    Camp GAGNANT (`resultat == 1`) uniquement (issue #488 — comportement
    INCHANGÉ pour `resultat` nul/perdant, voir distance_corrigee) :
    `distances` est CORRIGÉE (voir distance_corrigee), et trois clés
    supplémentaires sont ajoutées — `distances_phase_suivante`
    ({uci: distance de la phase suivante}, départage entre coups de pion/
    prises), `zeroing` (frozenset des uci qui sont un coup de pion ou une
    prise) et `mats` (frozenset des uci qui mettent échec et mat
    immédiatement) — consommées par `coup_le_plus_rapide`.

    Retourne None (repli total, jamais une liste partielle) si la position
    de départ est hors périmètre/sans table disponible, si UNE SEULE sonde
    échoue (position de départ ou n'importe quel coup candidat qui n'est
    pas lui-même un mat, jamais sondé), ou si aucun coup ne préserve le
    résultat (position déjà terminale — mat/pat, laissé à l'appelant, qui
    ne doit normalement jamais arriver ici dans ce cas précis)."""
    dtz_avant = probe_dtz(board)
    if dtz_avant is None:
        return None
    resultat = (dtz_avant > 0) - (dtz_avant < 0)
    gagnant = resultat > 0
    distances: dict[str, int] = {}
    distances_phase_suivante: dict[str, int] = {}
    zeroing_uci: set[str] = set()
    mats_uci: set[str] = set()
    for move in board.legal_moves:
        zeroing = gagnant and board.is_zeroing(move)
        board.push(move)
        mat = gagnant and board.is_checkmate()
        d = None if mat else probe_dtz(board)
        board.pop()
        if mat:
            v = 1
        else:
            if d is None:
                return None
            v = -d
        if (v > 0) - (v < 0) != resultat:
            continue
        uci = move.uci()
        if gagnant:
            distance, phase_suivante = distance_corrigee(v, zeroing, mat)
            distances[uci] = distance
            distances_phase_suivante[uci] = phase_suivante
            if zeroing:
                zeroing_uci.add(uci)
            if mat:
                mats_uci.add(uci)
        else:
            distances[uci] = abs(v)
    if not distances:
        return None
    info = {"resultat": resultat, "distances": distances}
    if gagnant:
        info["distances_phase_suivante"] = distances_phase_suivante
        info["zeroing"] = frozenset(zeroing_uci)
        info["mats"] = frozenset(mats_uci)
    return info


def coup_le_plus_rapide(
    distances: dict[str, int],
    coup_moteur_uci: str | None = None,
    distances_phase_suivante: dict[str, int] | None = None,
    zeroing: frozenset[str] | set[str] | None = None,
    mats: frozenset[str] | set[str] | None = None,
) -> tuple[str, int]:
    """Départage `distances` (telles que rendues par
    distances_dtz_coups_gagnants/distances_dtz_coups_preservant_resultat,
    camp gagnant) vers un unique (uci, distance) minimal.

    SEUL ENDROIT (issue #488) qui applique l'ordre de préférence complet
    pour "le meilleur coup gagnant", quand `distances_phase_suivante`/
    `zeroing`/`mats` sont fournis (les trois clés optionnelles rendues par
    distances_dtz_coups_preservant_resultat pour un résultat gagnant,
    absentes sinon — comportement alors INCHANGÉ, voir plus bas) :
      1. un mat immédiat d'abord (`mats`) ;
      2. puis la distance minimale ;
      3. puis, entre coups de pion et prises (`zeroing`) à distance égale,
         la plus petite distance de la phase suivante
         (`distances_phase_suivante` — ex. une promotion dame plutôt que
         tour, qui mate plus vite) ;
      4. puis `coup_moteur_uci` s'il fait partie des candidats restants,
         sinon le premier par ordre alphabétique UCI (déterministe,
         indépendant de l'ordre interne de génération de coups de
         python-chess) — comportement IDENTIQUE à avant cette issue."""
    minimum = min(distances.values())
    candidats = sorted(uci for uci, d in distances.items() if d == minimum)

    candidats_mats = [uci for uci in candidats if mats and uci in mats]
    if candidats_mats:
        candidats = candidats_mats
    elif zeroing and distances_phase_suivante:
        candidats_zeroing = [uci for uci in candidats if uci in zeroing]
        if candidats_zeroing:
            meilleure_phase = min(distances_phase_suivante[uci] for uci in candidats_zeroing)
            candidats = sorted(
                uci for uci in candidats_zeroing if distances_phase_suivante[uci] == meilleure_phase
            )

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

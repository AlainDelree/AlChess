"""
nicsoft/modes/finales/finale_hasard.py — AlChess (issue #458, socle A)
Portage quasi à l'identique de finale_hasard.py (ChessCoach, issue #175).
Génération d'une position aléatoire pour le bouton "Position au hasard" du
panneau "Travail de finales" (étape 5, "Position au hasard") : même
matériel (nature et nombre de pièces de chaque camp) que la finale de
bibliothèque choisie, pièces replacées sur des cases libres tirées au
hasard, résultat théorique conservé pour le camp d'Alain par rapport à la
finale d'origine.

Aucune connaissance ici de nicsoft.web ni d'engine_manager (ARC-001) :
l'appelant fournit la FEN et le camp d'Alain de la finale d'origine, ainsi
qu'une fonction `verifier_position(board, camp_alain) -> dict` avec au
moins les clés "game_over_info"/"verdict"/"verdict_source" — MÊME
SIGNATURE que l'ancien app._verifier_position_depart_finale de ChessCoach,
réutilisée TELLE QUELLE par l'appelant : jamais une seconde logique de
verdict ni un second seuil de repli Stockfish écrits ici. Ce module ne sait
rien non plus de la bibliothèque de finales ni de la notion "finale"/
"mat" — seulement une FEN et un camp.

Contraintes appliquées à chaque tirage :
  - pièces placées sur des cases libres tirées au hasard (tirage sans
    remise) ; un pion n'est jamais placé sur la 1ère ou la 8e rangée ;
  - position légale au sens de chess.Board.is_valid() (rois non adjacents,
    camp qui n'a pas le trait pas en échec, etc. — aucune vérification
    manuelle supplémentaire, is_valid() couvre déjà tout cela) ;
  - pas de fin de partie immédiate (verifier_position(...)["game_over_info"]
    doit rester None) ;
  - résultat théorique conservé pour le camp d'Alain par rapport à la
    finale d'origine (même verdict "gagnant"/"nulle"/"perdant" — None, les
    deux tables Syzygy ET Stockfish indisponibles pour la finale d'origine
    elle-même, désactive cette contrainte plutôt que de bloquer
    indéfiniment) ;
  - pour un verdict "gagnant" déterminé par les tables Syzygy (jamais pour
    une estimation Stockfish, qui ne fournit aucune distance fiable),
    distance DTZ (voir syzygy_tables.py) au mat ou à la prochaine capture/
    poussée de pion d'au moins config.FINALE_HASARD_DISTANCE_MIN_DEMI_COUPS
    demi-coups de préférence — sinon (issue #507, point 15 : certains
    matériels, ex. roi + 2 tours contre roi, ne dépassent JAMAIS cette
    distance minimale) le tirage valable le plus ÉLOIGNÉ du gain rencontré
    au fil des essais est gardé en repli, plutôt que d'échouer — l'échec
    n'est retourné que si AUCUN tirage, même proche du gain, ne préserve le
    résultat voulu.

    Nom de la source d'un verdict sûr par tables (voir "verdict_source"
    ci-dessous) : "local" — SEUL nom utilisé par le verifier_position
    injecté (core/game_manager_modes/finales.py, jamais le service Lichess
    ici, un tirage pouvant faire jusqu'à config.FINALE_HASARD_MAX_ESSAIS
    essais) ; comparé tel quel par ce module (issue #507, point 14 : un nom
    "syzygy" différent du nom RÉELLEMENT produit par l'appelant désactiverait
    ce filtre de distance sans la moindre erreur).

Tiré jusqu'à config.FINALE_HASARD_MAX_ESSAIS essais ; au-delà, retourne un
échec clair ({"erreur": "impossible", ...}) plutôt qu'une exception ou une
boucle infinie — sauf repli de distance ci-dessus, qui évite cet échec tant
qu'au moins un tirage valable a été rencontré.

Aléatoire : `rng` (par défaut le module `random`, son état global) — mêmes
conventions que finale_adversaire_varie.py : les tests fixent la graine via
random.seed(n) avant l'appel pour un tirage reproductible ; en usage normal
(aucune graine fixée par l'appelant), le tirage reste réellement aléatoire.
"""

import random

import chess

from nicsoft import config
from nicsoft.modes.finales import syzygy_tables


def materiel_depuis_fen(fen: str) -> list[tuple[int, bool]]:
    """Nature et couleur de chaque pièce de `fen` (rois compris), dans
    l'ordre de lecture du plateau — l'ordre n'a aucune importance pour le
    tirage ci-dessous (chaque pièce est replacée indépendamment)."""
    board = chess.Board(fen)
    return [(piece.piece_type, piece.color) for piece in board.piece_map().values()]


def _tirer_position(pieces: list[tuple[int, bool]], trait: bool, rng) -> chess.Board | None:
    """Place `pieces` sur un échiquier vide, une case libre tirée au hasard
    à la fois (jamais deux pièces sur la même case), en excluant la 1ère et
    la 8e rangée pour un pion. Retourne None si une pièce ne trouve plus
    aucune case candidate (ne devrait arriver qu'avec un matériel qui sature
    presque l'échiquier)."""
    board = chess.Board.empty()
    board.turn = trait
    cases_libres = set(chess.SQUARES)
    for piece_type, color in pieces:
        candidates = cases_libres
        if piece_type == chess.PAWN:
            candidates = {sq for sq in cases_libres if chess.square_rank(sq) not in (0, 7)}
        if not candidates:
            return None
        sq = rng.choice(sorted(candidates))
        board.set_piece_at(sq, chess.Piece(piece_type, color))
        cases_libres.discard(sq)
    return board


def _distance_dtz_camp_alain(board: chess.Board, camp_alain_color: bool) -> int | None:
    """Distance DTZ (demi-coups, voir syzygy_tables.py) du point de vue du
    camp d'Alain, ou None si indisponible pour cette position précise."""
    dtz = syzygy_tables.probe_dtz(board)
    if dtz is None:
        return None
    return abs(dtz if board.turn == camp_alain_color else -dtz)


def generer_position_hasard(
    fen_origine: str,
    camp_alain: str,
    verifier_position,
    rng=random,
    max_essais: int | None = None,
    distance_min: int | None = None,
) -> dict:
    """Tire une position aléatoire de même matériel que `fen_origine`
    (nature/nombre de pièces par camp, camp d'Alain, trait — voir le
    commentaire de module) dont le résultat théorique pour `camp_alain` est
    préservé par rapport à `fen_origine`.

    `verifier_position` : callable (board, camp_alain) -> dict, même
    signature que l'ancien app._verifier_position_depart_finale de
    ChessCoach.

    `max_essais`/`distance_min` : None (par défaut) relit
    config.FINALE_HASARD_MAX_ESSAIS/FINALE_HASARD_DISTANCE_MIN_DEMI_COUPS à
    chaque appel — un override explicite reste possible pour les tests.

    Retourne {"fen": str, "essais": int, "verdict": str|None,
    "verdict_source": str} en cas de succès, ou {"erreur": "impossible",
    "essais": int} après max_essais tirages sans AUCUNE position valable
    (résultat préservé, voir point 15 ci-dessus)."""
    if max_essais is None:
        max_essais = config.FINALE_HASARD_MAX_ESSAIS
    if distance_min is None:
        distance_min = config.FINALE_HASARD_DISTANCE_MIN_DEMI_COUPS

    board_origine = chess.Board(fen_origine)
    pieces = materiel_depuis_fen(fen_origine)
    trait = board_origine.turn
    camp_alain_color = chess.WHITE if camp_alain == "blancs" else chess.BLACK

    verdict_origine = verifier_position(board_origine, camp_alain).get("verdict")

    # Issue #507, point 15 : repli si AUCUN tirage n'atteint distance_min —
    # le tirage valable (résultat préservé) le plus ÉLOIGNÉ du gain rencontré
    # au fil des essais, jamais le premier venu (jamais retenu tant qu'un
    # tirage atteint distance_min, voir le "return" immédiat ci-dessous).
    repli: dict | None = None
    repli_distance = -1

    for essai in range(1, max_essais + 1):
        board = _tirer_position(pieces, trait, rng)
        if board is None or not board.is_valid():
            continue

        verif = verifier_position(board, camp_alain)
        if verif.get("game_over_info") is not None:
            continue

        verdict = verif.get("verdict")
        if verdict_origine is not None and verdict != verdict_origine:
            continue

        resultat = {
            "fen": board.fen(),
            "essais": essai,
            "verdict": verdict,
            "verdict_source": verif.get("verdict_source"),
        }

        if verdict == "gagnant" and verif.get("verdict_source") == "local":
            distance = _distance_dtz_camp_alain(board, camp_alain_color)
            if distance is None:
                continue
            if distance < distance_min:
                if distance > repli_distance:
                    repli_distance = distance
                    repli = resultat
                continue

        return resultat

    if repli is not None:
        return repli
    return {"erreur": "impossible", "essais": max_essais}

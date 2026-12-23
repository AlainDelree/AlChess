"""
nicsoft/modes/finales/finale_adversaire_varie.py — AlChess (issue #458, socle A)
Portage quasi à l'identique de finale_adversaire_varie.py (ChessCoach,
issue #170). Choix du coup de l'adversaire automatique en mode "Travail de
finales" quand la case "Adversaire varié" est cochée : au lieu de toujours
répondre de façon déterministe, tire au hasard parmi plusieurs défenses qui
conservent le même résultat théorique pour l'adversaire — pour qu'Alain
s'entraîne aussi aux lignes qu'un Stockfish déterministe ne joue jamais
(constat à l'origine de l'issue ChessCoach #170 : la technique fou+cavalier
contre roi a deux lignes selon la défense noire, mais Stockfish seul n'en
choisit jamais qu'une).

Deux régimes, jamais mélangés sur une même décision :
  - Position de MAX_PIECES pièces ou moins avec tables Syzygy disponibles
    (syzygy_tables.py, lecture DIRECTE des fichiers .rtbw/.rtbz) : parmi
    les coups légaux qui conservent EXACTEMENT le même résultat théorique
    (syzygy_tables.distances_dtz_coups_preservant_resultat), ceux à moins
    de `marge_demi_coups` de la MEILLEURE distance CORRIGÉE (issue #488,
    voir syzygy_tables.distance_corrigee — la plus rapide si gagnant/nul,
    la plus lente — donc la meilleure défense, celle qui retarde le plus la
    défaite — si perdant). Si l'ordinateur gagne, parmi les coups de pion/
    prises ainsi retenus, seuls ceux dont la distance de la PHASE SUIVANTE
    reste à moins de `marge_demi_coups` de la meilleure sont gardés — pour
    ne jamais tirer au hasard une sous-promotion qui gagne mais mate
    beaucoup plus lentement (dame plutôt que tour).
  - Hors périmètre ou sonde en échec : parmi les coups fournis par
    `obtenir_top_coups_moteur` (déjà les N meilleurs selon Stockfish
    PLEINE FORCE — voir nicsoft.engine.uci_engine.EngineManager.get_multipv,
    ce module ne configure ni n'appelle aucun moteur lui-même) ceux à moins
    de `marge_cp` CENTIPAWNS du meilleur.

Dans les deux cas, ce module ne fait QUE choisir parmi des coups déjà
ADMISSIBLES (fournis par syzygy_tables ou par l'appelant) : il n'évalue
jamais lui-même une position en dehors de ces deux sources, et ne connaît
rien du mode "Travail de finales" (nom de finale, camp d'Alain, etc.) —
seulement `board` (position après le coup d'Alain, camp au trait =
l'adversaire) et les coups candidats.

Retourne None (repli total sur le comportement déterministe pré-existant,
jamais une exception) si aucune des deux sources n'a pu produire le
moindre candidat (moteur totalement indisponible) — l'appelant doit alors
se comporter exactement comme si la case n'était pas cochée.

Aléatoire : le paramètre `rng` (n'importe quel objet exposant
`.choice(sequence)`) vaut par défaut le module `random` lui-même (son état
global, aléatoire réel) — les tests fixent la graine via `random.seed(n)`
avant l'appel pour un tirage reproductible, jamais un générateur dédié à
construire ici.
"""

import random

import chess

from nicsoft.config import FINALE_ADVERSAIRE_VARIE_MARGE_CP, FINALE_ADVERSAIRE_VARIE_MARGE_DEMI_COUPS
from nicsoft.modes.finales import syzygy_tables

MATE_SCORE_SENTINEL = 100000


def _meilleure_distance(resultat: int, distances: dict[str, int]) -> int:
    """Perdant (resultat < 0) : la meilleure défense retarde le plus la
    défaite (distance MAXIMALE). Gagnant ou nul : le coup le plus direct
    (distance MINIMALE), même convention que syzygy_tables.coup_le_plus_rapide."""
    if resultat < 0:
        return max(distances.values())
    return min(distances.values())


def _valeur_cp(entree: dict) -> int | None:
    """Même barème mat/cp unique que l'ancien _score_valeur_joueur de
    ChessCoach (engine_stockfish.py) — réimplémenté ici en pure fonction
    pour ne dépendre d'aucun détail interne d'EngineManager. None si
    l'entrée ne porte ni mat ni cp (ne doit normalement jamais arriver dans
    une entrée de get_multipv)."""
    mate = entree.get("mate")
    if mate is not None:
        return MATE_SCORE_SENTINEL - mate if mate > 0 else -MATE_SCORE_SENTINEL - mate
    return entree.get("cp")


def choisir_coup_adversaire_varie(
    board: chess.Board,
    obtenir_top_coups_moteur,
    rng=random,
    marge_demi_coups: int | None = None,
    marge_cp: int | None = None,
) -> dict | None:
    """Choisit le coup de l'adversaire (camp `board.turn`) quand la case
    "Adversaire varié" est cochée.

    `obtenir_top_coups_moteur` : callable sans argument, appelé UNIQUEMENT
    si les tables Syzygy ne couvrent pas `board` (jamais sinon — pas
    d'appel moteur superflu) — doit renvoyer une liste de dicts
    {"move": str (UCI), "cp": int | None, "mate": int | None} pour les
    meilleurs coups de `board` selon Stockfish PLEINE FORCE, vide si le
    moteur est indisponible.

    `rng` : objet exposant `.choice(sequence)` — voir le commentaire de
    module ci-dessus.

    `marge_demi_coups`/`marge_cp` : None (par défaut) relit
    config.FINALE_ADVERSAIRE_VARIE_MARGE_DEMI_COUPS/_CP à chaque appel —
    un override explicite reste possible pour les tests.

    Retourne {"move": chess.Move, "meilleur_move": chess.Move,
    "est_meilleur": bool, "source": "syzygy" | "moteur"}, ou None si aucun
    candidat n'a pu être déterminé (voir commentaire de module)."""
    if marge_demi_coups is None:
        marge_demi_coups = FINALE_ADVERSAIRE_VARIE_MARGE_DEMI_COUPS
    if marge_cp is None:
        marge_cp = FINALE_ADVERSAIRE_VARIE_MARGE_CP

    info = syzygy_tables.distances_dtz_coups_preservant_resultat(board)
    if info is not None:
        distances = info["distances"]
        resultat = info["resultat"]
        zeroing = info.get("zeroing") or frozenset()
        phase_suivante = info.get("distances_phase_suivante") or {}
        if resultat > 0:
            # Distances corrigées (issue #488) : le "meilleur" coup suit le
            # même ordre de préférence que l'indice (mat immédiat, distance
            # minimale, puis phase suivante entre coups de pion/prises).
            meilleur_uci, meilleure = syzygy_tables.coup_le_plus_rapide(
                distances,
                distances_phase_suivante=phase_suivante,
                zeroing=zeroing,
                mats=info.get("mats"),
            )
        else:
            meilleure = _meilleure_distance(resultat, distances)
            meilleur_uci = sorted(uci for uci, d in distances.items() if d == meilleure)[0]
        candidats_marge = sorted(
            uci for uci, d in distances.items() if abs(d - meilleure) <= marge_demi_coups
        )
        if resultat > 0:
            # Parmi les coups de pion/prises retenus par la marge, ne garder
            # que ceux proches (même marge) de la meilleure phase suivante —
            # pour ne jamais sous-promouvoir au hasard (issue #488).
            zeroing_marge = [uci for uci in candidats_marge if uci in zeroing]
            if zeroing_marge:
                meilleure_phase_marge = min(phase_suivante[uci] for uci in zeroing_marge)
                candidats_marge = [
                    uci for uci in candidats_marge
                    if uci not in zeroing
                    or abs(phase_suivante[uci] - meilleure_phase_marge) <= marge_demi_coups
                ]
        choisi_uci = rng.choice(candidats_marge)
        return {
            "move": chess.Move.from_uci(choisi_uci),
            "meilleur_move": chess.Move.from_uci(meilleur_uci),
            "est_meilleur": choisi_uci == meilleur_uci,
            "source": "syzygy",
        }

    top = (obtenir_top_coups_moteur() or [])[:3]
    valeurs = [(entree, _valeur_cp(entree)) for entree in top if entree.get("move")]
    valeurs = [(entree, valeur) for entree, valeur in valeurs if valeur is not None]
    if not valeurs:
        return None
    valeur_meilleure = max(valeur for _, valeur in valeurs)
    meilleur_uci = sorted(
        entree["move"] for entree, valeur in valeurs if valeur == valeur_meilleure
    )[0]
    candidats_marge = sorted({
        entree["move"] for entree, valeur in valeurs if valeur_meilleure - valeur <= marge_cp
    })
    choisi_uci = rng.choice(candidats_marge)
    return {
        "move": chess.Move.from_uci(choisi_uci),
        "meilleur_move": chess.Move.from_uci(meilleur_uci),
        "est_meilleur": choisi_uci == meilleur_uci,
        "source": "moteur",
    }

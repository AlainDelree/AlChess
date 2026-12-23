"""
nicsoft/modes/finales/finale_indice.py — AlChess (issue #487, étape 3a)
Calcule le meilleur coup à jouer pour Alain quand la case « Indice » de
l'écran de la partie est cochée (voir docs/contexte/finales.md). Logique
pure, sans aucun appel moteur/réseau direct — même principe que
finale_adversaire_varie.py, dont ce module réutilise la même source de
signe DTZ (syzygy_tables.distances_dtz_coups_preservant_resultat).

Avec les tables Syzygy locales (position dans leur périmètre) : le coup le
plus rapide si Alain gagne, le plus lent s'il perd, un coup qui garde la
nulle sinon (premier par ordre alphabétique UCI, déterministe — aucune
distance ne les départage en cas de nulle). Sans les tables (hors
périmètre ou sonde en échec) : `jouer_fn(board)`, injecté par l'appelant —
dans nicsoft.core.game_manager_modes.finales, c'est la MÊME fonction
« pleine force » que celle utilisée pour le coup déterministe de
l'adversaire (EngineManager.get_move_full_strength), jamais un second
moteur : la demande de l'issue #487 ("l'indice et la réponse de
l'ordinateur partagent le même moteur") est ainsi satisfaite par
construction, la sérialisation des accès concurrents étant déjà assurée
par EngineAnalysisMixin._lock_eval (nicsoft/engine/engine_analysis.py).

Retourne None si ni les tables ni `jouer_fn` n'ont pu produire de coup —
l'appelant ne doit alors rien afficher (jamais un indice inventé)."""

import chess

from nicsoft.modes.finales import syzygy_tables


def meilleur_coup_alain(board: chess.Board, jouer_fn) -> chess.Move | None:
    """`board` : position où c'est au trait du camp qu'aide l'indice
    (vérifié par l'appelant — ce module ne connaît rien du mode Finales,
    seulement la position). `jouer_fn(board) -> chess.Move | None` : repli
    moteur pleine force, appelé UNIQUEMENT si les tables ne couvrent pas
    `board` (jamais sinon)."""
    info = syzygy_tables.distances_dtz_coups_preservant_resultat(board)
    if info is not None:
        distances = info["distances"]
        resultat = info["resultat"]
        if resultat < 0:
            uci, _ = syzygy_tables.coup_le_plus_lent(distances)
        elif resultat > 0:
            # Distances corrigées (issue #488) : un mat immédiat d'abord,
            # puis la plus petite distance, puis (coups de pion/prises à
            # distance égale) la plus petite distance de la phase suivante
            # — voir syzygy_tables.coup_le_plus_rapide.
            uci, _ = syzygy_tables.coup_le_plus_rapide(
                distances,
                distances_phase_suivante=info.get("distances_phase_suivante"),
                zeroing=info.get("zeroing"),
                mats=info.get("mats"),
            )
        else:
            # Nulle : aucune distance ne départage un coup "meilleur" —
            # premier par ordre alphabétique UCI, déterministe (même
            # convention que coup_le_plus_rapide/coup_le_plus_lent).
            uci = sorted(distances)[0]
        return chess.Move.from_uci(uci)
    return jouer_fn(board)

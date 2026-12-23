"""
nicsoft/modes/finales/finale_coup_du.py — AlChess (issue #489, étape 3b)
Juge le coup qu'Alain vient de jouer (case « Montrer le coup que j'aurais dû
jouer ») — logique pure, sans aucun appel moteur/réseau direct, même
principe que finale_indice.py/finale_adversaire_varie.py. Comportement
inspiré de ChessCoach (reference/app.py, reference/finales.js, issue #161
« gagnant mais inutile » et vérification du coup manqué dans
on_finale_move) — jamais recopié, voir docs/contexte/finales.md.

Trois branches mutuellement exclusives, dans cet ordre :

1. Position d'AVANT le coup couverte par les tables Syzygy locales : un
   coup qui dégrade le résultat théorique (gagnant -> nulle/perdant, nulle
   -> perdant) est une faute — le bon coup est celui que donnerait l'indice
   (finale_indice.meilleur_coup_alain), jamais inventé séparément. Un coup
   qui garde un résultat perdant (déjà perdu avant le coup, rien ne peut
   dégrader davantage) n'est jamais signalé.
2. Toujours avec les tables, coup qui GARDE le gain : "gagnant mais
   inutile" si sa distance dépasse de plus de
   config.FINALE_SEUIL_GAGNANT_INUTILE_DEMI_COUPS demi-coups la meilleure
   — un coup de pion ou une prise (remet le compteur des 50 coups à zéro,
   `distance_corrigee`) ne se compare qu'aux AUTRES coups de pion/prises,
   par leur distance de la phase suivante (sinon tous valent 1 dans la
   distance corrigée et rien ne les départagerait jamais).
3. Hors tables (position hors périmètre ou sonde en échec) : classification
   existante d'AlChess (move_quality.classifier_coup_winrate, appelée par
   `evaluer_coup_fn` = EngineManager.evaluate_move) — imprécision/erreur/
   gaffe, et le meilleur coup de la MÊME recherche (jamais un second appel
   moteur à part).

Dans tous les cas : None si rien ne permet de juger, et jamais un "bon
coup" égal au coup qu'Alain vient de jouer (défensif — ne devrait survenir
dans aucune des trois branches si les sources de verdict sont cohérentes,
mais vérifié explicitement, jamais fait confiance aveuglément)."""

import chess

from nicsoft.config import FINALE_SEUIL_GAGNANT_INUTILE_DEMI_COUPS
from nicsoft.engine.board_utils import san_ep
from nicsoft.modes.finales import finale_indice, syzygy_tables

# Qualité renvoyée par EngineManager.evaluate_move -> raison affichée côté
# écran (voir docs/contexte/finales.md et app_finales.js) — "bon" n'est
# jamais une faute, donc absent de cette table (filtré avant consultation).
_RAISON_HORS_TABLES = {
    "imprecision": "imprecision",
    "erreur": "erreur",
    "blunder": "gaffe",
}


def juger_coup_alain(
    fen_avant: str,
    move: chess.Move,
    jouer_fn,
    evaluer_coup_fn,
    seuil_gagnant_inutile: int | None = None,
) -> dict | None:
    """`fen_avant` : position complète (voir architecture.md) juste avant
    le coup `move`, déjà joué par Alain — jamais recalculée depuis `move`
    et une position ultérieure. `jouer_fn(board) -> chess.Move | None` :
    repli moteur pleine force, LE MÊME que celui de l'adversaire/l'indice
    (jamais un second moteur), passé tel quel à
    finale_indice.meilleur_coup_alain. `evaluer_coup_fn(board, move) ->
    (qualite, delta_cp, best_move_uci)` : même signature que
    EngineManager.evaluate_move, appelé UNIQUEMENT hors périmètre des
    tables.

    Retourne None, ou {"coup_uci": str, "coup_san": str, "raison":
    "imprecision" | "erreur" | "gaffe" | "gagnant_mais_inutile"} —
    "coup_san" (notation anglaise, san_ep()) calculé une seule fois ICI,
    pour que les trois branches n'aient pas chacune à le refaire."""
    board_avant = chess.Board(fen_avant)
    info = syzygy_tables.distances_dtz_coups_preservant_resultat(board_avant)
    if info is not None:
        jugement = _juger_avec_tables(board_avant, move, info, jouer_fn, seuil_gagnant_inutile)
    else:
        jugement = _juger_hors_tables(board_avant, move, evaluer_coup_fn)
    if jugement is None:
        return None
    try:
        coup_san = san_ep(board_avant, chess.Move.from_uci(jugement["coup_uci"]))
    except Exception:
        return None  # défensif : un coup_uci incohérent ne doit jamais être affiché
    return {**jugement, "coup_san": coup_san}


def _bon_coup_uci(board_avant: chess.Board, move: chess.Move, jouer_fn) -> str | None:
    """Coup des tables — EXACTEMENT celui que donnerait l'indice (voir
    docstring de module, branche 1) — None si indisponible ou si c'est,
    contre toute attente, le coup qu'Alain vient de jouer (jamais proposé
    comme "bon coup", voir docstring de module)."""
    bon = finale_indice.meilleur_coup_alain(board_avant, jouer_fn)
    if bon is None or bon.uci() == move.uci():
        return None
    return bon.uci()


def _juger_avec_tables(
    board_avant: chess.Board, move: chess.Move, info: dict, jouer_fn, seuil: int | None,
) -> dict | None:
    distances = info["distances"]
    resultat = info["resultat"]
    move_uci = move.uci()

    if move_uci in distances:
        # Le coup préserve le résultat théorique (gagnant/nul/perdant) —
        # jamais une faute. Seul le camp GAGNANT peut encore être
        # "gagnant mais inutile" (branche 2) ; tenir la nulle ou résister
        # au mieux en perdant n'est jamais signalé.
        if resultat > 0:
            return _gagnant_inutile(distances, info, move_uci, seuil)
        return None

    # Le coup ne préserve pas le résultat : dégradation réelle UNIQUEMENT
    # si la position d'AVANT était gagnante ou nulle (gain -> nulle/perte,
    # nulle -> perte) — déjà perdant avant le coup, rien ne peut dégrader
    # davantage (jamais signalé, voir docstring de module).
    if resultat < 0:
        return None
    bon_uci = _bon_coup_uci(board_avant, move, jouer_fn)
    if bon_uci is None:
        return None
    return {"coup_uci": bon_uci, "raison": "gaffe"}


def _gagnant_inutile(distances: dict, info: dict, move_uci: str, seuil: int | None) -> dict | None:
    if seuil is None:
        seuil = FINALE_SEUIL_GAGNANT_INUTILE_DEMI_COUPS
    zeroing = info.get("zeroing") or frozenset()
    mats = info.get("mats") or frozenset()
    phase = info.get("distances_phase_suivante") or {}

    if move_uci in zeroing or move_uci in mats:
        # Coup de pion/prise (ou mat immédiat) : sa distance CORRIGÉE vaut
        # toujours 1 (distance_corrigee), comme celle de tout autre coup de
        # ce type — comparaison par la distance de la PHASE SUIVANTE,
        # restreinte aux AUTRES coups de pion/prises (sinon un coup de pion
        # lent ne serait jamais comparé qu'à des coups de roi qui, eux,
        # n'ont pas cette distance de 1, faussant tout).
        pool = [uci for uci in distances if uci in zeroing or uci in mats]
        if move_uci not in phase or len(pool) < 2 or any(uci not in phase for uci in pool):
            return None  # rien d'autre à comparer -> en cas de doute, ne rien signaler
        meilleure = min(phase[uci] for uci in pool)
        valeur_jouee = phase[move_uci]
    else:
        meilleure = min(distances.values())
        valeur_jouee = distances[move_uci]

    ecart = valeur_jouee - meilleure
    if ecart <= seuil:
        return None

    # Coup le plus rapide TOUS candidats confondus (mêmes règles que
    # l'indice) : par construction, un coup de pion/une prise/un mat est
    # toujours à distance corrigée minimale (1) dès qu'il en existe un
    # candidat — coïncide donc avec le meilleur de la pool ci-dessus quand
    # move_uci en faisait partie.
    coup_plus_rapide_uci, _ = syzygy_tables.coup_le_plus_rapide(
        distances,
        distances_phase_suivante=phase or None,
        zeroing=zeroing or None,
        mats=mats or None,
    )
    if coup_plus_rapide_uci == move_uci:
        return None
    return {"coup_uci": coup_plus_rapide_uci, "raison": "gagnant_mais_inutile"}


def _juger_hors_tables(board_avant: chess.Board, move: chess.Move, evaluer_coup_fn) -> dict | None:
    qualite, _delta_cp, best_uci = evaluer_coup_fn(board_avant, move)
    raison = _RAISON_HORS_TABLES.get(qualite)
    if raison is None or not best_uci or best_uci == move.uci():
        return None
    return {"coup_uci": best_uci, "raison": raison}

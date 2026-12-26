"""
nicsoft/modes/finales/finale_signaler_erreurs.py — AlChess (issue #518,
partie A, point 2)

« Signaler mes erreurs » : après un coup d'Alain qui dégrade le résultat
(gagnant -> nulle/perdant, nulle -> perdant), un message le dit SANS
montrer le bon coup — différent de « Montrer le coup que j'aurais dû
jouer » (finale_coup_du.py), les deux pouvant être cochées ensemble.
Jamais pour une finale de la BIBLIOTHÈQUE (voir docs/contexte/
finales.md) : seulement pour une position placée/importée/tirée, branché
par core/game_manager_modes/finales.py.

Compare la position juste AVANT le coup d'Alain et juste APRÈS, AVANT la
réponse de l'ordinateur (un coup de l'adversaire n'est jamais une "erreur"
d'Alain) :

  - Tables LOCALES seulement (jamais le service Lichess en ligne — aucun
    appel réseau pour cette aide) : comparaison EXACTE, tout changement de
    catégorie compte.
  - Hors tables (au moins une des deux positions non couverte, et pas de
    fin de partie sûre, voir ci-dessous) : estimation Stockfish pour LES
    DEUX positions — JAMAIS un mélange tables/estimation — changement de
    catégorie ET écart d'au moins config.FINALE_STOCKFISH_MARGE_ERREUR
    (mêmes seuils/même marge que finale_stockfish_hasard.py, réutilisés
    tels quels via erreur_estimee()).
  - Une partie finie compte comme un résultat SÛR : un mat qu'Alain vient
    de donner est TOUJOURS un gain pour lui (un coup légal ne met jamais
    son propre camp en échec et mat) — jamais signalé. Toute autre fin
    (pat, matériel insuffisant, triple répétition, 75 coups) est TOUJOURS
    une nulle — signalée si elle dégrade un gain.

Pure logique, aucun appel moteur/réseau direct (ARC-001) :
`evaluer_fn(board) -> (int, int, int) | None` (probabilités WDL du camp AU
TRAIT, même convention que EngineManager.evaluate()["wdl"]) injecté par
l'appelant — les tables LOCALES, elles, sont sondées directement via
syzygy_tables.py (déjà sans aucune dépendance web/moteur, comme
finale_hasard.py/finale_tablebase.py)."""

import chess

from nicsoft.modes.finales import finale_partie, finale_stockfish_hasard, syzygy_tables

_ORDRE_RESULTAT = {"gagnant": 2, "nulle": 1, "perdant": 0}


def verdict_local_pour_alain(board: chess.Board, camp_alain_color: bool) -> str | None:
    """Verdict SÛR, tables Syzygy LOCALES SEULEMENT (jamais le service
    Lichess en ligne, voir docstring de module) — None si hors périmètre
    (plus de 5 pièces, ou dossier absent/vide). Même calcul que
    core/game_manager_modes/finales.py::_verifier_position_hasard, repris
    ici pour rester un module pur (aucune dépendance supplémentaire)."""
    dtz = syzygy_tables.probe_dtz(board)
    if dtz is None:
        return None
    if dtz == 0:
        return "nulle"
    gagnant_color = board.turn if dtz > 0 else (not board.turn)
    return "gagnant" if gagnant_color == camp_alain_color else "perdant"


def resultat_sur_fin_partie(board_apres: chess.Board) -> str | None:
    """Résultat SÛR si `board_apres` (juste après le coup d'Alain) est une
    partie terminée — None si elle continue (voir docstring de module).

    Issue #522 : réutilise la fin de partie SERVEUR de la partie elle-même
    (`finale_partie.etat_fin_partie`, mat/pat/matériel insuffisant/triple
    répétition/75 coups) au lieu de `can_claim_fifty_moves()` — cette
    dernière déclenchait à tort une "nulle" dès le 50e coup sans prise ni
    coup de pion, alors que la partie continue jusqu'au 75e et qu'Alain ne
    peut jamais la réclamer lui-même : un coup correct dans une position
    gagnante était donc signalé comme une erreur du 50e au 75e coup."""
    fin = finale_partie.etat_fin_partie(board_apres)
    if fin is None:
        return None
    if fin["gagnant"] is None:
        return "nulle"
    # Alain vient de jouer ce coup (board_apres = juste après) : un mat
    # qu'il donne est TOUJOURS un gain pour lui, jamais "perdant" ici.
    return "gagnant"


def juger_erreur_alain(
    board_avant: chess.Board, board_apres: chess.Board, camp_alain_color: bool, evaluer_fn,
) -> dict | None:
    """None si rien à signaler, sinon {"avant", "apres", "estimation"} —
    "avant"/"apres" ∈ "gagnant"/"nulle"/"perdant" ; "estimation": True si le
    jugement vient d'une estimation Stockfish (jamais mélangée avec un
    résultat de tables)."""
    r_avant = verdict_local_pour_alain(board_avant, camp_alain_color)
    r_apres_fin = resultat_sur_fin_partie(board_apres)
    r_apres = r_apres_fin if r_apres_fin is not None else verdict_local_pour_alain(board_apres, camp_alain_color)

    if r_avant is not None and r_apres is not None:
        if _ORDRE_RESULTAT[r_apres] < _ORDRE_RESULTAT[r_avant]:
            return {"avant": r_avant, "apres": r_apres, "estimation": False}
        return None

    # Hors tables (au moins une position non couverte) : estimation
    # Stockfish pour LES DEUX positions — jamais un mélange avec le
    # résultat de tables calculé ci-dessus, même s'il existe pour l'une
    # des deux (point 2 : "ne jamais comparer un résultat des tables avec
    # une estimation").
    if evaluer_fn is None:
        return None
    info_avant = finale_stockfish_hasard.info_pour_alain(board_avant, camp_alain_color, evaluer_fn)
    if info_avant is None:
        return None

    if r_apres_fin is not None:
        # Fin de partie sûre : comparée directement à l'estimation
        # "avant", sans marge (un mat/un pat est un fait, pas une
        # estimation bruitée).
        if _ORDRE_RESULTAT[r_apres_fin] >= _ORDRE_RESULTAT[info_avant["categorie"]]:
            return None
        return {"avant": info_avant["categorie"], "apres": r_apres_fin, "estimation": True}

    info_apres = finale_stockfish_hasard.info_pour_alain(board_apres, camp_alain_color, evaluer_fn)
    if info_apres is None:
        return None
    if finale_stockfish_hasard.erreur_estimee(
        info_avant["categorie"], info_avant["gain"], info_avant["perte"],
        info_apres["categorie"], info_apres["gain"], info_apres["perte"],
    ):
        return {"avant": info_avant["categorie"], "apres": info_apres["categorie"], "estimation": True}
    return None

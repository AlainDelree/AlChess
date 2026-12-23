"""
nicsoft/modes/finales/finale_verdict_estime.py — AlChess (issue #505, étape 5a)

Verdict de la position proposée par l'écran "Nouvelle position" (poser une
position à la main ou importer un PGN), DU POINT DE VUE D'ALAIN : sûr quand
les tables le permettent (finale_tablebase.verdict_pour_alain, réutilisé tel
quel), sinon une estimation de Stockfish — JAMAIS confondue avec un verdict
sûr, voir TYPE_* ci-dessous. Un mat annoncé par Stockfish donne toujours
gagnant/perdant ; en dessous de config.FINALE_IMPORT_SEUIL_NULLE_CP, la
position est "équilibrée" (jamais "nulle", qui impliquerait une certitude
absente d'une estimation).

Module séparé de finale_tablebase.py (déjà propriétaire du verdict SÛR) et
de finale_pgn_import.py (import/navigation, réutilisable tel quel par un
futur écran "Mes puzzles" sans aucune notion de verdict) : garde la logique
de verdict, elle, propre aux Finales, à l'écart de ces deux modules
partageables.

Pure logique, aucun appel moteur direct (ARC-001, comme le reste du
paquet) : evaluer_fn(board) -> dict (EngineManager.evaluate, clés
"cp"/"mate" du point de vue du joueur au trait) injecté par l'appelant
(core/game_manager_modes/finales.py).
"""

import chess

from nicsoft import config
from nicsoft.modes.finales import finale_tablebase

TYPE_SUR = "sur"          # tables (finale_tablebase.verdict_pour_alain) : résultat certain.
TYPE_ESTIME = "estime"    # Stockfish : toujours annoncé comme une estimation.
TYPE_INCONNU = "inconnu"  # aucune source disponible (moteur indisponible) — jamais bloquant.


def position_illegale_ou_terminee(fen: str) -> str | None:
    """None si `fen` est une position jouable (légale et pas déjà terminée)
    — sinon une clé courte ("illegale"/"terminee") à l'appelant pour
    empêcher jeu/enregistrement (issue #505, point 9). `chess.Board.
    is_game_over()` (sans réclamation de nulle) suffit ici : la position
    vient tout juste d'être posée/importée, jamais de move_stack préexistant
    pouvant déclencher à tort une triple répétition."""
    try:
        board = chess.Board(fen)
    except ValueError:
        return "illegale"
    if not board.is_valid():
        return "illegale"
    if board.is_game_over():
        return "terminee"
    return None


def verdict_estime_pour_alain(fen: str, camp_alain: str, evaluer_fn) -> dict:
    """Verdict de `fen` du point de vue d'Alain (camp_alain = "blancs"/
    "noirs") — toujours un dict {"type", "resultat", "cp", "source"} :

      - type=TYPE_SUR     : resultat ∈ "gagnant"/"nulle"/"perdant" (tables —
                            le gain annulé par la règle des 50 coups compte
                            déjà comme une nulle, voir finale_tablebase.py).
      - type=TYPE_ESTIME  : resultat ∈ "gagnant"/"equilibre"/"perdant" ;
                            "cp" (point de vue d'Alain) informatif seulement,
                            None pour un mat annoncé.
      - type=TYPE_INCONNU : resultat=None, cp=None (moteur indisponible).

    N'appelle JAMAIS `evaluer_fn` si les tables donnent déjà un verdict sûr."""
    sur = finale_tablebase.verdict_pour_alain(fen, camp_alain)
    if sur is not None:
        return {"type": TYPE_SUR, "resultat": sur["resultat"], "cp": None, "source": sur.get("source")}

    try:
        board = chess.Board(fen)
    except ValueError:
        return {"type": TYPE_INCONNU, "resultat": None, "cp": None, "source": None}

    info = evaluer_fn(board) if evaluer_fn else None
    if not info:
        return {"type": TYPE_INCONNU, "resultat": None, "cp": None, "source": None}

    camp_alain_color = chess.WHITE if camp_alain == "blancs" else chess.BLACK
    oriente = 1 if board.turn == camp_alain_color else -1

    mate = info.get("mate")
    if mate is not None:
        resultat = "gagnant" if (mate * oriente) > 0 else "perdant"
        return {"type": TYPE_ESTIME, "resultat": resultat, "cp": None, "source": "stockfish"}

    cp = info.get("cp")
    if cp is None:
        return {"type": TYPE_INCONNU, "resultat": None, "cp": None, "source": None}
    cp_alain = cp * oriente
    if abs(cp_alain) < config.FINALE_IMPORT_SEUIL_NULLE_CP:
        resultat = "equilibre"
    else:
        resultat = "gagnant" if cp_alain > 0 else "perdant"
    return {"type": TYPE_ESTIME, "resultat": resultat, "cp": cp_alain, "source": "stockfish"}

"""
nicsoft/engine/position_editor.py — NicLink
Validation d'une position composée à la main (éditeur de position,
issue #401) — commun au laboratoire et à la retranscription.

Règles vérifiées par validate_position() :
  - FEN bien formé (chess.Board() ne lève pas d'exception)
  - un seul roi de chaque couleur
  - rois non adjacents
  - pas de pion sur la 1re ni la 8e rangée
  - le camp SANS le trait n'est pas en échec (position légale)

Ne vérifie PAS la légalité "jouable" au sens strict (ex. nombre de pièces
excessif, promotions multiples) — seulement les règles explicitement
demandées par #401.
"""

import chess

# Positions de finale prêtes à l'emploi, proposées par l'éditeur de
# position. Chaque entrée a été validée avec validate_position() ci-dessous
# au moment de l'écriture (voir nicsoft/tests/test_issue401_position_editor.py).
FINALE_PRESETS: dict[str, str] = {
    "dame_roi_vs_dame": "4k3/8/8/3q4/8/8/3Q4/4K3 w - - 0 1",
    "roi_tour_vs_roi":  "4k3/8/8/8/8/8/8/3RK3 w - - 0 1",
    "roi_pion_vs_roi":  "4k3/8/8/8/4P3/8/8/4K3 w - - 0 1",
}


def validate_position(fen: str) -> tuple[bool, str | None, dict]:
    """Valide une position proposée par l'éditeur.

    Retourne (ok, message_key, vars) :
      - ok=True                               → position valide
      - ok=False, message_key="position_editor.err_xxx" → clé i18n de l'erreur
    """
    if not fen or not isinstance(fen, str):
        return False, "position_editor.err_fen_invalide", {}

    try:
        board = chess.Board(fen)
    except ValueError:
        return False, "position_editor.err_fen_invalide", {}

    piece_map = board.piece_map()

    n_white_king = sum(
        1 for p in piece_map.values() if p.piece_type == chess.KING and p.color == chess.WHITE
    )
    n_black_king = sum(
        1 for p in piece_map.values() if p.piece_type == chess.KING and p.color == chess.BLACK
    )
    if n_white_king != 1 or n_black_king != 1:
        return False, "position_editor.err_rois", {}

    white_king_sq = board.king(chess.WHITE)
    black_king_sq = board.king(chess.BLACK)
    if chess.square_distance(white_king_sq, black_king_sq) <= 1:
        return False, "position_editor.err_rois_adjacents", {}

    for sq, piece in piece_map.items():
        if piece.piece_type == chess.PAWN:
            rank = chess.square_rank(sq)
            if rank == 0 or rank == 7:
                return False, "position_editor.err_pion_bord", {}

    # Le camp SANS le trait ne doit pas être en échec (sinon la position
    # vient de la position précédente — illégale).
    opponent_board = board.copy()
    opponent_board.turn = not board.turn
    if opponent_board.is_check():
        return False, "position_editor.err_echec_adversaire", {}

    return True, None, {}

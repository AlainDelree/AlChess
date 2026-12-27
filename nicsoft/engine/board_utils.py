"""
board_utils.py — NicLink
Utilitaires partagés liés au plateau physique.
"""

import chess
import time
import logging

logger = logging.getLogger(__name__)

INITIAL_FEN = chess.Board().board_fen()


def san_ep(board: chess.Board, move: chess.Move) -> str:
    """Retourne la notation SAN du coup, avec ' e.p.' si prise en passant."""
    s = board.san(move)
    if board.is_en_passant(move):
        s += " e.p."
    return s


_SUFFIXE_EP = " e.p."


def san_sans_ep(san: str) -> str:
    """Retire le suffixe ' e.p.' ajouté par san_ep() ci-dessus — nécessaire
    avant tout nouvel appel à board.parse_san()/Board.parse_san(), qui ne
    reconnaît pas cette marque (python-chess n'écrit jamais 'e.p.' dans une
    SAN) : un coup de prise en passant obtenu via san_ep() ne peut sinon
    plus être reparsé, voir docs/contexte/finales.md (issue #526)."""
    return san[: -len(_SUFFIXE_EP)] if san.endswith(_SUFFIXE_EP) else san


def pgn_valeur_entete(valeur: str) -> str:
    """Nettoie un texte quelconque (titre fourni par Alain ou lu dans un
    fichier) avant de l'utiliser comme VALEUR d'une étiquette PGN
    (`[Clé "valeur"]`) : python-chess (chess.pgn.StringExporter) écrit cette
    valeur telle quelle entre guillemets, sans jamais échapper un guillemet
    interne — un titre contenant lui-même un guillemet produit alors une
    étiquette PGN mal formée au sens strict (issue #526). Retire les
    guillemets et les retours à la ligne (une étiquette PGN tient toujours
    sur une seule ligne) ; ne touche à rien d'autre (accents, ponctuation
    normale conservés)."""
    return valeur.replace('"', "").replace("\n", " ").replace("\r", " ")


def pgn_move_number(half_moves: int) -> int:
    """Numéro de coup selon la convention PGN (une paire blanc+noir = un coup).
    `half_moves` est le nombre de demi-coups déjà joués (len(board.move_stack)) :
    le coup en cours est celui que les blancs commencent ou que les noirs
    doivent répondre. Ex. 24 ou 25 demi-coups -> coup 13."""
    return half_moves // 2 + 1


def pgn_moves_played(half_moves: int) -> int:
    """Nombre de coups complets joués selon la convention PGN. Pour un nombre
    impair de demi-coups (coup commencé mais pas encore répondu), compte ce
    coup comme joué. Ex. 4 demi-coups -> 2 coups ; 5 demi-coups -> 3 coups."""
    return (half_moves + 1) // 2


def analyser_position_illegale(board: chess.Board, fen_physique: str) -> dict:
    """
    Analyse pourquoi une position physique est illégale par rapport à board.
    Retourne un dict {message, message_key, vars?} compatible avec _i18nMsg().
    """
    def _err(msg, key, vars=None):
        e = {"message": msg, "message_key": key}
        if vars:
            e["vars"] = vars
        return e

    try:
        hw_board = chess.Board(fen_physique + " w - - 0 1")
    except Exception as e:
        logger.warning(f"analyser_position_illegale: FEN physique invalide ({fen_physique!r}) : {e}")
        return _err("⚠ Position illégale — remettez les pièces à leur place.",
                    "game.illegal.position_illegale")

    diff_squares = []
    for sq in chess.SQUARES:
        if board.piece_at(sq) != hw_board.piece_at(sq):
            diff_squares.append(sq)

    if board.is_check():
        return _err("⚠ Vous êtes en échec — parez l'échec avant de jouer.",
                    "game.illegal.roi_en_echec")

    if len(diff_squares) > 4:
        return _err("⚠ Plusieurs pièces déplacées — remettez l'échiquier en ordre.",
                    "game.illegal.plusieurs_pieces")

    if len(diff_squares) >= 2:
        moved_from = [sq for sq in diff_squares
                      if board.piece_at(sq) is not None
                      and hw_board.piece_at(sq) != board.piece_at(sq)]
        moved_to   = [sq for sq in diff_squares
                      if hw_board.piece_at(sq) is not None
                      and hw_board.piece_at(sq) != board.piece_at(sq)]

        if moved_from and moved_to:
            sq_from = moved_from[0]
            sq_to   = moved_to[0]
            piece   = board.piece_at(sq_from)

            if piece:
                try:
                    move = chess.Move(sq_from, sq_to)
                    if move in board.pseudo_legal_moves and move not in board.legal_moves:
                        return _err("⚠ Ce coup met votre roi en échec — pièce clouée.",
                                    "game.illegal.piece_clouee")
                    elif move not in board.pseudo_legal_moves:
                        _piece_keys = {
                            chess.PAWN: "piece.pawn", chess.KNIGHT: "piece.knight",
                            chess.BISHOP: "piece.bishop", chess.ROOK: "piece.rook",
                            chess.QUEEN: "piece.queen", chess.KING: "piece.king",
                        }
                        _piece_fr = {
                            chess.PAWN: "Le pion", chess.KNIGHT: "Le cavalier",
                            chess.BISHOP: "Le fou", chess.ROOK: "La tour",
                            chess.QUEEN: "La dame", chess.KING: "Le roi",
                        }
                        pk = _piece_keys.get(piece.piece_type, "piece.pawn")
                        pn = _piece_fr.get(piece.piece_type, "Cette pièce")
                        return _err(f"⚠ {pn} ne peut pas aller là.",
                                    "game.illegal.piece_ne_peut_pas",
                                    {"piece_key": pk})
                except Exception as e:
                    logger.warning(f"analyser_position_illegale: détection pièce clouée échouée : {e}")

    return _err("⚠ Coup illégal — remettez la pièce à sa place.",
                "game.illegal.coup_illegal")


def wait_for_initial_position(nl_inst, timeout: float = 10.0) -> None:
    """
    Bloque jusqu'a ce que le plateau physique soit en position initiale.
    Lève ConnectionError si le plateau ne répond pas après timeout secondes.
    """
    first_check = True
    last_message_time = 0.0
    consecutive_errors = 0
    t_start = time.time()

    while True:
        try:
            raw_fen = nl_inst.get_fen()
            consecutive_errors = 0
        except Exception as e:
            consecutive_errors += 1
            if consecutive_errors >= 5 or (time.time() - t_start) >= timeout:
                raise ConnectionError(
                    "Échiquier non détecté. Vérifiez l'USB et que le plateau est allumé."
                )
            time.sleep(0.2)
            continue

        board_fen = raw_fen.strip().split()[0] if raw_fen else ""

        if not board_fen:
            consecutive_errors += 1
            if consecutive_errors >= 5 or (time.time() - t_start) >= timeout:
                raise ConnectionError(
                    "Échiquier non détecté. Vérifiez l'USB et que le plateau est allumé."
                )
            time.sleep(0.2)
            continue

        if board_fen == INITIAL_FEN:
            nl_inst.turn_off_all_leds()
            if not first_check:
                print("Plateau pret. Demarrage de la partie.")
            return

        if first_check:
            first_check = False
            print()
            print("⚠  Le plateau n'est pas en position initiale.")
            print("   Rangez toutes les pieces, la partie demarrera automatiquement.")
            try:
                nl_inst.signal_lights(1)
            except AttributeError:
                pass  # signal LED cosmétique — échec sans conséquence fonctionnelle
            last_message_time = time.time()
        elif time.time() - last_message_time >= 3.0:
            print("   En attente de la position initiale...")
            last_message_time = time.time()

        time.sleep(0.3)

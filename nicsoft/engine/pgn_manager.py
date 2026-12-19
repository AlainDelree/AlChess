"""
pgn_manager.py — NicLink
Gestion des fichiers PGN.

Nouvelle logique de sauvegarde :
- Pendant la partie : fichier temporaire dans ~/NicLink/games/tmp/
- En fin de partie  : demande si on veut sauvegarder
  - oui -> choix du type, copie dans l'arborescence finale, suppression du tmp
  - non -> suppression du tmp

Arborescence finale :
  ~/NicLink/games/
    humaine/
      serieuse/    2026-03-22_Alain_vs_Jessica_01.pgn
      pedagogique/
      amusement/
    stockfish/
      serieuse/
      pedagogique/
      amusement/
"""

import datetime
import os
import shutil
import chess
import chess.pgn
from nicsoft.config import GAMES_DIR
from nicsoft.engine.move_quality import REVIEW_PASS2_SEUIL_CP


# ──────────────────────────────────────────────
# Chemin temporaire
# ──────────────────────────────────────────────

TMP_DIR = str(GAMES_DIR / "tmp")

GAME_TYPES = {
    "1": "Serious",
    "2": "Pedagogical",
    "3": "Casual",
}


def build_tmp_path() -> str:
    """Cree un chemin de fichier temporaire pour la partie en cours."""
    os.makedirs(TMP_DIR, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    return os.path.join(TMP_DIR, f"partie_en_cours_{timestamp}.pgn")


def build_final_path(mode: str, game_type: str, white: str, black: str) -> str:
    """
    Construit le chemin final avec nom lisible et increment.

    mode      : "Human" ou "Stockfish"
    game_type : "Serious", "Pedagogical", "Casual"
    white/black : noms des joueurs

    Resultat : ~/NicLink/games/Human/Serious/2026-03-22_Alain_vs_Jessica_01.pgn
    """
    base = str(GAMES_DIR / mode / game_type)
    os.makedirs(base, exist_ok=True)

    date_str = datetime.datetime.now().strftime("%Y-%m-%d")

    # Nettoyer les noms pour le nom de fichier
    def clean(name):
        return "".join(c for c in name if c.isalnum() or c in "-_").strip()

    w = clean(white) or "White"
    b = clean(black) or "Black"
    prefix = f"{date_str}_{w}_vs_{b}"

    # Trouver le prochain increment disponible
    n = 1
    while True:
        filename = f"{prefix}_{n:02d}.pgn"
        path = os.path.join(base, filename)
        if not os.path.exists(path):
            return path
        n += 1


def ask_save_pgn(mode: str, white: str, black: str, default_game_type: str = "Serious") -> tuple:
    """
    Pose les questions de fin de partie et retourne (sauvegarder, game_type, final_path).

    Retourne :
      (True,  game_type, final_path) si on sauvegarde
      (False, None,      None)       si on ne sauvegarde pas
    """
    print()
    print("─" * 40)

    try:
        answer = input("  Sauvegarder la partie ? (o/n) : ").strip().lower()
    except (KeyboardInterrupt, EOFError):
        return False, None, None  # saisie interactive interrompue par l'utilisateur — comportement voulu

    if answer != "o":
        return False, None, None

    # Trouver la cle par defaut
    default_key = next((k for k, v in GAME_TYPES.items() if v == default_game_type), "1")

    print()
    print("  Type de partie :")
    for k, v in GAME_TYPES.items():
        marker = " (defaut)" if k == default_key else ""
        print(f"    {k}. {v}{marker}")

    try:
        raw = input(f"  Choix [1-3, Entree = {default_key}] : ").strip()
    except (KeyboardInterrupt, EOFError):
        raw = ""  # saisie interactive interrompue par l'utilisateur — comportement voulu

    game_type = GAME_TYPES.get(raw, GAME_TYPES.get(default_key, "Serious"))
    final_path = build_final_path(mode, game_type, white, black)

    return True, game_type, final_path


def finalize_pgn(tmp_path: str, save: bool, final_path: str = None) -> str | None:
    """
    Finalise le PGN en fin de partie.

    save=True  -> copie tmp vers final_path, supprime tmp, retourne final_path
    save=False -> supprime tmp, retourne None
    """
    if not tmp_path or not os.path.exists(tmp_path):
        return None

    if save and final_path:
        os.makedirs(os.path.dirname(final_path), exist_ok=True)
        shutil.copy2(tmp_path, final_path)
        os.remove(tmp_path)
        print(f"  Partie sauvegardee : {final_path}")
        return final_path
    else:
        os.remove(tmp_path)
        print("  Partie non sauvegardee.")
        return None


# ──────────────────────────────────────────────
# Fonctions de construction PGN
# ──────────────────────────────────────────────

def build_game_from_moves(headers=None, moves=None, comments=None, start_fen=None):
    """
    Construit un objet chess.pgn.Game à partir d'une liste de coups.
    Sans vérification de légalité — les coups viennent du game_board
    déjà validé par python-chess.

    start_fen absent/position initiale -> comportement inchangé (pas
    d'en-têtes SetUp/FEN). Sinon, Game.setup() les pose et numérote les
    coups depuis le trait/numéro du FEN (issue #401).
    """
    game = chess.pgn.Game()
    start_board = chess.Board(start_fen) if start_fen else chess.Board()
    game.setup(start_board)

    if headers:
        for key, value in headers.items():
            if value is not None:
                game.headers[key] = str(value)

    node = game
    board = start_board.copy()
    moves = moves or []
    comments = comments or []

    for idx, move in enumerate(moves):
        if isinstance(move, str):
            move = chess.Move.from_uci(move)
        node = node.add_variation(move)
        board.push(move)
        if idx < len(comments) and comments[idx]:
            node.comment = str(comments[idx])

    return game


def game_to_pgn_string(game) -> str:
    """Sérialise un chess.pgn.Game en texte PGN (sans l'écrire sur disque)."""
    import io
    buf = io.StringIO()
    print(game, file=buf)
    return buf.getvalue()


def save_game(game, output_path):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        exporter = chess.pgn.FileExporter(f)
        game.accept(exporter)
    return output_path


def build_and_save_pgn(headers=None, moves=None, comments=None,
                       base_dir=None, mode="human", prefix="game",
                       output_path=None, start_fen=None):
    """
    Construit et sauvegarde un PGN.
    Rapide : pas de vérification de légalité, les coups viennent
    directement du game_board validé par python-chess.

    start_fen (issue #436, point 2) : transmis tel quel à
    build_game_from_moves (absent/position initiale -> comportement
    inchangé) — pour qu'une partie commencée depuis une position
    personnalisée (ex. Lichess, variante "fromPosition") s'enregistre avec
    les en-têtes SetUp/FEN voulus, jamais une position standard supposée.
    """
    game = build_game_from_moves(headers=headers, moves=moves, comments=comments, start_fen=start_fen)

    if output_path is None:
        # Fallback legacy
        root = base_dir or str(GAMES_DIR)
        output_dir = os.path.join(root, mode)
        os.makedirs(output_dir, exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        output_path = os.path.join(output_dir, f"{prefix}_{ts}.pgn")

    return save_game(game, output_path)


# ──────────────────────────────────────────────
# Issue #424 : PGN annoté de l'écran d'analyse (format Lichess)
# ──────────────────────────────────────────────

# Nombre maximum de demi-coups par variante (coup fautif inclus) et de
# variantes par coup fautif — mêmes valeurs que l'énoncé de l'issue #424.
MAX_VARIATION_HALF_MOVES = 8
MAX_VARIATIONS = 3


def _format_eval_tag(eval_cp: int | None, eval_mate: int | None) -> str | None:
    """« [%eval x.xx] »/« [%eval #n] » (convention Lichess, point de vue
    des Blancs) — None si aucune évaluation connue (jamais devinée)."""
    if eval_mate is not None:
        return f"#{eval_mate}"
    if eval_cp is None:
        return None
    return f"{eval_cp / 100:.2f}"


def _build_move_comment(eval_cp: int | None, eval_mate: int | None,
                        clk: str | None, quality_text: str | None,
                        arbiter_text: str | None = None) -> str:
    """Un seul commentaire par coup, ordre [%eval ...] puis [%clk ...] puis
    le texte de qualité existant puis, en dernier, le texte éventuel de
    minutes ajoutées par un arbitre (issue #434, point 2 — déjà mis en
    forme par format_arbiter_note(), nicsoft/modes/retranscription/
    retranscription.py, jamais de parenthèses) — chaque étiquette absente
    est omise (jamais devinée), voir docs/contexte/analyse_post_partie.md."""
    parts = []
    eval_text = _format_eval_tag(eval_cp, eval_mate)
    if eval_text is not None:
        parts.append(f"[%eval {eval_text}]")
    if clk:
        parts.append(f"[%clk {clk}]")
    if quality_text:
        parts.append(quality_text)
    if arbiter_text:
        parts.append(arbiter_text)
    return " ".join(parts)


def _add_fautif_variations(parent_node, fen_avant: str, played_uci: str,
                           lines: list[dict] | None) -> None:
    """Ajoute au nœud PARENT (position avant le coup fautif) jusqu'à
    `MAX_VARIATIONS` variantes PGN alternatives au coup joué — le coup joué
    n'y est jamais répété. Chaque variante : son premier coup commenté avec
    son « [%eval ...] » (point de vue Blancs), puis la continuation du
    moteur jusqu'à `MAX_VARIATION_HALF_MOVES` demi-coups au total."""
    if not lines or not fen_avant:
        return
    try:
        board_avant = chess.Board(fen_avant)
    except ValueError:
        return
    mover_is_white = board_avant.turn == chess.WHITE
    added = 0
    for line in lines:
        if added >= MAX_VARIATIONS:
            break
        alt_uci = line.get("move")
        if not alt_uci or alt_uci == played_uci:
            continue
        try:
            alt_move = chess.Move.from_uci(alt_uci)
            if alt_move not in board_avant.legal_moves:
                continue
        except ValueError:
            continue

        alt_node = parent_node.add_variation(alt_move)
        cp, mate = line.get("cp"), line.get("mate")
        cp_white   = cp   if (cp   is None or mover_is_white) else -cp
        mate_white = mate if (mate is None or mover_is_white) else -mate
        eval_text = _format_eval_tag(cp_white, mate_white)
        if eval_text is not None:
            alt_node.comment = f"[%eval {eval_text}]"

        board = board_avant.copy()
        board.push(alt_move)
        cur = alt_node
        pv = line.get("pv") or [alt_uci]
        for uci2 in pv[1:MAX_VARIATION_HALF_MOVES]:
            try:
                move2 = chess.Move.from_uci(uci2)
                if move2 not in board.legal_moves:
                    break
            except ValueError:
                break
            cur = cur.add_variation(move2)
            board.push(move2)
        added += 1


def build_review_pgn(headers: dict, moves: list[dict], result: str,
                     start_fen: str | None = None) -> str:
    """
    Construit le PGN annoté de l'écran d'analyse téléchargé par
    `telechargerPgn()` (app.js) — issue #424 : évaluations « [%eval ...] »,
    horloges connues « [%clk ...] » et, pour chaque coup fautif (perte >=
    REVIEW_PASS2_SEUIL_CP pour le joueur qui l'a joué), les 3 meilleures
    variantes de la position AVANT ce coup, en variantes PGN standard.
    Toujours construit avec chess.pgn (jamais de texte PGN assemblé à la
    main) : le fichier se relit garanti sans erreur avec node.eval()/
    node.clock()/node.variations.

    headers : en-têtes PGN connus (Event/Site/Date/TimeControl/WhiteElo/
      BlackElo) — White/Black ajoutés séparément, jamais inventés.
    moves   : liste ordonnée des coups joués :
      {"uci": str,
       "eval_cp": int | None, "eval_mate": int | None,  # APRÈS ce coup, POV Blancs
       "clk": str | None,                                # "H:MM:SS" ou None
       "quality_text": str | None,                       # "?! 120cp" ou None
       "delta_cp": int | None,                           # perte du joueur qui a joué
       "fen_avant_coup": str | None,
       "lines": list[dict] | None,                       # brut de get_multipv()
       "arbiter_text": str | None}                       # "Arbitre +N min Camp" ou None (#434)
    result : "1-0" / "0-1" / "1/2-1/2" / "*"
    """
    game = chess.pgn.Game()
    start_board = chess.Board(start_fen) if start_fen else chess.Board()
    game.setup(start_board)
    for key, value in (headers or {}).items():
        if value:
            game.headers[key] = str(value)
    game.headers["Result"] = result or "*"

    node = game
    for mv in moves or []:
        try:
            move = chess.Move.from_uci(mv["uci"])
        except (KeyError, ValueError):
            continue
        parent = node
        node = parent.add_variation(move)

        comment = _build_move_comment(
            mv.get("eval_cp"), mv.get("eval_mate"),
            mv.get("clk"), mv.get("quality_text"), mv.get("arbiter_text"),
        )
        if comment:
            node.comment = comment

        delta_cp = mv.get("delta_cp")
        if delta_cp is not None and delta_cp >= REVIEW_PASS2_SEUIL_CP:
            _add_fautif_variations(parent, mv.get("fen_avant_coup"), mv["uci"], mv.get("lines"))

    return game_to_pgn_string(game)

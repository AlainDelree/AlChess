"""
nicsoft/retranscription/__main__.py — NicLink
Module de retranscription PGN.
Extrait de nicsoft/web/__main__.py pour une meilleure organisation.

Deux modes :
- "partie"   : retranscription d'une partie de club → ~/NicLink/games/Retranscription/
- "exercice" : création d'une ligne personnelle     → ~/NicLink/data/mes_lignes/<nom>/
"""

import chess
from nicsoft.utils.debug import DEBUG_MODE
from nicsoft.engine.board_utils import san_ep
import json
import logging
import pathlib
import re
from nicsoft.config import APP_DIR, DATA_DIR, GAMES_DIR as _GAMES_DIR

logger = logging.getLogger("NL retranscription")

# ── Chemins ───────────────────────────────────────────────────────────────────

SAVE_PATH  = DATA_DIR / "retranscription_en_cours.json"
GAMES_DIR  = _GAMES_DIR / "Transcription"
LIGNES_DIR = DATA_DIR / "mes_lignes"


# ── Helpers ───────────────────────────────────────────────────────────────────

def _safe(s: str) -> str:
    return re.sub(r'[^a-zA-Z0-9_-]', '_', s).strip('_')


# Caractères interdits dans un nom de fichier (union Windows/Linux) — à
# l'inverse de _safe() ci-dessus (utilisé pour le nom AUTOMATIQUE déduit des
# noms/événement), celui-ci ne touche PAS aux accents ni aux espaces usuels :
# il sert au nom CHOISI par l'utilisateur à l'écran de fin (issue #408).
_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _sanitize_filename(name: str) -> str:
    """Nettoie un nom de fichier saisi par l'utilisateur : retire les
    caractères interdits par le système de fichiers, sans toucher aux
    accents ni aux espaces usuels."""
    cleaned = _INVALID_FILENAME_CHARS.sub('', name or '')
    return cleaned.strip().strip('. ')


def _display_dir(filepath) -> str:
    """Dossier d'un fichier sauvegardé, lisible pour l'écran de fin (issue
    #406) : relatif à APP_DIR (ex. "games/Transcription"), jamais le chemin
    absolu complet — celui-ci reste disponible tel quel (infobulle/copie)."""
    try:
        return str(pathlib.Path(filepath).parent.relative_to(APP_DIR))
    except ValueError:
        return str(pathlib.Path(filepath).parent)


def _next_filepath(directory: pathlib.Path, base: str) -> pathlib.Path:
    """Retourne le prochain chemin disponible : base_1.pgn, base_2.pgn..."""
    directory.mkdir(parents=True, exist_ok=True)
    i = 1
    while True:
        path = directory / f"{base}_{i}.pgn"
        if not path.exists():
            return path
        i += 1


def rename_file(old_path: str, new_name: str) -> dict:
    """Renomme le fichier PGN d'une retranscription vers un nom choisi par
    l'utilisateur à l'écran de fin (issue #408). Ne touche jamais au
    contenu, seulement au nom du fichier déjà écrit sur disque par
    export_partie/export_exercice.

    old_path DOIT rester dans GAMES_DIR (jamais un chemin arbitraire fourni
    par le client) — contrôle de sécurité minimal avant toute opération sur
    le système de fichiers. Retourne un dict {"ok": True, "path", "fname",
    "dir_display", "renamed_suffix"} ou {"ok": False, "error": <code>}.
    """
    try:
        old = pathlib.Path(old_path).resolve()
        games_dir = GAMES_DIR.resolve()
    except OSError:
        return {"ok": False, "error": "invalid_path"}
    if old != games_dir and games_dir not in old.parents:
        return {"ok": False, "error": "invalid_path"}
    if not old.is_file():
        return {"ok": False, "error": "source_missing"}

    cleaned = _sanitize_filename(new_name)
    if not cleaned:
        return {"ok": False, "error": "empty_name"}
    if not cleaned.lower().endswith(".pgn"):
        cleaned += ".pgn"

    target = old.parent / cleaned
    if target == old:
        return {"ok": True, "path": str(old), "fname": old.name,
                "dir_display": _display_dir(str(old)), "renamed_suffix": False}

    renamed_suffix = False
    if target.exists():
        stem = cleaned[:-len(".pgn")]
        i = 2
        while True:
            candidate = old.parent / f"{stem}_{i}.pgn"
            if not candidate.exists():
                target = candidate
                renamed_suffix = True
                break
            i += 1

    old.rename(target)
    return {"ok": True, "path": str(target), "fname": target.name,
            "dir_display": _display_dir(str(target)), "renamed_suffix": renamed_suffix}


def _build_pgn(moves_uci: list, headers: dict, start_fen: str | None = None,
               clocks: list | None = None) -> str:
    """Construit le contenu PGN depuis une liste de coups UCI.

    start_fen absent/position initiale -> comportement inchangé (pas
    d'en-têtes SetUp/FEN). Sinon, chess.pgn.Game.setup() pose SetUp+FEN et
    numérote les coups depuis le trait/numéro du FEN (issue #401, point 2).

    clocks (issue #424, point 2) : table optionnelle de temps par coup
    (même longueur/ordre que moves_uci, chaque élément "H:MM:SS" ou None) —
    aucune saisie ne l'alimente encore (écran de retranscription sans
    horloge), simple provision pour qu'une horloge par coup, une fois
    saisie par une future issue, soit écrite en "[%clk ...]" sans autre
    changement ici ; absente ou plus courte que moves_uci -> aucune
    horloge écrite (jamais devinée/répartie)."""
    import chess.pgn as _pgn
    import io
    game = _pgn.Game()
    start_board = chess.Board(start_fen) if start_fen else chess.Board()
    game.setup(start_board)
    for k, v in headers.items():
        game.headers[k] = v
    node = game
    b = start_board.copy()
    for idx, uci in enumerate(moves_uci):
        move = chess.Move.from_uci(uci)
        node = node.add_variation(move)
        clk = clocks[idx] if clocks and idx < len(clocks) else None
        if clk:
            node.comment = f"[%clk {clk}]"
        b.push(move)
    buf = io.StringIO()
    print(game, file=buf)
    return buf.getvalue()


def preview_path_partie(white: str, black: str, event: str) -> str:
    """Retourne le chemin qui serait utilisé pour sauvegarder, sans écrire."""
    GAMES_DIR.mkdir(parents=True, exist_ok=True)
    base = _safe(event) if event and event != "?" else _safe(f"{white}_vs_{black}")
    if not base:
        base = "Partie"
    return str(_next_filepath(GAMES_DIR, base))


def preview_path_exercice(nom: str) -> str:
    """Retourne le chemin qui serait utilisé pour l'exercice, sans écrire."""
    safe_nom = _safe(nom) if nom else "Exercice"
    dest_dir = LIGNES_DIR / safe_nom
    dest_dir.mkdir(parents=True, exist_ok=True)
    return str(_next_filepath(dest_dir, safe_nom))


def export_partie(moves_uci: list, white: str, black: str,
                  date: str, event: str, result: str,
                  start_fen: str | None = None,
                  clocks: list | None = None) -> str:
    """Sauvegarde une partie de club. Retourne le chemin du fichier.

    clocks : voir `_build_pgn` — provision issue #424, point 2."""
    GAMES_DIR.mkdir(parents=True, exist_ok=True)
    base = _safe(event) if event and event != "?" else _safe(f"{white}_vs_{black}")
    if not base:
        base = "Partie"
    filepath = _next_filepath(GAMES_DIR, base)
    headers = {
        "Event":  event  or "?",
        "Date":   date   or "????.??.??",
        "White":  white,
        "Black":  black,
        "Result": result,
    }
    filepath.write_text(_build_pgn(moves_uci, headers, start_fen, clocks), encoding="utf-8")
    if DEBUG_MODE: print(f"[RETRANSCRIPTION] Partie sauvegardée : {filepath}")
    return str(filepath)


def export_exercice(moves_uci: list, nom: str,
                    camp_suggere: str, init_moves: list,
                    start_fen: str | None = None) -> str:
    """
    Sauvegarde une ligne personnelle dans mes_lignes/<nom>/.
    Retourne le chemin du fichier.
    """
    safe_nom = _safe(nom) if nom else "Exercice"
    dest_dir = LIGNES_DIR / safe_nom
    dest_dir.mkdir(parents=True, exist_ok=True)
    filepath = _next_filepath(dest_dir, safe_nom)
    init_str = " ".join(init_moves) if init_moves else ""
    headers = {
        "Event":        nom or "Exercice",
        "CampSuggere":  camp_suggere or "white",
    }
    if init_str:
        headers["InitMoves"] = init_str
    pgn = _build_pgn(moves_uci, headers, start_fen)
    filepath.write_text(pgn, encoding="utf-8")
    if DEBUG_MODE: print(f"[RETRANSCRIPTION] Exercice sauvegardé : {filepath}")
    return str(filepath)


def save_session(moves_uci: list, config: dict) -> None:
    """Sauvegarde l'état courant pour reprise."""
    SAVE_PATH.parent.mkdir(parents=True, exist_ok=True)
    SAVE_PATH.write_text(
        json.dumps({**config, "moves": moves_uci}, ensure_ascii=False),
        encoding="utf-8"
    )


def load_session() -> dict | None:
    """Charge une session en cours. Retourne None si absente."""
    if not SAVE_PATH.exists():
        return None
    try:
        return json.loads(SAVE_PATH.read_text(encoding="utf-8"))
    except Exception as e:
        logger.warning(f"load_session : session sauvegardée illisible ({SAVE_PATH}), traitée comme absente : {e}")
        return None


def delete_session() -> None:
    """Supprime la sauvegarde temporaire."""
    if SAVE_PATH.exists():
        SAVE_PATH.unlink()


# ── Session principale ────────────────────────────────────────────────────────

def run_retranscription(config: dict,
                        send_event,
                        get_action,
                        set_virtual_board,
                        web_server) -> None:
    """
    Boucle principale de retranscription.
    Appelée depuis nicsoft/web/__main__.py dans un thread dédié.
    """
    from nicsoft.niclink.virtual_board import VirtualBoard
    import chess

    mode = config.get("mode", "partie")  # "partie" ou "exercice"

    # Champs communs
    white  = config.get("white", "Blancs")
    black  = config.get("black", "Noirs")
    date   = config.get("date", "")
    event  = config.get("event", "")
    result = config.get("result", "*")
    nom    = config.get("nom", "")
    camp   = config.get("camp_suggere", "white")
    # Position de départ (issue #401, point 2) : initiale (défaut, inchangé),
    # FEN collé, composée avec l'éditeur, ou lue sur l'échiquier physique —
    # le choix est déjà résolu en un FEN unique côté frontend/menu avant
    # d'arriver ici.
    start_fen = config.get("start_fen") or None

    # Reprendre une session en cours si demandé
    moves_uci = []
    if config.get("resume"):
        saved = load_session()
        if saved:
            white     = saved.get("white", white)
            black     = saved.get("black", black)
            date      = saved.get("date", date)
            event     = saved.get("event", event)
            result    = saved.get("result", result)
            nom       = saved.get("nom", nom)
            camp      = saved.get("camp_suggere", camp)
            mode      = saved.get("mode", mode)
            start_fen = saved.get("start_fen", start_fen)

    start_board = chess.Board(start_fen) if start_fen else chess.Board()
    board = start_board.copy()
    if config.get("resume") and saved:
        for uci in saved.get("moves", []):
            try:
                board.push_uci(uci)
                moves_uci.append(uci)
            except Exception as e:
                logger.warning(f"load_session : coup sauvegardé invalide ({uci}), reprise arrêtée après {len(moves_uci)} coups : {e}")
                break
        if DEBUG_MODE: print(f"[RETRANSCRIPTION] Session reprise — {len(moves_uci)} coups")

    vb = VirtualBoard()
    vb.game_board = board.copy()
    set_virtual_board(vb)

    def _save():
        save_session(moves_uci, {
            "mode": mode, "white": white, "black": black,
            "date": date, "event": event, "result": result,
            "nom": nom, "camp_suggere": camp, "start_fen": start_fen,
        })

    def _export(final_result, init_moves=None):
        if mode == "exercice":
            return export_exercice(moves_uci, nom, camp, init_moves or [], start_fen)
        else:
            # Issue #424, point 2 : table de temps par coup, seulement si
            # une future issue l'alimente un jour (`config["move_clocks"]`
            # n'existe encore dans aucune saisie de l'écran de
            # retranscription) — absente ici, donc aucune horloge écrite.
            return export_partie(moves_uci, white, black, date, event, final_result,
                                 start_fen, config.get("move_clocks"))

    # État initial → frontend — "fen" est la position de DÉPART (avant tout
    # coup, y compris ceux déjà rejoués par une reprise de session) : le
    # frontend l'utilise pour initialiser son propre chess.js avant de
    # rejouer "moves" dessus (numérotation cohérente avec le FEN, #401).
    web_server._app_state = "retrans_playing"
    send_event("app_state", {"state": "retrans_playing"})
    send_event("retranscription_init", {
        "mode": mode,
        "white": white, "black": black,
        "date": date, "event": event, "result": result,
        "nom": nom, "camp_suggere": camp,
        "moves": moves_uci,
        "fen": start_board.fen(),
    })

    # Boucle principale
    running = True
    while running:
        action = get_action(timeout=0.2)

        # Coups virtuels
        uci = vb._move_queue.get(timeout=0.0) if not vb._move_queue.empty() else None
        if uci:
            try:
                move = chess.Move.from_uci(uci)
                if move in board.legal_moves:
                    san = san_ep(board, move)
                    board.push(move)
                    vb.game_board = board.copy()
                    moves_uci.append(uci)
                    _save()
                    color = "white" if board.turn == chess.BLACK else "black"
                    send_event("retranscription_move", {
                        "uci": uci, "san": san, "color": color,
                        "fen": board.fen(),
                        "half_moves_played": len(moves_uci),
                        "moves_uci_line": " ".join(moves_uci),
                    })
                    if board.is_checkmate():
                        r = "0-1" if board.turn == chess.WHITE else "1-0"
                        send_event("retranscription_end", {"reason": "checkmate", "result": r})
                    elif board.is_stalemate():
                        send_event("retranscription_end", {"reason": "stalemate", "result": "1/2-1/2"})
                    elif board.is_insufficient_material():
                        send_event("retranscription_end", {"reason": "material", "result": "1/2-1/2"})
                else:
                    send_event("virtual_move_illegal", {"uci": uci})
            except Exception as e:
                logger.warning(f"run_retranscription : traitement du coup virtuel {uci} échoué : {e}")

        if action is None:
            continue

        atype = action.get("type", "")

        if atype == "retranscription_undo":
            if moves_uci:
                moves_uci.pop()
                board.pop()
                vb.game_board = board.copy()
                _save()
                send_event("retranscription_undo", {
                    "fen": board.fen(),
                    "moves_uci_line": " ".join(moves_uci),
                })

        elif atype == "retranscription_save_continue":
            final_result = action.get("result", "*")
            init_moves   = action.get("init_moves", [])
            filepath = _export(final_result, init_moves)
            send_event("retranscription_saved_continue", {
                "path": filepath, "result": final_result
            })
            # Garder la position — ne pas quitter

        elif atype == "retranscription_preview_path":
            if mode == "exercice":
                path = preview_path_exercice(nom)
            else:
                path = preview_path_partie(white, black, event)
            send_event("retranscription_path_preview", {"path": path})

        elif atype == "retranscription_end":
            final_result = action.get("result", result)
            reason       = action.get("reason")
            init_moves   = action.get("init_moves", [])
            filepath = _export(final_result, init_moves)
            delete_session()
            # Issue #406 : écran de fin (résultat, fichier créé, actions) au
            # lieu du retour direct au menu — le PGN envoyé est relu TEL
            # QUEL depuis le fichier qu'on vient d'écrire (jamais reconstruit
            # côté client), pour garantir une identité parfaite avec le
            # fichier réel quand "Ouvrir dans l'analyse" le recharge.
            pgn_text = pathlib.Path(filepath).read_text(encoding="utf-8")
            send_event("retranscription_saved", {
                "path": filepath, "result": final_result, "reason": reason,
                "pgn": pgn_text, "mode": mode,
                "fname": pathlib.Path(filepath).name,
                "dir_display": _display_dir(filepath),
                "white": white, "black": black, "date": date, "event": event,
                "nom": nom, "camp_suggere": camp,
            })
            running = False

        elif atype == "retrans_quit_no_save":
            # Quitter sans sauver — supprimer la session temporaire
            delete_session()
            running = False

        elif atype == "back_menu":
            _save()
            running = False

    set_virtual_board(None)
    web_server._app_state = "menu"
    send_event("app_state", {"state": "menu"})

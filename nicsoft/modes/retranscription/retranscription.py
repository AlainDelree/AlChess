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
from nicsoft.core.board_adapter import create_board
import json
import logging
import os
import pathlib
import queue
import re
import threading
import time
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


# ── Cadence / cotes / temps restants (issue #428) ──────────────────────────────
# Champs facultatifs du formulaire "Partie" : convertis en en-têtes PGN
# TimeControl/WhiteElo/BlackElo, jamais bloquants (une saisie illisible est
# simplement ignorée, avec un avertissement côté client — voir
# retranscription_init, clé "cadence_error").

_CADENCE_RE = re.compile(r'^\s*(\d+)\s*(?:min|m)?\s*(?:\+\s*(\d+))?\s*$', re.IGNORECASE)


def parse_cadence(raw: str) -> tuple[str | None, str | None]:
    """Convertit une cadence saisie en valeur d'en-tête PGN TimeControl
    ("base+incrément", toujours en secondes). Accepte le format PGN direct
    ("1800+0"), une durée en minutes ("30 min", "30m") ou un raccourci
    "minutes+incrément en secondes" ("30+0", "90+30") : la base est
    interprétée comme des minutes en dessous de 180 (aucune cadence de club
    n'a une base de quelques secondes), comme des secondes déjà au-dessus
    (ex. 1800+0 reste 1800+0). Retourne (valeur_pgn, None), (None, None) si
    `raw` est vide (facultatif, pas d'erreur), ou (None, "illisible") sinon
    — jamais bloquant, l'appelant se contente alors d'omettre l'en-tête."""
    if not raw or not raw.strip():
        return None, None
    m = _CADENCE_RE.match(raw)
    if not m:
        return None, "illisible"
    base = int(m.group(1))
    incr = int(m.group(2)) if m.group(2) else 0
    if base <= 0:
        return None, "illisible"
    base_seconds = base * 60 if base < 180 else base
    return f"{base_seconds}+{incr}", None


# ── Temps ajouté après un coup donné (issue #434, point 1) ─────────────────
# Champ facultatif supplémentaire, indépendant de la cadence ci-dessus :
# "coup après lequel du temps est ajouté" (typiquement 40, modifiable) et
# "minutes ajoutées" à ce moment-là. Les deux doivent être renseignés pour
# que la fonctionnalité s'applique (l'un sans l'autre est traité comme
# absent, jamais une moitié d'information écrite dans le PGN).

def parse_bonus_move(raw) -> tuple[int | None, str | None]:
    """Coup après lequel un temps additionnel est ajouté — entier positif,
    facultatif (None, None) si vide. Jamais bloquant : (None, "illisible")
    sinon, l'appelant se contente alors d'ignorer tout le bloc bonus."""
    raw = (raw or "").strip() if isinstance(raw, str) else raw
    if raw is None or raw == "":
        return None, None
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return None, "illisible"
    if n <= 0:
        return None, "illisible"
    return n, None


def parse_bonus_minutes(raw) -> tuple[int | None, str | None]:
    """Minutes ajoutées après le coup déclaré ci-dessus — même contrat que
    parse_bonus_move() ci-dessus."""
    return parse_bonus_move(raw)


def build_time_control(time_control: str | None, bonus_move: int | None,
                        bonus_minutes: int | None) -> str | None:
    """Combine la cadence simple (voir parse_cadence() ci-dessus) avec le
    temps ajouté après un coup donné (issue #434, point 1) en une étiquette
    PGN TimeControl à étapes : "<coup>/<base>:<bonus>[+<incrément>]" —
    syntaxe standard (grammaire PDN/PGN du tag TimeControl : jetons
    MOVES_SECONDS "coups/secondes", INCREMENTAL "secondes+incrément",
    étapes séparées par ":"), reprenant l'exemple officiel
    "40/7200:3600+60" (40 coups en 7200s, puis 3600s pour le reste, +60s
    d'incrément). L'incrément ne peut PAS se combiner avec une étape
    "coups/secondes" (le jeton MOVES_SECONDS est "[0-9]+/[0-9]+", sans
    "+") : il ne peut donc rester que sur l'étape finale — solution la
    plus simple et la plus compatible (c'est aussi la forme utilisée par
    des PGN de tournois réels), python-chess ne faisant de toute façon que
    stocker cette valeur telle quelle, sans la réinterpréter. time_control
    inchangé (simple "base+incrément") si le bonus n'est pas renseigné (les
    deux valeurs requises)."""
    if not time_control or bonus_move is None or bonus_minutes is None:
        return time_control
    try:
        base_seconds, incr = time_control.split("+")
    except ValueError:
        return time_control
    bonus_seconds = bonus_minutes * 60
    tail = f"{bonus_seconds}+{incr}" if incr and incr != "0" else f"{bonus_seconds}"
    return f"{bonus_move}/{base_seconds}:{tail}"


# ── Minutes ajoutées par un arbitre (issue #434, point 2) ──────────────────
# Le PGN n'a pas d'étiquette standard pour ça : notée dans le commentaire du
# coup concerné, en texte lisible, SANS AUCUNE PARENTHÈSE (une parenthèse y
# serait effacée comme une variante RAV au rechargement côté client, voir
# _stripPgnRavVariations() dans app.js). Format fixe (jamais traduit,
# contrairement aux textes d'écran) pour rester reconnu tel quel par
# _qualiteDeltaFromCommentText() (app.js) quelle que soit la langue de
# l'interface — même convention que qualiteAnnotation() ("mat perdu",
# "position déjà décidée"), jamais via t().
_ARBITER_COLOR_LABELS = {"white": "Blancs", "black": "Noirs"}


def format_arbiter_note(minutes: int, color: str) -> str:
    """Texte lisible noté dans le commentaire du coup concerné — ex.
    "Arbitre +5 min Noirs". Reconnu par la regex jumelle côté app.js
    (_ARBITER_NOTE_RE) : ne JAMAIS changer ce format sans adapter les deux
    côtés (sinon une partie déjà annotée ne serait plus reconnue au
    rechargement, et relancerait une réanalyse complète)."""
    label = _ARBITER_COLOR_LABELS.get(color, color)
    return f"Arbitre +{minutes} min {label}"


def _parse_elo(raw) -> str | None:
    """Cote (ELO) facultative : nombre entier positif, sinon ignorée
    silencieusement (en-tête WhiteElo/BlackElo simplement omis)."""
    if raw is None or raw == "":
        return None
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return None
    return str(n) if n > 0 else None


_CLOCK_RE = re.compile(r'^(\d+)[:.](\d{1,2})(?:[:.](\d{1,2}))?$')


def parse_clock_time(raw: str) -> tuple[str | None, str | None]:
    """Convertit un temps restant saisi en "H:MM:SS" (convention PGN
    [%clk ...], temps restant du joueur APRÈS le coup — convention
    Lichess). Formats acceptés : "H:MM:SS" ("1:12:30"), "MM:SS" ("12:30"),
    "MM.SS" (le point se lit comme ":" en 2 parties, "12.30"). Retourne
    (valeur, None), (None, None) si `raw` est vide (temps inconnu, rien à
    écrire — JAMAIS deviné), ou (None, "illisible"/"invalide") sinon :
    "illisible" si la syntaxe ne correspond à aucun format reconnu (inclut
    les valeurs négatives, qu'aucun des formats ci-dessus ne peut
    produire), "invalide" si les minutes ou secondes dépassent 59."""
    raw = (raw or "").strip()
    if not raw:
        return None, None
    m = _CLOCK_RE.match(raw)
    if not m:
        return None, "illisible"
    if m.group(3) is not None:
        h, mm, ss = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        h, mm, ss = 0, int(m.group(1)), int(m.group(2))
    if mm > 59 or ss > 59:
        return None, "invalide"
    return f"{h}:{mm:02d}:{ss:02d}", None


def _clock_to_seconds(formatted: str) -> int:
    """Convertit un temps au format "H:MM:SS" (déjà validé par
    parse_clock_time) en secondes totales."""
    h, mm, ss = formatted.split(":")
    return int(h) * 3600 + int(mm) * 60 + int(ss)


def clock_plausible(new_seconds: int, base_seconds: int, increment_seconds: int,
                     n_moves: int, bonus_seconds: int = 0) -> bool:
    """Règle de plausibilité d'une pendule saisie (issue #433), isolée et
    testable séparément : pour un joueur, une pendule ne peut dépasser
    `base_seconds` (sa pendule précédemment saisie, ou le temps initial de
    la cadence pour sa première pendule saisie) augmenté de l'incrément
    multiplié par le nombre de coups `n_moves` qu'il a joués depuis, et de
    `bonus_seconds` (issue #434 : temps ajouté après un coup donné et/ou
    par un arbitre, déjà agrégé par l'appelant — clock_warning() ci-dessous
    — jamais recalculé ici). Une pendule à 0 n'est jamais suspecte (fin de
    pendule)."""
    if new_seconds <= 0:
        return True
    return new_seconds <= base_seconds + increment_seconds * n_moves + bonus_seconds


def clock_warning(move_clocks: dict, idx: int, new_seconds: int,
                   initial_seconds: int | None, increment_seconds: int,
                   bonus_move: int | None = None, bonus_seconds: int = 0,
                   arbiter_additions: dict | None = None) -> bool:
    """True si la pendule `new_seconds` saisie au demi-coup `idx` (0 = 1er
    coup des Blancs) est à signaler (avertissement NON bloquant — la
    valeur reste de toute façon acceptée par l'appelant) au regard de
    clock_plausible() ci-dessus. `move_clocks` : pendules déjà saisies
    {str(idx): "H:MM:SS"}, SANS celle en cours de saisie. La "pendule
    précédente" du même joueur est la dernière saisie pour lui, même si
    des coups intermédiaires n'ont pas de pendule saisie (saisie éparse).
    Si aucune pendule précédente n'existe pour ce joueur ET que le temps
    initial de la cadence est inconnu, aucune base de comparaison : pas
    d'avertissement.

    bonus_move/bonus_seconds (issue #434, point 1) : temps ajouté une fois
    que le joueur a dépassé ce coup — ajouté au plafond UNE SEULE fois,
    seulement si ce franchissement a eu lieu entre la pendule précédente
    (ou le début de partie) et `idx` (jamais encore compté si la pendule
    précédente était déjà au-delà de ce coup, pour ne jamais compter deux
    fois le même bonus).

    arbiter_additions (issue #434, point 2) : {str(idx_coup): {"color":
    "white"/"black", "minutes": int}} — chaque ajout concernant CE joueur
    et survenu strictement après la pendule précédente (ou dès le début si
    aucune) et jusqu'à `idx` inclus s'ajoute lui aussi, une seule fois."""
    prev_idx = None
    for k in move_clocks:
        try:
            k_i = int(k)
        except ValueError:
            continue
        if k_i < idx and k_i % 2 == idx % 2 and (prev_idx is None or k_i > prev_idx):
            prev_idx = k_i
    if prev_idx is not None:
        base_seconds = _clock_to_seconds(move_clocks[str(prev_idx)])
        n_moves = (idx - prev_idx) // 2
    elif initial_seconds is not None:
        base_seconds = initial_seconds
        n_moves = idx // 2 + 1
    else:
        return False

    extra_seconds = 0
    prev_movenum = (prev_idx // 2 + 1) if prev_idx is not None else 0
    cur_movenum = idx // 2 + 1
    if bonus_move is not None and prev_movenum < bonus_move <= cur_movenum:
        extra_seconds += bonus_seconds
    if arbiter_additions:
        color = "white" if idx % 2 == 0 else "black"
        for k, addition in arbiter_additions.items():
            try:
                k_i = int(k)
            except (TypeError, ValueError):
                continue
            if prev_idx is not None and k_i <= prev_idx:
                continue
            if k_i > idx:
                continue
            if addition.get("color") == color:
                extra_seconds += int(addition.get("minutes", 0)) * 60

    return not clock_plausible(new_seconds, base_seconds, increment_seconds, n_moves, extra_seconds)


def _display_dir(filepath) -> str:
    """Dossier d'un fichier sauvegardé, lisible pour l'écran de fin (issue
    #406) : relatif à APP_DIR (ex. "games/Transcription"), jamais le chemin
    absolu complet — celui-ci reste disponible tel quel (infobulle/copie)."""
    try:
        return str(pathlib.Path(filepath).parent.relative_to(APP_DIR))
    except ValueError:
        return str(pathlib.Path(filepath).parent)


def _compute_castling_rights(placement: str) -> str:
    """Droits de roque déduits uniquement de la position du roi et de la
    tour sur leur case de départ (issue #523, point 1) : l'échiquier
    physique ne peut pas dire si une pièce a déjà bougé, donc chaque roque
    (K/Q/k/q) est autorisé séparément dès que le roi ET la tour concernée
    sont présents, de la bonne couleur, sur leur case de départ — sinon ce
    roque précis reste interdit (roi/tour absents, ou une pièce adverse sur
    la case de la tour). Retourne "-" si aucun des quatre roques n'est
    possible."""
    board = chess.Board(f"{placement} w - - 0 1")
    rights = ""
    if board.piece_at(chess.E1) == chess.Piece(chess.KING, chess.WHITE):
        if board.piece_at(chess.H1) == chess.Piece(chess.ROOK, chess.WHITE):
            rights += "K"
        if board.piece_at(chess.A1) == chess.Piece(chess.ROOK, chess.WHITE):
            rights += "Q"
    if board.piece_at(chess.E8) == chess.Piece(chess.KING, chess.BLACK):
        if board.piece_at(chess.H8) == chess.Piece(chess.ROOK, chess.BLACK):
            rights += "k"
        if board.piece_at(chess.A8) == chess.Piece(chess.ROOK, chess.BLACK):
            rights += "q"
    return rights or "-"


def read_physical_board_position(turn: str = "w") -> dict:
    """Lecture ponctuelle de la position physique — réutilisée par l'écran
    de configuration de la retranscription (nicsoft.web.alchess::
    _read_physical_fen_once) ET par le bouton "Position de l'échiquier
    physique" des Actions PENDANT une retranscription (issue #521, point 6) :
    mêmes contrôles et mêmes messages d'erreur dans les deux cas, voir
    validate_position ci-dessous. Centralisée ici (plutôt que dans
    alchess.py) car `modes/` ne doit jamais être importé par un module
    web, alors que l'inverse est permis (ARC-001) — alchess.py appelle
    cette fonction, jamais l'inverse.

    `turn` ("w"/"b") : trait à poser sur la position lue avant validation —
    seule différence entre les deux appelants : l'écran de configuration
    pose toujours "w" (limitation préexistante, hors périmètre ici) ; côté
    bouton en cours de partie, le trait est demandé explicitement à
    l'utilisateur puisque l'échiquier physique ne l'indique jamais.

    Droits de roque (issue #523, point 1) : déduits de la position du
    roi/de la tour sur leur case de départ, voir _compute_castling_rights()
    ci-dessus — jamais "-" par défaut comme avant #523 (qui interdisait
    systématiquement tout roque après une lecture physique).

    Lecture seule, ouverture/fermeture d'une connexion temporaire (jamais
    deux accès USB simultanés) — ne lève jamais d'exception : retourne
    {"ok": True, "fen": "<placement> <turn> <roques> - 0 1"} ou {"ok": False,
    "invalid": bool, "message_key": str|None, "vars": dict|None}."""
    if os.environ.get("ALCHESS_SKIP_BOARD") == "1":
        return {"ok": False}
    from nicsoft.niclink import hid_backend
    if not hid_backend.check_physically_present():
        return {"ok": False}
    nl = None
    try:
        nl = create_board(virtual=False, logger_name="NicLink_retrans_read")
        fen = ""
        for _ in range(20):
            fen = nl.current_fen
            if fen:
                break
            time.sleep(0.1)
        if not fen:
            return {"ok": False}
        placement = fen.strip().split()[0]
        castling = _compute_castling_rights(placement)
        full_fen = f"{placement} {turn} {castling} - 0 1"
        from nicsoft.engine.position_editor import validate_position
        ok, message_key, variables = validate_position(full_fen)
        if ok:
            return {"ok": True, "fen": full_fen}
        return {"ok": False, "invalid": True, "message_key": message_key, "vars": variables}
    except SystemExit as e:
        # NicLinkManager.__init__ (driver.py) appelle sys.exit() — pas une
        # exception normale — quand la connexion échoue ; SystemExit hérite
        # de BaseException, jamais intercepté par un simple `except Exception`.
        logger.info("read_physical_board_position : connexion impossible (%s)", e)
        return {"ok": False}
    except Exception as e:
        logger.info("read_physical_board_position : échec (%s)", e)
        return {"ok": False}
    finally:
        if nl is not None:
            try:
                nl.disconnect()
            except Exception as e:
                logger.debug(f"read_physical_board_position : déconnexion échouée : {e}")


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
               clocks: list | None = None, notes: list | None = None) -> str:
    """Construit le contenu PGN depuis une liste de coups UCI.

    start_fen absent/position initiale -> comportement inchangé (pas
    d'en-têtes SetUp/FEN). Sinon, chess.pgn.Game.setup() pose SetUp+FEN et
    numérote les coups depuis le trait/numéro du FEN (issue #401, point 2).

    clocks (issue #424, point 2) : table optionnelle de temps par coup
    (même longueur/ordre que moves_uci, chaque élément "H:MM:SS" ou None) —
    écrit en "[%clk ...]". notes (issue #434, point 2) : même forme, texte
    lisible déjà formaté (voir format_arbiter_note()) ou None — les deux
    partagent le même commentaire quand les deux sont présents sur un même
    coup (jamais deux blocs {}  séparés). Toute table absente ou plus
    courte que moves_uci -> rien d'écrit pour les coups au-delà (jamais
    deviné/réparti)."""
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
        note = notes[idx] if notes and idx < len(notes) else None
        parts = []
        if clk:
            parts.append(f"[%clk {clk}]")
        if note:
            parts.append(note)
        if parts:
            node.comment = " ".join(parts)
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
                  clocks: list | None = None,
                  time_control: str | None = None,
                  white_elo: str | None = None,
                  black_elo: str | None = None,
                  notes: list | None = None) -> str:
    """Sauvegarde une partie de club. Retourne le chemin du fichier.

    clocks/notes : voir `_build_pgn` — notes = minutes ajoutées par un
    arbitre (issue #434, point 2), déjà mises en forme par
    format_arbiter_note() côté appelant.
    time_control/white_elo/black_elo (issue #428, #434) : en-têtes
    TimeControl/WhiteElo/BlackElo, ajoutés seulement s'ils sont fournis
    (jamais devinés — voir parse_cadence()/build_time_control()/
    _parse_elo() côté appelant)."""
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
    if time_control:
        headers["TimeControl"] = time_control
    if white_elo:
        headers["WhiteElo"] = white_elo
    if black_elo:
        headers["BlackElo"] = black_elo
    filepath.write_text(_build_pgn(moves_uci, headers, start_fen, clocks, notes), encoding="utf-8")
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
    # Champs facultatifs (issue #428) : cadence (texte brut, converti par
    # parse_cadence() au moment de l'export) et cotes ELO des deux joueurs.
    cadence     = config.get("cadence", "")
    cote_blancs = config.get("cote_blancs")
    cote_noirs  = config.get("cote_noirs")
    # Temps ajouté après un coup donné (issue #434, point 1) : texte brut
    # lui aussi (convertis par parse_bonus_move()/parse_bonus_minutes() au
    # moment de l'export) — facultatif, indépendant de la cadence ci-dessus.
    bonus_move_raw    = config.get("bonus_move", "")
    bonus_minutes_raw = config.get("bonus_minutes", "")
    # Position de départ (issue #401, point 2) : initiale (défaut, inchangé),
    # FEN collé, composée avec l'éditeur, ou lue sur l'échiquier physique —
    # le choix est déjà résolu en un FEN unique côté frontend/menu avant
    # d'arriver ici.
    start_fen = config.get("start_fen") or None

    # Reprendre une session en cours si demandé
    moves_uci = []
    move_clocks = {}  # {str(index_demi_coup): "H:MM:SS"} — jamais deviné (issue #428, point 2)
    arbiter_additions = {}  # {str(idx): {"color": "white"/"black", "minutes": int}} (issue #434, point 2)
    if config.get("resume"):
        saved = load_session()
        if saved:
            white       = saved.get("white", white)
            black       = saved.get("black", black)
            date        = saved.get("date", date)
            event       = saved.get("event", event)
            result      = saved.get("result", result)
            nom         = saved.get("nom", nom)
            camp        = saved.get("camp_suggere", camp)
            mode        = saved.get("mode", mode)
            start_fen   = saved.get("start_fen", start_fen)
            cadence     = saved.get("cadence", cadence)
            cote_blancs = saved.get("cote_blancs", cote_blancs)
            cote_noirs  = saved.get("cote_noirs", cote_noirs)
            bonus_move_raw    = saved.get("bonus_move", bonus_move_raw)
            bonus_minutes_raw = saved.get("bonus_minutes", bonus_minutes_raw)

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
        # Temps restants/ajouts arbitre déjà saisis — ignore toute entrée
        # orpheline au-delà des coups effectivement rejoués (reprise
        # interrompue ci-dessus).
        move_clocks = {
            k: v for k, v in (saved.get("move_clocks") or {}).items()
            if k.isdigit() and int(k) < len(moves_uci)
        }
        arbiter_additions = {
            k: v for k, v in (saved.get("arbiter_additions") or {}).items()
            if k.isdigit() and int(k) < len(moves_uci)
        }

    time_control, cadence_error = parse_cadence(cadence)
    white_elo = _parse_elo(cote_blancs)
    black_elo = _parse_elo(cote_noirs)
    # Temps ajouté après un coup donné (issue #434, point 1) : facultatif,
    # ignoré en bloc (pas d'erreur bloquante, juste un avertissement côté
    # client) si l'une des deux valeurs est illisible ou absente.
    bonus_move, bonus_move_error = parse_bonus_move(bonus_move_raw)
    bonus_minutes, bonus_minutes_error = parse_bonus_minutes(bonus_minutes_raw)
    bonus_error = bonus_move_error or bonus_minutes_error
    if bonus_move is None or bonus_minutes is None:
        bonus_move, bonus_minutes = None, None
    bonus_seconds_warning = (bonus_minutes * 60) if bonus_minutes else 0
    # Temps initial/incrément (secondes) pour l'avertissement de pendule
    # impossible (issue #433) — lus sur la cadence simple AVANT sa
    # transformation en forme à étapes ci-dessous (issue #434, point 1) :
    # build_time_control() ne change que l'étiquette PGN écrite, jamais la
    # base de comparaison utilisée par clock_warning() (sinon lecture
    # silencieusement en échec dès qu'un bonus est déclaré — initial_seconds
    # resterait None et increment_seconds 0, voir issue #435). Inconnus
    # (None/0) si pas de cadence valide, auquel cas clock_warning() se
    # contente d'un avertissement absent pour toute première pendule saisie
    # (aucune base de comparaison).
    initial_seconds, increment_seconds = None, 0
    if time_control:
        try:
            _base_s, _incr_s = time_control.split("+")
            initial_seconds, increment_seconds = int(_base_s), int(_incr_s)
        except ValueError:
            pass
    time_control = build_time_control(time_control, bonus_move, bonus_minutes)

    vb = VirtualBoard()
    vb.game_board = board.copy()
    set_virtual_board(vb)

    def _save():
        save_session(moves_uci, {
            "mode": mode, "white": white, "black": black,
            "date": date, "event": event, "result": result,
            "nom": nom, "camp_suggere": camp, "start_fen": start_fen,
            "cadence": cadence, "cote_blancs": cote_blancs, "cote_noirs": cote_noirs,
            "bonus_move": bonus_move_raw, "bonus_minutes": bonus_minutes_raw,
            "move_clocks": move_clocks, "arbiter_additions": arbiter_additions,
        })

    def _export(final_result, init_moves=None):
        if mode == "exercice":
            return export_exercice(moves_uci, nom, camp, init_moves or [], start_fen)
        else:
            clocks = [move_clocks.get(str(i)) for i in range(len(moves_uci))]
            notes = [
                format_arbiter_note(a["minutes"], a["color"]) if (a := arbiter_additions.get(str(i))) else None
                for i in range(len(moves_uci))
            ]
            return export_partie(moves_uci, white, black, date, event, final_result,
                                 start_fen, clocks, time_control, white_elo, black_elo, notes)

    def _current_pgn() -> str:
        """Texte PGN complet de la partie EN COURS (issue #521, point 5) —
        MÊME construction d'en-têtes que `_export` ci-dessus, mais jamais de
        fichier écrit ni de session terminée : résultat toujours "*" (la
        partie n'est pas finie), sans `init_moves` (jamais choisis hors du
        modal "Sauver et continuer", qui ne s'applique qu'à l'export réel)."""
        if mode == "exercice":
            headers = {"Event": nom or "Exercice", "CampSuggere": camp or "white"}
            return _build_pgn(moves_uci, headers, start_fen)
        clocks = [move_clocks.get(str(i)) for i in range(len(moves_uci))]
        notes = [
            format_arbiter_note(a["minutes"], a["color"]) if (a := arbiter_additions.get(str(i))) else None
            for i in range(len(moves_uci))
        ]
        headers = {
            "Event":  event or "?",
            "Date":   date  or "????.??.??",
            "White":  white,
            "Black":  black,
            "Result": "*",
        }
        if time_control:
            headers["TimeControl"] = time_control
        if white_elo:
            headers["WhiteElo"] = white_elo
        if black_elo:
            headers["BlackElo"] = black_elo
        return _build_pgn(moves_uci, headers, start_fen, clocks, notes)

    # État initial → frontend — "fen" est la position de DÉPART (avant tout
    # coup, y compris ceux déjà rejoués par une reprise de session) : le
    # frontend l'utilise pour initialiser son propre chess.js avant de
    # rejouer "moves" dessus (numérotation cohérente avec le FEN, #401).
    def _send_init(cadence_error=None, bonus_error=None):
        """Factorisé (issue #521, point 6) : même évènement "retranscription_init"
        envoyé au vrai démarrage de la session ET après l'application d'une
        nouvelle position physique en cours de partie (voir plus bas) — le
        client réinitialise alors `_retransMoves`/`_retransChess`/l'échiquier
        à partir de ces mêmes champs dans les deux cas, sans code dupliqué
        côté frontend."""
        send_event("retranscription_init", {
            "mode": mode,
            "white": white, "black": black,
            "date": date, "event": event, "result": result,
            "nom": nom, "camp_suggere": camp,
            "moves": moves_uci,
            "fen": start_board.fen(),
            "move_clocks": move_clocks,
            "arbiter_additions": arbiter_additions,
            "cadence_error": cadence_error,
            "bonus_error": bonus_error,
        })

    web_server._app_state = "retrans_playing"
    send_event("app_state", {"state": "retrans_playing"})
    _send_init(cadence_error, bonus_error)

    # Lecture de la position physique en cours de partie (issue #521, point
    # 6) : lancée en arrière-plan (thread, comme alchess.py::
    # _read_physical_fen_once) pour ne jamais bloquer cette boucle pendant
    # les ~ jusqu'à 2s de connexion USB — le résultat transite par
    # physical_read_queue plutôt qu'un send_event() direct depuis le thread,
    # pour n'être appliqué qu'ICI, sur CE thread, jamais en concurrence avec
    # le traitement d'un coup. physical_read_token change à chaque nouvelle
    # demande ET à chaque coup joué (voir plus bas) : un résultat dont le
    # jeton ne correspond plus au jeton courant est silencieusement ignoré
    # — "un coup joué pendant la lecture annule son résultat" (un départ de
    # l'écran, lui, arrête carrément cette boucle : le résultat n'est alors
    # plus jamais consommé).
    physical_read_queue: "queue.Queue[dict]" = queue.Queue()
    physical_read_token = 0

    def _do_physical_read(turn, token):
        result = read_physical_board_position(turn)
        result["token"] = token
        physical_read_queue.put(result)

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
                    physical_read_token += 1  # invalide toute lecture physique en cours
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

        # Résultat d'une lecture physique en arrière-plan (issue #521, point
        # 6) — jamais appliqué si son jeton ne correspond plus au jeton
        # courant (coup joué ou nouvelle demande entre-temps, voir plus haut
        # et le handler "retranscription_read_physical" ci-dessous).
        try:
            physical_result = physical_read_queue.get_nowait()
        except queue.Empty:
            physical_result = None
        if physical_result is not None and physical_result.get("token") == physical_read_token:
            if physical_result.get("ok"):
                moves_uci = []
                move_clocks = {}
                arbiter_additions = {}
                start_fen = physical_result["fen"]
                start_board = chess.Board(start_fen)
                board = start_board.copy()
                vb.game_board = board.copy()
                _save()
                send_event("retranscription_physical_fen", {"ok": True})
                _send_init()
            else:
                send_event("retranscription_physical_fen", {
                    "ok": False,
                    "invalid": physical_result.get("invalid", False),
                    "message_key": physical_result.get("message_key"),
                    "vars": physical_result.get("vars"),
                })

        if action is None:
            continue

        atype = action.get("type", "")

        if atype == "retranscription_read_physical":
            physical_read_token += 1
            turn = "b" if action.get("turn") == "b" else "w"
            threading.Thread(target=_do_physical_read, args=(turn, physical_read_token), daemon=True).start()

        elif atype == "retranscription_undo":
            if moves_uci:
                removed_idx = len(moves_uci) - 1
                moves_uci.pop()
                move_clocks.pop(str(removed_idx), None)
                arbiter_additions.pop(str(removed_idx), None)
                board.pop()
                vb.game_board = board.copy()
                _save()
                send_event("retranscription_undo", {
                    "fen": board.fen(),
                    "moves_uci_line": " ".join(moves_uci),
                    "cleared_move_index": removed_idx,
                })

        elif atype == "retranscription_set_clock":
            # Temps restant d'un coup déjà joué (issue #428, point 2) —
            # convention Lichess : temps restant du joueur APRÈS ce coup.
            # Valeur vide -> effacement (temps inconnu, rien n'est écrit) ;
            # jamais d'interpolation ni de valeur devinée.
            idx = action.get("move_index")
            raw = action.get("value", "")
            if not isinstance(idx, int) or idx < 0 or idx >= len(moves_uci):
                send_event("retranscription_clock_set", {
                    "ok": False, "move_index": idx, "error": "illisible",
                })
            else:
                formatted, err = parse_clock_time(raw if isinstance(raw, str) else str(raw or ""))
                if err:
                    send_event("retranscription_clock_set", {
                        "ok": False, "move_index": idx, "error": err,
                    })
                else:
                    warning = None
                    if formatted is None:
                        move_clocks.pop(str(idx), None)
                    else:
                        if clock_warning(move_clocks, idx, _clock_to_seconds(formatted),
                                          initial_seconds, increment_seconds,
                                          bonus_move, bonus_seconds_warning, arbiter_additions):
                            warning = "implausible"
                        move_clocks[str(idx)] = formatted
                    _save()
                    send_event("retranscription_clock_set", {
                        "ok": True, "move_index": idx, "value": formatted,
                        "warning": warning,
                    })

        elif atype == "retranscription_set_arbiter":
            # Minutes ajoutées par un arbitre, sur un coup donné et pour le
            # joueur concerné (issue #434, point 2) — valeur vide ->
            # effacement ; jamais bloquant pour la partie elle-même, voir
            # format_arbiter_note() pour le texte écrit dans le PGN.
            idx   = action.get("move_index")
            color = action.get("color")
            raw   = action.get("value", "")
            if not isinstance(idx, int) or idx < 0 or idx >= len(moves_uci) or color not in ("white", "black"):
                send_event("retranscription_arbiter_set", {
                    "ok": False, "move_index": idx, "error": "illisible",
                })
            else:
                minutes, err = parse_bonus_minutes(raw if isinstance(raw, str) else str(raw or ""))
                if err:
                    send_event("retranscription_arbiter_set", {
                        "ok": False, "move_index": idx, "error": err,
                    })
                else:
                    if minutes is None:
                        arbiter_additions.pop(str(idx), None)
                    else:
                        arbiter_additions[str(idx)] = {"color": color, "minutes": minutes}
                    _save()
                    send_event("retranscription_arbiter_set", {
                        "ok": True, "move_index": idx, "color": color, "value": minutes,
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

        elif atype == "retranscription_copy_pgn":
            # Issue #521, point 5 : copie du PGN complet SANS écrire de
            # fichier ni terminer la session — voir _current_pgn ci-dessus.
            send_event("retranscription_pgn_copie", {"pgn": _current_pgn()})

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
                "cadence": cadence, "cote_blancs": cote_blancs, "cote_noirs": cote_noirs,
                "bonus_move": bonus_move_raw, "bonus_minutes": bonus_minutes_raw,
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

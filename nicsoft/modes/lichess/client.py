"""
nicsoft/modes/lichess/client.py — AlChess
Client HTTP minimal pour Lichess : vérifie qu'un jeton personnel est
valide et quels droits (scopes) il porte, via la route officielle de test
des jetons (étape L0, issue #306). `test_ai_game` (étape L1, issue #307)
fait le même office pour le bouton « Tester une partie » des paramètres :
crée une vraie partie amicale contre l'IA Lichess niveau 1, lit le premier
état complet, puis l'annule — sans lancer aucun moteur ni mode de jeu. La
communication de partie elle-même (créer, lire le flux, jouer, abandonner,
annuler, nulle) vit dans game_client.py ; ce module n'importe jamais
nicsoft.web.

Le jeton n'apparaît jamais dans un journal ni dans un message d'exception :
seules les constantes ci-dessous (adresse, statuts) sont journalisées/
retournées, jamais le contenu de `token`.
"""

import json
import os
import socket
import time
import urllib.error
import urllib.request

from nicsoft.modes.lichess.errors import (
    LichessApiError,
    LichessAuthError,
    LichessNetworkError,
    LichessRateLimitError,
)
from nicsoft.modes.lichess.game_client import GameClient
from nicsoft.utils.net_safety import ensure_https, urlopen_no_redirect

TOKEN_TEST_URL = "https://lichess.org/api/token/test"
PLAYING_GAMES_URL = "https://lichess.org/api/account/playing"
BOARD_PLAY_SCOPE = "board:play"
# Issue #351, étape L3 : droits exigés par l'API Puzzle (doc officielle
# lichess-org/api, spec OpenAPI https://lichess.org/openapi.yaml, lue le
# 16/11/2026 — operationId apiPuzzleNext : security puzzle:read ;
# apiPuzzleBatchSolve : security puzzle:write). Distincts de board:play —
# le jeton d'Alain (droit de jouer seulement) doit être recréé avec ces
# deux droits supplémentaires pour accéder aux problèmes (voir
# puzzle_client.py et le rapport de clôture).
PUZZLE_READ_SCOPE = "puzzle:read"
PUZZLE_WRITE_SCOPE = "puzzle:write"

_TIMEOUT_S = 10
# Délai court (issue #323, point 1) : cet appel se fait à l'ouverture du
# menu Lichess (une seule fois, jamais en boucle) et ne doit jamais retarder
# longtemps l'affichage de l'écran si Lichess répond lentement.
_PLAYING_TIMEOUT_S = 6
# Délai court dédié à la vérification rapide juste avant/pendant une
# recherche d'adversaire humain (issue #410) — réutilise test_token()
# (mécanisme #368/#375, jamais un second) avec un délai plus court que
# _TIMEOUT_S ci-dessus : cette vérification doit rester rapide (clic sur
# « Lancer », ou sondage périodique pendant la recherche), jamais aussi
# tolérante qu'un test de jeton classique.
QUICK_CHECK_TIMEOUT_S = 3
_MAX_RESPONSE_BYTES = 65536

# Issue #436, point 1 : une partie par correspondance (`speed`=
# "correspondence" — doc/specs/schemas/Speed.yaml, dépôt lichess-org/api)
# N'EST PLUS ignorée ici depuis cette issue. Avant #436, elle l'était
# (`_IGNORED_SPEED`, retiré) au motif qu'elle durerait des jours et
# bloquerait AlChess indéfiniment si elle comptait comme « en cours » —
# mais cette même catégorie couvre AUSSI toute partie SANS pendule, y
# compris contre l'IA (un essai réel d'Alain, 2026-12, l'a confirmé : une
# partie IA niveau 1 créée depuis une position personnalisée, sans
# pendule, portait `speed="correspondence"`). Exclue de la liste, elle
# échappait entièrement au garde-fou "une seule partie à la fois"
# (_refuse_create_if_games_ongoing, game_manager_modes/lichess.py) : une
# nouvelle partie IA demandée pendant qu'elle restait ouverte a fait
# répondre Lichess avec CETTE MÊME partie déjà entamée (plutôt qu'une
# vraie partie neuve) — AlChess l'a alors traitée comme neuve, d'où
# l'échiquier affiché à la position de départ standard, l'historique vide,
# et un coup refusé par Lichess. Le risque de blocage reste couvert
# autrement depuis #436 : la partie apparaît désormais dans la liste des
# parties en cours avec un bouton "Terminer" (annulation/abandon, choix
# explicite d'Alain) plutôt que d'être invisible.
#
# Compatibilité Board API (lu dans
# `modules/game/src/main/Game.scala::isBoardCompatible` +
# `modules/core/src/main/game/misc.scala`, le 14/11/2026) :
#   game.clockConfig.forall(c => Speed(c) >= Speed.Rapid || ...)
# — une partie SANS configuration d'horloge (clockConfig absent, le cas de
# TOUTE partie "correspondence", pendule ou pas) satisfait ce test de façon
# vacueuse (Option.forall sur None vaut toujours vrai en Scala) : elle est
# donc TOUJOURS compatible Board API, quels que soient la source ou
# l'adversaire — voir _is_board_compatible ci-dessous.

# "Reprenable" (issue #325 point 3 ; étendu aux parties humaines par
# l'issue #333, point 1 ; à la position personnalisée par #436, point 2) :
# seules les variantes "standard" et "fromPosition" (mêmes règles que les
# échecs standard, seule la position de départ diffère) sont reprises par
# LichessGame aujourd'hui — les autres (Chess960, Horde...) restent
# listées (pour qu'Alain les termine) mais affichées avec l'explication
# « variante non standard » côté interface, jamais masquées.
_RESUMABLE_VARIANTS = frozenset({"standard", "fromPosition"})

# Compatibilité avec l'API Board (issue #333, point 1) : établie par
# lecture du code source public de lila (dépôt GitHub lichess-org/lila,
# lu le 14/11/2026) — `app/controllers/PlayApi.scala::WithPovAsBoard`
# refuse (HTTP 400, "This game cannot be played with the Board API.")
# toute partie pour laquelle `lila.game.Game.isBoardCompatible(game)` est
# faux, AVANT d'exécuter le moindre coup ou flux Board — cette règle
# s'applique donc à TOUTE partie du compte, quelle que soit son origine
# (AlChess, lichess.org, téléphone), site ou application : rien dans le
# code ni la documentation officielle (lichess-org/api,
# doc/specs/lichess-api.yaml, tag Board : « Time controls: Rapid,
# Classical and Correspondence only ») ne distingue le site web de
# l'application mobile — seules la CADENCE et, pour le blitz, la SOURCE
# de la partie comptent. Règle exacte lue dans
# `modules/game/src/main/Game.scala::isBoardCompatible` +
# `modules/core/src/main/game/misc.scala::isBoardCompatible(Clock.Config)` :
#
#   game.clockConfig.forall(c =>
#     Speed(c) >= Speed.Rapid
#     || ((game.hasAi || source == Friend || source == Api) && Speed(c) >= Speed.Blitz)
#   )
#
# — une partie SANS pendule (correspondance, `speed="correspondence"`)
# satisfait toujours ce test (`forall` sur `None`, donc vacueusement vrai —
# issue #436, point 1 : ces parties ne sont PLUS écartées en amont depuis
# cette issue, voir le commentaire de _RESUMABLE_VARIANTS ci-dessus) :
# toujours board-compatible, quels que soient source/adversaire. Pour les
# parties à pendule restantes :
#   - rapid/classical  : toujours reprenable, quelle que soit la source ;
#   - blitz            : reprenable seulement si créée par un défi direct
#                         ("friend") ou via l'API ("api") — PAS depuis le
#                         lobby/un pool/un tournoi/arena/swiss ;
#   - bullet/ultraBullet : jamais reprenable (aucune exception, même IA).
_BOARD_SPEEDS_ALWAYS = frozenset({"rapid", "classical", "correspondence"})
_BOARD_SPEED_AT_BLITZ = "blitz"
_BOARD_SOURCES_AT_BLITZ = frozenset({"friend", "api"})


def _is_board_compatible(speed: str, source: str, is_ai: bool) -> bool:
    """`True` si Lichess accepterait un coup/flux Board API pour une
    partie de cette cadence/source — voir commentaire ci-dessus pour les
    références exactes. Pure, sans effet de bord, testable sans réseau."""
    if speed in _BOARD_SPEEDS_ALWAYS:
        return True
    if speed == _BOARD_SPEED_AT_BLITZ:
        return bool(is_ai) or source in _BOARD_SOURCES_AT_BLITZ
    return False


def _user_agent() -> str:
    from nicsoft.utils.app_version import get_app_version
    return f"AlChess/{get_app_version()}"


# Issue #544 : seule façon de tester RÉELLEMENT la détection/récupération
# réseau de l'écran Puzzles/Parties en ligne (periodique, côté serveur ET
# navigateur) sans jamais faire un vrai appel à Lichess — même famille que
# ALCHESS_FINALES_FAKE_TABLEBASE/ALCHESS_FINALES_FAKE_ENGINE (conftest.py
# e2e), jamais lu en usage normal (variable absente). Contenu du fichier :
# un statut de test_token() ("ok"/"invalid"/"rate_limited"/"lichess_error"/
# "network_error"), ou "hang:<statut>" pour simuler une résolution DNS
# bloquée (cause réelle prouvée de l'issue #544 : getaddrinfo(), appelé par
# socket.create_connection() AVANT la création du socket, n'est borné par
# AUCUN timeout — voir _FAKE_HANG_DURATION_S ci-dessous) — le statut après
# "hang:" est celui renvoyé une fois ce délai écoulé (jamais avant), pour
# simuler un réseau qui a pu changer d'état PENDANT le blocage.
ALCHESS_LICHESS_FAKE_NETWORK_FILE_ENV = "ALCHESS_LICHESS_FAKE_NETWORK_FILE"
# Nettement au-dessus de la trentaine de secondes exigée par l'issue #544
# pour la réactivation de l'écran — un appelant NON borné (avant le
# correctif) mettrait donc plus de 30s à réagir, faisant échouer le test ;
# un appelant borné (après le correctif, _INDICATOR_CHECK_TIMEOUT_S=8s)
# reste lui bien en-deçà, quelle que soit la durée choisie ici.
_FAKE_HANG_DURATION_S = 40


def _fake_test_token_from_file(path: str) -> dict:
    content = ""
    try:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read().strip()
    except OSError:
        pass
    if content.startswith("hang:"):
        time.sleep(_FAKE_HANG_DURATION_S)
        content = content[len("hang:"):]
    return {
        "status": content or "ok",
        "account": "fake_e2e_account", "scopes": [],
        "has_board_play": False, "has_puzzle_read": False, "has_puzzle_write": False,
    }


def test_token(token: str, timeout_s: int = _TIMEOUT_S) -> dict:
    """Interroge /api/token/test avec `token`. `timeout_s` (issue #410) permet
    aux appelants qui ont besoin d'une réponse rapide (vérification juste
    avant/pendant une recherche d'adversaire humain) de passer
    `QUICK_CHECK_TIMEOUT_S` ci-dessus plutôt que le délai par défaut — même
    route, même classification de statut, jamais un second mécanisme.
    Retourne un dict :
      {"status": "ok", "account": str, "scopes": [str, ...], "has_board_play": bool,
       "has_puzzle_read": bool, "has_puzzle_write": bool}
      {"status": "invalid"}        — jeton refusé (Lichess a répondu, entrée absente/nulle)
      {"status": "rate_limited"}   — 429
      {"status": "network_error"}  — réseau réellement indisponible (DNS, connexion, délai dépassé)
      {"status": "lichess_error"}  — Lichess a répondu mais avec une erreur HTTP inattendue (5xx...)

    Distinction issue #368, partie 1 : avant cette issue, toute erreur HTTP
    autre que 429 (donc une VRAIE réponse de Lichess, serveur en erreur) était
    confondue avec "network_error" — et un appelant qui mappait tout statut
    différent de "ok"/"rate_limited" sur le message « jeton refusé »
    affichait ce message à tort quand la cause réelle était l'absence de
    réseau (voir game_manager_modes/lichess.py::launch_lichess_puzzle). Ici,
    seule une vraie absence de réponse (DNS, connexion refusée, délai
    dépassé — `socket.timeout`/`URLError`) vaut "network_error" ; une
    réponse HTTP d'erreur de Lichess (5xx) vaut "lichess_error", jamais
    "network_error" ni "invalid".

    `has_puzzle_read`/`has_puzzle_write` (issue #351, étape L3) : utilisés
    par le menu « Problèmes Lichess » pour détecter un jeton valide mais
    sans les droits des problèmes (voir puzzle_client.py) — jamais un appel
    séparé, ce test de jeton existant suffit à connaître tous les droits.
    """
    fake_path = os.environ.get(ALCHESS_LICHESS_FAKE_NETWORK_FILE_ENV)
    if fake_path:
        return _fake_test_token_from_file(fake_path)
    ensure_https(TOKEN_TEST_URL)
    req = urllib.request.Request(
        TOKEN_TEST_URL,
        data=token.encode("utf-8"),
        headers={
            "Content-Type": "text/plain",
            "User-Agent": _user_agent(),
        },
        method="POST",
    )
    try:
        # Adresse constante en https, vérifiée par ensure_https ci-dessus ;
        # urlopen_no_redirect (issue #564) ne suit jamais de redirection.
        with urlopen_no_redirect(req, timeout=timeout_s) as resp:
            raw = resp.read(_MAX_RESPONSE_BYTES)
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            return {"status": "rate_limited"}
        # Lichess a bien répondu (réseau disponible) mais avec une erreur
        # HTTP inattendue — jamais confondu avec l'absence de réseau.
        return {"status": "lichess_error"}
    except socket.timeout:
        return {"status": "network_error"}
    except urllib.error.URLError:
        return {"status": "network_error"}

    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {"status": "network_error"}

    entry = data.get(token) if isinstance(data, dict) else None
    if not entry:
        return {"status": "invalid"}

    scopes_raw = entry.get("scopes", "") or ""
    scopes = [s for s in scopes_raw.split(",") if s]
    return {
        "status": "ok",
        "account": entry.get("userId", ""),
        "scopes": scopes,
        "has_board_play": BOARD_PLAY_SCOPE in scopes,
        "has_puzzle_read": PUZZLE_READ_SCOPE in scopes,
        "has_puzzle_write": PUZZLE_WRITE_SCOPE in scopes,
    }


def test_ai_game(token: str, transport=None) -> dict:
    """Crée une vraie partie amicale contre l'IA Lichess (niveau 1, quinze
    minutes sans incrément, couleur aléatoire), lit le premier événement
    gameFull du flux, puis annule la partie (ou l'abandonne si
    l'annulation est refusée), et vide le flux jusqu'à sa fermeture.
    Utilisé uniquement par le bouton « Tester une partie » des paramètres
    (issue #307, étape L1) — jamais appelé pendant une vraie partie.

    `transport` permet d'injecter un faux transport dans les tests
    (jamais de connexion réelle à Lichess depuis la suite de tests).

    Retourne :
      {"status": "ok", "game_id": str, "color": "white"|"black", "opponent": str}
      {"status": "invalid"}        — jeton absent ou refusé (401)
      {"status": "missing_scope"}  — jeton valide mais sans board:play (403)
      {"status": "rate_limited"}
      {"status": "network_error"}
    """
    if not token:
        return {"status": "invalid"}

    client = GameClient(token, transport=transport)
    try:
        created = client.create_ai_game(level=1, clock_limit_s=900, clock_increment_s=0, color="")
        game_id = created.get("id", "")
        stream = client.stream_game(game_id)

        full = None
        for event in stream:
            if event.get("type") == "gameFull":
                full = event
                break
        if full is None:
            return {"status": "network_error"}

        white = full.get("white") or {}
        black = full.get("black") or {}
        if white.get("aiLevel") is not None:
            color, opponent = "black", white.get("name") or white.get("id", "")
        else:
            color, opponent = "white", black.get("name") or black.get("id", "")

        try:
            client.abort(game_id)
        except LichessApiError:
            client.resign(game_id)

        for _event in stream:
            pass  # vide le flux jusqu'à sa fermeture normale (statut terminé)

        return {"status": "ok", "game_id": game_id, "color": color, "opponent": opponent}
    except LichessAuthError as exc:
        return {"status": "missing_scope"} if exc.status_code == 403 else {"status": "invalid"}
    except LichessRateLimitError:
        return {"status": "rate_limited"}
    except (LichessNetworkError, LichessApiError):
        return {"status": "network_error"}


def get_ongoing_games(token: str) -> dict:
    """GET /api/account/playing (issue #323, étape L2b, point 1 ; étendu à
    toutes les parties en cours par l'issue #325, point 1) — détecte les
    parties Lichess en cours du compte, quelle que soit leur origine
    (AlChess, lichess.org, téléphone), à l'ouverture du menu Lichess et
    juste avant la création d'une nouvelle partie (jamais en boucle).

    Même jeton que les autres appels, aucun droit (scope OAuth)
    supplémentaire : la spécification officielle lichess-org/api (dépôt
    GitHub, fichier doc/specs/tags/games/api-account-playing.yaml, lu le
    13/11/2026) ne déclare que `security: [{OAuth2: []}]` sans scope nommé
    sur cette route — contrairement à /api/challenge/ai qui exige
    board:play. Délai d'attente court (_PLAYING_TIMEOUT_S) : cet appel ne
    doit jamais retarder longtemps l'affichage de l'écran de menu.

    Issue #436, point 1 : plus aucune partie n'est ignorée ici (la
    correspondance l'était avant cette issue — voir le commentaire de
    _RESUMABLE_VARIANTS ci-dessus) — TOUTES les parties en cours sont
    retournées (contre l'IA ou contre un humain, créée par AlChess ou
    ailleurs — lichess.org, téléphone —, variante non standard, avec ou
    sans pendule...), avec un indicateur `resumable` (True pour toute
    partie en variante standard/position personnalisée que l'interface
    Board de Lichess accepterait de jouer — voir `_is_board_compatible`
    ci-dessus, issue #333 point 1 ; #436 point 2) et
    `unresumable_reason` ("variant"/"speed"/None) expliquant pourquoi une
    partie non reprenable l'est : à l'appelant de les afficher toutes
    (issue #325, point 2/3) plutôt que d'en masquer certaines
    silencieusement. Lichess classe `nowPlaying` par urgence (« most urgent
    games are listed first », doc officielle) — l'ordre de la liste
    retournée ci-dessous conserve cet ordre.

    Retourne :
      {"status": "ok", "games": [{...}, ...], "total": int}  — total == len(games)
      {"status": "invalid"}        — jeton absent ou refusé (401/403)
      {"status": "rate_limited"}   — 429
      {"status": "network_error"}  — pas de réseau ou réponse inattendue

    Jamais de message alarmant pour l'appelant en cas de "invalid"/
    "rate_limited"/"network_error" (issue #323, point 1) : ces statuts ne
    font simplement apparaître aucune partie en cours.
    """
    if not token:
        return {"status": "invalid"}
    # Issue #544 : même garde que test_token() ci-dessus — un jeton de test
    # (ALCHESS_LICHESS_FAKE_NETWORK_FILE défini) ne doit jamais déclencher
    # ce second appel réseau réel (déclenché par check_lichess_resumable()
    # à l'ouverture de l'écran "Parties en ligne"), même quand il est non
    # vide. Aucune partie en cours simulée : hors périmètre de cette issue.
    if os.environ.get(ALCHESS_LICHESS_FAKE_NETWORK_FILE_ENV):
        return {"status": "ok", "games": [], "total": 0}
    ensure_https(PLAYING_GAMES_URL)
    req = urllib.request.Request(
        PLAYING_GAMES_URL,
        headers={"Authorization": f"Bearer {token}", "User-Agent": _user_agent()},
        method="GET",
    )
    try:
        # Adresse constante en https, vérifiée par ensure_https ci-dessus ;
        # urlopen_no_redirect (issue #564) ne suit jamais de redirection.
        with urlopen_no_redirect(req, timeout=_PLAYING_TIMEOUT_S) as resp:
            raw = resp.read(_MAX_RESPONSE_BYTES)
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            return {"status": "rate_limited"}
        if exc.code in (401, 403):
            return {"status": "invalid"}
        return {"status": "network_error"}
    except urllib.error.URLError:
        return {"status": "network_error"}

    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {"status": "network_error"}
    if not isinstance(data, dict):
        return {"status": "network_error"}

    candidates = [
        g for g in (data.get("nowPlaying") or [])
        if isinstance(g, dict) and g.get("gameId")
    ]
    games = []
    for g in candidates:
        opponent = g.get("opponent") or {}
        ai_level = opponent.get("ai")
        speed = g.get("speed", "")
        source = g.get("source", "")
        variant_ok = (g.get("variant") or {}).get("key") in _RESUMABLE_VARIANTS
        speed_ok = _is_board_compatible(speed, source, ai_level is not None)
        # Raison exacte affichée côté interface (issue #333, point 1) —
        # la variante est vérifiée en premier : une partie en variante non
        # standard reste de toute façon hors de portée de LichessGame,
        # indépendamment de sa cadence.
        if variant_ok and speed_ok:
            reason = None
        elif not variant_ok:
            reason = "variant"
        else:
            reason = "speed"
        games.append({
            "game_id": g.get("gameId", ""),
            "color": g.get("color", ""),
            "opponent": opponent.get("username") or opponent.get("id") or "",
            "ai_level": ai_level,
            "speed": speed,
            "is_my_turn": bool(g.get("isMyTurn")),
            "seconds_left": g.get("secondsLeft"),
            "resumable": reason is None,
            "unresumable_reason": reason,
            # Issue #392, point 2 : position courante — sert UNIQUEMENT au
            # balayage de partie orpheline après annulation d'une recherche
            # (_ply_count_from_fen, game_manager_modes/lichess.py), jamais
            # affichée ni utilisée ailleurs. NowPlayingGame (schéma officiel)
            # ne porte pas de compteur de demi-coups direct ; ce FEN complet
            # permet de le déduire sans requête supplémentaire.
            "fen": g.get("fen", ""),
        })
    return {"status": "ok", "games": games, "total": len(games)}

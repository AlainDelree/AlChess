"""
nicsoft/modes/finales/finale_demos.py — AlChess (issue #464, socle B bis)
Portage quasi à l'identique de finale_demos.py (ChessCoach, issue #162).

Association automatique entre une démonstration de finale ("Voir une
démonstration", mode "Travail de finales") et un fichier PGN déposé par
Alain dans config.FINALE_DEMOS_DIR (voir son README.md pour le format
attendu), décrivant la technique parfaite pour cette position de départ
précise — plutôt que de se reposer sur Stockfish, qui ne joue pas toujours
la technique de façon didactique.

Ce module ne connaît ni nicsoft.web ni engine_manager (ARC-001) : rien ici
ne doit jamais planter si config.FINALE_DEMOS_DIR est absent ou mal formé —
l'appelant se replie alors silencieusement sur la démonstration Stockfish
habituelle.
"""

import logging
import re
from pathlib import Path

import chess
import chess.pgn

from nicsoft import config

logger = logging.getLogger("FinaleDemos")

# Commentaires PGN entre accolades : longueur maximale affichée par
# commentaire (coup ou introduction), au-delà de laquelle le texte est
# tronqué avec une marque claire — jamais un commentaire à l'infini dans la
# zone d'affichage.
COMMENTAIRE_MAX_LONGUEUR = 600
_COMMENTAIRE_TRONQUE_MARQUEUR = " [...texte tronqué...]"

# Balises techniques courantes insérées entre crochets par les éditeurs PGN
# (Lichess/Chess.com...) à l'intérieur d'un commentaire entre accolades —
# flèches (%cal), cases colorées (%csl), évaluation (%eval), horloge (%clk).
# Retirées du texte affiché — hors périmètre (pas de lecture de leur
# contenu, juste suppression), jamais interprétées.
_BALISE_TECHNIQUE_RE = re.compile(r"\[%[^\[\]]*\]")


def nettoyer_commentaire(texte: str | None) -> str | None:
    """Nettoie un commentaire PGN brut : retire les balises techniques entre
    crochets (_BALISE_TECHNIQUE_RE), normalise les espaces/retours à la
    ligne en un seul espace, puis tronque au-delà de
    COMMENTAIRE_MAX_LONGUEUR caractères avec une marque claire. Renvoie None
    si `texte` est vide/absent ou si le nettoyage ne laisse plus rien à
    afficher (balises seules, espaces seuls) — jamais une chaîne vide
    transmise à l'appelant. Rendue publique (nom sans "_") pour être
    réutilisée par finale_pgn_import.py."""
    if not texte:
        return None
    nettoye = _BALISE_TECHNIQUE_RE.sub("", texte)
    nettoye = " ".join(nettoye.split())
    if not nettoye:
        return None
    if len(nettoye) > COMMENTAIRE_MAX_LONGUEUR:
        nettoye = nettoye[:COMMENTAIRE_MAX_LONGUEUR].rstrip() + _COMMENTAIRE_TRONQUE_MARQUEUR
    return nettoye


def position_cle(board: chess.Board) -> tuple[str, bool]:
    """Clé de comparaison "position + trait, sans compteurs de coups" :
    board.board_fen() porte la disposition des pièces (ni les compteurs de
    coups, ni le trait), complétée ici par board.turn. Rendue publique (nom
    sans "_") : l'import PGN du mode finales (finale_pgn_import.py) la
    réutilise pour détecter qu'un PGN de démonstration existe déjà pour une
    position de départ choisie, sans dupliquer cette comparaison."""
    return (board.board_fen(), board.turn)


def _lire_position_depart(path: Path) -> tuple[str, bool] | None:
    """Position de départ (clé de comparaison ci-dessus) d'un fichier PGN —
    étiquettes SetUp/FEN si présentes, sinon position initiale standard.
    Retourne None si le fichier est illisible ou sa FEN de départ invalide,
    sans jamais lever d'exception (appelé lors d'un simple parcours de
    dossier, une entrée fautive ne doit pas en bloquer les autres)."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            game = chess.pgn.read_game(f)
    except (OSError, UnicodeDecodeError, ValueError) as e:
        logger.warning(f"PGN de démonstration illisible ({path}) : {e}")
        return None
    if game is None:
        return None
    try:
        board = game.board()
    except ValueError as e:
        logger.warning(f"PGN de démonstration : FEN de départ invalide ({path}) : {e}")
        return None
    return position_cle(board)


def trouver_pgn_demo(board_depart: chess.Board) -> Path | None:
    """Cherche, dans config.FINALE_DEMOS_DIR, un fichier *.pgn dont la
    position de départ correspond à `board_depart` : même disposition des
    pièces et même trait, compteurs de coups ignorés.

    Ne regarde que les fichiers directement dans ce dossier (pas de
    sous-dossier, pas de suivi de lien symbolique) — le chemin ne vient
    jamais du client, uniquement de ce parcours de dossier contrôlé par le
    serveur. Dossier absent ou vide, ou aucune correspondance : retourne
    None silencieusement, l'appelant se replie alors sur Stockfish.

    Plusieurs fichiers correspondants : le premier par ordre alphabétique
    est retenu, et ce choix est signalé dans le journal."""
    dossier = Path(config.FINALE_DEMOS_DIR)
    if not dossier.is_dir():
        return None

    cible = position_cle(board_depart)
    candidats = sorted(
        p for p in dossier.iterdir()
        if p.is_file() and p.suffix.lower() == ".pgn"
    )
    correspondances = [p for p in candidats if _lire_position_depart(p) == cible]
    if not correspondances:
        return None
    if len(correspondances) > 1:
        logger.info(
            "Plusieurs PGN de démonstration correspondent à cette position "
            f"({[p.name for p in correspondances]}) — {correspondances[0].name!r} "
            "retenu (premier par ordre alphabétique)."
        )
    return correspondances[0]


def _charger_ligne_demo_detaillee(path: Path, board_depart: chess.Board) -> tuple[list[chess.Move] | None, str | None]:
    """Cœur partagé par charger_ligne_demo (ci-dessous) et
    lister_lignes_demo : retourne (coups, None) si la ligne entière est
    légale depuis `board_depart`, ou (None, raison) sinon — `raison` est un
    texte court destiné à l'interface (distinct du message, plus détaillé,
    écrit dans le journal)."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            game = chess.pgn.read_game(f)
    except (OSError, UnicodeDecodeError, ValueError) as e:
        logger.warning(f"PGN de démonstration illisible ({path}) : {e}")
        return None, "fichier illisible"
    if game is None:
        logger.warning(f"PGN de démonstration vide ou illisible ({path}).")
        return None, "fichier illisible"

    # Coups déjà validés par python-chess au moment du parsing, mais
    # relatifs à la FEN du FICHIER (game.board()) — une variante est
    # ignorée d'elle-même par mainline_moves() (toujours la première).
    moves = list(game.mainline_moves())
    if game.errors:
        logger.warning(
            f"PGN de démonstration invalide ({path}) : coup illégal numéro "
            f"{len(moves) + 1} ({game.errors[0]})."
        )
        return None, f"coup illégal (demi-coup numéro {len(moves) + 1})"
    if not moves:
        logger.warning(f"PGN de démonstration sans coup ({path}).")
        return None, "aucun coup"

    # Revalidation stricte, cette fois depuis la position de départ RÉELLE
    # de la démonstration plutôt que depuis la FEN du fichier — c'est elle
    # qui compte si les deux diffèrent sur un détail non couvert par la clé
    # de comparaison de trouver_pgn_demo (droits de roque, prise en passant).
    verif = board_depart.copy()
    for i, move in enumerate(moves, start=1):
        if move not in verif.legal_moves:
            logger.warning(
                f"PGN de démonstration invalide ({path}) : coup illégal numéro {i} "
                f"({move.uci()}) depuis la position de départ réelle de la démonstration."
            )
            return None, f"coup illégal depuis la position de départ réelle (demi-coup numéro {i})"
        verif.push(move)

    return moves, None


def charger_ligne_demo(path: Path, board_depart: chess.Board) -> list[chess.Move] | None:
    """Charge et valide la ligne principale du fichier PGN `path` : chaque
    coup est contrôlé avec python-chess DEPUIS `board_depart` (la position
    réellement utilisée par cette démonstration, pas nécessairement bit à
    bit identique à la FEN du fichier — seules la disposition des pièces et
    le trait sont garantis identiques par trouver_pgn_demo ci-dessus).

    Retourne la liste des coups (chess.Move) si la ligne entière est
    légale, ou None si elle est illisible, vide, absente, ou contient un
    coup illégal — l'appelant se replie alors entièrement sur la
    démonstration Stockfish, jamais de plantage ni de lecture partielle.
    Un coup illégal est signalé dans le journal avec le fichier et son
    numéro (demi-coup, 1-based, depuis le début de la ligne)."""
    moves, _ = _charger_ligne_demo_detaillee(path, board_depart)
    return moves


def _titre_pgn(path: Path) -> str:
    """Titre affiché pour une ligne de démonstration : étiquette Event du
    fichier si présente et non générique (python-chess la vaut "?" par
    défaut quand l'étiquette est absente), sinon le nom du fichier. Ne lève
    jamais d'exception — un fichier illisible retombe sur son nom, comme une
    ligne invalide."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            game = chess.pgn.read_game(f)
    except (OSError, UnicodeDecodeError, ValueError):
        return path.name
    if game is None:
        return path.name
    event = (game.headers.get("Event") or "").strip()
    if event and event != "?":
        return event
    return path.name


def lister_lignes_demo(board_depart: chess.Board) -> list[dict]:
    """Toutes les lignes de démonstration (config.FINALE_DEMOS_DIR/*.pgn)
    dont la position de départ correspond à `board_depart` — même
    comparaison que trouver_pgn_demo (position_cle), mais SANS se limiter à
    la première par ordre alphabétique : chaque fichier correspondant est
    rendu, valide ou non, pour que l'appelant laisse Alain choisir parmi les
    lignes valides plutôt que d'en retenir une silencieusement.

    Chaque entrée (dict) :
      - "fichier" : nom du fichier (identifiant transmis au client, jamais
        un chemin complet — voir choisir_ligne_demo) ;
      - "titre" : étiquette Event si présente et non générique, sinon le
        nom du fichier (_titre_pgn ci-dessus) ;
      - "nb_demi_coups" : nombre de demi-coups de la ligne principale
        validée, ou None si invalide ;
      - "valide" : True si la ligne entière est légale depuis
        `board_depart` (même contrôle que charger_ligne_demo) ;
      - "raison_invalide" : texte court expliquant l'écart (fichier
        illisible, aucun coup, coup illégal), ou None si valide.

    Triée par nom de fichier (même ordre que trouver_pgn_demo). Dossier
    absent/vide ou aucune correspondance : liste vide. Ne lève jamais
    d'exception (même garantie que le reste du module)."""
    dossier = Path(config.FINALE_DEMOS_DIR)
    if not dossier.is_dir():
        return []

    cible = position_cle(board_depart)
    candidats = sorted(
        p for p in dossier.iterdir()
        if p.is_file() and p.suffix.lower() == ".pgn"
    )
    resultat = []
    for p in candidats:
        if _lire_position_depart(p) != cible:
            continue
        moves, raison = _charger_ligne_demo_detaillee(p, board_depart)
        resultat.append({
            "fichier": p.name,
            "titre": _titre_pgn(p),
            "nb_demi_coups": len(moves) if moves is not None else None,
            "valide": moves is not None,
            "raison_invalide": raison,
        })
    return resultat


def compter_recettes_valides_par_position() -> dict[tuple[str, bool], int]:
    """Parcourt UNE SEULE FOIS config.FINALE_DEMOS_DIR et compte, pour
    chaque position de départ rencontrée (clé position_cle), le nombre de
    fichiers *.pgn dont la ligne est valide depuis CETTE position — issue
    #526, point A.4 : sert à afficher le nombre de recettes de TOUTE la
    liste des finales sans relire le dossier une fois par finale (jamais
    O(n_finales) parcours, un seul O(n_fichiers)). Un fichier illisible,
    sans coup ou dont la FEN de départ est invalide ne bloque rien (ignoré
    silencieusement, jamais compté) — mêmes garanties que le reste de ce
    module. Dossier absent/vide : dict vide."""
    dossier = Path(config.FINALE_DEMOS_DIR)
    compteur: dict[tuple[str, bool], int] = {}
    if not dossier.is_dir():
        return compteur
    for p in sorted(dossier.iterdir()):
        if not (p.is_file() and p.suffix.lower() == ".pgn"):
            continue
        try:
            with open(p, "r", encoding="utf-8") as f:
                game = chess.pgn.read_game(f)
        except (OSError, UnicodeDecodeError, ValueError) as e:
            logger.warning(f"PGN de démonstration illisible ({p}) : {e}")
            continue
        if game is None:
            continue
        try:
            board_depart = game.board()
        except ValueError as e:
            logger.warning(f"PGN de démonstration : FEN de départ invalide ({p}) : {e}")
            continue
        moves, _ = _charger_ligne_demo_detaillee(p, board_depart)
        if moves is None:
            continue
        cle = position_cle(board_depart)
        compteur[cle] = compteur.get(cle, 0) + 1
    return compteur


def choisir_ligne_demo(lignes: list[dict], fichier_choisi: str | None) -> dict | None:
    """Sélectionne, parmi `lignes` (issue de lister_lignes_demo ci-dessus),
    l'entrée à jouer : `fichier_choisi` doit être le nom EXACT d'une ligne
    VALIDE de `lignes` — tout autre cas (None, nom inconnu, nom d'une ligne
    invalide, chemin fourni par le client) retombe silencieusement sur la
    première ligne valide (ordre alphabétique). Retourne None si aucune
    ligne valide n'est disponible (l'appelant retombe alors entièrement sur
    Stockfish)."""
    valides = [l for l in lignes if l["valide"]]
    if not valides:
        return None
    for l in valides:
        if l["fichier"] == fichier_choisi:
            return l
    return valides[0]


def charger_commentaires_demo(path: Path, nb_coups: int) -> tuple[str | None, list[str | None]]:
    """Commentaires PGN de la ligne principale déjà validée par
    charger_ligne_demo : relit `path` une seconde fois (même solution simple
    que _titre_pgn ci-dessus, qui relit déjà le fichier séparément) pour en
    extraire le commentaire d'introduction (avant le premier coup —
    game.comment côté python-chess) et, pour chacun des `nb_coups` premiers
    coups de la ligne principale, son commentaire (après le coup —
    node.comment, en suivant UNIQUEMENT la première variante à chaque nœud,
    donc jamais celui d'une variante). Chaque commentaire passe par
    nettoyer_commentaire ci-dessus (balises techniques retirées, longueur
    limitée, None si vide après nettoyage).

    Retourne (None, [None] * nb_coups) si le fichier redevient illisible
    entre les deux lectures (cas limite, jamais un plantage) — la ligne de
    coups elle-même reste celle déjà validée par charger_ligne_demo, cette
    fonction ne revalide jamais la légalité."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            game = chess.pgn.read_game(f)
    except (OSError, UnicodeDecodeError, ValueError) as e:
        logger.warning(f"PGN de démonstration illisible à la relecture des commentaires ({path}) : {e}")
        return None, [None] * nb_coups
    if game is None:
        return None, [None] * nb_coups

    intro = nettoyer_commentaire(game.comment)
    commentaires: list[str | None] = []
    node = game
    while node.variations and len(commentaires) < nb_coups:
        node = node.variations[0]
        commentaires.append(nettoyer_commentaire(node.comment))
    while len(commentaires) < nb_coups:
        commentaires.append(None)
    return intro, commentaires

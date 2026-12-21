"""
nicsoft/modes/finales/finale_demo_add.py — AlChess (issue #464, socle B bis)
Portage quasi à l'identique de finale_demo_add.py (ChessCoach, issue #178).

« Ajouter une recette PGN » à la finale ACTUELLEMENT CHOISIE : permet
d'ajouter un fichier de démonstration (voir finale_demos.py) à une finale
déjà existante de la bibliothèque, sans manipuler de fichier à la main.

Distinct de finale_pgn_import.py (qui AJOUTE une nouvelle entrée à la
bibliothèque à partir d'un PGN) : ici, la finale existe déjà et est choisie
par l'appelant — seule une LIGNE DE DÉMONSTRATION s'ajoute, pour cette
finale précise. Réutilise au maximum finale_demos.py (position_cle,
lister_lignes_demo, charger_ligne_demo) pour rester cohérent avec tout ce
qui lit déjà ces fichiers.

Ce module ne touche JAMAIS la bibliothèque de finales (la mise à jour
éventuelle de la position de départ d'une finale est faite par
finales.modifier_fen, appelée par l'éventuel appelant serveur, jamais ici) :
seules les fonctions ci-dessous écrivent, et UNIQUEMENT un fichier PGN de
démonstration dans config.FINALE_DEMOS_DIR.
"""

import logging
import re
import unicodedata
from pathlib import Path

import chess
import chess.pgn

from nicsoft import config
from nicsoft.engine.board_utils import san_ep
from nicsoft.modes.finales import finale_demos

logger = logging.getLogger("FinaleDemoAdd")


# =============================================================================
# Classement d'un PGN (potentiellement plusieurs parties) face à la finale
# choisie — réutilise finale_pgn_import.lister_parties pour la lecture/
# validation initiale (chaque partie déjà revalidée depuis SA PROPRE
# position de départ), ce module ne fait qu'y ajouter la comparaison avec
# la position de départ de LA FINALE CHOISIE.
# =============================================================================

def filtrer_parties_pour_finale(parties: list, board_finale: chess.Board) -> tuple[list, list, list]:
    """Classe chaque `finale_pgn_import.PartieImportee` de `parties` selon sa
    correspondance avec `board_finale` (position de départ RÉELLE de la
    finale choisie — même comparaison que finale_demos.trouver_pgn_demo :
    disposition des pièces + trait, compteurs de coups ignorés) :
      - "matching"       : partie légale ET même position de départ ;
      - "wrong_position" : partie légale mais position de départ différente
                           (traité comme un refus simple par l'appelant SAUF
                           pour un PGN d'une seule partie) ;
      - "invalides"      : partie déjà invalide (p.erreur renseigné par
                           lister_parties — fichier illisible, coup illégal...).
    Retourne (matching, wrong_position, invalides)."""
    cible = finale_demos.position_cle(board_finale)
    matching, wrong_position, invalides = [], [], []
    for p in parties:
        if not p.valide:
            invalides.append(p)
            continue
        try:
            board_p = chess.Board(p.fen_depart)
        except Exception:
            invalides.append(p)
            continue
        if finale_demos.position_cle(board_p) == cible:
            matching.append(p)
        else:
            wrong_position.append(p)
    return matching, wrong_position, invalides


def ligne_pour_finale(partie, board_finale: chess.Board) -> tuple[list[str] | None, str | None]:
    """Revalide la suite de coups (en UCI) d'une `PartieImportee` déjà jugée
    "matching" ci-dessus, cette fois DEPUIS LA POSITION RÉELLE de la finale
    choisie `board_finale` — jamais depuis `partie.fen_depart` (identique au
    sens de position_cle, mais pas nécessairement bit à bit : droits de
    roque/prise en passant pourraient différer) : même précaution que
    finale_demos._charger_ligne_demo_detaillee pour un fichier déjà déposé
    à la main.

    Retourne (sans, None) si toute la ligne se rejoue légalement (sans =
    notation SAN depuis `board_finale`, pour l'écriture du PGN), ou
    (None, raison) sinon — raison nomme le demi-coup fautif, jamais de
    plantage."""
    board = board_finale.copy()
    sans = []
    for i, uci in enumerate(partie.ucis, start=1):
        move = chess.Move.from_uci(uci)
        if move not in board.legal_moves:
            return None, f"coup illégal depuis la position de départ réelle de la finale (demi-coup numéro {i})"
        sans.append(san_ep(board, move))
        board.push(move)
    return sans, None


def nom_doublon(board_depart: chess.Board, ucis: list[str]) -> str | None:
    """Nom du fichier déjà présent dans config.FINALE_DEMOS_DIR dont la
    ligne, rejouée depuis `board_depart`, est EXACTEMENT la même suite de
    coups (comparaison UCI) que `ucis` — None si aucune (jamais de doublon
    silencieusement écrit). Réutilise
    finale_demos.lister_lignes_demo/charger_ligne_demo tels quels."""
    for ligne in finale_demos.lister_lignes_demo(board_depart):
        if not ligne["valide"]:
            continue
        chemin = Path(config.FINALE_DEMOS_DIR) / ligne["fichier"]
        moves = finale_demos.charger_ligne_demo(chemin, board_depart)
        if moves is not None and [m.uci() for m in moves] == ucis:
            return ligne["fichier"]
    return None


# =============================================================================
# Nommage et écriture du fichier — nom TOUJOURS construit par le programme,
# jamais celui fourni par le client (qui ne transmet d'ailleurs aucun champ
# "nom" pour cette fonctionnalité) : numéro libre suivant + nom de la
# finale, jamais d'écrasement.
# =============================================================================

_NUMERO_PREFIXE_RE = re.compile(r"^(\d+)_")


def _slug_fichier(nom: str) -> str:
    normalized = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "_", normalized.lower()).strip("_")
    return slug or "recette"


def _prochain_numero(dossier: Path) -> int:
    """Numéro le plus élevé déjà utilisé en préfixe (NN_...) dans `dossier`,
    plus un — 1 si aucun fichier numéroté n'existe encore."""
    maximum = 0
    if dossier.is_dir():
        for p in dossier.iterdir():
            m = _NUMERO_PREFIXE_RE.match(p.name)
            if m:
                maximum = max(maximum, int(m.group(1)))
    return maximum + 1


def nommer_fichier_demo(dossier: Path, nom_finale: str) -> Path:
    """<dossier>/<numéro libre suivant>_<slug de nom_finale>.pgn — numéro
    sur deux chiffres au moins (mêmes conventions que les noms de fichiers
    déposés à la main), jamais d'écrasement d'un fichier existant (numéro
    augmenté en cas de collision improbable)."""
    slug = _slug_fichier(nom_finale)
    numero = _prochain_numero(dossier)
    candidat = dossier / f"{numero:02d}_{slug}.pgn"
    while candidat.exists():
        numero += 1
        candidat = dossier / f"{numero:02d}_{slug}.pgn"
    return candidat


def ecrire_pgn_demo_recette(
    nom_finale: str, fen_depart: str, sans: list[str],
    commentaire_intro: str | None = None, commentaires: list[str | None] | None = None,
) -> Path:
    """Écrit un nouveau fichier PGN de démonstration dans
    config.FINALE_DEMOS_DIR, même format que celui lu par finale_demos.py —
    voir finale_pgn_import.ecrire_pgn_demo, dont ce module reprend le
    principe mais PAS le nommage (numéro libre suivant + nom de la finale
    ici, jamais un nom dérivé d'un champ texte fourni par le client : cette
    fonctionnalité n'en expose aucun).

    `sans` ne doit jamais être vide : lève ValueError sinon, plutôt que
    d'écrire un PGN sans coup. Défense en profondeur contre toute
    traversée de chemin (structurellement impossible ici, le nom ne
    dépendant que de nommer_fichier_demo ci-dessus, mais vérifiée tout de
    même avant d'écrire quoi que ce soit)."""
    if not sans:
        raise ValueError("ecrire_pgn_demo_recette : liste de coups vide (aucune recette à enregistrer).")

    commentaires = commentaires or []
    dossier = Path(config.FINALE_DEMOS_DIR)
    dossier.mkdir(parents=True, exist_ok=True)

    game = chess.pgn.Game()
    game.setup(chess.Board(fen_depart))
    game.headers["Event"] = f"Recette — {nom_finale}"
    game.headers["Result"] = "*"
    if commentaire_intro:
        game.comment = commentaire_intro
    board = chess.Board(fen_depart)
    node = game
    for i, san in enumerate(sans):
        move = board.parse_san(san)
        node = node.add_variation(move)
        board.push(move)
        if i < len(commentaires) and commentaires[i]:
            node.comment = commentaires[i]

    exporter = chess.pgn.StringExporter(headers=True, variations=False, comments=True)
    texte = game.accept(exporter) + "\n"

    chemin = nommer_fichier_demo(dossier, nom_finale)
    if chemin.resolve().parent != dossier.resolve():
        raise ValueError("ecrire_pgn_demo_recette : chemin de destination hors du dossier de démonstrations.")

    chemin.write_text(texte, encoding="utf-8")
    logger.info(f"PGN de recette enregistré depuis l'écran : {chemin}")
    return chemin

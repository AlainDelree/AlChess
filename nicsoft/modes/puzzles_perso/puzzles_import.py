"""
nicsoft/modes/puzzles_perso/puzzles_import.py — AlChess (issue #550)

Import d'un lot de puzzles personnels depuis un texte PGN (fichier lu côté
navigateur ou texte collé — jamais un chemin transmis au serveur, même
règle que nicsoft.modes.finales.finale_pgn_import). Une partie = un puzzle,
avec une position de départ explicite (étiquette FEN) et une ligne courte
(sans variante) :

  - en-têtes utilisés : Event (nom du puzzle, "Puzzle N" si absente),
    Site (lien — gardé seulement s'il commence par "https://"), Date
    (lue mais non stockée, aucun champ de l'entrée ne la porte), White,
    Black, FEN (obligatoire — une partie sans position de départ est
    refusée ; SetUp n'est PAS exigé en plus, issue #551 — une partie avec
    FEN mais sans SetUp était refusée à tort) ;
  - le commentaire avant le premier coup (`game.comment`) est le contexte ;
    ce qui suit "Indice :" dans ce commentaire (insensible à la casse) en
    est extrait comme indice, le reste restant le contexte ;
  - les commentaires de chaque coup de la ligne principale, réunis (une
    ligne par coup commenté), forment l'explication ;
  - la solution est la ligne principale (python-chess ignore déjà les
    variantes via game.mainline()), à partir du premier coup ; si elle finit
    par un coup qui n'est pas celui d'Alain (voir _camp_alain ci-dessous),
    ce dernier coup n'est pas gardé.

Alain joue TOUJOURS la couleur au trait dans la position de départ, quel
que soit le type ("craintes" veut dire qu'il joue à la place de
l'adversaire) — même règle que l'ajout à la main (docs/contexte/
mes_puzzles.md). Issue #551 : la version précédente attribuait à Alain la
couleur OPPOSÉE au trait pour un puzzle "craintes", ce qui rejetait à tort
tout puzzle "craintes" d'un seul coup ("aucun coup de solution") et
tronquait/enregistrait avec la mauvaise couleur les puzzles plus longs.
Les puzzles "craintes" déjà enregistrés avec la mauvaise couleur ne sont
PAS migrés par cette correction.

L'adversaire est indiqué par Alain au moment d'importer (nom canonique,
utilisé pour la sauvegarde ET la détection de doublon) — une ou plusieurs
autres orthographes de ce même nom, telles qu'elles peuvent apparaître dans
le fichier, sont fournies à part (`noms_adversaire`, texte libre) : choix le
plus simple pour "prévoir que son nom soit écrit de plusieurs façons dans un
même fichier", plutôt qu'un second aller-retour serveur pour choisir parmi
les noms détectés — voir rapport de clôture de l'issue #550.

Le type de chaque puzzle est déduit du camp au trait dans le PGN : "Ses
coups à craindre" si c'est celui de l'adversaire (reconnu par
White/Black + noms_adversaire), sinon "Ses fautes à punir". Aucune
vérification par un moteur — demandé explicitement par l'issue.

Une partie sans position de départ, une position illégale ou un coup
impossible est refusée avec la raison, sans empêcher l'import des autres
(mêmes principes que finale_pgn_import.lister_parties/
finale_demo_add.ajouter_recettes, mais module volontairement indépendant :
« Mes puzzles » n'a pas besoin du reste du mode Finales, et inversement).

Issue #556 : en-tête facultatif `DernierCoup` (ex. `[DernierCoup "g2g4"]`,
case de départ puis case d'arrivée, roque noté par le déplacement du roi) —
le coup qui a mené à la position de départ, affiché (case d'arrivée en
jaune) par la séance « Jouer »/l'écran « Voir ». Revalidé contre `fen_depart`
SEULEMENT par cohérence structurelle (case de départ déjà vide, case
d'arrivée occupée par une pièce du camp qui vient de jouer) — jamais par un
rejeu complet, ce coup n'étant pas de la solution. En-tête absent, illisible
ou incohérent : `dernier_coup_uci` reste None, le puzzle est importé
normalement, sans case jaune (jamais refusé pour cette seule raison).
Puzzle déjà en bibliothèque (doublon) : si l'entrée existante n'a pas encore
de `dernier_coup_uci` et que la partie réimportée en fournit un valide, ce
seul champ est complété dessus (`mes_puzzles_data.modifier`) — nom/textes/
essais inchangés, toujours compté comme un doublon ignoré, mais signalé
(`ignores[i]["coup_complete"]`).
"""

import io
import logging
import re
from dataclasses import dataclass, field

import chess
import chess.pgn

from nicsoft.engine.board_utils import san_ep
from nicsoft.modes.puzzles_perso import mes_puzzles_data

logger = logging.getLogger("PuzzlesImport")

# Mêmes limites que finale_pgn_import.py (texte en octets UTF-8 déjà borné
# côté navigateur, revérifié ici ; nombre de parties lues dans un même
# texte).
MAX_TAILLE_OCTETS = 1_000_000
MAX_PARTIES = 500

_CHESS_PGN_LOGGER = logging.getLogger("chess.pgn")


def _lire_sans_erreur(stream: io.StringIO):
    """chess.pgn.read_game protégé contre toute exception et contre le
    niveau ERROR que python-chess émet pour chaque coup illégal rencontré
    pendant l'analyse (même garde que finale_pgn_import._lire_sans_erreur)."""
    niveau_avant = _CHESS_PGN_LOGGER.level
    _CHESS_PGN_LOGGER.setLevel(logging.CRITICAL)
    try:
        return chess.pgn.read_game(stream)
    except Exception as e:
        logger.warning(f"Partie PGN illisible : {e}")
        return None
    finally:
        _CHESS_PGN_LOGGER.setLevel(niveau_avant)


def _champ_ou_none(headers, cle: str) -> str | None:
    valeur = (headers.get(cle) or "").strip()
    return valeur if valeur and valeur != "?" else None


def lister_parties_brutes(texte: str) -> tuple[list["chess.pgn.Game"], bool]:
    """Lit jusqu'à MAX_PARTIES parties (objets chess.pgn.Game) du texte PGN
    fourni. Retourne (parties, tronque)."""
    stream = io.StringIO(texte)
    parties: list[chess.pgn.Game] = []
    tronque = False
    while True:
        game = _lire_sans_erreur(stream)
        if game is None:
            break
        if len(parties) >= MAX_PARTIES:
            tronque = True
            break
        parties.append(game)
    return parties, tronque


def noms_joueurs(texte: str) -> list[str]:
    """Noms distincts (étiquettes White/Black) rencontrés dans le texte,
    triés — utilisable côté écran pour suggérer les orthographes
    possibles de l'adversaire (non appelé par importer_puzzles ci-dessous,
    qui se fie uniquement à ce qu'Alain indique)."""
    parties, _ = lister_parties_brutes(texte)
    noms = set()
    for g in parties:
        for cle in ("White", "Black"):
            v = _champ_ou_none(g.headers, cle)
            if v:
                noms.add(v)
    return sorted(noms, key=str.casefold)


@dataclass
class PuzzleImporte:
    index: int
    titre: str
    valide: bool
    erreur: str | None = None
    fen_depart: str | None = None
    camp_alain: str | None = None   # "blancs"/"noirs"
    type_: str | None = None        # "fautes"/"craintes"
    solution_sans: list[str] = field(default_factory=list)
    solution_uci: list[str] = field(default_factory=list)
    contexte: str | None = None
    indice: str | None = None
    explication: str | None = None
    lien: str | None = None
    dernier_coup_uci: str | None = None


_INDICE_RE = re.compile(r"Indice\s*:\s*", re.IGNORECASE)
_DERNIER_COUP_RE = re.compile(r"^[a-h][1-8][a-h][1-8][qrbn]?$")


def _lire_dernier_coup(board: "chess.Board", brut: str | None) -> str | None:
    """`board` = position de départ (AVANT tout coup de la solution). None
    si l'en-tête est absent, mal formé, ou incohérent avec cette position
    (case de départ encore occupée, ou case d'arrivée sans pièce du camp qui
    vient de jouer — voir docstring de module) : jamais une raison de rejeter
    la partie elle-même."""
    if not brut:
        return None
    coup = brut.strip().lower()
    if not _DERNIER_COUP_RE.match(coup):
        return None
    try:
        de = chess.parse_square(coup[0:2])
        vers = chess.parse_square(coup[2:4])
    except ValueError:
        return None
    if board.piece_at(de) is not None:
        return None  # case de départ encore occupée
    piece_arrivee = board.piece_at(vers)
    # Le camp qui vient de jouer est l'OPPOSÉ du trait courant (board.turn =
    # celui qui va jouer maintenant, depuis cette position de départ).
    if piece_arrivee is None or piece_arrivee.color == board.turn:
        return None  # case d'arrivée sans pièce du camp qui vient de jouer
    return coup


def _decouper_contexte_indice(intro: str | None) -> tuple[str | None, str | None]:
    if not intro:
        return None, None
    m = _INDICE_RE.search(intro)
    if not m:
        return intro.strip() or None, None
    contexte = intro[:m.start()].strip() or None
    indice = intro[m.end():].strip() or None
    return contexte, indice


def analyser_partie(game: "chess.pgn.Game", index: int, noms_adversaire_norm: set[str]) -> PuzzleImporte:
    """Analyse UNE partie déjà lue (chess.pgn.Game) — voir règles détaillées
    dans la docstring de module. Ne lève jamais d'exception : toute
    anomalie donne une PuzzleImporte invalide avec une raison."""
    headers = game.headers
    titre = _champ_ou_none(headers, "Event") or f"Puzzle {index + 1}"

    if not _champ_ou_none(headers, "FEN"):
        return PuzzleImporte(index, titre, False, erreur="sans position de départ (étiquette FEN absente)")

    try:
        board = game.board()
    except ValueError as e:
        return PuzzleImporte(index, titre, False, erreur=f"position de départ illégale ({e})")
    if not board.is_valid():
        return PuzzleImporte(index, titre, False, erreur="position de départ illégale")
    fen_depart = board.fen()

    if game.errors:
        return PuzzleImporte(
            index, titre, False,
            erreur=f"coup impossible depuis la position de départ (demi-coup numéro {len(list(game.mainline_moves())) + 1})",
        )

    mainline = list(game.mainline())
    if not mainline:
        return PuzzleImporte(index, titre, False, erreur="aucun coup")

    # Revalidation stricte depuis fen_depart (même précaution que
    # finale_pgn_import._lire_une_partie) + extraction SAN/UCI/couleur de
    # chaque demi-coup.
    verif = chess.Board(fen_depart)
    sans: list[str] = []
    ucis: list[str] = []
    couleurs: list[bool] = []
    commentaires: list[str | None] = []
    for i, node in enumerate(mainline, start=1):
        move = node.move
        if move not in verif.legal_moves:
            return PuzzleImporte(index, titre, False, erreur=f"coup impossible (demi-coup numéro {i})")
        couleurs.append(verif.turn)
        sans.append(san_ep(verif, move))
        ucis.append(move.uci())
        verif.push(move)
        commentaires.append((node.comment or "").strip() or None)

    blancs = _champ_ou_none(headers, "White")
    noirs = _champ_ou_none(headers, "Black")
    adversaire_est_blancs = blancs is not None and mes_puzzles_data.normaliser_nom(blancs) in noms_adversaire_norm
    adversaire_est_noirs = noirs is not None and mes_puzzles_data.normaliser_nom(noirs) in noms_adversaire_norm
    trait_est_adversaire = (
        (board.turn == chess.WHITE and adversaire_est_blancs)
        or (board.turn == chess.BLACK and adversaire_est_noirs)
    )
    type_ = "craintes" if trait_est_adversaire else "fautes"
    # Alain joue TOUJOURS la couleur au trait dans la position de départ,
    # quel que soit le type ("craintes" = il joue à la place de
    # l'adversaire) — même règle que l'ajout à la main (camp_alain_blancs
    # ne doit jamais dépendre de `type_`, voir docs/contexte/mes_puzzles.md).
    camp_alain_blancs = board.turn

    # Le dernier coup n'est gardé que s'il est celui d'Alain (voir docstring
    # de module) — comparaison par couleur, pas par index pair/impair : la
    # solution peut commencer par les Noirs.
    if couleurs and couleurs[-1] != camp_alain_blancs:
        sans, ucis, commentaires = sans[:-1], ucis[:-1], commentaires[:-1]
    if not sans:
        return PuzzleImporte(
            index, titre, False,
            erreur="aucun coup de solution pour Alain (après retrait du dernier coup adverse)",
        )

    contexte, indice = _decouper_contexte_indice((game.comment or "").strip() or None)
    explication = "\n".join(c for c in commentaires if c) or None

    lien = _champ_ou_none(headers, "Site")
    if lien and not lien.startswith("https://"):
        lien = None

    dernier_coup_uci = _lire_dernier_coup(board, _champ_ou_none(headers, "DernierCoup"))

    return PuzzleImporte(
        index=index, titre=titre, valide=True, fen_depart=fen_depart,
        camp_alain="blancs" if camp_alain_blancs else "noirs", type_=type_,
        solution_sans=sans, solution_uci=ucis,
        contexte=contexte, indice=indice, explication=explication, lien=lien,
        dernier_coup_uci=dernier_coup_uci,
    )


def importer_puzzles(texte: str, adversaire: str, noms_adversaire: list[str] | None = None) -> dict:
    """Importe tout un lot (une ou plusieurs parties) — jamais d'exception,
    jamais bloqué par une partie fautive. Retourne {"ajoutes": [{"titre"}],
    "ignores": [{"titre"}], "refuses": [{"titre","raison"}], "tronque":
    bool} — "ignores" = doublon (même adversaire, même position) déjà
    présent dans la bibliothèque OU plus tôt dans ce même lot, jamais
    réécrit. `adversaire` (nom canonique de sauvegarde) compte toujours
    lui-même comme une orthographe valide, en plus de `noms_adversaire`."""
    adversaire = (adversaire or "").strip()
    if not adversaire:
        return {"ajoutes": [], "ignores": [], "refuses": [], "tronque": False, "adversaire_manquant": True}

    noms_norm = {mes_puzzles_data.normaliser_nom(n) for n in (noms_adversaire or []) if (n or "").strip()}
    noms_norm.add(mes_puzzles_data.normaliser_nom(adversaire))

    parties, tronque = lister_parties_brutes(texte)

    # cle -> entrée existante (jamais seulement un set : issue #556, une
    # entrée déjà en bibliothèque sans dernier_coup_uci peut être complétée
    # par un réimport du même fichier, voir docstring de module).
    cles_existantes: dict[tuple[str, tuple[str, bool]], dict] = {}
    for e in mes_puzzles_data.lister():
        try:
            cle_e = mes_puzzles_data.position_cle(chess.Board(e.get("fen", "")))
        except Exception:
            continue
        cles_existantes[(mes_puzzles_data.normaliser_nom(e.get("adversaire", "")), cle_e)] = e
    cles_du_lot: set[tuple[str, tuple[str, bool]]] = set()

    ajoutes: list[dict] = []
    ignores: list[dict] = []
    refuses: list[dict] = []

    for i, game in enumerate(parties):
        p = analyser_partie(game, i, noms_norm)
        if not p.valide:
            refuses.append({"titre": p.titre, "raison": p.erreur})
            continue

        cle = (mes_puzzles_data.normaliser_nom(adversaire), mes_puzzles_data.position_cle(chess.Board(p.fen_depart)))
        existante = cles_existantes.get(cle)
        if existante is not None or cle in cles_du_lot:
            ignore = {"titre": p.titre}
            if (
                existante is not None and p.dernier_coup_uci and not existante.get("dernier_coup_uci")
                and mes_puzzles_data.modifier(existante["id"], dernier_coup_uci=p.dernier_coup_uci)
            ):
                ignore["coup_complete"] = True
            ignores.append(ignore)
            continue
        cles_du_lot.add(cle)

        entree = mes_puzzles_data.ajouter(
            nom=p.titre, adversaire=adversaire, type_=p.type_, fen=p.fen_depart, camp_alain=p.camp_alain,
            solution_sans=p.solution_sans, solution_uci=p.solution_uci,
            contexte=p.contexte or "", indice=p.indice or "", explication=p.explication or "", lien=p.lien or "",
            dernier_coup_uci=p.dernier_coup_uci,
        )
        if entree is None:
            refuses.append({"titre": p.titre, "raison": "échec d'enregistrement (bibliothèque abîmée ?)"})
            continue
        ajoutes.append({"titre": p.titre})

    return {"ajoutes": ajoutes, "ignores": ignores, "refuses": refuses, "tronque": tronque}

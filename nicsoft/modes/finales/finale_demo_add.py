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
import shutil
import unicodedata
from pathlib import Path

import chess
import chess.pgn

from nicsoft import config
from nicsoft.engine.board_utils import pgn_moves_played, pgn_valeur_entete, san_ep, san_sans_ep
from nicsoft.modes.finales import finale_demos, finale_pgn_import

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
    plantage.

    Issue #526, défaut 3 : une partie SANS AUCUN coup (`partie.ucis` vide)
    est une PartieImportee valide au sens de finale_pgn_import.py (aucune
    erreur de lecture), mais ne peut structurellement pas devenir une
    recette (ecrire_pgn_demo_recette refuse une suite vide) — refusée ICI
    explicitement, avec une raison dédiée, plutôt que de laisser l'appelant
    tenter l'écriture et essuyer un ValueError non traité."""
    if not partie.ucis:
        return None, "aucun coup (partie vide)"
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
    nom_finale: str, fen_depart: str, sans: list[str], titre: str,
    commentaire_intro: str | None = None, commentaires: list[str | None] | None = None,
) -> Path:
    """Écrit un nouveau fichier PGN de démonstration dans
    config.FINALE_DEMOS_DIR, même format que celui lu par finale_demos.py —
    voir finale_pgn_import.ecrire_pgn_demo, dont ce module reprend le
    principe mais PAS le nommage (numéro libre suivant + nom de la finale
    ici, jamais un nom dérivé d'un champ texte fourni par le client : cette
    fonctionnalité n'en expose aucun).

    `nom_finale` ne sert plus QU'AU NOM DE FICHIER (nommer_fichier_demo) —
    `titre`, lui, devient l'étiquette Event du PGN (issue #526, défaut 2 :
    avant cette issue, toutes les recettes d'une même finale recevaient le
    même Event "Recette — <nom_finale>", indistinguables dans le menu
    « Ligne » ; le calcul d'un titre PAR RECETTE est désormais à la charge
    de l'appelant, voir ajouter_recettes ci-dessous). `titre` passe par
    board_utils.pgn_valeur_entete (défaut 4 : un guillemet dans le titre
    produisait une étiquette PGN mal formée, python-chess n'échappant
    jamais les valeurs qu'il écrit).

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
    game.headers["Event"] = pgn_valeur_entete(titre)
    game.headers["Result"] = "*"
    if commentaire_intro:
        game.comment = commentaire_intro
    board = chess.Board(fen_depart)
    node = game
    for i, san in enumerate(sans):
        # Défaut 1 : `san` peut porter le suffixe " e.p." (san_ep(), voir
        # ligne_pour_finale ci-dessus) — jamais reconnu par parse_san, qui
        # levait alors une exception et faisait planter l'écriture dès
        # qu'une ligne contenait une prise en passant.
        move = board.parse_san(san_sans_ep(san))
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


# =============================================================================
# Issue #526 — « Garder une trace », étape 6 (1/2) : ajouter/lister/
# supprimer des recettes depuis l'écran de choix des finales. Orchestration
# complète de l'ajout (classement + titre + écriture), jamais appelée
# ailleurs que par le câblage serveur (core/game_manager_modes/finales.py).
# =============================================================================

_LIGNE_NUMERO_RE = re.compile(r"^Ligne (\d+)$")

# Nombre de demi-coups montrés dans l'aperçu d'une recette (liste de
# gestion) — assez pour la reconnaître, jamais la ligne entière.
APERCU_MAX_DEMI_COUPS = 6


def _prochain_titre_ligne(titres_existants: set[str]) -> str:
    """« Ligne N » avec le premier N libre (issue #526, point 9) — numéros
    déjà utilisés par CETTE finale lus dans `titres_existants` (titres de
    lignes déjà déposées, valides ou non, PLUS ceux déjà attribués plus tôt
    dans le même lot d'ajout — voir ajouter_recettes)."""
    numeros = set()
    for titre in titres_existants:
        m = _LIGNE_NUMERO_RE.match(titre)
        if m:
            numeros.add(int(m.group(1)))
    n = 1
    while n in numeros:
        n += 1
    return f"Ligne {n}"


def _titre_recette(event_brut: str | None, titres_existants: set[str]) -> str:
    """Titre d'une nouvelle recette (issue #526, point 9) : l'étiquette
    Event du PGN importé si présente et réelle (`event_brut`, voir
    finale_pgn_import.PartieImportee.event — JAMAIS `partie.titre`, qui
    substitue déjà "Partie N" à une étiquette absente, ce qui ne doit
    jamais passer pour un vrai titre), sinon "Ligne N" avec le premier
    numéro libre pour cette finale (_prochain_titre_ligne). Si le titre
    obtenu est déjà utilisé par cette finale (`titres_existants`), un
    suffixe " (2)", " (3)"... est ajouté jusqu'à trouver un titre libre —
    défaut 2 de l'issue : avant elle, toutes les recettes d'une même finale
    recevaient exactement le même Event, indistinguables dans le menu
    « Ligne »."""
    base = pgn_valeur_entete((event_brut or "").strip()).strip() or _prochain_titre_ligne(titres_existants)
    if base not in titres_existants:
        return base
    n = 2
    while f"{base} ({n})" in titres_existants:
        n += 1
    return f"{base} ({n})"


def ajouter_recettes(nom_finale: str, board_finale: chess.Board, texte: str) -> dict:
    """Ajoute en une fois toutes les parties de `texte` (PGN, une ou
    plusieurs parties) qui partent EXACTEMENT de `board_finale` (pièces +
    trait) et dont les coups sont légaux — issue #526, points B.6/B.7/B.8.
    `texte` est déjà borné en taille par l'appelant (voir
    finale_pgn_import.MAX_TAILLE_OCTETS, même limite que l'écran « Nouvelle
    position ») ; le nombre de parties lues reste plafonné par
    finale_pgn_import.lister_parties (MAX_PARTIES) — jamais revérifié ici.

    Retourne {"ajoutees": [{"titre","fichier"}...], "refusees":
    [{"titre","raison_key"}...], "tronque": bool} — jamais d'exception :
    toute partie qui ne peut pas devenir une recette (position différente,
    illisible/illégale, sans aucun coup, ou doublon d'une recette déjà
    présente OU d'une autre partie du MÊME texte) est refusée avec une
    clé i18n, sans bloquer les autres. Jamais de proposition de changer la
    position de la finale (hors périmètre de cette fonctionnalité). Un
    fichier n'est JAMAIS réécrit : chaque recette ajoutée est un nouveau
    fichier (nommer_fichier_demo, numéro libre suivant).

    Issue #527, défaut A.4 : les recettes déjà présentes (répertoire ET
    contenu de chaque fichier) sont lues UNE SEULE FOIS pour tout l'ajout,
    quel que soit le nombre de parties du texte — avant ce correctif,
    nom_doublon() relisait tout le dossier (lister_lignes_demo) PLUS chaque
    fichier valide PAR PARTIE À AJOUTER (une ligne de démonstration de
    nom_doublon), rendant l'ajout quadratique en nombre de parties (mesuré :
    60 lignes ~13s, 200 lignes ~2min, voir rapport de clôture)."""
    parties, tronque = finale_pgn_import.lister_parties(texte)
    matching, wrong_position, invalides = filtrer_parties_pour_finale(parties, board_finale)

    lignes_existantes = finale_demos.lister_lignes_demo(board_finale)
    titres_existants = {l["titre"] for l in lignes_existantes}
    ucis_existants: list[list[str]] = []
    for ligne in lignes_existantes:
        if not ligne["valide"]:
            continue
        chemin = Path(config.FINALE_DEMOS_DIR) / ligne["fichier"]
        moves = finale_demos.charger_ligne_demo(chemin, board_finale)
        if moves is not None:
            ucis_existants.append([m.uci() for m in moves])
    ucis_du_lot: list[list[str]] = []

    ajoutees: list[dict] = []
    refusees: list[dict] = []

    for p in wrong_position:
        refusees.append({"titre": p.titre, "raison_key": "position_differente"})
    for p in invalides:
        refusees.append({"titre": p.titre, "raison_key": "illisible"})

    for p in matching:
        if not p.ucis:
            refusees.append({"titre": p.titre, "raison_key": "aucun_coup"})
            continue
        sans, raison = ligne_pour_finale(p, board_finale)
        if raison is not None or not sans:
            refusees.append({"titre": p.titre, "raison_key": "coup_illegal"})
            continue
        if p.ucis in ucis_du_lot or p.ucis in ucis_existants:
            refusees.append({"titre": p.titre, "raison_key": "doublon"})
            continue

        titre = _titre_recette(p.event, titres_existants)
        titres_existants.add(titre)
        ucis_du_lot.append(p.ucis)

        chemin = ecrire_pgn_demo_recette(
            nom_finale, board_finale.fen(), sans, titre,
            commentaire_intro=p.commentaire_intro, commentaires=p.commentaires,
        )
        ajoutees.append({"titre": titre, "fichier": chemin.name})

    return {"ajoutees": ajoutees, "refusees": refusees, "tronque": tronque}


def _apercu_numerote(commence_par_noir: bool, sans: list[str]) -> list[str]:
    """Aperçu numéroté façon PGN (issue #527, défaut A.5) : "N. <coup>" pour
    un coup des Blancs, "N... <coup>" seulement pour le TOUT PREMIER coup de
    l'aperçu si la ligne commence par les Noirs (un coup noir suivant n'a
    jamais besoin de son numéro, déjà donné par le coup blanc précédent).
    `sans` est déjà en SAN (san_ep) depuis la position de départ réelle."""
    tokens = []
    for i, san in enumerate(sans):
        demi_depuis_blancs = i + (1 if commence_par_noir else 0)
        numero = demi_depuis_blancs // 2 + 1
        if demi_depuis_blancs % 2 == 0:
            tokens.append(f"{numero}. {san}")
        elif i == 0:
            tokens.append(f"{numero}... {san}")
        else:
            tokens.append(san)
    return tokens


def lister_recettes_pour_gestion(board_finale: chess.Board) -> list[dict]:
    """Recettes de CETTE finale pour le panneau « Recettes » de l'écran de
    choix (issue #526, point A.3) — réutilise finale_demos.lister_lignes_demo
    tel quel pour fichier/titre/nombre de demi-coups/validité, en ajoutant :
      - "raison_invalide_key" : clé i18n générique ("ligne invalide, non
        utilisée") si la ligne n'est pas valide, None sinon — JAMAIS la
        raison brute en français (`raison_invalide` d'origine, retirée).
      - "nb_coups" : nombre de COUPS COMPLETS de la ligne entière (issue
        #527, défaut A.5 — "nb_demi_coups" compte les demi-coups, affiché
        tel quel à tort par l'écran avant cette issue : "1... d5 2. exd6
        Kd7", 3 demi-coups, s'annonçait "3 coups" au lieu de 2) — même règle
        que le reste d'AlChess (board_utils.pgn_moves_played), avec un
        demi-coup virtuel ajouté si la ligne commence par les Noirs (une
        ligne qui commence par "1... d5" compte comme 1 coup complet dès ce
        seul demi-coup, le numéro "1" n'attendant alors aucune réponse des
        Blancs). None pour une ligne invalide (jamais calculé, la raison
        suffit, comme pour "apercu" ci-dessous).
      - "apercu" : les APERCU_MAX_DEMI_COUPS premiers coups d'une ligne
        VALIDE, déjà NUMÉROTÉS façon PGN (_apercu_numerote ci-dessus, ex.
        "1... d5", "2. exd6") — liste vide pour une ligne invalide (jamais
        recalculé, la raison suffit).
      - "apercu_tronque" : True si la ligne continue au-delà de l'aperçu."""
    resultat = []
    commence_par_noir = board_finale.turn == chess.BLACK
    for ligne in finale_demos.lister_lignes_demo(board_finale):
        entry = dict(ligne)
        entry.pop("raison_invalide", None)
        entry["raison_invalide_key"] = None if ligne["valide"] else "finales.recettes.ligne_invalide"
        apercu: list[str] = []
        apercu_tronque = False
        nb_coups = None
        if ligne["valide"]:
            chemin = Path(config.FINALE_DEMOS_DIR) / ligne["fichier"]
            moves = finale_demos.charger_ligne_demo(chemin, board_finale)
            if moves:
                nb_coups = pgn_moves_played(len(moves) + (1 if commence_par_noir else 0))
                board = board_finale.copy()
                sans: list[str] = []
                for move in moves[:APERCU_MAX_DEMI_COUPS]:
                    sans.append(san_ep(board, move))
                    board.push(move)
                apercu = _apercu_numerote(commence_par_noir, sans)
                apercu_tronque = len(moves) > APERCU_MAX_DEMI_COUPS
        entry["nb_coups"] = nb_coups
        entry["apercu"] = apercu
        entry["apercu_tronque"] = apercu_tronque
        resultat.append(entry)
    return resultat


def supprimer_recette(board_finale: chess.Board, fichier: str) -> bool:
    """Supprime UNE recette de `board_finale` (issue #526, points C.11 à
    C.13) — EN LA DÉPLAÇANT vers un sous-dossier "supprimees" de
    config.FINALE_DEMOS_DIR (jamais un vrai effacement), sans jamais
    écraser un fichier déjà présent là (suffixe numérique croissant, même
    convention que finale_pgn_import._chemin_disponible). Ce sous-dossier
    n'est jamais lu par trouver_pgn_demo/lister_lignes_demo (parcours non
    récursif, voir leur docstring) : ni la finale ni les autres recettes ne
    changent.

    `fichier` doit être EXACTEMENT le nom d'un fichier de la liste des
    recettes de CETTE finale (valide ou non — revérifié via
    finale_demos.lister_lignes_demo, jamais une confiance dans ce que le
    client a pu envoyer) : retourne False sans rien déplacer sinon — jamais
    un chemin, jamais le fichier d'une autre finale (point 12).

    Issue #527, défaut A.6 : un `fichier` qui n'est pas un texte (liste,
    dict... un client hostile peut envoyer n'importe quelle valeur JSON)
    faisait lever un TypeError ("unhashable type") sur le test d'
    appartenance à l'ensemble `noms_valides` ci-dessous, au lieu d'être
    refusé comme tout autre nom inconnu — revérifié explicitement en tout
    premier, avant ce test."""
    if not isinstance(fichier, str):
        return False
    noms_valides = {l["fichier"] for l in finale_demos.lister_lignes_demo(board_finale)}
    if fichier not in noms_valides:
        return False
    source = Path(config.FINALE_DEMOS_DIR) / fichier
    if not source.is_file():
        return False

    corbeille = Path(config.FINALE_DEMOS_DIR) / "supprimees"
    corbeille.mkdir(parents=True, exist_ok=True)
    destination = corbeille / source.name
    n = 2
    while destination.exists():
        destination = corbeille / f"{source.stem}_{n}{source.suffix}"
        n += 1

    shutil.move(str(source), str(destination))
    logger.info(f"Recette supprimée (déplacée vers {destination}) : {source.name}")
    return True

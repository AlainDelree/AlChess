"""
nicsoft/modes/finales/finale_pgn_import.py — AlChess (issue #464, socle B bis)
Portage quasi à l'identique de finale_pgn_import.py (ChessCoach, issue #163).

Analyse et validation d'un PGN (texte brut, jamais un chemin fourni par le
client) : liste les parties contenues, valide la ligne principale de la
partie choisie (coups légaux depuis la position de départ, FEN/SetUp pris
en compte), et calcule la position après chaque demi-coup pour que
l'appelant puisse naviguer dans la ligne (choix du point de départ de
l'entrée) sans round-trip supplémentaire.

Les PGN réels sont de qualité inégale : ce module ne corrige jamais une
ligne fautive, il la rejette avec un message précis (fichier/partie +
numéro du coup fautif) — voir `lister_parties`. Seule la ligne principale
est retenue (python-chess ignore déjà les variantes et commentaires via
`game.mainline_moves()`).

Ce module ne touche JAMAIS la bibliothèque de finales (l'écriture de
l'entrée réutilise `finales.add_finale`, appelée par l'éventuel appelant
serveur) : seules les fonctions de lecture/validation ci-dessous, et
`ecrire_pgn_demo`/`trouver_doublon` qui n'écrivent, elles, QUE le fichier
PGN de démonstration — jamais avant une confirmation explicite transmise
par l'appelant.
"""

import io
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import chess
import chess.pgn

from nicsoft import config
from nicsoft.engine.board_utils import pgn_valeur_entete, san_ep, san_sans_ep
from nicsoft.modes.finales import finale_demos

logger = logging.getLogger("FinalePgnImport")

# Taille maximale du texte PGN accepté — en octets UTF-8, vérifiée par
# l'appelant avant même d'atteindre ce module.
MAX_TAILLE_OCTETS = 1_000_000

# Nombre maximal de parties lues dans un même fichier/texte — au-delà,
# lister_parties s'arrête et signale la troncature plutôt que de lire un
# livre entier en mémoire.
MAX_PARTIES = 200


@dataclass
class PartieImportee:
    """Une partie du PGN fourni, telle que présentée à l'appelant (liste) ou
    chargée en détail (sélection) — voir lister_parties/charger_partie."""
    index: int
    titre: str
    blancs: str | None
    noirs: str | None
    resultat: str | None
    nb_coups: int          # demi-coups de la ligne principale lus (y compris avant une éventuelle erreur)
    valide: bool
    erreur: str | None
    # Étiquette Event BRUTE du fichier (issue #526) : None si absente ou
    # valant "?" — DISTINCT de `titre` ci-dessus, qui la remplace déjà par
    # "Partie N" dans ce cas (voir _titre_partie) : un appelant qui a besoin
    # de savoir si un VRAI titre a été fourni (ex. finale_demo_add.py,
    # titre d'une recette) doit lire ce champ, jamais `titre`.
    event: str | None = None
    fen_depart: str | None = None
    sans: list[str] = field(default_factory=list)   # ligne principale en SAN depuis fen_depart
    ucis: list[str] = field(default_factory=list)   # mêmes coups en UCI
    fens: list[str] = field(default_factory=list)   # fens[0] = fen_depart, fens[i] = position après le i-ème coup
    # Commentaires PGN de la ligne principale, déjà nettoyés
    # (finale_demos.nettoyer_commentaire) — commentaire_intro est celui
    # placé avant le premier coup du FICHIER ENTIER (valable seulement si la
    # démonstration enregistrée démarre au tout premier coup, ply=0) ;
    # commentaires[i] est celui du (i+1)-ème coup (après ce coup), même
    # index que sans/ucis. Jamais affichés pendant la navigation de l'import
    # lui-même — lus seulement au moment d'écrire le PGN de démonstration.
    commentaire_intro: str | None = None
    commentaires: list[str | None] = field(default_factory=list)

    def resume(self) -> dict:
        """Forme légère (sans sans/ucis/fens) pour la liste des parties."""
        return {
            "index": self.index,
            "titre": self.titre,
            "blancs": self.blancs,
            "noirs": self.noirs,
            "resultat": self.resultat,
            "nb_coups": self.nb_coups,
            "valide": self.valide,
            "erreur": self.erreur,
        }

    def detail(self) -> dict:
        """Forme complète (avec fens/sans/ucis), pour une partie déjà
        validée (valide=True) — ne doit jamais être appelée sur une partie
        invalide par l'appelant."""
        d = self.resume()
        d.update({"fen_depart": self.fen_depart, "sans": self.sans, "ucis": self.ucis, "fens": self.fens})
        return d


_ENTETE_RE = re.compile(r'^\s*\[\w+\s+"', re.MULTILINE)


def _repere_un_entete_quelconque(texte_brut: str) -> bool:
    """True si `texte_brut` contient au moins une étiquette PGN reconnaissable
    (`[Clé "Valeur"]`) — sert uniquement à distinguer un texte non-PGN d'une
    vraie partie sans coup (voir _lire_une_partie)."""
    return _ENTETE_RE.search(texte_brut) is not None


def _titre_partie(headers, index: int) -> str:
    event = (headers.get("Event") or "").strip()
    if event and event != "?":
        return event
    return f"Partie {index + 1}"


def _champ_ou_none(headers, cle: str) -> str | None:
    valeur = (headers.get(cle) or "").strip()
    return valeur if valeur and valeur != "?" else None


_CHESS_PGN_LOGGER = logging.getLogger("chess.pgn")


def _lire_sans_erreur(stream: io.StringIO):
    """chess.pgn.read_game protégé contre toute exception et contre le
    niveau ERROR que le logger "chess.pgn" de python-chess émet pour
    chaque coup illégal rencontré pendant l'analyse (relevé explicitement
    dans sa propre documentation : logging.getLogger("chess.pgn")
    .setLevel(logging.CRITICAL)) — attendu ici sur du PGN réel de qualité
    inégale, jamais une vraie anomalie à faire remonter dans les journaux
    du serveur. None si le flux est épuisé OU si la lecture a levé une
    exception."""
    niveau_avant = _CHESS_PGN_LOGGER.level
    _CHESS_PGN_LOGGER.setLevel(logging.CRITICAL)
    try:
        return chess.pgn.read_game(stream)
    except Exception as e:
        logger.warning(f"Partie PGN illisible : {e}")
        return None
    finally:
        _CHESS_PGN_LOGGER.setLevel(niveau_avant)


def _retirer_variantes_et_commentaires(mouvements: str) -> str:
    """Retire du texte des coups ("movetext") toute variante entre
    parenthèses et tout commentaire ({...} ou ;jusqu'à la fin de la ligne)
    — AVANT tout nouveau passage par chess.pgn.read_game, plutôt que de se
    fier à game.mainline_moves()/game.errors sur le texte brut : une
    variante qui contient elle-même un coup illégal corrompt le suivi de
    position de python-chess pour le reste de la ligne PRINCIPALE elle-même
    (les coups mainline suivants, pourtant légaux, sont alors signalés
    illégaux à tort, depuis la position de DÉPART non rejouée). Gère les
    parenthèses/accolades imbriquées (profondeur, pas de simple regex non
    récursive)."""
    resultat = []
    profondeur_parenthese = 0
    profondeur_accolade = 0
    en_commentaire_ligne = False
    for ch in mouvements:
        if en_commentaire_ligne:
            if ch == "\n":
                en_commentaire_ligne = False
                resultat.append(ch)
            continue
        if ch == "{":
            profondeur_accolade += 1
            continue
        if ch == "}":
            if profondeur_accolade > 0:
                profondeur_accolade -= 1
            continue
        if profondeur_accolade > 0:
            continue
        if ch == "(":
            profondeur_parenthese += 1
            continue
        if ch == ")":
            if profondeur_parenthese > 0:
                profondeur_parenthese -= 1
            continue
        if profondeur_parenthese > 0:
            continue
        if ch == ";":
            en_commentaire_ligne = True
            continue
        resultat.append(ch)
    return "".join(resultat)


def _retirer_variantes_garder_commentaires_mainline(mouvements: str) -> str:
    """Comme _retirer_variantes_et_commentaires ci-dessus (variantes entre
    parenthèses et commentaires ";jusqu'à fin de ligne" retirés, même suivi
    de profondeur), mais CONSERVE les commentaires entre accolades de la
    ligne PRINCIPALE (profondeur_parenthese == 0) — utilisée UNIQUEMENT pour
    extraire les commentaires (_extraire_commentaires_mainline ci-dessous),
    jamais pour la validation des coups (qui continue de passer par
    _retirer_variantes_et_commentaires, inchangée : aucun risque qu'un
    commentaire conservé ici perturbe la légalité d'une ligne —
    chess.pgn.read_game les ignore déjà pour mainline_moves())."""
    resultat = []
    profondeur_parenthese = 0
    profondeur_accolade = 0
    en_commentaire_ligne = False
    for ch in mouvements:
        if en_commentaire_ligne:
            if ch == "\n":
                en_commentaire_ligne = False
                resultat.append(ch)
            continue
        if ch == "{":
            profondeur_accolade += 1
            if profondeur_parenthese == 0:
                resultat.append(ch)
            continue
        if ch == "}":
            if profondeur_accolade > 0:
                profondeur_accolade -= 1
            if profondeur_parenthese == 0:
                resultat.append(ch)
            continue
        if profondeur_accolade > 0:
            if profondeur_parenthese == 0:
                resultat.append(ch)
            continue
        if ch == "(":
            profondeur_parenthese += 1
            continue
        if ch == ")":
            if profondeur_parenthese > 0:
                profondeur_parenthese -= 1
            continue
        if profondeur_parenthese > 0:
            continue
        if ch == ";":
            en_commentaire_ligne = True
            continue
        resultat.append(ch)
    return "".join(resultat)


def _extraire_commentaires_mainline(texte_brut: str, nb_coups: int) -> tuple[str | None, list[str | None]]:
    """Commentaires de la ligne principale du texte PGN brut D'UNE SEULE
    partie — même principe que finale_demos.charger_commentaires_demo, mais
    depuis un texte déjà en mémoire plutôt qu'un fichier : sépare
    étiquettes/movetext (même convention que _assainir_partie), nettoie le
    movetext avec _retirer_variantes_garder_commentaires_mainline (variantes
    retirées, commentaires de la ligne principale conservés), puis relit ce
    texte nettoyé avec chess.pgn.read_game et parcourt UNIQUEMENT la
    première variante à chaque nœud (jamais une variante). `nb_coups` doit
    être le nombre de coups de la ligne principale déjà validée (moves) —
    la liste de commentaires est toujours de cette longueur (tronquée ou
    complétée par None), jamais plus ni moins.

    Chaque commentaire passe par finale_demos.nettoyer_commentaire (balises
    techniques retirées, longueur limitée, None si vide après nettoyage).
    (None, [None] * nb_coups) si ce second parsing échoue — cas limite,
    jamais un plantage (le texte original a déjà réussi à être parsé une
    première fois par l'appelant à ce stade)."""
    separateur = texte_brut.find("\n\n")
    if separateur == -1:
        entetes, mouvements = texte_brut, ""
    else:
        entetes, mouvements = texte_brut[:separateur], texte_brut[separateur + 2:]
    texte_nettoye = entetes + "\n\n" + _retirer_variantes_garder_commentaires_mainline(mouvements)

    game = _lire_sans_erreur(io.StringIO(texte_nettoye))
    if game is None:
        return None, [None] * nb_coups

    intro = finale_demos.nettoyer_commentaire(game.comment)
    commentaires: list[str | None] = []
    node = game
    while node.variations and len(commentaires) < nb_coups:
        node = node.variations[0]
        commentaires.append(finale_demos.nettoyer_commentaire(node.comment))
    while len(commentaires) < nb_coups:
        commentaires.append(None)
    return intro, commentaires


def _assainir_partie(texte_brut: str) -> str:
    """Sépare le bloc d'étiquettes (`[Clé "Valeur"]`) du movetext (séparés
    par la première ligne vide, structure PGN standard) et ne nettoie QUE
    le movetext — une étiquette peut légitimement contenir des parenthèses
    (ex. [Event "Open (blitz)"]), jamais retirées."""
    separateur = texte_brut.find("\n\n")
    if separateur == -1:
        return texte_brut
    entetes = texte_brut[:separateur]
    mouvements = texte_brut[separateur + 2:]
    return entetes + "\n\n" + _retirer_variantes_et_commentaires(mouvements)


def _lire_une_partie(stream: io.StringIO, index: int) -> PartieImportee | None:
    """Lit la prochaine partie du flux PGN, None si le flux est épuisé. Ne
    lève jamais d'exception : toute anomalie de lecture donne une
    PartieImportee invalide plutôt qu'un crash de tout l'import.

    Premier passage (sur le flux partagé, texte éventuellement non
    nettoyé) : seulement pour délimiter cette partie dans le texte complet
    (stream.tell() avant/après) — ses propres mainline_moves()/errors ne
    sont PAS utilisés (voir _retirer_variantes_et_commentaires). Second
    passage, sur le texte isolé de cette seule partie après nettoyage du
    movetext : celui-ci fait foi pour les en-têtes, la ligne principale et
    sa validité."""
    debut = stream.tell()
    repere = _lire_sans_erreur(stream)
    if repere is None:
        return None
    texte_brut = stream.getvalue()[debut:stream.tell()]

    game = _lire_sans_erreur(io.StringIO(_assainir_partie(texte_brut)))
    if game is None:
        return PartieImportee(
            index=index, titre=f"Partie {index + 1}", blancs=None, noirs=None, resultat=None,
            nb_coups=0, valide=False, erreur="Partie illisible (PGN malformé).",
        )

    # chess.pgn.read_game est très permissif : du texte qui n'est PAS du
    # PGN du tout (prose quelconque) ne renvoie PAS None mais une "partie"
    # fantôme, en-têtes toutes par défaut, sans aucun coup — indiscernable
    # d'une vraie partie si on ne vérifie que mainline_moves()/errors. Une
    # partie sans AUCUNE étiquette ET sans AUCUN coup (ni erreur de coup)
    # est donc traitée comme "pas une partie" plutôt qu'une fausse position
    # de départ standard silencieuse (texte non-PGN, voir tests).
    if not _repere_un_entete_quelconque(texte_brut) and not list(game.mainline_moves()) and not game.errors:
        return None

    headers = game.headers
    titre = _titre_partie(headers, index)
    event = _champ_ou_none(headers, "Event")
    blancs = _champ_ou_none(headers, "White")
    noirs = _champ_ou_none(headers, "Black")
    resultat = _champ_ou_none(headers, "Result") or "*"

    try:
        board = game.board()
    except ValueError as e:
        return PartieImportee(
            index=index, titre=titre, blancs=blancs, noirs=noirs, resultat=resultat,
            nb_coups=0, valide=False, event=event,
            erreur=f"{titre} : position de départ (FEN) illégale ({e}).",
        )
    if not board.is_valid():
        return PartieImportee(
            index=index, titre=titre, blancs=blancs, noirs=noirs, resultat=resultat,
            nb_coups=0, valide=False, event=event,
            erreur=f"{titre} : position de départ (FEN) illégale.",
        )
    fen_depart = board.fen()

    moves = list(game.mainline_moves())
    if game.errors:
        return PartieImportee(
            index=index, titre=titre, blancs=blancs, noirs=noirs, resultat=resultat,
            nb_coups=len(moves), valide=False, event=event,
            erreur=(
                f"{titre} : coup illégal depuis la position de départ "
                f"(demi-coup numéro {len(moves) + 1})."
            ),
        )

    # Revalidation stricte depuis fen_depart (même position que celle utilisée
    # ci-dessus pour board.mainline_moves() au parsing — mais explicite, même
    # précaution que finale_demos.charger_ligne_demo) + calcul des FEN
    # intermédiaires pour la navigation côté appelant.
    verif = chess.Board(fen_depart)
    sans: list[str] = []
    ucis: list[str] = []
    fens: list[str] = [fen_depart]
    for i, move in enumerate(moves, start=1):
        if move not in verif.legal_moves:
            return PartieImportee(
                index=index, titre=titre, blancs=blancs, noirs=noirs, resultat=resultat,
                nb_coups=i - 1, valide=False, event=event,
                erreur=f"{titre} : coup illégal depuis la position de départ (demi-coup numéro {i}).",
            )
        sans.append(san_ep(verif, move))
        verif.push(move)
        ucis.append(move.uci())
        fens.append(verif.fen())

    # Commentaires de la ligne principale, depuis le texte brut ORIGINAL de
    # cette partie (texte_brut, encore intact — jamais celui, déjà assaini
    # de ses commentaires, utilisé ci-dessus pour la validation des coups).
    commentaire_intro, commentaires = _extraire_commentaires_mainline(texte_brut, len(moves))

    return PartieImportee(
        index=index, titre=titre, blancs=blancs, noirs=noirs, resultat=resultat,
        nb_coups=len(moves), valide=True, erreur=None, event=event,
        fen_depart=fen_depart, sans=sans, ucis=ucis, fens=fens,
        commentaire_intro=commentaire_intro, commentaires=commentaires,
    )


def lister_parties(texte: str) -> tuple[list[PartieImportee], bool]:
    """Lit jusqu'à MAX_PARTIES parties du texte PGN fourni (jamais un
    chemin : uniquement le texte transmis par le client, lu en mémoire).

    Retourne (parties, tronque) — tronque=True si le texte contenait
    davantage de parties que MAX_PARTIES (lues silencieusement arrêtées,
    pas une erreur). Liste vide si aucune partie reconnue (texte non-PGN) :
    à l'appelant de traduire ça en erreur explicite."""
    stream = io.StringIO(texte)
    parties: list[PartieImportee] = []
    while len(parties) < MAX_PARTIES:
        partie = _lire_une_partie(stream, len(parties))
        if partie is None:
            return parties, False
        parties.append(partie)

    # Une partie de plus présente au-delà de la limite ?
    suivante = _lire_une_partie(stream, len(parties))
    return parties, suivante is not None


def charger_partie(texte: str, index: int) -> PartieImportee | None:
    """Relit le texte PGN depuis le début et renvoie la PartieImportee
    d'index `index` (détail complet si valide) — jamais de confiance dans
    un résultat mis en cache côté client : revalidée ici à chaque appel.
    None si index hors limites ou texte non-PGN."""
    parties, _ = lister_parties(texte)
    if 0 <= index < len(parties):
        return parties[index]
    return None


def board_apres(partie: PartieImportee, ply: int) -> chess.Board | None:
    """Position après `ply` demi-coups de la ligne principale de `partie`
    (0 = position de départ) — None si `partie` est invalide ou si `ply`
    est hors limites."""
    if not partie.valide or partie.fen_depart is None:
        return None
    if not (0 <= ply <= len(partie.ucis)):
        return None
    return chess.Board(partie.fens[ply])


def suite_moves_san(partie: PartieImportee, ply: int) -> list[str]:
    """Coups SAN de la ligne principale de `partie` à partir du demi-coup
    `ply` (0-based, inclus) jusqu'à la fin — liste vide si `ply` est déjà la
    fin de la ligne ou hors limites (une suite vide ne doit jamais produire
    de démonstration)."""
    if not partie.valide or not (0 <= ply <= len(partie.sans)):
        return []
    return partie.sans[ply:]


def suite_commentaires(partie: PartieImportee, ply: int) -> list[str | None]:
    """Commentaires alignés avec suite_moves_san(partie, ply) ci-dessus —
    même garde, liste vide si `ply` est hors limites. Le commentaire
    d'introduction (partie.commentaire_intro) n'a de sens que si la
    démonstration démarre au tout premier coup du fichier (ply == 0) : à
    `ply` > 0, le "début" de la suite enregistrée est un coup intermédiaire
    de la partie, pas son tout premier coup — à l'appelant de ne reprendre
    commentaire_intro que dans ce cas précis."""
    if not partie.valide or not (0 <= ply <= len(partie.commentaires)):
        return []
    return partie.commentaires[ply:]


# =============================================================================
# Doublon dans la bibliothèque de finales et démonstration déjà associée à
# la position de départ choisie — comparaison position + trait, compteurs
# de coups ignorés, en réutilisant finale_demos.position_cle (rendue
# publique) plutôt qu'une nouvelle comparaison.
# =============================================================================

def trouver_doublon(fen_depart: str, categorie: str, entries: list[dict]) -> dict | None:
    """Entrée de `entries` (forme de finales.get_finales(), déjà normalisée
    par ce module) qui a DÉJÀ la même position de départ ET la même
    catégorie que celle visée par l'import — None si aucune."""
    cible = finale_demos.position_cle(chess.Board(fen_depart))
    for entry in entries:
        if entry.get("categorie") != categorie:
            continue
        try:
            board_entry = chess.Board(entry.get("fen", ""))
        except Exception:
            continue
        if finale_demos.position_cle(board_entry) == cible:
            return entry
    return None


def demo_existante_pour(fen_depart: str) -> Path | None:
    """Fichier PGN de démonstration déjà associé à cette position de départ
    (finale_demos.trouver_pgn_demo) — None si aucun. Sert à avertir avant
    d'en écrire un second pour la même position (une seule association est
    retenue, le premier par ordre alphabétique — voir finale_demos.py — et
    ce choix n'est jamais modifié par l'ajout)."""
    return finale_demos.trouver_pgn_demo(chess.Board(fen_depart))


# =============================================================================
# Écriture du PGN de démonstration — seule écriture de ce module, jamais
# appelée avant la confirmation explicite transmise par l'appelant.
# =============================================================================

def _slug_fichier(nom: str) -> str:
    normalized = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "_", normalized.lower()).strip("_")
    return slug or "demo_import"


def _chemin_disponible(dossier: Path, slug: str) -> Path:
    """<dossier>/<slug>.pgn, ou avec un suffixe numérique croissant si ce
    nom existe déjà — jamais d'écrasement (même convention que
    finales.add_finale pour les id en collision)."""
    candidat = dossier / f"{slug}.pgn"
    n = 2
    while candidat.exists():
        candidat = dossier / f"{slug}_{n}.pgn"
        n += 1
    return candidat


def ecrire_pgn_demo(
    nom_entree: str, fen_depart: str, sans: list[str],
    commentaire_intro: str | None = None, commentaires: list[str | None] | None = None,
) -> Path:
    """Écrit un nouveau fichier PGN de démonstration dans
    config.FINALE_DEMOS_DIR, même format que celui lu par finale_demos.py
    (étiquettes SetUp/FEN de `fen_depart`, ligne principale `sans` seule —
    déjà validée par l'appelant, jamais revalidée ici).

    Nom de fichier DÉRIVÉ et NETTOYÉ de `nom_entree` (jamais utilisé tel
    quel : caractères non alphanumériques réduits à "_" par _slug_fichier),
    avec suffixe numérique en cas de collision — jamais d'écrasement d'un
    fichier existant. `sans` ne doit jamais être vide (à l'appelant de ne
    pas appeler cette fonction si la suite choisie est vide) : lève
    ValueError sinon, plutôt que d'écrire un PGN sans coup.

    `commentaire_intro`/`commentaires` : commentaires DÉJÀ nettoyés
    (finale_demos.nettoyer_commentaire — voir suite_commentaires ci-dessus),
    écrits tels quels dans le fichier (commentaire_intro avant le premier
    coup, commentaires[i] après le (i+1)-ème coup de `sans`) ; absents ou
    None par défaut."""
    if not sans:
        raise ValueError("ecrire_pgn_demo : liste de coups vide (aucune démonstration à enregistrer).")

    commentaires = commentaires or []
    dossier = Path(config.FINALE_DEMOS_DIR)
    dossier.mkdir(parents=True, exist_ok=True)

    game = chess.pgn.Game()
    game.setup(chess.Board(fen_depart))
    game.headers["Event"] = pgn_valeur_entete(f"Importé — {nom_entree}")
    game.headers["Result"] = "*"
    if commentaire_intro:
        game.comment = commentaire_intro
    board = game.board()
    node = game
    for i, san in enumerate(sans):
        move = board.parse_san(san_sans_ep(san))
        node = node.add_variation(move)
        board.push(move)
        if i < len(commentaires) and commentaires[i]:
            node.comment = commentaires[i]

    exporter = chess.pgn.StringExporter(headers=True, variations=False, comments=True)
    texte = game.accept(exporter) + "\n"

    slug = _slug_fichier(nom_entree)
    chemin = _chemin_disponible(dossier, slug)
    # Défense en profondeur contre toute traversée de chemin : le slug
    # ci-dessus ne peut structurellement contenir que [a-z0-9_] (donc ni
    # "/" ni ".."), mais on vérifie tout de même que le fichier final reste
    # DANS le dossier des démonstrations avant d'écrire quoi que ce soit.
    if chemin.resolve().parent != dossier.resolve():
        raise ValueError("ecrire_pgn_demo : chemin de destination hors du dossier de démonstrations.")

    chemin.write_text(texte, encoding="utf-8")
    logger.info(f"PGN de démonstration enregistré depuis un import PGN : {chemin}")
    return chemin

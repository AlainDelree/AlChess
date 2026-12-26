"""
nicsoft/modes/finales/finales.py — AlChess (issue #464, socle B bis)
Portage quasi à l'identique de finales.py (ChessCoach, issue #157).

Bibliothèque de positions-types de finales, persistée dans
config.FINALES_PATH (JSON) plutôt que codée en dur : une future écriture
("Enregistrer comme finale") pourra y ajouter de nouvelles entrées sans
modification de code. Au premier démarrage (fichier absent), le JSON est
amorcé avec la position de référence ci-dessous (_SEED_FINALES).

Contrairement au mode "travail d'ouverture", aucune génération dynamique :
dans une finale technique (roi + pion par exemple), une seule case de
décalage change complètement la nature de la position (qui a l'opposition,
quelle case est clé...). Chaque entrée est vérifiée légale via python-chess
(Board.is_valid()) avant d'être retenue.

Chaque entrée :
  id          : identifiant stable, utilisé côté client pour la sélection
                (dérivé du nom lors de l'ajout, cf. _slugify)
  nom         : nom affiché dans le panneau "Travail de finales"
  fen         : position de départ (FEN) ; le camp au trait dans la FEN est
                celui qui joue en premier une fois la position chargée, pas
                nécessairement camp_alain (l'adversaire peut ouvrir)
  camp_alain  : "blancs" ou "noirs" — camp qu'Alain doit jouer
  description : objectif/technique travaillée

Compatibilité des données (issue #464) : même format JSON que ChessCoach
(mêmes clés), pour que la bibliothèque et les recettes existantes d'Alain se
chargent sans conversion — voir docs/contexte/finales.md.
"""

import json
import logging
import os
import re
import shutil
import tempfile
import unicodedata
from datetime import datetime
from pathlib import Path

import chess

from nicsoft import config

logger = logging.getLogger("FinaleFinales")

# Catégories reconnues (issue #157 ChessCoach) : "finale" reste la catégorie
# par défaut et celle de toute entrée qui n'a pas (encore) ce champ (fichier
# amorcé avant cette issue) ou dont la valeur lue est inconnue — jamais de
# perte ni de réécriture forcée des autres champs pour ça (voir
# get_finales). Une catégorie inconnue fournie à l'ajout (add_finale), elle,
# est refusée.
CATEGORIES = ("finale", "mat")
_CATEGORIE_DEFAUT = "finale"

# Amorce de config.FINALES_PATH à la première exécution uniquement — au-delà,
# toute modification passe par ce fichier (ajouts via add_finale), pas par
# ce module.
_SEED_FINALES = [
    {
        "id": "roi_pion_colonne_e",
        "nom": "Roi et pion contre roi (colonne e) — opposition et case clé",
        # Position de référence classique de la théorie des finales roi et
        # pion contre roi (voir par ex. Fine, "Basic Chess Endings", ou
        # Silman, "Complete Endgame Course") : Roi blanc e5, pion blanc e4,
        # Roi noir e7, trait aux Noirs. Les rois sont en opposition directe
        # (un rang d'écart, e6 vide entre eux) ; comme c'est aux Noirs de
        # jouer, ce sont eux qui doivent céder du terrain et laisser le Roi
        # blanc s'infiltrer sur une case clé (d6, e6 ou f6 pour un pion en
        # e4/e5) — une fois une case clé atteinte, le pion promeut sans
        # encombre quelle que soit la défense noire.
        "fen": "8/4k3/8/4K3/4P3/8/8/8 b - - 0 1",
        "camp_alain": "blancs",
        "description": (
            "Finale roi et pion contre roi, pion en e4, trait aux Noirs. "
            "Position de référence classique : les Blancs (Alain) ont "
            "l'opposition et doivent en profiter pour conquérir une case clé "
            "(d6, e6 ou f6) en manœuvrant leur roi plutôt qu'en poussant le "
            "pion trop tôt — une fois une case clé atteinte, le pion promeut "
            "sans encombre quelle que soit la défense noire."
        ),
    },
]


# Positions de mats fournies (issue #157 ChessCoach), catégorie "mat" —
# chaque position est celle juste avant la combinaison décisive : vérifiée
# légale via python-chess (voir _valid_entry, et le test de garde qui
# vérifie chaque mat fourni). Fusionnées dans config.FINALES_PATH au
# démarrage par fusionner_mats_fournis() (voir docs/contexte/finales.md).
# Mat du couloir et mat de l'escalier exclus (demande d'Alain, ChessCoach).
#
# "mat_berger_defense" est la seule entrée sans mat forcé : position après
# 1.e4 e5 2.Fc4 Cc6 3.Dh5 (Noirs au trait), où Alain doit trouver la bonne
# défense (3...g6) plutôt qu'un coup naturel mais fautif (3...Cf6??, qui
# perd sur mat en 1 — voir mat_berger_attaque, la position atteinte si cette
# erreur est jouée).
_MATS_FOURNIS: list[dict] = [
    {
        "id": "mat_anastasie",
        "nom": "Mat d'Anastasie",
        "fen": "7k/4N1p1/8/8/8/8/2K5/R7 w - - 0 1",
        "camp_alain": "blancs",
        "categorie": "mat",
        "description": (
            "Mat d'Anastasie : le cavalier blanc, posté en e7, verrouille à "
            "lui seul les cases de fuite du roi noir sur la colonne g (g8 et "
            "g6) ; le roi, déjà coincé par son propre pion g7, ne peut fuir "
            "nulle part dès que la tour blanche arrive sur la colonne h, "
            "totalement dégagée."
        ),
    },
    {
        "id": "mat_legal",
        "nom": "Mat de Légal",
        "fen": "rn1qkbnr/ppp2p1p/3p2p1/4N3/2B1P3/2N5/PPPP1PPP/R1BbK2R w KQkq - 0 6",
        "camp_alain": "blancs",
        "categorie": "mat",
        "description": (
            "Mat de Légal : la dame blanche vient d'être capturée en d1, "
            "mais le fou blanc s'empare en échec de la case f7, le roi noir "
            "n'a qu'une case de retraite, et le cavalier blanc conclut en "
            "bouchant toutes les cases restantes — la prise de la dame "
            "n'a servi à rien face à cette combinaison déjà en cours."
        ),
    },
    {
        "id": "mat_philidor_etouffe",
        "nom": "Mat de Philidor (mat étouffé)",
        "fen": "6rk/6pp/7N/8/8/8/8/2K5 w - - 0 1",
        "camp_alain": "blancs",
        "categorie": "mat",
        "description": (
            "Mat étouffé (mat de Philidor) : le roi noir est totalement "
            "étouffé par ses propres pièces (tour en g8, pions g7 et h7) ; "
            "le cavalier blanc assène l'échec et mat final sans qu'aucune "
            "case ne soit disponible pour fuir, bloquer ou capturer."
        ),
    },
    {
        "id": "mat_boden",
        "nom": "Mat de Boden",
        "fen": "1nkr4/1ppp4/B1B5/8/8/8/8/6K1 w - - 0 1",
        "camp_alain": "blancs",
        "categorie": "mat",
        "description": (
            "Mat de Boden : les deux fous blancs convergent vers la même "
            "case clé auprès du roi noir, enfermé par ses propres pièces "
            "(cavalier, pions, tour) ; l'un des deux fous capture en donnant "
            "échec, l'autre rend cette case imprenable — retirer l'un ou "
            "l'autre fou fait disparaître le mat."
        ),
    },
    {
        "id": "mat_greco",
        "nom": "Mat de Greco",
        "fen": "7k/6pp/8/3Q4/2B5/8/8/1K6 w - - 0 1",
        "camp_alain": "blancs",
        "categorie": "mat",
        "description": (
            "Mat de Greco : le roi noir, figé au bord de l'échiquier par ses "
            "propres pions g7 et h7, est mis en échec sur la dernière rangée "
            "par la dame blanche ; la case par laquelle il voudrait "
            "s'échapper est surveillée par le fou blanc, qui protège aussi "
            "la dame."
        ),
    },
    {
        "id": "mat_opera",
        "nom": "Mat de l'Opéra",
        "fen": "6rk/6p1/6B1/8/8/8/1K6/R7 w - - 0 1",
        "camp_alain": "blancs",
        "categorie": "mat",
        "description": (
            "Mat de l'Opéra : la tour blanche s'engage sur une colonne "
            "totalement ouverte et met échec et mat ; le roi noir est "
            "bloqué latéralement par sa propre tour et son propre pion, et "
            "la case par laquelle il voudrait s'échapper est tenue par le "
            "fou blanc — un contrôle exercé par une pièce ennemie, ce qui "
            "distingue ce motif d'un simple mat du couloir."
        ),
    },
    {
        "id": "mat_morphy",
        "nom": "Mat de Morphy",
        "fen": "7k/7p/3B4/8/8/8/8/1K4R1 w - - 0 1",
        "camp_alain": "blancs",
        "categorie": "mat",
        "description": (
            "Mat de Morphy : le fou blanc délivre lui-même l'échec et mat "
            "final, tandis que la tour blanche coupe la dernière case de "
            "fuite ; le roi noir, acculé dans l'angle derrière son propre "
            "pion, ne peut s'échapper nulle part. Schéma inverse du mat de "
            "l'Opéra, où c'est la tour qui matait et le fou qui coupait la "
            "fuite."
        ),
    },
    {
        "id": "mat_berger_attaque",
        "nom": "Mat du berger — l'attaque",
        "fen": "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4",
        "camp_alain": "blancs",
        "categorie": "mat",
        "description": (
            "Mat du berger, l'attaque : après l'erreur typique 3...Cf6??, la "
            "case f7 n'est plus défendue que par le roi noir ; la dame "
            "blanche s'en empare en échec et mat immédiat, le cavalier qui "
            "vient de bouger ayant lui-même supprimé la seule pièce qui "
            "aurait pu intervenir."
        ),
    },
    {
        "id": "mat_berger_defense",
        "nom": "Mat du berger — la défense",
        "fen": "r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 3 3",
        "camp_alain": "noirs",
        "categorie": "mat",
        "description": (
            "Mat du berger, la défense : après 1.e4 e5 2.Fc4 Cc6 3.Dh5, la "
            "dame blanche menace Dxf7#. Il existe une défense saine qui "
            "repousse la dame sans perte de matériel ; un coup de "
            "développement naturel mais fautif (par exemple sortir le "
            "cavalier en f6) supprime au contraire la seule protection de "
            "la case f7 et perd immédiatement sur mat."
        ),
    },
]


def _load() -> list[dict]:
    """Charge config.FINALES_PATH, l'amorce avec _SEED_FINALES s'il est
    absent (première exécution)."""
    path = Path(config.FINALES_PATH)
    if not path.exists():
        _save(_SEED_FINALES)
        return list(_SEED_FINALES)
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.warning(f"Bibliothèque de finales illisible ({path}) : {e}")
        return []


def _save(entries: list[dict]) -> None:
    """Écrit config.FINALES_PATH de façon ATOMIQUE — le JSON complet est
    d'abord écrit dans un fichier temporaire du MÊME dossier, puis déplacé
    sur la destination finale (os.replace, atomique sur un même système de
    fichiers) : une erreur en cours d'écriture (disque plein, process
    interrompu) laisse alors le fichier existant intact, jamais un JSON à
    moitié écrit."""
    path = Path(config.FINALES_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(entries, f, ensure_ascii=False, indent=2)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _valid_entry(entry: dict) -> bool:
    """Vérifie qu'une entrée a une FEN légale et un camp_alain reconnu."""
    if entry.get("camp_alain") not in ("blancs", "noirs"):
        return False
    try:
        board = chess.Board(entry.get("fen", ""))
    except Exception:
        return False
    return board.is_valid()


def _slugify(nom: str) -> str:
    normalized = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "_", normalized.lower()).strip("_")
    return slug or "finale"


def _categorie_effective(entry: dict) -> str:
    """Catégorie normalisée d'une entrée telle que lue du fichier : "finale"
    si le champ est absent (fichier amorcé avant la catégorie) OU si sa
    valeur n'est pas reconnue — jamais une erreur, jamais une réécriture du
    fichier pour autant (get_finales ne persiste jamais cette normalisation,
    voir ci-dessous)."""
    categorie = entry.get("categorie")
    return categorie if categorie in CATEGORIES else _CATEGORIE_DEFAUT


def get_finales(categorie: str | None = None) -> list[dict]:
    """Retourne la bibliothèque de finales/mats, en écartant silencieusement
    toute entrée mal formée (FEN illégale ou camp_alain invalide) plutôt que
    de planter le mode entier pour une seule entrée fautive. Chaque entrée
    retournée porte un champ "categorie" normalisé (voir _categorie_effective)
    sans que cela modifie jamais le fichier sur disque. `categorie`, si
    fourni, filtre le résultat ("finale" ou "mat")."""
    entries = _load()
    valid = [e for e in entries if _valid_entry(e)]
    if len(valid) != len(entries):
        logger.warning("Certaines entrées de la bibliothèque de finales ont été écartées (FEN invalide).")
    result = []
    for e in valid:
        entry = dict(e)
        entry["categorie"] = _categorie_effective(e)
        if categorie is None or entry["categorie"] == categorie:
            result.append(entry)
    return result


def get_finale_by_id(finale_id: str) -> dict | None:
    """Retourne l'entrée correspondant à l'id donné (toute catégorie), ou
    None si absente/invalide."""
    for entry in get_finales():
        if entry["id"] == finale_id:
            return entry
    return None


def add_finale(
    fen: str, camp_alain: str, nom: str, description: str, categorie: str = _CATEGORIE_DEFAUT,
) -> dict | None:
    """Ajoute une nouvelle finale/mat à la bibliothèque et la persiste tout
    de suite. Retourne l'entrée ajoutée, ou None si la FEN/le camp/le nom
    saisi sont invalides — le nom sert de base à l'id (slug), avec un
    suffixe numérique en cas de collision plutôt que d'écraser une entrée
    existante. Lève ValueError si `categorie` n'est pas reconnue (erreur
    claire plutôt qu'un rejet silencieux comme pour la FEN/le camp).

    Copie de sauvegarde datée du fichier AVANT l'écriture (issue #505, point
    13 — `_sauvegarder_avant_ecriture`, même convention que modifier_fen/
    fusionner_mats_fournis ci-dessous) ; l'écriture elle-même reste atomique
    (_save), donc une interruption en cours d'écriture n'abîme jamais le
    fichier existant."""
    if categorie not in CATEGORIES:
        raise ValueError(
            f"categorie invalide : {categorie!r} (attendu : {', '.join(CATEGORIES)})"
        )
    nom = (nom or "").strip()
    if not nom:
        return None
    entry = {
        "id": _slugify(nom),
        "nom": nom,
        "fen": fen,
        "camp_alain": camp_alain,
        "description": (description or "").strip(),
        "categorie": categorie,
    }
    if not _valid_entry(entry):
        return None

    path = Path(config.FINALES_PATH)
    entries = _load()
    existing_ids = {e.get("id") for e in entries}
    base_id = entry["id"]
    n = 2
    while entry["id"] in existing_ids:
        entry["id"] = f"{base_id}_{n}"
        n += 1

    _sauvegarder_avant_ecriture(path)
    entries.append(entry)
    _save(entries)
    return entry


def _sauvegarder_avant_ecriture(path: Path) -> None:
    """Copie de sauvegarde datée de `path` (s'il existe), juste avant une
    écriture qui modifie/remplace une entrée existante — jamais pour un
    simple ajout (fusionner_mats_fournis ci-dessous, puis modifier_fen) :
    extrait en fonction partagée pour que les deux réutilisent exactement
    la même convention de nommage."""
    if not path.exists():
        return
    horodatage = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = path.with_name(f"{path.stem}.backup_{horodatage}{path.suffix}")
    shutil.copy2(path, backup_path)
    logger.info(f"Sauvegarde de {path} vers {backup_path}.")


def modifier_fen(finale_id: str, nouvelle_fen: str) -> dict | None:
    """Remplace la position de départ (champ "fen") d'une entrée existante
    de la bibliothèque — seul le champ "fen" change, id/nom/camp_alain/
    description/categorie restent ceux déjà en place.

    Sauvegarde datée du fichier avant l'écriture (_sauvegarder_avant_ecriture
    ci-dessus) et écriture atomique (_save ci-dessus) : jamais de fichier à
    moitié écrit ni corrompu en cas d'erreur. Retourne l'entrée mise à jour,
    ou None si `finale_id` est inconnu ou si `nouvelle_fen` rendrait
    l'entrée invalide (FEN illégale) — dans ce cas, rien n'est écrit."""
    entries = _load()
    index = next((i for i, e in enumerate(entries) if e.get("id") == finale_id), None)
    if index is None:
        return None

    nouvelle_entry = dict(entries[index])
    nouvelle_entry["fen"] = nouvelle_fen
    if not _valid_entry(nouvelle_entry):
        return None

    _sauvegarder_avant_ecriture(Path(config.FINALES_PATH))
    entries[index] = nouvelle_entry
    _save(entries)
    logger.info(f"Position de départ de la finale {finale_id!r} remplacée.")
    return nouvelle_entry


# Identifiants des positions LIVRÉES avec AlChess (_SEED_FINALES/
# _MATS_FOURNIS ci-dessus) — issue #518, partie B, point 4 : "fournie" se
# décide UNIQUEMENT par cet ensemble, jamais par une autre heuristique (nom,
# catégorie...) ; toute autre entrée appartient à Alain, y compris une
# ancienne entrée créée avant cette issue.
FOURNIS_IDS = frozenset(e["id"] for e in _SEED_FINALES) | frozenset(e["id"] for e in _MATS_FOURNIS)


def est_fournie(finale_id: str) -> bool:
    """True si `finale_id` est une position livrée avec AlChess (voir
    FOURNIS_IDS) — ni renommable ni supprimable (issue #518, partie B)."""
    return finale_id in FOURNIS_IDS


def nom_deja_utilise(nom: str, categorie: str, exclude_id: str | None = None) -> dict | None:
    """Entrée existante de même catégorie portant déjà ce nom (comparaison
    insensible à la casse/aux espaces superflus), hors `exclude_id` —
    avertissement « ce nom existe déjà » avant un renommage (issue #518,
    partie B, point 5 : même esprit que le doublon de position de l'écran
    « Nouvelle position », finale_pgn_import.trouver_doublon, mais par nom
    plutôt que par position puisque celle-ci ne change jamais ici)."""
    nom_norm = (nom or "").strip().casefold()
    if not nom_norm:
        return None
    for e in get_finales(categorie):
        if e.get("id") == exclude_id:
            continue
        if (e.get("nom") or "").strip().casefold() == nom_norm:
            return e
    return None


def renommer_finale(finale_id: str, nom: str, description: str) -> dict | None:
    """Renomme une entrée D'ALAIN de la bibliothèque — seuls "nom"/
    "description" changent, id/fen/camp_alain/categorie restent ceux déjà
    en place (issue #518, partie B, point 5). Retourne None sans rien
    écrire si `finale_id` est une position fournie (est_fournie), inconnue
    (y compris bibliothèque illisible, _load() renvoyant alors []), ou si
    `nom` est vide. Même convention que modifier_fen ci-dessus : sauvegarde
    datée avant l'écriture + écriture atomique (_save)."""
    if est_fournie(finale_id):
        return None
    nom = (nom or "").strip()
    if not nom:
        return None
    entries = _load()
    index = next((i for i, e in enumerate(entries) if e.get("id") == finale_id), None)
    if index is None:
        return None

    nouvelle_entry = dict(entries[index])
    nouvelle_entry["nom"] = nom
    nouvelle_entry["description"] = (description or "").strip()

    _sauvegarder_avant_ecriture(Path(config.FINALES_PATH))
    entries[index] = nouvelle_entry
    _save(entries)
    logger.info(f"Finale {finale_id!r} renommée : {nom!r}.")
    return nouvelle_entry


def supprimer_finale(finale_id: str) -> bool:
    """Supprime une entrée D'ALAIN de la bibliothèque (issue #518, partie
    B, point 6) — refuse une position fournie (est_fournie) ou inconnue (y
    compris bibliothèque illisible), ne touche alors à rien. Même
    convention que les autres écritures de ce module : sauvegarde datée
    avant l'écriture + écriture atomique (_save)."""
    if est_fournie(finale_id):
        return False
    entries = _load()
    index = next((i for i, e in enumerate(entries) if e.get("id") == finale_id), None)
    if index is None:
        return False

    _sauvegarder_avant_ecriture(Path(config.FINALES_PATH))
    del entries[index]
    _save(entries)
    logger.info(f"Finale {finale_id!r} supprimée de la bibliothèque.")
    return True


def fusionner_mats_fournis() -> list[dict]:
    """Ajoute à la bibliothèque les positions de mats fournies (_MATS_FOURNIS
    ci-dessus) dont l'id n'y figure pas encore — idempotent (appelable à
    chaque démarrage), ne modifie ni ne supprime JAMAIS une entrée
    existante, y compris une entrée de même nom déjà ajoutée par Alain. Fait
    une copie de sauvegarde datée du fichier juste avant la première
    écriture effective (aucune sauvegarde si rien à ajouter). Retourne les
    entrées effectivement ajoutées."""
    path = Path(config.FINALES_PATH)
    entries = _load()
    existing_ids = {e.get("id") for e in entries}
    a_ajouter = [dict(e) for e in _MATS_FOURNIS if e["id"] not in existing_ids and _valid_entry(e)]
    if not a_ajouter:
        return []

    _sauvegarder_avant_ecriture(path)

    entries.extend(a_ajouter)
    _save(entries)
    logger.info(
        f"{len(a_ajouter)} position(s) de mat fournie(s) ajoutée(s) à {path} : "
        f"{[e['id'] for e in a_ajouter]}"
    )
    return a_ajouter

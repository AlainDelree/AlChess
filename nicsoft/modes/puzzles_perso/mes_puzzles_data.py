"""
nicsoft/modes/puzzles_perso/mes_puzzles_data.py — AlChess (issue #550)

Bibliothèque de puzzles personnels d'Alain (« Mes puzzles »), persistée
dans config.MES_PUZZLES_PATH (JSON), hors Git — distincte de la
bibliothèque de puzzles Lichess (jamais mélangées, jamais le même fichier).
Fonctionne entièrement hors ligne, sans échiquier physique, sans jamais
toucher à un moteur : aucune vérification d'engine n'est faite ici (demandé
explicitement par l'issue).

Chaque entrée :
  id            identifiant stable (slug du nom + suffixe si collision)
  nom           nom du puzzle (obligatoire)
  adversaire    nom canonique de l'adversaire (obligatoire)
  type          "fautes" (« Ses fautes à punir ») ou "craintes"
                (« Ses coups à craindre ») — obligatoire
  fen           position de départ (FEN)
  camp_alain    "blancs"/"noirs" — camp qu'Alain joue (toujours le camp au
                trait de cette FEN, pour une entrée créée/modifiée à la main
                — voir mes_puzzles_edit.py)
  solution_sans liste de coups en SAN anglais (board_utils.san_ep), au
                moins un coup (obligatoire)
  solution_uci  mêmes coups en UCI — réservé à un usage futur (jouer les
                puzzles et compter réussites/ratés, seconde issue), jamais
                utilisé par celle-ci
  contexte, indice, explication, lien : facultatifs
  date_creation ISO 8601 (date d'ajout dans AlChess, jamais celle d'une
                éventuelle partie d'origine)
  essais        liste vide à la création — un essai par passage dans une
                séance de jeu (issue #552), ajouté par ajouter_essai()
                ci-dessous : {date, reussi, coup} (coup = None si réussi ou
                si "Voir la solution" sans coup fautif identifié)
  dernier_coup_uci  facultatif (None si inconnu) — coup UCI (case départ +
                case arrivée, roque noté par le déplacement du roi) qui a
                mené à `fen` ; jamais mémorisé à part de la solution,
                seulement affiché (case d'arrivée en jaune) par la séance
                "Jouer"/l'écran "Voir" (issue #556). Import en lot : lu
                depuis l'en-tête facultatif `DernierCoup`, revalidé contre
                `fen` (nicsoft.modes.puzzles_perso.puzzles_import) ; ajout/
                modification à la main : mémorisé par mes_puzzles_edit.py
                quand la position vient de la navigation ply par ply d'un
                PGN importé, absent sinon ("Placer les pièces")

Écriture atomique (fichier temporaire du même dossier + os.replace, même
convention que nicsoft.modes.finales.finales._save) précédée d'une copie de
sauvegarde datée avant toute MODIFICATION/SUPPRESSION (jamais pour un
simple ajout, même convention que finales.py).

Fichier abîmé (JSON illisible/mal formé) : ne fait jamais planter AlChess —
lister() renvoie alors une liste vide et est_corrompu() devient vrai ; dans
cet état, ajouter()/modifier()/supprimer() refusent toute écriture (None/
False) plutôt que de remplacer le fichier par une bibliothèque tronquée —
le fichier abîmé n'est donc jamais écrasé par une tentative d'écriture
ultérieure. Sa restauration (depuis une sauvegarde, ou à la main) reste à la
charge d'Alain, hors du périmètre de cette issue.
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

logger = logging.getLogger("MesPuzzlesData")

# Types reconnus — voir docstring de module ci-dessus.
TYPES = ("fautes", "craintes")

CHAMPS_MODIFIABLES = (
    "nom", "adversaire", "type", "fen", "camp_alain", "solution_sans",
    "solution_uci", "contexte", "indice", "explication", "lien",
    "dernier_coup_uci",
)


def normaliser_nom(texte: str) -> str:
    """Comparaison insensible à la casse/aux accents — même convention que
    nicsoft.modes.finales.finales (nom_deja_utilise) : utilisée pour
    reconnaître un même adversaire malgré une orthographe différente."""
    normalise = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode("ascii")
    return normalise.strip().casefold()


def _slugify(nom: str) -> str:
    normalized = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "_", normalized.lower()).strip("_")
    return slug or "puzzle"


def position_cle(board: chess.Board) -> tuple[str, bool]:
    """Clé de comparaison "position + trait, sans compteurs de coups" —
    même principe que finale_demos.position_cle (module indépendant,
    jamais importé ici pour garder ce mode autonome)."""
    return (board.board_fen(), board.turn)


def _path() -> Path:
    return Path(config.MES_PUZZLES_PATH)


def _charger() -> tuple[list[dict], bool]:
    """Retourne (entrées, corrompu) — jamais d'exception."""
    path = _path()
    if not path.exists():
        return [], False
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError("format inattendu (liste attendue)")
        return data, False
    except Exception as e:
        logger.warning(f"Fichier « Mes puzzles » illisible ({path}) : {e}")
        return [], True


def _sauvegarder_avant_ecriture(path: Path) -> None:
    """Copie de sauvegarde datée de `path` (s'il existe), juste avant une
    écriture qui modifie/supprime une entrée existante — jamais pour un
    simple ajout (même convention que nicsoft.modes.finales.finales)."""
    if not path.exists():
        return
    horodatage = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = path.with_name(f"{path.stem}.backup_{horodatage}{path.suffix}")
    shutil.copy2(path, backup_path)
    logger.info(f"Sauvegarde de {path} vers {backup_path}.")


def _ecrire(entries: list[dict]) -> None:
    """Écriture atomique (fichier temporaire du même dossier + os.replace) :
    une interruption en cours d'écriture laisse le fichier existant intact,
    jamais à moitié écrit."""
    path = _path()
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


def _valide(entree: dict) -> bool:
    if not (entree.get("nom") or "").strip():
        return False
    if not (entree.get("adversaire") or "").strip():
        return False
    if entree.get("type") not in TYPES:
        return False
    if entree.get("camp_alain") not in ("blancs", "noirs"):
        return False
    if not entree.get("solution_sans"):
        return False
    try:
        board = chess.Board(entree.get("fen", ""))
    except Exception:
        return False
    return board.is_valid()


def est_corrompu() -> bool:
    """True si le fichier existe mais est illisible/mal formé — voir
    docstring de module : aucune écriture n'est alors possible."""
    return _charger()[1]


def lister() -> list[dict]:
    """Toutes les entrées valides — liste vide (jamais d'exception) si le
    fichier est absent, abîmé, ou si certaines entrées sont mal formées
    (écartées silencieusement, avec avertissement journalisé)."""
    entries, corrompu = _charger()
    if corrompu:
        return []
    valides = [e for e in entries if _valide(e)]
    if len(valides) != len(entries):
        logger.warning("Certaines entrées de « Mes puzzles » ont été écartées (champs invalides).")
    return valides


def lister_adversaires() -> list[str]:
    """Noms d'adversaires déjà connus (triés), pour proposer un choix à la
    saisie — jamais une liste figée en dur."""
    return sorted({e["adversaire"] for e in lister()}, key=str.casefold)


def get_by_id(puzzle_id: str) -> dict | None:
    for e in lister():
        if e.get("id") == puzzle_id:
            return e
    return None


def trouver_doublon(adversaire: str, fen: str, exclude_id: str | None = None) -> dict | None:
    """Entrée existante du MÊME adversaire (normaliser_nom) à la MÊME
    position (position_cle) — hors `exclude_id` (une modification ne se
    compare jamais à elle-même). None si `fen` est invalide ou si aucun
    doublon."""
    try:
        cle = position_cle(chess.Board(fen))
    except Exception:
        return None
    adv_norm = normaliser_nom(adversaire)
    for e in lister():
        if e.get("id") == exclude_id:
            continue
        try:
            cle_e = position_cle(chess.Board(e.get("fen", "")))
        except Exception:
            continue
        if normaliser_nom(e.get("adversaire", "")) == adv_norm and cle_e == cle:
            return e
    return None


def ajouter(
    nom: str, adversaire: str, type_: str, fen: str, camp_alain: str,
    solution_sans: list[str], solution_uci: list[str] | None = None,
    contexte: str = "", indice: str = "", explication: str = "", lien: str = "",
    dernier_coup_uci: str | None = None,
) -> dict | None:
    """Ajoute un nouveau puzzle et le persiste tout de suite. None si un
    champ obligatoire est invalide, ou si le fichier est actuellement
    abîmé (jamais écrasé, voir docstring de module). Pas de contrôle de
    doublon ici : à l'appelant de le faire (trouver_doublon), les règles de
    confirmation différant entre l'ajout manuel et l'import PGN."""
    if est_corrompu():
        return None
    nom = (nom or "").strip()
    adversaire = (adversaire or "").strip()
    if not nom or not adversaire or type_ not in TYPES or not solution_sans:
        return None
    entree = {
        "id": _slugify(nom),
        "nom": nom,
        "adversaire": adversaire,
        "type": type_,
        "fen": fen,
        "camp_alain": camp_alain,
        "solution_sans": list(solution_sans),
        "solution_uci": list(solution_uci or []),
        "contexte": (contexte or "").strip(),
        "indice": (indice or "").strip(),
        "explication": (explication or "").strip(),
        "lien": (lien or "").strip(),
        "dernier_coup_uci": (dernier_coup_uci or None),
        "date_creation": datetime.now().isoformat(timespec="seconds"),
        "essais": [],
    }
    if not _valide(entree):
        return None

    entries, corrompu = _charger()
    if corrompu:
        return None
    existing_ids = {e.get("id") for e in entries}
    base_id = entree["id"]
    n = 2
    while entree["id"] in existing_ids:
        entree["id"] = f"{base_id}_{n}"
        n += 1

    entries.append(entree)
    _ecrire(entries)
    logger.info(f"[MES-PUZZLES] Puzzle ajouté : id={entree['id']!r} adversaire={adversaire!r}.")
    return entree


def modifier(puzzle_id: str, **champs) -> dict | None:
    """Modifie un puzzle existant — seuls les champs listés dans
    CHAMPS_MODIFIABLES et présents dans `champs` changent ; id/date_creation/
    essais restent ceux déjà en place. None si `puzzle_id` est inconnu, si
    le fichier est abîmé, ou si l'entrée résultante est invalide — rien
    n'est alors écrit. Sauvegarde datée avant l'écriture (jamais pour un
    simple ajout, voir ajouter() ci-dessus)."""
    entries, corrompu = _charger()
    if corrompu:
        return None
    index = next((i for i, e in enumerate(entries) if e.get("id") == puzzle_id), None)
    if index is None:
        return None

    nouvelle = dict(entries[index])
    for cle in CHAMPS_MODIFIABLES:
        if cle in champs:
            nouvelle[cle] = champs[cle]
    nouvelle["nom"] = (nouvelle.get("nom") or "").strip()
    nouvelle["adversaire"] = (nouvelle.get("adversaire") or "").strip()
    for cle in ("contexte", "indice", "explication", "lien"):
        nouvelle[cle] = (nouvelle.get(cle) or "").strip()
    if not _valide(nouvelle):
        return None

    _sauvegarder_avant_ecriture(_path())
    entries[index] = nouvelle
    _ecrire(entries)
    logger.info(f"[MES-PUZZLES] Puzzle modifié : id={puzzle_id!r}.")
    return nouvelle


def ajouter_essai(puzzle_id: str, reussi: bool, coup: str | None = None) -> bool:
    """Enregistre UN essai (date ISO, réussi/raté, coup fautif le cas
    échéant) dans `essais` — issue #552. Jamais de sauvegarde datée ici
    (contrairement à modifier()/supprimer() : un essai se produit à chaque
    séance de jeu, une copie datée à chaque fois serait sans intérêt et
    couvrirait vite le disque). False si `puzzle_id` est inconnu ou si le
    fichier est abîmé (rien n'est alors écrit)."""
    entries, corrompu = _charger()
    if corrompu:
        return False
    index = next((i for i, e in enumerate(entries) if e.get("id") == puzzle_id), None)
    if index is None:
        return False
    essai = {
        "date": datetime.now().isoformat(timespec="seconds"),
        "reussi": bool(reussi),
        "coup": (coup or None),
    }
    entries[index] = dict(entries[index])
    entries[index]["essais"] = list(entries[index].get("essais") or []) + [essai]
    _ecrire(entries)
    logger.info(f"[MES-PUZZLES] Essai enregistré : id={puzzle_id!r} reussi={reussi!r}.")
    return True


def supprimer(puzzle_id: str) -> bool:
    """Supprime un puzzle — False si `puzzle_id` est inconnu ou si le
    fichier est abîmé (rien n'est alors écrit). Sauvegarde datée avant
    l'écriture."""
    entries, corrompu = _charger()
    if corrompu:
        return False
    index = next((i for i, e in enumerate(entries) if e.get("id") == puzzle_id), None)
    if index is None:
        return False
    _sauvegarder_avant_ecriture(_path())
    del entries[index]
    _ecrire(entries)
    logger.info(f"[MES-PUZZLES] Puzzle supprimé : id={puzzle_id!r}.")
    return True

"""
nicsoft/modes/exercices/sousgroupes.py — NicLink
Rangement des lignes personnelles en sous-groupes, à l'intérieur de leur
groupe ("nom") — issue #517 (« Mes lignes » → bouton 📁 Ranger).

Persisté séparément de mes_lignes.json (dans data/mes_lignes_sousgroupes.json,
indexé par le champ "source" de chaque ligne, comme mes_lignes_stats.json) :
l'import PGN réécrit entièrement mes_lignes.json, donc un rangement qui y
serait stocké disparaîtrait à chaque import.

Chaque entrée mémorise aussi le nom du groupe ("nom") au moment du
rangement : si la ligne change ensuite de groupe, ce rangement ne
s'applique plus dans le nouveau groupe (voir apply_sousgroupes) — il reste
en réserve, inchangé, au cas où la ligne reviendrait dans son groupe
d'origine.
"""

import json
import logging
import shutil

from nicsoft.config import DATA_DIR

logger = logging.getLogger("NL exercices.sousgroupes")

SOUSGROUPES_JSON = DATA_DIR / "mes_lignes_sousgroupes.json"

NOM_MAX_LEN = 60


def _default_data() -> dict:
    return {"lignes": {}}


def load_sousgroupes() -> dict:
    """Charge le rangement. Fichier absent ou abîmé → aucun sous-groupe
    affiché, un avertissement journalisé, AlChess continue de fonctionner
    normalement (jamais d'exception propagée). Un fichier abîmé est copié
    de côté (.bak) avant d'être traité comme vide, pour ne jamais
    l'écraser sans en garder une copie à la prochaine écriture."""
    if not SOUSGROUPES_JSON.exists():
        return _default_data()
    try:
        data = json.loads(SOUSGROUPES_JSON.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("lignes", {}), dict):
            raise ValueError("format inattendu")
        data.setdefault("lignes", {})
        return data
    except Exception as e:
        logger.warning(
            f"load_sousgroupes : fichier abîmé ({SOUSGROUPES_JSON}), "
            f"aucun sous-groupe affiché : {e}"
        )
        try:
            backup = SOUSGROUPES_JSON.with_suffix(SOUSGROUPES_JSON.suffix + ".bak")
            shutil.copy2(SOUSGROUPES_JSON, backup)
            logger.warning(f"load_sousgroupes : copie de sauvegarde créée ({backup})")
        except Exception as e2:
            logger.warning(f"load_sousgroupes : échec de la copie de sauvegarde : {e2}")
        return _default_data()


def save_sousgroupes(data: dict) -> None:
    """Écriture atomique (fichier temporaire + rename) — un crash en cours
    d'écriture ne doit jamais laisser un fichier à moitié écrit."""
    try:
        SOUSGROUPES_JSON.parent.mkdir(parents=True, exist_ok=True)
        tmp = SOUSGROUPES_JSON.with_suffix(SOUSGROUPES_JSON.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(SOUSGROUPES_JSON)
    except Exception as e:
        logger.warning(f"save_sousgroupes : écriture échouée ({SOUSGROUPES_JSON}) : {e}")


def validate_nom(nom) -> str | None:
    """Valide/normalise un nom de sous-groupe reçu du navigateur : texte
    non vide une fois les espaces de début/fin retirés, 60 caractères au
    plus. Retourne None si invalide. "Non rangées" n'est pas un nom
    réservé : un sous-groupe ainsi nommé reste distinct du groupement par
    défaut des lignes non rangées (point 8 de l'issue #517)."""
    if not isinstance(nom, str):
        return None
    nom = nom.strip()
    if not nom or len(nom) > NOM_MAX_LEN:
        return None
    return nom


def apply_sousgroupes(mes_lignes: list) -> None:
    """Pose le champ "sousgroupe" (None si non rangée, ou si le rangement
    mémorisé concernait un autre groupe que l'actuel) sur chaque ligne, en
    place — appelé par get_mes_lignes().

    Une entrée abîmée (texte ou liste au lieu d'un objet, ou "sousgroupe" qui
    n'est pas un texte) est ignorée avec un avertissement — la ligne
    correspondante retombe sur "non rangée", les autres entrées restent
    utilisables normalement (issue #518, point 8 : une seule entrée abîmée
    de mes_lignes_sousgroupes.json ne doit plus faire planter tout
    apply_sousgroupes)."""
    data = load_sousgroupes()
    lignes_map = data.get("lignes", {})
    for ligne in mes_lignes:
        source = ligne.get("source")
        entry = lignes_map.get(source) if source else None
        if entry is None:
            ligne["sousgroupe"] = None
            continue
        if not isinstance(entry, dict):
            logger.warning(
                f"apply_sousgroupes : entrée abîmée ignorée pour {source!r} "
                f"(attendu un objet, reçu {type(entry).__name__})"
            )
            ligne["sousgroupe"] = None
            continue
        sousgroupe = entry.get("sousgroupe")
        if sousgroupe is not None and not isinstance(sousgroupe, str):
            logger.warning(
                f"apply_sousgroupes : sous-groupe abîmé ignoré pour {source!r} "
                f"(attendu un texte, reçu {type(sousgroupe).__name__})"
            )
            ligne["sousgroupe"] = None
            continue
        if entry.get("groupe") == (ligne.get("nom") or "?"):
            ligne["sousgroupe"] = sousgroupe
        else:
            ligne["sousgroupe"] = None


def set_sousgroupe(mes_lignes: list, ligne_ids: list, sousgroupe: str | None) -> bool:
    """Range (ou retire du sous-groupe si sousgroupe est None/vide) les
    lignes données — identifiants vérifiés contre la liste réelle des
    lignes personnelles (mes_lignes, jamais une valeur déduite du seul
    message reçu) et exigés tous du même groupe, comme côté client.
    Retourne False (rien écrit) si la sélection est vide, contient un id
    inconnu uniquement, ou mélange plusieurs groupes à la fois."""
    lignes_by_id = {l["id"]: l for l in mes_lignes if l.get("id")}
    ids = [i for i in (ligne_ids or []) if i in lignes_by_id]
    if not ids:
        return False
    groupes = {(lignes_by_id[i].get("nom") or "?") for i in ids}
    if len(groupes) != 1:
        return False

    data = load_sousgroupes()
    lignes_map = data.setdefault("lignes", {})
    groupe = next(iter(groupes))
    for lid in ids:
        source = lignes_by_id[lid].get("source")
        if not source:
            continue
        if sousgroupe:
            lignes_map[source] = {"groupe": groupe, "sousgroupe": sousgroupe}
        else:
            lignes_map.pop(source, None)
    save_sousgroupes(data)
    return True

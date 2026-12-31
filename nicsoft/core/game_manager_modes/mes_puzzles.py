"""
nicsoft/core/game_manager_modes/mes_puzzles.py — AlChess (issue #550)

Écran « Mes puzzles » — liste (filtrable par adversaire, "voir la position"
fait côté navigateur depuis les données déjà reçues, aucun aller-retour
serveur), suppression (avec confirmation CÔTÉ ÉCRAN, revérifiée ici) et
import en lot d'un texte PGN préparé (nicsoft.modes.puzzles_perso.
puzzles_import, module indépendant du reste d'AlChess — voir sa docstring).

Fonctionne entièrement hors ligne, sans échiquier physique : aucun accès
USB/réseau/moteur. Donnée persistée par nicsoft.modes.puzzles_perso.
mes_puzzles_data (fichier JSON hors Git, écriture atomique avec
sauvegarde — voir sa docstring)."""

import logging
import re

from nicsoft.core.ihm_port import send_event, set_app_state
from nicsoft.modes.puzzles_perso import mes_puzzles_data, puzzles_import

logger = logging.getLogger("MesPuzzles")


def etat_ecran() -> dict:
    """Liste complète (fen comprise — "voir la position" est purement
    client, voir docstring de module) + adversaires connus (pour le
    filtre) + indicateur de fichier abîmé (voir mes_puzzles_data)."""
    return {
        "puzzles": mes_puzzles_data.lister(),
        "adversaires": mes_puzzles_data.lister_adversaires(),
        "corrompu": mes_puzzles_data.est_corrompu(),
    }


def launch_mes_puzzles() -> None:
    """Ouvre (ou réaffiche, ex. retour depuis le formulaire d'édition)
    l'écran « Mes puzzles »."""
    set_app_state("mes_puzzles", etat_ecran())


def mes_puzzles_supprimer(action: dict) -> None:
    """Suppression (confirmation déjà faite côté écran avant l'envoi de
    cette action) — revérifiée ici : `id` inconnu ou fichier abîmé refuse
    sans rien écrire (mes_puzzles_data.supprimer)."""
    puzzle_id = action.get("id")
    if not puzzle_id:
        return
    if not mes_puzzles_data.supprimer(puzzle_id):
        send_event("mes_puzzles_erreur", {"message_key": "mes_puzzles.erreur.suppression"})
        return
    launch_mes_puzzles()


_SEPARATEURS_NOMS = re.compile(r"[,;\n]+")


def mes_puzzles_import_texte(action: dict) -> None:
    """« Importer » (texte collé ou lu depuis un fichier côté navigateur,
    jamais un chemin transmis) — `adversaire` (nom canonique obligatoire)
    et `noms_adversaire` (texte libre, orthographes supplémentaires
    possibles de ce même adversaire dans le fichier — séparées par virgule,
    point-virgule ou retour à la ligne) sont indiqués par Alain au moment
    de l'import. Jamais bloquant : annonce toujours ajoutés/ignorés/
    refusés, même si certaines parties sont refusées."""
    texte = action.get("texte") or ""
    if len(texte.encode("utf-8")) > puzzles_import.MAX_TAILLE_OCTETS:
        send_event("mes_puzzles_erreur", {"message_key": "mes_puzzles.erreur.pgn_trop_grand"})
        return
    adversaire = (action.get("adversaire") or "").strip()
    if not adversaire:
        send_event("mes_puzzles_erreur", {"message_key": "mes_puzzles.erreur.adversaire_requis"})
        return
    noms_bruts = action.get("noms_adversaire") or ""
    noms = [n.strip() for n in _SEPARATEURS_NOMS.split(noms_bruts) if n.strip()]

    resultat = puzzles_import.importer_puzzles(texte, adversaire, noms)
    logger.info(
        "[MES-PUZZLES] Import : %d ajouté(s), %d ignoré(s), %d refusé(s).",
        len(resultat["ajoutes"]), len(resultat["ignores"]), len(resultat["refuses"]),
    )
    send_event("mes_puzzles_import_resultat", resultat)
    set_app_state("mes_puzzles", etat_ecran())

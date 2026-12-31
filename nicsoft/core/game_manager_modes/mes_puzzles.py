"""
nicsoft/core/game_manager_modes/mes_puzzles.py — AlChess (issue #550)

Écran « Mes puzzles » — liste (filtrable par adversaire, "voir la position"
fait côté navigateur depuis les données déjà reçues, aucun aller-retour
serveur) et suppression (avec confirmation CÔTÉ ÉCRAN, revérifiée ici).

Issue #557 : l'import en lot d'un texte PGN préparé (nicsoft.modes.
puzzles_perso.puzzles_import) est passé sur l'écran d'ajout/modification
(mes_puzzles_edit.py::mes_puzzles_edit_importer_lot) — « Importer des
puzzles » et son panneau sur CET écran ont disparu, tout ce qu'ils
faisaient se fait désormais depuis « Ajouter un puzzle ».

Fonctionne entièrement hors ligne, sans échiquier physique : aucun accès
USB/réseau/moteur. Donnée persistée par nicsoft.modes.puzzles_perso.
mes_puzzles_data (fichier JSON hors Git, écriture atomique avec
sauvegarde — voir sa docstring)."""

import logging

from nicsoft.core.ihm_port import send_event, set_app_state
from nicsoft.modes.puzzles_perso import mes_puzzles_data

logger = logging.getLogger("MesPuzzles")

# Id du puzzle affiché par l'écran « Voir » (issue #554) — mémoire PROCESS,
# jamais persisté. Relu par le rafraîchissement de page (server.py, voir
# voir_etat_ecran() ci-dessous) ; remis à None dès qu'on revient à la liste
# (launch_mes_puzzles(), appelée par tout retour vers cet écran) pour que
# revenir sur « Mes puzzles » retombe toujours sur la liste, jamais sur une
# vue restée ouverte.
_mpv_id: str | None = None


def etat_ecran() -> dict:
    """Liste complète (fen comprise — les filtres sont purement client,
    voir docstring de module) + adversaires connus (pour le filtre) +
    indicateur de fichier abîmé (voir mes_puzzles_data)."""
    return {
        "puzzles": mes_puzzles_data.lister(),
        "adversaires": mes_puzzles_data.lister_adversaires(),
        "corrompu": mes_puzzles_data.est_corrompu(),
    }


def voir_etat_ecran() -> dict:
    """État de l'écran « Voir » (issue #554) — relu FRAIS depuis la
    bibliothèque à chaque appel (reconnexion/rafraîchissement de page
    compris), jamais mémorisé à part."""
    entree = mes_puzzles_data.get_by_id(_mpv_id or "")
    if entree is None:
        return {}
    return {
        "nom": entree.get("nom", ""),
        "adversaire": entree.get("adversaire", ""),
        "fen": entree.get("fen", ""),
        "camp_alain": entree.get("camp_alain", "blancs"),
        "dernier_coup_uci": entree.get("dernier_coup_uci"),
    }


def launch_mes_puzzles() -> None:
    """Ouvre (ou réaffiche, ex. retour depuis le formulaire d'édition ou
    depuis « Voir ») l'écran « Mes puzzles » — toujours la liste, jamais une
    vue restée ouverte (voir _mpv_id ci-dessus)."""
    global _mpv_id
    _mpv_id = None
    set_app_state("mes_puzzles", etat_ecran())


def mes_puzzles_voir(action: dict) -> None:
    """« Voir » (issue #554) : échiquier en lecture seule, même panneau que
    les écrans de jeu — `id` inconnu retombe simplement sur la liste."""
    global _mpv_id
    puzzle_id = (action or {}).get("id") or ""
    if mes_puzzles_data.get_by_id(puzzle_id) is None:
        launch_mes_puzzles()
        return
    _mpv_id = puzzle_id
    set_app_state("mes_puzzles_voir", voir_etat_ecran())


def mes_puzzles_voir_retour(action: dict | None = None) -> None:
    """Seul bouton de l'écran « Voir » — retour à la liste."""
    launch_mes_puzzles()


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

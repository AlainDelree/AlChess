"""
nicsoft/core/game_manager.py — NicLink
Façade des lanceurs de mode, extraits dans nicsoft/core/game_manager_modes/
(issue #278, suite d'ARC-004). Réexporte les mêmes fonctions (mêmes objets)
qu'avant le découpage, pour que nicsoft.web.alchess, nicsoft.web.server et
les tests continuent d'importer depuis nicsoft.core.game_manager sans
changement. Aucune variable d'état n'est réexportée ici : uniquement des
fonctions — voir game_manager_modes/state.py pour l'état partagé
(échiquier courant, mode virtuel) et sa justification.
"""

from nicsoft.core.game_manager_modes.state import get_nl_inst_ref, get_virtual_mode, set_virtual_mode
from nicsoft.core.game_manager_modes.pedagogique import launch_pedagogique, _run_pedagogique
from nicsoft.core.game_manager_modes.humain import launch_humain, _run_humain
from nicsoft.core.game_manager_modes.lichess import (
    launch_lichess, _run_lichess, launch_lichess_resume, _run_lichess_resume,
    check_lichess_resumable, check_lichess_network_status, check_lichess_puzzle_dashboard,
    check_lichess_puzzle_daily_counts,
    get_lichess_network_indicator_snapshot,
    abandon_lichess_game,
    launch_lichess_puzzle, _run_lichess_puzzle,
)
from nicsoft.core.game_manager_modes.retranscription import launch_retranscription
from nicsoft.core.game_manager_modes.exercices import (
    launch_exercices, start_exercice, start_drill, _run_exercice, _run_drill,
)
from nicsoft.core.game_manager_modes.labo import (
    launch_labo, _poll_board_fen_labo, _make_labo_session,
)
from nicsoft.core.game_manager_modes.labo_session import _run_labo_session, _do_copy_to_board
from nicsoft.core.game_manager_modes.finales import (
    launch_finales_menu, launch_finale, finale_renommer, finale_supprimer,
    finale_recettes_ouvrir, finale_recette_ajouter, finale_recette_supprimer,
    finale_enregistrer_toggle, finale_enregistrer_dossier,
    finale_bilan_copier, finale_bilan_vider,
)
from nicsoft.core.game_manager_modes.finale_np import (
    launch_finale_np, finale_np_poser_fen, finale_np_set_camp_alain, finale_np_set_trait,
    finale_np_import_texte, finale_np_choisir_partie, finale_np_naviguer, finale_np_jouer,
    finale_np_enregistrer, finale_np_tirage_maj, finale_np_tirage_lancer,
    finale_np_tirage_remettre_zero, finale_np_tirage_annuler,
)
from nicsoft.core.game_manager_modes.mes_puzzles import (
    launch_mes_puzzles, mes_puzzles_supprimer,
    mes_puzzles_voir, mes_puzzles_voir_retour,
)
from nicsoft.core.game_manager_modes.mes_puzzles_edit import (
    mes_puzzles_editer, mes_puzzles_edit_retour, mes_puzzles_edit_poser_fen,
    mes_puzzles_edit_import_texte, mes_puzzles_edit_importer_lot,
    mes_puzzles_edit_choisir_partie, mes_puzzles_edit_naviguer,
    mes_puzzles_edit_solution_valider, mes_puzzles_edit_solution_effacer, mes_puzzles_edit_enregistrer,
)
from nicsoft.core.game_manager_modes.mes_puzzles_jouer import (
    mes_puzzles_jouer_lancer, mes_puzzles_jouer_lancer_un, mes_puzzles_jouer_coup, mes_puzzles_jouer_indice,
    mes_puzzles_jouer_voir_solution, mes_puzzles_jouer_recommencer, mes_puzzles_jouer_suivant,
    mes_puzzles_jouer_retour, mes_puzzles_jouer_bilan_retour,
)

__all__ = [
    "get_nl_inst_ref", "get_virtual_mode", "set_virtual_mode",
    "launch_pedagogique", "launch_humain", "launch_lichess", "launch_lichess_resume",
    "launch_lichess_puzzle",
    "check_lichess_resumable", "check_lichess_network_status", "check_lichess_puzzle_dashboard",
    "check_lichess_puzzle_daily_counts", "get_lichess_network_indicator_snapshot",
    "abandon_lichess_game", "launch_retranscription",
    "launch_exercices", "start_exercice", "start_drill",
    "launch_labo",
    "launch_finales_menu", "launch_finale", "finale_renommer", "finale_supprimer",
    "finale_recettes_ouvrir", "finale_recette_ajouter", "finale_recette_supprimer",
    "finale_enregistrer_toggle", "finale_enregistrer_dossier",
    "finale_bilan_copier", "finale_bilan_vider",
    "launch_finale_np", "finale_np_poser_fen", "finale_np_set_camp_alain", "finale_np_set_trait",
    "finale_np_import_texte", "finale_np_choisir_partie", "finale_np_naviguer", "finale_np_jouer",
    "finale_np_enregistrer", "finale_np_tirage_maj", "finale_np_tirage_lancer",
    "finale_np_tirage_remettre_zero", "finale_np_tirage_annuler",
    "launch_mes_puzzles", "mes_puzzles_supprimer",
    "mes_puzzles_voir", "mes_puzzles_voir_retour",
    "mes_puzzles_editer", "mes_puzzles_edit_retour", "mes_puzzles_edit_poser_fen",
    "mes_puzzles_edit_import_texte", "mes_puzzles_edit_importer_lot",
    "mes_puzzles_edit_choisir_partie", "mes_puzzles_edit_naviguer",
    "mes_puzzles_edit_solution_valider", "mes_puzzles_edit_solution_effacer", "mes_puzzles_edit_enregistrer",
    "mes_puzzles_jouer_lancer", "mes_puzzles_jouer_lancer_un", "mes_puzzles_jouer_coup", "mes_puzzles_jouer_indice",
    "mes_puzzles_jouer_voir_solution", "mes_puzzles_jouer_recommencer", "mes_puzzles_jouer_suivant",
    "mes_puzzles_jouer_retour", "mes_puzzles_jouer_bilan_retour",
]

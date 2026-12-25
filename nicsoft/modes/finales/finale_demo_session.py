"""
nicsoft/modes/finales/finale_demo_session.py — AlChess (issue #496, étape 4a)

« Démonstration » d'une finale : rejoue une recette PGN (finale_demos.py) si
une ligne valide existe pour la position de DÉPART de la finale, sinon fait
jouer Stockfish pleine force des deux camps — un demi-coup à la fois,
navigable (avancer/reculer/retour au début). Comportement de référence :
ChessCoach (~/NicLink/data/import_chesscoach/reference/app.py,
on_finale_demo_start/_next/_prev, issues #28/#162/#166/#169/#184 de ce
projet), REVU pour AlChess — trois boutons de navigation explicites
(avancer/reculer/début) plutôt qu'une bascule « Voir une démonstration »/
« Coup suivant »/« Coup précédent », et toujours regardée du côté NORMAL
d'Alain, jamais camps inversés (ce réglage n'a d'effet qu'en partie libre —
voir docs/contexte/finales.md).

Pure Python (ARC-001, garde test_no_web_import.py) : n'importe ni
nicsoft.web ni engine_manager — `jouer_fn(board) -> chess.Move | None` (le
même que l'adversaire de la partie libre, jamais un second moteur) est
injecté par l'appelant (core/game_manager_modes/finales.py).
"""

from pathlib import Path

import chess

from nicsoft import config
from nicsoft.engine.board_utils import san_ep
from nicsoft.modes.finales import finale_demos
from nicsoft.modes.finales.finale_partie import (
    camp_depuis_str, camp_vers_str, cases_hachurees, determiner_camp_perdant, etat_fin_partie,
)

# Fin de la LIGNE de démonstration (mode "pgn" seulement) — jamais produite
# par etat_fin_partie() (mat/pat/matériel insuffisant/répétition/75 coups) :
# la recette elle-même s'arrête sans conclusion chess.Board (technique
# montrée jusqu'à une position clairement gagnée/simplifiée, pas forcément
# jusqu'au mat).
RAISON_FIN_LIGNE = "fin_ligne"


class SessionDemo:
    """Démonstration en cours pour la position de DÉPART d'UNE finale —
    voir docstring de module pour le comportement général.

    `moves`/`coups_san` : coups déjà joués une fois dans cette
    démonstration, JAMAIS tronqués par un retour en arrière (même principe
    que ChessCoach, _finale_demo_history) ; `cursor` est le nombre de ces
    coups actuellement appliqués à `board` (0 = position de départ).
    `avancer()` ne recalcule donc un coup NEUF qu'à la frontière
    (cursor == len(moves)) — indispensable pour que la démonstration
    Stockfish rejoue EXACTEMENT la même suite après un ou plusieurs
    `reculer()`, au lieu d'un nouvel appel au moteur qui pourrait choisir un
    coup différent."""

    def __init__(
        self, board_depart: chess.Board, camp_alain: str, categorie: str,
        source: str, pgn_moves: list[chess.Move] | None,
        intro_comment: str | None, comments: list[str | None],
        ligne_titre: str | None, ligne_fichier: str | None,
    ) -> None:
        self.board_depart = board_depart.copy()
        self.board = board_depart.copy()
        self.camp_depart = board_depart.turn
        self.fullmove_depart = board_depart.fullmove_number
        # Toujours le côté NORMAL d'Alain — une démonstration ne se regarde
        # jamais camps inversés (issue #496, point 15).
        self.camp_alain = camp_depuis_str(camp_alain)
        self.camp_perdant = determiner_camp_perdant(board_depart)
        self._categorie = categorie
        # "pgn" (recette trouvée et valide) ou "stockfish" (repli — aucune
        # recette pour cette position, ou recette invalide).
        self.source = source
        self.pgn_moves = pgn_moves
        self.intro_comment = intro_comment
        self.comments = comments
        self.ligne_titre = ligne_titre
        self.ligne_fichier = ligne_fichier
        self.moves: list[chess.Move] = []
        self.coups_san: list[str] = []
        self.cursor = 0
        self.fin: dict | None = None

    def _fin_actuelle(self) -> dict | None:
        """Fin RÉELLE de partie (mat/pat/matériel insuffisant/répétition/75
        coups — jamais la fin « promotion confirmée gagnante » de #492,
        propre à la partie libre, voir issue #496 point 10) en priorité ;
        à défaut, en mode "pgn", la ligne elle-même peut s'arrêter sans
        conclusion chess.Board."""
        info = etat_fin_partie(self.board)
        if info is not None:
            return info
        if self.source == "pgn" and self.pgn_moves is not None and self.cursor >= len(self.pgn_moves):
            return {"gagnant": None, "raison": RAISON_FIN_LIGNE}
        return None

    def avancer(self, jouer_fn) -> bool:
        """Joue un demi-coup de plus, quel que soit le camp au trait — pas
        de « coup d'Alain » ici. Rejoue `moves[cursor]` SANS LE RECALCULER
        si un retour en arrière a déjà eu lieu (cursor < len(moves)) ;
        sinon lit le coup suivant de la recette (mode "pgn", aucun appel
        moteur) ou appelle `jouer_fn` (mode "stockfish" — même fonction que
        l'adversaire/l'indice de la partie libre, jamais un second moteur).
        Ne fait rien (False) si la démonstration est déjà terminée, ou si
        `jouer_fn`/la recette ne fournit aucun coup (défensif — ne devrait
        pas arriver en pratique).

        Issue #500, correctif A1 : `coups_san` n'est complété qu'au moment
        où un coup est VRAIMENT nouveau (branche `else` ci-dessous) — un
        simple rejeu d'un coup déjà connu (retour en arrière puis à nouveau
        `avancer()`) ne doit JAMAIS lui rajouter une seconde entrée, sinon
        `coups_san` grossit à chaque appel alors que `moves` ne grossit
        qu'une fois par position nouvelle : les deux listes divergent, et
        tout ce qui lit `coups_san` ensuite (l'affichage, le commentaire
        associé, « Jouer à partir d'ici ») devient faux après un ou
        plusieurs allers-retours (défaut constaté : « Kd6 Kd8 e6 Kd8 » au
        lieu de « Kd6 Kd8 e6 Ke8 » après deux reculs puis un ré-avancement
        jusqu'au 4e coup)."""
        if self.fin is not None:
            return False
        if self.cursor < len(self.moves):
            move = self.moves[self.cursor]
        else:
            if self.source == "pgn":
                move = (
                    self.pgn_moves[self.cursor]
                    if self.pgn_moves is not None and self.cursor < len(self.pgn_moves)
                    else None
                )
            else:
                move = jouer_fn(self.board)
            if move is None or move not in self.board.legal_moves:
                return False
            self.moves.append(move)
            self.coups_san.append(san_ep(self.board, move))
        self.board.push(move)
        self.cursor += 1
        self.fin = self._fin_actuelle()
        return True

    def reculer(self) -> bool:
        """Revient d'un demi-coup — ne retire RIEN de `moves`/`coups_san`
        (voir docstring de classe) : seuls `board` et `cursor` reculent,
        pour qu'un `avancer()` ultérieur rejoue ce même coup sans le
        recalculer. Refusé (False) à la position de départ."""
        if self.cursor <= 0:
            return False
        self.board.pop()
        self.cursor -= 1
        self.fin = None
        return True

    def debut(self) -> None:
        """Retour à la position de départ de CETTE démonstration — jamais
        un nouveau tirage/une nouvelle recherche de recette (voir
        demarrer_demo, qui seul fait ce choix)."""
        self.board = self.board_depart.copy()
        self.cursor = 0
        self.fin = None

    def commentaire_info(self) -> dict | None:
        """Commentaire PGN à afficher pour la position ATTEINTE (après
        `cursor` demi-coups) — None hors mode "pgn" (aucun commentaire
        n'est jamais inventé pour un coup choisi par Stockfish). `cursor`
        à 0 : commentaire d'introduction (sans coup associé) ; sinon celui
        du DERNIER coup joué pour atteindre cette position."""
        if self.source != "pgn":
            return None
        if self.cursor <= 0:
            if not self.intro_comment:
                return None
            return {"commentaire": self.intro_comment, "coup": None}
        idx = self.cursor - 1
        if idx >= len(self.comments) or not self.comments[idx]:
            return None
        coup = self.coups_san[idx] if idx < len(self.coups_san) else None
        return {"commentaire": self.comments[idx], "coup": coup}

    def jouer_a_partir_d_ici(self) -> tuple[chess.Board, list[str]]:
        """« Jouer à partir d'ici » (issue #496, point 12) : position/coups
        déjà montrés jusqu'ici (`cursor` demi-coups) — ceux qui suivaient
        avant un retour en arrière sont abandonnés, jamais repris dans la
        nouvelle partie libre (voir finale_partie.PartieFinale.depuis_demo,
        appelé par l'appelant avec le résultat de cette méthode)."""
        return self.board.copy(), list(self.coups_san[: self.cursor])

    def etat(self) -> dict:
        """Même esprit que PartieFinale.etat() (issue #466) : types natifs
        seulement, pour transmission directe à l'écran — fusionné par
        l'appelant (core/game_manager_modes/finales.py) avec les champs
        communs aux deux étapes ("etape", "lignes_demo", ...)."""
        commentaire_info = self.commentaire_info()
        return {
            "fen": self.board.fen(),
            "camp_alain": camp_vers_str(self.camp_alain),
            "camp_perdant": camp_vers_str(self.camp_perdant) if self.camp_perdant is not None else None,
            "trait": camp_vers_str(self.board.turn),
            "camp_depart": camp_vers_str(self.camp_depart),
            "fullmove_depart": self.fullmove_depart,
            "coups": list(self.coups_san[: self.cursor]),
            "fin": self.fin,
            "hachures": cases_hachurees(self.board, self.camp_perdant, self.camp_alain),
            # Issue #512, point 8/9 : voir PartieFinale.etat() — même calcul,
            # toujours depuis `self.board.move_stack` (jamais tronqué par un
            # retour en arrière, voir docstring de classe).
            "dernier_coup_uci": self.board.move_stack[-1].uci() if self.board.move_stack else None,
            "demo_cursor": self.cursor,
            "demo_peut_reculer": self.cursor > 0,
            "demo_peut_avancer": self.fin is None,
            "demo_source": self.source,
            "demo_ligne_titre": self.ligne_titre,
            "demo_ligne_fichier": self.ligne_fichier,
            "demo_commentaire": commentaire_info.get("commentaire") if commentaire_info else None,
            "demo_commentaire_coup": commentaire_info.get("coup") if commentaire_info else None,
            "jouer_ici_dispo": self.fin is None,
        }


def lignes_demo_disponibles(fen_depart: str) -> list[dict]:
    """Lignes de démonstration de la position de DÉPART `fen_depart` (voir
    finale_demos.lister_lignes_demo) — à calculer UNE SEULE FOIS par
    session (core/game_manager_modes/finales.py), jamais recalculé à
    chaque coup/changement d'étape. Liste vide si `fen_depart` est
    invalide (défensif — ne devrait pas arriver, vient toujours de
    finales.json)."""
    try:
        board_depart = chess.Board(fen_depart)
    except ValueError:
        return []
    return finale_demos.lister_lignes_demo(board_depart)


def demarrer_demo(fen_depart: str, camp_alain: str, categorie: str, fichier_choisi: str | None) -> SessionDemo:
    """Démarre (ou relance) une démonstration pour la position de DÉPART
    `fen_depart` — JAMAIS la position atteinte par une partie en cours ou
    une démonstration précédente (issue #496, point 14). Recette PGN si
    une ligne valide existe (`fichier_choisi` doit être le nom d'une ligne
    VALIDE parmi celles de cette position — voir
    finale_demos.choisir_ligne_demo, repli silencieux sur la première ligne
    valide sinon), sinon Stockfish (source "stockfish", voir
    SessionDemo.avancer)."""
    board_depart = chess.Board(fen_depart)
    lignes = finale_demos.lister_lignes_demo(board_depart)
    ligne_choisie = finale_demos.choisir_ligne_demo(lignes, fichier_choisi)
    if ligne_choisie is not None:
        pgn_path = Path(config.FINALE_DEMOS_DIR) / ligne_choisie["fichier"]
        pgn_moves = finale_demos.charger_ligne_demo(pgn_path, board_depart)
        if pgn_moves is not None:
            intro, comments = finale_demos.charger_commentaires_demo(pgn_path, len(pgn_moves))
            return SessionDemo(
                board_depart, camp_alain, categorie, "pgn", pgn_moves, intro, comments,
                ligne_choisie["titre"], ligne_choisie["fichier"],
            )
        # Défensif : la ligne a été invalidée entre lister_lignes_demo() et
        # cette relecture (fichier modifié/supprimé sur disque) — repli
        # silencieux sur Stockfish, jamais un plantage.
    return SessionDemo(board_depart, camp_alain, categorie, "stockfish", None, None, [], None, None)

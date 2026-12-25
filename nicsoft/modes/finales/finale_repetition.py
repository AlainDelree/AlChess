"""
nicsoft/modes/finales/finale_repetition.py — AlChess (issue #500, étape 4b)

« Répétition guidée » et « Répétition sans filet » : Alain rejoue lui-même
une recette PGN (finale_demos.py, même fichiers que la démonstration — voir
finale_demo_session.py et docs/contexte/finales.md), des deux côtés ; c'est
TOUJOURS la recette qui dit le coup à jouer tant qu'on la suit, jamais les
tables ni Stockfish (voir SessionRepetition ci-dessous).

Comportement inspiré de ChessCoach (reference/app.py, issue #171 « Répétition
guidée », issue #177 étape 3 « Répétition sans filet ») — jamais recopié
(voir docs/contexte/finales.md). Trois différences DÉLIBÉRÉES avec ChessCoach,
sur demande explicite de l'issue #500 :

1. Le verdict d'un coup hors recette, EN RÉPÉTITION GUIDÉE SEULEMENT
   (`evaluer_coup_hors_recette` ci-dessous) : ChessCoach compare directement
   deux DTZ BRUTES (`_evaluer_coup_hors_recette_finale`), ce qui souffre du
   même défaut qu'avant les issues #488/#490 côté AlChess (un coup de pion/
   une prise qui garde le gain peut sembler "plus lent" qu'un simple coup de
   roi, alors qu'il gagne immédiatement). Ici, la même distance CORRIGÉE que
   finale_coup_du.py (`syzygy_tables.distances_dtz_coups_preservant_resultat`)
   est utilisée, et la VRAIE distance au mat (`dtm_fn`, service Lichess,
   même contrat que finale_tablebase.distances_dtm_coups) est essayée en
   PRIORITÉ quand les deux coups comparés la fournissent tous les deux.
2. En répétition guidée, SEULS les coups classés "moins_bon" comptent comme
   des erreurs dans le résumé final (issue #500, point 17) — ChessCoach
   incrémente son compteur d'erreurs à CHAQUE coup refusé, "aussi_valable"
   compris. Les coups "aussi_valable" sont comptés à part ici
   (`aussi_valables`, voir résumé).
3. Structure : ChessCoach n'a qu'UN seul flux de répétition, avec un
   drapeau booléen `_finale_repetition_sans_filet` lu une seule fois à
   l'ouverture (`data["sans_filet"]`, jamais remodifié en cours de session)
   qui bascule le comportement interne. Ici, guidée et sans filet sont deux
   étapes distinctes (`ETAPE_REPETITION_GUIDEE`/`ETAPE_REPETITION_SANS_FILET`
   dans core/game_manager_modes/finales.py), chacune avec sa propre case à
   cocher, son propre grisage et son propre `SessionRepetition(mode=...)` —
   plus cohérent avec le choix d'étape à 4 entrées explicitement demandé par
   l'issue #500 (point B) que le flag unique de ChessCoach.

Pure Python (ARC-001, garde test_no_web_import.py) : n'importe ni
nicsoft.web ni engine_manager. `jouer_fn`/`evaluer_apres_fn`/`dtm_fn` sont
injectés par l'appelant (core/game_manager_modes/finales.py) — jamais aucun
moteur/réseau réel importé ici.
"""

import chess

from nicsoft.config import FINALE_REPETITION_MARGE_CP
from nicsoft.engine.board_utils import san_ep
from nicsoft.modes.finales import syzygy_tables
from nicsoft.modes.finales.finale_demo_session import RAISON_FIN_LIGNE
from nicsoft.modes.finales.finale_partie import (
    camp_depuis_str, camp_vers_str, cases_hachurees, determiner_camp_perdant, etat_fin_partie,
)

MODE_GUIDEE = "guidee"
MODE_SANS_FILET = "sans_filet"

# Verdicts possibles d'un coup refusé en répétition guidée (point 10) —
# None : aucune source ne répond, jamais de verdict inventé.
VERDICT_AUSSI_VALABLE = "aussi_valable"
VERDICT_MOINS_BON = "moins_bon"


def evaluer_coup_hors_recette(
    fen_avant: str,
    move_joue: chess.Move,
    move_recette: chess.Move,
    evaluer_apres_fn=None,
    dtm_fn=None,
    marge_cp: int | None = None,
) -> str | None:
    """Répétition guidée (point 10) : verdict sur un coup d'Alain qui
    diffère du coup attendu de la recette PGN — jamais pour décider si ce
    coup est accepté (il est TOUJOURS refusé en répétition guidée, voir
    SessionRepetition.jouer_coup_alain), seulement pour nuancer le message
    affiché ensuite.

    Dans le périmètre des tables Syzygy locales
    (syzygy_tables.distances_dtz_coups_preservant_resultat) : "aussi_valable"
    si le coup joué préserve le MÊME résultat théorique que la recette ET
    atteint une distance au moins aussi bonne — VRAIE distance au mat
    (`dtm_fn`, voir docstring de module) en priorité si elle couvre les DEUX
    coups comparés, sinon la distance CORRIGÉE déjà renvoyée par
    `distances_dtz_coups_preservant_resultat` (jamais la DTZ brute, voir
    docstring de module) ; "moins_bon" sinon. Hors tables (ou verdict
    indécidable avec elles), repli sur un contrôle Stockfish à marge
    raisonnable (`marge_cp`, défaut `config.FINALE_REPETITION_MARGE_CP`)
    comparant l'évaluation de la position après chacun des deux coups, du
    point de vue du camp qui vient de jouer (`evaluer_apres_fn(board_apres,
    camp_color) -> int | None`, même unité que la classification Stockfish
    des autres modules du paquet, PAS un deuxième moteur).

    Retourne None si l'analyse est indisponible dans les deux régimes —
    l'appelant doit alors se limiter au message "ce n'est pas le coup de la
    recette", sans nuance supplémentaire (point 10)."""
    try:
        board = chess.Board(fen_avant)
    except Exception:
        return None
    if move_joue not in board.legal_moves or move_recette not in board.legal_moves:
        return None

    camp_color = board.turn
    uci_joue = move_joue.uci()
    uci_recette = move_recette.uci()

    info = syzygy_tables.distances_dtz_coups_preservant_resultat(board)
    if info is not None:
        distances = info["distances"]
        resultat = info["resultat"]
        d_joue = distances.get(uci_joue)
        d_recette = distances.get(uci_recette)
        if d_joue is not None and d_recette is not None:
            if resultat == 0:
                # Les deux coups tiennent la nulle : rien à départager.
                return VERDICT_AUSSI_VALABLE
            if resultat > 0 and dtm_fn is not None:
                dtm_map = dtm_fn(fen_avant)
                if dtm_map is not None and uci_joue in dtm_map and uci_recette in dtm_map:
                    return (
                        VERDICT_AUSSI_VALABLE if dtm_map[uci_joue] <= dtm_map[uci_recette]
                        else VERDICT_MOINS_BON
                    )
            if resultat > 0:
                return VERDICT_AUSSI_VALABLE if d_joue <= d_recette else VERDICT_MOINS_BON
            # resultat < 0 (camp perdant) : la meilleure défense est celle
            # qui RÉSISTE le plus longtemps (distance maximale), comme
            # finale_indice.py (coup_le_plus_lent).
            return VERDICT_AUSSI_VALABLE if d_joue >= d_recette else VERDICT_MOINS_BON
        if d_joue is None and d_recette is not None:
            # Le coup joué ne préserve même pas le résultat théorique de la
            # recette : nécessairement moins bon, pas besoin de Stockfish.
            return VERDICT_MOINS_BON
        # d_recette absent (cas limite, ne devrait pas arriver en pratique
        # si la recette est elle-même correcte) : repli Stockfish ci-dessous.

    if evaluer_apres_fn is None:
        return None
    try:
        board_joue = board.copy()
        board_joue.push(move_joue)
        board_recette = board.copy()
        board_recette.push(move_recette)
    except Exception:
        return None
    val_joue = evaluer_apres_fn(board_joue, camp_color)
    val_recette = evaluer_apres_fn(board_recette, camp_color)
    if val_joue is None or val_recette is None:
        return None
    marge = marge_cp if marge_cp is not None else FINALE_REPETITION_MARGE_CP
    return VERDICT_AUSSI_VALABLE if (val_recette - val_joue) <= marge else VERDICT_MOINS_BON


class SessionRepetition:
    """Déroulement d'UNE répétition (guidée ou sans filet) tant qu'elle suit
    encore la recette (`diverged` == False) — toujours du côté NORMAL
    d'Alain (point 6, jamais camps inversés). Plateau mutable + historique
    jamais tronqué (même convention que SessionDemo/PartieFinale) : aucune
    reconstruction par FEN en cours de route.

    En répétition sans filet, dès qu'Alain joue un coup différent de la
    recette (`jouer_coup_alain` -> "diverge"), cette session s'arrête là
    (`diverged = True`, `fin` reste None) — l'appelant (core/
    game_manager_modes/finales.py) construit alors une PartieFinale normale
    via `PartieFinale.depuis_demo()` à partir de `self.board`/`self.coups_san`
    pour la suite (point 15, "comme une partie libre depuis cette
    position") ; voir `_coups_herites` de PartieFinale, qui protège déjà
    exactement ce préfixe contre "Reprendre mon coup" ET contre "Camps
    inversés" (point 15, "seul Camps inversés reste grisé")."""

    def __init__(
        self, board_depart: chess.Board, camp_alain: str, categorie: str, mode: str,
        pgn_moves: list[chess.Move], comments: list[str | None], intro_comment: str | None,
        ligne_titre: str | None, ligne_fichier: str,
    ) -> None:
        self.board_depart = board_depart.copy()
        self.board = board_depart.copy()
        self.camp_depart = board_depart.turn
        self.fullmove_depart = board_depart.fullmove_number
        # Toujours le côté NORMAL d'Alain (point 6) — jamais camps inversés.
        self.camp_alain = camp_depuis_str(camp_alain)
        self.camp_perdant = determiner_camp_perdant(board_depart)
        self._categorie = categorie
        self.mode = mode  # MODE_GUIDEE | MODE_SANS_FILET
        self.pgn_moves = pgn_moves
        self.comments = comments
        self.intro_comment = intro_comment
        self.ligne_titre = ligne_titre
        self.ligne_fichier = ligne_fichier
        self.coups_san: list[str] = []
        self.cursor = 0
        # Coups RÉELLEMENT joués par Alain (jamais la réponse automatique de
        # l'adversaire, y compris son éventuel coup d'ouverture).
        self.coups_alain_joues = 0
        self.erreurs = 0
        self.aides = 0
        # Guidée seulement (point 17) — jamais incrémenté en sans filet, qui
        # n'a pas cette nuance (point 15).
        self.aussi_valables = 0
        # « Voir le coup » (point 12) : une seule fois par coup — indices de
        # `cursor` déjà révélés.
        self._hint_cursors: set[int] = set()
        self.fin: dict | None = None
        self.diverged = False
        # Position du curseur au moment de la divergence (sans filet
        # seulement) — None tant qu'elle n'a pas eu lieu. Sert à
        # l'appelant pour construire `_coups_herites` de la PartieFinale
        # de continuation (point 16, "revenir avant l'écart").
        self.cursor_divergence: int | None = None

    # ── Position / tour ──────────────────────────────────────────────────

    def trait_est_alain(self) -> bool:
        return self.board.turn == self.camp_alain

    def coup_attendu(self) -> chess.Move | None:
        """Coup de la recette à cette position — None si la ligne est déjà
        terminée (fin réelle ou fin de ligne) ou si on a déjà divergé."""
        if self.fin is not None or self.diverged or self.cursor >= len(self.pgn_moves):
            return None
        return self.pgn_moves[self.cursor]

    def _fin_actuelle(self) -> dict | None:
        info = etat_fin_partie(self.board)
        if info is not None:
            return info
        if self.cursor >= len(self.pgn_moves):
            return {"gagnant": None, "raison": RAISON_FIN_LIGNE}
        return None

    def _pousser(self, move: chess.Move) -> None:
        self.coups_san.append(san_ep(self.board, move))
        self.board.push(move)
        self.cursor += 1
        self.fin = self._fin_actuelle()

    # ── Coups ────────────────────────────────────────────────────────────

    def jouer_coup_adversaire_recette(self) -> chess.Move | None:
        """À appeler par l'appelant quand c'est le trait de l'adversaire et
        que la ligne continue — pousse TOUJOURS `pgn_moves[cursor]` tel
        quel (jamais calculé, point 6). Ne fait rien (None) si ce n'est pas
        son trait, si la ligne est terminée ou si on a divergé."""
        if self.fin is not None or self.diverged or self.trait_est_alain():
            return None
        if self.cursor >= len(self.pgn_moves):
            return None
        move = self.pgn_moves[self.cursor]
        self._pousser(move)
        return move

    def jouer_coup_alain(self, move: chess.Move) -> str:
        """`move` déjà vérifié légal par l'appelant, trait d'Alain déjà
        vérifié par `coup_attendu()` non None. Retourne :
          - "accepte" : coup de la recette, poussé normalement ;
          - "diverge" (sans filet seulement) : coup différent, ACCEPTÉ ET
            COMPTÉ comme une erreur tout de suite (point 15) — rien n'est
            poussé sur CE plateau, à l'appelant de construire la partie
            libre de continuation à partir de `self.board` (position
            AVANT ce coup) et de ce même `move` ;
          - "refuse" (guidée seulement) : coup différent, REFUSÉ — rien
            n'est joué, `self.board` inchangé (point 9) ; l'erreur n'est
            comptée qu'après verdict (voir `enregistrer_verdict`, point
            17)."""
        attendu = self.coup_attendu()
        if attendu is None or not self.trait_est_alain():
            return "invalide"
        if move == attendu:
            self.coups_alain_joues += 1
            self._pousser(move)
            return "accepte"
        if self.mode == MODE_SANS_FILET:
            self.erreurs += 1
            self.coups_alain_joues += 1
            self.cursor_divergence = self.cursor
            self.diverged = True
            return "diverge"
        return "refuse"

    def reprise_atteint_frontiere(self) -> None:
        """Issue #502, point 2 : à appeler par l'appelant (sans filet
        seulement) quand « Reprendre mon coup » ramène EXACTEMENT à la
        position d'avant l'écart (`len(partie.board.move_stack) ==
        partie.coups_herites`, voir core/game_manager_modes/finales.py) —
        remet la session sur la recette (point 16, déjà fait par
        l'appelant avant #502) ET retire de `coups_alain_joues` le coup de
        l'écart lui-même, compté au moment de la divergence
        (`jouer_coup_alain` ci-dessus) mais plus un coup réellement joué
        par Alain une fois qu'on est revenu pile avant lui. L'erreur et
        l'aide déjà comptées (`erreurs`/`aides`) ne sont JAMAIS touchées
        ici — seul ce compteur distinct."""
        self.diverged = False
        self.cursor_divergence = None
        self.coups_alain_joues = max(0, self.coups_alain_joues - 1)

    def enregistrer_verdict(self, verdict: str | None) -> None:
        """Guidée seulement (point 17) — appelé par l'appelant une fois le
        verdict d'un coup refusé calculé (point 10), SEULEMENT s'il n'est
        pas périmé (jeton de génération géré par l'appelant, point 11) :
        seul "moins_bon" compte comme une erreur, "aussi_valable" est
        compté séparément, aucun verdict (None) n'incrémente rien ici."""
        if verdict == VERDICT_MOINS_BON:
            self.erreurs += 1
        elif verdict == VERDICT_AUSSI_VALABLE:
            self.aussi_valables += 1

    def voir_le_coup(self) -> chess.Move | None:
        """« Voir le coup » (point 12, guidée seulement — l'appelant ne doit
        jamais appeler ceci en sans filet, point 14) : révèle le coup
        attendu SANS rien jouer, compte comme une aide une seule fois par
        coup (indice de `cursor`)."""
        move = self.coup_attendu()
        if move is None:
            return None
        if self.cursor not in self._hint_cursors:
            self._hint_cursors.add(self.cursor)
            self.aides += 1
        return move

    # ── Commentaires (guidée seulement, point 13/14) ────────────────────

    def commentaire_info(self) -> dict | None:
        if self.mode != MODE_GUIDEE:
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

    # ── Résumé de fin (point 17) ─────────────────────────────────────────

    def resume(self) -> dict:
        return {
            "ligne_titre": self.ligne_titre,
            "nb_coups": self.coups_alain_joues,
            "erreurs": self.erreurs,
            "aides": self.aides,
            "aussi_valables": self.aussi_valables if self.mode == MODE_GUIDEE else None,
        }

    # ── État transmis à l'écran ──────────────────────────────────────────

    def etat(self) -> dict:
        commentaire_info = self.commentaire_info()
        return {
            "fen": self.board.fen(),
            "camp_alain": camp_vers_str(self.camp_alain),
            "camp_perdant": camp_vers_str(self.camp_perdant) if self.camp_perdant is not None else None,
            "camps_inverses": False,
            "camps_inverses_modifiable": False,
            "coups_alain_joues": self.coups_alain_joues,
            "trait": camp_vers_str(self.board.turn),
            "camp_depart": camp_vers_str(self.camp_depart),
            "fullmove_depart": self.fullmove_depart,
            "coups": list(self.coups_san),
            "coup_du": [None] * len(self.coups_san),
            "dernier_coup_du": None,
            "fin": self.fin,
            "cinquante_coups": None,
            "hachures": cases_hachurees(self.board, self.camp_perdant, self.camp_alain),
            # Issue #512, point 8 : voir PartieFinale.etat().
            "dernier_coup_uci": self.board.move_stack[-1].uci() if self.board.move_stack else None,
            "rep_mode": self.mode,
            "rep_erreurs": self.erreurs,
            "rep_aides": self.aides,
            "rep_aussi_valables": self.aussi_valables if self.mode == MODE_GUIDEE else None,
            "rep_hint_dispo": self.mode == MODE_GUIDEE and self.coup_attendu() is not None,
            "rep_hint_deja_utilise": self.cursor in self._hint_cursors,
            "rep_diverged": self.diverged,
            "rep_commentaire": commentaire_info.get("commentaire") if commentaire_info else None,
            "rep_commentaire_coup": commentaire_info.get("coup") if commentaire_info else None,
            "ligne_titre": self.ligne_titre,
            "ligne_fichier": self.ligne_fichier,
            # Issue #500, point 17 : résumé de fin, calculé à la demande
            # depuis les compteurs déjà mémorisés — toujours cohérent après
            # un rechargement de page (point 20), sans champ séparé à tenir
            # à jour en parallèle.
            "rep_resume": self.resume() if self.fin is not None else None,
        }

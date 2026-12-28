"""
nicsoft/engine/engine_analysis.py — NicLink
Méthodes d'analyse de position/coup pour EngineManager (évaluation, qualité
des coups joués, ligne punitive, MultiPV). Regroupées dans un mixin pour que
EngineManager (nicsoft/engine/uci_engine.py) reste lisible — comportement et
API inchangés par rapport à l'ancien engine_manager.py monolithique.
"""

import logging

import chess
import chess.engine

from nicsoft.engine.move_quality import (
    classifier_coup_winrate,
    REVIEW_DEPTH,
    REVIEW_DEPTH_PASS2,
    REVIEW_N_LINES,
    REVIEW_PASS2_SEUIL_CP,
)

logger = logging.getLogger("EngineManager")

# Valeur conventionnelle (centipions) représentant un mat, pour
# l'affichage seulement — jamais utilisée pour classer un coup (la
# classification se fait en chances de gain, voir move_quality.py). Même
# plafond que la barre d'évaluation de l'écran d'analyse (10 pions,
# EVAL_BAR_CAP_PAWNS dans review_multipv.py) plutôt qu'une valeur énorme et
# artificielle — un "999cp" reste lisible, un "99455cp" ressemblerait à un bug.
_MATE_CP_AFFICHAGE = 1_000


def _cp_equiv_affichage(cp: int | None, mate: int | None) -> int:
    if mate is not None:
        return (_MATE_CP_AFFICHAGE - abs(mate)) if mate > 0 else -(_MATE_CP_AFFICHAGE - abs(mate))
    return cp if cp is not None else 0


def _delta_cp_affichage(best_cp, best_mate, played_cp, played_mate) -> int:
    """Perte approximative en centipions, pour l'affichage seulement (ex.
    "123cp" à côté du symbole ?!/?/??) — jamais la base de la
    classification elle-même, qui se fait en chances de gain."""
    return max(0, _cp_equiv_affichage(best_cp, best_mate) - _cp_equiv_affichage(played_cp, played_mate))


class EngineAnalysisMixin:
    """
    Méthodes d'analyse — attendent sur self : _lock_eval, _engine_eval,
    _analyse_active (fournis par EngineManager.__init__).
    """

    def evaluate(self, board: chess.Board, depth: int = 8, movetime: float | None = None) -> dict:
        """
        Évalue une position avec le moteur d'évaluation (pleine force).

        `movetime` (secondes, issue #508) : si fourni, limite la recherche en
        TEMPS plutôt qu'en profondeur (`depth` alors ignoré) — utilisé par le
        tirage « Au hasard avec Stockfish » (nicsoft/modes/finales/
        finale_stockfish_hasard.py), qui doit borner la durée de CHAQUE essai
        (config.FINALE_STOCKFISH_GENERATION_TEMPS_S) plutôt qu'une profondeur
        fixe, pour s'adapter à la machine sans dépasser le budget global du
        tirage. `None` (défaut) : comportement STRICTEMENT inchangé pour tous
        les appelants existants (labo, pédagogique, finale_np, finale_coup_du…).

        Retourne un dict :
          {
            "cp"      : int | None,   # centipawns du point de vue du joueur actif
            "mate"    : int | None,   # coups avant mat (négatif = on se fait mater)
            "wdl"     : (int, int, int) | None,  # (victoire, nulle, défaite) /1000
            "best_move": str | None,  # meilleur coup UCI
          }
        """
        with self._lock_eval:
            if not self._engine_eval:
                return {"cp": None, "mate": None, "wdl": None, "best_move": None}
            try:
                limit = chess.engine.Limit(time=movetime) if movetime is not None else chess.engine.Limit(depth=depth)
                info = self._engine_eval.analyse(
                    board,
                    limit,
                    info=chess.engine.INFO_ALL,
                )
                score = info.get("score")
                pv    = info.get("pv", [])

                cp   = None
                mate = None
                wdl  = None

                if score:
                    pov_score = score.pov(board.turn)
                    if pov_score.is_mate():
                        mate = pov_score.mate()
                    else:
                        cp = pov_score.score()
                    # WDL du point de vue du joueur actif
                    if self._supports_wdl and score.wdl():
                        w = score.wdl().pov(board.turn)
                        wdl = (w.wins, w.draws, w.losses)

                best_move = pv[0].uci() if pv else None

                return {"cp": cp, "mate": mate, "wdl": wdl, "best_move": best_move}

            except Exception as e:
                logger.error(f"Erreur evaluate : {e}")
                return {"cp": None, "mate": None, "wdl": None, "best_move": None}

    def get_move_full_strength(self, board: chess.Board, think_time: float = 1.0) -> chess.Move | None:
        """
        Demande le meilleur coup au moteur D'ÉVALUATION (`_engine_eval`,
        pleine force — jamais `_engine_play`, bridé en Elo) — issue #458,
        socle A : le futur mode Finales a besoin d'un adversaire à pleine
        force qui utilise les tables Syzygy (option UCI SyzygyPath,
        configurée côté appelant via `finale_engine_options()` dans
        `uci_engine.py`, jamais ici). Jamais appelée par les autres modes
        (pédagogique, labo) : `_engine_eval` ne sert jusqu'ici qu'à
        l'analyse, jamais à jouer un coup — ce comportement existant reste
        inchangé pour eux.

        Retourne le coup ou None en cas d'erreur/moteur indisponible.
        """
        with self._lock_eval:
            if not self._engine_eval:
                return None
            try:
                result = self._engine_eval.play(
                    board,
                    chess.engine.Limit(time=think_time),
                )
                return result.move
            except Exception as e:
                logger.error(f"Erreur get_move_full_strength : {e}")
                return None

    def evaluate_move(self, board: chess.Board, move: chess.Move,
                      depth: int = 8, n_lines: int = REVIEW_N_LINES,
                      ) -> tuple[str, int, str | None]:
        """
        Évalue la qualité d'un coup joué — issue #352 : réutilise EXACTEMENT
        la même recherche que les flèches de l'écran d'analyse
        (`get_multipv`, même profondeur), jamais un calcul séparé à une
        profondeur différente. Si le coup joué ne fait pas partie des
        `n_lines` meilleures lignes, il est évalué par une recherche
        restreinte à ce seul coup (`root_moves`) à la MÊME profondeur —
        toujours la même méthode, jamais un raccourci moins profond.

        La perte est mesurée en chances de gain (voir
        `move_quality.classifier_coup_winrate`), du point de vue du joueur
        qui a joué (blancs comme noirs) : `get_multipv` renvoie déjà ses
        évaluations du point de vue du camp au trait sur la position AVANT
        le coup, donc aucune inversion de signe n'est nécessaire ni risquée
        ici (contrairement à l'ancienne implémentation, qui évaluait la
        position après coup puis inversait le signe à la main).

        Retourne (qualite, delta_cp, best_move_uci) :
          - qualite    : "bon" / "imprecision" / "erreur" / "blunder"
          - delta_cp   : perte approximative en centipawns (0 = parfait),
                         pour l'affichage seulement — un mat gagné ou perdu
                         y est représenté par une valeur conventionnelle
                         très grande, jamais la vraie classification (qui
                         se fait sur la perte en chances de gain, pas sur
                         ce nombre)
          - best_move  : meilleur coup UCI si différent du coup joué, sinon None
        """
        qualite, delta_cp, best, _played_cp, _played_mate, _lines, _mate_lost = self._evaluate_move_full(
            board, move, depth=depth, n_lines=n_lines,
        )
        return qualite, delta_cp, best

    def _evaluate_move_full(self, board: chess.Board, move: chess.Move,
                             depth: int = 8, n_lines: int = REVIEW_N_LINES,
                             ) -> tuple[str, int, str | None, int | None, int | None, list[dict], bool]:
        """Même calcul qu'`evaluate_move` (voir sa docstring — jamais une
        profondeur ni une méthode différente), mais expose en plus
        `played_cp`/`played_mate` (point de vue du joueur qui vient de
        jouer, position résultant de son coup) — utilisé par
        `analyser_partie` pour l'évaluation absolue « [%eval ... ] » de
        l'écran d'analyse (issue #421, point 3), sans recalcul ni second
        appel moteur. `evaluate_move` reste inchangé pour ses appelants
        existants (labo/pédagogique).

        Expose en plus `lines`, la liste brute renvoyée par get_multipv()
        pour cette position (point de vue du camp au trait, pas encore
        formatée) — utilisé par la passe 2 de `analyser_partie` (issue
        #423) pour alimenter `ReviewMultiPVService.seed()` sans second
        appel moteur, afin que les flèches affichées plus tard pour un coup
        approfondi viennent de la MÊME recherche que sa marque (règle
        #352) plutôt que d'un recalcul à une profondeur différente.

        Issue #431 : expose enfin `mate_lost` — vrai quand la position
        avant le coup avait un mat forcé (`best_mate > 0`) et que le coup
        joué ne le garde pas (perte totale en chances de gain, voir
        `classifier_coup_winrate`/`perd_mat_force`), que ce mat ait été
        manqué (un autre coup existait) ou laissé s'échapper. Dans ce cas,
        `delta_cp` est fixé à `_MATE_CP_AFFICHAGE` (valeur conventionnelle
        bornée, jamais calculée par soustraction de deux équivalents de
        mat) — le calcul générique pouvait sinon rendre un delta proche de
        0 (l'évaluation du coup joué, à profondeur limitée, restant parfois
        aussi favorable en apparence que l'équivalent du mat perdu), ce qui
        affichait « ?? 0cp » : un symbole de gaffe à côté d'un nombre disant
        « aucune perte », les deux se contredisant."""
        if not self._analyse_active:
            return "bon", 0, None, None, None, [], False

        try:
            joueur = board.turn
            lines = self.get_multipv(board, n=n_lines, depth=depth)
            if not lines:
                return "bon", 0, None, None, None, [], False

            best_cp, best_mate = lines[0]["cp"], lines[0]["mate"]
            best_move_uci = lines[0]["move"]

            played_cp = played_mate = None
            for line in lines:
                if line["move"] == move.uci():
                    played_cp, played_mate = line["cp"], line["mate"]
                    break

            if played_cp is None and played_mate is None:
                # Coup joué hors des n_lines meilleures lignes : même
                # profondeur, même méthode (recherche restreinte à ce seul
                # coup), pas un calcul séparé plus rapide/moins profond.
                with self._lock_eval:
                    if not self._engine_eval:
                        return "bon", 0, None, None, None, lines, False
                    try:
                        info = self._engine_eval.analyse(
                            board, chess.engine.Limit(depth=depth),
                            root_moves=[move], info=chess.engine.INFO_SCORE,
                        )
                        score = info.get("score")
                    except Exception as e:
                        logger.warning(f"evaluate_move (root_moves) échoué : {e}")
                        score = None
                if score is not None:
                    pov = score.pov(joueur)
                    if pov.is_mate():
                        played_mate = pov.mate()
                    else:
                        played_cp = pov.score()

            qualite, _perte = classifier_coup_winrate(best_cp, best_mate, played_cp, played_mate)
            best = best_move_uci if best_move_uci != move.uci() else None
            # Reproduit exactement la condition `perd_mat_force` interne à
            # classifier_coup_winrate (jamais exposée telle quelle, pour ne
            # pas changer sa signature déjà couverte par ses propres tests)
            # — seule la combinaison qui y mène à "blunder" peut la vérifier.
            mate_lost = (
                qualite == "blunder" and best_mate is not None and best_mate > 0
                and not (played_mate is not None and played_mate > 0)
            )
            if mate_lost:
                delta_cp = _MATE_CP_AFFICHAGE
            else:
                delta_cp = _delta_cp_affichage(best_cp, best_mate, played_cp, played_mate)

            return qualite, delta_cp, best, played_cp, played_mate, lines, mate_lost

        except Exception as e:
            logger.error(f"Erreur evaluate_move : {e}")
            return "bon", 0, None, None, None, [], False

    def evaluate_move_loss_vs(self, board: chess.Board, move_played: chess.Move,
                               move_reference: chess.Move,
                               time_limit: float = 0.5) -> float | None:
        """
        Perte rapide en pions de `move_played` par rapport à `move_reference`
        (issue #450 — Drill « bon coup aussi »), du point de vue du camp au
        trait sur `board` (le même pour les deux coups, aucune inversion de
        signe nécessaire). Une seule recherche limitée en TEMPS (jamais en
        profondeur, pour s'adapter à la machine sans bloquer l'interface),
        restreinte aux deux coups (`root_moves`) — jamais la recherche
        complète de l'écran d'analyse (REVIEW_DEPTH), que ce soit en coût ou
        en méthode.

        Retourne `cp(move_reference) - cp(move_played)` en pions (négatif si
        `move_played` est en fait meilleur) ou None si le moteur
        d'évaluation est indisponible ou si l'évaluation échoue — l'appelant
        doit alors se replier silencieusement sur le comportement d'avant
        cette issue (coup compté comme une erreur).
        """
        with self._lock_eval:
            if not self._engine_eval:
                return None
            try:
                infos = self._engine_eval.analyse(
                    board, chess.engine.Limit(time=time_limit),
                    multipv=2, root_moves=[move_played, move_reference],
                    info=chess.engine.INFO_SCORE | chess.engine.INFO_PV,
                )
            except Exception as e:
                logger.warning(f"evaluate_move_loss_vs : {e}")
                return None
        joueur = board.turn
        cp_par_coup: dict[chess.Move, int] = {}
        for info in infos:
            pv = info.get("pv")
            score = info.get("score")
            if not pv or score is None:
                continue
            pov = score.pov(joueur)
            cp = None if pov.is_mate() else pov.score()
            mate = pov.mate() if pov.is_mate() else None
            cp_par_coup[pv[0]] = _cp_equiv_affichage(cp, mate)
        if move_played not in cp_par_coup or move_reference not in cp_par_coup:
            return None
        return (cp_par_coup[move_reference] - cp_par_coup[move_played]) / 100.0

    def get_punishment_line(self, board: chess.Board, move: chess.Move,
                             depth: int = 12, max_moves: int = 3) -> list[str]:
        """
        Retourne la ligne punitive après un coup humain.
        """
        with self._lock_eval:
            if not self._engine_eval:
                return []
            try:
                board_after = board.copy()
                board_after.push(move)
                info = self._engine_eval.analyse(
                    board_after,
                    chess.engine.Limit(depth=depth),
                    info=chess.engine.INFO_PV,
                )
                pv = info.get("pv", [])
                result = [m.uci() for m in pv[:max_moves]]
                logger.debug(f"get_punishment_line: {result}")
                return result
            except Exception as e:
                logger.error(f"Erreur get_punishment_line : {e}")
                return []

    def get_multipv(self, board: chess.Board, n: int = REVIEW_N_LINES,
                    depth: int = REVIEW_DEPTH) -> list[dict]:
        """
        Retourne les n meilleurs coups avec leur évaluation.
        Utile pour l'écran d'analyse.

        Retourne une liste de dict :
          [{"move": str (UCI), "cp": int, "mate": int | None,
            "pv": list[str] (UCI, continuation complète de cette ligne)}, ...]
          "pv" (issue #424) : même recherche, aucun second appel moteur —
          utilisée pour écrire la continuation des variantes des coups
          fautifs dans le PGN d'analyse (jusque-là seul pv[0] était gardé).
        """
        with self._lock_eval:
            if not self._engine_eval:
                return []
            try:
                infos = self._engine_eval.analyse(
                    board,
                    chess.engine.Limit(depth=depth),
                    multipv=n,
                    info=chess.engine.INFO_ALL,
                )
                result = []
                for info in infos:
                    pv    = info.get("pv", [])
                    score = info.get("score")
                    if not pv:
                        continue
                    move_uci = pv[0].uci()
                    cp   = None
                    mate = None
                    if score:
                        pov = score.pov(board.turn)
                        if pov.is_mate():
                            mate = pov.mate()
                        else:
                            cp = pov.score()
                    result.append({
                        "move": move_uci, "cp": cp, "mate": mate,
                        "pv": [m.uci() for m in pv],
                    })
                return result
            except Exception as e:
                logger.error(f"Erreur get_multipv : {e}")
                return []

    def analyser_partie(self, moves_uci: list[str],
                        callback=None,
                        seq_moves: int = 3,
                        should_continue=None,
                        faire_passe2: bool = True) -> list[dict]:
        """
        Analyse une liste de coups UCI, en deux passes (issue #423).

        Paramètres :
          moves_uci       : liste de coups UCI
          callback        : fonction(idx, total, résultat) appelée après
                            chaque coup, pour la passe 1 ET pour la passe 2
                            (résultat alors marqué `"pass": 2`, avec en plus
                            `refine_index`/`refine_total` — progression
                            dédiée à l'approfondissement, voir
                            server.py::on_analyser_pgn)
          seq_moves       : nombre de coups de la séquence punitive (3-5)
          should_continue : fonction() -> bool, vérifiée avant chaque coup
                            des DEUX passes (issue #342/#423) ; un retour
                            False arrête l'analyse avant le coup courant —
                            permet d'arrêter proprement une analyse
                            automatique (changement de partie, retour menu)
                            sans attendre la fin complète. Une passe 1
                            interrompue n'est jamais marquée comme terminée
                            par l'appelant et la passe 2 n'est alors pas
                            lancée ; une passe 2 interrompue en cours de
                            route laisse simplement les coups pas encore
                            approfondis avec leurs résultats de la passe 1,
                            sans erreur.
          faire_passe2    : True par défaut (compatibilité — ex. l'appelant
                            legacy nicsoft/engine/analyse.py). Issue #533 :
                            server.py::on_analyser_pgn appelle désormais
                            avec False — la passe 2 ne se lance plus toute
                            seule après la passe 1, seulement sur demande
                            explicite (bouton "🔍 Approfondir l'analyse"),
                            via approfondir_partie() ci-dessous.

        Retourne une liste de dict :
          [{"qualite": str, "delta_cp": int, "mate_lost": bool,
            "best_move": str | None, "punishment_line": list[str],
            "fen_avant_coup": str, "eval_cp": int | None,
            "eval_mate": int | None, "lines": list[dict]}, ...]
          `eval_cp`/`eval_mate` (issue #421, point 3) : évaluation APRÈS ce
          coup, point de vue des BLANCS (convention Lichess "[%eval ...]")
          — dérivée de `played_cp`/`played_mate` d'`_evaluate_move_full`
          (même recherche, aucun second appel moteur), None si l'analyse
          est inactive ou si ce coup précis n'a pas pu être évalué (jamais
          devinée).
          `lines` (issue #424) : liste brute de `get_multipv()` pour la
          position AVANT ce coup (même recherche, aucun second appel) —
          toujours présente, même en passe 1, pour que le PGN d'analyse
          puisse écrire les variantes d'un coup fautif dont la passe 2 n'a
          pas (encore) tourné, sans jamais recalculer à une profondeur
          différente (règle #352).
          `mate_lost` (issue #431) : vrai quand ce coup fait perdre un mat
          forcé que la position avait avant lui (voir
          `_evaluate_move_full`) — `delta_cp` vaut alors la valeur
          conventionnelle `_MATE_CP_AFFICHAGE`, jamais un nombre proche de 0
          qui contredirait la marque "??" ; consommé par
          `qualiteAnnotation()` (app.js) pour écrire "mat perdu" au lieu
          d'un nombre dans le texte de qualité du PGN d'analyse.
        """
        board     = chess.Board()
        resultats = []
        total     = len(moves_uci)

        # ── Passe 1 : toute la partie à REVIEW_DEPTH (12) ───────────────────
        for idx, uci in enumerate(moves_uci):
            if should_continue is not None and not should_continue():
                break
            try:
                move = chess.Move.from_uci(uci)
                fen_avant = board.fen()
                mover_is_white = board.turn == chess.WHITE
                # Issue #352 : même profondeur que les flèches (REVIEW_DEPTH)
                # — c'est cette analyse qui alimente les marques ?!/?/?? de
                # l'écran d'analyse après partie, affichées en même temps
                # que les flèches/la barre d'évaluation (review_multipv.py).
                qualite, delta, best, played_cp, played_mate, lines, mate_lost = self._evaluate_move_full(
                    board, move, depth=REVIEW_DEPTH,
                )
                eval_cp = played_cp if (played_cp is None or mover_is_white) else -played_cp
                eval_mate = played_mate if (played_mate is None or mover_is_white) else -played_mate
                # Calculer la séquence punitive pour les coups non-bons
                punishment_line = []
                if qualite != "bon" and best:
                    punishment_line = self.get_punishment_line(
                        board, move, depth=12, max_moves=seq_moves
                    )
                res = {
                    "qualite":          qualite,
                    "delta_cp":         delta,
                    "mate_lost":        mate_lost,
                    "best_move":        best,
                    "punishment_line":  punishment_line,
                    "fen_avant_coup":   fen_avant,
                    "eval_cp":          eval_cp,
                    "eval_mate":        eval_mate,
                    "pass":             1,
                    "lines":            lines,
                }
                board.push(move)
            except Exception as e:
                logger.warning(f"analyser_partie: coup #{idx} ({uci}) non évaluable, classé 'bon' par défaut : {e}")
                res = {
                    "qualite":         "bon",
                    "delta_cp":        0,
                    "mate_lost":       False,
                    "best_move":       None,
                    "punishment_line": [],
                    "fen_avant_coup":  board.fen(),
                    "eval_cp":         None,
                    "eval_mate":       None,
                    "pass":            1,
                    "lines":           [],
                }

            resultats.append(res)
            if callback:
                callback(idx, total, res)

        # ── Passe 2 : approfondissement des coups qui perdent au moins
        # REVIEW_PASS2_SEUIL_CP (#423) — seulement si la passe 1 est allée
        # jusqu'au bout (jamais sur une partie partiellement analysée) et
        # si l'appelant la demande (faire_passe2, issue #533 : plus
        # automatique — voir approfondir_partie() ci-dessous).
        if faire_passe2 and len(resultats) == total:
            self._approfondir_resultats(
                moves_uci, resultats, seq_moves=seq_moves,
                should_continue=should_continue, callback=callback,
            )

        return resultats

    def approfondir_partie(self, moves_uci: list[str],
                           resultats: list[dict],
                           callback=None,
                           seq_moves: int = 3,
                           should_continue=None) -> list[dict]:
        """
        Passe 2 seule (issue #533) : approfondissement (profondeur
        REVIEW_DEPTH_PASS2) des coups qui perdent au moins
        REVIEW_PASS2_SEUIL_CP à l'issue d'une passe 1 déjà faite — lancée
        uniquement sur demande explicite (bouton "🔍 Approfondir
        l'analyse" de l'écran d'analyse, server.py::on_approfondir_analyse_pgn),
        jamais plus automatiquement après analyser_partie(moves_uci, ...,
        faire_passe2=False).

        Paramètres : `moves_uci`/`resultats` = les mêmes listes que celles
        obtenues d'un appel précédent à `analyser_partie()` (résultats de
        la passe 1, dans le même ordre, mêmes longueurs) ; `callback`/
        `seq_moves`/`should_continue` : voir analyser_partie().

        Modifie `resultats` EN PLACE (chaque coup approfondi y est
        remplacé intégralement, règle #352) et le retourne aussi par
        commodité.
        """
        self._approfondir_resultats(
            moves_uci, resultats, seq_moves=seq_moves,
            should_continue=should_continue, callback=callback,
        )
        return resultats

    def _approfondir_resultats(self, moves_uci: list[str],
                               resultats: list[dict],
                               seq_moves: int,
                               should_continue,
                               callback) -> None:
        """Corps de la passe 2 (#423), partagé par analyser_partie()
        (faire_passe2=True, compatibilité) et approfondir_partie() (#533,
        appel séparé sur demande) — modifie `resultats` EN PLACE."""
        total = len(moves_uci)
        a_approfondir = [
            idx for idx, res in enumerate(resultats)
            if res["delta_cp"] >= REVIEW_PASS2_SEUIL_CP
        ]
        refine_total = len(a_approfondir)
        for refine_index, idx in enumerate(a_approfondir):
            if should_continue is not None and not should_continue():
                break
            try:
                fen_avant = resultats[idx]["fen_avant_coup"]
                board_avant = chess.Board(fen_avant)
                move = chess.Move.from_uci(moves_uci[idx])
                mover_is_white = board_avant.turn == chess.WHITE
                qualite, delta, best, played_cp, played_mate, lines, mate_lost = self._evaluate_move_full(
                    board_avant, move, depth=REVIEW_DEPTH_PASS2, n_lines=REVIEW_N_LINES,
                )
                eval_cp = played_cp if (played_cp is None or mover_is_white) else -played_cp
                eval_mate = played_mate if (played_mate is None or mover_is_white) else -played_mate
                punishment_line = []
                if qualite != "bon" and best:
                    punishment_line = self.get_punishment_line(
                        board_avant, move, depth=REVIEW_DEPTH_PASS2, max_moves=seq_moves,
                    )
                res2 = {
                    "qualite":          qualite,
                    "delta_cp":         delta,
                    "mate_lost":        mate_lost,
                    "best_move":        best,
                    "punishment_line":  punishment_line,
                    "fen_avant_coup":   fen_avant,
                    "eval_cp":          eval_cp,
                    "eval_mate":        eval_mate,
                    "pass":             2,
                    "refine_index":     refine_index,
                    "refine_total":     refine_total,
                    # Lignes brutes de CETTE même recherche (non
                    # formatées) — permet à l'appelant (server.py) de
                    # les injecter dans ReviewMultiPVService.seed() pour
                    # que les flèches de ce coup, si l'utilisateur y
                    # navigue ensuite, viennent de la MÊME recherche que
                    # la marque (règle #352), jamais de REVIEW_DEPTH.
                    "lines":            lines,
                }
            except Exception as e:
                logger.warning(
                    f"approfondissement du coup #{idx} échoué, "
                    f"résultats de la passe 1 conservés : {e}"
                )
                continue
            # Remplacement intégral (jamais un mélange de profondeurs
            # sur un même coup, règle #352) : marque, éval, perte,
            # flèches et ligne punitive viennent tous de cette même
            # recherche plus profonde.
            resultats[idx] = res2
            if callback:
                callback(idx, total, res2)

    def wdl_to_bar(self, wdl: tuple[int, int, int] | None) -> dict:
        """
        Convertit un tuple WDL en pourcentages pour la barre d'affichage.

        Retourne :
          {"win": float, "draw": float, "loss": float}
          ou None si WDL non disponible.
        """
        if not wdl:
            return None
        w, d, l = wdl
        total = w + d + l
        if total == 0:
            return None
        return {
            "win":  round(w / total * 100, 1),
            "draw": round(d / total * 100, 1),
            "loss": round(l / total * 100, 1),
        }

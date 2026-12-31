"""
nicsoft/core/game_manager_modes/mes_puzzles_jouer.py — AlChess (issue #552)

Séance de jeu « Mes puzzles » : joue, sur l'écran uniquement (aucun
échiquier physique, aucun réseau, aucun moteur), les puzzles retenus par
filtre (adversaire/type/couleur) — ordre : jamais joués, puis dernier essai
raté, puis les autres, mélangés à l'intérieur de chaque groupe (voir
_grouper_et_melanger). Les réponses de l'autre camp sont jouées
automatiquement depuis `solution_uci` ; un coup qui mate immédiatement est
accepté même hors solution officielle (même règle que les problèmes
Lichess, VirtualPuzzleGame._evaluate_user_move).

Entièrement SYNCHRONE (même principe que mes_puzzles_edit.py) : aucun
thread, aucune boucle d'attente — contrairement aux problèmes Lichess
(PuzzleGame.run()), rien ici n'attend un échiquier physique ni un serveur
distant, chaque action du navigateur est donc traitée immédiatement par le
handler qui la reçoit (nicsoft.web.alchess, menu_queue).

Deux notions bien distinctes (même principe que VirtualPuzzleGame.outcome/
_practice_active, issue #546 des problèmes Lichess) :
  - `outcome` (None/"solved"/"failed") : résultat compté pour les
    statistiques — figé à la toute première fois qu'il cesse d'être None
    (un coup faux OU la solution entièrement trouvée), jamais reconsidéré
    ensuite. Pilote UNIQUEMENT `ajouter_essai()`.
  - `termine` (bool) : pilote l'AFFICHAGE (révélation de l'explication/du
    lien/de la solution navigable, bascule du bouton en « Puzzle suivant »)
    — devient vrai quand la solution est entièrement connue avec certitude
    (trouvée du premier coup, trouvée en continuant à chercher après un
    coup faux, ou « Voir la solution » cliqué). Un premier coup faux seul
    NE rend PAS `termine` vrai : il fige `outcome="failed"` (essai compté)
    mais Alain peut continuer à chercher sans qu'aucune solution ne soit
    montrée (« le coup est repris », position inchangée) — exactement
    l'équivalent de _practice_active côté Lichess, en plus simple (pas de
    fair-play à respecter ici, mais la pédagogie veut qu'on ne spoile pas
    tant qu'Alain cherche encore).

« Recommencer » rejoue le MÊME puzzle depuis le début (position,
solved_index, outcome, termine tous remis à zéro) sans jamais reconsidérer
l'essai déjà enregistré (`essai_enregistre` n'est jamais remis à False par
un recommencer).

État de séance en MÉMOIRE PROCESS (`_mpj`, même principe que `_mp` de
mes_puzzles_edit.py) — jamais persisté, jamais partagé entre connexions.
"""

import logging
import random
import threading

import chess

from nicsoft.core.ihm_port import send_event, set_app_state
from nicsoft.engine.board_utils import san_ep
from nicsoft.modes.puzzles_perso import mes_puzzles_data

logger = logging.getLogger("MesPuzzlesJouer")


def _etat_session_initial() -> dict:
    return {
        "actif": False,
        "queue": [],            # copies des puzzles (snapshot au lancement, jamais remodifiées)
        "index": 0,
        "fen_depart": None,     # FEN de départ du puzzle COURANT
        "fen": None,            # FEN courante (évolue coup après coup)
        "last_move_uci": None,  # dernier coup APPLIQUÉ à "fen" (issue #554) — le
                                 # coup d'Alain s'il termine le puzzle, sinon la
                                 # réponse jouée automatiquement ; None tant
                                 # qu'aucun coup n'a encore été joué.
        "solved_index": 0,      # position dans solution_uci du puzzle courant
        "outcome": None,        # None / "solved" / "failed" — voir docstring de module
        "termine": False,       # voir docstring de module
        "essai_enregistre": False,
        "indice_affiche": False,
        "fail_san": None,       # coup fautif (SAN) du tout premier coup faux — None si réussi du 1er coup ou "voir la solution" sans avoir joué de coup faux
        "resultats_session": [],
    }


# État de PROCESS (voir docstring de module) — écran jamais actif pour plus
# d'une connexion à la fois (serveur mono-utilisateur).
_mpj: dict = _etat_session_initial()
_mpj_lock = threading.Lock()


def _grouper_et_melanger(puzzles: list[dict]) -> list[dict]:
    """Ordre de la séance (issue #552) : jamais joués d'abord, puis ceux
    dont le DERNIER essai est raté, puis les autres — mélangés (random.shuffle)
    à l'intérieur de chaque groupe, jamais entre les groupes."""
    jamais, rates, autres = [], [], []
    for p in puzzles:
        essais = p.get("essais") or []
        if not essais:
            jamais.append(p)
        elif not essais[-1].get("reussi"):
            rates.append(p)
        else:
            autres.append(p)
    for groupe in (jamais, rates, autres):
        random.shuffle(groupe)
    return jamais + rates + autres


def _init_puzzle_etat_locked(puzzle: dict, *, reset_essai: bool) -> None:
    """Remet l'état de résolution du puzzle COURANT à son départ — appelant
    déjà sous _mpj_lock. `reset_essai=False` pour « Recommencer » (l'essai
    déjà enregistré, le cas échéant, ne doit jamais être reconsidéré) ;
    `reset_essai=True` pour un nouveau puzzle (lancement/« Puzzle suivant »)."""
    _mpj["fen_depart"] = puzzle["fen"]
    _mpj["fen"] = puzzle["fen"]
    _mpj["last_move_uci"] = None
    _mpj["solved_index"] = 0
    _mpj["outcome"] = None
    _mpj["termine"] = False
    _mpj["indice_affiche"] = False
    _mpj["fail_san"] = None
    if reset_essai:
        _mpj["essai_enregistre"] = False


def _numero_coup_alain(puzzle: dict) -> tuple[int, int]:
    """(numéro du coup d'Alain où il s'est arrêté, total de coups d'Alain
    demandés par ce puzzle) — issue #556. La solution commence TOUJOURS par
    un coup d'Alain et alterne ensuite avec la réponse jouée automatiquement
    (voir mes_puzzles_jouer_coup) : ses propres coups sont donc aux index
    pairs de solution_uci, ce qui donne une longueur totale TOUJOURS impaire
    (le dernier coup de la solution est toujours celui d'Alain, voir
    puzzles_import.py). `_mpj["solved_index"]` compte les DEMI-coups déjà
    appliqués (Alain + réponse) au moment de l'appel — jamais remis à jour
    pour l'essai déjà raté par la suite (appelant déjà sous _mpj_lock)."""
    total = (len(puzzle.get("solution_sans") or []) + 1) // 2
    numero = min(total, _mpj["solved_index"] // 2 + 1)
    return numero, total


def _enregistrer_essai_locked(puzzle: dict, reussi: bool, coup_san: str | None) -> None:
    """Un seul essai par puzzle et par passage dans la séance (appelant déjà
    sous _mpj_lock) — persisté tout de suite (mes_puzzles_data.ajouter_essai,
    sans sauvegarde datée) et mémorisé pour le bilan/« Copier le bilan »
    (détail complet, même principe que le bilan des puzzles Lichess, #520).
    Issue #556 : numéro du coup d'Alain où l'erreur a eu lieu (ou, pour
    "Voir la solution" sans coup faux, celui où il s'est arrêté), sur
    combien — jamais recalculé pour une réussite (sans objet)."""
    if _mpj["essai_enregistre"]:
        return
    _mpj["essai_enregistre"] = True
    mes_puzzles_data.ajouter_essai(puzzle["id"], reussi, coup_san)
    numero_coup, total_coups = (None, None) if reussi else _numero_coup_alain(puzzle)
    _mpj["resultats_session"].append({
        "reussi": reussi,
        "nom": puzzle["nom"],
        "adversaire": puzzle["adversaire"],
        "type": puzzle["type"],
        "contexte": puzzle.get("contexte") or "",
        "fen": _mpj["fen_depart"],
        "coup": coup_san,
        "numero_coup": numero_coup,
        "total_coups": total_coups,
        "solution_sans": list(puzzle.get("solution_sans") or []),
        "explication": puzzle.get("explication") or "",
        "lien": puzzle.get("lien") or "",
    })


def etat_ecran() -> dict:
    """État du puzzle courant — AVANT la fin (`termine` encore faux) : nom/
    adversaire/type/contexte/position/indice (si demandé) seulement, jamais
    la solution ni l'explication (y compris pendant qu'Alain continue à
    chercher après un premier coup faux déjà compté — voir docstring de
    module). À la fin (`termine` vrai) : explication/lien/solution complète
    ajoutés."""
    with _mpj_lock:
        if not _mpj["actif"]:
            return {}
        puzzle = _mpj["queue"][_mpj["index"]]
        termine = _mpj["termine"]
        payload = {
            "puzzle_index": _mpj["index"] + 1,
            "puzzle_total": len(_mpj["queue"]),
            "nom": puzzle["nom"],
            "adversaire": puzzle["adversaire"],
            "type": puzzle["type"],
            "contexte": puzzle.get("contexte") or "",
            "camp_alain": puzzle["camp_alain"],
            "fen": _mpj["fen"],
            "last_move_uci": _mpj["last_move_uci"],
            # Issue #556 : coup qui a mené à la position de DÉPART du puzzle
            # (case d'arrivée seulement, surlignée tant qu'aucun coup n'a
            # encore été joué cette fois-ci — "last_move_uci" ci-dessus, une
            # fois non vide, reprend le surlignage habituel des deux cases).
            "dernier_coup_avant_uci": puzzle.get("dernier_coup_uci"),
            "has_indice": bool(puzzle.get("indice")),
            "indice": puzzle.get("indice") if _mpj["indice_affiche"] else None,
            "termine": termine,
            "resultats_session": [{"reussi": r["reussi"]} for r in _mpj["resultats_session"]],
        }
        if termine:
            payload.update({
                "reussi": _mpj["outcome"] == "solved",
                "explication": puzzle.get("explication") or "",
                "lien": puzzle.get("lien") or "",
                "solution_sans": list(puzzle.get("solution_sans") or []),
                "solution_uci": list(puzzle.get("solution_uci") or []),
                "fen_depart": _mpj["fen_depart"],
                "fail_coup": _mpj["fail_san"],
            })
        # Issue #552 : dernier puzzle de la séance — le navigateur affiche
        # alors « Voir le bilan » plutôt que « Puzzle suivant » sur le même
        # bouton (même principe que session_final côté problèmes Lichess).
        payload["dernier"] = _mpj["index"] >= len(_mpj["queue"]) - 1
        return payload


def _bilan_payload_locked() -> dict:
    resultats = _mpj["resultats_session"]
    solved = sum(1 for r in resultats if r["reussi"])
    return {
        "solved": solved,
        "failed": len(resultats) - solved,
        "resultats_session": [{"reussi": r["reussi"]} for r in resultats],
        "rates": [r for r in resultats if not r["reussi"]],
    }


def bilan_ecran() -> dict:
    """Même payload que celui envoyé à la fin de la séance — utilisé par le
    rafraîchissement de page (server.py), pour redonner le même bilan sans
    rien recalculer ni relancer."""
    with _mpj_lock:
        return _bilan_payload_locked()


def _afficher_bilan() -> None:
    with _mpj_lock:
        payload = _bilan_payload_locked()
        # Écran de jeu quitté (fin normale ou retour anticipé, voir
        # mes_puzzles_jouer_retour) : plus aucun coup/indice/« Voir la
        # solution » ne doit y avoir d'effet — _mpj["queue"]/resultats_session
        # restent en mémoire (bilan_ecran() les relit telle quelle au
        # rafraîchissement de page) jusqu'au prochain lancement ou au clic
        # sur « Retour à la liste » (mes_puzzles_jouer_bilan_retour).
        _mpj["actif"] = False
    set_app_state("mes_puzzles_jouer_bilan", payload)


def _reset_session() -> None:
    with _mpj_lock:
        _mpj.clear()
        _mpj.update(_etat_session_initial())


def mes_puzzles_jouer_lancer(action: dict) -> None:
    """« Jouer » (liste) : lance une séance avec les puzzles retenus par les
    filtres — adversaire (déjà sur l'écran liste), type, couleur (camp_alain).
    Reste sur l'écran liste (erreur) si aucun puzzle ne correspond."""
    adversaire = (action.get("adversaire") or "").strip()
    type_ = action.get("puzzle_type") or ""
    couleur = action.get("couleur") or ""

    puzzles = mes_puzzles_data.lister()
    if adversaire:
        puzzles = [p for p in puzzles if p.get("adversaire") == adversaire]
    if type_ in mes_puzzles_data.TYPES:
        puzzles = [p for p in puzzles if p.get("type") == type_]
    if couleur in ("blancs", "noirs"):
        puzzles = [p for p in puzzles if p.get("camp_alain") == couleur]

    if not puzzles:
        send_event("mes_puzzles_erreur", {"message_key": "mes_puzzles.jouer.erreur.aucun_puzzle"})
        return

    ordre = _grouper_et_melanger(puzzles)
    with _mpj_lock:
        _mpj.clear()
        _mpj.update(_etat_session_initial())
        _mpj["actif"] = True
        _mpj["queue"] = ordre
        _mpj["index"] = 0
        _init_puzzle_etat_locked(ordre[0], reset_essai=True)
    logger.info("[MES-PUZZLES-JOUER] Séance lancée : %d puzzle(s).", len(ordre))
    set_app_state("mes_puzzles_jouer", etat_ecran())


def mes_puzzles_jouer_lancer_un(action: dict) -> None:
    """« Jouer » d'UN SEUL puzzle depuis la liste (issue #556) — même
    déroulement, comptage et retour que mes_puzzles_jouer_lancer ci-dessus
    (une file à un seul élément y suffit, aucune autre règle à dupliquer) ;
    les filtres de la liste, purement côté client, ne sont jamais touchés
    ici, donc toujours conservés au retour."""
    puzzle_id = (action or {}).get("id") or ""
    puzzle = mes_puzzles_data.get_by_id(puzzle_id)
    if puzzle is None:
        send_event("mes_puzzles_erreur", {"message_key": "mes_puzzles.jouer.erreur.aucun_puzzle"})
        return
    with _mpj_lock:
        _mpj.clear()
        _mpj.update(_etat_session_initial())
        _mpj["actif"] = True
        _mpj["queue"] = [puzzle]
        _mpj["index"] = 0
        _init_puzzle_etat_locked(puzzle, reset_essai=True)
    logger.info("[MES-PUZZLES-JOUER] Séance lancée (puzzle unique) : id=%s.", puzzle_id)
    set_app_state("mes_puzzles_jouer", etat_ecran())


def mes_puzzles_jouer_coup(action: dict) -> None:
    """Coup joué par Alain sur l'échiquier virtuel — revalidé ici depuis la
    FEN courante (jamais de confiance dans le client, même convention que
    mes_puzzles_edit_solution_valider). Un coup qui mate immédiatement est
    accepté même hors solution (is_checkmate, même règle que les problèmes
    Lichess). Un coup faux ne modifie jamais la position (« le coup est
    repris ») — un évènement dédié (mes_puzzles_jouer_coup_rate) signale ce
    refus pour un bref retour visuel, jamais une révélation de la solution."""
    uci = (action.get("uci") or "").strip().lower()
    with _mpj_lock:
        if not _mpj["actif"] or _mpj["termine"]:
            return
        puzzle = _mpj["queue"][_mpj["index"]]
        fen = _mpj["fen"]

    try:
        board = chess.Board(fen)
        move = chess.Move.from_uci(uci)
    except Exception:
        return
    if move not in board.legal_moves:
        send_event("mes_puzzles_erreur", {"message_key": "mes_puzzles.jouer.erreur.coup_invalide"})
        return

    san = san_ep(board, move)
    board_after = board.copy(stack=False)
    board_after.push(move)
    is_mate = board_after.is_checkmate()
    solution_uci = puzzle.get("solution_uci") or []

    with _mpj_lock:
        solved_index = _mpj["solved_index"]
        expected = solution_uci[solved_index] if solved_index < len(solution_uci) else None
        correct = is_mate or (expected is not None and move.uci() == expected)

        if correct:
            _mpj["fen"] = board_after.fen()
            _mpj["last_move_uci"] = move.uci()
            _mpj["solved_index"] = solved_index + 1
            if is_mate or _mpj["solved_index"] >= len(solution_uci):
                # Solution entièrement trouvée — du premier coup, ou en
                # continuant à chercher après un coup faux déjà compté.
                if _mpj["outcome"] is None:
                    _mpj["outcome"] = "solved"
                    _enregistrer_essai_locked(puzzle, True, None)
                _mpj["termine"] = True
            else:
                opponent_uci = solution_uci[_mpj["solved_index"]]
                try:
                    opponent_move = board_after.parse_uci(opponent_uci)
                    board_after.push(opponent_move)
                    _mpj["fen"] = board_after.fen()
                    # Issue #554 : la réponse jouée automatiquement n'était
                    # marquée nulle part sur l'échiquier — surlignée comme le
                    # dernier coup (même convention que les puzzles Lichess),
                    # donc le dernier coup APPLIQUÉ devient celui-ci, pas le
                    # coup d'Alain qui le précède.
                    _mpj["last_move_uci"] = opponent_uci
                    _mpj["solved_index"] += 1
                except Exception as exc:
                    logger.warning("Mes puzzles : coup de solution illisible (%s) : %s", opponent_uci, exc)
        else:
            if _mpj["outcome"] is None:
                _mpj["outcome"] = "failed"
                _mpj["fail_san"] = san
                _enregistrer_essai_locked(puzzle, False, san)
            # "termine" reste faux : Alain peut continuer à chercher, sans
            # qu'aucune solution ne soit montrée (voir docstring de module).

    if not correct:
        send_event("mes_puzzles_jouer_coup_rate", {"coup": san})
    set_app_state("mes_puzzles_jouer", etat_ecran())


def mes_puzzles_jouer_indice(action: dict | None = None) -> None:
    """« Indice » — affiche le texte déjà présent sur le puzzle (s'il y en a
    un), sans jamais compter comme un raté."""
    with _mpj_lock:
        if not _mpj["actif"]:
            return
        _mpj["indice_affiche"] = True
    set_app_state("mes_puzzles_jouer", etat_ecran())


def mes_puzzles_jouer_voir_solution(action: dict | None = None) -> None:
    """« Voir la solution » — compte comme raté SEULEMENT si le résultat
    n'était pas déjà acquis (même règle que les problèmes Lichess) ; rend
    `termine` vrai dans tous les cas (solution désormais connue avec
    certitude)."""
    with _mpj_lock:
        if not _mpj["actif"]:
            return
        if _mpj["outcome"] is None:
            puzzle = _mpj["queue"][_mpj["index"]]
            _mpj["outcome"] = "failed"
            _mpj["fail_san"] = None
            _enregistrer_essai_locked(puzzle, False, None)
        _mpj["termine"] = True
    set_app_state("mes_puzzles_jouer", etat_ecran())


def mes_puzzles_jouer_recommencer(action: dict | None = None) -> None:
    """« Recommencer » — rejoue le MÊME puzzle depuis le début, sans changer
    le résultat déjà compté (voir docstring de module)."""
    with _mpj_lock:
        if not _mpj["actif"]:
            return
        puzzle = _mpj["queue"][_mpj["index"]]
        _init_puzzle_etat_locked(puzzle, reset_essai=False)
    set_app_state("mes_puzzles_jouer", etat_ecran())


def mes_puzzles_jouer_suivant(action: dict | None = None) -> None:
    """« Puzzle suivant » — dernier puzzle de la séance : bilan."""
    with _mpj_lock:
        if not _mpj["actif"]:
            return
        _mpj["index"] += 1
        fin = _mpj["index"] >= len(_mpj["queue"])
        if not fin:
            _init_puzzle_etat_locked(_mpj["queue"][_mpj["index"]], reset_essai=True)
    if fin:
        _afficher_bilan()
    else:
        set_app_state("mes_puzzles_jouer", etat_ecran())


def mes_puzzles_jouer_retour(action: dict | None = None) -> None:
    """Retour depuis l'écran de jeu, à tout moment — bilan d'abord si au
    moins un essai a déjà été enregistré cette séance (même principe que le
    bilan des puzzles Lichess, quitter en cours de séance), sinon retour
    direct à la liste."""
    from nicsoft.core.game_manager_modes.mes_puzzles import launch_mes_puzzles
    with _mpj_lock:
        a_des_essais = len(_mpj["resultats_session"]) > 0
    if a_des_essais:
        _afficher_bilan()
    else:
        _reset_session()
        launch_mes_puzzles()


def mes_puzzles_jouer_bilan_retour(action: dict | None = None) -> None:
    """Seul bouton de l'écran de bilan — retour à la liste."""
    from nicsoft.core.game_manager_modes.mes_puzzles import launch_mes_puzzles
    _reset_session()
    launch_mes_puzzles()

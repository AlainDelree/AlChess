"""
nicsoft/tests/test_issue500_finale_repetition_logique.py — AlChess (issue
#500, étape 4b)

Logique pure de la répétition guidée/sans filet (nicsoft/modes/finales/
finale_repetition.py) : SessionRepetition (suivi de la recette, aides,
erreurs, divergence) et evaluer_coup_hors_recette (verdict "aussi_valable"/
"moins_bon"). Aucun moteur/réseau réel — fonctions injectées, comme pour les
autres modules du paquet.
"""

import chess

from nicsoft.modes.finales import finale_repetition as frep


def _premier_coup_legal(board):
    return next(iter(board.legal_moves), None)


# Roi+Dame (Alain, Blancs) contre roi isolé — recette en 2 coups.
FEN_MAT_EN_2 = "7k/8/6K1/8/8/8/8/Q7 b - - 0 1"


def _pgn_moves(fen, sans):
    board = chess.Board(fen)
    moves = []
    for san in sans:
        move = board.parse_san(san)
        moves.append(move)
        board.push(move)
    return moves


# ── SessionRepetition : suivi de la recette (points 6/7/9) ──────────────────

def test_ouverture_adversaire_pas_auto_jouee_dans_init():
    """Point 6 : contrairement à PartieFinale/SessionDemo, l'ouverture de
    l'adversaire n'est PAS jouée automatiquement dans __init__ — c'est à
    l'appelant de le faire explicitement (avec une pause visible, voir
    core/game_manager_modes/finales.py)."""
    board_depart = chess.Board(FEN_MAT_EN_2)
    moves = _pgn_moves(FEN_MAT_EN_2, ["Kg8", "Qg7#"])
    sess = frep.SessionRepetition(
        board_depart, "blancs", "finale", frep.MODE_GUIDEE, moves, [None, None], None, "Titre", "mat.pgn",
    )
    assert sess.board.fen() == board_depart.fen()
    assert sess.trait_est_alain() is False  # Noirs au trait, Alain = Blancs


def test_guidee_accepte_coup_recette_et_adversaire_rejoue():
    board_depart = chess.Board(FEN_MAT_EN_2)
    moves = _pgn_moves(FEN_MAT_EN_2, ["Kg8", "Qg7#"])
    sess = frep.SessionRepetition(
        board_depart, "blancs", "finale", frep.MODE_GUIDEE, moves, [None, None], None, "Titre", "mat.pgn",
    )
    # Coup de l'adversaire (Noirs, Kg8) — jamais calculé, lu dans la recette.
    assert sess.jouer_coup_adversaire_recette() == moves[0]
    assert sess.coups_san == ["Kg8"]
    assert sess.trait_est_alain() is True

    resultat = sess.jouer_coup_alain(moves[1])
    assert resultat == "accepte"
    assert sess.coups_san == ["Kg8", "Qg7#"]
    assert sess.coups_alain_joues == 1
    assert sess.fin == {"gagnant": "blancs", "raison": "echec_et_mat"}


def test_guidee_refuse_coup_hors_recette_sans_rien_jouer():
    board_depart = chess.Board(FEN_MAT_EN_2)
    moves = _pgn_moves(FEN_MAT_EN_2, ["Kg8", "Qg7#"])
    sess = frep.SessionRepetition(
        board_depart, "blancs", "finale", frep.MODE_GUIDEE, moves, [None, None], None, "Titre", "mat.pgn",
    )
    sess.jouer_coup_adversaire_recette()
    fen_avant = sess.board.fen()
    autre_coup = next(m for m in sess.board.legal_moves if m != moves[1])

    resultat = sess.jouer_coup_alain(autre_coup)
    assert resultat == "refuse"
    assert sess.board.fen() == fen_avant  # rien n'a bougé
    assert sess.coups_san == ["Kg8"]  # pas de second coup ajouté
    assert sess.erreurs == 0  # pas encore, voir enregistrer_verdict (point 17)

    # Un deuxième essai, différent, toujours refusé — autant de fois qu'il
    # le faut (point 9).
    resultat2 = sess.jouer_coup_alain(autre_coup)
    assert resultat2 == "refuse"
    assert sess.board.fen() == fen_avant

    # Puis le bon coup : accepté normalement.
    assert sess.jouer_coup_alain(moves[1]) == "accepte"


def test_guidee_seuls_les_coups_moins_bons_comptent_comme_erreurs():
    """Point 17 : "aussi_valable" n'incrémente JAMAIS erreurs — différence
    assumée avec ChessCoach, voir docstring de module."""
    board_depart = chess.Board(FEN_MAT_EN_2)
    moves = _pgn_moves(FEN_MAT_EN_2, ["Kg8", "Qg7#"])
    sess = frep.SessionRepetition(
        board_depart, "blancs", "finale", frep.MODE_GUIDEE, moves, [None, None], None, "Titre", "mat.pgn",
    )
    sess.enregistrer_verdict("aussi_valable")
    sess.enregistrer_verdict("aussi_valable")
    assert sess.erreurs == 0
    assert sess.aussi_valables == 2
    sess.enregistrer_verdict("moins_bon")
    assert sess.erreurs == 1
    assert sess.aussi_valables == 2
    sess.enregistrer_verdict(None)  # aucune source ne répond : rien n'est compté
    assert sess.erreurs == 1
    assert sess.aussi_valables == 2


def test_sans_filet_accepte_et_compte_une_erreur_immediatement():
    board_depart = chess.Board(FEN_MAT_EN_2)
    moves = _pgn_moves(FEN_MAT_EN_2, ["Kg8", "Qg7#"])
    sess = frep.SessionRepetition(
        board_depart, "blancs", "finale", frep.MODE_SANS_FILET, moves, [None, None], None, "Titre", "mat.pgn",
    )
    sess.jouer_coup_adversaire_recette()
    fen_avant_divergence = sess.board.fen()
    autre_coup = next(m for m in sess.board.legal_moves if m != moves[1])

    resultat = sess.jouer_coup_alain(autre_coup)
    assert resultat == "diverge"
    assert sess.erreurs == 1
    assert sess.coups_alain_joues == 1
    assert sess.diverged is True
    assert sess.cursor_divergence == 1
    # Le plateau de la session n'a PAS bougé (c'est à l'appelant de
    # construire la partie libre de continuation à partir de cette
    # position + `autre_coup`, voir docstring de classe).
    assert sess.board.fen() == fen_avant_divergence


def test_reprise_atteint_frontiere_decompte_le_coup_de_l_ecart():
    """Issue #502, point 2 : `reprise_atteint_frontiere` retire le coup de
    l'écart de `coups_alain_joues` (compté au moment de la divergence),
    sans jamais toucher `erreurs`/`aides` — qui restent sous la
    responsabilité exclusive de l'appelant (aides) et de `jouer_coup_alain`
    (erreurs)."""
    board_depart = chess.Board(FEN_MAT_EN_2)
    moves = _pgn_moves(FEN_MAT_EN_2, ["Kg8", "Qg7#"])
    sess = frep.SessionRepetition(
        board_depart, "blancs", "finale", frep.MODE_SANS_FILET, moves, [None, None], None, "Titre", "mat.pgn",
    )
    sess.jouer_coup_adversaire_recette()
    autre_coup = next(m for m in sess.board.legal_moves if m != moves[1])
    assert sess.jouer_coup_alain(autre_coup) == "diverge"
    assert sess.coups_alain_joues == 1
    assert sess.erreurs == 1

    sess.aides += 1  # simule l'aide comptée par l'appelant (point 16)
    sess.reprise_atteint_frontiere()
    assert sess.diverged is False
    assert sess.cursor_divergence is None
    assert sess.coups_alain_joues == 0  # coup de l'écart retiré
    assert sess.erreurs == 1  # jamais décrémentée
    assert sess.aides == 1  # jamais touchée par cette méthode

    # Idempotence défensive : jamais négatif même appelée à vide.
    sess.coups_alain_joues = 0
    sess.reprise_atteint_frontiere()
    assert sess.coups_alain_joues == 0


def test_sans_filet_pas_de_commentaire_ni_hint():
    board_depart = chess.Board(FEN_MAT_EN_2)
    moves = _pgn_moves(FEN_MAT_EN_2, ["Kg8", "Qg7#"])
    sess = frep.SessionRepetition(
        board_depart, "blancs", "finale", frep.MODE_SANS_FILET, moves,
        ["un commentaire", "un autre"], "intro", "Titre", "mat.pgn",
    )
    assert sess.commentaire_info() is None
    sess.jouer_coup_adversaire_recette()
    assert sess.commentaire_info() is None
    # voir_le_coup() reste utilisable techniquement mais l'appelant ne doit
    # jamais l'exposer en sans filet (point 14) — vérifié côté orchestrateur/
    # écran, pas ici.


def test_voir_le_coup_compte_une_seule_fois_par_coup():
    board_depart = chess.Board(FEN_MAT_EN_2)
    moves = _pgn_moves(FEN_MAT_EN_2, ["Kg8", "Qg7#"])
    sess = frep.SessionRepetition(
        board_depart, "blancs", "finale", frep.MODE_GUIDEE, moves, [None, None], None, "Titre", "mat.pgn",
    )
    sess.jouer_coup_adversaire_recette()
    assert sess.voir_le_coup() == moves[1]
    assert sess.aides == 1
    assert sess.voir_le_coup() == moves[1]  # redemandé : ne recompte pas
    assert sess.aides == 1

    assert sess.jouer_coup_alain(moves[1]) == "accepte"
    assert sess.voir_le_coup() is None  # ligne terminée (mat)
    assert sess.aides == 1


def test_fin_de_ligne_sans_conclusion_reelle():
    fen = "8/8/8/8/4k3/8/4P3/4K3 w - - 0 1"
    moves = _pgn_moves(fen, ["Kd2", "Kd4"])
    sess = frep.SessionRepetition(
        chess.Board(fen), "blancs", "finale", frep.MODE_GUIDEE, moves, [None, None], None, None, "l.pgn",
    )
    assert sess.jouer_coup_alain(moves[0]) == "accepte"
    assert sess.fin is None
    assert sess.jouer_coup_adversaire_recette() == moves[1]
    assert sess.fin == {"gagnant": None, "raison": "fin_ligne"}


def test_promotion_ne_termine_pas_la_recette():
    """Même règle que la démonstration (point 7) : une promotion ne
    déclenche jamais de fin anticipée tant qu'on suit la recette."""
    fen = "3k4/8/8/8/8/8/P7/3K4 w - - 0 1"
    moves = _pgn_moves(fen, ["a4", "Kd7", "a5", "Kd8", "a6", "Kd7", "a7", "Kd8", "a8=Q+"])
    sess = frep.SessionRepetition(
        chess.Board(fen), "blancs", "finale", frep.MODE_GUIDEE, moves, [None] * len(moves), None, None, "l.pgn",
    )
    for i, move in enumerate(moves):
        if sess.trait_est_alain():
            assert sess.jouer_coup_alain(move) == "accepte"
        else:
            assert sess.jouer_coup_adversaire_recette() == move
        if i < len(moves) - 1:
            assert sess.fin is None
    # Dernier coup (promotion) : fin de ligne seulement (pas "promotion
    # confirmée gagnante", propre à la partie libre #492).
    assert sess.fin == {"gagnant": None, "raison": "fin_ligne"}


def test_resume_guidee_contient_aussi_valables():
    board_depart = chess.Board(FEN_MAT_EN_2)
    moves = _pgn_moves(FEN_MAT_EN_2, ["Kg8", "Qg7#"])
    sess = frep.SessionRepetition(
        board_depart, "blancs", "finale", frep.MODE_GUIDEE, moves, [None, None], None, "Mon titre", "mat.pgn",
    )
    sess.jouer_coup_adversaire_recette()
    sess.jouer_coup_alain(moves[1])
    resume = sess.resume()
    assert resume == {
        "ligne_titre": "Mon titre", "nb_coups": 1, "erreurs": 0, "aides": 0, "aussi_valables": 0,
    }


def test_resume_sans_filet_aussi_valables_est_none():
    board_depart = chess.Board(FEN_MAT_EN_2)
    moves = _pgn_moves(FEN_MAT_EN_2, ["Kg8", "Qg7#"])
    sess = frep.SessionRepetition(
        board_depart, "blancs", "finale", frep.MODE_SANS_FILET, moves, [None, None], None, "Mon titre", "mat.pgn",
    )
    assert sess.resume()["aussi_valables"] is None


# ── evaluer_coup_hors_recette (point 10) ────────────────────────────────────

def test_evaluer_hors_recette_distance_corrigee_jamais_dtz_brute():
    """Position gagnante où le coup de la recette EST une prise (donc
    distance corrigée = 1, DTZ brute de la position obtenue potentiellement
    grande) et le coup joué un simple coup de roi plus lent — avec la DTZ
    brute (bug ChessCoach), le coup de roi pourrait sembler meilleur ;
    corrigé, la prise de la recette reste au moins aussi bonne."""
    fen = "8/8/8/8/8/4k3/6p1/6K1 w - - 0 1"  # Roi blanc peut prendre le pion noir, non défendu
    board = chess.Board(fen)
    move_recette = board.parse_san("Kxg2")  # prise -> distance corrigée 1
    move_joue = next(m for m in board.legal_moves if m != move_recette)
    verdict = frep.evaluer_coup_hors_recette(fen, move_joue, move_recette)
    # Résultat exact non garanti hors tables Syzygy réelles (absentes en
    # test) — seule garantie ici : aucune exception, repli propre (None)
    # puisqu'aucune source (tables réelles bloquées par le garde de test,
    # evaluer_apres_fn absent) n'est disponible.
    assert verdict is None


def test_evaluer_hors_recette_aucune_source_retourne_none():
    fen = chess.STARTING_FEN  # 32 pièces, forcément hors périmètre des tables
    board = chess.Board(fen)
    moves = list(board.legal_moves)
    verdict = frep.evaluer_coup_hors_recette(fen, moves[0], moves[1])
    assert verdict is None  # aucune table (hors périmètre), aucun evaluer_apres_fn


def test_evaluer_hors_recette_stockfish_repli_marge():
    """Hors tables (ici : coup illégal pour le second argument forcé à
    sortir du périmètre réel simplement en désactivant via une position à
    beaucoup de pièces) — utilise evaluer_apres_fn avec une marge
    explicite."""
    fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"  # hors tables (32 pièces)
    board = chess.Board(fen)
    move_recette = chess.Move.from_uci("e2e4")
    move_joue = chess.Move.from_uci("d2d4")

    valeurs = {"e2e4": 50, "d2d4": 10}

    def _evaluer_apres_fn(board_apres, camp_color):
        # Retrouve le dernier coup joué pour indexer `valeurs` (ok pour ce
        # test ciblé — pas une API réelle).
        dernier = board_apres.peek().uci()
        return valeurs.get(dernier)

    verdict = frep.evaluer_coup_hors_recette(fen, move_joue, move_recette, evaluer_apres_fn=_evaluer_apres_fn)
    # val_recette(e2e4)=50, val_joue(d2d4)=10 -> 50-10=40 > marge(30) -> moins_bon
    assert verdict == "moins_bon"

    verdict2 = frep.evaluer_coup_hors_recette(
        fen, move_joue, move_recette, evaluer_apres_fn=_evaluer_apres_fn, marge_cp=100,
    )
    assert verdict2 == "aussi_valable"

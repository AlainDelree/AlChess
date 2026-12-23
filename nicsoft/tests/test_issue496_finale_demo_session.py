"""
nicsoft/tests/test_issue496_finale_demo_session.py — AlChess (issue #496,
étape 4a)

Logique pure de la démonstration (nicsoft/modes/finales/finale_demo_session.py) :
recette PGN rejouée demi-coup par demi-coup, repli Stockfish (faux moteur
ici) quand aucune recette n'existe, navigation avancer/reculer/début,
commentaires, fin de ligne/fin réelle (mat/nulle), « Jouer à partir d'ici ».

IMPORTANT : aucune ligne de coups réelle d'Alain — toutes les positions/
recettes ci-dessous sont des fixtures inventées pour ce fichier, écrites
dans un dossier temporaire (tmp_path), jamais le vrai config.FINALE_DEMOS_DIR
(déjà isolé pour toute la suite par conftest.py::_isolate_finale_demos_dir,
mais ce fichier redirige quand même explicitement, par clarté). Aucun vrai
moteur : `jouer_fn` est une fonction déterministe minimale fournie par les
tests, jamais Stockfish.
"""

from pathlib import Path

import chess
import pytest

from nicsoft.modes.finales import finale_demo_session, finale_demos


def _ecrire_pgn(dossier: Path, nom: str, fen: str, sans: list[str], event: str | None = None) -> Path:
    """Même fabrique que test_issue464_finale_demos.py::_ecrire_pgn —
    fichier PGN de test minimal (SetUp/FEN + ligne principale)."""
    board = chess.Board(fen)
    numero = board.fullmove_number
    texte_coups = []
    for san in sans:
        if board.turn == chess.WHITE:
            texte_coups.append(f"{numero}. {san}")
        else:
            texte_coups.append(san)
            numero += 1
        board.push_san(san)
    entetes = ['[SetUp "1"]\n', f'[FEN "{fen}"]\n', '[Result "*"]\n']
    if event is not None:
        entetes.insert(0, f'[Event "{event}"]\n')
    pgn = "".join(entetes) + "\n" + " ".join(texte_coups) + " *\n"
    path = dossier / nom
    path.write_text(pgn, encoding="utf-8")
    return path


@pytest.fixture
def dossier_demos(tmp_path, monkeypatch):
    monkeypatch.setattr(finale_demos.config, "FINALE_DEMOS_DIR", tmp_path)
    monkeypatch.setattr(finale_demo_session.config, "FINALE_DEMOS_DIR", tmp_path)
    return tmp_path


# Roi+Dame contre roi isolé, 2 demi-coups (Noirs puis Blancs, mat final) —
# Alain joue les Blancs, mais la recette commence par un coup quelconque
# des Noirs (vérifié légal, peu importe qu'il soit "le meilleur" : une
# recette PGN n'a pas à être forcée, juste légale).
FEN_MAT_EN_2 = "7k/8/6K1/8/8/8/8/Q7 b - - 0 1"
SAN_MAT_EN_2 = ["Kg8", "Qg7#"]

# Roi+pion contre roi, ligne courte qui ne termine PAS la partie (sert à
# tester la "fin de ligne" PGN distincte d'un mat/nulle réel).
FEN_NON_TERMINALE = "8/8/8/8/4k3/8/4P3/4K3 w - - 0 1"
SAN_NON_TERMINALE = ["Kd2", "Kd4"]


def _premier_coup_legal(board: chess.Board):
    moves = list(board.legal_moves)
    return moves[0] if moves else None


# ── demarrer_demo / lignes_demo_disponibles ─────────────────────────────────

def test_demarrer_demo_recette_valide_source_pgn(dossier_demos):
    _ecrire_pgn(dossier_demos, "mat.pgn", FEN_MAT_EN_2, SAN_MAT_EN_2, event="Mat en 2")
    lignes = finale_demo_session.lignes_demo_disponibles(FEN_MAT_EN_2)
    assert len(lignes) == 1 and lignes[0]["valide"]

    demo = finale_demo_session.demarrer_demo(FEN_MAT_EN_2, "blancs", "finale", None)
    assert demo.source == "pgn"
    assert demo.ligne_titre == "Mat en 2"
    assert demo.ligne_fichier == "mat.pgn"
    assert demo.cursor == 0
    assert demo.fin is None
    # Toujours du côté normal d'Alain (camp_alain == blancs ici, indépendant
    # de tout réglage "camps inversés" — point 15).
    assert demo.camp_alain == chess.WHITE


def test_demarrer_demo_sans_recette_source_stockfish(dossier_demos):
    assert finale_demo_session.lignes_demo_disponibles(FEN_MAT_EN_2) == []
    demo = finale_demo_session.demarrer_demo(FEN_MAT_EN_2, "blancs", "finale", None)
    assert demo.source == "stockfish"
    assert demo.ligne_fichier is None
    assert demo.pgn_moves is None


def test_demarrer_demo_toujours_depuis_la_position_de_depart(dossier_demos):
    """Point 14 : même si on lui passe une position déjà avancée en FEN
    (API n'accepte même pas ce cas — demarrer_demo ne prend QUE fen_depart),
    la recherche de recette se fait depuis `fen_depart` toujours."""
    _ecrire_pgn(dossier_demos, "mat.pgn", FEN_MAT_EN_2, SAN_MAT_EN_2)
    demo = finale_demo_session.demarrer_demo(FEN_MAT_EN_2, "blancs", "finale", None)
    assert demo.board.fen() == chess.Board(FEN_MAT_EN_2).fen()


# ── avancer / reculer / debut ────────────────────────────────────────────────

def test_avancer_rejoue_la_recette_pgn_sans_moteur():
    demo = finale_demo_session.SessionDemo(
        chess.Board(FEN_MAT_EN_2), "blancs", "finale", "pgn",
        [chess.Move.from_uci("h8g8"), chess.Move.from_uci("a1g7")],
        "Introduction", [None, "mat !"], "Titre", "mat.pgn",
    )

    def _jamais_appele(board):
        raise AssertionError("jouer_fn ne doit jamais être appelé en mode pgn")

    assert demo.avancer(_jamais_appele) is True
    assert demo.coups_san == ["Kg8"]
    assert demo.fin is None
    assert demo.avancer(_jamais_appele) is True
    assert demo.coups_san == ["Kg8", "Qg7#"]
    assert demo.fin == {"gagnant": "blancs", "raison": "echec_et_mat"}
    # Terminé : un avancer de plus ne fait rien.
    assert demo.avancer(_jamais_appele) is False


def test_avancer_stockfish_appelle_jouer_fn_et_memorise():
    demo = finale_demo_session.SessionDemo(
        chess.Board(FEN_NON_TERMINALE), "blancs", "finale", "stockfish", None, None, [], None, None,
    )
    appels = []

    def _compte(board):
        appels.append(board.fen())
        return _premier_coup_legal(board)

    assert demo.avancer(_compte) is True
    assert len(appels) == 1
    assert demo.cursor == 1 and len(demo.moves) == 1


def test_reculer_puis_avancer_rejoue_sans_recalculer():
    """Point 9 : après un retour en arrière, "avancer" doit rejouer EXACTEMENT
    le même coup Stockfish, sans rappeler jouer_fn."""
    demo = finale_demo_session.SessionDemo(
        chess.Board(FEN_NON_TERMINALE), "blancs", "finale", "stockfish", None, None, [], None, None,
    )
    demo.avancer(_premier_coup_legal)
    coup_memorise = demo.moves[0]
    assert demo.reculer() is True
    assert demo.cursor == 0
    assert demo.fin is None

    def _coup_different(board):
        # Renvoie un AUTRE coup légal que celui déjà mémorisé, pour détecter
        # si avancer() rappelait (à tort) jouer_fn à la frontière rejouée.
        for m in board.legal_moves:
            if m != coup_memorise:
                return m
        return coup_memorise

    assert demo.avancer(_coup_different) is True
    assert demo.moves[0] == coup_memorise  # pas recalculé


def test_reculer_a_la_position_de_depart_refuse():
    demo = finale_demo_session.SessionDemo(
        chess.Board(FEN_NON_TERMINALE), "blancs", "finale", "stockfish", None, None, [], None, None,
    )
    assert demo.reculer() is False


def test_debut_revient_a_la_position_de_depart():
    demo = finale_demo_session.SessionDemo(
        chess.Board(FEN_NON_TERMINALE), "blancs", "finale", "stockfish", None, None, [], None, None,
    )
    demo.avancer(_premier_coup_legal)
    demo.avancer(_premier_coup_legal)
    demo.debut()
    assert demo.cursor == 0
    assert demo.board.fen() == chess.Board(FEN_NON_TERMINALE).fen()
    assert demo.fin is None
    # L'historique Stockfish déjà calculé reste mémorisé (pas effacé par
    # "début", seulement par un nouveau demarrer_demo()) — un "avancer"
    # ultérieur le rejoue toujours sans le recalculer.
    assert len(demo.moves) == 2


def test_fin_de_ligne_pgn_sans_mat_ni_nulle():
    demo = finale_demo_session.SessionDemo(
        chess.Board(FEN_NON_TERMINALE), "blancs", "finale", "pgn",
        [chess.Move.from_uci("e1d2"), chess.Move.from_uci("e4d4")],
        None, [None, None], None, "ligne.pgn",
    )
    demo.avancer(None)
    assert demo.fin is None
    demo.avancer(None)
    assert demo.fin == {"gagnant": None, "raison": "fin_ligne"}
    # Reculer reste possible après la fin (point 10).
    assert demo.reculer() is True
    assert demo.fin is None


def test_promotion_ne_termine_pas_la_demonstration():
    """Point 10 : contrairement à la partie libre (#492), une promotion
    pendant la démonstration ne déclenche jamais de fin anticipée — seule
    une VRAIE fin de partie (mat/pat/...) ou la fin de la recette arrête
    la démonstration."""
    # Pion blanc à une case de la promotion, rois éloignés : la promotion ne
    # mate/ne termine rien de "dur" (etat_fin_partie) à elle seule. jouer_fn
    # avance le pion a d'une case à chaque trait blanc (promotion sur la
    # dernière), et fait simplement patienter le roi noir (d8<->d7) sur
    # chaque trait noir — peu importe que ce ne soit pas "le meilleur coup",
    # seule la légalité compte pour ce test.
    fen = "3k4/8/8/8/8/8/P7/3K4 w - - 0 1"
    demo = finale_demo_session.SessionDemo(
        chess.Board(fen), "blancs", "finale", "stockfish", None, None, [], None, None,
    )

    def _jouer_fn(board):
        if board.turn == chess.WHITE:
            case_pion = next(
                sq for sq in chess.SQUARES
                if (p := board.piece_at(sq)) and p.piece_type == chess.PAWN and p.color == chess.WHITE
            )
            rangee = chess.square_rank(case_pion)
            colonne = chess.square_file(case_pion)
            if rangee == 6:
                return chess.Move(case_pion, chess.square(colonne, 7), promotion=chess.QUEEN)
            return chess.Move(case_pion, chess.square(colonne, rangee + 1))
        roi_noir = board.king(chess.BLACK)
        cible = chess.D7 if roi_noir == chess.D8 else chess.D8
        return chess.Move(roi_noir, cible)

    for _ in range(10):  # 5 avances de pion + 5 temporisations du roi noir
        assert demo.avancer(_jouer_fn) is True
        assert demo.fin is None
    # 11e demi-coup : promotion du pion en dame — la démonstration continue.
    assert demo.avancer(_jouer_fn) is True
    assert demo.fin is None  # promotion jouée, démonstration PAS arrêtée


# ── commentaires ─────────────────────────────────────────────────────────────

def test_commentaire_introduction_puis_par_coup():
    demo = finale_demo_session.SessionDemo(
        chess.Board(FEN_MAT_EN_2), "blancs", "finale", "pgn",
        [chess.Move.from_uci("h8g8"), chess.Move.from_uci("a1g7")],
        "Technique classique.", ["le roi se rapproche", "mat !"], "Titre", "mat.pgn",
    )
    info = demo.commentaire_info()
    assert info == {"commentaire": "Technique classique.", "coup": None}

    demo.avancer(None)
    info = demo.commentaire_info()
    assert info == {"commentaire": "le roi se rapproche", "coup": "Kg8"}

    demo.avancer(None)
    info = demo.commentaire_info()
    assert info == {"commentaire": "mat !", "coup": "Qg7#"}


def test_jamais_de_commentaire_en_mode_stockfish():
    demo = finale_demo_session.SessionDemo(
        chess.Board(FEN_NON_TERMINALE), "blancs", "finale", "stockfish", None, None, [], None, None,
    )
    assert demo.commentaire_info() is None
    demo.avancer(_premier_coup_legal)
    assert demo.commentaire_info() is None


# ── jouer_a_partir_d_ici ─────────────────────────────────────────────────────

def test_jouer_a_partir_d_ici_garde_seulement_les_coups_affiches():
    """Point 12 : après un retour en arrière, les coups qui suivaient AVANT
    ce retour ne sont PAS repris."""
    demo = finale_demo_session.SessionDemo(
        chess.Board(FEN_NON_TERMINALE), "blancs", "finale", "stockfish", None, None, [], None, None,
    )
    demo.avancer(_premier_coup_legal)
    demo.avancer(_premier_coup_legal)
    demo.reculer()
    board, coups = demo.jouer_a_partir_d_ici()
    assert len(coups) == 1
    assert board.fen() == demo.board.fen()
    assert len(board.move_stack) == 1


# ── etat() ────────────────────────────────────────────────────────────────

def test_etat_contient_les_champs_attendus(dossier_demos):
    _ecrire_pgn(dossier_demos, "mat.pgn", FEN_MAT_EN_2, SAN_MAT_EN_2, event="Mat en 2")
    demo = finale_demo_session.demarrer_demo(FEN_MAT_EN_2, "blancs", "finale", None)
    etat = demo.etat()
    assert etat["demo_source"] == "pgn"
    assert etat["demo_ligne_titre"] == "Mat en 2"
    assert etat["demo_cursor"] == 0
    assert etat["demo_peut_reculer"] is False
    assert etat["demo_peut_avancer"] is True
    assert etat["jouer_ici_dispo"] is True
    assert etat["coups"] == []
    assert etat["camp_alain"] == "blancs"

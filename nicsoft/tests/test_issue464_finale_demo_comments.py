"""
nicsoft/tests/test_issue464_finale_demo_comments.py — AlChess (issue #464, socle B bis)

Socle du mode Finales (portage ChessCoach, voir docs/contexte/finales.md) :
commentaires PGN entre accolades (le « pourquoi » d'un coup) — inspiré des
parties 1 à 3 (sans app.py/écran) de test_issue169_finale_demo_comments.py
de ChessCoach : nettoyage (finale_demos.nettoyer_commentaire), lecture
(finale_demos.charger_commentaires_demo) et conservation à l'import PGN
(finale_pgn_import.py).

IMPORTANT : aucune ligne de coups réelle d'Alain n'est utilisée ici — les
positions/lignes/commentaires ci-dessous sont des fixtures entièrement
inventées pour ce fichier.
"""

from pathlib import Path

import chess
import pytest

from nicsoft.modes.finales import finale_demos, finale_pgn_import


def _ecrire_pgn(dossier: Path, nom: str, fen: str, sans: list[str],
                 commentaire_intro: str | None = None,
                 commentaires: dict[int, str] | None = None,
                 resultat: str = "*") -> Path:
    """Écrit un fichier PGN de test (SetUp/FEN + ligne principale, avec
    commentaires éventuels) — jamais une ligne réelle d'Alain.
    `commentaires` : {index 0-based du coup dans `sans` : texte}."""
    commentaires = commentaires or {}
    board = chess.Board(fen)
    numero = board.fullmove_number
    texte_coups = []
    if commentaire_intro:
        texte_coups.append(f"{{{commentaire_intro}}}")
    for i, san in enumerate(sans):
        if board.turn == chess.WHITE:
            texte_coups.append(f"{numero}. {san}")
        else:
            texte_coups.append(san)
        if i in commentaires:
            texte_coups.append(f"{{{commentaires[i]}}}")
        if board.turn == chess.BLACK:
            numero += 1
        board.push_san(san)
    pgn = (
        '[Event "Test issue #464"]\n'
        f'[SetUp "1"]\n'
        f'[FEN "{fen}"]\n'
        f'[Result "{resultat}"]\n'
        "\n"
        f"{' '.join(texte_coups)} {resultat}\n"
    )
    path = dossier / nom
    path.write_text(pgn, encoding="utf-8")
    return path


# Position roi+pion contre roi isolé (jamais une nulle par matériel
# insuffisant, contrairement à roi+fou seul contre roi) — ligne courte
# inventée pour ce fichier.
FEN_DEMO = "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"
SAN_DEMO = ["Kd2", "Kd5", "Kd3"]


# =============================================================================
# nettoyer_commentaire
# =============================================================================

def test_texte_simple_inchange():
    assert finale_demos.nettoyer_commentaire("le roi noir est repoussé vers le coin") == (
        "le roi noir est repoussé vers le coin"
    )


def test_none_pour_texte_absent():
    assert finale_demos.nettoyer_commentaire(None) is None
    assert finale_demos.nettoyer_commentaire("") is None


def test_retire_balises_techniques():
    texte = "[%eval 0.3] [%clk 0:05:00] bon coup [%cal Gf1b5,Rb5c6]"
    assert finale_demos.nettoyer_commentaire(texte) == "bon coup"


def test_vide_apres_nettoyage_renvoie_none():
    assert finale_demos.nettoyer_commentaire("[%eval 0.3] [%clk 0:05:00]") is None
    assert finale_demos.nettoyer_commentaire("   \n\t  ") is None


def test_normalise_espaces_et_retours_a_la_ligne():
    assert finale_demos.nettoyer_commentaire("texte\nsur\n  plusieurs lignes") == (
        "texte sur plusieurs lignes"
    )


def test_tronque_au_dela_de_la_limite():
    texte = "a" * (finale_demos.COMMENTAIRE_MAX_LONGUEUR + 100)
    resultat = finale_demos.nettoyer_commentaire(texte)
    assert len(resultat) <= finale_demos.COMMENTAIRE_MAX_LONGUEUR + len("[...texte tronqué...]") + 1
    assert "tronqué" in resultat
    assert resultat.startswith("a" * 50)


def test_ne_tronque_pas_si_dans_la_limite():
    texte = "a" * finale_demos.COMMENTAIRE_MAX_LONGUEUR
    assert finale_demos.nettoyer_commentaire(texte) == texte


# =============================================================================
# charger_commentaires_demo
# =============================================================================

def test_commentaire_introduction_et_par_coup(tmp_path):
    path = _ecrire_pgn(
        tmp_path, "demo.pgn", FEN_DEMO, SAN_DEMO,
        commentaire_intro="idée générale de la technique",
        commentaires={0: "le roi se rapproche", 2: "le fou surveille la case clé"},
    )
    intro, commentaires = finale_demos.charger_commentaires_demo(path, len(SAN_DEMO))
    assert intro == "idée générale de la technique"
    assert commentaires == ["le roi se rapproche", None, "le fou surveille la case clé"]


def test_aucun_commentaire_renvoie_liste_de_none(tmp_path):
    path = _ecrire_pgn(tmp_path, "demo.pgn", FEN_DEMO, SAN_DEMO)
    intro, commentaires = finale_demos.charger_commentaires_demo(path, len(SAN_DEMO))
    assert intro is None
    assert commentaires == [None, None, None]


def test_commentaire_tres_long_est_tronque(tmp_path):
    long_texte = "x" * 1000
    path = _ecrire_pgn(tmp_path, "demo.pgn", FEN_DEMO, SAN_DEMO, commentaires={0: long_texte})
    _intro, commentaires = finale_demos.charger_commentaires_demo(path, len(SAN_DEMO))
    assert commentaires[0] is not None
    assert len(commentaires[0]) < 1000
    assert "tronqué" in commentaires[0]


def test_commentaire_avec_balises_techniques_nettoye(tmp_path):
    path = _ecrire_pgn(
        tmp_path, "demo.pgn", FEN_DEMO, SAN_DEMO,
        commentaires={1: "[%eval 0.4] le roi avance [%clk 0:10:00]"},
    )
    _intro, commentaires = finale_demos.charger_commentaires_demo(path, len(SAN_DEMO))
    assert commentaires[1] == "le roi avance"


def test_commentaire_vide_apres_nettoyage_absent(tmp_path):
    path = _ecrire_pgn(tmp_path, "demo.pgn", FEN_DEMO, SAN_DEMO, commentaires={0: "[%clk 0:10:00]"})
    _intro, commentaires = finale_demos.charger_commentaires_demo(path, len(SAN_DEMO))
    assert commentaires[0] is None


def test_commentaires_de_variante_ignores(tmp_path):
    # Variante entre parenthèses sur le 2e coup (Kd5 remplacé par Kf5), avec
    # son propre commentaire — ne doit jamais apparaître dans la liste
    # (toujours celui de la ligne PRINCIPALE, jamais une variante).
    pgn = (
        '[SetUp "1"]\n'
        f'[FEN "{FEN_DEMO}"]\n'
        "\n"
        "1. Kd2 {commentaire ligne principale} Kd5 (1... Kf5 {commentaire de variante, jamais lu}) "
        "2. Kd3 *\n"
    )
    path = tmp_path / "demo.pgn"
    path.write_text(pgn, encoding="utf-8")
    board_depart = chess.Board(FEN_DEMO)
    moves = finale_demos.charger_ligne_demo(path, board_depart)
    assert moves is not None
    _intro, commentaires = finale_demos.charger_commentaires_demo(path, len(moves))
    assert "commentaire ligne principale" in commentaires[0]
    assert "variante" not in " ".join(c or "" for c in commentaires)


def test_fichier_illisible_renvoie_none_et_liste_de_none(tmp_path):
    path = tmp_path / "illisible.pgn"
    path.write_bytes(b"\xff\xfe\x00\x01 n'est pas du PGN valide")
    intro, commentaires = finale_demos.charger_commentaires_demo(path, 3)
    assert intro is None
    assert commentaires == [None, None, None]


# =============================================================================
# finale_pgn_import.py (conservation des commentaires à l'import)
# =============================================================================

PGN_AVEC_COMMENTAIRES = (
    '[Event "Partie test"]\n'
    '[White "Blancs"]\n'
    '[Black "Noirs"]\n'
    '[Result "*"]\n'
    "\n"
    "{Introduction de la partie importée} 1. e4 {bon début} e5 "
    "2. Nf3 {attaque e5} Nc6 (2... Nf6 3. Nxe5 {variante jamais conservée}) "
    "3. Bb5 {ligne principale, pin} *\n"
)


def test_lister_parties_extrait_les_commentaires():
    parties, _ = finale_pgn_import.lister_parties(PGN_AVEC_COMMENTAIRES)
    assert len(parties) == 1
    partie = parties[0]
    assert partie.valide
    assert partie.commentaire_intro == "Introduction de la partie importée"
    assert partie.commentaires == ["bon début", None, "attaque e5", None, "ligne principale, pin"]


def test_suite_commentaires_alignee_avec_suite_moves_san():
    parties, _ = finale_pgn_import.lister_parties(PGN_AVEC_COMMENTAIRES)
    partie = parties[0]
    sans = finale_pgn_import.suite_moves_san(partie, 2)
    commentaires = finale_pgn_import.suite_commentaires(partie, 2)
    assert len(sans) == len(commentaires)
    assert commentaires == ["attaque e5", None, "ligne principale, pin"]


def test_ecrire_pgn_demo_conserve_les_commentaires(tmp_path, monkeypatch):
    monkeypatch.setattr(finale_pgn_import.config, "FINALE_DEMOS_DIR", tmp_path)
    monkeypatch.setattr(finale_demos.config, "FINALE_DEMOS_DIR", tmp_path)
    parties, _ = finale_pgn_import.lister_parties(PGN_AVEC_COMMENTAIRES)
    partie = parties[0]
    chemin = finale_pgn_import.ecrire_pgn_demo(
        "Démo test", partie.fen_depart, partie.sans,
        partie.commentaire_intro, partie.commentaires,
    )
    board_depart = chess.Board(partie.fen_depart)
    moves = finale_demos.charger_ligne_demo(chemin, board_depart)
    assert moves is not None
    intro, commentaires = finale_demos.charger_commentaires_demo(chemin, len(moves))
    assert intro == "Introduction de la partie importée"
    assert commentaires == ["bon début", None, "attaque e5", None, "ligne principale, pin"]


def test_ecrire_pgn_demo_sans_commentaires_fonctionne_toujours(tmp_path, monkeypatch):
    """Non-régression : appel sans les paramètres optionnels de
    commentaires."""
    monkeypatch.setattr(finale_pgn_import.config, "FINALE_DEMOS_DIR", tmp_path)
    monkeypatch.setattr(finale_demos.config, "FINALE_DEMOS_DIR", tmp_path)

    board_attendu = chess.Board(FEN_DEMO)
    ucis_attendus = []
    for san in SAN_DEMO:
        move = board_attendu.parse_san(san)
        ucis_attendus.append(move.uci())
        board_attendu.push(move)

    chemin = finale_pgn_import.ecrire_pgn_demo("Démo simple", FEN_DEMO, SAN_DEMO)
    moves = finale_demos.charger_ligne_demo(chemin, chess.Board(FEN_DEMO))
    assert [m.uci() for m in moves] == ucis_attendus
    intro, commentaires = finale_demos.charger_commentaires_demo(chemin, len(moves))
    assert intro is None
    assert all(c is None for c in commentaires)


def test_commentaire_intro_ignore_si_ply_non_nul():
    """Le commentaire d'introduction du fichier n'a de sens que si la
    démonstration démarre au tout premier coup — suite_commentaires ne
    l'inclut jamais, à `ply` quelconque."""
    parties, _ = finale_pgn_import.lister_parties(PGN_AVEC_COMMENTAIRES)
    partie = parties[0]
    commentaires_depuis_2 = finale_pgn_import.suite_commentaires(partie, 2)
    assert "Introduction de la partie importée" not in commentaires_depuis_2

"""
nicsoft/tests/test_issue464_finale_pgn_import.py — AlChess (issue #464, socle B bis)

Socle du mode Finales (portage ChessCoach, voir docs/contexte/finales.md) :
import PGN (nicsoft/modes/finales/finale_pgn_import.py) — inspiré de la
partie 1 (sans app.py/écran) de test_issue163_finale_pgn_import.py de
ChessCoach : liste des parties d'un PGN, validation stricte de la ligne
principale, navigation, détection de doublon, écriture du PGN de
démonstration.

IMPORTANT : tous les PGN ci-dessous sont des fixtures ENTIÈREMENT
INVENTÉES pour ce fichier (jamais une ligne réelle d'Alain, jamais copiée
d'un site tiers), chacune vérifiée légale avec python-chess à l'écriture de
ce fichier.
"""

from unittest.mock import patch

import chess
import pytest

from nicsoft.modes.finales import finale_demos, finale_pgn_import as fpi


# Mat en 1 (Dame + Roi blancs contre Roi noir isolé) — dans le périmètre
# Syzygy (<=5 pièces).
PGN_MAT_AVEC_FEN = (
    '[Event "Mat simple"]\n'
    '[White "Alain"]\n'
    '[Black "Adversaire"]\n'
    '[SetUp "1"]\n'
    '[FEN "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1"]\n'
    '[Result "1-0"]\n'
    "\n"
    "1. Qb8# 1-0\n"
)

# Même position de départ, ligne illégale dès le premier coup (aucun
# cavalier en b1).
PGN_LIGNE_ILLEGALE = (
    '[Event "Ligne illegale"]\n'
    '[SetUp "1"]\n'
    '[FEN "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1"]\n'
    '[Result "*"]\n'
    "\n"
    "1. Nb8 *\n"
)

# FEN de départ structurellement illégale (aucun roi) — rejetée par
# board.is_valid(), jamais par une exception de construction.
PGN_FEN_ILLEGALE = (
    '[Event "FEN illegale"]\n'
    '[SetUp "1"]\n'
    '[FEN "8/8/8/8/8/8/8/8 w - - 0 1"]\n'
    '[Result "*"]\n'
    "\n"
    "*\n"
)

# Partie complète SANS étiquette FEN (position initiale standard).
PGN_SANS_FEN = (
    '[Event "Partie complete"]\n'
    '[White "JoueurA"]\n'
    '[Black "JoueurB"]\n'
    '[Result "1-0"]\n'
    "\n"
    "1. e4 e5 2. Qh5 g6 3. Qxe5+ Qe7 4. Qxe7+ Bxe7 1-0\n"
)

# Variante entre parenthèses contenant elle-même un coup illégal — la ligne
# PRINCIPALE (Kd2 Kd4), elle, est parfaitement légale et doit être retenue
# malgré la variante fautive.
PGN_AVEC_VARIANTE_ET_COMMENTAIRE = (
    '[Event "Avec variante"]\n'
    '[SetUp "1"]\n'
    '[FEN "8/8/8/8/4k3/8/4P3/4K3 w - - 0 1"]\n'
    '[Result "*"]\n'
    "\n"
    "1. Kd2 {commentaire ignoré} (1. Ke2 Kd5) Kd4 *\n"
)


def _mk_fen_titre(i: int) -> str:
    return f'[Event "Partie generee {i}"]\n[Result "*"]\n\n1. e4 e5 *\n\n'


# -- Lecture/validation --------------------------------------------------

def test_partie_unique_avec_fen():
    parties, tronque = fpi.lister_parties(PGN_MAT_AVEC_FEN)
    assert not tronque
    assert len(parties) == 1
    p = parties[0]
    assert p.valide
    assert p.titre == "Mat simple"
    assert p.blancs == "Alain"
    assert p.noirs == "Adversaire"
    assert p.nb_coups == 1
    assert p.fen_depart == "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1"
    assert p.sans == ["Qb8#"]
    assert p.ucis == ["b1b8"]


def test_plusieurs_parties_dans_un_meme_texte():
    texte = PGN_MAT_AVEC_FEN + "\n" + PGN_SANS_FEN + "\n" + PGN_LIGNE_ILLEGALE
    parties, tronque = fpi.lister_parties(texte)
    assert not tronque
    assert len(parties) == 3
    assert parties[0].valide
    assert parties[1].valide
    assert not parties[2].valide


def test_partie_complete_sans_fen_depart_choisi_a_un_coup_donne():
    p = fpi.charger_partie(PGN_SANS_FEN, 0)
    assert p.valide
    assert p.fen_depart == chess.Board().fen()
    # Départ choisi après 1.e4 e5 (ply=2) — juste avant 2.Dh5.
    board = fpi.board_apres(p, 2)
    assert board.fen() == "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"
    suite = fpi.suite_moves_san(p, 2)
    assert suite == ["Qh5", "g6", "Qxe5+", "Qe7", "Qxe7+", "Bxe7"]


def test_variante_et_commentaire_ignores_meme_si_variante_illegale():
    p = fpi.charger_partie(PGN_AVEC_VARIANTE_ET_COMMENTAIRE, 0)
    assert p.valide, (
        "la ligne principale (Kd2 Kd4) est légale, une variante fautive "
        "entre parenthèses ne doit jamais la faire rejeter"
    )
    assert p.sans == ["Kd2", "Kd4"]
    assert p.ucis == ["e1d2", "e4d4"]


def test_ligne_illegale_refusee_avec_numero_du_coup_fautif():
    p = fpi.charger_partie(PGN_LIGNE_ILLEGALE, 0)
    assert not p.valide
    assert "numéro 1" in p.erreur
    assert "Ligne illegale" in p.erreur


def test_fen_illegale_refusee():
    p = fpi.charger_partie(PGN_FEN_ILLEGALE, 0)
    assert not p.valide
    assert "illégale" in p.erreur


def test_pgn_sans_coup_importable_comme_simple_position():
    texte = (
        '[Event "Position seule"]\n[SetUp "1"]\n'
        '[FEN "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1"]\n[Result "*"]\n\n*\n'
    )
    p = fpi.charger_partie(texte, 0)
    assert p.valide
    assert p.nb_coups == 0
    assert p.sans == []
    assert p.fens == ["7k/8/6K1/8/8/8/8/1Q6 w - - 0 1"]


def test_texte_non_pgn_ne_produit_aucune_partie():
    parties, tronque = fpi.lister_parties("Ceci est juste un paragraphe de prose, pas du PGN du tout.")
    assert parties == []
    assert not tronque


def test_texte_vide_ne_produit_aucune_partie():
    parties, _ = fpi.lister_parties("")
    assert parties == []


def test_limite_max_parties_et_troncature_signalee():
    texte = "".join(_mk_fen_titre(i) for i in range(5))
    with patch.object(fpi, "MAX_PARTIES", 3):
        parties, tronque = fpi.lister_parties(texte)
    assert len(parties) == 3
    assert tronque


def test_charger_partie_index_hors_limites_renvoie_none():
    assert fpi.charger_partie(PGN_MAT_AVEC_FEN, 5) is None


# -- Doublon / démonstration déjà associée -------------------------------

def test_trouver_doublon_meme_position_meme_categorie():
    entries = [{"fen": "7k/8/6K1/8/8/8/8/1Q6 w - - 9 42", "categorie": "mat", "nom": "Existante"}]
    doublon = fpi.trouver_doublon("7k/8/6K1/8/8/8/8/1Q6 w - - 0 1", "mat", entries)
    assert doublon["nom"] == "Existante"


def test_trouver_doublon_meme_position_autre_categorie_ignore():
    entries = [{"fen": "7k/8/6K1/8/8/8/8/1Q6 w - - 9 42", "categorie": "finale", "nom": "Existante"}]
    assert fpi.trouver_doublon("7k/8/6K1/8/8/8/8/1Q6 w - - 0 1", "mat", entries) is None


def test_demo_existante_pour_aucun_fichier(tmp_path, monkeypatch):
    monkeypatch.setattr(fpi.config, "FINALE_DEMOS_DIR", tmp_path)
    assert fpi.demo_existante_pour("7k/8/6K1/8/8/8/8/1Q6 w - - 0 1") is None


# -- Écriture du PGN de démonstration ------------------------------------

def test_ecrire_pgn_demo_format_lisible_par_finale_demos(tmp_path, monkeypatch):
    monkeypatch.setattr(fpi.config, "FINALE_DEMOS_DIR", tmp_path)
    monkeypatch.setattr(finale_demos.config, "FINALE_DEMOS_DIR", tmp_path)
    chemin = fpi.ecrire_pgn_demo("Mon Import", "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1", ["Qb8#"])
    assert chemin.is_file()
    board_depart = chess.Board("7k/8/6K1/8/8/8/8/1Q6 w - - 0 1")
    trouve = finale_demos.trouver_pgn_demo(board_depart)
    assert trouve == chemin
    moves = finale_demos.charger_ligne_demo(trouve, board_depart)
    assert [m.uci() for m in moves] == ["b1b8"]


def test_ecrire_pgn_demo_jamais_ecrase_un_fichier_existant(tmp_path, monkeypatch):
    monkeypatch.setattr(fpi.config, "FINALE_DEMOS_DIR", tmp_path)
    chemin1 = fpi.ecrire_pgn_demo("Nom Identique", "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1", ["Qb8#"])
    chemin2 = fpi.ecrire_pgn_demo("Nom Identique", "6k1/8/8/8/8/8/8/K6R w - - 0 1", ["Rh8#"])
    assert chemin1 != chemin2
    assert chemin1.is_file()
    assert chemin2.is_file()
    # Le premier fichier n'a pas été modifié par le second appel.
    assert "1Q6" in chemin1.read_text()


def test_ecrire_pgn_demo_nom_nettoye_sans_traversee_de_chemin(tmp_path, monkeypatch):
    monkeypatch.setattr(fpi.config, "FINALE_DEMOS_DIR", tmp_path)
    chemin = fpi.ecrire_pgn_demo(
        "../../../etc/passwd ; rm -rf /", "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1", ["Qb8#"],
    )
    assert chemin.resolve().parent == tmp_path.resolve()
    assert chemin.is_file()


def test_ecrire_pgn_demo_suite_vide_leve_value_error(tmp_path, monkeypatch):
    # Sous-dossier dédié (pas tmp_path directement) : les fixtures autouse
    # d'isolation de conftest.py (GAMES_DIR, config/historique) écrivent
    # elles aussi dans tmp_path, qui n'est donc pas forcément vide.
    demos_dir = tmp_path / "demos"
    monkeypatch.setattr(fpi.config, "FINALE_DEMOS_DIR", demos_dir)
    with pytest.raises(ValueError):
        fpi.ecrire_pgn_demo("Suite vide", "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1", [])
    assert not demos_dir.exists()

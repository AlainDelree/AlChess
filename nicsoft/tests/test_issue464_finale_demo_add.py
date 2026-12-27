"""
nicsoft/tests/test_issue464_finale_demo_add.py — AlChess (issue #464, socle B bis)

Socle du mode Finales (portage ChessCoach, voir docs/contexte/finales.md) :
ajout d'une recette PGN à une finale déjà choisie
(nicsoft/modes/finales/finale_demo_add.py) — inspiré de la partie 1 (sans
app.py/écran) de test_issue178_finale_demo_ajouter_recette.py de
ChessCoach.

IMPORTANT : tous les PGN/FEN ci-dessous sont des fixtures ENTIÈREMENT
INVENTÉES pour ce fichier (jamais une ligne réelle d'Alain, jamais copiée
d'un site tiers), chacune vérifiée légale avec python-chess à l'écriture de
ce fichier.
"""

import chess
import pytest

from nicsoft.modes.finales import finale_demo_add as fda
from nicsoft.modes.finales import finale_demos
from nicsoft.modes.finales import finale_pgn_import


# Mat en 1 (Dame + Roi blancs contre Roi noir isolé) — 2 pièces, dans le
# périmètre Syzygy (<=5 pièces). Trait aux Blancs.
FEN_MAT_SIMPLE = "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1"
PGN_MAT_SIMPLE = (
    '[Event "Recette mat simple"]\n'
    f'[SetUp "1"]\n[FEN "{FEN_MAT_SIMPLE}"]\n[Result "1-0"]\n\n1. Qb8# 1-0\n'
)

# Ligne illégale depuis la même position (aucun cavalier en b1).
PGN_MAT_SIMPLE_ILLEGAL = (
    '[Event "Ligne illegale"]\n'
    f'[SetUp "1"]\n[FEN "{FEN_MAT_SIMPLE}"]\n[Result "*"]\n\n1. Nb8 *\n'
)

# Finale roi+pion simple, trait aux Blancs (camp_alain), jamais de
# combinaison de mat immédiate.
FEN_ROI_PION = "4k3/8/8/4K3/4P3/8/8/8 w - - 0 1"
PGN_ROI_PION_RECETTE = (
    '[Event "Recette roi et pion"]\n'
    f'[SetUp "1"]\n[FEN "{FEN_ROI_PION}"]\n[Result "*"]\n\n1. Kd6 Kd8 *\n'
)


def _parties(texte):
    parties, _ = finale_pgn_import.lister_parties(texte)
    return parties


@pytest.fixture
def dossier_demos(tmp_path, monkeypatch):
    # Sous-dossier dédié (pas tmp_path directement) : les fixtures autouse
    # d'isolation de conftest.py (GAMES_DIR, config/historique) écrivent
    # elles aussi dans tmp_path, qui n'est donc pas forcément vide.
    demos_dir = tmp_path / "demos"
    monkeypatch.setattr(fda.config, "FINALE_DEMOS_DIR", demos_dir)
    monkeypatch.setattr(finale_demos.config, "FINALE_DEMOS_DIR", demos_dir)
    return demos_dir


def test_filtrer_parties_matching():
    parties = _parties(PGN_MAT_SIMPLE)
    board = chess.Board(FEN_MAT_SIMPLE)
    matching, wrong, invalides = fda.filtrer_parties_pour_finale(parties, board)
    assert len(matching) == 1
    assert wrong == []
    assert invalides == []


def test_filtrer_parties_position_differente():
    parties = _parties(PGN_MAT_SIMPLE)
    board = chess.Board(FEN_ROI_PION)
    matching, wrong, invalides = fda.filtrer_parties_pour_finale(parties, board)
    assert matching == []
    assert len(wrong) == 1
    assert invalides == []


def test_filtrer_parties_invalide():
    parties = _parties(PGN_MAT_SIMPLE_ILLEGAL)
    board = chess.Board(FEN_MAT_SIMPLE)
    matching, wrong, invalides = fda.filtrer_parties_pour_finale(parties, board)
    assert matching == []
    assert wrong == []
    assert len(invalides) == 1


def test_ligne_pour_finale_ok():
    parties = _parties(PGN_MAT_SIMPLE)
    board = chess.Board(FEN_MAT_SIMPLE)
    sans, raison = fda.ligne_pour_finale(parties[0], board)
    assert raison is None
    assert sans == ["Qb8#"]


def test_nommer_fichier_demo_numerotation_libre(tmp_path):
    c1 = fda.nommer_fichier_demo(tmp_path, "Roi et Dame")
    assert c1.name == "01_roi_et_dame.pgn"
    c1.write_text("x", encoding="utf-8")
    c2 = fda.nommer_fichier_demo(tmp_path, "Autre Finale")
    assert c2.name == "02_autre_finale.pgn"


def test_nommer_fichier_demo_ignore_fichiers_non_numerotes(tmp_path):
    (tmp_path / "README.md").write_text("x", encoding="utf-8")
    c1 = fda.nommer_fichier_demo(tmp_path, "Finale")
    assert c1.name == "01_finale.pgn"


def test_ecrire_pgn_demo_recette_lisible_par_finale_demos(dossier_demos):
    chemin = fda.ecrire_pgn_demo_recette("Roi et Dame", FEN_MAT_SIMPLE, ["Qb8#"], "Recette")
    assert chemin.is_file()
    board_depart = chess.Board(FEN_MAT_SIMPLE)
    trouve = finale_demos.trouver_pgn_demo(board_depart)
    assert trouve == chemin


def test_ecrire_pgn_demo_recette_nom_nettoye_sans_traversee(dossier_demos):
    chemin = fda.ecrire_pgn_demo_recette(
        "../../../etc/passwd ; rm -rf /", FEN_MAT_SIMPLE, ["Qb8#"], "Recette",
    )
    assert chemin.resolve().parent == dossier_demos.resolve()
    assert chemin.is_file()
    assert "/" not in chemin.name
    assert ".." not in chemin.name


def test_ecrire_pgn_demo_recette_jamais_ecrase(dossier_demos):
    c1 = fda.ecrire_pgn_demo_recette("Meme Nom", FEN_MAT_SIMPLE, ["Qb8#"], "Recette")
    c2 = fda.ecrire_pgn_demo_recette("Meme Nom", FEN_ROI_PION, ["Kd6"], "Recette")
    assert c1 != c2
    assert c1.is_file()
    assert c2.is_file()


def test_ecrire_pgn_demo_recette_suite_vide_leve_value_error(dossier_demos):
    with pytest.raises(ValueError):
        fda.ecrire_pgn_demo_recette("Vide", FEN_MAT_SIMPLE, [], "Recette")
    assert not dossier_demos.exists()


def test_nom_doublon_detecte(dossier_demos):
    fda.ecrire_pgn_demo_recette("Roi et Dame", FEN_MAT_SIMPLE, ["Qb8#"], "Recette")
    board = chess.Board(FEN_MAT_SIMPLE)
    doublon = fda.nom_doublon(board, ["b1b8"])
    assert doublon is not None
    assert fda.nom_doublon(board, ["b1a1"]) is None


# ── Issue #526 — défauts corrigés dans finale_demo_add.py ───────────────────

# Partie avec prise en passant légale : pion blanc d4 prend en passant le
# pion noir qui vient de jouer c7-c5 (en c6) ; "O-O" absent ici, juste une
# EP — coup déjà légal pour python-chess, san_ep() y ajoute " e.p.".
FEN_EP = "4k3/8/8/2pP4/8/8/8/4K3 w - c6 0 1"
PGN_EP_RECETTE = (
    '[Event "Ligne EP"]\n'
    f'[SetUp "1"]\n[FEN "{FEN_EP}"]\n[Result "*"]\n\n1. dxc6 *\n'
)


def test_defaut1_prise_en_passant_ecrite_et_relue(dossier_demos):
    """Défaut 1 : avant le correctif, san_ep() ajoutait ' e.p.' à la SAN
    transmise à ecrire_pgn_demo_recette, que board.parse_san() ne
    reconnaît pas — l'écriture levait alors une exception dès qu'une ligne
    contenait une prise en passant."""
    board = chess.Board(FEN_EP)
    parties = _parties(PGN_EP_RECETTE)
    matching, wrong, invalides = fda.filtrer_parties_pour_finale(parties, board)
    assert len(matching) == 1 and wrong == [] and invalides == []
    sans, raison = fda.ligne_pour_finale(matching[0], board)
    assert raison is None
    assert sans == ["dxc6 e.p."]
    chemin = fda.ecrire_pgn_demo_recette("Finale EP", FEN_EP, sans, "Ligne 1")
    assert chemin.is_file()
    moves = finale_demos.charger_ligne_demo(chemin, board)
    assert moves is not None
    assert [m.uci() for m in moves] == ["d5c6"]


def test_defaut2_deux_recettes_meme_finale_titres_distincts(dossier_demos):
    """Défaut 2 : avant le correctif, ecrire_pgn_demo_recette donnait
    toujours le même Event ("Recette — <nom>") à toute recette d'une même
    finale — indistinguables dans le menu « Ligne »."""
    texte = PGN_MAT_SIMPLE + "\n" + (
        '[Event "?"]\n'
        f'[SetUp "1"]\n[FEN "{FEN_MAT_SIMPLE}"]\n[Result "*"]\n\n1. Qh1 *\n'
    )
    resultat = fda.ajouter_recettes("Mat simple", chess.Board(FEN_MAT_SIMPLE), texte)
    titres = [a["titre"] for a in resultat["ajoutees"]]
    assert len(titres) == 2
    assert len(set(titres)) == 2  # jamais le même titre deux fois


def test_defaut3_partie_sans_coup_refusee_sans_exception(dossier_demos):
    """Défaut 3 : une partie sans aucun coup (mais légale/valide au sens de
    finale_pgn_import) était classée "matching" par le tri, puis l'écriture
    levait un ValueError non traité (sans=[] transmis tel quel)."""
    texte = f'[Event "Vide"]\n[SetUp "1"]\n[FEN "{FEN_MAT_SIMPLE}"]\n[Result "*"]\n\n*\n'
    resultat = fda.ajouter_recettes("Mat simple", chess.Board(FEN_MAT_SIMPLE), texte)
    assert resultat["ajoutees"] == []
    assert len(resultat["refusees"]) == 1
    assert resultat["refusees"][0]["raison_key"] == "aucun_coup"


def test_defaut4_guillemet_dans_titre_etiquette_bien_formee(dossier_demos):
    """Défaut 4 : un guillemet dans le titre produisait une étiquette PGN
    Event mal formée (python-chess n'échappe jamais les valeurs qu'il
    écrit)."""
    chemin = fda.ecrire_pgn_demo_recette(
        "Finale", FEN_MAT_SIMPLE, ["Qb8#"], 'Titre avec "guillemets"',
    )
    texte = chemin.read_text(encoding="utf-8")
    import re as _re
    # Une seule paire de guillemets ENCADRANT toute la ligne d'étiquette —
    # aucun guillemet NON échappé/retiré à l'intérieur de la valeur.
    m = _re.search(r'^\[Event "([^\n]*)"\]$', texte, _re.MULTILINE)
    assert m is not None
    assert '"' not in m.group(1)

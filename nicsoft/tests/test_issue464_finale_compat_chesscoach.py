"""
nicsoft/tests/test_issue464_finale_compat_chesscoach.py — AlChess (issue #464, socle B bis)

Preuve de compatibilité explicitement demandée par l'issue #464 (point 4) :
une bibliothèque de finales ET une recette PGN écrites AU FORMAT CHESSCOACH
(voir ~/NicLink/data/import_chesscoach/README.md et finales.py) doivent se
charger SANS AUCUNE CONVERSION par les modules portés
(nicsoft/modes/finales/finales.py, finale_demos.py) — ni script de
migration, ni réécriture de champ, ni changement de structure JSON/PGN.

Les fixtures ci-dessous imitent délibérément : (1) un fichier finales.json
tel que ChessCoach l'écrit réellement — une entrée SANS le champ
"categorie" (fichier amorcé avant son introduction côté ChessCoach) et une
entrée "mat" normale ; (2) un fichier .pgn de démonstration au format du
README ChessCoach (étiquettes SetUp/FEN, ligne commentée entre accolades).

Chemins entièrement temporaires (tmp_path) — aucun fichier réel d'Alain
n'est lu ni écrit.
"""

import json

import chess

from nicsoft.modes.finales import finales, finale_demos


# ── Bibliothèque JSON au format ChessCoach (mêmes clés, mêmes conventions) ──

_BIBLIOTHEQUE_FORMAT_CHESSCOACH = [
    {
        # Entrée "ancienne" ChessCoach : pas de champ "categorie" du tout
        # (fichier amorcé avant son introduction) — doit être lue comme
        # "finale" par défaut, sans jamais réécrire le fichier pour ça.
        "id": "roi_pion_colonne_e",
        "nom": "Roi et pion contre roi (colonne e) — opposition et case clé",
        "fen": "8/4k3/8/4K3/4P3/8/8/8 b - - 0 1",
        "camp_alain": "blancs",
        "description": "Finale roi et pion contre roi, pion en e4, trait aux Noirs.",
    },
    {
        # Entrée "mat" normale, avec categorie explicite.
        "id": "mat_anastasie",
        "nom": "Mat d'Anastasie",
        "fen": "7k/4N1p1/8/8/8/8/2K5/R7 w - - 0 1",
        "camp_alain": "blancs",
        "description": "Mat d'Anastasie.",
        "categorie": "mat",
    },
]


def test_bibliotheque_format_chesscoach_chargee_sans_conversion(tmp_path, monkeypatch):
    monkeypatch.setattr(finales.config, "FINALES_PATH", tmp_path / "finales.json")
    (tmp_path / "finales.json").write_text(
        json.dumps(_BIBLIOTHEQUE_FORMAT_CHESSCOACH, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    entries = finales.get_finales()
    assert len(entries) == 2

    sans_categorie = next(e for e in entries if e["id"] == "roi_pion_colonne_e")
    assert sans_categorie["categorie"] == "finale"  # valeur par défaut, calculée à la lecture
    assert sans_categorie["fen"] == "8/4k3/8/4K3/4P3/8/8/8 b - - 0 1"
    assert sans_categorie["camp_alain"] == "blancs"

    mat = next(e for e in entries if e["id"] == "mat_anastasie")
    assert mat["categorie"] == "mat"

    # Le fichier sur disque n'a JAMAIS été réécrit par la simple lecture
    # (pas de champ "categorie" ajouté à l'entrée qui n'en avait pas) —
    # preuve qu'aucune conversion n'a eu lieu.
    disque = json.loads((tmp_path / "finales.json").read_text())
    assert "categorie" not in disque[0]
    assert disque == _BIBLIOTHEQUE_FORMAT_CHESSCOACH


def test_ajout_sur_bibliotheque_format_chesscoach_preserve_les_entrees_existantes(tmp_path, monkeypatch):
    """Une écriture ultérieure (add_finale) sur un fichier démarré au
    format ChessCoach ne doit jamais perturber les entrées déjà présentes,
    même celle sans "categorie"."""
    monkeypatch.setattr(finales.config, "FINALES_PATH", tmp_path / "finales.json")
    (tmp_path / "finales.json").write_text(
        json.dumps(_BIBLIOTHEQUE_FORMAT_CHESSCOACH, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    finales.add_finale(
        "8/8/8/8/8/8/8/K6k w - - 0 1", "blancs", "Ajout AlChess", "nouvelle entrée",
    )
    entries = finales.get_finales()
    assert len(entries) == 3
    assert {e["id"] for e in entries} == {"roi_pion_colonne_e", "mat_anastasie", "ajout_alchess"}


# ── Recette PGN au format ChessCoach (README.md : SetUp/FEN, commentaires) ──

_FEN_RECETTE = "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1"

_RECETTE_PGN_FORMAT_CHESSCOACH = (
    '[Event "Mat en 1 — format ChessCoach"]\n'
    '[SetUp "1"]\n'
    f'[FEN "{_FEN_RECETTE}"]\n'
    '[Result "1-0"]\n'
    "\n"
    "{Idée générale : le roi noir est bloqué dans le coin} "
    "1. Qb8# {échec et mat, aucune case de fuite} 1-0\n"
)


def test_recette_pgn_format_chesscoach_chargee_sans_conversion(tmp_path, monkeypatch):
    monkeypatch.setattr(finale_demos.config, "FINALE_DEMOS_DIR", tmp_path)
    (tmp_path / "01_mat_en_1.pgn").write_text(_RECETTE_PGN_FORMAT_CHESSCOACH, encoding="utf-8")

    board_depart = chess.Board(_FEN_RECETTE)
    trouve = finale_demos.trouver_pgn_demo(board_depart)
    assert trouve == tmp_path / "01_mat_en_1.pgn"

    moves = finale_demos.charger_ligne_demo(trouve, board_depart)
    assert moves is not None
    assert [m.uci() for m in moves] == ["b1b8"]

    intro, commentaires = finale_demos.charger_commentaires_demo(trouve, len(moves))
    assert intro == "Idée générale : le roi noir est bloqué dans le coin"
    assert commentaires == ["échec et mat, aucune case de fuite"]


def test_recette_pgn_format_chesscoach_retrouvee_malgre_compteurs_differents(tmp_path, monkeypatch):
    """Le README ChessCoach précise que l'association se fait par
    disposition des pièces + trait, compteurs de coups ignorés — même
    comportement attendu côté AlChess."""
    monkeypatch.setattr(finale_demos.config, "FINALE_DEMOS_DIR", tmp_path)
    (tmp_path / "01_mat_en_1.pgn").write_text(_RECETTE_PGN_FORMAT_CHESSCOACH, encoding="utf-8")

    fen_autres_compteurs = "7k/8/6K1/8/8/8/8/1Q6 w - - 15 48"
    trouve = finale_demos.trouver_pgn_demo(chess.Board(fen_autres_compteurs))
    assert trouve == tmp_path / "01_mat_en_1.pgn"

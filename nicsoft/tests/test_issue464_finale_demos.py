"""
nicsoft/tests/test_issue464_finale_demos.py — AlChess (issue #464, socle B bis)

Socle du mode Finales (portage ChessCoach, voir docs/contexte/finales.md) :
recherche/validation/choix d'une ligne de démonstration PGN
(nicsoft/modes/finales/finale_demos.py) — inspiré de la partie 1 (sans
app.py) de test_issue162_finale_demos.py et test_issue166_finale_demo_choix_ligne.py
de ChessCoach.

IMPORTANT : aucune ligne de coups réelle d'Alain n'est utilisée ici — les
positions/lignes ci-dessous sont des fixtures de test entièrement inventées
pour ce fichier, chacune vérifiée légale avec python-chess avant d'être
écrite en dur. PGN écrits dans un dossier temporaire (tmp_path), jamais le
vrai config.FINALE_DEMOS_DIR ni un fichier réel d'Alain.
"""

from pathlib import Path

import chess
import pytest

from nicsoft.modes.finales import finale_demos


# Mat en 1 (Dame + Roi blancs contre Roi noir isolé).
FEN_MAT = "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1"

# Ligne courte, légale, qui ne termine PAS la partie (roi+pion contre roi,
# deux demi-coups) — sert à tester la fin de ligne PGN sans mat/pat/nulle.
FEN_NON_TERMINALE = "8/8/8/8/4k3/8/4P3/4K3 w - - 0 1"
SAN_NON_TERMINALE = ["Kd2", "Kd4"]

# Position roi+tour contre roi isolé, sans aucun PGN correspondant — sert à
# tester le repli "pas de PGN pour cette position".
FEN_SANS_PGN = "6k1/8/8/8/8/8/8/K6R w - - 0 1"

# Position de départ partagée par deux lignes qui divergent (roi+tour contre
# roi isolé), et leurs trois premiers demi-coups communs.
FEN_DEPART_DIVERGENCE = "4k3/8/8/8/8/8/8/R1K5 w - - 0 1"
SAN_COMMUN = ["Kd1", "Kd8", "Kd2"]
SAN_LIGNE_A = SAN_COMMUN + ["Ke8"]
SAN_LIGNE_B = SAN_COMMUN + ["Kc8"]


def _ecrire_pgn(dossier: Path, nom: str, fen: str, sans: list[str], event: str | None = None) -> Path:
    """Écrit un fichier PGN de test minimal (SetUp/FEN + ligne principale,
    étiquette Event optionnelle) — jamais une ligne réelle d'Alain."""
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
    return tmp_path


# ── trouver_pgn_demo ────────────────────────────────────────────────────────

def test_trouve_position_identique(dossier_demos):
    _ecrire_pgn(dossier_demos, "mat.pgn", FEN_MAT, ["Qb8#"])
    trouve = finale_demos.trouver_pgn_demo(chess.Board(FEN_MAT))
    assert trouve == dossier_demos / "mat.pgn"


def test_trouve_position_identique_compteurs_differents(dossier_demos):
    _ecrire_pgn(dossier_demos, "mat.pgn", FEN_MAT, ["Qb8#"])
    # Même disposition + même trait que FEN_MAT, mais compteurs de coups
    # différents (doit tout de même être retrouvé).
    fen_autres_compteurs = "7k/8/6K1/8/8/8/8/1Q6 w - - 12 37"
    trouve = finale_demos.trouver_pgn_demo(chess.Board(fen_autres_compteurs))
    assert trouve == dossier_demos / "mat.pgn"


def test_aucune_correspondance_renvoie_none(dossier_demos):
    _ecrire_pgn(dossier_demos, "mat.pgn", FEN_MAT, ["Qb8#"])
    trouve = finale_demos.trouver_pgn_demo(chess.Board(FEN_SANS_PGN))
    assert trouve is None


def test_dossier_absent_renvoie_none(dossier_demos, monkeypatch):
    monkeypatch.setattr(finale_demos.config, "FINALE_DEMOS_DIR", dossier_demos / "n_existe_pas")
    trouve = finale_demos.trouver_pgn_demo(chess.Board(FEN_MAT))
    assert trouve is None


def test_plusieurs_correspondances_premier_alphabetique(dossier_demos, caplog):
    _ecrire_pgn(dossier_demos, "b_second.pgn", FEN_MAT, ["Qb8#"])
    _ecrire_pgn(dossier_demos, "a_premier.pgn", FEN_MAT, ["Qb8#"])
    with caplog.at_level("INFO", logger="FinaleDemos"):
        trouve = finale_demos.trouver_pgn_demo(chess.Board(FEN_MAT))
    assert trouve == dossier_demos / "a_premier.pgn"
    assert any("a_premier.pgn" in m for m in caplog.messages)


def test_sous_dossier_ignore(dossier_demos):
    """Jamais de sous-dossier — un PGN correspondant déposé dans un
    sous-dossier ne doit jamais être trouvé (pas de traversée de chemin,
    lecture limitée au dossier prévu)."""
    sous_dossier = dossier_demos / "sous_dossier"
    sous_dossier.mkdir()
    _ecrire_pgn(sous_dossier, "mat.pgn", FEN_MAT, ["Qb8#"])
    trouve = finale_demos.trouver_pgn_demo(chess.Board(FEN_MAT))
    assert trouve is None


def test_trouver_pgn_demo_ne_prend_aucun_chemin_en_parametre():
    """Vérification statique complémentaire : la fonction ne peut
    structurellement pas recevoir de chemin fourni par le client — sa seule
    entrée est un chess.Board."""
    import inspect
    sig = inspect.signature(finale_demos.trouver_pgn_demo)
    assert list(sig.parameters) == ["board_depart"]
    assert sig.parameters["board_depart"].annotation == chess.Board


# ── charger_ligne_demo ──────────────────────────────────────────────────────

def test_charger_ligne_valide(dossier_demos):
    path = _ecrire_pgn(dossier_demos, "mat.pgn", FEN_MAT, ["Qb8#"])
    moves = finale_demos.charger_ligne_demo(path, chess.Board(FEN_MAT))
    assert moves is not None
    assert [m.uci() for m in moves] == ["b1b8"]


def test_charger_ligne_deux_camps(dossier_demos):
    path = _ecrire_pgn(dossier_demos, "ligne.pgn", FEN_NON_TERMINALE, SAN_NON_TERMINALE)
    moves = finale_demos.charger_ligne_demo(path, chess.Board(FEN_NON_TERMINALE))
    assert moves is not None
    assert [m.uci() for m in moves] == ["e1d2", "e4d4"]


def test_charger_ligne_illegale_renvoie_none_et_log(dossier_demos, caplog):
    path = dossier_demos / "illegale.pgn"
    path.write_text(
        '[SetUp "1"]\n' f'[FEN "{FEN_NON_TERMINALE}"]\n' "\n1. Kd4 *\n", encoding="utf-8",
    )
    with caplog.at_level("WARNING", logger="FinaleDemos"):
        moves = finale_demos.charger_ligne_demo(path, chess.Board(FEN_NON_TERMINALE))
    assert moves is None
    assert any("illegale.pgn" in m and "numéro 1" in m for m in caplog.messages)


def test_charger_ligne_vide_renvoie_none(dossier_demos):
    path = dossier_demos / "vide.pgn"
    path.write_text('[SetUp "1"]\n[FEN "' + FEN_MAT + '"]\n\n*\n', encoding="utf-8")
    moves = finale_demos.charger_ligne_demo(path, chess.Board(FEN_MAT))
    assert moves is None


def test_charger_fichier_illisible_ne_plante_pas(dossier_demos):
    path = dossier_demos / "illisible.pgn"
    path.write_bytes(b"\xff\xfe\x00\x01 n'est pas du PGN valide")
    moves = finale_demos.charger_ligne_demo(path, chess.Board(FEN_MAT))
    assert moves is None


def test_charger_ligne_valide_depuis_position_depart_reelle(dossier_demos):
    """La revalidation se fait depuis la position de départ RÉELLE
    transmise par l'appelant, pas seulement depuis la FEN du fichier — une
    ligne légale depuis la FEN du fichier mais illégale depuis
    board_depart doit être écartée."""
    path = _ecrire_pgn(dossier_demos, "mat.pgn", FEN_MAT, ["Qb8#"])
    # Position de départ réelle totalement différente (un cavalier en b1 au
    # lieu d'une dame) : le coup b1b8 du fichier y est illégal.
    autre_depart = chess.Board("k7/8/6K1/8/8/8/8/1N6 w - - 0 1")
    moves = finale_demos.charger_ligne_demo(path, autre_depart)
    assert moves is None


# ── lister_lignes_demo ──────────────────────────────────────────────────────

def test_lister_zero_ligne(dossier_demos):
    assert finale_demos.lister_lignes_demo(chess.Board(FEN_SANS_PGN)) == []


def test_lister_dossier_absent(dossier_demos, monkeypatch):
    monkeypatch.setattr(finale_demos.config, "FINALE_DEMOS_DIR", dossier_demos / "n_existe_pas")
    assert finale_demos.lister_lignes_demo(chess.Board(FEN_SANS_PGN)) == []


def test_lister_une_ligne_valide(dossier_demos):
    _ecrire_pgn(dossier_demos, "mat.pgn", FEN_MAT, ["Qb8#"])
    lignes = finale_demos.lister_lignes_demo(chess.Board(FEN_MAT))
    assert len(lignes) == 1
    entree = lignes[0]
    assert entree["fichier"] == "mat.pgn"
    assert entree["titre"] == "mat.pgn"  # pas d'Event -> repli nom de fichier
    assert entree["nb_demi_coups"] == 1
    assert entree["valide"]
    assert entree["raison_invalide"] is None


def test_lister_titre_depuis_event(dossier_demos):
    _ecrire_pgn(dossier_demos, "mat.pgn", FEN_MAT, ["Qb8#"], event="Mat en 1 — test")
    lignes = finale_demos.lister_lignes_demo(chess.Board(FEN_MAT))
    assert lignes[0]["titre"] == "Mat en 1 — test"


def test_lister_plusieurs_lignes_valides_triees_par_fichier(dossier_demos):
    _ecrire_pgn(dossier_demos, "b_ligne.pgn", FEN_DEPART_DIVERGENCE, SAN_LIGNE_B, event="Ligne B (roi en c8)")
    _ecrire_pgn(dossier_demos, "a_ligne.pgn", FEN_DEPART_DIVERGENCE, SAN_LIGNE_A, event="Ligne A (roi en e8)")
    lignes = finale_demos.lister_lignes_demo(chess.Board(FEN_DEPART_DIVERGENCE))
    assert [l["fichier"] for l in lignes] == ["a_ligne.pgn", "b_ligne.pgn"]
    assert all(l["valide"] for l in lignes)
    assert [l["nb_demi_coups"] for l in lignes] == [4, 4]
    assert lignes[0]["titre"] == "Ligne A (roi en e8)"
    assert lignes[1]["titre"] == "Ligne B (roi en c8)"


def test_lister_ligne_invalide_signalee_a_part(dossier_demos):
    """Une ligne invalide apparaît avec valide=False et une raison, SANS
    empêcher les lignes valides d'apparaître."""
    _ecrire_pgn(dossier_demos, "a_valide.pgn", FEN_DEPART_DIVERGENCE, SAN_LIGNE_A)
    chemin_illegal = dossier_demos / "b_illegale.pgn"
    chemin_illegal.write_text(
        '[SetUp "1"]\n' f'[FEN "{FEN_DEPART_DIVERGENCE}"]\n' "\n1. Kc3 *\n", encoding="utf-8",
    )
    lignes = finale_demos.lister_lignes_demo(chess.Board(FEN_DEPART_DIVERGENCE))
    assert [l["fichier"] for l in lignes] == ["a_valide.pgn", "b_illegale.pgn"]
    valide, invalide = lignes
    assert valide["valide"]
    assert not invalide["valide"]
    assert invalide["nb_demi_coups"] is None
    assert invalide["raison_invalide"] is not None


# ── choisir_ligne_demo ──────────────────────────────────────────────────────

def test_choisir_ligne_demo_choix_valide():
    lignes = [{"fichier": "a.pgn", "valide": True}, {"fichier": "b.pgn", "valide": True}]
    choisie = finale_demos.choisir_ligne_demo(lignes, "b.pgn")
    assert choisie["fichier"] == "b.pgn"


def test_choisir_ligne_demo_nom_inconnu_repli_premiere():
    lignes = [{"fichier": "a.pgn", "valide": True}, {"fichier": "b.pgn", "valide": True}]
    choisie = finale_demos.choisir_ligne_demo(lignes, "inconnu.pgn")
    assert choisie["fichier"] == "a.pgn"


def test_choisir_ligne_demo_aucun_choix_repli_premiere():
    lignes = [{"fichier": "a.pgn", "valide": True}, {"fichier": "b.pgn", "valide": True}]
    assert finale_demos.choisir_ligne_demo(lignes, None)["fichier"] == "a.pgn"


def test_choisir_ligne_demo_tentative_de_chemin_repli_sans_erreur():
    """Un "nom" qui ressemble à un chemin fourni par le client ne doit
    jamais être traité comme tel — simple non-correspondance, repli
    silencieux, jamais d'exception."""
    lignes = [{"fichier": "a.pgn", "valide": True}]
    for tentative in ("../../etc/passwd", "/etc/passwd", "sous_dossier/a.pgn", ""):
        choisie = finale_demos.choisir_ligne_demo(lignes, tentative)
        assert choisie["fichier"] == "a.pgn"


def test_choisir_ligne_demo_ligne_invalide_jamais_retenue():
    """Choisir explicitement le nom d'une ligne INVALIDE ne doit jamais la
    retenir — repli sur la première VALIDE, comme une absence de choix."""
    lignes = [
        {"fichier": "a_valide.pgn", "valide": True},
        {"fichier": "b_invalide.pgn", "valide": False},
    ]
    choisie = finale_demos.choisir_ligne_demo(lignes, "b_invalide.pgn")
    assert choisie["fichier"] == "a_valide.pgn"


def test_choisir_ligne_demo_aucune_ligne_valide_renvoie_none():
    lignes = [{"fichier": "a_invalide.pgn", "valide": False}]
    assert finale_demos.choisir_ligne_demo(lignes, "a_invalide.pgn") is None
    assert finale_demos.choisir_ligne_demo([], None) is None

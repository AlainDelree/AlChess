"""
nicsoft/tests/test_issue550_puzzles_import.py — AlChess (issue #550)

Tests directs de nicsoft/modes/puzzles_perso/puzzles_import.py — règles de
lecture des en-têtes (Event/Site/FEN), contexte/indice/explication,
retrait du dernier coup adverse, type fautes/craintes, doublons, parties
refusées avec raison, sans jamais planter sur les autres. Chemin de données
isolé (config.MES_PUZZLES_PATH redirigé vers tmp_path) — importer_puzzles
écrit réellement dans la bibliothèque.
"""

import pytest

from nicsoft import config
from nicsoft.modes.puzzles_perso import mes_puzzles_data as d
from nicsoft.modes.puzzles_perso import puzzles_import as pi


@pytest.fixture(autouse=True)
def _mes_puzzles_path_isolee(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MES_PUZZLES_PATH", tmp_path / "mes_puzzles" / "mes_puzzles.json")


_FEN_APRES_3_CAVALIER = 'r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3'
_FEN_NOIRS_AU_TRAIT = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"


def _pgn_fautes(event="Punir une gaffe", site="https://lichess.org/abc123", extra_headers=""):
    return f'''
[Event "{event}"]
[Site "{site}"]
[Date "2026.01.01"]
[White "Alain"]
[Black "Dupont"]
[SetUp "1"]
[FEN "{_FEN_APRES_3_CAVALIER}"]
{extra_headers}
{{Dupont vient de jouer un coup faible. Indice : visez le pion e5.}} 3. Nxe5 {{tombe dans le panneau}} Nxe5 4. d4 *
'''


def test_analyse_fautes_contexte_indice_explication_lien():
    parties, tronque = pi.lister_parties_brutes(_pgn_fautes())
    assert len(parties) == 1 and tronque is False
    p = pi.analyser_partie(parties[0], 0, {"dupont"})
    assert p.valide
    assert p.titre == "Punir une gaffe"
    assert p.type_ == "fautes"
    assert p.camp_alain == "blancs"
    assert p.solution_sans == ["Nxe5", "Nxe5", "d4"]
    assert p.solution_uci == ["f3e5", "c6e5", "d2d4"]
    assert p.contexte == "Dupont vient de jouer un coup faible."
    assert p.indice == "visez le pion e5."
    assert p.explication == "tombe dans le panneau"
    assert p.lien == "https://lichess.org/abc123"


def test_lien_non_https_ignore():
    parties, _ = pi.lister_parties_brutes(_pgn_fautes(site="http://exemple.org"))
    p = pi.analyser_partie(parties[0], 0, {"dupont"})
    assert p.lien is None


def test_event_absent_devient_puzzle_n():
    pgn = _pgn_fautes().replace('[Event "Punir une gaffe"]\n', "")
    parties, _ = pi.lister_parties_brutes(pgn)
    p = pi.analyser_partie(parties[0], 3, {"dupont"})
    assert p.titre == "Puzzle 4"


def test_sans_position_de_depart_refusee():
    pgn = '''
[Event "Pas de FEN"]
[White "Alain"]
[Black "Dupont"]

1. e4 e5 *
'''
    parties, _ = pi.lister_parties_brutes(pgn)
    p = pi.analyser_partie(parties[0], 0, {"dupont"})
    assert not p.valide
    assert "position de départ" in p.erreur


def test_position_de_depart_illegale_refusee():
    pgn = '''
[Event "FEN illegale"]
[SetUp "1"]
[FEN "8/8/8/8/8/8/8/8 w - - 0 1"]

1. e4 *
'''
    parties, _ = pi.lister_parties_brutes(pgn)
    p = pi.analyser_partie(parties[0], 0, set())
    assert not p.valide
    assert "illégale" in p.erreur


def test_craintes_alain_joue_toujours_la_couleur_au_trait():
    # Issue #551 : Alain joue TOUJOURS la couleur au trait de la position de
    # départ, même pour un puzzle "craintes" (il joue à la place de
    # l'adversaire) — ici les Noirs (Dupont au trait). Le dernier coup
    # (Bb5, Blancs = l'« adversaire » dans cette fiction) n'est donc pas
    # celui d'Alain et doit être retiré.
    pgn = f'''
[Event "Ses coups a craindre"]
[White "Alain"]
[Black "Dupont"]
[SetUp "1"]
[FEN "{_FEN_NOIRS_AU_TRAIT}"]

1... e5 2. Nf3 Nc6 3. Bb5 *
'''
    parties, _ = pi.lister_parties_brutes(pgn)
    p = pi.analyser_partie(parties[0], 0, {"dupont"})
    assert p.valide
    assert p.type_ == "craintes"
    assert p.camp_alain == "noirs"
    assert p.solution_sans == ["e5", "Nf3", "Nc6"]


def test_craintes_garde_le_dernier_coup_quand_il_est_deja_celui_dalain():
    # Même position, solution plus courte se terminant déjà par un coup de
    # la couleur au trait (Noirs, Nc6) : rien à retirer.
    pgn = f'''
[Event "Ses coups a craindre"]
[White "Alain"]
[Black "Dupont"]
[SetUp "1"]
[FEN "{_FEN_NOIRS_AU_TRAIT}"]

1... e5 2. Nf3 Nc6 *
'''
    parties, _ = pi.lister_parties_brutes(pgn)
    p = pi.analyser_partie(parties[0], 0, {"dupont"})
    assert p.valide
    assert p.camp_alain == "noirs"
    assert p.solution_sans == ["e5", "Nf3", "Nc6"]


def test_craintes_un_seul_coup_accepte():
    # Issue #551 : un puzzle "craintes" d'un seul coup était refusé à tort
    # ("aucun coup de solution") — ce coup unique est toujours celui de la
    # couleur au trait, donc toujours celui d'Alain, jamais retiré.
    pgn = f'''
[Event "Ses coups a craindre"]
[White "Alain"]
[Black "Dupont"]
[SetUp "1"]
[FEN "{_FEN_NOIRS_AU_TRAIT}"]

1... e5 *
'''
    parties, _ = pi.lister_parties_brutes(pgn)
    p = pi.analyser_partie(parties[0], 0, {"dupont"})
    assert p.valide
    assert p.type_ == "craintes"
    assert p.camp_alain == "noirs"
    assert p.solution_sans == ["e5"]


def test_plusieurs_orthographes_de_ladversaire():
    pgn = _pgn_fautes().replace('[Black "Dupont"]', '[Black "M. Dupont-Martin"]')
    parties, _ = pi.lister_parties_brutes(pgn)
    noms_norm = {"m. dupont-martin", "dupont"}
    p = pi.analyser_partie(parties[0], 0, noms_norm)
    assert p.type_ == "fautes"


def test_coup_impossible_refuse_avec_raison():
    pgn = _pgn_fautes().replace("3. Nxe5", "3. Txe5")  # Tour inexistante en f3
    parties, _ = pi.lister_parties_brutes(pgn)
    p = pi.analyser_partie(parties[0], 0, {"dupont"})
    assert not p.valide
    assert "coup impossible" in p.erreur


# Note (issue #551) : l'ancien test ici (« un seul coup adverse refusé »)
# encodait le défaut corrigé ci-dessus (test_craintes_un_seul_coup_accepte) —
# depuis la correction, le premier coup de la solution est toujours celui de
# la couleur au trait (= camp_alain), donc toujours celui d'Alain : ce
# chemin d'erreur ("aucun coup de solution pour Alain") ne peut plus être
# atteint par analyser_partie (seul le dernier coup peut être retiré, et
# jamais en dessous d'un coup restant). Le garde-fou reste dans le code par
# prudence, sans qu'un test direct de ce chemin soit possible ici.


def test_fen_sans_setup_acceptee():
    # Issue #551 : une partie avec l'étiquette FEN mais sans SetUp était
    # refusée à tort comme « sans position de départ ».
    pgn = f'''
[Event "FEN sans SetUp"]
[White "Alain"]
[Black "Dupont"]
[FEN "{_FEN_APRES_3_CAVALIER}"]

3. Nxe5 Nxe5 4. d4 *
'''
    parties, _ = pi.lister_parties_brutes(pgn)
    p = pi.analyser_partie(parties[0], 0, {"dupont"})
    assert p.valide
    assert p.fen_depart == _FEN_APRES_3_CAVALIER


# ── importer_puzzles (orchestration complète, écrit dans la bibliothèque) ──

def test_importer_puzzles_ajoute_et_compte():
    resultat = pi.importer_puzzles(_pgn_fautes(), "Dupont", ["Dupont le Terrible"])
    assert resultat["ajoutes"] == [{"titre": "Punir une gaffe"}]
    assert resultat["ignores"] == []
    assert resultat["refuses"] == []
    entrees = d.lister()
    assert len(entrees) == 1
    assert entrees[0]["adversaire"] == "Dupont"
    assert entrees[0]["type"] == "fautes"


def test_importer_puzzles_ignore_doublon_meme_adversaire_meme_position():
    pi.importer_puzzles(_pgn_fautes(), "Dupont")
    resultat = pi.importer_puzzles(_pgn_fautes(event="Autre titre, même position"), "Dupont")
    assert resultat["ajoutes"] == []
    assert resultat["ignores"] == [{"titre": "Autre titre, même position"}]
    assert len(d.lister()) == 1


def test_importer_puzzles_meme_position_autre_adversaire_pas_un_doublon():
    pi.importer_puzzles(_pgn_fautes(), "Dupont")
    resultat = pi.importer_puzzles(_pgn_fautes(), "Martin")
    assert len(resultat["ajoutes"]) == 1
    assert len(d.lister()) == 2


def test_importer_puzzles_doublon_a_linterieur_du_meme_lot():
    texte = _pgn_fautes(event="Premier") + "\n" + _pgn_fautes(event="Second")
    resultat = pi.importer_puzzles(texte, "Dupont")
    assert len(resultat["ajoutes"]) == 1
    assert len(resultat["ignores"]) == 1
    assert len(d.lister()) == 1


def test_importer_puzzles_lot_mixte_ajoutes_et_refuses_sans_bloquer():
    bonne = _pgn_fautes(event="Bonne partie")
    sans_fen = '''
[Event "Sans position"]
[White "Alain"]
[Black "Dupont"]

1. e4 *
'''
    resultat = pi.importer_puzzles(bonne + "\n" + sans_fen, "Dupont")
    assert resultat["ajoutes"] == [{"titre": "Bonne partie"}]
    assert len(resultat["refuses"]) == 1
    assert resultat["refuses"][0]["titre"] == "Sans position"
    assert "position de départ" in resultat["refuses"][0]["raison"]


def test_importer_puzzles_sans_adversaire_refuse_tout():
    resultat = pi.importer_puzzles(_pgn_fautes(), "   ")
    assert resultat.get("adversaire_manquant") is True
    assert resultat["ajoutes"] == []
    assert d.lister() == []


def test_noms_joueurs():
    noms = pi.noms_joueurs(_pgn_fautes())
    assert noms == ["Alain", "Dupont"]

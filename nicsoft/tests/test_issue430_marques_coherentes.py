"""
nicsoft/tests/test_issue430_marques_coherentes.py — AlChess

Issue #430 : les marques ?!/?/?? de l'écran « Révision PGN » (rechargement
d'un PGN déjà annoté, parsePgn() dans app.js) pouvaient diverger du PGN
d'analyse téléchargé pour la même partie. Ni un décalage de profondeur ni
une analyse moteur différente — deux bugs côté client dans parsePgn() :

1. Le regex d'extraction des commentaires (accolades ouvrantes/fermantes)
   parcourait tout le texte PGN brut, y compris les commentaires des variantes RAV ajoutées
   par `_add_fautif_variations()` (nicsoft/engine/pgn_manager.py, jusqu'à 3
   variantes par coup fautif, chacune avec son propre « [%eval ...] ») —
   dès le premier coup fautif commenté, chaque commentaire suivant se
   retrouvait décalé par rapport à `history()` (chess.js), qui lui ignore
   correctement les variantes. Corrigé par `_stripPgnRavVariations()`.
2. Le texte de qualité était relu via des caractères "!"/"!!" (convention
   d'échecs classique), jamais utilisés par AlChess — qui n'écrit que
   "?!"/"?"/"??" (voir `qualiteSymbole()` dans app.js) — si bien qu'aucune
   gaffe/erreur réellement écrite par AlChess n'était reconnue par ce
   relu. Corrigé par `_qualiteDeltaFromCommentText()`.

Ce fichier couvre la garantie demandée (issue #430, point 4) côté moteur :
un coup identique au premier choix de la recherche n'est jamais marqué —
déjà garanti par `classifier_coup_winrate` (voir aussi
test_issue352_harmonisation_marques_fleches.py), vérifié ici au niveau
complet d'`analyser_partie()`. Les bugs 1 et 2 ci-dessus sont côté client
(app.js) — couverts par nicsoft/tests/e2e/test_issue430_review_marks_sync_e2e.py
(aucun vrai moteur, même procédé que #342/#345).
"""
import chess

from nicsoft.engine.engine_analysis import EngineAnalysisMixin


class _FakeAnalyser(EngineAnalysisMixin):
    """Même patron que test_issue352_harmonisation_marques_fleches.py::
    _FakeAnalyser — get_multipv() simulé (faux moteur, aucun Stockfish),
    evaluate_move()/analyser_partie() réels (non surchargés)."""

    def __init__(self, lines):
        self._analyse_active = True
        self._lines = lines

    def get_multipv(self, board, n=3, depth=18):
        return [dict(line) for line in self._lines]

    class _FakeLock:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    @property
    def _lock_eval(self):
        return self._FakeLock()

    @property
    def _engine_eval(self):
        return self  # juste pour que "if not self._engine_eval" soit faux


def test_coup_joue_egal_au_premier_choix_nest_jamais_marque():
    analyser = _FakeAnalyser(lines=[
        {"move": "e2e4", "cp": 30, "mate": None},
        {"move": "d2d4", "cp": 25, "mate": None},
    ])
    board = chess.Board()
    qualite, delta_cp, best = analyser.evaluate_move(board, chess.Move.from_uci("e2e4"), depth=18)
    assert qualite == "bon"
    assert delta_cp == 0
    assert best is None  # jamais une flèche "meilleur coup" vers soi-même


def test_analyser_partie_coup_egal_au_meilleur_choix_jamais_marque():
    # Le seul coup de la partie est, dans sa position, le premier choix du
    # moteur — il ne doit jamais être marqué, quelle que soit la façon dont
    # le résultat est ensuite consommé (marques écran, partie enregistrée,
    # PGN exporté — une seule et même analyse, issue #352/#430).
    analyser = _FakeAnalyser(lines=[
        {"move": "e2e4", "cp": 30, "mate": None},
        {"move": "g1f3", "cp": 10, "mate": None},
    ])
    resultats = analyser.analyser_partie(["e2e4"])
    assert resultats[0]["qualite"] == "bon"
    assert resultats[0]["best_move"] is None
    assert resultats[0]["delta_cp"] == 0

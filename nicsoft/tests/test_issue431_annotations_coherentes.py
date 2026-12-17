"""
nicsoft/tests/test_issue431_annotations_coherentes.py — AlChess

Issue #431, volet 2 : le symbole (✓/?!/?/??) et le nombre "Ncp" écrits dans
le commentaire de chaque coup du PGN d'analyse pouvaient se contredire,
constaté sur la partie Lichess du 17/12 (o0C24Rra) :

  (a) « 32...Qf5 ✓ 2700cp » — un coup noté bon avec une perte affichée de
      27 pions. Cause : `classifier_coup_winrate` (move_quality.py) classe
      en chances de gain, pas en centipions bruts — quand les deux
      évaluations comparées sont déjà loin dans la zone plate de la courbe
      (position déjà gagnée ou déjà perdue "à coup sûr"), un grand écart de
      centipions bruts correspond à une perte de chances de gain minime,
      donc "bon". Comportement VOULU, gardé tel quel (move_quality.py
      inchangé) — seul le texte doit désormais le dire explicitement
      ("position déjà décidée") plutôt que d'afficher un nombre qui
      suggère à tort une grosse perte.
  (b) « 34.Kd1 ?? 0cp » / « 35.Ng5 ?? 0cp » — des coups notés très mauvais
      avec 0cp de perte affichée : ils font perdre un mat forcé que la
      position avait avant le coup (`perd_mat_force` dans
      classifier_coup_winrate). `_delta_cp_affichage` pouvait rendre un
      delta proche de 0 (l'évaluation du coup joué, à profondeur limitée,
      restant parfois aussi favorable en apparence que l'équivalent du mat
      perdu). Corrigé : `_evaluate_move_full` détecte ce cas (`mate_lost`)
      et fixe `delta_cp` à la valeur conventionnelle `_MATE_CP_AFFICHAGE`
      (jamais calculée par soustraction) ; le texte écrit "mat perdu".
  (c) Un mat très lointain ne doit jamais produire un nombre démesuré —
      conséquence directe de (b) : `delta_cp` est désormais une valeur FIXE
      (`_MATE_CP_AFFICHAGE`) dans ce cas, jamais dérivée de la distance du
      mat perdu.

Aucun vrai moteur ni réseau — évaluations simulées, même procédé que
test_issue352_harmonisation_marques_fleches.py/test_issue430_marques_
coherentes.py. Le format [%eval]/[%clk] n'est pas touché par cette issue
(couvert par les tests existants #421/#424/#426, non modifiés).
"""
import re
from pathlib import Path

import chess

from nicsoft.engine.engine_analysis import EngineAnalysisMixin, _MATE_CP_AFFICHAGE
from nicsoft.engine.move_quality import REVIEW_PASS2_SEUIL_CP

REPO_ROOT = Path(__file__).resolve().parents[2]
APP_JS = REPO_ROOT / "nicsoft" / "web" / "static" / "app.js"


class _FakeAnalyser(EngineAnalysisMixin):
    """Même patron que test_issue352_harmonisation_marques_fleches.py/
    test_issue430_marques_coherentes.py::_FakeAnalyser — get_multipv()
    simulé, evaluate_move()/_evaluate_move_full() réels (non surchargés)."""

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


# ── (b)/(c) : mat forcé perdu — jamais "0cp", toujours une valeur bornée ───

def test_mat_force_perdu_delta_cp_vaut_la_valeur_conventionnelle_bornee():
    # Mat en 3 pour le joueur avant le coup (best_mate=3) ; le coup joué ne
    # garde pas ce mat — l'évaluation du coup joué (+950, très favorable en
    # apparence) est volontairement proche de l'équivalent brut du mat
    # (1000-3=997) pour reproduire le calcul générique qui rendait un delta
    # quasi nul avant correction.
    analyser = _FakeAnalyser(lines=[{"move": "d1g4", "cp": None, "mate": 3}])
    board = chess.Board()
    move = chess.Move.from_uci("e1d1")  # hors des lignes -> recherche root_moves

    class _Pov:
        def is_mate(self_inner):
            return False

        def score(self_inner):
            return 950

    def _analyse(board, limit, root_moves=None, info=None):
        class _ScoreObj:
            def pov(self_inner, color):
                return _Pov()
        return {"score": _ScoreObj()}
    analyser.analyse = _analyse

    qualite, delta_cp, best, played_cp, played_mate, lines, mate_lost = analyser._evaluate_move_full(
        board, move, depth=18,
    )
    assert qualite == "blunder"
    assert mate_lost is True
    assert delta_cp == _MATE_CP_AFFICHAGE  # jamais proche de 0, jamais "démesuré"


def test_mat_force_garde_nest_jamais_mate_lost():
    # Mat gardé (plus lent) : "bon", jamais mate_lost (pas de texte
    # "mat perdu" pour un coup qui ne perd rien).
    analyser = _FakeAnalyser(lines=[{"move": "d1g4", "cp": None, "mate": 7}])
    board = chess.Board()
    move = chess.Move.from_uci("d1g4")
    qualite, delta_cp, best, played_cp, played_mate, lines, mate_lost = analyser._evaluate_move_full(
        board, move, depth=18,
    )
    assert qualite == "bon"
    assert mate_lost is False


def test_mat_tres_lointain_perdu_reste_borne_jamais_demesure():
    # Mat en 60 (très lointain) perdu — un calcul par soustraction
    # d'équivalents de mat pourrait produire un nombre très grand ou mal
    # signé selon la distance ; la valeur conventionnelle ne dépend JAMAIS
    # de cette distance.
    analyser = _FakeAnalyser(lines=[{"move": "d1g4", "cp": None, "mate": 60}])
    board = chess.Board()
    move = chess.Move.from_uci("e1d1")

    def _analyse(board, limit, root_moves=None, info=None):
        class _Pov:
            def is_mate(self_inner):
                return False

            def score(self_inner):
                return 0

        class _ScoreObj:
            def pov(self_inner, color):
                return _Pov()
        return {"score": _ScoreObj()}
    analyser.analyse = _analyse

    qualite, delta_cp, best, played_cp, played_mate, lines, mate_lost = analyser._evaluate_move_full(
        board, move, depth=18,
    )
    assert mate_lost is True
    assert delta_cp == _MATE_CP_AFFICHAGE
    assert delta_cp < 10_000  # jamais un nombre qui "ressemblerait à un bug"


def test_analyser_partie_coup_mat_perdu_porte_mate_lost():
    analyser = _FakeAnalyser(lines=[{"move": "d1g4", "cp": None, "mate": 2}])
    resultats = analyser.analyser_partie(["e1d1"])
    assert resultats[0]["qualite"] == "blunder"
    assert resultats[0]["mate_lost"] is True
    assert resultats[0]["delta_cp"] == _MATE_CP_AFFICHAGE


def test_analyser_partie_coup_non_evaluable_porte_mate_lost_false():
    # Coup UCI invalide -> branche d'exception (classé "bon" par défaut,
    # voir analyser_partie) : mate_lost doit être présent et faux, jamais
    # absent (sinon server.py::res.get("mate_lost", False) masquerait un
    # champ manquant plutôt qu'une vraie valeur).
    analyser = _FakeAnalyser(lines=[])
    resultats = analyser.analyser_partie(["zz00"])
    assert resultats[0]["mate_lost"] is False


# ── (a) : "bon" avec un grand écart cp seulement par saturation ────────────
# Purement mathématique (move_quality.py inchangé) : si un coup garde la
# classification "bon" malgré un delta_cp affiché >= REVIEW_PASS2_SEUIL_CP
# (sans mat impliqué), c'est que les deux évaluations comparées sont déjà
# dans la zone plate de la courbe de chances de gain — jamais une
# coïncidence près de l'équilibre (un écart de 100cp y dépasserait déjà
# largement ECART_BON=0.05, voir move_quality.py). C'est cette implication
# qu'utilise qualiteAnnotation() (app.js) pour écrire "position déjà
# décidée" à partir de (qualite, delta_cp) seuls, sans champ supplémentaire.

def test_grand_ecart_cp_reste_bon_seulement_en_position_deja_decidee():
    # Deux évaluations très favorables (saturées), écart brut de 2700cp :
    # perte en chances de gain négligeable -> "bon", delta_cp affiché
    # pourtant bien au-dessus du seuil REVIEW_PASS2_SEUIL_CP.
    analyser = _FakeAnalyser(lines=[
        {"move": "d1g4", "cp": 4200, "mate": None},
        {"move": "e1d1", "cp": 1500, "mate": None},
    ])
    board = chess.Board()
    qualite, delta_cp, best, played_cp, played_mate, lines, mate_lost = analyser._evaluate_move_full(
        board, chess.Move.from_uci("e1d1"), depth=18,
    )
    assert qualite == "bon"
    assert mate_lost is False
    assert delta_cp == 2700
    assert delta_cp >= REVIEW_PASS2_SEUIL_CP


def test_ecart_cp_notable_pres_de_l_equilibre_nest_jamais_bon():
    # Contre-épreuve : un écart de 100cp près de l'équilibre (positions
    # équilibrées, PAS déjà décidées) dépasse déjà ECART_BON -> jamais
    # "bon" — la règle "bon + grand delta => déjà décidée" n'a donc pas de
    # faux positif près de l'équilibre.
    analyser = _FakeAnalyser(lines=[
        {"move": "d1g4", "cp": 50, "mate": None},
        {"move": "e1d1", "cp": -50, "mate": None},
    ])
    board = chess.Board()
    qualite, delta_cp, best, played_cp, played_mate, lines, mate_lost = analyser._evaluate_move_full(
        board, chess.Move.from_uci("e1d1"), depth=18,
    )
    assert qualite != "bon"


# ── Garde anti-dérive : seuil miroir côté app.js ───────────────────────────

def test_appjs_seuil_miroir_coherent_avec_review_pass2_seuil_cp():
    """app.js précalcule _REVIEW_PASS2_SEUIL_CP (pour écrire "position déjà
    décidée" sans aller-retour serveur) — doit toujours valoir
    move_quality.REVIEW_PASS2_SEUIL_CP, seule source de vérité."""
    js = APP_JS.read_text(encoding="utf-8")
    m = re.search(r"_REVIEW_PASS2_SEUIL_CP\s*=\s*(\d+)\s*;", js)
    assert m, "constante _REVIEW_PASS2_SEUIL_CP introuvable dans app.js"
    assert int(m.group(1)) == REVIEW_PASS2_SEUIL_CP

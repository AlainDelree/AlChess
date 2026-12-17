"""
nicsoft/tests/e2e/test_issue431_annotations_coherentes_e2e.py — AlChess

Issue #431, volet 2, côté navigateur : `qualiteAnnotation()` (app.js) doit
écrire un texte de qualité qui ne se contredit jamais — jamais "✓ 2700cp"
(coup noté bon avec une perte affichée de 27 pions) ni "?? 0cp" (coup noté
très mauvais sans perte affichée), les deux incohérences réellement
observées sur la partie Lichess o0C24Rra du 17/12. Voir
nicsoft/tests/test_issue431_annotations_coherentes.py pour la partie
moteur/Python (move_quality.py, engine_analysis.py).

Contrainte de compatibilité #430 : au rechargement d'un PGN déjà annoté
avec la nouvelle présentation ("mat perdu"/"position déjà décidée"),
`_qualiteDeltaFromCommentText()` doit continuer à reconnaître le nombre
"Ncp" juste après le symbole (le texte ajouté par #431 vient toujours
APRÈS, jamais entre le symbole et le nombre) — sinon chaque partie rouverte
serait réanalysée en entier. Même procédé que
test_issue430_review_marks_sync_e2e.py : aucun vrai moteur, serveur de test
lancé avec ALCHESS_SKIP_AUTO_ANALYSE=1 (conftest.py).
"""
import pytest

pytestmark = pytest.mark.slow


def _charger_pgn_colle(page, pgn):
    page.locator("button.menu-btn-analyse").click()
    page.wait_for_selector("#panel-gameover", state="visible", timeout=5000)
    page.locator("#panel-gameover button[data-action=\"toggle_coller_pgn\"]").click()
    page.locator("#coller-pgn-input").fill(pgn)
    page.locator("button[data-action=\"charger_pgn_colle\"]").click()
    page.wait_for_selector("#btn-review-prev:not([disabled])", timeout=5000)


def _retour_menu(page):
    page.locator("#panel-gameover button[data-action=\"back_menu\"]").click()
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


# ── 1. qualiteAnnotation() écrit un texte jamais contradictoire ────────────

def test_qualite_annotation_mat_perdu_jamais_0cp(at_menu):
    texte = at_menu.evaluate("() => qualiteAnnotation('blunder', 1000, true)")
    assert texte == "?? 1000cp, mat perdu"
    # Incident réel (o0C24Rra, 17/12) : le texte buggé était exactement
    # "?? 0cp" — jamais cette chaîne précise, même si "...1000cp..." contient
    # la sous-chaîne "0cp".
    assert texte != "?? 0cp"


def test_qualite_annotation_position_deja_decidee_explicite(at_menu):
    texte = at_menu.evaluate("() => qualiteAnnotation('bon', 2700, false)")
    assert texte == "✓ 2700cp, position déjà décidée"


def test_qualite_annotation_cas_normal_inchange(at_menu):
    # Non-régression : un coup ordinaire (pas de mat perdu, pas une grosse
    # perte malgré "bon") garde exactement l'ancien format "symbole Ncp".
    assert at_menu.evaluate("() => qualiteAnnotation('imprecision', 60)") == "?! 60cp"
    assert at_menu.evaluate("() => qualiteAnnotation('bon', 0)") == "✓ 0cp"
    assert at_menu.evaluate("() => qualiteAnnotation('blunder', 500, false)") == "?? 500cp"


# ── 2. PGN déjà annoté avec la nouvelle présentation : jamais réanalysé ────
# Partie avec un mat perdu (2. Qh5?? mat perdu) ET une grosse perte "bon"
# (position déjà décidée) parmi des coups normalement annotés — reproduit
# les deux incohérences de l'incident, désormais rendues explicites.

_PGN_MAT_PERDU_ET_GROSSE_PERTE = (
    "1. e4 { ✓ 0cp } e5 { ✓ 0cp } "
    "2. Qh5 { ?? 1000cp, mat perdu } Nc6 { ✓ 2700cp, position déjà décidée } "
    "3. Bc4 { ✓ 0cp } g6 { ✓ 0cp }"
)


def test_pgn_avec_mat_perdu_et_grosse_perte_nest_pas_reanalyse(at_menu):
    _charger_pgn_colle(at_menu, _PGN_MAT_PERDU_ET_GROSSE_PERTE)

    assert at_menu.evaluate("() => _isAnalysed") is True
    assert at_menu.evaluate("() => _analyseActive") is False

    qualites = at_menu.evaluate("() => reviewMoves.map(m => m.qualite)")
    # [e4, e5, Qh5, Nc6, Bc4, g6]
    assert qualites == ["bon", "bon", "blunder", "bon", "bon", "bon"]

    deltas = at_menu.evaluate("() => reviewMoves.map(m => m.delta_cp)")
    assert deltas == [0, 0, 1000, 2700, 0, 0]

    _retour_menu(at_menu)


# ── 3. [%eval]/[%clk] restent inchangés par la nouvelle présentation ──────

_PGN_AVEC_EVAL_CLK_ET_MAT_PERDU = (
    "1. e4 { [%eval 0.20] [%clk 0:14:58] ✓ 0cp } "
    "e5 { [%eval 0.15] [%clk 0:14:50] ✓ 0cp } "
    "2. Qh5 { [%eval -9.80] [%clk 0:14:30] ?? 1000cp, mat perdu } "
    "Nc6 { [%eval 0.10] [%clk 0:14:40] ✓ 0cp }"
)


def test_eval_et_clk_non_affectes_par_le_texte_mat_perdu(at_menu):
    _charger_pgn_colle(at_menu, _PGN_AVEC_EVAL_CLK_ET_MAT_PERDU)

    assert at_menu.evaluate("() => _isAnalysed") is True
    assert at_menu.evaluate("() => _analyseActive") is False

    evals = at_menu.evaluate("() => reviewMoves.map(m => m.eval_cp)")
    assert evals == [20, 15, -980, 10]
    clks = at_menu.evaluate("() => reviewMoves.map(m => m.clk)")
    assert clks == ["0:14:58", "0:14:50", "0:14:30", "0:14:40"]

    _retour_menu(at_menu)

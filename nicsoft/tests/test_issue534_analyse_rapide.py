"""
nicsoft/tests/test_issue534_analyse_rapide.py — AlChess

Issue #534 : la passe 1 automatique de l'écran d'analyse (lancée d'office
au chargement, voir server.py::on_analyser_pgn) revient à profondeur 12
(au lieu de 18, relevée par #423) — trop lente/coûteuse en automatique.
L'approfondissement par bouton (#533, REVIEW_DEPTH_PASS2) n'est pas
concerné : toujours profondeur 22. Les flèches et la barre d'évaluation
(review_multipv.py::DEPTH = REVIEW_DEPTH) suivent la même profondeur que
les marques, sans changement de code nécessaire (règle #352, une seule
constante partagée).

Deuxième point : avant #533, le navigateur cessait de demander
l'annulation ("annuler_analyse_pgn") une fois la passe 1 terminée, même
si un approfondissement restait actif — voir app_review.js. Ce module
prouve, par analyse statique du source JS actuel (aucun navigateur), que
la fonction qui annule l'analyse en cours teste bien les deux indicateurs
(`_analyseActive` ET `_approfondirActive`), donc demande toujours
l'annulation pendant un approfondissement même si la passe 1 est déjà
terminée. Le fait que le serveur arrête alors réellement le calcul est
déjà couvert par test_issue423_server_approfondissement.py::
test_annulation_pendant_approfondissement_pas_de_terminee (passe 2) et
test_issue342_auto_analyse.py::test_annulation_arrete_avant_la_fin_et_ferme_le_moteur
(passe 1).
"""
import re

from nicsoft.engine.move_quality import REVIEW_DEPTH, REVIEW_DEPTH_PASS2
from nicsoft.engine.review_multipv import DEPTH as REVIEW_MULTIPV_DEPTH
from nicsoft.tests.js_source import app_scripts_text


def test_review_depth_est_revenue_a_12():
    assert REVIEW_DEPTH == 12


def test_approfondissement_toujours_a_22_inchange():
    assert REVIEW_DEPTH_PASS2 == 22


def test_fleches_et_barre_eval_suivent_la_meme_profondeur_que_les_marques():
    # Règle #352 : une seule constante partagée, jamais un réglage séparé.
    assert REVIEW_MULTIPV_DEPTH == REVIEW_DEPTH


_ANNULER_FN_RE = re.compile(
    r"function _reviewAnnulerAnalyseEnCours\(\)\s*\{(.*?)\n\}",
    re.DOTALL,
)


def _corps_annuler_analyse_en_cours() -> str:
    texte = app_scripts_text()
    m = _ANNULER_FN_RE.search(texte)
    assert m, "_reviewAnnulerAnalyseEnCours() introuvable dans le JS de l'application"
    return m.group(1)


def test_annulation_demandee_meme_apres_fin_passe1_si_approfondissement_actif():
    """La ligne qui émet "annuler_analyse_pgn" doit tester `_approfondirActive`
    en plus de `_analyseActive` — sinon, une fois la passe 1 terminée
    (`_analyseActive` repassé à false par le handler "analyse_terminee"),
    quitter l'écran pendant l'approfondissement (passe 2 encore active) ne
    demanderait plus jamais l'annulation au serveur (régression d'avant
    #533)."""
    corps = _corps_annuler_analyse_en_cours()
    emit_match = re.search(
        r'if\s*\(([^)]*)\)\s*socket\.emit\(\s*"annuler_analyse_pgn"', corps
    )
    assert emit_match, "emit(\"annuler_analyse_pgn\") introuvable dans _reviewAnnulerAnalyseEnCours()"
    condition = emit_match.group(1)
    assert "_analyseActive" in condition
    assert "_approfondirActive" in condition

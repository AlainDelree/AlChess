"""
nicsoft/tests/e2e/test_issue448_points_faibles_condense_e2e.py — AlChess

Issue #448, point 1 : l'écran « Mes points faibles » affiche désormais UNE
entrée compacte PAR LIGNE (réussites/essais + ses 5 erreurs les plus
fréquentes), regroupée par groupe d'ouverture — plus une grande carte par
POSITION ratée comme avant (issue #442), illisible après des dizaines de
Drills. Chaque erreur se déplie au clic pour montrer une miniature de la
position (`_exMiniBoardSvg`, réutilisée telle quelle).

Rendu testé directement via `exRenderBilan(data)` avec des données
FACTICES — jamais via un aller-retour socket réel vers `exercice_bilan_get`
(qui toucherait, même isolé, la vraie copie de mes_lignes.json de l'écran
de test e2e) : voir conftest.py, _REAL_DATA_ITEMS_A_COPIER. Écran purement
client (`screen-ex-weakpoints`, jamais piloté par app_state) : atteint
directement depuis le menu. État de base (écran fermé) restauré en fin de
test.
"""
import pytest

pytestmark = pytest.mark.slow

_DATA_UNE_LIGNE_RATEE_UNE_PARFAITE = {
    "reset_at": None,
    "groups": [
        {
            "nom": "Slave 3.cxd5",
            "line_keys": ["ratee.pgn", "parfaite.pgn"],
            "played": 4, "flawless": 2, "avg_duration_sec": 42.0, "last_played": None,
            "lines": [
                {
                    "source": "ratee.pgn", "label": "1.d4 d5 2.c4 c6 3.cxd5 cxd5",
                    "played": 3, "flawless": 1,
                    "top_errors": [
                        {"move_no": "3.", "expected_san": "cxd5", "wrong_san": "Nf3", "count": 2,
                         "fen": "rnbqkbnr/pp2pppp/2p5/3p4/2PP4/8/PP2PPPP/RNBQKBNR w KQkq - 0 3",
                         "path_uci": ["d2d4", "d7d5", "c2c4"]},
                        {"move_no": "3...", "expected_san": "cxd5", "wrong_san": "Nf6", "count": 1,
                         "fen": "rnbqkbnr/pp2pppp/2p5/3P4/3P4/8/PP2PPPP/RNBQKBNR b KQkq - 0 3",
                         "path_uci": ["d2d4", "d7d5", "c2c4", "c4d5"]},
                    ],
                },
                {
                    "source": "parfaite.pgn", "label": "Ligne secondaire",
                    "played": 1, "flawless": 1, "top_errors": [],
                },
            ],
        },
    ],
    "clipboard_text": "Bilan AlChess — Exercices d'ouverture\n...",
}

_DATA_AUCUN_GROUPE = {"reset_at": None, "groups": [], "clipboard_text": "..."}


def _montrer_points_faibles(page, data):
    page.evaluate(
        """(data) => {
            document.getElementById('screen-ex-weakpoints').style.display = 'flex';
            exRenderBilan(data);
        }""",
        data,
    )


def _fermer_points_faibles(page):
    page.evaluate("() => document.getElementById('screen-ex-weakpoints').style.display = 'none'")


@pytest.fixture
def wp_state(at_menu):
    # Locale forcée en français — assertions ci-dessous comparées au texte
    # littéral fr.json, même motif que test_issue393_point2_*_e2e.py (page
    # partagée avec les autres fichiers e2e, locale restaurée en sortie).
    page = at_menu
    page.evaluate("() => i18n.load('fr')")
    yield page
    _fermer_points_faibles(page)
    page.evaluate("() => i18n.load('fr')")


def test_une_entree_compacte_par_ligne_triee_de_la_plus_ratee(wp_state):
    page = wp_state
    _montrer_points_faibles(page, _DATA_UNE_LIGNE_RATEE_UNE_PARFAITE)

    groups_html = page.locator("#ex-wp-groups").inner_html()
    pos_ratee = groups_html.find("1.d4 d5 2.c4 c6 3.cxd5 cxd5")
    pos_parfaite = groups_html.find("Ligne secondaire")
    assert pos_ratee != -1
    assert pos_parfaite != -1
    # La ligne la plus ratée (2 erreurs recensées) apparaît avant la ligne
    # parfaite (0 erreur) — tri plus ratée → moins ratée (issue #448).
    assert pos_ratee < pos_parfaite

    texte = page.locator("#ex-wp-groups").inner_text()
    attendu_stats = page.evaluate("() => t('exercices.ligne.stats', {flawless: 1, played: 3})")
    assert attendu_stats in texte  # réussites/essais, dans la locale active de la page
    attendu_aucune_erreur = page.evaluate("() => t('exercices.ligne.aucune_erreur')")
    assert attendu_aucune_erreur in texte


def test_pas_une_carte_par_position_mais_une_par_ligne(wp_state):
    """Les 2 erreurs de la ligne ratée (positions différentes) ne forment
    pas deux cartes séparées comme avant #448 : une seule entrée pour la
    ligne, avec ses erreurs listées dessous en texte court."""
    page = wp_state
    _montrer_points_faibles(page, _DATA_UNE_LIGNE_RATEE_UNE_PARFAITE)
    lignes_entries = page.locator("#ex-wp-groups div").filter(has_text="1.d4 d5 2.c4 c6 3.cxd5 cxd5")
    assert lignes_entries.count() >= 1
    err_rows = page.locator(".ex-wp-err-row")
    assert err_rows.count() == 2  # les 2 erreurs de la ligne ratée, pas plus


def test_erreur_depliee_montre_une_miniature_puis_se_replie(wp_state):
    page = wp_state
    _montrer_points_faibles(page, _DATA_UNE_LIGNE_RATEE_UNE_PARFAITE)

    err_row = page.locator(".ex-wp-err-row").first
    assert page.locator(".ex-wp-err-board").count() == 0

    err_row.click()
    board = page.locator(".ex-wp-err-board").first
    assert board.locator("svg").count() == 1
    assert board.is_visible()

    err_row.click()
    assert board.is_hidden()


def test_aucune_ligne_terminee_message_clair(wp_state):
    page = wp_state
    _montrer_points_faibles(page, _DATA_AUCUN_GROUPE)
    attendu = page.evaluate("() => t('exercices.points_faibles.aucune_ligne')")
    assert attendu == "Aucune ligne terminée sur cette période."
    assert page.locator("#ex-wp-groups").inner_text().strip() == attendu

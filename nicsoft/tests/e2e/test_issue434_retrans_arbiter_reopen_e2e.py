"""
nicsoft/tests/e2e/test_issue434_retrans_arbiter_reopen_e2e.py — AlChess

Issue #434, point 2 : les minutes ajoutées par un arbitre, sur un coup
donné et pour le joueur concerné, sont notées dans le commentaire du coup
en texte lisible SANS AUCUNE PARENTHÈSE (le PGN n'a pas d'étiquette
standard pour ça) — voir format_arbiter_note() (nicsoft/modes/
retranscription/retranscription.py) et _extractArbiterNoteText() (app.js).

Contrainte explicite de l'issue : ce nouveau morceau de commentaire doit
rester reconnu par _qualiteDeltaFromCommentText() (app.js) — rouvrir une
partie déjà analysée ET annotée par un arbitre ne doit JAMAIS déclencher
de réanalyse complète (~10 min avec un vrai moteur), et la relecture ne
doit pas prendre ce texte pour une variante PGN/RAV (pas de parenthèses).
Même procédé que test_issue431_annotations_coherentes_e2e.py : aucun vrai
moteur, serveur de test lancé avec ALCHESS_SKIP_AUTO_ANALYSE=1
(nicsoft/tests/e2e/conftest.py).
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


# ── 1. Extraction/formatage du texte, en isolation ─────────────────────────

def test_extract_arbiter_note_text_reconnait_le_format_exact(at_menu):
    assert at_menu.evaluate(
        "() => _extractArbiterNoteText('Arbitre +5 min Noirs')"
    ) == "Arbitre +5 min Noirs"
    assert at_menu.evaluate(
        "() => _extractArbiterNoteText('✓ 0cp Arbitre +12 min Blancs')"
    ) == "Arbitre +12 min Blancs"


def test_extract_arbiter_note_text_absente_renvoie_null(at_menu):
    assert at_menu.evaluate("() => _extractArbiterNoteText('✓ 0cp')") is None


def test_qualite_delta_toujours_lu_malgre_la_note_arbitre(at_menu):
    # La note arbitre vient toujours APRÈS le texte de qualité (comme pour
    # "mat perdu"/"position déjà décidée", issue #431) — jamais entre le
    # symbole et le nombre.
    res = at_menu.evaluate(
        "() => _qualiteDeltaFromCommentText('✓ 0cp Arbitre +5 min Noirs')"
    )
    assert res == {"qualite": "bon", "delta_cp": 0}
    res2 = at_menu.evaluate(
        "() => _qualiteDeltaFromCommentText('?? 300cp Arbitre +2 min Blancs')"
    )
    assert res2 == {"qualite": "blunder", "delta_cp": 300}


def test_build_move_comment_reinjecte_la_note_arbitre(at_menu):
    # _buildMoveComment() (utilisé par sauvegarderNicLink()) doit
    # réinjecter la note arbitre déjà lue sur le coup, pour qu'un
    # réexport ne la perde jamais.
    comment = at_menu.evaluate(
        """() => _buildMoveComment({
          eval_cp: 20, eval_mate: null, clk: '0:14:58',
          qualite: 'bon', delta_cp: 0,
          arbiter_text: 'Arbitre +5 min Noirs',
        })"""
    )
    assert comment == "{ [%eval 0.20] [%clk 0:14:58] ✓ 0cp Arbitre +5 min Noirs }"
    assert "(" not in comment and ")" not in comment


# ── 2. PGN déjà analysé ET annoté par un arbitre : jamais réanalysé ────────

_PGN_ANALYSE_ET_NOTE_ARBITRE = (
    "1. e4 { ✓ 0cp } e5 { ✓ 0cp Arbitre +5 min Noirs } "
    "2. Bc4 { ✓ 0cp } Nc6 { ✓ 0cp } "
    "3. Qh5 { ?? 1000cp Arbitre +2 min Blancs } Nf6 { ✓ 0cp }"
)


def test_pgn_analyse_et_arbitre_nest_pas_reanalyse(at_menu):
    _charger_pgn_colle(at_menu, _PGN_ANALYSE_ET_NOTE_ARBITRE)

    # Condition centrale de l'issue : déjà analysé -> pas de relance.
    assert at_menu.evaluate("() => _isAnalysed") is True
    assert at_menu.evaluate("() => _analyseActive") is False

    qualites = at_menu.evaluate("() => reviewMoves.map(m => m.qualite)")
    assert qualites == ["bon", "bon", "bon", "bon", "blunder", "bon"]
    deltas = at_menu.evaluate("() => reviewMoves.map(m => m.delta_cp)")
    assert deltas == [0, 0, 0, 0, 1000, 0]

    # La note arbitre n'est ni prise pour une variante RAV (elle n'a pas
    # été effacée) ni mélangée aux coups suivants (uniquement sur les deux
    # coups réellement annotés).
    notes = at_menu.evaluate("() => reviewMoves.map(m => m.arbiter_text)")
    assert notes == [
        None, "Arbitre +5 min Noirs", None, None, "Arbitre +2 min Blancs", None,
    ]

    _retour_menu(at_menu)

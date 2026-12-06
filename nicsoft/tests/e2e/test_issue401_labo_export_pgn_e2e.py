"""
nicsoft/tests/e2e/test_issue401_labo_export_pgn_e2e.py — AlChess

Issue #401, point 3 : export en PGN de la série de coups jouée au
laboratoire. Lance une vraie session labo virtuelle (pas de simulation
socket, même procédé que le test de garde-fou serveur dans
test_issue400_laboratoire_flip_et_virtuel_verrouille_e2e.py — moteur
Stockfish réellement inclus, ALCHESS_SKIP_BOARD=1).

Combine les points 1 et 3 : compose une finale Dame et Roi contre Dame
avec l'éditeur de position, les Noirs (moteur) au trait, puis laisse le
moteur jouer un coup (Auto) avant d'exporter — scénario de vérification
manuelle demandé par l'issue.
"""
import pytest

pytestmark = pytest.mark.slow


def _retour_menu(page):
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)
    # Même latence de fermeture de session labo réelle (moteur inclus) que
    # test_issue400_..._e2e.py::test_labo_lance_sans_echiquier_virtual_false_ne_bloque_jamais
    # — évite qu'un second "app_state" tardif ne perturbe le test suivant.
    page.wait_for_timeout(2000)


def test_compose_finale_jouer_puis_exporter_pgn(at_menu):
    page = at_menu
    page.evaluate("() => sendAction({type: 'mode', value: 'labo'})")
    page.wait_for_selector("#screen-labo", state="visible", timeout=15000)
    page.wait_for_function(
        "() => document.getElementById('labo-engine-label').textContent.length > 0",
        timeout=15000,
    )

    # Bouton d'export désactivé tant qu'aucun coup n'a été joué.
    assert page.evaluate("() => document.getElementById('labo-btn-export-pgn').disabled") is True

    # Point 1 : composer Dame et Roi (Blancs) contre Dame (Noirs), Noirs
    # au trait — le moteur (camp Noir par défaut) pourra jouer tout seul.
    # Toggle idempotent (ne bascule que si fermée) : page/session partagée
    # entre tests e2e, un test précédent peut l'avoir laissée ouverte
    # (issue #401).
    page.evaluate(
        "() => { const sec = document.getElementById('labo-sec-pos'); "
        "if (sec.style.display === 'none') laboToggleSection('labo-sec-pos'); }"
    )
    page.click("[data-action='labo_open_editor']")
    page.wait_for_selector("#pe-overlay.open", timeout=5000)
    page.evaluate("() => peLoadPreset('dame_roi_vs_dame')")
    page.click("[data-action='pe_set_turn'][data-turn='b']")
    page.click("[data-action='pe_apply']")
    page.wait_for_function(
        "() => !document.getElementById('pe-overlay').classList.contains('open')",
        timeout=5000,
    )

    expected_start_fen = "4k3/8/8/3q4/8/8/3Q4/4K3 b - - 0 1"
    page.wait_for_function(
        "(fen) => document.getElementById('labo-turn-info') !== null", timeout=5000,
    )

    # Laisser le moteur jouer un coup (camp Noir, par défaut).
    page.evaluate("() => sendAction({type: 'engine_auto', value: true})")
    page.wait_for_function(
        "() => !document.getElementById('labo-btn-export-pgn').disabled",
        timeout=15000,
    )
    page.evaluate("() => sendAction({type: 'engine_auto', value: false})")

    # Point 3 : exporter — SetUp/FEN de la position composée, résultat.
    page.click("[data-action='labo_open_export']")
    page.wait_for_selector("#labo-export-overlay.open", timeout=5000)
    page.fill("#labo-export-title", "Dame et Roi contre Dame")
    page.evaluate("() => _laboRequestExportPreview()")
    page.wait_for_function("() => _laboExportPgn.length > 0", timeout=5000)

    pgn = page.evaluate("() => _laboExportPgn")
    assert '[SetUp "1"]' in pgn
    assert f'[FEN "{expected_start_fen}"]' in pgn
    assert '[Event "Dame et Roi contre Dame"]' in pgn
    assert "1..." in pgn  # premier demi-coup joué par les Noirs

    document_preview = page.evaluate("() => document.getElementById('labo-export-preview').value")
    assert document_preview == pgn

    page.click("[data-action='labo_export_cancel']")
    assert page.evaluate("() => document.getElementById('labo-export-overlay').classList.contains('open')") is False

    _retour_menu(page)

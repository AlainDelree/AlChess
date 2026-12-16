"""
nicsoft/tests/e2e/test_issue423_approfondissement_e2e.py — AlChess

Issue #423, point 4 : l'écran d'analyse après partie doit indiquer
clairement la progression en deux temps — passe 1 sur toute la partie,
puis « approfondissement » des coups critiques — sans jamais figer
l'interface ni attendre la passe 2 pour afficher les résultats de la passe
1. Même serveur de test que test_issue342_auto_analyse_e2e.py (lancé avec
ALCHESS_SKIP_AUTO_ANALYSE=1, aucun vrai moteur) : ce fichier teste
exclusivement le comportement CÔTÉ CLIENT en simulant les événements
socket.io ("analyse_coup"/"analyse_terminee"/
"analyse_approfondissement_coup"/"analyse_approfondissement_terminee"),
jamais une requête réelle au moteur.
"""
import pytest

pytestmark = pytest.mark.slow

_PGN = "1. e4 e5 2. Nf3 Nc6"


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


def _progress_state(page):
    return page.evaluate(
        """() => ({
            width: document.getElementById('review-analyse-progress-bar').style.width,
            text:  document.getElementById('review-analyse-progress-text').textContent,
        })"""
    )


def _emit(page, event, data):
    page.evaluate(
        """(args) => { socket.listeners(args.event).forEach(h => h(args.data)); }""",
        {"event": event, "data": data},
    )


def _finir_passe1(page, gen, total=4):
    for idx in range(total):
        _emit(page, "analyse_coup", {
            "index": idx, "total": total, "qualite": "bon", "delta_cp": 0,
            "best_move": None, "punishment_line": [], "fen_avant_coup": "", "gen": gen,
        })
    _emit(page, "analyse_terminee", {"total": total, "gen": gen})


def test_resultats_passe1_visibles_sans_attendre_lapprofondissement(at_menu):
    _charger_pgn_colle(at_menu, _PGN)
    gen = at_menu.evaluate("() => _analyseGen")

    _finir_passe1(at_menu, gen)

    # La passe 1 seule suffit à marquer la partie comme analysée — jamais
    # besoin d'attendre un hypothétique approfondissement pour voir les
    # résultats ni pour réactiver les actions de l'écran.
    assert at_menu.evaluate("() => _isAnalysed") is True
    assert _progress_state(at_menu)["width"] == "100%"

    _retour_menu(at_menu)


def test_approfondissement_affiche_une_progression_distincte(at_menu):
    _charger_pgn_colle(at_menu, _PGN)
    gen = at_menu.evaluate("() => _analyseGen")
    _finir_passe1(at_menu, gen)

    # Un seul coup approfondi (refine_total=1) : la barre doit remonter à
    # 0 puis grimper sur ce second passage, avec un texte distinct de la
    # passe 1 (traduit, pas la clé brute).
    _emit(at_menu, "analyse_approfondissement_coup", {
        "index": 1, "refine_index": 0, "refine_total": 1,
        "qualite": "erreur", "delta_cp": 150, "best_move": "e7e6",
        "punishment_line": [], "fen_avant_coup": "", "eval_cp": None, "eval_mate": None,
        "gen": gen,
    })
    etat = _progress_state(at_menu)
    assert etat["width"] == "100%"
    assert etat["text"] != ""
    assert "100" in etat["text"] or "%" in etat["text"]

    # Le coup approfondi a bien été mis à jour côté client.
    qualite = at_menu.evaluate("() => reviewMoves[1].qualite")
    assert qualite == "erreur"

    _emit(at_menu, "analyse_approfondissement_terminee", {"total": 1, "gen": gen})
    etat_final = _progress_state(at_menu)
    assert etat_final["width"] == "100%"

    _retour_menu(at_menu)


def test_resultat_approfondissement_tardif_dune_autre_partie_est_ignore(at_menu):
    _charger_pgn_colle(at_menu, _PGN)
    ancien_gen = at_menu.evaluate("() => _analyseGen")
    _finir_passe1(at_menu, ancien_gen)

    at_menu.evaluate("""(pgn) => parsePgn(pgn)""", "1. d4 d5 2. c4 c6")
    nouveau_gen = at_menu.evaluate("() => _analyseGen")
    assert nouveau_gen != ancien_gen

    qualite_avant = at_menu.evaluate("() => reviewMoves[1] ? reviewMoves[1].qualite : null")
    _emit(at_menu, "analyse_approfondissement_coup", {
        "index": 1, "refine_index": 0, "refine_total": 1,
        "qualite": "blunder", "delta_cp": 400, "best_move": "e7e6",
        "punishment_line": [], "fen_avant_coup": "", "eval_cp": None, "eval_mate": None,
        "gen": ancien_gen,
    })
    qualite_apres = at_menu.evaluate("() => reviewMoves[1] ? reviewMoves[1].qualite : null")
    assert qualite_apres == qualite_avant

    _retour_menu(at_menu)

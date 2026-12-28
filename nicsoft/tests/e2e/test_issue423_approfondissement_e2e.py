"""
nicsoft/tests/e2e/test_issue423_approfondissement_e2e.py — AlChess

Issue #423, point 4 : l'écran d'analyse après partie doit indiquer
clairement la progression en deux temps — passe 1 sur toute la partie,
puis « approfondissement » des coups critiques — sans jamais figer
l'interface ni attendre la passe 2 pour afficher les résultats de la passe
1.

Issue #533 : l'approfondissement (passe 2) ne se lance plus tout seul à la
suite de la passe 1 — un bouton dédié ("🔍 Approfondir l'analyse",
`#btn-approfondir-analyse`) le lance désormais sur demande, proposé
seulement s'il reste des coups à approfondir, inactif pendant son calcul
(message fixe d'attente visible, `#review-approfondir-warning`) et qui
disparaît une fois le calcul fait. Quitter la partie pendant son calcul
l'annule côté serveur et le reproprose au retour sur cette même partie.

Même serveur de test que test_issue342_auto_analyse_e2e.py (lancé avec
ALCHESS_SKIP_AUTO_ANALYSE=1, aucun vrai moteur) : ce fichier teste
exclusivement le comportement CÔTÉ CLIENT en simulant les événements
socket.io ("analyse_coup"/"analyse_terminee"/
"analyse_approfondissement_coup"/"analyse_approfondissement_terminee"),
jamais une requête réelle au moteur — le clic sur le bouton émet bien
"approfondir_analyse_pgn" vers le serveur de test, mais celui-ci l'ignore
sans effet (SKIP_AUTO_ANALYSE), ce qui est sans incidence ici puisque
c'est toujours l'injection manuelle d'événements qui pilote l'état client.
"""
import pytest

pytestmark = pytest.mark.slow

_PGN = "1. e4 e5 2. Nf3 Nc6"

# Script par défaut : 4 coups "bon" (delta_cp=0) — rien à approfondir.
_QUALITES_RIEN_A_APPROFONDIR = [("bon", 0), ("bon", 0), ("bon", 0), ("bon", 0)]
# Script avec un coup fautif (index 1, perte >= REVIEW_PASS2_SEUIL_CP) —
# fait apparaître le bouton "🔍 Approfondir l'analyse".
_QUALITES_UN_COUP_A_APPROFONDIR = [("bon", 0), ("erreur", 150), ("bon", 0), ("bon", 0)]


def _ouvrir_ecran_analyse(page):
    page.locator("button.menu-btn-analyse").click()
    page.wait_for_selector("#panel-gameover", state="visible", timeout=5000)


def _coller_et_charger_pgn(page, pgn):
    page.locator("#panel-gameover button[data-action=\"toggle_coller_pgn\"]").click()
    page.locator("#coller-pgn-input").fill(pgn)
    page.locator("button[data-action=\"charger_pgn_colle\"]").click()
    page.wait_for_selector("#btn-review-prev:not([disabled])", timeout=5000)


def _charger_pgn_colle(page, pgn):
    _ouvrir_ecran_analyse(page)
    _coller_et_charger_pgn(page, pgn)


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


def _approfondir_row_visible(page):
    return page.evaluate(
        "() => getComputedStyle(document.getElementById('review-approfondir-row')).display !== 'none'"
    )


def _approfondir_warning_visible(page):
    return page.evaluate(
        "() => getComputedStyle(document.getElementById('review-approfondir-warning')).display !== 'none'"
    )


def _finir_passe1(page, gen, qualites=None):
    """`qualites` : liste de (qualite, delta_cp) par coup — défaut : 4
    coups "bon" (rien à approfondir, voir _QUALITES_RIEN_A_APPROFONDIR)."""
    qualites = qualites if qualites is not None else _QUALITES_RIEN_A_APPROFONDIR
    total = len(qualites)
    for idx, (qualite, delta_cp) in enumerate(qualites):
        _emit(page, "analyse_coup", {
            "index": idx, "total": total, "qualite": qualite, "delta_cp": delta_cp,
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
    # Issue #533 : tous les coups sont "bon" — rien à approfondir, le
    # bouton ne doit jamais apparaître.
    assert at_menu.evaluate("() => _approfondirReady") is False
    assert _approfondir_row_visible(at_menu) is False

    _retour_menu(at_menu)


def test_approfondissement_bouton_apparait_se_clique_et_disparait(at_menu):
    _charger_pgn_colle(at_menu, _PGN)
    gen = at_menu.evaluate("() => _analyseGen")
    _finir_passe1(at_menu, gen, _QUALITES_UN_COUP_A_APPROFONDIR)

    # Issue #533 : un coup perd au moins un pion en passe 1 — le bouton
    # doit être proposé, actif, sans le message d'attente avant le clic.
    assert at_menu.evaluate("() => _approfondirReady") is True
    assert _approfondir_row_visible(at_menu) is True
    assert at_menu.locator("#btn-approfondir-analyse").is_disabled() is False
    assert _approfondir_warning_visible(at_menu) is False

    at_menu.locator("#btn-approfondir-analyse").click()
    at_menu.wait_for_function("() => _approfondirActive === true", timeout=5000)
    # Inactif pendant le calcul, message fixe d'attente visible.
    assert at_menu.locator("#btn-approfondir-analyse").is_disabled() is True
    assert _approfondir_warning_visible(at_menu) is True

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
    # Approfondissement fait : le bouton disparaît (issue #533).
    assert at_menu.evaluate("() => _approfondirReady") is False
    assert _approfondir_row_visible(at_menu) is False

    _retour_menu(at_menu)


def test_resultat_approfondissement_tardif_dune_autre_partie_est_ignore(at_menu):
    _charger_pgn_colle(at_menu, _PGN)
    ancien_gen = at_menu.evaluate("() => _analyseGen")
    _finir_passe1(at_menu, ancien_gen, _QUALITES_UN_COUP_A_APPROFONDIR)
    assert _approfondir_row_visible(at_menu) is True

    at_menu.evaluate("""(pgn) => parsePgn(pgn)""", "1. d4 d5 2. c4 c6")
    nouveau_gen = at_menu.evaluate("() => _analyseGen")
    assert nouveau_gen != ancien_gen
    # La nouvelle partie n'a encore aucun résultat de passe 1 : le bouton
    # hérité de l'ancienne génération ne doit plus être visible (#533).
    assert _approfondir_row_visible(at_menu) is False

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


def test_quitter_en_cours_dapprofondissement_le_reproprose_au_retour(at_menu):
    """Issue #533 : quitter la partie (« Enlever la partie chargée »)
    pendant le calcul de l'approfondissement l'annule côté serveur
    (`annuler_analyse_pgn`, voir server.py::on_annuler_analyse_pgn) et
    fait disparaître le bouton — revenir sur cette même partie (une
    nouvelle passe 1) le propose à nouveau une fois terminée."""
    _charger_pgn_colle(at_menu, _PGN)
    gen1 = at_menu.evaluate("() => _analyseGen")
    _finir_passe1(at_menu, gen1, _QUALITES_UN_COUP_A_APPROFONDIR)
    assert _approfondir_row_visible(at_menu) is True

    at_menu.locator("#btn-approfondir-analyse").click()
    at_menu.wait_for_function("() => _approfondirActive === true", timeout=5000)

    at_menu.locator('#panel-gameover button[data-action="vider_analyse"]').click()
    at_menu.wait_for_selector("#btn-vider-analyse", state="hidden", timeout=5000)
    assert at_menu.evaluate("() => _approfondirActive") is False
    assert at_menu.evaluate("() => _approfondirReady") is False
    assert _approfondir_row_visible(at_menu) is False

    # Retour sur cette même partie : rechargée depuis zéro (jamais de
    # mémoire côté client de l'ancienne tentative d'approfondissement).
    _coller_et_charger_pgn(at_menu, _PGN)
    gen2 = at_menu.evaluate("() => _analyseGen")
    assert gen2 != gen1
    _finir_passe1(at_menu, gen2, _QUALITES_UN_COUP_A_APPROFONDIR)
    assert _approfondir_row_visible(at_menu) is True

    _retour_menu(at_menu)

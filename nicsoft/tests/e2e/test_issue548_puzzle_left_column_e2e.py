"""
nicsoft/tests/e2e/test_issue548_puzzle_left_column_e2e.py — AlChess

Issue #548 : sur l'écran du problème Lichess (#screen-lichess-puzzle), le
bloc "Solution" (#lichess-puzzle-solution-nav, déplacé TEL QUEL depuis le
panneau de droite — même id/contenu/comportement, #546/#547 inchangés) et
la carte "Résultats de la séance" (déplacée du bas du panneau de droite)
passent dans une nouvelle colonne à gauche de l'échiquier
(.lichess-puzzle-col-left) — le panneau de droite garde le reste. Sans
échiquier ni Lichess réels, mêmes procédés que test_issue547_puzzle_
solution_lisible_e2e.py/test_issue546_puzzle_continue_after_fail_e2e.py
(page/session socket.io partagées, évènements socket simulés, état de base
restauré à la fin de chaque test).

Bug d'origine (rapporté par Alain) : tout empilé dans la colonne de droite,
place à gauche de l'échiquier vide — "Retour aux réglages" coupé et
"Résultats de la séance" hors écran à 1298×620, obligeant à faire défiler
toute la PAGE. Avant cette issue, test_issue547 excluait explicitement
"Retour aux réglages" de ses vérifications (débordement vertical connu,
hors périmètre de #547) : ce test-ci le couvre, maintenant corrigé.
"""
import pytest

pytestmark = pytest.mark.slow

FEN_DEPART = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
FEN_APRES_PREMIER_COUP = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 1"
_VIEWPORT_DEFAUT = {"width": 1400, "height": 900}

# Résolutions demandées par l'issue #548 (docs/contexte/interface.md).
_RESOLUTIONS = [
    (1298, 620),
    (1366, 768),
    (1805, 923),
    (1912, 958),
    (2490, 1290),
]

# Solution à 12 demi-coups — même liste que test_issue547 (pire cas
# raisonnable d'occupation d'écran pour le bloc Solution).
_LONGUE_SOLUTION_12_DEMI_COUPS = [
    {"uci": "e2e4", "san": "e4", "color": "white", "fen": FEN_DEPART},
    {"uci": "e7e5", "san": "e5", "color": "black", "fen": FEN_DEPART},
    {"uci": "g1f3", "san": "Nf3", "color": "white", "fen": FEN_DEPART},
    {"uci": "b8c6", "san": "Nc6", "color": "black", "fen": FEN_DEPART},
    {"uci": "f1b5", "san": "Bb5", "color": "white", "fen": FEN_DEPART},
    {"uci": "a7a6", "san": "a6", "color": "black", "fen": FEN_DEPART},
    {"uci": "b5a4", "san": "Ba4", "color": "white", "fen": FEN_DEPART},
    {"uci": "g8f6", "san": "Nf6", "color": "black", "fen": FEN_DEPART},
    {"uci": "e1g1", "san": "O-O", "color": "white", "fen": FEN_DEPART},
    {"uci": "f8e7", "san": "Be7", "color": "black", "fen": FEN_DEPART},
    {"uci": "f1e1", "san": "Re1", "color": "white", "fen": FEN_DEPART},
    {"uci": "b7b5", "san": "b5", "color": "black", "fen": FEN_DEPART},
]

# Beaucoup de thèmes (issue #548 : "même sur un puzzle terminé avec
# beaucoup de thèmes") — clés arbitraires, jamais rejouées ni validées
# contre puzzle_themes.py ici (seul le texte affiché/sa longueur compte
# pour cette mesure de mise en page).
_BEAUCOUP_DE_THEMES = [
    "fork", "pin", "skewer", "sacrifice", "attraction", "deflection",
    "discoveredAttack", "doubleCheck", "xRayAttack", "zugzwang",
    "endgame", "middlegame", "hangingPiece", "trappedPiece", "clearance",
]


def _declencher_evenement_socket_client(page, event, data):
    page.evaluate(
        "([event, data]) => { "
        "const cbs = socket.listeners(event) || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, data],
    )


def _retour_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("() => sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _sans_debordement_horizontal(page):
    return page.evaluate(
        "() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"
    )


def _sans_debordement_vertical_page(page):
    """La PAGE (document) ne doit jamais défiler — seuls les blocs internes
    (colonne de gauche, panneau de droite) le font (issue #548)."""
    return page.evaluate(
        "() => document.documentElement.scrollHeight <= document.documentElement.clientHeight + 1"
    )


def _dans_la_fenetre(page, selector, width, height):
    box = page.locator(selector).bounding_box()
    assert box is not None, f"{selector} introuvable ou invisible"
    assert box["x"] >= -1 and box["y"] >= -1
    assert box["x"] + box["width"] <= width + 1
    assert box["y"] + box["height"] <= height + 1


def _ouvrir_probleme_virtuel(page, fen=FEN_DEPART, session_position=None, session_final=None):
    _retour_menu(page)
    data = {
        "state": "lichess_puzzle_playing", "virtual": True,
        "fen": fen, "color": "white", "puzzle_id": "pzl_548", "rating": 1500,
        "puzzle_index": 1, "puzzle_total": 1,
    }
    if session_position is not None:
        data["session_position"] = session_position
    if session_final is not None:
        data["session_final"] = session_final
    _declencher_evenement_socket_client(page, "app_state", data)
    page.wait_for_selector("#screen-lichess-puzzle", state="visible", timeout=5000)


def _terminer_avec_solution(page, moves, themes=None, fen_before=FEN_DEPART):
    """Termine le problème (raté, pour que "Voir la solution" soit
    pertinent) puis transmet la solution complète — même enchaînement que
    test_issue547::_ouvrir_probleme_puis_solution."""
    _declencher_evenement_socket_client(page, "lichess_puzzle_result", {
        "win": False, "themes": themes or ["fork"], "rating": 1500,
        "rating_before": 1500, "rating_after": 1496, "rating_diff": -4,
        "submit_pending": False, "submit_error_key": None,
        "can_view_solution": False, "practice_active": False,
    })
    _declencher_evenement_socket_client(page, "lichess_puzzle_solution_list", {
        "fen_before": fen_before, "moves": moves,
    })
    page.wait_for_selector("#lichess-puzzle-solution-nav", state="visible", timeout=5000)
    page.wait_for_function(
        "(n) => document.querySelectorAll('#lichess-puzzle-solution-nav-list .lichess-puzzle-solution-move').length === n",
        arg=len(moves), timeout=5000,
    )


@pytest.fixture
def _etat_restaure(at_menu):
    locale_initiale = at_menu.evaluate("() => i18n.locale()")
    yield at_menu
    _retour_menu(at_menu)
    at_menu.evaluate("(l) => i18n.load(l)", locale_initiale)
    at_menu.set_viewport_size(_VIEWPORT_DEFAUT)
    # Remet la bande des résultats à zéro (issue #390, point 5 : un
    # app_state normal sans session_position la réinitialise) pour les
    # tests suivants qui ne s'y attendent pas.
    at_menu.evaluate(
        "() => { _puzzleSeriesResults = []; _puzzleSeriesCurrentIndex = -1; "
        "_lichessPuzzleRenderSeriesStrip(); }"
    )


# ── Structure : Solution + Résultats dans la même colonne, à gauche ───────

def test_solution_et_resultats_partagent_la_colonne_de_gauche(_etat_restaure):
    page = _etat_restaure
    _ouvrir_probleme_virtuel(page)
    _terminer_avec_solution(page, _LONGUE_SOLUTION_12_DEMI_COUPS)

    solution_parent = page.evaluate(
        "() => document.getElementById('lichess-puzzle-solution-nav').parentElement.className"
    )
    resultats_parent = page.evaluate(
        "() => document.getElementById('lichess-puzzle-series-strip').closest('.lichess-puzzle-col-left') !== null"
    )
    assert solution_parent == "lichess-puzzle-col-left"
    assert resultats_parent is True

    board_x = page.locator("#board-lichess-puzzle").bounding_box()["x"]
    colonne_box = page.locator(".lichess-puzzle-col-left").bounding_box()
    assert colonne_box["x"] + colonne_box["width"] <= board_x + 1, (
        "La colonne Solution/Résultats doit être à GAUCHE de l'échiquier"
    )


def test_resultats_seul_si_solution_pas_encore_affichee(_etat_restaure):
    """Pendant la résolution (avant la fin du problème), la colonne de
    gauche ne contient que "Résultats de la séance" — le bloc Solution
    reste masqué (fair-play, #546/#547 inchangés). Depuis #549, le bloc
    Solution est lui aussi une `.card` (titre `h2` propre) : le sélecteur
    cible explicitement la carte "Résultats" (celle qui contient
    #lichess-puzzle-series-strip) pour ne jamais matcher les deux."""
    page = _etat_restaure
    _ouvrir_probleme_virtuel(page, fen=FEN_APRES_PREMIER_COUP)
    assert not page.locator("#lichess-puzzle-solution-nav").is_visible()
    assert page.locator(
        ".lichess-puzzle-col-left .card:has(#lichess-puzzle-series-strip) h2"
    ).is_visible()


# ── L'échiquier ne bouge ni ne rétrécit quand la solution apparaît/disparaît ─

def test_echiquier_stable_quand_la_solution_apparait(_etat_restaure):
    page = _etat_restaure
    page.set_viewport_size({"width": 1805, "height": 923})
    _ouvrir_probleme_virtuel(page, fen=FEN_APRES_PREMIER_COUP)
    box_avant = page.locator("#board-lichess-puzzle").bounding_box()

    _terminer_avec_solution(page, _LONGUE_SOLUTION_12_DEMI_COUPS)
    box_apres = page.locator("#board-lichess-puzzle").bounding_box()

    assert abs(box_avant["x"] - box_apres["x"]) <= 1
    assert abs(box_avant["y"] - box_apres["y"]) <= 1
    assert abs(box_avant["width"] - box_apres["width"]) <= 1
    assert abs(box_avant["height"] - box_apres["height"]) <= 1


def test_echiquier_identique_entre_mode_echiquier_et_mode_ecran(_etat_restaure):
    """Taille/position de l'échiquier identiques que la colonne de gauche
    contienne Solution+Résultats (mode "Sur l'écran", fin de problème) ou
    seulement Résultats (mode "Échiquier", jamais de bloc Solution) —
    .lichess-puzzle-col-left garde toujours la même largeur."""
    page = _etat_restaure
    page.set_viewport_size({"width": 1912, "height": 958})

    # Mode "Échiquier" (pas de clé "virtual" — même convention que
    # test_issue361_puzzle_board_e2e.py).
    _retour_menu(page)
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "lichess_puzzle_playing",
        "fen": FEN_APRES_PREMIER_COUP, "color": "white",
        "puzzle_id": "pzl_548b", "rating": 1500,
    })
    page.wait_for_selector("#screen-lichess-puzzle", state="visible", timeout=5000)
    box_echiquier_mode = page.locator("#board-lichess-puzzle").bounding_box()
    assert not page.locator("#lichess-puzzle-solution-nav").is_visible()

    # Mode "Sur l'écran", solution affichée.
    _ouvrir_probleme_virtuel(page)
    _terminer_avec_solution(page, _LONGUE_SOLUTION_12_DEMI_COUPS)
    box_ecran_mode = page.locator("#board-lichess-puzzle").bounding_box()

    assert abs(box_echiquier_mode["x"] - box_ecran_mode["x"]) <= 1
    assert abs(box_echiquier_mode["width"] - box_ecran_mode["width"]) <= 1


# ── Mesures d'écran — 5 résolutions × {fr, de}, puzzle terminé, beaucoup de
#    thèmes, solution de 12 demi-coups ───────────────────────────────────

@pytest.mark.parametrize("langue", ["fr", "de"])
@pytest.mark.parametrize("width,height", _RESOLUTIONS)
def test_mesure_ecran_puzzle_termine_sans_defilement_page(_etat_restaure, width, height, langue):
    page = _etat_restaure
    page.set_viewport_size({"width": width, "height": height})
    page.evaluate("(l) => i18n.load(l)", langue)

    _ouvrir_probleme_virtuel(page)
    _terminer_avec_solution(page, _LONGUE_SOLUTION_12_DEMI_COUPS, themes=_BEAUCOUP_DE_THEMES)

    screenshot_path = f"/tmp/alchess_issue548_mesure_{width}x{height}_{langue}.png"
    page.screenshot(path=screenshot_path)

    assert _sans_debordement_horizontal(page), (
        f"Débordement horizontal à {width}x{height} en {langue}"
    )
    assert _sans_debordement_vertical_page(page), (
        f"La PAGE défile (au lieu des blocs internes) à {width}x{height} en {langue}"
    )

    # Tout doit être visible SANS faire défiler la page, y compris
    # "Retour aux réglages" (bug d'origine, #547 l'excluait explicitement).
    for selector in (
        "#board-lichess-puzzle",
        ".lichess-puzzle-solution-nav-controls",
        "#lichess-puzzle-solution-nav-list",
        # Deux cartes/titres dans la colonne de gauche depuis #549 (bloc
        # Solution devenu une `.card`) — sélecteur explicite pour ne pas
        # matcher les deux à la fois (strict mode Playwright).
        ".lichess-puzzle-col-left .card:has(#lichess-puzzle-series-strip) h2",
        "#lichess-puzzle-series-strip",
        "#lichess-puzzle-btn-next",
        "#screen-lichess-puzzle button[data-action='back_config_lichess']",
    ):
        _dans_la_fenetre(page, selector, width, height)

    # "en entier" veut dire sans défilement NI de la page NI du panneau de
    # droite lui-même (getBoundingClientRect ne détecterait pas un élément
    # positionné sous la limite visible d'un ancêtre en overflow:auto —
    # seule la comparaison scrollHeight/clientHeight le révèle).
    panel_scroll = page.evaluate(
        "() => { const el = document.querySelector('#screen-lichess-puzzle .pos-init-panel'); "
        "return {scrollHeight: el.scrollHeight, clientHeight: el.clientHeight}; }"
    )
    assert panel_scroll["scrollHeight"] <= panel_scroll["clientHeight"] + 1, (
        f"Panneau de droite tronqué (défilement interne nécessaire) à "
        f"{width}x{height} en {langue} : {panel_scroll}"
    )


# ── Longue séance : défilement interne, puzzle en cours toujours visible ──

def test_longue_seance_defile_dans_son_bloc_sans_bouger_la_page(_etat_restaure):
    page = _etat_restaure
    # Hauteur volontairement petite : force un dépassement RÉEL de la bande
    # de résultats (sans quoi 150 pastilles en flux pourraient tenir sans
    # jamais avoir besoin de défiler, ce qui rendrait ce test trivial).
    page.set_viewport_size({"width": 1298, "height": 450})
    _ouvrir_probleme_virtuel(page)

    # 150 entrées ("sans limite, avec bien plus" que les 25 par défaut) —
    # simulées directement (mêmes variables que app_lichess_puzzles.js,
    # scripts non isolés en module — voir le rapport de clôture) plutôt que
    # rejouées une par une.
    page.evaluate(
        "() => { "
        "_puzzleSeriesResults = []; "
        "for (let i = 0; i < 149; i++) { "
        "  _puzzleSeriesResults.push({status: i % 2 === 0 ? 'solved' : 'failed', diff: i % 2 === 0 ? 4 : -3}); "
        "} "
        "_puzzleSeriesResults.push({status: 'current', diff: null}); "
        "_puzzleSeriesCurrentIndex = 149; "
        "_lichessPuzzleRenderSeriesStrip(); "
        "}"
    )
    page.wait_for_function(
        "() => document.querySelectorAll('#lichess-puzzle-series-strip .lichess-puzzle-pill').length === 150"
    )

    assert _sans_debordement_horizontal(page)
    assert _sans_debordement_vertical_page(page)

    # La bande déborde RÉELLEMENT de la colonne de gauche (sinon ce test ne
    # prouverait rien) — et pourtant le puzzle en cours reste dans la zone
    # VISIBLE de son bloc défilant (scrollIntoView), sans qu'il soit besoin
    # de faire défiler la page elle-même pour le voir.
    colonne = page.locator(".lichess-puzzle-col-left")
    colonne_scroll = page.evaluate(
        "() => { const el = document.querySelector('.lichess-puzzle-col-left'); "
        "return {scrollHeight: el.scrollHeight, clientHeight: el.clientHeight}; }"
    )
    assert colonne_scroll["scrollHeight"] > colonne_scroll["clientHeight"] + 5, (
        f"150 pastilles ne débordent pas de la colonne à 1298x450 — scénario "
        f"non représentatif : {colonne_scroll}"
    )
    pill_rect = page.evaluate(
        "() => document.querySelector('#lichess-puzzle-series-strip .lichess-puzzle-pill-current')"
        ".getBoundingClientRect()"
    )
    colonne_rect = colonne.bounding_box()
    assert pill_rect["top"] >= colonne_rect["y"] - 1, (
        "La pastille \"en cours\" est cachée AU-DESSUS de la zone visible "
        "de la colonne (scrollIntoView n'a pas fonctionné)"
    )
    assert pill_rect["bottom"] <= colonne_rect["y"] + colonne_rect["height"] + 1, (
        "La pastille \"en cours\" est cachée EN DESSOUS de la zone visible "
        "de la colonne (scrollIntoView n'a pas fonctionné)"
    )

    _dans_la_fenetre(page, "#board-lichess-puzzle", 1298, 450)


def test_longue_solution_et_longue_seance_ensemble(_etat_restaure):
    page = _etat_restaure
    page.set_viewport_size({"width": 1298, "height": 620})
    _ouvrir_probleme_virtuel(page)
    _terminer_avec_solution(page, _LONGUE_SOLUTION_12_DEMI_COUPS)
    page.evaluate(
        "() => { "
        "_puzzleSeriesResults = []; "
        "for (let i = 0; i < 24; i++) { "
        "  _puzzleSeriesResults.push({status: 'solved', diff: 4}); "
        "} "
        "_puzzleSeriesResults.push({status: 'current', diff: null}); "
        "_puzzleSeriesCurrentIndex = 24; "
        "_lichessPuzzleRenderSeriesStrip(); "
        "}"
    )

    assert _sans_debordement_horizontal(page)
    assert _sans_debordement_vertical_page(page)
    _dans_la_fenetre(page, "#board-lichess-puzzle", 1298, 620)

    # La solution (12 demi-coups) reste lisible entièrement DANS son bloc
    # (même garantie que #547) même avec la longue séance juste au-dessus.
    list_scroll_info = page.evaluate(
        "() => { const el = document.getElementById('lichess-puzzle-solution-nav-list'); "
        "return {scrollHeight: el.scrollHeight, clientHeight: el.clientHeight}; }"
    )
    assert list_scroll_info["scrollHeight"] <= list_scroll_info["clientHeight"] + 1


# ── Fenêtre trop étroite pour 3 colonnes : empilement sans débordement ────

def test_fenetre_etroite_empile_sans_debordement_horizontal(_etat_restaure):
    page = _etat_restaure
    page.set_viewport_size({"width": 900, "height": 700})
    _ouvrir_probleme_virtuel(page)
    _terminer_avec_solution(page, _LONGUE_SOLUTION_12_DEMI_COUPS)

    assert page.evaluate("() => document.documentElement.classList.contains('res-small')")
    assert _sans_debordement_horizontal(page)

    colonne_box = page.locator(".lichess-puzzle-col-left").bounding_box()
    panneau_box = page.locator("#screen-lichess-puzzle .pos-init-panel").bounding_box()
    assert colonne_box["width"] <= 900 + 1
    assert panneau_box["width"] <= 900 + 1

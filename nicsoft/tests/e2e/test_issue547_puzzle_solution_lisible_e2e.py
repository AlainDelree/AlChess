"""
nicsoft/tests/e2e/test_issue547_puzzle_solution_lisible_e2e.py — AlChess

Issue #547 : liste de la solution plus lisible, départ au début et
numérotation correcte quand les Noirs commencent — mode "Sur l'écran"
(VirtualPuzzleGame) uniquement, écran #screen-lichess-puzzle. Sans
échiquier ni Lichess réels — évènements socket simulés, même procédé que
test_issue546_puzzle_continue_after_fail_e2e.py (page/session socket.io
partagées, état de base restauré à la fin de chaque test).

Essai réel d'Alain (mode "Sur l'écran", suite de la #546) ayant motivé
cette issue : zone des coups trop petite (une ligne par demi-coup,
`max-height: 2.5rem`), solution ouverte sur le DERNIER coup au lieu du
premier, et numérotation fausse quand les Noirs commencent ("1… f4+" puis
"1. Kf2" au lieu de "2. Kf2")."""
import pytest

pytestmark = pytest.mark.slow

FEN_DEPART = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
_VIEWPORT_DEFAUT = {"width": 1400, "height": 900}

# Résolutions demandées par l'issue #547 (docs/contexte/interface.md) —
# mesurées en fr ET en de, avec une solution de 12 demi-coups.
_RESOLUTIONS = [
    (1298, 620),
    (1912, 958),
    (2490, 1290),
    (1805, 923),
    (1366, 768),
]

# Solution à 12 demi-coups (san/color/uci arbitraires — jamais rejoués, la
# navigation ne fait qu'afficher ce que le serveur transmet) pour mesurer
# le pire cas d'occupation d'écran demandé par l'issue.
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

# Reproduit exactement le bug constaté par Alain (#547) : solution qui
# commence par les Noirs (les Blancs ont déjà joué avant ce premier coup de
# la liste) — numérotation attendue "1… f4+", "2. Kf2", "2… ...".
_SOLUTION_NOIRS_COMMENCENT = [
    {"uci": "f7f4", "san": "f4+", "color": "black", "fen": FEN_DEPART},
    {"uci": "e1f2", "san": "Kf2", "color": "white", "fen": FEN_DEPART},
    {"uci": "d8h4", "san": "Qh4+", "color": "black", "fen": FEN_DEPART},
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


def _dans_la_fenetre(page, selector, width, height):
    box = page.locator(selector).bounding_box()
    assert box is not None, f"{selector} introuvable ou invisible"
    assert box["x"] >= -1 and box["y"] >= -1
    assert box["x"] + box["width"] <= width + 1
    assert box["y"] + box["height"] <= height + 1


def _ouvrir_probleme_puis_solution(page, moves, fen_before=FEN_DEPART):
    """Ouvre #screen-lichess-puzzle (mode virtuel) et simule directement la
    réception de la liste navigable complète — comme le ferait le serveur
    une fois "lichess_puzzle_view_solution" traité (issue #547 : plus de
    rejeu automatique à simuler avant, voir le rapport de clôture)."""
    _retour_menu(page)
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "lichess_puzzle_playing", "virtual": True,
        "fen": fen_before, "color": "white", "puzzle_id": "pzl_547", "rating": 1500,
        "puzzle_index": 1, "puzzle_total": 1,
    })
    page.wait_for_selector("#screen-lichess-puzzle", state="visible", timeout=5000)
    _declencher_evenement_socket_client(page, "lichess_puzzle_result", {
        "win": False, "themes": ["fork"], "rating": 1500,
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


# ── Numérotation correcte quand les Noirs commencent ──────────────────────

def test_numerotation_correcte_quand_les_noirs_commencent(at_menu):
    """Depuis l'issue #549, la liste est une feuille de partie (3 colonnes
    numéro/Blancs/Noirs, un numéro de coup par ligne) — la case Blancs de
    la 1ère ligne montre "…" (pas un coup, jamais cliquable) plutôt que
    l'ancien préfixe inline "1… f4+" sur un seul élément."""
    page = at_menu
    _ouvrir_probleme_puis_solution(page, _SOLUTION_NOIRS_COMMENCENT)
    nums = page.locator("#lichess-puzzle-solution-nav-list .lichess-puzzle-solution-num").all_inner_texts()
    assert nums == ["1.", "2."]
    blancs = page.locator(
        "#lichess-puzzle-solution-nav-list .lichess-puzzle-solution-blank"
    ).all_inner_texts()
    assert blancs == ["…"]
    noirs_1 = page.locator("#lichess-puzzle-solution-nav-list .lichess-puzzle-solution-move").nth(0)
    blancs_2 = page.locator("#lichess-puzzle-solution-nav-list .lichess-puzzle-solution-move").nth(1)
    noirs_2 = page.locator("#lichess-puzzle-solution-nav-list .lichess-puzzle-solution-move").nth(2)
    assert noirs_1.inner_text() == "f4+"
    assert blancs_2.inner_text() == "Kf2"
    assert noirs_2.inner_text() == "Qh4+"
    _retour_menu(page)


# ── La navigation s'ouvre toujours au DÉBUT ────────────────────────────────

def test_navigation_ouvre_au_debut_quand_le_probleme_est_rate(at_menu):
    """Problème raté (y compris après "Voir la solution", ou réussi ensuite
    à l'entraînement) : la navigation s'ouvre au DÉBUT pour parcourir toute
    la solution — comportement inchangé depuis #547 (issue #549)."""
    page = at_menu
    _ouvrir_probleme_puis_solution(page, _LONGUE_SOLUTION_12_DEMI_COUPS)

    # Aucun coup joué : aucune case ne porte la classe de dernier coup.
    assert page.evaluate(
        "() => document.querySelectorAll('#board-lichess-puzzle .last-move-to').length"
    ) == 0
    # Aucune cellule de la liste n'est sélectionnée.
    assert page.evaluate(
        "() => document.querySelectorAll('#lichess-puzzle-solution-nav-list .lichess-puzzle-solution-move.selected').length"
    ) == 0
    assert page.locator("#lichess-puzzle-nav-start").is_disabled()
    assert page.locator("#lichess-puzzle-nav-prev").is_disabled()
    assert not page.locator("#lichess-puzzle-nav-next").is_disabled()
    assert not page.locator("#lichess-puzzle-nav-end").is_disabled()
    _retour_menu(page)


def test_navigation_ouvre_sur_le_dernier_coup_quand_le_probleme_est_resolu(at_menu):
    """Issue #549 : un problème RÉSOLU (du premier coup, jamais raté) ouvre
    désormais sur le DERNIER coup de la solution — mis en évidence dans la
    liste — plutôt qu'au début (comportement #547, réservé depuis cette
    issue au cas raté ci-dessus). Reculer jusqu'au début reste possible."""
    page = at_menu
    _retour_menu(page)
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "lichess_puzzle_playing", "virtual": True,
        "fen": FEN_DEPART, "color": "white", "puzzle_id": "pzl_547b", "rating": 1500,
        "puzzle_index": 1, "puzzle_total": 1,
    })
    page.wait_for_selector("#screen-lichess-puzzle", state="visible", timeout=5000)
    _declencher_evenement_socket_client(page, "lichess_puzzle_result", {
        "win": True, "themes": ["fork"], "rating": 1500,
        "rating_before": 1500, "rating_after": 1504, "rating_diff": 4,
        "submit_pending": False, "submit_error_key": None,
        "can_view_solution": False, "practice_active": False,
    })
    _declencher_evenement_socket_client(page, "lichess_puzzle_solution_list", {
        "fen_before": FEN_DEPART, "win": True, "moves": [
            {"uci": "e2e4", "san": "e4", "color": "white", "fen": FEN_DEPART},
        ],
    })
    page.wait_for_selector("#lichess-puzzle-solution-nav", state="visible", timeout=5000)
    assert page.evaluate(
        "() => document.querySelectorAll('#lichess-puzzle-solution-nav-list .lichess-puzzle-solution-move.selected').length"
    ) == 1
    assert page.locator("#lichess-puzzle-solution-nav-list .lichess-puzzle-solution-move").first.evaluate(
        "el => el.classList.contains('selected')"
    )
    # Dernier coup : Avancer/Fin grisés, Début/Reculer actifs (recul possible).
    assert not page.locator("#lichess-puzzle-nav-start").is_disabled()
    assert not page.locator("#lichess-puzzle-nav-prev").is_disabled()
    assert page.locator("#lichess-puzzle-nav-next").is_disabled()
    assert page.locator("#lichess-puzzle-nav-end").is_disabled()
    # Reculer jusqu'au début reste possible.
    page.evaluate("() => _lichessPuzzleSolutionNavGoto(-1)")
    assert page.locator("#lichess-puzzle-nav-start").is_disabled()
    _retour_menu(page)


def test_reception_repetee_de_la_meme_solution_ne_fait_pas_sauter_la_position(at_menu):
    """Issue #549 : si la liste de solution est reçue à nouveau pour le
    MÊME problème (même contenu) pendant qu'Alain navigue dedans, la
    position affichée ne doit jamais sauter — vérifié ici en rejouant un
    coup puis en renvoyant exactement la même liste."""
    page = at_menu
    _ouvrir_probleme_puis_solution(page, _LONGUE_SOLUTION_12_DEMI_COUPS)
    page.evaluate("() => _lichessPuzzleSolutionNavGoto(3)")
    assert page.evaluate("() => _puzzleSolutionNavIdx") == 3

    _declencher_evenement_socket_client(page, "lichess_puzzle_solution_list", {
        "fen_before": FEN_DEPART, "win": False, "moves": _LONGUE_SOLUTION_12_DEMI_COUPS,
    })
    assert page.evaluate("() => _puzzleSolutionNavIdx") == 3
    assert page.evaluate(
        "() => document.querySelectorAll('#lichess-puzzle-solution-nav-list .lichess-puzzle-solution-move.selected').length"
    ) == 1
    _retour_menu(page)


# ── Paragraphe FEN devenu une infobulle ────────────────────────────────────

def test_note_orientation_fen_est_une_infobulle_pas_un_paragraphe(at_menu):
    page = at_menu
    _ouvrir_probleme_puis_solution(page, _LONGUE_SOLUTION_12_DEMI_COUPS)
    assert page.locator("#lichess-puzzle-fen-actions p").count() == 0
    titre = page.locator("#lichess-puzzle-btn-copy-fen").get_attribute("title")
    assert titre and len(titre) > 0
    _retour_menu(page)


# ── Mesures d'écran (issue #547) — 5 résolutions × {fr, de}, solution 12 demi-coups ─

@pytest.fixture
def _viewport_restaure(at_menu):
    locale_initiale = at_menu.evaluate("() => i18n.locale()")
    yield at_menu
    _retour_menu(at_menu)
    at_menu.evaluate("(l) => i18n.load(l)", locale_initiale)
    at_menu.set_viewport_size(_VIEWPORT_DEFAUT)


@pytest.mark.parametrize("langue", ["fr", "de"])
@pytest.mark.parametrize("width,height", _RESOLUTIONS)
def test_mesure_ecran_solution_12_demi_coups_sans_defilement(_viewport_restaure, width, height, langue):
    page = _viewport_restaure
    page.set_viewport_size({"width": width, "height": height})
    page.evaluate("(l) => i18n.load(l)", langue)

    _ouvrir_probleme_puis_solution(page, _LONGUE_SOLUTION_12_DEMI_COUPS)

    screenshot_path = f"/tmp/alchess_issue547_mesure_{width}x{height}_{langue}.png"
    page.screenshot(path=screenshot_path)

    assert _sans_debordement_horizontal(page), (
        f"Débordement horizontal à {width}x{height} en {langue}"
    )
    # Seuls les éléments explicitement cités par l'issue #547 (liste,
    # boutons de navigation, "Problème suivant") sont vérifiés dans la
    # fenêtre — PAS "Retour aux réglages" : débordement vertical PRÉ-
    # EXISTANT de #screen-lichess-puzzle à cette résolution (panneau déjà
    # coupé en bas selon Alain, confirmé indépendant de cette issue par le
    # commentaire de test_issue546_puzzle_continue_after_fail_e2e.py —
    # hors périmètre, voir le rapport de clôture).
    _dans_la_fenetre(page, "#board-lichess-puzzle", width, height)
    _dans_la_fenetre(page, ".lichess-puzzle-solution-nav-controls", width, height)
    _dans_la_fenetre(page, "#lichess-puzzle-solution-nav-list", width, height)
    _dans_la_fenetre(page, "#lichess-puzzle-btn-next", width, height)

    # Boutons de navigation compacts — jamais `.btn` width:100% par défaut.
    nav_box = page.locator(".lichess-puzzle-solution-nav-controls").bounding_box()
    for btn_id in ("lichess-puzzle-nav-start", "lichess-puzzle-nav-prev",
                   "lichess-puzzle-nav-next", "lichess-puzzle-nav-end"):
        btn_box = page.locator(f"#{btn_id}").bounding_box()
        assert btn_box["width"] < nav_box["width"], (
            f"#{btn_id} occupe toute la largeur de la rangée à {width}x{height} en {langue}"
        )

    # La solution de 12 demi-coups se lit en entier sans défiler (issue
    # #547) : la hauteur de contenu réel ne dépasse jamais la hauteur
    # visible de la liste à ces résolutions.
    list_scroll_info = page.evaluate(
        "() => { const el = document.getElementById('lichess-puzzle-solution-nav-list'); "
        "return {scrollHeight: el.scrollHeight, clientHeight: el.clientHeight}; }"
    )
    assert list_scroll_info["scrollHeight"] <= list_scroll_info["clientHeight"] + 1, (
        f"Solution de 12 demi-coups tronquée (défilement nécessaire) à "
        f"{width}x{height} en {langue} : {list_scroll_info}"
    )

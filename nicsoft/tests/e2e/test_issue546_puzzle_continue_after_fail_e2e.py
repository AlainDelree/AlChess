"""
nicsoft/tests/e2e/test_issue546_puzzle_continue_after_fail_e2e.py — AlChess

Issue #546 : continuer soi-même après un raté + naviguer dans la solution
complète, mode "Sur l'écran" (VirtualPuzzleGame) UNIQUEMENT — le mode
"Échiquier" n'est pas concerné (voir le rapport de clôture). Même procédé
que test_issue364_puzzle_virtuel_e2e.py (sans échiquier ni Lichess réels,
évènements socket simulés, capture de sendAction) : seul le JavaScript
(app_lichess_puzzles.js) est exercé ici, le comportement serveur précis
(practice_active/practice_miss, _announce_solution_known, réponse adverse
forcée) est couvert en process par test_issue546_puzzle_continue_after_fail.py.

Une seule page/session socket.io pour tout le fichier (conftest.py::page) —
chaque test revient à un état de base propre via `_retour_menu` ci-dessous ;
la fenêtre/langue sont restaurées par `_viewport_restaure` (mesures d'écran).

Point "quitter à chaque moment" de l'issue : le seul bouton de sortie
offert par #screen-lichess-puzzle est "Retour aux réglages"
(data-action="back_config_lichess", toujours affiché, jamais de bouton
"Retour au menu" distinct sur cet écran — voir le commentaire HTML au-
dessus de #screen-lichess-puzzle) ; testé ici à deux moments distincts : le
court instant qui suit un raté, et pendant que la solution se déroule."""
import pytest

pytestmark = pytest.mark.slow

FEN_DEPART = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
FEN_PROMOTION = "8/P7/8/8/8/8/k6K/8 w - - 0 1"
_VIEWPORT_DEFAUT = {"width": 1400, "height": 900}

# Résolutions demandées par l'issue #546 — mesurées en fr ET en de, avec une
# longue solution (voir _LONGUE_SOLUTION_MOVES ci-dessous).
_RESOLUTIONS = [
    (1912, 958),
    (2490, 1290),
    (1805, 923),
    (1366, 768),
]

# Suite longue (7 demi-coups) — jamais jouée réellement ici (juste la liste
# transmise par "lichess_puzzle_solution_list", comme le ferait le serveur
# une fois la suite connue), pour remplir la liste de navigation au
# maximum raisonnable et mesurer le pire cas d'occupation d'écran.
_LONGUE_SOLUTION_MOVES = [
    {"uci": "e2e4", "san": "e4", "color": "white", "fen": FEN_DEPART},
    {"uci": "e7e5", "san": "e5", "color": "black", "fen": FEN_DEPART},
    {"uci": "g1f3", "san": "Nf3", "color": "white", "fen": FEN_DEPART},
    {"uci": "b8c6", "san": "Nc6", "color": "black", "fen": FEN_DEPART},
    {"uci": "f1b5", "san": "Bb5", "color": "white", "fen": FEN_DEPART},
    {"uci": "a7a6", "san": "a6", "color": "black", "fen": FEN_DEPART},
    {"uci": "b5a4", "san": "Ba4", "color": "white", "fen": FEN_DEPART},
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


def _capturer_actions(page):
    page.evaluate(
        "() => { "
        "window._actionsCapturees = []; "
        "if (!window._sendActionOriginal) window._sendActionOriginal = window.sendAction; "
        "window.sendAction = (a) => { window._actionsCapturees.push(a); window._sendActionOriginal(a); }; "
        "}"
    )


def _dernieres_actions(page):
    return page.evaluate("() => window._actionsCapturees")


def _click_case(page, file_, rank):
    page.locator(f"#lp-{file_}-{rank}").click()


def _sans_debordement_horizontal(page):
    """Même motif que test_issue397_responsive_scaling_e2e.py — jamais de
    débordement HORIZONTAL (entièrement sous notre contrôle : une colonne
    de largeur fixe, --bd-size calculé ; jamais de barre de défilement
    latérale, quelle que soit la langue).

    Le débordement VERTICAL n'est PAS vérifié au niveau du document entier
    ici : mesuré avant tout ajout de l'issue #546 (git stash vers
    163bca2), #screen-lichess-puzzle déborde déjà verticalement à
    1366×768 (816px de contenu pour 768px de fenêtre) et, en allemand,
    déborde même à 1912×958 et 1805×923 (texte plus long d'un paragraphe
    pré-existant, lichess-puzzle-fen-actions) — un panneau tiers sous
    "Retour aux réglages" (#lichess-puzzle-series-strip, issue #390) pousse
    alors le bas de la page hors fenêtre, AVANT même la navigation de
    solution ajoutée ici. Ce débordement pré-existant est hors-périmètre de
    l'issue #546 (voir le rapport de clôture) : seul ce qui est
    explicitement demandé par l'issue est vérifié ci-dessous — l'échiquier
    et les boutons d'action (navigation solution comprise) restent
    atteignables sans défiler, voir _dans_la_fenetre ci-dessous."""
    return page.evaluate(
        "() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"
    )


def _dans_la_fenetre(page, selector, width, height):
    box = page.locator(selector).bounding_box()
    assert box is not None, f"{selector} introuvable ou invisible"
    assert box["x"] >= -1 and box["y"] >= -1
    assert box["x"] + box["width"] <= width + 1
    assert box["y"] + box["height"] <= height + 1


def _retour_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("() => sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


@pytest.fixture
def at_puzzle_virtuel_rate(at_menu):
    """Ouvre l'écran "Problème Lichess" en mode "Sur l'écran" et simule le
    premier raté déjà acquis (practice_active=True, can_view_solution=True)
    — point de départ commun à la plupart des tests de ce fichier."""
    page = at_menu
    _retour_menu(page)
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "lichess_puzzle_playing", "virtual": True,
        "fen": FEN_DEPART, "color": "white", "puzzle_id": "pzl1", "rating": 1500,
        "puzzle_index": 1, "puzzle_total": 1,
    })
    page.wait_for_selector("#screen-lichess-puzzle", state="visible", timeout=5000)
    _capturer_actions(page)
    _declencher_evenement_socket_client(page, "lichess_puzzle_move", {
        "fen": "rnbqkbnr/pppppppp/8/8/3P4/8/PPP1PPPP/RNBQKBNR", "uci": "d2d4",
        "san": "d4", "color": "white", "practice_miss": True,
    })
    _declencher_evenement_socket_client(page, "lichess_puzzle_result", {
        "win": False, "themes": ["fork"], "rating": 1500,
        "rating_before": 1500, "rating_after": 1496, "rating_diff": -4,
        "submit_pending": False, "submit_error_key": None,
        "can_view_solution": True, "practice_active": True,
    })
    page.wait_for_selector("#lichess-puzzle-result", state="visible", timeout=5000)
    yield page
    _retour_menu(page)


# ── Quitter à chaque moment (issue #546, point "Tester") ──────────────────

def test_quitter_retour_reglages_pendant_le_court_instant_apres_le_rate(at_puzzle_virtuel_rate):
    """"Retour aux réglages" reste disponible et fonctionnel PENDANT le
    court instant où le coup faux est encore affiché (avant même que le
    serveur n'envoie l'évènement de retour en arrière, volontairement non
    simulé ici) — aucun coup ni message ne doit déranger l'écran suivant."""
    page = at_puzzle_virtuel_rate
    page.locator("#screen-lichess-puzzle [data-action=\"back_config_lichess\"]").click()
    actions = _dernieres_actions(page)
    # Pas forcément la DERNIÈRE action capturée : l'écran de destination
    # (config_lichess_puzzle) déclenche lui-même un "lichess_network_check"
    # automatique (app_lichess.js, sans rapport avec cette issue) qui peut
    # atterrir juste après dans cette capture.
    assert {"type": "back_config_lichess"} in actions


def test_quitter_probleme_suivant_pendant_le_court_instant_apres_le_rate(at_puzzle_virtuel_rate):
    page = at_puzzle_virtuel_rate
    page.locator('[data-action="lichess_puzzle_next"]').click()
    actions = _dernieres_actions(page)
    assert {"type": "lichess_puzzle_next"} in actions


def test_quitter_pendant_que_la_solution_se_deroule(at_puzzle_virtuel_rate):
    """« Voir la solution » cliqué puis, PENDANT qu'elle se déroule (bannière
    "Solution en cours de démonstration" visible, suite PAS encore connue
    côté navigateur — aucun "lichess_puzzle_solution_list" simulé ici),
    retour aux réglages : ne doit jamais planter ni laisser de bannière
    fantôme."""
    page = at_puzzle_virtuel_rate
    page.locator("#lichess-puzzle-btn-solution").click()
    actions = _dernieres_actions(page)
    assert {"type": "lichess_puzzle_view_solution"} in actions

    _declencher_evenement_socket_client(page, "lichess_puzzle_solution_move", {
        "fen": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR", "san": "e4",
        "uci": "e2e4", "color": "white", "done": True,
    })
    page.wait_for_selector("#lichess-puzzle-solution-banner", state="visible", timeout=5000)

    page.locator("#screen-lichess-puzzle [data-action=\"back_config_lichess\"]").click()
    actions = _dernieres_actions(page)
    assert {"type": "back_config_lichess"} in actions


# ── Promotion pendant l'entraînement après un raté ─────────────────────────

def test_promotion_pendant_l_entrainement_apres_un_rate(at_menu):
    page = at_menu
    _retour_menu(page)
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "lichess_puzzle_playing", "virtual": True,
        "fen": FEN_PROMOTION, "color": "white", "puzzle_id": "pzl2", "rating": 1500,
    })
    page.wait_for_selector("#screen-lichess-puzzle", state="visible", timeout=5000)
    _capturer_actions(page)

    # Raté acquis sur un autre coup que la promotion (a7a8=Q) — le roi reste
    # la seule autre pièce qui bouge ici, donc "déplace le roi" (faux).
    _declencher_evenement_socket_client(page, "lichess_puzzle_move", {
        "fen": "8/P7/8/8/8/7K/k7/8", "uci": "h2h3", "san": "Kh3",
        "color": "white", "practice_miss": True,
    })
    _declencher_evenement_socket_client(page, "lichess_puzzle_result", {
        "win": False, "themes": ["promotion"], "rating": 1500,
        "rating_before": 1500, "rating_after": 1496, "rating_diff": -4,
        "submit_pending": False, "submit_error_key": None,
        "can_view_solution": True, "practice_active": True,
    })
    page.wait_for_selector("#lichess-puzzle-result", state="visible", timeout=5000)

    # L'entraînement reste jouable : le serveur redonne la main avec les
    # mêmes coups légaux (position inchangée par le coup faux ci-dessus).
    _declencher_evenement_socket_client(page, "lichess_puzzle_your_turn", {
        "legal_moves": {"a7": ["a8"]},
    })
    _click_case(page, 0, 6)  # a7
    _click_case(page, 0, 7)  # a8 — promotion
    page.locator("#virt-promo-overlay button:has-text('♛')").click()
    actions = _dernieres_actions(page)
    assert actions == [{"type": "lichess_puzzle_virtual_move", "from": "a7", "to": "a8", "promotion": "q"}]
    _retour_menu(page)


# ── Mat en une solution alternative, pendant l'entraînement + navigation ──

def test_mat_alternatif_pendant_l_entrainement_puis_navigation(at_menu):
    page = at_menu
    _retour_menu(page)
    fen_mat = "6pk/6p1/8/8/8/8/5Q2/7K w - - 0 1"
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "lichess_puzzle_playing", "virtual": True,
        "fen": fen_mat, "color": "white", "puzzle_id": "pzl3", "rating": 1500,
    })
    page.wait_for_selector("#screen-lichess-puzzle", state="visible", timeout=5000)
    _capturer_actions(page)

    _declencher_evenement_socket_client(page, "lichess_puzzle_move", {
        "fen": "6pk/6p1/8/8/5Q2/8/8/7K", "uci": "f2f5", "san": "Qf5",
        "color": "white", "practice_miss": True,
    })
    _declencher_evenement_socket_client(page, "lichess_puzzle_result", {
        "win": False, "themes": ["mate"], "rating": 1500,
        "rating_before": 1500, "rating_after": 1496, "rating_diff": -4,
        "submit_pending": False, "submit_error_key": None,
        "can_view_solution": True, "practice_active": True,
    })
    page.wait_for_selector("#lichess-puzzle-result", state="visible", timeout=5000)

    # Mat réel trouvé pendant l'entraînement, différent de la solution
    # officielle (f2h4) — accepté, termine l'entraînement.
    _declencher_evenement_socket_client(page, "lichess_puzzle_move", {
        "fen": "6pk/6p1/8/8/8/8/7Q/7K", "uci": "f2h2", "san": "Qh2#",
        "color": "white",
    })
    _declencher_evenement_socket_client(page, "lichess_puzzle_result", {
        "win": False, "themes": ["mate"], "rating": 1500,
        "rating_before": 1500, "rating_after": 1496, "rating_diff": -4,
        "submit_pending": False, "submit_error_key": None,
        "can_view_solution": False, "practice_active": False,
    })
    _declencher_evenement_socket_client(page, "lichess_puzzle_solution_list", {
        "fen_before": fen_mat,
        "moves": [{"uci": "f2h4", "san": "Qh4#", "color": "white", "fen": "6pk/6p1/7Q/8/8/8/8/7K"}],
    })
    page.wait_for_selector("#lichess-puzzle-solution-nav", state="visible", timeout=5000)
    # La liste navigable reste l'officielle (Qh4#) — jamais le mat alternatif
    # réellement joué (Qh2#). Feuille de partie (issue #549) : numéro et
    # coup dans des cellules distinctes.
    assert page.locator("#lichess-puzzle-solution-nav-list .lichess-puzzle-solution-num").inner_text() == "1."
    assert page.locator("#lichess-puzzle-solution-nav-list .lichess-puzzle-solution-move").inner_text() == "Qh4#"
    assert not page.locator("#lichess-puzzle-btn-solution").is_visible()
    _retour_menu(page)


# ── Dernier problème d'une séance / série enchaînée ────────────────────────

def test_dernier_probleme_de_seance_affiche_voir_le_bilan_meme_en_pratique(at_menu):
    """Issue #390/#409 (inchangé) : le libellé "Voir le bilan" (plutôt que
    "Problème suivant") ne dépend que de session_final/_puzzlePlayingSessionFinal
    — jamais de practice_active (issue #546) : vérifié conjointement ici."""
    page = at_menu
    _retour_menu(page)
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "lichess_puzzle_playing", "virtual": True,
        "fen": FEN_DEPART, "color": "white", "puzzle_id": "pzl4", "rating": 1500,
        "puzzle_index": 3, "puzzle_total": 3, "session_position": 3,
        "session_final": True, "series_number": 2, "series_count": 2,
    })
    page.wait_for_selector("#screen-lichess-puzzle", state="visible", timeout=5000)
    _declencher_evenement_socket_client(page, "lichess_puzzle_result", {
        "win": False, "themes": ["fork"], "rating": 1500,
        "rating_before": 1500, "rating_after": 1496, "rating_diff": -4,
        "submit_pending": False, "submit_error_key": None,
        "can_view_solution": True, "practice_active": True,
    })
    texte_attendu = page.evaluate("() => t('lichess.puzzle.voir_bilan')")
    page.wait_for_function(
        "(attendu) => document.getElementById('lichess-puzzle-btn-next').textContent === attendu",
        arg=texte_attendu, timeout=5000,
    )
    _retour_menu(page)


# ── Mesures d'écran (issue #546) — 4 résolutions × {fr, de}, longue solution ─

@pytest.fixture
def _viewport_restaure(at_menu):
    locale_initiale = at_menu.evaluate("() => i18n.locale()")
    yield at_menu
    _retour_menu(at_menu)
    at_menu.evaluate("(l) => i18n.load(l)", locale_initiale)
    at_menu.set_viewport_size(_VIEWPORT_DEFAUT)


@pytest.mark.parametrize("langue", ["fr", "de"])
@pytest.mark.parametrize("width,height", _RESOLUTIONS)
def test_mesure_ecran_solution_longue_sans_defilement(_viewport_restaure, width, height, langue):
    page = _viewport_restaure
    page.set_viewport_size({"width": width, "height": height})
    page.evaluate("(l) => i18n.load(l)", langue)

    _retour_menu(page)
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "lichess_puzzle_playing", "virtual": True,
        "fen": FEN_DEPART, "color": "white", "puzzle_id": "pzl_mesure", "rating": 1500,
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
        "fen_before": FEN_DEPART, "moves": _LONGUE_SOLUTION_MOVES,
    })
    page.wait_for_selector("#lichess-puzzle-solution-nav", state="visible", timeout=5000)
    page.wait_for_function(
        "(n) => document.querySelectorAll('#lichess-puzzle-solution-nav-list .lichess-puzzle-solution-move').length === n",
        arg=len(_LONGUE_SOLUTION_MOVES), timeout=5000,
    )

    screenshot_path = (
        f"/tmp/alchess_issue546_mesure_{width}x{height}_{langue}.png"
    )
    page.screenshot(path=screenshot_path)

    assert _sans_debordement_horizontal(page), (
        f"Débordement horizontal à {width}x{height} en {langue}"
    )
    # Exigence de l'issue #546 : l'échiquier et les boutons restent
    # visibles sans défiler (voir _sans_debordement_horizontal ci-dessus
    # pour ce qui n'est délibérément PAS vérifié ici, hors périmètre).
    # "Voir la solution" déjà masqué ici (can_view_solution: False, suite
    # déjà entièrement connue/affichée) — jamais vérifié dans ce scénario.
    _dans_la_fenetre(page, "#board-lichess-puzzle", width, height)
    _dans_la_fenetre(page, ".lichess-puzzle-solution-nav-controls", width, height)
    _dans_la_fenetre(page, "#lichess-puzzle-btn-next", width, height)
    _dans_la_fenetre(page, "#screen-lichess-puzzle .btn-continuer[data-action='back_config_lichess']", width, height)
    # Boutons de navigation compacts (issue #546, docs/contexte/interface.md)
    # — jamais `.btn` width:100% par défaut (un seul par ligne) : les 4
    # doivent tenir sur une seule rangée, largeur bornée.
    nav_box = page.locator(".lichess-puzzle-solution-nav-controls").bounding_box()
    for btn_id in ("lichess-puzzle-nav-start", "lichess-puzzle-nav-prev",
                   "lichess-puzzle-nav-next", "lichess-puzzle-nav-end"):
        btn_box = page.locator(f"#{btn_id}").bounding_box()
        assert btn_box["width"] < nav_box["width"], (
            f"#{btn_id} occupe toute la largeur de la rangée à {width}x{height} en {langue}"
        )

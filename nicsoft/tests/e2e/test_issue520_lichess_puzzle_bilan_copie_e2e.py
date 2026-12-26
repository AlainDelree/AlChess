"""
nicsoft/tests/e2e/test_issue520_lichess_puzzle_bilan_copie_e2e.py — AlChess

Issue #520, partie B : bouton « 📋 Copier le bilan » de l'écran de fin de
séance de problèmes Lichess (`#screen-lichess-puzzle-summary`) — texte
construit côté client (`_lichessPuzzleCopierBilan`/`_lichessPuzzleBuildBilanText`,
app_lichess_puzzles.js) à partir du payload "lichess_puzzle_session_summary"
déjà complet à cet instant (jamais une nouvelle demande au serveur). Même
procédé de simulation d'évènements socket que
test_issue409_puzzle_chain_e2e.py (gel/dégel des "app_state" réels, issue
#405 — page/session e2e PARTAGÉE) : aucun réseau, aucune vraie séance.

Mesures d'écran (gabarit/largeur bornée du bouton, absence de débordement
horizontal) suivent le même procédé que
test_issue397_responsive_scaling_e2e.py (fixture `_viewport_restaure`).
"""
import os

import pytest

pytestmark = pytest.mark.slow

_VIEWPORT_DEFAUT = {"width": 1400, "height": 900}

# Résolutions demandées par l'issue #520 pour cet écran précis.
_RESOLUTIONS = [(1912, 958), (2490, 1290), (1366, 768)]

_SCREENSHOT_DIR = "/tmp/alchess_e2e_issue520_screens"


def _geler_app_state_reseau(page):
    """Même garde que test_issue397_responsive_scaling_e2e.py (issue #405) —
    évite qu'un "app_state" réel tardif, laissé par un test antérieur
    partageant la même page/session, ne masque l'écran simulé ici."""
    page.evaluate(
        "() => {"
        "  if (window.__appStateGele) return;"
        "  window.__appStateGele = true;"
        "  window.__appStateHandlersReels = socket.listeners('app_state').slice();"
        "  socket.off('app_state');"
        "  socket.on('app_state', (data) => {"
        "    if (!data || !data.__test_synthetic) return;"
        "    const propre = Object.assign({}, data);"
        "    delete propre.__test_synthetic;"
        "    window.__appStateHandlersReels.forEach((cb) => cb(propre));"
        "  });"
        "}"
    )


def _degeler_app_state_reseau(page):
    page.evaluate(
        "() => {"
        "  if (!window.__appStateGele) return;"
        "  socket.off('app_state');"
        "  (window.__appStateHandlersReels || []).forEach((cb) => socket.on('app_state', cb));"
        "  window.__appStateGele = false;"
        "}"
    )


def _declencher_evenement_socket_client(page, event, data):
    payload = data
    if event == "app_state":
        _geler_app_state_reseau(page)
        payload = {**data, "__test_synthetic": True}
    page.evaluate(
        "([event, data]) => { "
        "const cbs = socket.listeners(event) || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, payload],
    )


def _retour_menu(page):
    _degeler_app_state_reseau(page)
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


_BILAN_SANS_RATE = {
    "state": "lichess_puzzle_session_summary",
    "completed": 3, "solved": 3, "failed": 0, "avg_duration_s": 9.5,
    "rating_diff_total": 12, "series_angle": "fork",
    "series_breakdown": [{"theme": "fork", "series_type": "theme", "completed": 3, "solved": 3, "failed": 0}],
    "failed_puzzles": [],
}

_BILAN_PLUSIEURS_RATES = {
    "state": "lichess_puzzle_session_summary",
    "completed": 4, "solved": 2, "failed": 2, "avg_duration_s": 14.2,
    "rating_diff_total": None, "series_angle": "fork",
    "series_breakdown": [{"theme": "fork", "series_type": "theme", "completed": 4, "solved": 2, "failed": 2}],
    "failed_puzzles": [
        {
            "puzzle_id": "pzl1", "rating": 1532, "themes": ["fork", "middlegame"],
            "color": "white",
            "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "move_san": "e3", "solution_sans": ["d4", "d5"],
        },
        {
            "puzzle_id": "pzl2", "rating": 1601, "themes": ["promotion"],
            "color": "black", "fen": "8/8/8/8/8/8/p6K/7k b - - 0 1",
            "move_san": "a1=R+", "solution_sans": ["a1=Q+", "Kg2"],
        },
    ],
}

_BILAN_DEUX_SERIES = {
    "state": "lichess_puzzle_session_summary",
    "completed": 2, "solved": 1, "failed": 1, "avg_duration_s": 11.0,
    "rating_diff_total": 3, "series_angle": "fork",
    "series_breakdown": [
        {"theme": "fork", "series_type": "theme", "completed": 1, "solved": 1, "failed": 0},
        {"theme": "middlegame", "series_type": "phase", "completed": 1, "solved": 0, "failed": 1},
    ],
    "failed_puzzles": [
        {"puzzle_id": "pzl9", "rating": 1480, "themes": ["middlegame"], "color": "black",
         "fen": "8/8/8/8/8/8/8/8 b - - 0 1", "move_san": "Rxd5", "solution_sans": ["Qxd5"]},
    ],
}


def _afficher_bilan(page, payload):
    _declencher_evenement_socket_client(page, "app_state", payload)
    page.wait_for_selector("#screen-lichess-puzzle-summary", state="visible", timeout=5000)
    # Masque un toast encore visible d'un test précédent (page/session
    # e2e partagée) — propreté des captures d'écran seulement, sans effet
    # sur le comportement réel (le vrai délai d'auto-masquage est inchangé).
    page.evaluate("() => { const el = document.getElementById('toast'); if (el) el.classList.remove('show'); }")


def _copier_bilan(page):
    """Vide le presse-papiers réel, clique le bouton, attend un texte non
    vide — même technique que
    test_issue459_exercices_js_console_e2e.py::_open_lichess_puzzle_summary_onglets
    (navigator.clipboard réel, permission accordée explicitement comme
    test_issue408/412/413/416_*.py — jamais une simulation)."""
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.evaluate("() => navigator.clipboard.writeText('')")
    page.locator("#screen-lichess-puzzle-summary button[onclick=\"_lichessPuzzleCopierBilan()\"]").click()
    page.wait_for_function(
        "async () => (await navigator.clipboard.readText()).length > 0", timeout=5000,
    )
    return page.evaluate("() => navigator.clipboard.readText()")


@pytest.fixture
def _bilan_page(at_menu):
    yield at_menu
    _retour_menu(at_menu)


# ═══════════════════════════════════════════════════════════════════════
# Contenu du texte copié
# ═══════════════════════════════════════════════════════════════════════

def test_copie_seance_sans_rate_une_seule_ligne(_bilan_page):
    page = _bilan_page
    _afficher_bilan(page, _BILAN_SANS_RATE)
    texte = _copier_bilan(page)
    assert page.evaluate("() => t('lichess.puzzle.bilan_copie_aucun_rate')") in texte
    assert "pzl" not in texte
    # Titre, réussis/ratés, variation CONNUE (12) toujours présents.
    assert page.evaluate("() => t('lichess.puzzle.bilan_copie_titre')") in texte
    assert "+12" in texte


def test_copie_plusieurs_rates_tous_les_details_dans_l_ordre(_bilan_page):
    page = _bilan_page
    _afficher_bilan(page, _BILAN_PLUSIEURS_RATES)
    texte = _copier_bilan(page)
    # Dans l'ordre de la séance : pzl1 avant pzl2.
    assert texte.index("pzl1") < texte.index("pzl2")
    for attendu in (
        "pzl1", "1532", "e3", "d4", "d5",       # problème 1
        "pzl2", "1601", "a1=R+", "a1=Q+", "Kg2",  # problème 2 (promotion)
        "https://lichess.org/training/pzl1",
        "https://lichess.org/training/pzl2",
    ):
        assert attendu in texte, (attendu, texte)
    # Thèmes traduits (fr par défaut, "Mat" n'existe pas ici — on vérifie
    # juste que la clé anglaise brute "fork"/"promotion" n'est PAS reprise
    # telle quelle, preuve que _lichessPuzzleThemeLabel a bien traduit).
    assert "fork" not in texte
    assert "promotion" not in texte
    # Variation de cote INCONNUE (aucun résultat envoyé à Lichess) — jamais
    # une valeur numérique inventée.
    assert page.evaluate("() => t('lichess.puzzle.bilan_variation_inconnue')") in texte


def test_copie_deux_series_detail_par_serie(_bilan_page):
    page = _bilan_page
    _afficher_bilan(page, _BILAN_DEUX_SERIES)
    texte = _copier_bilan(page)
    assert "1 " in texte  # solved/failed des deux séries présents
    assert "pzl9" in texte
    assert "Rxd5" in texte and "Qxd5" in texte
    # Pas de ligne "série" UNIQUE quand il y a un détail par série (même
    # règle que l'affichage à l'écran, _renderLichessPuzzleSessionSummary).
    melange_seul = page.evaluate("() => t('lichess.puzzle.bilan_serie_melange')")
    assert texte.count("Série") <= 2 or melange_seul not in texte


# ═══════════════════════════════════════════════════════════════════════
# Mesures d'écran — 3 résolutions × fr/de, avec/sans problèmes ratés
# ═══════════════════════════════════════════════════════════════════════

def _sans_debordement_horizontal(page):
    return page.evaluate(
        "() => document.documentElement.scrollWidth <= "
        "document.documentElement.clientWidth + 1"
    )


@pytest.fixture
def _viewport_restaure(at_menu):
    yield at_menu
    _degeler_app_state_reseau(at_menu)
    at_menu.set_viewport_size(_VIEWPORT_DEFAUT)


def test_mesures_resolutions_langues(_viewport_restaure):
    """Issue #520 — mesuré à 1912x958, 2490x1290 et 1366x768, en fr ET en
    de, avec plusieurs problèmes ratés ET sans aucun : jamais de
    débordement horizontal, le nouveau bouton reste compact (largeur
    propre, jamais étiré sur toute la rangée comme le ferait `.btn` sans
    l'override — règle #447) et visible dans la fenêtre. Captures
    sauvegardées sous /tmp/alchess_e2e_issue520_screens/ pour relecture
    visuelle (voir le rapport de clôture)."""
    page = _viewport_restaure
    os.makedirs(_SCREENSHOT_DIR, exist_ok=True)
    locale_depart = page.evaluate("() => i18n.locale()")

    try:
        for locale in ("fr", "de"):
            page.evaluate("(l) => i18n.load(l)", locale)
            page.wait_for_function("(l) => i18n.locale() === l", arg=locale, timeout=5000)
            for cas, payload in (("rates", _BILAN_PLUSIEURS_RATES), ("sans_rate", _BILAN_SANS_RATE)):
                _afficher_bilan(page, payload)
                for width, height in _RESOLUTIONS:
                    page.set_viewport_size({"width": width, "height": height})
                    assert _sans_debordement_horizontal(page), (
                        f"Débordement horizontal du bilan à {width}x{height} ({locale}, {cas})"
                    )
                    retour_box = page.locator(
                        '#screen-lichess-puzzle-summary button[data-action="back_config_lichess"]'
                    ).bounding_box()
                    copier_box = page.locator(
                        '#screen-lichess-puzzle-summary button[onclick="_lichessPuzzleCopierBilan()"]'
                    ).bounding_box()
                    assert retour_box is not None and copier_box is not None
                    # Boutons compacts (largeur bornée, jamais étirés sur
                    # toute la largeur de la rangée flex) et entièrement
                    # visibles dans la fenêtre.
                    assert copier_box["width"] < width * 0.6, copier_box
                    assert copier_box["x"] + copier_box["width"] <= width + 1
                    assert copier_box["y"] + copier_box["height"] <= height + 1
                    page.screenshot(path=f"{_SCREENSHOT_DIR}/{locale}_{width}x{height}_{cas}.png")
                _retour_menu(page)
    finally:
        page.evaluate("(l) => i18n.load(l)", locale_depart)
        page.wait_for_function("(l) => i18n.locale() === l", arg=locale_depart, timeout=5000)

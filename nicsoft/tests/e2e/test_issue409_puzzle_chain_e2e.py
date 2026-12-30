"""
nicsoft/tests/e2e/test_issue409_puzzle_chain_e2e.py — AlChess

Issue #409 : écran de problèmes Lichess — enchaîner une série par thème
puis une série par phase de jeu (milieu de partie), un seul bilan commun,
sans limite de temps. Même procédé que les autres tests e2e des problèmes
(test_issue390_puzzle_fairplay_e2e.py, test_issue389_puzzle_theme_sort_e2e.py) :
aucun réseau réel, aucun échiquier physique — les évènements normalement
envoyés par le serveur sont simulés en invoquant directement les callbacks
déjà enregistrées par `socket.on(...)` dans app.js.

Page/session e2e PARTAGÉE (voir docs/contexte/architecture.md) : chaque
test ramène la page à l'état de base ("pas d'échiquier", onglet par
défaut) en terminant par un retour au menu."""
import pytest

pytestmark = pytest.mark.slow

FEN_PROBLEME = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 2"


def _declencher_evenement_socket_client(page, event, data):
    # Repli sur le listener réel SAUVEGARDÉ (voir at_config_lichess
    # ci-dessous, même procédé que
    # test_issue389_puzzle_theme_sort_e2e.py::_declencher_evenement_socket_client)
    # quand ce même évènement a été détaché pour la durée du test.
    page.evaluate(
        "([event, data]) => { "
        "const attaches = socket.listeners(event) || []; "
        "const cbs = attaches.length ? attaches : (window['__real409_' + event] || []); "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, data],
    )


def _retour_menu(page):
    page.evaluate("() => { sendAction({type: 'back_menu'}); }")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _go_menu(page):
    if not page.locator("#screen-menu").is_visible():
        _retour_menu(page)


class _locale_anglais:
    """Page/session e2e partagée par TOUTE la suite (voir le docstring de
    ce module) : la langue courante est un état GLOBAL qui dépend de ce
    que le test précédent (collecté avant ce fichier) a laissé — jamais
    garanti. Même procédé que
    test_issue393_point2_lichess_messages_traduits.py : force l'anglais
    (texte attendu déterministe) et restaure le français (convention de
    base de ce dépôt pour la session partagée) en sortie, même en cas
    d'échec de l'assertion."""

    def __init__(self, page):
        self.page = page

    def __enter__(self):
        self.page.evaluate("(l) => i18n.load(l)", "en")
        return self.page

    def __exit__(self, *exc):
        self.page.evaluate("(l) => i18n.load(l)", "fr")


# ═══════════════════════════════════════════════════════════════════════
# Écran de réglages — case « Enchaîner … » (config_lichess)
# ═══════════════════════════════════════════════════════════════════════

@pytest.fixture
def at_config_lichess(at_menu):
    """Détache "config_data" pour la durée de chaque test (même procédé que
    test_issue389_puzzle_theme_sort_e2e.py::_detacher_dashboard_et_config_data_reels) —
    le vrai serveur de test répond réellement à "config_get" (émis par
    app.js dès l'entrée sur config_lichess) ; sans ce détachement, cette
    réponse réelle (chain désactivée par défaut) arrive de façon non
    déterministe et écrase l'état injecté par le test (constaté : élément
    masqué/valeur par défaut au moment de l'assertion)."""
    page = at_menu
    page.evaluate(
        "() => { window.__real409_config_data = socket.listeners('config_data').slice(); "
        "socket.off('config_data'); }"
    )
    # Issue #543 : ouvre désormais l'écran « Puzzles », séparé de l'écran
    # « Parties en ligne » — nom de fixture conservé par simplicité.
    page.evaluate("sendAction({type: 'mode', value: 'lichess_puzzle'})")
    page.wait_for_selector("#screen-config-lichess-puzzle", state="visible", timeout=5000)
    yield page
    page.evaluate(
        "() => { (window.__real409_config_data || []).forEach((cb) => socket.on('config_data', cb)); "
        "delete window.__real409_config_data; }"
    )
    # Certains tests de ce module déclenchent un VRAI `config_save` (via
    # lichessTogglePuzzleChain/lichessSavePuzzleChainCounts, appelés
    # directement) qui persiste dans data/config.json du serveur de test —
    # remis aux valeurs par défaut pour ne jamais influencer le test
    # suivant (aucun état résiduel, comme demandé par l'énoncé #409).
    page.evaluate(
        "() => { socket.emit('config_save', { "
        "lichess_puzzle_chain_enabled: false, "
        "lichess_puzzle_chain_theme_count: 10, "
        "lichess_puzzle_chain_phase_count: 10 }); }"
    )
    _go_menu(page)


def _injecter_config(page, **overrides):
    payload = {
        "lichess_puzzle_series_mode": "mix", "lichess_puzzle_theme": "",
        "lichess_puzzle_phase": "middlegame",
        "lichess_puzzle_chain_enabled": False,
        "lichess_puzzle_chain_theme_count": 10,
        "lichess_puzzle_chain_phase_count": 10,
    }
    payload.update(overrides)
    _declencher_evenement_socket_client(page, "config_data", payload)
    return page


def test_enchainement_desactive_affiche_les_reglages_simples(at_config_lichess):
    page = _injecter_config(at_config_lichess, lichess_puzzle_chain_enabled=False)
    assert not page.locator("#lichess-puzzle-chain-toggle").is_checked()
    assert page.locator("#cfg-lichess-puzzle-serie-mode-row").is_visible()
    assert page.locator("#cfg-lichess-puzzle-session-size-row").is_visible()
    assert not page.locator("#cfg-lichess-puzzle-chain-counts").is_visible()


def test_enchainement_active_masque_les_reglages_simples_et_affiche_les_comptes(at_config_lichess):
    page = _injecter_config(
        at_config_lichess, lichess_puzzle_chain_enabled=True,
        lichess_puzzle_chain_theme_count=7, lichess_puzzle_chain_phase_count=12,
    )
    assert page.locator("#lichess-puzzle-chain-toggle").is_checked()
    assert not page.locator("#cfg-lichess-puzzle-serie-mode-row").is_visible()
    assert not page.locator("#cfg-lichess-puzzle-session-size-row").is_visible()
    # Le sélecteur de thème reste accessible (série 1), jamais celui de phase
    # (série 2 figée sur "milieu de partie").
    assert page.locator("#cfg-lichess-puzzle-theme-row").is_visible()
    assert not page.locator("#cfg-lichess-puzzle-phase-row").is_visible()
    chain_counts = page.locator("#cfg-lichess-puzzle-chain-counts")
    assert chain_counts.is_visible()
    assert page.locator("#cfg-lichess-puzzle-chain-theme-count").input_value() == "7"
    assert page.locator("#cfg-lichess-puzzle-chain-phase-count").input_value() == "12"


def test_cocher_la_case_bascule_immediatement_laffichage(at_config_lichess):
    page = _injecter_config(at_config_lichess, lichess_puzzle_chain_enabled=False)
    assert page.locator("#cfg-lichess-puzzle-serie-mode-row").is_visible()
    page.evaluate("() => { lichessTogglePuzzleChain(true); }")
    assert not page.locator("#cfg-lichess-puzzle-serie-mode-row").is_visible()
    assert page.locator("#cfg-lichess-puzzle-chain-counts").is_visible()
    page.evaluate("() => { lichessTogglePuzzleChain(false); }")
    assert page.locator("#cfg-lichess-puzzle-serie-mode-row").is_visible()
    assert not page.locator("#cfg-lichess-puzzle-chain-counts").is_visible()


def test_saisie_des_comptes_bornee_minimum_1_maximum_50(at_config_lichess):
    page = _injecter_config(at_config_lichess, lichess_puzzle_chain_enabled=True)
    theme_count = page.locator("#cfg-lichess-puzzle-chain-theme-count")
    phase_count = page.locator("#cfg-lichess-puzzle-chain-phase-count")
    theme_count.fill("0")
    phase_count.fill("999")
    page.evaluate("() => { lichessSavePuzzleChainCounts(); }")
    assert theme_count.input_value() == "1"      # minimum 1 (pas de "sans limite" en enchaînement)
    assert phase_count.input_value() == "50"     # maximum borné


# ═══════════════════════════════════════════════════════════════════════
# Écran « Problème Lichess » en cours — indicateur « Série X sur Y »
# ═══════════════════════════════════════════════════════════════════════

def _lancer_probleme(page, extra=None):
    payload = {
        "state": "lichess_puzzle_playing",
        "fen": FEN_PROBLEME, "color": "black",
        "puzzle_id": "pzl_e2e_409", "rating": 1500,
        "puzzle_index": 1, "puzzle_total": 2,
        "player_rating": 1500,
        "setup_fen": FEN_PROBLEME,
        "series_theme": "", "series_type": "mix",
        "series_number": 1, "series_count": 1,
        "session_position": 1, "session_final": False,
    }
    if extra:
        payload.update(extra)
    _declencher_evenement_socket_client(page, "app_state", payload)
    page.wait_for_selector("#screen-lichess-puzzle", state="visible", timeout=5000)
    return page


def test_serie_1_sur_2_affichee_avec_le_theme(at_menu):
    with _locale_anglais(at_menu) as page:
        page = _lancer_probleme(page, extra={
            "series_theme": "fork", "series_type": "theme",
            "series_number": 1, "series_count": 2,
        })
        label = page.locator("#lichess-puzzle-series-label").text_content()
        assert "Series 1 of 2" in label
        assert "Theme" in label
        assert "Fork" in label
        _retour_menu(page)


def test_serie_2_sur_2_affichee_avec_la_phase_milieu_de_partie(at_menu):
    with _locale_anglais(at_menu) as page:
        page = _lancer_probleme(page, extra={
            "series_theme": "middlegame", "series_type": "phase",
            "series_number": 2, "series_count": 2,
            "puzzle_index": 1, "puzzle_total": 3, "session_position": 11,
        })
        label = page.locator("#lichess-puzzle-series-label").text_content()
        assert "Series 2 of 2" in label
        assert "Phase" in label
        assert "Middlegame" in label
        counter = page.locator("#lichess-puzzle-counter").text_content()
        # Le compteur "Problème X / N" reste celui de la série EN COURS,
        # jamais celui de toute la séance (issue #409).
        assert "1" in counter and "3" in counter
        _retour_menu(page)


def test_seance_simple_nafffiche_aucun_numero_de_serie(at_menu):
    """series_count absent/1 (comportement d'avant cette issue) — jamais
    de "Série X sur Y" affiché."""
    with _locale_anglais(at_menu) as page:
        page = _lancer_probleme(page, extra={"series_theme": "fork", "series_type": "theme"})
        label = page.locator("#lichess-puzzle-series-label").text_content()
        assert "Series" not in label or "of" not in label
        assert "Theme" in label
        _retour_menu(page)


# ═══════════════════════════════════════════════════════════════════════
# Libellé du bouton de fin de problème — session_final (issue #409)
# ═══════════════════════════════════════════════════════════════════════

def _terminer_probleme(page, win=True):
    _declencher_evenement_socket_client(page, "lichess_puzzle_result", {
        "win": win, "themes": [], "rating": 1500, "rating_before": 1500,
        "rating_after": 1500, "rating_diff": 0, "submit_pending": False,
        "submit_error_key": None, "can_view_solution": False,
    })
    return page


def test_voir_le_bilan_seulement_quand_session_final_est_vrai(at_menu):
    with _locale_anglais(at_menu) as page:
        # Dernier problème de la série 1 (sur 2) — PAS le dernier de la
        # séance : "Problème suivant", jamais "Voir le bilan".
        page = _lancer_probleme(page, extra={
            "series_number": 1, "series_count": 2, "session_final": False,
            "puzzle_index": 2, "puzzle_total": 2,
        })
        _terminer_probleme(page)
        assert page.locator("#lichess-puzzle-btn-next").text_content() == "▶ Next puzzle"
        _retour_menu(page)

        # Dernier problème de la série 2 (dernière série) : "Voir le bilan".
        page = _lancer_probleme(page, extra={
            "series_number": 2, "series_count": 2, "session_final": True,
            "puzzle_index": 3, "puzzle_total": 3,
        })
        _terminer_probleme(page)
        assert page.locator("#lichess-puzzle-btn-next").text_content() == "🏁 View summary"
        _retour_menu(page)


# ═══════════════════════════════════════════════════════════════════════
# Écran de bilan — détail par série (issue #409)
# ═══════════════════════════════════════════════════════════════════════

def _afficher_bilan(page, **overrides):
    payload = {
        "state": "lichess_puzzle_session_summary",
        "completed": 2, "solved": 2, "failed": 0, "avg_duration_s": 10.0,
        "rating_diff_total": 8, "failed_puzzles": [],
        "series_angle": "fork",
        "series_breakdown": [
            {"theme": "fork", "series_type": "theme", "completed": 1, "solved": 1, "failed": 0},
            {"theme": "middlegame", "series_type": "phase", "completed": 1, "solved": 1, "failed": 0},
        ],
    }
    payload.update(overrides)
    _declencher_evenement_socket_client(page, "app_state", payload)
    page.wait_for_selector("#screen-lichess-puzzle-summary", state="visible", timeout=5000)
    return page


def test_bilan_enchainement_affiche_le_detail_par_serie(at_menu):
    with _locale_anglais(at_menu) as page:
        page = _afficher_bilan(page)
        assert not page.locator("#lichess-puzzle-summary-serie").is_visible()
        breakdown = page.locator("#lichess-puzzle-summary-series-breakdown")
        assert breakdown.is_visible()
        items = breakdown.locator("li")
        assert items.count() == 2
        first = items.nth(0).text_content()
        assert "Fork" in first
        assert "1 solved" in first and "0 failed" in first
        second = items.nth(1).text_content()
        assert "Middlegame" in second
        assert "1 solved" in second and "0 failed" in second
        # Totaux CUMULÉS (un seul bilan commun), jamais seulement la
        # dernière série.
        assert page.locator("#lichess-puzzle-summary-solved").text_content() == "2"
        _retour_menu(page)


def test_bilan_seance_simple_garde_laffichage_dune_seule_ligne(at_menu):
    """Une séance simple (un seul élément dans series_breakdown, ou champ
    absent) garde l'affichage d'avant cette issue — jamais de liste de
    détail pour une seule série."""
    with _locale_anglais(at_menu) as page:
        page = _afficher_bilan(page, series_breakdown=[
            {"theme": "fork", "series_type": "theme", "completed": 2, "solved": 2, "failed": 0},
        ])
        assert page.locator("#lichess-puzzle-summary-serie").is_visible()
        assert "Fork" in page.locator("#lichess-puzzle-summary-serie").text_content()
        assert not page.locator("#lichess-puzzle-summary-series-breakdown").is_visible()
        _retour_menu(page)


def test_bilan_sans_champ_series_breakdown_retrocompatible(at_menu):
    """Un payload sans `series_breakdown` du tout (ancien format,
    hypothétique) ne doit jamais faire planter le rendu — repli sur la
    ligne unique, comme avant cette issue."""
    payload = {
        "state": "lichess_puzzle_session_summary",
        "completed": 1, "solved": 1, "failed": 0, "avg_duration_s": 5.0,
        "rating_diff_total": 3, "failed_puzzles": [], "series_angle": "",
    }
    _declencher_evenement_socket_client(at_menu, "app_state", payload)
    at_menu.wait_for_selector("#screen-lichess-puzzle-summary", state="visible", timeout=5000)
    assert at_menu.locator("#lichess-puzzle-summary-serie").is_visible()
    assert not at_menu.locator("#lichess-puzzle-summary-series-breakdown").is_visible()
    _retour_menu(at_menu)

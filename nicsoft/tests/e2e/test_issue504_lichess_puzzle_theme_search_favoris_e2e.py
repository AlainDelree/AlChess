"""
nicsoft/tests/e2e/test_issue504_lichess_puzzle_theme_search_favoris_e2e.py
— AlChess

Issue #504 : écran de réglages des problèmes Lichess — la liste déroulante
des 70 thèmes (#389/#393) est remplacée par une liste visible avec
recherche et favoris (étoile). Ce fichier vérifie, sur l'écran réel :

  1. la recherche filtre pendant la frappe, insensible à la casse et aux
     accents ;
  2. le thème choisi reste affiché au-dessus de la liste même caché par la
     recherche ;
  3. un clic sur une étoile ne change jamais le thème choisi ;
  4. l'ordre (#389) est conservé dans chaque groupe (favoris, puis les
     autres), sans doublon ;
  5. les favoris mémorisés survivent à une nouvelle ouverture de l'écran
     (config_data rejoué, comme après un rechargement de page) ;
  6. la recherche est vide à chaque nouvelle ouverture de l'écran, et
     Entrée choisit le thème s'il n'en reste qu'un, sans jamais lancer de
     séance ;
  7. aucun résultat -> message dédié, liste vide.

Même procédé de détachement des évènements réels ("lichess_puzzle_dashboard"
et "config_data") que test_issue389_puzzle_theme_sort_e2e.py — sans réseau
ni échiquier réel (serveur de test ALCHESS_SKIP_BOARD=1, jeton toujours
vide)."""
import pytest

pytestmark = pytest.mark.slow

THEME_LIST = "#cfg-lichess-puzzle-theme-list"
ROW = f"{THEME_LIST} .lichess-puzzle-theme-row"
SEARCH_INPUT = "#cfg-lichess-puzzle-theme-search"


def _declencher_evenement_socket_client(page, event, data):
    page.evaluate(
        "([event, data]) => { "
        "const attaches = socket.listeners(event) || []; "
        "const cbs = attaches.length ? attaches : (window['__real504_' + event] || []); "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, data],
    )


@pytest.fixture(scope="module", autouse=True)
def _detacher_dashboard_et_config_data_reels(page):
    page.evaluate(
        "() => { "
        "['lichess_puzzle_dashboard', 'config_data'].forEach((ev) => { "
        "window['__real504_' + ev] = socket.listeners(ev).slice(); "
        "socket.off(ev); "
        "}); "
        "}"
    )
    yield
    page.evaluate(
        "() => { "
        "['lichess_puzzle_dashboard', 'config_data'].forEach((ev) => { "
        "(window['__real504_' + ev] || []).forEach((cb) => socket.on(ev, cb)); "
        "delete window['__real504_' + ev]; "
        "}); "
        "}"
    )


def go_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _enter_config_lichess(page, favorite_themes=None):
    page.evaluate("sendAction({type: 'mode', value: 'lichess_puzzle'})")
    page.wait_for_selector("#screen-config-lichess-puzzle", state="visible", timeout=5000)
    _declencher_evenement_socket_client(page, "config_data", {
        "lichess_puzzle_series_mode": "theme", "lichess_puzzle_theme": "", "lichess_puzzle_phase": "middlegame",
        "lichess_puzzle_favorite_themes": favorite_themes or [],
    })
    _declencher_evenement_socket_client(page, "lichess_puzzle_dashboard", {
        "available": False, "themes": {}, "default_theme": "",
    })
    # Série "Thème" (sinon #cfg-lichess-puzzle-theme-row reste display:none,
    # voir _lichessPuzzleUpdateSeriesModeButtonsUI) — nécessaire pour que la
    # liste visible soit réellement cliquable par Playwright (contrairement
    # à une simple lecture de DOM caché, un vrai clic exige la visibilité).
    page.wait_for_selector("#cfg-lichess-puzzle-theme-row", state="visible", timeout=5000)


@pytest.fixture
def at_config_lichess(at_menu):
    page = at_menu
    _enter_config_lichess(page)
    yield page
    go_menu(page)


def _row_keys(page, selector=ROW):
    return page.eval_on_selector_all(selector, "rows => rows.map(r => r.dataset.key)")


def _select_theme(page, key):
    page.click(f'{THEME_LIST} li[data-key="{key}"] .lichess-puzzle-theme-select-btn')


def _toggle_star(page, key):
    page.click(f'{THEME_LIST} li[data-key="{key}"] .lichess-puzzle-theme-star-btn')


def _type_search(page, text):
    page.fill(SEARCH_INPUT, text)


# ═══════════════════════════════════════════════════════════════════════
# 0. Fonctions pures (aucun DOM/socket) — _lichessPuzzleNormalizeSearchText
#    et _lichessPuzzleFilterAndGroupThemeKeys, sur le modèle de
#    _lichessPuzzleSortThemeKeys (test_issue389_puzzle_theme_sort_e2e.py).
# ═══════════════════════════════════════════════════════════════════════

def test_normalize_search_text_accents_casse_apostrophes(page):
    assert page.evaluate("() => _lichessPuzzleNormalizeSearchText('Mat à l\\u2019étouffée')") == \
        page.evaluate("() => _lichessPuzzleNormalizeSearchText(\"MAT A L'ETOUFFEE\")")


def test_filter_and_group_favoris_dabord_sans_doublon(page):
    result = page.evaluate(
        """() => _lichessPuzzleFilterAndGroupThemeKeys(
            ['mate', 'skewer', 'pin', 'fork'], ['pin', 'fork'], (key) => key, '',
        )"""
    )
    assert result["favorites"] == ["pin", "fork"]
    assert result["others"] == ["mate", "skewer"]
    assert not (set(result["favorites"]) & set(result["others"]))


def test_filter_and_group_recherche_filtre_les_deux_groupes(page):
    result = page.evaluate(
        """() => _lichessPuzzleFilterAndGroupThemeKeys(
            ['mate', 'skewer', 'pin'], ['pin'], (key) => key, 'at',
        )"""
    )
    assert result["favorites"] == []  # "pin" ne contient pas "at"
    assert result["others"] == ["mate"]


def test_filter_and_group_recherche_insensible_accents_casse_apostrophe(page):
    labels = {"smotheredMate": "Mat à l'étouffée", "fork": "Fourchette"}
    result = page.evaluate(
        """([labels]) => _lichessPuzzleFilterAndGroupThemeKeys(
            ['smotheredMate', 'fork'], [], (key) => labels[key], 'ETOUFFEE',
        )""",
        [labels],
    )
    assert result["others"] == ["smotheredMate"]


# ═══════════════════════════════════════════════════════════════════════
# 1. Recherche — insensible casse/accents, filtre pendant la frappe.
# ═══════════════════════════════════════════════════════════════════════

def _with_locale_fr(page, fn):
    """"smotheredMate" -> fr "Mat à l'étouffée" (accent + apostrophe) — seule
    la locale française porte un accent sur ce libellé ; la locale courante
    de la session partagée (#504) dépend de l'ordre d'exécution des autres
    fichiers e2e, donc jamais supposée être "fr" sans le forcer ici — restaurée
    après coup (état de base de la page partagée, comme test_issue459…)."""
    locale_depart = page.evaluate("() => i18n.locale()")
    if locale_depart != "fr":
        page.locator("#lang-selector").select_option("fr")
        page.wait_for_function("() => i18n.locale() === 'fr'", timeout=5000)
    try:
        fn()
    finally:
        if locale_depart != "fr":
            page.locator("#lang-selector").select_option(locale_depart)
            page.wait_for_function("(l) => i18n.locale() === l", arg=locale_depart, timeout=5000)


def test_recherche_insensible_aux_accents_et_a_la_casse(at_config_lichess):
    page = at_config_lichess

    def _check():
        _type_search(page, "ETOUFFEE")
        keys = _row_keys(page)
        assert keys == ["smotheredMate"], keys

    _with_locale_fr(page, _check)


def test_recherche_normalise_le_type_dapostrophe(at_config_lichess):
    page = at_config_lichess

    def _check():
        # Apostrophe typographique "’" au lieu de l'apostrophe droite "'" du
        # libellé réel — doit quand même matcher (_lichessPuzzleNormalizeSearchText).
        _type_search(page, "mat a l’etouffee")
        keys = _row_keys(page)
        assert keys == ["smotheredMate"], keys

    _with_locale_fr(page, _check)


def test_recherche_aucun_resultat_affiche_le_message_et_vide_la_liste(at_config_lichess):
    page = at_config_lichess
    _type_search(page, "zzzintrouvable")
    assert _row_keys(page) == []
    assert not page.eval_on_selector(
        "#cfg-lichess-puzzle-theme-no-match", "(el) => el.classList.contains('hidden')"
    )


def test_recherche_ne_change_jamais_le_theme_choisi(at_config_lichess):
    page = at_config_lichess
    _select_theme(page, "fork")
    _type_search(page, "zzzintrouvable")
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "fork"
    _type_search(page, "")  # efface via la frappe elle-même (pas le bouton ✕)
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "fork"


# ═══════════════════════════════════════════════════════════════════════
# 2. Thème choisi toujours visible, même caché par la recherche.
# ═══════════════════════════════════════════════════════════════════════

def test_theme_choisi_reste_affiche_au_dessus_meme_cache_par_la_recherche(at_config_lichess):
    page = at_config_lichess
    _select_theme(page, "fork")
    label_fork = page.evaluate("() => t('lichess.puzzle_theme.fork')")
    current_text = page.inner_text("#cfg-lichess-puzzle-theme-current")
    assert label_fork in current_text

    _type_search(page, "zzzintrouvable")  # cache "fork" de la liste
    assert "fork" not in _row_keys(page)
    # Le texte au-dessus de la liste n'a pas bougé — toujours "fork".
    assert page.inner_text("#cfg-lichess-puzzle-theme-current") == current_text
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "fork"


# ═══════════════════════════════════════════════════════════════════════
# 3. Étoile — ajoute/retire des favoris, ne choisit jamais le thème.
# ═══════════════════════════════════════════════════════════════════════

def test_etoile_ajoute_aux_favoris_sans_changer_le_theme_choisi(at_config_lichess):
    page = at_config_lichess
    _select_theme(page, "pin")
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "pin"

    _toggle_star(page, "skewer")
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "pin"
    assert page.eval_on_selector(
        f'{THEME_LIST} li[data-key="skewer"] .lichess-puzzle-theme-star-btn',
        "(b) => b.getAttribute('aria-pressed')",
    ) == "true"
    # "skewer" devenu favori -> dans le groupe favoris, "pin" (choisi) reste
    # sélectionné mais n'est pas devenu favori pour autant.
    assert "skewer" in _row_keys(page, f"{THEME_LIST} .lichess-puzzle-theme-group-title ~ .lichess-puzzle-theme-row")
    assert page.eval_on_selector(
        f'{THEME_LIST} li[data-key="pin"] .lichess-puzzle-theme-star-btn',
        "(b) => b.getAttribute('aria-pressed')",
    ) == "false"

    # Un second clic retire le favori.
    _toggle_star(page, "skewer")
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "pin"
    assert not page.locator(f"{THEME_LIST} .lichess-puzzle-theme-group-title").is_visible()


# ═══════════════════════════════════════════════════════════════════════
# 4. Ordre (#389) conservé dans chaque groupe, favori jamais dupliqué.
# ═══════════════════════════════════════════════════════════════════════

def test_ordre_409_conserve_dans_chaque_groupe_sans_doublon(at_config_lichess):
    page = at_config_lichess
    _toggle_star(page, "fork")   # performance 1550 (meilleur)
    _toggle_star(page, "pin")    # performance 1400 (pire -> avant "fork")
    _declencher_evenement_socket_client(page, "lichess_puzzle_dashboard", {
        "available": True,
        "themes": {
            "fork": {"nb": 20, "performance": 1550, "first_wins": 10},
            "pin": {"nb": 15, "performance": 1400, "first_wins": 5},
            "skewer": {"nb": 12, "performance": 1300, "first_wins": 3},
        },
        "default_theme": "",
    })
    all_keys = _row_keys(page)
    assert all_keys.count("fork") == 1
    assert all_keys.count("pin") == 1
    favorites = all_keys[:2]
    assert set(favorites) == {"fork", "pin"}
    # Dans le groupe favoris : "pin" (1400) avant "fork" (1550), performance
    # croissante — ordre de #389 reproduit à l'intérieur du groupe.
    assert favorites.index("pin") < favorites.index("fork")
    others = all_keys[2:]
    assert "skewer" in others
    assert "fork" not in others and "pin" not in others


# ═══════════════════════════════════════════════════════════════════════
# 5. Favoris retrouvés après une nouvelle ouverture de l'écran (rechargement).
# ═══════════════════════════════════════════════════════════════════════

def test_favoris_retrouves_apres_nouvelle_ouverture_decran(at_config_lichess):
    page = at_config_lichess
    go_menu(page)
    _enter_config_lichess(page, favorite_themes=["pin", "fork"])
    assert page.evaluate("() => _lichessPuzzleFavoriteThemes") == ["pin", "fork"]
    favorites_group = f"{THEME_LIST} .lichess-puzzle-theme-group-title ~ .lichess-puzzle-theme-row"
    assert set(_row_keys(page, favorites_group)[:2]) == {"pin", "fork"}


def test_favoris_configuration_abimee_cote_client_donne_liste_vide(at_config_lichess):
    page = at_config_lichess
    go_menu(page)
    page.evaluate("sendAction({type: 'mode', value: 'lichess_puzzle'})")
    page.wait_for_selector("#screen-config-lichess-puzzle", state="visible", timeout=5000)
    _declencher_evenement_socket_client(page, "config_data", {
        "lichess_puzzle_series_mode": "mix", "lichess_puzzle_theme": "", "lichess_puzzle_phase": "middlegame",
        "lichess_puzzle_favorite_themes": "pas-une-liste",
    })
    assert page.evaluate("() => _lichessPuzzleFavoriteThemes") == []
    assert not page.locator(f"{THEME_LIST} .lichess-puzzle-theme-group-title").is_visible()


# ═══════════════════════════════════════════════════════════════════════
# 6. Recherche vide à chaque ouverture ; Entrée choisit si un seul reste.
# ═══════════════════════════════════════════════════════════════════════

def test_recherche_vide_a_chaque_nouvelle_ouverture_decran(at_config_lichess):
    page = at_config_lichess
    _type_search(page, "fork")
    assert page.input_value(SEARCH_INPUT) == "fork"
    go_menu(page)
    _enter_config_lichess(page)
    assert page.input_value(SEARCH_INPUT) == ""


def test_entree_choisit_le_theme_si_un_seul_reste_sans_lancer_de_seance(at_config_lichess):
    page = at_config_lichess
    page.evaluate(
        "() => { window.__startLichessPuzzle504 = startLichessPuzzle; "
        "window.__startCalls504 = 0; "
        "startLichessPuzzle = () => { window.__startCalls504 += 1; }; }"
    )
    try:
        _type_search(page, "zugzwang")
        assert _row_keys(page) == ["zugzwang"]
        page.press(SEARCH_INPUT, "Enter")
        assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "zugzwang"
        assert page.evaluate("() => window.__startCalls504") == 0
    finally:
        page.evaluate("() => { startLichessPuzzle = window.__startLichessPuzzle504; }")


def test_entree_sans_resultat_unique_ne_choisit_rien(at_config_lichess):
    page = at_config_lichess
    _select_theme(page, "pin")

    def _check():
        # "mat" : plusieurs thèmes contiennent ce mot en français (Mat,
        # Mat à l'étouffée, Mat d'Anastasie...) — locale forcée, jamais
        # supposée (voir _with_locale_fr).
        _type_search(page, "mat")
        assert len(_row_keys(page)) > 1
        page.press(SEARCH_INPUT, "Enter")
        assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "pin"
        _type_search(page, "")

    _with_locale_fr(page, _check)


def test_bouton_effacer_vide_la_recherche_sans_toucher_au_theme_choisi(at_config_lichess):
    page = at_config_lichess
    _select_theme(page, "pin")
    _type_search(page, "zzzintrouvable")
    page.click("#cfg-lichess-puzzle-theme-search-clear")
    assert page.input_value(SEARCH_INPUT) == ""
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "pin"
    assert len(_row_keys(page)) > 1

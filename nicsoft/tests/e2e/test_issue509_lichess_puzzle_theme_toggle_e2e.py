"""
nicsoft/tests/e2e/test_issue509_lichess_puzzle_theme_toggle_e2e.py — AlChess

Issue #509 : écran de réglages des problèmes Lichess — un clic sur le thème
DÉJÀ coché doit annuler ce choix (la coche revient aussitôt sur le thème le
plus faible proposé par AlChess, et le choix mémorisé est effacé), ce que
#504 ne permettait pas. Ce fichier vérifie, sur l'écran réel :

  1. un clic sur le thème choisi l'annule — la coche passe au plus faible,
     effacement persistant (même résultat après une nouvelle ouverture de
     l'écran, qui relit réellement data/config.json) ;
  2. un clic sur le plus faible QUAND IL EST DÉJÀ coché (pas un choix
     explicite) ne change rien ;
  3. tableau de bord indisponible (jeton vide — toujours le cas en test,
     voir conftest.py) -> aucun thème coché, texte "mélange" ;
  4. réponse tardive du tableau de bord SANS choix entre-temps -> le plus
     faible se coche automatiquement ;
  5. réponse tardive AVEC choix entre-temps -> le plus faible ne remplace
     jamais le choix explicite ;
  6. Entrée dans la recherche sur le thème déjà choisi ne l'annule jamais ;
  7-9. lancement d'une séance avec un thème choisi, avec le plus faible
     (non cliqué), puis sans aucun thème connu (mélange) — persisté AVANT
     le lancement (sendAction intercepté, jamais de vraie séance) ;
  10. même mécanisme pour la 1ère série d'un enchaînement ;
  11. l'étoile des favoris ne change jamais le choix ;
  12. recherche et défilement de la liste conservés par l'annulation.

Jeton Lichess toujours vide (serveur de test isolé, voir conftest.py) :
`check_lichess_puzzle_dashboard` répond réellement "available": False sans
aucun réseau — déterministe. Une réponse "disponible" (thème par défaut
connu) est simulée en rejouant directement les callbacks déjà attachés par
l'application (comme test_issue389/test_issue504), sans détacher le
mécanisme réel : la lecture réelle a déjà répondu "indisponible" avant que
le test ne s'exécute, rejouer un second évènement simule exactement une
réponse tardive différente.

UNE page Playwright + UNE session socket.io (règle du projet) : jamais de
`page.reload()` — persistance vérifiée par un aller-retour réel
config_save/config_get sur le data/config.json isolé du serveur de test
(même procédé que test_issue418/test_issue454)."""
import pytest

pytestmark = pytest.mark.slow

THEME_LIST = "#cfg-lichess-puzzle-theme-list"


def _go_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("() => { sendAction({type: 'back_menu'}); }")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _config_save_et_attendre(page, payload):
    page.evaluate(
        "(payload) => new Promise((resolve) => { "
        "const once = () => { socket.off('config_saved', once); resolve(); }; "
        "socket.on('config_saved', once); "
        "socket.emit('config_save', payload); "
        "})",
        payload,
    )


def _config_get_et_attendre(page):
    return page.evaluate(
        "() => new Promise((resolve) => { "
        "const once = (data) => { socket.off('config_data', once); resolve(data); }; "
        "socket.on('config_data', once); "
        "socket.emit('config_get', {}); "
        "})"
    )


def _fire_dashboard(page, data):
    """Rejoue l'évènement "lichess_puzzle_dashboard" sur les callbacks déjà
    attachés (jamais détachés ici) — simule une réponse (tardive ou non),
    sans toucher au vrai mécanisme réseau."""
    page.evaluate(
        "(data) => { socket.listeners('lichess_puzzle_dashboard').forEach((cb) => cb(data)); }",
        data,
    )


def _click_theme_row(page, key):
    """Clic réel Playwright sur une ligne — attend l'acquittement du
    config_save déclenché par le clic (choix normal OU annulation),
    toujours émis par l'un ou l'autre chemin de _lichessPuzzleOnThemeRowClick."""
    page.evaluate(
        "() => { window.__cfgSavedWait509 = new Promise((resolve) => { "
        "const once = () => { socket.off('config_saved', once); resolve(); }; "
        "socket.on('config_saved', once); }); }"
    )
    page.click(f'{THEME_LIST} li[data-key="{key}"] .lichess-puzzle-theme-select-btn')
    page.evaluate("() => window.__cfgSavedWait509")


@pytest.fixture
def at_config_lichess(at_menu):
    page = at_menu
    # Base propre à chaque test — jamais de réglage résiduel d'un test
    # précédent de la session e2e partagée.
    _config_save_et_attendre(page, {
        "lichess_puzzle_theme": "", "lichess_puzzle_series_mode": "theme",
        "lichess_puzzle_chain_enabled": False,
    })
    page.evaluate("() => { sendAction({type: 'mode', value: 'lichess_puzzle'}); }")
    page.wait_for_selector("#screen-config-lichess-puzzle", state="visible", timeout=5000)
    page.wait_for_function("() => _lichessPuzzleDashboard !== null", timeout=5000)
    page.wait_for_selector("#cfg-lichess-puzzle-theme-row", state="visible", timeout=5000)
    yield page
    _go_menu(page)


# ═══════════════════════════════════════════════════════════════════════
# 1. Clic sur le thème choisi -> annulation, coche au plus faible, effacé
#    de façon persistante (nouvelle ouverture d'écran = vraie relecture de
#    data/config.json).
# ═══════════════════════════════════════════════════════════════════════

def test_clic_sur_theme_choisi_annule_et_revient_au_plus_faible(at_config_lichess):
    page = at_config_lichess
    _fire_dashboard(page, {
        "available": True,
        "themes": {"pin": {"nb": 20, "performance": 1300, "first_wins": 5}},
        "default_theme": "pin",
    })
    _click_theme_row(page, "fork")
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "fork"
    assert page.evaluate("() => _lichessPuzzleStoredTheme") == "fork"

    _click_theme_row(page, "fork")  # reclique sur le thème déjà coché
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "pin"  # plus faible
    assert page.evaluate("() => _lichessPuzzleStoredTheme") == ""
    assert page.evaluate("() => _lichessPuzzleThemeTouchedByUser") is False

    cfg = _config_get_et_attendre(page)
    assert cfg["lichess_puzzle_theme"] == ""


def test_annulation_persiste_a_une_nouvelle_ouverture_decran(at_config_lichess):
    page = at_config_lichess
    _fire_dashboard(page, {
        "available": True,
        "themes": {"pin": {"nb": 20, "performance": 1300, "first_wins": 5}},
        "default_theme": "pin",
    })
    _click_theme_row(page, "fork")
    _click_theme_row(page, "fork")  # annule
    _go_menu(page)

    page.evaluate("() => { sendAction({type: 'mode', value: 'lichess_puzzle'}); }")
    page.wait_for_selector("#screen-config-lichess-puzzle", state="visible", timeout=5000)
    page.wait_for_function("() => _lichessPuzzleDashboard !== null", timeout=5000)
    # Même thème par défaut que précédemment (rejoué tardivement, comme au
    # premier appel) — la coche doit retomber dessus, jamais sur "fork".
    _fire_dashboard(page, {
        "available": True,
        "themes": {"pin": {"nb": 20, "performance": 1300, "first_wins": 5}},
        "default_theme": "pin",
    })
    assert page.evaluate("() => _lichessPuzzleStoredTheme") == ""
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "pin"


# ═══════════════════════════════════════════════════════════════════════
# 2. Clic sur le plus faible déjà coché (jamais choisi explicitement) : ne
#    change rien.
# ═══════════════════════════════════════════════════════════════════════

def test_clic_sur_le_plus_faible_deja_coche_sans_choix_ne_change_rien(at_config_lichess):
    page = at_config_lichess
    _fire_dashboard(page, {
        "available": True,
        "themes": {"pin": {"nb": 20, "performance": 1300, "first_wins": 5}},
        "default_theme": "pin",
    })
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "pin"
    _click_theme_row(page, "pin")  # clic sur le thème déjà coché, non choisi
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "pin"
    assert page.evaluate("() => _lichessPuzzleStoredTheme") == ""
    cfg = _config_get_et_attendre(page)
    assert cfg["lichess_puzzle_theme"] == ""


# ═══════════════════════════════════════════════════════════════════════
# 3. Tableau de bord indisponible (vrai comportement serveur, jeton vide) :
#    aucun thème coché, texte "mélange".
# ═══════════════════════════════════════════════════════════════════════

def test_tableau_de_bord_indisponible_aucun_theme_et_texte_melange(at_config_lichess):
    page = at_config_lichess
    assert page.evaluate("() => _lichessPuzzleDashboard.available") is False
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == ""
    texte = page.inner_text("#cfg-lichess-puzzle-theme-current")
    attendu = page.evaluate("() => t('config.lichess.probleme_theme_aucun_choisi')")
    assert texte == attendu


# ═══════════════════════════════════════════════════════════════════════
# 4/5. Réponse tardive du tableau de bord — avec/sans choix entre-temps.
# ═══════════════════════════════════════════════════════════════════════

def test_reponse_tardive_sans_choix_coche_automatiquement_le_plus_faible(at_config_lichess):
    page = at_config_lichess
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == ""
    _fire_dashboard(page, {
        "available": True,
        "themes": {"pin": {"nb": 20, "performance": 1300, "first_wins": 5}},
        "default_theme": "pin",
    })
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "pin"
    assert page.evaluate("() => _lichessPuzzleStoredTheme") == ""


def test_reponse_tardive_avec_choix_ne_remplace_jamais_le_choix(at_config_lichess):
    page = at_config_lichess
    _click_theme_row(page, "fork")
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "fork"
    _fire_dashboard(page, {
        "available": True,
        "themes": {"pin": {"nb": 20, "performance": 1300, "first_wins": 5}},
        "default_theme": "pin",
    })
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "fork"


# ═══════════════════════════════════════════════════════════════════════
# 6. Entrée dans la recherche sur le thème déjà choisi ne l'annule jamais.
# ═══════════════════════════════════════════════════════════════════════

def test_entree_sur_theme_deja_choisi_ne_annule_jamais(at_config_lichess):
    page = at_config_lichess
    _click_theme_row(page, "fork")
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "fork"

    # Recherche par un fragment du LIBELLÉ affiché, jamais par la clé "fork"
    # elle-même — la langue active de la session e2e partagée (page
    # `session`-scoped, ordre des tests mélangé par pytest-randomly) n'est
    # pas forcément le français ; seul `t()` donne le texte réellement rendu.
    search_fragment = page.evaluate("() => t('lichess.puzzle_theme.fork')")
    page.fill("#cfg-lichess-puzzle-theme-search", search_fragment)
    assert page.evaluate(
        "() => document.querySelectorAll('#cfg-lichess-puzzle-theme-list .lichess-puzzle-theme-row').length"
    ) == 1
    page.press("#cfg-lichess-puzzle-theme-search", "Enter")
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "fork"
    assert page.evaluate("() => _lichessPuzzleStoredTheme") == "fork"


# ═══════════════════════════════════════════════════════════════════════
# 7-9. Lancement d'une séance — thème choisi / le plus faible / aucun
#      thème connu — persisté AVANT le lancement, jamais de vraie séance
#      (sendAction intercepté).
# ═══════════════════════════════════════════════════════════════════════

@pytest.fixture
def capture_send_action(at_config_lichess):
    page = at_config_lichess
    # Mode "Sur l'écran" (jamais besoin d'échiquier physique) — évite que
    # startLichessPuzzle() ne s'arrête avant même de persister le thème si
    # le mode mémorisé (localStorage, session Playwright partagée) est
    # encore "board" sans échiquier connecté. Préférence restaurée ensuite.
    mode_avant = page.evaluate("() => _lichessPuzzlePreferredMode")
    page.evaluate("() => { selectPuzzleModeLichess('virtual'); }")
    page.evaluate(
        "() => { window.__sendActionAvant509 = window.sendAction; "
        "window.__capturedAction509 = null; "
        "window.sendAction = (a) => { window.__capturedAction509 = a; }; }"
    )
    yield page
    page.evaluate("() => { window.sendAction = window.__sendActionAvant509; "
                  "delete window.__sendActionAvant509; delete window.__capturedAction509; }")
    page.evaluate("(mode) => { selectPuzzleModeLichess(mode); }", mode_avant)


def _start_and_read_persisted_theme(page):
    page.evaluate(
        "() => new Promise((resolve) => { "
        "const once = () => { socket.off('config_saved', once); resolve(); }; "
        "socket.on('config_saved', once); "
        "startLichessPuzzle(); "
        "})"
    )
    return _config_get_et_attendre(page)["lichess_puzzle_theme"]


def test_lancement_avec_theme_choisi_persiste_ce_theme(capture_send_action):
    page = capture_send_action
    _click_theme_row(page, "fork")
    assert _start_and_read_persisted_theme(page) == "fork"
    assert page.evaluate("() => window.__capturedAction509.type") == "start_lichess_puzzle"


def test_lancement_avec_le_plus_faible_non_clique_persiste_le_plus_faible(capture_send_action):
    page = capture_send_action
    _fire_dashboard(page, {
        "available": True,
        "themes": {"pin": {"nb": 20, "performance": 1300, "first_wins": 5}},
        "default_theme": "pin",
    })
    assert page.evaluate("() => _lichessPuzzleStoredTheme") == ""  # jamais cliqué
    assert _start_and_read_persisted_theme(page) == "pin"


def test_lancement_sans_aucun_theme_connu_persiste_vide_donc_melange(capture_send_action):
    page = capture_send_action
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == ""
    assert _start_and_read_persisted_theme(page) == ""


def test_lancement_enchainement_persiste_le_plus_faible_pour_la_1ere_serie(capture_send_action):
    page = capture_send_action
    # Issue #513, partie D : activer l'enchaînement enregistre déjà un
    # réglage (lichess_puzzle_chain_enabled, config_save) — sans attendre SA
    # PROPRE confirmation ici, le "once" sur "config_saved" posé plus bas par
    # _start_and_read_persisted_theme() pouvait capter cette confirmation-là
    # (encore en vol) au lieu de celle, suivante, du thème persisté par
    # startLichessPuzzle() — lecture prématurée, 1 échec sur 6 mesuré. On
    # attend donc explicitement la confirmation du bascule ICI, avant de
    # poser le listener qui doit guetter la SUIVANTE.
    page.evaluate(
        "() => new Promise((resolve) => { "
        "const once = () => { socket.off('config_saved', once); resolve(); }; "
        "socket.on('config_saved', once); "
        "lichessTogglePuzzleChain(true); "
        "})"
    )
    _fire_dashboard(page, {
        "available": True,
        "themes": {"pin": {"nb": 20, "performance": 1300, "first_wins": 5}},
        "default_theme": "pin",
    })
    assert page.evaluate("() => _lichessPuzzleStoredTheme") == ""
    assert _start_and_read_persisted_theme(page) == "pin"
    page.evaluate("() => { lichessTogglePuzzleChain(false); }")


# ═══════════════════════════════════════════════════════════════════════
# 11. L'étoile des favoris ne change jamais le choix.
# ═══════════════════════════════════════════════════════════════════════

def test_etoile_sur_theme_choisi_ne_change_pas_le_choix(at_config_lichess):
    page = at_config_lichess
    _click_theme_row(page, "fork")
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "fork"
    page.evaluate(
        "() => { window.__cfgSavedWait509 = new Promise((resolve) => { "
        "const once = () => { socket.off('config_saved', once); resolve(); }; "
        "socket.on('config_saved', once); }); }"
    )
    page.click(f'{THEME_LIST} li[data-key="fork"] .lichess-puzzle-theme-star-btn')
    page.evaluate("() => window.__cfgSavedWait509")
    assert page.evaluate("() => _lichessPuzzleSelectedThemeKey") == "fork"
    assert page.evaluate("() => _lichessPuzzleStoredTheme") == "fork"
    # Nettoyage — jamais de favori laissé pour les tests suivants.
    _config_save_et_attendre(page, {"lichess_puzzle_favorite_themes": []})


# ═══════════════════════════════════════════════════════════════════════
# 12. Recherche et défilement conservés par l'annulation.
# ═══════════════════════════════════════════════════════════════════════

def test_recherche_et_defilement_conserves_par_lannulation(at_config_lichess):
    page = at_config_lichess
    _click_theme_row(page, "fork")
    page.fill("#cfg-lichess-puzzle-theme-search", "mat")
    page.evaluate(f"() => {{ document.querySelector('{THEME_LIST}').scrollTop = 7; }}")

    # Reclique sur "fork" via un appel direct (la ligne peut être filtrée
    # hors champ par la recherche "mat" — le thème choisi reste cliquable
    # via le texte au-dessus, mécanisme déjà couvert par #504 ; ici on
    # vérifie seulement que l'annulation elle-même ne touche ni la
    # recherche ni le défilement).
    page.evaluate(
        "() => new Promise((resolve) => { "
        "const once = () => { socket.off('config_saved', once); resolve(); }; "
        "socket.on('config_saved', once); "
        "_lichessPuzzleOnThemeRowClick('fork'); "
        "})"
    )
    assert page.evaluate("() => _lichessPuzzleStoredTheme") == ""
    assert page.input_value("#cfg-lichess-puzzle-theme-search") == "mat"
    assert page.evaluate(f"() => document.querySelector('{THEME_LIST}').scrollTop") == 7

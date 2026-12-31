"""
nicsoft/tests/e2e/test_issue554_puzzles_tabs_voir_e2e.py — AlChess (issues #554/#555)

Comportements introduits par #554, complétés par #555 (aspect des onglets,
titres du menu, filtres, mémorisation du dernier onglet), non couverts par
les fichiers e2e existants (qui se concentrent chacun sur un seul écran) :

1. Plus d'écran de choix intermédiaire ("Puzzles Lichess" / "Mes puzzles")
   entre le menu et les deux onglets — le bouton "Puzzles" ouvre directement
   le dernier onglet utilisé (mémorisé dans data/config.json, clé
   "puzzles_last_tab" — issue #555, remplace le localStorage
   "niclink_puzzles_last_tab" de #554), "Mes puzzles" la toute première
   fois, et retombe sur "Mes puzzles" si "Puzzles Lichess" est grisé (pas de
   jeton). "Retour" ramène au menu depuis les deux onglets.
2. L'écran "Voir" (#screen-mes-puzzles-voir) est un écran séparé — même
   échiquier (classe, taille) que les autres écrans de jeu, panneau avec nom
   + adversaire + un seul bouton "Retour" vers la liste, jamais d'onglets.
3. Mesures d'écran aux 5 résolutions demandées, en fr et en de, pour les
   trois échiquiers retaillés par #554 ("Voir" + les deux panneaux du
   formulaire d'ajout/modification, position et solution) et pour l'écran
   liste lui-même (issue #555) — jamais de débordement horizontal, jamais de
   défilement vertical de la PAGE (un panneau/la barre défile en interne),
   échiquier entièrement visible, boutons atteignables.
4. Issue #555 : la barre d'onglets (.cfg-hh-titlebar) a même position ET
   même taille sur #screen-mes-puzzles et #screen-config-lichess-puzzle, et
   ne bouge donc jamais en changeant d'onglet — "Retour" sorti de cette
   barre, dans un .cfg-hh-footer dédié. Titres des 4 cartes menu (Mode
   Pédagogique/Laboratoire/Finales/Ouvertures) centrés, comme "Puzzles".
   Filtres Adversaire/Type/Couleur de la liste côte à côte sur une ligne.
   Dernier onglet mémorisé via un aller-retour socket réel ("config_save"/
   "config_get"), jamais localStorage.

Même procédé que les autres fichiers e2e à scénario dédié (jamais de vrai
jeton ni de vrai réseau Lichess : simulation de `_lichessHasToken`, comme
test_issue366_regrisage_echiquier_e2e.py). Bibliothèque "Mes puzzles"
isolée du dossier de test (jamais les données d'Alain) — aucun puzzle
laissé à la fin. La variable JS `_puzzlesLastTab` (jamais le socket
"config_data" réel, détaché par la fixture ci-dessous, ni le vrai
data/config.json de la session) et `_lichessHasToken` sont remis à leur
valeur de base à la fin de chaque test, pour ne jamais affecter les
fichiers e2e suivants de cette même session partagée."""
import pytest

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module", autouse=True)
def _detacher_config_data_reel(page):
    """Détache, pour toute la durée de ce module, le vrai gestionnaire
    socket.io de "config_data" (même procédé que
    test_issue366_regrisage_echiquier_e2e.py) : un retour au menu déclenche
    un aller-retour serveur réel ("config_get", voir app.js, bloc
    state === "menu") dont la réponse écraserait de façon non déterministe
    le `_lichessHasToken` simulé par ce fichier (absent sur ce serveur de
    test). RESTAURÉ à la fin pour ne jamais affecter les fichiers e2e
    suivants de cette même session partagée."""
    page.evaluate(
        "() => { "
        "window.__realConfigDataHandlers554 = socket.listeners('config_data').slice(); "
        "socket.off('config_data'); "
        "}"
    )
    yield
    page.evaluate(
        "() => { "
        "(window.__realConfigDataHandlers554 || []).forEach((cb) => socket.on('config_data', cb)); "
        "delete window.__realConfigDataHandlers554; "
        "}"
    )


def _go_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("() => sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _last_tab(page):
    return page.evaluate("() => _puzzlesLastTab")


def _cliquer_retour_onglet_actif(page):
    """`[data-action="back_menu"]` existe deux fois dans le DOM (un bouton
    par onglet, voir index.html) — `.first` prendrait toujours celui de
    #screen-config-lichess-puzzle (placé avant #screen-mes-puzzles dans le
    DOM), qu'il soit visible ou non. On scope donc explicitement à l'écran
    actuellement visible."""
    ecran = "#screen-mes-puzzles" if page.locator("#screen-mes-puzzles").is_visible() \
        else "#screen-config-lichess-puzzle"
    page.locator(f'{ecran} [data-action="back_menu"]').click()


def _reset_base(page):
    """Jamais de fuite vers les fichiers e2e suivants de la session
    partagée : dernier onglet oublié, jeton simulé retiré."""
    page.evaluate(
        "() => { _puzzlesLastTab = 'mes_puzzles'; "
        "_lichessHasToken = false; _applyLichessPuzzleCardState(); }"
    )
    _go_menu(page)


@pytest.fixture
def _etat_de_base(page):
    _reset_base(page)
    yield page
    _reset_base(page)


# ── Plus d'écran de choix intermédiaire ─────────────────────────────────────

def test_pas_decran_de_choix_intermediaire(_etat_de_base):
    page = _etat_de_base
    assert page.locator("#screen-puzzles").count() == 0


def test_premier_passage_ouvre_mes_puzzles(_etat_de_base):
    """Jamais d'onglet mémorisé (valeur par défaut "mes_puzzles", comme au
    tout premier chargement) : "Puzzles" ouvre directement "Mes puzzles"."""
    page = _etat_de_base
    page.locator('[data-mode="puzzles"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)
    assert not page.locator("#screen-config-lichess-puzzle").is_visible()


def test_onglet_lichess_memorise_et_retrouve(_etat_de_base):
    """Jeton simulé présent + clic sur l'onglet "Puzzles Lichess" : mémorisé
    comme dernier onglet, retrouvé tel quel à la prochaine ouverture de
    "Puzzles" — y compris après un aller-retour par le menu."""
    page = _etat_de_base
    page.evaluate("() => { _lichessHasToken = true; _applyLichessPuzzleCardState(); }")
    page.locator('[data-mode="puzzles"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)
    # ".puzzles-tab-lichess" existe deux fois dans le DOM (un bouton par
    # onglet, voir index.html) — scopé à l'onglet actif pour les mêmes
    # raisons que `_cliquer_retour_onglet_actif`.
    page.locator("#screen-mes-puzzles .puzzles-tab-lichess").click()
    page.wait_for_selector("#screen-config-lichess-puzzle", state="visible", timeout=5000)
    assert _last_tab(page) == "lichess_puzzle"

    _cliquer_retour_onglet_actif(page)
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)
    page.locator('[data-mode="puzzles"]').click()
    page.wait_for_selector("#screen-config-lichess-puzzle", state="visible", timeout=5000)
    assert not page.locator("#screen-mes-puzzles").is_visible()


def test_onglet_lichess_retenu_mais_grise_retombe_sur_mes_puzzles(_etat_de_base):
    """Dernier onglet mémorisé = "Puzzles Lichess", mais plus de jeton
    (simulé retiré entre-temps, ex. session suivante sans jeton) : jamais
    d'écran grisé bloquant, retombe sur "Mes puzzles"."""
    page = _etat_de_base
    page.evaluate("() => { _puzzlesLastTab = 'lichess_puzzle'; }")
    page.locator('[data-mode="puzzles"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)
    assert not page.locator("#screen-config-lichess-puzzle").is_visible()


def test_onglet_lichess_grise_sans_jeton(_etat_de_base):
    page = _etat_de_base
    page.locator('[data-mode="puzzles"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)
    assert page.locator(".puzzles-tab-lichess").first.is_disabled()


def test_retour_depuis_onglet_mes_puzzles_va_au_menu(_etat_de_base):
    page = _etat_de_base
    page.locator('[data-mode="puzzles"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)
    _cliquer_retour_onglet_actif(page)
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def test_retour_depuis_onglet_lichess_va_au_menu(_etat_de_base):
    page = _etat_de_base
    page.evaluate("() => { _lichessHasToken = true; _applyLichessPuzzleCardState(); }")
    page.evaluate("() => { _puzzlesLastTab = 'lichess_puzzle'; }")
    page.locator('[data-mode="puzzles"]').click()
    page.wait_for_selector("#screen-config-lichess-puzzle", state="visible", timeout=5000)
    _cliquer_retour_onglet_actif(page)
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


# ── Issue #555 : barre d'onglets identique sur les deux écrans ─────────────

def test_barre_onglets_identique_entre_les_deux_ecrans(_etat_de_base):
    """Même .cfg-hh-titlebar (position ET taille) sur #screen-mes-puzzles et
    #screen-config-lichess-puzzle — elle ne doit donc jamais bouger quand on
    change d'onglet. « Retour » sorti de cette barre, dans un .cfg-hh-footer
    dédié (un seul, jamais dans la barre elle-même)."""
    page = _etat_de_base
    page.evaluate("() => { _lichessHasToken = true; _applyLichessPuzzleCardState(); }")
    page.locator('[data-mode="puzzles"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)

    assert page.locator('#screen-mes-puzzles .cfg-hh-titlebar [data-action="back_menu"]').count() == 0
    assert page.locator('#screen-mes-puzzles .cfg-hh-footer [data-action="back_menu"]').count() == 1
    box_mp = page.locator("#screen-mes-puzzles .cfg-hh-titlebar").bounding_box()

    page.locator("#screen-mes-puzzles .puzzles-tab-lichess").click()
    page.wait_for_selector("#screen-config-lichess-puzzle", state="visible", timeout=5000)
    box_lichess = page.locator("#screen-config-lichess-puzzle .cfg-hh-titlebar").bounding_box()

    assert box_mp is not None and box_lichess is not None
    assert box_mp["x"] == box_lichess["x"]
    assert box_mp["y"] == box_lichess["y"]
    assert box_mp["width"] == box_lichess["width"]
    assert box_mp["height"] == box_lichess["height"]


# ── Issue #555 : titres des 4 cartes menu centrés ───────────────────────────

def test_titres_cartes_menu_centres(_etat_de_base):
    """Mode Pédagogique/Laboratoire/Finales/Ouvertures : même centrage que le
    bouton « Puzzles » (bouton simple, centré par défaut). « Mode virtuel »
    (pied de carte, .menu-card-foot/.menu-card-chk-label) non concerné —
    reste en display:flex, jamais touché par ce changement."""
    page = _etat_de_base
    for mode in ("pedagogique", "labo", "finales", "exercices"):
        align = page.evaluate(
            "(m) => getComputedStyle(document.querySelector(`.menu-card-head[data-mode=\"${m}\"]`)).textAlign",
            mode,
        )
        assert align == "center", f"data-mode={mode} : text-align={align}"
    assert page.evaluate(
        "() => getComputedStyle(document.querySelector('.menu-card-foot .menu-card-chk-label')).display"
    ) == "flex"


# ── Issue #555 : filtres Adversaire/Type/Couleur côte à côte ────────────────

def test_filtres_cote_a_cote(_etat_de_base):
    """Les 3 <select> de filtre, empilés avant #555 (chacun sur sa ligne,
    moitié de l'écran), sont désormais côte à côte sur une seule ligne, dans
    la largeur de la liste des puzzles (#mes-puzzles-liste)."""
    page = _etat_de_base
    page.locator('[data-mode="puzzles"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)

    adv  = page.locator("#mes-puzzles-filtre-adversaire").bounding_box()
    typ  = page.locator("#mes-puzzles-filtre-type").bounding_box()
    coul = page.locator("#mes-puzzles-filtre-couleur").bounding_box()
    assert abs(adv["y"] - typ["y"]) < 2, "Adversaire/Type pas sur la même ligne"
    assert abs(typ["y"] - coul["y"]) < 2, "Type/Couleur pas sur la même ligne"
    assert adv["x"] < typ["x"] < coul["x"]

    row = page.locator(".mp-filtres-row").bounding_box()
    liste = page.locator("#mes-puzzles-liste").bounding_box()
    assert abs(row["width"] - liste["width"]) < 2


# ── Issue #555 : dernier onglet mémorisé dans data/config.json, jamais
# localStorage ────────────────────────────────────────────────────────────

def test_puzzles_last_tab_persiste_cote_serveur(_etat_de_base):
    """La #554 mémorisait le dernier onglet dans localStorage
    ("niclink_puzzles_last_tab") — la #555 le déplace dans data/config.json
    (clé "puzzles_last_tab"), même mécanisme que les autres réglages
    partagés (socket "config_save"/"config_get"). Vérifié par un aller-retour
    RÉEL : le vrai gestionnaire socket.io de "config_data" est détaché pour
    tout ce module (_detacher_config_data_reel), donc on écoute ici un
    callback ponctuel (`socket.once`), jamais le handler global — la valeur
    lue vient bien du serveur (load_config() relit le fichier à chaque
    "config_get"), pas d'un simple écho côté client."""
    page = _etat_de_base
    page.evaluate("() => { _lichessHasToken = true; _applyLichessPuzzleCardState(); }")
    page.locator('[data-mode="puzzles"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)
    page.locator("#screen-mes-puzzles .puzzles-tab-lichess").click()
    page.wait_for_selector("#screen-config-lichess-puzzle", state="visible", timeout=5000)

    assert page.evaluate("() => localStorage.getItem('niclink_puzzles_last_tab')") is None

    valeur = page.evaluate(
        "() => new Promise((resolve) => { "
        "socket.emit('config_get', {}); "
        "socket.once('config_data', (d) => resolve(d.puzzles_last_tab)); "
        "})"
    )
    assert valeur == "lichess_puzzle"


# ── Issue #557 (tâche 3) : changement d'onglet toujours silencieux ─────────

def test_changement_onglet_silencieux_jamais_de_toast(_etat_de_base):
    """Changer d'onglet Puzzles enregistre toujours le choix (même
    round-trip réel "config_save"/"config_saved" que le test précédent),
    mais sans jamais afficher le toast "Paramètres enregistrés" — ce
    message reste réservé aux autres réglages, vérifié juste après avec un
    vrai "Enregistrer" sur l'écran Paramètres."""
    page = _etat_de_base
    page.evaluate("() => { _lichessHasToken = true; _applyLichessPuzzleCardState(); }")
    page.locator('[data-mode="puzzles"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)

    page.evaluate(
        "() => { "
        "window.__toast557Shown = false; "
        "const toast = document.getElementById('toast'); "
        "window.__toast557Obs = new MutationObserver(() => { "
        "if (toast.classList.contains('show')) window.__toast557Shown = true; "
        "}); "
        "window.__toast557Obs.observe(toast, { attributes: true, attributeFilter: ['class'] }); "
        "}"
    )
    page.locator("#screen-mes-puzzles .puzzles-tab-lichess").click()
    page.wait_for_selector("#screen-config-lichess-puzzle", state="visible", timeout=5000)
    # Round-trip "config_save"/"config_saved" terminé une fois le drapeau
    # (app.js) remis à false par le handler.
    page.wait_for_function("() => _puzzlesTabSilentSave === false", timeout=5000)
    assert page.evaluate(
        "() => { window.__toast557Obs.disconnect(); return window.__toast557Shown; }"
    ) is False

    # Un enregistrement normal (écran Paramètres) affiche bien le toast.
    _go_menu(page)
    page.locator('[data-action="send_mode"][data-mode="parametres"]').click()
    page.wait_for_selector("#screen-parametres", state="visible", timeout=5000)
    page.locator('[data-action="parametres_save"]').click()
    page.wait_for_function(
        "() => document.getElementById('toast').classList.contains('show')", timeout=5000,
    )
    assert page.locator("#toast").inner_text() == page.evaluate(
        "() => t('parametres.toast.enregistre')"
    )
    page.evaluate("() => document.getElementById('toast').classList.remove('show')")


# ── Écran "Voir" — même échiquier que les écrans de jeu, panneau sobre ─────

ADV_VOIR = "AdvVoir554"
PGN_VOIR = (
    '[Event "Puzzle voir 554"]\n[White "Joueur Test"]\n'
    f'[Black "{ADV_VOIR}"]\n[SetUp "1"]\n'
    '[FEN "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"]\n\n1. e4 *\n'
)


def _ouvrir_mes_puzzles(page):
    _go_menu(page)
    page.locator('[data-mode="puzzles"]').click()
    page.wait_for_function(
        "() => document.getElementById('screen-mes-puzzles')?.offsetParent "
        "|| document.getElementById('screen-config-lichess-puzzle')?.offsetParent",
        timeout=5000,
    )
    if not page.locator("#screen-mes-puzzles").is_visible():
        page.locator('[data-mode="mes_puzzles"]').first.click()
        page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)


@pytest.fixture
def _puzzle_voir(_etat_de_base):
    page = _etat_de_base
    _ouvrir_mes_puzzles(page)
    # Issue #557 : l'import en lot se fait désormais sur l'écran d'ajout,
    # jamais sur la liste (même procédé que _importer_puzzle, test_issue552).
    page.locator('[data-action="mes_puzzles_ajouter"]').click()
    page.wait_for_selector("#mp-edit-accueil", state="visible", timeout=5000)
    page.fill("#mp-edit-import-textarea", PGN_VOIR)
    page.fill("#mp-edit-import-adversaire", ADV_VOIR)
    page.locator("#mp-edit-import-lot-btn").click()
    page.wait_for_selector("#mp-edit-import-lot-resultat", state="visible", timeout=5000)
    page.locator('[onclick="mesPuzzlesEditRetour()"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)
    yield page

    def _accepter(dialog):
        dialog.accept()
    page.on("dialog", _accepter)
    try:
        _ouvrir_mes_puzzles(page)
        page.select_option("#mes-puzzles-filtre-adversaire", ADV_VOIR)
        page.wait_for_function(
            "(n) => (_mpData.puzzles || []).some(p => p.adversaire === n)", arg=ADV_VOIR, timeout=5000,
        )
        page.locator("#mes-puzzles-liste button.btn-warning").first.click()
        page.wait_for_function(
            "(n) => !(_mpData.puzzles || []).some(p => p.adversaire === n)", arg=ADV_VOIR, timeout=5000,
        )
        page.select_option("#mes-puzzles-filtre-adversaire", "")
    finally:
        page.remove_listener("dialog", _accepter)


def test_voir_meme_echiquier_panneau_sobre_et_retour_liste(_puzzle_voir):
    page = _puzzle_voir
    # #screen-mes-puzzles-jouer (écran de jeu de référence, même groupe
    # "taille par défaut" — aucun override --bd-vh-offset/--bd-vw-offset)
    # sert de référence : getComputedStyle résout toujours une propriété
    # personnalisée via la cascade, même sur un élément masqué (display:none
    # d'un ancêtre), donc pas besoin d'ouvrir cet écran pour le lire.
    bd_size_jeu = page.evaluate(
        "() => getComputedStyle(document.getElementById('mpj-board')).getPropertyValue('--bd-size').trim()"
    )

    page.locator("#mes-puzzles-liste button.btn-continuer").first.click()
    page.wait_for_selector("#screen-mes-puzzles-voir", state="visible", timeout=5000)
    assert not page.locator("#screen-mes-puzzles").is_visible()

    # Même échiquier (groupe de sélecteurs CSS partagé, taille identique).
    assert page.evaluate(
        "() => document.getElementById('screen-mes-puzzles-voir').classList.contains('screen-board-layout')"
    )
    bd_size_voir = page.evaluate(
        "() => getComputedStyle(document.getElementById('mpv-board')).getPropertyValue('--bd-size').trim()"
    )
    assert bd_size_voir == bd_size_jeu
    assert page.locator("#mpv-board .square").count() == 64

    # Panneau sobre : nom + adversaire + un seul bouton, jamais d'onglets.
    assert page.locator("#mpv-nom").inner_text() != ""
    assert ADV_VOIR in page.locator("#mpv-adversaire").inner_text()
    assert page.locator("#screen-mes-puzzles-voir .color-btns").count() == 0
    assert page.locator("#screen-mes-puzzles-voir button").count() == 1

    page.locator("#screen-mes-puzzles-voir button").click()
    page.wait_for_selector("#screen-mes-puzzles-voir", state="hidden", timeout=5000)
    assert page.locator("#screen-mes-puzzles").is_visible()


# ── Mesures d'écran — 5 résolutions × {fr, de} (issue #554) ───────────────
# Même procédé que test_issue552_mes_puzzles_jouer_e2e.py (captures dans
# /tmp, regardées après coup — voir le rapport de clôture).

_RESOLUTIONS = [
    (1298, 620),
    (1366, 768),
    (1805, 923),
    (1912, 958),
    (2490, 1290),
]
_VIEWPORT_DEFAUT = {"width": 1400, "height": 900}

# Nom/adversaire volontairement longs (pire cas de texte pour le panneau de
# "Voir", qui n'affiche que ces deux champs).
ADV_MESURE_VOIR = "Adversaire à Mesurer 554 Assez Long"
PGN_MESURE_VOIR = (
    '[Event "Puzzle de mesure assez long pour tester le débordement"]\n'
    '[White "Joueur Test"]\n'
    f'[Black "{ADV_MESURE_VOIR}"]\n[SetUp "1"]\n'
    '[FEN "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"]\n\n1. e4 *\n'
)


def _sans_debordement_horizontal(page):
    return page.evaluate(
        "() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"
    )


def _sans_defilement_vertical(page):
    return page.evaluate(
        "() => document.documentElement.scrollHeight <= document.documentElement.clientHeight + 1"
    )


def _dans_la_fenetre(page, selector, width, height):
    box = page.locator(selector).bounding_box()
    assert box is not None, f"{selector} introuvable ou invisible"
    assert box["x"] >= -1 and box["y"] >= -1
    assert box["x"] + box["width"] <= width + 1
    assert box["y"] + box["height"] <= height + 1


def _atteignable(page, selector):
    loc = page.locator(selector)
    loc.scroll_into_view_if_needed()
    assert loc.is_visible(), f"{selector} introuvable ou invisible après défilement"


@pytest.fixture
def _viewport_restaure(page):
    locale_initiale = page.evaluate("() => i18n.locale()")
    yield page
    _go_menu(page)
    page.evaluate("(l) => i18n.load(l)", locale_initiale)
    page.set_viewport_size(_VIEWPORT_DEFAUT)


def _importer_puzzle_mesure(page):
    # Issue #557 : l'import en lot se fait désormais sur l'écran d'ajout.
    _ouvrir_mes_puzzles(page)
    page.locator('[data-action="mes_puzzles_ajouter"]').click()
    page.wait_for_selector("#mp-edit-accueil", state="visible", timeout=5000)
    page.fill("#mp-edit-import-textarea", PGN_MESURE_VOIR)
    page.fill("#mp-edit-import-adversaire", ADV_MESURE_VOIR)
    page.locator("#mp-edit-import-lot-btn").click()
    page.wait_for_selector("#mp-edit-import-lot-resultat", state="visible", timeout=5000)
    page.locator('[onclick="mesPuzzlesEditRetour()"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)


def _supprimer_puzzle_mesure(page):
    def _accepter(dialog):
        dialog.accept()
    page.on("dialog", _accepter)
    try:
        _ouvrir_mes_puzzles(page)
        page.select_option("#mes-puzzles-filtre-adversaire", ADV_MESURE_VOIR)
        page.wait_for_function(
            "(n) => (_mpData.puzzles || []).some(p => p.adversaire === n)",
            arg=ADV_MESURE_VOIR, timeout=5000,
        )
        page.locator("#mes-puzzles-liste button.btn-warning").first.click()
        page.wait_for_function(
            "(n) => !(_mpData.puzzles || []).some(p => p.adversaire === n)",
            arg=ADV_MESURE_VOIR, timeout=5000,
        )
        page.select_option("#mes-puzzles-filtre-adversaire", "")
    finally:
        page.remove_listener("dialog", _accepter)


@pytest.mark.parametrize("langue", ["fr", "de"])
@pytest.mark.parametrize("width,height", _RESOLUTIONS)
def test_mesure_ecran_voir(_viewport_restaure, width, height, langue):
    page = _viewport_restaure
    page.set_viewport_size({"width": width, "height": height})
    page.evaluate("(l) => i18n.load(l)", langue)

    _importer_puzzle_mesure(page)
    try:
        page.select_option("#mes-puzzles-filtre-adversaire", ADV_MESURE_VOIR)
        page.wait_for_function(
            "() => document.getElementById('mes-puzzles-liste').children.length === 1", timeout=5000,
        )
        page.locator("#mes-puzzles-liste button.btn-continuer").first.click()
        page.wait_for_selector("#screen-mes-puzzles-voir", state="visible", timeout=5000)

        page.screenshot(path=f"/tmp/alchess_issue554_voir_{width}x{height}_{langue}.png")

        assert _sans_debordement_horizontal(page), (
            f"Débordement horizontal (Voir) à {width}x{height} en {langue}"
        )
        assert _sans_defilement_vertical(page), (
            f"Défilement vertical de la page requis (Voir) à {width}x{height} en {langue}"
        )
        _dans_la_fenetre(page, "#mpv-board", width, height)
        _atteignable(page, "#screen-mes-puzzles-voir button")
    finally:
        page.locator("#screen-mes-puzzles-voir button").click()
        page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)
        _supprimer_puzzle_mesure(page)


@pytest.mark.parametrize("langue", ["fr", "de"])
@pytest.mark.parametrize("width,height", _RESOLUTIONS)
def test_mesure_ecran_liste(_viewport_restaure, width, height, langue):
    """Issue #555 : écran liste « Mes puzzles » — barre d'onglets pleine
    largeur (.cfg-hh-titlebar), filtres Adversaire/Type/Couleur côte à côte
    (.mp-filtres-row), pied de page Retour (.cfg-hh-footer) — jamais de
    défilement de la PAGE (le contenu défile en interne, .cfg-hh-scroll)."""
    page = _viewport_restaure
    page.set_viewport_size({"width": width, "height": height})
    page.evaluate("(l) => i18n.load(l)", langue)

    _importer_puzzle_mesure(page)
    try:
        page.screenshot(path=f"/tmp/alchess_issue555_liste_{width}x{height}_{langue}.png")

        assert _sans_debordement_horizontal(page), (
            f"Débordement horizontal (liste) à {width}x{height} en {langue}"
        )
        assert _sans_defilement_vertical(page), (
            f"Défilement vertical de la page requis (liste) à {width}x{height} en {langue}"
        )
        _atteignable(page, '#screen-mes-puzzles .cfg-hh-footer [data-action="back_menu"]')
        _atteignable(page, '[data-action="mes_puzzles_ajouter"]')
        _atteignable(page, "#mes-puzzles-filtre-couleur")
        _atteignable(page, "#mes-puzzles-jouer-btn")
        # Issue #556 : FEN de départ (+ bouton de copie) sous le nom, et
        # bouton "Jouer" propre à ce seul puzzle, dans la ligne de la liste.
        assert page.locator("#mes-puzzles-liste .mp-fen-text").first.inner_text() != ""
        _atteignable(page, "#mes-puzzles-liste .mp-fen-copy-btn")
        _atteignable(page, "#mes-puzzles-liste .mp-liste-row button.btn-reprendre")
    finally:
        _supprimer_puzzle_mesure(page)


def _ouvrir_mp_edit_position(page):
    # Issue #557 : accueil fusionné — zone PGN directement sur l'écran
    # d'ajout, plus d'écran à deux boutons intermédiaire.
    _ouvrir_mes_puzzles(page)
    page.locator('[data-action="mes_puzzles_ajouter"]').click()
    page.wait_for_selector("#mp-edit-accueil", state="visible", timeout=5000)
    page.fill(
        "#mp-edit-import-textarea",
        '[Event "Mesure 554"]\n[White "A"]\n[Black "B"]\n\n1. e4 e5 2. Nf3 Nc6 *\n',
    )
    page.locator("#mp-edit-import-analyser-btn").click()
    page.wait_for_selector("#mp-edit-parties-liste .finale-np-partie-row", state="visible", timeout=5000)
    page.locator("#mp-edit-parties-liste .finale-np-partie-row").nth(0).click()
    page.wait_for_selector("#mp-edit-position-panel", state="visible", timeout=5000)


@pytest.mark.parametrize("langue", ["fr", "de"])
@pytest.mark.parametrize("width,height", _RESOLUTIONS)
def test_mesure_ecran_edit_position(_viewport_restaure, width, height, langue):
    page = _viewport_restaure
    page.set_viewport_size({"width": width, "height": height})
    page.evaluate("(l) => i18n.load(l)", langue)

    _ouvrir_mp_edit_position(page)
    page.screenshot(path=f"/tmp/alchess_issue554_edit_position_{width}x{height}_{langue}.png")

    assert _sans_debordement_horizontal(page), (
        f"Débordement horizontal (édition, position) à {width}x{height} en {langue}"
    )
    assert _sans_defilement_vertical(page), (
        f"Défilement vertical de la page requis (édition, position) à {width}x{height} en {langue}"
    )
    _dans_la_fenetre(page, "#mp-edit-board", width, height)
    _atteignable(page, "#mp-edit-jouer-btn")


@pytest.mark.parametrize("langue", ["fr", "de"])
@pytest.mark.parametrize("width,height", _RESOLUTIONS)
def test_mesure_ecran_edit_jouer(_viewport_restaure, width, height, langue):
    page = _viewport_restaure
    page.set_viewport_size({"width": width, "height": height})
    page.evaluate("(l) => i18n.load(l)", langue)

    _ouvrir_mp_edit_position(page)
    page.locator("#mp-edit-jouer-btn").click()
    page.wait_for_selector("#mp-edit-jouer-panel", state="visible", timeout=5000)
    page.screenshot(path=f"/tmp/alchess_issue554_edit_jouer_{width}x{height}_{langue}.png")

    assert _sans_debordement_horizontal(page), (
        f"Débordement horizontal (édition, solution) à {width}x{height} en {langue}"
    )
    assert _sans_defilement_vertical(page), (
        f"Défilement vertical de la page requis (édition, solution) à {width}x{height} en {langue}"
    )
    _dans_la_fenetre(page, "#mp-edit-jouer-board", width, height)
    _atteignable(page, "#mp-edit-jouer-valider")
